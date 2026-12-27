"""Private, write-once bodies, snapshot chains and independent quota journal.

No mtime interpretation, rollback fallback, credential storage or automatic repair.
Interrupted unpublished .tmp files cannot authorize HTTP or confer freshness.
"""
from contextlib import contextmanager
from datetime import datetime
import hashlib,json,os,re,uuid
from pathlib import Path
from .core_bridge import core_module

adapter=core_module('adapters.fuelcheck_family')
provider=core_module('providers.fuelcheck_family')
class StorageError(ValueError):pass
def digest(raw):return hashlib.sha256(raw).hexdigest()
def encode(value):return json.dumps(value,sort_keys=True,allow_nan=False,separators=(',',':')).encode('utf-8')
def decode(raw):
    def pairs(rows):
        result={}
        for key,value in rows:
            if key in result:raise StorageError('duplicate_private_state_field')
            result[key]=value
        return result
    try:return json.loads(raw,object_pairs_hook=pairs,parse_constant=lambda value:(_ for _ in ()).throw(StorageError('invalid_json_constant')))
    except (ValueError,UnicodeError):raise StorageError('invalid_private_state') from None

class PrivateDirectory:
    def __init__(self,path,*,create=False):
        from .offline_storage import Directory
        self.directory=Directory(str(path),create=create);self.path=Path(path)
    def close(self):self.directory.close()
    def read(self,name):
        try:return self.directory.read(name)
        except Exception:raise StorageError('private_evidence_unavailable') from None
    def names(self):return self.directory.names()
    def exists(self,name):
        """Check one fixed leaf without enumerating the private directory."""
        d=self.directory
        check=getattr(d,'exists',None)
        if check is not None:return check(name)
        if type(name) is not str or Path(name).name!=name or any(ch in name for ch in '/\\:'):
            raise StorageError('private_artifact_invalid')
        d.check()
        try:os.lstat(d.path/name);found=True
        except FileNotFoundError:found=False
        d.check()
        return found
    @contextmanager
    def locked(self):
        if os.name!='nt':
            with self.directory.locked():yield
            return
        # Existing owner+SYSTEM DACL/pinned ancestors protect this fixed leaf.
        import ctypes
        from ctypes import wintypes
        d=self.directory;d.check();api=d.api;name='.family.lock';path=d.path/name
        if not path.exists():
            try:
                with api.relative_file(d.handles[-1][0],d.path,name,True) as f:f.flush();os.fsync(f.fileno())
            except FileExistsError:pass
        api.attributes(path);api.verify_acl(path,protected=False)
        handle=api.k.CreateFileW(str(path),0xC0000000,0,None,3,0x00200000,None)
        if handle in (None,ctypes.c_void_p(-1).value):raise StorageError('private_store_busy')
        try:api.verify_handle_path(handle,path);d.check();yield
        finally:api.k.CloseHandle(handle)
    def write_once(self,name,raw):
        if os.name!='nt':return self.directory.write_once(name,raw)
        d=self.directory;d.check();temporary='.tmp-'+uuid.uuid4().hex
        if not re.fullmatch(r'[a-zA-Z0-9.-]+',name) or len(raw)>32*1024*1024:raise StorageError('private_artifact_invalid')
        with d.api.relative_file(d.handles[-1][0],d.path,temporary,True) as f:
            f.write(raw);f.flush();os.fsync(f.fileno())
        d.check()
        # Windows rename is atomic and refuses an existing destination.
        os.rename(d.path/temporary,d.path/name);d.check()

class Store:
    def __init__(self,path,*,create=False,fault=lambda point:None):
        self.io=PrivateDirectory(path,create=create);self.fault=fault
    def close(self):self.io.close()
    def _names(self):
        names=set(self.io.names())
        allowed=re.compile(r'(budget\.json|body-[0-9a-f]{64}\.json|q-\d{8}\.json|s-\d{8}\.json|\.tmp-[0-9a-f]{32}|\.family.lock|\.fpa-checkpoint.lock|preflight\.json)')
        if len(names)>20000 or any(not allowed.fullmatch(name) for name in names):raise StorageError('unknown_or_excess_private_artifacts')
        return names
    def budget(self,requested=None):
        with self.io.locked():
            names=self._names()
            if 'budget.json' not in names:
                if requested is None or any(n.startswith(('q-','s-','body-')) for n in names):raise StorageError('original_budget_evidence_missing')
                b=requested
                value={'schema':'fpa.family.budget.v1','account_reference':b.account_reference,
                    'period_start':b.period_start.isoformat(),'period_end':b.period_end.isoformat(),
                    'confirmed_remaining':b.confirmed_remaining,'authorization_limit':b.authorization_limit}
                self.io.write_once('budget.json',encode(value))
            value=decode(self.io.read('budget.json'))
            if type(value) is not dict or set(value)!={'schema','account_reference','period_start','period_end','confirmed_remaining','authorization_limit'} or value['schema']!='fpa.family.budget.v1':raise StorageError('invalid_budget_evidence')
            b=provider.Budget(value['account_reference'],datetime.fromisoformat(value['period_start']),datetime.fromisoformat(value['period_end']),value['confirmed_remaining'],value['authorization_limit'])
            if requested is not None and requested!=b:raise StorageError('budget_scope_or_allowance_change_rejected')
            return b
    def _chain(self,prefix):
        names=sorted(n for n in self._names() if n.startswith(prefix+'-'))
        result=[];previous=None
        for index,name in enumerate(names,1):
            if name!=f'{prefix}-{index:08d}.json':raise StorageError('private_chain_gap')
            raw=self.io.read(name);record=decode(raw)
            if type(record) is not dict or set(record)!={'schema','previous','payload'} or record['schema']!='fpa.family.chain.v1' or record['previous']!=previous:raise StorageError('private_chain_integrity')
            previous=digest(raw);result.append(record['payload'])
        return result,previous
    def events(self):
        with self.io.locked():return self._chain('q')[0]
    def reserve(self,rows):
        with self.io.locked():
            previous,link=self._chain('q')
            if type(rows) is not tuple or len(rows)!=len(previous)+1 or list(rows[:-1])!=previous:raise StorageError('quota_journal_cannot_reset')
            record=encode({'schema':'fpa.family.chain.v1','previous':link,'payload':rows[-1]})
            self.fault('before_reservation')
            self.io.write_once(f'q-{len(rows):08d}.json',record)
            self.fault('after_reservation') # An uncertain write remains charged on restore.
    def ledger(self,budget=None):
        b=self.budget(budget)
        return provider.Ledger(b,persist=self.reserve,events=self.events())
    def save(self,scheduler):
        with self.io.locked():
            from . import provider_compliance as compliance
            compliance.require_legacy_store(scheduler.datasets.keys())
            snapshots,link=self._chain('s');events,qhash=self._chain('q')
            for dataset in scheduler.datasets.values():
                name='body-'+dataset.acquisition.body_sha256+'.json'
                if name in self._names():
                    if digest(self.io.read(name))!=dataset.acquisition.body_sha256:raise StorageError('body_integrity')
                else:self.io.write_once(name,dataset.raw_source)
            self.fault('after_bodies')
            payload={'schema':'fpa.family.snapshot.v1','scheduler':scheduler.checkpoint(),'quota_count':len(events),'quota_hash':qhash}
            self.fault('before_snapshot')
            self.io.write_once(f's-{len(snapshots)+1:08d}.json',encode({'schema':'fpa.family.chain.v1','previous':link,'payload':payload}))
            self.fault('after_snapshot')
    def restore(self,scheduler):
        with self.io.locked():
            events,qhash=self._chain('q');snapshots,_=self._chain('s')
            originals={};requires_review=bool(events)
            if snapshots:
                value=snapshots[-1]
                if type(value) is not dict or set(value)!={'schema','scheduler','quota_count','quota_hash'} or value['schema']!='fpa.family.snapshot.v1':raise StorageError('invalid_snapshot_schema')
                count=value['quota_count']
                if type(count) is not int or not 0<=count<=len(events):raise StorageError('snapshot_quota_conflict')
                expected=digest(self.io.read(f'q-{count:08d}.json')) if count else None
                if value['quota_hash']!=expected:raise StorageError('snapshot_quota_integrity')
                state=value['scheduler']
                for selector,reference in state['datasets'].items():
                    if selector not in adapter.DOMAINS or reference.get('selector')!=selector:raise StorageError('snapshot_domain_conflict')
                    a=adapter.Acquisition(selector,reference['body_sha256'],
                        datetime.fromisoformat(reference['started_at']) if reference['started_at'] is not None else None,
                        datetime.fromisoformat(reference['finished_at']) if reference['finished_at'] is not None else None,reference['evidence'])
                    raw=self.io.read('body-'+a.body_sha256+'.json')
                    originals[selector]=adapter.build_dataset(raw,a)
                scheduler.restore(state,originals=originals)
                requires_review=count!=len(events)
            for event in events:
                if event['kind']=='full':
                    stamp=adapter.utc(datetime.fromisoformat(event['at']));selector=event['selector'];old=scheduler.last_attempt.get(selector)
                    if old is None or stamp>adapter.utc(old):scheduler.last_attempt[selector]=stamp
                    if requires_review:scheduler.status[selector]='interrupted_or_unpublished'
            if requires_review:scheduler.session.enabled=False
            return requires_review

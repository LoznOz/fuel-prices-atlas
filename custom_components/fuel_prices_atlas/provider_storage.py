"""Independent provider journals on dev10's existing private filesystem policy."""
from dataclasses import dataclass
from datetime import datetime,timedelta
import re
from .fuelcheck_storage import PrivateDirectory,StorageError,encode,decode,digest
from . import provider_snapshots as sources
from . import provider_compliance as compliance

@dataclass(frozen=True,slots=True)
class Grant:
    provider:str
    account_reference:str
    start:datetime
    end:datetime
    limits:dict
    total:int
    def __post_init__(self):
        if self.provider not in sources.PROVIDERS or type(self.account_reference) is not str or not self.account_reference.isprintable() or not self.account_reference:raise ValueError('invalid_account_scope')
        if sources.utc(self.start)>=sources.utc(self.end):raise ValueError('invalid_budget_period')
        object.__setattr__(self,'start',sources.utc(self.start));object.__setattr__(self,'end',sources.utc(self.end))
        if type(self.total) is not int or self.total<0 or type(self.limits) is not dict or not self.limits or not set(self.limits)<=set(sources.OPERATIONS[self.provider]) or any(type(v) is not int or v<0 for v in self.limits.values()):raise ValueError('invalid_explicit_budget')
    def public(self):return {'provider':self.provider,'account_reference':self.account_reference,'start':sources.utc(self.start).isoformat(),
        'end':sources.utc(self.end).isoformat(),'limits':dict(self.limits),'total':self.total}
    @classmethod
    def restore(cls,v):
        if type(v) is not dict or set(v)!={'provider','account_reference','start','end','limits','total'}:raise StorageError('invalid_grant_schema')
        return cls(v['provider'],v['account_reference'],datetime.fromisoformat(v['start']),datetime.fromisoformat(v['end']),v['limits'],v['total'])

class Store:
    def __init__(self,path,provider,*,create=False,grant=None,fault=lambda stage:None,compliance_controls=None):
        if provider not in sources.PROVIDERS:raise ValueError('provider_not_supported')
        self.compliance_controls=compliance.parse_controls(compliance_controls)
        self.io=PrivateDirectory(path,create=create);self.provider=provider;self.fault=fault
        try:
            self._initialize(create,grant)
            self.restore()
        except BaseException:
            self.io.close()
            raise
    def _initialize(self,create,grant):
        provider=self.provider
        with self.io.locked():
            if create:
                if type(grant) is not Grant or grant.provider!=provider:raise StorageError('explicit_provider_grant_required')
                self.io.write_once('grant.json',encode({'schema':'fpa.provider.grant.v1','grant':grant.public()}))
            v=decode(self.io.read('grant.json'))
            if set(v)!={'schema','grant'} or v['schema']!='fpa.provider.grant.v1':raise StorageError('unsupported_grant')
            self.grant=Grant.restore(v['grant'])
            if self.grant.provider!=provider or grant is not None and self.grant!=grant:raise StorageError('account_or_provider_conflict')
    def close(self):self.io.close()
    def _chain(self,prefix):
        names=set(self.io.names())
        if len(names)>20000 or any(not re.fullmatch(r'(grant\.json|[qs]-\d{8}\.json|body-[0-9a-f]{64}\.bin|\.tmp-[0-9a-f]{32}|\.family.lock|\.fpa-checkpoint.lock|preflight\.json)',n) for n in names):raise StorageError('unknown_private_artifact')
        result=[];previous=None
        for i,name in enumerate(sorted(n for n in names if n.startswith(prefix+'-')),1):
            if name!=f'{prefix}-{i:08d}.json':raise StorageError('chain_gap')
            raw=self.io.read(name);v=decode(raw)
            if type(v) is not dict or set(v)!={'schema','previous','payload'} or v['schema']!='fpa.provider.chain.v1' or v['previous']!=previous:raise StorageError('chain_integrity')
            result.append(v['payload']);previous=digest(raw)
        return result,previous
    def _append(self,prefix,rows,previous,payload):
        self.io.write_once(f'{prefix}-{len(rows)+1:08d}.json',encode({'schema':'fpa.provider.chain.v1','previous':previous,'payload':payload}))
    def _events(self):
        events,link=self._chain('q');last={};counts={};previous=None
        for e in events:
            if type(e) is not dict or set(e)!={'provider','operation','at'} or e['provider']!=self.provider or e['operation'] not in self.grant.limits:raise StorageError('reservation_scope_conflict')
            at=sources.utc(datetime.fromisoformat(e['at']))
            if not sources.utc(self.grant.start)<=at<sources.utc(self.grant.end) or previous is not None and at<previous:raise StorageError('invalid_reservation_clock')
            previous=at;last[e['operation']]=at;counts[e['operation']]=counts.get(e['operation'],0)+1
        if len(events)>self.grant.total or any(n>self.grant.limits[k] for k,n in counts.items()):raise StorageError('reservation_budget_conflict')
        return events,link,last,counts
    def reserve(self,operation,now,minimum_gap):
        now=sources.utc(now)
        with self.io.locked():
            events,link,last,counts=self._events()
            if operation not in self.grant.limits or not sources.utc(self.grant.start)<=now<sources.utc(self.grant.end):raise StorageError('budget_scope_or_period')
            if len(events)>=self.grant.total or counts.get(operation,0)>=self.grant.limits[operation]:raise StorageError('budget_exhausted')
            if events and now<sources.utc(datetime.fromisoformat(events[-1]['at'])):raise StorageError('future_budget_clock')
            if operation in last and now-last[operation]<minimum_gap:raise StorageError('refresh_not_due')
            if self.provider=='VIC' and events and now-sources.utc(datetime.fromisoformat(events[-1]['at']))<timedelta(seconds=60):raise StorageError('vic_dispatch_separation')
            self.fault('before_reservation')
            self._append('q',events,link,{'provider':self.provider,'operation':operation,'at':now.isoformat()})
            self.fault('after_reservation')
    def restore(self):
        with self.io.locked():
            events,_,last,counts=self._events();snapshots,_=self._chain('s')
            documents=();status='empty';count=0;compliance_blocked=False
            if snapshots:
                v=snapshots[-1]
                if type(v) is not dict or set(v) not in ({'schema','provider','quota_count','quota_hash','documents','status'},{'schema','provider','quota_count','quota_hash','documents','status','compliance'}) or v['schema'] not in ('fpa.provider.snapshot.v1','fpa.provider.snapshot.v2') or v['provider']!=self.provider:raise StorageError('snapshot_scope_conflict')
                count=v['quota_count']
                if type(count) is not int or not 0<=count<=len(events) or v['quota_hash']!=(digest(self.io.read(f'q-{count:08d}.json')) if count else None):raise StorageError('snapshot_quota_conflict')
                if v['status'] not in ('retained_snapshot','acquired','invalid_auth','acquisition_failed','cancelled','clock_anomaly'):raise StorageError('invalid_status')
                status=v['status'];restored=[]
                pid=compliance.binding(self.provider)
                compliance_blocked=pid is not None and (compliance.reason(pid,self.compliance_controls,action='store',status=status) is not None or 'compliance' not in v)
                for e in (() if compliance_blocked else v['documents']):
                    a=sources.Envelope.restore(e)
                    if a.provider!=self.provider:raise StorageError('envelope_domain_conflict')
                    restored.append(sources.Document(self.io.read('body-'+a.body_sha256+'.bin'),a))
                documents=tuple(restored)
                if pid is not None and not compliance_blocked and not compliance.verifies_receipt(self.provider,self.compliance_controls,documents,v['compliance']):
                    raise StorageError('compliance_receipt_integrity')
                if len({d.envelope.operation for d in documents})!=len(documents):raise StorageError('duplicate_restored_operation')
            return {'documents':documents,'status':status,'requires_review':count!=len(events),'compliance_blocked':compliance_blocked,
                'last_attempt':last,'attempts':len(events),'counts':counts}
    def save(self,documents,*,status):
        docs=tuple(documents)
        sources._documents(self.provider,docs)
        receipt=compliance.receipt(self.provider,self.compliance_controls,docs) if compliance.binding(self.provider) is not None else None
        if status not in ('retained_snapshot','acquired','invalid_auth','acquisition_failed','cancelled','clock_anomaly'):raise StorageError('invalid_status')
        with self.io.locked():
            events,qhash,_,_=self._events();snapshots,link=self._chain('s')
            for d in docs:
                name='body-'+d.envelope.body_sha256+'.bin'
                if name not in self.io.names():self.io.write_once(name,d.body)
                elif self.io.read(name)!=d.body:raise StorageError('body_integrity')
            self.fault('after_bodies')
            payload={'schema':'fpa.provider.snapshot.v1','provider':self.provider,'quota_count':len(events),'quota_hash':qhash,
                'documents':[d.envelope.public() for d in docs],'status':status}
            if receipt is not None:payload.update(schema='fpa.provider.snapshot.v2',compliance=receipt)
            self.fault('before_snapshot');self._append('s',snapshots,link,payload);self.fault('after_snapshot')

"""Independent bounded owner-only diagnostic sidecar, never an accounting store.

Only files in this new private namespace can be replaced/pruned. Existing request
journals, grants, original bodies and cache generations are never modified here.
"""
from datetime import datetime,timedelta,UTC
import hashlib,json,os,re,uuid
from pathlib import Path
from .fuelcheck_storage import PrivateDirectory,encode,decode
from .admission_diagnostics import validate_report

MAX_ATTEMPTS=32
MAX_AGE=timedelta(days=7)
MAX_BYTES=98304
REPORT=re.compile(r'attempt-([0-9a-f]{32})\.json\Z')
STAGE=re.compile(r'(stage-[0-9a-f]{32}\.json|\.tmp-[0-9a-f]{32})\Z')

class Directory(PrivateDirectory):
    def read(self,name):return self.directory.read(name,MAX_BYTES+2048)

    def remove(self,name):
        if not REPORT.fullmatch(name) and not STAGE.fullmatch(name):raise ValueError('diagnostic_artifact_invalid')
        d=self.directory;d.check();self.read(name) # enforce no links, owner ACL/mode, regular file
        if os.name=='nt':
            target=d.path/name
            if target.parent!=d.path:raise ValueError('diagnostic_path_invalid')
            os.unlink(target)
        else:
            os.unlink(name,dir_fd=d.fd);os.fsync(d.fd)
        d.check()

    def replace(self,stage,name):
        if not STAGE.fullmatch(stage) or not REPORT.fullmatch(name):raise ValueError('diagnostic_artifact_invalid')
        d=self.directory;d.check();self.read(stage)
        if name in self.names():self.read(name)
        if os.name=='nt':os.replace(d.path/stage,d.path/name)
        else:
            os.replace(stage,name,src_dir_fd=d.fd,dst_dir_fd=d.fd);os.fsync(d.fd)
        d.check()

class Store:
    def __init__(self,path,binding,*,create=False):
        self.path=Path(path);self.binding=binding;self.io=Directory(path,create=create)
    def close(self):self.io.close()

    def _records(self):
        records=[];names=self.io.names()
        if len(names)>MAX_ATTEMPTS+16:raise ValueError('diagnostic_artifact_limit')
        for name in names:
            if name in ('preflight.json','.family.lock','.fpa-checkpoint.lock') or STAGE.fullmatch(name):continue
            if not REPORT.fullmatch(name):raise ValueError('diagnostic_artifact_invalid')
            raw=self.io.read(name)
            if len(raw)>MAX_BYTES+2048:raise ValueError('diagnostic_record_limit')
            value=decode(raw)
            if set(value)!={'schema','binding','sha256','report'} or value['schema']!='fpa.validation.private.v1':raise ValueError('diagnostic_envelope_invalid')
            report=validate_report(value['report'])
            if value['sha256']!=hashlib.sha256(encode(report)).hexdigest():raise ValueError('diagnostic_integrity')
            if name!='attempt-'+report['correlation_id']+'.json':raise ValueError('diagnostic_identity')
            records.append((name,value))
        return records

    def _prune(self,records,now,keep=None):
        changed=False
        ordered=sorted(records,key=lambda row:(row[1]['report']['retrieval_started_at'],row[0]),reverse=True)
        for index,(name,value) in enumerate(ordered):
            created=datetime.fromisoformat(value['report']['retrieval_started_at'])
            if (index>=MAX_ATTEMPTS or now-created>MAX_AGE) and name!=keep:
                self.io.remove(name);changed=True
        for name in self.io.names():
            if STAGE.fullmatch(name):self.io.remove(name);changed=True
        return changed

    def load(self,now):
        with self.io.locked():
            records=self._records()
            if self._prune(records,now):records=self._records()
            return [v['report'] for n,v in sorted(records,key=lambda row:(row[1]['report']['retrieval_started_at'],row[0]))
                if v['binding']==self.binding]

    def save(self,report,now):
        validate_report(report)
        name='attempt-'+report['correlation_id']+'.json'
        value=dict(schema='fpa.validation.private.v1',binding=self.binding,report=report,
            sha256=hashlib.sha256(encode(report)).hexdigest())
        raw=encode(value)
        if len(raw)>MAX_BYTES+2048:raise ValueError('diagnostic_record_limit')
        with self.io.locked():
            records=self._records()
            # Prune only diagnostic files before writing; no journals/cache paths.
            self._prune(records,now,keep=name)
            records=self._records()
            if name not in {n for n,v in records} and len(records)>=MAX_ATTEMPTS:
                oldest=min(records,key=lambda row:(row[1]['report']['retrieval_started_at'],row[0]))[0]
                self.io.remove(oldest)
            stage='stage-'+uuid.uuid4().hex+'.json'
            self.io.write_once(stage,raw);self.io.replace(stage,name)
        return report

def binding(account,connection):
    return hashlib.sha256(encode([account,connection])).hexdigest()

"""Packaged offline IO; same reviewed private Windows storage policy."""
from pathlib import Path
from importlib import util
import hashlib,json,os,sys,zipfile
from .core_bridge import core_module,snapshot_api
if os.name!='nt':raise RuntimeError('Private snapshot storage is not verified on this platform')
path=Path(__file__).with_name('_private_windows.py')
if hashlib.sha256(path.read_bytes()).hexdigest()!='ce844a61f2d0bd61c8881a3a587b452e3c0a655eaf5bf6c048b3035d3b203867':
    raise RuntimeError('Reviewed private storage implementation changed')
from . import _private_windows as storage
ExactCheckpoint=core_module('exact_checkpoint').ExactCheckpoint
read_json=core_module('exact_repository_store').read_json
SnapshotError=snapshot_api().SnapshotError

class Directory:
    def __init__(self,path,*,create=False):
        self.path=Path(path);self.api=storage.Windows();self.handles=[];self.prepared=None
        try:
            if not self.path.is_absolute() or '..' in self.path.parts or str(self.path).startswith('\\\\'):raise storage.StorageError('private_path_required')
            if create:
                self.prepared=storage.Prepared(self.path)
            for p in [*reversed(self.path.parents),self.path]:
                storage.reject_git(p);self.api.attributes(p)
                self.api.verify_acl(p,protected=p==self.path,ancestor=p!=self.path)
                self.handles.append((self.api.pin(p),p))
            self.check()
        except BaseException:self.close();raise
    def check(self):
        for handle,p in self.handles:self.api.verify_handle_path(handle,p)
        for p in [*reversed(self.path.parents),self.path]:
            storage.reject_git(p);self.api.attributes(p);self.api.verify_acl(p,protected=p==self.path,ancestor=p!=self.path)
    def read(self,name,maximum=32*1024*1024):
        self.check()
        if Path(name).name!=name or any(ch in name for ch in '/\\:'):raise SnapshotError('unsafe_artifact_name')
        self.api.attributes(self.path/name);self.api.verify_acl(self.path/name,protected=False)
        with self.api.relative_file(self.handles[-1][0],self.path,name,False) as f:raw=f.read(maximum+1)
        if len(raw)>maximum:raise SnapshotError('private_file_limit')
        self.check();return raw
    def names(self):self.check();return tuple(p.name for p in self.path.iterdir())
    def close(self):
        for h,p in reversed(self.handles):self.api.k.CloseHandle(h)
        self.handles=[]
        if self.prepared is not None:self.prepared.close();self.prepared=None

class Reader(Directory):
    def __init__(self,config):
        super().__init__(config.capture_directory);self.config=config
    def reference(self,key):
        config={'brands':(self.config.brands_archive,'77aacbd9ffa16f7a161738368278f0da13fda5f6413852904397ca05c00cf9b8'),
                'types':(self.config.types_archive,'7722a3a8776b16690dd2f033dbe99a3c3f73108758cc0720d265d4e7e812f943')}
        if key not in config:raise SnapshotError('reference_not_allowlisted')
        filename,digest=config[key];p=Path(filename)
        for ancestor in (p,*p.parents):
            if ancestor.is_symlink() or ancestor.is_junction():raise SnapshotError('reference_reparse_rejected')
            storage.reject_git(ancestor)
        if p.stat().st_size>32*1024*1024 or hashlib.sha256(p.read_bytes()).hexdigest()!=digest:
            raise SnapshotError('reference_archive_integrity')
        with zipfile.ZipFile(p) as z:
            infos=z.infolist()
            if len(infos)!=1 or infos[0].file_size>32*1024*1024:raise SnapshotError('reference_archive_invalid')
            return z.read(infos[0])

class Checkpoint:
    def __init__(self,directory):self.directory=directory;self.path=directory.path/'vic.exact.checkpoint.json'
    def load(self):
        self.directory.check();metadata=self.directory.path/'vic.exact.metadata.json'
        if not self.path.exists() and not metadata.exists():return None
        if not self.path.exists() or not metadata.exists():raise SnapshotError('checkpoint_incomplete')
        try:
            data=read_json(self.directory.read(metadata.name,1024*1024));raw=self.directory.read(self.path.name,128*1024*1024)
            if data['schema']!='fpa.sealed.snapshot.checkpoint.v1' or hashlib.sha256(raw).hexdigest()!=data['sha256']:
                raise SnapshotError('checkpoint_integrity')
            repo,state=ExactCheckpoint(self.path).load()
            if hashlib.sha256(self.directory.read(self.path.name,128*1024*1024)).hexdigest()!=data['sha256']:
                raise SnapshotError('checkpoint_changed_during_restore')
            self.directory.check();return repo,state,data['source']
        except SnapshotError:raise
        except Exception:raise SnapshotError('checkpoint_invalid') from None
    def save(self,repo,state,source):
        self.directory.check()
        if self.path.exists() or (self.directory.path/'vic.exact.metadata.json').exists():raise SnapshotError('checkpoint_reuse_rejected')
        ExactCheckpoint(self.path).save(repo,state)
        raw=self.directory.read(self.path.name,128*1024*1024)
        value={'schema':'fpa.sealed.snapshot.checkpoint.v1','sha256':hashlib.sha256(raw).hexdigest(),'source':source}
        target=self.directory.path/'vic.exact.metadata.json';temporary=target.with_suffix('.tmp')
        with temporary.open('x',encoding='utf-8') as f:json.dump(value,f,sort_keys=True);f.flush();os.fsync(f.fileno())
        temporary.replace(target);self.directory.check()


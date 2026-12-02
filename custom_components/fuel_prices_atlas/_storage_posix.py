"""Linux sealed-source IO and crash-safe write-once checkpoint generations.

Only the storage envelope is new. Canonical encoding, provenance validation and
schema 1/2 decoding remain owned by the byte-identical shared FPA Core.
"""
from pathlib import PurePosixPath
import hashlib
import io
import json
import re
import uuid
import zipfile
from pathlib import Path
if hashlib.sha256(Path(__file__).with_name('_private_posix.py').read_bytes()).hexdigest()!='e41ae1255c8ae8abcb53d2fb0041d85cd6c1c06909f10bd29dcdfa8e812f05c5':
    raise RuntimeError('Reviewed POSIX private-storage policy changed')
from ._private_posix import Directory
from .core_bridge import core_module,snapshot_api

codec=core_module('exact_checkpoint')
repository_codec=core_module('exact_repository_store')
SnapshotError=snapshot_api().SnapshotError
COMMIT='vic.exact.commit.json'
DATA='vic.exact.checkpoint.json'
META='vic.exact.metadata.json'
STAGE=re.compile(r'\.stage-([0-9a-f]{32})-(data|meta)\.json')


def digest(raw):return hashlib.sha256(raw).hexdigest()


class Reader(Directory):
    def __init__(self,config):super().__init__(config.capture_directory);self.config=config
    def reference(self,key):
        allowed={'brands':(self.config.brands_archive,'77aacbd9ffa16f7a161738368278f0da13fda5f6413852904397ca05c00cf9b8'),
            'types':(self.config.types_archive,'7722a3a8776b16690dd2f033dbe99a3c3f73108758cc0720d265d4e7e812f943')}
        if key not in allowed:raise SnapshotError('reference_not_allowlisted')
        filename,pin=allowed[key];path=PurePosixPath(filename)
        with Directory(str(path.parent)) as directory:raw=directory.read(path.name)
        if digest(raw)!=pin:raise SnapshotError('reference_archive_integrity')
        try:
            with zipfile.ZipFile(io.BytesIO(raw)) as archive:
                infos=archive.infolist()
                if len(infos)!=1 or infos[0].is_dir() or infos[0].file_size>32*1024*1024:
                    raise SnapshotError('reference_archive_invalid')
                with archive.open(infos[0]) as member:body=member.read(32*1024*1024+1)
                if len(body)>32*1024*1024:raise SnapshotError('reference_archive_invalid')
                return body
        except SnapshotError:raise
        except Exception:raise SnapshotError('reference_archive_invalid') from None


class _VerifiedText:
    """One verified FD read, supplied to unchanged ExactCheckpoint.load()."""
    def __init__(self,raw):self.raw=raw
    def read_text(self,*,encoding):return self.raw.decode(encoding)


class _MemoryCheckpoint(codec.ExactCheckpoint):
    def __init__(self,raw):self.path=_VerifiedText(raw)


def encode(repo,state):
    # Same Core envelope, composed from its own encoders. No global monkeypatch,
    # temporary path codec, or parallel repository schema.
    repository=repository_codec.encode_exact_repository(repo)
    value={'schema':codec.SCHEMA,'version':repository['version'],
        'repository':repository,'canonical_state':codec._state(state)}
    return json.dumps(value,allow_nan=False,sort_keys=True).encode('utf-8')


class Checkpoint:
    def __init__(self,directory):self.directory=directory;self.path=directory.path/DATA

    def _metadata(self,raw,body):
        value=repository_codec.read_json(raw)
        if (type(value) is not dict or set(value)!={'schema','sha256','source'}
            or value['schema']!='fpa.sealed.snapshot.checkpoint.v1' or value['sha256']!=digest(body)):
            raise SnapshotError('checkpoint_integrity')
        return value['source']

    def _decode(self,body,metadata):
        source=self._metadata(metadata,body)
        repo,state=_MemoryCheckpoint(body).load()
        return repo,state,source

    def _names(self):
        names=self.directory.names()
        if len(names)>128:raise SnapshotError('checkpoint_artifact_limit')
        for name in names:
            if name not in (COMMIT,DATA,META,'.fpa-checkpoint.lock','preflight.json') and not STAGE.fullmatch(name) and not re.fullmatch(r'\.tmp-[0-9a-f]{32}',name):
                raise SnapshotError('checkpoint_unknown_artifact')
        return set(names)

    def load(self):
        try:
            with self.directory.locked():
                names=self._names()
                if COMMIT not in names:
                    if DATA in names or META in names:
                        if not {DATA,META}<=names:raise SnapshotError('checkpoint_incomplete')
                        body=self.directory.read(DATA,128*1024*1024);metadata=self.directory.read(META,1024*1024)
                        result=self._decode(body,metadata)
                        if self.directory.read(DATA,128*1024*1024)!=body or self.directory.read(META,1024*1024)!=metadata:
                            raise SnapshotError('checkpoint_changed_during_restore')
                        return result
                    # Abandoned staging bytes are never promoted. Source.open()
                    # may regenerate from the independently verified original,
                    # preserving genuine acquisition and provenance.
                    return None
                if DATA in names or META in names:raise SnapshotError('checkpoint_mixed_formats')
                committed=self.directory.read(COMMIT,16384)
                value=repository_codec.read_json(committed)
                if type(value) is not dict or set(value)!={'schema','data','metadata'} or value['schema']!='fpa.private.checkpoint.posix.v1':
                    raise SnapshotError('checkpoint_commit_invalid')
                blobs=[];generation=None
                for key,kind,limit in (('data','data',128*1024*1024),('metadata','meta',1024*1024)):
                    item=value[key]
                    if type(item) is not dict or set(item)!={'name','sha256'} or type(item['name']) is not str or type(item['sha256']) is not str:
                        raise SnapshotError('checkpoint_commit_invalid')
                    match=STAGE.fullmatch(item['name'])
                    if not match or match[2]!=kind or (generation is not None and generation!=match[1]) or not re.fullmatch('[0-9a-f]{64}',item['sha256']):
                        raise SnapshotError('checkpoint_commit_invalid')
                    generation=match[1];raw=self.directory.read(item['name'],limit)
                    if digest(raw)!=item['sha256']:raise SnapshotError('checkpoint_integrity')
                    blobs.append(raw)
                result=self._decode(*blobs)
                for key,raw,limit in zip(('data','metadata'),blobs,(128*1024*1024,1024*1024)):
                    if self.directory.read(value[key]['name'],limit)!=raw:raise SnapshotError('checkpoint_changed_during_restore')
                if self.directory.read(COMMIT,16384)!=committed:raise SnapshotError('checkpoint_changed_during_restore')
                self.directory.check();return result
        except SnapshotError:raise
        except Exception:raise SnapshotError('checkpoint_unavailable_or_invalid') from None

    def save(self,repo,state,source):
        body=encode(repo,state)
        metadata=json.dumps({'schema':'fpa.sealed.snapshot.checkpoint.v1','sha256':digest(body),'source':source},
            allow_nan=False,sort_keys=True).encode('utf-8')
        self._decode(body,metadata) # Exact Core decoder, before filesystem writes.
        try:
            with self.directory.locked():
                names=self._names()
                if names&{COMMIT,DATA,META}:raise SnapshotError('checkpoint_reuse_rejected')
                generation=uuid.uuid4().hex
                data_name=f'.stage-{generation}-data.json';meta_name=f'.stage-{generation}-meta.json'
                self.directory.write_once(data_name,body)
                self.directory.write_once(meta_name,metadata)
                committed=json.dumps({'schema':'fpa.private.checkpoint.posix.v1',
                    'data':{'name':data_name,'sha256':digest(body)},
                    'metadata':{'name':meta_name,'sha256':digest(metadata)}},allow_nan=False,sort_keys=True).encode('utf-8')
                self.directory.write_once(COMMIT,committed)
                self.directory.check()
        except SnapshotError:raise
        except Exception:raise SnapshotError('checkpoint_write_failed') from None

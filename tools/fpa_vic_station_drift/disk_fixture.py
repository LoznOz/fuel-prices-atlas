"""File-backed test seam for a disposable Windows private directory."""
from contextlib import contextmanager
import os
from pathlib import Path
from threading import RLock
from uuid import uuid4


class DiskDirectory:
    locks = {}

    def __init__(self, path, create=False):
        self.path = Path(path)
        if create:self.path.mkdir(exist_ok=True)
        if not self.path.is_dir():raise FileNotFoundError
        self.lock = self.locks.setdefault(self.path,RLock())

    @contextmanager
    def locked(self):
        with self.lock:yield

    def names(self):return {p.name for p in self.path.iterdir()}

    def exists(self,name):return (self.path/name).exists()

    def has_record(self,name):return self.exists(name)

    def replace_record(self,name,raw):
        scratch=self.path/('stage-'+name)
        with self.lock:
            scratch.write_bytes(raw)
            scratch.replace(self.path/name)

    def read(self, name):return (self.path/name).read_bytes()

    def write_once(self, name, raw):
        target=self.path/name
        with self.lock:
            if target.exists():raise FileExistsError
            scratch=self.path/('.fixture-'+uuid4().hex)
            try:
                with scratch.open('xb') as f:
                    f.write(raw)
                    f.flush()
                    os.fsync(f.fileno())
                scratch.replace(target)
            finally:
                scratch.unlink(missing_ok=True)

    def close(self):pass

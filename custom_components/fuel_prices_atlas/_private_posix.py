"""Linux descriptor-relative private I/O. No network, credentials or chmod repair.

Trust boundary: the HA effective uid and root administer this private directory.
Other processes with that uid/root can already read its data and are not isolated
by POSIX permissions. Cooperative checkpoint writers use a nonblocking flock.
Hostile paths, links, hardlinks, permissive modes and ACLs still fail closed.
"""
from contextlib import contextmanager
from pathlib import PurePosixPath
import importlib
import inspect
import os
import stat
import sys
import uuid


class StorageError(ValueError):
    """Fixed non-sensitive storage failure; never contains source data."""


def fail(reason='private_posix_rejected'):
    raise StorageError(reason)


def capabilities():
    if os.name!='posix' or not sys.platform.startswith('linux'):
        fail('private_posix_requires_linux')
    if not all(hasattr(os,n) for n in ('O_NOFOLLOW','O_DIRECTORY','O_CLOEXEC','O_NONBLOCK',
        'geteuid','getuid','listxattr','fsync','fstat')):
        fail('private_posix_capability_missing')
    # HA instruments listdir with functools.wraps. Capability sets describe
    # the underlying builtins; instrumentation changes callable identity, not
    # native descriptor support. Unwrap for metadata checks ONLY. All actual
    # I/O below still uses the instrumented os functions in the executor.
    if not {inspect.unwrap(f) for f in (os.open,os.stat,os.mkdir,os.link,os.unlink)}<=os.supports_dir_fd or inspect.unwrap(os.listdir) not in os.supports_fd:
        fail('private_posix_descriptor_support_missing')
    if not {inspect.unwrap(f) for f in (os.stat,os.link)}<=getattr(os,'supports_follow_symlinks',set()):
        fail('private_posix_nofollow_support_missing')
    if os.geteuid()!=os.getuid():fail('private_posix_setuid_rejected')
    return importlib.import_module('fcntl')


def leaf(name):
    if type(name) is not str or not name or name in ('.','..') or any(c in name for c in ('/','\\',':','\x00')):
        fail('private_posix_artifact_name')
    return name


def _identity(s):return s.st_dev,s.st_ino
def _version(s):return (_identity(s),s.st_mode,s.st_uid,s.st_nlink,s.st_size,s.st_mtime_ns,s.st_ctime_ns)


class Directory:
    """Pinned ancestry; all leaf operations use the final directory descriptor."""
    def __init__(self,path,*,create=False):
        self.handles=[];self.edges=[];self.closed=False
        try:
            self.fcntl=capabilities();self.uid=os.geteuid()
            if type(create) is not bool:fail('private_posix_create_type')
            if type(path) is not str and type(path) is not PurePosixPath:fail('private_posix_path_type')
            raw=str(path)
            if not raw.startswith('/') or raw.startswith('//') or '\x00' in raw or '..' in raw.split('/'):
                fail('private_posix_absolute_path_required')
            self.path=PurePosixPath(raw)
            if self.path==PurePosixPath('/'):fail('private_posix_root_rejected')
            self.flags=os.O_RDONLY|os.O_DIRECTORY|os.O_CLOEXEC|os.O_NOFOLLOW
            root=os.open('/',self.flags);self.handles.append(root)
            self._directory(root,private=False)
            parts=self.path.parts[1:]
            for i,name in enumerate(parts):
                parent=self.handles[-1]
                if create and i==len(parts)-1:
                    os.mkdir(name,0o700,dir_fd=parent);os.fsync(parent)
                fd=os.open(name,self.flags,dir_fd=parent);self.handles.append(fd)
                self.edges.append((parent,name,fd))
                self._directory(fd,private=i==len(parts)-1)
            self.fd=self.handles[-1];self.check();os.fsync(self.fd)
        except BaseException:self.close();raise

    def _acl(self,fd):
        # Unsupported/unreadable ACL observability is not an implicit exemption.
        names=os.listxattr(fd)
        if any('acl' in name.lower() for name in names):
            fail('private_posix_acl_rejected')

    def _directory(self,fd,*,private):
        s=os.fstat(fd)
        if not stat.S_ISDIR(s.st_mode):fail('private_posix_not_directory')
        mode=stat.S_IMODE(s.st_mode)
        if private:
            if s.st_uid!=self.uid or mode!=0o700:fail('private_posix_directory_permissions')
        elif s.st_uid not in (0,self.uid) or mode&0o7022:
            fail('private_posix_unsafe_ancestor')
        self._acl(fd);self._git(fd)

    def _git(self,fd):
        def exists(name):
            try:os.stat(name,dir_fd=fd,follow_symlinks=False);return True
            except FileNotFoundError:return False
        if exists('.git') or all(exists(n) for n in ('HEAD','objects','refs')):fail('private_posix_git_rejected')

    def check(self):
        if self.closed:fail('private_posix_closed')
        if os.geteuid()!=self.uid or os.getuid()!=self.uid:fail('private_posix_uid_changed')
        for i,fd in enumerate(self.handles):self._directory(fd,private=i==len(self.handles)-1)
        for parent,name,fd in self.edges:
            actual=os.stat(name,dir_fd=parent,follow_symlinks=False)
            if not stat.S_ISDIR(actual.st_mode) or _identity(actual)!=_identity(os.fstat(fd)):
                fail('private_posix_path_changed')

    def _regular(self,fd,name):
        s=os.fstat(fd)
        if (not stat.S_ISREG(s.st_mode) or s.st_uid!=self.uid or s.st_nlink!=1
            or stat.S_IMODE(s.st_mode) not in (0o400,0o600)):
            fail('private_posix_file_permissions')
        self._acl(fd)
        named=os.stat(name,dir_fd=self.fd,follow_symlinks=False)
        if _identity(named)!=_identity(s) or not stat.S_ISREG(named.st_mode):fail('private_posix_file_changed')
        return s

    def _open_read(self,name):
        leaf(name);self.check()
        fd=os.open(name,os.O_RDONLY|os.O_NOFOLLOW|os.O_CLOEXEC|os.O_NONBLOCK,dir_fd=self.fd)
        try:self._regular(fd,name)
        except BaseException:os.close(fd);raise
        return fd

    def read(self,name,maximum=32*1024*1024):
        if type(maximum) is not int or not 0<maximum<=128*1024*1024:fail('private_posix_limit_invalid')
        fd=self._open_read(name)
        try:
            before=self._regular(fd,name)
            if before.st_size>maximum:fail('private_posix_file_limit')
            chunks=[];size=0
            while size<=maximum:
                raw=os.read(fd,min(1024*1024,maximum+1-size))
                if not raw:break
                chunks.append(raw);size+=len(raw)
            if size>maximum:fail('private_posix_file_limit')
            if _version(before)!=_version(self._regular(fd,name)):fail('private_posix_file_changed')
            self.check();return b''.join(chunks)
        finally:os.close(fd)

    def names(self):
        self.check();names=tuple(os.listdir(self.fd));self.check();return names

    def exists(self,name):
        leaf(name);self.check()
        try:os.stat(name,dir_fd=self.fd,follow_symlinks=False);return True
        except FileNotFoundError:return False

    def write_once(self,name,payload):
        """Fsync bytes, atomically link without replacement, then fsync directory."""
        leaf(name)
        if type(payload) is not bytes or len(payload)>128*1024*1024:fail('private_posix_payload_invalid')
        self.check();temporary='.tmp-'+uuid.uuid4().hex;fd=None;created=False
        try:
            fd=os.open(temporary,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW|os.O_CLOEXEC,
                0o600,dir_fd=self.fd);created=True
            self._regular(fd,temporary)
            view=memoryview(payload)
            while view:
                written=os.write(fd,view)
                if written<=0:fail('private_posix_short_write')
                view=view[written:]
            os.fsync(fd);self._regular(fd,temporary);self.check()
            os.link(temporary,name,src_dir_fd=self.fd,dst_dir_fd=self.fd,follow_symlinks=False)
            os.unlink(temporary,dir_fd=self.fd);created=False
            os.fsync(self.fd);self._regular(fd,name);self.check()
        finally:
            if fd is not None:os.close(fd)
            # Only this invocation's exclusively created temporary is removed.
            # A published artifact is never overwritten/deleted, even on failure.
            if created:
                try:os.unlink(temporary,dir_fd=self.fd);os.fsync(self.fd)
                except OSError:pass

    @contextmanager
    def locked(self):
        """Fail busy; no waiting, stale-lock deletion or forced unlock."""
        name='.fpa-checkpoint.lock';self.check();fd=None;locked=False
        try:
            flags=os.O_RDWR|os.O_NOFOLLOW|os.O_CLOEXEC|os.O_NONBLOCK
            try:fd=os.open(name,flags|os.O_CREAT|os.O_EXCL,0o600,dir_fd=self.fd)
            except FileExistsError:fd=os.open(name,flags,dir_fd=self.fd)
            self._regular(fd,name)
            self.fcntl.flock(fd,self.fcntl.LOCK_EX|self.fcntl.LOCK_NB);locked=True
            self.check();yield
            self._regular(fd,name);self.check()
        finally:
            if fd is not None:
                try:
                    if locked:self.fcntl.flock(fd,self.fcntl.LOCK_UN)
                finally:os.close(fd)

    def close(self):
        if self.closed:return
        self.closed=True
        for fd in reversed(self.handles):os.close(fd)
        self.handles=[]

    def __enter__(self):return self
    def __exit__(self,*args):self.close()

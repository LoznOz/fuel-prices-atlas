"""PROPOSAL: metadata-only inventory. Owner review required before operational use.

Standard library only. Never opens a regular file, imports HA/provider code,
contacts a service or writes anything. Output contains no discovered names.
Local native filesystems only; SMB cannot prove server-side link safety.
"""
import argparse
from contextlib import ExitStack
import json
import os
from pathlib import Path
import re
import stat

NAMESPACES = tuple((provider, kind, name) for provider, kind, name in (
    *((p, 'routine', f'fuel_prices_au_routine_v1/{p}') for p in ('NSW','QLD','VIC','WA','NT')),
    ('NSW','legacy','fuel_prices_au_private/NSW'),
    ('QLD','legacy','fuel_prices_au_private/QLD'),
    ('VIC','managed','fuel_prices_au_private_managed_v1/VIC')))
LIMIT = 200000
DAY = re.compile(r'\d{4}-\d{2}-\d{2}\Z')
BODY = re.compile(r'body-[0-9a-f]{64}\.(bin|json)\Z')
EVENT = re.compile(r'e-\d{9}\.json\Z')
LEGACY = re.compile(r'[qs]-\d{8}\.json\Z')
CONTROL = re.compile(r'(origin|grant|budget|manifest|preflight)\.json|\.(family|fpa-checkpoint|routine)\.lock|\.tmp-[0-9a-f]{32}')

class Unsafe(Exception):
    """Only static reason codes are exposed; exception paths never leave process."""

def safe_stat(value, directory=False):
    if stat.S_ISLNK(value.st_mode) or getattr(value,'st_file_attributes',0) & 0x400:
        raise Unsafe('link_or_reparse')
    if directory:
        if not stat.S_ISDIR(value.st_mode):raise Unsafe('not_directory')
    elif not stat.S_ISREG(value.st_mode) or value.st_nlink != 1:
        raise Unsafe('special_or_hardlinked_file')

def identity(value):return value.st_dev,value.st_ino
def generation(value):return identity(value),value.st_mtime_ns,value.st_ctime_ns

class Directory:
    """Pinned ancestors: POSIX no-follow descriptors, Windows no-delete handles."""
    def __init__(self,path,parent=None,name=None):
        self.path=path;self.fd=None;self.handle=None;self.parent=parent;self.name=name
        if os.name=='nt':
            import ctypes
            from ctypes import wintypes as w
            self.kernel=ctypes.WinDLL('kernel32',use_last_error=True)
            create=self.kernel.CreateFileW
            create.argtypes=[w.LPCWSTR,w.DWORD,w.DWORD,w.LPVOID,w.DWORD,w.DWORD,w.HANDLE]
            create.restype=w.HANDLE
            close=self.kernel.CloseHandle;close.argtypes=[w.HANDLE];close.restype=w.BOOL
            # LIST_DIRECTORY + READ_ATTRIBUTES, never regular-file content.
            # Attribute-only handles do not enforce all Windows sharing checks.
            # Share READ/WRITE but not DELETE; open a reparse itself.
            h=create(str(path),0x81,3,None,3,0x02200000,None)
            if h==w.HANDLE(-1).value:raise ctypes.WinError(ctypes.get_last_error())
            self.handle=h
        else:
            if not hasattr(os,'O_NOFOLLOW'):raise Unsafe('nofollow_unavailable')
            self.fd=os.open(name if parent else str(path),os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW,
                dir_fd=parent.fd if parent else None)
        try:
            current=self.info();safe_stat(current,True)
            # An opened descriptor must still name the same entry.
            named=os.stat(name,dir_fd=parent.fd,follow_symlinks=False) if parent and self.fd is not None else os.lstat(path)
            safe_stat(named,True)
            if identity(current)!=identity(named):raise Unsafe('directory_replaced')
            self.before=generation(current)
        except BaseException:
            self.close();raise
    def info(self):return os.fstat(self.fd) if self.fd is not None else os.lstat(self.path)
    def close(self):
        if self.fd is not None:os.close(self.fd);self.fd=None
        if self.handle is not None:self.kernel.CloseHandle(self.handle);self.handle=None
    def __enter__(self):return self
    def __exit__(self,*exc):self.close()
    def child(self,name):return Directory(self.path/name,self,name)
    def entries(self):return os.scandir(self.fd if self.fd is not None else self.path)
    def entry_info(self,name):
        # Windows DirEntry.stat may report zero for st_nlink/st_ino: request
        # real link metadata rather than treating those placeholders as facts.
        return os.stat(name,dir_fd=self.fd,follow_symlinks=False) if self.fd is not None else os.lstat(self.path/name)
    def changed(self):
        # Never re-walk a possibly replaced POSIX ancestor by absolute path.
        named=(os.stat(self.name,dir_fd=self.parent.fd,follow_symlinks=False)
            if self.parent and self.fd is not None else os.lstat(self.path))
        return generation(self.info())!=self.before or identity(named)!=self.before[0]

def validate_root(raw):
    if not isinstance(raw,str) or not raw or any(c in raw for c in '*?\x00'):
        raise Unsafe('unsafe_root')
    path=Path(raw)
    if not path.is_absolute() or '..' in path.parts or path.name=='.storage' or path==Path(path.anchor):
        raise Unsafe('unsafe_root')
    if os.name=='nt':
        import ctypes
        from ctypes import wintypes as w
        drive=ctypes.WinDLL('kernel32',use_last_error=True).GetDriveTypeW
        drive.argtypes=[w.LPCWSTR];drive.restype=w.UINT
        if str(path).startswith(('\\\\','//')) or ':' in str(path)[2:] or drive(path.anchor)!=3:
            raise Unsafe('native_fixed_disk_required')
    return path

def inventory(raw):
    result={'proposal':'FPA-STARTUP-03; owner review required','complete':False,
        'scope':'allowlisted metadata only; logical sizes; no payload validation or atomic snapshot',
        'unavailable':['station_counts','observation_counts','accepted_pending_cohorts',
            'identity_history','journal_payload_events','physical_allocated_bytes'],
        'namespaces':[]}
    try:
        path=validate_root(raw)
        with ExitStack() as stack:
            # Pin every ancestor before touching a fixed FPA namespace.
            root=stack.enter_context(Directory(Path(path.anchor)))
            for part in path.parts[1:]:root=stack.enter_context(root.child(part))
            try:storage=stack.enter_context(root.child('.storage'))
            except FileNotFoundError:
                result['status']='storage_absent';return result
            for provider,kind,namespace in NAMESPACES:
                row={'provider':provider,'kind':kind,'status':'complete','files':0,'logical_bytes':0,
                    'body_files':0,'journal_files':0,'shards':0,'control_files':0,'unknown_entries':0}
                result['namespaces'].append(row)
                try:
                    with ExitStack() as local:
                        directory=storage
                        for part in namespace.split('/'):directory=local.enter_context(directory.child(part))
                        visited=[directory];pending=[(directory,False)];remaining=LIMIT
                        while pending:
                            current,shard=pending.pop()
                            with current.entries() as entries:
                                for entry in entries:
                                    remaining-=1
                                    if remaining<0:raise Unsafe('entry_limit')
                                    info=current.entry_info(entry.name)
                                    if stat.S_ISDIR(info.st_mode) and not shard and DAY.fullmatch(entry.name):
                                        safe_stat(info,True)
                                        child=local.enter_context(current.child(entry.name))
                                        visited.append(child);pending.append((child,True));row['shards']+=1
                                        continue
                                    safe_stat(info)
                                    category=('body_files' if BODY.fullmatch(entry.name) and not shard else
                                        'journal_files' if (EVENT.fullmatch(entry.name) and shard) or LEGACY.fullmatch(entry.name) else
                                        'control_files' if CONTROL.fullmatch(entry.name) and not shard else None)
                                    if category is None:
                                        row['unknown_entries']+=1;row['status']='incomplete_unknown_entries';continue
                                    row['files']+=1;row['logical_bytes']+=info.st_size;row[category]+=1
                            if current.changed():raise Unsafe('directory_changed')
                        if any(d.changed() for d in visited):raise Unsafe('directory_changed')
                except FileNotFoundError:row['status']='absent_or_changed'
                except Unsafe as exc:row['status']=str(exc)
                except OSError:row['status']='unavailable_or_changed'
            if storage.changed() or root.changed():raise Unsafe('directory_changed')
            result['complete']=all(r['status']=='complete' for r in result['namespaces'])
            result['status']='complete' if result['complete'] else 'incomplete'
    except Unsafe as exc:result['status']=str(exc)
    except OSError:result['status']='unavailable_or_changed'
    return result

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config-root',required=True)
    args=parser.parse_args()
    result=inventory(args.config_root)
    print(json.dumps(result,sort_keys=True,indent=2))
    return 0 if result['complete'] else 2

if __name__=='__main__':raise SystemExit(main())

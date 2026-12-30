"""Bounded, read-only metadata for loaded routine provider directories.

This is deliberately not an FPA total. Never read source bodies, reveal paths
or include HA Recorder. Caller holds the routine host lock while this runs.
"""
from datetime import UTC, datetime
import os
import re
import stat
import time

_BODY = re.compile(r'body-[0-9a-f]{64}\.bin\Z')
MAX_ENTRIES = 512
MAX_SECONDS = 0.25


def measure(stores, *, max_entries=MAX_ENTRIES, max_seconds=MAX_SECONDS):
    started=time.monotonic();remaining=max_entries;results=[]
    for provider,store in sorted(stores.items()):
        row={'provider':provider,'coverage':'unavailable','files':0,'logical_bytes':0,'allocated_bytes':None,
             'other_files':0,'other_logical_bytes':0,'other_allocated_bytes':None}
        results.append(row)
        if remaining<=0 or time.monotonic()-started>=max_seconds:
            row['coverage']='not_measured';continue
        # POSIX private directories have a pinned descriptor. Avoid following a
        # replaced root or any symlink; Windows currently reports unavailable.
        directory=getattr(getattr(store,'io',None),'directory',None)
        fd=getattr(directory,'fd',None)
        if os.name!='posix' or type(fd) is not int:continue
        complete=True;allocated=0;other_allocated=0;opened=False;scan_fd=None
        try:
            # A separately opened description avoids changing the persistent
            # directory handle's enumeration position on repeated scans.
            scan_fd=os.open('.',os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW,dir_fd=fd)
            with os.scandir(scan_fd) as entries:
                opened=True
                for entry in entries:
                    if remaining<=0 or time.monotonic()-started>=max_seconds:
                        complete=False;break
                    remaining-=1
                    try:info=entry.stat(follow_symlinks=False)
                    except OSError:
                        complete=False;continue
                    if stat.S_ISDIR(info.st_mode):continue  # Nested files are excluded.
                    if not stat.S_ISREG(info.st_mode) or info.st_nlink!=1:
                        complete=False;continue
                    blocks=getattr(info,'st_blocks',None)
                    if _BODY.fullmatch(entry.name):
                        row['files']+=1;row['logical_bytes']+=info.st_size
                        if type(blocks) is not int or blocks<0:allocated=None
                        elif allocated is not None:allocated+=blocks*512
                    else:
                        row['other_files']+=1;row['other_logical_bytes']+=info.st_size
                        if type(blocks) is not int or blocks<0:other_allocated=None
                        elif other_allocated is not None:other_allocated+=blocks*512
        except OSError:
            complete=False
        finally:
            if scan_fd is not None:os.close(scan_fd)
        row['coverage']='complete' if complete else 'partial' if opened else 'unavailable'
        row['allocated_bytes']=allocated if opened else None
        row['other_allocated_bytes']=other_allocated if opened else None
    return {'measured_at':datetime.now(UTC).isoformat(),'providers':results,
        'scope':'Top-level routine provider files in loaded provider stores only',
        'excludes':'Other FPA files, nested journals, HA storage, backups and Home Assistant Recorder'}

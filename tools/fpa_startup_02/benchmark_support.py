"""Fresh registered synthetic benchmark paths and separately labelled resources."""
import json
import os
from pathlib import Path
import re

ROOT=Path(__file__).resolve().parents[2]
def fresh_leaf(value,prefix):
    from tools.housekeeping.workspace import ancestors
    path=Path(value).absolute()
    project=ROOT.parent.parent if ROOT.parent.name=='.worktrees' else ROOT
    base=project.parent/'FPA_Dev_Scratch'
    if path.exists() or not path.name.startswith(prefix):raise ValueError('fresh benchmark leaf required')
    if path.parent.parent!=base/'test' or not re.fullmatch('[0-9a-f]{32}',path.parent.name):
        raise ValueError('task-registered synthetic test location required')
    ancestors(path.parent,reject_git=True)
    registration=base/'_control'/(path.parent.name+'.registration.json')
    if not registration.is_file():raise ValueError('test scratch registration missing')
    path.mkdir()
    return path

def process_metrics():
    if os.name=='nt':
        import ctypes as c
        from ctypes import wintypes as w
        class Memory(c.Structure):
            _fields_=[('cb',w.DWORD),('faults',w.DWORD)]+[(name,c.c_size_t) for name in
                ('peak','rss','quota_peak_paged','quota_paged','quota_peak_nonpaged','quota_nonpaged','commit','peak_commit')]
        value=Memory();value.cb=c.sizeof(value)
        function=c.windll.psapi.GetProcessMemoryInfo
        function.argtypes=[w.HANDLE,c.POINTER(Memory),w.DWORD]
        if not function(w.HANDLE(-1),c.byref(value),value.cb):raise c.WinError()
        return dict(rss_bytes=value.rss,peak_rss_bytes=value.peak,private_commit_bytes=value.commit,
                    physical_io=None,physical_io_reason='not independently available from this Windows process probe')
    status={}
    for line in Path('/proc/self/status').read_text().splitlines():
        if ':' in line:
            key,value=line.split(':',1)
            if key in ('VmRSS','VmHWM'):status[key]=int(value.split()[0])*1024
    io={key:int(value) for key,value in (line.split(':',1) for line in Path('/proc/self/io').read_text().splitlines())}
    return dict(rss_bytes=status.get('VmRSS'),peak_rss_bytes=status.get('VmHWM'),
                physical_io={key:io.get(key) for key in ('read_bytes','write_bytes','cancelled_write_bytes')})

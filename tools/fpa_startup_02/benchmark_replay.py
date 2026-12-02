"""File-backed, synthetic replay comparison; never accepts an operational path."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import statistics
import sys
import time
import tracemalloc
from types import SimpleNamespace

ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
sys.dont_write_bytecode=True
# No HA bootstrap or transport is needed for storage primitives.
import types
package=types.ModuleType('custom_components.fuel_prices_atlas');package.__path__=[str(ROOT/'custom_components/fuel_prices_atlas')]
sys.modules[package.__name__]=package
from custom_components.fuel_prices_atlas import routine_storage as r
from tools.fpa_vic_station_drift.disk_fixture import DiskDirectory
from tools.fpa_startup_02.benchmark_support import fresh_leaf

parser=argparse.ArgumentParser();parser.add_argument('--scratch',type=Path,required=True)
parser.add_argument('--counts',type=int,nargs='+',default=[100,1000,10000]);args=parser.parse_args()
base=fresh_leaf(args.scratch,'replay-benchmark');metrics=Counter()
class Directory(DiskDirectory):
    def __init__(self,*a,**kw):metrics['directory_open']+=1;super().__init__(*a,**kw)
    def names(self):metrics['enumerations']+=1;return super().names()
    def read(self,name):
        raw=super().read(name);metrics['reads']+=1;metrics['bytes']+=len(raw)
        if name.startswith('e-'):metrics['event_reads']+=1
        return raw
    def close(self):metrics['directory_close']+=1;super().close()
r.PrivateDirectory=Directory
def open_store(path,**kw):return r.Store(path,'VIC','synthetic-account','synthetic-connection',64,**kw)
results=[]
for count in args.counts:
    path=base/str(count);store=open_store(path,create=True);store.close()
    day=path/'2026-11-26';day.mkdir();previous=None
    for n in range(count):
        raw=r.encode(dict(schema='fpa.routine.event.v1',previous=previous,
                          payload=dict(kind='resume',at='2026-11-26T00:00:00+00:00')))
        (day/f'e-{n+1:09d}.json').write_bytes(raw);previous=r.digest(raw)
    def inventory():
        return hashlib.sha256(b''.join(p.read_bytes() for p in sorted(path.rglob('*')) if p.is_file())).hexdigest()
    before=inventory();samples={}
    for mode in ('baseline','candidate'):
        runs=[]
        for sample in range(3):
            metrics.clear();cpu=time.process_time();start=time.perf_counter();captured=[]
            if mode=='baseline':
                store=open_store(path);state=store.state()
            else:
                store=open_store(path,_initial_load=lambda s,state:captured.append(state));state=captured[0]
            store.close();elapsed=time.perf_counter()-start;cpu=time.process_time()-cpu
            assert len(state['events'])==count
            runs.append(dict(wall_seconds=elapsed,cpu_seconds=cpu,logical_io=dict(metrics)))
            if mode=='baseline':expected=state
            else:assert state==expected
        samples[mode]=runs
    allocations={}
    for mode in ('baseline','candidate'):
        tracemalloc.start();captured=[]
        if mode=='baseline':
            store=open_store(path);state=store.state()
        else:
            store=open_store(path,_initial_load=lambda s,state:captured.append(state));state=captured[0]
        current,peak=tracemalloc.get_traced_memory();tracemalloc.stop();store.close()
        allocations[mode]=dict(current_python_bytes=current,peak_python_bytes=peak)
    assert before==inventory()
    results.append(dict(events=count,originals_unchanged=True,output_equivalent=True,samples=samples,
                        untimed_python_allocation_pass=allocations))
print(json.dumps(dict(scope='Windows file-backed directory seam; logical API operation counts, not native Linux security/syscalls or physical disk reads; filesystem warm, first observed run labelled not cold cache',
                     physical_io=None,results=results),indent=2))

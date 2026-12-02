"""Offline, memory-only restoration profile; no runtime corrections or HA data.

Reuses the authored VIC fixture via AST extraction, avoiding test/HA startup.
Run with Python 3.14 -B from the checkout. Output is retained evidence, not scratch.
"""
import ast
import asyncio  # Load ssl's socket subclass before installing the offline guard.
import cProfile
import argparse
import ctypes
from ctypes import wintypes
from datetime import UTC, datetime
from dataclasses import asdict
import hashlib
import json
import os
from pathlib import Path
import pstats
import socket
import sys
import time
import types
import zipfile

ROOT = Path(os.environ.get('FPA_PROFILE_SOURCE_ROOT',Path(__file__).resolve().parents[2]))
sys.path.insert(0,str(ROOT))
sys.dont_write_bytecode = True
def blocked(*args, **kwargs):
    raise RuntimeError('offline profile: network disabled')
socket.socket = blocked
socket.create_connection = blocked
package = types.ModuleType('custom_components.fuel_prices_atlas')
package.__path__ = [str(ROOT / 'custom_components/fuel_prices_atlas')]
sys.modules[package.__name__] = package
from custom_components.fuel_prices_atlas import provider_snapshots as sources, vic_beta

fixture = ROOT / 'tools/fpa_vic_01_investigation/test_brand_conflict.py'
tree = ast.parse(fixture.read_text())
function = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == 'documents')
from copy import deepcopy
scope = dict(deepcopy=deepcopy, json=json, sources=sources, NOW=datetime(2026,11,26,tzinfo=UTC))
exec(compile(ast.Module(body=[function],type_ignores=[]),str(fixture),'exec'),scope)

def restore(documents):
    # Exact VIC load computation: restored immutable documents, first structural
    # validation, then canonical admission. Filesystem/receipt/replay checks are
    # deliberately excluded, not bypassed in production.
    restored = tuple(sources.Document(d.body, sources.Envelope.restore(d.envelope.public())) for d in documents)
    for d in restored:
        vic_beta.document(d)
    return vic_beta.admit(restored)

# The real Store.load_cache opens the same synchronous scope. The historical
# source lacks it, so preserve baseline reproduction without an import shim.
if hasattr(sources,'validation'):restore=sources.validation.generation(restore)

class Memory(ctypes.Structure):
    _fields_=[('cb',wintypes.DWORD),('PageFaultCount',wintypes.DWORD)]+[(n,ctypes.c_size_t) for n in
        ('PeakWorkingSetSize','WorkingSetSize','QuotaPeakPagedPoolUsage','QuotaPagedPoolUsage',
         'QuotaPeakNonPagedPoolUsage','QuotaNonPagedPoolUsage','PagefileUsage','PeakPagefileUsage')]

def memory():
    value=Memory();value.cb=ctypes.sizeof(value)
    handle=ctypes.windll.kernel32.GetCurrentProcess
    handle.restype=wintypes.HANDLE
    query=ctypes.windll.psapi.GetProcessMemoryInfo
    query.argtypes=[wintypes.HANDLE,ctypes.POINTER(Memory),wintypes.DWORD]
    if not query(handle(),ctypes.byref(value),value.cb):raise ctypes.WinError()
    return dict(working_set_bytes=value.WorkingSetSize,peak_working_set_bytes=value.PeakWorkingSetSize,
                private_commit_bytes=value.PagefileUsage)

parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('archive',nargs='?',type=Path)
parser.add_argument('--counts',nargs='+',type=int,default=[256,2048])
parser.add_argument('--revision',default='startupdiag1 baseline')
parser.add_argument('--equivalence-only',action='store_true')
args=parser.parse_args()
result = dict(source=args.revision, python=sys.version, fixture_sha256=hashlib.sha256(fixture.read_bytes()).hexdigest(),
              scope='synthetic VIC restore computation only; no disk/journal/compliance replay or HAOS throughput claim', profiles=[])
for count in args.counts:
    documents = scope['documents'](count)
    before=memory();cpu=time.process_time()
    begin = time.perf_counter()
    snapshot = restore(documents)
    elapsed = time.perf_counter()-begin
    cpu=time.process_time()-cpu;after=memory()
    assert len(snapshot.rows) == count
    if args.equivalence_only:
        encoded=json.dumps(asdict(snapshot),default=repr,sort_keys=True,separators=(',',':')).encode()
        result['profiles'].append(dict(stations=count,observations=len(snapshot.rows),
            output_sha256=hashlib.sha256(encoded).hexdigest()))
        continue
    profile = cProfile.Profile()
    snapshot = profile.runcall(restore,documents)
    stats = pstats.Stats(profile)
    rows=[]
    for (file,line,name),(primitive,calls,own,cumulative,callers) in stats.stats.items():
        if str(ROOT) in file:
            rows.append(dict(file=str(Path(file).relative_to(ROOT)),line=line,name=name,calls=calls,
                             own_seconds=round(own,6),cumulative_seconds=round(cumulative,6)))
    result['profiles'].append(dict(stations=count, observations=len(snapshot.rows),
        body_bytes=sum(len(d.body) for d in documents),unprofiled_seconds=round(elapsed,6),
        cpu_seconds=round(cpu,6),memory_before=before,memory_after=after,
        profiled_seconds=round(stats.total_tt,6),
        functions=sorted(rows,key=lambda r:r['cumulative_seconds'],reverse=True)[:70]))

if args.archive:
    archive=args.archive
    result['archive_sha256']=hashlib.sha256(archive.read_bytes()).hexdigest()
    events={};samples=[];outcomes=[]
    with zipfile.ZipFile(archive) as z:
        for line in z.read(z.namelist()[0]).decode().splitlines():
            marker='FPA startup diagnostic '
            if marker not in line:continue
            value=ast.literal_eval(line.split(marker,1)[1])
            facts=value.get('facts',value.get('remaining',{}))
            for event in facts.get('recent',[]):
                events[event['id'],event['event']]=event
            for active in facts.get('active',[]):
                if 'worker_frames' in active:samples.append(active['worker_frames'])
            if value.get('event')=='outcome':outcomes.append(value['outcome_record'])
    result['physical']=dict(completions=[v for v in events.values() if v['event']=='end' and v['stage'] in
        ('routine_provider_restore','routine_load','routine_restore','component','component_setup','executor')],
        outcomes=outcomes,worker_samples=samples)
print(json.dumps(result,indent=2))

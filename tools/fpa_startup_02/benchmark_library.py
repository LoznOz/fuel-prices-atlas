"""Fresh-process real VIC computation against a separately pinned library tree."""
import argparse
import ast
from dataclasses import asdict
from datetime import datetime
import hashlib
import json
from pathlib import Path
import sys
import subprocess
import time
import types

ROOT=Path(__file__).resolve().parents[2]
parser=argparse.ArgumentParser();parser.add_argument('--library',type=Path)
parser.add_argument('--stations',type=int,default=512);parser.add_argument('--fuels',type=int,default=4)
parser.add_argument('--baseline-ref',help='Reproduce _atom from the exact local Atlas baseline ref')
args=parser.parse_args()
if args.library:
    package=types.ModuleType('custom_components.fuel_prices_atlas._vendor.fuelpricesau')
    package.__path__=[str(args.library.resolve())]
    sys.modules[package.__name__]=package
recipe=ROOT/'tools/fpa_dev73/profile_restore.py'
ns={'__file__':str(recipe),'__name__':'startup02_profile_helpers'}
exec(compile(recipe.read_text().split('parser=argparse.ArgumentParser',1)[0],str(recipe),'exec'),ns)
s=ns['sources'];docs=list(ns['scope']['documents'](args.stations))
from tools.fpa_startup_02.benchmark_support import process_metrics
if args.baseline_ref:
    raw=subprocess.check_output(['git','show',args.baseline_ref+':custom_components/fuel_prices_atlas/_vendor/fuelpricesau/_validation_context.py'],cwd=ROOT)
    function=next(n for n in ast.parse(raw).body if isinstance(n,ast.FunctionDef) and n.name=='_atom')
    exec(compile(ast.Module(body=[function],type_ignores=[]),'baseline_atom','exec'),s.validation.__dict__)
mapping=s.vic.MAPPINGS[:args.fuels]
assert len(mapping)==args.fuels and args.fuels>0
for i,doc in enumerate(docs):
    value=json.loads(doc.body)
    if doc.envelope.operation=='types':value={'fuelTypes':[dict(id=code,name=name) for code,name,_ in mapping]}
    if doc.envelope.operation=='prices':
        for index,row in enumerate(value['fuelPriceDetails']):
            # Authored variable fuel range, bounded by connector's documented map.
            row['fuelPrices']=[dict(fuelType=code,price=159.9+j,isAvailable=True,
                                   updatedAt='2026-11-23T00:00:00Z') for j,(code,_,_) in enumerate(mapping[:1+index%args.fuels])]
    raw=json.dumps(value).encode()
    docs[i]=s.Document(raw,s.Envelope('VIC',doc.envelope.operation,s.sha(raw),doc.envelope.started,doc.envelope.finished,doc.envelope.evidence))
before=process_metrics();cpu=time.process_time();start=time.perf_counter()
snapshot=ns['restore'](tuple(docs));elapsed=time.perf_counter()-start;cpu=time.process_time()-cpu
after=process_metrics()
expected=sum(1+i%args.fuels for i in range(args.stations));assert len(snapshot.rows)==expected
encoded=json.dumps(asdict(snapshot),default=repr,sort_keys=True,separators=(',',':')).encode()
print(json.dumps(dict(stations=args.stations,observations=expected,fuels=args.fuels,
                     body_bytes=sum(len(d.body) for d in docs),elapsed_seconds=elapsed,cpu_seconds=cpu,
                     output_sha256=hashlib.sha256(encoded).hexdigest(),memory_before=before,
                     memory_after=after,library=str(args.library) if args.library else 'vendored',baseline_ref=args.baseline_ref,
                     scope='authored variable-fuel VIC source, compute only; full output hash; no HAOS, disk replay or provider requests')))

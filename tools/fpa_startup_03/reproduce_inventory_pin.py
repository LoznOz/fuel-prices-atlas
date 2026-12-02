"""Run the permanent replacement test against original or corrected handle flags.

Synthetic paths only through the existing test fixture. No operational argument.
The original is reconstructed in memory; the proposed utility file stays intact.
"""
import argparse
import runpy
from pathlib import Path
import sys
import types

ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
parser=argparse.ArgumentParser();parser.add_argument('--variant',choices=['attributes','corrected'],required=True)
args,remaining=parser.parse_known_args()
from tools.fpa_startup_03 import inventory_proposed as current
if args.variant=='attributes':
    source=Path(current.__file__).read_text()
    assert source.count('h=create(str(path),0x81,3,None,3,0x02200000,None)')==1
    source=source.replace('h=create(str(path),0x81,3,None,3,0x02200000,None)',
        'h=create(str(path),0x80,3,None,3,0x02200000,None)')
    old=types.ModuleType(current.__name__);old.__file__=current.__file__
    exec(compile(source,current.__file__+' [original attribute-only assumption]','exec'),old.__dict__)
    sys.modules[current.__name__]=old
    setattr(sys.modules['tools.fpa_startup_03'],'inventory_proposed',old)
sys.argv=[str(ROOT/'tools/fpa_startup_02/run_offline.py'),'-q',
    'tools/fpa_startup_03/test_inventory_proposed.py::test_live_directory_pin_prevents_windows_replacement_or_detects_posix_replacement',*remaining]
runpy.run_path(str(ROOT/'tools/fpa_startup_02/run_offline.py'),run_name='__main__')

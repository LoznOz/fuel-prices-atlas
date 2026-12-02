"""Offline regression entry point; all external socket connections are rejected."""
import asyncio
import ipaddress
import os
from pathlib import Path
import socket
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.dont_write_bytecode=True
sys.path.insert(0,str(ROOT))
for path in sorted((ROOT/'tools').iterdir()):
    if path.is_dir():sys.path.append(str(path))
if os.environ.get('FPA_LIBRARY_SOURCE'):
    sys.path.insert(0,str(Path(os.environ['FPA_LIBRARY_SOURCE']).resolve()))
else:
    # Historical top-level src in Atlas is retained evidence, not shared-source
    # authority. Integration regressions use its exact approved vendored library.
    sys.path.insert(0,str(ROOT/'custom_components/fuel_prices_atlas/_vendor'))

connect=socket.socket.connect
connect_ex=socket.socket.connect_ex
getaddrinfo=socket.getaddrinfo
def local(address):
    if isinstance(address,str):return True  # Local AF_UNIX address.
    host=address[0]
    if host=='localhost':return True
    try:return ipaddress.ip_address(host).is_loopback
    except ValueError:return False
def guarded_connect(self,address):
    if not local(address):raise OSError('FPA offline tests: external network disabled')
    return connect(self,address)
def guarded_connect_ex(self,address):
    if not local(address):raise OSError('FPA offline tests: external network disabled')
    return connect_ex(self,address)
def guarded_dns(host,*args,**kwargs):
    if host is not None and not local((host,0)):raise OSError('FPA offline tests: external DNS disabled')
    return getaddrinfo(host,*args,**kwargs)
socket.socket.connect=guarded_connect
socket.socket.connect_ex=guarded_connect_ex
socket.getaddrinfo=guarded_dns
os.environ['PYTEST_DISABLE_PLUGIN_AUTOLOAD']='1'
if os.environ.get('FPA_ATOM_BASELINE'):
    import ast
    import subprocess
    from fuelpricesau import _validation_context as validation
    raw=subprocess.check_output(['git','show',os.environ['FPA_ATOM_BASELINE']+
        ':custom_components/fuel_prices_atlas/_vendor/fuelpricesau/_validation_context.py'],cwd=ROOT)
    function=next(n for n in ast.parse(raw).body if isinstance(n,ast.FunctionDef) and n.name=='_atom')
    exec(compile(ast.Module(body=[function],type_ignores=[]),'baseline_atom','exec'),validation.__dict__)
import pytest
plugins=[]
if os.environ.get('FPA_GATE_OBSERVATIONS'):
    from tools.engineering.receipt_plugin import ReceiptPlugin
    plugins=[ReceiptPlugin(os.environ['FPA_GATE_OBSERVATIONS'],os.environ['FPA_GATE_CODE_SHA256'],ROOT)]
raise SystemExit(pytest.main(['-p','pytest_asyncio.plugin','-p','no:cacheprovider',
                             '--assert=plain','-o','pythonpath=',*sys.argv[1:]],plugins=plugins))

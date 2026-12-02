"""Fresh isolated standalone import acceptance, never an Atlas/HA fallback.

Imports source only; no installation, build, provider, socket or child process
inside the worker. Every intended source module is discovered rather than an
allow-list of formerly failing adapters. Output contains paths/hashes, not inputs.
"""
import argparse
import ast
import hashlib
import importlib
import importlib.abc
import json
import platform
from pathlib import Path
import subprocess
import sys

PACKAGES=('fuelpricesau','nsw_tas_fuel')

def inventory(source):
    source=Path(source).resolve();modules={};violations=[]
    for package in PACKAGES:
        folder=source/package
        if not (folder/'__init__.py').is_file():
            violations.append({'module':package,'reason':'required_package_missing'});continue
        for path in sorted(folder.rglob('*')):
            if path.is_symlink() or path.is_junction():raise ValueError('linked_source_refused')
            if path.suffix!='.py' or '__pycache__' in path.parts:continue
            relative=path.relative_to(source).with_suffix('');parts=list(relative.parts)
            if parts[-1]=='__init__':parts.pop()
            name='.'.join(parts);modules[name]=path
            depth=len(parts) if path.name=='__init__.py' else len(parts)-1
            try:tree=ast.parse(path.read_bytes(),filename=path.name)
            except SyntaxError:
                violations.append({'module':name,'reason':'invalid_python'});continue
            for node in ast.walk(tree):
                if isinstance(node,ast.ImportFrom):
                    if node.level>depth:violations.append({'module':name,'reason':'relative_import_escapes_package'})
                    names=[node.module or '']
                elif isinstance(node,ast.Import):names=[alias.name for alias in node.names]
                else:continue
                if any(n.split('.')[0] in ('custom_components','homeassistant') for n in names):
                    violations.append({'module':name,'reason':'integration_namespace_dependency'})
    return modules,violations

class NoIntegration(importlib.abc.MetaPathFinder):
    def find_spec(self,fullname,path=None,target=None):
        if fullname.split('.')[0] in ('custom_components','homeassistant'):
            raise ImportError('standalone_integration_namespace_forbidden')

def worker(source):
    source=Path(source).resolve();modules,violations=inventory(source)
    if any(name.split('.')[0] in PACKAGES for name in sys.modules):raise RuntimeError('preloaded_standalone_source')
    # CPython's Windows platform probe executes the fixed local `ver` command.
    # Warm only that stdlib cache before source import; arbitrary source child
    # processes remain forbidden, and no third-party dependency is pre-imported.
    platform.system()
    sys.path.insert(0,str(source));sys.meta_path.insert(0,NoIntegration())
    denied=[];denied_frames=[]
    def guard(event,args):
        # aiohttp inspects the local host name during import. This is not DNS or
        # network dispatch; never emit the returned machine name in evidence.
        if event.startswith('socket.') and event not in ('socket.__new__','socket.gethostname'):
            denied.append(event);raise RuntimeError('offline_import_socket_denied')
        if event in ('subprocess.Popen','os.system','os.exec','os.posix_spawn'):
            denied.append(event)
            frame=sys._getframe();stack=[]
            while frame and len(stack)<12:
                stack.append(Path(frame.f_code.co_filename).name+':'+frame.f_code.co_name);frame=frame.f_back
            denied_frames.append(stack);raise RuntimeError('offline_import_process_denied')
    sys.addaudithook(guard);rows=[]
    for name,path in modules.items():
        try:
            module=importlib.import_module(name);actual=Path(module.__file__).resolve()
            if actual!=path.resolve():raise ImportError('wrong_authoritative_import_source')
            rows.append({'module':name,'status':'PASS','path':str(actual),
                'sha256':hashlib.sha256(actual.read_bytes()).hexdigest()})
        except Exception as error:rows.append({'module':name,'status':'FAIL','exception':type(error).__name__})
    # Include transitive own modules: a foreign dependency cannot hide behind a
    # correct adapter __file__ or an already imported global namespace alias.
    for name,module in tuple(sys.modules.items()):
        if name.split('.')[0] not in PACKAGES:continue
        actual=Path(getattr(module,'__file__','')).resolve()
        if name not in modules or actual!=modules[name].resolve():
            violations.append({'module':name,'reason':'unexpected_import_source'})
    return {'status':'PASS' if rows and not violations and not denied and all(r['status']=='PASS' for r in rows) else 'FAIL',
        'isolated':bool(sys.flags.isolated),'source_root':str(source),'modules':rows,'violations':violations,
        'denied_events':sorted(set(denied)),'denied_code_frames':denied_frames[:3]}

def audit(source):
    command=[sys.executable,'-I','-B',str(Path(__file__).resolve()),'--worker','--source',str(Path(source).resolve())]
    result=subprocess.run(command,text=True,capture_output=True,timeout=120)
    if result.returncode:raise RuntimeError('isolated_import_worker_failed')
    report=json.loads(result.stdout)
    if report.get('isolated') is not True:raise RuntimeError('import_worker_not_isolated')
    return report

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--source',type=Path,required=True)
    parser.add_argument('--output',type=Path);parser.add_argument('--worker',action='store_true');args=parser.parse_args()
    result=worker(args.source) if args.worker else audit(args.source)
    if args.output:args.output.write_text(json.dumps(result,indent=2),encoding='utf-8')
    print(json.dumps(result));return 0 if args.worker or result['status']=='PASS' else 2

if __name__=='__main__':raise SystemExit(main())

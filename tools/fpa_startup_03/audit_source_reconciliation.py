"""Read-only local Git inventory; no reconciliation, release gate or mutation."""
import ast
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

ROOT=Path(__file__).resolve().parents[2]
LIB=ROOT.parent/'fpa-startup-03-library'

def git(repository,*args):return subprocess.check_output(['git','-C',str(repository),*args])

def symbols(raw):
    tree=ast.parse(raw);result={}
    for node in tree.body:
        if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)) and not node.name.startswith('_'):
            names=[]
            if isinstance(node,ast.ClassDef):
                names=[c.name for c in node.body if isinstance(c,(ast.FunctionDef,ast.AsyncFunctionDef)) and not c.name.startswith('_')]
                names += [c.target.id for c in node.body if isinstance(c,ast.AnnAssign) and isinstance(c.target,ast.Name)]
                names += [t.id for c in node.body if isinstance(c,ast.Assign) for t in c.targets if isinstance(t,ast.Name) and not t.id.startswith('_')]
            result[node.name]=sorted(names)
    return result

def library_inventory():
    before=git(LIB,'rev-parse','5090858').decode().strip()
    after=git(LIB,'rev-parse','3bd575e').decode().strip()
    changes=git(LIB,'diff','--name-status',before,after,'--','src').decode().splitlines()
    rows=[]
    for change in changes:
        status,path=change.split('\t');row={'status':status,'path':path}
        new=git(LIB,'show',after+':'+path);row['after_sha256']=hashlib.sha256(new).hexdigest()
        if status!='A':
            old=git(LIB,'show',before+':'+path);row['before_sha256']=hashlib.sha256(old).hexdigest()
            old_symbols,new_symbols=symbols(old),symbols(new)
            row['removed_public_symbols']=sorted(set(old_symbols)-set(new_symbols))
            row['removed_public_members']={name:sorted(set(old_symbols[name])-set(new_symbols[name]))
                for name in old_symbols.keys() & new_symbols.keys() if set(old_symbols[name])-set(new_symbols[name])}
        rows.append(row)
    return {'before':before,'after':after,'changes':rows,
        'limits':'AST inventory is triage, not proof of semantic equivalence; changed function bodies require requirement review'}

def atlas_inventory():
    refs=['ce55684','8cff586','758a3ee','8da0ae6','f1e609a']
    result=[]
    for ref in refs:
        row={'commit':git(ROOT,'rev-parse',ref).decode().strip(),'modules':{}}
        for name in ('coverage.py','search_orchestration.py'):
            path='custom_components/fuel_prices_atlas/_vendor/fuelpricesau/'+name
            row['modules'][name]=hashlib.sha256(git(ROOT,'show',ref+':'+path)).hexdigest()
        result.append(row)
    return result

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--atlas',action='store_true');args=parser.parse_args()
    print(json.dumps(atlas_inventory() if args.atlas else library_inventory(),indent=2))

"""Repeat complete offline lanes and collect file-backed acceptance evidence.

Use an existing interpreter and a NEW leaf under registered FPA test scratch.
No install/build/provider/remote operation; final packaging gate remains closed.
"""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from tools.engineering.gates import canonical,evidence_identity,fixture_fingerprint

ATLAS_PATHS=['tests','tools/fpa_dev72','tools/fpa_dev63/test_dev63.py',
    'tools/fpa_dev63/test_fuelwatch_rss.py','tools/fpa_dev63/test_settings_backup.py',
    'tools/fpa_dev63/test_wa_acquisition.py','tools/fpa_dev73','tools/provider_validation',
    'tools/fpa_vic_01_investigation','tools/visual_review','tools/housekeeping',
    'tools/marketplace','tools/fpa_startup_02','tools/fpa_startup_03','tools/engineering','tools/readiness']

def main():
    p=argparse.ArgumentParser();p.add_argument('--library',type=Path,required=True)
    p.add_argument('--scratch',type=Path,required=True);p.add_argument('--label',required=True)
    a=p.parse_args();library=a.library.resolve();scratch=a.scratch.resolve()
    for name in ('gates.py','receipt_plugin.py','test_gates.py','test_observed_gates.py','test_provenance.py','test_evidence_scope.py','import_gate.py'):
        assert (ROOT/'tools/engineering'/name).read_bytes()==(library/'tools/engineering'/name).read_bytes(), 'governance mirror differs: '+name
    for name in ('ci_home.py','namespace.sh','native_lookup.py','native_guard.py','pytest_worker.py','run_linux.py','export_evidence.py'):
        assert (ROOT/'tools/startup04_ci'/name).read_bytes()==(library/'tools/startup04_ci'/name).read_bytes(), 'CI mirror differs: '+name
    from tools.fpa_startup_02.benchmark_support import fresh_leaf
    scratch=fresh_leaf(scratch,'startup04')
    assert a.label.replace('-','').isalnum()
    evidence=ROOT/'dist/fpa-startup-04'/a.label;assert not evidence.exists();evidence.mkdir(parents=True)
    lanes={'library':(library,'tools/run_startup03.py',['tests','tools/engineering']),
        'atlas':(ROOT,'tools/fpa_startup_02/run_offline.py',ATLAS_PATHS)}
    def run(lane,collect,code):
        root,runner,selection=lanes[lane];name=lane+('-collection' if collect else '-full')
        env=dict(os.environ,FPA_GATE_OBSERVATIONS=str(evidence/name),FPA_GATE_CODE_SHA256=code)
        # Paired benchmarks may override source/functions; release acceptance
        # must always execute the actual candidate and its bundled dependency.
        for key in ('FPA_LIBRARY_SOURCE','FPA_ATOM_BASELINE'):env.pop(key,None)
        command=[sys.executable,'-B',runner,'-q',*selection,'--basetemp',str(scratch/name)]
        if collect:command+=['--collect-only']
        else:command+=['--junitxml',str(evidence/(name+'.xml'))]
        with (evidence/(name+'.stdout')).open('w') as out,(evidence/(name+'.stderr')).open('w') as err:
            result=subprocess.run(command,cwd=root,env=env,text=True,stdout=out,stderr=err)
        if result.returncode:raise RuntimeError(name+' failed; retain evidence, correct and use a new label')
        return json.loads((evidence/name/'collection.json').read_text())
    collections={lane:run(lane,True,'collection-only-not-acceptance') for lane in lanes}
    policy=json.loads((ROOT/'engineering/policy.json').read_text())
    policy.setdefault('expected_collections',{}).update({lane:canonical(row['nodes']) for lane,row in collections.items()})
    profiles=policy.get('expected_fixture_profiles',{})
    policy['expected_fixture_profiles']={**profiles,**{lane:sorted(set(profiles.get(lane,[])+[fixture_fingerprint(lanes[lane][0])])) for lane in lanes}}
    (ROOT/'engineering/policy.json').write_text(json.dumps(policy,indent=2)+'\n')
    (library/'engineering/policy.json').write_text(json.dumps({**policy,'role':'library'},indent=2)+'\n')
    identity=evidence_identity(ROOT,library)
    (evidence/'run-profile.json').write_text(json.dumps({**identity,'python':sys.version,
        'full_selections':{lane:values[2] for lane,values in lanes.items()},
        'expected_collections':policy['expected_collections'],
        'fixture_profiles':policy['expected_fixture_profiles']},indent=2))
    for lane in lanes:run(lane,False,identity['lane_code_sha256'][lane])
    print(json.dumps({'evidence':str(evidence),**identity,'status':'full lanes completed; native/package still held'}))

if __name__=='__main__':main()

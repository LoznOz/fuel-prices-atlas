"""Unprivileged namespace coordinator. Evidence is local until reviewed export.

No distribution build, provider request, production configuration or secret input.
Failure of any child fails the run; a mode name is never coverage evidence.
"""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import platform
from importlib import metadata
import subprocess
import sys
import xml.etree.ElementTree as ET
import re

def isolated_links(raw):
    links=json.loads(raw)
    assert isinstance(links,list) and [link.get('ifname') for link in links]==['lo']
    return links


def storage_batch_facts(path):
    from tools.startup04_ci.export_evidence import storage_batches
    matches=[]
    for case in ET.parse(path).getroot().iter('testcase'):
        if case.get('name')=='test_native_batch_comparison_uses_real_private_locks_and_fsync':
            matches.extend(p.get('value') for p in case.findall('./properties/property')
                           if p.get('name')=='fpa_storage_batch_v1')
    assert len(matches)==1
    return storage_batches(json.loads(matches[0]))

def storage_legacy_event_batch_facts(path):
    from tools.startup04_ci.export_evidence import storage_batches
    matches=[]
    for case in ET.parse(path).getroot().iter('testcase'):
        if case.get('name')=='test_native_legacy_event_batch_comparison':
            matches.extend(p.get('value') for p in case.findall('./properties/property')
                           if p.get('name')=='fpa_legacy_event_batch_v1')
    assert len(matches)==1
    return storage_batches(json.loads(matches[0]))

def storage_combined_facts(path):
    from tools.startup04_ci.export_evidence import storage_combined
    matches=[]
    for case in ET.parse(path).getroot().iter('testcase'):
        if case.get('name')=='test_native_legacy_event_batch_comparison':
            matches.extend(p.get('value') for p in case.findall('./properties/property')
                           if p.get('name')=='fpa_storage_combined_v1')
    assert len(matches)==1
    return storage_combined(json.loads(matches[0]))

def storage_broad_marker_hold_facts(path):
    from tools.startup04_ci.export_evidence import storage_broad_marker_hold
    matches=[]
    for case in ET.parse(path).getroot().iter('testcase'):
        if case.get('name')=='test_native_broad_marker_holds_legacy_through_restart':
            matches.extend(p.get('value') for p in case.findall('./properties/property')
                           if p.get('name')=='fpa_broad_marker_hold_v1')
    assert len(matches)==1
    return storage_broad_marker_hold(json.loads(matches[0]))

def storage_large_queue_facts(path):
    from tools.startup04_ci.export_evidence import storage_large_queue
    matches=[]
    for case in ET.parse(path).getroot().iter('testcase'):
        if case.get('name')=='test_native_large_protected_queue_reports_whole_pass':
            matches.extend(p.get('value') for p in case.findall('./properties/property')
                           if p.get('name')=='fpa_storage_large_queue_v2')
    assert len(matches)==1
    return storage_large_queue(json.loads(matches[0]))

def storage_large_queue_untraced_facts(path):
    from tools.startup04_ci.export_evidence import storage_large_queue_untraced
    matches=[]
    for case in ET.parse(path).getroot().iter('testcase'):
        if case.get('name')=='test_native_large_protected_queue_reports_whole_pass':
            matches.extend(p.get('value') for p in case.findall('./properties/property')
                           if p.get('name')=='fpa_storage_large_queue_untraced_v1')
    assert len(matches)==1
    return storage_large_queue_untraced(json.loads(matches[0]))

def storage_sustained_facts(path):
    from tools.startup04_ci.export_evidence import storage_sustained
    matches=[]
    for case in ET.parse(path).getroot().iter('testcase'):
        if case.get('name')=='test_native_batch_comparison_uses_real_private_locks_and_fsync':
            matches.extend(p.get('value') for p in case.findall('./properties/property')
                           if p.get('name')=='fpa_storage_sustained_v1')
    assert len(matches)==1
    return storage_sustained(json.loads(matches[0]))

def storage_inventory_facts(path):
    from tools.startup04_ci.export_evidence import storage_inventory_workload
    matches=[]
    for case in ET.parse(path).getroot().iter('testcase'):
        if case.get('name')=='test_native_storage_inventory_covers_known_roots_and_excludes_links':
            matches.extend(p.get('value') for p in case.findall('./properties/property')
                           if p.get('name')=='fpa_inventory_workload_v2')
    assert len(matches)==1
    return storage_inventory_workload(json.loads(matches[0]))

def child_failure(name,result,out):
    """Useful fixed-schema failure facts, never input/config/traceback values."""
    failures=[];path=out/(name+'.xml')
    if path.is_file():
        for case in ET.parse(path).getroot().iter('testcase'):
            if any(child.tag in ('failure','error','skipped') for child in case):
                coordinates=[]
                for detail in case:
                    if detail.tag in ('failure','error'):
                        coordinates.extend({'file':Path(file).name,'line':int(line),'exception':kind} for file,line,kind in
                            re.findall(r'([A-Za-z0-9_./\\-]+\.py):([0-9]+):\s*([A-Za-z_][A-Za-z0-9_]{0,79})',detail.text or ''))
                failures.append({'test':case.get('name','')[:240],
                    'class':case.get('classname','')[:160],
                    'outcomes':[child.tag for child in case if child.tag in ('failure','error','skipped')],
                    'code_frames':coordinates[-6:]})
    frames=[{'file':Path(file).name,'line':int(line)} for file,line in
        re.findall(r'File "([^"]+)", line ([0-9]+)',result.stderr)][-8:]
    summary={'status':'FAIL','stage':name,'exit':result.returncode,'test_failures':failures[:32],'code_frames':frames}
    if name=='marketplace-install':
        match=re.search(r'Offline lifecycle denies library probe: ([a-zA-Z0-9_.-]{1,80})',result.stderr)
        if match:summary['denied_library_probe']=match.group(1)
        step=re.search(r'AssertionError: unexpected setup step ([a-zA-Z0-9_]{1,80})',result.stderr)
        if step:summary['unexpected_setup_step']=step.group(1)
        error=re.search(r'AssertionError: unexpected setup step [a-zA-Z0-9_]{1,80} error ([a-zA-Z0-9_]{1,80})',result.stderr)
        if error:summary['setup_error']=error.group(1)
        version=re.search(r'AssertionError: unexpected setup step [a-zA-Z0-9_]{1,80} error [a-zA-Z0-9_]{1,80} version (v[0-9A-Za-z.]{1,40})',result.stderr)
        if version:summary['setup_version']=version.group(1)
        completed=re.findall(r'^PASS (install|update-restart|restart|rollback-restart|remove-entries):',result.stdout,re.M)
        if completed:summary['completed_stages']=completed
    try:
        last=json.loads(getattr(result,'stdout','').strip().splitlines()[-1])
    except (ValueError,IndexError):last={}
    if isinstance(last,dict) and last.get('status')=='FAIL' and re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]{0,79}',str(last.get('exception',''))):
        summary['exception']=last['exception']
        if name in ('boot','restart','reload','cancel'):
            rows=last.get('core_errors',[])
            def coordinate(row):
                return (isinstance(row,dict) and set(row)=={'file','line'} and
                    re.fullmatch(r'[A-Za-z0-9_.-]{1,160}\.py',str(row['file'])) and
                    type(row['line']) is int and 0<row['line']<1000000)
            if isinstance(rows,list) and len(rows)<=32 and all(isinstance(row,dict) and
                {'file','line','exception','frames'}<=set(row)<= {'file','line','exception','frames','missing_module'} and coordinate({k:row[k] for k in ('file','line')}) and
                ('missing_module' not in row or isinstance(row['missing_module'],str) and re.fullmatch(r'[A-Za-z_][A-Za-z0-9_.]{0,159}',row['missing_module'])) and
                re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]{0,79}',str(row['exception'])) and
                isinstance(row['frames'],list) and len(row['frames'])<=6 and all(coordinate(f) for f in row['frames']) for row in rows):
                summary['core_errors']=rows
    (out/(name+'-failure.json')).write_text(json.dumps(summary,indent=2))
    print(json.dumps(summary),flush=True)

def verified_suite(root,lane,out):
    sys.path.insert(0,str(root))
    from tools.engineering.gates import canonical,code_fingerprint,junit_facts,verify_receipt_files
    policy=json.loads((root/'engineering/policy.json').read_text())
    code=code_fingerprint(root);prefix=lane+'-observations'
    suite={'lane':lane,'code_sha256':code,'junit':lane+'.xml',
        'result':junit_facts(out/(lane+'.xml')),'import_observations':prefix+'/imports.json',
        'collection_observations':prefix+'/collection.json'}
    source=root/'src' if lane=='library' else root/'custom_components/fuel_prices_atlas/_vendor'
    packages=['fuelpricesau',*policy.get('required_dependency_packages',[])]
    expected={name:source/name for name in packages}
    verify_receipt_files({'code_sha256':code,'suites':[suite]},out,{lane:expected},{lane:root})
    assert suite['collected_nodes'] and canonical(suite['collected_nodes'])==policy['expected_collections'][lane]
    assert len(set(suite['collected_nodes']))==len(suite['collected_nodes'])==len(suite['executed_nodes'])
    assert set(suite['collected_nodes'])==set(suite['executed_nodes'])
    assert set(suite['subtest_nodes'])<=set(suite['collected_nodes'])
    result=suite['result'];assert result['case_records']==len(suite['collected_nodes'])
    assert result['tests']==result['case_records']+len(suite['subtest_nodes'])
    assert not any(result[key] for key in ('failures','errors','skipped'))
    assert not any(suite[key] for key in ('deselected','xfail','xpass'))
    assert suite['fixture_sha256'] in policy['expected_fixture_profiles'][lane]
    return {'scope':'complete independent '+lane+' collection','tests':len(suite['collected_nodes']),
        'subtests':len(suite['subtest_nodes']),'collection_sha256':canonical(suite['collected_nodes']),
        'fixture_sha256':suite['fixture_sha256'],'code_sha256':code,'result':result}

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--root',type=Path,required=True)
    parser.add_argument('--role',choices=['atlas','library'],required=True)
    parser.add_argument('--home',type=Path,required=True);parser.add_argument('--evidence',type=Path,required=True)
    args=parser.parse_args();root=args.root.resolve();home=args.home.resolve();out=args.evidence.resolve()
    assert sys.platform=='linux' and os.geteuid()!=0 and home.parent==Path('/var/lib')
    assert home.name.startswith('fpa-startup04-') and Path.home()==home
    isolated_links(subprocess.check_output(['/usr/bin/ip','-j','link'],text=True))
    out.mkdir(parents=True,exist_ok=False);here=root/'tools/startup04_ci';facts=[]
    def child(name,script,*arguments):
        command=[sys.executable,'-I','-B',str(here/script),*map(str,arguments)]
        result=subprocess.run(command,cwd=root,text=True,capture_output=True,timeout=900)
        (out/(name+'.stdout')).write_text(result.stdout);(out/(name+'.stderr')).write_text(result.stderr)
        if result.returncode:
            child_failure(name,result,out)
            raise RuntimeError(name+' failed; compact failure evidence emitted')
        return result.stdout
    sys.path.insert(0,str(root))
    from tools.engineering.import_gate import audit
    source=root/'src' if args.role=='library' else root/'custom_components/fuel_prices_atlas/_vendor'
    imports=audit(source);(out/'standalone-imports.json').write_text(json.dumps(imports,indent=2))
    if imports['status']!='PASS' or not imports['isolated']:
        print(json.dumps({'stage':'standalone_imports','status':'FAIL','violations':imports['violations'],
            'modules':[{'module':row['module'],'exception':row.get('exception')} for row in imports['modules'] if row['status']!='PASS'],
            'denied_events':imports.get('denied_events',[]),'code_frames':imports.get('denied_code_frames',[])}),flush=True)
        raise AssertionError('independent module import verification failed')
    facts.append({'scope':'all intended standalone modules','tests':len(imports['modules']),
        'source_verified':True,'isolated':True})
    if args.role=='library':
        child('library','pytest_worker.py',root,'library',out)
        facts.append(verified_suite(root,'library',out))
    else:
        # The complete Atlas suite, including its real Node checks, is recorded
        # by Contribution. This namespace remains dedicated to native cases and
        # Core lifecycle; its subprocess guard is not widened for Node.
        child('native','pytest_worker.py',root,'native',out)
        facts.append(verified_suite(root,'native',out))
        facts.append({'scope':'synthetic private-filesystem storage batches',
                      'storage_batch_measurements':storage_batch_facts(out/'native.xml')})
        facts.append({'scope':'synthetic broad-marker hold through restart',
                      'storage_broad_marker_hold':storage_broad_marker_hold_facts(out/'native.xml')})
        facts.append({'scope':'synthetic large protected storage queue',
                      'storage_large_queue_measurement':storage_large_queue_facts(out/'native.xml')})
        facts.append({'scope':'synthetic large protected storage queue without allocation tracing',
                      'storage_large_queue_untraced_measurement':storage_large_queue_untraced_facts(out/'native.xml')})
        facts.append({'scope':'synthetic sustained storage backlog',
                      'storage_sustained_measurement':storage_sustained_facts(out/'native.xml')})
        facts.append({'scope':'synthetic storage inventory workload',
                      'storage_inventory_measurement':storage_inventory_facts(out/'native.xml')})
        child('prepare','prepare_core.py','--root',root,'--home',home)
        for mode in ('boot','restart','reload','cancel'):
            raw=child(mode,'core_worker.py','--root',root,'--home',home,'--mode',mode)
            row=json.loads(raw.strip().splitlines()[-1])
            assert row['status']=='PASS' and row['provider_cohort_restored']
            if mode=='cancel':assert row['active_restore_cancellation_proven']
            facts.append(row)
        child('marketplace-install','../marketplace/rehearse_lifecycle.py',
              '--baseline',root/'dist/b5-install-fixture/custom_components/fuel_prices_atlas',
              '--candidate',root/'custom_components/fuel_prices_atlas','--scratch-parent',home)
        print('PASS: isolated b5-to-tester install, restart, rollback and fresh install',flush=True)
        facts.append({'scope':'isolated b5-to-tester file installation and rollback','tests':1})
    versions={d.metadata['Name']:d.version for d in metadata.distributions()}
    report={'status':'PASS','role':args.role,'python':platform.python_version(),
        'runtime_versions':versions,'logical_cpus':os.cpu_count(),
        'kernel':platform.release(),'machine':platform.machine(),'network':'only loopback interface',
        'facts':facts,'files':{p.name:sha256(p.read_bytes()).hexdigest() for p in out.iterdir() if p.is_file()},
        'limitations':['warm disposable runner; not physical HAOS or cold disk measurement',
            'native result must be source-bound and reviewed before gate enrolment']}
    (out/'native-review.json').write_text(json.dumps(report,indent=2));print(json.dumps(report))

if __name__=='__main__':main()

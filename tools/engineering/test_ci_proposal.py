"""Offline policy witnesses; these never claim native syscall/Core execution."""
import ast
from hashlib import sha256
import importlib.util
import json
from pathlib import Path
import pytest
import sys
from tools.engineering.gates import canonical,code_fingerprint,digest,fixture_fingerprint

ROOT=Path(__file__).resolve().parents[2]
CI=ROOT/'tools/startup04_ci'

def module(name):
    spec=importlib.util.spec_from_file_location(name,CI/(name+'.py'))
    result=importlib.util.module_from_spec(spec);spec.loader.exec_module(result);return result

@pytest.mark.parametrize('address', [('127.0.0.1',8123),('::1',8123),('localhost',1)])
def test_guard_accepts_only_explicit_loopback(address):assert module('native_guard').loopback(address)

@pytest.mark.parametrize('address',[('192.0.2.1',443),('provider.invalid',443),('',0),'abstract-socket',None,()])
def test_guard_rejects_external_or_ambiguous_host(address):assert not module('native_guard').loopback(address)

def test_native_scripts_parse_without_execution():
    for source in CI.glob('*.py'):ast.parse(source.read_text(),filename=str(source))

@pytest.mark.parametrize('requirement',['synthetic==1.0','synthetic>=1.0','synthetic @ https://example.invalid/body'])
def test_native_dependency_preparation_uses_declared_closure_and_pins(tmp_path,requirement):
    core=tmp_path/'core';core.mkdir();defaults={'CORE_INTEGRATIONS':{'base'},'DEFAULT_INTEGRATIONS':{'default'}}
    for domain,deps,requirements in [('base',['shared'],[]),('default',['shared'],[]),('shared',[],[requirement]),('sensor',[],[]),('hassio',[],[])]:
        path=core/'components'/domain;path.mkdir(parents=True)
        (path/'manifest.json').write_text(json.dumps({'domain':domain,'dependencies':deps,'after_dependencies':['unused'],'requirements':requirements}))
    component=tmp_path/'atlas/custom_components/fuel_prices_atlas';component.mkdir(parents=True)
    (component/'manifest.json').write_text(json.dumps({'dependencies':['base'],'requirements':[]}))
    helper=module('prepare_dependencies')
    if requirement=='synthetic==1.0':
        domains,pins=helper.requirements(tmp_path/'atlas',core,defaults)
        assert domains==['base','default','hassio','sensor','shared'] and pins==[requirement]
    else:
        with pytest.raises(AssertionError):helper.requirements(tmp_path/'atlas',core,defaults)

@pytest.mark.parametrize('fault',[None,'privileged','wrong-binary','changed-binary'])
def test_core_processor_preparation_is_trusted_and_not_a_runtime_grant(monkeypatch,fault):
    from types import SimpleNamespace
    helper=module('core_prerequisites');calls=[]
    monkeypatch.setattr(helper,'sys',SimpleNamespace(platform='linux'))
    monkeypatch.setattr(helper,'os',SimpleNamespace(geteuid=lambda:0 if fault=='privileged' else 1000,getuid=lambda:1000))
    monkeypatch.setattr(helper.shutil,'which',lambda name:'/bin/sh' if fault=='wrong-binary' else '/usr/bin/uname')
    def trusted(name):
        calls.append(name)
        return ({'identity':len(calls) if fault=='changed-binary' else 1},b'ELF')
    monkeypatch.setitem(sys.modules,'native_lookup',SimpleNamespace(trusted_file=trusted))
    probes=[];monkeypatch.setattr(helper.platform,'processor',lambda:probes.append('read-only metadata'))
    if fault:
        with pytest.raises(RuntimeError):helper.warm_processor()
    else:
        helper.warm_processor();assert probes==['read-only metadata'] and calls==['/usr/bin/uname']*2
    assert 'verification=True' not in (CI/'core_worker.py').read_text()

def test_native_http_fixture_uses_a_real_port_accepted_by_core_schema():
    import probatio
    with pytest.raises(probatio.Invalid):probatio.Port()(0)
    port=module('core_prerequisites').loopback_port()
    assert probatio.Port()(port)==port

def test_retained_dev36_discovery_guard_has_exact_recorded_bytes():
    provenance=json.loads((CI/'DEV36_REUSE.json').read_text())
    assert sha256((CI/'native_lookup.py').read_bytes()).hexdigest()==provenance['sha256']

def test_unix_socket_traversal_cannot_escape_synthetic_home(tmp_path):
    home=tmp_path/'home';home.mkdir();guard=module('native_guard')
    assert guard.local_unix(str(home/'core.sock'),home)
    assert not guard.local_unix(str(home/'..'/'external.sock'),home)
    assert not guard.local_unix('relative.sock',home)
    assert not guard.local_unix('\0abstract',home)

def test_verification_process_grant_is_narrow_and_not_a_shell_escape():
    guard=module('native_guard')
    assert guard.verification_process('subprocess.Popen',(sys.executable,))
    assert not guard.verification_process('os.system',(sys.executable,))
    assert not guard.verification_process('subprocess.Popen',('/bin/sh',))
    assert not guard.verification_process('os.posix_spawn',(sys.executable,))

def test_network_namespace_verification_parses_json_not_spacing():
    coordinator=module('run_linux')
    assert coordinator.isolated_links('[{"ifname":"lo"}]')
    assert coordinator.isolated_links('[{ "ifname" : "lo" }]')
    with pytest.raises(AssertionError):coordinator.isolated_links('[{"ifname":"lo"},{"ifname":"eth0"}]')

def test_child_failure_summary_does_not_emit_input_or_exception_values(tmp_path):
    from types import SimpleNamespace
    (tmp_path/'library.xml').write_text('<testsuites><testsuite><testcase name="synthetic" classname="test_safe"><failure message="PRIVATE INPUT">SECRET\nPRIVATE/safe.py:17: ValueError</failure></testcase></testsuite></testsuites>')
    module('run_linux').child_failure('library',SimpleNamespace(returncode=1,stderr='ValueError: PRIVATE INPUT',
        stdout=json.dumps({'status':'FAIL','exception':'ValueError','private_configuration':'SECRET'})),tmp_path)
    body=(tmp_path/'library-failure.json').read_text()
    assert 'synthetic' in body and 'PRIVATE INPUT' not in body and 'SECRET' not in body
    assert json.loads(body)['exception']=='ValueError'
    assert json.loads(body)['test_failures'][0]['code_frames']==[{'file':'safe.py','line':17,'exception':'ValueError'}]

def test_core_diagnostics_never_formats_inputs_and_stays_bounded():
    import logging
    capture=module('core_diagnostics').CoreDiagnostics()
    try:raise ValueError('SECRET INPUT')
    except ValueError:
        record=logging.LogRecord('synthetic',logging.ERROR,'/PRIVATE/source.py',17,'SECRET %s',('PRIVATE',),sys.exc_info())
        for _ in range(100):capture.emit(record)
    rows=capture.snapshot();assert len(rows)==32
    assert rows[-1]['exception']=='ValueError' and rows[-1]['frames']
    assert 'SECRET' not in json.dumps(rows) and 'PRIVATE' not in json.dumps(rows)
    from types import SimpleNamespace
    capture.emit(SimpleNamespace(exc_info=None,pathname=None))
    assert capture.snapshot()==rows
    error=ModuleNotFoundError('SECRET INPUT',name='synthetic_missing')
    capture.emit(logging.LogRecord('synthetic',logging.ERROR,'source.py',17,'PRIVATE',(),(type(error),error,None)))
    assert capture.snapshot()[-1]['missing_module']=='synthetic_missing'
    assert 'SECRET' not in json.dumps(capture.snapshot())

def test_core_failure_export_accepts_only_code_coordinates(tmp_path):
    from types import SimpleNamespace
    row={'file':'source.py','line':17,'exception':'ValueError','frames':[]}
    result=SimpleNamespace(returncode=1,stderr='',stdout=json.dumps({'status':'FAIL','exception':'AssertionError','core_errors':[row]}))
    module('run_linux').child_failure('boot',result,tmp_path)
    assert json.loads((tmp_path/'boot-failure.json').read_text())['core_errors']==[row]
    row['missing_module']='synthetic_missing';result.stdout=json.dumps({'status':'FAIL','exception':'AssertionError','core_errors':[row]})
    module('run_linux').child_failure('boot',result,tmp_path)
    assert json.loads((tmp_path/'boot-failure.json').read_text())['core_errors'][0]['missing_module']=='synthetic_missing'
    row['secret']='PRIVATE';result.stdout=json.dumps({'status':'FAIL','exception':'AssertionError','core_errors':[row]})
    module('run_linux').child_failure('boot',result,tmp_path)
    assert 'core_errors' not in json.loads((tmp_path/'boot-failure.json').read_text())

@pytest.mark.parametrize('fault',['argv','cwd','environment','privileged','not-isolated','not-caller','other-library'])
def test_dev36_process_exception_is_not_a_general_subprocess_grant(fault):
    lookup=module('native_lookup')
    context={key:True for key in ('linux','unprivileged','isolated','binary_trusted','stdlib_caller')};context['library']='c'
    args=['/sbin/ldconfig',['/sbin/ldconfig','-p'],None,{'LC_ALL':'C','LANG':'C'}]
    assert lookup.request_matches('subprocess.Popen',tuple(args),context)
    if fault=='argv':args[1]=['/sbin/ldconfig','-p',';','other']
    elif fault=='cwd':args[2]='/tmp'
    elif fault=='environment':args[3]['EXTRA']='1'
    elif fault=='privileged':context['unprivileged']=False
    elif fault=='not-isolated':context['isolated']=False
    elif fault=='not-caller':context['stdlib_caller']=False
    else:context['library']='another'
    assert not lookup.request_matches('subprocess.Popen',tuple(args),context)

def test_workflow_has_no_automatic_trigger_or_mutation_permission():
    workflow=(CI/'workflow.proposed.yml').read_text()
    assert 'workflow_dispatch:' in workflow and 'push:' not in workflow and 'pull_request:' not in workflow
    assert 'contents: read' in workflow and 'persist-credentials: false' in workflow
    assert 'sudo unshare --net' in workflow and 'retention-days: 1' in workflow
    for line in workflow.splitlines():
        if 'uses:' in line:assert len(line.rsplit('@',1)[1])==40
    assert 'pip install -e' not in workflow and 'secrets.' not in workflow
    assert workflow.index('tools/startup04_ci/prepare_dependencies.py')<workflow.index('sudo unshare --net')

def test_export_drops_private_fields_and_handles_missing_completion(tmp_path):
    source=tmp_path/'raw';source.mkdir();destination=tmp_path/'reviewed'
    value={'status':'PASS','role':'atlas','python':'3.14.10','kernel':'synthetic','machine':'synthetic',
        'network':'loopback','limitations':[], 'facts':[{'mode':'boot','private_configuration':'SECRET',
            'before':{'rss_bytes':123,'credential':'SECRET','kernel_io':{'read_bytes':1,'secret':'SECRET'}},
            'elapsed_seconds':1,'provider_cohort_restored':True}]}
    (source/'native-review.json').write_text(json.dumps(value))
    exported=module('export_evidence').export(source,destination,'a'*40)
    assert exported['evidence_complete'] and 'SECRET' not in (destination/'review.json').read_text()
    assert exported['scope']=='completed native atlas verification; physical HAOS excluded'
    assert exported['measurements'][0]['before']['rss_bytes']==123
    missing=module('export_evidence').export(tmp_path/'absent',tmp_path/'failed','a'*40)
    assert missing['status']=='FAIL' and not missing['evidence_complete']
    with pytest.raises(AssertionError):module('export_evidence').export(source,destination,'a'*40)


def test_storage_batch_receipt_exports_only_validated_synthetic_numbers(tmp_path):
    import xml.etree.ElementTree as ET
    rows=[dict(batch=b,passes=3,unlinked=3*b,median_ms=10.0,max_ms=12.0,max_loop_delay_ms=2.0)
          for b in (8,16,32,64)]
    suite=ET.Element('testsuite');case=ET.SubElement(suite,'testcase',name='test_native_batch_comparison_uses_real_private_locks_and_fsync')
    properties=ET.SubElement(case,'properties')
    ET.SubElement(properties,'property',name='fpa_storage_batch_v1',value=json.dumps(rows))
    xml=tmp_path/'native.xml';ET.ElementTree(suite).write(xml,encoding='utf-8')
    coordinator=module('run_linux');assert coordinator.storage_batch_facts(xml)==rows
    source=tmp_path/'raw';source.mkdir()
    report={'status':'PASS','role':'atlas','python':'3.14.10','kernel':'synthetic','machine':'synthetic',
        'network':'loopback','limitations':[],'facts':[{'storage_batch_measurements':rows,'private':'SECRET'}]}
    (source/'native-review.json').write_text(json.dumps(report))
    exported=module('export_evidence').export(source,tmp_path/'safe','a'*40)
    assert exported['storage_batch_measurements']==rows
    assert 'SECRET' not in (tmp_path/'safe'/'review.json').read_text()
    for fault in ('extra','nan','wrong_batch','bad_count'):
        bad=[dict(row) for row in rows]
        if fault=='extra':bad[0]['private']='SECRET'
        elif fault=='nan':bad[0]['max_ms']=float('nan')
        elif fault=='wrong_batch':bad[0]['batch']=7
        else:bad[0]['unlinked']=999
        with pytest.raises(AssertionError):module('export_evidence').storage_batches(bad)
    properties.clear();ET.ElementTree(suite).write(xml,encoding='utf-8')
    with pytest.raises(AssertionError):coordinator.storage_batch_facts(xml)
    for _ in range(2):ET.SubElement(properties,'property',name='fpa_storage_batch_v1',value=json.dumps(rows))
    ET.ElementTree(suite).write(xml,encoding='utf-8')
    with pytest.raises(AssertionError):coordinator.storage_batch_facts(xml)

def test_legacy_event_batch_receipt_allows_only_fixed_synthetic_measurements(tmp_path):
    import xml.etree.ElementTree as ET
    rows=[dict(batch=b,passes=3,unlinked=3*b,median_ms=10.0,max_ms=12.0,max_loop_delay_ms=2.0)
          for b in (8,16,32,64)]
    suite=ET.Element('testsuite')
    case=ET.SubElement(suite,'testcase',name='test_native_legacy_event_batch_comparison')
    properties=ET.SubElement(case,'properties')
    ET.SubElement(properties,'property',name='fpa_legacy_event_batch_v1',value=json.dumps(rows))
    xml=tmp_path/'native.xml';ET.ElementTree(suite).write(xml,encoding='utf-8')
    coordinator=module('run_linux');assert coordinator.storage_legacy_event_batch_facts(xml)==rows
    source=tmp_path/'raw-events';source.mkdir()
    report={'status':'PASS','role':'atlas','python':'3.14.10','kernel':'synthetic','machine':'synthetic',
            'network':'loopback','limitations':[],
            'facts':[{'storage_legacy_event_batch_measurements':rows,'private':'SECRET'}]}
    (source/'native-review.json').write_text(json.dumps(report))
    exported=module('export_evidence').export(source,tmp_path/'safe-events','a'*40)
    assert exported['storage_legacy_event_batch_measurements']==rows
    assert 'SECRET' not in (tmp_path/'safe-events'/'review.json').read_text()
    bad=[dict(row) for row in rows];bad[0]['private']='SECRET'
    report['facts'][0]['storage_legacy_event_batch_measurements']=bad
    (source/'native-review.json').write_text(json.dumps(report))
    with pytest.raises(AssertionError):module('export_evidence').export(source,tmp_path/'bad-events','a'*40)
    properties.clear();ET.ElementTree(suite).write(xml,encoding='utf-8')
    with pytest.raises(AssertionError):coordinator.storage_legacy_event_batch_facts(xml)
    for _ in range(2):ET.SubElement(properties,'property',name='fpa_legacy_event_batch_v1',value=json.dumps(rows))
    ET.ElementTree(suite).write(xml,encoding='utf-8')
    with pytest.raises(AssertionError):coordinator.storage_legacy_event_batch_facts(xml)

def test_combined_retirement_receipt_is_fixed_and_private(tmp_path):
    import xml.etree.ElementTree as ET
    row=dict(body_files=32,event_files=32,elapsed_ms=80.0,max_loop_delay_ms=2.0,lock_wait_ms=79.0)
    suite=ET.Element('testsuite');case=ET.SubElement(suite,'testcase',name='test_native_legacy_event_batch_comparison')
    properties=ET.SubElement(case,'properties')
    ET.SubElement(properties,'property',name='fpa_storage_combined_v1',value=json.dumps(row))
    xml=tmp_path/'native.xml';ET.ElementTree(suite).write(xml,encoding='utf-8')
    coordinator=module('run_linux');assert coordinator.storage_combined_facts(xml)==row
    source=tmp_path/'raw-combined';source.mkdir()
    report={'status':'PASS','role':'atlas','python':'3.14.10','kernel':'synthetic','machine':'synthetic',
            'network':'loopback','limitations':[],
            'facts':[{'storage_combined_measurement':row,'private':'SECRET'}]}
    (source/'native-review.json').write_text(json.dumps(report))
    exported=module('export_evidence').export(source,tmp_path/'safe-combined','a'*40)
    assert exported['storage_combined_measurement']==row
    assert 'SECRET' not in (tmp_path/'safe-combined'/'review.json').read_text()
    for bad in (dict(row,private='SECRET'),dict(row,event_files=31),dict(row,elapsed_ms=float('nan'))):
        with pytest.raises(AssertionError):module('export_evidence').storage_combined(bad)
    properties.clear();ET.ElementTree(suite).write(xml,encoding='utf-8')
    with pytest.raises(AssertionError):coordinator.storage_combined_facts(xml)

def test_broad_marker_hold_receipt_is_fixed_and_private(tmp_path):
    import xml.etree.ElementTree as ET
    row=dict(passes=2,event_files=32,body_files=32,unlinked=0,elapsed_ms=15.0,max_loop_delay_ms=1.0)
    suite=ET.Element('testsuite');case=ET.SubElement(suite,'testcase',name='test_native_broad_marker_holds_legacy_through_restart')
    properties=ET.SubElement(case,'properties')
    ET.SubElement(properties,'property',name='fpa_broad_marker_hold_v1',value=json.dumps(row))
    xml=tmp_path/'native.xml';ET.ElementTree(suite).write(xml,encoding='utf-8')
    coordinator=module('run_linux');assert coordinator.storage_broad_marker_hold_facts(xml)==row
    source=tmp_path/'raw-held';source.mkdir()
    report={'status':'PASS','role':'atlas','python':'3.14.10','kernel':'synthetic','machine':'synthetic',
            'network':'loopback','limitations':[], 'facts':[{'storage_broad_marker_hold':row,'private':'SECRET'}]}
    (source/'native-review.json').write_text(json.dumps(report))
    exporter=module('export_evidence');exported=exporter.export(source,tmp_path/'safe-held','a'*40)
    assert exported['storage_broad_marker_hold']==row
    assert 'SECRET' not in (tmp_path/'safe-held'/'review.json').read_text()
    for bad in (dict(row,private='SECRET'),dict(row,unlinked=1),dict(row,event_files=31),dict(row,elapsed_ms=float('nan'))):
        with pytest.raises(AssertionError):exporter.storage_broad_marker_hold(bad)
    properties.clear();ET.ElementTree(suite).write(xml,encoding='utf-8')
    with pytest.raises(AssertionError):coordinator.storage_broad_marker_hold_facts(xml)


def test_untraced_large_queue_receipt_is_fixed_and_private(tmp_path):
    import xml.etree.ElementTree as ET
    row=dict(protected_roots=245000,checkpoint_bytes=32830468,unlinked=32,elapsed_ms=100.0,
             max_loop_delay_ms=4.0,lock_wait_ms=90.0)
    suite=ET.Element('testsuite');case=ET.SubElement(suite,'testcase',name='test_native_large_protected_queue_reports_whole_pass')
    properties=ET.SubElement(case,'properties')
    ET.SubElement(properties,'property',name='fpa_storage_large_queue_untraced_v1',value=json.dumps(row))
    xml=tmp_path/'native.xml';ET.ElementTree(suite).write(xml,encoding='utf-8')
    coordinator=module('run_linux');assert coordinator.storage_large_queue_untraced_facts(xml)==row
    source=tmp_path/'raw-untraced';source.mkdir()
    report={'status':'PASS','role':'atlas','python':'3.14.10','kernel':'synthetic','machine':'synthetic',
            'network':'loopback','limitations':[],
            'facts':[{'storage_large_queue_untraced_measurement':row,'private':'SECRET'}]}
    (source/'native-review.json').write_text(json.dumps(report))
    exported=module('export_evidence').export(source,tmp_path/'safe-untraced','a'*40)
    assert exported['storage_large_queue_untraced_measurement']==row
    assert 'SECRET' not in (tmp_path/'safe-untraced'/'review.json').read_text()
    for bad in (dict(row,private='SECRET'),dict(row,python_peak_bytes=0),dict(row,elapsed_ms=float('nan'))):
        with pytest.raises(AssertionError):module('export_evidence').storage_large_queue_untraced(bad)
    properties.clear();ET.ElementTree(suite).write(xml,encoding='utf-8')
    with pytest.raises(AssertionError):coordinator.storage_large_queue_untraced_facts(xml)

def test_large_queue_receipt_allows_only_fixed_synthetic_measurements(tmp_path):
    import xml.etree.ElementTree as ET
    row=dict(protected_roots=245000,checkpoint_bytes=32830468,unlinked=32,elapsed_ms=123.0,
             max_loop_delay_ms=4.0,lock_wait_ms=100.0,python_peak_bytes=1000000)
    suite=ET.Element('testsuite')
    case=ET.SubElement(suite,'testcase',name='test_native_large_protected_queue_reports_whole_pass')
    properties=ET.SubElement(case,'properties')
    ET.SubElement(properties,'property',name='fpa_storage_large_queue_v2',value=json.dumps(row))
    xml=tmp_path/'native.xml';ET.ElementTree(suite).write(xml,encoding='utf-8')
    coordinator=module('run_linux');assert coordinator.storage_large_queue_facts(xml)==row
    exporter=module('export_evidence')
    source=tmp_path/'raw-large';source.mkdir()
    report={'status':'PASS','role':'atlas','python':'3.14.10','kernel':'synthetic','machine':'synthetic',
            'network':'loopback','limitations':[],
            'facts':[{'storage_large_queue_measurement':row,'private':'SECRET'}]}
    (source/'native-review.json').write_text(json.dumps(report))
    exported=exporter.export(source,tmp_path/'safe-large','a'*40)
    assert exported['storage_large_queue_measurement']==row
    assert 'SECRET' not in (tmp_path/'safe-large'/'review.json').read_text()
    for bad in (dict(row,private='secret'),dict(row,protected_roots=1),dict(row,checkpoint_bytes=100),
                dict(row,unlinked=33),dict(row,elapsed_ms=float('nan')),dict(row,lock_wait_ms=float('nan')),
                dict(row,python_peak_bytes=-1)):
        with pytest.raises(AssertionError):exporter.storage_large_queue(bad)
    properties.clear();ET.ElementTree(suite).write(xml,encoding='utf-8')
    with pytest.raises(AssertionError):coordinator.storage_large_queue_facts(xml)
    for _ in range(2):ET.SubElement(properties,'property',name='fpa_storage_large_queue_v2',value=json.dumps(row))
    ET.ElementTree(suite).write(xml,encoding='utf-8')
    with pytest.raises(AssertionError):coordinator.storage_large_queue_facts(xml)


def test_storage_inventory_receipt_is_fixed_and_privacy_filtered(tmp_path):
    import xml.etree.ElementTree as ET
    row=dict(files=14000,slices=56,elapsed_ms=200.0,max_slice_ms=10.0,max_loop_delay_ms=2.0,max_io_wait_ms=8.0,python_peak_bytes=100000)
    suite=ET.Element('testsuite');case=ET.SubElement(suite,'testcase',name='test_native_storage_inventory_covers_known_roots_and_excludes_links')
    properties=ET.SubElement(case,'properties')
    ET.SubElement(properties,'property',name='fpa_inventory_workload_v2',value=json.dumps(row))
    xml=tmp_path/'native.xml';ET.ElementTree(suite).write(xml,encoding='utf-8')
    assert module('run_linux').storage_inventory_facts(xml)==row
    exporter=module('export_evidence');source=tmp_path/'raw';source.mkdir()
    report={'status':'PASS','role':'atlas','python':'3.14.10','kernel':'synthetic','machine':'synthetic',
        'network':'loopback','limitations':[],'facts':[{'storage_inventory_measurement':row,'private':'SECRET'}]}
    (source/'native-review.json').write_text(json.dumps(report))
    assert exporter.export(source,tmp_path/'safe','a'*40)['storage_inventory_measurement']==row
    assert 'SECRET' not in (tmp_path/'safe'/'review.json').read_text()
    for bad in (dict(row,private='SECRET'),dict(row,files=13999),dict(row,slices=1),
                dict(row,elapsed_ms=float('nan')),dict(row,max_slice_ms=201.0)):
        with pytest.raises(AssertionError):exporter.storage_inventory_workload(bad)
    properties.clear();ET.ElementTree(suite).write(xml,encoding='utf-8')
    with pytest.raises(AssertionError):module('run_linux').storage_inventory_facts(xml)


def test_sustained_storage_receipt_is_fixed_and_privacy_filtered(tmp_path):
    import xml.etree.ElementTree as ET
    row=dict(batch=32,passes=16,unlinked=512,total_ms=1000.0,max_ms=100.0,max_loop_delay_ms=8.0)
    suite=ET.Element('testsuite')
    case=ET.SubElement(suite,'testcase',name='test_native_batch_comparison_uses_real_private_locks_and_fsync')
    properties=ET.SubElement(case,'properties')
    ET.SubElement(properties,'property',name='fpa_storage_sustained_v1',value=json.dumps(row))
    xml=tmp_path/'native.xml';ET.ElementTree(suite).write(xml,encoding='utf-8')
    coordinator=module('run_linux');assert coordinator.storage_sustained_facts(xml)==row
    exporter=module('export_evidence')
    source=tmp_path/'raw-sustained';source.mkdir()
    report={'status':'PASS','role':'atlas','python':'3.14.10','kernel':'synthetic','machine':'synthetic',
            'network':'loopback','limitations':[],
            'facts':[{'storage_sustained_measurement':row,'private':'SECRET'}]}
    (source/'native-review.json').write_text(json.dumps(report))
    exported=exporter.export(source,tmp_path/'safe-sustained','a'*40)
    assert exported['storage_sustained_measurement']==row
    assert 'SECRET' not in (tmp_path/'safe-sustained'/'review.json').read_text()
    for bad in (dict(row,private='secret'),dict(row,batch=64),dict(row,passes=15),
                dict(row,unlinked=511),dict(row,total_ms=float('nan')),
                dict(row,max_ms=1001.0)):
        with pytest.raises(AssertionError):exporter.storage_sustained(bad)
    properties.clear();ET.ElementTree(suite).write(xml,encoding='utf-8')
    with pytest.raises(AssertionError):coordinator.storage_sustained_facts(xml)
    for _ in range(2):ET.SubElement(properties,'property',name='fpa_storage_sustained_v1',value=json.dumps(row))
    ET.ElementTree(suite).write(xml,encoding='utf-8')
    with pytest.raises(AssertionError):coordinator.storage_sustained_facts(xml)


@pytest.mark.parametrize('fault',[None,'partial','xpass','changed-fixture'])
@pytest.mark.parametrize('lane',['library','native'])
def test_native_coordinator_verifies_actual_full_receipts(tmp_path,fault,lane):
    root=tmp_path/'source';package=root/('src/fuelpricesau' if lane=='library' else 'custom_components/fuel_prices_atlas/_vendor/fuelpricesau');package.mkdir(parents=True)
    source=package/'__init__.py';source.write_text('SYNTHETIC=True')
    policy=root/'engineering/policy.json';policy.parent.mkdir()
    nodes=['tests/synthetic.py::test_one']
    policy.write_text(json.dumps({'expected_collections':{lane:canonical(nodes)},
        'expected_fixture_profiles':{lane:[fixture_fingerprint(root)]}}))
    code=code_fingerprint(root);out=tmp_path/'evidence';out.mkdir();observations=out/(lane+'-observations');observations.mkdir()
    (out/(lane+'.xml')).write_text('<testsuites><testsuite tests="1"><testcase name="one"/></testsuite></testsuites>')
    (observations/'imports.json').write_text(json.dumps({'code_sha256':code,
        'modules':[{'module':'fuelpricesau','path':str(source),'sha256':digest(source.read_bytes())}]}))
    row={'code_sha256':code,'fixture_sha256':fixture_fingerprint(root),'nodes':nodes,'executed_nodes':nodes,
        'subtest_nodes':[],'deselected':0,'xfail':0,'xpass':0}
    if fault=='partial':row['executed_nodes']=[]
    elif fault=='xpass':row['xpass']=1
    elif fault=='changed-fixture':row['fixture_sha256']='f'*64
    (observations/'collection.json').write_text(json.dumps(row))
    coordinator=module('run_linux')
    if fault:
        with pytest.raises((AssertionError,ValueError)):coordinator.verified_suite(root,lane,out)
    else:assert coordinator.verified_suite(root,lane,out)['tests']==1

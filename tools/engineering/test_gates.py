"""Gate negative witnesses precede runtime recovery; synthetic facts only."""
from copy import deepcopy
from pathlib import Path
import pytest
from tools.engineering.gates import GateDenied,canonical,evaluate,file_inventory,junit_facts,assert_packaging_authorised

@pytest.fixture
def accepted():
    policy={'functional_baseline':'5'*40,'requirements':{'spatial':{'authority':'C-spatial','tests':['tests/test_scope.py::test_unknown']}},
        'required_platforms':['linux-posix','linux-core'],
        'owner_decisions':{'synthetic-package':{'actions':['create_installation_package'],'code_sha256':'c'*64}}}
    suite={'lane':'library','code_sha256':'c'*64,'collected_nodes':['tests/test_scope.py::test_unknown'],
        'imports_verified':True,'evidence_verified':True,'deselected':0,'xfail':0,'xpass':0,
        'result':{'tests':1,'case_records':1,'failures':0,'errors':0,'skipped':0}}
    suite['collected_sha256']=canonical(suite['collected_nodes'])
    suite['executed_nodes']=list(suite['collected_nodes'])
    suite['subtest_nodes']=[]
    suite['fixture_sha256']='f'*64
    policy['expected_fixture_profiles']={'library':['f'*64],'atlas':['f'*64]}
    policy['expected_collections']={'library':suite['collected_sha256'],'atlas':suite['collected_sha256']}
    facts={'source_role':'standalone_library','library_identity':'fuelpricesau','functional_baseline':'5'*40,
        'library_commit':'a'*40,'vendored_commit':'a'*40,'source_verified':True,'direction':'library_to_atlas',
        'library_files':{'__init__.py':'b'*64},'inspected_library_files':{'__init__.py':'b'*64},
        'vendor_files':{'__init__.py':'b'*64},'library_version':'0.0.0','vendored_version':'0.0.0',
        'requirements':{'spatial':{'authority':'C-spatial','implementation_verified':True}},
        'code_sha256':'c'*64,'suites':[suite,{**deepcopy(suite),'lane':'atlas'}],
        'platforms':{p:{'status':'PASS','native':True,'code_sha256':'c'*64} for p in policy['required_platforms']},
        'adversarial_verified':True,'privacy_verified':True,'marketplace_verified':True,'packaging_decision':'synthetic-package'}
    return facts,policy

def test_positive_exact_approved_current_evidence(accepted):
    facts,policy=accepted;assert evaluate(facts,policy)['outcome']=='GO'

def test_component_mandatory_notice_requires_exact_registered_bytes(accepted):
    facts,policy=accepted
    policy['component_notices']={'data/ABS_ATTRIBUTION.md':'e'*64}
    facts['vendor_files']['data/ABS_ATTRIBUTION.md']='e'*64
    assert evaluate(facts,policy)['outcome']=='GO'
    facts['vendor_files']['data/ABS_ATTRIBUTION.md']='d'*64
    assert evaluate(facts,policy)['outcome']=='NO-GO'

def test_observed_subtests_explain_junit_total_without_weakening_collection(accepted):
    facts,policy=accepted;suite=facts['suites'][0]
    suite['result']['tests']=2;suite['subtest_nodes']=[suite['collected_nodes'][0]]
    assert evaluate(facts,policy)['outcome']=='GO'
    suite['subtest_nodes']=['uncollected::parent']
    assert evaluate(facts,policy)['outcome']=='NO-GO'

def test_duplicate_normal_execution_is_not_a_subtest(accepted):
    facts,policy=accepted;facts['suites'][0]['executed_nodes']*=2
    assert evaluate(facts,policy)['outcome']=='NO-GO'

def test_registered_source_acceptance_hold_survives_other_green_gates(accepted):
    facts,policy=accepted;policy['acceptance_holds']=['S04-LIB-IMPORT-01']
    result=evaluate(facts,policy)
    assert result['outcome']=='NO-GO' and result['gates'][-1]['reason']=='G-06: unresolved registered acceptance hold'

def test_required_module_import_failure_blocks_acceptance_with_green_test_suites(accepted):
    facts,policy=accepted;policy['require_independent_imports']=True
    facts['independent_modules_verified']=False
    assert evaluate(facts,policy)['gates'][3]['status']=='NO-GO'
    facts['independent_modules_verified']=True
    assert evaluate(facts,policy)['outcome']=='GO'

def test_co_distributed_dependency_cannot_drift_from_library_source(accepted):
    facts,policy=accepted;policy['required_dependency_packages']=['nsw_tas_fuel']
    files={'client.py':'b'*64};facts['dependency_packages']={'nsw_tas_fuel':{
        'files':files,'source_files':files,'vendor_files':files}}
    assert evaluate(facts,policy)['outcome']=='GO'
    facts['dependency_packages']['nsw_tas_fuel']['vendor_files']={'client.py':'c'*64}
    assert evaluate(facts,policy)['outcome']=='NO-GO'

def test_notice_exemption_cannot_shadow_executable_library_source(accepted):
    facts,policy=accepted;policy['component_notices']={'__init__.py':'b'*64}
    assert evaluate(facts,policy)['outcome']=='NO-GO'

@pytest.mark.parametrize('fault,gate',[
    ('reverse','G-01'),('authority','G-01'),('pin','G-01'),('unverified','G-01'),
    ('missing','G-02'),('modified','G-02'),('extra','G-02'),('manifest','G-02'),('vendor_commit','G-02'),
    ('version','G-02'),('imports','G-02'),('removal','G-03'),('traceability','G-03'),('nodes','G-03'),
    ('failure','G-04'),('collection','G-04'),('skip','G-04'),('deselection','G-04'),('xfail','G-04'),('xpass','G-04'),
    ('stale','G-04'),('collection_hash','G-04'),('library_missing','G-04'),('unread_receipt','G-04'),
    ('native_missing','G-05'),('native_seam','G-05'),('adversarial','G-05'),
    ('approval','G-06'),('approval_source','G-06'),('privacy','G-06'),('metadata','G-06')])
def test_reject_each_control_failure(accepted,fault,gate):
    facts,policy=accepted
    if fault=='reverse':facts.update(direction='atlas_to_library',library_commit='3bd575e6f8a6556754338301e572f51c2ad755cf',reverse_decision='invented')
    elif fault=='authority':facts['source_role']='bundled_atlas'
    elif fault=='pin':facts['functional_baseline']='3'*40
    elif fault=='unverified':facts['source_verified']=False
    elif fault=='missing':facts['vendor_files']={}
    elif fault=='modified':facts['vendor_files']['__init__.py']='d'*64
    elif fault=='extra':facts['vendor_files']['unexpected.py']='d'*64
    elif fault=='manifest':facts['inspected_library_files']={}
    elif fault=='vendor_commit':facts['vendored_commit']='d'*40
    elif fault=='version':facts['vendored_version']='1.0.0'
    elif fault=='imports':facts['suites'][0]['imports_verified']=False
    elif fault=='removal':facts['requirements']['spatial'].update(removed=True,removal_decision='claimed-owner-approved')
    elif fault=='traceability':facts['requirements']={}
    elif fault=='nodes':policy['requirements']['spatial']['tests']=['missing::test']
    elif fault in ('failure','collection','skip'):facts['suites'][0]['result'][{'failure':'failures','collection':'errors','skip':'skipped'}[fault]]=1
    elif fault in ('deselection','xfail','xpass'):facts['suites'][0][{'deselection':'deselected'}.get(fault,fault)]=1
    elif fault=='stale':facts['suites'][0]['code_sha256']='d'*64
    elif fault=='collection_hash':facts['suites'][0]['collected_sha256']='d'*64
    elif fault=='library_missing':facts['suites']=facts['suites'][1:]
    elif fault=='unread_receipt':facts['suites'][0]['evidence_verified']=False
    elif fault=='native_missing':facts['platforms'].pop('linux-posix')
    elif fault=='native_seam':facts['platforms']['linux-core']['native']=False
    elif fault=='adversarial':facts['adversarial_verified']=False
    elif fault=='approval':facts['packaging_decision']='asserted-approved'
    elif fault=='approval_source':policy['owner_decisions']['synthetic-package']['code_sha256']='d'*64
    elif fault=='privacy':facts['privacy_verified']=False
    else:facts['marketplace_verified']=False
    result=evaluate(facts,policy)
    assert result['outcome']=='NO-GO'
    assert next(c for c in result['gates'] if c['gate']==gate)['status']=='NO-GO'

def test_investigation_records_remain_possible_but_not_packageable(accepted):
    facts,policy=accepted;facts['platforms']={};facts.pop('packaging_decision')
    assert evaluate(facts,policy,purpose='investigation')['outcome']=='NO-GO'

def test_partial_execution_cannot_reuse_a_full_collection_receipt(accepted):
    facts,policy=accepted;facts['suites'][0]['executed_nodes']=[]
    assert evaluate(facts,policy)['outcome']=='NO-GO'

def test_smaller_green_suite_cannot_replace_the_approved_independent_suite(accepted):
    facts,policy=accepted;policy['expected_collections']['library']='d'*64
    assert evaluate(facts,policy)['outcome']=='NO-GO'

def test_packaging_refuses_before_any_output(tmp_path):
    output=tmp_path/'installation-output'
    with pytest.raises(GateDenied):assert_packaging_authorised(tmp_path)
    assert not output.exists() and not list(tmp_path.iterdir())

def test_inventory_detects_unlisted_source(tmp_path):
    (tmp_path/'__init__.py').write_text('');before=file_inventory(tmp_path)
    (tmp_path/'extra.py').write_text('SYNTHETIC=True')
    assert file_inventory(tmp_path)!=before

def test_real_junit_collection_error_is_not_a_pass(tmp_path):
    path=tmp_path/'result.xml';path.write_text('<testsuites><testsuite tests="1" errors="1"><testcase name="collection"><error/></testcase></testsuite></testsuites>')
    assert junit_facts(path)['errors']==1

import json
from pathlib import Path
import pytest
from tools.engineering.gates import GateDenied,code_fingerprint,digest,junit_facts,verify_receipt_files,fixture_fingerprint

def test_actual_code_change_invalidates_receipt(tmp_path):
    source=tmp_path/'src/fuelpricesau';source.mkdir(parents=True);p=source/'coverage.py';p.write_text('SCOPE=1')
    before=code_fingerprint(tmp_path);p.write_text('SCOPE=2')
    assert code_fingerprint(tmp_path)!=before

def evidence(tmp_path):
    source=tmp_path/'source';source.mkdir();module=source/'__init__.py';module.write_text('SYNTHETIC=True')
    report=tmp_path/'suite.xml';report.write_text('<testsuites><testsuite tests="1"><testcase name="synthetic"/></testsuite></testsuites>')
    (tmp_path/'imports.json').write_text(json.dumps({'code_sha256':'c'*64,'modules':[{'path':str(module),'sha256':digest(module.read_bytes())}]}))
    (tmp_path/'collection.json').write_text(json.dumps({'code_sha256':'c'*64,'fixture_sha256':fixture_fingerprint(tmp_path),'nodes':['test::synthetic'],
        'executed_nodes':['test::synthetic'],'subtest_nodes':[],'deselected':0,'xfail':0,'xpass':0}))
    return {'code_sha256':'c'*64,'suites':[{'lane':'library','junit':'suite.xml','result':junit_facts(report),
        'import_observations':'imports.json','collection_observations':'collection.json','expected_import_root':str(source)}]},source

def test_actual_receipts_are_read_and_verified(tmp_path):
    facts,source=evidence(tmp_path);verify_receipt_files(facts,tmp_path,{'library':source})
    assert facts['suites'][0]['imports_verified'] and facts['suites'][0]['evidence_verified']
    assert facts['suites'][0]['collected_nodes']==['test::synthetic']

@pytest.mark.parametrize('fault',['junit','outside_import','import_hash','stale_import','stale_collection','outside_evidence'])
def test_observed_evidence_rejects_tampering(tmp_path,fault):
    facts,source=evidence(tmp_path);suite=facts['suites'][0]
    if fault=='junit':(tmp_path/'suite.xml').write_text('<testsuites/>')
    elif fault=='outside_evidence':suite['junit']='../outside.xml'
    else:
        file=tmp_path/('collection.json' if fault=='stale_collection' else 'imports.json')
        value=json.loads(file.read_text())
        if fault=='outside_import':value['modules'][0]['path']=str(tmp_path/'outside.py')
        elif fault=='import_hash':value['modules'][0]['sha256']='d'*64
        else:value['code_sha256']='d'*64
        file.write_text(json.dumps(value))
    with pytest.raises(GateDenied):verify_receipt_files(facts,tmp_path,{'library':source})

def test_fixture_mutation_invalidates_actual_receipt(tmp_path):
    facts,source=evidence(tmp_path)
    fixtures=tmp_path/'tests/fixtures';fixtures.mkdir(parents=True);(fixtures/'input.json').write_text('{}')
    with pytest.raises(GateDenied):verify_receipt_files(facts,tmp_path,{'library':source},{'library':tmp_path})

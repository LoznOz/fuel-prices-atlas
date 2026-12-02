"""Receipt reuse must follow changed source, not self-referential enrolment."""
import json
from tools.engineering.gates import code_fingerprint,evidence_identity,evaluate
from tools.engineering.test_gates import accepted
from tools.engineering.gates import committed_inventory,digest
import subprocess

def policy(root,value):
    path=root/'engineering/policy.json';path.parent.mkdir(exist_ok=True,parents=True)
    path.write_text(json.dumps(value));return path

def test_receipt_and_owner_enrolment_do_not_invalidate_their_own_source(tmp_path):
    p=policy(tmp_path,{'functional_baseline':'a'*40,'require_independent_imports':True})
    before=code_fingerprint(tmp_path)
    value=json.loads(p.read_text());value.update(native_evidence={'linux-core':{'sha256':'b'*64}},
        expected_collections={'library':'c'*64},expected_fixture_profiles={'library':['d'*64]},
        metadata_evidence={'sha256':'e'*64},privacy_evidence={'sha256':'f'*64})
    p.write_text(json.dumps(value))
    decision=tmp_path/'docs/decisions/OWNER_DECISIONS_STARTUP04.json';decision.parent.mkdir(parents=True)
    decision.write_text(json.dumps({'approval':{'code_sha256':before}}))
    assert code_fingerprint(tmp_path)==before
    value['require_independent_imports']=False;p.write_text(json.dumps(value))
    assert code_fingerprint(tmp_path)!=before

def test_backend_receipts_reuse_unchanged_source_but_package_binds_ui_bytes(tmp_path):
    atlas=tmp_path/'atlas';lib=tmp_path/'library';lib.mkdir()
    component=atlas/'custom_components/example';component.mkdir(parents=True)
    python=component/'__init__.py';python.write_text('VERSION=1')
    ui=component/'panel.js';ui.write_text('version=1')
    before=evidence_identity(atlas,lib);ui.write_text('version=2')
    changed=evidence_identity(atlas,lib)
    assert before['lane_code_sha256']==changed['lane_code_sha256']
    assert before['code_sha256']!=changed['code_sha256']
    python.write_text('VERSION=2');changed_again=evidence_identity(atlas,lib)
    assert before['lane_code_sha256']['library']==changed_again['lane_code_sha256']['library']
    assert before['lane_code_sha256']['atlas']!=changed_again['lane_code_sha256']['atlas']

def test_lane_scopes_reject_stale_library_without_discarding_atlas(accepted):
    facts,policy=accepted;facts['lane_code_sha256']={'library':'a'*64,'atlas':'b'*64}
    for suite in facts['suites']:suite['code_sha256']=facts['lane_code_sha256'][suite['lane']]
    for row in facts['platforms'].values():row['code_sha256']='b'*64
    assert evaluate(facts,policy)['outcome']=='GO'
    facts['lane_code_sha256']['library']='d'*64
    assert evaluate(facts,policy)['gates'][3]['status']=='NO-GO'

def test_native_library_acceptance_cannot_use_atlas_or_stale_source(accepted):
    facts,policy=accepted;facts['lane_code_sha256']={'library':'a'*64,'atlas':'b'*64}
    for suite in facts['suites']:suite['code_sha256']=facts['lane_code_sha256'][suite['lane']]
    for row in facts['platforms'].values():row['code_sha256']='b'*64
    policy['required_platforms'].append('linux-library')
    facts['platforms']['linux-library']={'status':'PASS','native':True,'lane':'library','code_sha256':'a'*64}
    assert evaluate(facts,policy)['outcome']=='GO'
    facts['platforms']['linux-library']['code_sha256']='b'*64
    assert evaluate(facts,policy)['gates'][4]['status']=='NO-GO'
    del facts['platforms']['linux-library']
    assert evaluate(facts,policy)['gates'][4]['status']=='NO-GO'

def test_committed_bytes_detect_line_endings_hidden_by_clean_status(tmp_path):
    def git(*args):return subprocess.check_output(['git','-c','core.autocrlf=false','-C',str(tmp_path),*args])
    git('init','-q');source=tmp_path/'src/fuelpricesau';source.mkdir(parents=True)
    file=source/'__init__.py';file.write_bytes(b'SOURCE=1\r\n')
    git('add','src');git('-c','user.name=Codex','-c','user.email=codex@localhost','commit','-qm','Synthetic source bytes')
    inventory=committed_inventory(tmp_path,'HEAD','src/fuelpricesau')
    assert inventory['__init__.py']==digest(file.read_bytes())
    file.write_bytes(b'SOURCE=1\n')
    assert inventory['__init__.py']!=digest(file.read_bytes())

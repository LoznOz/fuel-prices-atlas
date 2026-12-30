"""The local verifier must not enrol inputs from a failed full run."""
import json

import pytest

from tools.engineering.verify_local import run_then_enrol


@pytest.mark.parametrize('failed',['library','atlas'])
@pytest.mark.parametrize('error',[RuntimeError,KeyboardInterrupt])
def test_failed_lane_leaves_both_policies_unchanged(tmp_path,failed,error):
    atlas=tmp_path/'atlas.json';library=tmp_path/'library.json'
    atlas.write_text('{"original":"atlas"}',encoding='utf-8')
    library.write_text('{"original":"library"}',encoding='utf-8')
    before=(atlas.read_bytes(),library.read_bytes());seen=[]
    def run(lane,collect,code):
        seen.append((lane,collect,code))
        if lane==failed:raise error('synthetic failure')
    identity={'lane_code_sha256':{'library':'lib','atlas':'atlas'}}
    proposed={'expected_collections':{'library':'new'},'expected_fixture_profiles':{'library':['new']}}
    with pytest.raises(error,match='synthetic failure'):
        run_then_enrol(run,('library','atlas'),identity,proposed,atlas,library)
    assert (atlas.read_bytes(),library.read_bytes())==before
    assert seen[-1][0]==failed


def test_success_enrols_only_after_both_lanes_and_preserves_library_evidence(tmp_path):
    atlas=tmp_path/'atlas.json';library=tmp_path/'library.json'
    atlas.write_text('{"original":"atlas"}',encoding='utf-8')
    library.write_text('{"role":"library","native_evidence":{"old":"retain"},"expected_fixture_profiles":{"library":["existing"]}}',encoding='utf-8')
    seen=[]
    def run(lane,collect,code):
        seen.append((lane,collect,code))
        assert json.loads(atlas.read_text())=={'original':'atlas'}
        assert json.loads(library.read_text())['native_evidence']=={'old':'retain'}
    identity={'lane_code_sha256':{'library':'lib','atlas':'atlas'}}
    proposed={'expected_collections':{'library':'new'},'expected_fixture_profiles':{'library':['new']}}
    run_then_enrol(run,('library','atlas'),identity,proposed,atlas,library)
    assert seen==[('library',False,'lib'),('atlas',False,'atlas')]
    assert json.loads(atlas.read_text())==proposed
    assert json.loads(library.read_text())=={'role':'library','native_evidence':{'old':'retain'},
        'expected_collections':{'library':'new'},'expected_fixture_profiles':{'library':['existing','new']}}


@pytest.mark.parametrize('changed',['atlas','library'])
def test_changed_policy_is_not_overwritten(tmp_path,changed):
    atlas=tmp_path/'atlas.json';library=tmp_path/'library.json'
    atlas.write_text('{"original":"atlas"}',encoding='utf-8')
    library.write_text('{"original":"library"}',encoding='utf-8')
    def run(lane,collect,code):
        if lane=='atlas':(atlas if changed=='atlas' else library).write_text('{"external":true}',encoding='utf-8')
    identity={'lane_code_sha256':{'library':'lib','atlas':'atlas'}}
    proposed={'expected_collections':{},'expected_fixture_profiles':{}}
    with pytest.raises(ValueError,match='verification_policy_changed_during_run'):
        run_then_enrol(run,('library','atlas'),identity,proposed,atlas,library)
    assert json.loads((atlas if changed=='atlas' else library).read_text())=={'external':True}
    assert json.loads((library if changed=='atlas' else atlas).read_text())=={'original': 'library' if changed=='atlas' else 'atlas'}


def test_failed_atomic_replace_retains_original_and_removes_temporary_file(tmp_path,monkeypatch):
    from tools.engineering import verify_local
    path=tmp_path/'policy.json';path.write_text('{"original":true}',encoding='utf-8')
    def fail(*_):raise OSError('synthetic replace failure')
    monkeypatch.setattr(verify_local.os,'replace',fail)
    with pytest.raises(OSError,match='synthetic replace failure'):
        verify_local.write_policy(path,{'new':True})
    assert json.loads(path.read_text())=={'original':True}
    assert sorted(p.name for p in tmp_path.iterdir())==['policy.json']


def test_atlas_policy_changed_since_collection_stops_before_full_run(tmp_path):
    atlas=tmp_path/'atlas.json';library=tmp_path/'library.json'
    atlas.write_text('{"new":true}',encoding='utf-8');library.write_text('{}',encoding='utf-8')
    called=[]
    with pytest.raises(ValueError,match='verification_policy_changed_during_run'):
        run_then_enrol(lambda *args:called.append(args),('atlas',),
            {'lane_code_sha256':{'atlas':'hash'}},{},atlas,library,expected_atlas=b'{"old":true}')
    assert called==[] and json.loads(atlas.read_text())=={'new':True}

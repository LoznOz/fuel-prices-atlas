"""Portable receipts are synthetic, source-bound and exclude runner data."""
import json
from pathlib import Path

import pytest

from tools.engineering.gates import canonical, code_fingerprint, digest, fixture_fingerprint, junit_facts
from tools.startup04_ci.portable_receipts import export, restore
from tools.engineering.verify_local import coordinator_mirrors


def sample(tmp_path, role='library'):
    root = tmp_path / 'source'
    base = 'src' if role == 'library' else 'custom_components/fuel_prices_atlas/_vendor'
    module = root / base / 'fuelpricesau/__init__.py'
    module.parent.mkdir(parents=True)
    module.write_text('synthetic = True\n', encoding='utf-8')
    policy = root / 'engineering/policy.json'
    policy.parent.mkdir()
    nodes = ['tests/test_example.py::test_synthetic']
    collections = {role: canonical(nodes)}
    profiles = {role: [fixture_fingerprint(root)]}
    if role == 'native':
        collections['atlas'] = canonical(['tests/test_other.py::test_full_atlas'])
        profiles['atlas'] = profiles['native']
    policy.write_text(json.dumps({'expected_collections': collections,
        'expected_fixture_profiles': profiles}), encoding='utf-8')
    code = code_fingerprint(root)
    source = tmp_path / 'private-runner'
    obs = source / (role + '-observations')
    obs.mkdir(parents=True)
    collection = {'code_sha256': code, 'fixture_sha256': fixture_fingerprint(root), 'nodes': nodes,
        'executed_nodes': nodes, 'subtest_nodes': [], 'deselected': 0, 'xfail': 0, 'xpass': 0, 'exitstatus': 0}
    (obs / 'collection.json').write_text(json.dumps(collection), encoding='utf-8')
    (obs / 'imports.json').write_text(json.dumps({'code_sha256': code, 'modules': [
        {'module': 'fuelpricesau', 'path': str(module), 'sha256': digest(module.read_bytes())}]}), encoding='utf-8')
    (source / (role + '.xml')).write_text('<testsuite tests="1" failures="0" errors="0" skipped="0" hostname="PRIVATE">'
        '<testcase classname="private.path" name="test_synthetic"><system-out>PRIVATE</system-out></testcase>'
        '</testsuite>', encoding='utf-8')
    (source / 'native-review.json').write_text(json.dumps({'status': 'PASS', 'role': 'atlas' if role == 'native' else role, 'facts': [
        {'code_sha256': code, 'collection_sha256': canonical(nodes), 'fixture_sha256': fixture_fingerprint(root)}],
        'files': {role + '.xml': digest((source / (role + '.xml')).read_bytes())}}), encoding='utf-8')
    return root, source, module


def test_atlas_native_exports_only_the_bound_native_collection(tmp_path):
    root, source, module = sample(tmp_path, 'native')
    portable, restored = tmp_path / 'portable', tmp_path / 'restored'
    export(source, root, portable, 'atlas')
    restore(portable, root, restored, 'native')
    assert Path(json.loads((restored / 'imports.json').read_text())['modules'][0]['path']) == module
    with pytest.raises(ValueError, match='policy mismatch'):
        restore(portable, root, tmp_path / 'not-full-atlas', 'atlas')
    with pytest.raises(ValueError, match='repository'):
        export(source, root, tmp_path / 'not-a-repository', 'native')


def test_atlas_native_rejects_unbound_or_failing_evidence(tmp_path):
    root, source, _ = sample(tmp_path, 'native')
    report_path = source / 'native-review.json'
    report = json.loads(report_path.read_text())
    report['facts'][0]['collection_sha256'] = 'wrong'
    report_path.write_text(json.dumps(report))
    with pytest.raises(ValueError, match='does not bind'):
        export(source, root, tmp_path / 'unbound', 'atlas')
    report['facts'][0]['collection_sha256'] = canonical(['tests/test_example.py::test_synthetic'])
    report['status'] = 'FAIL'
    report_path.write_text(json.dumps(report))
    with pytest.raises(ValueError, match='complete native'):
        export(source, root, tmp_path / 'failed', 'atlas')


def test_contribution_export_records_complete_atlas_without_native_claim(tmp_path):
    root, source, module = sample(tmp_path, 'atlas')
    (source / 'native-review.json').unlink()
    portable, restored = tmp_path / 'portable', tmp_path / 'restored'
    export(source, root, portable, 'atlas', contribution=True)
    restore(portable, root, restored, 'atlas')
    assert Path(json.loads((restored / 'imports.json').read_text())['modules'][0]['path']) == module
    with pytest.raises(ValueError):
        export(source, root, tmp_path / 'wrong-role', 'library', contribution=True)


def test_coordinator_mirror_allows_only_reviewed_split():
    atlas = (Path(__file__).resolve().parents[1] / 'startup04_ci/run_linux.py').read_text().splitlines()
    library = atlas.copy()
    comments = ["        # The complete Atlas suite, including its real Node checks, is recorded",
                "        # by Contribution. This namespace remains dedicated to native cases and",
                "        # Core lifecycle; its subprocess guard is not widened for Node."]
    index = library.index(comments[0])
    library[index:index + 3] = ["        child('atlas','pytest_worker.py',root,'atlas',out)",
                                 "        facts.append(verified_suite(root,'atlas',out))"]
    assert coordinator_mirrors(atlas, library)
    library.append('unexpected change')
    assert not coordinator_mirrors(atlas, library)


def test_native_split_retains_ed32_cases_without_granting_node():
    from tools.startup04_ci import native_cases, native_guard
    assert callable(native_cases.test_native_v2_keeps_bounded_generations_and_restores_exact_accounting)
    assert callable(native_cases.test_post_ready_maintenance_uses_native_ha_executor)
    assert not native_guard.verification_process('subprocess.Popen', ('node',))


def test_export_strips_private_details_and_rebinds_verified_source(tmp_path):
    root, source, module = sample(tmp_path)
    collection_path = source / 'library-observations/collection.json'
    collection = json.loads(collection_path.read_text())
    collection['unreviewed'] = 'PRIVATE'
    collection_path.write_text(json.dumps(collection))
    import_path = source / 'library-observations/imports.json'
    imports = json.loads(import_path.read_text())
    imports['modules'][0]['module'] = 'custom_components.fuel_prices_atlas._vendor.fuelpricesau'
    import_path.write_text(json.dumps(imports))
    portable, restored = tmp_path / 'portable', tmp_path / 'restored'
    export(source, root, portable, 'library')
    assert 'PRIVATE' not in (portable / 'junit.xml').read_text(encoding='utf-8')
    assert 'PRIVATE' not in (portable / 'collection.json').read_text(encoding='utf-8')
    assert str(tmp_path) not in (portable / 'imports.json').read_text(encoding='utf-8')
    restore(portable, root, restored, 'library')
    assert junit_facts(restored / 'junit.xml')['tests'] == 1
    assert Path(json.loads((restored / 'imports.json').read_text())['modules'][0]['path']) == module


def test_rebinding_rejects_tampered_test_outcomes(tmp_path):
    root, source, _ = sample(tmp_path)
    portable = tmp_path / 'portable'
    export(source, root, portable, 'library')
    path = portable / 'junit.xml'
    path.write_text(path.read_text().replace('failures="0"', 'failures="1"'))
    with pytest.raises(ValueError):
        restore(portable, root, tmp_path / 'restored', 'library')


def test_rejects_missing_failure_stale_and_unapproved_evidence(tmp_path):
    root, source, module = sample(tmp_path)
    xml = source / 'library.xml'
    xml.write_text(xml.read_text().replace('failures="0"', 'failures="1"'))
    with pytest.raises(ValueError):
        export(source, root, tmp_path / 'failure', 'library')
    xml.write_text(xml.read_text().replace('failures="1"', 'failures="0"'))
    module.write_text('changed', encoding='utf-8')
    with pytest.raises(ValueError):
        export(source, root, tmp_path / 'stale', 'library')


def test_rebinding_rejects_path_escape_and_changed_source(tmp_path):
    root, source, module = sample(tmp_path)
    portable = tmp_path / 'portable'
    export(source, root, portable, 'library')
    path = portable / 'imports.json'
    data = json.loads(path.read_text())
    data['modules'][0]['relative_path'] = '../outside.py'
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError):
        restore(portable, root, tmp_path / 'escape', 'library')
    data['modules'][0]['relative_path'] = 'fuelpricesau/__init__.py'
    path.write_text(json.dumps(data))
    module.write_text('changed', encoding='utf-8')
    with pytest.raises(ValueError):
        restore(portable, root, tmp_path / 'changed', 'library')

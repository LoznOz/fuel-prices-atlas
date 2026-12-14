"""Portable receipts are synthetic, source-bound and exclude runner data."""
import json
from pathlib import Path

import pytest

from tools.engineering.gates import canonical, code_fingerprint, digest, fixture_fingerprint, junit_facts
from tools.startup04_ci.portable_receipts import export, restore


def sample(tmp_path):
    root = tmp_path / 'source'
    module = root / 'src/fuelpricesau/__init__.py'
    module.parent.mkdir(parents=True)
    module.write_text('synthetic = True\n', encoding='utf-8')
    policy = root / 'engineering/policy.json'
    policy.parent.mkdir()
    nodes = ['tests/test_example.py::test_synthetic']
    policy.write_text(json.dumps({'expected_collections': {'library': canonical(nodes)},
        'expected_fixture_profiles': {'library': [fixture_fingerprint(root)]}}), encoding='utf-8')
    code = code_fingerprint(root)
    source = tmp_path / 'private-runner'
    obs = source / 'library-observations'
    obs.mkdir(parents=True)
    collection = {'code_sha256': code, 'fixture_sha256': fixture_fingerprint(root), 'nodes': nodes,
        'executed_nodes': nodes, 'subtest_nodes': [], 'deselected': 0, 'xfail': 0, 'xpass': 0, 'exitstatus': 0}
    (obs / 'collection.json').write_text(json.dumps(collection), encoding='utf-8')
    (obs / 'imports.json').write_text(json.dumps({'code_sha256': code, 'modules': [
        {'module': 'fuelpricesau', 'path': str(module), 'sha256': digest(module.read_bytes())}]}), encoding='utf-8')
    (source / 'library.xml').write_text('<testsuite tests="1" failures="0" errors="0" skipped="0" hostname="PRIVATE">'
        '<testcase classname="private.path" name="test_synthetic"><system-out>PRIVATE</system-out></testcase>'
        '</testsuite>', encoding='utf-8')
    (source / 'native-review.json').write_text(json.dumps({'status': 'PASS', 'role': 'library', 'facts': [
        {'code_sha256': code, 'collection_sha256': canonical(nodes), 'fixture_sha256': fixture_fingerprint(root)}],
        'files': {'library.xml': digest((source / 'library.xml').read_bytes())}}), encoding='utf-8')
    return root, source, module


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

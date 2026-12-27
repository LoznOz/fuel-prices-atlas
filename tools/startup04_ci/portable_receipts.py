"""Export approved synthetic test observations without runner paths or logs.

The export supplements, never replaces, independent review and G-01..G-06.
It is intended only for a guarded, exact-source native acceptance dispatch.
"""
from __future__ import annotations

import json
from pathlib import Path
import re
import xml.etree.ElementTree as ET

from tools.engineering.gates import canonical, code_fingerprint, digest, fixture_fingerprint, junit_facts

MODULE = re.compile(r'(?:custom_components\.fuel_prices_atlas\._vendor\.)?(fuelpricesau|nsw_tas_fuel)(\.[A-Za-z_][A-Za-z_0-9]*)*')


def _source(root, role):
    if role not in ('atlas', 'library', 'native'):
        raise ValueError('unsupported lane')
    return root / ('src' if role == 'library' else 'custom_components/fuel_prices_atlas/_vendor')


def export(source, root, destination, role, *, contribution=False):
    source, root, destination = map(lambda p: Path(p).resolve(), (source, root, destination))
    if role not in ('atlas', 'library'):
        raise ValueError('export role identifies the repository')
    if destination.exists():
        raise ValueError('destination already exists')
    policy = json.loads((root / 'engineering/policy.json').read_text(encoding='utf-8'))
    code = code_fingerprint(root)
    report = None if contribution else json.loads((source / 'native-review.json').read_text(encoding='utf-8'))
    if contribution and role != 'atlas':
        raise ValueError('Contribution covers the Atlas lane only')
    if report is not None and (report.get('status') != 'PASS' or report.get('role') != role):
        raise ValueError('complete native run required')
    # Atlas native acceptance deliberately runs its native collection in the
    # isolated namespace; Contribution separately runs the full Atlas suite.
    lane = 'native' if role == 'atlas' and not contribution else role
    observations = source / (lane + '-observations')
    collected = json.loads((observations / 'collection.json').read_text(encoding='utf-8'))
    imports = json.loads((observations / 'imports.json').read_text(encoding='utf-8'))
    nodes, executed, subtests = (collected[key] for key in ('nodes', 'executed_nodes', 'subtest_nodes'))
    if (collected['code_sha256'] != code or imports['code_sha256'] != code
            or collected['fixture_sha256'] != fixture_fingerprint(root)
            or collected['fixture_sha256'] not in policy['expected_fixture_profiles'][lane]
            or canonical(nodes) != policy['expected_collections'][lane]
            or not nodes or len(nodes) != len(set(nodes)) or set(nodes) != set(executed)
            or len(executed) != len(nodes) or not set(subtests) <= set(nodes)
            or any(collected[key] for key in ('deselected', 'xfail', 'xpass', 'exitstatus'))):
        raise ValueError('source or complete approved collection mismatch')
    if report is not None and not any(row.get('code_sha256') == code and row.get('collection_sha256') == canonical(nodes)
               and row.get('fixture_sha256') == collected['fixture_sha256'] for row in report.get('facts', [])):
        raise ValueError('native report does not bind the observed suite')
    if any(not isinstance(node, str) or len(node) > 1000 or any(ord(c) < 32 for c in node) for node in nodes):
        raise ValueError('invalid test node')
    junit_path = source / (lane + '.xml')
    facts = junit_facts(junit_path)
    if (any(facts[k] for k in ('failures', 'errors', 'skipped'))
            or facts['case_records'] != len(nodes) or facts['tests'] != len(nodes) + len(subtests)
            or (report is not None and report.get('files', {}).get(lane + '.xml') != facts['sha256'])):
        raise ValueError('incomplete or failing JUnit')
    suite = ET.Element('testsuite', {key: str(facts[key]) for key in ('tests', 'failures', 'errors', 'skipped')})
    for case in ET.parse(junit_path).getroot().iter('testcase'):
        name = case.get('name', '')
        if (not name or not any(name in node for node in nodes)
                or any(child.tag in ('failure', 'error', 'skipped') for child in case)):
            raise ValueError('unapproved JUnit case name')
        ET.SubElement(suite, 'testcase', {'name': name})
    base = _source(root, role).resolve()
    rows = []
    for row in imports['modules']:
        module, path = row['module'], Path(row['path']).resolve()
        match = MODULE.fullmatch(module)
        if not match:
            raise ValueError('unexpected module')
        relative = path.relative_to(base)
        if relative.parts[0] != match.group(1) or path.suffix != '.py' or digest(path.read_bytes()) != row['sha256']:
            raise ValueError('import source mismatch')
        rows.append({'module': module, 'relative_path': relative.as_posix(), 'sha256': row['sha256']})
    if not rows:
        raise ValueError('no imports observed')
    destination.mkdir(parents=True)
    allowed = ('code_sha256', 'fixture_sha256', 'nodes', 'executed_nodes', 'subtest_nodes',
               'deselected', 'xfail', 'xpass', 'exitstatus')
    (destination / 'collection.json').write_text(json.dumps({key: collected[key] for key in allowed}, indent=2), encoding='utf-8')
    (destination / 'imports.json').write_text(json.dumps({'code_sha256': code, 'modules': rows}, indent=2), encoding='utf-8')
    ET.ElementTree(suite).write(destination / 'junit.xml', encoding='utf-8', xml_declaration=True)


def restore(portable, root, destination, role):
    """Rebind reviewed portable imports to independently inspected local bytes."""
    portable, root, destination = map(lambda p: Path(p).resolve(), (portable, root, destination))
    if destination.exists():
        raise ValueError('destination already exists')
    policy = json.loads((root / 'engineering/policy.json').read_text(encoding='utf-8'))
    code = code_fingerprint(root)
    collection = json.loads((portable / 'collection.json').read_text(encoding='utf-8'))
    imports = json.loads((portable / 'imports.json').read_text(encoding='utf-8'))
    if (collection['code_sha256'] != code or imports['code_sha256'] != code
            or canonical(collection['nodes']) != policy['expected_collections'][role]
            or collection['fixture_sha256'] != fixture_fingerprint(root)
            or collection['fixture_sha256'] not in policy['expected_fixture_profiles'][role]
            or not collection['nodes'] or len(collection['nodes']) != len(set(collection['nodes']))
            or len(collection['executed_nodes']) != len(collection['nodes'])
            or set(collection['executed_nodes']) != set(collection['nodes'])
            or not set(collection['subtest_nodes']) <= set(collection['nodes'])
            or any(collection[key] for key in ('deselected', 'xfail', 'xpass', 'exitstatus'))):
        raise ValueError('portable source or policy mismatch')
    facts = junit_facts(portable / 'junit.xml')
    if (any(facts[key] for key in ('failures', 'errors', 'skipped'))
            or facts['case_records'] != len(collection['nodes'])
            or facts['tests'] != len(collection['nodes']) + len(collection['subtest_nodes'])):
        raise ValueError('portable JUnit mismatch')
    for case in ET.parse(portable / 'junit.xml').getroot().iter('testcase'):
        if (not case.get('name') or not any(case.get('name') in node for node in collection['nodes'])
                or any(child.tag in ('failure', 'error', 'skipped') for child in case)):
            raise ValueError('unapproved portable JUnit case')
    base = _source(root, role).resolve()
    rows = []
    for row in imports['modules']:
        module, relative = row['module'], Path(row['relative_path'])
        match = MODULE.fullmatch(module)
        if (not match
                or relative.is_absolute() or '..' in relative.parts or not relative.parts
                or relative.parts[0] != match.group(1)):
            raise ValueError('unsafe portable module')
        path = (base / relative).resolve()
        if not path.is_relative_to(base) or path.suffix != '.py' or digest(path.read_bytes()) != row['sha256']:
            raise ValueError('local import source mismatch')
        rows.append({'module': module, 'path': str(path), 'sha256': row['sha256']})
    if not rows:
        raise ValueError('no imports observed')
    destination.mkdir(parents=True)
    (destination / 'collection.json').write_text(json.dumps(collection, indent=2), encoding='utf-8')
    (destination / 'imports.json').write_text(json.dumps({'code_sha256': code, 'modules': rows}, indent=2), encoding='utf-8')
    (destination / 'junit.xml').write_bytes((portable / 'junit.xml').read_bytes())


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('action', choices=('export', 'restore'))
    parser.add_argument('--source', required=True)
    parser.add_argument('--root', required=True)
    parser.add_argument('--destination', required=True)
    parser.add_argument('--role', choices=('atlas', 'library', 'native'), required=True)
    parser.add_argument('--contribution', action='store_true')
    args = parser.parse_args()
    if args.action == 'export':
        if args.role == 'native': parser.error('export role identifies the repository')
        export(args.source, args.root, args.destination, args.role, contribution=args.contribution)
    else:
        if args.contribution: parser.error('--contribution is for export only')
        restore(args.source, args.root, args.destination, args.role)

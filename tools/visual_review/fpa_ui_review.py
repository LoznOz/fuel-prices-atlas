"""On-demand review of existing FPA builds with persistent local owner decisions."""
from argparse import ArgumentParser
from contextlib import contextmanager, suppress
from datetime import datetime, timezone, timedelta
from hashlib import sha256
from html import escape
from http.server import BaseHTTPRequestHandler, HTTPServer
from io import BytesIO
import json
import os
from pathlib import Path, PurePosixPath
import re
import secrets
import shutil
import socket
import subprocess
import sys
from struct import unpack
from tempfile import NamedTemporaryFile
from urllib.parse import parse_qs, urlsplit
from zipfile import ZipFile

try:
    import help_review
except ModuleNotFoundError:
    from tools.visual_review import help_review


HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
SCREENS = json.loads((HERE / 'screens.json').read_text(encoding='utf-8-sig'))
DEVICES = {'desktop': 'Desktop PC', 'ipad': 'iPad / tablet', 'phone': 'Phone'}
DECISIONS = ('Approved', 'Rejected', 'Changes required', 'Deferred')
SCHEMA = 'fpa.ui-review.v1'
COMPONENT = 'custom_components/fuel_prices_atlas'
# Development-only fixture omitted from the accepted Atlas package.
SOURCE_ONLY = {f'{COMPONENT}/_vendor/fuelpricesau/fuelcheck_fixture.py'}
MANIFEST = 'review-manifest.json'
DEFAULT_REVIEW = 'verified-default.json'
VERIFICATION = 'source-verification.json'
LAUNCH_ERROR = 'review-launch-error.json'


def now():
    return datetime.now(timezone.utc).isoformat()


def export_filename(manifest, extension, kind='', sequence=1, offset=None):
    revision = manifest['revision']
    if not REVISION_NAME.fullmatch(revision) or extension not in ('.md', '.json') or kind not in ('', 'Decisions', 'Help'):
        raise ValueError('Invalid review export name')
    if offset is not None and not -840 <= offset <= 840:
        raise ValueError('Invalid local time offset')
    instant = datetime.fromisoformat(now())
    local = instant.astimezone(timezone(timedelta(minutes=-offset))) if offset is not None else instant.astimezone()
    stamp = local.strftime('%Y-%m-%d_%H-%M-%S')
    label = kind + '_' if kind else ''
    suffix = f'_{sequence:02d}' if sequence > 1 else ''
    dev = re.search(r'\.dev(\d+)(?:[.+-]|$)', manifest.get('after', {}).get('version', ''))
    revision = 'Dev' + dev[1] if dev and not manifest.get('review') else revision
    return f'FPA_UI_Review_{revision}_{label}{stamp}{suffix}{extension}'


def write_export(workspace, manifest, content, extension, kind='', offset=None):
    # Exclusive creation protects retained exports across processes and restarts.
    directory = workspace / 'exports'
    directory.mkdir(exist_ok=True)
    sequence = 1
    while True:
        filename = export_filename(manifest, extension, kind, sequence, offset)
        try:
            with (directory / filename).open('xb') as stream:
                stream.write(content)
                stream.flush()
                os.fsync(stream.fileno())
            return filename
        except FileExistsError:
            sequence += 1


def load(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def atomic_json(path, value):
    with NamedTemporaryFile(mode='w', encoding='utf-8', dir=path.parent,
                            prefix='.pending-', delete=False, newline='\n') as stream:
        temporary = Path(stream.name)
        json.dump(value, stream, ensure_ascii=False, indent=2)
        stream.write('\n')
        stream.flush()
        os.fsync(stream.fileno())
    try:
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def digest(data):
    return sha256(data).hexdigest()


def git_executable():
    configured = os.environ.get('FPA_REVIEW_GIT') or shutil.which('git')
    if configured:
        return configured
    candidates = (Path(os.environ.get('ProgramFiles', '')) / 'Git/cmd/git.exe',
                  Path.home() / '.cache/codex-runtimes/codex-primary-runtime/dependencies/native/git/cmd/git.exe')
    return next((str(path) for path in candidates if path.is_file()), 'git')


def git(worktree, *args):
    result = subprocess.run([git_executable(), '-c', f'safe.directory={worktree.as_posix()}',
                             '-C', str(worktree), *args], capture_output=True,
                            text=True, check=False, timeout=30,
                            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    if result.returncode:
        raise ValueError('Accepted worktree could not be verified')
    return result.stdout.strip()


def verify_source(expected):
    worktree = Path(expected['source_path']).resolve(strict=True)
    if Path(git(worktree, 'rev-parse', '--show-toplevel')).resolve() != worktree:
        raise ValueError('Expected path is not the accepted worktree root')
    commit = git(worktree, 'rev-parse', 'HEAD')
    if commit != expected['commit']:
        raise ValueError('Accepted worktree commit mismatch')
    if load(worktree / COMPONENT / 'manifest.json')['version'] != expected['version']:
        raise ValueError('Accepted worktree version mismatch')
    package = Path(expected['package_path']).read_bytes()
    if digest(package) != expected['package_sha256']:
        raise ValueError('Accepted package checksum mismatch')
    committed = set(git(worktree, 'ls-tree', '-r', '--name-only', commit, '--', COMPONENT).splitlines())
    if git(worktree, 'status', '--porcelain', '--untracked-files=no', '--', COMPONENT):
        raise ValueError('Accepted component has tracked changes')
    published = expected.get('source_kind') == 'published_release'
    if published:
        record = load(Path(expected['publication_record_path']))
        if (record.get('schema') != 'fpa.published-release-source.v1'
                or record.get('repository_id') != 1481403530
                or record.get('version') != expected['version'] or record.get('commit') != commit
                or record.get('archive_sha256') != expected['package_sha256']
                or record.get('draft') is not False or record.get('immutable') is not True
                or digest(Path(expected['publication_record_path']).read_bytes()) != expected['publication_record_sha256']):
            raise ValueError('Published release provenance mismatch')
    with ZipFile(BytesIO(package)) as archive:
        if published:
            members = published_members(archive)
            if set(members) != committed:
                raise ValueError('Published archive inventory differs from Git component')
            hashes = {}
            for name, member in members.items():
                original = archive.read(member)
                if (worktree / name).read_bytes() != original:
                    raise ValueError(f'Published component file differs from source: {name}')
                hashes[name] = digest(original)
            return hashes
        names = [item.filename for item in archive.infolist() if not item.is_dir()]
        if len(names) != len(set(names)) or not set(names) <= committed or committed - set(names) - SOURCE_ONLY:
            raise ValueError('Accepted package inventory differs from the Git component')
        hashes = {}
        for name in names:
            original = archive.read(name)
            if (worktree / name).read_bytes() != original:
                raise ValueError(f'Accepted component file differs from package: {name}')
            hashes[name] = digest(original)
    return hashes


def published_members(archive):
    """Map a GitHub source archive to its one component without repackaging it."""
    names = archive.namelist()
    if len(names) != len(set(names)):
        raise ValueError('Duplicate published archive entries')
    roots = set()
    result = {}
    for entry in archive.infolist():
        name = entry.filename
        parts = PurePosixPath(name).parts
        if (not parts or name.startswith('/') or '..' in parts or ':' in name or '\\' in name
                or (entry.external_attr >> 16) & 0o170000 == 0o120000):
            raise ValueError('Unsafe published archive entry')
        roots.add(parts[0])
        if len(parts) > 2 and parts[1] == 'custom_components':
            if parts[2] != 'fuel_prices_atlas':
                raise ValueError('Published archive contains another integration')
            if not entry.is_dir():
                normalized = '/'.join(parts[1:])
                if normalized in result:
                    raise ValueError('Duplicate normalized component entry')
                result[normalized] = name
    if len(roots) != 1 or f'{COMPONENT}/manifest.json' not in result:
        raise ValueError('Published archive requires one root and FPA component')
    return result


def verify_capture(run, manifest, expected, hashes):
    after = manifest['after']
    if after['version'] != expected['version'] or after['source_sha256'] != expected['package_sha256']:
        raise ValueError('Captured version or package differs from the accepted build')
    if after['errors'] or not after['assets'] or not manifest['items']:
        raise ValueError('Accepted review capture is incomplete')
    for name, checksum in after['assets'].items():
        if hashes.get(f'{COMPONENT}/{name}') != checksum:
            raise ValueError(f'Captured asset differs from the accepted build: {name}')
    rendered = run / 'after' / 'package'
    for name, checksum in hashes.items():
        if digest((rendered / name).read_bytes()) != checksum:
            raise ValueError(f'Rendered package differs from the accepted build: {name}')
    for item in manifest['items'].values():
        if not (item['captures']['after'] or {}).get('path'):
            raise ValueError('Accepted review capture is incomplete')
        for capture in item['captures'].values():
            if capture and capture.get('path'):
                capture_bytes(run, capture)


def verify_capture_conditions(manifest):
    """Accept the displayed capture objective, not just matching preview bytes."""
    expected = {f'{device}.{screen}' for device in DEVICES for screen, *_ in SCREENS}
    if set(manifest['items']) != expected:
        raise ValueError('Displayed capture inventory does not cover the review screens')
    for identity, item in manifest['items'].items():
        state = (item['captures']['after'] or {}).get('capture_state', {})
        if state.get('contract') != 'fpa.capture.resting.v2' or state.get('rootFontSize') != '14px':
            raise ValueError('Displayed capture lacks the HA resting-state contract: ' + identity)
        if state.get('animations') != 0 or state.get('hoveredControls'):
            raise ValueError('Displayed capture has unsettled/hover state: ' + identity)
        if any(not n.get('insideDialog') for n in state.get('focusVisible', [])):
            raise ValueError('Displayed capture has artificial keyboard focus: ' + identity)
        if state.get('viewport') != item['captures']['after']['viewport'] or state.get('devicePixelRatio') != 1 or state.get('zoom') != 1:
            raise ValueError('Displayed capture dimensions/scale mismatch: ' + identity)
        if identity.endswith('.overview'):
            if state.get('section') != 'home' or not any(b['label'] == 'Nearest' and b['pressed'] == 'true' for g in state.get('groups', []) for b in g['buttons']):
                raise ValueError('Overview capture is not the Nearest startup screen: ' + identity)
        for group in state.get('groups', []):
            classes = group.get('className', '').split()
            if not classes or 'sliding-selection' in classes:
                # Historical captures retain their exact moving-indicator contract.
                matrix = re.fullmatch(r'matrix\(([^)]+)\)', group['before']['transform'])
                if not matrix or abs(float(matrix[1].split(',')[4]) - float(group['left'].removesuffix('px'))) > 0.1:
                    raise ValueError('Displayed selection indicator is unsettled: ' + identity)
            elif 'search-order' in classes:
                selected = [button for button in group['buttons'] if button['pressed'] == 'true']
                if not selected and 'search-actions' in classes:
                    continue  # Edit search/Home are actions, never selectable modes.
                if len(selected) != 1:
                    raise ValueError('Displayed selection must identify one mode: ' + identity)
                style = selected[0].get('style', {})
                colour = style.get('borderColor', '')
                if (style.get('borderWidth') != '2px' or not colour or colour == 'transparent'
                        or re.search(r'rgba\([^)]*,\s*0(?:\.0+)?\)', colour)):
                    raise ValueError('Displayed selected button border is incomplete: ' + identity)
            else:
                raise ValueError('Unknown displayed selection contract: ' + identity)


def capture_bytes(run, capture):
    image = (run / capture['path']).resolve()
    if not image.is_relative_to(run.resolve()):
        raise ValueError('Capture path is outside the review')
    raw = image.read_bytes()
    if digest(raw) != capture['sha256']:
        raise ValueError('Capture checksum mismatch')
    return raw


def activate(workspace, revision, expected):
    with history_lock(workspace / 'delivery.json'):
        return _activate(workspace, revision, expected)


def _activate(workspace, revision, expected):
    manifest_path = workspace / 'runs' / revision / MANIFEST
    checksum = digest(manifest_path.read_bytes())
    run, manifest = review_run(workspace / 'runs', revision)
    info = manifest.get('review')
    if info and (info['source_commit'] != expected['commit']
                 or info['version'] != expected['version']
                 or info['status'] == 'published_release' and expected.get('source_kind') != 'published_release'):
        raise ValueError('Review identity does not match verified source')
    hashes = verify_source(expected)
    verify_capture(run, manifest, expected, hashes)
    verify_capture_conditions(manifest)
    if not manifest.get('fidelity'):
        raise ValueError('Delivery review requires a provenance-bound frontend preview')
    preview_asset(run, manifest, '/preview-panel.js', proof=expected)
    if digest(manifest_path.read_bytes()) != checksum:
        raise ValueError('Review manifest changed during activation')
    proof = dict(
        **expected, revision=revision, verified_at=now(), files=len(hashes),
        manifest_sha256=checksum)
    atomic_json(run / VERIFICATION, proof)
    atomic_json(workspace / DEFAULT_REVIEW, proof)


def verified_default(workspace):
    marker = workspace / DEFAULT_REVIEW
    if not marker.exists():
        return None
    expected = load(marker)
    run, manifest = review_run(workspace / 'runs', expected['revision'], expected)
    verify_capture(run, manifest, expected, verify_source(expected))
    if manifest.get('fidelity'):
        preview_asset(run, manifest, '/preview-panel.js')
    return expected


def refresh_preview(workspace, revision, node):
    with history_lock(workspace / 'delivery.json'):
        return _refresh_preview(workspace, revision, node)


def _refresh_preview(workspace, revision, node):
    """Add a verified preview without replacing historical captures or decisions."""
    run, manifest = review_run(workspace / 'runs', revision)
    old = load(run / VERIFICATION)
    expected = {k: old[k] for k in ('source_path','package_path','version','commit','package_sha256')}
    hashes = verify_source(expected)
    verify_capture(run, manifest, expected, hashes)
    # Retain previous metadata and owner records before the additive transition.
    backup = run / ('fidelity-' + datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ'))
    backup.mkdir()
    for source in (run / MANIFEST, run / VERIFICATION, workspace / DEFAULT_REVIEW,
                   workspace / 'decisions.json', workspace / 'help-decisions.json'):
        if source.is_file():
            (backup / source.name).write_bytes(source.read_bytes())
    target = backup / 'preview-fixture.js'
    env = {**os.environ, 'FPA_COMPONENT': str(run / 'after' / 'package' / COMPONENT),
           'FPA_UI_TEMP': str(backup / 'synthetic-temp')}
    subprocess.run([node, str(HERE / 'preview_fixture.cjs'), str(target)],
                   cwd=REPO, env=env, check=True, timeout=30,
                   creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    manifest.pop('verification', None)
    manifest.pop('verification_notes', None)
    manifest['after']['assets'] = {name.removeprefix(COMPONENT + '/'): checksum for name, checksum in hashes.items()}
    manifest['fidelity'] = dict(fixture_path=target.relative_to(run).as_posix(),
                               fixture_sha256=digest(target.read_bytes()),
                               renderer_sha256={p.relative_to(REPO).as_posix(): digest(p.read_bytes()) for p in (
                                   HERE/'preview_fixture.cjs', REPO/'tools/fpa_dev63/test_ui.cjs')},
                               limitations='Synthetic backend/data; HA map/native backend/custom theme not reproduced. Historical screenshots retain fixed dark palette. Physical parity unconfirmed.')
    # Preflight before replacing metadata; original captures/history never change.
    preview_asset(run, manifest, '/preview-panel.js', proof=expected)
    proof = dict(**expected, revision=revision, verified_at=now(), files=len(hashes),
                 manifest_sha256=None)
    is_default = load(workspace / DEFAULT_REVIEW)['revision'] == revision
    try:
        atomic_json(run / MANIFEST, manifest)
        proof['manifest_sha256'] = digest((run / MANIFEST).read_bytes())
        atomic_json(run / VERIFICATION, proof)
        if is_default:
            atomic_json(workspace / DEFAULT_REVIEW, proof)
    except OSError:
        # Normal write failures restore retained metadata. A process crash fails
        # closed on the checksum until the retained backup is restored.
        for name in (MANIFEST, VERIFICATION):
            atomic_json(run / name, load(backup / name))
        raise
    return backup


def refresh_captures(workspace, revision, staging):
    """Publish a corrected displayed-picture set, preserving all earlier files."""
    with history_lock(workspace / 'delivery.json'):
        run, old_manifest = review_run(workspace / 'runs', revision)
        old = load(run / VERIFICATION)
        expected = {k: old[k] for k in ('source_path','package_path','version','commit','package_sha256')}
        hashes = verify_source(expected)
        manifest = load(staging / MANIFEST)
        if manifest['revision'] != revision:
            raise ValueError('Corrected capture revision mismatch')
        verify_capture(staging, manifest, expected, hashes)
        verify_capture_conditions(manifest)
        preview_asset(staging, manifest, '/preview-panel.js', proof=expected)
        destination = run / 'corrections' / ('Parity02-' + datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ'))
        destination.mkdir(parents=True)
        for source in (run/MANIFEST, run/VERIFICATION, run/'help-manifest.json', workspace/DEFAULT_REVIEW,
                       workspace/'decisions.json', workspace/'help-decisions.json'):
            if source.is_file():
                (destination / source.name).write_bytes(source.read_bytes())
        for side in ('before','after'):
            for name in ('images','help-images'):
                if (staging/side/name).is_dir():
                    shutil.copytree(staging/side/name,destination/side/name)
            for name in ('preview-fixture.js','captures.json','help.json','renderer.log'):
                if (staging/side/name).is_file():
                    (destination/side).mkdir(exist_ok=True,parents=True)
                    shutil.copy2(staging/side/name,destination/side/name)
        prefix = destination.relative_to(run).as_posix() + '/'
        for item in manifest['items'].values():
            for cap in item['captures'].values():
                if cap and cap.get('path'):
                    cap['path'] = prefix + cap['path']
        manifest['fidelity']['fixture_path'] = prefix + manifest['fidelity']['fixture_path']
        manifest['visual_acceptance'] = {'status':'awaiting_owner','objective':'Displayed Dev74 Fuel overview startup, dark, Nearest, normal resting state; owner-supplied physical reference',
                                       'previous_96':'Preview-only comparisons did not meet this objective'}
        manifest['verification_notes'] = ['Corrected displayed pictures — awaiting explicit owner visual acceptance. Original screenshots and all feedback remain retained. Keyboard states are tested separately; no FPA styles are overridden.']
        help_manifest = load(staging/'help-manifest.json')
        for item in help_manifest['items'].values():
            for pair in item['captures'].values():
                for cap in pair.values():
                    if cap and cap.get('path'):
                        cap['path'] = prefix + cap['path']
                        capture_bytes(run,cap)
        verify_capture(run, manifest, expected, hashes)
        proof = dict(**expected, revision=revision, verified_at=now(), files=len(hashes), manifest_sha256=None)
        is_default = load(workspace/DEFAULT_REVIEW)['revision'] == revision
        atomic_json(run/'help-manifest.json',help_manifest)
        atomic_json(run/MANIFEST,manifest)
        proof['manifest_sha256'] = digest((run/MANIFEST).read_bytes())
        atomic_json(run/VERIFICATION,proof)
        if is_default:
            atomic_json(workspace/DEFAULT_REVIEW,proof)
        return destination


def component(source, destination, published=False):
    if source.is_dir():
        candidates = [source, *(source / 'custom_components' / name
                                for name in ('fuel_prices_atlas', 'fuel_prices_au'))]
        root = next((root for root in candidates if (root / 'manifest.json').is_file()), None)
        if root is None:
            raise ValueError('No FPA component manifest in the selected directory')
        return root
    raw = source.read_bytes()
    signature = source.with_suffix(source.suffix + '.sha256')
    if signature.exists() and signature.read_text(encoding='utf-8-sig').split()[0].lower() != digest(raw):
        raise ValueError(f'Package checksum mismatch: {source.name}')
    with ZipFile(BytesIO(raw)) as archive:
        if published:
            for name, member in published_members(archive).items():
                entry = destination.joinpath(*PurePosixPath(name).parts)
                entry.parent.mkdir(parents=True, exist_ok=True)
                entry.write_bytes(archive.read(member))
            return destination / COMPONENT
        names = archive.namelist()
        if len(set(names)) != len(names):
            raise ValueError('Duplicate ZIP entries')
        domains = set()
        for name in names:
            parts = PurePosixPath(name).parts
            if (len(parts) < 2 or parts[0] != 'custom_components'
                    or parts[1] not in ('fuel_prices_atlas', 'fuel_prices_au')
                    or '..' in parts or ':' in name or '\\' in name):
                raise ValueError('ZIP contains an entry outside the FPA component')
            domains.add(parts[1])
            entry = destination.joinpath(*parts)
            if not name.endswith('/'):
                entry.parent.mkdir(parents=True, exist_ok=True)
                entry.write_bytes(archive.read(name))
    if len(domains) != 1:
        raise ValueError('Choose a ZIP with one FPA component')
    return destination / 'custom_components' / domains.pop()


def capture(node, source, destination, engine, browser_path, published=False):
    destination.mkdir(parents=True)
    assets = component(source, destination / 'package', published=published)
    manifest = load(assets / 'manifest.json')
    env = {**os.environ, 'FPA_COMPONENT': str(assets), 'FPA_UI_TEMP': os.environ.get('FPA_UI_TEMP', str(destination / 'browser-temp')), 'FPA_UI_ORIGIN':'http://fpa-review.local:8123', 'PYTHONUTF8':'1'}
    if not env.get('FPA_PYTHON'):
        env['FPA_PYTHON'] = sys.executable
    if browser_path:
        env['PLAYWRIGHT_BROWSERS_PATH'] = str(browser_path)
    summary = destination / 'captures.json'
    with (destination / 'renderer.log').open('w', encoding='utf-8') as log:
        try:
            completed = subprocess.run([node, str(HERE / 'capture.cjs'), str(destination), engine],
                                       cwd=REPO, env=env, stdout=log, stderr=subprocess.STDOUT,
                                       check=False, timeout=600)
        except subprocess.TimeoutExpired as error:
            raise ValueError(f'Renderer timed out after 600 seconds. See {destination.name}/renderer.log.') from error
    if completed.returncode != 0:
        raise ValueError(f'Renderer exited {completed.returncode}. See {destination.name}/renderer.log.')
    if not summary.is_file():
        raise ValueError(f'Renderer produced no capture summary. See {destination.name}/renderer.log.')
    evidence = load(summary)
    expected = {f'{device}.{screen}' for device in DEVICES for screen, *_ in SCREENS}
    if (evidence.get('version') != manifest.get('version') or evidence.get('engine') != engine
            or evidence.get('errors') or set(evidence.get('items', {})) != expected):
        raise ValueError(f'Renderer produced incomplete or failing captures. See {destination.name}/renderer.log.')
    for record in evidence['items'].values():
        path = (destination / record.get('path', '')).resolve()
        if (not path.is_relative_to(destination.resolve()) or not path.is_file()
                or digest(path.read_bytes()) != record.get('sha256')):
            raise ValueError(f'Renderer capture file missing or changed. See {destination.name}/renderer.log.')
    evidence['assets'] = {p.relative_to(assets).as_posix(): digest(p.read_bytes()) for p in assets.rglob('*') if p.is_file()}
    fixture_path = destination / 'preview-fixture.js'
    if fixture_path.is_file():
        evidence['preview_fixture_sha256'] = digest(fixture_path.read_bytes())
    evidence['renderer_sha256'] = {p.relative_to(REPO).as_posix(): digest(p.read_bytes()) for p in (
        HERE / 'capture.cjs', HERE / 'capture_help.cjs', HERE / 'capture_state.cjs', HERE / 'preview_fixture.cjs', REPO / 'tools/fpa_dev63/test_ui.cjs')}
    evidence['source_sha256'] = digest(source.read_bytes()) if source.is_file() else None
    return evidence


def review_identity(revision, version, commit, status, generated_at, intended=None):
    if not re.fullmatch(r'[0-9a-f]{40}', commit):
        raise ValueError('Review needs the exact source commit')
    if status not in ('published_release', 'development_candidate', 'historical'):
        raise ValueError('Unknown review status')
    if status == 'published_release' and (revision != version or not PUBLIC_VERSION.fullmatch(version)):
        raise ValueError('Published review identification must equal its public version')
    if status == 'development_candidate' and (not PUBLIC_VERSION.fullmatch(intended or '')
            or revision != f'{intended}-candidate-{commit[:12]}'):
        raise ValueError('Candidate identification needs intended version and source revision')
    return dict(status=status, version=version, intended_version=intended or version,
                source_commit=commit, generated_at=generated_at)


def review_presentation(manifest):
    info = manifest.get('review')
    if info:
        return info
    # Historical records remain untouched; classification is additive at render.
    proof = manifest.get('verification', {})
    return dict(status='historical', version=manifest.get('after', {}).get('version', 'unknown'),
                intended_version=None, source_commit=proof.get('commit'),
                generated_at=manifest.get('after', {}).get('captured_at'))


def make_manifest(run, before, after, revision):
    items = {}
    for device in DEVICES:
        for screen, title, requirements, criteria in SCREENS:
            identity = f'{device}.{screen}'
            captures = {}
            for side, evidence in [('before', before), ('after', after)]:
                record = evidence['items'].get(identity)
                if record is not None:
                    record = dict(record)
                    if record.get('path'):
                        target = run / side / record['path']
                        raw = target.read_bytes()
                        if (raw[:8] != b'\x89PNG\r\n\x1a\n' or raw[12:16] != b'IHDR'
                                or digest(raw) != record['sha256']
                                or list(unpack('>II', raw[16:24])) != record['viewport']):
                            raise ValueError(f'Capture integrity failed: {identity}')
                        record['path'] = side + '/' + record['path']
                captures[side] = record
            previous, proposed = captures['before'], captures['after']
            fingerprint = None
            changed = None
            if proposed and proposed.get('visual_sha256'):
                # Build badges are masked by the renderer. Requirement, engine and
                # recorded behaviour changes still require a fresh decision.
                key = [after['engine'], proposed['viewport'], proposed['visual_sha256'],
                       proposed['issues'], proposed['actions'], requirements, criteria]
                fingerprint = digest(json.dumps(key, ensure_ascii=False).encode('utf-8'))
                if previous and previous.get('visual_sha256'):
                    changed = (previous['visual_sha256'] != proposed['visual_sha256']
                               or previous['actions'] != proposed['actions'])
            items[identity] = dict(id=identity, device=device, title=title, requirements=requirements,
                                   criteria=criteria, captures=captures, fingerprint=fingerprint, changed=changed)
    fidelity = dict(fixture_path='after/preview-fixture.js', fixture_sha256=after['preview_fixture_sha256'],
                    renderer_sha256=after.get('renderer_sha256', {}), limitations='Synthetic backend/data; HA map/native environment/custom theme not reproduced; physical visual parity unconfirmed') if after.get('preview_fixture_sha256') else None
    return dict(schema=SCHEMA, revision=revision, engine=after['engine'], items=items, fidelity=fidelity,
                before={k: v for k, v in before.items() if k != 'items'},
                after={k: v for k, v in after.items() if k != 'items'})


def applicable(item, events, revision):
    return next((event for event in reversed(events)
                 if event['id'] == item['id'] and event['fingerprint'] == item['fingerprint']
                 and (event['fingerprint'] is not None or event['revision'] == revision)), None)


@contextmanager
def history_lock(path):
    with path.with_suffix('.lock').open('a+b') as lock:
        lock.seek(0)
        if os.name == 'nt':
            import msvcrt
            msvcrt.locking(lock.fileno(), msvcrt.LK_LOCK, 1)
        else:
            import fcntl
            fcntl.flock(lock, fcntl.LOCK_EX)
        yield


def save_decision(manifest, history_path, payload):
    with history_lock(history_path):
        return append_decision(manifest, history_path, payload)


def append_decision(manifest, history_path, payload):
    events = read_history(history_path)
    item = manifest['items'].get(payload.get('id'))
    decision = payload.get('decision')
    comment = payload.get('comment', '')
    if (item is None or payload.get('fingerprint') != item['fingerprint']
            or decision not in DECISIONS or not isinstance(comment, str) or len(comment) > 5000):
        raise ValueError('Invalid or stale review item')
    if decision in ('Rejected', 'Changes required') and not comment.strip():
        raise ValueError('Enter the correction or reason before saving')
    if decision == 'Approved' and (not item['fingerprint'] or item['captures']['after']['issues']):
        raise ValueError('Resolve the proposed capture or verification failure before approval')
    latest = next((event for event in reversed(events) if event['id'] == item['id']), None)
    if payload.get('previous_event') != (latest['event'] if latest else None):
        raise ValueError('This item changed in another tab. Reload before saving')
    event = dict(event=secrets.token_hex(12), id=item['id'], device=item['device'],
                 fingerprint=item['fingerprint'], requirements=item['requirements'],
                 build=manifest['after']['version'], revision=manifest['revision'],
                 engine=manifest['engine'], decision=decision, comment=comment.strip(), at=now())
    if 'verification' in manifest:
        event['source_verification'] = manifest['verification']
    atomic_json(history_path, events + [event])
    return event


def read_history(path):
    if not path.exists():
        return []
    records = load(path)
    if not isinstance(records, list) or any(not isinstance(row, dict) or not row.get('event')
                                            for row in records):
        raise ValueError('Review history is unreadable. Preserve it before recovery')
    return records


def feedback_report(manifest, events):
    lines = ['# FPA UI Review feedback', '', f"Review {manifest['revision']}",
             f"Before {manifest['before']['version']} · After {manifest['after']['version']}", '']
    identity = review_presentation(manifest)
    lines.extend([f"Status: {identity['status']}", f"Source commit: {identity.get('source_commit') or 'unverified'}",
                  f"Review generated: {identity.get('generated_at') or 'unrecorded'}", ''])
    groups = [(label, []) for label in (*DECISIONS, 'Unreviewed', 'Technical verification')]
    sections = dict(groups)
    for item in manifest['items'].values():
        record = applicable(item, events, manifest['revision'])
        label = record['decision'] if record else 'Unreviewed'
        history = [event for event in events if event['id'] == item['id']]
        info = f"{item['id']} · {item['title']} · {', '.join(item['requirements'])}"
        if record:
            note = record['comment'].replace('\n', '\n  ')
            info += f" · {record['revision']} · {record['engine']}"
            if note:
                info += f'\n  {note}'
        elif history:
            info += ' · prior decision on different evidence'
        sections[label].append(info)
        for side, capture in item['captures'].items():
            if side == 'before' and manifest.get('review', {}).get('single_source'):
                continue
            issues = capture['issues'] if capture else ['Capture unavailable']
            for issue in issues:
                sections['Technical verification'].append(f"{item['id']} · {side} · {issue}")
    sections['Technical verification'].extend(manifest.get('verification_notes', []))
    for side in ('before', 'after'):
        sections['Technical verification'].extend(f'{side} · {x}' for x in manifest[side].get('errors', []))
    for heading, values in groups:
        lines.extend([f'## {heading}', '', *[f'- {value}' for value in values], '' if values else 'None recorded.', ''])
    return '\n'.join(lines)


def render(manifest, token, revisions=()):
    template = (HERE / 'review-template.html').read_text(encoding='utf-8')
    head = template.split('<body>', 1)[0].replace('FPA Dev63 visual review %%REVISION%%', 'FPA UI Review')
    head = head.replace("base-uri 'none';", "connect-src 'self'; base-uri 'none';")
    manifest = {**manifest, 'presentation': review_presentation(manifest)}
    labels = {name: ('Historical · ' + name if name.lower().startswith('dev') else name)
              for name in revisions}
    data = json.dumps({'manifest': manifest, 'token': token, 'revisions': revisions, 'revision_labels': labels}).replace('<', '\\u003c')
    body = (HERE / 'review-on-demand.html').read_text(encoding='utf-8')
    return (head + body.replace('%%DATA%%', data)).encode('utf-8')


REVISION_NAME = re.compile(r'[A-Za-z0-9][A-Za-z0-9._-]{0,79}')
PUBLIC_VERSION = re.compile(r'v\d+\.\d+\.\d+(?:(?:a|b|rc)\d+)?')
BROWSER_PORT = 8768


def review_run(runs, revision, expected=None):
    if not REVISION_NAME.fullmatch(revision):
        raise ValueError('Invalid review revision')
    run = runs / revision
    if run.resolve().parent != runs.resolve() or not (run / MANIFEST).is_file():
        raise ValueError('Review revision unavailable')
    raw = (run / MANIFEST).read_bytes()
    manifest = json.loads(raw.decode('utf-8-sig'))
    if not isinstance(manifest, dict) or manifest.get('revision') != revision:
        raise ValueError('Review manifest revision mismatch')
    dev = re.match(r'Dev(\d+)(?:[._-]|$)', revision, re.IGNORECASE)
    after = manifest.get('after')
    info = manifest.get('review')
    if info:
        validated = review_identity(revision, after['version'], info['source_commit'], info['status'],
                                    info['generated_at'], info.get('intended_version'))
        if validated['version'] != info['version']:
            raise ValueError('Review version mismatch')
    if dev and (not isinstance(after, dict) or not re.search(
            rf'(?:^|[.+-])dev{dev[1]}(?:[.+-]|$)', str(after.get('version')), re.IGNORECASE)):
        raise ValueError('Review revision does not match the captured build version')
    proof = expected if expected and revision == expected['revision'] else None
    if proof is None and (run / VERIFICATION).is_file():
        proof = load(run / VERIFICATION)
    if proof is not None:
        if (proof['revision'] != revision or proof['version'] != after['version']
                or digest(raw) != proof['manifest_sha256']):
            raise ValueError('Verified review manifest checksum mismatch')
        if manifest.get('fidelity'):
            preview_asset(run, manifest, '/preview-panel.js', proof=proof)
        manifest['verification'] = {key: proof[key] for key in (
            'revision', 'version', 'commit', 'source_path', 'package_sha256', 'verified_at', 'files')}
    notes = run / 'verification-notes.json'
    if notes.is_file():
        manifest['verification_notes'] = load(notes)
    return run, manifest


def review_revisions(runs):
    completed = []
    for entry in runs.iterdir():
        with suppress(ValueError, OSError, KeyError, TypeError):
            _, manifest = review_run(runs, entry.name)
            after = manifest.get('after')
            captured = after.get('captured_at') if isinstance(after, dict) else None
            completed.append((captured if isinstance(captured, str) else '', entry.name))
    return [name for _, name in sorted(completed, reverse=True)]


FRONTEND = ('frontend_datetime.js', 'consumer_ui.js', 'atlas_ui.js', 'monitor_ui.js', 'fuelcheck_panel.js')


def preview_asset(directory, manifest, path, theme='light', proof=None):
    proof_path = directory / VERIFICATION
    if proof is None and not proof_path.is_file():
        raise ValueError('Preview requires verified delivery provenance')
    proof = proof or load(proof_path)
    root = directory / 'after' / 'package' / COMPONENT
    hashes = manifest['after']['assets']
    for name in (*FRONTEND, 'manifest.json', 'brand/icon@2x.png'):
        if digest((root / name).read_bytes()) != hashes.get(name):
            raise ValueError('Preview frontend asset mismatch: ' + name)
    if load(root / 'manifest.json')['version'] != proof['version']:
        raise ValueError('Preview build mismatch')
    evidence = manifest.get('fidelity')
    fixture = (directory / evidence['fixture_path']).resolve() if evidence else None
    if not evidence or not fixture.is_relative_to(directory.resolve()) or digest(fixture.read_bytes()) != evidence['fixture_sha256']:
        raise ValueError('Preview fixture mismatch')
    if path == '/preview-panel.js':
        return ('\n'.join((root / n).read_text(encoding='utf-8') for n in FRONTEND)).encode('utf-8'), 'application/javascript'
    if path == '/preview-fixture.js':
        return fixture.read_bytes(), 'application/javascript'
    if path == '/fuel-prices-atlas-icon.png':
        return (root / 'brand/icon@2x.png').read_bytes(), 'image/png'
    if theme not in ('light', 'dark'):
        raise ValueError('Unknown preview theme')
    revision = manifest['revision']
    identity = review_presentation(manifest)
    badge = (f"{identity['version']} · {identity['status'].replace('_', ' ')} · "
             f"Source {identity.get('source_commit') or 'unverified'} · Generated {identity.get('generated_at') or 'unrecorded'}")
    palette = ('#212121', '#727272', '#fafafa', '#ffffff') if theme == 'light' else ('#e1e1e1', '#9b9b9b', '#111111', '#1c1c1c')
    names = ('primary-text-color', 'secondary-text-color', 'primary-background-color', 'card-background-color')
    css = ';'.join('--' + name + ':' + value for name, value in zip(names, palette))
    query = '?revision=' + revision
    return (f'<!doctype html><html><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<title>FPA {revision} controlled preview</title><style>html{{font-size:14px}}html,body{{margin:0;height:100%;{css}}}body{{display:grid;grid-template-rows:auto minmax(0,1fr)}}aside{{font:12px system-ui;padding:6px;background:#fff3ce;color:#222}}aside a{{color:#164b8c}}</style>'
            f'<aside>{escape(badge)} · Exact source frontend; synthetic data/backend. HA maps/native backend and custom themes are not reproduced. Physical parity unconfirmed. <a href="/preview{query}&amp;theme=light">Light</a> · <a href="/preview{query}&amp;theme=dark">Dark</a> · <a href="/{query}">Review feedback</a></aside><fuel-prices-atlas></fuel-prices-atlas>'
            f'<script src="/preview-panel.js{query}"></script><script src="/preview-fixture.js{query}"></script>').encode('utf-8'), 'text/html; charset=utf-8'


def icon_revision(referer, origin):
    url = urlsplit(referer)
    if url.scheme + '://' + url.netloc != origin or url.path != '/preview':
        raise ValueError('Icon request requires a selected preview revision')
    selected = parse_qs(url.query, max_num_fields=4).get('revision', [])
    if len(selected) != 1 or not REVISION_NAME.fullmatch(selected[0]):
        raise ValueError('Icon request requires one selected preview revision')
    return selected


class ReviewServer(HTTPServer):
    allow_reuse_address = False
    allow_reuse_port = False

    def server_bind(self):
        if hasattr(socket, 'SO_EXCLUSIVEADDRUSE'):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


def serve(run, history, port, launch, browse=False, expected=None):
    runs = history.parent / 'runs'
    token = secrets.token_urlsafe(24)
    started = now()

    class Handler(BaseHTTPRequestHandler):
        def send(self, content, media, status=200, filename=None, frame_origin=None):
            self.send_response(status)
            self.send_header('Content-Type', media)
            self.send_header('Content-Length', str(len(content)))
            self.send_header('Cache-Control', 'no-store')
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.send_header('X-Frame-Options', 'DENY')
            self.send_header('Referrer-Policy', 'same-origin')
            self.send_header('Content-Security-Policy', "default-src 'none'; script-src 'self' 'unsafe-inline'; style-src 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; base-uri 'none'; object-src 'none'"+("; frame-src "+frame_origin if frame_origin else ''))
            if filename:
                self.send_header('Content-Disposition', f'attachment; filename="{filename}"')
            self.end_headers()
            self.wfile.write(content)

        def export(self, manifest, content, media, extension, kind=''):
            try:
                raw = parse_qs(urlsplit(self.path).query).get('offset', [None])[0]
                offset = int(raw) if raw is not None else None
                filename = write_export(history.parent, manifest, content, extension, kind, offset)
                return self.send(content, media, filename=filename)
            except (ValueError, OSError):
                return self.send(b'Feedback export failed; existing records retained.', 'text/plain', 409)

        def allowed(self):
            return self.headers.get('Host') == address

        def route(self):
            url = urlsplit(self.path)
            query = parse_qs(url.query, max_num_fields=4)
            revision = query.get('revision', [None])
            if url.path == '/fuel-prices-atlas-icon.png' and revision == [None]:
                revision = icon_revision(self.headers.get('Referer', ''), 'http://' + address)
            if len(revision) != 1 or (browse and self.command == 'POST' and revision[0] is None):
                raise ValueError('Choose one review revision')
            if not browse and revision[0] not in (None, run.name):
                raise ValueError('Requested revision does not match this listener')
            selected = revision[0] if browse else run.name
            revisions = review_revisions(runs) if browse and (url.path == '/' or selected is None) else ()
            if selected is None:
                if not revisions:
                    raise ValueError('No review revision is available')
                selected = expected['revision'] if expected else revisions[0]
            directory, manifest = review_run(runs, selected, expected)
            return url.path, directory, manifest, revisions

        def do_GET(self):
            if not self.allowed():
                return self.send(b'Forbidden', 'text/plain', 403)
            if urlsplit(self.path).path == '/native':
                try:
                    try:
                        import native_review
                    except ModuleNotFoundError:
                        from tools.visual_review import native_review
                    query = parse_qs(urlsplit(self.path).query, max_num_fields=1)
                    content, origin = native_review.native_page(history.parent, query.get('revision', [None])[0])
                    return self.send(content, 'text/html; charset=utf-8', frame_origin=origin)
                except (ValueError, OSError, KeyError, TypeError) as error:
                    return self.send(('Native review unavailable: '+str(error)).encode('utf-8'), 'text/plain', 409)
            try:
                path, directory, manifest, revisions = self.route()
            except (ValueError, OSError, KeyError, TypeError) as error:
                return self.send(f'Review unavailable: {error}'.encode('utf-8'), 'text/plain', 404)
            if path in ('/preview', '/preview-panel.js', '/preview-fixture.js', '/fuel-prices-atlas-icon.png'):
                try:
                    theme = parse_qs(urlsplit(self.path).query).get('theme', ['light'])[0]
                    content, media = preview_asset(directory, manifest, path, theme)
                    return self.send(content, media)
                except (ValueError, OSError, KeyError, TypeError):
                    return self.send(b'Preview provenance unavailable or changed. Historical records retained.', 'text/plain', 409)
            if path == '/':
                return self.send(render(manifest, token, revisions), 'text/html; charset=utf-8')
            if path in ('/help', '/help-history.json', '/help-feedback.json'):
                try:
                    if path == '/help':
                        return self.send(help_review.render(manifest,directory,token),'text/html; charset=utf-8')
                    events=read_history(history.with_name('help-decisions.json'))
                    result=events if path=='/help-history.json' else dict(
                        revision=manifest['revision'],review=review_presentation(manifest),inventory=help_review.inventory(directory),decisions=events)
                    return self.export(manifest, json.dumps(result).encode('utf-8'), 'application/json; charset=utf-8', '.json', 'Help') if path == '/help-feedback.json' else self.send(json.dumps(result).encode('utf-8'), 'application/json; charset=utf-8')
                except (ValueError,OSError,KeyError,TypeError):
                    return self.send(b'Help review unavailable. Existing records retained.','text/plain',409)
            if path == '/review-status.json':
                status = dict(revision=manifest['revision'], version=manifest['after']['version'],
                              pid=os.getpid(), port=server.server_port, bind_address=server.server_address[0], started_at=started,
                              verification=manifest.get('verification'), review=review_presentation(manifest))
                return self.send(json.dumps(status).encode('utf-8'), 'application/json; charset=utf-8')
            images = {capture['path']: capture for item in manifest['items'].values()
                      for capture in item['captures'].values() if capture and capture.get('path')}
            try:
                for item in help_review.inventory(directory)['items'].values():
                    for device in item.get('captures',{}).values():
                        for capture in device.values():
                            if capture:images[capture['path']]=capture
            except (ValueError,OSError,KeyError,TypeError):
                pass
            if path[1:] in images:
                capture = images[path[1:]]
                query = parse_qs(urlsplit(self.path).query)
                if query.get('sha256', [capture['sha256']]) != [capture['sha256']]:
                    return self.send(b'Capture revision mismatch', 'text/plain', 409)
                try:
                    return self.send(capture_bytes(directory, capture), 'image/png')
                except (ValueError, OSError):
                    return self.send(b'Capture unavailable or changed', 'text/plain', 409)
            if path in ('/history.json', '/feedback.md'):
                try:
                    events = read_history(history)
                except (ValueError, OSError):
                    return self.send(b'Review history unavailable', 'text/plain', 500)
                if path == '/history.json' and parse_qs(urlsplit(self.path).query).get('records') == ['1']:
                    return self.send(json.dumps(events).encode('utf-8'), 'application/json; charset=utf-8')
                if path == '/history.json':
                    return self.export(manifest, json.dumps(events).encode('utf-8'), 'application/json; charset=utf-8', '.json', 'Decisions')
                return self.export(manifest, feedback_report(manifest, events).encode('utf-8'), 'text/plain; charset=utf-8', '.md')
            self.send(b'Not found', 'text/plain', 404)

        def do_POST(self):
            path=urlsplit(self.path).path
            if (not self.allowed() or path not in ('/decision','/help-decision')
                    or self.headers.get('Origin') != url
                    or self.headers.get('X-FPA-Review') != token):
                return self.send(b'Forbidden', 'text/plain', 403)
            try:
                size = int(self.headers.get('Content-Length', '0'))
                if not 0 < size <= (160_000 if path=='/help-decision' else 24_000):
                    raise ValueError('Invalid decision size')
                payload = json.loads(self.rfile.read(size))
                if not isinstance(payload, dict):
                    raise ValueError('Invalid decision')
                _, directory, manifest, _ = self.route()
                if path=='/help-decision':
                    event=help_review.save(manifest,directory,history.with_name('help-decisions.json'),payload,sys.modules[__name__])
                else:event = save_decision(manifest, history, payload)
                self.send(json.dumps(event).encode('utf-8'), 'application/json; charset=utf-8')
            except ValueError as error:
                self.send(str(error).encode('utf-8'), 'text/plain; charset=utf-8', 400)
            except (OSError, TypeError):
                self.send(b'Review write failed. History was preserved.', 'text/plain', 500)

        def log_message(self, *_):
            pass

    with ReviewServer(('127.0.0.1', port), Handler) as server:
        address = f'127.0.0.1:{server.server_port}'
        url = 'http://' + address
        if browse:
            (history.parent / LAUNCH_ERROR).unlink(missing_ok=True)
        print(f'FPA UI Review — {url}', flush=True)
        if launch:
            os.startfile(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('--baseline', type=Path)
    parser.add_argument('--candidate', type=Path)
    parser.add_argument('--workspace', type=Path, default=REPO / '.ui-review')
    parser.add_argument('--revision', default='Dev67', help='Public release version; candidates use version-candidate-commit12; Dev names are historical only')
    parser.add_argument('--published-source', action='store_true', help='Capture one verified published GitHub source archive, without a historical baseline')
    parser.add_argument('--review-status', choices=('published_release','development_candidate','historical'))
    parser.add_argument('--intended-version')
    parser.add_argument('--publication-record', type=Path)
    parser.add_argument('--engine', default='webkit', choices=['webkit', 'chromium'])
    parser.add_argument('--browser-path', type=Path)
    parser.add_argument('--node', default=shutil.which('node') or 'node')
    parser.add_argument('--port', type=int)
    parser.add_argument('--browse', action='store_true', help='Serve all saved revisions on loopback')
    parser.add_argument('--capture-only', action='store_true')
    parser.add_argument('--open', action='store_true')
    parser.add_argument('--refresh-captures', type=Path, help='Use a verified staged capture run to correct displayed pictures, retaining earlier captures')
    parser.add_argument('--refresh-preview', action='store_true', help='Add a provenance-bound preview to an existing verified delivery; retain all historical captures/feedback')
    parser.add_argument('--activate', action='store_true', help='Verify a captured revision and pin it as the shared default')
    parser.add_argument('--source-worktree', type=Path)
    parser.add_argument('--expected-version')
    parser.add_argument('--expected-commit')
    parser.add_argument('--expected-package-sha256')
    args = parser.parse_args()
    if not REVISION_NAME.fullmatch(args.revision):
        parser.error('Use a short revision name with letters, digits, dots, underscores or hyphens')
    workspace = args.workspace.resolve()
    run = workspace / 'runs' / args.revision
    if args.port is not None and not 0 <= args.port <= 65535:
        parser.error('Loopback port must be between 0 and 65535')
    if args.refresh_captures:
        refresh_captures(workspace,args.revision,args.refresh_captures.resolve())
        return
    if args.refresh_preview:
        refresh_preview(workspace, args.revision, args.node)
        return
    if args.activate:
        if not (args.candidate and args.source_worktree and args.expected_version
                and args.expected_commit and args.expected_package_sha256):
            parser.error('Activation requires the accepted package, worktree, version, commit and package SHA-256')
        try:
            expected = dict(source_path=str(args.source_worktree.resolve()),
                     package_path=str(args.candidate.resolve()), version=args.expected_version,
                     commit=args.expected_commit, package_sha256=args.expected_package_sha256)
            if args.published_source:
                if not args.publication_record:
                    parser.error('Published source activation requires the verified publication record')
                expected.update(source_kind='published_release', publication_record_path=str(args.publication_record.resolve()),
                                publication_record_sha256=digest(args.publication_record.read_bytes()))
            expected['reviewer_path'] = str(REPO)
            activate(workspace, args.revision, expected)
        except (ValueError, OSError, KeyError) as error:
            parser.error(str(error))
        return
    if args.published_source:
        if not (args.candidate and args.expected_version and args.expected_commit and args.publication_record
                and args.source_worktree and args.expected_package_sha256):
            parser.error('Published capture needs archive, source worktree, exact version/commit/hash and publication record')
        review_identity(args.revision, args.expected_version, args.expected_commit, 'published_release', now())
        verify_source(dict(source_path=str(args.source_worktree.resolve()), package_path=str(args.candidate.resolve()),
            version=args.expected_version, commit=args.expected_commit, package_sha256=args.expected_package_sha256,
            source_kind='published_release', publication_record_path=str(args.publication_record.resolve()),
            publication_record_sha256=digest(args.publication_record.read_bytes())))
        run.mkdir(parents=True, exist_ok=False)
        after = capture(args.node, args.candidate.resolve(), run/'after', args.engine, args.browser_path, published=True)
        before = dict(version='No comparison selected', items={}, errors=[])
        manifest = make_manifest(run, before, after, args.revision)
        if after['errors']:
            parser.error('Published source capture failed; prior default retained. See renderer.log.')
        verify_capture_conditions(manifest)
        manifest['review'] = review_identity(args.revision, after['version'], args.expected_commit,
                                             'published_release', now())
        manifest['review']['single_source'] = True
        atomic_json(run / MANIFEST, manifest)
        help_review.combine(run, atomic_json, single_source=True)
    elif bool(args.baseline) != bool(args.candidate):
        parser.error('Supply both build paths')
    elif args.baseline:
        if not (args.review_status and args.expected_version and args.expected_commit):
            parser.error('New reviews need explicit release/candidate status and exact source revision')
        review_identity(args.revision, args.expected_version,
                        args.expected_commit, args.review_status, now(), args.intended_version)
        run.mkdir(parents=True, exist_ok=False)
        before = capture(args.node, args.baseline.resolve(), run / 'before', args.engine, args.browser_path)
        after = capture(args.node, args.candidate.resolve(), run / 'after', args.engine, args.browser_path)
        manifest = make_manifest(run, before, after, args.revision)
        if args.review_status:
            manifest['review'] = review_identity(args.revision, after['version'], args.expected_commit,
                args.review_status, now(), args.intended_version)
        atomic_json(run / 'review-manifest.json', manifest)
        help_review.combine(run,atomic_json)
    try:
        expected = verified_default(workspace) if not args.capture_only else None
        if not args.browse:
            review_run(workspace / 'runs', args.revision, expected)
        if not args.capture_only:
            port = args.port if args.port is not None else BROWSER_PORT if args.browse else 0
            serve(run, workspace / 'decisions.json', port, args.open, args.browse, expected)
    except (OSError, ValueError, KeyError, TypeError, subprocess.TimeoutExpired) as error:
        message = f'Cannot open the requested review or loopback port: {error}'
        if args.browse:
            with suppress(OSError):
                atomic_json(workspace / LAUNCH_ERROR, dict(at=now(), reason=message))
        parser.error(message)


if __name__ == '__main__':
    main()

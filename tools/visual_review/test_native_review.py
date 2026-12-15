"""Fail-closed native-review source, ownership and process isolation boundaries."""
from hashlib import sha1
import io
import json
from pathlib import Path
import subprocess
import sys
from unittest.mock import patch

import pytest

from tools.visual_review import native_review as native


def fake_source(tmp_path):
    source = tmp_path/'source'
    component = source/native.COMPONENT
    component.mkdir(parents=True)
    raw = b'{"version":"v0.2.0b5"}'
    (component/'manifest.json').write_bytes(raw)
    object_id = sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest()
    commit = 'a'*40
    def git(args):
        if args[-2:] == ['rev-parse', 'HEAD']:
            return (commit+'\n').encode()
        assert args[-5:-3] == ['ls-tree', '-rz']
        return ('100644 blob '+object_id+'\t'+native.COMPONENT+'/manifest.json\0').encode()
    return source, commit, git


def test_prepared_source_is_bound_and_component_mutation_fails_closed(tmp_path):
    source, commit, git = fake_source(tmp_path)
    with patch.object(subprocess, 'check_output', side_effect=git):
        descriptor = native.prepare(tmp_path/'FPA_UI_Review_Native', source, commit,
                                    status='published_release')
    value = native.descriptor(descriptor)
    assert value['review']['source_commit'] == commit
    assert value['review']['status'] == 'published_release'
    assert value['review']['generated_at']
    component = Path(value['config'])/native.COMPONENT/'manifest.json'
    component.write_text('{"version":"changed"}', encoding='utf-8')
    with pytest.raises(ValueError, match='snapshot'):
        native.descriptor(descriptor)


def test_candidates_require_intended_version_and_keep_release_component_stamp(tmp_path):
    source, commit, git = fake_source(tmp_path)
    with patch.object(subprocess, 'check_output', side_effect=git):
        descriptor = native.prepare(tmp_path/'FPA_UI_Review_Native', source, commit,
                                    status='development_candidate', intended='v0.2.0b6')
    value = native.descriptor(descriptor)
    assert value['revision'] == 'v0.2.0b6-candidate-'+commit[:12]
    assert value['review']['version'] == 'v0.2.0b5'
    assert value['review']['intended_version'] == 'v0.2.0b6'


def test_each_owned_installation_gets_distinct_generated_synthetic_login(tmp_path):
    source, commit, git = fake_source(tmp_path)
    generated = []
    for name in ('first', 'second'):
        parent = tmp_path/name
        parent.mkdir()
        with patch.object(subprocess, 'check_output', side_effect=git):
            path = native.prepare(parent/'FPA_UI_Review_Native', source, commit,
                                  status='published_release')
        generated.append(native.descriptor(path)['password'])
    valid_markers = all(value.startswith('SYNTHETIC-') and len(value) >= 40 for value in generated)
    distinct_count = len(set(generated))
    assert valid_markers
    assert distinct_count == 2


@pytest.mark.parametrize('invalid', ['', None, 'not-a-synthetic-login', 'SYNTHETIC-short'])
def test_descriptor_rejects_missing_or_non_generated_synthetic_login(tmp_path, invalid):
    source, commit, git = fake_source(tmp_path)
    with patch.object(subprocess, 'check_output', side_effect=git):
        path = native.prepare(tmp_path/'FPA_UI_Review_Native', source, commit,
                              status='published_release')
    value = json.loads(path.read_text(encoding='utf-8'))
    value['password'] = invalid
    path.write_text(json.dumps(value), encoding='utf-8')
    with pytest.raises(ValueError, match='generated synthetic login'):
        native.descriptor(path)


def test_published_registration_requires_matching_verified_release(tmp_path):
    source, commit, git = fake_source(tmp_path)
    with patch.object(subprocess, 'check_output', side_effect=git):
        descriptor = native.prepare(tmp_path/'FPA_UI_Review_Native', source, commit,
                                    status='published_release')
    workspace = tmp_path/'review'
    workspace.mkdir()
    (workspace/'verified-default.json').write_text('{}', encoding='utf-8')
    gallery = workspace/'runs'/'v0.2.0b5'
    gallery.mkdir(parents=True)
    reference = dict(status='published_release', single_source=True,
                     version='v0.2.0b5', source_commit='b'*40)
    (gallery/'review-manifest.json').write_text(json.dumps({'review':reference}), encoding='utf-8')
    with pytest.raises(ValueError, match='verified published'):
        native.register(workspace, descriptor)
    reference['source_commit'] = commit
    (gallery/'review-manifest.json').write_text(json.dumps({'review':reference}), encoding='utf-8')
    assert native.register(workspace, descriptor) == 'v0.2.0b5'


@pytest.mark.parametrize('status', ['ready', 'blocked', 'initializing'])
def test_native_page_requires_real_bootstrap_and_resolves_current_preview(tmp_path, status):
    source, commit, git = fake_source(tmp_path)
    with patch.object(subprocess, 'check_output', side_effect=git):
        descriptor = native.prepare(tmp_path/'FPA_UI_Review_Native', source, commit,
                                    status='development_candidate', intended='v0.2.0b6')
    value = native.descriptor(descriptor)
    workspace = tmp_path/'review'
    workspace.mkdir()
    (workspace/'verified-default.json').write_text(json.dumps({'revision':'v9.9.9b1'}), encoding='utf-8')
    health = dict(schema=native.SCHEMA, review=value['review'], ha_frontend=native.FRONTEND_VERSION,
                  native_dialogs={'status':status, 'missing_dependency':'pymicro_vad'})
    with patch.object(native, 'registered', return_value={value['revision']:value}), patch.object(native, 'build_opener') as opener:
        opener.return_value.open.return_value = io.BytesIO(json.dumps(health).encode())
        body, origin = native.native_page(workspace, value['revision'])
    html = body.decode('utf-8').replace(value['password'], '[synthetic login redacted]')
    assert 'Existing FPA preview · v9.9.9b1' in html
    assert commit in html and 'Development candidate' in html and 'Intended v0.2.0b6' in html
    assert ('<iframe ' in html) is (status == 'ready')
    if status != 'ready':
        assert 'not a verified interactive native review' in html
        assert 'pymicro_vad' in html


def test_dirty_or_wrong_source_and_unowned_or_git_workspace_refused(tmp_path):
    source, commit, git = fake_source(tmp_path)
    with patch.object(subprocess, 'check_output', side_effect=git):
        (source/native.COMPONENT/'manifest.json').write_bytes(b'changed')
        with pytest.raises(ValueError, match='committed source'):
            native.source_files(source, commit)
        with pytest.raises(ValueError, match='selected commit'):
            native.source_files(source, 'b'*40)
    root = tmp_path/'FPA_UI_Review_Native'
    root.mkdir()
    with pytest.raises(ValueError, match='unowned'):
        native.owned_root(root)
    (tmp_path/'.git').mkdir()
    try:
        with pytest.raises(ValueError, match='Git'):
            native.owned_root(root)
        with pytest.raises(ValueError, match='dedicated'):
            native.owned_root(tmp_path/'operational-homeassistant')
    finally:
        (tmp_path/'.git').rmdir()


def test_owned_descriptor_cannot_redirect_to_an_operational_config(tmp_path):
    source, commit, git = fake_source(tmp_path)
    with patch.object(subprocess, 'check_output', side_effect=git):
        path = native.prepare(tmp_path/'FPA_UI_Review_Native', source, commit,
                              status='published_release')
    value = json.loads(path.read_text(encoding='utf-8'))
    value['config'] = str(tmp_path/'other-config')
    path.write_text(json.dumps(value), encoding='utf-8')
    with pytest.raises(ValueError, match='escaped'):
        native.descriptor(path)


@pytest.mark.parametrize('port', ['18768; connect-src *', True, 80, 65536])
def test_descriptor_ports_cannot_inject_or_redirect_health_and_csp(tmp_path, port):
    source, commit, git = fake_source(tmp_path)
    with patch.object(subprocess, 'check_output', side_effect=git):
        path = native.prepare(tmp_path/'FPA_UI_Review_Native', source, commit,
                              status='published_release')
    value = json.loads(path.read_text(encoding='utf-8'))
    value['port'] = port
    path.write_text(json.dumps(value), encoding='utf-8')
    with pytest.raises(ValueError, match='integer development ports'):
        native.descriptor(path)


def test_backend_guards_deny_nonloopback_network_and_other_synthetic_storage(tmp_path):
    session = tmp_path/'session'
    (session/'config').mkdir(parents=True)
    other = tmp_path/'other'/'.storage'
    other.mkdir(parents=True)
    (other/'dummy').write_text('synthetic witness', encoding='utf-8')
    code = '''
import asyncio,json,os,socket,sys
from pathlib import Path
from tools.visual_review.native_review import install_isolation
session=Path(sys.argv[1]);os.chdir(session/'config')
stats=install_isolation(session)
for action in (lambda:socket.getaddrinfo('provider.invalid',443),
               lambda:socket.socket().connect(('192.0.2.1',443)),
               lambda:socket.socket().connect(('127.0.0.1',8123)),
               lambda:socket.socket(socket.AF_INET,socket.SOCK_DGRAM).sendto(b'blocked',('192.0.2.1',5353)),
               lambda:socket.socket().bind(('0.0.0.0',18768)),
               lambda:Path(sys.argv[2]).read_text(),
               lambda:Path(sys.argv[2]).write_text('forbidden')):
 try: action()
 except (OSError,PermissionError): pass
 else: raise AssertionError('isolation witness was accepted')
async def http():
 import aiohttp
 async with aiohttp.ClientSession() as client:
  try: await client.get('https://provider.invalid/path')
  except OSError: pass
  else: raise AssertionError('HTTP escaped before DNS')
asyncio.run(http())
(session/'owned.txt').write_text('allowed',encoding='utf-8')
assert socket.getaddrinfo('127.0.0.1',18768)
print(json.dumps(stats))
'''
    output = subprocess.check_output([sys.executable, '-X', 'utf8', '-B', '-c', code,
                                      str(session), str(other/'dummy')], cwd=native.REPO, text=True)
    stats = json.loads(output)
    assert stats['nonloopback_network_blocked'] >= 6
    assert stats['operational_path_blocked'] >= 2
    assert (other/'dummy').read_text(encoding='utf-8') == 'synthetic witness'

from custom_components.fuel_prices_atlas import provider_snapshots

@pytest.mark.asyncio
@pytest.mark.parametrize('station_count', [1, 1024])
async def test_synthetic_qld_runs_client_middleware_and_real_validation(station_count):
    from datetime import UTC, datetime
    from custom_components.fuel_prices_atlas.provider_transport import Client
    from synthetic_qld import SyntheticQLDSession

    now = datetime.now(UTC)
    requests = []
    class Store:
        provider = 'QLD'
        def reserve(self, operation, at, minimum_gap):
            requests.append((operation, at))
            return len(requests)
        def restore(self):
            return {'status': 'ready'}
    async def io(fn, *args):
        return fn(*args)
    session = SyntheticQLDSession(station_count=station_count)
    client = Client('QLD', session, Store(), {'subscriber_token': 'SYNTHETIC-VALID'},
                    io, clock=lambda: now, enabled=True)
    client.check_compliance = lambda: None
    documents = [await client.acquire(operation) for operation in ('brands', 'types', 'stations', 'prices')]
    snapshot = provider_snapshots.build_qld(documents)
    assert len(snapshot.rows) == station_count
    assert snapshot.rows[0].station_name == 'Synthetic station'
    assert session.operations == ['brands', 'types', 'stations', 'prices']
    assert [operation for operation, _ in requests] == session.operations


@pytest.mark.asyncio
async def test_synthetic_wa_fixture_uses_guarded_middleware_and_rejects_other_origins():
    from synthetic_wa import SyntheticWAFeed
    from custom_components.fuel_prices_atlas.provider_transport import ORIGINS
    seen = []
    async def middleware(request, handler):
        seen.append(str(request.url.origin()))
        return await handler(request)
    session = SyntheticWAFeed()
    async with session.get(ORIGINS['WA'] + '/fuelwatch/fuelWatchRSS',
                           params={'Product': '4', 'Day': 'today'},
                           middlewares=(middleware,), allow_redirects=False) as response:
        body = b''.join([part async for part in response.content.iter_chunked(4096)])
    assert b'Example Fuel' in body and seen == [ORIGINS['WA']]
    assert session.requests == [{'Product': '4', 'Day': 'today'}]
    with pytest.raises(ValueError):
        session.get('https://example.invalid/fuelwatch/fuelWatchRSS',
                    params={'Product': '4', 'Day': 'today'},
                    middlewares=(middleware,), allow_redirects=False)

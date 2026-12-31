"""Genuine local HA frontend/config flows against an owned synthetic installation.

Developer tooling only. No API proxy, native UI clone or operational HA config.
The server process refuses non-loopback networking and writes outside its session.
"""
from argparse import ArgumentParser
from datetime import datetime, timezone
from html import escape
from hashlib import sha1, sha256
from pathlib import Path
import asyncio
import importlib
import importlib.metadata
import ipaddress
import json
import logging
import os
import re
import secrets
import socket
import stat
import subprocess
import sys
import threading
from urllib.request import ProxyHandler, build_opener

REPO = Path(__file__).resolve().parents[2]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

CORE_VERSION = '2026.12.0'
FRONTEND_VERSION = '20261125.4'
SCHEMA = 'fpa.native-review.v1'
OWNER = 'fpa-native-review-owner.json'
COMPONENT = 'custom_components/fuel_prices_atlas'
USERNAME = 'review'
JOURNEYS = (
    ('setup', 'Initial setup: country, provider, synthetic credentials and preferences'),
    ('validation', 'Validation: use SYNTHETIC-INVALID or SYNTHETIC-OFFLINE, then correct the values'),
    ('options', 'Existing integration: options, dependent choices and reconfiguration'),
    ('location', 'Saved location: native selector, confirmation and validation'),
    ('cancel', 'Back, cancel and exit: reopen and check retained configuration'),
)


def utc_now():
    return datetime.now(timezone.utc).isoformat()


def save(path, value):
    temporary = path.with_suffix('.pending')
    with temporary.open('x', encoding='utf-8', newline='\n') as stream:
        json.dump(value, stream, indent=2)
        stream.write('\n')
    temporary.replace(path)


def plain(path):
    info = path.lstat()
    if (stat.S_ISLNK(info.st_mode) or getattr(info, 'st_file_attributes', 0) & 0x400
            or stat.S_ISREG(info.st_mode) and info.st_nlink != 1):
        raise ValueError('Native review refuses links and reparse points')
    return info


def owned_root(path, *, create=False):
    path = Path(path)
    if not path.is_absolute() or '..' in path.parts or path.name != 'FPA_UI_Review_Native':
        raise ValueError('Use the dedicated FPA_UI_Review_Native developer workspace')
    if path.resolve() != path:
        raise ValueError('Native review workspace must be a literal resolved path')
    for parent in (path, *path.parents):
        if parent.exists():
            plain(parent)
            if (parent / '.git').exists() or parent.name == '.storage':
                raise ValueError('Native review cannot use a Git or operational storage root')
    marker = path / OWNER
    if not path.exists():
        if not create:
            raise ValueError('Native review workspace is not prepared')
        path.mkdir()
        save(marker, dict(schema=SCHEMA, synthetic=True, created_at=utc_now()))
    elif not marker.is_file():
        raise ValueError('Existing unowned directory cannot become a native review')
    plain(marker)
    value = json.loads(marker.read_text(encoding='utf-8'))
    if value.get('schema') != SCHEMA or value.get('synthetic') is not True:
        raise ValueError('Native review ownership marker does not match')
    return path


def source_files(source, commit):
    source = Path(source).resolve(strict=True)
    if re.fullmatch('[0-9a-f]{40}', commit) is None:
        raise ValueError('An exact source commit is required')
    def git(*args):
        return subprocess.check_output(['git', '-c', 'safe.directory='+str(source), '-C', str(source), *args])
    if git('rev-parse', 'HEAD').decode().strip() != commit:
        raise ValueError('Source checkout does not match the selected commit')
    files = {}
    for record in git('ls-tree', '-rz', commit, '--', COMPONENT).split(b'\0'):
        if not record:
            continue
        entry, name = record.split(b'\t', 1)
        mode, kind, object_id = entry.split()
        if mode not in (b'100644', b'100755') or kind != b'blob':
            raise ValueError('Source contains an unsupported file type')
        name = name.decode('utf-8')
        path = source / name
        if not path.resolve(strict=True).is_relative_to(source):
            raise ValueError('Source path escaped the checkout')
        plain(path)
        raw = path.read_bytes()
        if sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest() != object_id.decode():
            raise ValueError('Working component differs from its committed source')
        files[name[len(COMPONENT)+1:]] = raw
    if 'manifest.json' not in files:
        raise ValueError('Selected source is not an FPA component')
    return files


def prepare(root, source, commit, *, status, intended=None, frontend=None, port=18768, reviewer_port=8768):
    if (type(port) is not int or type(reviewer_port) is not int or
            not 1024 <= port <= 65535 or not 1024 <= reviewer_port <= 65535 or port == reviewer_port):
        raise ValueError('Separate loopback development ports are required')
    files = source_files(source, commit)
    version = json.loads(files['manifest.json'])['version']
    from tools.visual_review.fpa_ui_review import review_identity
    if status == 'published_release':
        revision = version if version.startswith('v') else 'v'+version
    elif status == 'development_candidate' and intended:
        revision = intended+'-candidate-'+commit[:12]
    else:
        raise ValueError('Select a published release or an explicit intended candidate version')
    identity = review_identity(revision, version, commit, status, utc_now(), intended)
    root = owned_root(root, create=True)
    session = root / revision
    if session.exists():
        raise ValueError('Retain the existing review session; use its descriptor to serve it')
    session.mkdir()
    config = session / 'config'
    component = config / COMPONENT
    component.mkdir(parents=True)
    for name, raw in files.items():
        path = component / name
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open('xb') as stream:
            stream.write(raw)
    value = dict(schema=SCHEMA, synthetic=True, revision=revision, review=identity,
        source_path=str(Path(source).resolve()), component_sha256={name:sha256(raw).hexdigest() for name,raw in files.items()},
        session=str(session), config=str(config), frontend_assets=str(Path(frontend).resolve()) if frontend else None,
        ha_core=CORE_VERSION, ha_frontend=FRONTEND_VERSION, port=port, reviewer_port=reviewer_port,
        username=USERNAME, password='SYNTHETIC-'+secrets.token_urlsafe(32), created_at=utc_now(), journeys=JOURNEYS,
        limitations='Synthetic HA installation and data only; no provider requests. External maps/geographical search, telemetry and all non-loopback browser/backend access are blocked. Physical HAOS acceptance is separate.')
    save(session/'native-review.json', value)
    return session/'native-review.json'


def descriptor(path):
    path = Path(path).resolve(strict=True)
    if path.name != 'native-review.json' or path.parent.parent.name != 'FPA_UI_Review_Native':
        raise ValueError('Native review descriptors must belong to a dedicated synthetic workspace')
    owned_root(path.parent.parent)
    value = json.loads(path.read_text(encoding='utf-8'))
    if value.get('schema') != SCHEMA or value.get('synthetic') is not True:
        raise ValueError('Not an owned native review descriptor')
    if (value.get('username') != USERNAME or not isinstance(value.get('password'), str)
            or re.fullmatch(r'SYNTHETIC-[A-Za-z0-9_-]{20,}', value['password']) is None):
        raise ValueError('Native review requires generated synthetic login credentials')
    if (any(type(value.get(key)) is not int or not 1024 <= value[key] <= 65535 for key in ('port','reviewer_port'))
            or value['port'] == value['reviewer_port']):
        raise ValueError('Native review descriptor requires distinct integer development ports')
    session = Path(value['session'])
    root = owned_root(session.parent)
    if path != session/'native-review.json' or session.parent != root or Path(value['config']) != session/'config':
        raise ValueError('Native review descriptor escaped its session')
    for parent in (session, session/'config'):
        plain(parent)
    component = session/'config'/COMPONENT
    actual = {}
    for file in component.rglob('*'):
        plain(file)
        if file.is_file() and '__pycache__' not in file.parts:
            if not file.resolve().is_relative_to(component.resolve()):
                raise ValueError('Native component file escaped its snapshot')
            actual[file.relative_to(component).as_posix()] = sha256(file.read_bytes()).hexdigest()
    if actual != value['component_sha256']:
        raise ValueError('Native review source snapshot no longer matches')
    for name in actual:
        plain(component/name)
    return value


def register(review_workspace, path):
    """Add an explicit native option without changing gallery/default/feedback."""
    review_workspace = Path(review_workspace).resolve(strict=True)
    if not (review_workspace/'verified-default.json').is_file():
        raise ValueError('Use the existing verified UI Review workspace')
    value = descriptor(path)
    if value['review']['status'] == 'published_release':
        gallery = json.loads((review_workspace/'runs'/value['revision']/'review-manifest.json').read_text(encoding='utf-8'))
        reference = gallery.get('review', {})
        if (reference.get('status') != 'published_release' or not reference.get('single_source')
                or any(reference.get(key) != value['review'].get(key)
                       for key in ('version', 'source_commit'))):
            raise ValueError('Published native review requires its verified published gallery source')
    registry = review_workspace/'native-reviews.json'
    data = json.loads(registry.read_text(encoding='utf-8')) if registry.exists() else dict(schema=SCHEMA, sessions={})
    if data.get('schema') != SCHEMA or not isinstance(data.get('sessions'), dict):
        raise ValueError('Native review registry is not supported')
    data['sessions'][value['revision']] = dict(descriptor=str(Path(path).resolve()),
        descriptor_sha256=sha256(Path(path).read_bytes()).hexdigest())
    save(registry, data)
    return value['revision']


def registered(review_workspace):
    registry = Path(review_workspace)/'native-reviews.json'
    if not registry.exists():
        return {}
    data = json.loads(registry.read_text(encoding='utf-8'))
    if data.get('schema') != SCHEMA or not isinstance(data.get('sessions'), dict) or len(data['sessions']) > 16:
        raise ValueError('Native review registry is not supported')
    result = {}
    for revision, item in data['sessions'].items():
        path = Path(item['descriptor'])
        value = descriptor(path)
        if value['revision'] != revision or sha256(path.read_bytes()).hexdigest() != item['descriptor_sha256']:
            raise ValueError('Native review source binding changed')
        result[revision] = value
    return result


def native_page(review_workspace, revision=None):
    sessions = registered(review_workspace)
    if not sessions:
        raise ValueError('No genuine native HA review is registered')
    if revision is None:
        revision = next(iter(sessions))
    value = sessions[revision]
    origin = 'http://127.0.0.1:'+str(value['port'])
    health = json.load(build_opener(ProxyHandler({})).open(origin+'/api/fpa_native_review/status', timeout=3))
    if health.get('schema') != SCHEMA or health.get('review') != value['review'] or health.get('ha_frontend') != FRONTEND_VERSION:
        raise ValueError('The native HA listener does not match this selected review')
    review = value['review']
    availability = health.get('native_dialogs', {'status':'initializing'})
    status = {'published_release':'Published release','development_candidate':'Development candidate'}[review['status']]
    intended = ' · Intended '+review['intended_version'] if review['status'] == 'development_candidate' else ''
    options = ''.join('<option value="'+escape(name,quote=True)+'"'+(' selected' if name==revision else '')+'>'+escape(name)+'</option>' for name in sessions)
    steps = ''.join('<li>'+escape(label)+'</li>' for _, label in value['journeys'])
    preview_revision = revision if (Path(review_workspace)/'runs'/revision/'review-manifest.json').is_file() else json.loads((Path(review_workspace)/'verified-default.json').read_text(encoding='utf-8'))['revision']
    html = ('<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
        '<title>FPA genuine native HA review</title><style>body{margin:0;font:14px system-ui;background:#f1f6f4;color:#152c2d;display:flex;flex-direction:column;height:100dvh}header{padding:10px 16px}p{margin:5px 0}code{overflow-wrap:anywhere}iframe{border:0;flex:1;width:100%;min-height:480px;background:white}a{color:#106250}select{max-width:90vw}details{margin-top:5px}</style>'
        '<header><strong>FPA UI Review · Genuine native Home Assistant</strong> · <a href="/">Screenshot gallery</a> · <a href="/preview?revision='+escape(preview_revision,quote=True)+'">Existing FPA preview · '+escape(preview_revision)+'</a>'
        '<p id="native-identity">'+escape(status+' · FPA '+review['version']+intended)+' · Source <code>'+escape(review['source_commit'])+'</code> · Generated '+escape(review['generated_at'])+'</p>'
        '<p><label>Native review <select id="native-revision">'+options+'</select></label> · Core '+CORE_VERSION+' / genuine frontend '+FRONTEND_VERSION+'</p>'
        '<p>Isolated synthetic installation only. Native login: <strong>'+escape(value['username'])+'</strong> / <strong>'+escape(value['password'])+'</strong>. Use only SYNTHETIC- credential values.</p>'
        '<p><a target="native-ha" href="'+origin+'/config/integrations/dashboard">Integration setup and options</a> · <a target="native-ha" href="'+origin+'/fuel-prices-atlas">Actual FPA interface</a></p>'
        '<details><summary>Journeys and isolation limits</summary><ol>'+steps+'</ol><p>'+escape(value['limitations'])+'</p><p>Start with Add integration → Fuel Prices Atlas below. Saving a connection does not authorise provider requests. Correct SYNTHETIC-INVALID or SYNTHETIC-OFFLINE to SYNTHETIC-VALID to review validation recovery.</p></details></header>'+
        ('<iframe name="native-ha" title="Genuine isolated Home Assistant" src="'+origin+'/config/integrations/dashboard"></iframe>'
         if availability.get('status') == 'ready' else
         '<main role="status"><h1>Native dialogs are unavailable in this developer environment</h1><p>The exact FPA source and genuine Home Assistant frontend are retained. Home Assistant cannot complete its native frontend bootstrap because a required developer dependency is unavailable: <code>'+escape(str(availability.get('missing_dependency','initializing')))+'</code>.</p><p>This is not a verified interactive native review. The existing screenshot gallery remains available. No provider request or operational Home Assistant change was made.</p></main>')+
        '<script>document.getElementById("native-revision").onchange=e=>location.href="/native?revision="+encodeURIComponent(e.target.value);</script></html>')
    return html.encode('utf-8'), origin


def loopback(host):
    if host == 'localhost':
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def install_isolation(session, ports=(18768,)):
    """Process-local, permanent guards: call only inside the isolated HA worker."""
    session = Path(session).resolve(strict=True)
    config = session/'config'
    temporary = session/'tmp'
    temporary.mkdir(exist_ok=True)
    os.environ['TEMP'] = os.environ['TMP'] = str(temporary)
    sys.dont_write_bytecode = True
    import tempfile
    tempfile.tempdir = str(temporary)
    stats = dict(nonloopback_network_blocked=0, operational_path_blocked=0)
    connect, connect_ex, bind, dns, socketpair, sendto = socket.socket.connect, socket.socket.connect_ex, socket.socket.bind, socket.getaddrinfo, socket.socketpair, socket.socket.sendto
    internal = threading.local()
    def check(address, *, connecting=False):
        if (not isinstance(address, tuple) or not loopback(address[0])
                or connecting and address[1] not in ports and not getattr(internal, 'socketpair', False)):
            stats['nonloopback_network_blocked'] += 1
            raise OSError('Native FPA review permits loopback networking only')
    def guarded_connect(sock, address):
        check(address, connecting=True)
        return connect(sock, address)
    def guarded_connect_ex(sock, address):
        check(address, connecting=True)
        return connect_ex(sock, address)
    def guarded_bind(sock, address):
        check(address)
        return bind(sock, address)
    def guarded_sendto(sock, data, *args):
        check(args[-1], connecting=True)
        return sendto(sock, data, *args)
    def guarded_dns(host, *args, **kwargs):
        check((host, 0))
        return dns(host, *args, **kwargs)
    def guarded_socketpair(*args, **kwargs):
        # Windows asyncio's self-pipe uses Python's loopback socketpair fallback.
        # Only that synchronous standard-library factory may use an ephemeral
        # local port; ordinary connections still require a declared service port.
        internal.socketpair = True
        try:
            return socketpair(*args, **kwargs)
        finally:
            internal.socketpair = False
    socket.socket.connect, socket.socket.connect_ex, socket.socket.bind, socket.getaddrinfo = guarded_connect, guarded_connect_ex, guarded_bind, guarded_dns
    socket.socket.sendto = guarded_sendto
    if hasattr(socket.socket, 'sendmsg'):
        sendmsg = socket.socket.sendmsg
        def guarded_sendmsg(sock, *args):
            if len(args) >= 4 and args[3] is not None:
                check(args[3], connecting=True)
            return sendmsg(sock, *args)
        socket.socket.sendmsg = guarded_sendmsg
    socket.socketpair = guarded_socketpair
    def audit(event, args):
        if event == 'open' and isinstance(args[0], (str, bytes, os.PathLike)):
            path = Path(os.fsdecode(args[0])).resolve()
            mode, flags = args[1], args[2]
            write = isinstance(mode, str) and any(c in mode for c in 'wax+') or isinstance(flags, int) and flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC)
            private = '.storage' in path.parts or path.name in ('secrets.yaml', '.netrc', '.env', 'configuration.yaml')
            if write and not path.is_relative_to(session) or private and not path.is_relative_to(config):
                stats['operational_path_blocked'] += 1
                raise PermissionError('Native FPA review refuses writes and operational storage outside its owned session')
        elif event in ('os.mkdir', 'os.remove', 'os.rmdir', 'os.rename'):
            paths = args[:2] if event == 'os.rename' else args[:1]
            for name in paths:
                if isinstance(name, (str, bytes, os.PathLike)) and not Path(os.fsdecode(name)).resolve().is_relative_to(session):
                    stats['operational_path_blocked'] += 1
                    raise PermissionError('Native FPA review refuses mutation outside its owned session')
    sys.addaudithook(audit)
    # aiohttp's c-ares resolver can bypass Python getaddrinfo. Reject HTTP URLs
    # before resolving, in addition to socket enforcement for other clients.
    import aiohttp
    from yarl import URL
    request = aiohttp.ClientSession._request
    async def guarded_request(client, method, url, **kwargs):
        target = URL(url)
        if target.host is not None:
            check((target.host, target.port or 80), connecting=True)
        return await request(client, method, url, **kwargs)
    aiohttp.ClientSession._request = guarded_request
    return stats


def frontend_assets(value):
    if value.get('frontend_assets'):
        path = Path(value['frontend_assets']).resolve(strict=True)
        sys.path.insert(0, str(path))
    if importlib.metadata.version('homeassistant') != CORE_VERSION or importlib.metadata.version('home-assistant-frontend') != FRONTEND_VERSION:
        raise ValueError('Native review requires the exact matched Core/frontend development dependencies')


async def boot(value):
    """Reusable real Core boot for isolated UI and bounded startup measurements."""
    from homeassistant.core import HomeAssistant
    from homeassistant.bootstrap import async_from_config_dict
    from homeassistant.loader import async_setup as setup_loader
    from homeassistant.helpers.storage import Store
    from homeassistant.auth.const import GROUP_ID_ADMIN
    from homeassistant.components.onboarding.const import STEPS
    hass = HomeAssistant(value['config'])
    hass.data['_fpa_native_review_availability'] = {'status':'initializing'}
    hass.config.skip_pip = True
    setup_loader(hass)
    await Store(hass, 4, 'onboarding', private=True).async_save({'done': list(STEPS)})
    configuration = {'homeassistant': {'name': 'SYNTHETIC FPA UI Review', 'latitude': -28.86,
        'longitude': 153.56, 'elevation': 0, 'unit_system': 'metric', 'time_zone': 'Australia/Sydney',
        'country': 'AU', 'auth_providers': [{'type':'homeassistant'}]},
        'http': {'server_host':'127.0.0.1', 'server_port':value['port'], 'use_x_frame_options':False},
        'frontend': {}, 'config': {}, 'diagnostics': {}, 'lovelace': {}, 'history': {},
        'recorder': {}, 'fuel_prices_atlas': {}}
    # Confirm only this owned installation's explicit HTTP settings using Core's
    # native store API. A previous unconfirmed YAML migration otherwise falls
    # back to port 8123 on restart, which isolation correctly refuses.
    from homeassistant.components.http.config import HTTP_STORAGE_SCHEMA, async_get_and_load_store
    http_store = await async_get_and_load_store(hass)
    await http_store.async_set_pending(HTTP_STORAGE_SCHEMA(configuration['http']))
    if http_store.pending is not None:
        await http_store.async_promote_pending()
    await http_store.async_mark_yaml_migration_done()
    from aiohttp import web
    from homeassistant.components.http.server import HomeAssistantHTTP
    from homeassistant.helpers.http import HomeAssistantView
    origin = 'http://127.0.0.1:'+str(value['port'])
    @web.middleware
    async def review_boundaries(request, handler):
        if request.host != '127.0.0.1:'+str(value['port']):
            raise web.HTTPForbidden(text='Native review requires its literal loopback origin')
        if request.method not in ('GET', 'HEAD', 'OPTIONS'):
            if request.headers.get('Origin') not in (None, origin):
                raise web.HTTPForbidden(text='Native review refuses cross-origin writes')
            if request.path in ('/api/config/config_entries/flow', '/api/config/config_entries/options/flow',
                                '/api/config/config_entries/subentries/flow'):
                payload = await request.json()
                selected = payload.get('handler')
                if request.path.endswith('/config_entries/flow'):
                    allowed = selected == 'fuel_prices_atlas'
                else:
                    entry_id = selected[0] if isinstance(selected, list) and selected else selected
                    entry = hass.config_entries.async_get_entry(entry_id) if isinstance(entry_id, str) else None
                    allowed = entry is not None and entry.domain == 'fuel_prices_atlas'
                if not allowed:
                    raise web.HTTPForbidden(text='This synthetic review permits FPA configuration journeys only')
        return await handler(request)
    async def security_headers(request, response):
        response.headers['Content-Security-Policy'] = ("default-src 'self'; script-src 'self' 'unsafe-inline' blob:; "
            "style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; font-src 'self' data:; "
            "media-src 'self' blob:; worker-src 'self' blob:; object-src 'none'; base-uri 'self'; "
            "connect-src 'self' "+origin+' ws://127.0.0.1:'+str(value['port'])+"; form-action 'self'; frame-src 'self'; "
            'frame-ancestors http://127.0.0.1:'+str(value['reviewer_port']))
        response.headers['Referrer-Policy'] = 'no-referrer'
        response.headers['Permissions-Policy'] = 'geolocation=(), camera=(), microphone=()'
    class ReviewStatus(HomeAssistantView):
        url = '/api/fpa_native_review/status'
        name = 'api:fpa_native_review:status'
        requires_auth = False
        async def get(self, request):
            status = dict(schema=SCHEMA, synthetic=True, revision=value['revision'],
                review=value['review'], ha_core=CORE_VERSION, ha_frontend=FRONTEND_VERSION,
                native_dialogs=hass.data['_fpa_native_review_availability'])
            if os.environ.get('FPA_TEST_ONBOARDING_BLOCKING') == '1':
                from custom_components.fuel_prices_atlas.provider_onboarding import guides
                info = guides.cache_info()
                status['onboarding_cache'] = {'hits': info.hits, 'misses': info.misses}
            return self.json(status)
    original_http_init = HomeAssistantHTTP.__init__
    def create_http(http, *args, **kwargs):
        original_http_init(http, *args, **kwargs)
        http.app.middlewares.append(review_boundaries)
        http.app.on_response_prepare.append(security_headers)
        http.register_view(ReviewStatus())
    # Core starts/finalises its HTTP application during component setup. Attach
    # restrictions at actual server construction, before any route is served;
    # restore the factory immediately after this one isolated bootstrap.
    HomeAssistantHTTP.__init__ = create_http
    try:
        if await async_from_config_dict(configuration, hass) is not hass:
            raise RuntimeError('Isolated native HA configuration did not start')
    except BaseException:
        await hass.async_stop(force=True)
        raise
    finally:
        HomeAssistantHTTP.__init__ = original_http_init
    # Native Core's component import executor is the required cold-import
    # boundary. Never import FPA's guarded shared Core on the event loop.
    await hass.async_add_executor_job(importlib.import_module, 'custom_components.fuel_prices_atlas')
    from homeassistant.setup import async_setup_component
    if not await async_setup_component(hass, 'fuel_prices_atlas', configuration):
        print(json.dumps({'native_setup_failed': True,
            'last_stage': hass.data.get('_fpa_startup_stage'),
            'component_loaded': 'fuel_prices_atlas' in hass.config.components}), flush=True)
        await hass.async_stop(force=True)
        raise RuntimeError('The exact FPA component did not become ready in the synthetic installation')
    users = await hass.auth.async_get_users()
    user = next((user for user in users if user.name == 'SYNTHETIC UI reviewer' and not user.system_generated), None)
    if user is None:
        user = await hass.auth.async_create_user('SYNTHETIC UI reviewer', group_ids=[GROUP_ID_ADMIN], local_only=True)
    provider = hass.auth.get_auth_provider('homeassistant', None)
    from homeassistant.auth.providers.homeassistant import InvalidAuth, InvalidUsername
    try:
        await provider.async_validate_login(value['username'], value['password'])
    except InvalidAuth:
        # Only this named synthetic account exists in the owned test config.
        # add_auth raises if it already exists; then change its synthetic password.
        try:
            await provider.async_add_auth(value['username'], value['password'])
        except InvalidUsername:
            await provider.async_change_password(value['username'], value['password'])
    credentials = await provider.async_get_or_create_credentials({'username':value['username']})
    if credentials not in user.credentials:
        await hass.auth.async_link_user(user, credentials)
    await provider.async_validate_login(value['username'], value['password'])
    from custom_components.fuel_prices_atlas.data import runtime, ValidationFailure
    state = runtime(hass)
    saved_validator = state.validator
    async def synthetic_validator(service, values):
        if 'SYNTHETIC-INVALID' in values.values():
            raise ValidationFailure('invalid_auth')
        if 'SYNTHETIC-OFFLINE' in values.values():
            raise ValidationFailure('cannot_connect')
        if any(not str(v).startswith('SYNTHETIC-') for v in values.values()):
            raise ValidationFailure('invalid_auth')
        return await saved_validator(service, values)
    state.validator = synthetic_validator
    # Only the owned synthetic review worker uses this in-memory transport.
    # Reuse the existing WA acquisition fixture; no provider requests leave
    # this isolated worker. Other providers remain blocked by socket isolation.
    from custom_components.fuel_prices_atlas.routine_policy import KEY as ROUTINE_KEY
    from synthetic_qld import SyntheticQLDSession
    # Exercise restart and diagnostics with a populated, fully synthetic store.
    synthetic_qld = SyntheticQLDSession(station_count=1024)
    from synthetic_wa import SyntheticWAFeed
    synthetic_wa = SyntheticWAFeed()
    routine = hass.data[ROUTINE_KEY]
    from homeassistant.helpers.aiohttp_client import async_get_clientsession
    routine.session_factory = lambda provider: (
        synthetic_qld if provider == 'QLD' else synthetic_wa if provider == 'WA'
        else async_get_clientsession(hass))
    # The real frontend requires Core's get_services bootstrap response. Do not
    # advertise a usable native installation when incomplete developer
    # dependencies make that genuine command fail after authentication.
    from homeassistant.helpers.service import async_get_all_descriptions
    try:
        await async_get_all_descriptions(hass)
    except ModuleNotFoundError as error:
        hass.data['_fpa_native_review_availability'] = {'status':'blocked', 'missing_dependency':error.name}
        logging.getLogger(__name__).exception('Native frontend bootstrap dependency unavailable; registered service domains: %s',
            sorted(hass.services.async_services_internal()))
    else:
        hass.data['_fpa_native_review_availability'] = {'status':'ready'}
    await hass.async_start()
    if os.environ.get('FPA_TEST_ONBOARDING_BLOCKING') == '1':
        # Isolated acceptance worker only: enable HA's actual loop guard before
        # the first real config flow. The catalogue has not been loaded here.
        await hass.async_add_executor_job(importlib.import_module,
                                          'custom_components.fuel_prices_atlas.provider_onboarding')
        from homeassistant import block_async_io
        block_async_io._IN_TESTS = False  # The owned worker must check real file calls.
        block_async_io.enable()
        assert {'read_text', 'open'} <= {call.function for call in block_async_io._BLOCKED_CALLS.calls}
        print('FPA native onboarding blocking detector enabled', flush=True)
    return hass


async def serve(value):
    logging.basicConfig(level=logging.INFO, format='%(levelname)s %(name)s %(message)s')
    frontend_assets(value)
    config = Path(value['config'])
    os.chdir(config)
    sys.path.insert(0, str(config))
    stats = install_isolation(Path(value['session']), (value['port'],))
    hass = None
    try:
        hass = await boot(value)
        from custom_components.fuel_prices_atlas.startup import startup_timings
        ready = dict(schema=SCHEMA, state='ready', native_dialogs=hass.data['_fpa_native_review_availability'], pid=os.getpid(), url='http://127.0.0.1:'+str(value['port']),
            review=value['review'], revision=value['revision'], ha_core=CORE_VERSION, ha_frontend=FRONTEND_VERSION,
            generated_at=value['created_at'], startup=startup_timings(hass), isolation=stats, journeys=value['journeys'])
        save(Path(value['session'])/'native-ready.json', ready)
        print(json.dumps(ready), flush=True)
        from homeassistant.const import EVENT_HOMEASSISTANT_STOP
        stopped = asyncio.Event()
        hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP, lambda event: stopped.set())
        await stopped.wait()
    finally:
        if hass is not None:
            await hass.async_stop()


def main():
    parser = ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    prepare_parser = sub.add_parser('prepare')
    prepare_parser.add_argument('--workspace', type=Path, required=True)
    prepare_parser.add_argument('--source', type=Path, required=True)
    prepare_parser.add_argument('--commit', required=True)
    prepare_parser.add_argument('--status', choices=('published_release','development_candidate'), required=True)
    prepare_parser.add_argument('--intended-version')
    prepare_parser.add_argument('--frontend-assets', type=Path)
    prepare_parser.add_argument('--port', type=int, default=18768)
    prepare_parser.add_argument('--reviewer-port', type=int, default=8768)
    serve_parser = sub.add_parser('serve')
    serve_parser.add_argument('descriptor', type=Path)
    register_parser = sub.add_parser('register')
    register_parser.add_argument('--review-workspace', type=Path, required=True)
    register_parser.add_argument('descriptor', type=Path)
    args = parser.parse_args()
    if args.command == 'prepare':
        print(prepare(args.workspace, args.source, args.commit, status=args.status,
            intended=args.intended_version, frontend=args.frontend_assets, port=args.port, reviewer_port=args.reviewer_port))
    elif args.command == 'register':
        print(register(args.review_workspace, args.descriptor))
    else:
        asyncio.run(serve(descriptor(args.descriptor)))


if __name__ == '__main__':
    main()

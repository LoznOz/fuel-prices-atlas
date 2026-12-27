"""Managed MyFuel NT connection and one-step routine acquisition scheduler."""
from .startup_observer import observed, phase, note, lock_wait, run_executor

import asyncio
from datetime import UTC, datetime, timedelta
from email.utils import parsedate_to_datetime
import json
from functools import partial
from uuid import uuid4

import aiohttp
from homeassistant.helpers.storage import Store as HAStore

from . import nt_snapshots as nt
from . import provider_compliance as compliance
from . import provider_snapshots as sources
from .const import DOMAIN
from .data import ProviderDefinition, ProviderPresentation, runtime
from .routine_policy import KEY, OPTION, POLICIES, parse, utc
from .routine_storage import BudgetHold

SERVICE = POLICIES['NT']['service']
POLICY = 'nt.private.current.v1'
BASE = 'https://myfuelnt.nt.gov.au'
PATHS = {
    'token': ('POST', '/api/token'),
    'reference': ('GET', '/api/v1/getReferenceData'),
    'prices': ('POST', '/api/v1/getFuelPrice/fuelOutletIdentifier'),
}
SPACING = timedelta(minutes=1)
COHORT_WINDOW = timedelta(hours=2)
DEFINITION = ProviderDefinition(
    SERVICE, 'MyFuel NT', ('NT',), ('username', 'password'),
    ProviderPresentation('Northern Territory — MyFuel NT', 'NT — MyFuel NT',
        credential_labels=(('username', 'Username'), ('password', 'Password')),
        help_text='Use the individual MyFuel NT API credentials issued by NT Consumer Affairs.',
        options_title='NT - MyFuel NT', source_identity=SERVICE,
        source_label='MyFuel NT / Northern Territory of Australia',
        source_colours=('#865128', '#f2b780'), credential_term='API credentials',
        credential_prompt='Save your individual MyFuel NT API username and password. This sends no request and leaves update authorisation unchanged.'),
)


def cohort_expired(series, now):
    return len(series) > 1 and now - series[1].envelope.started >= COHORT_WINDOW


@observed('nt_connection_restore')
async def attach(hass, installation, existing):
    from .provider_runtime import HOST

    key = f'{DOMAIN}.nt_connection'
    store = HAStore(hass, 1, key, private=True, atomic_writes=True)
    value = await store.async_load()
    if value is None:
        if any(e.data.get('service') == SERVICE for e in existing):
            raise ValueError('nt_original_identity_missing')
        value = {'account': 'local-' + uuid4().hex}
        with phase(hass,'storage_commit'):
            await store.async_save(value)
            note('commit_returned')
        confirmed=await HAStore(hass, 1, key, private=True, atomic_writes=True).async_load()==value
        note('readback_confirmed' if confirmed else 'readback_unconfirmed')
        if not confirmed:
            raise ValueError('nt_identity_not_persisted')
    if (type(value) is not dict or set(value) != {'account'}
            or type(value['account']) is not str or len(value['account']) != 38
            or not value['account'].startswith('local-')):
        raise ValueError('nt_identity_invalid')
    installation.accounts['NT'] = value['account']
    installed = {'NT': {'enabled': False, 'grant': None, 'compliance': {}}}
    installation.options.update(installed)
    from .local_installation import restore_reviews
    restore_reviews(installed, existing)
    host = hass.data[HOST]
    host.options['NT'] = {'acquisition_enabled': False}
    host.states['NT'] = {'status': 'acquisition_disabled', 'requires_review': False}
    host.compliance_options['NT'] = installed['NT']['compliance']
    state = runtime(hass)
    if state.definition(SERVICE) is None:
        state.definitions = (*state.definitions, DEFINITION)


async def options_step(flow, user_input=None):
    from .routine_options import accounting_summary, routine_form, native_input, reset_draft, validation_error

    entry = flow.config_entry
    host = flow.hass.data.get(KEY)
    if host is None:
        return flow.async_abort(reason='no_approved_providers')
    current = parse('NT', entry.options.get(OPTION))
    draft = getattr(flow, '_routine_review_draft', None)
    errors = {}
    if user_input is not None:
        try:
            reset=reset_draft('NT',current,user_input)
            if reset is not None:
                flow._routine_review_draft=reset
                return routine_form(flow,reset,{},accounting_summary('NT',reset))
            user_input = native_input('NT', user_input, draft or current)
            if type(user_input) is not dict or set(user_input) != (set(current) - {'version'}) | {'resume_after_review'}:
                raise ValueError('invalid_routine_options')
            resume = user_input['resume_after_review']
            if type(resume) is not bool:
                raise ValueError('invalid_routine_options')
            value = parse('NT', {'version': 1, **{k: user_input[k] for k in current if k != 'version'}})
            if value['enabled']:
                reason = compliance.reason(POLICY, host.controls('NT'), action='acquire')
                if reason in ('compliance_review_missing', 'personal_use_review_incomplete',
                              'compliance_terms_changed', 'compliance_review_expired_or_invalid'):
                    flow._routine_review_draft = {**value, 'resume_after_review': resume}
                    return await flow.async_step_provider_use()
                compliance.require(POLICY, host.controls('NT'), action='acquire')
            first = OPTION not in entry.options
            if resume and 'NT' not in host.stores:
                raise ValueError('routine_storage_unavailable')
            if first or value != current or resume:
                await host.apply_provider_options('NT', value, first=first, resume=resume,
                                                   await_update=first or value != current)
            return flow.async_create_entry(title='', data={**entry.options, OPTION: value})
        except (ValueError, TypeError, OSError):
            errors['base'] = validation_error('NT',user_input) or 'routine_configuration_rejected'
    return routine_form(flow, draft or current, errors, accounting_summary('NT', current))


class ResponseError(Exception):
    def __init__(self, code, *, hold=None, detail=None):
        super().__init__(code)
        self.code = code
        self.hold = hold
        self.detail = detail if detail in ('response_body_empty','response_body_exceeds_limit') else None


def decode_token(body, received):
    """Use the earliest valid server expiry. No token is written to disk."""
    try:
        data = json.loads(body)
        token = data['access_token']
        kind = data.get('token_type', data.get('Token_type', 'Bearer'))
        if (type(token) is not str or not 0 < len(token) <= 16384
                or not token.isascii() or any(not 33 <= ord(c) <= 126 for c in token)
                or type(kind) is not str or kind.casefold() != 'bearer'):
            raise ValueError()
        candidates = []
        if 'expires_in' in data:
            seconds = data['expires_in']
            if type(seconds) is str and seconds.isascii() and seconds.isdecimal() and len(seconds) <= 8:
                seconds = int(seconds)
            if type(seconds) is not int or not 0 < seconds <= 7 * 86400:
                raise ValueError()
            candidates.append(received + timedelta(seconds=seconds))
        if '.expires' in data:
            value = data['.expires']
            try:
                expiry = datetime.fromisoformat(value)
            except ValueError:
                expiry = parsedate_to_datetime(value)
            if expiry.utcoffset() is None:
                raise ValueError()
            candidates.append(expiry.astimezone(UTC))
        expires = min(candidates)
        if not received + timedelta(seconds=120) < expires <= received + timedelta(days=7):
            raise ValueError()
        return token, expires - timedelta(seconds=120)
    except (ValueError, TypeError, KeyError, AttributeError, OverflowError, RecursionError):
        raise ResponseError('token_validation_rejected', hold='request_rejected') from None


class Engine:
    def __init__(self, host, store, entry):
        self.host = host
        self.store = store
        self.entry = entry
        self.credentials = dict(entry.data['credentials'])
        self.generation = host.generations.get('NT', 0)
        self.token = None
        self.token_rejected = False
        self.closed = False

    def stop(self):
        self.closed = True
        self.token = None
        self.credentials.clear()

    def active(self):
        return (not self.closed and self.host.enabled('NT')
                and self.generation == self.host.generations.get('NT', 0)
                and self.credentials == self.entry.data.get('credentials'))

    def plan(self, state, now, options):
        if state['hold'] or state['pending']:
            return None
        if state['events'] and now < datetime.fromisoformat(state['events'][-1]['at']):
            return None
        if state['last'] and now < max(state['last'].values()) + SPACING:
            return None
        if any(datetime.fromisoformat(e['server_not_before']) > now
               for e in state['events'] if e.get('server_not_before')):
            return None
        last = state['cycles'][-1] if state['cycles'] else None
        if last and now < datetime.fromisoformat(last['next_due']):
            return None
        cache = self.host.nt_cache
        series = cache.pending
        reference = (series or cache.accepted or (None,))[0]
        operation = 'prices'
        if reference is None or now >= reference.envelope.finished + timedelta(hours=options['catalogue_hours']):
            operation = 'reference'
            series = ()
        elif cohort_expired(series, now):
            series = (reference,)
        if self.token is None or now >= self.token[1]:
            operation = 'token'
        return operation, reference, series

    async def request(self, operation, ids):
        method, path = PATHS[operation]
        kwargs = {'allow_redirects': False, 'timeout': aiohttp.ClientTimeout(total=30),
                  'headers': {'Accept': 'application/json'}}
        if operation == 'token':
            values = self.credentials
            kwargs['data'] = {'grant_type': 'password', 'username': values['username'],
                              'password': values['password']}
        else:
            kwargs['headers']['Authorization'] = 'Bearer ' + self.token[0]
            if operation == 'prices':
                kwargs['json'] = {'FuelOutletIdentifier': list(ids)}
        started = utc(self.host.clock())
        async with self.host._session('NT').request(method, BASE + path, **kwargs) as response:
            status = response.status
            if status == 403 or (operation == 'token' and status in (400, 401)):
                raise ResponseError('invalid_auth', hold='invalid_auth')
            if status == 401:
                if self.token_rejected:
                    raise ResponseError('invalid_auth', hold='invalid_auth')
                self.token_rejected = True
                self.token = None
                raise ResponseError('access_token_rejected')
            if status in (408, 425, 429) or 500 <= status <= 599:
                raise ResponseError('rate_limited' if status == 429 else 'transport_http_failure')
            if status != 200:
                raise ResponseError('request_rejected', hold='request_rejected')
            if response.content_type != 'application/json':
                raise ResponseError('response_type_rejected', hold='request_rejected')
            data = bytearray()
            limit = 65536 if operation == 'token' else 2 * 1024 * 1024
            async for chunk in response.content.iter_chunked(32768):
                data.extend(chunk)
                if len(data) > limit:
                    raise ResponseError('response_size_rejected', hold='request_rejected',detail='response_body_exceeds_limit')
        finished = utc(self.host.clock())
        if operation == 'token':
            return decode_token(data, finished)
        body = bytes(data)
        if not body:
            raise ResponseError('response_size_rejected', hold='request_rejected',detail='response_body_empty')
        return sources.Document(body, sources.Envelope('NT', operation, sources.sha(body),
                                                       started, finished, 'trusted_transport'))

    def advance(self, operation, document, reference, catalogue, ids, series):
        previous = self.host.nt_cache
        if operation == 'reference':
            total = len(nt.batches(nt.reference(document)))
            return nt.Cache(previous.accepted, (document,), total), None
        nt.prepare(document, catalogue, ids)
        series = (*(series or (reference,)), document)
        total = len(nt.batches(catalogue))
        if len(series) - 1 == total:
            return nt.Cache(series), nt.build(series)
        return nt.Cache(previous.accepted, series, total), None

    async def tick(self):
        host = self.host
        if not self.active():
            return
        now = utc(host.clock())
        state = host.cached_states['NT']
        options = host.options('NT')
        selection = self.plan(state, now, options)
        if selection is None:
            return
        operation, reference, series = selection
        catalogue = ids = None
        if operation == 'prices':
            catalogue = await host.io(nt.reference, reference)
            ids = nt.batches(catalogue)[max(0, len(series) - 1)]
        if not self.active():
            return
        with host.acquiring('NT'):
            # Refresh the durable charge projection before handoff. A cancelled
            # reservation remains charged and holds the connector for review.
            try:
                from .core_bridge import core_module
                request_id = await core_module('network_budget').local_io(host.drained_io(partial(
                    self.store.reserve,operation,utc(host.clock()),SPACING,
                    guarded_transport=operation in POLICIES['NT']['pretransport_operations'])))
            except BudgetHold:
                return
            host.refreshing['NT'] = operation
            outcome, hold, stage = 'success', None, 'reservation'
            reason = None
            failure_reason = None
            value = candidate = token = None
            try:
                host.cached_states['NT'] = await host.drained_io(self.store.state)
                if self.active():
                    try:
                        received = await self.request(operation, ids)
                        stage = 'download_completed'
                        if operation == 'token':
                            token = received
                        else:
                            value, candidate = await host.io(self.advance, operation, received, reference, catalogue, ids, series)
                        stage = 'validation_completed'
                    except ResponseError as error:
                        outcome, hold = error.code, error.hold
                        reason=error.detail
                        failure_reason = {'response_type_rejected':'content_type_rejected',
                            'rate_limited':'http_status_rejected','transport_http_failure':'http_status_rejected',
                            'request_rejected':'http_status_rejected','invalid_auth':'http_status_rejected'}.get(error.code)
                    except (aiohttp.ClientConnectionError, aiohttp.ClientPayloadError, TimeoutError) as error:
                        outcome = 'transport_failure'
                        from .core_bridge import core_module
                        failure_reason = ('local_operation_timeout' if isinstance(error,core_module('network_budget').LocalOperationTimeout) else
                            'timeout' if isinstance(error,TimeoutError) else
                            'body_read_error' if isinstance(error,aiohttp.ClientPayloadError) else 'connection_error')
                    except ValueError as error:
                        outcome, hold = 'validation_rejected', 'request_rejected'
                        code = str(error)
                        if code in nt.VALIDATION_REASONS:
                            reason = code
                if not self.active():
                    outcome, hold = 'owner_stopped', None
                    value = candidate = token = None
                at = utc(host.clock())
                state = await host.drained_io(self.store.state)
                failures = 0
                for cycle in reversed(state['cycles']):
                    if cycle['outcome'] in ('success', 'owner_stopped'):
                        break
                    failures += 1
                delay = SPACING
                if candidate is not None:
                    delay = timedelta(minutes=options['price_minutes'])
                elif outcome not in ('success', 'owner_stopped', 'access_token_rejected'):
                    delay = timedelta(minutes=min(60, 5 * 2 ** min(failures, 4)))
                diagnostic = {'last_verified_stage': stage, 'lifecycle_outcome': outcome,'request_ids':[request_id]}
                if reason is not None and outcome in ('validation_rejected','response_size_rejected'):
                    diagnostic['reason_code'] = reason
                if failure_reason is not None:
                    from .failure_evidence import describe
                    from .provider_transport import AcquisitionError
                    safe=describe('NT',operation,'acquisition',AcquisitionError('acquisition_failed',
                        reason=failure_reason,http_status=state['responses'].get(request_id)))
                    safe['request_id']=request_id
                    diagnostic['failure_evidence']=safe
                    import logging
                    try:logging.getLogger(__name__).warning('FPA acquisition failure: %s',safe)
                    except Exception:pass
                def finish():
                    return self.store.complete((request_id,), operation, outcome, at, at + delay,
                        value=value, hold=hold, processing_diagnostic=diagnostic,
                        commit_guard=self.active if value is not None else None)
                try:
                    await host.drained_io(finish)
                except BudgetHold:
                    await host.drained_io(lambda: self.store.complete((request_id,), operation, 'owner_stopped',
                        at, at + SPACING, processing_diagnostic=diagnostic))
                host.cached_states['NT'] = await host.drained_io(self.store.state)
                if not self.active():
                    if value is not None:
                        # Options/unload must not expose a late generation. Restore
                        # from the sealed cache on the next active owner.
                        host.nt_reload = True
                    return
                if outcome == 'invalid_auth':
                    self.token = None
                    host.validated.discard('NT')
                elif outcome == 'access_token_rejected':
                    host.validated.discard('NT')
                elif token is not None:
                    self.token = token
                    host.validated.add('NT')
                elif value is not None:
                    self.token_rejected = False
                    host.nt_cache = value
                    if candidate is not None:
                        host.snapshots['NT'] = candidate
                        from homeassistant.helpers.dispatcher import async_dispatcher_send
                        async_dispatcher_send(host.hass, 'fpa_fuelcheck_family_updated')
            finally:
                host.refreshing.pop('NT', None)

def bootstrap_progress(host, recovery):
    """Describe the first accepted catalogue using loaded, verified journal state."""
    cache = host.nt_cache
    journal = host.cached_states.get('NT') or {}
    staged = max(0, len(cache.pending) - 1)
    committed = max(0, len(cache.accepted) - 1)
    expired = cohort_expired(cache.pending, utc(host.clock()))
    latest = journal.get('cycles', ())
    outcome = latest[-1]['outcome'] if latest else None
    reason = recovery.get('state')
    if committed and 'NT' in host.snapshots:
        state = 'published'
    elif host.running and 'NT' in host.refreshing:
        state = 'downloading'
    elif reason == 'uncertain_request':
        state = 'recovery_pending'
    elif reason == 'deterministic_validation_review':
        state = 'validation_hold'
    elif recovery.get('action') == 'hold':
        state = 'on_hold'
    elif recovery.get('action') in ('ready', 'wait'):
        state = 'recovery_pending' if expired or outcome not in (None, 'success') else 'scheduled'
    else:
        state = 'inactive'
    received = committed if state == 'published' else 0 if expired else staged
    expected = committed if state == 'published' else cache.pending_batch_total
    remaining = expected - received if expected is not None else None
    return {'state': state, 'reference_staged': bool(cache.pending),
            'staged_price_batches': staged, 'committed_price_batches': committed,
            'staged_cohort_expired': expired,
            'received_price_batches': received, 'expected_price_batches': expected,
            'remaining_price_batches': remaining, 'next_price_batch': received + 1 if remaining else None}


def recovery_status(host):
    from .routine_policy import WINDOW

    state = host.cached_states.get('NT')
    if state is None:
        return None
    now = utc(host.clock())
    if 'NT' in host.errors:
        return {'action': 'hold', 'state': 'integrity_review_required'}
    if state['pending']:
        return {'action': 'hold', 'state': 'uncertain_request'}
    if state['hold']:
        reason = 'authentication_failure' if state['hold'] == 'invalid_auth' else 'deterministic_validation_review'
        return {'action': 'hold', 'state': reason}
    if not host.options('NT')['enabled']:
        return None
    if compliance.reason(POLICY, host.controls('NT'), action='acquire', now=now):
        return {'action': 'hold', 'state': 'consent_required'}
    if state['events'] and now < datetime.fromisoformat(state['events'][-1]['at']):
        return {'action': 'hold', 'state': 'clock_untrusted'}
    store = host.stores['NT']
    charges = store._charges(state['events'])
    limit = host.effective_ceiling('NT')
    if sum(now - WINDOW < at <= now for _, at in charges) >= limit:
        return {'action': 'hold', 'state': 'budget_constrained'}
    limits = [now]
    limits.extend(datetime.fromisoformat(e['server_not_before'])
                  for e in state['events'] if e.get('server_not_before'))
    if state['cycles']:
        limits.append(datetime.fromisoformat(state['cycles'][-1]['next_due']))
    if state['last']:
        limits.append(max(state['last'].values()) + SPACING)
    due = max(limits)
    return {'action': 'wait' if due > now else 'ready', 'state': 'scheduled',
            'mode': 'normal', 'next_permitted_attempt': due.isoformat()}

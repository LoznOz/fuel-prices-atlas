"""Offline MyFuel NT runtime, publication, lifecycle and consumer regression tests."""

import asyncio
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from decimal import Decimal
import json
from pathlib import Path
from runpy import run_path
from threading import get_ident
from types import SimpleNamespace
from uuid import uuid4

from homeassistant.config_entries import ConfigEntryState
import pytest

from custom_components.fuel_prices_atlas import (
    api_usage, fuelcheck_consumer, local_installation, monitoring, multi_consumer,
    nt_runtime, nt_snapshots as nt, provider_compliance as compliance,
    provider_runtime, provider_snapshots as snapshots, routine_policy, routine_runtime,
    routine_storage, sensor, support,
)

from tools.housekeeping.synthetic_ha import synthetic_ha_config


START = datetime(2026, 11, 23, tzinfo=UTC)
OWNER = '1' * 32
NATIVE_FUEL = ('U91', 'Unleaded 91')


def wire(value):
    return json.dumps(value).encode()


def outlets(count=11):
    return [{
        'FuelOutletIdentifier': f'{i:05d}', 'OutletName': f'Example outlet {i}', 'Address': 'Example Street',
        'Postcode': '0800', 'Suburb': 'Darwin', 'FuelBrandIdentifier': 'B',
        'Longitude': 130.84 + i / 1000, 'Latitude': -12.46,
    } for i in range(count)]


def reference(count=11):
    return {'Brands': [{'BrandIdentifier': 'B', 'BrandName': 'Synthetic Brand'}],
            'Fuels': [{'FuelCode': NATIVE_FUEL[0], 'Description': NATIVE_FUEL[1]}],
            'Outlets': outlets(count),
            'UnavailabilityCodes': [{'Code': 'OutOfFuel', 'Description': 'Out of fuel'}]}


def price_rows(ids):
    return [{'FuelOutletIdentifier': sid, 'AvailableFuel': [
        {'FuelCode': 'U91', 'Price': '237.90' if sid == '00000' else '209.00',
         'IsAvailable': True, 'UnavailableCode': '', 'UnavailableEta': ''}
    ]} for sid in ids]


class Feed:
    def __init__(self):
        self.now = START
        self.password = uuid4().hex
        self.access_grant = uuid4().hex
        self.calls = []
        self.price_selections = []
        self.response_seconds = 0
        self.outlet_count = 11
        self.token_lifetime = 600
        self.override = {}
        self.block = None
        self.entered = asyncio.Event()

    def request(self, method, url, *, allow_redirects, middlewares, **kwargs):
        assert not allow_redirects and url.startswith(nt_runtime.BASE + '/api/')
        route = url.removeprefix(nt_runtime.BASE)
        operation = next(op for op, definition in nt_runtime.PATHS.items() if definition == (method, route))
        middleware, = middlewares

        async def send(_):
            self.calls.append(operation)
            if operation == 'token':
                assert kwargs['data'] == {'grant_type': 'password', 'username': 'fixture-user',
                                           'password': self.password}
                assert 'Authorization' not in kwargs['headers']
                value = {'access_token': self.access_grant, 'token_type': 'bearer', 'expires_in': self.token_lifetime}
            else:
                assert kwargs['headers']['Authorization'] == f'Bearer {self.access_grant}'
                if operation == 'reference':
                    value = reference(self.outlet_count)
                else:
                    ids = kwargs['json']['FuelOutletIdentifier']
                    assert 1 <= len(ids) <= 10
                    self.price_selections.append(tuple(ids))
                    value = price_rows(ids)
            status, headers, data = self.override.get(operation, (200, {}, wire(value)))

            async def body(_):
                self.entered.set()
                if self.block is not None:
                    await self.block.wait()
                self.now += timedelta(seconds=self.response_seconds)
                yield data

            return SimpleNamespace(status=status, headers=headers, content_type='application/json',
                                   content=SimpleNamespace(iter_chunked=body), close=lambda: None)

        @asynccontextmanager
        async def enter():
            yield await middleware(object(), send)

        return enter()

    def advance(self, *, minutes=1):
        self.now += timedelta(minutes=minutes)


@pytest.fixture
async def app(monkeypatch, synthetic_ha_config):
    fixture = Path(__file__).resolve().parents[1] / 'fpa_vic_station_drift' / 'disk_fixture.py'
    directory = run_path(str(fixture))['DiskDirectory']
    monkeypatch.setattr(routine_storage, 'PrivateDirectory', directory)
    from custom_components.fuel_prices_atlas import routine_journal
    monkeypatch.setattr(routine_journal,'Directory',directory)
    import custom_components.fuel_prices_atlas.fuelcheck_storage as storage
    monkeypatch.setattr(storage, 'PrivateDirectory', directory)
    loop_thread = get_ident()
    original = routine_storage.Store.scan

    def scan(store):
        assert get_ident() != loop_thread
        return original(store)

    monkeypatch.setattr(routine_storage.Store, 'scan', scan)
    monkeypatch.setattr('homeassistant.helpers.dispatcher.async_dispatcher_send', lambda *_: None)
    monkeypatch.setattr('custom_components.fuel_prices_atlas.request_safety.notify', lambda *_: None)
    feed = Feed()
    entry = SimpleNamespace(data={'kind': 'provider', 'service': 'myfuel_nt', 'account_id': 'local-test',
        'connection_id': 'nt-connection', 'credentials': {'username': 'fixture-user', 'password': feed.password}},
        options={routine_policy.OPTION: {**routine_policy.defaults('NT'), 'rolling_limit': 100, 'enabled': True}},
        state=ConfigEntryState.LOADED, disabled_by=None)
    review = compliance.acknowledged_review(nt_runtime.POLICY, entry, OWNER, now=START)
    entry.options[compliance.REVIEW_OPTION] = review
    legacy = SimpleNamespace(stores={}, options={'NT': {}},
                             states={'NT': {}}, snapshots={}, compliance_options={'NT': review['controls']})
    hass = SimpleNamespace(data={provider_runtime.HOST: legacy},
        config_entries=SimpleNamespace(async_entries=lambda _: [entry]),
        config=SimpleNamespace(path=lambda *parts: str(synthetic_ha_config.joinpath(*parts)),
                              latitude=-12.46, longitude=130.84, time_zone='Australia/Darwin'),
        async_add_executor_job=asyncio.to_thread)
    hass.data[local_installation.KEY] = local_installation.Installation(hass, synthetic_ha_config,
        {'NT': 'local-test'}, {'NT': {'enabled': False, 'compliance': review['controls']}})
    hosts = []

    async def host(*, first=False):
        routine = routine_runtime.Host(hass, clock=lambda: feed.now, session_factory=lambda _: feed)
        hosts.append(routine)
        if first:
            await routine.io(lambda: routine.prepare('NT', routine.options('NT'), first=True))
        else:
            await routine.io(routine.restore)
        routine.owner = object()
        routine.running = True
        hass.data[routine_policy.KEY] = routine
        return routine

    try:
        yield feed, entry, legacy, hass, host
    finally:
        for routine in reversed(hosts):
            await routine.io(routine.close)


async def step(feed, host, count=1):
    for _ in range(count):
        await host.tick()
        feed.advance()


@pytest.mark.parametrize('restart', [False, True])
async def test_four_successful_responses_are_mid_bootstrap_for_214_outlets(app, restart):
    feed, _, legacy, hass, factory = app
    feed.outlet_count = 214
    feed.token_lifetime = 86400
    host = await factory(first=True)
    await step(feed, host, 4)
    assert feed.calls == ['token', 'reference', 'prices', 'prices']
    assert host.cached_states['NT']['responses'] == {1: 200, 5: 200, 9: 200, 13: 200}
    assert len(host.nt_cache.pending) == 3 and 'NT' not in host.snapshots
    assert 'NT' in host.validated and 'NT' not in host.errors
    assert host.consumer_states()['NT']['nt_batch_progress']['expected_price_batches'] == 22
    if restart:
        await host.io(host.close)
        host = await factory()
        assert len(host.nt_cache.pending) == 3 and 'NT' not in host.snapshots
        progress = host.consumer_states()['NT']['nt_batch_progress']
        assert (progress['state'], progress['received_price_batches'], progress['expected_price_batches']) == ('scheduled', 2, 22)
        await step(feed, host)  # The restored cohort reuses its batches and renews the in-memory token.
        assert feed.calls[-1] == 'token'
    await step(feed, host, 19)
    assert 'NT' not in host.snapshots
    await step(feed, host)
    assert feed.calls.count('prices') == 22 and feed.calls.count('reference') == 1
    assert feed.price_selections == [tuple(f'{sid:05d}' for sid in range(start, min(start + 10, 214)))
                                    for start in range(0, 214, 10)]
    assert len(host.snapshots['NT'].rows) == 214
    progress = host.consumer_states()['NT']['nt_batch_progress']
    assert (progress['state'], progress['received_price_batches'], progress['expected_price_batches']) == ('published', 22, 22)
    view = multi_consumer.Cache(fuelcheck_consumer.Cache((), enabled=True), host.view(legacy))
    assert len(view.eligible_projected_rows(now=feed.now, viewer_id=OWNER)) == 214
    usage = await host.io(lambda: api_usage.history(hass, now=feed.now, zone='Australia/Darwin'))
    item = next(row for row in usage['providers'] if row['provider'] == 'myfuel_nt')
    assert item['successful_price_publications'] == 1
    assert len(feed.calls) == (25 if restart else 24)
    await host.io(host.close)


async def test_physical_timing_fixture_distinguishes_journal_id_and_batch_cursor(app):
    feed, _, _, _, factory = app
    feed.outlet_count = 214
    feed.token_lifetime = 86400
    feed.response_seconds = 1
    host = await factory(first=True)
    checkpoints = {6: (13, 2, 20, 3), 36: (73, 17, 5, 18), 46: (93, 22, 0, None)}
    for minute in range(47):
        feed.now = START + timedelta(minutes=minute)
        await host.tick()
        if minute in checkpoints:
            progress = host.consumer_states()['NT']['nt_batch_progress']
            assert (max(host.cached_states['NT']['responses']), progress['received_price_batches'],
                    progress['remaining_price_batches'], progress['next_price_batch']) == checkpoints[minute]
            assert ('NT' in host.snapshots) == (minute == 46)
    assert feed.calls == ['token', 'reference', *(['prices'] * 22)]
    assert tuple(sid for batch in feed.price_selections for sid in batch) == tuple(f'{sid:05d}' for sid in range(214))
    await host.io(host.close)


async def test_staged_price_and_effective_allowance_reach_status_and_support(app):
    feed, entry, legacy, hass, factory = app
    feed.outlet_count = 214
    entry.options[routine_policy.OPTION]['rolling_limit'] = 4000
    host = await factory(first=True)
    await step(feed, host, 2)
    assert support.routine_facts(host, ())[1]['NT']['last_verified_acquisition']['stage'] == 'references_staged'
    await step(feed, host, 2)
    view = multi_consumer.Cache(fuelcheck_consumer.Cache((), enabled=True), host.view(legacy))
    facts = view.source_status(feed.now, OWNER)['NT']
    activity, recovery = support.routine_facts(host, ())
    assert facts['cache_state'] == 'missing' and facts['current_price_count'] == 0
    assert facts['routine_request_allowance'] == {'used': 4, 'remaining': 3996, 'limit': 4000, 'window_days': 31}
    assert facts['nt_batch_progress'] == {'state': 'scheduled', 'reference_staged': True,
        'received_price_batches': 2, 'expected_price_batches': 22, 'remaining_price_batches': 20,
        'next_price_batch': 3, 'staged_price_batches': 2,
        'committed_price_batches': 0, 'staged_cohort_expired': False}
    assert sensor.operational_attributes(facts)['routine_requests_remaining_31d'] == 3996
    assert 'local_requests_remaining' not in sensor.operational_attributes(facts)
    assert recovery['NT']['last_verified_acquisition']['stage'] == 'price_batch_staged'
    assert activity['NT']['rolling_remaining'] == 3996
    assert recovery['NT']['nt_batch_progress'] == facts['nt_batch_progress']
    public = support.project({'NT': facts}, versions={}, activity=activity, recovery=recovery)
    nt_background = public['background_updates_recovery']['NT']
    assert not nt_background['active_hold'] and 'remaining price batches' in nt_background['explanation']
    assert nt_background['nt_batch_progress'] == facts['nt_batch_progress']
    native = await host.io(host.diagnostics)
    assert native['NT']['acquisition_lifecycle']['stage'] == 'price_batch_staged'
    assert native['NT']['nt_batch_progress'] == facts['nt_batch_progress']
    entry.options['request_safety'] = {'version': 1, 'limit': 4, 'warning_percent': 80, 'critical_percent': 95}
    facts = view.source_status(feed.now, OWNER)['NT']
    assert facts['routine_request_allowance'] == {'used': 4, 'remaining': 0, 'limit': 4, 'window_days': 31}
    assert facts['nt_batch_progress']['state'] == 'on_hold'
    assert support.routine_facts(host, ())[0]['NT']['rolling_remaining'] == 0
    usage = await host.io(lambda: api_usage.history(hass, now=feed.now, zone='Australia/Darwin'))
    item = next(row for row in usage['providers'] if row['provider'] == 'myfuel_nt')
    assert item['local_allowance']['remaining'] == 0 and item['provider_account_remaining'] is None
    assert 'routine_request_allowance' not in view.source_status(START, OWNER)['NT']
    await host.io(host.close)


async def test_all_successful_http_responses_can_end_with_no_usable_observations(app):
    feed, _, _, hass, factory = app
    feed.outlet_count = 10
    rows = price_rows([f'{i:05d}' for i in range(10)])
    for row in rows:
        row['AvailableFuel'][0]['Price'] = '0.00'
    feed.override['prices'] = (200, {}, wire(rows))
    host = await factory(first=True)
    await step(feed, host, 3)
    activity, recovery = support.routine_facts(host, ())
    evidence = recovery['NT']['last_verified_acquisition']
    assert (evidence['http_status'], evidence['stage'], evidence['outcome'], evidence['reason_code']) == (
        200, 'download_completed', 'validation_rejected', 'nt_cohort_without_usable_observations')
    assert activity['NT']['attempts'] == 3 and 'NT' not in host.snapshots
    assert recovery['NT']['recovery_state'] == 'deterministic_validation_review'
    assert recovery['NT']['nt_batch_progress'] == {'state': 'validation_hold', 'reference_staged': True,
        'received_price_batches': 0, 'expected_price_batches': 1, 'remaining_price_batches': 1,
        'next_price_batch': 1, 'staged_price_batches': 0,
        'committed_price_batches': 0, 'staged_cohort_expired': False}
    await step(feed, host, 3)
    assert len(feed.calls) == 3
    usage = await host.io(lambda: api_usage.history(hass, now=feed.now, zone='Australia/Darwin'))
    item = next(row for row in usage['providers'] if row['provider'] == 'myfuel_nt')
    assert item['http_success_responses'] == 3 and item['successful_price_publications'] == 0
    await host.io(host.close)


async def test_expired_staging_reports_recovery_and_starts_a_fresh_cohort(app):
    feed, _, _, _, factory = app
    feed.token_lifetime = 86400
    host = await factory(first=True)
    await step(feed, host, 3)
    original_batch = host.nt_cache.pending[1]
    feed.advance(minutes=120)
    progress = host.consumer_states()['NT']['nt_batch_progress']
    assert (progress['state'], progress['staged_cohort_expired']) == ('recovery_pending', True)
    assert (progress['staged_price_batches'], progress['received_price_batches'], progress['expected_price_batches']) == (1, 0, 2)
    assert (progress['remaining_price_batches'], progress['next_price_batch']) == (2, 1)
    await step(feed, host)
    assert feed.calls == ['token', 'reference', 'prices', 'prices']
    assert len(host.nt_cache.pending) == 2 and host.nt_cache.pending[1] != original_batch
    assert host.consumer_states()['NT']['nt_batch_progress']['received_price_batches'] == 1
    assert 'NT' not in host.snapshots
    await step(feed, host)
    assert host.consumer_states()['NT']['nt_batch_progress']['state'] == 'published'
    await host.io(host.close)


@pytest.mark.parametrize(('source', 'expected'), [('237.90', '2.3790'), ('158.90', '1.5890'),
    ('20', '0.20'), ('800', '8.00'), ('99.123456', '0.99123456')])
def test_exact_conversion(source, expected):
    assert str(nt.normalize(Decimal(source))) == expected


@pytest.mark.parametrize('source', ['0', '2.379', '2379', '-109', 'NaN', 'Infinity', '99.0000001'])
def test_invalid_prices_are_not_eligible(source):
    with pytest.raises(ValueError, match='supported_range'):
        nt.normalize(Decimal(source))


@pytest.mark.parametrize('payload', [{}, {'access_token': 'none', 'expires_in': True},
    {'access_token': 'bad\r\n', 'expires_in': 900}, {'access_token': 'opaque', 'expires_in': 0},
    {'access_token': 'opaque', 'expires_in': 900, '.expires': 'invalid'}])
def test_invalid_token_evidence_is_held_without_echo(payload):
    with pytest.raises(nt_runtime.ResponseError, match='^token_validation_rejected$'):
        nt_runtime.decode_token(wire(payload), START)


def test_token_earliest_expiration_and_margin():
    payload = {'access_token': 'opaque', 'Token_type': 'Bearer', 'expires_in': '600',
               '.expires': 'Mon, 23 Nov 2026 00:05:00 GMT'}
    assert nt_runtime.decode_token(wire(payload), START) == ('opaque', START + timedelta(minutes=3))


async def test_staging_restart_publication_usage_and_consumer(app):
    feed, entry, legacy, hass, factory = app
    host = await factory(first=True)
    await step(feed, host, 3)
    assert feed.calls == ['token', 'reference', 'prices']
    assert 'NT' not in host.snapshots
    assert len(host.nt_cache.pending) == 2
    assert host.consumer_states()['NT']['nt_batch_progress']['expected_price_batches'] == 2
    await host.io(host.close)
    host = await factory()
    assert len(host.nt_cache.pending) == 2 and 'NT' not in host.snapshots
    await step(feed, host, 2)
    assert feed.calls == ['token', 'reference', 'prices', 'token', 'prices']
    snapshot = host.snapshots['NT']
    assert len(snapshot.rows) == 11
    assert snapshot.rows[0].station_code == '00000'
    assert snapshot.rows[0].raw_amount == '237.90'
    assert snapshot.rows[0].source_instant is None
    assert snapshot.rows[0].effective_from is None
    assert snapshot.rows[0].original.brand == 'Synthetic Brand'
    assert snapshots.eligibility(snapshot.rows[0], 'current', feed.now) is None
    assert snapshots.eligibility(snapshot.rows[0], 'tomorrow', feed.now)
    assert snapshots.eligibility(snapshot.rows[0], 'current', feed.now + timedelta(hours=31))
    result = await host.io(lambda: api_usage.history(hass, now=feed.now, zone='Australia/Darwin'))
    item = next(row for row in result['providers'] if row['provider'] == 'myfuel_nt')
    assert item['total_requests_charged'] == item['http_responses_recorded'] == 5
    assert item['successful_price_publications'] == 1 and item['provider_account_remaining'] is None
    view = multi_consumer.Cache(fuelcheck_consumer.Cache((), enabled=True), host.view(legacy), home=SimpleNamespace(latitude=-12.46, longitude=130.84))
    rows = view.eligible_projected_rows(now=feed.now, viewer_id=OWNER)
    assert len(rows) == 11 and rows[0]['availability'] == 'reported_available'
    assert rows[0]['compliance']['source_links'][0]['url'] == nt.SOURCE_URL
    assert not view.eligible_projected_rows(now=feed.now, viewer_id='2' * 32)
    for ranking in ('nearest', 'cheapest'):
        answer = view.query({'enabled': True, 'mode': 'current', 'origin': {'preset': 'home'}, 'fuel': 'u91', 'radius_km': 30,
                             'browse': {'ranking': ranking, 'offset': 0, 'limit': 6}}, now=feed.now, viewer_id=OWNER)
        assert len(answer['results']) == 6
    stats = monitoring.price_statistics(rows, {'fuel': 'u91', 'jurisdiction': 'NT'})
    assert stats['temporal_groups']['current']['count'] == 11
    assert len(feed.calls) == 5
    await host.io(host.close)


async def test_wrong_scope_held_and_last_good_retained(app):
    feed, _, _, _, factory = app
    host = await factory(first=True)
    await step(feed, host, 4)
    previous = host.snapshots['NT']
    feed.advance(minutes=720)
    await step(feed, host)
    feed.override['prices'] = (200, {}, wire(price_rows(['99999'])))
    await step(feed, host)
    assert host.snapshots['NT'] is previous
    assert host.cached_states['NT']['hold'] == 'request_rejected'
    assert host.cached_states['NT']['cycles'][-1]['processing_diagnostic']['last_verified_stage'] == 'download_completed'
    assert host.cached_states['NT']['cycles'][-1]['processing_diagnostic']['reason_code'] == 'nt_outlet_scope_conflict'
    activity,recovery=support.routine_facts(host,())
    report=support.project({'NT':{}},versions={},activity=activity,recovery=recovery)
    failure=report['background_updates_recovery']['NT']['last_processing_failure']
    assert failure['reason_code']=='nt_outlet_scope_conflict'
    assert 'returned outlet set differed' in failure['observed_condition']
    feed.advance(minutes=720)
    await step(feed, host)
    assert len(feed.calls) == 6
    await host.io(host.close)


async def test_server_backoff_survives_restart_and_auth_rejection_holds(app):
    feed, _, _, _, factory = app
    host = await factory(first=True)
    feed.override['token'] = (429, {'Retry-After': '1200'}, b'')
    await step(feed, host)
    evidence=host.cached_states['NT']['cycles'][-1]['processing_diagnostic']['failure_evidence']
    assert evidence['reason_code']=='rate_limited' and evidence['http_status']==429
    assert evidence['operation']=='token' and evidence['request_id']==1
    assert host.consumer_states()['NT']['nt_batch_progress']['state'] == 'recovery_pending'
    assert host.consumer_states()['NT']['nt_batch_progress']['expected_price_batches'] is None
    await host.io(host.close)
    host = await factory()
    feed.override['token'] = (400, {}, b'private authentication body')
    feed.advance(minutes=18)
    await step(feed, host)
    assert feed.calls == ['token']
    await step(feed, host)
    assert feed.calls == ['token', 'token']
    assert host.cached_states['NT']['hold'] == 'invalid_auth'
    assert host.consumer_states()['NT']['nt_batch_progress']['state'] == 'on_hold'
    state = repr(host.cached_states['NT'])
    assert 'private authentication body' not in state and feed.password not in state
    await host.io(host.close)


async def test_empty_nt_response_records_specific_safe_cause(app):
    feed,_,_,_,factory=app
    host=await factory(first=True)
    try:
        feed.override['prices']=(200,{},b'')
        await step(feed,host,3)
        cycle=host.cached_states['NT']['cycles'][-1]
        assert cycle['outcome']=='response_size_rejected'
        assert cycle['processing_diagnostic']['reason_code']=='response_body_empty'
        activity,recovery=support.routine_facts(host,())
        report=support.project({'NT':{}},versions={},activity=activity,recovery=recovery)
        failure=report['background_updates_recovery']['NT']['last_processing_failure']
        assert failure['reason_code']=='response_body_empty'
        assert report['background_updates_recovery']['NT']['last_verified_acquisition']['stage']=='headers_received'
    finally:
        await host.io(host.close)


@pytest.mark.parametrize('cancel', [False, True])
async def test_in_flight_owner_stop_retains_charge_without_late_publication(app, cancel):
    feed, _, _, _, factory = app
    host = await factory(first=True)
    await step(feed, host, 3)
    feed.entered.clear()
    feed.block = asyncio.Event()
    operation = asyncio.create_task(host.tick())
    await asyncio.wait_for(feed.entered.wait(), timeout=10)
    await host.tick()  # An overlapping timer must not queue another request.
    assert feed.calls.count('prices') == 2
    progress = host.consumer_states()['NT']['nt_batch_progress']
    assert (progress['state'], progress['received_price_batches'], progress['expected_price_batches']) == ('downloading', 1, 2)
    host.stop_owner(host.owner)
    if cancel:
        operation.cancel()
        with pytest.raises(asyncio.CancelledError):
            await operation
    else:
        feed.block.set()
        await operation
    state = await host.io(host.stores['NT'].state)
    assert len(state['responses']) == len(feed.calls) == 4
    assert bool(state['pending']) is cancel
    assert 'NT' not in host.snapshots
    await host.io(host.close)
    restarted = await factory()
    assert 'NT' not in restarted.snapshots and len(restarted.nt_cache.pending) == 2
    progress = restarted.consumer_states()['NT']['nt_batch_progress']
    assert (progress['state'], progress['received_price_batches'], progress['expected_price_batches']) == ('recovery_pending', 1, 2)
    if cancel:
        await step(feed, restarted)
        assert len(feed.calls) == 4
    await restarted.io(restarted.close)


async def test_disabled_and_budget_exhausted_never_dispatch(app):
    feed, entry, _, _, factory = app
    host = await factory(first=True)
    entry.options[routine_policy.OPTION]['enabled'] = False
    await step(feed, host)
    assert not feed.calls and not host.cached_states['NT']['events']
    entry.options[routine_policy.OPTION]['enabled'] = True
    entry.options['request_safety'] = {'version': 1, 'limit': 1, 'warning_percent': 80, 'critical_percent': 95}
    await step(feed, host, 3)
    assert feed.calls == ['token']
    assert host.recovery_status('NT')['state'] == 'budget_constrained'
    await host.io(host.close)


async def test_unavailability_zero_missing_favourite_and_stats(app):
    feed, _, legacy, _, factory = app
    host = await factory(first=True)
    await step(feed, host, 2)
    rows = price_rows([f'{i:05d}' for i in range(10)])
    rows[0]['AvailableFuel'][0].update(Price='N/A', IsAvailable=False, UnavailableCode='OutOfFuel')
    rows[1]['AvailableFuel'][0]['Price'] = '0.00'
    rows[2]['AvailableFuel'] = []
    feed.override['prices'] = (200, {}, wire(rows))
    await step(feed, host)
    feed.override.clear()
    await step(feed, host)
    view = multi_consumer.Cache(fuelcheck_consumer.Cache((), enabled=True), host.view(legacy))
    identity = lambda sid: ['NT', nt.NAMESPACE, sid, 'U91', 'u91']
    assert view.favourite_unavailable(identity('00000'), now=feed.now, viewer_id=OWNER)
    assert not view.favourite_unavailable(identity('00000'), now=feed.now, viewer_id='2' * 32)
    for sid in ('00001', '00002'):
        assert not view.favourite_unavailable(identity(sid), now=feed.now, viewer_id=OWNER)
    available = view.eligible_projected_rows(now=feed.now, viewer_id=OWNER)
    assert len(available) == 8 and all(row['station_code'] not in ('00000', '00001', '00002') for row in available)
    assert not view.favourite_unavailable(identity('00000'), now=feed.now + timedelta(hours=31), viewer_id=OWNER)
    await host.io(host.close)


async def test_one_token_renewal_then_authentication_hold(app):
    feed, _, _, _, factory = app
    host = await factory(first=True)
    await step(feed, host, 2)
    feed.override['prices'] = (401, {}, b'')
    await step(feed, host, 4)
    assert feed.calls == ['token', 'reference', 'prices', 'token', 'prices']
    assert host.cached_states['NT']['hold'] == 'invalid_auth'
    assert 'NT' not in host.validated and host.nt_engine.token is None
    await host.io(host.close)


async def test_option_save_retires_in_flight_generation_before_replacing_store(app):
    feed, entry, _, _, factory = app
    host = await factory(first=True)
    await step(feed, host, 3)
    prior_store = host.stores['NT']
    feed.entered.clear()
    feed.block = asyncio.Event()
    operation = asyncio.create_task(host.tick())
    await asyncio.wait_for(feed.entered.wait(), timeout=10)
    options = {**host.options('NT'), 'enabled': False}
    update = asyncio.create_task(host.apply_provider_options('NT', options, await_update=True))
    await asyncio.sleep(0)
    assert 'NT' in host.paused and host.stores['NT'] is prior_store
    feed.block.set()
    await asyncio.gather(operation, update)
    entry.options[routine_policy.OPTION] = options
    await host.updated(entry)
    assert host.stores['NT'] is not prior_store and 'NT' not in host.snapshots
    assert not host.cached_states['NT']['pending'] and len(host.nt_cache.pending) == 2
    await step(feed, host, 2)
    assert len(feed.calls) == 4
    await host.io(host.close)


async def test_interrupted_cache_commit_retains_last_accepted_and_holds_charged_request(app, monkeypatch):
    feed, _, _, _, factory = app
    host = await factory(first=True)
    await step(feed, host, 4)
    previous = host.snapshots['NT']
    feed.advance(minutes=720)
    await step(feed, host, 2)
    store = host.stores['NT']
    original = store._append

    def fail_finish(kind, at, **fields):
        if kind == 'finish':
            raise OSError('injected terminal journal failure after immutable body writes')
        return original(kind, at, **fields)

    monkeypatch.setattr(store, '_append', fail_finish)
    await step(feed, host)
    assert host.snapshots['NT'] is previous and host.cached_states['NT']['pending']
    await host.io(host.close)
    restarted = await factory()
    assert len(restarted.snapshots['NT'].rows) == 11 and restarted.cached_states['NT']['pending']
    await step(feed, restarted)
    assert len(feed.calls) == 7
    await restarted.io(restarted.close)

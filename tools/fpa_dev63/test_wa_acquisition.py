from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from runpy import run_path
from types import SimpleNamespace
import asyncio

import pytest
from yarl import URL

from custom_components.fuel_prices_atlas import (
    api_usage, consumer_presentation, monitoring, provider_snapshots, routine_storage, wa_support,
)
from custom_components.fuel_prices_atlas.provider_transport import Client, AcquisitionError
from custom_components.fuel_prices_atlas.routine_policy import POLICIES
from custom_components.fuel_prices_atlas.wa_acquisition import Engine, pending_operation
from test_fuelwatch_rss import AFTER_PUBLICATION, document, item, rss
from tools.housekeeping.synthetic_ha import synthetic_ha_config


OPERATIONS = ('11-today', '11-tomorrow')


@pytest.fixture
def journal(monkeypatch, tmp_path):
    fixture = Path(__file__).resolve().parents[1] / 'fpa_vic_station_drift' / 'disk_fixture.py'
    monkeypatch.setattr(routine_storage, 'PrivateDirectory', run_path(str(fixture))['DiskDirectory'])
    store = routine_storage.Store(tmp_path / 'wa', 'WA', 'account', 'connection', 10, create=True)
    yield store
    store.close()


class Feed:
    def __init__(self):
        self.now = AFTER_PUBLICATION
        self.authorization = 'enabled'
        self.requests = []
        self.selections = {}
        self.block = None

    async def io(self, function, *args, **kwargs):
        return function(*args, **kwargs)

    def engine(self, store, operations=('11-tomorrow',)):
        return Engine(store, lambda: Client('WA', self, store, {}, self.io, clock=lambda: self.now,
                                            enabled=True,legacy_compliance_guard=lambda:self.authorization=='enabled'),
                      self.io, lambda: self.now, lambda: self.authorization, operations)

    def get(self, url, *, params, middlewares, allow_redirects, **kwargs):
        assert not allow_redirects
        middleware, = middlewares

        async def send(_):
            self.requests.append(params.copy())
            status, headers, body = self.selections.get(params['Day'], (200, {}, rss(item())))

            async def iter_chunked(_size):
                if self.block is not None:
                    await self.block.wait()
                yield body

            return SimpleNamespace(status=status, headers={'Content-Type': 'application/rss+xml', **headers},
                                   content=SimpleNamespace(iter_chunked=iter_chunked))

        @asynccontextmanager
        async def response():
            yield await middleware(SimpleNamespace(url=URL(url)), send)

        return response()


async def test_shared_transport_rejects_missing_wa_review_before_dispatch(journal):
    feed=Feed()
    client=Client('WA',feed,journal,{},feed.io,clock=lambda:feed.now,enabled=True)
    with pytest.raises(AcquisitionError):await client.acquire('11-tomorrow')
    assert feed.requests==[] and journal.charges()==[]


async def test_shared_transport_retains_charge_when_wa_review_changes_before_handoff(journal):
    feed=Feed();checks=[]
    def guard():
        checks.append(True)
        return len(checks)<3
    client=Client('WA',feed,journal,{},feed.io,clock=lambda:feed.now,enabled=True,
                  legacy_compliance_guard=guard)
    with pytest.raises(AcquisitionError):await client.acquire('11-tomorrow')
    assert len(checks)==3 and feed.requests==[]
    assert len(journal.charges())==1 and journal.state()['pending']


async def test_missing_shared_wa_guard_holds_deterministic_preflight_until_recreated(journal):
    feed=Feed();engine=feed.engine(journal);created=[]
    def missing_guard_client():
        created.append(True)
        return Client('WA',feed,journal,{},feed.io,clock=lambda:feed.now,enabled=True)
    engine.create_client=missing_guard_client
    await engine.tick()
    assert engine.status=='admission_or_transport_review' and engine.preflight_review_required
    await engine.tick()
    assert len(created)==1 and feed.requests==[] and journal.charges()==[]
    engine.stop()
    restored=feed.engine(journal)
    await restored.tick()
    assert restored.status=='success' and len(feed.requests)==1


async def test_restored_wa_review_resumes_without_recreating_engine(journal):
    feed=Feed();engine=feed.engine(journal);review={'valid':False};created=[]
    def guarded_client():
        created.append(True)
        return Client('WA',feed,journal,{},feed.io,clock=lambda:feed.now,enabled=True,
                      legacy_compliance_guard=lambda:review['valid'])
    engine.create_client=guarded_client
    await engine.tick()
    assert engine.preflight_review_required and not feed.requests and not journal.charges()
    await engine.tick()
    assert len(created)==1 and not feed.requests and not journal.charges()
    review['valid']=True
    await engine.tick()
    assert not engine.preflight_review_required and engine.status=='success'
    assert len(feed.requests)==1 and len(journal.charges())==1


def test_planner_selects_missing_days_and_promotes_without_another_get(journal):
    state, charges = journal.read_accounting()
    snapshot = provider_snapshots.build('WA', (document(rss(item())),))
    assert pending_operation(AFTER_PUBLICATION - timedelta(seconds=1),
                             ('11-tomorrow',), None, state, charges, 10)[0] is None
    assert pending_operation(AFTER_PUBLICATION, ('11-tomorrow',), None, state, charges, 10)[0] == '11-tomorrow'
    assert pending_operation(AFTER_PUBLICATION + timedelta(minutes=1), OPERATIONS, snapshot, state, charges, 10)[0] == '11-today'
    midnight = datetime(2028, 2, 28, 16, tzinfo=UTC)
    morning = datetime(2028, 2, 28, 22, tzinfo=UTC)
    for now in (midnight, morning - timedelta(seconds=1), morning):
        assert pending_operation(now, OPERATIONS, snapshot, state, charges, 10)[0] is None
    assert provider_snapshots.eligibility(snapshot.rows[0], 'current', morning) is None
    assert provider_snapshots.eligibility(snapshot.rows[0], 'tomorrow', morning) is not None


@pytest.mark.parametrize('gate', ['off', 'confirmation_required', 'activation_required'])
async def test_permission_gate_creates_no_request_or_charge(journal, gate):
    feed = Feed()
    feed.authorization = gate
    engine = feed.engine(journal)
    await engine.tick()
    assert engine.report()['acquisition_status'] == gate
    assert not feed.requests and not journal.charges()


@pytest.mark.parametrize('day', ['today', 'tomorrow'])
async def test_each_configured_fuel_has_independent_request_accounting(journal, day):
    operations = tuple(op for op in POLICIES['WA']['operations'] if op.endswith('-' + day))
    assert {op.split('-')[0] for op in operations} == {'1', '2', '4', '5', '6', '10', '11'}
    feed = Feed()
    if day == 'today':
        feed.selections[day] = 200, {}, rss(item(day='2028-02-28'))
    engine = feed.engine(journal, operations)
    for _ in operations:
        await engine.tick()
        feed.now += timedelta(minutes=1)
    await engine.tick()
    assert feed.requests == [{'Product': op.split('-')[0], 'Day': day} for op in operations]
    state, charges = journal.read_accounting()
    restarted = feed.engine(journal, operations)
    await restarted.tick()
    assert len(feed.requests) == len(charges) == len(operations)
    projection = api_usage.routine_projection(state, charges, now=feed.now,
        zone='Australia/Perth', operations=POLICIES['WA']['operations'])
    for op in operations:
        assert projection['per_operation'][op]['charged'] == 1
        assert projection['per_operation'][op]['price_publications'] == 1


async def test_retry_and_server_hold_survive_restart(journal):
    feed = Feed()
    feed.selections['tomorrow'] = 503, {'Retry-After': '23000'}, b''
    await feed.engine(journal).tick()
    state, charges = journal.read_accounting()
    assert state['responses'] == {1: 503} and len(charges) == 1
    assert state['cycles'][0]['outcome'] == 'retryable_http'
    failure=state['cycles'][0]['processing_diagnostic']
    assert failure['request_id']==1 and failure['reason_code']=='http_status_rejected'
    assert failure['http_status']==503 and failure['last_verified_stage']=='headers_received'
    feed.now += timedelta(hours=6)
    restarted = feed.engine(journal)
    await restarted.tick()
    assert restarted.status == 'server_cooldown'
    assert len(feed.requests) == 1
    feed.now = AFTER_PUBLICATION + timedelta(seconds=23000)
    feed.selections.clear()
    await restarted.tick()
    assert restarted.status == 'success'
    assert restarted.snapshot.rows[0].raw_amount == '179.9'
    assert len(journal.charges()) == 2
    state = journal.state()
    assert api_usage.price_publication(state['cycles'][-1])
    assert len(journal.load_cache()) == 1
    await feed.engine(journal).tick()
    assert len(feed.requests) == 2


@pytest.mark.parametrize('error', [TimeoutError(), OSError('synthetic connection failure')])
async def test_terminal_network_failure_keeps_charge_and_retries_after_restart(journal, error):
    feed = Feed()
    await feed.engine(journal).tick()
    previous=journal.state()['cache']
    assert previous is not None and len(journal.charges()) == 1
    feed.now += timedelta(days=1)
    feed.selections['tomorrow'] = 200, {}, rss(item(day='2028-03-01'))
    original_get = feed.get
    def fail_once(url, *, params, middlewares, allow_redirects, **kwargs):
        middleware, = middlewares
        async def send(_):
            feed.requests.append(params.copy())
            raise error
        @asynccontextmanager
        async def response():
            yield await middleware(SimpleNamespace(url=URL(url)), send)
        return response()
    feed.get = fail_once
    engine = feed.engine(journal)
    await engine.tick()
    state, charges = journal.read_accounting()
    assert len(charges) == 2 and not state['pending'] and state['hold'] is None
    assert state['cache'] == previous
    assert state['cycles'][-1]['outcome'] == 'retryable_transport'
    assert state['cycles'][-1]['processing_diagnostic']['lifecycle_outcome'] == 'transport_failure'
    feed.get = original_get
    feed.now += timedelta(hours=5)
    await feed.engine(journal).tick()
    assert len(feed.requests) == 2
    feed.now += timedelta(hours=2)
    await feed.engine(journal).tick()
    assert len(feed.requests) == 3 and len(journal.charges()) == 3
    assert journal.state()['cycles'][-1]['outcome'] == 'success'


async def test_wa_slow_local_accounting_does_not_consume_network_budget(journal,monkeypatch):
    from custom_components.fuel_prices_atlas.core_bridge import core_module
    budget=core_module('network_budget');original=budget.operation
    @asynccontextmanager
    async def scaled(seconds):
        assert seconds==30
        async with original(0.10):yield
    monkeypatch.setattr(budget,'operation',scaled)
    feed=Feed()
    async def slow_io(function,*args,**kwargs):
        await asyncio.sleep(0.15)
        return function(*args,**kwargs)
    engine=Engine(journal,lambda:Client('WA',budget.Session(feed),journal,{},slow_io,
        clock=lambda:feed.now,enabled=True,legacy_compliance_guard=lambda:feed.authorization=='enabled'),slow_io,lambda:feed.now,
        lambda:feed.authorization,('11-tomorrow',))
    await engine.tick()
    assert engine.status=='success' and len(feed.requests)==1
    state,charges=journal.read_accounting()
    assert len(charges)==1 and len(state['responses'])==1 and not state['pending']


async def test_deterministic_failure_is_held_without_replacing_previous_cache(journal):
    feed = Feed()
    await feed.engine(journal).tick()
    feed.now += timedelta(days=1)
    feed.selections['tomorrow'] = 200, {}, rss(item(day='2028-02-29'))
    engine = feed.engine(journal)
    await engine.tick()
    state=journal.state()
    assert state['hold'] == 'wa_acquisition_review'
    failure=state['cycles'][-1]['processing_diagnostic']
    assert failure['reason_code']=='wa_response_period_conflict'
    assert failure['lifecycle_outcome']=='validation_rejected'
    assert engine.snapshot.rows[0].raw_source_time == '2028-02-29'
    feed.now += timedelta(hours=7)
    await feed.engine(journal).tick()
    assert len(feed.requests) == len(journal.charges()) == 2


async def test_interrupted_commit_retains_last_good_and_request_evidence(journal, monkeypatch):
    feed = Feed()
    await feed.engine(journal).tick()
    feed.now += timedelta(days=1)
    feed.selections['tomorrow'] = 200, {}, rss(item(day='2028-03-01'))
    append = journal._append

    def interrupted(kind, *args, **kwargs):
        if kind == 'finish':
            raise OSError('synthetic write interruption')
        return append(kind, *args, **kwargs)

    monkeypatch.setattr(journal, '_append', interrupted)
    engine = feed.engine(journal)
    await engine.tick()
    assert engine.status == 'storage_review'
    assert engine.snapshot.rows[0].raw_source_time == '2028-02-29'
    assert len(journal.charges()) == 2 and len(journal.state()['pending']) == 1
    await feed.engine(journal).tick()
    assert len(feed.requests) == 2


@pytest.mark.parametrize('interrupt', ['cancel', 'unload', 'permission_withdrawn'])
async def test_inflight_owner_loss_leaves_an_uncertain_charge_and_no_publication(journal, interrupt):
    feed = Feed()
    feed.block = asyncio.Event()
    engine = feed.engine(journal)
    active = asyncio.create_task(engine.tick())
    for _ in range(20):
        if feed.requests:
            break
        await asyncio.sleep(0)
    assert len(feed.requests) == 1
    await engine.tick()
    assert len(feed.requests) == 1
    if interrupt == 'cancel':
        active.cancel()
        with pytest.raises(asyncio.CancelledError):
            await active
    else:
        if interrupt == 'unload':
            engine.stop()
        else:
            feed.authorization = 'off'
        feed.block.set()
        await active
    assert journal.state()['cache'] is None
    assert len(journal.charges()) == len(journal.state()['pending']) == 1
    feed.authorization = 'enabled'
    restarted = feed.engine(journal)
    await restarted.tick()
    assert restarted.status == 'uncertain_dispatch'
    assert len(feed.requests) == 1


def test_partial_coverage_and_private_statistics_do_not_claim_statewide_or_write_history():
    domains = {'WA': {'coverage_status': 'metropolitan_only', 'cache_state': 'acquired_cache'}}
    assert consumer_presentation.search_state(domains, 0) == 'partial_coverage'
    assert consumer_presentation.search_state(domains, 1) == 'prices_available'
    row = {'provider': 'WA', 'source_domain': 'fuelwatch-metro', 'canonical_fuel': 'premium_diesel',
           'price_basis': 'AUD/L', 'price_exact': '1.799', 'effective_from': '2028-02-29T06:00:00+08:00'}
    cache = SimpleNamespace(eligible_projected_rows=lambda **kwargs: [row])
    monitor = SimpleNamespace(_closed=False, owner_id='owner')
    monitor.hass = SimpleNamespace(data={monitoring.DATA: cache, wa_support.REVIEW_KEY: {
        'entry': {'status': 'personal_use_confirmed'},
    }})
    monitor.permitted = lambda *args, **kwargs: monitoring.PriceMonitors.permitted(monitor, *args, **kwargs)
    selection = {'fuel': 'premium_diesel', 'jurisdiction': 'WA'}
    result = monitoring.PriceMonitors.preview_statistics(monitor, selection, 'owner')
    assert not result['coverage_complete'] and 'unverified' in result['scope']
    assert result['temporal_groups']['daily_locked']['lowest']['price_exact'] == '1.799'
    assert monitoring.PriceMonitors.preview_statistics(monitor, selection, 'guest')['temporal_groups'] == {}
    assert not monitor.permitted('WA', 'owner')


def test_held_wa_history_does_not_prune_existing_points():
    old = [{'at': '2020-01-01T00:00:00+00:00', 'price': '1.799'}]
    config = {'monitors': [], 'statistics': None, 'history': {'f': old.copy()},
              'favourites': [{'id': 'f', 'identity': ('WA', 'fuelwatch-metro', 's', '11', 'premium_diesel')}]}
    monitor = SimpleNamespace(hass=SimpleNamespace(data={monitoring.DATA: object()}), permitted=lambda _: False)
    values = monitoring.PriceMonitors.evaluate(monitor, config, AFTER_PUBLICATION)
    assert values['favourites']['f']['status'] == 'source_use_not_cleared'
    assert config['history']['f'] == old


def test_area_monitor_previews_current_price_only_for_owner_without_sensor_publication():
    now = datetime.now(UTC)
    row = {'provider':'WA', 'source_domain':'fuelwatch-metro', 'price_basis':'AUD/L','price_exact':'1.799',
           'effective_from':(now-timedelta(hours=1)).isoformat(),
           'effective_until':(now+timedelta(hours=23)).isoformat(), 'acquired_utc':now.isoformat()}
    cache = SimpleNamespace(host=SimpleNamespace(snapshots={'WA':object()}),
                            query=lambda *_args,**_kw: {'cheapest':[row],'nearest':[row],'eligible':1,
                                                       'search_state':'prices_available'})
    config = {'revision':0,'monitors':[{'id':'home','origin':'home','fuel':'premium_diesel','radius':10}],
              'favourites':[],'history':{},'statistics':None}
    hass = SimpleNamespace(data={monitoring.DATA:cache,wa_support.REVIEW_KEY:{
        'connection':{'status':'personal_use_confirmed'},
    }})
    monitor = SimpleNamespace(hass=hass,owner_id='owner',config=config,storage_state='available',
                              alias_storage_state='available',favourite_aliases={},last_update_success=True)
    monitor.permitted = lambda *args, **kwargs: monitoring.PriceMonitors.permitted(monitor, *args, **kwargs)
    monitor.data = monitoring.PriceMonitors.evaluate(monitor, config, now)
    assert monitor.data['monitors']['home']['cheapest'] is None
    owner = monitoring.PriceMonitors.public(monitor, 'owner')
    assert owner['values']['monitors']['home']['cheapest'] == row
    guest = monitoring.PriceMonitors.public(monitor, 'guest')
    assert guest['values']['monitors']['home']['cheapest'] is None
    assert 'wa_monitor_preview' not in owner['values'] and 'wa_monitor_preview' not in guest['values']
    assert not monitoring.wa_preview_current(row,now+timedelta(hours=23))


async def test_operational_host_uses_fixed_rss_selector_and_restores_bounded_cache(monkeypatch, request, synthetic_ha_config):
    from homeassistant.config_entries import ConfigEntryState
    from homeassistant.helpers import dispatcher
    from custom_components.fuel_prices_atlas import fuelcheck_storage, routine_runtime, wa_cache
    from custom_components.fuel_prices_atlas.routine_policy import OPTION, defaults

    fixture=Path(__file__).resolve().parents[1]/'fpa_vic_station_drift'/'disk_fixture.py'
    directory=run_path(str(fixture))['DiskDirectory']
    monkeypatch.setattr(routine_storage,'PrivateDirectory',directory)
    monkeypatch.setattr(fuelcheck_storage,'PrivateDirectory',directory)
    from custom_components.fuel_prices_atlas import routine_journal
    monkeypatch.setattr(routine_journal,'Directory',directory)
    monkeypatch.setattr(dispatcher,'async_dispatcher_send',lambda *_:None)
    slots={}

    class AtomicFixture:
        def __init__(self,_hass,_version,key,**options):
            assert options=={'private':True,'atomic_writes':True}
            self.key=key

        async def async_save(self,value):slots[self.key]=value
        async def async_load(self):return slots.get(self.key)

    monkeypatch.setattr(wa_cache,'Store',AtomicFixture)
    entry=SimpleNamespace(data={'kind':'provider','service':'wa_fuelwatch','account_id':'a','connection_id':'b'},
        options={OPTION:{**defaults('WA'),'enabled':True}}, disabled_by=None,state=ConfigEntryState.LOADED)
    installation=SimpleNamespace(options={'WA':{'enabled':False}})
    legacy=SimpleNamespace(stores={},snapshots={})
    data={routine_runtime.INSTALLATION:installation,routine_runtime.INDEPENDENT:legacy}
    hass=SimpleNamespace(data=data,config=SimpleNamespace(path=lambda *parts:str(synthetic_ha_config.joinpath(*parts))),
                         config_entries=SimpleNamespace(async_entries=lambda _:[entry]))
    feed=Feed()
    hass.async_add_executor_job=feed.io
    regional=item(day='2028-02-28',station='Example regional fuel').replace('-31.95','-17.96').replace('115.86','122.24')
    feed.selections['today']=200,{},rss(regional,title='Prices supplied for this selection')
    host=routine_runtime.Host(hass,clock=lambda:feed.now,session_factory=lambda _:feed)
    request.addfinalizer(host.close)
    host.running=True
    host.prepare('WA',entry.options[OPTION],first=True)
    await host.tick_wa()
    assert not feed.requests
    entry.options[wa_support.WA_ENABLE_OPTION]=True
    await host.tick_wa()
    assert not feed.requests
    data[wa_support.REVIEW_KEY]={'e':{'status':'personal_use_confirmed'}}
    await host.tick_wa()
    assert feed.requests==[{'Product':'4','Day':'today'}]
    assert len(slots)==1
    snapshot=host.snapshots['WA']
    assert snapshot.source_selections==('Prices supplied for this selection',)
    assert snapshot.rows[0].location.latitude==-17.96
    from custom_components.fuel_prices_atlas import support
    status=host.consumer_states()['WA']
    assert status['status']=='acquired' and not status['requires_review']
    activity,recovery=support.routine_facts(host,())
    public=support.project({'WA':{'cache_state':'acquired_cache','fetch_status':status['status'],
        'automatic_updates_configured':True}},versions={'fpa':'v0.2.0b5'},activity=activity,recovery=recovery)
    assert public['cache_data_quality']['WA']['fetch_status']=='acquired'
    assert not public['background_updates_recovery']['WA']['active_hold']
    assert public['background_updates_recovery']['WA']['next_due'] is None
    assert host.stores['WA'].state()['cache']['type']==wa_cache.TYPE
    assert not any(name.startswith('body-') for name in host.stores['WA'].io.names())
    host.invalidate_provider('WA')
    host.close()
    entry.options[wa_support.WA_ENABLE_OPTION]=False
    restored=routine_runtime.Host(hass,clock=lambda:feed.now,session_factory=lambda _:feed)
    request.addfinalizer(restored.close)
    restored.restore()
    await restored.tick_wa()
    assert restored.snapshots['WA'].rows==snapshot.rows
    assert restored.consumer_states()['WA']['status']=='acquisition_disabled'
    assert len(feed.requests)==1 and len(restored.stores['WA'].charges())==1
    restored.close()


async def test_two_providers_acquire_with_independent_journals_and_restore(monkeypatch, synthetic_ha_config):
    """Real routine scheduler, transport, validation and cache for two providers."""
    from homeassistant.config_entries import ConfigEntryState
    from homeassistant.helpers import dispatcher
    from custom_components.fuel_prices_atlas import fuelcheck_storage, provider_compliance, routine_runtime, wa_cache
    from custom_components.fuel_prices_atlas.routine_policy import OPTION, defaults
    from tools.visual_review.synthetic_qld import SyntheticQLDSession

    directory = run_path(str(Path(__file__).resolve().parents[1] / 'fpa_vic_station_drift' / 'disk_fixture.py'))['DiskDirectory']
    monkeypatch.setattr(routine_storage, 'PrivateDirectory', directory)
    monkeypatch.setattr(fuelcheck_storage, 'PrivateDirectory', directory)
    from custom_components.fuel_prices_atlas import routine_journal
    monkeypatch.setattr(routine_journal, 'Directory', directory)
    monkeypatch.setattr(dispatcher, 'async_dispatcher_send', lambda *_: None)
    slots = {}
    class AtomicFixture:
        def __init__(self, _hass, _version, key, **options):
            assert options == {'private': True, 'atomic_writes': True}
            self.key = key
        async def async_save(self, value): slots[self.key] = value
        async def async_load(self): return slots.get(self.key)
    monkeypatch.setattr(wa_cache, 'Store', AtomicFixture)
    feed = Feed()
    class FixedDatetime(datetime):
        @classmethod
        def now(cls, tz=None): return feed.now.astimezone(tz) if tz else feed.now.replace(tzinfo=None)
    monkeypatch.setattr(provider_compliance, 'datetime', FixedDatetime)
    qld = SimpleNamespace(data={'kind': 'provider', 'service': 'qld_direct',
        'account_id': 'qld-account', 'connection_id': 'qld-connection',
        'credentials': {'subscriber_token': 'SYNTHETIC-VALID'}},
        options={OPTION: {**defaults('QLD'), 'enabled': True}},
        disabled_by=None, state=ConfigEntryState.LOADED)
    review = provider_compliance.acknowledged_review(provider_compliance.binding('QLD'), qld, 'a' * 32, now=feed.now)
    qld.options[provider_compliance.REVIEW_OPTION] = review
    wa = SimpleNamespace(data={'kind': 'provider', 'service': 'wa_fuelwatch',
        'account_id': 'wa-account', 'connection_id': 'wa-connection', 'credentials': {}},
        options={OPTION: {**defaults('WA'), 'enabled': True}, wa_support.WA_ENABLE_OPTION: True},
        disabled_by=None, state=ConfigEntryState.LOADED)
    installation = SimpleNamespace(options={p: {'enabled': False} for p in ('QLD', 'WA')})
    data = {routine_runtime.INSTALLATION: installation,
        routine_runtime.INDEPENDENT: SimpleNamespace(stores={}, snapshots={}),
        wa_support.REVIEW_KEY: {'e': {'status': 'personal_use_confirmed'}}}
    hass = SimpleNamespace(data=data, config=SimpleNamespace(path=lambda *parts: str(synthetic_ha_config.joinpath(*parts))),
        config_entries=SimpleNamespace(async_entries=lambda _: [qld, wa]))
    hass.async_add_executor_job = feed.io
    qld_feed = SyntheticQLDSession(clock=lambda: feed.now)
    feed.selections['today'] = (200, {}, rss(item(day='2028-02-28')))
    host = routine_runtime.Host(hass, clock=lambda: feed.now,
        session_factory=lambda provider: qld_feed if provider == 'QLD' else feed)
    host.running = True
    try:
        host.prepare('QLD', qld.options[OPTION], first=True)
        host.prepare('WA', wa.options[OPTION], first=True)
        for _ in range(8):
            await host.tick()
            if 'QLD' in host.snapshots and 'WA' in host.snapshots:
                break
            feed.now += timedelta(minutes=1)
        assert 'QLD' in host.snapshots, (qld_feed.operations, host.errors, host.next_check)
        assert host.snapshots['QLD'].rows[0].station_name == 'Synthetic station'
        assert host.snapshots['WA'].rows[0].station_name == 'Example Fuel'
        assert host.snapshots['QLD'].rows[0].price == Decimal('1.599')
        assert host.snapshots['WA'].rows[0].price == Decimal('1.799')
        assert set(qld_feed.operations) == {'brands', 'types', 'stations', 'prices'}
        assert feed.requests
        qld_state, qld_charges = host.stores['QLD'].read_accounting()
        wa_state, wa_charges = host.stores['WA'].read_accounting()
        assert not qld_state['pending'] and not wa_state['pending']
        assert len(qld_charges) == len(qld_feed.operations)
        assert len(wa_charges) == len(feed.requests)
        assert host.stores['QLD'].origin['account'] != host.stores['WA'].origin['account']
        qld_rows, wa_rows = host.snapshots['QLD'].rows, host.snapshots['WA'].rows
        # A populated installation receives headers, then the body stream fails.
        # Verify the real host records this attempt's cause and keeps old data.
        original_request=qld_feed.request
        @asynccontextmanager
        async def interrupted_request(*args,**kwargs):
            async with original_request(*args,**kwargs) as response:
                async def chunks(_size):
                    raise TimeoutError('synthetic private detail must not be recorded')
                    yield b''
                response.content=SimpleNamespace(iter_chunked=chunks)
                yield response
        qld_feed.request=interrupted_request
        feed.now+=timedelta(minutes=qld.options[OPTION]['price_minutes']+1)
        await host.tick()
        qld_state,qld_charges=host.stores['QLD'].read_accounting()
        wa_state,wa_charges=host.stores['WA'].read_accounting()
        failure=qld_state['cycles'][-1]['processing_diagnostic']
        assert failure['reason_code']=='timeout' and failure['http_status']==200
        assert failure['last_verified_stage']=='headers_received'
        assert failure['request_id'] in qld_state['cycles'][-1]['requests']
        assert 'synthetic private detail' not in repr(qld_state)
        from custom_components.fuel_prices_atlas import support
        activity,recovery=support.routine_facts(host,[])
        report=support.project({},versions={},activity=activity,recovery=recovery)
        reported=report['background_updates_recovery']['QLD']['last_processing_failure']
        assert reported['reason_code']=='timeout' and reported['http_status']==200
        assert 'synthetic private detail' not in repr(report)
        assert host.snapshots['QLD'].rows==qld_rows
        assert all(row in host.snapshots['WA'].rows for row in wa_rows)
        wa_rows=host.snapshots['WA'].rows
    finally:
        host.close()
    qld.options[OPTION] = {**qld.options[OPTION], 'enabled': False}
    wa.options[OPTION] = {**wa.options[OPTION], 'enabled': False}
    wa.options[wa_support.WA_ENABLE_OPTION] = False
    restored = routine_runtime.Host(hass, clock=lambda: feed.now,
        session_factory=lambda provider: qld_feed if provider == 'QLD' else feed)
    try:
        restored.restore()
        restored.running = True
        await restored.tick_wa()
        assert restored.snapshots['QLD'].rows == qld_rows
        assert restored.snapshots['WA'].rows == wa_rows
        assert restored.stores['QLD'].read_accounting()[1] == qld_charges
        assert restored.stores['WA'].read_accounting()[1] == wa_charges
        assert len(qld_feed.operations) == len(qld_charges)
        assert len(feed.requests) == len(wa_charges)
    finally:
        restored.close()


async def test_operational_cache_torn_stage_leaves_committed_pointer(monkeypatch):
    from custom_components.fuel_prices_atlas.wa_cache import Cache

    data={}
    cache=Cache(SimpleNamespace(async_add_executor_job=Feed().io),'fixture')

    def slot(number):
        async def save(value):data[number]=value
        async def load():return data.get(number)
        return SimpleNamespace(async_save=save,async_load=load)

    monkeypatch.setattr(cache,'store',slot)
    old=document(rss(item()))
    pointer=await cache.stage(None,(old,),guard=lambda:True)
    candidate=document(rss(item(day='2028-03-01')),started=AFTER_PUBLICATION+timedelta(days=1))
    other=await cache.stage(pointer,(candidate,),guard=lambda:True)
    assert other['slot']!=pointer['slot']
    assert await cache.restore(pointer)==(old,)
    assert await cache.restore(other)==(candidate,)
    data[other['slot']]['bodies'][0]='AAA='
    with pytest.raises(ValueError):
        await cache.restore(other)


async def test_operational_cache_rechecks_authority_around_staging(monkeypatch):
    from custom_components.fuel_prices_atlas.wa_cache import Cache
    state={'allowed':True,'revoke_during_encode':False,'revoke_during_save':False};data={};writes=[]
    async def io(function,*args):
        value=function(*args)
        if state['revoke_during_encode']:state['allowed']=False
        return value
    cache=Cache(SimpleNamespace(async_add_executor_job=io),'fixture')
    def slot(number):
        async def save(value):
            writes.append(number);data[number]=value
            if state['revoke_during_save']:state['allowed']=False
        async def load():return data.get(number)
        return SimpleNamespace(async_save=save,async_load=load)
    monkeypatch.setattr(cache,'store',slot)
    old=document(rss(item()))
    with pytest.raises(ValueError,match='wa_cache_authority_changed'):
        await cache.stage(None,(old,),guard=None)
    assert writes==[]
    pointer=await cache.stage(None,(old,),guard=lambda:state['allowed'])
    candidate=document(rss(item(day='2028-03-01')),started=AFTER_PUBLICATION+timedelta(days=1))
    state['revoke_during_encode']=True;writes.clear()
    with pytest.raises(ValueError,match='wa_cache_authority_changed'):
        await cache.stage(pointer,(candidate,),guard=lambda:state['allowed'])
    assert writes==[] and await cache.restore(pointer)==(old,)
    state.update(allowed=True,revoke_during_encode=False,revoke_during_save=True)
    with pytest.raises(ValueError,match='wa_cache_authority_changed'):
        await cache.stage(pointer,(candidate,),guard=lambda:state['allowed'])
    assert writes==[1-pointer['slot']] and await cache.restore(pointer)==(old,)


async def test_wa_review_withdrawal_during_stage_keeps_charge_without_publication(journal,monkeypatch):
    from custom_components.fuel_prices_atlas.wa_cache import Cache
    feed=Feed();writes=[]
    async def encode_then_withdraw(function,*args):
        value=function(*args);feed.authorization='off';return value
    cache=Cache(SimpleNamespace(async_add_executor_job=encode_then_withdraw),'fixture')
    async def save(value):writes.append(value)
    async def load():return None
    monkeypatch.setattr(cache,'store',lambda slot:SimpleNamespace(async_save=save,async_load=load))
    engine=feed.engine(journal);engine.cache=cache
    await engine.tick()
    assert len(feed.requests)==1 and writes==[]
    assert journal.state()['cache'] is None
    assert len(journal.charges())==len(journal.state()['pending'])==1
    feed.authorization='enabled'
    restarted=feed.engine(journal);await restarted.tick()
    assert restarted.status=='uncertain_dispatch' and len(feed.requests)==1

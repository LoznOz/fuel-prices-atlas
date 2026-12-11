"""Source-bound native flow continuation never grants or dispatches acquisition."""
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock

import pytest
from homeassistant.config_entries import FlowType

from custom_components.fuel_prices_atlas.config_flow import FPAConfigFlow
from custom_components.fuel_prices_atlas import consumer_flow
from custom_components.fuel_prices_atlas.data import runtime
from custom_components.fuel_prices_atlas.fuelcheck_connection import DEFINITION as FAMILY
from custom_components.fuel_prices_atlas.provider_runtime import DEFINITIONS
from custom_components.fuel_prices_atlas.nt_runtime import DEFINITION as NT


@pytest.mark.asyncio
@pytest.mark.parametrize('definition', (FAMILY, *DEFINITIONS, NT), ids=lambda d: d.service)
async def test_provider_save_continues_with_only_entry_identity_and_geography(definition):
    following = AsyncMock(return_value={'type': 'form', 'flow_id': 'consumer-flow'})
    options = AsyncMock()
    hass = NS(config_entries=NS(flow=NS(async_init=following), options=NS(async_init=options)))
    entry = NS(entry_id='saved-provider', data={'kind': 'provider',
        'credentials': {'sensitive': object()}})
    flow = FPAConfigFlow()
    flow.hass = hass
    flow._consumer_country = 'AU'
    flow._consumer_jurisdiction = definition.regions[0]
    result = await flow.async_on_create_entry({'result': entry})
    assert result['next_flow'] == (FlowType.CONFIG_FLOW, 'consumer-flow')
    assert following.await_args.kwargs['data'] == {
        'connection_entry_id': entry.entry_id, 'country': 'AU',
        'jurisdiction': definition.regions[0], 'coverage': [definition.regions[0]]}
    assert 'credentials' not in following.await_args.kwargs['context']
    options.assert_not_awaited()


@pytest.mark.asyncio
async def test_owner_completion_uses_initial_activation_without_options_flow(monkeypatch):
    from custom_components.fuel_prices_atlas import initial_activation
    activate = AsyncMock(return_value='Updates enabled')
    monkeypatch.setattr(initial_activation, 'activate', activate)
    flow = FPAConfigFlow()
    flow.hass = NS()
    pending = (('provider', 'connection', ('NSW', 1)),)
    flow.context = {initial_activation.PENDING: pending}
    owner = NS(entry_id='owner', data={'kind': 'owner'})
    result = await flow.async_on_create_entry({'result': owner})
    activate.assert_awaited_once_with(flow.hass, owner, pending)
    assert 'next_flow' not in result
    assert result['description_placeholders']['activation_summary'] == 'Updates enabled'


@pytest.mark.asyncio
async def test_legacy_development_flow_does_not_start_unrequested_followup():
    following = AsyncMock()
    flow = FPAConfigFlow()
    flow.hass = NS(config_entries=NS(flow=NS(async_init=following)))
    result = {'result': NS(data={'kind': 'provider'})}
    assert await flow.async_on_create_entry(result) is result
    following.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.parametrize('region', ['NSW', 'ACT', 'TAS', 'QLD', 'VIC', 'WA', 'NT'])
async def test_continuation_preserves_coverage_without_repeating_country(monkeypatch, region):
    definition = next(d for d in (FAMILY, *DEFINITIONS, NT) if region in d.regions)
    entry = NS(entry_id='provider', data={'kind': 'provider', 'service': definition.service})
    hass = NS(data={}, config_entries=NS(async_get_entry=lambda identity: entry))
    runtime(hass).definitions = (definition,)
    flow = NS(hass=hass, async_abort=lambda **kw: dict(type='abort', **kw))
    async def begin(value):
        value._consumer_previous = None
        return {'type': 'form', 'step_id': 'consumer_country'}
    async def access(value):
        assert value._consumer_country == 'AU' and value._consumer_jurisdiction == region
        assert value._onboarding_connection == entry.entry_id
        return {'type': 'form', 'step_id': 'consumer_defaults'}
    monkeypatch.setattr(consumer_flow, 'begin', begin)
    monkeypatch.setattr(consumer_flow, 'plan_connections', access)
    assert (await consumer_flow.resume_setup(flow, {
        'connection_entry_id': entry.entry_id, 'country': 'AU', 'jurisdiction': region, 'coverage': [region]
    }))['step_id'] == 'consumer_defaults'


@pytest.mark.asyncio
@pytest.mark.parametrize('data', [
    {}, {'connection_entry_id': 'provider', 'country': [], 'jurisdiction': 'NSW'},
    {'connection_entry_id': 'provider', 'country': 'AU', 'jurisdiction': []},
    {'connection_entry_id': 'provider', 'country': 'AU', 'jurisdiction': 'ZZ'},
    {'connection_entry_id': 'provider', 'country': 'AU', 'jurisdiction': 'NSW', 'enabled': True},
])
async def test_invalid_continuation_never_looks_up_or_acquires(data):
    flow = NS(hass=NS(data={}), async_abort=lambda **kw: dict(type='abort', **kw))
    result = await consumer_flow.resume_setup(flow, data)
    assert result['type'] == 'abort'


@pytest.mark.asyncio
async def test_removed_provider_or_changed_registration_cannot_resume():
    hass = NS(data={}, config_entries=NS(async_get_entry=lambda identity: None))
    runtime(hass).definitions = (FAMILY,)
    flow = NS(hass=hass,
              async_abort=lambda **kw: dict(type='abort', **kw))
    result = await consumer_flow.resume_setup(flow, {
        'connection_entry_id': 'removed', 'country': 'AU', 'jurisdiction': 'NSW', 'coverage': ['NSW']})
    assert result['reason'] == 'no_approved_providers'


@pytest.mark.asyncio
async def test_duplicate_owner_hold_is_preserved(monkeypatch):
    entry = NS(entry_id='provider', data={'kind': 'provider', 'service': FAMILY.service})
    hass = NS(data={}, config_entries=NS(async_get_entry=lambda identity: entry))
    runtime(hass).definitions = (FAMILY,)
    flow = NS(hass=hass, async_abort=lambda **kw: dict(type='abort', **kw))
    monkeypatch.setattr(consumer_flow, 'begin', AsyncMock(return_value={
        'type': 'abort', 'reason': 'duplicate_owners'}))
    result = await consumer_flow.resume_setup(flow, {
        'connection_entry_id': entry.entry_id, 'country': 'AU', 'jurisdiction': 'ACT', 'coverage': ['ACT']})
    assert result['reason'] == 'duplicate_owners'


@pytest.mark.asyncio
async def test_registered_connection_cannot_assert_unsupported_coverage():
    entry = NS(entry_id='provider', data={'kind': 'provider', 'service': FAMILY.service})
    hass = NS(data={}, config_entries=NS(async_get_entry=lambda identity: entry))
    runtime(hass).definitions = (FAMILY,)
    flow = NS(hass=hass, async_abort=lambda **kw: dict(type='abort', **kw))
    result = await consumer_flow.resume_setup(flow, {
        'connection_entry_id': entry.entry_id, 'country': 'AU', 'jurisdiction': 'SA', 'coverage': ['NSW']})
    assert result['reason'] == 'unsupported_schema'


@pytest.mark.asyncio
async def test_shared_coverage_creates_one_connection_for_all_selected_regions():
    hass = NS(data={}, config_entries=NS(async_entries=lambda domain: []))
    runtime(hass).definitions = (FAMILY,)
    step = AsyncMock(return_value={'type': 'form', 'step_id': 'credentials'})
    flow = NS(hass=hass, _onboarding_coverage=('NSW', 'ACT', 'TAS'),
        async_step_provider=step, async_abort=lambda **kw: dict(type='abort', **kw))
    result = await consumer_flow.plan_connections(flow)
    assert result['step_id'] == 'credentials'
    step.assert_awaited_once_with({'regions': ['NSW', 'ACT', 'TAS']})


@pytest.mark.asyncio
async def test_multiple_providers_are_planned_independently_and_shared_coverage_once(monkeypatch):
    qld = next(definition for definition in DEFINITIONS if 'QLD' in definition.regions)
    entries = []
    hass = NS(data={}, config_entries=NS(async_entries=lambda domain: entries))
    runtime(hass).definitions = (FAMILY, qld)
    step = AsyncMock(return_value={'type': 'form', 'step_id': 'credentials'})
    flow = NS(hass=hass, _onboarding_coverage=('NSW', 'ACT', 'TAS', 'QLD'),
              _consumer_previous=None, async_step_provider=step,
              async_abort=lambda **kw: dict(type='abort', **kw))
    assert (await consumer_flow.plan_connections(flow))['step_id'] == 'credentials'
    step.assert_awaited_once_with({'regions': ['NSW', 'ACT', 'TAS']})
    entries.append(NS(data={'kind': 'provider', 'service': FAMILY.service, 'schema_version': 1,
        'connection_id': 'a' * 32, 'account_id': 'synthetic-account', 'credentials': {}}))
    step.reset_mock()
    assert (await consumer_flow.plan_connections(flow))['step_id'] == 'credentials'
    step.assert_awaited_once_with({'regions': ['QLD']})
    entries.append(NS(data={'kind': 'provider', 'service': qld.service, 'schema_version': 1,
        'connection_id': 'b' * 32, 'account_id': 'synthetic-account-2', 'credentials': {}}))
    step.reset_mock()
    defaults = AsyncMock(return_value={'type': 'form', 'step_id': 'consumer_defaults'})
    monkeypatch.setattr(consumer_flow, 'defaults_step', defaults)
    assert (await consumer_flow.plan_connections(flow))['step_id'] == 'consumer_defaults'
    step.assert_not_awaited()
    defaults.assert_awaited_once_with(flow)


@pytest.mark.asyncio
async def test_configured_shared_connection_is_not_created_again(monkeypatch):
    entry = NS(data={'kind': 'provider', 'service': FAMILY.service, 'schema_version': 1,
        'connection_id': 'a' * 32, 'account_id': 'synthetic-account', 'credentials': {}})
    hass = NS(data={}, config_entries=NS(async_entries=lambda domain: [entry]))
    runtime(hass).definitions = (FAMILY,)
    step = AsyncMock()
    flow = NS(hass=hass, _onboarding_coverage=('NSW', 'ACT', 'TAS'),
        _consumer_previous=None, async_step_provider=step,
        async_abort=lambda **kw: dict(type='abort', **kw))
    defaults = AsyncMock(return_value={'type': 'form', 'step_id': 'consumer_defaults'})
    monkeypatch.setattr(consumer_flow, 'defaults_step', defaults)
    result = await consumer_flow.plan_connections(flow)
    assert result['step_id'] == 'consumer_defaults'
    step.assert_not_awaited()
    defaults.assert_awaited_once_with(flow)


@pytest.mark.asyncio
async def test_duplicate_shared_connection_remains_an_explicit_hold():
    entries = [NS(data={'kind': 'provider', 'service': FAMILY.service}) for _ in range(2)]
    hass = NS(data={}, config_entries=NS(async_entries=lambda domain: entries))
    runtime(hass).definitions = (FAMILY,)
    flow = NS(hass=hass, _onboarding_coverage=('ACT',),
        async_abort=lambda **kw: dict(type='abort', **kw))
    assert (await consumer_flow.plan_connections(flow))['reason'] == 'duplicate_connections'


@pytest.mark.asyncio
async def test_corrupt_saved_connection_is_held_without_replacement():
    entry = NS(data={'kind': 'provider', 'service': FAMILY.service})
    hass = NS(data={}, config_entries=NS(async_entries=lambda domain: [entry]))
    runtime(hass).definitions = (FAMILY,)
    create = AsyncMock()
    flow = NS(hass=hass, _onboarding_coverage=('NSW',), async_step_provider=create,
        async_abort=lambda **kw: dict(type='abort', **kw))
    assert (await consumer_flow.plan_connections(flow))['reason'] == 'unsupported_schema'
    create.assert_not_awaited()

@pytest.mark.asyncio
@pytest.mark.parametrize('condition', ('ready', 'disabled', 'lost_owner', 'orphan_journal', 'concurrent_pause'))
async def test_first_activation_uses_existing_fuelcheck_scheduler(monkeypatch, condition):
    from homeassistant.config_entries import ConfigEntryState
    from custom_components.fuel_prices_atlas import initial_activation as activation

    actor = NS(id='a' * 32, is_active=True)
    entry = NS(entry_id='provider', data={'service': FAMILY.service, 'connection_id': 'new'},
               options={'regions': ['NSW', 'ACT', 'TAS']},
               state=ConfigEntryState.LOADED, disabled_by=None)
    owner = NS(entry_id='owner', state=ConfigEntryState.LOADED, options={})
    monkeypatch.setattr(activation, 'current_actor', AsyncMock(return_value=actor))
    monkeypatch.setattr(activation, 'report_options', lambda *args: None)
    if condition == 'disabled':
        entry.options[activation.OPTION] = activation.defaults('NSW')

    async def prepare(provider, options, **kwargs):
        assert provider == 'NSW'
        assert options == {**activation.defaults('NSW'), 'enabled': True}
        assert kwargs == {'first': True, 'await_update': True}
        assert activation.OPTION not in entry.options
        if condition == 'orphan_journal':
            raise ValueError('routine_identity_conflict')
        if condition == 'concurrent_pause':
            entry.options[activation.OPTION] = activation.defaults('NSW')

    host = NS(entry=lambda provider: entry, running=True, owner=owner,
              apply_provider_options=AsyncMock(side_effect=prepare))
    if condition == 'lost_owner':
        host.owner = None
    update = []
    def save_options(candidate, *, options):
        assert candidate is entry
        update.append(options)
        entry.options = options
    entries = {owner.entry_id: owner, entry.entry_id: entry}
    hass = NS(
        data={activation.KEY: host, activation.INSTALLATION: NS(options={
            'NSW': {'enabled': False}, 'TAS': {'enabled': False}})},
        config_entries=NS(async_get_entry=entries.get, async_update_entry=save_options),
        auth=NS(async_get_owner=AsyncMock(return_value=actor)),
    )
    consent = (*activation.disclosure(FAMILY.service)[0], actor.id)
    result = await activation.activate(hass, owner, ((entry.entry_id, 'new', consent),))
    if condition == 'ready':
        assert len(update) == 1
        assert update[0][activation.OPTION]['enabled'] is True
        assert 'enabled for NSW/ACT/TAS' in result
    else:
        assert update == []
        assert not entry.options.get(activation.OPTION, {}).get('enabled')
    if condition in ('disabled', 'lost_owner'):
        host.apply_provider_options.assert_not_awaited()

def test_fuelcheck_setup_discloses_updates_without_an_additional_acknowledgement():
    from custom_components.fuel_prices_atlas.initial_activation import disclosure

    _, requires_acknowledgement, text = disclosure(FAMILY.service)
    assert not requires_acknowledgement
    assert 'Completing initial setup starts automatic fuel price updates' in text

def test_lost_config_entry_cannot_reset_shared_fuelcheck_accounting(monkeypatch, tmp_path):
    from datetime import UTC, datetime, timedelta
    from pathlib import Path
    from runpy import run_path

    from custom_components.fuel_prices_atlas import routine_storage

    fixture = Path(__file__).resolve().parents[1] / 'fpa_vic_station_drift' / 'disk_fixture.py'
    monkeypatch.setattr(routine_storage, 'PrivateDirectory', run_path(str(fixture))['DiskDirectory'])
    path = tmp_path / 'fuelcheck'
    now = datetime(2026, 12, 11, tzinfo=UTC)
    original = routine_storage.Store(path, 'NSW', 'account', 'original', 2000, create=True)
    try:
        reservation = original.reserve('oauth', now, timedelta(0))
        before = original.read_accounting()
        assert reservation in before[0]['pending']
        assert before[1] == [('oauth', now)]
    finally:
        original.close()

    with pytest.raises(routine_storage.StorageError, match='routine_identity_conflict'):
        routine_storage.Store(path, 'NSW', 'account', 'replacement', 2000, create=False)
    reopened = routine_storage.Store(path, 'NSW', 'account', 'original', 2000, create=False)
    try:
        assert reopened.read_accounting() == before
    finally:
        reopened.close()

@pytest.mark.asyncio
@pytest.mark.parametrize('provider', ('QLD', 'VIC', 'NT', 'WA'))
@pytest.mark.parametrize('receipt_saved', (False, True))
async def test_required_receipt_precedes_accounting_prepare(monkeypatch, provider, receipt_saved):
    from homeassistant.config_entries import ConfigEntryState
    from custom_components.fuel_prices_atlas import initial_activation as activation
    from custom_components.fuel_prices_atlas import provider_options

    actor = NS(id='a' * 32, is_active=True)
    owner = NS(entry_id='owner', state=ConfigEntryState.LOADED, options={})
    service = activation.POLICIES[provider]['service']
    entry = NS(entry_id='provider', data={'service': service, 'connection_id': 'new', 'account_id': 'account'},
               options={'regions': [provider]}, state=ConfigEntryState.LOADED, disabled_by=None)
    events = []
    review_option = activation.compliance.REVIEW_OPTION

    async def save_receipt(*args):
        events.append('receipt')
        if not receipt_saved:
            raise OSError('synthetic receipt write failure')
        if provider != 'WA':
            entry.options[review_option] = args[-1]

    async def prepare(*args, **kwargs):
        assert activation.OPTION not in entry.options
        events.append('accounting')

    def commit(candidate, *, options):
        assert candidate is entry
        assert options[activation.OPTION]['enabled']
        assert options[activation.OPTION]['rolling_limit'] == activation.defaults(provider)['rolling_limit']
        if provider == 'WA':
            assert options[activation.wa_support.WA_ENABLE_OPTION]
        events.append('options')

    monkeypatch.setattr(activation, 'current_actor', AsyncMock(return_value=actor))
    monkeypatch.setattr(activation, 'report_options', lambda *args: None)
    monkeypatch.setattr(provider_options, 'async_save_review', save_receipt)
    monkeypatch.setattr(activation.wa_support, 'confirm_initial_use', save_receipt)
    host = NS(entry=lambda key: entry, running=True, owner=owner,
              controls=lambda key: entry.options[review_option]['controls'],
              apply_provider_options=prepare)
    hass = NS(
        data={activation.KEY: host, activation.INSTALLATION: NS(options={provider: {'enabled': False}})},
        config_entries=NS(async_get_entry={'provider': entry, 'owner': owner}.get, async_update_entry=commit),
        auth=NS(async_get_owner=AsyncMock(return_value=actor)),
    )
    revision, required, _ = activation.disclosure(service)
    assert required
    await activation.activate(hass, owner, (('provider', 'new', (*revision, actor.id)),))
    assert events == (['receipt', 'accounting', 'options'] if receipt_saved else ['receipt'])

def test_new_home_monitor_reuses_preferences_and_existing_identity():
    from custom_components.fuel_prices_atlas.monitor_model import empty, mutate
    from custom_components.fuel_prices_atlas.fuel_names import DEFAULTS

    config = empty('premium_diesel', 35)
    home, = config['monitors']
    assert home == {'id': 'home-default', 'name': 'Home', 'origin': 'home',
                    'fuel': 'premium_diesel', 'radius': 35}
    removed = mutate(config, 'monitor_delete', {'id': 'home-default'}, DEFAULTS)
    assert removed['monitors'] == []

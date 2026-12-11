"""Source-bound native flow continuation never grants or dispatches acquisition."""
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock

import pytest
from homeassistant.config_entries import FlowType

from custom_components.fuel_prices_atlas.config_flow import FPAConfigFlow, FPAOptionsFlow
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
async def test_new_owner_continues_to_existing_provider_options_without_enabling():
    options = AsyncMock(return_value={'type': 'form', 'flow_id': 'provider-options'})
    provider = NS(entry_id='provider', data={'kind': 'provider', 'service': FAMILY.service}, options={'enabled': False})
    hass = NS(data={}, config_entries=NS(async_get_entry=lambda identity: provider,
        async_entries=lambda domain: [provider], options=NS(async_init=options)))
    runtime(hass).definitions = (FAMILY,)
    flow = FPAConfigFlow()
    flow.hass = hass
    flow._onboarding_connection = 'provider'
    flow._onboarding_coverage = ('NSW', 'ACT', 'TAS')
    result = await flow.async_on_create_entry({'result': NS(entry_id='owner', data={'kind': 'owner'})})
    assert result['next_flow'] == (FlowType.OPTIONS_FLOW, 'provider-options')
    assert options.await_args.args == ('provider',)
    assert options.await_args.kwargs['context'] == {'source': 'user', 'fpa_onboarding': True,
        'fpa_onboarding_remaining': [], 'fpa_onboarding_owner': 'owner'}
    assert provider.options == {'enabled': False}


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
async def test_independent_provider_options_chain_retains_existing_commit_authority():
    entry = NS(entry_id='next-provider', data={'kind': 'provider'})
    next_options = AsyncMock(return_value={'type': 'form', 'flow_id': 'next-options'})
    flow = FPAOptionsFlow()
    flow.hass = NS(config_entries=NS(async_get_entry=lambda identity: entry,
        options=NS(async_init=next_options)))
    flow.context = {'fpa_onboarding': True, 'fpa_onboarding_remaining': ['next-provider'],
                    'fpa_onboarding_owner': 'owner'}
    data = {'existing': True}
    result = await flow._continue_onboarding({'type': 'create_entry', 'data': data})
    assert result['data'] is data
    assert result['next_flow'] == (FlowType.OPTIONS_FLOW, 'next-options')
    assert next_options.await_args.args == ('next-provider',)
    assert next_options.await_args.kwargs['context']['fpa_onboarding_remaining'] == []


@pytest.mark.asyncio
async def test_final_provider_returns_to_read_only_owner_progress():
    entry = NS(entry_id='owner', data={'kind': 'owner'})
    next_options = AsyncMock(return_value={'type': 'menu', 'flow_id': 'readiness'})
    flow = FPAOptionsFlow()
    flow.hass = NS(config_entries=NS(async_get_entry=lambda identity: entry,
        options=NS(async_init=next_options)))
    flow.context = {'fpa_onboarding': True, 'fpa_onboarding_owner': 'owner'}
    result = await flow._continue_onboarding({'type': 'create_entry', 'data': {}})
    assert result['next_flow'] == (FlowType.OPTIONS_FLOW, 'readiness')
    assert next_options.await_args.kwargs['context'] == {
        'source': 'user', 'fpa_onboarding_status': True}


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

"""Offline native administration permissions and update journeys."""
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock

import pytest
from homeassistant.helpers.http import current_request

from custom_components.fuel_prices_atlas.config_flow import FPAOptionsFlow
from custom_components.fuel_prices_atlas.monitoring import KEY
from custom_components.fuel_prices_atlas.monitor_model import empty


def flow_setup():
    user = NS(id='a' * 32, is_active=True, is_admin=True)
    entry = NS(data={'kind': 'owner'}, subentries={})
    coordinator = NS(_closed=False, entry=entry, config=empty(), mutate=AsyncMock())
    flow = FPAOptionsFlow()
    flow.hass = NS(data={KEY: coordinator},
                   auth=NS(async_get_user=AsyncMock(return_value=user)),
                   config_entries=NS(async_get_known_entry=lambda identity: entry))
    flow.handler = 'owner'
    return flow, coordinator, user


@pytest.mark.asyncio
async def test_native_monitor_save_and_revision():
    flow, coordinator, user = flow_setup()
    token = current_request.set({'hass_user': user})
    try:
        result = await flow.async_step_native_areas({'monitor': 'home-default'})
        assert result['step_id'] == 'native_area_edit'
        result = await flow.async_step_native_area_edit({
            'name': 'Home', 'origin': 'home', 'fuel': 'premium_diesel',
            'radius': 42, 'action': 'save'})
        assert result['step_id'] == 'native_management'
        coordinator.mutate.assert_awaited_once()
        assert coordinator.mutate.await_args.args[1]['revision'] == 0
        assert coordinator.mutate.await_args.args[1]['value']['id'] == 'home-default'
    finally:
        current_request.reset(token)


@pytest.mark.asyncio
async def test_native_access_rechecks_identity_and_lifecycle():
    flow, coordinator, user = flow_setup()
    token = current_request.set({'hass_user': user})
    try:
        await flow._native_context()
        flow.hass.auth.async_get_user.return_value = NS(id=user.id, is_active=False, is_admin=True)
        with pytest.raises(ValueError, match='native_admin_required'):
            await flow._native_context()
        flow.hass.auth.async_get_user.return_value = user
        coordinator._closed = True
        with pytest.raises(ValueError, match='native_administration_unavailable'):
            await flow._native_context()
    finally:
        current_request.reset(token)

@pytest.mark.asyncio
@pytest.mark.parametrize('user', [
    None, NS(id='a' * 32, is_active=False, is_admin=True),
    NS(id='a' * 32, is_active=True, is_admin=False),
])
async def test_native_management_rejects_missing_or_unprivileged_user(user):
    flow, coordinator, _ = flow_setup()
    token = current_request.set({'hass_user': user})
    try:
        result = await flow.async_step_native_management()
        assert result['type'] == 'abort'
        assert result['reason'] == 'native_admin_required'
        coordinator.mutate.assert_not_awaited()
    finally:
        current_request.reset(token)


@pytest.mark.asyncio
async def test_native_monitor_rejects_stale_revision():
    flow, coordinator, user = flow_setup()
    token = current_request.set({'hass_user': user})
    try:
        await flow.async_step_native_areas({'monitor': 'home-default'})
        coordinator.mutate.side_effect = ValueError('monitor_configuration_changed')
        result = await flow.async_step_native_area_edit({
            'name': 'Home', 'origin': 'home', 'fuel': 'premium_diesel',
            'radius': 42, 'action': 'save'})
        assert result['type'] == 'abort'
        assert result['reason'] == 'native_settings_changed'
        assert coordinator.config['monitors'][0]['radius'] == 30
    finally:
        current_request.reset(token)

@pytest.mark.asyncio
async def test_favourite_search_uses_only_eligible_cache_and_persists_identity():
    from custom_components.fuel_prices_atlas.fuelcheck_consumer import DATA

    flow, coordinator, user = flow_setup()
    row = {'provider': 'QLD', 'source_domain': 'synthetic', 'station_code': '1',
           'native_fuel': '14', 'canonical_fuel': 'premium_diesel',
           'station_name': 'Synthetic station', 'address': '1 Synthetic Street'}
    calls = []
    def rows(*, viewer_id, required):
        calls.append((viewer_id, required(NS(canonical='premium_diesel'))))
        return [row]
    flow.hass.data[DATA] = NS(eligible_projected_rows=rows)
    async def executor(fn, *args):
        return fn(*args)
    flow.hass.async_add_executor_job = executor
    token = current_request.set({'hass_user': user})
    try:
        result = await flow.async_step_native_favourite_search(
            {'text': 'synthetic station', 'fuel': 'premium_diesel'})
        assert result['step_id'] == 'native_favourite_choose'
        assert calls == [(user.id, True)]
        result = await flow.async_step_native_favourite_choose(
            {'station': '0', 'name': '', 'retention_days': 28})
        assert result['step_id'] == 'native_management'
        operation, payload = coordinator.mutate.await_args.args
        assert operation == 'favourite_save'
        assert payload['value']['identity'] == ['QLD', 'synthetic', '1', '14', 'premium_diesel']
    finally:
        current_request.reset(token)


@pytest.mark.asyncio
async def test_native_statistics_uses_existing_revision():
    flow, coordinator, user = flow_setup()
    token = current_request.set({'hass_user': user})
    try:
        await flow.async_step_native_statistics()
        result = await flow.async_step_native_statistics(
            {'fuel': 'premium_diesel', 'jurisdiction': 'QLD', 'sensors': True})
        assert result['step_id'] == 'native_management'
        operation, payload = coordinator.mutate.await_args.args
        assert operation == 'statistics_save'
        assert payload == {'revision': 0, 'value': {
            'fuel': 'premium_diesel', 'jurisdiction': 'QLD', 'sensors': True}}
    finally:
        current_request.reset(token)


@pytest.mark.asyncio
@pytest.mark.parametrize(('name', 'expected'), [
    (None, 'Station name'), ('', 'Station name'), ('   ', 'Station name'),
    ('  My favourite  ', 'My favourite'),
])
async def test_native_favourite_name_is_optional(name, expected):
    flow, coordinator, user = flow_setup()
    flow._native_candidates = {'0': {'identity': ['QLD', 'source', '1', '14', 'premium_diesel'],
                                      'name': 'Station name'}}
    flow._native_choices = {'0': 'Station name'}
    flow._native_revision = 0
    token = current_request.set({'hass_user': user})
    try:
        form = await flow.async_step_native_favourite_choose()
        marker = next(key for key in form['data_schema'].schema if str(key) == 'name')
        # Current HA converts voluptuous schemas to probatio markers.
        assert type(marker).__name__ == 'Optional'
        payload = {'station': '0', 'retention_days': 28}
        if name is not None:
            payload['name'] = name
        assert (await flow.async_step_native_favourite_choose(payload))['step_id'] == 'native_management'
        assert coordinator.mutate.await_args.args[1]['value']['name'] == expected
    finally:
        current_request.reset(token)


@pytest.mark.asyncio
@pytest.mark.parametrize('payload', [
    {'station': '0', 'retention_days': 28, 'name': None},
    {'station': '0', 'retention_days': 28, 'unexpected': 'value'},
    {'station': '0'},
])
async def test_native_favourite_rejects_invalid_optional_name_payload(payload):
    flow, coordinator, user = flow_setup()
    flow._native_candidates = {'0': {'identity': [], 'name': 'Station name'}}
    flow._native_revision = 0
    token = current_request.set({'hass_user': user})
    try:
        result = await flow.async_step_native_favourite_choose(payload)
        assert result['type'] == 'abort'
        coordinator.mutate.assert_not_awaited()
    finally:
        current_request.reset(token)

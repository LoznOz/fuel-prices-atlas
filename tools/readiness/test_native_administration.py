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

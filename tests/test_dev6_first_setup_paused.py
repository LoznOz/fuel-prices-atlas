"""Fresh setup must not implicitly authorise acquisition."""
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest

from custom_components.fuel_prices_atlas import initial_activation


@pytest.mark.asyncio
@pytest.mark.parametrize('provider', ('NSW', 'QLD', 'VIC', 'WA', 'NT'))
async def test_finishing_new_setup_does_not_mutate_or_dispatch(provider):
    host = SimpleNamespace(apply_provider_options=AsyncMock(), prepare=Mock(), tick=AsyncMock())
    entries = SimpleNamespace(async_update_entry=Mock(), async_get_entry=Mock())
    hass = SimpleNamespace(data={'synthetic': host}, config_entries=entries)
    pending = (('new-entry', 'synthetic-connection', (provider, 'synthetic-consent')),)
    result = await initial_activation.activate(hass, object(), pending)
    assert 'automatic updates off' in result
    assert 'Review request accounting' in result
    host.apply_provider_options.assert_not_awaited()
    host.prepare.assert_not_called()
    host.tick.assert_not_awaited()
    entries.async_update_entry.assert_not_called()


@pytest.mark.parametrize('provider', ('NSW', 'QLD', 'VIC', 'WA', 'NT'))
def test_provider_disclosure_says_updates_start_off(provider):
    service = initial_activation.POLICIES[provider]['service']
    assert 'automatic updates off' in initial_activation.disclosure(service)[2]


@pytest.mark.asyncio
@pytest.mark.parametrize('provider', ('NSW', 'QLD', 'VIC', 'WA', 'NT'))
async def test_local_credential_save_has_no_network(provider, monkeypatch, tmp_path):
    import socket
    from custom_components.fuel_prices_atlas import local_installation
    from custom_components.fuel_prices_atlas.fuelcheck_connection import DEFINITION as FAMILY
    from custom_components.fuel_prices_atlas.provider_runtime import DEFINITIONS
    from custom_components.fuel_prices_atlas.nt_runtime import DEFINITION as NT
    service = initial_activation.POLICIES[provider]['service']
    definition = next(item for item in (FAMILY, *DEFINITIONS, NT) if item.service == service)
    monkeypatch.setattr(local_installation, 'runtime', lambda hass: SimpleNamespace(
        definition=lambda selected: definition))
    monkeypatch.setattr(socket, 'socket', Mock(side_effect=AssertionError('network must not be used')))
    installation = local_installation.Installation(
        hass=SimpleNamespace(), root=tmp_path, accounts={provider: 'synthetic-account'}, options={})
    result = await installation.save_credentials(service, {key: 'synthetic-value' for key in definition.credential_fields})
    assert result.account_id == 'synthetic-account'

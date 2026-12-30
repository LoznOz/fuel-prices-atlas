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


@pytest.mark.asyncio
@pytest.mark.parametrize('provider', ('QLD', 'VIC', 'NT'))
async def test_explicit_enable_requires_existing_source_review_before_accounting(provider, monkeypatch):
    from custom_components.fuel_prices_atlas import routine_options
    from custom_components.fuel_prices_atlas.local_installation import KEY as LOCAL
    from custom_components.fuel_prices_atlas.routine_policy import KEY, defaults
    from custom_components.fuel_prices_atlas import provider_compliance
    host = SimpleNamespace(controls=lambda selected: {}, apply_provider_options=AsyncMock())
    entry = SimpleNamespace(data={'service': initial_activation.POLICIES[provider]['service']}, options={})
    hass = SimpleNamespace(data={KEY: host, LOCAL: SimpleNamespace(options={provider: {'enabled': False}})})
    review = AsyncMock(return_value={'step_id': 'provider_use'})
    flow = SimpleNamespace(hass=hass, config_entry=entry, async_step_provider_use=review)
    monkeypatch.setattr(provider_compliance, 'reason', lambda *args, **kwargs: 'compliance_review_missing')
    value = {key: item for key, item in defaults(provider).items() if key != 'version'}
    value.update(enabled=True, resume_after_review=False)
    result = await routine_options.step(flow, value)
    assert result['step_id'] == 'provider_use'
    review.assert_awaited_once()
    host.apply_provider_options.assert_not_awaited()
    assert flow._routine_review_draft['enabled'] is True


@pytest.mark.asyncio
@pytest.mark.parametrize('provider', ('QLD', 'VIC', 'NT'))
@pytest.mark.parametrize('save_succeeds', (False, True))
async def test_explicit_review_is_saved_before_returning_to_enable_draft(provider, save_succeeds, monkeypatch):
    from custom_components.fuel_prices_atlas.config_flow import FPAOptionsFlow
    from custom_components.fuel_prices_atlas import provider_compliance, provider_options
    from custom_components.fuel_prices_atlas.local_installation import KEY as LOCAL
    actor = SimpleNamespace(id='synthetic-owner', is_active=True)
    installation = SimpleNamespace(provider=lambda service: provider, options={provider: {'compliance': {}}})
    entry = SimpleNamespace(data={'service': initial_activation.POLICIES[provider]['service']}, options={})
    hass = SimpleNamespace(data={LOCAL: installation}, auth=SimpleNamespace(async_get_owner=AsyncMock(return_value=actor)))
    resume = AsyncMock(return_value={'step_id': 'routine_updates'})
    flow = SimpleNamespace(hass=hass, config_entry=entry, _routine_review_draft={'enabled': True},
        async_step_routine_updates=resume, _provider_options_copy=lambda: {},
        async_show_form=lambda **values: values, async_abort=lambda **values: values)
    monkeypatch.setattr(provider_compliance, 'acknowledged_review', lambda *args: {'synthetic': True})
    save = AsyncMock(side_effect=None if save_succeeds else OSError('synthetic failure'))
    monkeypatch.setattr(provider_options, 'async_save_review', save)
    result = await FPAOptionsFlow.async_step_provider_use(flow, {'acknowledge': True})
    save.assert_awaited_once()
    if save_succeeds:
        resume.assert_awaited_once()
        assert result['step_id'] == 'routine_updates'
    else:
        resume.assert_not_awaited()
        assert result['errors']['base'] == 'provider_use_save_failed'


@pytest.mark.asyncio
@pytest.mark.parametrize('save_succeeds', (False, True))
async def test_fuelwatch_review_is_saved_before_returning_to_enable_draft(save_succeeds, monkeypatch):
    from custom_components.fuel_prices_atlas import startup, wa_support
    actor = SimpleNamespace(id='synthetic-owner', is_active=True)
    review = {'status': 'confirmation_required'}
    entry = SimpleNamespace(entry_id='synthetic-entry', data={
        'service': wa_support.SERVICE, 'account_id': 'synthetic-account', 'connection_id': 'synthetic-connection'}, options={})
    hass = SimpleNamespace(data={wa_support.REVIEW_KEY: {entry.entry_id: review}},
        auth=SimpleNamespace(async_get_owner=AsyncMock(return_value=actor)))
    resume = AsyncMock(return_value={'step_id': 'wa_dormant'})
    flow = SimpleNamespace(hass=hass, config_entry=entry, _routine_review_draft={'enabled': True},
        async_step_wa_dormant=resume, async_show_form=lambda **values: values,
        async_abort=lambda **values: values)
    save = AsyncMock(side_effect=None if save_succeeds else OSError('synthetic failure'))
    monkeypatch.setattr(wa_support, 'write_receipt', save)
    monkeypatch.setattr(startup, 'report_options', lambda *args: None)
    result = await wa_support.confirmation_step(flow, {'acknowledge': True})
    save.assert_awaited_once()
    if save_succeeds:
        resume.assert_awaited_once()
        assert result['step_id'] == 'wa_dormant'
        assert review['status'] == 'personal_use_confirmed'
    else:
        resume.assert_not_awaited()
        assert result['errors']['base'] == 'provider_use_save_failed'
        assert review['status'] == 'confirmation_required'

"""Native administration must preserve the independently running integration."""
from copy import deepcopy
from types import SimpleNamespace

import pytest

from custom_components.fuel_prices_atlas import fuelcheck_view as panel
from custom_components.fuel_prices_atlas.config_flow import FPAOptionsFlow


def rig(monkeypatch, options=None):
    entry = SimpleNamespace(entry_id='owner', data={'kind': 'owner'},
                            options={'radius_km': 30, **(options or {})})
    entries = [entry]
    calls = []
    host = SimpleNamespace(running=True, stores={'NT': object()}, snapshots={'WA': object()})
    hass = SimpleNamespace(data={'untouched_host': host},
        config_entries=SimpleNamespace(async_entries=lambda domain: entries,
            async_get_known_entry=lambda identity: entry),
        http=SimpleNamespace(register_view=lambda view: calls.append(('route', view.name))))
    def register(*args, **kwargs):
        path = kwargs['frontend_url_path']
        if path == panel.BACKUP_PANEL_PATH:
            assert kwargs['require_admin'] is True
            assert 'sidebar_title' not in kwargs
        calls.append(('add', path))

    monkeypatch.setattr(panel.frontend, 'async_register_built_in_panel', register)
    monkeypatch.setattr(panel.frontend, 'async_remove_panel',
                        lambda *args, **kwargs: calls.append(('remove', args[1])))
    return hass, entry, entries, calls, host


def test_toggle_is_reversible_without_replacing_runtime_or_routes(monkeypatch):
    hass, entry, _, calls, host = rig(monkeypatch)
    original_stores, original_prices = host.stores, host.snapshots
    panel.register_panel(hass)
    entry.options = {**entry.options, panel.PANEL_OPTION: False}
    panel.register_panel(hass)
    panel.register_panel(hass)
    entry.options = {**entry.options, panel.PANEL_OPTION: True}
    panel.register_panel(hass)
    assert [kind for kind, _ in calls].count('route') == 3
    assert calls.count(('add', panel.PANEL_PATH)) == 2
    assert calls.count(('add', panel.BACKUP_PANEL_PATH)) == 1
    assert [kind for kind, _ in calls].count('remove') == 1
    assert hass.data['untouched_host'] is host and host.running
    assert host.stores is original_stores and host.snapshots is original_prices


def test_saved_disabled_option_is_honoured_before_owner_setup(monkeypatch):
    hass, entry, _, calls, host = rig(monkeypatch, {panel.PANEL_OPTION: False})
    before = deepcopy(entry.options)
    panel.register_panel(hass)
    assert ('add', panel.PANEL_PATH) not in calls
    assert ('add', panel.BACKUP_PANEL_PATH) in calls
    assert [kind for kind, _ in calls].count('route') == 3
    assert entry.options == before and host.running


@pytest.mark.parametrize('value', [None, 0, 1, 'true', [], {}])
def test_malformed_saved_preference_does_not_expose_panel(monkeypatch, value):
    hass, _, _, calls, _ = rig(monkeypatch, {panel.PANEL_OPTION: value})
    panel.register_panel(hass)
    assert ('add', panel.PANEL_PATH) not in calls
    assert ('add', panel.BACKUP_PANEL_PATH) in calls


def test_duplicate_owner_is_not_arbitrarily_selected(monkeypatch):
    hass, entry, entries, calls, _ = rig(monkeypatch)
    entries.append(SimpleNamespace(data={'kind': 'owner'}, options={}))
    panel.register_panel(hass)
    assert not any(kind == 'add' for kind, _ in calls)
    entries.remove(entry)
    panel.register_panel(hass)
    assert any(kind == 'add' for kind, _ in calls)


@pytest.mark.asyncio
async def test_native_option_preserves_all_other_settings_and_has_no_transport(monkeypatch):
    hass, entry, _, calls, host = rig(monkeypatch)
    entry.options.update({'consumer_preferences': {'retained': True}, 'existing_setting': 42})
    before = deepcopy(entry.options)
    flow = FPAOptionsFlow()
    flow.hass = hass
    flow.handler = entry.entry_id
    result = await flow.async_step_interface({panel.PANEL_OPTION: False})
    assert result['data'] == {**before, panel.PANEL_OPTION: False}
    assert entry.options == before  # HA owns the actual options commit.
    assert not calls and host.running


@pytest.mark.asyncio
@pytest.mark.parametrize('value', [{}, {'interface_enabled': 1},
                                   {'interface_enabled': True, 'enabled': True}])
async def test_native_option_rejects_ambiguous_or_extra_fields(monkeypatch, value):
    hass, entry, _, calls, _ = rig(monkeypatch)
    flow = FPAOptionsFlow()
    flow.hass = hass
    flow.handler = entry.entry_id
    result = await flow.async_step_interface(value)
    assert result['errors'] == {'base': 'invalid_interface_setting'}
    assert not calls and panel.PANEL_OPTION not in entry.options


@pytest.mark.asyncio
async def test_provider_options_cannot_change_installation_panel(monkeypatch):
    hass, entry, _, calls, _ = rig(monkeypatch)
    entry.data = {'kind': 'provider'}
    flow = FPAOptionsFlow()
    flow.hass = hass
    flow.handler = entry.entry_id
    result = await flow.async_step_interface({'interface_enabled': False})
    assert result['type'] == 'abort'
    assert panel.PANEL_OPTION not in entry.options and not calls


@pytest.mark.asyncio
async def test_backup_flow_navigation_has_no_config_side_effect(monkeypatch):
    hass, entry, _, calls, host = rig(monkeypatch, {panel.PANEL_OPTION: False})
    flow = FPAOptionsFlow()
    flow.hass = hass
    flow.handler = entry.entry_id
    assert (await flow.async_step_backup_restore())['reason'] == 'backup_restore_unavailable'
    panel.register_panel(hass)
    assert (await flow.async_step_backup_restore())['reason'] == 'backup_restore_link'
    assert entry.options == {'radius_km': 30, panel.PANEL_OPTION: False}
    assert host.running
    panel.remove_backup_panel(hass)
    assert ('remove', panel.BACKUP_PANEL_PATH) in calls
    assert (await flow.async_step_backup_restore())['reason'] == 'backup_restore_unavailable'

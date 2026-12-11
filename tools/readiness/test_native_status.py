"""Native progress reuses the established uncertainty classifier, without I/O."""
from threading import RLock
from types import SimpleNamespace as NS

import pytest

from custom_components.fuel_prices_atlas import native_status
from custom_components.fuel_prices_atlas.data import runtime
from custom_components.fuel_prices_atlas.nt_runtime import DEFINITION
from custom_components.fuel_prices_atlas.routine_policy import KEY, OPTION, defaults


@pytest.mark.asyncio
@pytest.mark.parametrize(('status', 'active', 'recovery', 'expected', 'forbidden'), [
    ('not_fetched', True, {'state': 'uncertain_request', 'action': 'hold'},
     'Initial fuel data is being acquired', 'Updates need review'),
    ('acquired', False, {'state': 'scheduled', 'action': 'wait'},
     'Automatic updates are on; saved data is available', 'need attention'),
    ('acquired', False, {'state': 'budget_constrained', 'action': 'reevaluate'},
     'temporarily restrict updates', 'Updates need review'),
    ('invalid_auth', False, {'state': 'credential_review_required', 'action': 'hold'},
     'access', 'saved data is available'),
    ('not_fetched', False, {'state': 'uncertain_request', 'action': 'hold'},
     'interrupted update needs review', 'Initial fuel data is being acquired'),
])
async def test_progress_and_real_holds_remain_distinct(monkeypatch, status, active,
                                                     recovery, expected, forbidden):
    options = {**defaults('NT'), 'enabled': True}
    entry = NS(data={'kind': 'provider', 'service': DEFINITION.service}, options={OPTION: options})
    states = {'NT': {'status': status, 'acquisition_in_progress': active,
                     'requires_review': True, 'recovery': recovery, 'accepted_batches': 4}}
    host = NS(_io_lock=RLock(), consumer_states=lambda **kwargs: states, validated={'NT'})
    async def executor(function):
        return function()
    hass = NS(data={KEY: host}, async_add_executor_job=executor,
              config_entries=NS(async_entries=lambda domain: [entry]), states=NS(get=lambda identity: None))
    runtime(hass).definitions = (DEFINITION,)
    monkeypatch.setattr(native_status.er, 'async_get', lambda hass: object())
    monkeypatch.setattr(native_status.er, 'async_entries_for_config_entry', lambda *args: [])
    text = await native_status.summary(hass, NS(entry_id='owner'))
    assert expected.casefold() in text.casefold() and forbidden.casefold() not in text.casefold()
    assert 'Completed price batches: 4' in text
    assert 'usable value: **0**' in text


@pytest.mark.asyncio
async def test_native_sensor_readiness_uses_real_owner_price_entities_only(monkeypatch):
    entries = [NS(entity_id=name) for name in ('price', 'unavailable', 'other_unit')]
    values = {'price': NS(state='1.99', attributes={'unit_of_measurement': 'AUD/L'}),
              'unavailable': NS(state='unavailable', attributes={'unit_of_measurement': 'AUD/L'}),
              'other_unit': NS(state='42', attributes={'unit_of_measurement': 'km'})}
    hass = NS(data={}, config_entries=NS(async_entries=lambda domain: []),
              states=NS(get=values.get))
    monkeypatch.setattr(native_status.er, 'async_get', lambda hass: object())
    monkeypatch.setattr(native_status.er, 'async_entries_for_config_entry', lambda registry, identity: entries)
    text = await native_status.summary(hass, NS(entry_id='owner'))
    assert 'usable value: **1**' in text
    assert 'provider request' in text

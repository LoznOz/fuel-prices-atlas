from types import SimpleNamespace
import pytest
from homeassistant.helpers import entity_registry as er
from custom_components.fuel_prices_atlas import entity_naming as naming
from tools.provider_validation.test_identity_registry_runtime import instance


def test_statistics_names_preserve_temporal_distinctions():
    assert naming.statistics_object_id('AU','premium_diesel','current','highest')=='fpa_au_premium_diesel_highest_price'
    names={naming.statistics_object_id('NZ','diesel',period,'lowest')
           for period in ('current','daily_locked','delayed_24h','delayed')}
    assert len(names)==4
    assert all('extrema' not in name and 'v2' not in name for name in names)


async def test_registry_migration_is_idempotent_and_preserves_custom_entries(instance):
    hass,monitor=instance
    from homeassistant.helpers import device_registry as dr
    dr.async_setup(hass)
    await dr.async_load(hass)
    await er.async_load(hass)
    registry=er.async_get(hass)
    uid='fpa-monitor:'+monitor.entry.data['resource_id']+':statistics:v2:AU:premium_diesel:current:highest'
    old='fpa_extrema_v2_au_premium_diesel_current_highest_price'
    record=registry.async_get_or_create('sensor','fuel_prices_atlas',uid,
        suggested_object_id=old,config_entry=monitor.entry)
    original_id=record.id
    await naming.migrate(hass,monitor.entry)
    target='sensor.fpa_au_premium_diesel_highest_price'
    assert registry.async_get(target).id==original_id
    assert registry.async_get(target).unique_id==uid
    assert registry.async_get('sensor.'+old) is None
    await naming.migrate(hass,monitor.entry)
    registry.async_update_entity(target,new_entity_id='sensor.my_personal_price',name='My own name')
    await naming.migrate(hass,monitor.entry)
    assert registry.async_get('sensor.my_personal_price').name=='My own name'
    unrelated=registry.async_get_or_create('sensor','other_integration','authored',suggested_object_id=old)
    await naming.migrate(hass,monitor.entry)
    assert registry.async_get(unrelated.entity_id).unique_id=='authored'
    # The inverse mapping restores the original registry identity for rollback.
    registry.async_update_entity('sensor.my_personal_price',new_entity_id=target)
    registry.async_remove(unrelated.entity_id)
    registry.async_update_entity(target,new_entity_id='sensor.'+old)
    assert registry.async_get('sensor.'+old).id==original_id


async def test_registry_collision_preserves_both_entries(instance):
    hass,monitor=instance
    from homeassistant.helpers import device_registry as dr
    dr.async_setup(hass)
    await dr.async_load(hass)
    await er.async_load(hass)
    registry=er.async_get(hass)
    uid='fpa-provider:VIC:cache:v1'
    original=registry.async_get_or_create('sensor','fuel_prices_atlas',uid,
        suggested_object_id='fpa_vic_cache',config_entry=monitor.entry)
    occupied=registry.async_get_or_create('sensor','other','authored',suggested_object_id='fpa_vic_status')
    await naming.migrate(hass,monitor.entry)
    assert registry.async_get(original.entity_id).unique_id==uid
    assert registry.async_get(occupied.entity_id).unique_id=='authored'

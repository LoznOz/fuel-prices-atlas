"""User-facing entity names, independent of stable internal unique IDs."""
from .startup_observer import observed, phase, note, lock_wait, run_executor
from homeassistant.helpers import entity_registry as er
from homeassistant.util import slugify
from homeassistant.helpers.storage import Store
import asyncio

from .const import DOMAIN


def statistics_object_id(area, fuel, period, rank):
    period = {'current': '', 'daily_locked': 'daily', 'delayed_24h': '24h_delayed'}.get(period, period)
    return slugify('_'.join(str(part) for part in ('fpa', area, fuel, period, rank, 'price') if part))


def generated_mapping(record):
    """Only migrate recognised generated IDs, preserving custom registry names."""
    uid = record.unique_id
    parts = uid.split(':')
    if len(parts) == 8 and parts[:1] == ['fpa-monitor'] and parts[2:4] == ['statistics', 'v2']:
        area, fuel, period, rank = parts[4:]
        old = slugify(f'fpa_extrema_v2_{area}_{fuel}_{period}_{rank}_price')
        new = statistics_object_id(area, fuel, period, rank)
    elif len(parts) == 4 and parts[0] in ('fpa-provider', 'fpa-fuelcheck-family') and parts[2:] == ['cache', 'v1']:
        area = parts[1]
        old = slugify(f'FPA {"FuelCheck " if parts[0]=="fpa-fuelcheck-family" else ""}{area} cache')
        new = slugify(f'fpa_{area}_status')
    elif uid == 'fpa-nsw-provisional-review:profile-status:v2':
        old, new = 'fpa_nsw_provisional_review', 'fpa_nsw_review_status'
    elif uid.startswith('fpa-development-sealed-vic:') and (record.original_name or '').startswith('FPA development '):
        old=slugify(record.original_name)
        suffix=uid.split(':',1)[1]
        if suffix=='current cache':new='fpa_vic_saved_price_status'
        elif suffix=='snapshot status':new='fpa_vic_snapshot_status'
        else:new=slugify(record.original_name.replace('FPA development ','FPA VIC ',1)+' price')
    elif uid.startswith('saved-location:') and uid.endswith(':configuration') and (record.original_name or '').endswith(' configuration'):
        old=slugify(record.original_name)
        name=record.original_name.removesuffix(' configuration')
        new=slugify('FPA '+name+' settings')
    else:
        return None
    return ('sensor.' + old, 'sensor.' + new)


@observed('naming_migration')
async def migrate(hass, entry):
    """Idempotent rename through HA. A collision preserves both existing IDs.

    Unique IDs, user names, history and unrelated entries are never rewritten.
    The explicit mapping is also the reversal recipe for the owner runbook.
    """
    lock=hass.data.setdefault('_fpa_entity_naming_lock',asyncio.Lock())
    async with lock_wait(hass,'naming_lock',lock):
        registry = er.async_get(hass)
        store=Store(hass,1,'fuel_prices_atlas.entity_names_v1',private=True,atomic_writes=True)
        with phase(hass,'naming_audit_load'):
            history=await store.async_load() or {}
        if type(history) is not dict:raise ValueError('entity_mapping_requires_review')
        changes=[]
        for record in tuple(er.async_entries_for_config_entry(registry, entry.entry_id)):
            if record.domain != 'sensor' or record.platform != DOMAIN:
                continue
            mapping = generated_mapping(record)
            if mapping is None:
                continue
            old, new = mapping
            if record.entity_id == old and registry.async_get(new) is None:
                changes.append((old,new))
                history.setdefault(entry.entry_id,{})[record.unique_id]=dict(old=old,new=new)
        if changes:
            # Retain the exact inverse mapping before HA's registry transition.
            with phase(hass,'naming_audit_write'):
                await store.async_save(history)
                note('commit_returned')
            with phase(hass,'naming_audit_readback'):
                confirmed=await store.async_load()==history
                note('readback_confirmed' if confirmed else 'readback_unconfirmed')
            if not confirmed:
                raise ValueError('entity_mapping_commit_unconfirmed')
            for old,new in changes:
                record=registry.async_get(old)
                if record and record.platform==DOMAIN and record.config_entry_id==entry.entry_id and registry.async_get(new) is None:
                    with phase(hass,'naming_apply'):
                        registry.async_update_entity(old,new_entity_id=new)
                        note('registry_apply_returned')


async def mapping(hass):
    store=Store(hass,1,'fuel_prices_atlas.entity_names_v1',private=True,atomic_writes=True)
    return await store.async_load() or {}

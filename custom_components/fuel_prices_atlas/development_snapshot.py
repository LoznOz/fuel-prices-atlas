"""Explicit offline data slot in the single FPA integration; no provider polling."""
from datetime import timedelta
import logging
import voluptuous as vol
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator
from homeassistant.util import dt as dt_util
from .const import DOMAIN
from .data import runtime

LOGGER=logging.getLogger(__name__)

async def setup(hass,options,*,entry=None):
    from .core_bridge import snapshot_api
    Settings=snapshot_api().Settings
    state=runtime(hass)
    if (type(options) is not dict or set(options)!={'development_sealed_snapshot','settings'} or
        options['development_sealed_snapshot'] is not True or state.snapshot_factory is None):
        raise ValueError('Development snapshot requires explicit host registration and settings')
    settings=Settings.parse(options['settings'])
    coordinator=DataUpdateCoordinator(hass,LOGGER,name='FPA development sealed snapshot',config_entry=None,
        update_interval=timedelta(seconds=1),always_update=True) if entry is None else DataUpdateCoordinator(
            hass,LOGGER,name='FPA offline sealed snapshot',config_entry=entry,update_interval=timedelta(seconds=1),always_update=True)
    coordinator.settings=settings;coordinator.clock=dt_util.utcnow;coordinator.source=None;coordinator.source_error=None
    async def load_source():
        try:
            coordinator.source=await hass.async_add_executor_job(state.snapshot_factory);coordinator.source_error=None
        except Exception:
            coordinator.source=None;coordinator.source_error='snapshot_or_checkpoint_unavailable'
    await load_source()
    async def update():
        if coordinator.source is None:
            return {'nearest':[],'cheapest':[],'settings':coordinator.settings.public(),
                'diagnostics':{'outcome':coordinator.source_error,'mode':coordinator.settings.mode,
                    'cache_state':'unavailable','current_as_of_cache_state':'unavailable','live_retrieval':False,
                    'provider_requests':0,'temporal_class':'delayed','canonical_prices':0,'eligible_in_radius':0,
                    'physical_jurisdiction':None,'complete':False}}
        return await hass.async_add_executor_job(coordinator.source.view,coordinator.settings,coordinator.clock())
    coordinator.update_method=update
    state.snapshot_coordinator=coordinator
    await coordinator.async_refresh()
    async def configure(call):
        fields=coordinator.settings.public();fields.update(call.data)
        changed=Settings.parse(fields)
        coordinator.settings=changed
        for entry in hass.config_entries.async_entries(DOMAIN):
            if entry.data.get('kind')=='owner':
                hass.config_entries.async_update_entry(entry,options={**entry.options,'development_snapshot':changed.public()})
        await coordinator.async_refresh()
    async def reload_source(call):
        await load_source();await coordinator.async_refresh()
    # Local clock reevaluation, not source polling. Reload is explicit and offline.
    hass.services.async_register(DOMAIN,'configure_development_snapshot',configure,
        schema=vol.Schema({vol.Optional(k):object for k in Settings.__dataclass_fields__}))
    hass.services.async_register(DOMAIN,'reload_development_snapshot',reload_source,schema=vol.Schema({}))
    from .development_view import register
    if not state.snapshot_views_registered:
        register(hass);state.snapshot_views_registered=True

async def restore_options(hass,entry):
    from .core_bridge import snapshot_api
    Settings=snapshot_api().Settings
    coordinator=runtime(hass).snapshot_coordinator
    saved=entry.options.get('development_snapshot')
    if saved is not None:coordinator.settings=Settings.parse(dict(saved))
    await coordinator.async_refresh()

async def stop(hass):
    state=runtime(hass);c=state.snapshot_coordinator
    if c is not None:
        await c.async_shutdown();c.source=None;c.source_error='integration_unloaded'
        c.async_set_updated_data({'nearest':[],'cheapest':[],'settings':c.settings.public(),
            'diagnostics':{'mode':c.settings.mode,'outcome':'integration_unloaded','cache_state':'unavailable',
                'current_as_of_cache_state':'unavailable','canonical_prices':0,'eligible_in_radius':0,
                'temporal_class':'delayed','provider_requests':0,'live_retrieval':False}})
    state.snapshot_factory=None
    for name in ('configure_development_snapshot','reload_development_snapshot'):hass.services.async_remove(DOMAIN,name)

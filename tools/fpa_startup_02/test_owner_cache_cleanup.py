"""Authored unit state for Core's unload callbacks; native Core is separate."""
from types import SimpleNamespace
from datetime import UTC,datetime
import pytest
from custom_components.fuel_prices_atlas import nsw_consumer as nsw,fuelcheck_consumer as family,multi_consumer

@pytest.mark.asyncio
@pytest.mark.parametrize('module',[nsw,family],ids=['nsw','family'])
@pytest.mark.parametrize('replacement',[False,True],ids=['owned','new-generation'])
async def test_owner_cache_is_revoked_by_failed_setup_callbacks(monkeypatch,module,replacement):
    callbacks=[]
    entry=SimpleNamespace(options={module.OPTION:{'version':2 if module is nsw else 1,'enabled':True}},
        async_on_unload=callbacks.append)
    async def executor(fn,*args):return fn(*args)
    hass=SimpleNamespace(data={module.REGISTERED:True},async_add_executor_job=executor)
    hass.data[module.FACTORY]=lambda:family.Source(()) if module is family else object()
    monkeypatch.setattr(module,'Cache',lambda data,*,enabled,names:SimpleNamespace(enabled=enabled))
    monkeypatch.setattr(multi_consumer,'wrap',lambda hass,entry,cache:cache)
    await module.setup(hass,entry)
    owned=hass.data[module.DATA];new=SimpleNamespace(enabled=True)
    if replacement:hass.data[module.DATA]=new
    # Core runs these callbacks even when setup was cancelled before LOADED.
    for callback in reversed(callbacks):callback()
    assert owned.enabled is False
    if replacement:assert hass.data[module.DATA] is new and new.enabled
    else:assert module.DATA not in hass.data

@pytest.mark.asyncio
async def test_family_cleanup_tracks_refresh_replacement_and_prevents_late_publication(monkeypatch):
    from homeassistant.helpers import event,dispatcher
    callbacks=[];timers=[];ticks=[]
    class Scheduler:
        def __init__(self):
            self.datasets={};self.status={};self.session=SimpleNamespace(enabled=True,pause_reason=None)
        async def tick(self,**kwargs):ticks.append('synthetic tick')
        def checkpoint(self):return {}
    scheduler=Scheduler();source=family.Source((),scheduler,lambda value:None)
    entry=SimpleNamespace(options={family.OPTION:{'version':1,'enabled':True}},async_on_unload=callbacks.append)
    async def executor(fn,*args):return fn(*args)
    hass=SimpleNamespace(data={family.REGISTERED:True,family.FACTORY:lambda:source},async_add_executor_job=executor)
    monkeypatch.setattr(family,'core_module',lambda name:SimpleNamespace(FullScheduler=Scheduler))
    monkeypatch.setattr(family,'Cache',lambda data,*,enabled,names:SimpleNamespace(enabled=enabled))
    monkeypatch.setattr(multi_consumer,'wrap',lambda hass,entry,cache:cache)
    monkeypatch.setattr(event,'async_track_time_interval',lambda hass,callback,interval:timers.append(callback) or (lambda:None))
    monkeypatch.setattr(dispatcher,'async_dispatcher_send',lambda *args:None)
    await family.setup(hass,entry);initial=hass.data[family.DATA]
    await timers[0](datetime.now(UTC));replacement=hass.data[family.DATA]
    assert replacement is not initial and replacement.enabled
    for callback in reversed(callbacks):callback()
    assert not replacement.enabled and family.DATA not in hass.data
    await timers[0](datetime.now(UTC))
    assert ticks==['synthetic tick'] and family.DATA not in hass.data

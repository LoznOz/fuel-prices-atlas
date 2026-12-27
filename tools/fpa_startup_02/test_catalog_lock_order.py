"""Catalog and native diagnostics must not invert the routine/row locks."""
import asyncio
import threading
from types import SimpleNamespace

import pytest

from custom_components.fuel_prices_atlas.local_installation import KEY
from custom_components.fuel_prices_atlas.multi_consumer import Cache
from custom_components.fuel_prices_atlas.routine_runtime import Host, View
from custom_components.fuel_prices_atlas.status_projection import Broker
from custom_components.fuel_prices_atlas.price_measurement import AU_BASIS


@pytest.mark.asyncio
@pytest.mark.parametrize('path', ['status', 'diagnostics'])
async def test_populated_catalog_and_diagnostics_do_not_deadlock_with_wa(path, monkeypatch):
    row_held, status_holds_io, blocked = threading.Event(), threading.Event(), threading.Event()

    class BoundedLock:
        def __init__(self): self.lock = threading.RLock()
        def acquire(self):
            if not self.lock.acquire(timeout=2):
                blocked.set()
                raise TimeoutError('synthetic lock-order witness')
            return True
        def release(self): self.lock.release()
        def __enter__(self): self.acquire(); return self
        def __exit__(self, *_): self.release()

    class ScheduledCache(Cache):
        def _build_rows(self, datasets, snapshots):
            if threading.current_thread().name == 'catalog':
                row_held.set()
                assert status_holds_io.wait(4)
            return super()._build_rows(datasets, snapshots)
        def source_status(self, now, viewer):
            status_holds_io.set()
            return {'count': len(self._rows())}
        def domain_status(self, now, viewer_id=None):
            status_holds_io.set()
            self._rows()
            return {}

    routine = Host.__new__(Host)
    routine._io_lock = BoundedLock()
    routine.hass = SimpleNamespace(data={KEY: SimpleNamespace(options={})})
    routine.snapshots = {}
    routine.stores = {'WA': object()}
    routine.cached_states = {'WA': {'cycles': [], 'hold': None, 'pending': {}, 'cache': None}}
    routine.errors = {}; routine.refreshing = {}; routine.wa_engine = None
    routine.running = False; routine.acquisition_owners = {}
    routine.generations = {}; routine.paused = set(); routine.entries = lambda: []
    routine.diagnostics = lambda: {}
    routine.options = lambda provider: {'enabled': False}
    legacy = SimpleNamespace(snapshots={'VIC': SimpleNamespace(provider='VIC', rows=())},
                             states={}, options={}, compliance_options={})
    cache = ScheduledCache.__new__(ScheduledCache)
    cache.family = SimpleNamespace(datasets={}, enabled=True); cache.host = View(routine, legacy)
    cache._row_cache = {'lock': threading.RLock(), 'key': None, 'rows': None, 'sources': None}
    cache._family_metadata = {}
    failures = []
    def catalog():
        try: cache._rows()
        except Exception as error: failures.append(error)
    thread = threading.Thread(target=catalog, name='catalog', daemon=True)
    thread.start()
    assert await asyncio.to_thread(row_held.wait, 4)
    hass = SimpleNamespace(data=routine.hass.data, async_add_executor_job=asyncio.to_thread,
                           async_create_task=asyncio.create_task)
    if path == 'status':
        result = await asyncio.wait_for(Broker(hass, cache).evaluate('synthetic-owner', True), 8)
        assert result == {'count': 0}
    else:
        from custom_components.fuel_prices_atlas import data, diagnostics, fuelcheck_consumer, routine_policy
        hass.data[fuelcheck_consumer.DATA] = cache
        hass.data[routine_policy.KEY] = routine
        monkeypatch.setattr(data, 'runtime', lambda _: SimpleNamespace(definition=lambda service: None))
        result = await asyncio.wait_for(diagnostics.async_get_config_entry_diagnostics(
            hass, SimpleNamespace(data={'kind': 'provider', 'service': 'wa_fuelwatch'}, options={})), 8)
        assert result['diagnostics_provider_requests'] == 0
    await asyncio.to_thread(thread.join, 3)
    assert not thread.is_alive() and not blocked.is_set() and not failures


def test_row_generation_rechecks_store_authority_without_holding_row_lock(monkeypatch):
    from custom_components.fuel_prices_atlas import price_quality
    monkeypatch.setattr(price_quality, 'flags', lambda rows: {})
    class ControlledCache(Cache):
        def compliance_reason(self, provider, action='display', viewer_id=None):
            assert not self._row_cache['lock']._is_owned()
            return denied.get(provider)
    row = SimpleNamespace(basis=AU_BASIS, kind='synthetic')
    denied = {'VIC': None, 'QLD': None}
    cache = ControlledCache.__new__(ControlledCache)
    cache.family = SimpleNamespace(datasets={})
    cache.host = SimpleNamespace(snapshots={'VIC': SimpleNamespace(provider='VIC', rows=(row,))})
    cache._row_cache = {'lock': threading.RLock(), 'key': None, 'rows': None, 'sources': None}
    cache._family_metadata = {}
    assert cache._rows() == (row,)
    denied['VIC'] = 'use_not_cleared'
    assert cache._rows() == ()
    denied['VIC'] = None
    assert cache._rows() == (row,)
    # A mismatched dictionary key cannot bypass the snapshot provider's policy.
    cache.host.snapshots = {'QLD': SimpleNamespace(provider='VIC', rows=(row,))}
    denied['VIC'] = 'use_not_cleared'
    assert cache._rows() == ()


@pytest.mark.asyncio
async def test_cached_search_rows_do_not_wait_for_routine_maintenance_lock(monkeypatch):
    from custom_components.fuel_prices_atlas import price_quality
    monkeypatch.setattr(price_quality,'flags',lambda rows:{})
    class ControlledCache(Cache):
        def compliance_reason(self,provider,action='display',viewer_id=None):return None
    row=SimpleNamespace(basis=AU_BASIS,kind='synthetic')
    io_lock=threading.RLock();held=threading.Event();release=threading.Event()
    cache=ControlledCache.__new__(ControlledCache)
    cache.family=SimpleNamespace(datasets={})
    cache.host=SimpleNamespace(snapshots={'VIC':SimpleNamespace(provider='VIC',rows=(row,))},
                               routine=SimpleNamespace(_io_lock=io_lock))
    cache._row_cache={'lock':threading.RLock(),'key':None,'rows':None,'sources':None}
    cache._family_metadata={}
    def maintenance():
        with io_lock:held.set();assert release.wait(5)
    thread=threading.Thread(target=maintenance,daemon=True);thread.start()
    try:
        assert await asyncio.to_thread(held.wait,2)
        assert await asyncio.wait_for(asyncio.to_thread(cache._rows),1)==(row,)
        assert thread.is_alive()
    finally:
        release.set();await asyncio.to_thread(thread.join,2)
    assert not thread.is_alive()

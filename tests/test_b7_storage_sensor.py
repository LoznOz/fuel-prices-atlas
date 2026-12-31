"""Synthetic storage sensor coverage and bounded measurement behaviour."""
from types import SimpleNamespace
import asyncio

import pytest

from custom_components.fuel_prices_atlas import storage_sensor


@pytest.mark.parametrize(('coverage', 'amount', 'expected'), [
    ('complete', 123456, 123456), ('complete', 0, 0),
    ('partial', 123456, None), ('complete', None, None),
    ('unavailable', None, None), ('complete', True, None),
])
def test_only_complete_allocated_measurements_are_reported(coverage, amount, expected):
    sensor = storage_sensor.StorageAllocated(SimpleNamespace(), object())
    sensor._measurement = {'coverage': coverage, 'allocated_bytes': amount, 'measured_at': '2027-01-01T00:00:00Z'}
    assert sensor.native_value == expected
    assert sensor.available is (expected is not None)
    assert sensor.extra_state_attributes['coverage'] == coverage
    assert sensor.extra_state_attributes['measurement_time'] == '2027-01-01T00:00:00Z'


@pytest.mark.asyncio
async def test_measurement_yields_between_slices_and_releases_ownership(monkeypatch):
    entry = object(); published = []; steps = []; closed = []
    class Inventory:
        def __init__(self, path): assert path == 'synthetic'
        def step(self):
            steps.append(len(steps))
            return len(steps) == 2
        def result(self): return {'coverage': 'complete', 'allocated_bytes': 4096}
        def close(self): closed.append(True)
    async def io(fn, *args):
        await asyncio.sleep(0)
        return fn(*args)
    host = SimpleNamespace(running=True, owner=entry, drained_io=io)
    hass = SimpleNamespace(data={storage_sensor.KEY: host}, config=SimpleNamespace(path=lambda *_: 'synthetic'))
    sensor = storage_sensor.StorageAllocated(hass, entry)
    monkeypatch.setattr(storage_sensor, 'Inventory', Inventory)
    monkeypatch.setattr(storage_sensor, 'publish', lambda _hass, result: published.append(result))
    await sensor._measure()
    assert steps == [0, 1] and closed == [True]
    assert published == [{'coverage': 'complete', 'allocated_bytes': 4096}]
    assert not host._storage_inventory_active
    # Cancellation must drain the worker before closing the pinned directory.
    import threading
    from types import MethodType
    from custom_components.fuel_prices_atlas import routine_runtime
    entered=threading.Event();release=threading.Event();closed.clear();published.clear()
    class SlowInventory(Inventory):
        def step(self):
            entered.set();assert release.wait(5)
            return False
    async def threaded(fn,*args):return await asyncio.to_thread(fn,*args)
    host.io=threaded
    host.drained_io=MethodType(routine_runtime.Host.drained_io,host)
    monkeypatch.setattr(storage_sensor,'Inventory',SlowInventory)
    task=asyncio.create_task(sensor._measure())
    assert await asyncio.to_thread(entered.wait,2)
    task.cancel();await asyncio.sleep(0)
    assert not task.done() and host._storage_inventory_active and not closed
    release.set()
    with pytest.raises(asyncio.CancelledError):await task
    assert closed==[True] and not host._storage_inventory_active and not published


@pytest.mark.asyncio
async def test_busy_or_replaced_host_cannot_publish(monkeypatch):
    entry = object(); published = []
    host = SimpleNamespace(running=True, owner=entry, _storage_inventory_active=True)
    hass = SimpleNamespace(data={storage_sensor.KEY: host})
    sensor = storage_sensor.StorageAllocated(hass, entry)
    monkeypatch.setattr(storage_sensor, 'publish', lambda *args: published.append(args))
    await sensor._measure()
    assert published == [] and host._storage_inventory_active
    closed=[]
    class Inventory:
        def __init__(self, path): pass
        def step(self): return True
        def close(self): closed.append(True)
    async def io(fn, *args):
        result=fn(*args)
        if getattr(fn, '__name__', '') == 'step':host.owner=object()
        return result
    host._storage_inventory_active=False;host.drained_io=io
    hass.config=SimpleNamespace(path=lambda *_:'synthetic')
    monkeypatch.setattr(storage_sensor, 'Inventory', Inventory)
    await sensor._measure()
    assert published == [] and closed == [True] and not host._storage_inventory_active

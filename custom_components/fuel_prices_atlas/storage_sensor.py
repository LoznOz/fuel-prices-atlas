"""Bounded, non-blocking measurement of known FPA allocated storage."""
import asyncio
from datetime import timedelta

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.const import UnitOfInformation
from homeassistant.core import callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect, async_dispatcher_send
from homeassistant.helpers.entity import EntityCategory
from homeassistant.helpers.event import async_track_time_interval

from .routine_policy import KEY
from .storage_inventory import Inventory

SIGNAL = 'fpa_storage_measurement_updated'
INTERVAL = timedelta(hours=6)


def publish(hass, inventory):
    """Deliver the same completed or partial measurement to the sensor."""
    async_dispatcher_send(hass, SIGNAL, inventory)


class StorageAllocated(SensorEntity):
    _attr_name = 'FPA known storage allocated'
    _attr_unique_id = 'fpa-known-storage-allocated-v1'
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_device_class = SensorDeviceClass.DATA_SIZE
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = UnitOfInformation.BYTES
    _attr_should_poll = False
    _attr_icon = 'mdi:database'

    def __init__(self, hass, entry):
        self._host = hass
        self._entry = entry
        self._measurement = None
        self._task = None
        self._removed = False

    @property
    def native_value(self):
        data = self._measurement or {}
        value = data.get('allocated_bytes')
        return value if data.get('coverage') == 'complete' and type(value) is int and value >= 0 else None

    @property
    def available(self):
        return self.native_value is not None

    @property
    def extra_state_attributes(self):
        data = self._measurement or {}
        return {'measurement_time': data.get('measured_at'), 'coverage': data.get('coverage', 'not measured'),
                'scope': 'Known FPA storage locations; Recorder and backups excluded',
                'measurement_interval_hours': 6}

    async def async_added_to_hass(self):
        await super().async_added_to_hass()
        @callback
        def receive(inventory):
            if self._removed or type(inventory) is not dict:
                return
            self._measurement = inventory
            self.async_write_ha_state()
        @callback
        def schedule(_now=None):
            if self._removed or self._task is not None and not self._task.done():
                return
            self._task = self._host.async_create_task(self._measure())
        self.async_on_remove(async_dispatcher_connect(self._host, SIGNAL, receive))
        self.async_on_remove(async_track_time_interval(self._host, schedule, INTERVAL))
        schedule()

    async def async_will_remove_from_hass(self):
        self._removed = True
        if self._task is not None and not self._task.done():
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        await super().async_will_remove_from_hass()

    async def _measure(self):
        host = self._host.data.get(KEY)
        if host is None or not host.running or host.owner is not self._entry:
            return
        if getattr(host, '_storage_inventory_active', False):
            return
        host._storage_inventory_active = True
        inventory = Inventory(self._host.config.path('.storage'))
        try:
            while not await host.drained_io(inventory.step):
                if self._removed or self._host.data.get(KEY) is not host or not host.running or host.owner is not self._entry:
                    return
                await asyncio.sleep(0)
            if not self._removed and self._host.data.get(KEY) is host and host.running and host.owner is self._entry:
                publish(self._host, inventory.result())
        except (OSError, ValueError):
            if not self._removed and self._host.data.get(KEY) is host and host.running and host.owner is self._entry:
                publish(self._host, {'coverage': 'unavailable', 'allocated_bytes': None, 'measured_at': None})
        finally:
            try:
                await host.drained_io(inventory.close)
            finally:
                host._storage_inventory_active = False

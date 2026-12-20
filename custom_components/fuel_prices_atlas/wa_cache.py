"""Two-slot private operational cache with a committed journal pointer."""
from .startup_observer import observed, phase, note, lock_wait, run_executor
from base64 import b64decode, b64encode

from homeassistant.helpers.storage import Store

from .const import DOMAIN
from . import provider_snapshots as snapshots


TYPE = 'WA.Operational.v1'

def encode_generation(documents):
    return {'documents': [doc.envelope.public() for doc in documents],
            'bodies': [b64encode(doc.body).decode('ascii') for doc in documents]}


def decode_generation(value, pointer):
    if (type(value) is not dict or set(value) != {'documents', 'bodies'}
            or value['documents'] != pointer['documents'] or type(value['bodies']) is not list
            or len(value['bodies']) != len(pointer['documents'])):
        raise ValueError('wa_cache_generation_missing')
    return tuple(snapshots.Document(b64decode(raw, validate=True), snapshots.Envelope.restore(ref))
                 for raw, ref in zip(value['bodies'], value['documents'], strict=True))


class Cache:
    def __init__(self, hass, connection):
        self.hass = hass
        self.connection = connection

    def store(self, slot):
        return Store(self.hass, 1, f'{DOMAIN}.wa_cache_{self.connection}_{slot}',
                     private=True, atomic_writes=True)

    async def stage(self, previous, documents, *, guard):
        def check():
            try:allowed=guard() is True
            except Exception:allowed=False
            if not allowed:raise ValueError('wa_cache_authority_changed')
        check()
        active = previous.get('slot') if previous and previous.get('type') == TYPE else None
        slot = 1 if active == 0 else 0
        value = await self.hass.async_add_executor_job(encode_generation,documents)
        check()
        await self.store(slot).async_save(value)
        check()
        if await self.store(slot).async_load() != value:
            raise ValueError('wa_cache_write_not_confirmed')
        check()
        return {'type': TYPE, 'slot': slot, 'documents': value['documents']}

    @observed('wa_cache_restore')
    async def restore(self, pointer):
        slot = pointer.get('slot')
        if type(slot) is not int or slot not in (0, 1):
            raise ValueError('wa_cache_pointer_invalid')
        value = await self.store(slot).async_load()
        return await run_executor(self.hass,'wa_cache_decode',decode_generation,value,pointer)

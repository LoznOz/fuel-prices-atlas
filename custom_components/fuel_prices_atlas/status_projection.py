"""Bounded, viewer-isolated, single-flight read-only status work in HA's executor.

This presentation cache has no dispatch authority and never reads a journal.
Completed results live for at most one second; source/options changes invalidate
them immediately. One worker per consumer runs even across distinct viewers.
"""
import asyncio,time
from collections import OrderedDict
from copy import deepcopy
from datetime import UTC,datetime
from functools import partial

KEY='_fpa_status_projection_v1'
MAX_VIEWERS=16
TTL=1.0

def signature(cache):
    from . import provider_compliance as compliance
    host=getattr(cache,'host',None);routine=getattr(host,'routine',None)
    hass=getattr(cache,'hass',None) or getattr(host,'hass',None)
    context=getattr(hass,'data',None)
    policies=compliance.REGISTRY.get('legacy_use_policies')
    providers=tuple(sorted(policies)) if type(policies) is dict else ()
    policy=(type(policies) is dict,tuple((p,compliance.legacy_use_reason(p,'store',context),
        compliance.legacy_use_reason(p,'display',context)) for p in providers))
    if routine is None:return (bool(getattr(cache,'enabled',False)),policy)
    return (bool(cache.enabled),policy,routine.running,
        tuple((p,id(s),id(routine.snapshots.get(p))) for p,s in routine.cached_states.items()),
        tuple(sorted(routine.errors.items())),tuple(sorted(routine.refreshing.items())),
        tuple((p,id(task),generation,task.done(),task.cancelling())
              for p,(task,generation) in getattr(routine,'acquisition_owners',{}).items()),
        tuple(sorted(routine.generations.items())),frozenset(routine.paused),
        tuple((id(e),id(e.options)) for e in routine.entries()))

class Broker:
    def __init__(self,hass,cache):
        self.hass=hass;self.cache=cache;self.tasks={};self.results=OrderedDict()
        self.worker=asyncio.Lock();self.jobs=0

    async def evaluate(self,viewer,include_counts):
        async with self.worker:
            self.jobs+=1
            def project():
                host=getattr(self.cache,'host',None);routine=getattr(host,'routine',None)
                def read():
                    now=datetime.now(UTC)
                    if include_counts and hasattr(self.cache,'source_status'):return self.cache.source_status(now,viewer)
                    if viewer is None:return self.cache.domain_status(now)
                    return self.cache.domain_status(now,viewer_id=viewer)
                # All routine publications and journal writes use this lock.
                # It is acquired only by the executor, never by HA's loop.
                if routine is None:return read()
                with routine._io_lock:return read()
            return await self.hass.async_add_executor_job(project)

    async def get(self,viewer,include_counts=False,_retried=False):
        revision=signature(self.cache);key=(viewer,include_counts,revision)
        cached=self.results.get(key)
        if cached is not None and time.monotonic()-cached[0]<TTL:
            self.results.move_to_end(key);return deepcopy(cached[1])
        while key not in self.tasks and len(self.tasks)>=MAX_VIEWERS:
            await asyncio.wait(tuple(self.tasks.values()),return_when=asyncio.FIRST_COMPLETED)
        task=self.tasks.get(key)
        if task is None:
            task=self.hass.async_create_task(self.evaluate(viewer,include_counts));self.tasks[key]=task
            def finished(done):
                self.tasks.pop(key,None)
                if not done.cancelled() and done.exception() is None and revision==signature(self.cache):
                    self.results[key]=(time.monotonic(),done.result());self.results.move_to_end(key)
                    while len(self.results)>MAX_VIEWERS:self.results.popitem(last=False)
            task.add_done_callback(finished)
        # One disconnected HTTP client must not cancel work shared by sensors.
        value=await asyncio.shield(task)
        if revision!=signature(self.cache):
            if _retried:raise ValueError('status_inputs_changed')
            return await self.get(viewer,include_counts,True)
        return deepcopy(value)

async def async_status(hass,cache,viewer_id=None,*,include_counts=False):
    broker=hass.data.get(KEY)
    if broker is None or broker.cache is not cache:
        broker=Broker(hass,cache);hass.data[KEY]=broker
    return await broker.get(viewer_id,include_counts)

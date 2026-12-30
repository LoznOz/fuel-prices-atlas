"""Observational identity/monitor/sensor profiling in registered synthetic storage."""
import argparse
import asyncio
from collections import defaultdict
from copy import deepcopy
from dataclasses import replace
from datetime import timedelta
from functools import wraps
import inspect
import ipaddress
import json
from pathlib import Path
import socket
import sys
import time
from types import SimpleNamespace

ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT));sys.dont_write_bytecode=True
for child in (ROOT/'tools').iterdir():
    if child.is_dir():sys.path.append(str(child))
connect=socket.socket.connect
def offline(self,address):
    if isinstance(address,tuple) and address[0]!='localhost':
        try:allowed=ipaddress.ip_address(address[0]).is_loopback
        except ValueError:allowed=False
        if not allowed:raise OSError('offline benchmark: external network disabled')
    return connect(self,address)
socket.socket.connect=offline

from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr,entity_registry as er
from custom_components.fuel_prices_atlas import identity_registry as r,station_identity as model,monitoring,sensor,routine_policy
from tools.provider_validation.benchmark_identity_registry import measure
from tools.provider_validation.test_identity_continuity import rows,NOW
from tools.provider_validation.test_identity_registry_runtime import Cache,config
from tools.fpa_dev63.test_settings_backup import open_instance
from tools.fpa_vic_01_investigation.test_brand_conflict import documents
from custom_components.fuel_prices_atlas import vic_beta
from tools.housekeeping.synthetic_ha import synthetic_config
from tools.fpa_startup_02.benchmark_support import fresh_leaf,process_metrics

timings=defaultdict(list);originals=[]
def wrap(obj,name,label):
    original=getattr(obj,name);originals.append((obj,name,original))
    if inspect.iscoroutinefunction(original):
        @wraps(original)
        async def call(*a,**kw):
            start=time.perf_counter();cpu=time.process_time()
            try:return await original(*a,**kw)
            finally:timings[label].append(dict(wall=time.perf_counter()-start,cpu=time.process_time()-cpu,cpu_scope='process'))
    else:
        @wraps(original)
        def call(*a,**kw):
            start=time.perf_counter();cpu=time.thread_time()
            try:return original(*a,**kw)
            finally:timings[label].append(dict(wall=time.perf_counter()-start,cpu=time.thread_time()-cpu,cpu_scope='calling thread'))
    setattr(obj,name,call)

for obj,name,label in [(r.Registry,'_prepare','identity_prepare'),(model,'reconcile','identity_model_reconcile'),
    (model,'validate','identity_model_validate'),(r,'checked','identity_packet_validate'),
    (r,'encode','identity_encode'),(r.IdentityStore,'_read_registry','identity_disk_read_decode'),
    (r.Registry,'_write','identity_write_readback'),(r.Registry,'load','identity_load'),
    (r.Registry,'sync','identity_sync'),(monitoring.PriceMonitors,'initialise','monitor_initialise'),
    (monitoring.PriceMonitors,'evaluate','monitor_evaluate'),
    (monitoring.PriceMonitors,'reconcile_favourites','favourite_reconcile'),
    (sensor,'async_setup_entry','sensor_setup')]:wrap(obj,name,label)

def summary():
    return {name:dict(calls=len(samples),wall_total=sum(s['wall'] for s in samples),
                      wall_max=max(s['wall'] for s in samples),cpu_total=sum(s['cpu'] for s in samples),
                      cpu_scope=samples[0]['cpu_scope']) for name,samples in timings.items()}

async def metadata(root,count):
    with synthetic_config(root) as private:
        hass=HomeAssistant(str(private))
        try:
            template=vic_beta.admit(documents(1)).rows[0]
            generated=[replace(template,station_code=f'SYNTHETIC-{n}',station_name=f'Authored station {n}') for n in range(count)]
            registry=r.Registry(hass,'a'*32);await registry.load();cache=Cache(registry,'VIC',generated);cache.hass=hass
            cfg=config([generated[0]])
            state,index=await hass.async_add_executor_job(registry._prepare,cache,cfg,{})
            results=[]
            for events in (0,min(count,128),min(count,1024)):
                registry.state=deepcopy(state)
                metadata=[dict(awareness=True,station_id=f'SYNTHETIC-{i}',previous_name='Previous',
                    current_name=f'Authored station {i}',previous_brand=None,current_brand='Authored',
                    detected_at=NOW.isoformat()) for i in range(events)]
                hass.data[routine_policy.KEY]=SimpleNamespace(stores={},cached_states={'VIC':{'cache':{'station_metadata':metadata}}})
                start=time.perf_counter();cpu=time.process_time()
                current,_=await hass.async_add_executor_job(registry._prepare,cache,cfg,{})
                results.append(dict(kind='metadata_awareness',events=events,wall=time.perf_counter()-start,cpu=time.process_time()-cpu))
                assert len(current['records'])==count
            hass.data.pop(routine_policy.KEY)
            claims=list(state['records'].values())[:5]
            for matched in (True,False):
                registry.state=deepcopy(state)
                pending_cfg=deepcopy(cfg);pending_cfg['favourites']=[]
                for i,record in enumerate(claims):
                    claim=deepcopy(record)
                    claim['uid']=f'{i+1:064x}'
                    if not matched:claim['source']='0'*64
                    identity=['VIC','fpa.identity.v1',claim['uid'],'U91','u91']
                    pending_cfg['favourites'].append(dict(id=f'claim{i}',name='Imported',identity=identity,retention_days=28))
                    registry.state['pending_import'][f'claim{i}']=dict(alias=model.alias(identity),source_scope='b'*32,claim=claim)
                model.validate(registry.state)
                start=time.perf_counter();cpu=time.process_time()
                current,_=await hass.async_add_executor_job(registry._prepare,cache,pending_cfg,{})
                results.append(dict(kind='pending_import',claims=len(claims),matched=matched,remaining=len(current['pending_import']),
                                    wall=time.perf_counter()-start,cpu=time.process_time()-cpu))
                assert len(current['pending_import'])==(0 if matched else len(claims))
            return dict(stations=count,cases=results,limitation='cloned authored VIC row metadata; tests identity processing only, not new source admission')
        finally:await hass.async_stop()

async def monitors(root,count,history):
    with synthetic_config(root) as private:
        hass,monitor=await open_instance(private,seed=True)
        try:
            registry=r.Registry(hass,monitor.entry.data['resource_id']);await registry.load()
            template=rows('QLD')[0]
            generated=[replace(template,station_code=str(n),station_name=f'Authored {n}') for n in range(count)]
            class Projected(Cache):
                @property
                def registry(self):return getattr(self,'identity_registry',self._registry)
                @registry.setter
                def registry(self,value):self._registry=value
                def compliance_reason(self,*a,**kw):return None
            cache=Projected(registry,'QLD',generated);cache.hass=hass;hass.data[monitoring.DATA]=cache
            cfg=config([generated[0]])
            cfg['history']['F']=[dict(at=(NOW-timedelta(minutes=history-i)).isoformat(),price='1.699',
                source_time=None,temporal_class='current',kind='price') for i in range(history)]
            await monitor.persist(cfg)
            delays=[];running=True
            async def heartbeat():
                while running:
                    start=time.perf_counter();await asyncio.sleep(.01);delays.append(max(0,time.perf_counter()-start-.01))
            pulse=asyncio.create_task(heartbeat())
            before=process_metrics();start=time.perf_counter();await monitor.initialise();initialise=time.perf_counter()-start
            assert monitor.identity_registry.status=='ready' and isinstance(monitor.data,dict)
            assert monitor.config['favourites']==cfg['favourites']
            identity_state=deepcopy(monitor.identity_registry.state)
            start=time.perf_counter();await monitor.async_refresh();warm=time.perf_counter()-start
            dr.async_setup(hass);await dr.async_load(hass);await er.async_load(hass)
            added=[];start=time.perf_counter();await sensor.async_setup_entry(hass,monitor.entry,lambda entities,**kw:added.extend(entities))
            sensor_elapsed=time.perf_counter()-start
            await monitor.async_shutdown()
            restarted=monitoring.PriceMonitors(hass,monitor.entry,monitor.owner_id)
            start=time.perf_counter();await restarted.initialise();restart=time.perf_counter()-start
            assert restarted.identity_registry.status=='ready' and isinstance(restarted.data,dict)
            assert restarted.config['favourites']==cfg['favourites']
            assert restarted.identity_registry.state==identity_state
            await restarted.async_shutdown();running=False;await pulse
            assert delays, 'Synthetic HA event loop did not make progress during startup/restart'
            return dict(stations=count,history_points=history,initialise=initialise,warm_refresh=warm,
                        restart_to_ready_seconds=restart,heartbeat_samples=len(delays),
                        max_observed_loop_delay_seconds=max(delays),sensor_setup=sensor_elapsed,
                        entity_factory_additions=len(added),memory_before=before,memory_after=process_metrics(),
                        limitation='real HA Store and coordinator with authored projected-cache seam; entity factory callback excludes native platform registration/Recorder')
        finally:await hass.async_stop()

async def main(base,counts):
    results=[]
    for count in counts:
        timings.clear();before=process_metrics()
        existing=await measure(base,count)
        meta=await metadata(base,count)
        monitor=await monitors(base,count,min(2048,count))
        results.append(dict(count=count,registry_lifecycle=existing,metadata=meta,monitor=monitor,
                            suboperations=summary(),process_before=before,process_after=process_metrics()))
    return results

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--scratch',type=Path,required=True)
    parser.add_argument('--counts',type=int,nargs='+',default=[512,4096]);args=parser.parse_args()
    base=fresh_leaf(args.scratch,'identity-profile')
    try:result=asyncio.run(main(base,args.counts))
    finally:
        for obj,name,original in reversed(originals):setattr(obj,name,original)
    print(json.dumps(dict(scope='Windows disposable Core 2026.10.4; observational wrappers only, nested timings overlap; no identity algorithm changes',results=result),indent=2))

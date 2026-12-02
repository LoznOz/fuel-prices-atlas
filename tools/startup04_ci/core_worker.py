"""Real disposable Core lifecycle. No HA facade, platform callback or Store mock.

Invoked only by the Linux namespace coordinator. Provider-cohort restoration is
a separate required coverage item: monitor-state restart alone cannot satisfy it.
"""
import argparse
import asyncio
from hashlib import sha256
import json
import logging
import os
from pathlib import Path
import resource
import shutil
import sys
import time
import traceback
from functools import wraps
from threading import Event
from types import MappingProxyType

HERE=Path(__file__).resolve().parent;sys.path.insert(0,str(HERE))

def metrics():
    io={k:int(v) for k,v in (line.split(':',1) for line in Path('/proc/self/io').read_text().splitlines())}
    status={k:v.strip() for k,v in (line.split(':',1) for line in Path('/proc/self/status').read_text().splitlines() if ':' in line)}
    return {'process_cpu_seconds':time.process_time(),'peak_rss_bytes':resource.getrusage(resource.RUSAGE_SELF).ru_maxrss*1024,
        'rss_bytes':int(status['VmRSS'].split()[0])*1024,'kernel_io':io}

def code_copy(root,config):
    source=root/'custom_components';target=config/'custom_components'
    expected={p.relative_to(source).as_posix():sha256(p.read_bytes()).hexdigest()
        for p in source.rglob('*') if p.is_file() and '__pycache__' not in p.parts}
    assert all(not p.is_symlink() and not p.is_junction() for p in source.rglob('*'))
    if not target.exists():shutil.copytree(source,target)
    actual={p.relative_to(target).as_posix():sha256(p.read_bytes()).hexdigest()
        for p in target.rglob('*') if p.is_file() and '__pycache__' not in p.parts}
    assert actual==expected

async def exercise(args):
    from homeassistant.bootstrap import async_from_config_dict
    from homeassistant.config_entries import ConfigEntry,ConfigEntryState,OperationNotAllowed
    from homeassistant.core import HomeAssistant
    from homeassistant.loader import async_setup as setup_loader
    from homeassistant.helpers import entity_registry as er
    import homeassistant.const as core_const
    assert core_const.__version__=='2026.11.3'
    home=args.home.resolve();assert home.parent==Path('/var/lib') and home.name.startswith('fpa-startup04-')
    config=home/'core-config'
    if not config.exists():config.mkdir(mode=0o700)
    code_copy(args.root,config)
    sys.path.insert(0,str(config))
    profile=json.loads((home/'fixture-profile.json').read_text())
    assert profile['purpose']=='SYNTHETIC CI ONLY'
    storage=config/'.storage';storage.mkdir(mode=0o700,exist_ok=True)
    hass=HomeAssistant(str(config));hass.config.skip_pip=True
    setup_loader(hass)
    gaps=[];running=True
    async def pulse():
        previous=time.perf_counter()
        while running:
            await asyncio.sleep(.01);now=time.perf_counter();gaps.append(now-previous);previous=now
    heartbeat=asyncio.create_task(pulse());before=metrics();started=time.perf_counter()
    try:
        # Only explicitly selected components; no default_config discovery/cloud.
        value=await async_from_config_dict({'homeassistant':{'name':'SYNTHETIC CI','latitude':-33.8732,
            'longitude':151.2065,'elevation':0,'unit_system':'metric','time_zone':'Australia/Sydney'},
            'http':{'server_host':'127.0.0.1','server_port':args.http_port},
            'fuel_prices_atlas':{'local_installation':profile['local_installation']}},hass)
        assert value is hass
        assert 'fuel_prices_atlas' in hass.config.components
        from custom_components.fuel_prices_atlas.const import LOCATION_TYPE
        entries=hass.config_entries.async_entries('fuel_prices_atlas')
        if not entries:
            entry=ConfigEntry(version=1,minor_version=1,domain='fuel_prices_atlas',title='SYNTHETIC FPA',
                data={'schema_version':1,'kind':'owner','resource_id':'a'*32},options={'radius_km':5},source='user',
                unique_id='a'*32,entry_id='b'*32,discovery_keys=MappingProxyType({}),
                subentries_data=[{'subentry_type':LOCATION_TYPE,'title':'SYNTHETIC place','unique_id':'c'*32,
                    'data':{'schema_version':1,'resource_id':'c'*32,'name':'SYNTHETIC place',
                        'latitude':-33.8732,'longitude':151.2065,'radius_km':5,'emit_status':True}}])
            await hass.config_entries.async_add(entry)
        else:
            entry,=[e for e in entries if e.data.get('kind')=='owner']
            if entry.state is not ConfigEntryState.LOADED:assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_start()
        await hass.async_block_till_done();assert entry.state is ConfigEntryState.LOADED
        assert all(e.state is ConfigEntryState.LOADED for e in hass.config_entries.async_entries('fuel_prices_atlas'))
        from custom_components.fuel_prices_atlas import routine_policy
        routine=hass.data[routine_policy.KEY]
        assert len(routine.snapshots['VIC'].rows)==profile['expected']['accepted_rows']
        restored_state=await hass.async_add_executor_job(routine.stores['VIC'].state)
        charged=await hass.async_add_executor_job(routine.stores['VIC'].charges)
        assert len(charged)==profile['expected']['charged_attempts']
        assert len(restored_state['events'])>=profile['expected']['journal_events']
        from custom_components.fuel_prices_atlas.startup_observer import observer as get_observer
        observer=get_observer(hass);assert observer is not None
        diagnostic=observer.snapshot()
        assert diagnostic['acquisition_dispatches_observed']==0
        registry=er.async_get(hass)
        registered=[r for r in registry.entities.values() if r.config_entry_id==entry.entry_id and r.platform=='fuel_prices_atlas']
        assert registered and any(hass.states.get(r.entity_id) is not None for r in registered)
        from custom_components.fuel_prices_atlas import monitoring
        monitor=hass.data[monitoring.KEY]
        # Real HA Store write/read is populated state even without provider prices.
        await monitor.store().async_save(monitor.config)
        assert await monitor.store().async_load()==monitor.config
        stable_ids={(r.entity_id,r.unique_id) for r in registered}
        cancellation_proven=False
        if args.mode=='reload':
            for _ in range(3):
                assert await hass.config_entries.async_reload(entry.entry_id)
                await hass.async_block_till_done()
                after={(r.entity_id,r.unique_id) for r in registry.entities.values() if r.config_entry_id==entry.entry_id}
                assert stable_ids<=after and entry.state is ConfigEntryState.LOADED
        if args.mode=='cancel':
            entered=Event();release=Event();finished=Event();original=hass.async_add_executor_job
            async def observed(function,*values):
                if getattr(function,'__name__','')=='validate' and getattr(function,'__module__','').endswith('monitor_model'):
                    @wraps(function)
                    def delayed():
                        entered.set()
                        try:
                            if not release.wait(10):raise TimeoutError('synthetic validation barrier')
                            return function(*values)
                        finally:finished.set()
                    return await original(delayed)
                return await original(function,*values)
            hass.async_add_executor_job=observed
            reload_task=asyncio.create_task(hass.config_entries.async_reload(entry.entry_id))
            try:
                async with asyncio.timeout(10):
                    while not entered.is_set():await asyncio.sleep(.001)
                # Real options/update listener and Core unload overlap the real
                # executor operation. Only the test barrier is injected.
                hass.config_entries.async_update_entry(entry,options={**entry.options,'radius_km':6})
                unload_task=asyncio.create_task(hass.config_entries.async_unload(entry.entry_id))
                reload_task.cancel();release.set()
                outcomes=await asyncio.gather(reload_task,unload_task,return_exceptions=True)
                assert isinstance(outcomes[0],asyncio.CancelledError)
                assert outcomes[1] is True or isinstance(outcomes[1],OperationNotAllowed)
                async with asyncio.timeout(10):
                    while not finished.is_set():await asyncio.sleep(.001)
                await hass.async_block_till_done()
                # Core intentionally rejects unload in SETUP_IN_PROGRESS and
                # marks cancelled setup SETUP_ERROR. Retry the owner's unload
                # only after that known transition; never force state fields.
                if entry.state is ConfigEntryState.SETUP_ERROR:
                    assert await hass.config_entries.async_unload(entry.entry_id)
                assert entry.state is ConfigEntryState.NOT_LOADED
                assert len([e for e in hass.config_entries.async_entries('fuel_prices_atlas') if e.data.get('kind')=='owner'])==1
                cancellation_proven=True
            finally:
                release.set();hass.async_add_executor_job=original
        if entry.state is ConfigEntryState.LOADED:assert await hass.config_entries.async_unload(entry.entry_id)
        await hass.async_block_till_done();assert entry.state is ConfigEntryState.NOT_LOADED
        for entity_id,unique_id in stable_ids:
            state=hass.states.get(entity_id)
            # Core retains registered identities as unavailable placeholders.
            assert state is None or (state.state==core_const.STATE_UNAVAILABLE and
                state.attributes.get(core_const.EntityStateAttribute.RESTORED) is True)
            assert registry.async_get(entity_id).unique_id==unique_id
        current=hass.data.get(monitoring.KEY)
        assert current is None or current._closed
        from custom_components.fuel_prices_atlas.nsw_consumer import DATA as NSW_CACHE
        from custom_components.fuel_prices_atlas.fuelcheck_consumer import DATA as FAMILY_CACHE
        for key in (NSW_CACHE,FAMILY_CACHE):
            cache=hass.data.get(key)
            assert cache is None or not cache.enabled
        for provider_entry in hass.config_entries.async_entries('fuel_prices_atlas'):
            if provider_entry is not entry:
                assert await hass.config_entries.async_unload(provider_entry.entry_id)
                assert provider_entry.state is ConfigEntryState.NOT_LOADED
        await hass.async_block_till_done()
        assert routine.owner is None and not routine.running and routine.cancel is None and not routine.clients
        persisted=storage/monitor.store_key
        before_closed=sha256(persisted.read_bytes()).hexdigest()
        await asyncio.sleep(.05);await hass.async_block_till_done()
        assert sha256(persisted.read_bytes()).hexdigest()==before_closed
        # Check the entire lifecycle, including a fresh observer after reload.
        current_observer=get_observer(hass)
        observed={id(item):item for item in (observer,current_observer) if item is not None}
        dispatches=sum(item.snapshot()['acquisition_dispatches_observed'] for item in observed.values())
        assert dispatches==0
        # A mode label never proves cancellation/concurrency coverage. The
        # coordinator requires separate active-operation tests and their facts.
        after=metrics()
        return {'status':'PASS','scope':'actual component/config-entry/entity/monitor-Store lifecycle',
            'mode':args.mode,'reload_cycles':3 if args.mode=='reload' else 0,
            'registered_entities':len(registered),'elapsed_seconds':time.perf_counter()-started,
            'before':before,'after':after,'heartbeat_max_seconds':max(gaps,default=0),
            'startup_timings':hass.data.get('_fpa_measured_timings',{}),
            'operation_metrics':[{k:event[k] for k in ('operation','outcome','elapsed_seconds','queue_seconds',
                'worker_seconds','worker_cpu_seconds','lock_wait_seconds') if k in event}
                for event in diagnostic['recent']],
            'instrumented_acquisition_dispatches':dispatches,
            'provider_cohort_restored':True,'active_restore_cancellation_proven':cancellation_proven,
            'acquisition_configuration':'synthetic disabled VIC; isolated namespace; external sockets denied'}
    finally:
        running=False;await heartbeat;await hass.async_stop()

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--root',type=Path,required=True)
    parser.add_argument('--home',type=Path,required=True);parser.add_argument('--mode',choices=['boot','restart','reload','cancel'],required=True)
    args=parser.parse_args();assert sys.platform=='linux' and os.geteuid()!=0
    from core_prerequisites import warm_processor,loopback_port
    warm_processor()
    from native_guard import install
    install(args.home)
    args.http_port=loopback_port()
    from core_diagnostics import CoreDiagnostics
    diagnostics=CoreDiagnostics();logging.getLogger().addHandler(diagnostics)
    try:result=asyncio.run(exercise(args))
    except BaseException as error:
        # Code coordinates only: never exception values, config or local data.
        for frame in traceback.extract_tb(error.__traceback__)[-8:]:
            print(f'File "{Path(frame.filename).name}", line {frame.lineno}',file=sys.stderr)
        result={'status':'FAIL','scope':'actual Core worker','mode':args.mode,'exception':type(error).__name__,
            'core_errors':diagnostics.snapshot()}
    else:result['core_diagnostics']=diagnostics.snapshot()
    finally:logging.getLogger().removeHandler(diagnostics)
    print(json.dumps(result,sort_keys=True));return 0 if result['status']=='PASS' else 1

if __name__=='__main__':raise SystemExit(main())

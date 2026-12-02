"""Offline generated registry benchmarks. No provider bodies, credentials or network."""
import asyncio,json,time,tracemalloc,gc
from dataclasses import replace
from pathlib import Path
from datetime import timedelta
from homeassistant.core import HomeAssistant
from custom_components.fuel_prices_atlas.identity_registry import Registry,encode
from custom_components.fuel_prices_atlas import monitor_model
from tools.provider_validation.test_identity_continuity import rows,NOW
from tools.provider_validation.test_identity_registry_runtime import Cache,config
from tools.housekeeping.synthetic_ha import synthetic_config

async def measure(root,count):
    with synthetic_config(root) as private:
        hass=HomeAssistant(str(private))
        try:
            template=rows('QLD')[0]
            generated=[replace(template,station_code=str(n),station_name='Authored station '+str(n),source_address='Authored address '+str(n),
                identity_metadata={**template.identity_metadata,'point':[str(-27.5+n/100000), '153.0']}) for n in range(count)]
            reg=Registry(hass,'b'*32);start=time.perf_counter();await reg.load();empty_start=time.perf_counter()-start
            value=config([generated[0]]);cache=Cache(reg,'QLD',generated)
            lag=[]
            async def heartbeat():
                while True:
                    before=time.perf_counter();await asyncio.sleep(.01);lag.append(max(0,time.perf_counter()-before-.01))
            pulse=asyncio.create_task(heartbeat())
            tracemalloc.start();cpu=time.process_time();start=time.perf_counter();await reg.sync(cache,value,{})
            acquisition=time.perf_counter()-start;acquisition_cpu=time.process_time()-cpu;current,peak=tracemalloc.get_traced_memory();tracemalloc.stop()
            raw=await reg.store.async_load();serialized=len(encode(raw));files=sum(p.stat().st_size for p in (private/'.storage').iterdir() if p.is_file())
            start=time.perf_counter();restarted=Registry(hass,'b'*32);await restarted.load();restart=time.perf_counter()-start
            start=time.perf_counter();await restarted.sync(cache,value,{});rebuild=time.perf_counter()-start
            identity=value['favourites'][0]['identity']
            start=time.perf_counter()
            for _ in range(100000):restarted.key(identity,'F')
            lookup=time.perf_counter()-start
            cache.change('QLD',[replace(row,price=row.price+1) for row in generated])
            writes=0;save=restarted.store.async_save
            async def counted(packet):
                nonlocal writes
                writes+=1;await save(packet)
            restarted.store.async_save=counted
            start=time.perf_counter();await restarted.sync(cache,value,{});unchanged=time.perf_counter()-start
            assert writes==0
            price_writes=writes
            changed=list(generated);changed[0]=replace(changed[0],station_name='Authored renamed',identity_metadata={**changed[0].identity_metadata,'source_at':(NOW+timedelta(minutes=1)).isoformat()})
            cache.change('QLD',changed);tracemalloc.start();cpu=time.process_time();start=time.perf_counter();await restarted.sync(cache,value,{});reconcile=time.perf_counter()-start
            metadata_cpu=time.process_time()-cpu
            _,update_peak=tracemalloc.get_traced_memory();tracemalloc.stop()
            start=time.perf_counter();await restarted.rollback(restarted.state['revision']);rollback=time.perf_counter()-start
            pulse.cancel()
            try:await pulse
            except asyncio.CancelledError:pass
            final=await restarted.store.async_load()
            final_files=sum(p.stat().st_size for p in (private/'.storage').iterdir() if p.is_file())
            return dict(stations=count,cold_process_cpu_seconds=acquisition_cpu,metadata_process_cpu_seconds=metadata_cpu,empty_startup_seconds=empty_start,cold_reconcile_and_commit_seconds=acquisition,
                restart_store_load_seconds=restart,restart_index_rebuild_seconds=rebuild,
                metadata_reconcile_and_commit_seconds=reconcile,price_only_generation_seconds=unchanged,
                price_only_writes=price_writes,lookup_100000_seconds=lookup,python_traced_retained_bytes=current,python_traced_peak_bytes=peak,
                initial_serialized_registry_bytes=serialized,initial_disk_bytes=files,rollback_seconds=rollback,
                metadata_update_traced_peak_bytes=update_peak,maximum_observed_event_loop_lag_seconds=max(lag,default=0),
                two_generation_serialized_bytes=len(encode(final)),two_generation_disk_bytes=final_files,
                retained_generations=2,provider_requests=0,source_body_parses_in_lookup=0,
                limitation='Generated metadata at supplied counts; real HA Store. Traced Python allocations, not total HA RSS. Warm OS cache possible. Acquisition and metadata timing include tracing overhead; heartbeat observes this benchmark process including the deliberately uninterrupted 100k lookup loop, not HAOS.')
        finally:await hass.async_stop()

async def main(root):
    return [await measure(root,n) for n in (2500,10000)]

if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser();parser.add_argument('--scratch',type=Path,required=True);parser.add_argument('--output',type=Path,required=True);args=parser.parse_args()
    result=asyncio.run(main(args.scratch));args.output.write_text(json.dumps(result,indent=2),encoding='utf-8');print(json.dumps(result,indent=2))

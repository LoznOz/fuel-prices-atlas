"""Repeated restoration with measured queue/lock/CPU/loop and settled memory."""
import argparse
import asyncio
from concurrent.futures import ThreadPoolExecutor
import gc
import json
from pathlib import Path
import socket
import statistics
import sys
from threading import Event,RLock
import time
from types import SimpleNamespace

ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
parser=argparse.ArgumentParser();parser.add_argument('--stations',type=int,default=512)
parser.add_argument('--rounds',type=int,default=3);args=parser.parse_args()
if args.stations<1 or args.rounds<1:parser.error('positive workload required')
loop=asyncio.new_event_loop();socket_type=socket.socket
recipe=ROOT/'tools/fpa_dev73/profile_restore.py';ns={'__file__':str(recipe),'__name__':'benchmark_helpers'}
exec(compile(recipe.read_text().split('parser=argparse.ArgumentParser',1)[0],str(recipe),'exec'),ns)
socket.socket=socket_type;socket_type.connect=ns['blocked'];socket_type.connect_ex=ns['blocked']
from custom_components.fuel_prices_atlas import startup_observer as d
from tools.fpa_startup_02.benchmark_support import process_metrics

async def measure(mode):
    pool=ThreadPoolExecutor(max_workers=1 if mode=='queue' else 2)
    async def job(fn,*values):return await loop.run_in_executor(pool,fn,*values)
    hass=SimpleNamespace(data={},async_add_executor_job=job);gaps=[];active=True
    async def heartbeat():
        last=time.perf_counter()
        while active:
            await asyncio.sleep(.01);now=time.perf_counter();gaps.append(now-last);last=now
    pulse=asyncio.create_task(heartbeat());await asyncio.sleep(.2);idle=list(gaps);gaps.clear()
    samples=[]
    try:
        for iteration in range(args.rounds):
            # Replacement inputs are newly minted each round; scopes cannot retain
            # trust across completed restore operations or generations.
            docs=ns['scope']['documents'](args.stations)
            lock=RLock();entered=Event();release=Event()
            def competitor():
                if mode=='lock':
                    with lock:entered.set();release.wait()
                else:entered.set();release.wait()
            competing=asyncio.create_task(job(competitor))
            while not entered.is_set():await asyncio.sleep(.001)
            with d.phase(hass,'component',root=True) as (obs,_):
                with d.phase(hass,'routine_provider_restore',provider='VIC'):
                    def restore():
                        with d.sync_lock(hass,'routine_lock',lock):return len(ns['restore'](docs).rows)
                    operation=asyncio.create_task(d.run_executor(hass,'routine_load',restore))
                    await asyncio.sleep(.05);release.set();await competing
                    assert await operation==args.stations
            ended=[e for e in obs.history if e['event']=='end']
            worker=next(e for e in ended if e['stage']=='executor')
            wait=next(e for e in ended if e['stage']=='routine_lock')
            assert worker['provider']=='VIC' and wait['lock_acquired'] is True
            obs.thread.join(timeout=2);assert not obs.thread.is_alive()
            gc.collect()
            samples.append(dict(round=iteration,worker=worker,lock=wait,settled_process=process_metrics()))
        active=False;await pulse
        ordered=sorted(gaps)
        return dict(mode=mode,samples=samples,idle_median_gap=statistics.median(idle),
                    heartbeat_samples=len(gaps),gap_p50=statistics.median(gaps),
                    gap_p95=ordered[int(.95*(len(ordered)-1))],gap_p99=ordered[int(.99*(len(ordered)-1))],
                    gap_max=max(gaps),memory_after=process_metrics())
    finally:
        active=False
        await pulse
        pool.shutdown(wait=True)

try:results=[loop.run_until_complete(measure(mode)) for mode in ('queue','lock')]
finally:loop.close()
print(json.dumps(dict(scope='fresh process, synthetic repeated operation/generation replacement; queue and lock competition; not HA component reload or cold disk',
                     stations=args.stations,results=results),indent=2))

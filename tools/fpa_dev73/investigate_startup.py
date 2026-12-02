"""Synthetic investigation of delivered startup diagnostics; no runtime changes.

Uses the real component async_setup and startup helpers with inert dependencies.
These probes establish observable failure mechanisms, not the HAOS root cause.
No installed data, private provider input, network or persistent writes are used.
"""
import argparse
import asyncio
from concurrent.futures import ThreadPoolExecutor
import json
import logging
from pathlib import Path
import threading
from types import SimpleNamespace

from custom_components import fuel_prices_atlas as integration
from custom_components.fuel_prices_atlas import startup


class Capture(logging.Handler):
    def __init__(self):super().__init__();self.records=[]
    def emit(self,record):self.records.append(record.getMessage())


def chain(task):
    frames=[];value=task.get_coro();seen=set()
    while value is not None and id(value) not in seen:
        seen.add(id(value));frame=getattr(value,'cr_frame',None) or getattr(value,'gi_frame',None)
        if frame is not None:frames.append(Path(frame.f_code.co_filename).name+':'+frame.f_code.co_name)
        value=getattr(value,'cr_await',None) or getattr(value,'gi_yieldfrom',None)
    return frames


async def scenario(kind):
    pool=ThreadPoolExecutor(max_workers=1,thread_name_prefix='synthetic-startup')
    release=threading.Event();started=threading.Event();blocker=None
    async def executor(fn,*args):
        return await asyncio.get_running_loop().run_in_executor(pool,fn,*args)
    hass=SimpleNamespace(data={},config=SimpleNamespace(components=set()),
                         config_entries=SimpleNamespace(async_entries=lambda *a:[]),
                         async_add_executor_job=executor)
    saved=(integration.settings_restore.recover,integration.local_installation.setup,
           integration.routine_runtime.setup,integration.fuelcheck_view.register_panel,
           integration.ir.async_create_issue,integration.ir.async_delete_issue)
    gate=asyncio.Event();lock=asyncio.Lock();await lock.acquire()
    async def no_op(*a):pass
    async def recover(*a):
        if kind=='pending_restore':await gate.wait()
    def worker():
        started.set()
        if kind=='exception':raise ValueError('private_store_busy')
        release.wait()
    async def local(*a):
        startup.mark(hass,'local_private_storage')
        if kind=='async_lock':
            async with lock:pass
        else:await startup.executor(hass,'local_private_storage',worker)
    capture=Capture();startup.LOGGER.addHandler(capture)
    try:
        integration.settings_restore.recover=recover
        integration.local_installation.setup=local
        integration.routine_runtime.setup=no_op
        integration.fuelcheck_view.register_panel=lambda *a:None
        integration.ir.async_create_issue=lambda *a,**kw:None
        integration.ir.async_delete_issue=lambda *a,**kw:None
        if kind=='executor_queue':
            blocker=asyncio.create_task(executor(release.wait))
            await asyncio.sleep(.02)
        task=asyncio.create_task(integration.async_setup(hass,{}))
        # A second independent startup coroutine can progress while FPA waits.
        other=[]
        for _ in range(5):other.append(True);await asyncio.sleep(.01)
        result=dict(scenario=kind,task_pending=not task.done(),last_in_memory_stage=hass.data.get(startup.STATE),
                    elapsed_evidence_present=bool(hass.data.get(startup.TIMINGS)),
                    FPA_log_records=list(capture.records),await_chain=chain(task),
                    worker_started=started.is_set(),other_async_startup_progress=len(other))
        if not task.done():
            task.cancel()
            try:await task
            except asyncio.CancelledError:pass
            result['worker_still_outstanding_after_task_cancellation']=started.is_set() and not release.is_set() and kind=='executor_worker'
        else:result['return_value']=task.result()
        release.set();gate.set();lock.release()
        if blocker:await blocker
        await executor(lambda:None)
        result['FPA_log_records_after_exit']=list(capture.records)
        if kind!='exception':
            assert result['task_pending'] and not result['FPA_log_records']
            assert not result['FPA_log_records_after_exit']
        else:assert any('FPA startup failed' in line for line in result['FPA_log_records'])
        if kind=='executor_queue':assert not result['worker_started']
        return result
    finally:
        release.set();gate.set()
        (integration.settings_restore.recover,integration.local_installation.setup,
         integration.routine_runtime.setup,integration.fuelcheck_view.register_panel,
         integration.ir.async_create_issue,integration.ir.async_delete_issue)=saved
        startup.LOGGER.removeHandler(capture)
        pool.shutdown(wait=True)


async def main(output):
    records=[await scenario(kind) for kind in ('pending_restore','async_lock','executor_queue','executor_worker','exception')]
    output.write_text(json.dumps(records,indent=2)+'\n',encoding='utf-8')
    print('PASS five synthetic startup diagnostic probes; no physical root cause inferred')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('output',type=Path)
    asyncio.run(main(parser.parse_args().output))

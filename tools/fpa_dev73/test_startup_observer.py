"""Actual safe output and preservation tests; no live inputs or provider calls."""
import asyncio
from concurrent.futures import ThreadPoolExecutor
import logging
import threading
import time
from types import SimpleNamespace
import pytest

from custom_components.fuel_prices_atlas import startup_observer as d
from tools.provider_validation.test_identity_registry_runtime import instance,Cache,config,rows
from tools.housekeeping.synthetic_ha import synthetic_ha_config
from tools.fpa_dev72.test_myfuel_nt import app,step


@pytest.fixture
async def lane():
    pool=ThreadPoolExecutor(max_workers=1)
    async def job(fn,*args):return await asyncio.get_running_loop().run_in_executor(pool,fn,*args)
    hass=SimpleNamespace(data={},async_add_executor_job=job)
    obs=d.Observer(asyncio.get_running_loop(),slow=.025,repeat=.05,poll=.005)
    hass.data[d.KEY]=obs
    try:yield hass,obs
    finally:
        obs.stop.set();obs.thread.join(timeout=1);pool.shutdown(wait=True)


def messages(caplog):return '\n'.join(r.getMessage() for r in caplog.records if r.name==d.LOGGER.name)


async def wait_for(predicate):
    async with asyncio.timeout(2):
        while not predicate():await asyncio.sleep(.005)


async def test_success_is_concise_and_all_stage_events_have_order_and_duration(lane,caplog):
    hass,obs=lane;caplog.set_level(logging.INFO,logger=d.LOGGER.name)
    with d.phase(hass,'component',root=True):
        with d.phase(hass,'settings_recovery'):pass
    records=[r for r in caplog.records if r.name==d.LOGGER.name]
    assert len(records)==1 and records[0].levelno==logging.INFO
    assert "'outcome': 'completed'" in messages(caplog)
    assert "'acquisition_dispatches_observed': 0" in messages(caplog)
    assert [v['event'] for v in obs.history]==['begin','begin','end','end']
    assert all(v['elapsed_seconds']>=0 for v in obs.history if v['event']=='end')


async def test_slow_state_changes_are_rate_limited_but_failure_is_reported(lane,caplog):
    hass,obs=lane;obs.slow=.005;obs.repeat=.2;caplog.set_level(logging.INFO,logger=d.LOGGER.name)
    with d.phase(hass,'component',root=True):
        await wait_for(lambda:'outstanding' in messages(caplog))
        for _ in range(8):
            with d.phase(hass,'identity_load'):
                await asyncio.sleep(.002)
        warnings=[r for r in caplog.records if r.name==d.LOGGER.name and "'event': 'outstanding'" in r.getMessage()]
        assert len(warnings)==1
        with pytest.raises(ValueError):
            with d.phase(hass,'identity_validate'):raise ValueError('synthetic private detail')
        assert "'outcome': 'failed'" in messages(caplog)
        assert 'synthetic private detail' not in messages(caplog)


async def test_stalled_await_reports_current_last_completed_and_heartbeat(lane,caplog):
    hass,obs=lane
    with d.phase(hass,'component',root=True):
        with d.phase(hass,'restore_validate'):pass
        with d.phase(hass,'restore_monitor_read'):
            await wait_for(lambda:'outstanding' in messages(caplog))
            text=messages(caplog)
            assert 'restore_monitor_read' in text and 'restore_validate' in text
            assert 'loop_heartbeat_age_seconds' in text and 'cause unconfirmed' in text
            assert 'elapsed_seconds' in text and 'last_sampled_await_frames' in text


async def test_executor_queue_and_running_worker_are_distinguished(lane,caplog):
    hass,obs=lane;release=threading.Event();busy=threading.Event()
    def block():busy.set();release.wait()
    blocker=asyncio.create_task(hass.async_add_executor_job(block))
    await wait_for(busy.is_set)
    try:
        with d.phase(hass,'component',root=True):
            task=asyncio.create_task(d.run_executor(hass,'routine_restore',lambda:None))
            await wait_for(lambda:"'state': 'queued'" in messages(caplog))
            release.set();await blocker;await task
        ended=[r for r in obs.history if r.get('stage')=='executor' and r['event']=='end']
        assert ended[0]['queue_seconds']>=.02 and ended[0]['worker_seconds']>=0
    finally:release.set();await blocker


async def test_cancellation_leaves_running_worker_observable_and_does_not_stop_it(lane,caplog):
    hass,obs=lane;release=threading.Event();began=threading.Event();committed=[]
    def write():began.set();release.wait();committed.append(True)
    try:
        with d.phase(hass,'component',root=True):
            task=asyncio.create_task(d.run_executor(hass,'identity_write',write))
            await wait_for(began.is_set);task.cancel()
            with pytest.raises(asyncio.CancelledError):await task
            assert not committed
            assert any(n['state']=='running' and n.get('await_cancelled') for n in obs.active.values())
            assert "'outcome': 'cancelled'" in messages(caplog)
            release.set();await hass.async_add_executor_job(lambda:None)
            assert committed==[True]
            assert any(n.get('await_cancelled') and n.get('outcome')=='completed' for n in obs.history)
    finally:release.set()


async def test_lock_wait_links_to_observed_holder(lane,caplog):
    hass,obs=lane;lock=asyncio.Lock();entered=asyncio.Event()
    async def waiter():
        entered.set()
        async with d.lock_wait(hass,'identity_lock',lock):pass
    with d.phase(hass,'component',root=True):
        async with d.lock_wait(hass,'identity_lock',lock):
            task=asyncio.create_task(waiter());await entered.wait()
            await wait_for(lambda:'waiting_for_lock' in messages(caplog))
            waiting=[n for n in obs.active.values() if n['state']=='waiting_for_lock'][0]
            assert waiting['waits_for_observed_stage'] in obs.active
            assert waiting['lock_observed_locked'] is True
        await task
    assert not lock.locked() and not obs.lock_owners


@pytest.mark.parametrize('error',[ValueError('sensitive-test-canary'),OSError('sensitive-test-canary'),RuntimeError('sensitive-test-canary')])
async def test_exception_output_redacts_values_and_keeps_failures(lane,caplog,error):
    hass,obs=lane
    with pytest.raises(type(error)):
        with d.phase(hass,'component',root=True):
            with d.phase(hass,'restore_validate'):raise error
    text=messages(caplog)
    assert 'sensitive-test-canary' not in text and "'outcome': 'failed'" in text
    assert type(error).__name__ in text


async def test_thread_reports_stale_loop_heartbeat_without_claiming_deadlock(lane,caplog):
    hass,obs=lane
    with d.phase(hass,'component',root=True):
        await asyncio.sleep(.01)
        time.sleep(.09)  # Synthetic loop block; releases the GIL for watchdog evidence.
        text=messages(caplog)
        assert 'outstanding' in text and 'not proof of deadlock' in text
        assert 'loop_heartbeat_age_seconds' in text


async def test_failed_diagnostic_sink_does_not_change_safe_work_or_exception(lane,monkeypatch):
    hass,obs=lane
    def broken(*args,**kw):raise OSError('sink unavailable')
    monkeypatch.setattr(d.LOGGER,'log',broken)
    with d.phase(hass,'component',root=True):assert await d.run_executor(hass,'restore_validate',lambda:42)==42
    assert obs.stop.is_set()
    with pytest.raises(ValueError):
        with d.phase(hass,'component',root=True):raise ValueError('essential integrity failure')


@pytest.mark.parametrize('provider',['QLD','WA'])
async def test_populated_identity_store_real_readback_and_restart_output(instance,provider,caplog):
    from custom_components.fuel_prices_atlas.identity_registry import Registry
    hass,monitor=instance;caplog.set_level(logging.INFO,logger=d.LOGGER.name)
    with d.phase(hass,'component',root=True) as (obs,_):
        obs.slow=0
        registry=Registry(hass,monitor.entry.data['resource_id']);await registry.load()
        source=rows(provider);cache=Cache(registry,provider,source)
        await registry.sync(cache,config(source),{})
        assert registry.state['records']
        restored=Registry(hass,monitor.entry.data['resource_id']);await restored.load()
        assert restored.state==registry.state
    text=messages(caplog)
    assert 'identity_load' in text and 'identity_validate' in text
    assert 'commit_returned' in text and 'readback_confirmed' in text
    assert "'acquisition_dispatches_observed': 0" in text


async def test_stage_labels_cannot_expose_input_and_history_is_bounded(lane,caplog):
    hass,obs=lane
    with d.phase(hass,'component',root=True):
        for _ in range(100):
            with d.phase(hass,'sensitive-test-canary'):pass
    assert len(obs.history)==64
    assert 'sensitive-test-canary' not in messages(caplog)


async def test_concurrent_roots_and_unobserved_lock_owner_are_truthful(lane,caplog):
    hass,obs=lane;lock=asyncio.Lock();await lock.acquire()
    async def attempt():
        with d.phase(hass,'entry',root=True):
            async with d.lock_wait(hass,'naming_lock',lock):pass
    tasks=[asyncio.create_task(attempt()) for _ in range(2)]
    await wait_for(lambda:'outstanding' in messages(caplog))
    waiting=[n for n in obs.active.values() if n['state']=='waiting_for_lock']
    assert len(waiting)==2 and all(n['waits_for_observed_stage'] is None for n in waiting)
    lock.release();await asyncio.gather(*tasks)
    assert not obs.active


async def test_observed_wrapper_preserves_first_keyword(lane):
    hass,_=lane
    class Example:
        @d.observed('routine_prepare')
        def prepare(self,*,first=False):return first
    example=Example();example.hass=hass
    with d.phase(hass,'component',root=True):assert example.prepare(first=True) is True


@pytest.mark.parametrize('kind',['corrupt','newer','oversized'])
async def test_real_identity_read_validation_holds_have_independent_output(instance,kind,caplog):
    import json
    from pathlib import Path
    from custom_components.fuel_prices_atlas.identity_registry import Registry
    hass,monitor=instance
    with d.phase(hass,'component',root=True):
        registry=Registry(hass,monitor.entry.data['resource_id'])
        path=Path(registry.store.path);path.parent.mkdir(parents=True,exist_ok=True)
        if kind=='oversized':
            with path.open('wb') as stream:stream.truncate(64*1024*1024+1)
        else:path.write_text('{bad' if kind=='corrupt' else json.dumps({'version':99,'minor_version':1,'key':registry.store.key,'data':{}}),encoding='utf-8')
        before=path.stat().st_size
        await registry.load()
        assert registry.status=='identity_registry_requires_review'
        assert path.stat().st_size==before
    assert 'held_for_review' in messages(caplog)
    assert 'identity_load' in messages(caplog) and "'outcome': 'failed'" in messages(caplog)


async def test_interrupted_real_identity_commit_drains_and_reports_readback(instance,monkeypatch,caplog):
    from custom_components.fuel_prices_atlas.identity_registry import Registry,envelope
    from custom_components.fuel_prices_atlas import station_identity
    hass,monitor=instance;entered=asyncio.Event();release=asyncio.Event()
    with d.phase(hass,'component',root=True):
        registry=Registry(hass,monitor.entry.data['resource_id']);await registry.load()
        value=station_identity.empty();value['revision']=1;packet=envelope(registry.scope,value)
        original=registry.store.async_save
        async def delayed(value):entered.set();await release.wait();await original(value)
        monkeypatch.setattr(registry.store,'async_save',delayed)
        task=asyncio.create_task(registry._write(packet));await entered.wait();task.cancel()
        await asyncio.sleep(.01);assert not task.done()
        release.set()
        with pytest.raises(asyncio.CancelledError):await task
        assert await registry.store.async_load()==packet
        obs=hass.data[d.KEY]
        assert obs.persistence['identity_write']['commit_returned']==1
        assert obs.persistence['identity_readback']['readback_confirmed']==1
    assert "'outcome': 'cancelled'" in messages(caplog)
    assert 'readback_confirmed' in messages(caplog)


async def test_populated_WA_slot_restoration_is_read_only_and_reports_decode(instance,caplog):
    from custom_components.fuel_prices_atlas.wa_cache import Cache as WA
    from tools.fpa_dev63.test_fuelwatch_rss import document,rss,item
    hass,_=instance;cache=WA(hass,'authored-diagnostic-slot')
    source=document(rss(*(item(station='Authored '+str(i)) for i in range(250))))
    pointer=await cache.stage(None,(source,),guard=lambda:True)
    with d.phase(hass,'component',root=True) as (obs,_):
        obs.slow=0
        restored=await cache.restore(pointer)
        assert restored==(source,)
    assert 'wa_cache_restore' in messages(caplog) and 'wa_cache_decode' in messages(caplog)
    assert obs.dispatches==0


async def test_populated_NT_journal_restores_disabled_without_requests(app,caplog):
    from custom_components.fuel_prices_atlas import routine_policy
    feed,entry,_,hass,factory=app;feed.outlet_count=12
    host=await factory(first=True);await step(feed,host,6)
    assert host.cached_states['NT']['events'] and 'NT' in host.snapshots
    before=list(feed.calls);state=host.cached_states['NT'];entry.options[routine_policy.OPTION]['enabled']=False
    with d.phase(hass,'component',root=True) as (obs,_):
        obs.slow=0
        restored=await factory()
        assert restored.cached_states['NT']==state
    assert feed.calls==before and obs.dispatches==0
    assert 'routine_provider_restore' in messages(caplog) and 'routine_load' in messages(caplog)


async def test_shared_request_facades_do_not_double_count_or_change_arguments(lane,caplog):
    from custom_components.fuel_prices_atlas.routine_runtime import ObservedSession
    from custom_components.fuel_prices_atlas.provider_transport import OneDispatchSession
    hass,obs=lane;calls=[];result=object();caplog.set_level(logging.INFO,logger=d.LOGGER.name)
    class Session:
        def request(self,*args,**kwargs):calls.append((args,kwargs));return result
    host=SimpleNamespace(hass=hass,generations={})
    wrapped=OneDispatchSession(ObservedSession(Session(),host,'NSW'))
    with d.phase(hass,'component',root=True):
        assert wrapped.request('GET','https://authored.invalid/',allow_redirects=False) is result
    assert obs.dispatches==1 and len(calls)==1
    assert calls[0][0]==('GET','https://authored.invalid/') and calls[0][1]['allow_redirects'] is False
    assert 'https://authored.invalid/' not in messages(caplog)
    assert 'request_invoked' in messages(caplog)


async def test_sync_lock_contention_is_visible_without_blocking_loop(lane,caplog):
    hass,obs=lane;lock=threading.RLock();entered=threading.Event();release=threading.Event()
    pool=ThreadPoolExecutor(max_workers=2)
    async def job(fn,*args):return await asyncio.get_running_loop().run_in_executor(pool,fn,*args)
    hass.async_add_executor_job=job
    def holder():
        with d.sync_lock(hass,'routine_lock',lock):entered.set();release.wait()
    def waiter():
        with d.sync_lock(hass,'routine_lock',lock):return 42
    try:
        with d.phase(hass,'component',root=True):
            one=asyncio.create_task(d.run_executor(hass,'routine_restore',holder))
            await wait_for(entered.is_set)
            two=asyncio.create_task(d.run_executor(hass,'routine_restore',waiter))
            await wait_for(lambda:'waiting_for_lock' in messages(caplog))
            nodes=[n for n in obs.active.values() if n['state']=='waiting_for_lock']
            assert nodes and nodes[0]['waits_for_observed_stage'] in obs.active
            release.set();await one;assert await two==42
    finally:release.set();pool.shutdown(wait=True)


async def test_real_entity_migration_commit_and_apply_are_distinct(instance,caplog):
    from custom_components.fuel_prices_atlas import entity_naming
    from homeassistant.helpers import entity_registry as er,device_registry as dr
    hass,monitor=instance;dr.async_setup(hass);await dr.async_load(hass);await er.async_load(hass)
    registry=er.async_get(hass)
    original=registry.async_get_or_create('sensor','fuel_prices_atlas','fpa-provider:VIC:cache:v1',
        suggested_object_id='fpa_vic_cache',config_entry=monitor.entry)
    with d.phase(hass,'entry',root=True) as (obs,_):
        obs.slow=0;await entity_naming.migrate(hass,monitor.entry)
    assert registry.async_get('sensor.fpa_vic_status').id==original.id
    assert obs.persistence['naming_audit_write']['commit_returned']==1
    assert obs.persistence['naming_audit_readback']['readback_confirmed']==1
    assert obs.persistence['naming_apply']['registry_apply_returned']==1
    assert 'registry_apply_returned' in messages(caplog)


async def test_executor_submission_failure_does_not_leave_phantom_work(lane,caplog):
    hass,obs=lane
    def reject(*a):raise RuntimeError('sensitive-test-canary')
    hass.async_add_executor_job=reject
    with pytest.raises(RuntimeError):
        with d.phase(hass,'component',root=True):await d.run_executor(hass,'routine_restore',lambda:None)
    assert not obs.active and obs.stop.is_set()
    assert 'await_failed_start_unobserved' in messages(caplog)
    assert 'sensitive-test-canary' not in messages(caplog)


async def test_observer_creation_failure_is_nonessential(lane,monkeypatch):
    hass,obs=lane;obs.stop.set()
    def fail(*a,**kw):raise OSError('observer cannot start')
    monkeypatch.setattr(d,'Observer',fail)
    with d.phase(hass,'component',root=True):
        assert await d.run_executor(hass,'restore_validate',lambda:42)==42


async def test_reporting_snapshot_failure_preserves_essential_exception(lane,monkeypatch):
    hass,obs=lane
    def fail(*a):raise RuntimeError('diagnostic snapshot failure')
    monkeypatch.setattr(obs,'snapshot',fail)
    with pytest.raises(ValueError,match='essential failure'):
        with d.phase(hass,'component',root=True):raise ValueError('essential failure')
    assert obs.stop.is_set()


async def test_inherited_completed_context_does_not_observe_later_timer_work(lane):
    hass,obs=lane;release=asyncio.Event()
    async def timer():
        await release.wait()
        with d.phase(hass,'routine_restore'):
            assert not obs.active
    with d.phase(hass,'component',root=True):task=asyncio.create_task(timer())
    assert obs.stop.is_set();events=len(obs.history)
    release.set();await task
    assert len(obs.history)==events and not obs.active


async def test_legacy_timing_sink_failure_does_not_replace_executor_result(lane):
    from custom_components.fuel_prices_atlas import startup
    hass,_=lane;hass.data[startup.TIMINGS]=None;hass.data[startup.WORKER_TIMINGS]=None
    with d.phase(hass,'component',root=True):assert await startup.executor(hass,'routine_restore',lambda:42)==42

"""Actual charged NT cycle boundaries, with synthetic transport and HA ownership."""
import asyncio
import threading
from types import SimpleNamespace

import pytest

from custom_components.fuel_prices_atlas import operational_issues as issues, status_projection
from tools.fpa_dev72.test_myfuel_nt import app, step
from tools.housekeeping.synthetic_ha import synthetic_ha_config
from custom_components.fuel_prices_atlas import routine_policy, routine_runtime, routine_storage


@pytest.mark.parametrize('boundary',['reserve','complete'])
@pytest.mark.parametrize('cancel',[False,True])
async def test_nt_transaction_progress_covers_reservation_and_terminal_worker(app,monkeypatch,boundary,cancel):
    feed,entry,legacy,hass,factory=app
    host=await factory(first=True)
    store=host.stores['NT'];entered=threading.Event();release=threading.Event()
    original=getattr(store,boundary)
    def blocked(*args,**kwargs):
        if boundary=='reserve':
            value=original(*args,**kwargs)
            entered.set();assert release.wait(10);return value
        entered.set();assert release.wait(10);return original(*args,**kwargs)
    monkeypatch.setattr(store,boundary,blocked)
    cache=SimpleNamespace(enabled=True,host=SimpleNamespace(routine=host))
    idle=status_projection.signature(cache)
    task=asyncio.create_task(host.tick())
    try:
        assert await asyncio.to_thread(entered.wait,10)
        assert host.acquisition_in_progress('NT')
        assert status_projection.signature(cache)!=idle
        # The real status broker queues behind the atomic worker's lock;
        # never call its synchronous projection on HA's loop while blocked.
        details={'acquisition_in_progress':host.acquisition_in_progress('NT'),
                 'recovery':{'state':'uncertain_request','action':'hold'}}
        assert issues.classify('NT',details) is None
        # Marking the task for cancellation immediately invalidates progress,
        # even while its existing atomic worker must still finish.
        if cancel:
            task.cancel()
            await asyncio.sleep(0)
            assert not host.acquisition_in_progress('NT')
        release.set()
        if cancel:
            with pytest.raises(asyncio.CancelledError):await task
        else:await task
        assert not host.acquisition_owners
        assert not host.acquisition_in_progress('NT')
        state=await host.io(store.state)
        assert len(store._charges(state['events']))==1
        assert bool(state['pending']) is (cancel and boundary=='reserve')
        # Cancellation during reserve is reflected in loaded status without
        # asking the timer to make another request or invent a terminal event.
        if state['pending']:
            assert host.cached_states['NT']['pending']
            assert issues.classify('NT',host.consumer_states()['NT'])['id']=='NT:uncertain_request'
    finally:
        release.set()
        if not task.done():
            task.cancel()
            await asyncio.gather(task,return_exceptions=True)


@pytest.mark.parametrize('provider',['NSW','QLD','VIC','NT'])
async def test_transaction_owner_generation_and_stop_are_never_dispatch_authority(app,provider):
    feed,entry,legacy,hass,factory=app
    host=await factory(first=True)
    # Exercise the common HA-owned projection against every generic runtime
    # provider without starting a request or changing any durable evidence.
    host.enabled=lambda p:True
    with host.acquiring(provider):
        assert host.acquisition_in_progress(provider)
        host.running=False
        assert not host.acquisition_in_progress(provider)
        host.running=True;host.generations[provider]=1
        assert not host.acquisition_in_progress(provider)
    assert not host.acquisition_owners and not feed.calls


async def test_real_nt_status_distinguishes_live_body_from_interrupted_request(app):
    feed,entry,legacy,hass,factory=app
    host=await factory(first=True)
    feed.block=asyncio.Event()
    task=asyncio.create_task(host.tick())
    try:
        await asyncio.wait_for(feed.entered.wait(),10)
        details=(await asyncio.to_thread(host.consumer_states))['NT']
        assert details['acquisition_in_progress'] is True
        assert details['recovery']['state']=='uncertain_request'
        assert issues.classify('NT',details) is None
        task.cancel()
        with pytest.raises(asyncio.CancelledError):await task
        details=(await asyncio.to_thread(host.consumer_states))['NT']
        assert details['acquisition_in_progress'] is False
        assert issues.classify('NT',details)['id']=='NT:uncertain_request'
        assert len(feed.calls)==1 and len(host.cached_states['NT']['pending'])==1
    finally:
        feed.block.set()
        if not task.done():
            task.cancel();await asyncio.gather(task,return_exceptions=True)


@pytest.mark.parametrize('cancel',[False,True])
async def test_shared_host_transaction_retains_progress_through_terminal_write(app,monkeypatch,tmp_path,cancel):
    """Exercise Host.tick's real shared journal; authored failure, no provider IO."""
    from datetime import timedelta
    feed,entry,legacy,hass,factory=app
    host=routine_runtime.Host(hass,clock=lambda:feed.now)
    host.running=True
    options={**routine_policy.defaults('NSW'),'enabled':True}
    monkeypatch.setattr(host,'enabled',lambda p,**kw:True)
    monkeypatch.setattr(host,'options',lambda p:options)
    monkeypatch.setattr(host,'controls',lambda p:{})
    monkeypatch.setattr(host,'effective_ceiling',lambda p:100)
    monkeypatch.setattr(host,'due',lambda p,now:'full')
    monkeypatch.setattr(host,'request_safety_snapshot',lambda:{})
    monkeypatch.setattr(host,'start_admission',lambda *a:None)
    monkeypatch.setattr(host,'checkpoint_admission',lambda *a:None)
    monkeypatch.setattr(host,'finish_admission',lambda *a:None)
    monkeypatch.setattr(routine_runtime.recovery,'domains',lambda *a:())
    host.recovery_decisions['NSW']=SimpleNamespace(mode='normal',attempts_used=0,affected_members=())
    store=await host.io(lambda:routine_storage.Store(tmp_path/'NSW','NSW','authored-account','authored-connection',100,create=True))
    host.stores['NSW']=store;host.cached_states['NSW']=await host.io(store.state)
    entered=asyncio.Event();release_body=asyncio.Event()
    terminal_entered=threading.Event();release_terminal=threading.Event()
    class Client:
        token_lifecycle={'reusable_now':True}
        async def async_combined_document(self,*args,**kwargs):
            request=await host.drained_io(store.reserve,'full',feed.now,timedelta(hours=1))
            await host.drained_io(store.handoff,request,feed.now)
            await host.drained_io(store.response,request,200,feed.now)
            host.cached_states['NSW']=await host.drained_io(store.state)
            entered.set();await release_body.wait()
            raise ValueError('authored incomplete response')
    host.clients['NSW']=Client()
    complete=store.complete
    def blocked(*args,**kwargs):
        terminal_entered.set();assert release_terminal.wait(10)
        return complete(*args,**kwargs)
    monkeypatch.setattr(store,'complete',blocked)
    task=asyncio.create_task(host.tick())
    try:
        await asyncio.wait_for(entered.wait(),10)
        details=await asyncio.to_thread(host.consumer_states)
        assert host.acquisition_in_progress('NSW')
        assert details['NSW']['acquisition_in_progress'] and details['TAS']['acquisition_in_progress']
        assert issues.classify('NSW',details['NSW']) is None
        assert issues.classify('TAS',details['TAS']) is None
        if cancel:
            task.cancel()
            with pytest.raises(asyncio.CancelledError):await task
            assert not host.acquisition_owners
            details=await asyncio.to_thread(host.consumer_states)
            assert not details['NSW']['acquisition_in_progress']
            assert issues.classify('TAS',details['TAS'])['id']=='NSW:uncertain_request'
        else:
            release_body.set()
            assert await asyncio.to_thread(terminal_entered.wait,10)
            assert host.acquisition_in_progress('NSW')
            release_terminal.set();await task
            assert not host.acquisition_owners
        state=await host.io(store.state)
        assert len(state['events'])==(3 if cancel else 4)
        assert bool(state['pending']) is cancel
        assert len(store._charges(state['events']))==1
    finally:
        release_body.set();release_terminal.set()
        if not task.done():
            task.cancel();await asyncio.gather(task,return_exceptions=True)
        await host.io(host.close)


async def test_cached_status_does_not_reuse_progress_after_owner_stop_or_cancel():
    """Exercise the actual shared status cache across live owner transitions."""
    host=SimpleNamespace(running=True,cached_states={},snapshots={},errors={},
        refreshing={},generations={},paused=set(),acquisition_owners={},
        entries=lambda:(),enabled=lambda p:True,_io_lock=threading.RLock())
    host.acquiring=lambda p:routine_runtime.Host.acquiring(host,p)
    host.acquisition_in_progress=lambda p:routine_runtime.Host.acquisition_in_progress(host,p)
    cache=SimpleNamespace(enabled=True,host=SimpleNamespace(routine=host),
        domain_status=lambda now:{'NT':{'acquisition_in_progress':host.acquisition_in_progress('NT')}})
    broker=status_projection.Broker(SimpleNamespace(async_add_executor_job=asyncio.to_thread,
        async_create_task=asyncio.create_task),cache)
    assert (await broker.get(None))['NT']['acquisition_in_progress'] is False
    entered=asyncio.Event();release=asyncio.Event()
    async def transaction():
        with host.acquiring('NT'):
            entered.set();await release.wait()
    task=asyncio.create_task(transaction())
    try:
        await entered.wait()
        assert (await broker.get(None))['NT']['acquisition_in_progress'] is True
        jobs=broker.jobs
        assert (await broker.get(None))['NT']['acquisition_in_progress'] is True
        assert broker.jobs==jobs  # Same live snapshot still uses bounded reuse.
        host.running=False
        assert (await broker.get(None))['NT']['acquisition_in_progress'] is False
        host.running=True
        task.cancel()
        assert (await broker.get(None))['NT']['acquisition_in_progress'] is False
        with pytest.raises(asyncio.CancelledError):await task
        assert not host.acquisition_owners
        assert (await broker.get(None))['NT']['acquisition_in_progress'] is False
    finally:
        release.set()
        if not task.done():
            task.cancel();await asyncio.gather(task,return_exceptions=True)

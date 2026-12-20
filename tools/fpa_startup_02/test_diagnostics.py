"""Actual emitted lifecycle correlation and safe instrumentation boundaries."""
import ast
import asyncio
import logging
import time
from types import SimpleNamespace
import pytest
from custom_components.fuel_prices_atlas import startup_observer as d
from tools.fpa_dev73.test_startup_observer import lane


def test_identity_support_action_uses_consolidated_locations_navigation():
    from custom_components.fuel_prices_atlas.support import identity_summary
    result=identity_summary({'status':'ready','actionable_issues':1})
    assert result['next_action']=='Settings > Edit Locations > Favourite stations > Review station associations'
    assert identity_summary({'status':'ready','actionable_issues':0})['next_action'] is None

def records(caplog):
    return [ast.literal_eval(r.getMessage().split('FPA startup diagnostic ',1)[1])
            for r in caplog.records if r.name==d.LOGGER.name]

async def test_completed_provider_survives_history_rollover_and_executor(lane,caplog):
    hass,obs=lane;obs.slow=0;caplog.set_level(logging.INFO,logger=d.LOGGER.name)
    with d.phase(hass,'component',root=True):
        with d.phase(hass,'routine_provider_restore',provider='VIC') as (_,parent):
            assert await d.run_executor(hass,'routine_load',lambda:sum(range(2000)))==sum(range(2000))
            for _ in range(80):
                with d.phase(hass,'routine_prepare'):pass
    events=[r['outcome_record'] for r in records(caplog) if r['event']=='outcome']
    workers=[e for e in events if e['stage']=='executor']
    assert workers and workers[0]['provider']=='VIC'
    assert workers[0]['worker_cpu_seconds']>=0
    assert workers[0]['worker_seconds']>=workers[0]['worker_cpu_seconds']-.02
    assert workers[0]['queue_seconds']>=0 and workers[0]['parent'] is not None
    outer=next(e for e in events if e['id']==parent)
    assert outer['provider']=='VIC' and outer['parent'] is not None
    assert len(obs.history)==64
    assert all('recent' not in r['remaining'] for r in records(caplog) if r['event']=='outcome')
    assert all(e['classification']=='slow_success' for e in events)

async def test_decorated_provider_argument_and_siblings_are_isolated(lane):
    hass,obs=lane
    class Host:
        def __init__(self):self.hass=hass
        @d.observed('routine_load')
        async def load(self,p):
            await asyncio.sleep(0)
            with d.phase(hass,'routine_prepare') as (_,number):
                assert obs.active[number]['provider']==p
    with d.phase(hass,'component',root=True):
        await asyncio.gather(Host().load('VIC'),Host().load(p='NT'))
    ends=[e for e in obs.history if e['event']=='end' and e['stage']=='routine_load']
    assert {e['provider'] for e in ends}=={'VIC','NT'}

async def test_cancelled_lock_reports_wait_without_claiming_acquisition(lane,caplog):
    hass,obs=lane;lock=asyncio.Lock();await lock.acquire()
    async def wait():
        async with d.lock_wait(hass,'monitor_lock',lock):raise AssertionError('unexpected lock')
    with d.phase(hass,'entry',root=True):
        task=asyncio.create_task(wait());await asyncio.sleep(.01);task.cancel()
        with pytest.raises(asyncio.CancelledError):await task
    lock.release()
    event=next(e for e in obs.history if e['event']=='end' and e['stage']=='monitor_lock')
    assert event['lock_acquired'] is False and event['lock_wait_seconds']>=.005
    assert event['classification']=='cancelled_or_unknown'
    assert any('recent' in r.get('remaining',{}) for r in records(caplog))

async def test_cpu_clock_unavailable_is_unknown_and_sink_failure_is_safe(lane,monkeypatch):
    hass,obs=lane
    def unavailable():raise OSError('private cpu details')
    monkeypatch.setattr(time,'thread_time',unavailable)
    def broken(*a,**k):raise OSError('private sink details')
    monkeypatch.setattr(d.LOGGER,'log',broken)
    with d.phase(hass,'component',root=True):
        assert await d.run_executor(hass,'routine_load',lambda:42)==42
    event=next(e for e in obs.history if e['event']=='end' and e['stage']=='executor')
    assert event['worker_cpu_seconds'] is None and obs.stop.is_set()

async def test_explicit_snapshot_keeps_detail_and_redacts_provider(lane):
    hass,obs=lane
    with d.phase(hass,'component',root=True):
        with d.phase(hass,'routine_provider_restore',provider='SECRET'):
            value=obs.snapshot()
            assert value['recent'] and value['active']
            assert 'SECRET' not in repr(value)

async def test_fast_completed_provider_is_emitted_before_ring_rollover(lane,caplog):
    hass,obs=lane;obs.slow=100;caplog.set_level(logging.INFO,logger=d.LOGGER.name)
    with d.phase(hass,'component',root=True):
        with d.phase(hass,'routine_provider_restore',provider='QLD') as (_,parent):
            with d.phase(hass,'routine_load') as (_,operation):pass
        for _ in range(80):
            with d.phase(hass,'settings_recovery'):pass
    assert all(e.get('id')!=operation for e in obs.history)
    emitted=next(r for r in records(caplog) if r.get('outcome_record',{}).get('id')==operation)
    assert emitted['outcome_record']['provider']=='QLD'
    assert emitted['outcome_record']['parent']==parent
    assert emitted['outcome_record']['classification']=='success'
    assert 'recent' not in emitted['remaining']

async def test_returned_false_is_known_failure_not_cancellation(lane,caplog):
    hass,obs=lane
    @d.observed('component',root=True)
    async def setup(hass):return False
    assert await setup(hass) is False
    event=next(r['outcome_record'] for r in records(caplog) if r['event']=='outcome')
    assert event['outcome']=='returned_false' and event['classification']=='failure'

async def test_worker_start_race_cannot_be_retired_as_unobserved(lane,monkeypatch):
    hass,obs=lane
    with d.phase(hass,'component',root=True) as (_,parent):
        number=obs.begin('executor',parent=parent,kind='executor')
        original=obs.finish
        def raced(target,*args,**kwargs):
            if target==number and kwargs.get('outcome')=='await_cancelled_start_unobserved':
                obs.worker_start(number)
            return original(target,*args,**kwargs)
        monkeypatch.setattr(obs,'finish',raced)
        obs.cancelled_await(number)
        assert obs.active[number]['state']=='running' and obs.active[number]['await_cancelled']
        obs.finish(number)
        event=next(e for e in obs.history if e.get('event')=='end' and e['id']==number)
        assert event['outcome']=='completed' and event['await_cancelled']

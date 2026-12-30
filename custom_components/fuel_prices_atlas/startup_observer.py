"""Independent, memory-only startup evidence. Never a readiness/policy gate.

No HA runtime imports, input repr, locals, provider bodies or persistent writes.
All observation failures are isolated from the operation being observed.
"""
import asyncio
from collections import deque
from contextlib import contextmanager, asynccontextmanager
from contextvars import ContextVar
from functools import wraps
import itertools
import inspect
import logging
from pathlib import PurePath
import sys
import threading
import time
import weakref

LOGGER=logging.getLogger(__name__)
KEY='_fpa_startup_observer'
CURRENT=ContextVar('fpa_startup_observation',default=None)
ATTEMPTS=itertools.count(1)
PROVIDERS={'NSW','ACT','TAS','QLD','VIC','WA','NT'}
LABELS=set('''imports component entry component_setup settings_recovery
local_review_restore local_private_storage managed_provider_extension local_NSW_restore
local_provider_restore local_provider_registration independent_store_restore
family_store_restore routine_restore owner_nsw_cache_setup owner_family_cache_setup
owner_monitor_setup owner_sensor_setup owner_provider_restore routine_WA_restore
family_cache_build family_cache_prepare family_cache_index family_cache_install
owner_family_source owner_family_projection owner_search_index
routine_prepare routine_load routine_provider_restore routine_VIC_replay
routine_lock identity_lock naming_lock monitor_lock identity_load identity_validate
identity_reconcile identity_encode identity_write identity_readback identity_import
naming_migration naming_audit_load naming_audit_write naming_audit_readback naming_apply
monitor_initialise restore_monitor_write restore_monitor_readback restore_entries
restore_journal_read restore_monitor_read restore_validate restore_finish
wa_connection_restore nt_connection_restore provider_review_restore wa_cache_restore
wa_cache_decode provider_snapshot_restore provider_cache_validate provider_store_read
provider_dispatch storage_commit storage_readback executor unknown'''.split())
LABELS.update({'restore_journal_remove','restore_journal_write','entry_validation','entry_review_restore'})
LABELS.update({'routine_io','routine_async_lock','provider_options_lock'})


def label(value):return value if type(value) is str and value in LABELS else 'unknown'


def safe(fn,*args,default=None,**kwargs):
    try:return fn(*args,**kwargs)
    except Exception:return default


def frames(value):
    result=[];seen=set()
    while value is not None and id(value) not in seen and len(seen)<40:
        seen.add(id(value))
        frame=getattr(value,'cr_frame',None) or getattr(value,'gi_frame',None)
        if frame is not None:
            path=PurePath(frame.f_code.co_filename)
            if 'fuel_prices_atlas' in path.parts:
                result.append(f'{path.name}:{frame.f_lineno}:{frame.f_code.co_name}')
        value=getattr(value,'cr_await',None) or getattr(value,'gi_yieldfrom',None)
    return result[-8:]


class Observer:
    def __init__(self,loop=None,*,slow=20.0,repeat=60.0,poll=1.0):
        self.loop=loop;self.slow=slow;self.repeat=repeat;self.poll=poll
        self.attempt=next(ATTEMPTS);self.sequence=itertools.count(1)
        self.lock=threading.RLock();self.stop=threading.Event()
        self.active={};self.history=deque(maxlen=64);self.tasks={}
        self.lock_owners={}
        self.persistence={}
        self.last_completed=None;self.heartbeat=time.monotonic();self.task_frames={}
        self.dispatches=0;self.last_report=0.0
        self.activity={}
        self.last_outstanding=None
        self.thread=threading.Thread(target=self.watch,name='FPA startup observer',daemon=True)
        self.thread.start()
        if loop is not None:safe(loop.call_soon,self.beat)

    def emit(self,level,event,**fields):
        safe(LOGGER.log,level,'FPA startup diagnostic %s',dict(schema='fpa.startup.v1',instrumentation='startup02',attempt=self.attempt,event=event,**fields))

    def begin(self,name,*,parent=None,kind='stage',provider=None):
        now=time.monotonic();number=next(self.sequence)
        node=dict(id=number,parent=parent,stage=label(name),kind=kind,state='queued' if kind=='executor' else 'active',started=now)
        with self.lock:
            inherited=self.active.get(parent,{}).get('provider')
            if provider in PROVIDERS:node['provider']=provider
            elif inherited in PROVIDERS:node['provider']=inherited
            self.active[number]=node
            self.history.append(dict(event='begin',**self.identity(node)))
            if kind!='executor':
                try:task=asyncio.current_task()
                except RuntimeError:task=None
                if task is not None:self.tasks[number]=weakref.ref(task)
        if parent is None:self.emit(logging.DEBUG,'begin',**self.identity(node))
        return number

    def identity(self,node):
        return {key:node[key] for key in ('id','parent','stage','provider','kind') if key in node}

    def note(self,number,outcome):
        # Outcomes are fixed source-code tokens; callers never provide values.
        if outcome not in {'commit_returned','readback_confirmed','readback_unconfirmed','lock_acquired',
                           'held_for_review','registry_apply_returned','dispatch_initiated','await_cancelled'}:return
        with self.lock:
            node=self.active.get(number)
            if node:
                if outcome=='lock_acquired':node['state']='acquired'
                self.history.append(dict(event=outcome,**self.identity(node)))
                if outcome in {'commit_returned','readback_confirmed','readback_unconfirmed','registry_apply_returned'}:
                    facts=self.persistence.setdefault(node['stage'],{})
                    facts[outcome]=facts.get(outcome,0)+1
        if outcome=='held_for_review':self.emit(logging.WARNING,'held_for_review',facts=self.snapshot())

    def worker_start(self,number):
        with self.lock:
            node=self.active.get(number)
            if node:node.update(state='running',queue_seconds=round(time.monotonic()-node['started'],6),worker_started=time.monotonic(),thread=threading.get_ident(),worker_cpu_started=safe(time.thread_time))

    def cancelled_await(self,number):
        with self.lock:
            node=self.active.get(number)
            if node is None:return
            node['await_cancelled']=True
            queued=node['state']=='queued'
        if queued:self.finish(number,outcome='await_cancelled_start_unobserved')

    def finish(self,number,error=None,*,outcome=None):
        with self.lock:
            current=self.active.get(number)
            if current is None:return
            # Cancellation/submission failure can race worker_start after the
            # caller's queued-state check. Never retire an observed running
            # worker as start-unobserved; its own terminal event must settle it.
            if outcome in ('await_cancelled_start_unobserved','await_failed_start_unobserved') and current['state']!='queued':return
            node=self.active.pop(number,None);self.tasks.pop(number,None);self.task_frames.pop(number,None)
            if node is None:return
            now=time.monotonic()
            outcome=outcome or ('cancelled' if isinstance(error,asyncio.CancelledError) else 'failed' if error else 'completed')
            event=dict(event='end',**self.identity(node),outcome=outcome,elapsed_seconds=round(now-node['started'],6))
            abnormal=error is not None or outcome!='completed'
            known_failure=outcome in ('failed','returned_false') or (error is not None and not isinstance(error,asyncio.CancelledError))
            event['classification']='failure' if known_failure else 'cancelled_or_unknown' if abnormal else 'slow_success' if now-node['started']>=self.slow else 'success'
            if 'queue_seconds' in node:event.update(queue_seconds=node['queue_seconds'],worker_seconds=round(now-node['worker_started'],6))
            if 'worker_started' in node:
                cpu=safe(time.thread_time) if node.get('thread')==threading.get_ident() else None
                start_cpu=node.get('worker_cpu_started')
                event['worker_cpu_seconds']=round(max(0,cpu-start_cpu),6) if cpu is not None and start_cpu is not None else None
            if 'lock_wait_started' in node:
                event['lock_wait_seconds']=node.get('lock_wait_seconds',round(now-node['lock_wait_started'],6))
                event['lock_acquired']='lock_wait_seconds' in node
            if node.get('await_cancelled'):event['await_cancelled']=True
            if error:
                event['exception']=type(error).__name__ if type(error).__name__ in {'ValueError','TypeError','OSError','RuntimeError','CancelledError','JSONDecodeError','PermissionError'} else 'OtherException'
                tb=error.__traceback__;code=[]
                while tb is not None:
                    p=PurePath(tb.tb_frame.f_code.co_filename)
                    if 'fuel_prices_atlas' in p.parts:code.append(f'{p.name}:{tb.tb_lineno}:{tb.tb_frame.f_code.co_name}')
                    tb=tb.tb_next
                event['frames']=code[-8:]
            self.history.append(event)
            if outcome=='completed':self.last_completed=dict(event)
            root=node['parent'] is None
            empty=not self.active
        if empty:self.stop.set()
        # Completed provider work must remain attributable after the bounded
        # recent-history ring rolls over, even when it finished below slow.
        if error or outcome!='completed' or root or 'provider' in node or now-node['started']>=self.slow:
            detail=self.snapshot() if abnormal else dict(
                active_total=len(self.active),acquisition_dispatches_observed=self.dispatches)
            if not abnormal and root:
                detail.update(recorded_events=len(self.history),activity=dict(self.activity),
                              persistence={key:dict(value) for key,value in self.persistence.items()})
            self.emit(logging.WARNING if abnormal or now-node['started']>=self.slow else logging.INFO,
                      'outcome',outcome_record=event,remaining=detail)

    def waiting(self,number,lock):
        with self.lock:
            node=self.active.get(number)
            if node:
                node['state']='waiting_for_lock'
                node['lock_wait_started']=time.monotonic()
                node['waits_for_observed_stage']=self.lock_owners.get(id(lock))
                node['lock_observed_locked']=safe(lock.locked)

    def acquired(self,number,lock):
        with self.lock:
            previous=self.lock_owners.get(id(lock))
            self.lock_owners[id(lock)]=number
            node=self.active.get(number)
            if node:node.update(state='acquired',lock_wait_seconds=round(time.monotonic()-node['lock_wait_started'],6))
            self.note(number,'lock_acquired')
            return previous

    def released(self,lock,previous):
        with self.lock:
            if previous is None:self.lock_owners.pop(id(lock),None)
            else:self.lock_owners[id(lock)]=previous

    def snapshot(self):
        now=time.monotonic()
        with self.lock:
            active=[]
            for node in list(self.active.values())[:32]:
                item={k:v for k,v in node.items() if k not in ('started','worker_started','thread','worker_cpu_started','lock_wait_started')}
                if node.get('state')=='waiting_for_lock':item['lock_wait_seconds']=round(now-node['lock_wait_started'],6)
                item['elapsed_seconds']=round(now-node['started'],3)
                if 'thread' in node:
                    frame=sys._current_frames().get(node['thread']);stack=[]
                    while frame is not None and len(stack)<40:
                        p=PurePath(frame.f_code.co_filename)
                        if 'fuel_prices_atlas' in p.parts:stack.append(f'{p.name}:{frame.f_lineno}:{frame.f_code.co_name}')
                        frame=frame.f_back
                    item['worker_frames']=stack[:8]
                if node['id'] in self.task_frames:item['last_sampled_await_frames']=self.task_frames[node['id']]
                active.append(item)
            return dict(active=active,active_total=len(self.active),last_completed=self.last_completed,
                        recent=list(self.history),loop_heartbeat_age_seconds=round(now-self.heartbeat,3) if self.loop else None,
                        persistence={key:dict(value) for key,value in self.persistence.items()},
                        activity=dict(self.activity),
                        acquisition_dispatches_observed=self.dispatches,acquisition_scope='instrumented dispatch boundaries only')

    def beat(self):
        if self.stop.is_set():return
        self.heartbeat=time.monotonic()
        with self.lock:
            for key,ref in tuple(self.tasks.items()):
                task=ref()
                if task is not None:self.task_frames[key]=safe(frames,task.get_coro(),default=[])
        safe(self.loop.call_later,self.poll,self.beat)

    def watch(self):
        while not self.stop.wait(self.poll):
            try:
                now=time.monotonic()
                with self.lock:
                    slow=any(now-n['started']>=self.slow for n in self.active.values())
                    state=tuple((n['id'],n['state'],n.get('await_cancelled'),n.get('waits_for_observed_stage')) for n in self.active.values())
                if not slow:
                    self.last_outstanding=None
                if slow and (self.last_outstanding is None or now-self.last_report>=self.repeat):
                    self.last_report=now
                    self.last_outstanding=state
                    self.emit(logging.WARNING,'outstanding',facts=self.snapshot(),
                              interpretation='outstanding operation; cause unconfirmed; stale heartbeat is not proof of deadlock')
            except Exception:pass


def observer(hass):
    return getattr(hass,'data',{}).get(KEY) if hass is not None else None


@contextmanager
def phase(hass,name,*,root=False,provider=None):
    current=CURRENT.get();obs=observer(hass)
    if current is not None:obs=current[0]
    if obs is not None and obs.stop.is_set() and not root:obs=None
    if root and (obs is None or obs.stop.is_set()):
        obs=safe(Observer,asyncio.get_running_loop())
        if obs is not None:safe(hass.data.__setitem__,KEY,obs)
    number=safe(obs.begin,name,parent=current[1] if current and current[0] is obs else None,provider=provider) if obs else None
    token=CURRENT.set((obs,number)) if number is not None else None
    try:
        yield (obs,number)
    except BaseException as error:
        if obs and number is not None:safe(obs.finish,number,error)
        raise
    else:
        if obs and number is not None:safe(obs.finish,number)
    finally:
        if token is not None:CURRENT.reset(token)


def note(outcome):
    current=CURRENT.get()
    if current:safe(current[0].note,current[1],outcome)


def observed(name,*,root=False):
    def decorate(fn):
        parameters=list(inspect.signature(fn).parameters)
        provider_index=next((i-1 for i,p in enumerate(parameters) if i and p in ('p','provider')),None)
        def provider(args,kwargs):
            value=kwargs.get('provider',kwargs.get('p'))
            if value is None and provider_index is not None and len(args)>provider_index:value=args[provider_index]
            return value if type(value) is str and value in PROVIDERS else None
        if inspect.iscoroutinefunction(fn):
            @wraps(fn)
            async def run(first,/,*args,**kwargs):
                hass=getattr(first,'hass',first)
                with phase(hass,name,root=root,provider=provider(args,kwargs)) as (obs,number):
                    result=await fn(first,*args,**kwargs)
                    if root and result is False and obs:safe(obs.finish,number,outcome='returned_false')
                    return result
        else:
            @wraps(fn)
            def run(first,/,*args,**kwargs):
                with phase(getattr(first,'hass',first),name,provider=provider(args,kwargs)):return fn(first,*args,**kwargs)
        return run
    return decorate


@contextmanager
def import_stage():
    obs=safe(Observer);number=safe(obs.begin,'imports') if obs else None
    token=CURRENT.set((obs,number)) if number is not None else None
    try:yield
    except BaseException as error:
        if obs:safe(obs.finish,number,error)
        raise
    else:
        if obs:safe(obs.finish,number)
    finally:
        if token is not None:CURRENT.reset(token)


@asynccontextmanager
async def lock_wait(hass,name,lock):
    with phase(hass,name) as (obs,number):
        if obs:safe(obs.waiting,number,lock)
        await lock.acquire()
        previous=safe(obs.acquired,number,lock) if obs else None
        try:yield
        finally:
            lock.release()
            if obs:safe(obs.released,lock,previous)


@contextmanager
def sync_lock(hass,name,lock):
    with phase(hass,name) as (obs,number):
        if obs:safe(obs.waiting,number,lock)
        lock.acquire()
        previous=safe(obs.acquired,number,lock) if obs else None
        try:yield
        finally:
            lock.release()
            if obs:safe(obs.released,lock,previous)


async def run_executor(hass,name,fn,*args):
    with phase(hass,name) as (obs,parent):
        number=safe(obs.begin,'executor',parent=parent,kind='executor') if obs else None
        def work():
            token=CURRENT.set((obs,number)) if number is not None else None
            if obs:safe(obs.worker_start,number)
            try:result=fn(*args)
            except BaseException as error:
                if obs:safe(obs.finish,number,error)
                raise
            else:
                if obs:safe(obs.finish,number)
                return result
            finally:
                if token is not None:CURRENT.reset(token)
        try:return await hass.async_add_executor_job(work)
        except BaseException as error:
            if obs and isinstance(error,asyncio.CancelledError):safe(obs.cancelled_await,number)
            elif obs:
                # A worker may already have reported its own failure. If no
                # start was observed, retain that uncertainty without a phantom job.
                with obs.lock:unstarted=number in obs.active and obs.active[number]['state']=='queued'
                if unstarted:safe(obs.finish,number,error,outcome='await_failed_start_unobserved')
            raise


def acquisition(hass=None,*,kind='dispatch'):
    current=CURRENT.get();obs=current[0] if current else observer(hass)
    if obs:
        number=current[1] if current else None
        def record():
            if kind=='dispatch':
                with obs.lock:obs.dispatches+=1
                obs.note(number,'dispatch_initiated')
                if obs.dispatches==1:obs.emit(logging.INFO,'acquisition_boundary',boundary='request_invoked',
                    interpretation='invocation observed; provider receipt and charged outcome require existing journals')
            elif kind in {'routine_timer_registered','acquire_entered'}:
                with obs.lock:
                    count=obs.activity.get(kind,0)+1;obs.activity[kind]=count
                if count==1:obs.emit(logging.DEBUG,'activity',boundary=kind)
        safe(record)


def request_boundary(session,hass=None):
    if not safe(getattr,session,'_fpa_diagnostic_dispatch_observed',False,default=False):acquisition(hass)

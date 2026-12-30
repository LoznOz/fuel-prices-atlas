"""Routine timer composition over existing native clients and typed adapters."""
from .routine_sequence import reversed_events,sequence_tip
from .startup_observer import observed, phase, note, lock_wait, run_executor, sync_lock, acquisition
import asyncio,time,threading
from homeassistant.config_entries import ConfigEntryState
from copy import deepcopy
from contextlib import contextmanager
from functools import wraps
from dataclasses import replace
from datetime import UTC,datetime,timedelta
from pathlib import Path
from types import SimpleNamespace
from .const import DOMAIN
from .routine_policy import KEY,OPTION,POLICIES,WINDOW,parse,utc
from .routine_storage import Store,BudgetHold,FRESH_INTENT
from . import recovery_runtime as recovery
from . import onegov_combined as combined,processing_diagnostics as diagnostic
from . import admission_diagnostics as admission,admission_storage
from . import provider_compliance as compliance,provider_snapshots as snapshots
from . import vic_lifecycle
from . import fuelcheck_consumer as family
from .fuelcheck_runtime import HOST as FAMILY
from .provider_runtime import HOST as INDEPENDENT
from .local_installation import KEY as INSTALLATION
from ._vendor.nsw_tas_fuel.diagnostics import parse_retry_after
from .core_bridge import core_module
network_budget=core_module('network_budget')
MAINTENANCE_MIN_INTERVAL=300.0  # Per provider, monotonic seconds.

def serialized(method):
    @wraps(method)
    def wrapped(self,*args,**kwargs):
        with sync_lock(getattr(self,'hass',None),'routine_lock',self._io_lock):
            return method(self,*args,**kwargs)
    return wrapped

class ObservedSession:
    _fpa_diagnostic_dispatch_observed=True
    """One middleware handoff per reservation; no retry/redirect or secret log."""
    def __init__(self,session,host,provider):
        self.session=session;self.host=host;self.provider=provider
        self.generation=host.generations.get(provider,0)
    def get(self,*args,**kwargs):return self.request('GET',*args,**kwargs)
    def request(self,*args,**kwargs):
        called=False;host=self.host;p=self.provider
        lifecycle=kwargs.pop('lifecycle',None)
        previous=tuple(kwargs.pop('middlewares',()))
        def permitted():
            allowed=(host.enabled(p) and self.generation==host.generations.get(p,0)
                     and (p!='NT' or host.nt_engine is not None and host.nt_engine.active()))
            if p=='NSW':
                try:compliance.require_legacy_transport_guard(p,lambda:allowed)
                except compliance.ComplianceError:return False
            return allowed
        async def observe(request,handler):
            nonlocal called
            if called or not permitted():raise ValueError('routine_dispatch_not_authorized')
            called=True;store=host.stores[p]
            persist=host.drained_io if p in ('NSW','VIC','QLD','NT') else host.io
            try:identity=await network_budget.local_io(persist(store.handoff_latest,host.clock()))
            except Exception as error:
                if p=='QLD' and not (type(error) is ValueError and error.args==('routine_reservation_required',)):
                    host.qld_accounting_failure('handoff',error)
                if p=='NSW' and isinstance(error,network_budget.LocalOperationTimeout):
                    from ._vendor.nsw_tas_fuel.client import NSWFuelApiClientLocalProcessingError
                    raise NSWFuelApiClientLocalProcessingError('local handoff timed out') from None
                raise
            if not permitted():raise ValueError('routine_dispatch_not_authorized')
            response=await handler(request)
            retry=parse_retry_after(response.headers.get('Retry-After'))
            received=utc(host.clock())
            try:
                await network_budget.local_io(persist(store.response,identity,response.status,received,received+timedelta(seconds=retry) if retry is not None else None))
            except (Exception, asyncio.CancelledError) as error:
                if p=='VIC':
                    if not isinstance(error,asyncio.CancelledError):
                        host.errors[p]='vic_response_journal_requires_review'
                    try:response.close()
                    finally:
                        if lifecycle is not None and not isinstance(error,asyncio.CancelledError):
                            await lifecycle.record('headers_uncommitted',http_status=response.status,
                                server_not_before=(received+timedelta(seconds=retry)).isoformat() if retry is not None else None)
                            await lifecycle.fail('response_accounting',error)
                elif p=='NT':
                    response.close()
                elif p=='QLD':
                    if not isinstance(error,asyncio.CancelledError):host.qld_accounting_failure('response',error)
                    response.close()
                elif p=='NSW':
                    response.close()
                    if isinstance(error,network_budget.LocalOperationTimeout):
                        from ._vendor.nsw_tas_fuel.client import NSWFuelApiClientLocalProcessingError
                        raise NSWFuelApiClientLocalProcessingError('local response accounting timed out') from None
                raise
            if retry is not None:host.retry_after[p]=max(host.retry_after.get(p,0),retry)
            return response
        kwargs['middlewares']=(*previous,observe)
        if kwargs.get('allow_redirects') is not False:raise ValueError('routine_redirects_forbidden')
        acquisition(self.host.hass)
        return network_budget.Session(self.session).request(*args,**kwargs)

class View:
    def __init__(self,host,legacy):self.routine=host;self.legacy=legacy
    def __getattr__(self,key):return getattr(self.legacy,key)
    @property
    def snapshots(self):
        active={p:v for p,v in self.routine.snapshots.items() if not self.routine.hass.data[INSTALLATION].options[p]['enabled']}
        return {**self.legacy.snapshots,**active}
    @property
    def states(self):return {**self.legacy.states,**self.routine.consumer_states(include_recovery=False)}
    @property
    def compliance_options(self):
        values=dict(getattr(self.legacy,'compliance_options',{}))
        if 'VIC' in self.routine.stores:values['VIC']=self.routine.controls('VIC')
        return values

class Host:
    def __init__(self,hass,*,clock=lambda:datetime.now(UTC),session_factory=None):
        self.hass=hass;self.clock=clock;self.session_factory=session_factory
        self._io_lock=threading.RLock();self.seed_verified={}
        self.stores={};self.clients={};self.datasets={};self.snapshots={};self.errors={}
        self.retry_after={};self.running=False;self.cancel=None;self.owner=None;self.lock=asyncio.Lock();self.paused=set()
        self.acquisition_owners={}
        self.refreshing={};self.cached_states={};self.next_check={};self.validated=set();self.generations={}
        self.admission_stores={};self.admission_records=[];self.admission_persistence='unavailable';self.admission_maintenance_due=None
        self.recovery_decisions={}
        self._status_history={}
        self.vic_lifecycle_write_failed = False
        self.vic_publication_pending = False
        self.vic_publication_failures = 0
        self.provider_options_locks = {p:asyncio.Lock() for p in ('VIC','QLD','WA','NT')}
        from .nt_snapshots import Cache
        self.nt_engine=None
        self.nt_cache=Cache()
        self.nt_reload=False
        self.wa_engine=None

    @contextmanager
    def acquiring(self,p):
        """Track only the live transaction owner for status, never dispatch authority."""
        owner=(asyncio.current_task(),self.generations.get(p,0))
        self.acquisition_owners[p]=owner
        try:
            yield
        finally:
            if self.acquisition_owners.get(p) is owner:
                self.acquisition_owners.pop(p,None)

    def acquisition_in_progress(self,p):
        owner=self.acquisition_owners.get(p)
        if owner is None:return False
        task,generation=owner
        return bool(self.running and self.enabled(p) and generation==self.generations.get(p,0)
                    and task is not None and not task.done() and not task.cancelling())

    def open_admission(self):
        try:
            path=Path(self.hass.config.path('.storage','fuel_prices_au_validation_v1'))
            if 'NSW' in self.admission_stores:self.admission_stores.pop('NSW').close()
            entry=self.entry('NSW')
            store=admission_storage.Store(path,admission_storage.binding(entry.data['account_id'],entry.data['connection_id']),create=not path.exists())
            self.admission_stores['NSW']=store
            self.admission_records=store.load(utc(self.clock()));self.admission_persistence='available'
            self.admission_maintenance_due=utc(self.clock())+timedelta(hours=1)
        except Exception:
            self.admission_records=[];self.admission_persistence='unavailable'

    def save_admission(self,report):
        # Called under io() in the HA executor. Diagnostic failures cannot change
        # admission, provider dispatch, accounting, cadence or last-good data.
        try:report=deepcopy(admission.validate_report(report))
        except Exception:
            self.admission_persistence='unavailable';return
        self.admission_records=[r for r in self.admission_records if r['correlation_id']!=report['correlation_id']]+[report]
        self.admission_records=self.admission_records[-admission_storage.MAX_ATTEMPTS:]
        try:
            self.admission_stores['NSW'].save(report,utc(self.clock()))
            self.admission_persistence='available'
        except Exception:self.admission_persistence='unavailable'

    def admission_status(self,jurisdiction,now,*,dataset=...):
        # Memory only. No report or private-file read on a consumer getter.
        recent=next((r for r in reversed(self.admission_records) if r['operation']=='full' and timedelta(0)<=now-datetime.fromisoformat(r['retrieval_started_at'])<=admission_storage.MAX_AGE),None)
        domain='NSW' if jurisdiction=='ACT' else jurisdiction
        if dataset is ...:dataset=self.datasets.get(domain)
        result=admission.public_status(recent,jurisdiction,dataset,now)
        if result is not None:result['durable']=self.admission_persistence=='available'
        return result

    def start_admission(self,previous,op,now):
        try:
            audit=admission.Attempt(previous,op,now);self.save_admission(audit.report);return audit
        except Exception:
            self.admission_persistence='unavailable';return None

    def finish_admission(self,audit,at,shape,processing,requests,state,value,previous,finished,observed_text):
        if audit is None:return
        try:
            audit.raw_evidence(observed_text)
            audit.reconcile_outcomes(value)
            data_requests=[r for r in requests if state['pending'].get(r,{}).get('endpoint_operation',state['pending'].get(r,{}).get('operation'))==audit.operation]
            statuses=[state['responses'][r] for r in data_requests if r in state['responses']]
            record=audit.finish(at,shape=shape,processing=processing,requests=requests,
                http_status=statuses[-1] if statuses else None,published=value is not None,previous=previous)
            if finished is not None:record['retrieval_finished_at']=finished.isoformat()
            else:
                response=next((e for e in reversed(state['events']) if e['kind']=='response' and e['request'] in data_requests),None)
                if response is not None:record['retrieval_finished_at']=response['at']
            record['dispatches']=[dict(reservation_id=r,operation=state['pending'][r].get('endpoint_operation',state['pending'][r]['operation']),
                handed_off=r in state['handoffs'],http_status=state['responses'].get(r)) for r in requests if r in state['pending']]
            self.save_admission(record)
        except Exception:self.admission_persistence='unavailable'

    def checkpoint_admission(self,audit,at,shape,processing,requests,state,value,finished,observed_text):
        if audit is None:return
        try:
            audit.raw_evidence(observed_text);audit.reconcile_outcomes(value)
            data=[r for r in requests if state['pending'][r].get('endpoint_operation',state['pending'][r]['operation'])==audit.operation]
            statuses=[state['responses'][r] for r in data if r in state['responses']]
            record=audit.checkpoint(at,shape,processing,requests,statuses[-1] if statuses else None,finished)
            self.save_admission(record)
        except Exception:self.admission_persistence='unavailable'

    def maintain_admission(self,now):
        self.admission_maintenance_due=now+timedelta(hours=1)
        try:
            self.admission_stores['NSW'].load(now) # expires only this diagnostic namespace
        except Exception:self.admission_persistence='unavailable'
        self.admission_records=[r for r in self.admission_records if now-datetime.fromisoformat(r['retrieval_started_at'])<=admission_storage.MAX_AGE]

    def entries(self):return self.hass.config_entries.async_entries(DOMAIN)
    def entry(self,p):
        entries=[e for e in self.entries() if e.data.get('kind')=='provider' and e.data.get('service')==POLICIES[p]['service']]
        if len(entries)!=1:raise ValueError('routine_connection_not_unique')
        return entries[0]
    def options(self,p):return parse(p,self.entry(p).options.get(OPTION))
    def effective_ceiling(self,p):
        from .request_safety import effective, OPTION as SAFETY
        return effective(p,self.stores[p].ceiling,self.entry(p).options.get(SAFETY))

    def routine_request_allowance(self,p,now):
        """Read the effective 31-day limit from loaded accounting, without dispatch or disk I/O."""
        state=self.cached_states.get(p)
        store=self.stores.get(p)
        if state is None or store is None or p in self.errors:return None
        charges=store._charges(state['events'])
        if any(at>now for _,at in charges):return None
        try:limit=self.effective_ceiling(p)
        except (KeyError,TypeError,ValueError):return None
        used=sum(now-WINDOW<at<=now for _,at in charges)
        return {'used':used,'remaining':max(0,limit-used),'limit':limit,'window_days':WINDOW.days}

    def nt_batch_progress(self,recovery):
        from .nt_runtime import bootstrap_progress
        return bootstrap_progress(self,recovery or {})

    @serialized
    def request_safety_snapshot(self):
        from .request_safety import projection, OPTION as SAFETY
        result=[]
        for p,store in self.stores.items():
            state=self.cached_states.get(p)
            if state is None:continue
            try:entry=self.entry(p)
            except ValueError:
                if p in ('WA','NT'):continue
                raise
            # Reuse the same immutable-state charge cache as recovery status.
            if p in ('WA','NT'):
                charges=store._charges(state['events'])
            else:
                self.recovery_status(p)
                charges=self._status_history[p][2]
            result.append(projection(p,store.ceiling,charges,self.clock(),entry.options.get(SAFETY)))
        return result
    def controls(self,p):
        pid=compliance.binding(p)
        if pid is None:return None
        installation=self.hass.data[INSTALLATION]
        return installation.options[p].get('compliance') or compliance.review_for_entry(self.entry(p),pid)
    def enabled(self,p,*,restoring=False):
        try:
            if (not self.running and not restoring or p in self.errors or p in self.paused
                    or p not in self.stores or p not in self.cached_states or not self.options(p)['enabled']):return False
            if self.hass.data[INSTALLATION].options[p]['enabled']:return False
            if p=='NSW' and self.hass.data[INSTALLATION].options['TAS']['enabled']:return False
            pid=compliance.binding(p)
            if pid is not None and compliance.reason(pid,self.controls(p),action='acquire',now=self.clock()):return False
            entry=self.entry(p);origin=self.stores[p].origin
            if p=='WA':
                from .wa_support import WA_ENABLE_OPTION,review_status
                if entry.options.get(WA_ENABLE_OPTION) is not True or review_status(self.hass)!='personal_use_confirmed':
                    return False
            if getattr(entry,'disabled_by',None) is not None:return False
            if (not restoring and getattr(entry,'state',ConfigEntryState.LOADED) is not ConfigEntryState.LOADED):
                return False
            if not self.seed_verified.get(p,False):return False
            return entry.data['account_id']==origin['account'] and entry.data['connection_id']==origin['connection']
        except Exception:return False

    @serialized
    def seed(self,p):
        if p=='NSW':
            legacy=self.hass.data.get(FAMILY)
            if legacy is None:return (),None
            ledger=legacy.store.ledger()
            return tuple((e['kind'],datetime.fromisoformat(e['at'])) for e in ledger.events),legacy.scheduler.datasets.get('NSW')
        legacy=self.hass.data[INDEPENDENT];store=getattr(legacy,'stores',{}).get(p)
        if store is None:return (),None
        events=store._events()[0]
        snapshot=legacy.snapshots.get(p)
        return tuple((e['operation'],datetime.fromisoformat(e['at'])) for e in events),snapshot.documents if snapshot else None

    @serialized
    @observed('routine_prepare')
    def prepare(self,p,options,*,first=False):
        from .startup import report_options
        operation='routine_open_directory';store=None
        try:
            entry=self.entry(p);root=Path(self.hass.config.path('.storage','fuel_prices_au_routine_v1'))
            from .fuelcheck_storage import PrivateDirectory,encode,decode,digest,StorageError
            from .routine_journal import ACTIVE,BODY_RETIREMENT,FENCE
            parent=PrivateDirectory(root,create=first and not root.exists());parent.close()
            operation='routine_read_original_accounting'
            path=root/p;seed,value=self.seed(p)
            legacy=(self.hass.data.get(FAMILY) if p=='NSW' else
                    getattr(self.hass.data.get(INDEPENDENT),'stores',{}).get(p))
            # WA's operational bodies are in two HA storage slots rather than
            # the routine directory. Their presence makes a missing journal
            # ambiguous even when the legacy seed and cache are empty.
            def present(path):
                try:path.lstat()
                except FileNotFoundError:return False
                return True
            wa_slots=False
            vic_evidence=False
            if p=='WA':
                connection=entry.data['connection_id']
                if type(connection) is not str or not connection or any(c in connection for c in '/\\:'):
                    raise StorageError('routine_fresh_connection_invalid')
                wa_slots=any(present(Path(self.hass.config.path('.storage',
                    f'fuel_prices_atlas.wa_cache_{connection}_{slot}'))) for slot in (0,1))
                if wa_slots and not path.exists():
                    raise StorageError('wa_original_routine_accounting_missing')
            if p=='VIC':
                # These independent receipts may outlive a lost routine store.
                # Never create fresh accounting over evidence of an unknown
                # earlier VIC origin, including a broken link.
                vic_evidence=any(present(root/name) for name in ('VIC-lifecycle','VIC-replay'))
                if vic_evidence and not present(path):
                    raise StorageError('vic_original_routine_evidence_missing')
            operation='routine_open_store'
            def initial_load(candidate,state):
                nonlocal operation
                operation='routine_restore_cache'
                self.load(p,candidate,_initial_state=state)
            fresh=legacy is None and value is None and not wa_slots and not seed
            marker=f'{p}-fresh-housekeeping-intent.json';ready=f'{p}-fresh-housekeeping-ready.json'
            parent=PrivateDirectory(root)
            try:
                with parent.locked():
                    if p=='VIC':
                        # Recheck under the fresh-initialization parent lock;
                        # an earlier observation is not a durable authority.
                        vic_evidence=any(present(root/name) for name in ('VIC-lifecycle','VIC-replay'))
                        if vic_evidence and not present(path):
                            raise StorageError('vic_original_routine_evidence_missing')
                    names=parent.names();intent=None;completed=False
                    if marker in names:
                        intent=decode(parent.read(marker))
                        if (type(intent) is not dict or set(intent)!={'schema','provider','account','connection','ceiling'}
                            or intent['schema']!='fpa.routine.parent-fresh.v1' or intent['provider']!=p
                            or intent['account']!=entry.data['account_id'] or intent['connection']!=entry.data['connection_id']
                            or type(intent['ceiling']) is not int or options['rolling_limit']>intent['ceiling']):
                            raise StorageError('routine_fresh_parent_intent_invalid')
                        completed=ready in names
                        if completed and decode(parent.read(ready))!=dict(schema='fpa.routine.parent-ready.v1',intent=digest(encode(intent))):
                            raise StorageError('routine_fresh_parent_ready_invalid')
                        if completed and (not path.exists() or not path.with_name(p+'-journal-v2').exists()):
                            raise StorageError('routine_fresh_completed_store_missing')
                        if completed and not all(present(item) for item in
                            (path/FENCE,path.with_name(p+'-journal-v2')/ACTIVE,path.with_name(p+'-journal-v2')/BODY_RETIREMENT)):
                            raise StorageError('routine_fresh_completed_authority_missing')
                        if not completed and not fresh:
                            raise StorageError('routine_fresh_parent_state_changed')
                    elif ready in names:
                        raise StorageError('routine_fresh_parent_intent_missing')
                    elif first and fresh and not path.exists():
                        if path.with_name(p+'-journal-v2').exists():raise StorageError('routine_fresh_journal_ambiguous')
                        intent=dict(schema='fpa.routine.parent-fresh.v1',provider=p,account=entry.data['account_id'],
                                    connection=entry.data['connection_id'],ceiling=options['rolling_limit'])
                        parent.write_once(marker,encode(intent))
                        if decode(parent.read(marker))!=intent:raise StorageError('routine_fresh_parent_intent_unverified')
                    pending=intent is not None and not completed
                    if p=='VIC' and pending and vic_evidence:
                        raise StorageError('vic_original_routine_evidence_missing')
                    create=(first or pending) and not path.exists()
                    if pending and create and path.with_name(p+'-journal-v2').exists():
                        raise StorageError('routine_fresh_journal_ambiguous')
                    store=Store(path,p,entry.data['account_id'],entry.data['connection_id'],options['rolling_limit'],
                        create=create,seed=seed,compliance_controls=self.controls(p),
                        _initial_load=initial_load if not first else None,auto_fresh=fresh,
                        fresh_recovery=pending and not create)
                    if intent is not None:
                        exists=getattr(store.io,'exists',None)
                        if not (exists(FRESH_INTENT) if exists else FRESH_INTENT in store.io.names()):
                            raise StorageError('routine_fresh_intent_missing')
                    if pending:
                        confirmation=dict(schema='fpa.routine.parent-ready.v1',intent=digest(encode(intent)))
                        parent.write_once(ready,encode(confirmation))
                        if decode(parent.read(ready))!=confirmation:raise StorageError('routine_fresh_parent_ready_unverified')
            finally:parent.close()
            if first and value is not None and p!='WA':
                operation='routine_seed_cache'
                store.seed_cache(value,self.clock())
            operation='routine_restore_cache'
            if first:self.load(p,store)
            if p=='NSW':self.open_admission()
        except BaseException as error:
            if isinstance(error,Exception):report_options(self.hass,p,operation,error)
            if store is not None:store.close()
            raise
        old=self.stores.get(p);self.stores[p]=store
        store.dispatch_guard=lambda op,at,state,charges:self.recheck_dispatch(p,op,at,state,charges)
        if old is not None:old.close()
        self.seed_verified[p]=True
        self.errors.pop(p,None)
        return store

    @serialized
    @observed('routine_load')
    def load(self,p,store,*,_initial_state=None):
        state=store.state() if _initial_state is None else _initial_state
        if p=='WA':
            self.cached_states[p]=state
            return
        value=store.load_cache(state=state)
        if p=='NT':
            from .nt_snapshots import Cache,restore
            value,snapshot=restore(value or Cache())
            self.nt_cache=value
            if snapshot is None:self.snapshots.pop('NT',None)
            else:self.snapshots['NT']=snapshot
            self.nt_reload=False
        elif p=='NSW':
            if value is not None:
                for d in combined.wrap(value).datasets:self.datasets[d.acquisition.selector]=d
        elif p=='VIC':
            from .vic_beta import cache,admit
            restored=cache(value);accepted=restored.accepted
            if accepted:
                validated=getattr(store,'_validated_vic_load',None)
                self.snapshots[p]=validated[1] if validated is not None and validated[0] is accepted else admit(
                    accepted,metadata=restored.metadata,identity_namespace=restored.identity_namespace)
        elif value is not None:
            if set(d.envelope.operation for d in value)==set(POLICIES[p]['operations']):
                self.snapshots[p]=snapshots.build_qld(value)
        self.cached_states[p]=state

    def restore(self):
        for p in POLICIES:
            with phase(self.hass,'routine_provider_restore',provider=p):
                try:
                    entry=self.entry(p)
                    if p=='WA' and not Path(self.hass.config.path('.storage','fuel_prices_au_routine_v1','WA')).is_dir():
                        continue
                    if OPTION in entry.options:
                        store=self.prepare(p,self.read_options_for_apply(p))
                        if POLICIES[p].get('pretransport_operations') and self.enabled(p,restoring=True):
                            self.reconcile_pretransport(p,self.cached_states[p],utc(self.clock()),restoring=True)
                        if p=='VIC' and self.enabled(p,restoring=True):
                            self.reconcile_vic(store,self.cached_states[p],utc(self.clock()),restoring=True)
                        if p=='VIC':
                            from .vic_replay import reconcile
                            try:
                                if reconcile(store,self.cached_states[p],utc(self.clock())):self.load(p,store)
                            except Exception as error:
                                from .startup import report_options
                                report_options(self.hass,p,'vic_local_replay',error)
                                self.errors[p]='vic_local_replay_requires_review'
                        if p=='QLD' and self.enabled(p,restoring=True):
                            self.reconcile_qld(store,self.cached_states[p],store._charges(self.cached_states[p]['events']),
                                               utc(self.clock()),restoring=True)
                except Exception:
                    # Missing connections are ordinary; an existing configured
                    # operational scope with missing/corrupt originals is a hold.
                    try:configured=OPTION in self.entry(p).options
                    except ValueError:configured=False
                    if configured:
                        self.errors[p]='routine_storage_requires_review'
                        note('held_for_review')
        # Restore the diagnostic sidecar independently of old bodies/journals.
        try:configured=OPTION in self.entry('NSW').options
        except ValueError:configured=False
        if configured and 'NSW' not in self.admission_stores:self.open_admission()

    def source(self,original):
        datasets={d.acquisition.selector:d for d in original.datasets};datasets.update(self.datasets)
        return family.Source(tuple(datasets.values()))
    def view(self,legacy):return View(self,legacy)
    def consumer_states(self,*,include_recovery=True):
        result={}
        for p in self.stores:
            state=self.cached_states.get(p)
            if state is None:
                result[p]={'status':'unavailable','requires_review':True};continue
            failed=bool(state['cycles'] and state['cycles'][-1]['outcome']!='success')
            replay=self.stores[p].local_replay if p=='VIC' else None
            if replay and replay['request_id'] in state['cycles'][-1]['requests']:failed=False
            try:configured=self.options(p)['enabled']
            except ValueError:
                if p in ('WA','NT'):continue
                raise
            result[p]={'automatic_updates_configured':configured,'status':'invalid_auth' if state['hold']=='invalid_auth' else 'acquisition_failed' if failed else 'acquired' if state['cache'] else 'not_fetched',
                'requires_review':bool(p in self.errors or state['pending'] or state['hold']),
                'acquisition_in_progress':self.acquisition_in_progress(p)}
            # Compliance, row admission and source notices need these cheap
            # facts only. Full recovery details belong to explicit status reads.
            if include_recovery and p!='WA':result[p]['recovery']=self.recovery_status(p)
            if p=='NT':
                result[p].update(refreshing_operation=self.refreshing.get(p),
                    accepted_batches=max(0,len(self.nt_cache.accepted)-1),
                    staged_batches=max(0,len(self.nt_cache.pending)-1))
                if include_recovery:
                    result[p]['nt_batch_progress']=self.nt_batch_progress(result[p]['recovery'])
                if not state['hold'] and not failed and not self.nt_cache.accepted:
                    result[p]['status']='not_fetched'
            if p=='WA':
                operational=self.recovery_status(p)
                result[p]['status']=operational['fetch_status']
                result[p]['acquisition_in_progress']=operational['acquisition_in_progress']
                result[p]['requires_review']=operational['operator_intervention_required']
                if include_recovery:result[p]['recovery']=operational
                result[p]['refreshing_operation']=None
        if 'VIC' in result:
            state=self.cached_states['VIC']
            latest=state['cycles'][-1].get('processing_diagnostic') if state['cycles'] else None
            from .vic_beta import bootstrap
            result['VIC'].update(last_processing_diagnostic=latest,refreshing_operation=self.refreshing.get('VIC'),
                bootstrap_progress=bootstrap(state,self.refreshing.get('VIC'),replay=self.stores['VIC'].local_replay))
        if 'QLD' in result:
            result['QLD']['refreshing_operation']=self.refreshing.get('QLD')
        if 'NSW' in result:
            state=self.cached_states.get('NSW')
            if state is None:return result
            outcomes=(state['cache'] or {}).get('outcomes',{})
            shared=dict(result['NSW'])
            transport_failed=bool(state['cycles'] and state['cycles'][-1]['outcome'] not in ('success','partial_jurisdiction_retained'))
            for domain in ('NSW','TAS'):
                latest=outcomes.get(domain+':full',{})
                if transport_failed:
                    status=shared['status']
                elif latest.get('status')=='accepted':
                    status='acquired' if domain in self.datasets else 'not_fetched'
                else:
                    status=latest.get('status',shared['status'] if domain=='NSW' else 'not_fetched')
                result[domain]={**shared,'status':status}
        return result

    def _session(self,p):
        from homeassistant.helpers.aiohttp_client import async_get_clientsession
        session=self.session_factory(p) if self.session_factory else async_get_clientsession(self.hass)
        return ObservedSession(session,self,p)
    def _client(self,p):
        entry=self.entry(p);store=self.stores[p]
        if p=='NSW':
            from ._vendor.nsw_tas_fuel.client import NSWFuelApiClient,NSWFuelApiClientLocalProcessingError
            values=entry.data['credentials']
            client=NSWFuelApiClient(self._session(p),values['client_id'],values['client_secret'])
            generation=self.generations.get(p,0)
            def reserve(kind,selector):
                if selector!='NSW|TAS' or not self.enabled(p) or generation!=self.generations.get(p,0):raise ValueError('routine_selector_not_authorized')
                compliance.require_legacy_transport_guard(p,lambda:self.enabled(p) and generation==self.generations.get(p,0))
                # OAuth is not scheduled independently. A new token can be
                # needed after restart; every such attempt still spends budget.
                selected=self.recovery_decisions.get(p)
                gap=(timedelta(seconds=60) if kind=='oauth' else timedelta(hours=self.options(p)['catalogue_hours']) if kind=='reference' else
                    timedelta(hours=1) if selected and selected.affected_members else timedelta(minutes=self.options(p)['price_minutes']))
                with sync_lock(self.hass,'routine_lock',self._io_lock):
                    self.verify_seed(p)
                    compliance.require_legacy_transport_guard(p,lambda:self.enabled(p) and generation==self.generations.get(p,0))
                    store.reserve(kind,self.clock(),gap,
                        guarded_transport=kind in POLICIES[p].get('pretransport_operations',()))
                    self.cached_states[p]=store.state()
            async def reserve_bounded(callback,*args):
                try:return await network_budget.local_io(self.drained_io(callback,*args))
                except network_budget.LocalOperationTimeout:
                    raise NSWFuelApiClientLocalProcessingError('local operation timed out') from None
            async def process_bounded(callback,*args):
                try:return await network_budget.local_thread(callback,*args)
                except network_budget.LocalOperationTimeout:
                    raise NSWFuelApiClientLocalProcessingError('local operation timed out') from None
            client.claim_full_transport(reserve,executor=reserve_bounded,
                processing_executor=process_bounded)
        else:
            from .provider_transport import Client
            persist=self.drained_io if p in ('VIC','QLD') else self.io
            client=Client(p,self._session(p),store,dict(entry.data['credentials']),persist,clock=self.clock,enabled=True)
        self.clients[p]=client
        return client

    async def io(self,fn,*args):
        def run():
            with sync_lock(self.hass,'routine_lock',self._io_lock):return fn(*args)
        return await run_executor(self.hass,'routine_io',run)

    async def drained_io(self,fn,*args):
        """Drain the executor write before a cancelled cycle releases ownership."""
        task=asyncio.create_task(self.io(fn,*args))
        cancelled=None
        while not task.done():
            try:
                await asyncio.shield(task)
            except asyncio.CancelledError as error:
                cancelled=error
            except Exception:
                if cancelled is None:raise
        if cancelled is not None:
            if not task.cancelled():task.exception()
            raise cancelled
        return task.result()

    vic_io=drained_io  # Existing VIC lifecycle callback interface.

    def qld_accounting_failure(self,operation,error):
        from .startup import report_options
        self.errors['QLD']='qld_'+operation+'_journal_requires_review'
        report_options(self.hass,'QLD','qld_'+operation+'_accounting',error)

    @serialized
    def reconcile_pretransport(self,p,state,now,*,restoring=False):
        """Close only positively guarded, never-handed-off data reservations."""
        if (not POLICIES[p].get('pretransport_operations') or not state['pending']
                or not self.enabled(p,restoring=restoring) or p in self.acquisition_owners):
            return state
        store=self.stores[p];generation=self.generations.get(p,0)
        try:
            self.verify_seed(p)
            fresh=store.state()
            if len(fresh['pending'])!=1:return fresh
            identity,event=next(iter(fresh['pending'].items()))
            operation=event.get('endpoint_operation',event['operation'])
            # Cheap rejection only; no proof or trust is minted before the
            # retained cohort and complete journal are actually verified.
            if (event.get('transport_guard') is None or identity!=sequence_tip(fresh)
                    or identity in fresh['handoffs'] or identity in fresh['responses']
                    or operation not in POLICIES[p]['pretransport_operations']):
                return fresh
            retained=store.load_cache(state=fresh)
            if p=='NT':
                from .nt_snapshots import Cache,restore
                # Verify the retained cohort; do not publish it, advance its
                # first-price clock or discard staged price batches.
                verified,_=restore(retained or Cache())
                if operation=='prices' and not (verified.pending or verified.accepted):
                    raise ValueError('routine_pretransport_cohort_unverified')
            if (generation!=self.generations.get(p,0) or not self.enabled(p,restoring=restoring)
                    or p in self.acquisition_owners):
                return fresh
            proof=store.pretransport_candidate(now,cohort_verified=True,owner_active=False)
            if (proof is None or proof.request_id!=identity or proof.operation!=operation
                    or proof.reserved_at!=datetime.fromisoformat(event['at'])):
                return store.state()
            processing={'request_id':proof.request_id,'operation':proof.operation,'reason_code':'pretransport_guard_verified',
                'lifecycle_outcome':'interrupted_before_handoff','last_verified_stage':'reservation',
                'reconciled':True,'charge_retained':True,
                'minimum_not_before':proof.minimum_not_before.isoformat()}
            deadlines=[now+timedelta(seconds=60),*store.pretransport_deadlines(fresh,proof)]
            scheduling=None
            if p=='NSW':
                event=fresh['pending'][proof.request_id]
                reserved=event.get('recovery_reservation')
                if reserved is not None and (type(reserved) is not dict
                        or reserved.get('schema')!='fpa.recovery.schedule.v1'
                        or reserved.get('purpose') not in ('initial','recovery','normal')
                        or type(reserved.get('attempts_used')) is not int or reserved['attempts_used']<0):
                    raise ValueError('routine_pretransport_schedule_unverified')
                charges=store._charges(fresh['events'])
                selected=recovery.decision(self,p,{**fresh,'pending':{}},charges,
                    self.effective_ceiling(p),now,restoring=restoring)
                legacy=recovery.journal_facts(fresh,p,recovery.policy(p,self.options(p)))['legacy']
                if legacy is not None:deadlines.append(legacy)
                purpose=reserved['purpose'] if reserved is not None else 'normal'
                used=reserved['attempts_used']-int(purpose=='recovery') if reserved is not None else selected.attempts_used
                if used<0:raise ValueError('routine_pretransport_schedule_unverified')
                selected=replace(selected,mode=purpose,attempts_used=used)
                scheduling=recovery.evidence(self,p,selected,proof.operation,'interrupted_before_handoff',
                    now,0,None,None,processing,fresh)
                if reserved is not None:
                    scheduling['recovery_episode']=reserved['recovery_episode']
                deadlines.append(now+timedelta(seconds=scheduling['local_delay_seconds']))
            store.complete([proof.request_id],proof.operation,'interrupted_before_handoff',now,max(deadlines),
                processing_diagnostic=processing,scheduling=scheduling,pretransport=proof,
                commit_guard=lambda:self.stores.get(p) is store and generation==self.generations.get(p,0)
                    and self.enabled(p,restoring=restoring) and p not in self.acquisition_owners)
            result=store.state()
            self.cached_states[p]=result
            return result
        except BudgetHold:
            # Options/unload may retire this owner while its worker verifies
            # evidence. Leave the original reservation for the next live owner.
            return state
        except Exception as error:
            from .startup import report_options
            self.errors[p]=p.lower()+'_pretransport_requires_review'
            report_options(self.hass,p,'pretransport_reconciliation',error)
            return state

    @serialized
    def reconcile_qld(self,store,state,charges,now,*,restoring=False):
        """Close only a verified, lone reservation that never reached handoff."""
        pending=state['pending']
        if len(pending)!=1 or state['hold'] or not self.enabled('QLD',restoring=restoring):return state
        request,event=next(iter(pending.items()))
        if request!=sequence_tip(state) or request in state['handoffs'] or request in state['responses']:return state
        if any(at>now for _,at in charges):return state
        try:
            self.verify_seed('QLD')
            candidate=recovery.decision(self,'QLD',{**state,'pending':{}},charges,store.ceiling,now,restoring=restoring)
            purpose=event.get('recovery_reservation',{}).get('purpose')
            if purpose not in ('initial','recovery','normal') or (candidate.affected_members and purpose=='initial'):
                purpose='recovery' if candidate.affected_members else 'normal'
            candidate=replace(candidate,mode=purpose)
            operation=event['operation'];outcome='interrupted_before_handoff'
            processing={'operation':operation,'reason_code':'qld_reservation_without_handoff',
                        'lifecycle_outcome':outcome,'last_verified_stage':'reservation','reconciled':True}
            scheduling=recovery.evidence(self,'QLD',candidate,operation,outcome,now,0,None,None,processing,state)
            store.complete([request],operation,outcome,now,now+timedelta(seconds=scheduling['local_delay_seconds']),
                processing_diagnostic=processing,scheduling=scheduling,unhanded_only=True)
            state=store.state()
            self.cached_states['QLD']=state
        except Exception as error:
            self.qld_accounting_failure('reconciliation',error)
        return state

    def reconcile_vic(self,store,state,now,*,restoring=False):
        if not state['pending'] or state['hold']:
            return state
        try:
            if not self.enabled('VIC',restoring=restoring):return state
            self.verify_seed('VIC')
            before=state['cache']
            state=vic_lifecycle.reconcile(self,store,state,now,restoring=restoring)
            self.cached_states['VIC']=state
            if state['cache'] != before:
                self.load('VIC',store)
                self.vic_publication_pending=not restoring
        except Exception:
            self.errors['VIC']='vic_reconciliation_requires_review'
        return self.cached_states['VIC']

    def verify_seed(self,p):
        original,_=self.seed(p)
        expected=[dict(operation=op,at=utc(at).isoformat()) for op,at in original]
        self.seed_verified[p]=self.stores[p].origin['seed']==expected
        if not self.seed_verified[p]:raise ValueError('routine_original_accounting_changed')

    def recheck_dispatch(self,p,op,at,state=None,charges=None):
        self.verify_seed(p)
        if not self.enabled(p):raise BudgetHold('routine_dispatch_not_authorized')
        store=self.stores[p]
        if state is None or charges is None:state,charges=store.read_accounting()
        if sum(utc(at)-timedelta(days=31)<stamp<=utc(at) for _,stamp in charges)>=self.effective_ceiling(p):
            raise BudgetHold('routine_personal_budget_exhausted')
        if any(e['kind']=='response' and e.get('server_not_before') and
            datetime.fromisoformat(e['server_not_before'])>utc(at) for e in state['events']):
            raise BudgetHold('routine_server_cooldown')
        if p in ('WA','NT'):return None
        chosen=self.recovery_decisions.get(p)
        if chosen is None or not chosen.affected_members or chosen.mode=='normal' and chosen.operation=='reference':return None
        # The maintained client owns one OAuth + full transaction. Only its
        # current OAuth reservation is exempt from the uncertain-cycle hold.
        manual_inflight=None
        if p=='NSW' and op=='full':
            own={r:e for r,e in state['pending'].items() if e['operation']=='oauth'}
            if own and len(own)==len(state['pending']):
                manual_inflight=next(((e.get('recovery_reservation') or {}).get('manual_grant') for e in own.values()),None)
                state={**state,'pending':{}}
                oauth_times={datetime.fromisoformat(e['at']) for e in own.values()}
                charges=[(kind,t) for kind,t in charges if not (kind=='oauth' and t in oauth_times)]
        fresh=recovery.decision(self,p,state,charges,store.ceiling,utc(at),manual_inflight=manual_inflight)
        if fresh.action!='ready' or op not in (fresh.operation,'oauth' if p=='NSW' and fresh.operation=='full' else fresh.operation):
            raise BudgetHold('routine_recovery_constraint_changed')
        from . import manual_recovery as manual
        grant=manual.inspect(state,p)
        manual_id=(grant['grant'] if fresh.attempts_used>=recovery.policy(p,self.options(p)).max_recovery_attempts
                   and (grant['reservation'] is None or grant['grant']==manual_inflight) else None)
        return dict(schema='fpa.recovery.schedule.v1',purpose=fresh.mode,
            recovery_episode=next((c.get('scheduling',{}).get('recovery_episode') for c in reversed(state['cycles'])
                if c.get('scheduling',{}).get('recovery_episode')),utc(at).isoformat()),
            attempts_used=fresh.attempts_used+int(fresh.mode=='recovery'),
            **({'manual_grant':manual_id} if manual_id is not None else {}))

    @serialized
    def due(self,p,now):
        store=self.stores[p]
        try:self.verify_seed(p)
        except Exception:
            self.seed_verified[p]=False;self.errors[p]='routine_storage_requires_review';return None
        state,charges=store.read_accounting();v=self.options(p)
        self.cached_states[p]=state
        if state['pending'] and POLICIES[p].get('pretransport_operations'):
            state=self.reconcile_pretransport(p,state,now)
            if p in self.errors:return None
        if p=='VIC' and state['pending']:
            state=self.reconcile_vic(store,state,now)
            if p in self.errors or self.vic_publication_pending:return None
        if p=='QLD' and state['pending']:
            state=self.reconcile_qld(store,state,charges,now)
            if p in self.errors:return None
        selected=recovery.decision(self,p,state,charges,self.effective_ceiling(p),now)
        self.recovery_decisions[p]=selected
        if p=='VIC' and selected.state in ('processing_review_required','repeated_validation_failure','deterministic_validation_review'):
            return None
        if selected.affected_members:
            self.next_check[p]=selected.permitted_at or now+timedelta(minutes=1)
            # Preserve the existing independent OneGov catalogue cadence after
            # partial publication. A price-operation floor does not prohibit a
            # normally due reference; a server/legacy/global hold still does.
            last_price=next((c for c in reversed(state['cycles']) if c['operation']=='full'),None)
            if p=='NSW' and selected.action=='wait' and last_price and last_price['outcome']=='partial_jurisdiction_retained':
                blocked=any(c.until and c.until>now and c.code not in ('bounded_recovery_delay','operation_minimum') for c in selected.constraints)
                previous_reference=max((at for op,at in charges if op=='reference'),default=None)
                reference_due=max((previous_reference+timedelta(hours=v['catalogue_hours'])) if previous_reference else now,
                    state['next_due'].get('reference',now))
                if not blocked and reference_due<=now:
                    self.recovery_decisions[p]=replace(selected,mode='normal',operation='reference',permitted_at=now,action='ready')
                    return 'reference'
            return selected.operation if selected.action=='ready' else None
        if any(c.code in ('provider_not_before','retry_after') and c.until and c.until>now for c in selected.constraints):
            self.next_check[p]=selected.permitted_at;return None
        if state['hold'] or state['pending']:
            self.next_check[p]=now+timedelta(days=1);return None
        if state['cycles']:
            last_cycle=state['cycles'][-1]
            isolated_reference=p=='NSW' and last_cycle['operation']=='reference'
            failed=last_cycle['outcome'] not in ('success','partial_jurisdiction_retained')
            if failed and not isolated_reference and now<utc(datetime.fromisoformat(last_cycle['next_due'])):
                self.next_check[p]=utc(datetime.fromisoformat(last_cycle['next_due']));return None
        if any(at>now for op,at in charges):
            self.next_check[p]=now+timedelta(minutes=1);return None
        used=sum(now-timedelta(days=31)<at<=now for op,at in charges)
        if used+(2 if p=='NSW' else 1)>self.effective_ceiling(p):
            self.next_check[p]=min((at+timedelta(days=31) for op,at in charges if now-timedelta(days=31)<at<=now),default=now+timedelta(hours=1))
            return None
        if p=='VIC' and charges and now-max(at for _,at in charges)<timedelta(seconds=60):
            self.next_check[p]=max(at for _,at in charges)+timedelta(seconds=60);return None
        operations=('full','reference') if p=='NSW' else ('brands','types','stations','prices')
        if p=='VIC':
            pending=(state['cache'] or {}).get('pending',[])
            have={e['operation'] for e in pending}
            operations=(tuple(op for op in ('types','stations') if op not in have)+('prices',)
                if have else ('prices','brands','types','stations') if p in self.snapshots else operations)
        # Catalogue cadence is not a hard expiry. A restored, validated full
        # bundle can join fresh prices while daily references wait their turn.
        # Cold/partial caches retain the original bootstrap order. All holds,
        # budgets, per-operation intervals and Retry-After run before selection.
        recent_price=bool(state['cycles'] and state['cycles'][-1]['operation']=='prices' and
            now-utc(datetime.fromisoformat(state['cycles'][-1]['at']))<=timedelta(minutes=2))
        if p=='QLD' and p in self.snapshots and not (v['price_minutes']==1 and recent_price):
            operations=('prices','brands','types','stations')
        candidates=[]
        for op in operations:
            gap=timedelta(minutes=v['price_minutes']) if op in ('full','prices') else timedelta(hours=v['catalogue_hours'])
            previous=max((at for kind,at in charges if kind==op),default=None)
            after=state['next_due'].get(op)
            cycle=next((c for c in reversed(state['cycles']) if c['operation']==op),None)
            if after is not None and cycle is not None and cycle['outcome']!='success' and now<after:
                candidates.append(after);continue
            if previous is None or now-previous>=gap:
                self.next_check[p]=now+timedelta(minutes=1);return op
            candidates.append(previous+gap)
        self.next_check[p]=min(candidates,default=now+timedelta(minutes=1))
        return None

    async def tick_nt(self):
        if not self.enabled('NT'):
            return
        from .nt_runtime import Engine
        try:
            if self.nt_reload:
                await self.drained_io(self.load,'NT',self.stores['NT'])
            if self.cached_states['NT']['pending']:
                await self.drained_io(self.reconcile_pretransport,'NT',self.cached_states['NT'],utc(self.clock()))
                if 'NT' in self.errors:return
            if self.nt_engine is None:
                self.nt_engine=Engine(self,self.stores['NT'],self.entry('NT'))
            await self.nt_engine.tick()
        except asyncio.CancelledError:
            # The drained reservation/finish may have committed before
            # cancellation was raised. Refresh status, without resolving it.
            try:
                self.cached_states['NT']=await self.drained_io(self.stores['NT'].state)
            except Exception:
                self.errors['NT']='nt_acquisition_requires_review'
            self.invalidate_provider('NT')
            self.nt_reload=True
            raise
        except Exception as error:
            from .startup import report_options
            try:
                self.cached_states['NT']=await self.drained_io(self.stores['NT'].state)
            except Exception:
                pass
            self.errors['NT']='nt_acquisition_requires_review'
            self.invalidate_provider('NT')
            report_options(self.hass,'NT','myfuel_nt_acquisition',error)

    async def tick_wa(self):
        from homeassistant.helpers.aiohttp_client import async_get_clientsession
        from homeassistant.helpers.dispatcher import async_dispatcher_send
        from .provider_transport import Client
        from .wa_acquisition import Engine
        from .wa_cache import Cache

        store=self.stores['WA']
        engine=self.wa_engine
        if engine is not None and not self.enabled('WA'):
            engine.status='acquisition_disabled'
            return
        if engine is None:
            try:entry=self.entry('WA')
            except ValueError:return
            generation=self.generations.get('WA',0)

            def authorisation():
                return ('enabled' if self.generations.get('WA',0)==generation and self.enabled('WA')
                        else 'acquisition_disabled')

            def client():
                session=self.session_factory('WA') if self.session_factory else async_get_clientsession(self.hass)
                return Client('WA',network_budget.Session(session),store,{},self.drained_io,clock=self.clock,enabled=True,
                              legacy_compliance_guard=lambda:authorisation()=='enabled')

            engine=self.wa_engine=Engine(store,client,self.drained_io,self.clock,authorisation,
                POLICIES['WA']['operations'],cache=Cache(self.hass,entry.data['connection_id']))
        previous=self.snapshots.get('WA')
        try:
            await engine.tick()
            if self.wa_engine is not engine or engine.closed:return
            if engine.journal_state is not None:self.cached_states['WA']=engine.journal_state
            if engine.snapshot is not None and engine.snapshot is not previous:
                self.snapshots['WA']=engine.snapshot
                async_dispatcher_send(self.hass,'fpa_fuelcheck_family_updated')
        except (ValueError,OSError) as error:
            from .startup import report_options
            self.errors['WA']='wa_acquisition_requires_review'
            report_options(self.hass,'WA','wa_acquisition',error)

    async def tick(self):
        if not self.running:return
        # A slow cycle must not accumulate one waiting timer task per minute.
        # The active cycle retains its lock and all request-time safety checks.
        if self.lock.locked():return
        async with lock_wait(self.hass,'routine_async_lock',self.lock):
            try:
                from .request_safety import notify
                safety_status=await self.hass.async_add_executor_job(self.request_safety_snapshot)
                if not hasattr(self,'_request_warning_levels'):self._request_warning_levels={}
                notify(self.hass,safety_status,self._request_warning_levels)
            except Exception:
                import logging
                logging.getLogger(__name__).warning('FPA request-limit notification unavailable; dispatch enforcement remains active')
            for p in tuple(self.stores):
                if p=='NT':
                    await self.tick_nt()
                    continue
                if p=='WA':
                    await self.tick_wa()
                    continue
                if not self.enabled(p):continue
                store=self.stores[p];store.compliance_controls=self.controls(p)
                if p=='VIC' and self.vic_publication_pending:
                    await self.publish_vic(store)
                    continue
                now=utc(self.clock())
                # Reassess missing/expired data every timer tick. A normal
                # refresh deadline cannot hide loss of cache eligibility.
                domains=await self.vic_io(recovery.domains,self,p,now) if p=='VIC' else recovery.domains(self,p,now)
                missing=any(d.health not in (recovery.m.Health.CURRENT,recovery.m.Health.STALE)
                    and d.coverage in (recovery.m.Coverage.EXPECTED,recovery.m.Coverage.UNKNOWN)
                    for d in domains)
                if p in self.next_check and now<self.next_check[p] and not missing:continue
                op=await self.vic_io(self.due,p,now) if p=='VIC' else await self.hass.async_add_executor_job(self.due,p,now)
                if op is None:continue
                if not self.enabled(p):continue
                before=set((await self.io(store.state))['pending'])
                generation=self.generations.get(p,0)
                with self.acquiring(p):
                    self.retry_after[p]=0;value=None;outcome='success';hold=None;client=None;document=None;original_retained=False
                    stage='preflight';shape=None;processing=None;audit_processing=None;audit=None;previous=None;finished=None;observed_text=None
                    trace=vic_lifecycle.Trace(self,store) if p=='VIC' else None
                    if p=='NSW':
                        previous=combined.Bundle(tuple(d for domain,d in self.datasets.items() if domain in ('NSW','TAS')))
                        audit=await self.io(self.start_admission,previous,op,now)
                    try:
                        client=self.clients.get(p) or self._client(p)
                        if p=='NSW':
                            started=utc(self.clock());mono=time.monotonic()
                            if audit is not None:
                                audit.started=started;audit.report['retrieval_started_at']=started.isoformat()
                            def observe(text,*,error=None):
                                nonlocal stage,shape,processing,observed_text
                                stage='response_document'
                                if type(text) is str:observed_text=text
                                if error is None:shape=diagnostic.structure(text)
                                else:processing=diagnostic.failure(op,stage,error,shape)
                            stage='acquisition'
                            # OAuth and data are separately charged HTTP requests,
                            # but share one cumulative acquisition network budget.
                            async with network_budget.acquisition(30):
                                document=await client.async_combined_document(op,observe_document=observe)
                            stage='clock_validation'
                            finished=utc(self.clock())
                            if finished<started or time.monotonic()<mono:raise ValueError('routine_clock_conflict')
                            raw=document.raw_text.encode('utf-8')
                            stage='cache_load'
                            previous=await self.io(store.load_cache)
                            stage='reference_validation' if op=='reference' else 'full_validation'
                            value=await self.io(lambda:combined.update(previous,raw,started,finished,op,audit=audit))
                            statuses=[v['status'] for k,v in value.outcomes.items() if k.endswith(':'+op)]
                            if 'accepted' not in statuses:outcome='jurisdiction_data_rejected'
                            elif any(v!='accepted' for v in statuses):outcome='partial_jurisdiction_retained'
                        else:
                            self.refreshing[p]=op
                            stage='acquisition'
                            document=await client.acquire(op,lifecycle=trace) if trace else await client.acquire(op)
                            if p=='VIC':
                                from .vic_beta import advance
                                original_retained=True
                                stage='cache_load'
                                old=await self.vic_io(store.load_cache)
                                stage='full_validation' if op=='prices' else 'reference_validation'
                                evidence={}
                                await trace.record('validation_started')
                                value=await self.vic_io(lambda:advance(old,document,evidence=evidence,detected_at=utc(self.clock())))
                            else:
                                stage='document_validation'
                                await self.io(snapshots.validate_document,p,document)
                            if p!='VIC':
                                stage='cache_load'
                                old=(await self.io(store.load_cache)) or ()
                                docs={d.envelope.operation:d for d in old};docs[op]=document;value=tuple(docs.values())
                                if set(docs)==set(POLICIES[p]['operations']):
                                    stage='bundle_validation'
                                    await self.io(snapshots.build_qld,value)
                            else:
                                processing=vic_lifecycle.accepted(document,evidence)
                                await trace.record('validation_completed',**vic_lifecycle.validation_fields(processing))
                        if p=='NSW' and outcome!='success':
                            processing=dict(schema='fpa.processing.diagnostic.v1',operation=op,validation_stage=stage,
                                exception_type=None,diagnostic_code=outcome,response_structure=shape)
                        stage='publication_authorization'
                        if not self.enabled(p) or generation!=self.generations.get(p,0):raise ValueError('routine_stopped_before_publication')
                    except asyncio.CancelledError:
                        self.refreshing.pop(p,None)
                        self.clients.pop(p,None)
                        if trace:
                            self.cached_states[p]=await self.vic_io(store.state)
                            pending=set(self.cached_states[p]['pending'])-before
                            if trace.request_id is None and len(pending)==1:
                                trace.request_id=next(iter(pending))
                            await trace.record('cancelled')
                        elif p in ('NSW','QLD'):
                            self.cached_states[p]=await self.drained_io(store.state)
                        raise
                    except Exception as error:
                        value=None;outcome='processing_or_transport_failure'
                        if p=='NSW':
                            audit_processing=diagnostic.failure(op,stage,error,shape)
                            if processing is None:processing=audit_processing
                        state=await self.io(store.state);current=set(state['pending'])-before
                        statuses=[v for k,v in state['responses'].items() if k in current]
                        if p=='QLD':
                            # Fixed-vocabulary metadata only: never log or store
                            # exception strings, headers, credentials or bodies.
                            from .failure_evidence import describe
                            processing=describe(p,op,stage,error)
                            if len(current)==1:processing['request_id']=next(iter(current))
                            if processing['http_status'] is None and statuses:
                                processing['http_status']=statuses[-1]
                            processing['last_verified_stage']=(
                                'body_complete' if document is not None else
                                'headers_received' if statuses else
                                'handoff' if any(i in state['handoffs'] for i in current) else
                                'reservation' if current else 'preflight')
                            import logging
                            try:logging.getLogger(__name__).warning('FPA acquisition failure: %s',processing)
                            except Exception:pass  # Logging must not interrupt accounting.
                        if p=='VIC':
                            from .vic_beta import failure
                            if trace.failure and trace.failure['failed_stage']=='body_persistence':
                                stage='original_retention'
                                document=trace.document
                            processing=failure(op,stage,error,statuses[-1] if statuses else None,
                                retained=bool((state['cache'] or {}).get('accepted')))
                            processing['lifecycle_outcome']=vic_lifecycle.failure_outcome(
                                stage,trace.phase,statuses[-1] if statuses else None)
                            if getattr(error,'code',None)=='cancelled':
                                processing['lifecycle_outcome']='cancelled'
                                await trace.record('cancelled')
                            if processing['reason_code']=='vic_internal_validation_failure':
                                processing['lifecycle_outcome']='internal_validation_failure'
                                hold='vic_processing_review'
                            if trace.failure:
                                processing['observed_failure']=trace.failure
                                if trace.failure['failure_code']=='content_type_rejected':
                                    processing['lifecycle_outcome']='response_rejected'
                                    processing['reason_code']='vic_response_invalid'
                                elif trace.failure['failed_stage']=='response_accounting':
                                    processing['lifecycle_outcome']='storage_failure'
                            if stage in ('full_validation','reference_validation'):
                                await trace.record('validation_completed',**vic_lifecycle.validation_fields(processing))
                            if trace.last_verified:
                                processing['last_verified_stage']=trace.last_verified
                            if stage!='acquisition' and type(document) is snapshots.Document:
                                processing['response_body_sha256']=document.envelope.body_sha256
                                processing['original_retained']=original_retained
                                processing['response_envelope']=document.envelope.public()
                                processing['retention_verification']='persistent_readback_sha256' if original_retained else 'not_verified'
                        if p in ('NSW','VIC') and processing is not None:
                            processing['request_ids']=sorted(current)
                            # These values come from each connector's closed
                            # diagnostic vocabulary; do not log response shapes,
                            # exception messages or retained source material.
                            safe={'provider':p,'operation':op,'request_ids':sorted(current),
                                'stage':processing.get('validation_stage'),
                                'reason_code':processing.get('reason_code') or processing.get('diagnostic_code'),
                                'exception_type':processing.get('exception_type')}
                            import logging
                            try:logging.getLogger(__name__).warning('FPA acquisition failure: %s',safe)
                            except Exception:pass
                        if statuses and statuses[-1] in (401,403):hold='invalid_auth';outcome='invalid_auth'
                        if p=='VIC' and statuses and statuses[-1] in (301,302,303,307,308,400,404):hold='request_rejected'
                        if p=='VIC' and (stage in ('original_retention','cache_load')
                                          or getattr(error,'code',None)=='clock_anomaly'
                                          or p in self.errors):hold='vic_integrity_review'
                        if not current and not isinstance(error,BudgetHold):self.errors[p]='routine_preflight_requires_review'
                        # A failed data response does not invalidate an otherwise
                        # reusable bearer token. Authentication failures still hold;
                        # unknown/failed OAuth never creates reusable token state.
                        if p!='NSW' or client is None or hold or not client.token_lifecycle['reusable_now']:
                            self.clients.pop(p,None)
                    self.refreshing.pop(p,None)
                    state=await self.io(store.state)
                    if p=='QLD' and p in self.errors:
                        self.cached_states[p]=state
                        continue  # A failed journal write must not become a transport result.
                    requests=sorted(set(state['pending'])-before)
                    if not requests:
                        if p=='NSW':await self.io(self.finish_admission,audit,utc(self.clock()),shape,audit_processing or processing,(),state,None,previous,finished,observed_text)
                        continue # rejected before dispatch/reservation; never invent a charge
                    at=utc(self.clock());v=self.options(p)
                    if p=='NSW':await self.io(self.checkpoint_admission,audit,at,shape,audit_processing or processing,requests,state,value,finished,observed_text)
                    seconds=v['price_minutes']*60 if op in ('full','prices') else v['catalogue_hours']*3600
                    failures=sum(e['outcome'] not in ('success','partial_jurisdiction_retained') for e in state['cycles'][-4:])
                    base=min(seconds,v['price_minutes']*60)
                    delay=max(base*2**min(failures+1,4) if outcome not in ('success','partial_jurisdiction_retained') else seconds,self.retry_after[p])
                    scheduling=recovery.evidence(self,p,self.recovery_decisions.get(p),op,outcome,at,self.retry_after[p],value,document,processing,state)
                    scheduling['normal_refresh_delay_seconds']=base*2**min(failures+1,4) if outcome not in ('success','partial_jurisdiction_retained') else seconds
                    # New provenance separates local recovery delay from server
                    # holds. Old combined next_due events remain byte-for-byte.
                    if self.recovery_decisions[p].affected_members:
                        delay=max(scheduling['local_delay_seconds'],self.retry_after[p])
                        minimum=next(o.floor for o in recovery.policy(p,v).operations if o.name==op)
                        charges=await self.io(store.charges)
                        previous_request_at=max((when for kind,when in charges if kind==op),default=at)
                        delay=max(delay,(previous_request_at+minimum-at).total_seconds())
                    try:
                        if trace and value is not None:
                            self.vic_publication_pending=True
                            await trace.record('publication_started')
                        persist=self.drained_io if trace or p in ('NSW','QLD') else self.io
                        def commit():
                            stopped=p in ('NSW','VIC','QLD') and value is not None and (not self.enabled(p)
                                or store is not self.stores.get(p) or generation!=self.generations.get(p,0))
                            if stopped:
                                if trace:raise BudgetHold('routine_stopped_before_publication')
                                failed={'operation':op,'reason_code':p.lower()+'_stopped_before_publication',
                                        'lifecycle_outcome':'cancelled','last_verified_stage':'validation_completed'}
                                schedule=recovery.evidence(self,p,self.recovery_decisions.get(p),op,'cancelled',at,
                                                           self.retry_after[p],None,document,failed,state)
                                store.complete(requests,op,'cancelled',at,at+timedelta(seconds=schedule['local_delay_seconds']),
                                    processing_diagnostic=failed,scheduling=schedule,
                                    **({'oauth_lifecycle':client.token_lifecycle} if p=='NSW' and client is not None else {}))
                                return False
                            store.complete(requests,op,outcome,at,at+timedelta(seconds=delay),value=value,hold=hold,
                                oauth_lifecycle=client.token_lifecycle if p=='NSW' and client is not None else None,
                                processing_diagnostic=processing,scheduling=scheduling)
                            return True
                        committed=await persist(commit)
                        if p=='NSW' and not committed:
                            value=None
                            processing=diagnostic.failure(op,'publication_authorization',ValueError('routine_stopped_before_publication'),shape)
                    except (Exception, asyncio.CancelledError) as error:
                        if not trace:
                            if p=='QLD' and not isinstance(error,asyncio.CancelledError):
                                self.qld_accounting_failure('finish',error)
                                continue
                            raise
                        self.vic_publication_pending=True
                        if not isinstance(error,asyncio.CancelledError):
                            await trace.fail('publication_commit',error)
                        await trace.record('cancelled' if isinstance(error,asyncio.CancelledError) else 'publication_interrupted')
                        if isinstance(error,asyncio.CancelledError):raise
                        continue
                    finally:
                        # An interrupted durable commit is ambiguous. Refresh the
                        # projection so recovery sees its unresolved reservation;
                        # never manufacture a finish or retry through this hold.
                        try:
                            self.cached_states[p]=await (self.drained_io(store.state) if trace or p in ('NSW','QLD') else self.io(store.state))
                        except Exception as error:
                            if not trace:
                                if p=='QLD':
                                    self.qld_accounting_failure('state',error)
                                else:raise
                            else:self.errors[p]='vic_accounting_requires_review'
                        if trace and self.cached_states[p]['pending']:
                            self.vic_publication_pending=False
                    if p=='NSW':await self.io(self.finish_admission,audit,at,shape,audit_processing or processing,requests,state,value,previous,finished,observed_text)
                    if p=='QLD' and p in self.errors:continue
                    self.next_check.pop(p,None)
                    if value is not None and committed:
                        if p=='NSW':
                            await self.publish_nsw(store,generation)
                            continue
                        if trace:
                            self.vic_publication_pending=True
                            await self.publish_vic(store,trace,generation)
                            continue
                        await self.io(self.load,p,store)
                        if generation==self.generations.get(p,0):self.validated.add(p)
                        if self.owner is not None:
                            await family.setup(self.hass,self.owner)
                            from homeassistant.helpers.dispatcher import async_dispatcher_send
                            async_dispatcher_send(self.hass,'fpa_fuelcheck_family_updated')
            now=utc(self.clock())
            if self.admission_stores and (self.admission_maintenance_due is None or now>=self.admission_maintenance_due):
                await self.io(self.maintain_admission,now)

    async def publish_nsw(self,store,generation):
        """Prepare off-loop; publish atomically on HA's loop under live ownership."""
        def current():
            return (self.enabled('NSW') and self.stores.get('NSW') is store
                    and self.generations.get('NSW',0)==generation)
        def prepare():
            state=store.state();value=store.load_cache(state=state)
            return state,tuple(combined.wrap(value).datasets) if value is not None else ()
        state,datasets=await self.io(prepare)
        if not current():return False
        # No await between the ownership check and the in-memory publication.
        self.datasets.update({dataset.acquisition.selector:dataset for dataset in datasets})
        self.cached_states['NSW']=state;self.validated.add('NSW')
        owner=self.owner
        if owner is not None:
            def consumer_current():return self.owner is owner and current()
            await family.setup(self.hass,owner,still_current=consumer_current)
            if not consumer_current():return False
            from homeassistant.helpers.dispatcher import async_dispatcher_send
            async_dispatcher_send(self.hass,'fpa_fuelcheck_family_updated')
        return True

    async def publish_vic(self,store,trace=None,generation=None):
        if store is not self.stores.get('VIC'):
            return
        owner=self.owner
        epoch=self.generations.get('VIC',0) if generation is None else generation

        def current():
            return (self.owner is owner and store is self.stores.get('VIC') and self.enabled('VIC')
                    and epoch==self.generations.get('VIC',0))

        try:
            await self.vic_io(self.load,'VIC',store)
            if self.cached_states['VIC']['pending']:
                self.vic_publication_pending=False
                return
            if trace is None:
                cycles=self.cached_states['VIC']['cycles']
                if cycles and cycles[-1].get('cache') is not None:
                    trace=vic_lifecycle.Trace(self,store)
                    trace.request_id=cycles[-1]['requests'][0]
            if current():
                if owner is not None:
                    await family.setup(self.hass,owner,still_current=current)
                    if not current():return
                    from homeassistant.helpers.dispatcher import async_dispatcher_send
                    async_dispatcher_send(self.hass,'fpa_fuelcheck_family_updated')
                if generation is not None:self.validated.add('VIC')
                if trace:await trace.record('publication_completed')
        except asyncio.CancelledError:
            if trace:await trace.record('cancelled')
            raise
        except Exception as error:
            if trace:await trace.fail('consumer_publication',error)
            if trace:await trace.record('publication_interrupted')
            self.vic_publication_failures+=1
            if self.vic_publication_failures>=2:
                self.errors['VIC']='vic_publication_requires_review'
        else:
            self.vic_publication_pending=False
            self.vic_publication_failures=0

    def next_maintenance_provider(self,now=None):
        """Select one due loaded store without delaying the acquisition timer."""
        now=time.monotonic() if now is None else now
        stores=tuple(self.stores.items())
        if not stores:return None
        last=getattr(self,'_maintenance_last',{})
        start=getattr(self,'_maintenance_index',0)%len(stores)
        for offset in range(len(stores)):
            index=(start+offset)%len(stores);provider,store=stores[index]
            previous=last.get(provider)
            if previous is None or previous[0] is not store or now-previous[1]>=MAINTENANCE_MIN_INTERVAL:
                return provider,index
        return None

    @serialized
    def maintain_storage(self,entry,identity_sources=None):
        if not self.running or self.owner is not entry or self.refreshing:
            return
        # One due provider per existing timer cycle; no extra provider call.
        selected=self.next_maintenance_provider()
        if selected is None:return
        provider,index=selected;store=self.stores[provider]
        self._maintenance_index=index+1
        started=time.monotonic()
        last=getattr(self,'_maintenance_last',None)
        if last is None:last={};self._maintenance_last=last
        # A failed pass also consumes a turn. Otherwise a persistent filesystem
        # error bypasses the per-provider cadence and is retried every timer tick.
        last[provider]=(store,started)
        state=store.maintain_checkpoint(self.clock(),identity_sources=identity_sources,return_state=True)
        if state:self.cached_states[store.provider]=state

    def attach_owner(self,entry):
        from homeassistant.helpers.event import async_track_time_interval
        if self.cancel:self.cancel()
        self.owner=entry;self.running=True
        async def tick(_):
            if self.owner is not entry or self.lock.locked():
                return
            await self.tick()
            if self.owner is entry and not self.lock.locked():
                async with lock_wait(self.hass,'routine_async_lock',self.lock):
                    try:
                        from .monitoring import KEY as MONITORS
                        monitors=self.hass.data.get(MONITORS)
                        registry=getattr(monitors,'identity_registry',None)
                        selected=self.next_maintenance_provider()
                        if selected is None:return
                        if (selected[0] not in ('QLD','VIC') or registry is None or monitors.lock.locked() or registry.lock.locked()):
                            await self.drained_io(self.maintain_storage,entry)
                        else:
                            async with monitors.lock,registry.lock:
                                sources=None
                                if (monitors.config is not None and monitors.storage_state=='available'
                                        and monitors.alias_storage_state=='available'):
                                    started=time.monotonic();selected_store=self.stores.get(selected[0])
                                    try:
                                        snapshot=(registry.unresolved_qld_sources if selected[0]=='QLD'
                                                  else registry.vic_protected_sources)
                                        sources=await self.drained_io(snapshot,monitors.config,monitors.favourite_aliases)
                                    except BaseException:
                                        # A failed or cancelled identity precheck is
                                        # also a maintenance attempt. Preserve fair
                                        # rotation and avoid retrying it every tick.
                                        last=getattr(self,'_maintenance_last',None)
                                        if last is None:last={};self._maintenance_last=last
                                        last[selected[0]]=(selected_store,started)
                                        self._maintenance_index=selected[1]+1
                                        raise
                                await self.drained_io(self.maintain_storage,entry,sources)
                    except (OSError,ValueError):
                        import logging
                        logging.getLogger(__name__).warning('FPA storage checkpoint maintenance could not complete')
        self.cancel=async_track_time_interval(self.hass,tick,timedelta(minutes=1))
        acquisition(self.hass,kind='routine_timer_registered')
        entry.async_on_unload(lambda: self.stop_owner(entry))

    def stop_owner(self,entry):
        if self.owner is not entry:return
        self.owner=None
        self.running=False
        for p in POLICIES:self.invalidate_provider(p)
        if self.cancel:self.cancel();self.cancel=None
        for client in self.clients.values():
            if hasattr(client,'enabled'):client.enabled=False
        self.clients.clear()

    async def drain_owner(self,entry):
        self.stop_owner(entry)
        if set(POLICIES) & self.stores.keys():
            async with lock_wait(self.hass,'routine_async_lock',self.lock):
                pass

    def invalidate_provider(self,p):
        if p=='NT' and self.nt_engine is not None:
            self.nt_engine.stop()
            self.nt_engine=None
        if p=='WA' and self.wa_engine is not None:
            self.wa_engine.stop()
            self.wa_engine=None
        client=self.clients.pop(p,None)
        if client is not None:client.enabled=False
        self.validated.discard(p)
        self.generations[p]=self.generations.get(p,0)+1

    def read_options_for_apply(self,p):
        try:return self.options(p)
        except Exception as error:
            from .startup import report_options
            report_options(self.hass,p,'routine_read_options',error)
            raise

    async def apply_provider_options(self,p,options=None,*,first=False,resume=False,await_update=False,avoid_empty_resume=False):
        """Retire a client before waiting for the current cycle to release its store."""
        async with lock_wait(self.hass,'provider_options_lock',self.provider_options_locks[p]):
            was_paused=p in self.paused
            applying=False
            self.paused.add(p)
            self.invalidate_provider(p)
            self.next_check.pop(p,None)
            try:
                async with lock_wait(self.hass,'routine_async_lock',self.lock):
                    applying=True
                    def apply():
                        store=self.prepare(p,self.read_options_for_apply(p) if options is None else options,first=first)
                        # The following manual grant records its own resume. A
                        # freshly verified state with no hold or pending request
                        # needs no separate empty resume event and replay.
                        state=self.cached_states.get(p)
                        empty_resume=(avoid_empty_resume and state is not None and
                                      not state['pending'] and state['hold'] is None)
                        if resume and not empty_resume:
                            try:
                                store.resume(self.clock())
                                self.cached_states[p]=store.state()
                            except Exception as error:
                                from .startup import report_options
                                report_options(self.hass,p,'routine_resume_accounting',error)
                                raise
                    await self.drained_io(apply)
            except asyncio.CancelledError:
                if applying:
                    self.errors[p]=p.lower()+'_options_requires_review'
                elif not was_paused:
                    self.paused.discard(p)
                raise
            except Exception:
                self.errors[p]=p.lower()+'_options_requires_review'
                raise
            if not await_update:
                self.paused.discard(p)

    async def review_accounting_and_authorise(self,p):
        """Reconcile an explicitly reviewed NSW hold under the scheduler lock."""
        async with lock_wait(self.hass,'routine_async_lock',self.lock):
            if self.enabled(p):
                store=self.stores[p]
                def review():
                    store.resume(self.clock())
                    return store.state()
                self.cached_states[p]=await self.drained_io(review)
        return await self.authorise_recovery(p)

    async def authorise_recovery(self,p,*,validation_reviewed=False,authentication_reviewed=False,processing_reviewed=False):
        result=await self._authorise_recovery(p,validation_reviewed=validation_reviewed,authentication_reviewed=authentication_reviewed,processing_reviewed=processing_reviewed)
        if not hasattr(self,'manual_recovery_observations'):self.manual_recovery_observations={}
        self.manual_recovery_observations[p]={
            'observed_at':utc(self.clock()).isoformat(),
            'accepted':result.get('accepted',False),
            'state':result.get('state'), 'action':result.get('action'),
            'previous_state':result.get('previous_state',result.get('state')),
            'reason':result.get('explanation'),
            'next_permitted_attempt':result.get('next_permitted_attempt'),
            'authorisation_id':result.get('authorisation_id'),
            'retention':'current runtime only; accepted authorisations are separately journalled',
        }
        if result.get('accepted'):
            try:
                from homeassistant.helpers.dispatcher import async_dispatcher_send
                async_dispatcher_send(self.hass,'fpa_fuelcheck_family_updated')
            except Exception:
                pass  # Diagnostic refresh cannot undo a durable authorisation.
        return result

    async def _authorise_recovery(self,p,*,validation_reviewed=False,authentication_reviewed=False,processing_reviewed=False):
        """Persist one explicit retry without changing any provider authority."""
        from . import manual_recovery as manual
        if p not in ('NSW','QLD','VIC'):
            return {'accepted':False,'state':'provider_specific_policy',
                'explanation':'This provider uses its own publication or batch rules. Review its update status; those limits remain in force.'}
        async with lock_wait(self.hass,'routine_async_lock',self.lock):
            if not self.enabled(p):
                if p in self.errors:reason='Stored provider evidence or configuration needs review before a request.'
                elif p in self.paused:reason='Provider settings are being applied. Wait for them to finish, then try again.'
                elif p not in self.stores or p not in self.cached_states:reason='The provider journal is not ready. Wait for setup or review storage diagnostics.'
                elif not self.options(p)['enabled']:reason='Automatic updates are off. Enable them before authorising recovery.'
                elif not self.seed_verified.get(p,False):reason='Original request accounting has not been verified. Review storage diagnostics.'
                else:reason='Provider consent, connection availability or another acquisition safeguard is not satisfied. Review provider access and data-use status.'
                return {'accepted':False,'state':'provider_not_ready',
                    'explanation':reason}
            store=self.stores[p]; now=utc(self.clock())
            def apply():
                state,charges=store.read_accounting()
                selected=recovery.decision(self,p,state,charges,self.effective_ceiling(p),now)
                marker=manual.inspect(state,p)
                active=marker['grant'] is not None and marker['reservation'] is None
                if not active and selected.state not in ('retry_limit_reached','repeated_validation_failure','deterministic_validation_review','authentication_failure','processing_review_required'):
                    return state,{'accepted':False,'state':selected.state,'explanation':selected.explanation,
                        'next_permitted_attempt':selected.public()['next_permitted_attempt']}
                reviewed=(marker['reviewed_validation'] if active else
                    manual.validation_requests(state,p) if validation_reviewed else [])
                auth=(marker['reviewed_authentication'] if active else
                    manual.authentication_requests(state,p) if authentication_reviewed else [])
                processing=(marker['reviewed_processing'] if active else
                    manual.processing_requests(state,p) if processing_reviewed else [])
                reason=manual.ineligibility(state,p,reviewed,auth,processing)
                if reason:
                    return state,{'accepted':False,'state':'correction_or_review_required',
                        'explanation':reason}
                previous=selected.state
                grant,created=store.authorise_manual_recovery(now,reviewed,auth,processing,previous if not active else None)
                state,charges=store.read_accounting()
                selected=recovery.decision(self,p,state,charges,self.effective_ceiling(p),now)
                result=selected.public()
                result.update(accepted=True,authorisation='recorded' if created else 'already_recorded',
                              authorisation_id=grant,previous_state=previous)
                if result['action'] not in ('ready','wait','reevaluate'):
                    result['explanation']='The authorisation is recorded, but another restriction still blocks the attempt: '+selected.explanation
                return state,result
            state,result=await self.drained_io(apply)
            self.cached_states[p]=state
            self.next_check.pop(p,None)
            return result

    def detach(self,entry):
        p=next((p for p,v in POLICIES.items() if v['service']==entry.data.get('service')),None)
        if p is not None:
            if p in ('WA','NT'):
                self.invalidate_provider(p)
                return
            client=self.clients.pop(p,None)
            if client is not None and hasattr(client,'enabled'):client.enabled=False
            self.validated.discard(p)
            self.generations[p]=self.generations.get(p,0)+1

    @serialized
    def close(self):
        self.running=False
        if self.cancel:
            cancel=self.cancel;self.cancel=None
            # HA stop closes private handles in an executor. Timer callbacks
            # belong to HA's loop and must be cancelled on that loop.
            try:asyncio.get_running_loop()
            except RuntimeError:self.hass.loop.call_soon_threadsafe(cancel)
            else:cancel()
        self.clients.clear()
        for store in self.admission_stores.values():store.close()
        self.admission_stores.clear()
        for store in self.stores.values():store.close()
        self.stores.clear()
        self._status_history.clear()

    async def updated(self,entry):
        p=next((p for p,v in POLICIES.items() if v['service']==entry.data.get('service')),None)
        if p is None or OPTION not in entry.options:return
        if p in ('WA','NT'):
            if p in self.stores:await self.apply_provider_options(p)
            return
        if p in ('VIC','QLD'):
            await self.apply_provider_options(p)
            return
        self.paused.add(p);self.clients.pop(p,None);self.next_check.pop(p,None);self.validated.discard(p)
        self.generations[p]=self.generations.get(p,0)+1
        try:await self.hass.async_add_executor_job(lambda:self.prepare(p,self.read_options_for_apply(p)))
        except Exception:self.errors[p]='routine_storage_requires_review'
        else:self.paused.discard(p)

    @serialized
    def accounting_snapshot(self,p):
        store=self.stores[p]
        state,charges=store.read_accounting()
        return state,charges,self.effective_ceiling(p)

    @serialized
    def recovery_status(self,p):
        if p=='WA':
            from .wa_support import operational_status
            state=self.cached_states.get(p)
            return operational_status(self,state) if state is not None else None
        if p=='NT':
            from .nt_runtime import recovery_status
            return recovery_status(self)
        # Consumer calls use the already loaded journal projection only.
        state=self.cached_states.get(p)
        if state is None:return None
        store=self.stores[p];now=utc(self.clock())
        cached=self._status_history.get(p)
        if cached is None or cached[0] is not state or cached[1] is not store.origin:
            charges=[(v['operation'],datetime.fromisoformat(v['at'])) for v in store.origin['seed']]+[
                (v.get('endpoint_operation',v.get('operation')),datetime.fromisoformat(v['at']))
                for v in state['events'] if v['kind']=='reserve']
            history=recovery.journal_facts(state,p,recovery.policy(p,self.options(p)))
            cached=(state,store.origin,charges,history)
            self._status_history[p]=cached
        # Dynamic safety facts and clock-dependent eligibility are always fresh.
        return recovery.public(self,p,recovery.decision(self,p,state,cached[2],self.effective_ceiling(p),now,history=cached[3]),now)

    @serialized
    def diagnostics(self):
        result={p:{'status':v,'requires_review':True} for p,v in self.errors.items()}
        for p,store in self.stores.items():
            now=utc(self.clock())
            try:state,charges=store.read_accounting()
            except Exception:
                result[p]={'status':'storage_unavailable','requires_review':True};continue
            used=sum(now-timedelta(days=31)<at<=now for op,at in charges)
            clock_conflict=any(at>now for op,at in charges)
            archived=state.get('archived_usage') or {}
            historical_operations=archived.get('per_operation',{})
            historical_charged=sum(value['charged'] for value in historical_operations.values())
            statuses={str(status):list(state['responses'].values()).count(status)
                      for status in set(state['responses'].values())}
            for status,count in archived.get('http_status_counts',{}).items():
                statuses[status]=statuses.get(status,0)+count
            result[p]=dict(enabled=self.options(p)['enabled'],requires_review=bool(p in self.errors or state['pending'] or state['hold'] or clock_conflict),
                hold=state['hold'],charged_reservations=historical_charged+sum(v['kind']=='reserve' for v in state['events']),
                carried_original_reservations=len(store.origin['seed']),
                rolling_31_day_charges=used,rolling_remaining=max(0,store.ceiling-used),
                budget_blocked=used+(2 if p=='NSW' else 1)>self.effective_ceiling(p),clock_conflict=clock_conflict,
                rolling_limit=store.ceiling,personal_effective_limit=self.effective_ceiling(p),
                personal_remaining=max(0,self.effective_ceiling(p)-used),transport_handoffs=len(state['handoffs'])+archived.get('transport_handoffs_recorded',0),
                observed_http_responses=sum(statuses.values()),http_status_counts=statuses,
                pending_reservations=len(state['pending']),processing_outcomes=(archived.get('processing_outcomes',[])+[v['outcome'] for v in state['cycles'][-10:]])[-10:],
                next_due={op:at.isoformat() for op,at in state['next_due'].items()},government_remaining='unknown',
                original_test_grants_unchanged=True,incrementals_enabled=False)
            result[p]['recovery']=self.recovery_status(p)
            if p=='WA':
                from .wa_support import operational_status
                operational=operational_status(self,state)
                result[p]['recovery']=operational
                result[p].update(fetch_status=operational['fetch_status'],
                    acquisition_in_progress=operational['acquisition_in_progress'],
                    requires_review=operational['operator_intervention_required'] or clock_conflict)
            if p=='VIC':
                from .vic_beta import status,bootstrap
                result[p].update(status(self.snapshots.get(p),now))
                result[p]['bootstrap_progress']=bootstrap(state,self.refreshing.get(p),replay=store.local_replay)
                result[p]['loaded_snapshot_observations']=len(self.snapshots[p].rows) if p in self.snapshots else 0
                result[p]['core_ingestion_status']='loaded_exact_receipts' if p in self.snapshots else 'no_snapshot_loaded'
                result[p]['acquisition_lifecycle']=vic_lifecycle.public(store,state)
                result[p]['lifecycle_write_failed_in_process']=self.vic_lifecycle_write_failed
                result[p]['local_publication_retry_pending']=self.vic_publication_pending and p not in self.errors
                result[p]['recent_failure_signatures']=vic_lifecycle.recurrence(state)
                if store.local_replay:
                    result[p]['local_replay']={k:store.local_replay[k] for k in ('request_id','published_observations')}
                if store.expired_validation:
                    from .vic_replay import validation_status
                    result[p]['expired_validation']=validation_status(store.expired_validation)
            if p in ('QLD','WA','NT'):
                from .support import acquisition_evidence
                latest=next(((i,event) for i,event in reversed_events(state)
                             if event['kind']=='reserve'),None)
                result[p]['acquisition_lifecycle']=acquisition_evidence(state,latest,provider=p)
            if p=='NT':result[p]['nt_batch_progress']=self.nt_batch_progress(result[p]['recovery'])
            result[p]['credentials_validated_in_process']=p in self.validated
            result[p]['runtime_error']=self.errors.get(p)
            # A newer failed or pending request may have no processing record.
            # Never present an older request's record as the newer one's cause.
            from .support import processing_for_request
            latest_request=(latest[0] if latest else None) if p in ('QLD','WA','NT') else next(
                (i for i,event in reversed_events(state) if event['kind']=='reserve'),None)
            result[p]['last_processing_diagnostic']=processing_for_request(state,latest_request)
            if p=='NSW':
                result[p]['request_states']='NSW|TAS'
                result[p]['operation_reservations']={op:historical_operations.get(op,{}).get('charged',0)+sum(e['kind']=='reserve' and e.get('endpoint_operation',e.get('operation'))==op for e in state['events']) for op in POLICIES[p]['operations']}
                client=self.clients.get(p)
                latest=next((c['oauth_lifecycle'] for c in reversed(state['cycles']) if 'oauth_lifecycle' in c),None)
                result[p]['oauth_lifecycle']=dict(current_process=client.token_lifecycle if client is not None else None,
                    last_completed_cycle=latest,authentication_lifecycle='one shared OneGov client for NSW/ACT/TAS')
                metadata=state['cache'] or {}
                result[p]['jurisdictions']=combined.summary(combined.Bundle(tuple(d for domain,d in self.datasets.items() if domain in ('NSW','TAS')),
                    metadata.get('catalogues',{}),outcomes=metadata.get('outcomes',{})))
        if 'NSW' in result or self.admission_records:
            result.setdefault('NSW',{})['admission_evidence_status']=self.admission_persistence
            result['NSW']['admission_attempts']=[r for r in self.admission_records if utc(self.clock())-datetime.fromisoformat(r['retrieval_started_at'])<=admission_storage.MAX_AGE]
        return result

async def setup(hass):
    from .startup import executor
    host=Host(hass)
    await executor(hass,'routine_restore',host.restore)
    hass.data[KEY]=host
    if 'WA' in host.stores:
        from .startup import elapsed
        await elapsed(hass,'routine_WA_restore',host.tick_wa())
    from homeassistant.const import EVENT_HOMEASSISTANT_STOP
    async def stop(_):
        await host.drain_owner(host.owner)
        await hass.async_add_executor_job(host.close)
    hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP,stop)

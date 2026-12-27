"""One account/session, full-only acquisition, independent domain caches.

Backend calls require explicit enablement and a confirmed shared-account budget.
Search has no reference to this transport/scheduler. No credentials are loaded.
"""
import asyncio
from dataclasses import dataclass,field
from datetime import UTC,datetime,timedelta
from decimal import Decimal
import hashlib
import json
import time

from ..adapters.fuelcheck_family import Acquisition,build_dataset,checkpoint,restore,utc,DOMAINS

class FamilyError(ValueError):pass

@dataclass(frozen=True,slots=True)
class Token:
    value:str=field(repr=False)
    lifetime_seconds:int
    def __post_init__(self):
        if type(self.value) is not str or not self.value or type(self.lifetime_seconds) is not int or not 0<self.lifetime_seconds<=86400:
            raise FamilyError('invalid_token_response')

@dataclass(frozen=True,slots=True)
class Budget:
    """Confirmed remaining allowance for this credential's actual period, not per state."""
    account_reference:str
    period_start:datetime
    period_end:datetime
    confirmed_remaining:int
    authorization_limit:int
    def __post_init__(self):
        if (type(self.account_reference) is not str or not self.account_reference or
            utc(self.period_start)>=utc(self.period_end) or
            type(self.confirmed_remaining) is not int or type(self.authorization_limit) is not int or
            not 0<=self.authorization_limit<=self.confirmed_remaining):raise FamilyError('confirmed_shared_budget_required')

class Ledger:
    """Persist reservations before HTTP. Failed/cancelled attempts remain charged."""
    def __init__(self,budget,*,persist,events=()):
        if type(budget) is not Budget or not callable(persist):raise FamilyError('durable_budget_required')
        self.budget=budget;self.persist=persist;self.events=list(events)
        for event in self.events:
            if set(event)!={'kind','selector','at','number'} or event['kind'] not in ('oauth','full'):
                raise FamilyError('invalid_budget_ledger')
            if event['selector'] not in DOMAINS or event['number']!=self.events.index(event)+1:
                raise FamilyError('invalid_budget_ledger')
            stamp=utc(datetime.fromisoformat(event['at']))
            if not utc(budget.period_start)<=stamp<utc(budget.period_end):raise FamilyError('invalid_budget_period')
        if len(self.events)>budget.authorization_limit:raise FamilyError('budget_already_exceeded')
    def reserve(self,kind,selector,at):
        at=utc(at);b=self.budget
        if kind not in ('oauth','full') or selector not in DOMAINS:raise FamilyError('unsupported_operation')
        if not utc(b.period_start)<=at<utc(b.period_end) or len(self.events)>=b.authorization_limit:
            raise FamilyError('shared_budget_exhausted_or_expired')
        candidate=[*self.events,{'kind':kind,'selector':selector,'at':at.isoformat(),'number':len(self.events)+1}]
        self.persist(tuple(candidate))  # Failure prevents dispatch; never refunds an uncertain attempt.
        self.events=candidate
    def summary(self):
        return {'attempts':len(self.events),'oauth':sum(e['kind']=='oauth' for e in self.events),
            'full':sum(e['kind']=='full' for e in self.events),'authorized_remaining':self.budget.authorization_limit-len(self.events),
            'quota_scope':'one_shared_credential','provider_billed_count':'unknown'}
    def checkpoint(self):
        b=self.budget
        return {'schema':'fpa.fuelcheck.shared-budget.v1','account_reference':b.account_reference,
            'period_start':utc(b.period_start).isoformat(),'period_end':utc(b.period_end).isoformat(),'events':list(self.events)}
    @classmethod
    def restore(cls,saved,budget,*,persist):
        if (type(saved) is not dict or set(saved)!={'schema','account_reference','period_start','period_end','events'} or
            saved['schema']!='fpa.fuelcheck.shared-budget.v1' or saved['account_reference']!=budget.account_reference or
            saved['period_start']!=utc(budget.period_start).isoformat() or saved['period_end']!=utc(budget.period_end).isoformat() or
            type(saved['events']) is not list):raise FamilyError('budget_restore_scope_mismatch')
        return cls(budget,persist=persist,events=saved['events'])

class OfflineTransportHarness:
    """Deterministic injected-backend harness, not the production native adapter."""
    def __init__(self,backend,ledger,*,enabled=False,clock=lambda:datetime.now(UTC),monotonic=time.monotonic):
        self.backend=backend;self.ledger=ledger;self.enabled=enabled;self.clock=clock;self.mono=monotonic
        self._token=None;self._token_until=0.0;self._lock=asyncio.Lock()
    async def full(self,selector):
        if not self.enabled:raise FamilyError('acquisition_not_authorized')
        if selector not in DOMAINS:raise FamilyError('unsupported_selector')
        async with self._lock:
            started=utc(self.clock());begin=self.mono()
            if self._token is None or self.mono()>=self._token_until:
                self.ledger.reserve('oauth',selector,self.clock())
                try:token=await self.backend.oauth()
                except asyncio.CancelledError:raise
                except Exception:
                    self.enabled=False # Account-wide auth failure must not fan out into a second login.
                    raise FamilyError('oauth_failed') from None
                if type(token) is not Token:raise FamilyError('invalid_token_response')
                self._token=token
                self._token_until=self.mono()+max(0,token.lifetime_seconds-min(60,token.lifetime_seconds/10))
            self.ledger.reserve('full',selector,self.clock())
            try:raw=await self.backend.full(self._token.value,selector)
            except asyncio.CancelledError:raise
            except Exception as error:
                if type(error) is FamilyError and str(error) in ('http_401','http_403','http_429'):
                    self.enabled=False
                raise FamilyError('full_failed') from None
            finished=utc(self.clock());elapsed=self.mono()-begin
            if finished<started or elapsed<0:raise FamilyError('acquisition_clock_anomaly')
            if type(raw) is not bytes or not 0<len(raw)<=32*1024*1024:raise FamilyError('invalid_body')
            a=Acquisition(selector,hashlib.sha256(raw).hexdigest(),started,finished,'trusted_transport')
            return build_dataset(raw,a)

class FullScheduler:
    """Explicit external tick only. No loop, search callback, incremental or retry."""
    def __init__(self,session,*,intervals,clock=lambda:datetime.now(UTC)):
        if set(intervals)!=set(DOMAINS) or any(type(v) is not timedelta or v<=timedelta(0) for v in intervals.values()):
            raise FamilyError('explicit_full_intervals_required')
        self.session=session;self.intervals=dict(intervals);self.clock=clock;self.datasets={}
        self.last_attempt={};self.status={s:'not_fetched' for s in DOMAINS};self._lock=asyncio.Lock()
    async def tick(self,selectors=('NSW','TAS')):
        if type(selectors) is not tuple or len(set(selectors))!=len(selectors) or any(s not in DOMAINS for s in selectors):
            raise FamilyError('invalid_tick_selectors')
        async with self._lock:
            for selector in selectors:
                now=utc(self.clock());last=self.last_attempt.get(selector)
                if last is not None and now<utc(last):
                    self.status[selector]='clock_anomaly';continue
                if last is not None and now-utc(last)<self.intervals[selector]:continue
                if not self.session.enabled:
                    self.status[selector]='acquisition_not_authorized';continue
                self.last_attempt[selector]=now
                try:self.datasets[selector]=await self.session.full(selector)
                except asyncio.CancelledError:
                    self.status[selector]='cancelled';raise
                except Exception:
                    self.status[selector]='invalid_auth' if getattr(self.session,'pause_reason',None)=='invalid_auth' else 'acquisition_failed'
                else:self.status[selector]='snapshot_received'
            return dict(self.status)
    def checkpoint(self):
        return {'schema':'fpa.fuelcheck.full-state.v1',
            'datasets':{s:checkpoint(d) for s,d in self.datasets.items()},'status':dict(self.status),
            'last_attempt':{s:utc(t).isoformat() for s,t in self.last_attempt.items()}}
    def restore(self,saved,*,originals):
        if type(saved) is not dict or set(saved)!={'schema','datasets','status','last_attempt'} or saved['schema']!='fpa.fuelcheck.full-state.v1':
            raise FamilyError('unsupported_or_legacy_scheduler_state')
        if any(type(saved[k]) is not dict for k in ('datasets','status','last_attempt')):raise FamilyError('invalid_scheduler_state')
        if any(s not in DOMAINS for k in ('datasets','status','last_attempt') for s in saved[k]):raise FamilyError('invalid_state_domain')
        statuses={'not_fetched','clock_anomaly','acquisition_not_authorized','cancelled','acquisition_failed','snapshot_received','interrupted_or_unpublished','invalid_auth','retained_snapshot','reauthenticated_waiting_refresh'}
        if set(saved['status'])!=set(DOMAINS) or any(v not in statuses for v in saved['status'].values()):raise FamilyError('invalid_fetch_status')
        restored={}
        for s,reference in saved['datasets'].items():
            d=originals[s]
            if d.acquisition.selector!=s:raise FamilyError('state_domain_mismatch')
            restored[s]=restore(reference,original_raw=d.raw_source,original_acquisition=d.acquisition)
        attempts={s:utc(datetime.fromisoformat(t)) for s,t in saved['last_attempt'].items()}
        self.datasets=restored;self.status=dict(saved['status']);self.last_attempt=attempts


class NativeSession:
    """Single owner of the pinned maintained client's public guarded boundary."""
    def __init__(self,client,ledger,*,enabled=False,clock=lambda:datetime.now(UTC),monotonic=time.monotonic):
        from .._native_client import module as _native_module
        NSWFuelApiClient=_native_module('client').NSWFuelApiClient
        if type(client) is not NSWFuelApiClient or type(ledger) is not Ledger:
            raise FamilyError('reviewed_native_client_and_budget_required')
        self.client=client;self.ledger=ledger;self.enabled=enabled;self.clock=clock;self.mono=monotonic
        self._lock=asyncio.Lock()
        self.pause_reason=None
        def reserve(kind,selector):
            if not self.enabled:raise FamilyError('acquisition_not_authorized')
            self.ledger.reserve(kind,selector,self.clock())
            # A slow durable append can overlap withdrawal or grant expiry.
            # Keep the reservation charged, but do not hand off transport.
            budget=self.ledger.budget;now=utc(self.clock())
            if not self.enabled or not utc(budget.period_start)<=now<utc(budget.period_end):
                raise FamilyError('acquisition_not_authorized')
        from .. import network_budget
        LocalError=_native_module('client').NSWFuelApiClientLocalProcessingError
        async def bounded(function,*args):
            try:return await network_budget.local_thread(function,*args)
            except network_budget.LocalOperationTimeout:
                raise LocalError('local operation timed out') from None
        client.claim_full_transport(reserve,executor=bounded,processing_executor=bounded)
    async def full(self,selector):
        from .._native_client import module as _native_module
        NSWFuelApiClientAuthError=_native_module('client').NSWFuelApiClientAuthError
        NSWFuelApiClientLocalProcessingError=_native_module('client').NSWFuelApiClientLocalProcessingError
        if not self.enabled:raise FamilyError('acquisition_not_authorized')
        if selector not in DOMAINS:raise FamilyError('unsupported_selector')
        async with self._lock:
            if not self.enabled:raise FamilyError('acquisition_not_authorized')
            started=utc(self.clock());begin=self.mono()
            try:
                from .. import network_budget
                async with network_budget.acquisition(30):
                    document=await self.client.async_full_document(selector)
                finished=utc(self.clock())
                if finished<started or self.mono()<begin:raise FamilyError('acquisition_clock_anomaly')
                raw=document.raw_text.encode('utf-8')
                acquisition=Acquisition(selector,hashlib.sha256(raw).hexdigest(),started,finished,'trusted_transport')
                return await asyncio.to_thread(build_dataset,raw,acquisition)
            except asyncio.CancelledError:
                self.enabled=False;self.pause_reason='cancelled';raise
            except NSWFuelApiClientAuthError:
                self.enabled=False;self.pause_reason='invalid_auth'
                raise FamilyError('invalid_auth') from None
            except NSWFuelApiClientLocalProcessingError:
                self.enabled=False;self.pause_reason='local_operation_timeout'
                raise FamilyError('local_operation_timeout') from None
            except Exception:
                self.enabled=False;self.pause_reason='acquisition_failure'
                raise FamilyError('native_full_acquisition_failed') from None

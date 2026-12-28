"""Offline reproduction of the reported exhausted QLD recovery journey."""
from contextlib import asynccontextmanager
import asyncio
from datetime import datetime, timedelta
from pathlib import Path
from runpy import run_path
from types import SimpleNamespace
import json
from dataclasses import replace
from datetime import UTC

import pytest

from custom_components.fuel_prices_atlas import (
    fuelcheck_storage, provider_compliance, recovery_runtime, routine_options,
    routine_runtime, routine_storage,
)
from custom_components.fuel_prices_atlas.routine_policy import OPTION, defaults
from tools.fpa_dev63.test_wa_acquisition import Feed
from tools.housekeeping.synthetic_ha import synthetic_ha_config
from tools.visual_review.synthetic_qld import SyntheticQLDSession


@pytest.mark.asyncio
async def test_native_authorisation_records_one_bounded_recovery(monkeypatch, synthetic_ha_config):
    """Actual populated store, scheduler and native options; no provider network."""
    from homeassistant.config_entries import ConfigEntryState
    from homeassistant.helpers import dispatcher
    directory=run_path(str(Path(__file__).resolve().parents[1]/'fpa_vic_station_drift'/'disk_fixture.py'))['DiskDirectory']
    monkeypatch.setattr(routine_storage,'PrivateDirectory',directory)
    from custom_components.fuel_prices_atlas import routine_journal
    monkeypatch.setattr(routine_journal,'Directory',directory)
    monkeypatch.setattr(fuelcheck_storage,'PrivateDirectory',directory)
    notifications=[]
    monkeypatch.setattr(dispatcher,'async_dispatcher_send',lambda *args:notifications.append(args))
    feed=Feed()
    class FixedDatetime(datetime):
        @classmethod
        def now(cls,tz=None): return feed.now.astimezone(tz) if tz else feed.now.replace(tzinfo=None)
    monkeypatch.setattr(provider_compliance,'datetime',FixedDatetime)
    entry=SimpleNamespace(data={'kind':'provider','service':'qld_direct','account_id':'synthetic-account',
        'connection_id':'synthetic-connection','credentials':{'subscriber_token':'SYNTHETIC'}},
        options={OPTION:{**defaults('QLD'),'enabled':True}},disabled_by=None,state=ConfigEntryState.LOADED)
    entry.options[provider_compliance.REVIEW_OPTION]=provider_compliance.acknowledged_review(
        provider_compliance.binding('QLD'),entry,'a'*32,now=feed.now)
    installation=SimpleNamespace(options={'QLD':{'enabled':False}})
    hass=SimpleNamespace(data={routine_runtime.INSTALLATION:installation,
        routine_runtime.INDEPENDENT:SimpleNamespace(stores={},snapshots={})},
        config=SimpleNamespace(path=lambda *parts:str(synthetic_ha_config.joinpath(*parts))),
        config_entries=SimpleNamespace(async_entries=lambda _:[entry]))
    hass.async_add_executor_job=feed.io
    hass.async_create_task=asyncio.create_task
    wire=SyntheticQLDSession(clock=lambda:feed.now,station_count=256)
    host=routine_runtime.Host(hass,clock=lambda:feed.now,session_factory=lambda _:wire)
    host.running=True;hass.data[routine_runtime.KEY]=host
    try:
        host.prepare('QLD',entry.options[OPTION],first=True)
        for _ in range(8):
            await host.tick()
            if 'QLD' in host.snapshots:break
            feed.now+=timedelta(minutes=1)
        assert len(host.snapshots['QLD'].rows)==256
        saved=host.snapshots['QLD'].rows
        original=wire.request
        @asynccontextmanager
        async def fail_body(*args,**kwargs):
            async with original(*args,**kwargs) as response:
                async def chunks(_size):
                    raise TimeoutError('synthetic')
                    yield b''
                response.content=SimpleNamespace(iter_chunked=chunks)
                yield response
        wire.request=fail_body
        feed.now+=timedelta(hours=7)
        for _ in range(5):
            await host.tick();feed.now+=timedelta(hours=2)
            state,charges=host.stores['QLD'].read_accounting()
            current=recovery_runtime.decision(host,'QLD',state,charges,host.stores['QLD'].ceiling,feed.now)
            if current.state=='retry_limit_reached':break
        assert current.state=='retry_limit_reached' and current.attempts_used==3
        assert not state['pending'] and state['hold'] is None
        charges_before=list(charges); count_before=len(wire.operations)
        flow=SimpleNamespace(config_entry=entry,hass=hass,
            async_create_entry=lambda **kw:dict(type='create_entry',**kw),
            async_show_form=lambda **kw:dict(type='form',**kw),
            async_show_progress=lambda **kw:dict(type='progress',**kw),
            async_show_progress_done=lambda **kw:dict(type='progress_done',**kw),_provider_options_copy=lambda:{})
        submitted={k:v for k,v in entry.options[OPTION].items() if k!='version'}|{'resume_after_review':True}
        before_notifications=len(notifications)
        replay_count=[]
        original_scan=routine_storage.Store.scan
        def counted_scan(store):
            replay_count.append(store.provider)
            return original_scan(store)
        monkeypatch.setattr(routine_storage.Store,'scan',counted_scan)
        result=await routine_options.step(flow,submitted)
        assert result['type']=='progress' and result['step_id']=='routine_recovery_progress'
        await flow._routine_recovery_task
        result=await routine_options.recovery_progress(flow)
        assert result['type']=='progress_done' and result['next_step_id']=='routine_recovery_result'
        result=await routine_options.recovery_result(flow)
        assert replay_count.count('QLD') <= 5  # Previously eight for this journey.
        assert result['type']=='form' and result['step_id']=='routine_recovery_result'
        assert 'Recovery authorised' in result['description_placeholders']['recovery_result']
        assert any(args[-1]=='fpa_fuelcheck_family_updated' for args in notifications[before_notifications:])
        state,charges=host.stores['QLD'].read_accounting()
        after=recovery_runtime.decision(host,'QLD',state,charges,host.stores['QLD'].ceiling,feed.now)
        assert after.action in ('ready','wait')
        assert after.attempts_used==3 and list(charges)==charges_before
        assert len(wire.operations)==count_before and host.snapshots['QLD'].rows==saved
        status=recovery_runtime.public(host,'QLD',after,feed.now)
        assert status['manual_recovery']['state']=='authorised'
        assert status['manual_recovery']['previous_state']=='retry_limit_reached'
        assert status['manual_recovery']['request_id'] is None
        again=await host.authorise_recovery('QLD')
        assert again['accepted'] is True and again['authorisation']=='already_recorded'
        # Reopen the real journal before dispatch; the user grant survives.
        old=host.stores['QLD']; path=old.path; ceiling=old.ceiling; controls=old.compliance_controls
        old.close()
        reopened=routine_storage.Store(path,'QLD','synthetic-account','synthetic-connection',ceiling,
                                      compliance_controls=controls)
        from custom_components.fuel_prices_atlas import manual_recovery as manual
        assert manual.latest(reopened.state())['previous_state']=='retry_limit_reached'
        reopened.dispatch_guard=lambda op,at,state,charges:host.recheck_dispatch('QLD',op,at,state,charges)
        host.stores['QLD']=reopened;host.cached_states['QLD']=reopened.state()
        restart=await host.authorise_recovery('QLD')
        assert restart['authorisation']=='already_recorded' and restart['authorisation_id']==again['authorisation_id']
        await host.tick()
        state,charges=host.stores['QLD'].read_accounting()
        assert len(charges)==len(charges_before)+1 and len(wire.operations)==count_before+1
        after=recovery_runtime.decision(host,'QLD',state,charges,host.stores['QLD'].ceiling,feed.now)
        assert after.state=='retry_limit_reached' and after.attempts_used==4
        status=recovery_runtime.public(host,'QLD',after,feed.now)
        assert status['manual_recovery']['state']=='completed'
        assert status['manual_recovery']['outcome']=='transport_failure'
        assert status['manual_recovery']['request_id'] in state['cycles'][-1]['requests']
        from custom_components.fuel_prices_atlas import support
        activity,recovery=support.routine_facts(host,[])
        report=support.project({},versions={},activity=activity,recovery=recovery)
        recorded=report['background_updates_recovery']['QLD']['manual_recovery']
        assert recorded['request_id']==status['manual_recovery']['request_id']
        assert recorded['outcome']=='transport_failure' and recorded['scheduler_state']=='retry_limit_reached'
        observation=report['background_updates_recovery']['QLD']['last_recovery_authorisation_observation']
        assert observation['accepted'] is True and observation['authorisation_id']==recorded['authorisation_id']
        assert not state['pending'] and host.snapshots['QLD'].rows==saved
        # Exercise the actual dedicated-panel HTTP path and its admin boundary.
        from aiohttp import web
        from custom_components.fuel_prices_atlas.fuelcheck_consumer import DATA
        from custom_components.fuel_prices_atlas.fuelcheck_view import Search
        from tools.fpa_dev63.test_settings_backup import Request
        hass.data[DATA]=object()
        class BodyRequest(Request):
            async def text(self):return json.dumps(self.payload)
        payload={'operation':'recovery_authorise','payload':{'provider':'QLD'}}
        with pytest.raises(web.HTTPForbidden):await Search().post(BodyRequest(hass,payload,admin=False))
        response=await Search().post(BodyRequest(hass,payload,admin=True))
        assert response.status==200
        later=json.loads(response.text)
        assert later['accepted'] is True and later['action']=='wait'
        assert later['next_permitted_attempt'] is not None
        await host.tick()
        assert len(host.stores['QLD'].charges())==len(charges_before)+1
        feed.now+=timedelta(hours=1,seconds=1)
        await host.tick()
        assert len(host.stores['QLD'].charges())==len(charges_before)+2
        # A new deliberate action can recover once the external fault is gone;
        # it does not reset any earlier charge or the exhausted automatic count.
        confirmed=await host.authorise_recovery('QLD')
        assert confirmed['accepted'] and confirmed['action']=='wait'
        wire.request=original
        feed.now+=timedelta(hours=1,seconds=1)
        await host.tick()
        state,charges=host.stores['QLD'].read_accounting()
        assert len(charges)==len(charges_before)+3
        restored=recovery_runtime.decision(host,'QLD',state,charges,host.stores['QLD'].ceiling,feed.now)
        assert not restored.affected_members and restored.price_state=='valid_current'
        public=recovery_runtime.public(host,'QLD',restored,feed.now)
        assert public['manual_recovery']['state']=='completed'
        assert public['manual_recovery']['outcome']=='published'
        from custom_components.fuel_prices_atlas import operational_issues
        assert operational_issues.classify('QLD',{'automatic_updates_configured':True,
            'cache_state':'acquired_cache','recovery':public}) is None
    finally:
        host.close()


@pytest.mark.parametrize('provider',['NSW','QLD','VIC'])
def test_manual_permission_never_overrides_source_constraints(provider):
    from custom_components.fuel_prices_atlas import recovery_policy as p
    now=datetime(2028,3,1,tzinfo=UTC);policy=recovery_runtime.policy(provider,defaults(provider))
    operation=policy.price_operation
    attempts=tuple(p.Attempt(operation,now-timedelta(hours=4-i),p.Outcome.TRANSPORT,p.Purpose.RECOVERY)
                   for i in range(3))
    domains=tuple(p.Domain(member,p.Health.EXPIRED) for member in policy.members)
    facts=p.Facts(domains,attempts,valid_references=policy.references,budget=p.Budget(20),manual_authorized=True)
    assert p.evaluate(policy,facts,now).action=='ready'
    assert p.evaluate(policy,replace(facts,authentication_hold=True),now).state=='authentication_failure'
    auth_attempt=p.Attempt(operation,now-timedelta(hours=2),p.Outcome.AUTH,p.Purpose.RECOVERY)
    auth_facts=replace(facts,attempts=attempts+(auth_attempt,))
    assert p.evaluate(policy,auth_facts,now).state=='authentication_failure'
    reviewed=replace(auth_facts,manual_authentication_reviewed=True)
    assert p.evaluate(policy,reviewed,now).action=='ready'
    assert p.evaluate(policy,replace(reviewed,authentication_hold=True),now).state=='authentication_failure'
    internal=p.Attempt(operation,now-timedelta(hours=2),p.Outcome.INTERNAL,p.Purpose.RECOVERY)
    internal_facts=replace(facts,attempts=attempts+(internal,))
    assert p.evaluate(policy,internal_facts,now).state=='processing_review_required'
    assert p.evaluate(policy,replace(internal_facts,manual_processing_reviewed=True),now).action=='ready'
    assert p.evaluate(policy,replace(facts,pending=True),now).state=='uncertain_request'
    assert p.evaluate(policy,replace(facts,consent=False),now).state=='consent_required'
    assert p.evaluate(policy,replace(facts,budget=p.Budget(0)),now).state=='budget_constrained'
    future=now+timedelta(hours=2)
    restricted=p.evaluate(policy,replace(facts,provider_not_before=future),now)
    assert restricted.action=='wait' and restricted.permitted_at==future
    cooldown=p.evaluate(policy,replace(facts,manual_not_before=future),now)
    assert cooldown.action=='wait' and cooldown.permitted_at==future


def test_deterministic_failure_cannot_be_relabelled_as_transport():
    from custom_components.fuel_prices_atlas import manual_recovery as manual
    cycle={'operation':'prices','at':'2028-03-01T00:00:00+00:00','outcome':'processing_or_transport_failure',
           'requests':[1],'scheduling':{'acquisition_outcome':'failed_validation',
               'validation_code':'specific_rejection','body_sha256':'a'*64}}
    state={'pending':{},'hold':None,'cycles':[cycle], 'events':[], 'responses':{}}
    assert not manual.eligible(state,'QLD')
    reviewed=manual.validation_requests(state,'QLD')
    assert reviewed==[1] and manual.eligible(state,'QLD',reviewed)
    state['cycles'].append({'operation':'prices','at':'2028-03-01T01:00:00+00:00',
        'outcome':'processing_or_transport_failure','requests':[2],
        'scheduling':{'acquisition_outcome':'transport_failure'}})
    assert not manual.eligible(state,'QLD')
    assert manual.eligible(state,'QLD',reviewed)
    state['cycles'].append({**cycle,'at':'2028-03-01T02:00:00+00:00','requests':[3]})
    assert not manual.eligible(state,'QLD',reviewed)
    assert manual.eligible(state,'QLD',manual.validation_requests(state,'QLD'))
    state['cycles'][-1]['requests']=[]
    assert not manual.eligible(state,'QLD',manual.validation_requests(state,'QLD'))


def test_authentication_review_never_clears_a_hold_or_future_failure():
    from custom_components.fuel_prices_atlas import manual_recovery as manual
    cycle={'operation':'prices','at':'2028-03-01T00:00:00+00:00',
           'outcome':'invalid_auth','requests':[1],'hold':'invalid_auth',
           'scheduling':{'acquisition_outcome':'authentication_failure'}}
    state={'pending':{},'hold':'invalid_auth','cycles':[cycle],'events':[],'responses':{1:401}}
    reviewed=manual.authentication_requests(state,'QLD')
    assert reviewed==[1] and not manual.eligible(state,'QLD',(),reviewed)
    state['hold']=None
    assert not manual.eligible(state,'QLD')
    assert manual.eligible(state,'QLD',(),reviewed)
    state['cycles'].append({**cycle,'at':'2028-03-01T01:00:00+00:00','requests':[2]})
    state['responses'][2]=401
    assert not manual.eligible(state,'QLD',(),reviewed)
    state['cycles'][-1]['requests']=[]
    assert not manual.eligible(state,'QLD',(),manual.authentication_requests(state,'QLD'))


def test_reference_success_does_not_hide_unresolved_price_failure():
    from custom_components.fuel_prices_atlas import manual_recovery as manual
    state={'pending':{},'hold':None,'events':[],'responses':{},'cycles':[
        {'operation':'prices','at':'2028-03-01T00:00:00+00:00','outcome':'processing_or_transport_failure',
         'requests':[1],'scheduling':{'acquisition_outcome':'transport_failure'}},
        {'operation':'brands','at':'2028-03-01T01:00:00+00:00','outcome':'success','requests':[2]}]}
    assert manual.eligible(state,'QLD')
    state['cycles'].append({'operation':'prices','at':'2028-03-01T02:00:00+00:00',
        'outcome':'processing_or_transport_failure','requests':[3],
        'scheduling':{'acquisition_outcome':'internal_processing_failure'}})
    assert not manual.eligible(state,'QLD')
    reviewed=manual.processing_requests(state,'QLD')
    assert reviewed==[3] and manual.eligible(state,'QLD',(),(),reviewed)
    state['hold']='storage_integrity'
    assert not manual.eligible(state,'QLD',(),(),reviewed)
    state['hold']=None;state['cycles'][-1]['scheduling']['acquisition_outcome']='http_failure';state['responses'][3]=400
    assert not manual.eligible(state,'QLD') and manual.eligible(state,'QLD',(),(),manual.processing_requests(state,'QLD'))
    state['cycles'].append({'operation':'prices','at':'2028-03-01T03:00:00+00:00','outcome':'invalid_auth',
        'requests':[4],'hold':'invalid_auth','scheduling':{'acquisition_outcome':'authentication_failure'}})
    state['responses'][4]=401
    assert not manual.eligible(state,'QLD',(),(),manual.processing_requests(state,'QLD'))
    assert manual.eligible(state,'QLD',(),manual.authentication_requests(state,'QLD'),manual.processing_requests(state,'QLD'))


def test_processing_review_is_persisted_and_bound_to_failed_request(monkeypatch,synthetic_ha_config):
    from custom_components.fuel_prices_atlas import manual_recovery as manual
    directory=run_path(str(Path(__file__).resolve().parents[1]/'fpa_vic_station_drift'/'disk_fixture.py'))['DiskDirectory']
    monkeypatch.setattr(routine_storage,'PrivateDirectory',directory)
    path=synthetic_ha_config/'.storage'/'qld-review';now=datetime(2028,3,1,tzinfo=UTC)
    store=routine_storage.Store(path,'QLD','synthetic-account','synthetic-connection',100,create=True)
    try:
        request=store.reserve('prices',now,timedelta(0))
        store.handoff(request,now)
        store.complete([request],'prices','processing_or_transport_failure',now,now,
            scheduling={'acquisition_outcome':'internal_processing_failure'})
        with pytest.raises(fuelcheck_storage.StorageError):store.authorise_manual_recovery(now)
        grant,created=store.authorise_manual_recovery(now,(),(),[request])
        assert created and store.authorise_manual_recovery(now,(),(),[request])==(grant,False)
    finally:store.close()
    reopened=routine_storage.Store(path,'QLD','synthetic-account','synthetic-connection',100)
    try:
        state=reopened.state();marker=manual.inspect(state,'QLD')
        assert marker['grant']==grant and marker['reviewed_processing']==[request]
        assert len(reopened.charges())==1 and not state['pending']
        reopened.dispatch_guard=lambda *_:{'manual_grant':grant}
        reserved=reopened.reserve('prices',now+timedelta(hours=2),timedelta(0))
    finally:reopened.close()
    interrupted=routine_storage.Store(path,'QLD','synthetic-account','synthetic-connection',100)
    try:
        state=interrupted.state();marker=manual.inspect(state,'QLD')
        assert marker['reservation']==reserved and reserved in state['pending']
        with pytest.raises(fuelcheck_storage.StorageError):
            interrupted.authorise_manual_recovery(now+timedelta(hours=3),(),(),[request])
        assert len(interrupted.charges())==2
    finally:interrupted.close()
    nsw_path=synthetic_ha_config/'.storage'/'nsw-review'
    nsw=routine_storage.Store(nsw_path,'NSW','synthetic-account','synthetic-connection',100,create=True)
    try:
        identity=nsw.reserve('full',now,timedelta(0));nsw.handoff(identity,now);nsw.response(identity,401,now)
        nsw.complete([identity],'full','invalid_auth',now,now,hold='invalid_auth',
            scheduling={'acquisition_outcome':'authentication_failure'})
        with pytest.raises(fuelcheck_storage.StorageError):nsw.authorise_manual_recovery(now,(),[identity])
        nsw.resume(now)
        grant,created=nsw.authorise_manual_recovery(now,(),[identity])
        assert created and manual.inspect(nsw.state(),'NSW')['reviewed_authentication']==[identity]
        assert len(nsw.charges())==1
    finally:nsw.close()


@pytest.mark.asyncio
async def test_changed_nsw_settings_do_not_silently_claim_recovery():
    current={**defaults('NSW'),'enabled':False}
    entry=SimpleNamespace(data={'service':'fuelcheck'},options={OPTION:current})
    service=routine_options.POLICIES['NSW']['service'];entry.data['service']=service
    store=SimpleNamespace(resume=lambda now:None)
    host=SimpleNamespace(paused=set(),clients={},prepare=lambda *a,**k:store,clock=lambda:datetime.now(UTC))
    async def io(call,*args):return call(*args)
    hass=SimpleNamespace(data={routine_options.KEY:host},async_add_executor_job=io)
    flow=SimpleNamespace(config_entry=entry,hass=hass,
        async_create_entry=lambda **kw:dict(type='create_entry',**kw),
        async_show_form=lambda **kw:dict(type='form',**kw),_provider_options_copy=lambda:{})
    submitted={k:v for k,v in current.items() if k!='version'}
    submitted['price_minutes']=current['price_minutes']+1;submitted['resume_after_review']=True
    result=await routine_options.step(flow,submitted)
    assert result['step_id']=='routine_recovery_result'
    assert 'Recovery was not authorised' in result['description_placeholders']['recovery_result']


@pytest.mark.asyncio
async def test_nsw_review_reconciles_accounting_before_authorisation(monkeypatch):
    calls=[]
    @asynccontextmanager
    async def lock(*_):
        calls.append('lock');yield
    monkeypatch.setattr(routine_runtime,'lock_wait',lock)
    store=SimpleNamespace(resume=lambda now:calls.append('resume'),state=lambda:{'pending':{}})
    async def io(call):return call()
    async def authorise(provider):
        calls.append('authorise');return {'accepted':False,'state':'retry_limit_reached'}
    host=SimpleNamespace(hass=object(),lock=object(),enabled=lambda p:True,stores={'NSW':store},
        clock=lambda:datetime.now(UTC),drained_io=io,cached_states={},authorise_recovery=authorise)
    result=await routine_runtime.Host.review_accounting_and_authorise(host,'NSW')
    assert calls==['lock','resume','authorise'] and result['state']=='retry_limit_reached'
    assert host.cached_states['NSW']=={'pending':{}}


def test_nsw_oauth_and_full_share_one_manual_authorisation():
    from custom_components.fuel_prices_atlas import manual_recovery as manual
    now=datetime(2028,3,2,tzinfo=UTC);events=[];cycles=[];charges=[]
    for index in range(3):
        at=now-timedelta(hours=6-2*index);request=len(events)+1
        reserve={'kind':'reserve','at':at.isoformat(),'operation':'full'}
        cycle={'kind':'finish','at':(at+timedelta(seconds=1)).isoformat(),'operation':'full',
            'requests':[request],'outcome':'processing_or_transport_failure','hold':None,
            'scheduling':{'purpose':'recovery','acquisition_outcome':'transport_failure'}}
        events.extend((reserve,cycle));cycles.append(cycle);charges.append(('full',at))
    grant=len(events)+1
    events.append({'kind':'resume','at':(now-timedelta(seconds=5)).isoformat(),
                   'manual_recovery':{'schema':manual.SCHEMA,'episode':'no_published_generation'}})
    oauth={'kind':'reserve','at':(now-timedelta(seconds=1)).isoformat(),'operation':'oauth',
           'recovery_reservation':{'manual_grant':grant}}
    events.append(oauth)
    state={'events':events,'cycles':cycles,'pending':{},'hold':None,'responses':{},'cache':None}
    options={**defaults('NSW'),'enabled':True}
    host=SimpleNamespace(options=lambda _:options,enabled=lambda *args,**kw:True,
        clients={},datasets={},snapshots={},errors={})
    # This models the existing same-transaction OAuth exception at the full
    # reservation boundary. It must not impose a new one-hour delay on itself.
    result=recovery_runtime.decision(host,'NSW',state,charges,100,now,manual_inflight=grant)
    assert result.action=='ready' and result.operation=='full' and result.attempts_used==3
    assert manual.inspect(state,'NSW')['reservation']==len(events)
    assert recovery_runtime.decision(host,'NSW',state,charges,100,now).state=='retry_limit_reached'
    oauth_id=len(events)
    finish={'kind':'finish','at':now.isoformat(),'operation':'full','requests':[oauth_id],
        'outcome':'processing_or_transport_failure','hold':None,
        'scheduling':{'purpose':'recovery','acquisition_outcome':'transport_failure'}}
    events.append(finish);cycles.append(finish);state['responses'][oauth_id]=200
    host.cached_states={'NSW':state};host.refreshing={}
    decision=recovery_runtime.decision(host,'NSW',state,charges,100,now)
    recorded=recovery_runtime.public(host,'NSW',decision,now)['manual_recovery']
    assert recorded['request_id']==oauth_id and recorded['outcome']=='transport_failure'
    assert recorded['http_status'] is None  # OAuth 200 is not the full-data response.


def test_issue_stays_open_until_prices_are_restored():
    from custom_components.fuel_prices_atlas import operational_issues
    details={'automatic_updates_configured':True,'cache_state':'expired',
        'recovery':{'state':'transport_failure','action':'wait',
                    'manual_recovery':{'state':'authorised'}}}
    pending=operational_issues.classify('QLD',details)
    assert pending['id']=='QLD:retry_limit_reached' and pending['manual_recovery_pending']
    details['cache_state']='acquired_cache'
    assert operational_issues.classify('QLD',details)['title']=='Recovery authorised'
    details['cache_state']='expired'
    details['automatic_updates_configured']=False
    assert 'off' in operational_issues.classify('QLD',details)['remedy']
    details['automatic_updates_configured']=True
    details['recovery']['manual_recovery'].update(scheduler_action='wait',next_permitted_attempt='2028-03-01T01:00:00+00:00')
    assert operational_issues.classify('QLD',details)['next_permitted_attempt']=='2028-03-01T01:00:00+00:00'
    details['recovery']['manual_recovery'].update(scheduler_action='hold',restriction='Provider consent is required.')
    blocked=operational_issues.classify('QLD',details)
    assert 'blocked' in blocked['cause'] and blocked['remedy']=='Provider consent is required.'
    details['recovery']['manual_recovery']['state']='reserved'
    details['recovery']['state']='uncertain_request';details['acquisition_in_progress']=True
    assert operational_issues.classify('QLD',details)['title']=='Recovery in progress'
    details['acquisition_in_progress']=False
    interrupted=operational_issues.classify('QLD',details)
    assert interrupted['id']=='QLD:uncertain_request' and 'still counted' in interrupted['cause']
    details['recovery']={'state':'retry_limit_reached','action':'hold',
                         'manual_recovery':{'state':'completed','outcome':'transport_failure','http_status':200}}
    failed=operational_issues.classify('QLD',details)
    assert failed['id']=='QLD:retry_limit_reached' and 'transport or response' in failed['cause'] and 'HTTP status was 200' in failed['cause']
    for outcome,word in (('failed_validation','validation'),('authentication_failure','rejected access'),
                         ('rate_limited','rate-limited'),('internal_processing_failure','processing failure'),
                         ('failed_publication','did not publish'),('reference_staged','reference data'),
                         ('unknown_outcome','outcome is not established'),('published','some data')):
        details['recovery']['manual_recovery']['outcome']=outcome
        assert word in operational_issues.classify('QLD',details)['cause']
    details['cache_state']='acquired_cache';details['recovery']={'state':'valid_current','action':'wait'}
    assert operational_issues.classify('QLD',details) is None


def test_waiting_grant_is_not_reused_after_independent_publication():
    from custom_components.fuel_prices_atlas import manual_recovery as manual
    at='2028-03-01T00:00:00+00:00';later='2028-03-01T01:00:00+00:00'
    events=[{'kind':'resume','at':at,'manual_recovery':{'schema':manual.SCHEMA,'episode':'no_published_generation'}},
        {'kind':'reserve','at':later,'operation':'prices'},
        {'kind':'finish','at':later,'operation':'prices','requests':[2],'outcome':'success','cache':{},
         'scheduling':{'purpose':'normal','acquisition_outcome':'published','published_members':['QLD']}}]
    state={'events':events,'cycles':[events[-1]],'pending':{},'hold':None,'responses':{2:200}}
    host=SimpleNamespace(cached_states={'QLD':state},refreshing={})
    result=SimpleNamespace(state='valid_current',action='wait',operation='prices',affected_members=(),
        explanation='Current prices available.',public=lambda:{'next_permitted_attempt':None})
    value=recovery_runtime.public(host,'QLD',result,datetime.fromisoformat(later))
    assert value['manual_recovery']['state']=='superseded'
    assert value['manual_recovery']['outcome']=='superseded_by_publication'
    assert manual.inspect(state,'QLD')['grant'] is None
    events=[events[0],{'kind':'reserve','at':later,'operation':'prices','recovery_reservation':{'manual_grant':1}},
        {'kind':'finish','at':later,'operation':'prices','requests':[2],
         'outcome':'operator_reviewed_unknown_outcome_charges_retained','cache':None,
         'scheduling':{'acquisition_outcome':'transport_failure'}}]
    state={'events':events,'cycles':[events[-1]],'pending':{},'hold':None,'responses':{2:200}}
    host.cached_states['QLD']=state
    value=recovery_runtime.public(host,'QLD',result,datetime.fromisoformat(later))
    assert value['manual_recovery']['outcome']=='unknown_outcome'

@pytest.mark.asyncio
async def test_native_recovery_progress_reports_unknown_if_task_is_cancelled():
    task=asyncio.create_task(asyncio.sleep(60))
    flow=SimpleNamespace(_routine_recovery_task=task,config_entry=SimpleNamespace(options={}),
        async_show_progress=lambda **kw:dict(type='progress',**kw),
        async_show_progress_done=lambda **kw:dict(type='progress_done',**kw),
        async_show_form=lambda **kw:dict(type='form',**kw))
    first=await routine_options.recovery_progress(flow)
    again=await routine_options.recovery_progress(flow)
    assert first['progress_task'] is task and again['progress_task'] is task
    task.cancel()
    with pytest.raises(asyncio.CancelledError):await task
    assert (await routine_options.recovery_progress(flow))['type']=='progress_done'
    result=await routine_options.recovery_result(flow)
    assert 'could not be confirmed' in result['description_placeholders']['recovery_result']
    assert 'may already have been authorised' in result['description_placeholders']['recovery_result']

@pytest.mark.asyncio
@pytest.mark.parametrize(('state','expected'), [
    ({'pending':{},'hold':None},0),
    ({'pending':{1:{'operation':'prices'}},'hold':None},1),
    ({'pending':{},'hold':'invalid_auth'},1),
])
async def test_empty_resume_optimisation_keeps_pending_and_hold_review(monkeypatch,state,expected):
    import asyncio
    calls=[]
    store=SimpleNamespace(resume=lambda now:calls.append('resume'),state=lambda:state)
    host=SimpleNamespace(hass=object(),provider_options_locks={'QLD':asyncio.Lock()},lock=asyncio.Lock(),
        paused=set(),next_check={},cached_states={},errors={},clock=lambda:datetime.now(UTC),
        invalidate_provider=lambda p:None,read_options_for_apply=lambda p:{})
    def prepare(p,options,first=False):
        host.cached_states[p]=state
        return store
    host.prepare=prepare
    async def io(call,*args):return call(*args)
    host.drained_io=io
    await routine_runtime.Host.apply_provider_options(host,'QLD',{},resume=True,avoid_empty_resume=True)
    assert calls==(['resume'] if expected else [])

@pytest.mark.parametrize(('value','zone','expected'),[
    ('2026-12-15T13:00:00Z','Australia/Sydney','16 Dec 2026, 12:00:00 AM AEDT'),
    ('2026-12-16T01:00:00Z','Australia/Sydney','16 Dec 2026, 12:00:00 PM AEDT'),
    ('2026-10-03T16:00:00Z','Australia/Sydney','4 Oct 2026, 3:00:00 AM AEDT'),
    ('2026-12-16T12:23:05Z','Australia/Perth','16 Dec 2026, 8:23:05 PM AWST'),
    ('invalid','Australia/Sydney','Time unavailable'),
    ('2026-12-16T12:23:05','Australia/Sydney','Time unavailable'),
])
def test_native_timestamp_display(value,zone,expected):
    from custom_components.fuel_prices_atlas.presentation_datetime import instant
    assert instant(value,zone,include_zone=True)==expected

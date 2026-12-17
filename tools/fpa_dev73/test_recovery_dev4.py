"""Offline reproduction of the reported exhausted QLD recovery journey."""
from contextlib import asynccontextmanager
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
    monkeypatch.setattr(fuelcheck_storage,'PrivateDirectory',directory)
    monkeypatch.setattr(dispatcher,'async_dispatcher_send',lambda *_:None)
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
    wire=SyntheticQLDSession(clock=lambda:feed.now)
    host=routine_runtime.Host(hass,clock=lambda:feed.now,session_factory=lambda _:wire)
    host.running=True;hass.data[routine_runtime.KEY]=host
    try:
        host.prepare('QLD',entry.options[OPTION],first=True)
        for _ in range(8):
            await host.tick()
            if 'QLD' in host.snapshots:break
            feed.now+=timedelta(minutes=1)
        assert host.snapshots['QLD'].rows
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
            async_show_form=lambda **kw:dict(type='form',**kw),_provider_options_copy=lambda:{})
        submitted={k:v for k,v in entry.options[OPTION].items() if k!='version'}|{'resume_after_review':True}
        result=await routine_options.step(flow,submitted)
        assert result['type']=='form' and result['step_id']=='routine_recovery_result'
        assert 'Recovery authorised' in result['description_placeholders']['recovery_result']
        state,charges=host.stores['QLD'].read_accounting()
        after=recovery_runtime.decision(host,'QLD',state,charges,host.stores['QLD'].ceiling,feed.now)
        assert after.action in ('ready','wait')
        assert after.attempts_used==3 and list(charges)==charges_before
        assert len(wire.operations)==count_before and host.snapshots['QLD'].rows==saved
        status=recovery_runtime.public(host,'QLD',after,feed.now)
        assert status['manual_recovery']['state']=='authorised'
        assert status['manual_recovery']['request_id'] is None
        again=await host.authorise_recovery('QLD')
        assert again['accepted'] is True and again['authorisation']=='already_recorded'
        # Reopen the real journal before dispatch; the user grant survives.
        old=host.stores['QLD']; path=old.path; ceiling=old.ceiling; controls=old.compliance_controls
        old.close()
        reopened=routine_storage.Store(path,'QLD','synthetic-account','synthetic-connection',ceiling,
                                      compliance_controls=controls)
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


def test_issue_stays_open_until_prices_are_restored():
    from custom_components.fuel_prices_atlas import operational_issues
    details={'automatic_updates_configured':True,'cache_state':'expired',
        'recovery':{'state':'transport_failure','action':'wait',
                    'manual_recovery':{'state':'authorised'}}}
    pending=operational_issues.classify('QLD',details)
    assert pending['id']=='QLD:retry_limit_reached' and pending['manual_recovery_pending']
    details['recovery']['manual_recovery']['state']='reserved'
    details['recovery']['state']='uncertain_request';details['acquisition_in_progress']=True
    assert operational_issues.classify('QLD',details)['title']=='Recovery in progress'
    details['recovery']={'state':'retry_limit_reached','action':'hold',
                         'manual_recovery':{'state':'completed'}}
    assert operational_issues.classify('QLD',details)['id']=='QLD:retry_limit_reached'
    details['cache_state']='acquired_cache';details['recovery']={'state':'valid_current','action':'wait'}
    assert operational_issues.classify('QLD',details) is None

"""Charged, file-backed pretransport proof; no remote/provider transport."""
import asyncio
from copy import deepcopy
from datetime import timedelta
import json
from pathlib import Path
from types import SimpleNamespace
from secrets import token_urlsafe

import pytest

from custom_components.fuel_prices_atlas import routine_runtime, routine_storage, routine_policy
from custom_components.fuel_prices_atlas import operational_issues as issues
from tools.fpa_dev72.test_myfuel_nt import app, step
from tools.housekeeping.synthetic_ha import synthetic_ha_config


async def reserve(host,operation,*,marked=True,gap=timedelta(minutes=1)):
    store=host.stores['NT']
    def write():
        identity=store.reserve(operation,host.clock(),gap,guarded_transport=marked)
        host.cached_states['NT']=store.state()
        return identity
    return await host.drained_io(write)


async def reconcile(host,p='NT'):
    return await host.drained_io(host.reconcile_pretransport,p,host.cached_states[p],host.clock())


async def test_marked_nt_reference_closes_once_after_restart_without_refund_or_send(app):
    feed,entry,legacy,hass,factory=app
    host=await factory(first=True)
    identity=await reserve(host,'reference',gap=timedelta(hours=2))
    before=deepcopy(host.cached_states['NT']['events'][identity-1])
    await host.io(host.close)
    restored=await factory()
    state=restored.cached_states['NT']
    assert not state['pending'] and state['events'][identity-1]==before
    assert len(restored.stores['NT']._charges(state['events']))==1
    terminal=state['cycles'][-1]
    assert terminal['outcome']=='interrupted_before_handoff'
    assert terminal['processing_diagnostic']['charge_retained'] is True
    assert terminal['next_due']>=(feed.now+timedelta(hours=2)).isoformat()
    assert state['cache'] is None and not restored.snapshots
    assert not feed.calls
    await reconcile(restored)
    assert (await restored.io(restored.stores['NT'].state))['events']==state['events']


@pytest.mark.parametrize('bad',['legacy','token','handoff','malformed_guard','clock','live_owner'])
async def test_nt_unproven_or_in_flight_request_remains_held(app,bad,monkeypatch):
    feed,entry,legacy,hass,factory=app
    host=await factory(first=True)
    operation='token' if bad=='token' else 'reference'
    if bad=='malformed_guard':
        store=host.stores['NT']
        await host.io(lambda:store._append('reserve',feed.now,operation=operation,
            transport_guard={'schema':'unverified'}))
        host.cached_states['NT']=await host.io(store.state)
    else:
        await reserve(host,operation,marked=bad not in ('legacy','token'))
    if bad=='handoff':
        await host.io(host.stores['NT'].handoff,1,feed.now)
        host.cached_states['NT']=await host.io(host.stores['NT'].state)
    if bad=='clock':feed.now-=timedelta(seconds=1)
    before=deepcopy(host.cached_states['NT']['events'])
    if bad=='live_owner':
        with host.acquiring('NT'):
            await reconcile(host)
    else:await reconcile(host)
    state=await host.io(host.stores['NT'].state)
    assert state['pending'] and state['events']==before
    assert len(host.stores['NT']._charges(state['events']))==1 and not feed.calls


@pytest.mark.parametrize('expired',[False,True])
async def test_verified_partial_nt_cohort_is_retained_but_not_promoted(app,expired):
    feed,entry,legacy,hass,factory=app
    host=await factory(first=True)
    await step(feed,host,3)  # token, reference, first of two price batches
    assert len(host.nt_cache.pending)==2 and 'NT' not in host.snapshots
    original_cache=deepcopy(host.cached_states['NT']['cache'])
    original_times=tuple(d.envelope.finished for d in host.nt_cache.pending)
    await reserve(host,'prices')
    if expired:feed.advance(minutes=181)
    used=len(host.stores['NT']._charges(host.cached_states['NT']['events']))
    calls=list(feed.calls)
    state=await reconcile(host)
    assert not state['pending'] and state['cache']==original_cache
    assert tuple(d.envelope.finished for d in host.nt_cache.pending)==original_times
    assert len(host.nt_cache.pending)==2 and 'NT' not in host.snapshots
    assert len(host.stores['NT']._charges(state['events']))==used and feed.calls==calls
    if expired:
        from custom_components.fuel_prices_atlas.nt_runtime import cohort_expired
        assert cohort_expired(host.nt_cache.pending,feed.now)


async def test_nt_price_reservation_without_a_verified_reference_is_not_reconciled(app):
    feed,entry,legacy,hass,factory=app
    host=await factory(first=True)
    await reserve(host,'prices')
    state=await reconcile(host)
    assert state['pending'] and 'NT' in host.errors and not feed.calls


@pytest.mark.parametrize('point',['before_finish','after_finish'])
async def test_reconciliation_append_interruption_is_idempotent_on_restart(app,monkeypatch,point):
    feed,entry,legacy,hass,factory=app
    host=await factory(first=True)
    await reserve(host,'reference')
    store=host.stores['NT'];append=store._append
    def interrupted(kind,*args,**kwargs):
        if kind=='finish':
            if point=='after_finish':append(kind,*args,**kwargs)
            raise OSError('authored reconciliation interruption')
        return append(kind,*args,**kwargs)
    monkeypatch.setattr(store,'_append',interrupted)
    await reconcile(host)
    assert 'NT' in host.errors
    await host.io(host.close)
    restarted=await factory()
    state=restarted.cached_states['NT']
    assert not state['pending'] and len(state['cycles'])==1
    assert len(restarted.stores['NT']._charges(state['events']))==1 and not feed.calls


@pytest.mark.parametrize('change',['origin','corrupt_chain','corrupt_v2_head'])
async def test_unverifiable_original_evidence_is_preserved_and_held(app,change):
    feed,entry,legacy,hass,factory=app
    if change=='corrupt_chain':
        # Preserve the legacy-v1 corruption witness alongside the new v2 case.
        root=Path(hass.config.path('.storage','fuel_prices_au_routine_v1'))
        root.mkdir()
        old=await asyncio.to_thread(lambda:routine_storage.Store(root/'NT','NT',entry.data['account_id'],entry.data['connection_id'],100,create=True))
        old.close()
    host=await factory(first=True)
    await reserve(host,'reference')
    store=host.stores['NT']
    path=(store.path/'origin.json' if change=='origin' else
          store._journal_path()/'head.json' if change=='corrupt_v2_head' else next(store.path.glob('*/e-*.json')))
    original=path.read_bytes()
    value=json.loads(original)
    if change=='origin':value['account']='different-account'
    elif change=='corrupt_chain':value['previous']='invalid-chain'
    else:value['record']['digest']='invalid-chain'
    revised=json.dumps(value).encode()
    path.write_bytes(revised)
    await reconcile(host)
    assert 'NT' in host.errors and path.read_bytes()==revised and not feed.calls


@pytest.fixture
async def shared(app,monkeypatch,tmp_path):
    feed,entry,legacy,hass,factory=app
    host=routine_runtime.Host(hass,clock=lambda:feed.now)
    host.running=True
    monkeypatch.setattr(host,'enabled',lambda p,**kw:True)
    monkeypatch.setattr(host,'options',lambda p:{**routine_policy.defaults(p),'enabled':True})
    monkeypatch.setattr(host,'controls',lambda p:{})
    monkeypatch.setattr(host,'verify_seed',lambda p:None)
    monkeypatch.setattr(host,'effective_ceiling',lambda p:100)
    store=await host.io(lambda:routine_storage.Store(tmp_path/'shared','NSW','account','connection',100,create=True))
    host.stores['NSW']=store;host.cached_states['NSW']=await host.io(store.state)
    try:yield feed,host,store
    finally:await host.io(host.close)


@pytest.mark.parametrize('operation',['full','reference'])
async def test_onegov_lone_data_request_preserves_original_floor_and_recovery_budget(shared,operation):
    feed,host,store=shared
    episode=feed.now.isoformat()
    def write():
        store.dispatch_guard=lambda *a:{'schema':'fpa.recovery.schedule.v1','purpose':'recovery',
            'recovery_episode':episode,'attempts_used':2}
        store.reserve(operation,feed.now,timedelta(hours=3),guarded_transport=True)
        host.cached_states['NSW']=store.state()
    await host.io(write)
    state=await reconcile(host,'NSW')
    assert not state['pending'] and len(store._charges(state['events']))==1
    terminal=state['cycles'][-1]
    assert terminal['operation']==operation and terminal['cache'] is None
    assert terminal['next_due']>=(feed.now+timedelta(hours=3)).isoformat()
    assert terminal['scheduling']['purpose']=='recovery'
    assert terminal['scheduling']['attempts_used']==2
    assert terminal['scheduling']['recovery_episode']==episode
    assert not feed.calls


@pytest.mark.parametrize('case',['oauth','compound','legacy','handoff'])
async def test_onegov_authentication_compound_or_unknown_outcome_is_not_resolved(shared,case):
    feed,host,store=shared
    def write():
        if case in ('oauth','compound'):store.reserve('oauth',feed.now,timedelta(minutes=1))
        if case!='oauth':
            identity=store.reserve('full',feed.now,timedelta(hours=1),guarded_transport=case!='legacy')
            if case=='handoff':store.handoff(identity,feed.now)
        host.cached_states['NSW']=store.state()
    await host.io(write)
    before=deepcopy(host.cached_states['NSW']['events'])
    state=await reconcile(host,'NSW')
    assert state['pending'] and state['events']==before and not feed.calls


@pytest.mark.parametrize('failure',['before_write','after_write','readback','readback_v1'])
async def test_marked_handoff_must_complete_durable_readback_before_real_handler(app,monkeypatch,failure):
    feed,entry,legacy,hass,factory=app
    if failure=='readback_v1':
        root=Path(hass.config.path('.storage','fuel_prices_au_routine_v1'));root.mkdir()
        old=await asyncio.to_thread(lambda:routine_storage.Store(root/'NT','NT',entry.data['account_id'],entry.data['connection_id'],100,create=True))
        old.close()
    host=await factory(first=True)
    await step(feed,host)  # Existing token path is intentionally not attested.
    assert feed.calls==['token']
    store=host.stores['NT'];append=store._append
    if failure in ('readback','readback_v1'):
        directory=routine_storage.PrivateDirectory
        read=directory.read;failed=False
        prior_events=len(host.cached_states['NT']['events'])
        def interrupted_read(self,name):
            nonlocal failed
            raw=read(self,name)
            if not failed and (name.startswith('e-') or name=='head.json'):
                value=json.loads(raw)
                event=(value['payload'] if name.startswith('e-') else
                       value['record']['tail'][-1][1]['payload'] if value['record']['tail'] else {})
                if event.get('kind')=='handoff' and event['request']>prior_events:
                    failed=True;raise OSError('authored guarded readback interruption')
            return raw
        monkeypatch.setattr(directory,'read',interrupted_read)
    else:
        def interrupted_append(kind,*args,**kwargs):
            if kind=='handoff':
                assert kwargs['verify_write'] is True
                if failure=='after_write':append(kind,*args,**kwargs)
                raise OSError('authored handoff write interruption')
            return append(kind,*args,**kwargs)
        monkeypatch.setattr(store,'_append',interrupted_append)
    await host.tick()
    assert feed.calls==['token']  # Reference transport handler was never invoked.
    state=await host.io(store.state)
    assert state['pending'] and 'NT' in host.errors
    assert len(store._charges(state['events']))==2
    if failure!='before_write':
        assert state['handoffs']  # Positive handoff evidence is never guessed away.
        await host.io(host.close)
        restarted=await factory()
        assert restarted.cached_states['NT']['pending']
        assert feed.calls==['token']


async def test_atomic_terminal_proof_recheck_refuses_late_handoff(shared):
    feed,host,store=shared
    await host.io(lambda:store.reserve('full',feed.now,timedelta(hours=1),guarded_transport=True))
    proof=await host.io(lambda:store.pretransport_candidate(feed.now,cohort_verified=True,owner_active=False))
    assert proof is not None
    await host.io(store.handoff,proof.request_id,feed.now)
    with pytest.raises(routine_storage.StorageError,match='routine_pretransport_evidence_changed'):
        await host.io(lambda:store.complete([proof.request_id],proof.operation,'interrupted_before_handoff',
            feed.now,proof.minimum_not_before,pretransport=proof))
    state=await host.io(store.state)
    assert state['pending'] and not state['cycles'] and len(store._charges(state['events']))==1


async def test_no_guard_is_minted_for_authentication(shared):
    feed,host,store=shared
    with pytest.raises(routine_storage.StorageError,match='routine_pretransport_operation_invalid'):
        await host.io(lambda:store.reserve('oauth',feed.now,timedelta(minutes=1),guarded_transport=True))
    assert not (await host.io(store.state))['events']


async def test_onegov_normal_catalogue_cadence_does_not_delay_full_price_reconciliation(shared):
    feed,host,store=shared
    catalogue_due=feed.now+timedelta(days=1)
    def write():
        request=store.reserve('reference',feed.now,timedelta(minutes=1))
        store.complete([request],'reference','success',feed.now,catalogue_due)
        store.reserve('full',feed.now,timedelta(hours=1),guarded_transport=True)
        host.cached_states['NSW']=store.state()
    await host.io(write)
    state=await reconcile(host,'NSW')
    assert not state['pending']
    assert state['next_due']['full']==feed.now+timedelta(hours=1)
    assert state['next_due']['reference']==catalogue_due
    assert len(store._charges(state['events']))==2 and not feed.calls


@pytest.mark.parametrize('operation',['oauth','full','reference'])
async def test_actual_shared_client_reservation_wiring_attests_data_only(shared,monkeypatch,operation):
    feed,host,store=shared
    entry=SimpleNamespace(data={'credentials':{name:token_urlsafe(18) for name in ('client_id','client_secret')}})
    monkeypatch.setattr(host,'entry',lambda p:entry)
    monkeypatch.setattr(host,'_session',lambda p:None)  # No session or handler exists.
    client=host._client('NSW')
    await host.io(client._dispatch_reservation,operation,'NSW|TAS')
    event=next(iter(host.cached_states['NSW']['pending'].values()))
    if operation=='oauth':assert 'transport_guard' not in event
    else:
        assert event['transport_guard']['schema']=='fuelpricesau.pretransport.v1'
        assert event['transport_guard']['operation']==operation
    assert len(store._charges(host.cached_states['NSW']['events']))==1 and not feed.calls


async def test_owner_replacement_during_proof_cannot_write_late_terminal(app,monkeypatch):
    feed,entry,legacy,hass,factory=app
    host=await factory(first=True)
    await reserve(host,'reference')
    store=host.stores['NT'];candidate=store.pretransport_candidate
    def replaced(*args,**kwargs):
        proof=candidate(*args,**kwargs)
        host.generations['NT']=host.generations.get('NT',0)+1
        return proof
    monkeypatch.setattr(store,'pretransport_candidate',replaced)
    state=await reconcile(host)
    assert state['pending'] and not state['cycles'] and 'NT' not in host.errors
    assert len(store._charges(state['events']))==1 and not feed.calls

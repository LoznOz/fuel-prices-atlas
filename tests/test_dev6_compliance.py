"""Offline checks for explicit, evidence-bound intended-use assessments."""
from copy import deepcopy
from datetime import UTC, datetime
from types import SimpleNamespace

import pytest

from custom_components.fuel_prices_atlas import provider_compliance as compliance


@pytest.mark.asyncio
async def test_status_sensor_keeps_last_stable_projection_during_source_churn(monkeypatch):
    from custom_components.fuel_prices_atlas import sensor
    from custom_components.fuel_prices_atlas.fuelcheck_consumer import DATA
    cache=SimpleNamespace(enabled=True,host=None)
    hass=SimpleNamespace(data={DATA:cache})
    entity=sensor.FuelCheckDomainStatus(hass,'NSW')
    entity._details={'cache_state':'ready','current_price_count':2}
    entity._source_available=True;entity._profile_enabled=True
    async def changing(*args,**kwargs):raise ValueError('status_inputs_changed')
    monkeypatch.setattr(sensor,'async_status',changing)
    await entity._async_refresh()
    assert entity._details=={'cache_state':'ready','current_price_count':2}
    assert entity.native_value=='unknown' and entity.extra_state_attributes['projection_status']=='temporarily_unavailable_source_changed'
    async def defective(*args,**kwargs):raise ValueError('synthetic_deterministic_defect')
    monkeypatch.setattr(sensor,'async_status',defective)
    with pytest.raises(ValueError,match='synthetic_deterministic_defect'):
        await entity._async_refresh()


@pytest.mark.asyncio
async def test_status_sensor_coalesces_changes_and_stops_on_unload(monkeypatch):
    import asyncio
    from homeassistant.helpers import dispatcher,event
    from custom_components.fuel_prices_atlas import sensor
    callbacks=[];removers=[];calls=[]
    first_started=asyncio.Event();release=asyncio.Event();second_started=asyncio.Event()
    monkeypatch.setattr(dispatcher,'async_dispatcher_connect',lambda hass,signal,cb:(callbacks.append(cb) or (lambda:None)))
    monkeypatch.setattr(event,'async_track_time_interval',lambda hass,cb,interval:(lambda:None))
    hass=SimpleNamespace(data={},async_create_task=asyncio.create_task)
    entity=sensor.FuelCheckDomainStatus(hass,'NSW');entity.hass=hass
    monkeypatch.setattr(entity,'async_on_remove',removers.append)
    async def refresh():
        calls.append(len(calls))
        if len(calls)==2:first_started.set();await release.wait()
        if len(calls)==3:second_started.set()
    monkeypatch.setattr(entity,'_async_refresh',refresh)
    await entity.async_added_to_hass()
    callbacks[0]();await asyncio.wait_for(first_started.wait(),2)
    callbacks[0]();callbacks[0]();release.set()
    await asyncio.wait_for(second_started.wait(),2);await asyncio.sleep(0)
    assert len(calls)==3
    removers[0]();callbacks[0]();await asyncio.sleep(0)
    assert entity._removed and len(calls)==3


@pytest.mark.asyncio
async def test_status_sensor_unload_cancels_active_projection_and_pending_rerun(monkeypatch):
    import asyncio
    from homeassistant.helpers import dispatcher,event
    from custom_components.fuel_prices_atlas import sensor
    callbacks=[];removers=[];calls=[];entered=asyncio.Event();release=asyncio.Event()
    monkeypatch.setattr(dispatcher,'async_dispatcher_connect',lambda hass,signal,cb:(callbacks.append(cb) or (lambda:None)))
    monkeypatch.setattr(event,'async_track_time_interval',lambda hass,cb,interval:(lambda:None))
    hass=SimpleNamespace(data={},async_create_task=asyncio.create_task)
    entity=sensor.FuelCheckDomainStatus(hass,'NSW');entity.hass=hass
    monkeypatch.setattr(entity,'async_on_remove',removers.append)
    async def refresh():
        calls.append(len(calls))
        if len(calls)>1:entered.set();await release.wait()
    monkeypatch.setattr(entity,'_async_refresh',refresh)
    await entity.async_added_to_hass()
    callbacks[0]();await asyncio.wait_for(entered.wait(),2);callbacks[0]()
    task=entity._refresh_task;removers[0]()
    with pytest.raises(asyncio.CancelledError):await task
    await asyncio.sleep(0);callbacks[0]();await asyncio.sleep(0)
    assert entity._removed and len(calls)==2


@pytest.mark.asyncio
async def test_status_sensor_retries_initial_churn_after_listeners_are_registered(monkeypatch):
    import asyncio
    from homeassistant.helpers import dispatcher,event
    from custom_components.fuel_prices_atlas import sensor
    callbacks=[];removers=[];calls=[];retried=asyncio.Event()
    monkeypatch.setattr(dispatcher,'async_dispatcher_connect',lambda hass,signal,cb:(callbacks.append(cb) or (lambda:None)))
    monkeypatch.setattr(event,'async_track_time_interval',lambda hass,cb,interval:(lambda:None))
    hass=SimpleNamespace(data={},async_create_task=asyncio.create_task)
    entity=sensor.FuelCheckDomainStatus(hass,'NSW');entity.hass=hass
    monkeypatch.setattr(entity,'async_on_remove',removers.append)
    async def refresh():
        calls.append(len(calls))
        if len(calls)==1:return False
        assert callbacks;retried.set()
    monkeypatch.setattr(entity,'_async_refresh',refresh)
    await entity.async_added_to_hass();await asyncio.wait_for(retried.wait(),2)
    assert len(calls)==2
    removers[0]();await asyncio.sleep(0)


@pytest.mark.asyncio
async def test_status_sensor_does_not_publish_previous_owner_projection(monkeypatch):
    from custom_components.fuel_prices_atlas import sensor
    from custom_components.fuel_prices_atlas.fuelcheck_consumer import DATA
    from custom_components.fuel_prices_atlas.monitoring import KEY
    cache=SimpleNamespace(enabled=True,host=None)
    hass=SimpleNamespace(data={DATA:cache,KEY:SimpleNamespace(owner_id='old-owner')})
    entity=sensor.FuelCheckDomainStatus(hass,'NSW');entity.hass=hass;entity.entity_id='sensor.synthetic'
    entity._details={'cache_state':'ready','current_price_count':2};entity._source_available=True
    entity._projection_viewer='old-owner';published=[]
    monkeypatch.setattr(entity,'async_write_ha_state',lambda:published.append(True))
    async def changed(*args,**kwargs):
        hass.data[KEY]=SimpleNamespace(owner_id='new-owner')
        return {'NSW':{'cache_state':'ready','current_price_count':2}}
    monkeypatch.setattr(sensor,'async_status',changed)
    await entity._async_refresh()
    assert entity._details=={} and entity.native_value=='unknown' and published==[True]


@pytest.mark.asyncio
async def test_status_sensor_clears_prior_owner_before_a_changing_projection(monkeypatch):
    from custom_components.fuel_prices_atlas import sensor
    from custom_components.fuel_prices_atlas.fuelcheck_consumer import DATA
    from custom_components.fuel_prices_atlas.monitoring import KEY
    cache=SimpleNamespace(enabled=True,host=None)
    hass=SimpleNamespace(data={DATA:cache,KEY:SimpleNamespace(owner_id='new-owner')})
    entity=sensor.FuelCheckDomainStatus(hass,'NSW');entity.hass=hass;entity.entity_id='sensor.synthetic'
    entity._details={'cache_state':'ready','current_price_count':2};entity._source_available=True
    entity._projection_viewer='old-owner';published=[]
    monkeypatch.setattr(entity,'async_write_ha_state',lambda:published.append(entity.native_value))
    async def changing(*args,**kwargs):raise ValueError('status_inputs_changed')
    monkeypatch.setattr(sensor,'async_status',changing)
    await entity._async_refresh()
    assert entity._details=={} and entity.native_value=='unknown'
    assert published==['unknown']


@pytest.mark.asyncio
async def test_status_sensor_does_not_publish_churn_after_unload(monkeypatch):
    from custom_components.fuel_prices_atlas import sensor
    from custom_components.fuel_prices_atlas.fuelcheck_consumer import DATA
    cache=SimpleNamespace(enabled=True,host=None)
    hass=SimpleNamespace(data={DATA:cache})
    entity=sensor.FuelCheckDomainStatus(hass,'NSW');entity.hass=hass;entity.entity_id='sensor.synthetic'
    published=[];monkeypatch.setattr(entity,'async_write_ha_state',lambda:published.append(True))
    async def unloading(*args,**kwargs):
        entity._removed=True
        raise ValueError('status_inputs_changed')
    monkeypatch.setattr(sensor,'async_status',unloading)
    await entity._async_refresh()
    assert not published and not entity._projection_unavailable


@pytest.mark.parametrize('assessment', [None, False, 'true'])
def test_missing_or_unverified_assessment_cannot_become_clearance(monkeypatch, assessment):
    policy=deepcopy(compliance.REGISTRY['policies']['qld.private.consumer.v1'])
    if assessment is None:
        policy.pop('intended_use_verified')
    else:
        policy['intended_use_verified']=assessment
    policy['activation_blocker']=None
    monkeypatch.setitem(compliance.REGISTRY['policies'],'synthetic.unverified',policy)
    assert compliance.reason('synthetic.unverified',{},action='acquire')=='compliance_assessment_unverified'
    entry=SimpleNamespace(data={'account_id':'synthetic','connection_id':'synthetic'})
    with pytest.raises(compliance.ComplianceError,match='compliance_assessment_unverified'):
        compliance.acknowledged_review('synthetic.unverified',entry,'a'*32)


def test_qld_defined_use_keeps_existing_review_and_owner_gate():
    now=datetime(2026,12,18,tzinfo=UTC)
    entry=SimpleNamespace(data={'account_id':'synthetic','connection_id':'synthetic'})
    policy=compliance.binding('QLD')
    controls=compliance.acknowledged_review(policy,entry,'a'*32,now=now)['controls']
    assert compliance.reason(policy,controls,action='acquire',now=now) is None
    assert compliance.reason(policy,controls,action='display',viewer_id='a'*32,now=now) is None
    assert compliance.reason(policy,controls,action='display',viewer_id='b'*32,now=now)=='private_owner_required'
    assert compliance.reason(policy,controls,action='export',now=now)=='personal_use_output_prohibited'


@pytest.mark.parametrize('actions', [None, [], ['metadata', 'display'], ['acquire','acquire'], ['acquire','export']])
def test_unassessed_acquisition_is_held_even_with_other_assessed_actions(monkeypatch,actions):
    policy=deepcopy(compliance.REGISTRY['policies']['qld.private.consumer.v1'])
    if actions is None:policy.pop('assessed_actions')
    else:policy['assessed_actions']=actions
    monkeypatch.setitem(compliance.REGISTRY['policies'],'synthetic.scoped',policy)
    assert compliance.reason('synthetic.scoped',{},action='acquire')=='compliance_use_unverified'


def test_generic_policy_does_not_depend_on_australian_provider_names(monkeypatch):
    policy=deepcopy(compliance.REGISTRY['policies']['nt.private.current.v1'])
    policy.update(source='Synthetic overseas feed',assessment_reference='Synthetic test assessment',
                  synthetic_currency='NZD',synthetic_volume_unit='gallon',synthetic_credentials_required=False)
    monkeypatch.setitem(compliance.REGISTRY['policies'],'synthetic.foreign',policy)
    monkeypatch.setitem(compliance.REGISTRY['bindings'],'SYNTHETIC_FOREIGN','synthetic.foreign')
    entry=SimpleNamespace(data={'account_id':'synthetic','connection_id':'synthetic'})
    now=datetime(2026,12,18,tzinfo=UTC)
    controls=compliance.acknowledged_review('synthetic.foreign',entry,'a'*32,now=now)['controls']
    assert compliance.binding('SYNTHETIC_FOREIGN')=='synthetic.foreign'
    assert compliance.reason('synthetic.foreign',controls,action='lookup',viewer_id='a'*32,now=now) is None
    assert compliance.reason('synthetic.foreign',controls,action='lookup',viewer_id='b'*32,now=now)=='private_owner_required'


@pytest.mark.parametrize('provider', ['QLD','VIC','NT'])
def test_existing_review_remains_valid_for_declared_private_runtime_actions(provider):
    now=datetime(2026,12,18,tzinfo=UTC)
    entry=SimpleNamespace(data={'account_id':'synthetic','connection_id':'synthetic'})
    policy=compliance.binding(provider)
    controls=compliance.acknowledged_review(policy,entry,'a'*32,now=now)['controls']
    for action in ('metadata','acquire','store','display','lookup'):
        assert compliance.reason(policy,controls,action=action,viewer_id='a'*32,now=now) is None


@pytest.mark.parametrize('key', ['source','licence_title','licence_url','assessment_reference','product_scope','retention','freshness','licence_sha256'])
def test_missing_required_policy_evidence_fails_closed(monkeypatch,key):
    policy=deepcopy(compliance.REGISTRY['policies']['qld.private.consumer.v1'])
    policy.pop(key)
    monkeypatch.setitem(compliance.REGISTRY['policies'],'synthetic.incomplete',policy)
    assert compliance.reason('synthetic.incomplete',{},action='acquire')=='compliance_declaration_incomplete'
    entry=SimpleNamespace(data={'account_id':'synthetic','connection_id':'synthetic'})
    with pytest.raises(compliance.ComplianceError,match='compliance_declaration_incomplete'):
        compliance.acknowledged_review('synthetic.incomplete',entry,'a'*32)


@pytest.mark.parametrize('provider',['WA','NSW','ACT','TAS'])
def test_declared_legacy_transport_guard_requires_live_review(provider):
    state={'approved':True}
    guard=lambda:state['approved']
    compliance.require_legacy_transport_guard(provider,guard)
    for rejected in (None, lambda:False, lambda:'enabled'):
        with pytest.raises(compliance.ComplianceError,match='legacy_transport_review_required'):
            compliance.require_legacy_transport_guard(provider,rejected)
    state['approved']=False
    with pytest.raises(compliance.ComplianceError,match='legacy_transport_review_required'):
        compliance.require_legacy_transport_guard(provider,guard)


async def test_fuelcheck_single_dispatch_rechecks_existing_authority_before_handoff():
    from custom_components.fuel_prices_atlas.provider_transport import OneDispatchSession
    calls=[];allowed={'value':True}
    class Wire:
        def request(self,*args,**kwargs):
            calls.append('prepared')
            return kwargs['middlewares'][0]
    session=OneDispatchSession(Wire(),provider='NSW',legacy_compliance_guard=lambda:allowed['value'])
    middleware=session.request('GET','https://synthetic.invalid')
    async def handler(request):calls.append('handoff')
    allowed['value']=False
    with pytest.raises(compliance.ComplianceError,match='legacy_transport_review_required'):
        await middleware(object(),handler)
    assert calls==['prepared']
    with pytest.raises(compliance.ComplianceError,match='legacy_transport_review_required'):
        session.request('GET','https://synthetic.invalid')
    assert calls==['prepared']


def test_legacy_fuelcheck_guard_tracks_current_client_and_unload(monkeypatch):
    from homeassistant.helpers import aiohttp_client
    from custom_components.fuel_prices_atlas.fuelcheck_runtime import Host
    monkeypatch.setattr(aiohttp_client,'async_get_clientsession',lambda hass:object())
    host=Host.__new__(Host)
    host.hass=object();host.client_factory=None;host._closed=False
    host.authorization=True;host.requires_review=False
    host.scheduler=SimpleNamespace(session=SimpleNamespace(enabled=True,client=None))
    client=host._client({'client_id':'synthetic','client_secret':'synthetic'})
    guard=client._session._legacy_compliance_guard
    assert guard() is False
    host.scheduler.session.client=client
    assert guard() is True
    host.scheduler.session.enabled=False
    assert guard() is False
    host.scheduler.session=SimpleNamespace(enabled=True,client=object())
    assert guard() is False
    host.scheduler.session.client=client;host.requires_review=True
    assert guard() is False


def test_fuelcheck_authority_withdrawn_during_seed_check_prevents_reservation():
    from threading import RLock
    from custom_components.fuel_prices_atlas.routine_runtime import Host
    state={'enabled':True};reservations=[]
    store=SimpleNamespace(reserve=lambda *args,**kwargs:reservations.append(args))
    host=SimpleNamespace(
        entry=lambda provider:SimpleNamespace(data={'credentials':{'client_id':'synthetic','client_secret':'synthetic'}}),
        stores={'NSW':store},generations={'NSW':0},enabled=lambda provider:state['enabled'],
        recovery_decisions={},options=lambda provider:{'price_minutes':60,'catalogue_hours':24},
        hass=SimpleNamespace(data={}),_io_lock=RLock(),verify_seed=lambda provider:state.update(enabled=False),
        clients={},_session=lambda provider:object(),drained_io=lambda *args:None,
        clock=lambda:datetime(2026,12,18,tzinfo=UTC))
    client=Host._client(host,'NSW')
    with pytest.raises(compliance.ComplianceError,match='legacy_transport_review_required'):
        client._dispatch_reservation('full','NSW|TAS')
    assert reservations==[]


@pytest.mark.parametrize('provider',['WA','NSW','ACT','TAS'])
def test_legacy_guard_metadata_cannot_disappear_silently(monkeypatch,provider):
    monkeypatch.delitem(compliance.REGISTRY['legacy_transport_guards'],provider)
    with pytest.raises(compliance.ComplianceError,match='legacy_transport_guard_missing'):
        compliance.require_legacy_transport_guard(provider,lambda:True)


def test_malformed_legacy_guard_metadata_cannot_be_used(monkeypatch):
    monkeypatch.setitem(compliance.REGISTRY['legacy_transport_guards'],'WA',
                        {'kind':'bound_personal_use_review','assessment_reference':1,'scope':'private'})
    with pytest.raises(compliance.ComplianceError,match='legacy_transport_guard_invalid'):
        compliance.require_legacy_transport_guard('WA',lambda:True)


def test_unintegrated_placeholder_cannot_bypass_legacy_checks(monkeypatch):
    monkeypatch.setitem(compliance.REGISTRY['legacy_transport_guards'],'TAS',{'kind':'not_integrated'})
    with pytest.raises(compliance.ComplianceError,match='legacy_transport_guard_invalid'):
        compliance.require_legacy_transport_guard('TAS',lambda:True)
    monkeypatch.setitem(compliance.REGISTRY['legacy_use_policies'],'TAS',{'kind':'not_integrated'})
    assert compliance.legacy_use_reason('TAS','display')=='legacy_use_metadata_invalid'


def test_legacy_guard_failure_is_classified_without_disclosing_details():
    def failed():raise RuntimeError('synthetic private detail')
    with pytest.raises(compliance.ComplianceError,match='legacy_transport_review_unavailable') as error:
        compliance.require_legacy_transport_guard('WA',failed)
    assert 'synthetic private detail' not in str(error.value)


@pytest.mark.parametrize('provider',['NSW','ACT','TAS'])
def test_recorded_fuelcheck_use_policy_is_explicit_and_fails_closed(monkeypatch,provider):
    for action in ('store','display','lookup'):
        assert compliance.legacy_use_reason(provider,action) is None
    assert compliance.legacy_use_reason(provider,'export')=='legacy_use_not_approved'
    policy=deepcopy(compliance.REGISTRY['legacy_use_policies'][provider])
    policy['actions']=['store',{'invalid':'entry'}]
    monkeypatch.setitem(compliance.REGISTRY['legacy_use_policies'],provider,policy)
    assert compliance.legacy_use_reason(provider,'display')=='legacy_use_metadata_invalid'
    monkeypatch.delitem(compliance.REGISTRY['legacy_use_policies'],provider)
    assert compliance.legacy_use_reason(provider,'display')=='legacy_use_metadata_missing'


def test_act_use_decision_does_not_block_nsw_or_tas_rows(monkeypatch):
    from custom_components.fuel_prices_atlas.multi_consumer import Cache
    from custom_components.fuel_prices_atlas.price_measurement import AU_BASIS
    now=datetime(2026,12,18,tzinfo=UTC)
    def row(provider,fingerprint):
        return SimpleNamespace(provider=provider,canonical='u91',basis=AU_BASIS,
            envelope=SimpleNamespace(finished_at=now),original=SimpleNamespace(station_fingerprint=fingerprint))
    nsw,act,tas=row('NSW','nsw'),row('NSW','act'),row('TAS','tas')
    cache=SimpleNamespace(rows=[nsw,act,tas],
        family=SimpleNamespace(classifications={'nsw':{'geographical_jurisdiction':'NSW'},'act':{'geographical_jurisdiction':'ACT'}}),
        _prepared=SimpleNamespace(eligibility_reader=lambda at:None),
        compliance_reason=lambda provider,action='display',viewer_id=None:compliance.legacy_use_reason(provider,action))
    approved,excluded=Cache._eligible_rows(cache,'u91','unified',now,'synthetic-user')
    assert approved==[nsw,act,tas] and not excluded
    original=deepcopy(compliance.REGISTRY['legacy_use_policies']['ACT'])
    policy=deepcopy(original);policy['actions']=['store','lookup']
    monkeypatch.setitem(compliance.REGISTRY['legacy_use_policies'],'ACT',policy)
    approved,excluded=Cache._eligible_rows(cache,'u91','unified',now,'synthetic-user')
    assert approved==[nsw,tas] and excluded['compliance_use_not_cleared']==1


def test_denied_act_rows_do_not_influence_visible_price_quality(monkeypatch):
    from threading import RLock
    from custom_components.fuel_prices_atlas import price_quality
    from custom_components.fuel_prices_atlas.multi_consumer import Cache
    def row(provider,fingerprint):
        return SimpleNamespace(provider=provider,original=SimpleNamespace(station_fingerprint=fingerprint))
    nsw,act,tas=row('NSW','nsw'),row('NSW','act'),row('TAS','tas')
    rows=[nsw,act,tas];shared={'quality':{'existing':'preserved'},'rows':rows,'lock':RLock()};seen=[]
    cache=SimpleNamespace(rows=rows,_row_cache=shared,
        family=SimpleNamespace(classifications={'nsw':{'geographical_jurisdiction':'NSW'},'act':{'geographical_jurisdiction':'ACT'}}),
        compliance_reason=lambda provider,action='display',viewer_id=None:compliance.legacy_use_reason(provider,action))
    monkeypatch.setattr(price_quality,'flags',lambda rows:(seen.extend(rows) or {}))
    original=deepcopy(compliance.REGISTRY['legacy_use_policies']['ACT'])
    policy=deepcopy(original);policy['actions']=['store','lookup']
    monkeypatch.setitem(compliance.REGISTRY['legacy_use_policies'],'ACT',policy)
    assert Cache.quality_for_viewer(cache,'synthetic-user')=={}
    assert Cache.quality_for_viewer(cache,'synthetic-user')=={}
    assert seen==[nsw,tas] and shared['quality']=={'existing':'preserved'}
    assert len(shared['policy_quality'])==1
    monkeypatch.setitem(compliance.REGISTRY['legacy_use_policies'],'ACT',original)
    assert Cache.quality_for_viewer(cache,'synthetic-user') is shared['quality']
    assert seen==[nsw,tas]


def test_quality_does_not_use_replaced_generation(monkeypatch):
    from threading import RLock
    from custom_components.fuel_prices_atlas import price_quality
    from custom_components.fuel_prices_atlas.multi_consumer import Cache
    old=[SimpleNamespace(provider='TAS')];new=[SimpleNamespace(provider='TAS')];seen=[]
    shared={'rows':new,'quality':{'new-generation':True},'lock':RLock()}
    cache=SimpleNamespace(rows=old,_row_cache=shared,
        compliance_reason=lambda provider,action='display',viewer_id=None:compliance.legacy_use_reason(provider,action))
    monkeypatch.setattr(price_quality,'flags',lambda rows:(seen.append(rows) or {'old-generation':True}))
    assert Cache.quality_for_viewer(cache,'synthetic-user')=={'old-generation':True}
    assert seen==[old] and shared['quality']=={'new-generation':True}


def test_shared_source_geographic_metadata_is_validated(monkeypatch):
    assert compliance.legacy_geographic_scopes('NSW')==('ACT',)
    monkeypatch.setitem(compliance.REGISTRY['legacy_geographic_scopes'],'NSW',[{'invalid':'scope'}])
    with pytest.raises(compliance.ComplianceError,match='legacy_geography_metadata_invalid'):
        compliance.legacy_geographic_scopes('NSW')


def test_compact_generation_changes_when_act_display_scope_changes(monkeypatch):
    from custom_components.fuel_prices_atlas import location_catalog
    from custom_components.fuel_prices_atlas.multi_consumer import Cache
    monkeypatch.setattr(location_catalog,'saved_places',lambda owner:[])
    cache=object.__new__(Cache)
    cache.family=SimpleNamespace(enabled=True,datasets={})
    cache.host=SimpleNamespace(snapshots={},states={})
    cache.owner=None;cache.hass=SimpleNamespace(config=SimpleNamespace(latitude=-35.3,longitude=149.1))
    before=cache.compact_generation('synthetic-user')
    policy=deepcopy(compliance.REGISTRY['legacy_use_policies']['ACT']);policy['actions']=['store','lookup']
    monkeypatch.setitem(compliance.REGISTRY['legacy_use_policies'],'ACT',policy)
    assert cache.compact_generation('synthetic-user')!=before


def test_act_lookup_policy_preserves_other_favourite_locations(monkeypatch):
    from custom_components.fuel_prices_atlas.multi_consumer import Cache
    def row(code):
        return SimpleNamespace(provider='NSW',source_domain='NSW',station_code=code,
            station_name=code,station_fingerprint=code,original=SimpleNamespace(station_fingerprint=code),
            location=SimpleNamespace(latitude=-35.3,longitude=149.1))
    rows=[row('nsw'),row('act')]
    cache=SimpleNamespace(_rows=lambda:rows,
        family=SimpleNamespace(classifications={'nsw':{'geographical_jurisdiction':'NSW'},'act':{'geographical_jurisdiction':'ACT'}}),
        compliance_reason=lambda provider,action='display',viewer_id=None:compliance.legacy_use_reason(provider,action))
    identities=[['NSW','NSW',code,'U91','u91'] for code in ('nsw','act')]
    assert len(Cache.favourite_locations(cache,identities,'synthetic-user'))==2
    policy=deepcopy(compliance.REGISTRY['legacy_use_policies']['ACT']);policy['actions']=['store','display']
    monkeypatch.setitem(compliance.REGISTRY['legacy_use_policies'],'ACT',policy)
    result=Cache.favourite_locations(cache,identities,'synthetic-user')
    assert set(result)=={('NSW','NSW','nsw')}


def test_unknown_shared_source_geography_is_held_when_a_scope_is_denied(monkeypatch):
    from custom_components.fuel_prices_atlas.multi_consumer import Cache
    row=SimpleNamespace(provider='NSW',original=SimpleNamespace(station_fingerprint='unknown'))
    cache=SimpleNamespace(family=SimpleNamespace(classifications={}),
        compliance_reason=lambda provider,action='display',viewer_id=None:compliance.legacy_use_reason(provider,action))
    decisions=Cache.use_decisions(cache,{'NSW'},'display','synthetic-user')
    assert Cache.row_use_reason(cache,row,'display','synthetic-user',decisions) is None
    policy=deepcopy(compliance.REGISTRY['legacy_use_policies']['ACT']);policy['actions']=['store','lookup']
    monkeypatch.setitem(compliance.REGISTRY['legacy_use_policies'],'ACT',policy)
    decisions=Cache.use_decisions(cache,{'NSW'},'display','synthetic-user')
    assert Cache.row_use_reason(cache,row,'display','synthetic-user',decisions)=='legacy_use_not_approved'


def test_denied_store_scope_does_not_expose_source_counts(monkeypatch):
    from custom_components.fuel_prices_atlas.multi_consumer import Cache
    now=datetime(2026,12,18,tzinfo=UTC)
    family=SimpleNamespace(domain_status=lambda at:{'NSW':{'cache_state':'acquired_cache',
        'accepted':8,'by_fuel':{'u91':8},'geographical_station_counts':{'ACT':2}},
        'TAS':{'cache_state':'missing'}})
    cache=SimpleNamespace(family=family,host=SimpleNamespace(states={},snapshots={}),
        compliance_reason=lambda provider,action='display',viewer_id=None:
            compliance.legacy_use_reason(provider,action) if provider in ('NSW','ACT','TAS','WA') else None)
    policy=deepcopy(compliance.REGISTRY['legacy_use_policies']['NSW']);policy['actions']=['display','lookup']
    monkeypatch.setitem(compliance.REGISTRY['legacy_use_policies'],'NSW',policy)
    result=Cache.domain_status(cache,now,'synthetic-user')
    assert result['NSW']['compliance_status']=='use_not_cleared'
    assert not {'accepted','by_fuel','geographical_station_counts'} & result['NSW'].keys()
    assert result['TAS']['cache_state']=='missing'


@pytest.mark.parametrize('operation',['catalog','lookup','query','status'])
@pytest.mark.parametrize('change',['none','review','replacement','user_disabled','store_policy'])
async def test_consumer_response_rechecks_authority_during_serialisation(operation,change,monkeypatch):
    import json
    from yarl import URL
    from custom_components.fuel_prices_atlas.fuelcheck_consumer import DATA
    from custom_components.fuel_prices_atlas import fuelcheck_view
    from custom_components.fuel_prices_atlas.fuelcheck_view import Search
    from custom_components.fuel_prices_atlas import data,provider_onboarding
    state={'revision':1}
    cache=SimpleNamespace(compact_generation=lambda viewer:state['revision'],
        catalog_private=lambda viewer:{'products':[]},
        lookup_private=lambda text,viewer:{'matches':['synthetic cached result']},
        source_licences=lambda:[],query=lambda payload,viewer_id=None:{'results':['synthetic cached result']},
        domain_status=lambda now,viewer_id=None:{})
    hass=SimpleNamespace(data={DATA:cache},config_entries=SimpleNamespace(async_entries=lambda domain:[]))
    monkeypatch.setattr(data,'runtime',lambda current:SimpleNamespace(definitions=[]))
    monkeypatch.setattr(provider_onboarding,'catalog',lambda definitions:[])
    async def status(*args,**kwargs):return {'synthetic':'status'}
    monkeypatch.setattr(fuelcheck_view,'async_status',status)
    user=SimpleNamespace(id='synthetic-user',is_active=True,is_admin=False)
    async def executor(function,*args):
        if function is json.dumps:
            if change=='review':state['revision']+=1
            if change=='replacement':hass.data[DATA]=object()
            if change=='user_disabled':user.is_active=False
            if change=='store_policy':
                policy=deepcopy(compliance.REGISTRY['legacy_use_policies']['NSW']);policy['actions']=['display','lookup']
                monkeypatch.setitem(compliance.REGISTRY['legacy_use_policies'],'NSW',policy)
        return function(*args)
    hass.async_add_executor_job=executor
    class Request(dict):
        headers={};url=URL('http://localhost/api/fuel_prices_atlas/fuelcheck_review')
        content_type='application/json'
        body=json.dumps({'operation':operation,'payload':{'text':'synthetic'} if operation=='lookup' else {}})
        content_length=len(body);app={'hass':hass}
        async def text(self):return self.body
    response=await Search().post(Request(hass_user=user))
    changed=change not in ('none','store_policy') or (change=='store_policy' and operation=='status')
    assert response.status==(409 if changed else 200)
    if changed:assert json.loads(response.text)=={'error':'search_inputs_changed'}


def test_fuelcheck_store_checks_shared_act_scope_before_writing(monkeypatch):
    from contextlib import nullcontext
    from custom_components.fuel_prices_atlas import fuelcheck_storage, routine_storage
    compliance.require_legacy_store(['NSW','TAS'])
    with pytest.raises(compliance.ComplianceError,match='legacy_store_metadata_invalid'):
        compliance.require_legacy_store(['unknown'])
    policy=deepcopy(compliance.REGISTRY['legacy_use_policies']['ACT']);policy['actions']=['display','lookup']
    monkeypatch.setitem(compliance.REGISTRY['legacy_use_policies'],'ACT',policy)
    writes=[]
    routine=SimpleNamespace(provider='NSW',io=SimpleNamespace(write_once=lambda *args:writes.append(args)))
    dataset=SimpleNamespace(acquisition=SimpleNamespace(selector='NSW'))
    with pytest.raises(compliance.ComplianceError,match='legacy_use_not_approved'):
        routine_storage.Store._cache(routine,dataset)
    legacy=SimpleNamespace(io=SimpleNamespace(locked=lambda:nullcontext()),
        _chain=lambda *args:writes.append(args))
    with pytest.raises(compliance.ComplianceError,match='legacy_use_not_approved'):
        fuelcheck_storage.Store.save(legacy,SimpleNamespace(datasets={'NSW':dataset}))
    assert writes==[]
    compliance.require_legacy_store(['TAS'])


def test_empty_fuelcheck_status_can_persist_without_data_policy(monkeypatch):
    from contextlib import nullcontext
    from custom_components.fuel_prices_atlas import fuelcheck_storage
    monkeypatch.delitem(compliance.REGISTRY,'legacy_store_dependencies')
    compliance.require_legacy_store([])
    with pytest.raises(compliance.ComplianceError,match='legacy_store_metadata_missing'):
        compliance.require_legacy_store(['NSW'])
    writes=[]
    store=SimpleNamespace(io=SimpleNamespace(locked=lambda:nullcontext(),write_once=lambda name,raw:writes.append(name)),
        _chain=lambda prefix:([],None),fault=lambda point:None)
    fuelcheck_storage.Store.save(store,SimpleNamespace(datasets={},checkpoint=lambda:{}))
    assert writes==['s-00000001.json']


def test_wa_consumer_scope_requires_existing_bound_review():
    key='_fpa_wa_use_review'
    assert compliance.legacy_use_reason('WA','display',{})=='legacy_use_review_required'
    context={key:{'entry':{'status':'personal_use_confirmed'}}}
    for action in ('store','display','lookup'):
        assert compliance.legacy_use_reason('WA',action,context) is None
    assert compliance.legacy_use_reason('WA','export',context)=='legacy_use_not_approved'
    context[key]['entry']['status']='review_unavailable'
    assert compliance.legacy_use_reason('WA','display',context)=='legacy_use_review_required'
    context[key]['second']={'status':'personal_use_confirmed'}
    assert compliance.legacy_use_reason('WA','display',context)=='legacy_use_review_required'


@pytest.mark.asyncio
async def test_status_projection_rechecks_review_after_inflight_work():
    import asyncio
    from custom_components.fuel_prices_atlas import status_projection
    data={'_fpa_wa_use_review':{'entry':{'status':'personal_use_confirmed'}}}
    hass=SimpleNamespace(data=data,async_create_task=asyncio.create_task)
    entered=asyncio.Event();release=asyncio.Event();calls=[]
    async def executor(function):
        result=function();calls.append(result)
        if len(calls)==1:
            entered.set();await release.wait()
        return result
    hass.async_add_executor_job=executor
    cache=SimpleNamespace(enabled=True,hass=hass,host=None,
        domain_status=lambda now:{'allowed':compliance.legacy_use_reason('WA','display',data) is None})
    broker=status_projection.Broker(hass,cache)
    task=asyncio.create_task(broker.get(None))
    await entered.wait()
    data['_fpa_wa_use_review']['entry']['status']='review_unavailable'
    release.set()
    assert await task=={'allowed':False}
    assert calls==[{'allowed':True},{'allowed':False}]
    data['_fpa_wa_use_review']['entry']['status']='personal_use_confirmed'
    assert await broker.get(None)=={'allowed':True}
    assert len(calls)==3


@pytest.mark.asyncio
async def test_status_projection_fails_closed_when_review_changes_twice():
    import asyncio
    from custom_components.fuel_prices_atlas import status_projection
    review={'status':'personal_use_confirmed'}
    data={'_fpa_wa_use_review':{'entry':review}}
    hass=SimpleNamespace(data=data,async_create_task=asyncio.create_task)
    calls=[]
    async def executor(function):
        result=function();calls.append(result)
        review['status']='review_unavailable' if len(calls)==1 else 'personal_use_confirmed'
        return result
    hass.async_add_executor_job=executor
    cache=SimpleNamespace(enabled=True,hass=hass,host=None,
        domain_status=lambda now:{'allowed':compliance.legacy_use_reason('WA','display',data) is None})
    with pytest.raises(ValueError,match='status_inputs_changed'):
        await status_projection.Broker(hass,cache).get(None)
    assert calls==[{'allowed':True},{'allowed':False}]


def test_fuelcheck_denied_commit_retains_reserved_charge_and_existing_state(tmp_path,monkeypatch):
    from datetime import timedelta
    import json
    from custom_components.fuel_prices_atlas import routine_storage,provider_snapshots
    from custom_components.fuel_prices_atlas.core_bridge import core_module
    from tools.fpa_startup_02.verify_ed32_journal import Disk
    monkeypatch.setattr(routine_storage,'PrivateDirectory',Disk)
    now=datetime(2026,12,18,tzinfo=UTC)
    store=routine_storage.Store(tmp_path/'NSW','NSW','synthetic-account','synthetic-connection',100,create=True)
    try:
        adapter=core_module('adapters.fuelcheck_family')
        raw=json.dumps({'stations':[{'code':'1','state':'NSW','name':'Synthetic station','brand':'Synthetic',
            'address':'Synthetic address','location':{'latitude':-33.8,'longitude':151.1}}],
            'prices':[{'stationcode':1,'state':'NSW','fueltype':'U91','price':159.9,'lastupdated':'18/12/2026 10:00:00'}]}).encode()
        saved=adapter.build_dataset(raw,adapter.Acquisition('NSW',provider_snapshots.sha(raw),now,now,'trusted_transport'))
        store.seed_cache(saved,now)
        original_bodies={p.name:p.read_bytes() for p in (tmp_path/'NSW').glob('body-*')}
        assert original_bodies
        request=store.reserve('full',now,timedelta(0))
        store.handoff(request,now);store.response(request,200,now)
        before=store.state()
        policy=deepcopy(compliance.REGISTRY['legacy_use_policies']['ACT']);policy['actions']=['display','lookup']
        monkeypatch.setitem(compliance.REGISTRY['legacy_use_policies'],'ACT',policy)
        dataset=SimpleNamespace(acquisition=SimpleNamespace(selector='NSW'))
        with pytest.raises(compliance.ComplianceError,match='legacy_use_not_approved'):
            store.complete([request],'full','success',now,now+timedelta(hours=1),value=dataset)
        after=store.state()
        assert after['pending']==before['pending'] and after['cache']==before['cache']
        assert len(store._charges(after['events']))==1
        assert {p.name:p.read_bytes() for p in (tmp_path/'NSW').glob('body-*')}==original_bodies
        store.close()
        store=routine_storage.Store(tmp_path/'NSW','NSW','synthetic-account','synthetic-connection',100)
        restored=store.state()
        assert restored['pending']==before['pending'] and restored['cache']==before['cache']
        assert len(store._charges(restored['events']))==1
        assert store.load_cache(state=restored).raw_source==raw
    finally:
        store.close()

import pytest
from homeassistant.components import persistent_notification as pn
from custom_components.fuel_prices_atlas import operational_issues as issues
from tools.provider_validation.test_identity_registry_runtime import instance


def test_exhausted_recovery_explains_expiry_and_distinguishes_provider_quota():
    value=issues.classify('QLD',{'automatic_updates_configured':True,'cache_state':'expired',
        'recovery':{'state':'retry_limit_reached','action':'hold'}})
    assert 'separate from the provider account quota' in value['cause']
    assert 'expired' in value['impact'] and 'Download the issue report' in value['remedy']
    assert value['automatic_recovery'] is False


@pytest.mark.parametrize('details',[
    {'automatic_updates_configured':False,'cache_state':'expired'},
    {'cache_state':'missing','recovery':{'state':'initial_acquisition','action':'wait'}},
    {'cache_state':'expired','recovery':{'state':'recovering','action':'wait'}},
    {'cache_state':'acquired_cache','station_name_changed':True},
    {'cache_state':'missing','price_period':{'state':'not_yet_published'}},
])
def test_ordinary_states_do_not_create_faults(details):
    assert issues.classify('VIC',details) is None


async def test_issue_dedup_dismiss_resolution_restart_and_new_episode(instance,monkeypatch):
    hass,_=instance
    created=[];dismissed=[]
    monkeypatch.setattr(pn,'async_create',lambda *a,**k:created.append(k['notification_id']))
    monkeypatch.setattr(pn,'async_dismiss',lambda hass,key:dismissed.append(key))
    manager=issues.Issues(hass)
    fault={'automatic_updates_configured':True,'recovery':{'state':'repeated_validation_failure','action':'hold'}}
    await manager.update('VIC',fault)
    await manager.update('VIC',fault)
    assert len(created)==1
    key='VIC:repeated_validation_failure'
    await manager.action({'id':key,'action':'dismiss'})
    await manager.update('VIC',fault)
    assert len(created)==1 and manager.public()['issues'][0]['dismissed']
    restarted=issues.Issues(hass)
    await restarted.update('VIC',fault)
    assert len(created)==1
    await restarted.update('VIC',{'cache_state':'acquired_cache'})
    assert not restarted.public()['issues']
    assert not restarted.decisions
    await restarted.update('VIC',fault)
    assert len(created)==2
    assert restarted.public()['issues'][0]['severity']=='error'


async def test_preferences_and_reminder_are_persisted_without_resolving_fault(instance,monkeypatch):
    hass,_=instance
    monkeypatch.setattr(pn,'async_create',lambda *a,**k:None)
    monkeypatch.setattr(pn,'async_dismiss',lambda *a,**k:None)
    manager=issues.Issues(hass)
    await manager.update('QLD',{'fetch_status':'invalid_auth'})
    key='QLD:credential_review_required'
    await manager.action({'preferences':{'notifications':False,'reminder_minutes':1440}})
    await manager.action({'id':key,'action':'remind'})
    assert manager.public()['issues'][0]['remind_at']
    assert len(manager.active)==1
    restarted=issues.Issues(hass);await restarted.load()
    assert restarted.preferences==manager.preferences
    assert restarted.decisions==manager.decisions
    with pytest.raises(ValueError):await manager.action({'preferences':{'notifications':True,'reminder_minutes':-1}})

async def test_explicit_reminder_fires_when_only_new_faults_selected(instance,monkeypatch):
    from datetime import UTC,datetime,timedelta
    class Clock(datetime):
        current=datetime(2026,12,18,tzinfo=UTC)
        @classmethod
        def now(cls,tz=None):return cls.current
    monkeypatch.setattr(issues,'datetime',Clock)
    hass,_=instance;created=[]
    monkeypatch.setattr(pn,'async_create',lambda *a,**k:created.append(k['notification_id']))
    monkeypatch.setattr(pn,'async_dismiss',lambda *a,**k:None)
    manager=issues.Issues(hass);fault={'fetch_status':'invalid_auth'}
    await manager.update('QLD',fault)
    await manager.action({'id':'QLD:credential_review_required','action':'remind'})
    Clock.current+=timedelta(minutes=59);await manager.update('QLD',fault)
    assert len(created)==1 and len(manager.active)==1
    Clock.current+=timedelta(minutes=1);await manager.update('QLD',fault)
    assert len(created)==2 and len(manager.active)==1
    await manager.update('QLD',fault)
    assert len(created)==2

@pytest.mark.parametrize('restart',[False,True])
async def test_explicit_reminder_respects_disabled_notifications_and_survives_restart(instance,monkeypatch,restart):
    from datetime import UTC,datetime,timedelta
    class Clock(datetime):
        current=datetime(2026,12,18,tzinfo=UTC)
        @classmethod
        def now(cls,tz=None):return cls.current
    monkeypatch.setattr(issues,'datetime',Clock)
    hass,_=instance;created=[]
    monkeypatch.setattr(pn,'async_create',lambda *a,**k:created.append(k['notification_id']))
    monkeypatch.setattr(pn,'async_dismiss',lambda *a,**k:None)
    manager=issues.Issues(hass);fault={'fetch_status':'invalid_auth'}
    await manager.update('QLD',fault)
    await manager.action({'id':'QLD:credential_review_required','action':'remind'})
    await manager.action({'preferences':{'notifications':False,'reminder_minutes':1440}})
    if restart:manager=issues.Issues(hass)
    Clock.current+=timedelta(hours=1);await manager.update('QLD',fault)
    assert len(created)==1 and len(manager.active)==1
    await manager.action({'preferences':{'notifications':True,'reminder_minutes':1440}})
    await manager.update('QLD',fault)
    assert len(created)==2 and len(manager.active)==1
    await manager.update('QLD',fault)
    assert len(created)==2

async def test_reminder_timer_fires_without_a_status_update_and_cancels_when_resolved(instance,monkeypatch):
    from datetime import UTC,datetime,timedelta
    from homeassistant.helpers import event
    class Clock(datetime):
        current=datetime(2026,12,18,tzinfo=UTC)
        @classmethod
        def now(cls,tz=None):return cls.current
    monkeypatch.setattr(issues,'datetime',Clock)
    scheduled=[]
    def track(hass,callback,deadline):
        row={'callback':callback,'deadline':deadline,'cancelled':False};scheduled.append(row)
        return lambda:row.update(cancelled=True)
    monkeypatch.setattr(event,'async_track_point_in_utc_time',track)
    hass,_=instance;created=[]
    monkeypatch.setattr(pn,'async_create',lambda *a,**k:created.append(k['notification_id']))
    monkeypatch.setattr(pn,'async_dismiss',lambda *a,**k:None)
    manager=issues.Issues(hass);fault={'fetch_status':'invalid_auth'};key='QLD:credential_review_required'
    await manager.update('QLD',fault)
    await manager.action({'id':key,'action':'remind'})
    first=scheduled[-1];assert first['deadline']==Clock.current+timedelta(hours=1)
    Clock.current+=timedelta(hours=1);await first['callback'](Clock.current)
    assert len(created)==2 and key in manager.active
    await first['callback'](Clock.current)
    assert len(created)==2
    await manager.action({'id':key,'action':'remind'})
    second=scheduled[-1]
    await manager.update('QLD',{'cache_state':'acquired_cache'})
    assert second['cancelled'] and key not in manager.active
    Clock.current+=timedelta(hours=1);await second['callback'](Clock.current)
    assert len(created)==2

async def test_reminder_timer_never_publishes_for_a_stale_owner(instance,monkeypatch):
    from datetime import UTC,datetime,timedelta
    from homeassistant.helpers import event
    class Clock(datetime):
        current=datetime(2026,12,18,tzinfo=UTC)
        @classmethod
        def now(cls,tz=None):return cls.current
    monkeypatch.setattr(issues,'datetime',Clock);scheduled=[]
    monkeypatch.setattr(event,'async_track_point_in_utc_time',lambda hass,callback,deadline:(scheduled.append(callback) or (lambda:None)))
    hass,_=instance;created=[];owner={'active':True}
    monkeypatch.setattr(pn,'async_create',lambda *a,**k:created.append(k['notification_id']))
    monkeypatch.setattr(pn,'async_dismiss',lambda *a,**k:None)
    manager=issues.Issues(hass)
    await manager.update('QLD',{'fetch_status':'invalid_auth'},current=lambda:owner['active'])
    await manager.action({'id':'QLD:credential_review_required','action':'remind'})
    owner['active']=False;Clock.current+=timedelta(hours=1);await scheduled[-1](Clock.current)
    await manager.action({'preferences':{'notifications':True,'reminder_minutes':1440}})
    assert len(created)==1

async def test_reminder_scheduler_failure_keeps_issue_and_saved_decision(instance,monkeypatch,caplog):
    from homeassistant.helpers import event
    hass,_=instance;created=[]
    monkeypatch.setattr(pn,'async_create',lambda *a,**k:created.append(k['notification_id']))
    monkeypatch.setattr(pn,'async_dismiss',lambda *a,**k:None)
    def fail(*args):raise RuntimeError('synthetic scheduler failure')
    monkeypatch.setattr(event,'async_track_point_in_utc_time',fail)
    manager=issues.Issues(hass);fault={'fetch_status':'invalid_auth'};key='QLD:credential_review_required'
    await manager.update('QLD',fault)
    await manager.action({'id':key,'action':'remind'})
    assert key in manager.active and manager.decisions[key]['action']=='remind'
    assert len(created)==1 and 'could not be scheduled' in caplog.text
    await manager.update('QLD',fault)
    assert key in manager.active and len(created)==1

async def test_failed_reminder_cancellation_cannot_publish_stale_notification(instance,monkeypatch,caplog):
    from datetime import UTC,datetime,timedelta
    from homeassistant.helpers import event
    class Clock(datetime):
        current=datetime(2026,12,18,tzinfo=UTC)
        @classmethod
        def now(cls,tz=None):return cls.current
    monkeypatch.setattr(issues,'datetime',Clock);callbacks=[]
    def track(hass,callback,deadline):
        callbacks.append(callback)
        def fail():raise RuntimeError('synthetic cancellation failure')
        return fail
    monkeypatch.setattr(event,'async_track_point_in_utc_time',track)
    hass,_=instance;created=[]
    monkeypatch.setattr(pn,'async_create',lambda *a,**k:created.append(k['notification_id']))
    monkeypatch.setattr(pn,'async_dismiss',lambda *a,**k:None)
    manager=issues.Issues(hass);key='QLD:credential_review_required'
    await manager.update('QLD',{'fetch_status':'invalid_auth'})
    await manager.action({'id':key,'action':'remind'});old=callbacks[-1]
    await manager.action({'id':key,'action':'dismiss'})
    Clock.current+=timedelta(hours=1);await old(Clock.current)
    assert len(created)==1 and manager.public()['issues'][0]['dismissed']
    assert 'could not be cancelled' in caplog.text

async def test_home_assistant_timer_delivers_explicit_reminder(instance,monkeypatch):
    import asyncio
    from datetime import UTC,datetime,timedelta
    from homeassistant.helpers import event
    class Clock(datetime):
        current=datetime.now(UTC)
        @classmethod
        def now(cls,tz=None):return cls.current
    monkeypatch.setattr(issues,'datetime',Clock)
    real_track=event.async_track_point_in_utc_time
    def accelerated(hass,callback,deadline):
        assert deadline==Clock.current+timedelta(hours=1)
        return real_track(hass,callback,datetime.now(UTC)+timedelta(milliseconds=50))
    monkeypatch.setattr(event,'async_track_point_in_utc_time',accelerated)
    hass,_=instance;created=[]
    monkeypatch.setattr(pn,'async_create',lambda *a,**k:created.append(k['notification_id']))
    monkeypatch.setattr(pn,'async_dismiss',lambda *a,**k:None)
    manager=issues.Issues(hass);key='QLD:credential_review_required'
    await manager.update('QLD',{'fetch_status':'invalid_auth'})
    await manager.action({'id':key,'action':'remind'})
    Clock.current+=timedelta(hours=1)
    await asyncio.sleep(.15);await hass.async_block_till_done()
    assert len(created)==2 and key in manager.active


async def test_unloaded_status_owner_cannot_publish_late_issue(instance,monkeypatch):
    import asyncio
    hass,_=instance
    created=[]
    monkeypatch.setattr(pn,'async_create',lambda *a,**k:created.append(k))
    manager=issues.Issues(hass)
    entered=asyncio.Event();release=asyncio.Event();active=True
    original=manager.store.async_load
    async def delayed():
        entered.set();await release.wait();return await original()
    monkeypatch.setattr(manager.store,'async_load',delayed)
    task=asyncio.create_task(manager.update('VIC',{'recovery':{'state':'repeated_validation_failure'}},current=lambda:active))
    await entered.wait();active=False;release.set();await task
    assert not created and not manager.active


async def test_issue_and_entity_mapping_http_admin_boundaries(instance):
    import json
    from aiohttp import web
    from tools.fpa_dev63.test_settings_backup import Request
    from custom_components.fuel_prices_atlas.fuelcheck_view import Search
    from custom_components.fuel_prices_atlas.fuelcheck_consumer import DATA
    hass,_=instance;hass.data[DATA]=object()
    class BodyRequest(Request):
        async def text(self):return json.dumps(self.payload)
    for operation,payload in [('issue_action',{'preferences':{'notifications':False,'reminder_minutes':0}}),('entity_mapping',{})]:
        request=BodyRequest(hass,{'operation':operation,'payload':payload},admin=False)
        request.user.id='authored-viewer'
        with pytest.raises(web.HTTPForbidden):await Search().post(request)
    request=BodyRequest(hass,{'operation':'issues','payload':{}},admin=False)
    request.user.id='authored-viewer'
    response=await Search().post(request)
    assert response.status==200 and json.loads(response.text)['issues']==[]


def uncertain(*,active=False):
    return {'automatic_updates_configured':True,'cache_state':'acquired_cache',
            'acquisition_in_progress':active,'refreshing_operation':'prices',
            'recovery':{'state':'uncertain_request','action':'hold'}}


@pytest.mark.parametrize('provider',['NSW','ACT','TAS','QLD','VIC','WA','NT'])
def test_only_verified_active_work_suppresses_uncertainty(provider):
    assert issues.classify(provider,uncertain(active=True)) is None
    # A stopped owner can retain a stale operation label and valid cached prices.
    # Neither makes a genuinely unfinished reservation normal work.
    issue=issues.classify(provider,uncertain(active=False))
    assert issue['id']==issues.connection(provider)+':uncertain_request'
    assert issue['automatic_recovery'] is False
    assert 'still counted' in issue['cause']
    assert 'resum' in issue['remedy']
    fault=uncertain(active=True);fault['credential_status']='invalid_auth'
    assert issues.classify(provider,fault)['id'].endswith(':credential_review_required')


def observe_notifications(hass):
    """Observe real HA create/dismiss operations without replacing either."""
    current={}
    def updated(kind,notifications):
        if kind==pn.UpdateType.REMOVED:
            for key in notifications:current.pop(key,None)
        else:current.update(notifications)
    stop=pn.async_register_callback(hass,updated)
    return current,stop


@pytest.mark.parametrize('provider',['NSW','TAS','NT','QLD','VIC','WA'])
async def test_real_notifications_progress_interruption_completion_and_reload(instance,provider):
    hass,_=instance;current,stop=observe_notifications(hass)
    try:
        manager=issues.Issues(hass)
        await manager.update(provider,uncertain(active=True))
        await hass.async_block_till_done()
        assert not manager.active and not current
        await manager.update(provider,uncertain(active=False))
        await hass.async_block_till_done()
        key=issues.connection(provider)+':uncertain_request'
        assert list(manager.active)==[key] and list(current)==['fpa_issue_'+key]
        # Loading the manager anew reconstructs an unresolved issue, without a
        # second regional notification or an assumed successful recovery.
        manager=issues.Issues(hass)
        await manager.update(provider,uncertain(active=False))
        await hass.async_block_till_done()
        assert list(manager.active)==[key] and list(current)==['fpa_issue_'+key]
        # Completion clears the native notification even when this manager has
        # no in-memory issue history, as after reload/restart.
        manager=issues.Issues(hass)
        await manager.update(provider,{'cache_state':'acquired_cache',
            'recovery':{'state':'scheduled','action':'wait'}})
        await hass.async_block_till_done()
        assert not manager.active and not current
        await manager.update(provider,uncertain(active=False))
        await hass.async_block_till_done()
        assert list(current)==['fpa_issue_'+key]  # A later interruption is new.
    finally:stop()


async def test_shared_connection_identity_and_regional_legacy_clearance(instance):
    from custom_components.fuel_prices_atlas.data import runtime
    from custom_components.fuel_prices_atlas.fuelcheck_connection import DEFINITION
    hass,_=instance;runtime(hass).definitions=(DEFINITION,)
    current,stop=observe_notifications(hass)
    try:
        pn.async_create(hass,'Unrelated notification',notification_id='unrelated')
        for p in ('ACT','TAS'):
            pn.async_create(hass,'Old regional notification',notification_id='fpa_issue_'+p+':uncertain_request')
        # HA dispatches observer callbacks asynchronously. Establish the
        # starting notification state before testing its removal.
        await hass.async_block_till_done()
        assert set(current)=={'unrelated','fpa_issue_ACT:uncertain_request','fpa_issue_TAS:uncertain_request'}
        manager=issues.Issues(hass)
        for provider in ('TAS','NSW','ACT'):
            await manager.update(provider,uncertain(active=False))
        await hass.async_block_till_done()
        assert list(manager.active)==['NSW:uncertain_request']
        assert set(current)=={'unrelated','fpa_issue_NSW:uncertain_request'}
        title=current['fpa_issue_NSW:uncertain_request']['title']
        assert 'FuelCheck' in title and all(p in title for p in ('NSW','ACT','TAS'))
        assert 'uncertain_request' not in title
        await manager.update('NSW',{'recovery':{'state':'valid_current','action':'wait'}})
        await hass.async_block_till_done()
        assert not manager.active and set(current)=={'unrelated'}
    finally:stop()


async def test_matching_regional_acknowledgment_survives_canonical_reload(instance):
    hass,_=instance;current,stop=observe_notifications(hass)
    try:
        manager=issues.Issues(hass)
        await manager.store.async_save({'preferences':manager.preferences,
            'decisions':{'TAS:uncertain_request':{'action':'dismiss','until':None}}})
        pn.async_create(hass,'Legacy',notification_id='fpa_issue_TAS:uncertain_request')
        await hass.async_block_till_done()
        assert set(current)=={'fpa_issue_TAS:uncertain_request'}
        await manager.update('NSW',uncertain(active=False))
        await hass.async_block_till_done()
        assert manager.decisions=={'NSW:uncertain_request':{'action':'dismiss','until':None}}
        assert manager.public()['issues'][0]['dismissed'] and not current
        restored=issues.Issues(hass);await restored.load()
        assert restored.decisions==manager.decisions
        await restored.update('NSW',{'recovery':{'state':'valid_current','action':'wait'}})
        assert not restored.decisions
    finally:stop()


async def test_changed_source_during_resolution_cannot_clear_native_notification(instance,monkeypatch):
    import asyncio
    hass,_=instance;current,stop=observe_notifications(hass)
    try:
        manager=issues.Issues(hass)
        await manager.update('NT',uncertain(active=False))
        await hass.async_block_till_done()
        await manager.action({'id':'NT:uncertain_request','action':'acknowledge'})
        await hass.async_block_till_done()
        pn.async_create(hass,'Existing unresolved request',notification_id='fpa_issue_NT:uncertain_request')
        await hass.async_block_till_done()
        assert 'fpa_issue_NT:uncertain_request' in current
        entered=asyncio.Event();release=asyncio.Event();active=True
        save=manager.store.async_save
        async def delayed(packet):
            entered.set();await release.wait();await save(packet)
        monkeypatch.setattr(manager.store,'async_save',delayed)
        task=asyncio.create_task(manager.update('NT',{'recovery':{'state':'scheduled','action':'wait'}},current=lambda:active))
        await entered.wait();active=False;release.set();await task
        await hass.async_block_till_done()
        assert 'fpa_issue_NT:uncertain_request' in current
        assert 'NT:uncertain_request' in manager.active
        # A current refresh completes cleanup after the interrupted publication.
        await manager.update('NT',{'recovery':{'state':'scheduled','action':'wait'}})
        await hass.async_block_till_done()
        assert not manager.active and not current
    finally:stop()


@pytest.mark.parametrize('provider,expected',[('NSW',1),('ACT',1),('TAS',1),('NT',0)])
def test_shared_issue_count_reflects_connection_in_each_regional_status(provider,expected):
    from types import SimpleNamespace
    from custom_components.fuel_prices_atlas.sensor import FuelCheckDomainStatus
    hass=SimpleNamespace(data={issues.KEY:SimpleNamespace(active={
        'NSW:uncertain_request':{'provider':'NSW'}})})
    entity=FuelCheckDomainStatus(hass,provider)
    assert entity.extra_state_attributes['operational_issue_count']==expected


@pytest.mark.parametrize('change',['none','revision','cache','removed'])
async def test_status_sensor_rechecks_source_after_notification_await(monkeypatch,change):
    from types import SimpleNamespace
    from custom_components.fuel_prices_atlas import sensor
    from custom_components.fuel_prices_atlas.fuelcheck_consumer import DATA
    cache=SimpleNamespace(enabled=True)
    hass=SimpleNamespace(data={DATA:cache})
    entity=sensor.FuelCheckDomainStatus(hass,'TAS')
    entity._details={'original':'kept'}
    writes=[];calls=[]
    monkeypatch.setattr(entity,'async_write_ha_state',lambda:writes.append(True))
    shared={'cache_state':'acquired_cache','recovery':{'state':'scheduled','action':'wait'}}
    region={'cache_state':'eligible_by_review_policy'}
    async def status(*args,**kwargs):return {'NSW':shared,'TAS':region}
    monkeypatch.setattr(sensor,'async_status',status)
    async def update(provider,details,enabled,current):
        calls.append((provider,details,enabled));assert current()
        if change=='revision':cache.enabled=False
        elif change=='cache':hass.data[DATA]=SimpleNamespace(enabled=True)
        elif change=='removed':entity._removed=True
        assert current() is (change=='none')
    monkeypatch.setattr(issues,'manager',lambda _:SimpleNamespace(update=update))
    await entity._async_refresh()
    assert calls==[('NSW',shared,True)]
    if change=='none':
        assert writes==[True] and entity._details is region
    else:
        assert not writes and entity._details=={'original':'kept'}


async def test_second_shared_service_uses_connector_regions_and_account_owner(instance,monkeypatch):
    from custom_components.fuel_prices_atlas import managed_profiles
    from custom_components.fuel_prices_atlas.data import ProviderDefinition,ProviderPresentation,runtime
    hass,_=instance
    definition=ProviderDefinition('authored_shared','Authored shared source',
        ('AuthoredEast','AuthoredWest'),(),ProviderPresentation(
            'Authored shared source','Authored shared source',options_title='Authored shared service'))
    monkeypatch.setattr(managed_profiles,'DEFINITIONS',(*managed_profiles.DEFINITIONS,definition))
    monkeypatch.setitem(managed_profiles.ACCOUNT_FOR_SERVICE,definition.service,'AuthoredAccount')
    runtime(hass).definitions=(*runtime(hass).definitions,definition)
    assert issues.connection('TAS')=='NSW'  # Existing shared service is unchanged.
    assert issues.connection('AuthoredEast')==issues.connection('AuthoredWest')=='AuthoredAccount'
    assert issues.connection('Unregistered')=='Unregistered'
    current,stop=observe_notifications(hass)
    try:
        for region in definition.regions:
            pn.async_create(hass,'Legacy regional notice',notification_id='fpa_issue_'+region+':uncertain_request')
        manager=issues.Issues(hass)
        for region in definition.regions:
            await manager.update(region,uncertain(active=False))
        await hass.async_block_till_done()
        assert list(manager.active)==['AuthoredAccount:uncertain_request']
        assert set(current)=={'fpa_issue_AuthoredAccount:uncertain_request'}
        assert 'Authored shared service' in current['fpa_issue_AuthoredAccount:uncertain_request']['title']
        await manager.update('AuthoredWest',{'recovery':{'state':'scheduled','action':'wait'}})
        await hass.async_block_till_done()
        assert not manager.active and not current
    finally:stop()

async def test_manual_recovery_outcome_notified_once_across_restart(instance,monkeypatch):
    hass,_=instance
    created=[]
    monkeypatch.setattr(pn,'async_create',lambda _h,message,**kw:created.append((message,kw['notification_id'])))
    monkeypatch.setattr(pn,'async_dismiss',lambda *a,**k:None)
    manager=issues.Issues(hass)
    recovery={'state':'retry_limit_reached','action':'hold','price_state':'missing',
              'manual_recovery':{'authorisation_id':7,'state':'authorised','scheduler_action':'wait'}}
    await manager.update('QLD',{'automatic_updates_configured':True,'cache_state':'expired','recovery':recovery})
    restarted=issues.Issues(hass)
    recovery={'state':'scheduled','action':'wait','price_state':'valid_current',
              'manual_recovery':{'authorisation_id':7,'state':'completed','outcome':'published'}}
    await restarted.update('QLD',{'automatic_updates_configured':True,'cache_state':'acquired_cache','recovery':recovery})
    outcomes=[message for message,key in created if key=='fpa_recovery_outcome_QLD']
    assert outcomes==['The last authorised recovery published eligible prices. Review FPA issues for details.']
    again=issues.Issues(hass)
    await again.update('QLD',{'automatic_updates_configured':True,'cache_state':'acquired_cache','recovery':recovery})
    assert len([key for _,key in created if key=='fpa_recovery_outcome_QLD'])==1


async def test_manual_recovery_unknown_outcome_never_claims_prices(instance,monkeypatch):
    hass,_=instance
    created=[]
    monkeypatch.setattr(pn,'async_create',lambda _h,message,**kw:created.append((message,kw['notification_id'])))
    monkeypatch.setattr(pn,'async_dismiss',lambda *a,**k:None)
    manager=issues.Issues(hass)
    details={'automatic_updates_configured':True,'cache_state':'expired','recovery':{
        'state':'retry_limit_reached','action':'hold','price_state':'missing',
        'manual_recovery':{'authorisation_id':8,'state':'authorised','scheduler_action':'wait'}}}
    await manager.update('QLD',details)
    details['recovery']['manual_recovery']={'authorisation_id':8,'state':'completed','outcome':'unknown_outcome'}
    await manager.update('QLD',details)
    outcome=next(message for message,key in created if key=='fpa_recovery_outcome_QLD')
    assert 'outcome is not established' in outcome and 'published eligible prices' not in outcome

async def test_recovery_outcome_failure_does_not_interrupt_issue_updates(instance,monkeypatch):
    hass,_=instance
    monkeypatch.setattr(pn,'async_create',lambda *a,**k:None)
    monkeypatch.setattr(pn,'async_dismiss',lambda *a,**k:None)
    manager=issues.Issues(hass)
    await manager.load()
    async def fail(_packet):raise OSError('synthetic storage failure')
    monkeypatch.setattr(manager.outcome_store,'async_save',fail)
    details={'automatic_updates_configured':True,'cache_state':'expired','recovery':{
        'state':'retry_limit_reached','action':'hold','manual_recovery':{
            'authorisation_id':9,'state':'authorised','scheduler_action':'wait'}}}
    await manager.update('QLD',details)
    assert manager.public()['issues'][0]['manual_recovery_pending'] is True

async def test_completed_recovery_can_notify_without_observed_pending_state(instance,monkeypatch):
    hass,_=instance
    created=[]
    monkeypatch.setattr(pn,'async_create',lambda _h,message,**kw:created.append((message,kw['notification_id'])))
    monkeypatch.setattr(pn,'async_dismiss',lambda *a,**k:None)
    manager=issues.Issues(hass)
    details={'automatic_updates_configured':True,'cache_state':'acquired_cache','recovery':{
        'state':'scheduled','action':'wait','price_state':'valid_current','manual_recovery':{
            'authorisation_id':10,'state':'completed','outcome':'published'}}}
    await manager.update('QLD',details)
    assert any(key=='fpa_recovery_outcome_QLD' for _,key in created)


async def test_disabled_notifications_suppress_recovery_outcome(instance,monkeypatch):
    hass,_=instance
    created=[]
    monkeypatch.setattr(pn,'async_create',lambda *a,**k:created.append(k['notification_id']))
    monkeypatch.setattr(pn,'async_dismiss',lambda *a,**k:None)
    manager=issues.Issues(hass)
    await manager.load()
    await manager.action({'preferences':{'notifications':False,'reminder_minutes':0}})
    details={'automatic_updates_configured':True,'cache_state':'acquired_cache','recovery':{
        'state':'scheduled','action':'wait','price_state':'valid_current','manual_recovery':{
            'authorisation_id':11,'state':'completed','outcome':'published'}}}
    await manager.update('QLD',details)
    assert 'fpa_recovery_outcome_QLD' not in created

async def test_corrupt_recovery_outcome_store_is_not_overwritten(instance,monkeypatch):
    hass,_=instance
    monkeypatch.setattr(pn,'async_create',lambda *a,**k:None)
    monkeypatch.setattr(pn,'async_dismiss',lambda *a,**k:None)
    manager=issues.Issues(hass)
    async def broken():return {'QLD':{'unexpected':'content'}}
    writes=[]
    async def save(value):writes.append(value)
    monkeypatch.setattr(manager.outcome_store,'async_load',broken)
    monkeypatch.setattr(manager.outcome_store,'async_save',save)
    await manager.update('QLD',{'automatic_updates_configured':True,'cache_state':'expired','recovery':{
        'state':'retry_limit_reached','action':'hold','manual_recovery':{
            'authorisation_id':12,'state':'authorised','scheduler_action':'wait'}}})
    assert manager.public()['issues'][0]['manual_recovery_pending'] is True
    assert not writes and manager.outcome_available is False

async def test_notification_updates_when_same_issue_changes_to_pending_recovery(instance,monkeypatch):
    hass,_=instance
    created=[]
    monkeypatch.setattr(pn,'async_create',lambda _h,message,**kw:created.append((message,kw['notification_id'])))
    monkeypatch.setattr(pn,'async_dismiss',lambda *a,**k:None)
    manager=issues.Issues(hass)
    recovery={'state':'retry_limit_reached','action':'hold'}
    details={'automatic_updates_configured':True,'cache_state':'expired','recovery':recovery}
    await manager.update('QLD',details)
    recovery['manual_recovery']={'authorisation_id':13,'episode':'2026-12-17T00:00:00Z',
                                 'state':'authorised','scheduler_action':'wait'}
    await manager.update('QLD',details)
    await manager.update('QLD',details)
    messages=[message for message,key in created if key=='fpa_issue_QLD:retry_limit_reached']
    assert len(messages)==2 and 'waiting for its permitted time' in messages[-1]

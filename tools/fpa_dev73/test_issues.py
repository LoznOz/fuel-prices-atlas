import pytest
from homeassistant.components import persistent_notification as pn
from custom_components.fuel_prices_atlas import operational_issues as issues
from tools.provider_validation.test_identity_registry_runtime import instance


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

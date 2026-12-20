from copy import deepcopy
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace as NS
import pytest
from custom_components.fuel_prices_atlas import monitor_model as model, request_safety as safety, price_quality, settings_backup
from custom_components.fuel_prices_atlas.multi_consumer import Cache
from custom_components.fuel_prices_atlas.routine_runtime import Host
from custom_components.fuel_prices_atlas.routine_storage import BudgetHold
from test_settings_backup import document

NOW=datetime(2026,11,19,3,tzinfo=UTC)

def setting(limit=20):return {'version':1,'limit':limit,'warning_percent':80,'critical_percent':95}
def row(price='2.00',code='one',fuel='premium_diesel',kind='delayed',lat=-38.4,lon=145.9):
    return NS(provider='VIC',source_domain='VIC',canonical=fuel,kind=kind,station_code=code,
              station_name=code,price=Decimal(price),location=NS(latitude=lat,longitude=lon),
              envelope=NS(finished=NOW),original=object(),station_fingerprint='a'*64)

def test_personal_limit_bounds_and_types():
    for provider,maximum in [('NSW',2000),('QLD',4000),('VIC',64)]:
        assert safety.parse(provider)['limit']==maximum
        for bad in (0,-1,True,1.5,maximum+1):
            with pytest.raises(ValueError):safety.parse(provider,setting(bad))
    for a,b in [(95,80),(95,95),(0,95),(80,100)]:
        with pytest.raises(ValueError):safety.parse('VIC',{**setting(),'warning_percent':a,'critical_percent':b})

def test_personal_limit_never_expands_original():
    assert safety.effective('VIC',10,setting(20))==10
    assert safety.effective('VIC',100000)==64
    assert safety.effective('NSW',2000,setting(12))==12

def test_warning_thresholds_and_rolling_expiry():
    for used,level in [(15,'normal'),(16,'warning'),(18,'warning'),(19,'critical'),(20,'blocked')]:
        report=safety.projection('VIC',64,[('prices',NOW)]*used,NOW,setting())
        assert report['level']==level and report['remaining']==20-used
        assert report['provider_quota'] is None
    assert safety.projection('VIC',64,[('prices',NOW-timedelta(days=31))]*20,NOW,setting())['used']==0

def test_oversubscribed_limit_waits_for_enough_expirations():
    charges=[('prices',NOW-timedelta(days=30)+timedelta(minutes=i)) for i in range(22)]
    r=safety.projection('VIC',64,charges,NOW,setting())
    assert r['remaining']==0 and r['next_local_slot']==(charges[2][1]+timedelta(days=31)).isoformat()
    with pytest.raises(ValueError):safety.projection('VIC',64,[('prices',NOW+timedelta(seconds=1))],NOW)

def test_history_refresh_does_not_create_gap():
    f={'id':'a','retention_days':90};value={'history':{}}
    observed={'acquired_utc':NOW.isoformat(),'price_basis':'AUD/L','price_exact':'2.000'}
    assert model.observe(value,f,observed,NOW)
    original=deepcopy(value)
    assert not model.observe(value,f,None,NOW+timedelta(hours=1))
    assert value==original
    assert model.observe(value,f,None,NOW+timedelta(hours=2),unavailable=True)
    assert value['history']['a'][-1]['kind']=='gap'
    assert not model.observe(value,f,None,NOW+timedelta(hours=3),unavailable=True)

def test_legacy_gap_and_original_prices_preserved():
    f={'id':'a','retention_days':90};value={'history':{}}
    model.observe(value,f,{'acquired_utc':NOW.isoformat(),'price_basis':'AUD/L','price_exact':'0.265'},NOW)
    model.observe(value,f,None,NOW+timedelta(seconds=1),unavailable=True)
    old=deepcopy(value['history']['a'])
    model.observe(value,f,{'acquired_utc':(NOW+timedelta(hours=1)).isoformat(),'price_basis':'AUD/L','price_exact':'2.1'},NOW+timedelta(hours=1))
    assert value['history']['a'][:2]==old

def test_quality_low_high_and_legitimate_range():
    rows=[row(str(v),str(i)) for i,v in enumerate(['2','2.01','1.99','2.1','2.05','0.265','5.0'])]
    flags=price_quality.flags(rows)
    assert set(flags)=={id(rows[-2]),id(rows[-1])}
    assert flags[id(rows[-2])]['direction']=='low' and rows[-2].price==Decimal('.265')
    assert not price_quality.flags([row(str(v),str(i)) for i,v in enumerate(['1.5','1.6','1.8','2','2.3'])])

def test_quality_comparators_are_fuel_period_and_location_specific():
    unusual=row('.265');peers=[row('2',str(i)) for i in range(5)]
    assert id(unusual) in price_quality.flags([unusual,*peers])
    for field,value in [('canonical','u91'),('kind','provisional'),('provider','NSW'),('location',NS(latitude=-31,longitude=151)),('envelope',NS(finished=NOW-timedelta(days=1)))]:
        altered=deepcopy(peers)
        for peer in altered:setattr(peer,field,value)
        assert not price_quality.flags([unusual,*altered])

def test_quality_no_comparators_or_duplicates_is_unassessed():
    assert not price_quality.flags([row('.265')])
    assert not price_quality.flags([row('.265'),*[row('2','same-station') for _ in range(6)]])
    # A state border is not a price-comparison boundary; coordinates govern it.
    rows=[row('.265'),*[row('2',str(i),lat=-38.3,lon=145.8) for i in range(5)]]
    assert id(rows[0]) in price_quality.flags(rows)

def test_location_survives_missing_fuel_without_queries():
    r=row(code='station')
    cache=NS(_rows=lambda:[r],compliance_reason=lambda *a,**kw:None)
    result=Cache.favourite_locations(cache,[['VIC','VIC','station','unavailable-product','u91']],'user')
    assert result[('VIC','VIC','station')]['latitude']==-38.4
    cache.compliance_reason=lambda *a,**kw:'denied'
    assert Cache.favourite_locations(cache,[['VIC','VIC','station','x','u91']],'user')=={}

def test_yaml_safety_round_trip_and_no_legacy_reset():
    old=document();current=deepcopy(old);current['provider_options']['NSW']['request_safety']=setting(10)
    assert settings_backup.loads(settings_backup.dumps(current))==current
    desired,report=settings_backup.plan(current,old)
    assert report['can_apply'] and desired['provider_options']['NSW']['request_safety']==setting(10)

def test_yaml_restore_cannot_increase_safety_limit():
    current=document();current['provider_options']['NSW']['request_safety']=setting(10)
    incoming=deepcopy(current);incoming['provider_options']['NSW']['request_safety']=setting(11)
    before=deepcopy(current);_,report=settings_backup.plan(current,incoming)
    assert not report['can_apply'] and current==before
    incoming['provider_options']['NSW']['request_safety']=setting(9)
    assert settings_backup.plan(current,incoming)[1]['can_apply']

def test_dispatch_guard_blocks_before_reservation():
    store=NS(read_accounting=lambda:({'events':[]},[('prices',NOW)]*10))
    host=NS(verify_seed=lambda p:None,enabled=lambda p:True,stores={'VIC':store},effective_ceiling=lambda p:10)
    with pytest.raises(BudgetHold,match='routine_personal_budget_exhausted'):
        Host.recheck_dispatch(host,'VIC','prices',NOW)

def test_notifications_are_deduplicated_and_resolved(monkeypatch):
    from homeassistant.components import persistent_notification as pn
    created=[];dismissed=[]
    monkeypatch.setattr(pn,'async_create',lambda *a,**kw:created.append(kw))
    monkeypatch.setattr(pn,'async_dismiss',lambda *a:dismissed.append(a))
    previous={};report=safety.projection('VIC',64,[('prices',NOW)]*16,NOW,setting())
    safety.notify(None,[report],previous);safety.notify(None,[report],previous)
    assert len(created)==1 and created[0]['notification_id']=='fuel_prices_atlas_request_limit_vic'
    normal=safety.projection('VIC',64,[],NOW,setting());safety.notify(None,[normal],previous)
    assert len(dismissed)==1


async def test_native_personal_settings_restart_and_offline_yaml(tmp_path):
    import asyncio, json
    from custom_components.fuel_prices_atlas.request_safety_view import RequestSafety
    from custom_components.fuel_prices_atlas import routine_policy, settings_restore
    from test_settings_backup import open_instance, Request, call, BROWSER, SECRET
    from aiohttp import web
    path=tmp_path/'source';hass,monitor=await open_instance(path,seed=True,source=True)
    class LocalHost:
        lock=asyncio.Lock()
        running=True
        owner=object()
        refreshing={}
        stores={'NSW':NS(ceiling=200,checkpoint_activation_preview=lambda:{'provider':'NSW','state':'legacy','pending':0}),
                'WA':NS(ceiling=700)}
        async def drained_io(self,fn):return fn()
        def entry(self,p):return hass.config_entries.async_get_entry('nsw') if p=='NSW' else NS(options={})
        def request_safety_snapshot(self):
            return [safety.projection('NSW',200,[],NOW,self.entry('NSW').options.get(safety.OPTION))]
    host=LocalHost();hass.data[routine_policy.KEY]=host
    body={'operation':'save','provider':'NSW','settings':setting(10)}
    try:
        original=deepcopy(dict(host.entry('NSW').options))
        with pytest.raises(web.HTTPForbidden):await RequestSafety().post(Request(hass,body,admin=False))
        bad=Request(hass,body);bad.headers={'Origin':'http://foreign.invalid'}
        with pytest.raises(web.HTTPForbidden):await RequestSafety().post(bad)
        estimate={'operation':'estimate','provider':'NSW','settings':{'enabled':False,'price_minutes':120,
                  'advanced':{'catalogue_hours':24,'rolling_limit':100,'resume_after_review':False}}}
        with pytest.raises(web.HTTPForbidden):await RequestSafety().post(Request(hass,estimate,admin=False))
        preview={'operation':'storage_preview','provider':'NSW'}
        inventory={'operation':'storage_inventory'}
        with pytest.raises(web.HTTPForbidden):await RequestSafety().post(Request(hass,inventory,admin=False))
        assert json.loads((await RequestSafety().post(Request(hass,inventory))).text)['providers']==[{'provider':'NSW'}]
        with pytest.raises(web.HTTPForbidden):await RequestSafety().post(Request(hass,preview,admin=False))
        result=await RequestSafety().post(Request(hass,preview))
        assert json.loads(result.text)['storage_preview']=={'provider':'NSW','state':'legacy','pending':0}
        assert (await RequestSafety().post(Request(hass,{**preview,'provider':'WA'}))).status==400
        assert dict(host.entry('NSW').options)==original
        token='a'*64
        state={'provider':'NSW','state':'legacy','eligible_to_review':True,'review_token':token,'pending':0}
        calls=[]
        def activate(*,review_token):
            calls.append(review_token)
            state.update(state='active')
        def housekeeping(*,review_token):
            state.update(eligible_to_review=False,routine_housekeeping_authorised=True)
        host.stores['NSW'].checkpoint_activation_preview=lambda:dict(state)
        host.stores['NSW'].activate_checkpoint=activate
        host.stores['NSW'].authorise_body_retirement=housekeeping
        activation={'operation':'storage_activate','provider':'NSW','review_token':token}
        with pytest.raises(web.HTTPForbidden):await RequestSafety().post(Request(hass,activation,admin=False))
        assert (await RequestSafety().post(Request(hass,{**activation,'review_token':'b'*64}))).status==400
        host.refreshing['NSW']=True
        assert (await RequestSafety().post(Request(hass,activation))).status==400
        host.refreshing.clear()
        state['eligible_to_review']=False
        assert (await RequestSafety().post(Request(hass,activation))).status==400
        state['eligible_to_review']=True
        result=await RequestSafety().post(Request(hass,activation))
        assert json.loads(result.text)['storage_preview']['state']=='active' and calls==[token]
        assert (await RequestSafety().post(Request(hass,activation))).status==400
        assert calls==[token] and dict(host.entry('NSW').options)==original
        result=await RequestSafety().post(Request(hass,estimate))
        assert result.status==200 and '806 scheduled requests' in json.loads(result.text)['estimate']
        assert dict(host.entry('NSW').options)==original
        estimate['settings']['advanced']['rolling_limit']=201
        result=await RequestSafety().post(Request(hass,estimate))
        assert result.status==400 and dict(host.entry('NSW').options)==original
        wa={'operation':'estimate','provider':'WA','settings':{'enabled':False,'advanced':{'rolling_limit':700,'resume_after_review':False}}}
        result=await RequestSafety().post(Request(hass,wa))
        assert result.status==200 and 'about 217 requests' in json.loads(result.text)['estimate']
        assert host.entry('WA').options=={}
        del host.stores['WA']
        result=await RequestSafety().post(Request(hass,wa))
        assert result.status==200 and 'about 217 requests' in json.loads(result.text)['estimate']
        assert 'WA' not in host.stores
        for value in [setting(201),{**setting(),'critical_percent':80}]:
            response=await RequestSafety().post(Request(hass,{**body,'settings':value}))
            assert response.status==400 and dict(host.entry('NSW').options)==original
        response=await RequestSafety().post(Request(hass,body))
        assert response.status==200 and json.loads(response.text)['providers'][0]['effective_limit']==10
        assert host.entry('NSW').options[routine_policy.OPTION]==original[routine_policy.OPTION]
        assert host.entry('NSW').data['credentials']['client_secret']==SECRET
        await hass.config_entries._store.async_save(hass.config_entries._data_to_save())
        code,exported=await call(hass,'export',BROWSER)
        assert code==200 and SECRET not in exported['yaml']
        assert settings_backup.loads(exported['yaml'])['provider_options']['NSW']['request_safety']==setting(10)
    finally:await hass.async_stop()
    reopened,_=await open_instance(path)
    try:assert reopened.config_entries.async_get_entry('nsw').options[safety.OPTION]==setting(10)
    finally:await reopened.async_stop()
    target_path=tmp_path/'target';target,monitor=await open_instance(target_path,seed=True)
    try:
        code,preview=await call(target,'preview',yaml=exported['yaml'])
        assert code==200 and preview['can_apply']
        code,_=await call(target,'apply',yaml=exported['yaml'],fingerprint=preview['fingerprint'])
        assert code==200
        assert target.config_entries.async_get_entry('nsw').options[safety.OPTION]==setting(10)
        _,again=await call(target,'preview',BROWSER,yaml=exported['yaml'])
        assert again['can_apply'] and again['changes']==[]
    finally:await target.async_stop()
    restarted,monitor=await open_instance(target_path)
    try:
        snapshot=settings_restore.snapshot(restarted,monitor,BROWSER)
        assert snapshot['provider_options']['NSW']['request_safety']==setting(10)
        assert restarted.config_entries.async_get_entry('nsw').data['credentials']['client_secret']==SECRET
    finally:await restarted.async_stop()


def test_blocked_notification_uses_ha_zone(monkeypatch):
    from homeassistant.components import persistent_notification as pn
    messages=[]
    monkeypatch.setattr(pn,'async_create',lambda h,message,**kw:messages.append(message))
    report=safety.projection('VIC',64,[('prices',NOW)]*20,NOW,setting())
    safety.notify(NS(config=NS(time_zone='Australia/Sydney')),[report],{})
    assert '20 Dec 2026, 2:00:00 PM AEDT' in messages[0]
    assert report['next_local_slot']=='2026-12-20T03:00:00+00:00'


async def test_storage_activation_endpoint_with_disposable_journal(tmp_path):
    import asyncio, json
    from datetime import timedelta
    from custom_components.fuel_prices_atlas.request_safety_view import RequestSafety
    from custom_components.fuel_prices_atlas.routine_policy import KEY
    from test_settings_backup import Request
    from tools.fpa_startup_02.verify_ed32_journal import storage, NOW as recorded
    store=storage.Store(tmp_path/'NSW','NSW','synthetic-account','synthetic-connection',1000,create=True)
    class Host:
        lock=asyncio.Lock()
        running=True
        owner=object()
        refreshing={}
        stores={'NSW':store}
        async def drained_io(self,fn):return fn()
    hass=NS(data={KEY:Host()})
    preview={'operation':'storage_preview','provider':'NSW'}
    try:
        old=json.loads((await RequestSafety().post(Request(hass,preview))).text)['storage_preview']
        request=store.reserve('full',recorded,timedelta(0))
        stale={'operation':'storage_activate','provider':'NSW','review_token':old['review_token']}
        assert (await RequestSafety().post(Request(hass,stale))).status==400
        assert len(store.charges())==1 and not store._has_fence()
        store.handoff(request,recorded);store.response(request,200,recorded)
        store._append('finish',recorded,requests=[request],operation='full',outcome='success',
                      next_due=recorded.isoformat(),hold=None,cache=None)
        current=json.loads((await RequestSafety().post(Request(hass,preview))).text)['storage_preview']
        result=await RequestSafety().post(Request(hass,{**stale,'review_token':current['review_token']}) )
        assert result.status==200 and json.loads(result.text)['storage_preview']['state']=='active'
        assert len(store.charges())==1
        journal=store._open_journal()
        try:assert not journal.retirement_enabled() and journal.body_retirement_enabled()
        finally:journal.close()
        from tools.fpa_startup_02.verify_ed32_journal import journal as journal_module
        (store._journal_path()/journal_module.ACTIVE).unlink()
        resume=json.loads((await RequestSafety().post(Request(hass,preview))).text)['storage_preview']
        assert resume['state']=='activation_incomplete' and resume['eligible_to_review']
        assert (await RequestSafety().post(Request(hass,{**stale,'review_token':current['review_token']}))).status==400
        resumed=await RequestSafety().post(Request(hass,{**stale,'review_token':resume['review_token']}))
        assert json.loads(resumed.text)['storage_preview']['state']=='active' and len(store.charges())==1
        (store._journal_path()/journal_module.BODY_RETIREMENT).unlink()
        repair=json.loads((await RequestSafety().post(Request(hass,preview))).text)['storage_preview']
        assert repair['state']=='active' and repair['eligible_to_review'] and not repair['routine_housekeeping_authorised']
        repaired=await RequestSafety().post(Request(hass,{**stale,'review_token':repair['review_token']}))
        assert json.loads(repaired.text)['storage_preview']['routine_housekeeping_authorised'] and len(store.charges())==1
    finally:store.close()


async def test_cancelled_storage_activation_drains_before_owner_lock_releases():
    import asyncio
    from types import MethodType
    from custom_components.fuel_prices_atlas.request_safety_view import RequestSafety
    from custom_components.fuel_prices_atlas.routine_policy import KEY
    from custom_components.fuel_prices_atlas.routine_runtime import Host
    from test_settings_backup import Request
    entered,release=asyncio.Event(),asyncio.Event()
    token='a'*64
    state={'provider':'NSW','state':'legacy','eligible_to_review':True,'review_token':token}
    store=NS(checkpoint_activation_preview=lambda:dict(state),
             activate_checkpoint=lambda *,review_token:state.update(state='active'),
             authorise_body_retirement=lambda *,review_token:None)
    host=NS(lock=asyncio.Lock(),running=True,owner=object(),refreshing={},stores={'NSW':store})
    async def io(fn,*args):
        if fn.__name__=='<lambda>' and args==():
            entered.set();await release.wait()
        return fn(*args)
    # The preview is a lambda too; distinguish it by identity from activation.
    async def selective_io(fn,*args):
        if fn is store.checkpoint_activation_preview:return fn(*args)
        return await io(fn,*args)
    host.io=selective_io
    host.drained_io=MethodType(Host.drained_io,host)
    request=Request(NS(data={KEY:host}),{'operation':'storage_activate','provider':'NSW','review_token':token})
    task=asyncio.create_task(RequestSafety().post(request))
    await asyncio.wait_for(entered.wait(),2)
    task.cancel();await asyncio.sleep(0)
    assert host.lock.locked() and not task.done()
    release.set()
    with pytest.raises(asyncio.CancelledError):await task
    assert not host.lock.locked() and state['state']=='active'


async def test_storage_activation_stops_follow_on_work_when_owner_unloads():
    import asyncio
    from custom_components.fuel_prices_atlas.request_safety_view import RequestSafety
    from custom_components.fuel_prices_atlas.routine_policy import KEY
    from test_settings_backup import Request
    token='a'*64
    state={'provider':'NSW','state':'legacy','eligible_to_review':True,'review_token':token}
    calls=[]
    def activate(*,review_token):calls.append('activation');state['state']='active'
    def housekeeping(*,review_token):calls.append('housekeeping');state.update(eligible_to_review=False,routine_housekeeping_authorised=True)
    store=NS(checkpoint_activation_preview=lambda:dict(state),activate_checkpoint=activate,authorise_body_retirement=housekeeping)
    host=NS(lock=asyncio.Lock(),running=True,owner=object(),refreshing={},stores={'NSW':store})
    phase={'stop':'preview'}
    async def drain(fn):
        result=fn()
        if phase['stop']=='preview' and fn is store.checkpoint_activation_preview:host.running=False
        if phase['stop']=='activation' and calls==['activation']:host.running=False
        return result
    host.drained_io=drain
    req=Request(NS(data={KEY:host}),{'operation':'storage_activate','provider':'NSW','review_token':token})
    assert (await RequestSafety().post(req)).status==400 and calls==[]
    host.running=True;phase['stop']='activation'
    assert (await RequestSafety().post(req)).status==400 and calls==['activation']
    assert state['state']=='active' and not state.get('routine_housekeeping_authorised',False)
    host.running=True;phase['stop']=None
    assert (await RequestSafety().post(req)).status==200 and calls==['activation','housekeeping']

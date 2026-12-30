"""Actual registry/HA Store and consumer compatibility; authored offline data."""
from copy import deepcopy
from dataclasses import replace
from datetime import timedelta
from types import SimpleNamespace
import asyncio
import json
import pytest
from custom_components.fuel_prices_atlas import station_identity as m, identity_registry as r, monitor_model
from custom_components.fuel_prices_atlas.fuelcheck_consumer import DATA
from tools.provider_validation.test_identity_continuity import rows,projected,NOW
from tools.fpa_dev63.test_settings_backup import open_instance
from tools.housekeeping.synthetic_ha import synthetic_config

@pytest.fixture
async def instance(tmp_path):
    with synthetic_config(tmp_path) as root:
        hass,monitor=await open_instance(root,seed=True)
        try:yield hass,monitor
        finally:await hass.async_stop()


class Cache:
    def __init__(self,registry,provider,source):
        self.registry=registry;self.family=SimpleNamespace(datasets={});self._row_cache={};self.legacy=[]
        self.change(provider,source)
    def change(self,provider,source):
        self.source=list(source);self.host=SimpleNamespace(snapshots={provider:object()})
    def _rows(self):return tuple(self.source)
    def identity_legacy_evidence(self,keys):return self.legacy
    def identity_key(self,i,reference_id=None):return self.registry.key(i,reference_id)
    def identity_info(self,i,reference_id=None):return self.registry.info(i,reference_id)
    def eligible_projected_rows(self,**kw):
        result=[]
        for row in self.source:
            value=projected(row,row.provider,NOW,'1.699')
            info=self.registry.info(monitor_model.identity(value),current_record=True);value.update(info)
            if info['consumer_station_ref']:
                value['consumer_identity']=[row.provider,'fpa.identity.v1',info['consumer_station_ref'],row.native_product,value['canonical_fuel']]
            result.append(value)
        return result


def test_identity_packet_reuses_canonical_payload_and_checks_integrity(monkeypatch):
    state=m.empty();packet=r.envelope('b'*32,state);original=r.encode;encoded=[]
    def observed(value):
        encoded.append(value)
        return original(value)
    monkeypatch.setattr(r,'encode',observed)
    assert r.checked(packet,'b'*32)['current']==state
    assert sum(value is packet['payload'] for value in encoded)==1
    assert all(value is not packet for value in encoded)
    overhead=len(original({'payload':None,'sha256':packet['sha256']}))-len(original(None))
    assert len(original(packet))==len(original(packet['payload']))+overhead
    packet['sha256']='0'*64
    with pytest.raises(ValueError,match='identity_registry_integrity'):r.checked(packet,'b'*32)


async def test_vic_metadata_index_preserves_first_change_and_restart(instance):
    from custom_components.fuel_prices_atlas import routine_policy,vic_beta
    from tools.fpa_vic_01_investigation.test_brand_conflict import documents
    hass,monitor=instance;registry=r.Registry(hass,monitor.entry.data['resource_id']);await registry.load()
    template=vic_beta.admit(documents(1)).rows[0]
    source=[replace(template,station_code=f'SYNTHETIC-{n}',station_name=f'Authored station {n}') for n in range(32)]
    cache=Cache(registry,'VIC',source);cache.hass=hass;cfg=config([source[0]])
    def change(station,name):return dict(awareness=True,station_id=station,previous_name='Prior',current_name=name,
        previous_brand=None,current_brand='Authored',detected_at=NOW.isoformat())
    events=[change('SYNTHETIC-3','First'),change('SYNTHETIC-3','Second'),change('SYNTHETIC-29','Other'),
            change('missing','Ignored'),{'awareness':False}]
    marker=object();previous=hass.data.get(routine_policy.KEY,marker)
    hass.data[routine_policy.KEY]=SimpleNamespace(stores={},cached_states={'VIC':{'cache':{'station_metadata':events}}})
    try:
        await registry.sync(cache,cfg,{})
        for row,expected in [(source[3],'First'),(source[29],'Other')]:
            uid=registry.current[m.alias(r.candidate(row)['key'])]
            assert registry.state['records'][uid]['change']['current_name']==expected
        restored=r.Registry(hass,registry.scope);await restored.load()
        assert restored.state==registry.state and restored.status=='ready'
    finally:
        if previous is marker:hass.data.pop(routine_policy.KEY,None)
        else:hass.data[routine_policy.KEY]=previous


def later(source,minutes=1):
    return [replace(row,identity_metadata={**(row.identity_metadata or {}),'source_at':(NOW+timedelta(minutes=minutes)).isoformat()}) for row in source]


def config(source):
    row,=source;value=monitor_model.empty();value['monitors']=[];value['statistics']=None
    value['favourites']=[dict(id='F',name='Kept name',identity=monitor_model.identity(projected(row,row.provider,NOW,'1.599')),retention_days=28)]
    return value


@pytest.mark.parametrize('provider',['QLD','WA'])
@pytest.mark.parametrize('mutation',['name','brand','coordinate','precision'])
async def test_real_store_restart_and_saved_favourite_continuity(instance,provider,mutation):
    hass,monitor=instance
    try:
        registry=r.Registry(hass,monitor.entry.data['resource_id']);await registry.load()
        before=rows(provider);value=config(before);saved=deepcopy(value['favourites'])
        cache=Cache(registry,provider,before);await registry.sync(cache,value,{})
        old_uid=registry.info(value['favourites'][0]['identity'],'F')['consumer_station_ref']
        monitor.config=value;monitor.identity_registry=registry;hass.data[DATA]=cache;monitor.permitted=lambda p:True
        assert monitor.evaluate(value,NOW)['favourites']['F']['status']=='available'
        cache.change(provider,later(rows(provider,mutation)))
        await registry.sync(cache,value,{})
        observed=monitor.evaluate(value,NOW+timedelta(minutes=1))['favourites']['F']
        if mutation=='coordinate':
            assert observed['current'] is None
            assert observed['association_status']=='needs_review'
        else:
            assert observed['status']=='available'
            assert observed['current']['consumer_station_ref']==old_uid
        assert value['favourites']==saved and value['history']['F']
        restored=r.Registry(hass,monitor.entry.data['resource_id']);await restored.load()
        assert restored.state==registry.state
        assert restored.key(saved[0]['identity'],'F')==registry.key(saved[0]['identity'],'F')
    finally:pass


@pytest.mark.parametrize('provider',['QLD','WA'])
async def test_migration_uses_retained_evidence_and_keeps_history(instance,provider):
    hass,monitor=instance
    try:
        registry=r.Registry(hass,monitor.entry.data['resource_id']);await registry.load()
        old=rows(provider);value=config(old);new=later(rows(provider,'name'))
        cache=Cache(registry,provider,new)
        historical=r.candidate(old[0]);historical['historical']=True;cache.legacy=[historical]
        before=deepcopy(value)
        await registry.sync(cache,value,{})
        assert registry.key(value['favourites'][0]['identity'],'F')==registry.key([new[0].provider,new[0].source_domain,new[0].station_code,new[0].native_product,new[0].canonical])
        record=registry.state['records'][registry.info(value['favourites'][0]['identity'],'F')['consumer_station_ref']]
        assert record['change']['previous_name']=='Authored station'
        assert record['change']['current_name']=='Authored renamed'
        assert value==before # Registry transaction never writes config/history.
        packet=registry.export();r.checked(packet,registry.scope)
        assert len(packet['payload']['current']['records'])==1
    finally:pass


async def test_corruption_unknown_version_scope_and_failed_commit_preserve_data(instance,monkeypatch):
    hass,monitor=instance
    try:
        registry=r.Registry(hass,monitor.entry.data['resource_id']);await registry.load()
        cache=Cache(registry,'QLD',rows('QLD'));value=config(cache.source)
        await registry.sync(cache,value,{})
        committed=deepcopy(registry.state)
        async def fail(_):raise OSError('authored write interruption')
        monkeypatch.setattr(registry.store,'async_save',fail)
        cache.change('QLD',later(rows('QLD','name')))
        await registry.sync(cache,value,{})
        assert registry.status=='identity_registry_commit_requires_review'
        assert registry.state==committed
        original=r.envelope(registry.scope,committed)
        for damage in ('hash','schema','scope'):
            packet=deepcopy(original)
            if damage=='hash':packet['sha256']='0'*64
            else:
                packet['payload'][damage]=2 if damage=='schema' else 'other-scope'
                packet['sha256']=r.sha256(r.encode(packet['payload'])).hexdigest()
            with pytest.raises(ValueError):r.checked(packet,registry.scope)
    finally:pass


async def test_real_episode_split_keeps_old_favourite_from_new_outlet(instance):
    hass,monitor=instance
    try:
        registry=r.Registry(hass,monitor.entry.data['resource_id']);await registry.load()
        old=rows('QLD');value=config(old);cache=Cache(registry,'QLD',old)
        await registry.sync(cache,value,{})
        old_uid=registry.info(value['favourites'][0]['identity'],'F')['consumer_station_ref']
        cache.change('QLD',later(rows('QLD','coordinate')));await registry.sync(cache,value,{})
        row=cache.source[0];key=[row.provider,row.source_domain,row.station_code]
        await registry.review(key,'separate',None,registry.state['revision'])
        assert not registry.state['records'][old_uid]['active']
        assert registry.info(value['favourites'][0]['identity'],'F')['consumer_station_ref']==old_uid
        current=registry.info(key,current_record=True)['consumer_station_ref']
        assert current and current!=old_uid
        await registry.sync(cache,value,{})
        assert registry.info(value['favourites'][0]['identity'],'F')['consumer_station_ref']==old_uid
    finally:pass


def test_wa_co_location_is_ambiguous_and_fuel_range_is_not_an_identity_field():
    a=r.candidate(rows('WA')[0]);b=r.candidate(later(rows('WA','name'))[0])
    state,index=m.reconcile(m.empty(),[a],[],NOW.isoformat())
    changed,current=m.reconcile(state,[b],[],(NOW+timedelta(minutes=1)).isoformat())
    assert next(iter(index.values()))==next(iter(current.values()))
    other=deepcopy(b);other['name']='Distinct outlet';other['key']=[*b['key'][:2],'other-id']
    ambiguous,ind=m.reconcile(state,[b,other],[],NOW.isoformat())
    assert len(ambiguous['issues'])==2 and not ind


async def test_commit_cancellation_is_drained_before_restart_reader(instance,monkeypatch):
    hass,monitor=instance;registry=r.Registry(hass,monitor.entry.data['resource_id']);await registry.load()
    cache=Cache(registry,'QLD',rows('QLD'));value=config(cache.source)
    entered=asyncio.Event();release=asyncio.Event();original=registry.store.async_save
    async def blocked(packet):
        entered.set();await release.wait();await original(packet)
    monkeypatch.setattr(registry.store,'async_save',blocked)
    task=asyncio.create_task(registry.sync(cache,value,{}));await entered.wait();task.cancel()
    reader=r.Registry(hass,registry.scope);reload=asyncio.create_task(reader.load());await asyncio.sleep(0)
    assert not reload.done()
    release.set()
    with pytest.raises(asyncio.CancelledError):await task
    await reload
    assert registry.status=='identity_registry_reload_required' and reader.status=='ready'
    assert len(reader.state['records'])==1
    assert registry.state['records']=={} # Cancelled owner did not publish the in-memory candidate.


@pytest.mark.parametrize('provider',['QLD','WA'])
async def test_no_change_searches_and_price_changes_do_not_write_registry(instance,monkeypatch,provider):
    hass,monitor=instance;registry=r.Registry(hass,monitor.entry.data['resource_id']);await registry.load()
    cache=Cache(registry,provider,rows(provider));value=config(cache.source);await registry.sync(cache,value,{})
    writes=[];original=registry.store.async_save
    async def counted(v):writes.append(v);await original(v)
    monkeypatch.setattr(registry.store,'async_save',counted)
    for _ in range(10):cache.eligible_projected_rows()
    await registry.sync(cache,value,{})
    changed=[replace(row,price=row.price+1) for row in cache.source];cache.change(provider,changed)
    await registry.sync(cache,value,{})
    assert not writes


async def test_retained_reference_binding_and_duplicate_streams_are_not_merged(instance,monkeypatch):
    hass,monitor=instance;registry=r.Registry(hass,monitor.entry.data['resource_id']);await registry.load()
    cache=Cache(registry,'WA',rows('WA'));value=config(cache.source);await registry.sync(cache,value,{})
    old=deepcopy(value['favourites'][0]);monitor.config=value;monitor.identity_registry=registry;monitor.permitted=lambda p:True;hass.data[DATA]=cache
    cache.change('WA',later(rows('WA','name')));await registry.sync(cache,value,{})
    new=cache.eligible_projected_rows()[0]
    from custom_components.fuel_prices_atlas.monitoring import FavouriteSaveRejected
    with pytest.raises(FavouriteSaveRejected,match='favourite_duplicate'):
        await monitor.mutate('favourite_save',dict(revision=value['revision'],value=dict(name='Duplicate',identity=monitor_model.identity(new),retention_days=28)))
    assert value['favourites']==[old]
    # Separate configured IDs preserve separate observed streams even when both resolve.
    value['favourites'].append(dict(old,id='F2'));value['revision']+=1
    await registry.sync(cache,value,{})
    result=monitor.evaluate(value,NOW+timedelta(minutes=1))
    assert result['favourites']['F']['status']==result['favourites']['F2']['status']=='available'
    assert value['history']['F'] is not value['history']['F2']


async def test_portable_capsule_revalidates_local_evidence_and_defers_unknown_claims(instance):
    hass,monitor=instance;source=r.Registry(hass,monitor.entry.data['resource_id']);await source.load()
    cache=Cache(source,'QLD',rows('QLD'));old=config(cache.source);await source.sync(cache,old,{})
    uid=source.info(old['favourites'][0]['identity'],'F')['consumer_station_ref']
    old['favourites'][0]['identity']=['QLD','fpa.identity.v1',uid,'5','p95'];old['revision']+=1
    await source.sync(cache,old,{})
    packet=source.export();r.checked(packet,source.scope)
    target=r.Registry(hass,'e'*32);await target.load();other=Cache(target,'QLD',rows('QLD'))
    empty=monitor_model.empty();empty['favourites']=[];await target.sync(other,empty,{})
    await target.import_capsule(packet,old['favourites'])
    assert target.key(old['favourites'][0]['identity'],'F')==target.key(['QLD',other.source[0].source_domain,'1','5','p95'])
    before=deepcopy(target.state);await target.import_capsule(packet,old['favourites']);assert target.state==before
    unknown=r.Registry(hass,'f'*32);await unknown.load();await unknown.import_capsule(packet,old['favourites'])
    assert unknown.state['pending_import']['F']['claim']['uid']==uid
    assert m.resolve(unknown.state,old['favourites'][0]['identity']) is None


async def test_registry_rollback_preserves_configuration_and_rejects_stranded_new_refs(instance):
    hass,monitor=instance;registry=r.Registry(hass,monitor.entry.data['resource_id']);await registry.load()
    cache=Cache(registry,'QLD',rows('QLD'));value=config(cache.source);await registry.sync(cache,value,{})
    before=deepcopy(registry.state);saved=deepcopy(value)
    cache.change('QLD',later(rows('QLD','name')));await registry.sync(cache,value,{})
    await registry.rollback(registry.state['revision'])
    assert {k:v for k,v in registry.state.items() if k!='revision'}=={k:v for k,v in before.items() if k!='revision'} and value==saved
    assert registry.state['revision']>before['revision']
    # Unknown revision cannot reapply a stale rollback plan.
    with pytest.raises(ValueError):await registry.rollback(123456)


async def test_actionable_notification_once_and_normal_changes_do_not_raise_faults(instance,monkeypatch):
    from homeassistant.components import persistent_notification
    hass,monitor=instance;registry=r.Registry(hass,monitor.entry.data['resource_id']);await registry.load()
    emitted=[];dismissed=[]
    monkeypatch.setattr(persistent_notification,'async_create',lambda *a,**kw:emitted.append(kw))
    monkeypatch.setattr(persistent_notification,'async_dismiss',lambda *a,**kw:dismissed.append(a))
    cache=Cache(registry,'QLD',rows('QLD'));value=config(cache.source);await registry.sync(cache,value,{})
    registry.notify();cache.change('QLD',later(rows('QLD','name')));await registry.sync(cache,value,{});registry.notify()
    assert not emitted and registry.summary()['actionable_issues']==0
    cache.change('QLD',later(rows('QLD','coordinate'),2));await registry.sync(cache,value,{})
    registry.notify();registry.notify();await hass.async_block_till_done()
    assert len(emitted)==1 and registry.summary()['actionable_issues']==1
    assert 'native' not in str(emitted)


def test_future_native_profile_reuses_common_continuity_contract(monkeypatch):
    monkeypatch.setitem(m.PROFILES,'AUTHORED','native')
    c=r.candidate(rows('QLD')[0]);c.update(provider='AUTHORED',key=['AUTHORED','generation-one','1'])
    first,index=m.reconcile(m.empty(),[c],[],NOW.isoformat())
    updated=deepcopy(c);updated['key'][1]='generation-two';updated['name']='Legitimate provider update';updated['source_at']=(NOW+timedelta(minutes=1)).isoformat()
    second,other=m.reconcile(first,[updated],[],NOW.isoformat())
    assert set(index.values())==set(other.values()) and len(second['records'])==1


async def test_closed_episode_reconnect_cannot_mix_old_history(instance):
    hass,monitor=instance;reg=r.Registry(hass,monitor.entry.data['resource_id']);await reg.load()
    cache=Cache(reg,'QLD',rows('QLD'));cfg=config(cache.source);await reg.sync(cache,cfg,{})
    old=reg.key(cfg['favourites'][0]['identity'],'F')
    cache.change('QLD',later(rows('QLD','coordinate')));await reg.sync(cache,cfg,{})
    row=cache.source[0];key=[row.provider,row.source_domain,row.station_code]
    await reg.review(key,'separate',None,reg.state['revision']);await reg.sync(cache,cfg,{})
    assert reg.info(cfg['favourites'][0]['identity'],'F')['association_reason']=='station_episode_ended'
    new=reg.current[m.alias(key)]
    with pytest.raises(ValueError,match='identity_episode_requires_new_favourite'):
        await reg.review(key,'link',new,reg.state['revision'],reference_id='F')
    assert reg.key(cfg['favourites'][0]['identity'],'F')==old
    monitor.config=cfg;monitor.identity_registry=reg;monitor.permitted=lambda p:True;hass.data[DATA]=cache
    assert monitor.evaluate(cfg,NOW)['favourites']['F']['current'] is None


def test_wa_ambiguity_survives_partial_feed_and_stale_metadata_cannot_revert():
    a=r.candidate(rows('WA')[0]);b=deepcopy(a);b['name']='Distinct outlet';b['key']=[*a['key'][:2],'other'];b['fingerprint']='a'*64
    state,index=m.reconcile(m.empty(),[a,b],[],NOW.isoformat());assert not index
    partial,ind=m.reconcile(state,[a],[],NOW.isoformat());assert not ind and partial['issues']
    one,ind=m.reconcile(m.empty(),[a],[],NOW.isoformat());uid=next(iter(ind.values()))
    update=deepcopy(a);update.update(name='New station name',brand='New brand',source_at=(NOW+timedelta(minutes=2)).isoformat())
    two,ind=m.reconcile(one,[update],[],NOW.isoformat());assert ind[m.alias(a['key'])]==uid
    stale=deepcopy(a);stale['source_at']=(NOW+timedelta(minutes=1)).isoformat()
    three,_=m.reconcile(two,[stale],[],NOW.isoformat());assert three['records'][uid]['name']=='New station name'
    assert three['records'][uid]['brand']=='New brand'


async def test_pending_portable_claim_resolves_only_after_local_proof(instance):
    hass,monitor=instance;source=r.Registry(hass,monitor.entry.data['resource_id']);await source.load()
    cache=Cache(source,'QLD',rows('QLD'));cfg=config(cache.source);await source.sync(cache,cfg,{})
    uid=source.key(cfg['favourites'][0]['identity'],'F')[1]
    cfg['favourites'][0]['identity']=['QLD','fpa.identity.v1',uid,'5','p95'];cfg['revision']+=1
    await source.sync(cache,cfg,{});packet=source.export()
    target=r.Registry(hass,'a'*32);await target.load();await target.import_capsule(packet,cfg['favourites'])
    empty_cache=Cache(target,'QLD',[]);await target.sync(empty_cache,cfg,{})
    assert target.state['pending_import'] and target.info(cfg['favourites'][0]['identity'],'F')['association_status']=='needs_review'
    empty_cache.change('QLD',rows('QLD'));await target.sync(empty_cache,cfg,{})
    assert not target.state['pending_import'] and target.key(cfg['favourites'][0]['identity'],'F')[1] in target.state['records']


async def test_retirement_is_explicit_digest_bound_and_keeps_referenced_episodes(instance):
    hass,monitor=instance;reg=r.Registry(hass,monitor.entry.data['resource_id']);await reg.load()
    cache=Cache(reg,'QLD',rows('QLD'));cfg=config(cache.source);await reg.sync(cache,cfg,{})
    old=reg.key(cfg['favourites'][0]['identity'],'F')[1]
    cache.change('QLD',later(rows('QLD','coordinate')));await reg.sync(cache,cfg,{})
    key=r.candidate(cache.source[0])['key'];await reg.review(key,'separate',None,reg.state['revision'])
    assert old not in reg.retirement_plan()['records']
    cfg['favourites']=[];cfg['revision']+=1;await reg.sync(cache,cfg,{})
    plan=reg.retirement_plan();assert plan['records']==[old]
    with pytest.raises(ValueError,match='identity_retirement_plan_changed'):await reg.retire('stale')
    await reg.retire(plan['digest']);assert old not in reg.state['records'] and old in reg.previous['records']
    await reg.rollback(reg.state['revision']);assert old in reg.state['records']


async def test_unload_during_save_never_publishes_and_reader_recovers(instance,monkeypatch):
    hass,monitor=instance;reg=r.Registry(hass,monitor.entry.data['resource_id']);await reg.load()
    cache=Cache(reg,'QLD',rows('QLD'));cfg=config(cache.source)
    entered=asyncio.Event();release=asyncio.Event();save=reg.store.async_save
    async def wait(packet):entered.set();await release.wait();await save(packet)
    monkeypatch.setattr(reg.store,'async_save',wait)
    task=asyncio.create_task(reg.sync(cache,cfg,{}));await entered.wait();reg.closed=True;release.set();await task
    assert not reg.state['records']
    reader=r.Registry(hass,reg.scope);await reader.load();assert len(reader.state['records'])==1


@pytest.mark.parametrize('provider',['NSW','TAS','VIC','NT'])
def test_existing_profiles_track_metadata_without_rekeying_native_consumers(provider):
    a=r.candidate(rows('QLD')[0]);a.update(provider=provider,key=[provider,'fixed-domain','1'])
    one,ind=m.reconcile(m.empty(),[a],[],NOW.isoformat());uid=next(iter(ind.values()))
    b=deepcopy(a);b.update(name='Updated metadata',fingerprint='e'*64,source_at=(NOW+timedelta(minutes=1)).isoformat())
    two,new=m.reconcile(one,[b],[],NOW.isoformat())
    assert set(new.values())=={uid} and two['records'][uid]['change']['current_name']=='Updated metadata'


@pytest.mark.parametrize('provider',['QLD','WA'])
def test_retained_backfill_parses_bound_source_bodies_and_detects_tampering(provider):
    from custom_components.fuel_prices_atlas import identity_evidence as evidence, routine_policy, provider_snapshots as sources
    from tools.provider_validation.test_identity_continuity import doc
    if provider=='QLD':
        document=doc('QLD','stations',{'S':[dict(S=1,A='Authored address',N='Authored station',B=1,P='4000',G1=1,G2=1,G3=1,G4=1,G5=1,Lat=-37.1,Lng=144.1)]})
    else:
        # Reconstruct the authored RSS document retained by the real snapshot builder.
        from tools.provider_validation.test_identity_continuity import rows as make_rows
        raw=(b'<rss><channel><title>FuelWatch Prices</title><item><date>2026-11-26</date><price>159.9</price><trading-name>Authored station</trading-name><address>Authored address</address><location>Perth</location><brand>Authored brand</brand><latitude>-37.1</latitude><longitude>144.1</longitude></item></channel></rss>')
        document=sources.Document(raw,sources.Envelope('WA','11-today',sources.sha(raw),NOW,NOW,'trusted_transport'))
    old=rows(provider)[0];identity=[provider,old.source_domain,old.station_code,'5','p95']
    body=[document.body]
    store=SimpleNamespace(io=SimpleNamespace(read=lambda name:body[0]))
    routine=SimpleNamespace(stores={provider:store},cached_states={provider:{'events':[{'cache':{'documents':[document.envelope.public()]}}]}})
    cache=SimpleNamespace(hass=SimpleNamespace(data={routine_policy.KEY:routine}),host=SimpleNamespace(stores={}),compliance_reason=lambda *a,**kw:None)
    found=evidence.retained(cache,[identity]);assert len(found)==1 and found[0]['historical']
    body[0]=b'corrupt';assert evidence.retained(cache,[identity])==[]


async def test_v2_settings_restore_recovers_and_repeat_is_noop(instance,monkeypatch):
    from custom_components.fuel_prices_atlas import settings_restore,settings_backup
    from tools.fpa_dev63.test_settings_backup import DEFAULT_BROWSER
    hass,monitor=instance;reg=r.Registry(hass,monitor.entry.data['resource_id']);await reg.load()
    cache=Cache(reg,'QLD',rows('QLD'));cfg=config(cache.source);await reg.sync(cache,cfg,{})
    monitor.identity_registry=reg;monitor.config=cfg;await monitor.persist(cfg)
    # Existing user data remains local; the portable capsule excludes history.
    before=settings_restore.snapshot(hass,monitor,DEFAULT_BROWSER);assert before['version']==2
    text=settings_backup.dumps(before);assert settings_backup.loads(text)==before
    incoming=deepcopy(before);incoming['favourites'][0]['name']='Edited favourite'
    desired,report=settings_restore.preview(hass,before,incoming);assert report['can_apply']
    original=settings_restore._flush_entries
    async def interrupted(*a):raise OSError('authored restore interruption')
    monkeypatch.setattr(settings_restore,'_flush_entries',interrupted)
    with pytest.raises(settings_backup.BackupError,match='restore_pending_recovery'):
        await settings_restore.apply(hass,monitor,before,desired)
    assert await settings_restore._journal(hass).async_load()
    monkeypatch.setattr(settings_restore,'_flush_entries',original)
    await settings_restore.recover(hass)
    monitor.config=await monitor.store().async_load()
    assert monitor.config['favourites'][0]['name']=='Edited favourite'
    assert await settings_restore._journal(hass).async_load() is None
    current=settings_restore.snapshot(hass,monitor,DEFAULT_BROWSER)
    _,report=settings_restore.preview(hass,current,incoming);assert report['changes']==[]


async def test_review_http_boundary_requires_admin_and_uses_safe_errors(instance):
    from tools.fpa_dev63.test_settings_backup import Request
    from custom_components.fuel_prices_atlas.fuelcheck_view import Search
    from custom_components.fuel_prices_atlas.monitoring import KEY
    from aiohttp import web
    hass,monitor=instance;reg=r.Registry(hass,monitor.entry.data['resource_id']);await reg.load()
    cache=Cache(reg,'QLD',rows('QLD'));hass.data[DATA]=cache;monitor.identity_registry=reg;monitor.config=config(cache.source)
    hass.data[KEY]=monitor
    class IdentityRequest(Request):
        async def text(self):return json.dumps(self.payload)
    body={'operation':'identity_options','payload':{}}
    with pytest.raises(web.HTTPForbidden):await Search().post(IdentityRequest(hass,body,admin=False))
    req=IdentityRequest(hass,body);req.user.id='authored-owner'
    response=await Search().post(req);assert response.status==200 and 'revision' in json.loads(response.text)
    request=IdentityRequest(hass,{'operation':'identity_review','payload':{'key':['QLD','client-forged','1'],'action':'link','target':'x','revision':reg.state['revision'],'name':'untrusted client metadata'}})
    request.user.id='authored-owner';response=await Search().post(request)
    assert response.status==400 and 'untrusted' not in response.text


async def test_committed_but_unconfirmed_write_holds_mutations_and_restart_recovers(instance,monkeypatch):
    hass,monitor=instance;reg=r.Registry(hass,monitor.entry.data['resource_id']);await reg.load()
    cache=Cache(reg,'QLD',rows('QLD'));cfg=config(cache.source)
    with monkeypatch.context() as patch:
        async def wrong():return None
        patch.setattr(reg.store,'async_load',wrong)
        await reg.sync(cache,cfg,{})
    assert reg.status=='identity_registry_commit_requires_review' and not reg.state['records']
    reader=r.Registry(hass,reg.scope);await reader.load();assert len(reader.state['records'])==1


async def test_identity_store_preserves_corrupt_and_newer_wrappers(instance):
    from pathlib import Path
    hass,monitor=instance
    scope=monitor.entry.data['resource_id']
    reg=r.Registry(hass,scope)
    await reg.load()
    cache=Cache(reg,'QLD',rows('QLD'))
    await reg.sync(cache,config(cache.source),{})
    path=Path(reg.store.path)
    original=path.read_bytes()
    wrapper=json.loads(original)
    for raw in (b'{partial',json.dumps({**wrapper,'version':2}).encode(),
                json.dumps({**wrapper,'minor_version':2}).encode(),
                json.dumps({**wrapper,'key':'unrelated'}).encode()):
        path.write_bytes(raw)
        reader=r.Registry(hass,scope)
        await reader.load()
        assert reader.status=='identity_registry_requires_review'
        assert path.read_bytes()==raw
        assert not reader.state['records']
    path.write_bytes(original)
    reader=r.Registry(hass,scope)
    await reader.load()
    assert reader.status=='ready' and reader.state==reg.state


def test_registry_validation_rejects_cross_provider_redirects_cycles_and_bad_points():
    c=r.candidate(rows('QLD')[0]);state,ind=m.reconcile(m.empty(),[c],[],NOW.isoformat());uid=next(iter(ind.values()))
    for damage in ('point','cycle','scope','schema'):
        bad=deepcopy(state)
        if damage=='point':bad['records'][uid]['point']=['NaN','144']
        elif damage=='cycle':bad['records'][uid]['redirect_to']=uid
        elif damage=='scope':bad['aliases'][m.alias(['WA','namespace','1'])]=uid
        else:bad['schema']='future-version'
        with pytest.raises(ValueError):m.validate(bad)


@pytest.mark.parametrize('provider',['QLD','WA'])
def test_formatting_brand_discovery_and_changing_products_are_mutable(provider):
    a=r.candidate(rows(provider)[0]);a['brand']=None
    state,ind=m.reconcile(m.empty(),[a],[],NOW.isoformat());uid=next(iter(ind.values()))
    b=deepcopy(a);b.update(name='  '+a['name'].upper()+'  ',brand='Newly supplied brand',source_at=(NOW+timedelta(minutes=1)).isoformat())
    state,ind=m.reconcile(state,[b],[],NOW.isoformat());assert state['records'][uid]['change'] is None
    c=deepcopy(b);c.update(name='New material name',brand=None,source_at=(NOW+timedelta(minutes=2)).isoformat())
    state,ind=m.reconcile(state,[c],[],NOW.isoformat());assert ind[m.alias(c['key'])]==uid
    assert state['records'][uid]['change']['current_brand'] is None
    assert state['records'][uid]['brand']=='Newly supplied brand'
    # No price, stock or fuel range enters the reconciliation candidate contract.
    assert not {'price','availability','products','fuel_set'} & a.keys()


async def test_qld_catalogue_identity_survives_all_prices_unavailable(instance):
    from custom_components.fuel_prices_atlas import provider_snapshots as sources
    from tools.provider_validation.test_identity_continuity import doc
    hass,monitor=instance;reg=r.Registry(hass,monitor.entry.data['resource_id']);await reg.load()
    cache=Cache(reg,'QLD',rows('QLD'));cfg=config(cache.source);await reg.sync(cache,cfg,{})
    uid=reg.key(cfg['favourites'][0]['identity'],'F')[1]
    d=doc('QLD','stations',{'S':[dict(S=1,A='Authored address',N='Authored changed name',B=1,P='4000',G1=1,G2=1,G3=1,G4=1,G5=1,Lat=-37.1,Lng=144.1)]})
    d=sources.Document(d.body,replace(d.envelope,finished=NOW+timedelta(minutes=1)))
    cache.source=[];cache.host.snapshots={'QLD':SimpleNamespace(documents=[d])};cache.compliance_reason=lambda *a,**kw:None
    await reg.sync(cache,cfg,{})
    assert reg.current[m.alias(['QLD','qld_fpps.sites.v1.'+d.envelope.body_sha256,'1'])]==uid
    assert reg.state['records'][uid]['change']['current_name']=='Authored changed name'


async def test_source_replaced_during_prepare_discards_candidate(instance,monkeypatch):
    hass,monitor=instance;reg=r.Registry(hass,monitor.entry.data['resource_id']);await reg.load()
    cache=Cache(reg,'QLD',rows('QLD'));cfg=config(cache.source);original=reg._prepare
    def replace_source(*args):
        candidate=original(*args);cache.change('QLD',later(rows('QLD','name')));return candidate
    with monkeypatch.context() as patch:
        patch.setattr(reg,'_prepare',replace_source);await reg.sync(cache,cfg,{})
    assert not reg.state['records'] and await reg.store.async_load() is None
    await reg.sync(cache,cfg,{});assert reg.state['records']


def test_support_identity_projection_has_only_allowlisted_counts():
    from custom_components.fuel_prices_atlas.support import identity_summary
    safe=identity_summary(dict(status='ready',stations=2,aliases=1,unresolved=0,actionable_issues=0,source_body='DO-NOT-EXPORT',station_name='DO-NOT-EXPORT',point=['1','2']))
    assert safe['status']=='ready' and 'DO-NOT-EXPORT' not in str(safe)


def test_capsule_rejects_injected_private_record_fields():
    c=r.candidate(rows('QLD')[0]);state,ind=m.reconcile(m.empty(),[c],[],NOW.isoformat());uid=next(iter(ind.values()))
    state['records'][uid]['credentials']='AUTHORED-NOT-A-REAL-SECRET'
    with pytest.raises(ValueError,match='identity_registry_record_fields'):m.validate(state)


@pytest.mark.parametrize('provider',['QLD','WA'])
async def test_changed_fuel_range_retains_station_without_inventing_old_product_price(instance,provider):
    hass,monitor=instance;reg=r.Registry(hass,monitor.entry.data['resource_id']);await reg.load()
    cache=Cache(reg,provider,rows(provider));cfg=config(cache.source);await reg.sync(cache,cfg,{})
    uid=reg.key(cfg['favourites'][0]['identity'],'F')[1]
    monitor.config=cfg;monitor.identity_registry=reg;monitor.permitted=lambda p:True;hass.data[DATA]=cache
    assert monitor.evaluate(cfg,NOW)['favourites']['F']['current']
    count=len(cfg['history']['F'])
    replacement=[replace(row,native_product='authored-new-product',canonical='diesel') for row in later(rows(provider,'name'))]
    cache.change(provider,replacement);await reg.sync(cache,cfg,{})
    assert reg.current[m.alias(r.candidate(replacement[0])['key'])]==uid
    result=monitor.evaluate(cfg,NOW+timedelta(minutes=1))
    assert result['favourites']['F']['current'] is None and len(cfg['history']['F'])==count
    assert cache.eligible_projected_rows()[0]['canonical_fuel']=='diesel'


async def test_query_pins_identity_view_and_page_revision_tracks_alias_commits(instance,monkeypatch):
    from collections import Counter
    from custom_components.fuel_prices_atlas.multi_consumer import Cache as RealCache,Coordinates
    hass,monitor=instance;reg=r.Registry(hass,monitor.entry.data['resource_id']);await reg.load()
    source=rows('QLD');fixture=Cache(reg,'QLD',source);cfg=config(source);await reg.sync(fixture,cfg,{})
    uid=reg.key(cfg['favourites'][0]['identity'],'F')[1]
    cache=object.__new__(RealCache);cache.family=SimpleNamespace(enabled=True,datasets={});cache.host=SimpleNamespace(snapshots={});cache.owner=monitor.entry;cache.hass=hass;cache.identity_registry=reg;cache.places={}
    cache._prepared=SimpleNamespace(scope=lambda domains,*a:domains)
    req=SimpleNamespace(origin=Coordinates(-37.1,144.1),radius_km=500,product='p95',mode='unified',enabled=True)
    monkeypatch.setattr(RealCache,'_index',lambda *a,**kw:None)
    monkeypatch.setattr(RealCache,'_parse',lambda *a:req)
    monkeypatch.setattr(RealCache,'compliance_reason',lambda *a,**kw:None)
    monkeypatch.setattr(RealCache,'controls',lambda *a:None)
    monkeypatch.setattr(RealCache,'future_period',lambda *a:(None,{}))
    monkeypatch.setattr(RealCache,'domain_status',lambda *a,**kw:{})
    monkeypatch.setattr(RealCache,'source_licences',lambda *a:[])
    monkeypatch.setattr(RealCache,'display_deadline',lambda *a:NOW.isoformat())
    monkeypatch.setattr(RealCache,'project_row',lambda self,row,*a:self.identity_registry.info([row.provider,row.source_domain,row.station_code],current_record=True))
    change=[False]
    def eligible(self,*a,**kw):
        if change[0]:
            new=deepcopy(reg.state);new['revision']+=1;new['records'][uid]['name']='Authored concurrent metadata'
            reg.state=new;reg.view=(new,reg.current);change[0]=False
        return list(source),Counter()
    monkeypatch.setattr(RealCache,'_eligible_rows',eligible)
    request={'browse':{'ranking':'nearest','offset':0,'limit':6,'compact':True}}
    before=cache.query(request,now=NOW);generation=cache.compact_generation('authored-viewer')
    change[0]=True;during=cache.query(request,now=NOW)
    assert during['results'][0]['resolved_name']=='Authored station'
    assert during['page']['revision']==before['page']['revision']
    assert cache.compact_generation('authored-viewer')!=generation # HTTP serialization gate rejects this raced reply.
    after=cache.query(request,now=NOW)
    assert after['results'][0]['resolved_name']=='Authored concurrent metadata'
    assert after['page']['revision']!=before['page']['revision']

    from tools.fpa_dev63.test_settings_backup import Request
    from custom_components.fuel_prices_atlas.fuelcheck_view import Search
    class QueryRequest(Request):
        async def text(self):return json.dumps(self.payload)
    hass.data[DATA]=cache;change[0]=True
    http=QueryRequest(hass,{'operation':'query','payload':request});http.user.id='authored-viewer'
    response=await Search().post(http)
    assert response.status==409 and json.loads(response.text)=={'error':'search_inputs_changed'}

import asyncio
import json
import stat
from types import SimpleNamespace as NS

import pytest
from aiohttp import web

from custom_components.fuel_prices_atlas import storage_statistics as stats
from custom_components.fuel_prices_atlas.request_safety_view import RequestSafety
from custom_components.fuel_prices_atlas.routine_policy import KEY
from custom_components.fuel_prices_atlas.routine_journal import Directory, HEAD
from custom_components.fuel_prices_atlas import routine_storage
from test_settings_backup import Request


def test_vic_fresh_retirement_tracks_success_and_protects_failed_shared_roots():
    from custom_components.fuel_prices_atlas.routine_retirement import PublicationBatch
    roots=[f'{i:064x}' for i in range(1,5)]
    def cache(*indexes):
        return {'type':'VIC.Coherent.v1','accepted':[{'body_sha256':roots[i]} for i in indexes],
                'pending':[]}
    def accepted(index,current):
        return {'outcome':'success','hold':None,'cache':current,'processing_diagnostic':{
            'original_retained':True,'retention_verification':'persistent_readback_sha256',
            'response_envelope':{'body_sha256':roots[index]}}}
    plan={'scope':'vic_fresh_v1','queue':[],'protected':[],'uncertain':False}
    batch=PublicationBatch('VIC',plan)
    batch.apply(None,accepted(0,cache(0,1)))
    batch.apply(cache(0,1),accepted(2,cache(1,2)))
    assert batch.result()['queue']==[roots[0]]
    batch.apply(cache(1,2),{'outcome':'processing_or_transport_failure','hold':None,'cache':None,
                            'processing_diagnostic':{'response_envelope':{'body_sha256':roots[0]},
                              'source_envelopes':{'stations':{'body_sha256':roots[1]}}}},failure_proven=True)
    result=batch.result()
    assert result['queue']==[] and result['protected']==roots[:2] and result['uncertain'] is False
    batch.apply(cache(1,2),{'outcome':'cancelled','hold':None,'cache':None})
    assert batch.result()['uncertain'] is True


def test_vic_retirement_holds_an_unverified_shared_lifecycle_body(monkeypatch):
    """A replay queue alone cannot prove that another VIC receipt is absent."""
    root='a'*64
    store=object.__new__(routine_storage.Store)
    store.provider='VIC';store._retirement_scan_cursor=0
    removed=[]
    monkeypatch.setattr(store,'_remove_superseded_body',removed.append)
    state={'cache':None,'identity_documents':[],
           'retirement':{'queue':[root],'protected':[]}}
    after,changed=store._retire_bodies(state)
    assert not changed
    assert after==state
    assert removed==[]


def test_vic_retirement_hold_is_bounded_and_survives_store_recreation():
    class Queue:
        def __bool__(self): return True
        def __iter__(self): raise AssertionError('held VIC queue must not be scanned')
        def __len__(self): raise AssertionError('held VIC queue must not be counted')
    queue=Queue()
    state={'retirement':{'queue':queue,'protected':[]}}
    for _ in range(2):
        store=object.__new__(routine_storage.Store)
        store.provider='VIC'
        after,changed=store._retire_bodies(state)
        assert after is state and changed is False
        assert after['retirement']['queue'] is queue


def test_vic_fresh_retirement_rechecks_live_journal_identity_and_uncertainty(tmp_path,monkeypatch):
    root='a'*64;other='b'*64
    store=object.__new__(routine_storage.Store)
    store.provider='VIC';store.path=tmp_path/'VIC';store._retirement_scan_cursor=0
    removed=[];monkeypatch.setattr(store,'_remove_superseded_body',removed.append)
    monkeypatch.setattr(store,'_checkpoint_projection',lambda state:state['projection'])
    plan={'scope':'vic_fresh_v1','queue':[root,other],'protected':[],'uncertain':False}
    state={'cache':None,'retirement':plan,'projection':{'events':[{'body_sha256':root}]}}
    after,changed=store._retire_bodies(state,identity_sources={other})
    assert after is state and not changed and removed==[]
    after,changed=store._retire_bodies(state,identity_sources=set())
    assert changed and removed==[other] and after['retirement']['queue']==[root]
    after,changed=store._retire_bodies(after,identity_sources=set())
    assert not changed and removed==[other]
    uncertain={**state,'retirement':{**plan,'uncertain':True}}
    assert store._retire_bodies(uncertain,identity_sources=set())==(uncertain,False)
    assert store._retire_bodies(state,identity_sources=None)==(state,False)


def test_vic_identity_snapshot_protects_current_previous_and_archived_claims():
    from custom_components.fuel_prices_atlas import identity_registry as registry_module
    registry=object.__new__(registry_module.Registry)
    registry.closed=False;registry.status='ready';registry.generation='synthetic'
    roots=[f'{n:064x}' for n in range(1,5)]
    registry.state={'claim':'servo_saver_vic.stations.v1.'+roots[0]}
    registry.previous={'source':roots[1]};registry.references=[]
    config={'favourites':[{'identity':roots[2]}]}
    archived={'saved':{'identity':roots[3]}}
    assert registry.vic_protected_sources(config,archived)==frozenset(roots)
    assert registry.vic_protected_sources({'ambiguous':'f'*65},archived) is None
    registry.generation=None
    assert registry.vic_protected_sources(config,archived) is None


def test_nt_retirement_preserves_current_pending_and_held_cohorts():
    from custom_components.fuel_prices_atlas.routine_retirement import PublicationBatch,publication,seed_retirement,retirement_preview
    roots=[f'{number:064x}' for number in range(6)]
    def cache(accepted,pending):
        return {'type':'NT.Current.v1','accepted':[{'body_sha256':roots[i]} for i in accepted],
                'pending':[{'body_sha256':roots[i]} for i in pending]}
    previous=cache([0,1],[2]);current=cache([1,2],[3])
    plan=seed_retirement('NT',{'cycles':[]})
    assert plan=={'queue':[],'protected':[],'identity':[]}
    event={'cache':current,'hold':None,'outcome':'success'}
    updated=publication('NT',plan,previous,event)
    assert updated['queue']==[roots[0]]
    assert not set(updated['queue'])&{roots[1],roots[2],roots[3]}
    batch=PublicationBatch('NT',plan);batch.apply(previous,event)
    assert batch.result()==updated
    preview=retirement_preview('NT',{'cache':current,'cycles':[{'cache':previous,'outcome':'success','hold':None}],
                                    'pending':{},'hold':None})
    assert preview=={'current':3,'candidate':1,'held':0}
    held={'cache':cache([3],[4]),'hold':'review','outcome':'validation_failed'}
    held_plan=publication('NT',updated,current,held)
    assert set(held_plan['protected'])=={roots[1],roots[2],roots[3],roots[4]}
    assert not set(held_plan['queue'])&set(held_plan['protected'])
    batch.apply(current,held);assert batch.result()==held_plan
    with pytest.raises(ValueError,match='routine_retirement_reference_invalid'):
        publication('NT',plan,previous,{'cache':{'type':'NT.Current.v1',
            'accepted':[{'body_sha256':'invalid'}],'pending':[]},'hold':None,'outcome':'success'})

@pytest.mark.parametrize('provider',['NSW','QLD'])
def test_legacy_price_classifier_excludes_active_shared_and_held_roles(provider):
    from custom_components.fuel_prices_atlas.routine_retirement import classify_legacy_prices
    old,shared,held,current,unknown=[f'{i:064x}' for i in range(1,6)]
    def cache(root,other=False):
        if provider=='QLD':
            docs=[{'body_sha256':root,'operation':'prices'}]
            if other:docs.append({'body_sha256':root,'operation':'stations'})
            return {'type':'QLD','documents':docs,'compliance':{'documents':[dict(doc) for doc in docs]}}
        return {'type':'OneGovCombined.v1','references':[{'selector':'NSW','body_sha256':root}],
                'evidence':{'full':{'body_sha256':root}} if other else {},'catalogues':{}}
    events=[{'kind':'finish','outcome':'success','hold':None,'cache':cache(old)},
            {'kind':'finish','outcome':'success','hold':None,'cache':cache(shared,True)},
            {'kind':'finish','outcome':'failure','hold':'review','cache':cache(held)},
            {'kind':'finish','outcome':'success','hold':None,'cache':cache(current)}]
    state={'events':events,'cache':cache(current),'pending':{},'hold':None}
    assert classify_legacy_prices(provider,state,sorted((old,shared,held,current,unknown))) is None
    assert classify_legacy_prices(provider,state,sorted((old,shared,held,current,unknown)),protected_sources=set()) is None
    assert classify_legacy_prices(provider,state,sorted((old,shared,held,current,unknown)),expected_tip=4,protected_sources=set())==[old]
    assert classify_legacy_prices(provider,state,sorted((old,shared,held,current,unknown)),expected_tip=4,protected_sources={old})==[]
    assert classify_legacy_prices(provider,{**state,'events':events+[
        {'kind':'finish','outcome':'failure','cache':None,
         'processing_diagnostic':{'response_envelope':{'body_sha256':old}}}]},
        sorted((old,shared,held,current,unknown)),expected_tip=5,protected_sources=set())==[]
    assert classify_legacy_prices(provider,{**state,'events':events+[
        {'kind':'resume','identity_namespace':'qld_fpps.sites.v1.'+old}]},
        sorted((old,shared,held,current,unknown)),expected_tip=5,protected_sources=set())==[]
    assert classify_legacy_prices(provider,{**state,'pending':{1:{}}},[old],expected_tip=4,protected_sources=set()) is None
    assert classify_legacy_prices(provider,{**state,'hold':'review'},[old],expected_tip=4,protected_sources=set()) is None
    assert classify_legacy_prices('VIC',state,[old],expected_tip=4,protected_sources=set()) is None

def test_legacy_price_classifier_refuses_unknown_receipts_and_work_limit(monkeypatch):
    from custom_components.fuel_prices_atlas import routine_retirement
    from custom_components.fuel_prices_atlas.routine_sequence import EventView
    root='a'*64
    cache={'type':'QLD','documents':[{'body_sha256':root,'operation':'prices'}],
           'compliance':{'documents':[{'body_sha256':root,'operation':'stations'}]}}
    state={'events':[{'kind':'finish','outcome':'success','hold':None,'cache':cache}],
           'cache':None,'pending':{},'hold':None}
    assert routine_retirement.classify_legacy_prices('QLD',state,[root],expected_tip=1,protected_sources=set()) is None
    cache['compliance']['documents'][0]['operation']='prices'
    compacted={**state,'events':EventView(2,((2,state['events'][0]),))}
    assert routine_retirement.classify_legacy_prices('QLD',compacted,[root],expected_tip=2,protected_sources=set()) is None
    monkeypatch.setattr(routine_retirement,'LEGACY_CLASSIFICATION_NODE_LIMIT',1)
    assert routine_retirement.classify_legacy_prices('QLD',state,[root],expected_tip=1,protected_sources=set()) is None


def test_legacy_price_classifier_protects_embedded_hashes_and_bounds_text(monkeypatch):
    from custom_components.fuel_prices_atlas import routine_retirement
    root='a'*64
    cache={'type':'QLD','documents':[{'body_sha256':root,'operation':'prices'}]}
    event={'kind':'finish','outcome':'success','hold':None,'cache':cache}
    state={'events':[event,{'kind':'resume','diagnostic':'saved body='+root.upper()+'; inspect'}],
           'cache':None,'pending':{},'hold':None}
    assert routine_retirement.classify_legacy_prices('QLD',state,[root],expected_tip=2,protected_sources=set())==[]
    state['events'][1]['diagnostic']={'reference:'+root:'retained'}
    assert routine_retirement.classify_legacy_prices('QLD',state,[root],expected_tip=2,protected_sources=set())==[]
    state['events'][1]['diagnostic']='ambiguous='+root+'a'
    assert routine_retirement.classify_legacy_prices('QLD',state,[root],expected_tip=2,protected_sources=set()) is None
    state['events'][1]['diagnostic']='short explanatory text'
    monkeypatch.setattr(routine_retirement,'LEGACY_CLASSIFICATION_TEXT_LIMIT',8)
    assert routine_retirement.classify_legacy_prices('QLD',state,[root],expected_tip=2,protected_sources=set()) is None


def test_routine_body_write_checks_only_its_leaf_and_preserves_conflicts(monkeypatch):
    root='a'*64;name='body-'+root+'.bin';files={};checks=[]
    class IO:
        def names(self):raise AssertionError('unexpected directory enumeration')
        def exists(self,value):checks.append(value);return value in files
        def write_once(self,value,body):
            assert value not in files;files[value]=body
        def read(self,value):return files[value]
    store=object.__new__(routine_storage.Store)
    store.provider='QLD';store.compliance_controls={};store.io=IO()
    envelope=NS(body_sha256=root,public=lambda:{'body_sha256':root})
    document=NS(body=b'synthetic',envelope=envelope)
    monkeypatch.setattr(routine_storage.compliance,'receipt',lambda *args:{})
    store._cache([document]);store._cache([document])
    assert checks==[name,name] and files=={name:b'synthetic'}
    files[name]=b'different'
    with pytest.raises(ValueError,match='routine_original_body_conflict'):
        store._cache([document])
    assert files[name]==b'different'


def test_qld_identity_maintenance_bound_holds_catalogues_without_mutating_claims(monkeypatch,caplog):
    from copy import deepcopy
    from custom_components.fuel_prices_atlas import identity_registry as registry_module, station_identity as identity
    from custom_components.fuel_prices_atlas.routine_retirement import release_identity_roots
    registry=object.__new__(registry_module.Registry)
    registry.closed=False;registry.status='ready';registry.generation='synthetic'
    registry.state=identity.empty()
    monkeypatch.setattr(registry_module,'MAINTENANCE_REFERENCE_LIMIT',2)
    source='a'*64
    claim=['QLD','qld_fpps.sites.v1.'+source,'station','U91','u91']
    config={'favourites':[{'id':'favourite','identity':claim}]}
    archive={'one':{'item':{'identity':claim}}}
    assert registry.unresolved_qld_sources(config,archive)==frozenset({source})
    archive['two']={'item':{'identity':claim}}
    before=deepcopy((config,archive,registry.state))
    assert registry.unresolved_qld_sources(config,archive) is None
    assert registry.unresolved_qld_sources(config,archive) is None
    assert (config,archive,registry.state)==before
    assert sum('identity maintenance reference limit reached' in row.message for row in caplog.records)==1
    plan={'queue':[],'protected':[],'identity':[source]}
    assert release_identity_roots(plan,set(),None)==plan
    del archive['two']
    assert registry.unresolved_qld_sources(config,archive)==frozenset({source})
    assert not registry._qld_maintenance_bound_hold


def test_qld_identity_maintenance_bounds_redirects_without_changing_normal_lookup(monkeypatch):
    from custom_components.fuel_prices_atlas import identity_registry as registry_module, station_identity as identity
    registry=object.__new__(registry_module.Registry)
    registry.closed=False;registry.status='ready';registry.generation='synthetic'
    registry.state=identity.empty()
    registry.state['records']={'one':{'provider':'QLD','redirect_to':'two'},
                               'two':{'provider':'QLD','redirect_to':'three'},
                               'three':{'provider':'QLD','redirect_to':'four'},
                               'four':{'provider':'QLD'}}
    value=['QLD','fpa.identity.v1','one','U91','u91']
    config={'favourites':[{'id':'favourite','identity':value}]}
    monkeypatch.setattr(registry_module,'MAINTENANCE_REDIRECT_LIMIT',2)
    assert registry.unresolved_qld_sources(config,{}) is None
    assert identity.resolve(registry.state,value,reference_id='favourite')=='four'
    registry.state['records']['two']['redirect_to']='one'
    with pytest.raises(ValueError,match='identity_alias_cycle'):
        registry.unresolved_qld_sources(config,{})


def test_qld_identity_maintenance_actual_limits_are_inclusive():
    from custom_components.fuel_prices_atlas import identity_registry as registry_module, station_identity as identity
    registry=object.__new__(registry_module.Registry)
    registry.closed=False;registry.status='ready';registry.generation='synthetic';registry.state=identity.empty()
    limit=registry_module.MAINTENANCE_REDIRECT_LIMIT
    registry.state['records']={str(number):{'provider':'QLD','redirect_to':str(number+1)}
                               for number in range(limit)}
    registry.state['records'][str(limit)]={'provider':'QLD'}
    value=['QLD','fpa.identity.v1','0','U91','u91']
    favourites=[{'id':str(number),'identity':value}
                for number in range(registry_module.MAINTENANCE_REFERENCE_LIMIT)]
    assert registry.unresolved_qld_sources({'favourites':favourites},{})==frozenset()
    assert registry.unresolved_qld_sources({'favourites':favourites+[favourites[0]]},{}) is None
    registry.state['records'][str(limit)]['redirect_to']=str(limit+1)
    registry.state['records'][str(limit+1)]={'provider':'QLD'}
    assert registry.unresolved_qld_sources({'favourites':favourites[:1]},{}) is None
    assert identity.resolve(registry.state,value)==str(limit+1)


def test_qld_compaction_bounds_disk_probes_and_preserves_unchecked_documents(monkeypatch,tmp_path):
    from pathlib import Path
    from custom_components.fuel_prices_atlas import routine_compaction as compaction
    store=NS(path=tmp_path)
    documents=[{'operation':'stations','body_sha256':f'{number:064x}'} for number in range(130)]
    retained=documents;allowed={documents[1]['body_sha256']};calls=[]
    def is_file(path):
        root=path.name[5:-4];calls.append(root)
        return int(root,16)%2==0
    monkeypatch.setattr(Path,'is_file',is_file)
    for _ in range(4):
        before=len(calls)
        identity={(item['operation'],item['body_sha256']):item for item in retained}
        previous={item['body_sha256'] for item in retained}
        retained=compaction._retain_qld_identity_documents(store,identity,allowed)
        assert len(calls)-before<=compaction.IDENTITY_STAT_LIMIT
        removed=previous-{item['body_sha256'] for item in retained}
        assert removed<=set(calls[before:])
        assert allowed<={item['body_sha256'] for item in retained}
    assert {item['body_sha256'] for item in retained}=={item['body_sha256'] for item in documents
        if int(item['body_sha256'],16)%2==0 or item['body_sha256'] in allowed}


def test_qld_compaction_probe_failure_does_not_advance_cursor(monkeypatch,tmp_path):
    from pathlib import Path
    from custom_components.fuel_prices_atlas import routine_compaction as compaction
    store=NS(path=tmp_path,_identity_compaction_cursor=1)
    identity={('stations',f'{number:064x}'):{'operation':'stations','body_sha256':f'{number:064x}'}
              for number in range(4)}
    def fail(_path):raise OSError('synthetic filesystem failure')
    monkeypatch.setattr(Path,'is_file',fail)
    with pytest.raises(OSError,match='synthetic filesystem failure'):
        compaction._retain_qld_identity_documents(store,identity,set())
    assert store._identity_compaction_cursor==1 and len(identity)==4


class Entries:
    def __init__(self,items):self.items=items
    def __enter__(self):return iter(self.items)
    def __exit__(self,*args):pass


def test_bounded_measurement_reports_scope_and_partial_without_paths(monkeypatch):
    def entry(name,size,blocks=1,mode=stat.S_IFREG,nlink=1):
        return NS(name=name,stat=lambda **kw:NS(st_mode=mode,st_size=size,st_blocks=blocks,st_nlink=nlink))
    body='body-'+'a'*64+'.bin'
    values=[entry(body,123),entry('unrelated-private-name',900),entry('body-'+'b'*64+'.bin',456)]
    monkeypatch.setattr(stats,'os',NS(name='posix',O_RDONLY=0,O_DIRECTORY=1,O_NOFOLLOW=2,
        open=lambda *a,**kw:9,close=lambda fd:None,scandir=lambda fd:Entries(values)))
    store=NS(io=NS(directory=NS(fd=4)))
    result=stats.measure({'NSW':store},max_entries=2,max_seconds=10)
    row=result['providers'][0]
    assert row=={'provider':'NSW','coverage':'partial','files':1,'logical_bytes':123,'allocated_bytes':512,
                 'other_files':1,'other_logical_bytes':900,'other_allocated_bytes':512}
    assert 'Recorder' in result['excludes'] and 'private-name' not in json.dumps(result)
    assert result['measured_at'].endswith('+00:00')


def test_unavailable_and_unsafe_files_are_not_counted(monkeypatch):
    def denied(fd):raise OSError('private path')
    monkeypatch.setattr(stats,'os',NS(name='posix',O_RDONLY=0,O_DIRECTORY=1,O_NOFOLLOW=2,
        open=lambda *a,**kw:9,close=lambda fd:None,scandir=denied))
    store=NS(io=NS(directory=NS(fd=4)))
    row=stats.measure({'NSW':store})['providers'][0]
    assert row['coverage']=='unavailable' and row['allocated_bytes'] is None
    link=NS(name='body-'+'b'*64+'.bin',stat=lambda **kw:NS(st_mode=stat.S_IFLNK,st_nlink=1))
    monkeypatch.setattr(stats,'os',NS(name='posix',O_RDONLY=0,O_DIRECTORY=1,O_NOFOLLOW=2,
        open=lambda *a,**kw:9,close=lambda fd:None,scandir=lambda fd:Entries([link])))
    row=stats.measure({'NSW':store})['providers'][0]
    assert row['coverage']=='partial' and row['files']==0


def test_journal_fixed_leaf_checks_do_not_enumerate_directory(tmp_path):
    directory=object.__new__(Directory)
    directory.directory=NS(path=tmp_path,check=lambda:None)
    assert directory.has_record(HEAD) is False
    (tmp_path/HEAD).write_text('synthetic',encoding='utf-8')
    assert directory.has_record(HEAD) is True
    with pytest.raises(ValueError,match='routine_v2_record_invalid'):
        directory.has_record('../outside')


def test_private_fixed_leaf_check_rejects_paths_without_enumeration(tmp_path):
    from custom_components.fuel_prices_atlas.fuelcheck_storage import PrivateDirectory
    directory=object.__new__(PrivateDirectory)
    directory.directory=NS(path=tmp_path,check=lambda:None)
    assert directory.exists('expired-validation.json') is False
    (tmp_path/'expired-validation.json').write_text('{}',encoding='utf-8')
    assert directory.exists('expired-validation.json') is True
    with pytest.raises(ValueError,match='private_artifact_invalid'):
        directory.exists('../outside')


def test_vic_replay_scan_is_bounded_and_holds_when_incomplete(tmp_path,monkeypatch):
    import os
    class SyntheticDirectory:
        def __init__(self,path):
            self.fd=os.open(path,os.O_RDONLY) if os.name=='posix' else None
            self.directory=NS(path=path,fd=self.fd,check=lambda:None)
        def close(self):
            if self.fd is not None:os.close(self.fd)
    monkeypatch.setattr(routine_storage,'PrivateDirectory',SyntheticDirectory)
    monkeypatch.setattr(routine_storage,'REPLAY_SCAN_LIMIT',2)
    (tmp_path/'one').touch();(tmp_path/'two').touch()
    assert routine_storage.replay_may_have_caches(tmp_path) is False
    (tmp_path/'three').touch()
    assert routine_storage.replay_may_have_caches(tmp_path) is None
    (tmp_path/'one').unlink();(tmp_path/'two').unlink();(tmp_path/'three').unlink()
    (tmp_path/'cache-000000001.json').touch()
    assert routine_storage.replay_may_have_caches(tmp_path) is True

def test_vic_replay_scan_refuses_an_untrusted_private_directory(tmp_path,monkeypatch):
    def refuse(*args,**kwargs):raise ValueError('synthetic private-directory refusal')
    monkeypatch.setattr(routine_storage,'PrivateDirectory',refuse)
    with pytest.raises(ValueError,match='synthetic private-directory refusal'):
        routine_storage.replay_may_have_caches(tmp_path)

def test_vic_replay_scan_does_not_accept_a_replaced_directory(tmp_path,monkeypatch):
    import os
    closed=[];checks=[]
    class ReplacedDirectory:
        def __init__(self,path):
            self.fd=os.open(path,os.O_RDONLY) if os.name=='posix' else None
            self.directory=NS(path=path,fd=self.fd,check=self.check)
        def check(self):
            checks.append(True)
            if len(checks)==2:raise ValueError('synthetic directory replacement')
        def close(self):
            if self.fd is not None:os.close(self.fd)
            closed.append(True)
    monkeypatch.setattr(routine_storage,'PrivateDirectory',ReplacedDirectory)
    with pytest.raises(ValueError,match='synthetic directory replacement'):
        routine_storage.replay_may_have_caches(tmp_path)
    assert closed==[True]


def test_vic_replay_validates_reference_count_before_any_body_read(monkeypatch):
    from custom_components.fuel_prices_atlas import vic_replay
    operations=('brands','types','stations','prices')
    monkeypatch.setattr(vic_replay,'sources',NS(OPERATIONS={'VIC':operations},
        Envelope=NS(restore=lambda item:NS(**item))))
    def item(operation):return {'provider':'VIC','operation':operation}
    original={'pending':[],'accepted':[item(name) for name in operations]}
    assert [e.operation for e in vic_replay._reference_envelopes(original)]==list(operations[:3])
    for bad in ([item('brands')]*2,[item(name) for name in operations]+[item('prices')],
                [{'provider':'QLD','operation':'brands'}]):
        with pytest.raises(ValueError,match='vic_local_replay_reference_conflict'):
            vic_replay._reference_envelopes({'pending':bad,'accepted':[]})


@pytest.mark.asyncio
async def test_statistics_endpoint_requires_admin_and_rechecks_lifecycle(monkeypatch):
    calls=[]
    async def drained(fn,*args):
        calls.append('measure');return fn(*args)
    host=NS(lock=asyncio.Lock(),running=True,stores={},drained_io=drained)
    hass=NS(data={KEY:host},config=NS(path=lambda *_:'synthetic'))
    body={'operation':'storage_statistics'}
    with pytest.raises(web.HTTPForbidden):await RequestSafety().post(Request(hass,body,admin=False))
    assert calls==[]
    response=await RequestSafety().post(Request(hass,body))
    assert response.status==200 and json.loads(response.text)['storage_statistics']['providers']==[]
    async def unloading(fn,*args):
        result=fn(*args);host.running=False;return result
    host.drained_io=unloading
    assert (await RequestSafety().post(Request(hass,body))).status==400


@pytest.mark.asyncio
async def test_stats_shows_only_same_store_last_marker_review():
    async def drained(fn,*args):return fn(*args)
    store=NS(checkpoint_activation_preview=lambda:{'legacy_retirement_marker':True,'recurring_body_marker':False})
    host=NS(lock=asyncio.Lock(),running=True,stores={'NSW':store},drained_io=drained)
    hass=NS(data={KEY:host},config=NS(path=lambda *_:'synthetic'))
    await RequestSafety().post(Request(hass,{'operation':'storage_preview','provider':'NSW'}))
    body={'operation':'storage_statistics'}
    row=json.loads((await RequestSafety().post(Request(hass,body))).text)['storage_statistics']['providers'][0]
    assert row['last_marker_review']['legacy_retirement_marker'] is True
    assert row['last_marker_review']['recurring_body_marker'] is False
    assert row['last_marker_review']['reviewed_at'].endswith('+00:00')
    host.stores['NSW']=NS()
    row=json.loads((await RequestSafety().post(Request(hass,body))).text)['storage_statistics']['providers'][0]
    assert 'last_marker_review' not in row


@pytest.mark.asyncio
async def test_cancelled_measurement_drains_before_releasing_host_lock(monkeypatch):
    import threading
    from types import MethodType
    from custom_components.fuel_prices_atlas import routine_runtime
    entered=threading.Event();release=threading.Event()
    def measure(stores):
        entered.set();assert release.wait(5)
        return {'providers':[]}
    monkeypatch.setattr(stats,'measure',measure)
    async def io(fn,*args):return await asyncio.to_thread(fn,*args)
    host=NS(lock=asyncio.Lock(),running=True,stores={},io=io)
    host.drained_io=MethodType(routine_runtime.Host.drained_io,host)
    hass=NS(data={KEY:host})
    task=asyncio.create_task(RequestSafety().post(Request(hass,{'operation':'storage_statistics'})))
    assert await asyncio.to_thread(entered.wait,2)
    task.cancel();await asyncio.sleep(0)
    assert host.lock.locked() and not task.done()
    release.set()
    with pytest.raises(asyncio.CancelledError):await task
    assert not host.lock.locked()


@pytest.mark.asyncio
async def test_cancelled_incremental_inventory_drains_and_closes(monkeypatch):
    import threading
    from types import MethodType
    from custom_components.fuel_prices_atlas import routine_runtime, storage_inventory
    entered=threading.Event();release=threading.Event();closed=[]
    class Scanner:
        def __init__(self,path):pass
        def step(self):
            entered.set();assert release.wait(5)
            return False
        def close(self):closed.append(True)
    monkeypatch.setattr(storage_inventory,'Inventory',Scanner)
    async def io(fn,*args):return await asyncio.to_thread(fn,*args)
    host=NS(lock=asyncio.Lock(),running=True,stores={},io=io)
    host.drained_io=MethodType(routine_runtime.Host.drained_io,host)
    hass=NS(data={KEY:host},config=NS(path=lambda *_:'synthetic'))
    task=asyncio.create_task(RequestSafety().post(Request(hass,{'operation':'storage_statistics'})))
    assert await asyncio.to_thread(entered.wait,2)
    assert not host.lock.locked() and host._storage_inventory_active
    task.cancel();await asyncio.sleep(0)
    assert not task.done() and not closed
    release.set()
    with pytest.raises(asyncio.CancelledError):await task
    assert closed==[True] and not host._storage_inventory_active


@pytest.mark.asyncio
async def test_timer_only_calculates_qld_identity_when_qld_is_selected(monkeypatch):
    import threading
    from homeassistant.helpers import event
    from custom_components.fuel_prices_atlas import routine_runtime
    from custom_components.fuel_prices_atlas.monitoring import KEY as MONITORS
    callbacks=[];calls=[];main_thread=threading.get_ident()
    monkeypatch.setattr(event,'async_track_time_interval',lambda hass,cb,interval:(callbacks.append(cb) or (lambda:None)))
    monkeypatch.setattr(routine_runtime,'acquisition',lambda *args,**kwargs:None)
    registry=NS(lock=asyncio.Lock(),unresolved_qld_sources=lambda *args:(calls.append(('identity',threading.get_ident())) or frozenset({'safe-root'})))
    monitors=NS(lock=asyncio.Lock(),identity_registry=registry,config={},storage_state='available',
                alias_storage_state='available',favourite_aliases={})
    hass=NS(data={MONITORS:monitors})
    async def tick():pass
    async def drained(fn,*args):return await asyncio.to_thread(fn,*args)
    host=NS(cancel=None,owner=None,running=False,hass=hass,lock=asyncio.Lock(),tick=tick,
            stores={'NSW':object(),'QLD':object()},_maintenance_index=0,drained_io=drained)
    host.next_maintenance_provider=lambda:routine_runtime.Host.next_maintenance_provider(host)
    def maintain(entry,sources=None):
        calls.append(('maintain',sources));host._maintenance_index+=1
    host.maintain_storage=maintain
    entry=NS(async_on_unload=lambda callback:None)
    routine_runtime.Host.attach_owner(host,entry)
    await callbacks[0](None)
    assert calls==[('maintain',None)]
    await callbacks[0](None)
    assert calls[1][0]=='identity' and calls[1][1]!=main_thread
    assert calls[2]==('maintain',frozenset({'safe-root'}))


@pytest.mark.asyncio
async def test_failed_qld_identity_precheck_obeys_cadence_and_fair_rotation(monkeypatch):
    from homeassistant.helpers import event
    from custom_components.fuel_prices_atlas import routine_runtime
    from custom_components.fuel_prices_atlas.monitoring import KEY as MONITORS
    callbacks=[];calls=[];clock={'now':0.0}
    monkeypatch.setattr(event,'async_track_time_interval',lambda hass,cb,interval:(callbacks.append(cb) or (lambda:None)))
    monkeypatch.setattr(routine_runtime,'acquisition',lambda *args,**kwargs:None)
    monkeypatch.setattr(routine_runtime,'time',NS(monotonic=lambda:clock['now']))
    def failed(*args):calls.append(('identity',clock['now']));raise OSError('synthetic')
    registry=NS(lock=asyncio.Lock(),unresolved_qld_sources=failed)
    monitors=NS(lock=asyncio.Lock(),identity_registry=registry,config={},storage_state='available',
                alias_storage_state='available',favourite_aliases={})
    hass=NS(data={MONITORS:monitors})
    async def tick():pass
    async def drained(fn,*args):return await asyncio.to_thread(fn,*args)
    def store(provider):return NS(provider=provider,maintain_checkpoint=lambda *a,**kw:(calls.append((provider,clock['now'])) or False))
    host=NS(cancel=None,owner=None,running=False,hass=hass,lock=asyncio.Lock(),tick=tick,
            stores={'QLD':store('QLD'),'NSW':store('NSW')},_maintenance_index=0,drained_io=drained,
            refreshing={},cached_states={},clock=lambda:None)
    host.next_maintenance_provider=lambda:routine_runtime.Host.next_maintenance_provider(host)
    host.maintain_storage=lambda entry,sources=None:routine_runtime.Host.maintain_storage.__wrapped__(host,entry,sources)
    entry=NS(async_on_unload=lambda callback:None)
    routine_runtime.Host.attach_owner(host,entry)
    await callbacks[0](None)
    clock['now']=60;await callbacks[0](None)
    clock['now']=120;await callbacks[0](None)
    assert calls==[('identity',0.0),('NSW',60)]
    clock['now']=300;await callbacks[0](None)
    assert calls[-1]==('identity',300)


@pytest.mark.asyncio
async def test_cancelled_qld_identity_precheck_drains_and_throttles(monkeypatch):
    import threading
    from types import MethodType
    from homeassistant.helpers import event
    from custom_components.fuel_prices_atlas import routine_runtime
    from custom_components.fuel_prices_atlas.monitoring import KEY as MONITORS
    callbacks=[];entered=threading.Event();release=threading.Event()
    monkeypatch.setattr(event,'async_track_time_interval',lambda hass,cb,interval:(callbacks.append(cb) or (lambda:None)))
    monkeypatch.setattr(routine_runtime,'acquisition',lambda *args,**kwargs:None)
    monkeypatch.setattr(routine_runtime,'time',NS(monotonic=lambda:0.0))
    def check(*args):entered.set();assert release.wait(5);return frozenset()
    registry=NS(lock=asyncio.Lock(),unresolved_qld_sources=check)
    monitors=NS(lock=asyncio.Lock(),identity_registry=registry,config={},storage_state='available',
                alias_storage_state='available',favourite_aliases={})
    hass=NS(data={MONITORS:monitors});store=object()
    async def tick():pass
    async def io(fn,*args):return await asyncio.to_thread(fn,*args)
    host=NS(cancel=None,owner=None,running=False,hass=hass,lock=asyncio.Lock(),tick=tick,io=io,
            stores={'QLD':store},_maintenance_index=0)
    host.drained_io=MethodType(routine_runtime.Host.drained_io,host)
    host.next_maintenance_provider=lambda:routine_runtime.Host.next_maintenance_provider(host)
    host.maintain_storage=lambda *args:pytest.fail('cancelled precheck must not start a pass')
    entry=NS(async_on_unload=lambda callback:None)
    routine_runtime.Host.attach_owner(host,entry)
    task=asyncio.create_task(callbacks[0](None))
    assert await asyncio.to_thread(entered.wait,2)
    task.cancel();await asyncio.sleep(0)
    assert not task.done() and host.lock.locked() and registry.lock.locked()
    release.set()
    with pytest.raises(asyncio.CancelledError):await task
    assert not host.lock.locked() and not registry.lock.locked()
    assert host._maintenance_last['QLD']==(store,0.0)
    assert host.next_maintenance_provider() is None


def test_maintenance_cadence_is_per_provider_and_catches_up(monkeypatch):
    from custom_components.fuel_prices_atlas import routine_runtime
    tick={'now':0.0};calls=[];entry=object()
    monkeypatch.setattr(routine_runtime,'time',NS(monotonic=lambda:tick['now']))
    def store(provider):
        return NS(provider=provider,maintain_checkpoint=lambda *a,**kw:(calls.append(provider) or False))
    host=NS(running=True,owner=entry,refreshing={},stores={'NSW':store('NSW'),'QLD':store('QLD')},
            cached_states={},clock=lambda:None)
    host.next_maintenance_provider=lambda:routine_runtime.Host.next_maintenance_provider(host)
    maintain=lambda:routine_runtime.Host.maintain_storage.__wrapped__(host,entry)
    maintain();maintain();maintain()
    assert calls==['NSW','QLD']
    tick['now']=299.0;maintain();assert len(calls)==2
    tick['now']=300.0;host.refreshing={'NSW':'prices'};maintain();assert len(calls)==2
    host.refreshing={};maintain();maintain();assert calls==['NSW','QLD','NSW','QLD']
    host.stores['NSW']=store('NSW');maintain();assert calls[-1]=='NSW' and len(calls)==5
    host._maintenance_last={};maintain();assert len(calls)==6  # Restart/missed-turn recovery.


def test_five_provider_rotation_gives_each_a_turn_every_five_minutes(monkeypatch):
    from custom_components.fuel_prices_atlas import routine_runtime
    tick={'now':0.0};calls=[];entry=object()
    monkeypatch.setattr(routine_runtime,'time',NS(monotonic=lambda:tick['now']))
    def make(provider):
        return NS(provider=provider,maintain_checkpoint=lambda *a,**kw:(calls.append((provider,tick['now'])) or False))
    names=('NSW','QLD','VIC','WA','NT')
    host=NS(running=True,owner=entry,refreshing={},stores={p:make(p) for p in names},
            cached_states={},clock=lambda:None)
    host.next_maintenance_provider=lambda:routine_runtime.Host.next_maintenance_provider(host)
    for minute in range(10):
        tick['now']=minute*60.0
        routine_runtime.Host.maintain_storage.__wrapped__(host,entry)
    assert [p for p,_ in calls]==list(names)*2
    assert all(calls[i+5][1]-calls[i][1]==300 for i in range(5))


def test_failed_maintenance_is_throttled_and_other_providers_still_run(monkeypatch):
    from custom_components.fuel_prices_atlas import routine_runtime
    tick={'now':0.0};calls=[];entry=object()
    monkeypatch.setattr(routine_runtime,'time',NS(monotonic=lambda:tick['now']))
    def attempt(provider):
        calls.append((provider,tick['now']))
        if provider=='NSW':raise OSError('synthetic storage failure')
        return False
    stores={provider:NS(provider=provider,maintain_checkpoint=lambda *a,provider=provider,**kw:attempt(provider))
            for provider in ('NSW','QLD')}
    host=NS(running=True,owner=entry,refreshing={},stores=stores,cached_states={},clock=lambda:None)
    host.next_maintenance_provider=lambda:routine_runtime.Host.next_maintenance_provider(host)
    maintain=lambda:routine_runtime.Host.maintain_storage.__wrapped__(host,entry)
    with pytest.raises(OSError,match='synthetic storage failure'):maintain()
    tick['now']=60;maintain()
    tick['now']=120;maintain()
    assert calls==[('NSW',0.0),('QLD',60)]
    tick['now']=300
    with pytest.raises(OSError,match='synthetic storage failure'):maintain()
    assert calls[-1]==('NSW',300)


@pytest.mark.parametrize('price_interval,earliest_days',[(30,1.0),(1,1.2)])
def test_ideal_capacity_model_accounts_for_supported_qld_price_intervals(price_interval,earliest_days):
    from custom_components.fuel_prices_atlas import routine_policy,routine_runtime
    options={**routine_policy.defaults('QLD'),'price_minutes':price_interval}
    assert routine_policy.parse('QLD',options)['price_minutes']==price_interval
    step=int(routine_runtime.MAINTENANCE_MIN_INTERVAL//60)
    backlog=10000;minute=0
    while backlog and minute<60*24*30:
        minute+=step
        backlog+=step//price_interval if step>=price_interval else (1 if minute%price_interval==0 else 0)
        backlog=max(0,backlog-routine_storage.RETIRE_BATCH_LIMIT)
    assert backlog==0
    assert earliest_days<=minute/(60*24)<earliest_days+.2

"""Fresh-only initialization and provider host wiring with disposable stores."""
from pathlib import Path
from types import SimpleNamespace

import pytest

from custom_components.fuel_prices_atlas import fuelcheck_storage, routine_runtime
from custom_components.fuel_prices_atlas.routine_policy import defaults
from tools.fpa_startup_02 import verify_ed32_journal as isolated


@pytest.mark.parametrize('provider',('NSW','QLD','VIC','WA','NT'))
def test_host_prepares_new_store_without_reservation_and_reopens(provider,tmp_path,monkeypatch):
    monkeypatch.setattr(routine_runtime,'Store',isolated.storage.Store)
    monkeypatch.setattr(fuelcheck_storage,'PrivateDirectory',isolated.Disk)
    (tmp_path/'.storage').mkdir()
    hass=SimpleNamespace(data={},config=SimpleNamespace(path=lambda *parts:str(tmp_path.joinpath(*parts))))
    host=routine_runtime.Host(hass)
    host.entry=lambda p:SimpleNamespace(data={'account_id':'account','connection_id':'connection'})
    host.seed=lambda p:((),None)
    host.controls=lambda p:None
    host.open_admission=lambda:None
    store=host.prepare(provider,defaults(provider),first=True)
    assert (store._journal_path()/isolated.journal.ACTIVE).exists()
    assert (store._journal_path()/isolated.journal.BODY_RETIREMENT).exists()
    assert not store.charges()
    store.close();host.stores.pop(provider)
    store=host.prepare(provider,defaults(provider))
    assert not store.charges()
    assert store.state()['legacy_body_roots']==[]
    store.close()


@pytest.mark.parametrize('provider',('NSW','QLD','VIC','WA','NT'))
def test_host_does_not_auto_prepare_if_legacy_source_exists(provider,tmp_path,monkeypatch):
    monkeypatch.setattr(routine_runtime,'Store',isolated.storage.Store)
    monkeypatch.setattr(fuelcheck_storage,'PrivateDirectory',isolated.Disk)
    (tmp_path/'.storage').mkdir()
    data={routine_runtime.FAMILY:object()} if provider=='NSW' else {
        routine_runtime.INDEPENDENT:SimpleNamespace(stores={provider:object()})}
    hass=SimpleNamespace(data=data,config=SimpleNamespace(path=lambda *parts:str(tmp_path.joinpath(*parts))))
    host=routine_runtime.Host(hass)
    host.entry=lambda p:SimpleNamespace(data={'account_id':'account','connection_id':'connection'})
    host.seed=lambda p:((),None)
    host.controls=lambda p:None
    host.open_admission=lambda:None
    store=host.prepare(provider,defaults(provider),first=True)
    assert not (store.path/isolated.storage.FRESH_INTENT).exists()
    assert not store._journal_path().exists()
    store.close()


def test_wa_existing_operational_slot_is_not_classified_as_fresh(tmp_path,monkeypatch):
    monkeypatch.setattr(routine_runtime,'Store',isolated.storage.Store)
    monkeypatch.setattr(fuelcheck_storage,'PrivateDirectory',isolated.Disk)
    private=tmp_path/'.storage';private.mkdir()
    (private/'fuel_prices_atlas.wa_cache_connection_0').write_bytes(b'old cache')
    hass=SimpleNamespace(data={},config=SimpleNamespace(path=lambda *parts:str(tmp_path.joinpath(*parts))))
    host=routine_runtime.Host(hass)
    host.entry=lambda p:SimpleNamespace(data={'account_id':'account','connection_id':'connection'})
    host.seed=lambda p:((),None);host.controls=lambda p:None
    with pytest.raises(ValueError,match='wa_original_routine_accounting_missing'):
        host.prepare('WA',defaults('WA'),first=True)
    assert not (private/'fuel_prices_au_routine_v1'/'WA').exists()
    assert not (private/'fuel_prices_au_routine_v1'/'WA-journal-v2').exists()
    assert (private/'fuel_prices_atlas.wa_cache_connection_0').read_bytes()==b'old cache'


def test_wa_invalid_connection_does_not_probe_outside_storage(tmp_path,monkeypatch):
    monkeypatch.setattr(routine_runtime,'Store',isolated.storage.Store)
    monkeypatch.setattr(fuelcheck_storage,'PrivateDirectory',isolated.Disk)
    (tmp_path/'.storage').mkdir()
    hass=SimpleNamespace(data={},config=SimpleNamespace(path=lambda *parts:str(tmp_path.joinpath(*parts))))
    host=routine_runtime.Host(hass)
    host.entry=lambda p:SimpleNamespace(data={'account_id':'account','connection_id':'../outside'})
    host.seed=lambda p:((),None);host.controls=lambda p:None
    with pytest.raises(ValueError,match='routine_fresh_connection_invalid'):
        host.prepare('WA',defaults('WA'),first=True)
    assert not (tmp_path/'.storage'/'fuel_prices_au_routine_v1'/'WA').exists()


@pytest.mark.parametrize('sibling',('VIC-lifecycle','VIC-replay'))
def test_vic_orphan_evidence_does_not_create_a_fresh_accounting_store(sibling,tmp_path,monkeypatch):
    monkeypatch.setattr(routine_runtime,'Store',isolated.storage.Store)
    monkeypatch.setattr(fuelcheck_storage,'PrivateDirectory',isolated.Disk)
    private=tmp_path/'.storage';private.mkdir()
    root=private/'fuel_prices_au_routine_v1';root.mkdir()
    evidence=root/sibling;evidence.mkdir()
    (evidence/'retained').write_bytes(b'synthetic evidence')
    hass=SimpleNamespace(data={},config=SimpleNamespace(path=lambda *parts:str(tmp_path.joinpath(*parts))))
    host=routine_runtime.Host(hass)
    host.entry=lambda p:SimpleNamespace(data={'account_id':'account','connection_id':'connection'})
    host.seed=lambda p:((),None);host.controls=lambda p:None
    with pytest.raises(ValueError,match='vic_original_routine_evidence_missing'):
        host.prepare('VIC',defaults('VIC'),first=True)
    assert not (root/'VIC').exists()
    assert not (root/'VIC-fresh-housekeeping-intent.json').exists()
    assert (evidence/'retained').read_bytes()==b'synthetic evidence'


def test_vic_interrupted_fresh_creation_holds_new_sibling_evidence(tmp_path,monkeypatch):
    monkeypatch.setattr(routine_runtime,'Store',isolated.storage.Store)
    monkeypatch.setattr(fuelcheck_storage,'PrivateDirectory',isolated.Disk)
    (tmp_path/'.storage').mkdir()
    hass=SimpleNamespace(data={},config=SimpleNamespace(path=lambda *parts:str(tmp_path.joinpath(*parts))))
    host=routine_runtime.Host(hass)
    host.entry=lambda p:SimpleNamespace(data={'account_id':'account','connection_id':'connection'})
    host.seed=lambda p:((),None);host.controls=lambda p:None
    original=isolated.Disk.write_once
    def interrupt(directory,name,raw):
        original(directory,name,raw)
        if name=='VIC-fresh-housekeeping-intent.json':raise OSError('synthetic interruption')
    monkeypatch.setattr(isolated.Disk,'write_once',interrupt)
    with pytest.raises(OSError):host.prepare('VIC',defaults('VIC'),first=True)
    monkeypatch.setattr(isolated.Disk,'write_once',original)
    root=tmp_path/'.storage'/'fuel_prices_au_routine_v1'
    (root/'VIC').mkdir();(root/'VIC-lifecycle').mkdir()
    with pytest.raises(ValueError,match='vic_original_routine_evidence_missing'):
        host.prepare('VIC',defaults('VIC'))
    assert not (root/'VIC'/'origin.json').exists()
    assert not (root/'VIC-fresh-housekeeping-ready.json').exists()


def test_vic_sibling_appearing_before_parent_lock_is_held(tmp_path,monkeypatch):
    from contextlib import contextmanager
    monkeypatch.setattr(routine_runtime,'Store',isolated.storage.Store)
    monkeypatch.setattr(fuelcheck_storage,'PrivateDirectory',isolated.Disk)
    (tmp_path/'.storage').mkdir()
    root=tmp_path/'.storage'/'fuel_prices_au_routine_v1'
    hass=SimpleNamespace(data={},config=SimpleNamespace(path=lambda *parts:str(tmp_path.joinpath(*parts))))
    host=routine_runtime.Host(hass)
    host.entry=lambda p:SimpleNamespace(data={'account_id':'account','connection_id':'connection'})
    host.seed=lambda p:((),None);host.controls=lambda p:None
    original=isolated.Disk.locked;created=[]
    @contextmanager
    def race(directory):
        if directory.path==root and not created:
            (root/'VIC-replay').mkdir();created.append(True)
        with original(directory):yield
    monkeypatch.setattr(isolated.Disk,'locked',race)
    with pytest.raises(ValueError,match='vic_original_routine_evidence_missing'):
        host.prepare('VIC',defaults('VIC'),first=True)
    assert created and not (root/'VIC-fresh-housekeeping-intent.json').exists()


def test_completed_vic_store_reopens_with_its_lifecycle_evidence(tmp_path,monkeypatch):
    monkeypatch.setattr(routine_runtime,'Store',isolated.storage.Store)
    monkeypatch.setattr(fuelcheck_storage,'PrivateDirectory',isolated.Disk)
    (tmp_path/'.storage').mkdir()
    hass=SimpleNamespace(data={},config=SimpleNamespace(path=lambda *parts:str(tmp_path.joinpath(*parts))))
    host=routine_runtime.Host(hass)
    host.entry=lambda p:SimpleNamespace(data={'account_id':'account','connection_id':'connection'})
    host.seed=lambda p:((),None);host.controls=lambda p:None
    store=host.prepare('VIC',defaults('VIC'),first=True)
    root=store.path.parent;store.close();host.stores.pop('VIC')
    (root/'VIC-lifecycle').mkdir()
    store=host.prepare('VIC',defaults('VIC'))
    assert store.state()['legacy_body_roots']==[]
    assert not store.charges()
    store.close()


@pytest.mark.parametrize('interruption',('parent_intent','provider_directory','parent_ready'))
def test_host_recovers_fresh_store_interrupted_before_or_after_directory(interruption,tmp_path,monkeypatch):
    monkeypatch.setattr(routine_runtime,'Store',isolated.storage.Store)
    monkeypatch.setattr(fuelcheck_storage,'PrivateDirectory',isolated.Disk)
    (tmp_path/'.storage').mkdir()
    hass=SimpleNamespace(data={},config=SimpleNamespace(path=lambda *parts:str(tmp_path.joinpath(*parts))))
    host=routine_runtime.Host(hass)
    host.entry=lambda p:SimpleNamespace(data={'account_id':'account','connection_id':'connection'})
    host.seed=lambda p:((),None);host.controls=lambda p:None
    original_write=isolated.Disk.write_once;original_init=isolated.Disk.__init__;triggered=[]
    def write(directory,name,raw):
        original_write(directory,name,raw)
        suffix={'parent_intent':'-fresh-housekeeping-intent.json','parent_ready':'-fresh-housekeeping-ready.json'}.get(interruption)
        if suffix and name.endswith(suffix) and not triggered:
            triggered.append(True);raise OSError('synthetic interruption')
    def initialize(directory,path,*,create=False):
        original_init(directory,path,create=create)
        if interruption=='provider_directory' and create and Path(path).name=='NT' and not triggered:
            triggered.append(True);raise OSError('synthetic interruption')
    monkeypatch.setattr(isolated.Disk,'write_once',write)
    monkeypatch.setattr(isolated.Disk,'__init__',initialize)
    with pytest.raises(OSError,match='synthetic interruption'):
        host.prepare('NT',defaults('NT'),first=True)
    assert triggered
    monkeypatch.setattr(isolated.Disk,'write_once',original_write)
    monkeypatch.setattr(isolated.Disk,'__init__',original_init)
    store=host.prepare('NT',defaults('NT'))
    assert store.state()['legacy_body_roots']==[] and not store.charges()
    assert (store._journal_path()/isolated.journal.ACTIVE).exists()
    store.close()


def test_completed_fresh_store_is_not_recreated_if_original_disappears(tmp_path,monkeypatch):
    monkeypatch.setattr(routine_runtime,'Store',isolated.storage.Store)
    monkeypatch.setattr(fuelcheck_storage,'PrivateDirectory',isolated.Disk)
    (tmp_path/'.storage').mkdir()
    hass=SimpleNamespace(data={},config=SimpleNamespace(path=lambda *parts:str(tmp_path.joinpath(*parts))))
    host=routine_runtime.Host(hass)
    host.entry=lambda p:SimpleNamespace(data={'account_id':'account','connection_id':'connection'})
    host.seed=lambda p:((),None);host.controls=lambda p:None
    store=host.prepare('NT',defaults('NT'),first=True)
    path=store.path;store.close();host.stores.pop('NT')
    path.rename(path.with_name('held-original'))
    with pytest.raises(ValueError,match='routine_fresh_completed_store_missing'):
        host.prepare('NT',defaults('NT'),first=True)
    assert not path.exists() and path.with_name('held-original').exists()


def test_completed_store_missing_body_authority_is_held_before_first_request(tmp_path,monkeypatch):
    monkeypatch.setattr(routine_runtime,'Store',isolated.storage.Store)
    monkeypatch.setattr(fuelcheck_storage,'PrivateDirectory',isolated.Disk)
    (tmp_path/'.storage').mkdir()
    hass=SimpleNamespace(data={},config=SimpleNamespace(path=lambda *parts:str(tmp_path.joinpath(*parts))))
    host=routine_runtime.Host(hass)
    host.entry=lambda p:SimpleNamespace(data={'account_id':'account','connection_id':'connection'})
    host.seed=lambda p:((),None);host.controls=lambda p:None
    store=host.prepare('NT',defaults('NT'),first=True)
    marker=store._journal_path()/isolated.journal.BODY_RETIREMENT
    store.close();host.stores.pop('NT');marker.unlink()
    with pytest.raises(ValueError,match='routine_fresh_completed_authority_missing'):
        host.prepare('NT',defaults('NT'))
    assert not marker.exists()


def test_pending_parent_intent_never_adopts_an_existing_origin(tmp_path,monkeypatch):
    monkeypatch.setattr(routine_runtime,'Store',isolated.storage.Store)
    monkeypatch.setattr(fuelcheck_storage,'PrivateDirectory',isolated.Disk)
    (tmp_path/'.storage').mkdir()
    hass=SimpleNamespace(data={},config=SimpleNamespace(path=lambda *parts:str(tmp_path.joinpath(*parts))))
    host=routine_runtime.Host(hass)
    host.entry=lambda p:SimpleNamespace(data={'account_id':'account','connection_id':'connection'})
    host.seed=lambda p:((),None);host.controls=lambda p:None
    original=isolated.Disk.write_once
    def interrupt(directory,name,raw):
        original(directory,name,raw)
        if name=='NT-fresh-housekeeping-intent.json':raise OSError('stop before store')
    monkeypatch.setattr(isolated.Disk,'write_once',interrupt)
    with pytest.raises(OSError):host.prepare('NT',defaults('NT'),first=True)
    monkeypatch.setattr(isolated.Disk,'write_once',original)
    path=tmp_path/'.storage'/'fuel_prices_au_routine_v1'/'NT'
    existing=isolated.storage.Store(path,'NT','account','connection',defaults('NT')['rolling_limit'],create=True)
    existing.close()
    with pytest.raises(ValueError,match='routine_fresh_intent_missing'):
        host.prepare('NT',defaults('NT'))
    assert not (path/isolated.storage.FRESH_INTENT).exists()
    assert not path.with_name('NT-journal-v2').exists()

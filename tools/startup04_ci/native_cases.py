"""Explicit Linux-only selection; no skip or Windows filesystem substitute."""
from datetime import UTC,datetime,timedelta
from functools import wraps
import os
from pathlib import Path
import stat
import struct
from threading import Event,Thread
import uuid
import pytest
from custom_components.fuel_prices_atlas._private_posix import Directory,StorageError
from custom_components.fuel_prices_atlas import routine_storage as routine
from tools.fpa_startup_02.test_ed32_native import (
    test_fresh_store_first_reservation_restart_compaction_and_stats,
    test_host_fresh_provider_prepare_and_restart_before_dispatch,
    test_native_fresh_parent_interruption_recovers_without_dispatch,
    test_native_wa_cache_without_accounting_is_held,
    test_native_v2_keeps_bounded_generations_and_restores_exact_accounting,
    test_post_ready_maintenance_uses_native_ha_executor,
    test_native_recurring_retirement_preserves_pre_cutover_body,
    test_native_batch_comparison_uses_real_private_locks_and_fsync,
    test_native_large_protected_queue_reports_whole_pass,
    test_native_storage_statistics_use_pinned_directory_without_changing_it,
    test_native_nt_retirement_preserves_current_pending_and_legacy,
    test_native_vic_body_retirement_rejects_corrupt_original,
    test_native_vic_fresh_receipts_and_bodies_resume_after_interruption,
    test_native_broad_marker_holds_legacy_through_restart,
    test_native_one_time_legacy_events_preserve_accounting_on_head_failure,
)
from tools.fpa_dev73.test_issues import instance, test_home_assistant_timer_delivers_explicit_reminder

@pytest.fixture
def case():
    assert os.name=='posix' and os.geteuid()!=0
    home=Path(os.environ['HOME']).resolve();assert home.parent==Path('/var/lib') and home.name.startswith('fpa-startup04-')
    path=home/uuid.uuid4().hex;path.mkdir(mode=0o700)
    return path

def test_native_storage_inventory_covers_known_roots_and_excludes_links(case,record_property):
    import asyncio
    import json
    import time
    import tracemalloc
    from custom_components.fuel_prices_atlas.storage_inventory import Inventory
    storage=case/'.storage';storage.mkdir()
    routine=storage/'fuel_prices_au_routine_v1'/'QLD';routine.mkdir(parents=True)
    journal=routine/'journal';journal.mkdir()
    body=routine/('body-'+'a'*64+'.bin');body.write_bytes(b'synthetic-body')
    (journal/'e-1.json').write_bytes(b'{}')
    (storage/'fuel_prices_atlas.identity_fixture').write_bytes(b'identity')
    (storage/'home-assistant_v2.db').write_bytes(b'recorder')
    scan=Inventory(str(storage))
    while not scan.step():pass
    result=scan.result()
    assert result['coverage']=='complete' and result['files']==3
    assert result['logical_bytes']==len(b'synthetic-body{}identity')
    assert isinstance(result['allocated_bytes'],int)
    os.link(body,routine/'shared')
    (routine/'outside').symlink_to(storage/'home-assistant_v2.db')
    scan=Inventory(str(storage))
    while not scan.step():pass
    result=scan.result()
    assert result['coverage']=='partial' and result['files']==2
    assert set(result['issues'])=={'shared hard-linked files excluded','links or special files excluded'}
    assert (storage/'home-assistant_v2.db').read_bytes()==b'recorder'
    bulk=case/'bulk'/'.storage'/'fuel_prices_au_routine_v1'/'QLD'/'journal'
    bulk.mkdir(parents=True)
    for index in range(14000):
        (bulk/('e-%09d.json'%index)).touch()
    async def measure():
        from homeassistant.core import HomeAssistant
        from custom_components.fuel_prices_atlas.routine_runtime import Host
        hass=HomeAssistant(str(case/'bulk'));host=Host(hass)
        scan=Inventory(str(case/'bulk'/'.storage'));lags=[];slices=[];waits=[];running=True
        async def heartbeat():
            while running:
                started=time.monotonic();await asyncio.sleep(.01)
                lags.append(max(0,(time.monotonic()-started-.01)*1000))
        async def contender():
            while running:
                started=time.monotonic();await host.drained_io(lambda:None)
                waits.append((time.monotonic()-started)*1000)
                await asyncio.sleep(.01)
        probe=asyncio.create_task(heartbeat());competitor=asyncio.create_task(contender());started=time.monotonic()
        try:
            while True:
                tick=time.monotonic();finished=await host.drained_io(scan.step)
                slices.append((time.monotonic()-tick)*1000)
                if finished:break
                await asyncio.sleep(0)
            elapsed=(time.monotonic()-started)*1000
            result=scan.result()
        finally:
            running=False;await probe;await competitor
            await host.drained_io(scan.close);await hass.async_stop(force=True)
        assert result['coverage']=='complete' and result['files']==14000
        return {'files':14000,'slices':len(slices),'elapsed_ms':elapsed,
                'max_slice_ms':max(slices),'max_loop_delay_ms':max(lags,default=0),
                'max_io_wait_ms':max(waits,default=0)}
    tracemalloc.start()
    try:
        observation=asyncio.run(measure())
        observation['python_peak_bytes']=tracemalloc.get_traced_memory()[1]
    finally:tracemalloc.stop()
    record_property('fpa_inventory_workload_v2',json.dumps(observation,allow_nan=False,separators=(',',':')))

def test_native_owner_mode_and_roundtrip(case):
    with Directory(str(case)) as directory:
        assert os.fstat(directory.fd).st_uid==os.geteuid()
        assert stat.S_IMODE(os.fstat(directory.fd).st_mode)==0o700
        directory.write_once('authored.json',b'{}');assert directory.read('authored.json')==b'{}'
        with pytest.raises((StorageError,OSError,ValueError)):directory.write_once('authored.json',b'changed')

@pytest.mark.parametrize('kind',['symlink','hardlink','fifo','missing'])
def test_native_unsafe_or_missing_evidence_refused(case,kind):
    original=case/'original';original.write_bytes(b'SYNTHETIC');original.chmod(0o600)
    target=case/'probe'
    if kind=='symlink':target.symlink_to(original)
    elif kind=='hardlink':os.link(original,target)
    elif kind=='fifo':os.mkfifo(target,0o600)
    with Directory(str(case)) as directory:
        with pytest.raises((StorageError,OSError,ValueError)):directory.read('probe')

def test_native_insecure_ancestor_refused_without_repair(case):
    bad=case/'insecure';bad.mkdir(mode=0o777);bad.chmod(0o777)
    with pytest.raises((StorageError,OSError,ValueError)):Directory(str(bad))
    assert stat.S_IMODE(bad.stat().st_mode)==0o777

def test_native_foreign_owner_refused(case):
    foreign=Path.home()/'foreign-owner';assert foreign.stat().st_uid!=os.geteuid()
    with pytest.raises((StorageError,OSError,ValueError)):Directory(str(foreign))

def test_native_directory_replacement_detected(case):
    path=case/'store';path.mkdir(mode=0o700)
    with Directory(str(path)) as directory:
        moved=case/'moved';assert path.resolve().is_relative_to(case) and moved.resolve().is_relative_to(case)
        path.rename(moved);path.mkdir(mode=0o700)
        with pytest.raises((StorageError,OSError,ValueError)):directory.names()

@pytest.mark.parametrize('fault',['file-fsync','directory-fsync','link'])
def test_native_atomic_write_failure_preserves_publication_boundary(case,monkeypatch,fault):
    payload=b'SYNTHETIC atomic publication'
    with Directory(str(case)) as directory:
        original_fsync=os.fsync;original_link=os.link;calls=[]
        @wraps(original_fsync)
        def fsync(fd):
            calls.append(fd)
            if len(calls)==(1 if fault=='file-fsync' else 2) and fault!='link':
                raise OSError('synthetic fsync failure')
            return original_fsync(fd)
        @wraps(original_link)
        def link(*args,**kwargs):raise OSError('synthetic link failure')
        with monkeypatch.context() as patch:
            patch.setattr(os,'fsync',fsync)
            if fault=='link':patch.setattr(os,'link',link)
            with pytest.raises(OSError):directory.write_once('authored.json',payload)
        assert not any(name.startswith('.tmp-') for name in directory.names())
        if fault=='directory-fsync':
            # Visible does not claim durable success; do not rewrite a published
            # artifact after the caller received an unknown persistence outcome.
            assert directory.read('authored.json')==payload
            with pytest.raises(FileExistsError):directory.write_once('authored.json',b'changed')
        else:assert not directory.exists('authored.json')

def test_native_partial_write_failure_never_publishes(case,monkeypatch):
    payload=b'SYNTHETIC-PARTIAL-WRITE';target=[];original=os.write
    with Directory(str(case)) as directory:
        @wraps(original)
        def write(fd,value):
            if target and fd==target[0]:raise OSError('synthetic interrupted write')
            if bytes(value)==payload:
                target.append(fd);return original(fd,value[:3])
            return original(fd,value)
        with monkeypatch.context() as patch:
            patch.setattr(os,'write',write)
            with pytest.raises(OSError):directory.write_once('authored.json',payload)
        assert target and not directory.exists('authored.json')
        assert not any(name.startswith('.tmp-') for name in directory.names())

def test_native_acl_refused_even_when_mode_is_private(case):
    entries=[(1,7,0xffffffff),(2,4,os.geteuid()+1),(4,0,0xffffffff),(16,0,0xffffffff),(32,0,0xffffffff)]
    acl=struct.pack('<I',2)+b''.join(struct.pack('<HHI',*entry) for entry in entries)
    os.setxattr(case,'system.posix_acl_access',acl)
    assert stat.S_IMODE(case.stat().st_mode)==0o700
    with pytest.raises(StorageError,match='private_posix_acl_rejected'):Directory(str(case))
    assert 'system.posix_acl_access' in os.listxattr(case)

NOW=datetime(2026,11,29,tzinfo=UTC)
def opened(path,**kwargs):return routine.Store(path,'VIC','SYNTHETIC-account','SYNTHETIC-connection',64,**kwargs)
def populate(path):
    store=opened(path,create=True)
    try:
        for n in range(12):store._append('resume',NOW+timedelta(seconds=n))
    finally:store.close()

def test_native_replay_reuses_only_protected_initial_scan(case,monkeypatch):
    path=case/'routine';populate(path);reads=[]
    original=routine.PrivateDirectory.read
    @wraps(original)
    def tracked(self,name):
        if name.startswith('e-'):reads.append(name)
        return original(self,name)
    monkeypatch.setattr(routine.PrivateDirectory,'read',tracked)
    seen=[];store=opened(path,_initial_load=lambda s,state:seen.append(state))
    try:
        assert len(reads)==12 and len(seen[0]['events'])==12
        reads.clear();assert store.state()==seen[0] and len(reads)==12
    finally:store.close()

def test_native_replay_preserves_unknown_attempts_and_charge(case):
    path=case/'routine';store=opened(path,create=True)
    token=store.reserve('prices',NOW,timedelta(seconds=60));store.handoff(token,NOW)
    before=store.state();charge=store._charges(before['events']);store.close();seen=[]
    store=opened(path,_initial_load=lambda s,state:seen.append(state))
    try:assert seen==[before] and seen[0]['pending'] and store._charges(seen[0]['events'])==charge
    finally:store.close()

def test_native_protected_replay_refuses_competing_mutation_then_allows_retry(case):
    path=case/'routine';populate(path);finished=Event();threads=[];outcomes=[]
    def consume(store,state):
        def mutate():
            # Existing POSIX policy is nonblocking fail-busy, not waiting.
            # A competing writer must never reach its mutation while replay
            # consumption owns the checkpoint lock.
            try:
                other=opened(path)
                try:outcomes.append('unexpected-open')
                finally:other.close()
            except (StorageError,BlockingIOError):outcomes.append('refused')
            finally:finished.set()
        thread=Thread(target=mutate);threads.append(thread);thread.start()
        assert finished.wait(5) and outcomes==['refused'] and len(state['events'])==12
    store=opened(path,_initial_load=consume)
    try:
        for thread in threads:thread.join(10);assert not thread.is_alive()
        assert len(store.state()['events'])==12
        other=opened(path)
        try:
            with other.io.locked():other._append('resume',NOW+timedelta(minutes=1))
        finally:other.close()
        assert len(store.state()['events'])==13
    finally:store.close()

def test_native_corrupt_journal_fails_closed(case):
    path=case/'routine';populate(path);event=sorted(path.glob('*/e-*.json'))[-1]
    assert event.resolve().is_relative_to(case)
    event.write_bytes(b'{SYNTHETIC-corrupt')
    with pytest.raises((StorageError,ValueError,OSError)):opened(path)

"""Native Linux and Home Assistant executor verification for routine journal v2."""
import asyncio
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
import os
from pathlib import Path
import subprocess
import sys
import time
from tempfile import TemporaryDirectory
from types import SimpleNamespace

import pytest

from custom_components.fuel_prices_atlas import routine_storage
from custom_components.fuel_prices_atlas.routine_journal import HEAD

pytestmark = pytest.mark.skipif(not sys.platform.startswith('linux'), reason='requires native Linux private storage')
NOW = datetime(2026, 12, 12, tzinfo=UTC)


@pytest.mark.parametrize('provider',('NSW','QLD','VIC','WA','NT'))
def test_fresh_store_first_reservation_restart_compaction_and_stats(provider):
    """No transport: exercise fresh authority and real POSIX store boundaries."""
    from custom_components.fuel_prices_atlas.routine_policy import POLICIES
    from custom_components.fuel_prices_atlas.routine_journal import ACTIVE,BODY_RETIREMENT,RETIREMENT
    from custom_components.fuel_prices_atlas.storage_statistics import measure
    from custom_components.fuel_prices_atlas.storage_inventory import Inventory
    with private_fixture_parent() as parent, TemporaryDirectory(prefix='fpa-fresh-',dir=parent) as temporary:
        storage=Path(temporary)/'.storage';storage.mkdir(mode=0o700)
        routine=storage/'fuel_prices_au_routine_v1';routine.mkdir(mode=0o700)
        path=routine/provider
        ceiling=min(1000,POLICIES[provider]['maximum_ceiling'])
        def opened(**kw):
            return routine_storage.Store(path,provider,'fixture-account','fixture-connection',ceiling,**kw)
        store=opened(create=True,auto_fresh=True)
        try:
            journal=store._journal_path()
            assert (journal/ACTIVE).exists() and (journal/BODY_RETIREMENT).exists()
            assert not (journal/RETIREMENT).exists()
            assert store.state()['legacy_body_roots']==[]
            operation=POLICIES[provider]['operations'][0]
            for i in range(8):
                at=NOW+timedelta(minutes=i)
                request=store.reserve(operation,at,timedelta(0))
                store.handoff(request,at);store.response(request,200,at)
                store.complete([request],operation,'success',at,at)
            assert len(store.charges())==8
            assert measure({provider:store})['providers'][0]['coverage']=='complete'
            assert store.maintain_checkpoint(at)
            assert len(store.charges())==8
            assert measure({provider:store})['providers'][0]['coverage']=='complete'
            inventory=Inventory(str(storage))
            try:
                while not inventory.step():pass
                summary=inventory.result()
            finally:inventory.close()
            assert summary['coverage']=='complete'
            assert summary['files']>0 and summary['logical_bytes']>0
            assert any(row['category'].startswith('Routine provider data') for row in summary['categories'])
        finally:store.close()
        store=opened(auto_fresh=True)
        try:
            assert len(store.charges())==8
            assert store.state()['legacy_body_roots']==[]
        finally:store.close()


@pytest.mark.parametrize('provider',('NSW','QLD','VIC','WA','NT'))
def test_host_fresh_provider_prepare_and_restart_before_dispatch(provider):
    from homeassistant.core import HomeAssistant
    from custom_components.fuel_prices_atlas.routine_policy import defaults
    from custom_components.fuel_prices_atlas.routine_runtime import Host
    from custom_components.fuel_prices_atlas.routine_journal import ACTIVE,BODY_RETIREMENT
    async def scenario(temporary):
        root=Path(temporary);(root/'.storage').mkdir()
        hass=HomeAssistant(temporary);host=Host(hass)
        host.entry=lambda p:SimpleNamespace(data={'account_id':'fixture-account','connection_id':'fixture-connection'})
        host.seed=lambda p:((),None)
        host.controls=lambda p:None
        host.open_admission=lambda:None
        started=time.monotonic();ticks=0
        future=hass.async_add_executor_job(lambda:host.prepare(provider,defaults(provider),first=True))
        while not future.done():
            ticks+=1
            await asyncio.sleep(.001)
        store=await future
        print(f'fresh {provider}: setup_ms={(time.monotonic()-started)*1000:.1f} loop_turns={ticks}')
        assert ticks>0
        try:
            assert (store._journal_path()/ACTIVE).exists()
            assert (store._journal_path()/BODY_RETIREMENT).exists()
            assert not store.charges()
            assert not host.cached_states[provider]['pending']
        finally:await hass.async_add_executor_job(store.close)
        host.stores.pop(provider)
        store=await hass.async_add_executor_job(lambda:host.prepare(provider,defaults(provider)))
        try:
            assert not store.charges()
            assert store.state()['legacy_body_roots']==[]
        finally:
            await hass.async_add_executor_job(store.close)
        host.stores.pop(provider)
        marker=store._journal_path()/BODY_RETIREMENT
        marker.unlink()
        try:
            with pytest.raises(ValueError,match='routine_fresh_completed_authority_missing'):
                await hass.async_add_executor_job(lambda:host.prepare(provider,defaults(provider)))
            assert not marker.exists()
        finally:
            await hass.async_stop(force=True)
    with private_fixture_parent() as parent, TemporaryDirectory(prefix='fpa-fresh-host-',dir=parent) as temporary:
        asyncio.run(scenario(temporary))


@pytest.mark.parametrize('provider',('WA','NT'))
@pytest.mark.parametrize('suffix',('-fresh-housekeeping-intent.json','-fresh-housekeeping-ready.json'))
def test_native_fresh_parent_interruption_recovers_without_dispatch(provider,suffix,monkeypatch):
    from homeassistant.core import HomeAssistant
    from custom_components.fuel_prices_atlas import fuelcheck_storage
    from custom_components.fuel_prices_atlas.routine_policy import defaults
    from custom_components.fuel_prices_atlas.routine_runtime import Host
    original=fuelcheck_storage.PrivateDirectory.write_once
    triggered=[]
    def interrupted(directory,name,raw):
        original(directory,name,raw)
        if name==provider+suffix and not triggered:
            triggered.append(True);raise OSError('synthetic interruption')
    async def scenario(temporary):
        root=Path(temporary);(root/'.storage').mkdir(mode=0o700)
        hass=HomeAssistant(temporary);host=Host(hass)
        host.entry=lambda p:SimpleNamespace(data={'account_id':'fixture-account','connection_id':'fixture-connection'})
        host.seed=lambda p:((),None);host.controls=lambda p:None
        monkeypatch.setattr(fuelcheck_storage.PrivateDirectory,'write_once',interrupted)
        with pytest.raises(OSError,match='synthetic interruption'):
            await hass.async_add_executor_job(lambda:host.prepare(provider,defaults(provider),first=True))
        monkeypatch.setattr(fuelcheck_storage.PrivateDirectory,'write_once',original)
        assert triggered
        store=await hass.async_add_executor_job(lambda:host.prepare(provider,defaults(provider)))
        try:
            assert store.state()['legacy_body_roots']==[] and not store.charges()
        finally:
            await hass.async_add_executor_job(store.close)
            await hass.async_stop(force=True)
    with private_fixture_parent() as parent, TemporaryDirectory(prefix='fpa-fresh-interrupt-',dir=parent) as temporary:
        asyncio.run(scenario(temporary))


def test_native_wa_cache_without_accounting_is_held():
    from homeassistant.core import HomeAssistant
    from custom_components.fuel_prices_atlas.routine_policy import defaults
    from custom_components.fuel_prices_atlas.routine_runtime import Host
    async def scenario(temporary):
        root=Path(temporary);storage=root/'.storage';storage.mkdir(mode=0o700)
        slot=storage/'fuel_prices_atlas.wa_cache_fixture-connection_0'
        slot.write_bytes(b'synthetic-old-cache')
        hass=HomeAssistant(temporary);host=Host(hass)
        host.entry=lambda p:SimpleNamespace(data={'account_id':'fixture-account','connection_id':'fixture-connection'})
        host.seed=lambda p:((),None);host.controls=lambda p:None
        try:
            with pytest.raises(ValueError,match='wa_original_routine_accounting_missing'):
                await hass.async_add_executor_job(lambda:host.prepare('WA',defaults('WA'),first=True))
            assert slot.read_bytes()==b'synthetic-old-cache'
            assert not (storage/'fuel_prices_au_routine_v1'/'WA').exists()
        finally:await hass.async_stop(force=True)
    with private_fixture_parent() as parent, TemporaryDirectory(prefix='fpa-wa-hold-',dir=parent) as temporary:
        asyncio.run(scenario(temporary))


@contextmanager
def private_fixture_parent():
    """Use the established ephemeral CI parent without changing host ACLs."""
    if os.environ.get('GITHUB_ACTIONS') != 'true':
        yield Path.home()
        return
    helper = Path(__file__).resolve().parents[1] / 'startup04_ci' / 'ci_home.py'
    parent = Path(subprocess.check_output(
        ['sudo', '-n', sys.executable, '-I', '-B', str(helper),
         str(os.getuid()), str(os.getgid())], text=True).strip())
    if (parent.parent != Path('/var/lib') or not parent.name.startswith('fpa-startup04-')
            or parent.is_symlink() or parent.resolve() != parent
            or parent.stat().st_uid != os.getuid()):
        raise RuntimeError('unexpected native fixture parent')
    try:
        yield parent
    finally:
        (parent / 'foreign-owner').rmdir()
        # The runner owns the fixture, but /var/lib is root-owned. Remove only
        # the validated, empty fixture through rmdir, never a recursive delete.
        subprocess.run(['sudo', '-n', 'rmdir', '--', str(parent)], check=True)


def test_native_v2_keeps_bounded_generations_and_restores_exact_accounting():
    with private_fixture_parent() as parent, TemporaryDirectory(prefix='fpa-ed32-',dir=parent) as temporary:
        path=Path(temporary)/'QLD'
        def open_store(**kwargs):
            return routine_storage.Store(path,'QLD','fixture-account','fixture-connection',1000,**kwargs)

        store=open_store(create=True)
        try:
            store.activate_checkpoint()
            for round_number in range(4):
                for cycle in range(8):
                    at=NOW+timedelta(minutes=round_number*8+cycle)
                    reserve=store.reserve('prices',at,timedelta(0))
                    store.handoff(reserve,at)
                    store.response(reserve,200,at)
                    store.complete([reserve],'prices','success',at,at)
                assert store.maintain_checkpoint(at)
            checked=store.state()
            assert checked['events'].tip==128
            assert len(store.charges())==32
            assert len(list(store._journal_path().glob('checkpoint-*.json')))==2
            assert not list(store._journal_path().glob('stage-*'))
        finally:
            store.close()
        reboot=open_store()
        try:
            assert reboot.state()==checked
            assert len(reboot.charges())==32
            head=reboot._journal_path()/HEAD
            raw=head.read_bytes()
            head.write_bytes(raw[:-1])
        finally:
            reboot.close()
        with pytest.raises(ValueError):
            open_store()


def test_post_ready_maintenance_uses_native_ha_executor():
    from homeassistant.core import HomeAssistant
    from custom_components.fuel_prices_atlas.routine_runtime import Host

    async def scenario(root):
        hass=HomeAssistant(str(root))
        host=Host(hass)
        path=root/'QLD'
        store=await hass.async_add_executor_job(
            lambda:routine_storage.Store(path,'QLD','fixture-account','fixture-connection',1000,create=True))
        entry=object()
        host.stores['QLD']=store
        host.owner=entry
        host.running=True
        try:
            await hass.async_add_executor_job(store.activate_checkpoint)
            for sequence in range(32):
                await host.drained_io(store._append,'resume',NOW+timedelta(minutes=sequence))
            await host.drained_io(host.maintain_storage,entry)
            assert host.cached_states['QLD']['events'].tip==32
            host.running=False
            before=(store._journal_path()/HEAD).read_bytes()
            await host.drained_io(host.maintain_storage,entry)
            assert (store._journal_path()/HEAD).read_bytes()==before
        finally:
            await hass.async_add_executor_job(store.close)
            await hass.async_stop(force=True)

    with private_fixture_parent() as parent, TemporaryDirectory(prefix='fpa-ed32-ha-',dir=parent) as temporary:
        asyncio.run(scenario(Path(temporary)))


def test_native_recurring_retirement_preserves_pre_cutover_body():
    with private_fixture_parent() as parent, TemporaryDirectory(prefix='fpa-ed32-body-',dir=parent) as temporary:
        path=Path(temporary)/'NSW'
        store=routine_storage.Store(path,'NSW','fixture-account','fixture-connection',1000,create=True)
        roots=['a'*64,'b'*64,'c'*64]
        def publish(root,index):
            at=NOW+timedelta(minutes=index)
            request=store.reserve('full',at,timedelta(0))
            store.handoff(request,at);store.response(request,200,at)
            cache=dict(type='OneGovCombined.v1',references=[],catalogues={},
                       evidence={'full':{'body_sha256':root}})
            store._append('finish',at,requests=[request],operation='full',outcome='success',
                          next_due=at.isoformat(),hold=None,cache=cache)
            store.io.write_once('body-'+root+'.bin',b'synthetic')
        try:
            publish(roots[0],0);store.activate_checkpoint();store.authorise_body_retirement()
            legacy=list(path.rglob('e-*.json'))
            publish(roots[1],1);publish(roots[2],2)
            assert store.maintain_checkpoint(NOW+timedelta(minutes=3))
            assert (path/('body-'+roots[0]+'.bin')).exists()
            assert not (path/('body-'+roots[1]+'.bin')).exists()
            assert (path/('body-'+roots[2]+'.bin')).exists()
            assert list(path.rglob('e-*.json'))==legacy
            assert len(store.charges())==3
        finally:
            store.close()


def test_native_nt_retirement_preserves_current_pending_and_legacy():
    with private_fixture_parent() as parent, TemporaryDirectory(prefix='fpa-ed32-nt-',dir=parent) as temporary:
        path=Path(temporary)/'NT'
        def open_store(create=False):
            return routine_storage.Store(path,'NT','fixture-account','fixture-connection',1000,create=create)
        store=open_store(True);roots=['a'*64,'b'*64,'c'*64,'d'*64]
        def publish(accepted,pending,index):
            at=NOW+timedelta(minutes=index);request=store.reserve('prices',at,timedelta(0))
            store.handoff(request,at);store.response(request,200,at)
            def docs(indices):return [{'body_sha256':roots[i]} for i in indices]
            cache={'type':'NT.Current.v1','accepted':docs(accepted),'pending':docs(pending)}
            for i in [*accepted,*pending]:
                name='body-'+roots[i]+'.bin'
                if not store.io.exists(name):store.io.write_once(name,b'synthetic')
            store._append('finish',at,requests=[request],operation='prices',outcome='success',
                          next_due=at.isoformat(),hold=None,cache=cache)
        try:
            publish([0],[],0);store.activate_checkpoint();store.authorise_body_retirement()
            publish([0],[1],1);publish([1],[2],2);publish([2],[3],3)
            assert store.maintain_checkpoint(NOW+timedelta(minutes=4))
            assert (path/('body-'+roots[0]+'.bin')).exists()
            assert not (path/('body-'+roots[1]+'.bin')).exists()
            assert all((path/('body-'+roots[i]+'.bin')).exists() for i in (2,3))
            assert len(store.charges())==4
        finally:store.close()
        store=open_store()
        try:
            assert len(store.charges())==4
            assert store.state()['retirement']['queue']==[roots[0]]
        finally:store.close()


def test_native_vic_body_retirement_rejects_corrupt_original():
    from custom_components.fuel_prices_atlas import provider_snapshots as sources
    with private_fixture_parent() as parent, TemporaryDirectory(prefix='fpa-vic-integrity-',dir=parent) as temporary:
        path=Path(temporary)/'VIC'
        store=routine_storage.Store(path,'VIC','fixture-account','fixture-connection',1000,
                                    create=True,auto_fresh=True)
        try:
            root=sources.sha(b'expected synthetic body')
            store.io.write_once('body-'+root+'.bin',b'corrupt synthetic body')
            with pytest.raises(ValueError,match='vic_body_retirement_integrity'):
                store._remove_superseded_body(root)
            assert store.io.read('body-'+root+'.bin')==b'corrupt synthetic body'
            good=b'verified synthetic body';valid=sources.sha(good)
            store.io.write_once('body-'+valid+'.bin',good)
            store._remove_superseded_body(valid)
            assert not store.io.exists('body-'+valid+'.bin')
            store._remove_superseded_body(valid)  # Interrupted unlink can be replayed.
        finally:store.close()


def test_native_vic_fresh_receipts_and_bodies_resume_after_interruption(monkeypatch,record_property):
    from custom_components.fuel_prices_atlas import provider_snapshots as sources, vic_lifecycle
    from custom_components.fuel_prices_atlas.storage_inventory import Inventory
    import json
    with private_fixture_parent() as parent, TemporaryDirectory(prefix='fpa-vic-fresh-',dir=parent) as temporary:
        storage=Path(temporary)/'.storage';storage.mkdir(mode=0o700)
        routine=storage/'fuel_prices_au_routine_v1';routine.mkdir(mode=0o700)
        path=routine/'VIC';old=NOW-timedelta(days=100)
        def inventory():
            scan=Inventory(str(storage))
            try:
                while not scan.step():pass
                return scan.result()
            finally:scan.close()
        def opened(create=False):
            return routine_storage.Store(path,'VIC','fixture-account','fixture-connection',1000,
                                         create=create,auto_fresh=True)
        store=opened(True);roots=[]
        try:
            for i in range(40):
                at=old+timedelta(minutes=i);raw=f'synthetic-price-{i}-'.encode()*2048;root=sources.sha(raw)
                roots.append(root)
                envelope=sources.Envelope('VIC','prices',root,at,at,'trusted_transport').public()
                request=store.reserve('prices',at,timedelta(0))
                store.handoff(request,at);store.response(request,200,at)
                store.io.write_once('body-'+root+'.bin',raw)
                for phase,details in (
                    ('download_completed',{'byte_count':len(raw),'envelope':envelope}),
                    ('body_persisted',{}),
                    ('validation_completed',{'reason_code':'vic_snapshot_accepted','accepted_records':1,'rejected_records':0}),
                    ('publication_completed',{}),
                ):vic_lifecycle.append(store,request,phase,at,details)
                cache={'type':'VIC.Coherent.v1','accepted':[{'body_sha256':root}],'pending':[]}
                diagnostic={'original_retained':True,'retention_verification':'persistent_readback_sha256',
                            'response_envelope':envelope,'reason_code':'vic_snapshot_accepted',
                            'accepted_records':1,'rejected_records':0}
                store._append('finish',at,requests=[request],operation='prices',outcome='success',
                              next_due=at.isoformat(),hold=None,cache=cache,processing_diagnostic=diagnostic)
                if i%7==6:store.maintain_checkpoint(at,identity_sources=frozenset())
            for i in range(32):store._append('resume',old+timedelta(minutes=41,seconds=i))
            before=inventory();assert before['coverage']=='complete'
            assert store.maintain_checkpoint(NOW,identity_sources=frozenset())
            assert len(store.state()['retirement']['receipts'])==8
            original=store._unlink_private_artifact;triggered=[]
            def interrupted(io,name):
                existed=io.exists(name)
                original(io,name)
                if existed and name.startswith('r-') and not triggered:
                    triggered.append(name);raise OSError('synthetic interruption')
            monkeypatch.setattr(store,'_unlink_private_artifact',interrupted)
            with pytest.raises(OSError,match='synthetic interruption'):
                store.maintain_checkpoint(NOW+timedelta(minutes=1),identity_sources=frozenset())
            assert triggered and (path/('body-'+roots[0]+'.bin')).exists()
        finally:store.close()
        store=opened()
        try:
            async def exercise():
                running=True;delays=[];turns=[]
                async def heartbeat():
                    while running:
                        started=time.monotonic();await asyncio.sleep(.002)
                        delays.append(max(0,(time.monotonic()-started-.002)*1000))
                task=asyncio.create_task(heartbeat())
                try:
                    for i in range(12):
                        started=time.monotonic()
                        await asyncio.to_thread(store.maintain_checkpoint,NOW+timedelta(minutes=2+i),
                                                identity_sources=frozenset())
                        turns.append((time.monotonic()-started)*1000)
                        await asyncio.sleep(.001)
                finally:
                    running=False;await task
                return {'turns':len(turns),'max_turn_ms':max(turns),
                        'max_loop_delay_ms':max(delays,default=0),'heartbeats':len(delays)}
            observed=asyncio.run(exercise())
            assert observed['heartbeats']>0
            state=store.state()
            assert not state['retirement']['receipts'] and not state['retirement']['uncertain']
            assert any(not (path/('body-'+root+'.bin')).exists() for root in roots[:8])
            assert (path/('body-'+roots[-1]+'.bin')).exists()
            assert state['archived_usage']['per_operation']['prices']['charged']+len(store.charges())==40
            after=inventory();assert after['coverage']=='complete'
            assert after['files']<before['files']
            assert after['logical_bytes']<before['logical_bytes']
            record_property('fpa_vic_fresh_maintenance_v1',json.dumps({**observed,
                'files_before':before['files'],'files_after':after['files'],
                'bytes_before':before['logical_bytes'],'bytes_after':after['logical_bytes']},
                allow_nan=False,separators=(',',':')))
            phase_root=path.parent/'VIC-lifecycle'
            assert not list(phase_root.glob('r-000000001-*.json'))
            assert not list(phase_root.glob('r-000000001'))
        finally:store.close()


def test_native_batch_comparison_uses_real_private_locks_and_fsync(monkeypatch,record_property):
    """Report measurements, not a hardware-independent timing guarantee."""
    import json,statistics,time
    from homeassistant.core import HomeAssistant
    from custom_components.fuel_prices_atlas.routine_runtime import Host, lock_wait
    from custom_components.fuel_prices_atlas.routine_sequence import CheckpointAnchor
    with private_fixture_parent() as parent, TemporaryDirectory(prefix='fpa-ed32-batch-',dir=parent) as temporary:
        store=routine_storage.Store(Path(temporary)/'NSW','NSW','fixture-account','fixture-connection',1000,create=True)
        try:
            store.activate_checkpoint();store.authorise_body_retirement()
            count=3*(8+16+32+64)+16*32
            roots=[f'{i:064x}' for i in range(14000+count)]
            for root in roots[:count]:store.io.write_once('body-'+root+'.bin',b'x'*1024)
            handle=store._open_journal()
            try:
                anchor,projection,tail,_,head=handle.load()
                state=store._state(tail,base=store._restore_projection(anchor,projection))
                state['legacy_body_roots']=roots[count:]
                state['retirement']={'queue':roots.copy(),'protected':[],'identity':[]}
                handle.checkpoint(CheckpointAnchor(head['tip'],head['digest']),store._checkpoint_projection(state),previous=head)
            finally:handle.close()
            async def compare():
                hass=HomeAssistant(temporary);host=Host(hass);entry=object()
                host.stores['NSW']=store;host.owner=entry;host.running=True;host.clock=lambda:NOW
                removed=0;measurements=[]
                try:
                    for batch in (8,16,32,64):
                        monkeypatch.setattr(routine_storage,'RETIRE_BATCH_LIMIT',batch)
                        durations=[];lags=[]
                        for _ in range(3):
                            # Force successive test turns without changing runtime cadence.
                            host._maintenance_last={}
                            started=time.perf_counter()
                            async def scheduled_pass():
                                # Match the normal timer's HA lock as well as the
                                # executor, store lock, private lock and fsync.
                                async with lock_wait(hass,'routine_async_lock',host.lock):
                                    await host.drained_io(host.maintain_storage,entry)
                            task=asyncio.create_task(scheduled_pass())
                            while not task.done():
                                probe=time.perf_counter();await asyncio.sleep(.01)
                                lags.append(max(0,(time.perf_counter()-probe-.01)*1000))
                            await task;durations.append((time.perf_counter()-started)*1000)
                        removed+=3*batch
                        assert all(not (store.path/('body-'+root+'.bin')).exists() for root in roots[:removed])
                        assert (await host.drained_io(store.state))['legacy_body_roots']==roots[count:]
                        measurements.append(dict(batch=batch,passes=3,unlinked=3*batch,
                            median_ms=statistics.median(durations),max_ms=max(durations),max_loop_delay_ms=max(lags)))
                    monkeypatch.setattr(routine_storage,'RETIRE_BATCH_LIMIT',32)
                    durations=[];lags=[];overall=time.perf_counter()
                    for _ in range(16):
                        # Stress consecutive passes; production cadence is
                        # verified separately and remains five minutes per store.
                        host._maintenance_last={}
                        started=time.perf_counter()
                        async def sustained_pass():
                            async with lock_wait(hass,'routine_async_lock',host.lock):
                                await host.drained_io(host.maintain_storage,entry)
                        task=asyncio.create_task(sustained_pass())
                        while not task.done():
                            probe=time.perf_counter();await asyncio.sleep(.01)
                            lags.append(max(0,(time.perf_counter()-probe-.01)*1000))
                        await task;durations.append((time.perf_counter()-started)*1000)
                    elapsed=(time.perf_counter()-overall)*1000
                    assert all(not (store.path/('body-'+root+'.bin')).exists() for root in roots[:count])
                    assert (await host.drained_io(store.state))['legacy_body_roots']==roots[count:]
                    sustained=dict(batch=32,passes=16,unlinked=512,total_ms=elapsed,
                                   max_ms=max(durations),max_loop_delay_ms=max(lags,default=0))
                    return measurements,sustained
                finally:await hass.async_stop(force=True)
            measurements,sustained=asyncio.run(compare())
            record_property('fpa_storage_batch_v1',json.dumps(measurements,allow_nan=False,separators=(',',':')))
            record_property('fpa_storage_sustained_v1',json.dumps(sustained,allow_nan=False,separators=(',',':')))
        finally:store.close()


def test_native_broad_marker_holds_legacy_through_restart(record_property):
    """A previously authorised broad marker cannot delete during scheduled maintenance."""
    import json,time
    from homeassistant.core import HomeAssistant
    from custom_components.fuel_prices_atlas.routine_runtime import Host,lock_wait
    from custom_components.fuel_prices_atlas.fuelcheck_storage import PrivateDirectory
    with private_fixture_parent() as parent, TemporaryDirectory(prefix='fpa-ed32-held-',dir=parent) as temporary:
        path=Path(temporary)/'NSW'
        store=routine_storage.Store(path,'NSW','fixture-account','fixture-connection',1000,create=True)
        try:
            cache=dict(type='OneGovCombined.v1',references=[],catalogues={},
                evidence={'full':{'body_sha256':'a'*64}},
                outcomes={member+':full':{'status':'accepted'} for member in ('NSW','TAS')})
            def cycle(at):
                request=store.reserve('full',at,timedelta(0))
                store.handoff(request,at);store.response(request,200,at)
                store._append('finish',at,requests=[request],operation='full',outcome='success',
                    next_due=at.isoformat(),hold=None,cache=cache)
            for i in range(12):cycle(NOW-timedelta(days=130-i))
            store.activate_checkpoint();store.authorise_retirement()
            day='2026-12-12';roots=[f'{i:064x}' for i in range(1,33)]
            directory=PrivateDirectory(store.path/day,create=True)
            try:
                for index in range(1,33):directory.write_once('e-%09d.json'%index,b'{}')
            finally:directory.close()
            for root in roots:store.io.write_once('body-'+root+'.bin',b'synthetic')
            handle=store._open_journal()
            try:
                anchor,projection,tail,_,head=handle.load()
                state=store._state(tail,base=store._restore_projection(anchor,projection))
                state['legacy_retirement']={day:[1,32]}
                state['retirement']={'queue':roots,'protected':[],'identity':[]}
                handle.checkpoint(anchor,store._checkpoint_projection(state),previous=head)
            finally:handle.close()
            for i in range(11):cycle(NOW-timedelta(hours=12-i))
            before=store.state();assert len(before['events'])==92
            async def verify():
                nonlocal store
                hass=HomeAssistant(temporary);host=Host(hass);entry=object()
                host.owner=entry;host.running=True;host.clock=lambda:NOW
                started=time.perf_counter();lags=[]
                try:
                    for attempt in range(2):
                        if attempt:
                            store.close()
                            store=routine_storage.Store(path,'NSW','fixture-account','fixture-connection',1000)
                        host.stores['NSW']=store;host._maintenance_last={}
                        async def run_pass():
                            async with lock_wait(hass,'routine_async_lock',host.lock):
                                await host.drained_io(host.maintain_storage,entry)
                        task=asyncio.create_task(run_pass())
                        while not task.done():
                            probe=time.perf_counter();await asyncio.sleep(.01)
                            lags.append(max(0,(time.perf_counter()-probe-.01)*1000))
                        await task
                        assert all((store.path/('body-'+root+'.bin')).exists() for root in roots)
                        assert all((store.path/day/('e-%09d.json'%i)).exists() for i in range(1,33))
                        state=await host.drained_io(store.state)
                        assert state['legacy_retirement']=={day:[1,32]} and state['retirement']['queue']==roots
                        assert len(state['events'])==44 and state['events'].tip==92
                        assert state['cache']==cache
                        preview=await host.drained_io(store.checkpoint_activation_preview)
                        assert preview['legacy_retirement_marker'] and not preview['routine_housekeeping_authorised']
                    return dict(passes=2,event_files=32,body_files=32,unlinked=0,
                                elapsed_ms=(time.perf_counter()-started)*1000,max_loop_delay_ms=max(lags,default=0))
                finally:await hass.async_stop(force=True)
            result=asyncio.run(verify())
            record_property('fpa_broad_marker_hold_v1',json.dumps(result,allow_nan=False,separators=(',',':')))
        finally:store.close()


def test_native_large_protected_queue_reports_whole_pass(record_property):
    """Exercise a large synthetic queue; timings are observations, not limits."""
    import json, time, tracemalloc
    from homeassistant.core import HomeAssistant
    from custom_components.fuel_prices_atlas.routine_runtime import Host, lock_wait
    from custom_components.fuel_prices_atlas.routine_sequence import CheckpointAnchor

    with private_fixture_parent() as parent, TemporaryDirectory(prefix='fpa-ed32-large-',dir=parent) as temporary:
        store=routine_storage.Store(Path(temporary)/'NSW','NSW','fixture-account','fixture-connection',1000,create=True)
        try:
            store.activate_checkpoint();store.authorise_body_retirement()
            count=2*routine_storage.RETIRE_BATCH_LIMIT
            roots=[f'{i:064x}' for i in range(245000+count)]
            for root in roots[:count]:store.io.write_once('body-'+root+'.bin',b'x'*1024)
            handle=store._open_journal()
            try:
                anchor,projection,tail,_,head=handle.load()
                state=store._state(tail,base=store._restore_projection(anchor,projection))
                state['legacy_body_roots']=roots[count:]
                state['retirement']={'queue':roots.copy(),'protected':[],'identity':[]}
                handle.checkpoint(CheckpointAnchor(head['tip'],head['digest']),store._checkpoint_projection(state),previous=head)
                checkpoint_bytes=(store._journal_path()/('checkpoint-%d.json'%handle._read_head()['slot'])).stat().st_size
                assert 30*1024*1024<=checkpoint_bytes<=32*1024*1024
            finally:handle.close()

            async def measure():
                hass=HomeAssistant(temporary);host=Host(hass);entry=object()
                host.stores['NSW']=store;host.owner=entry;host.running=True;host.clock=lambda:NOW
                acquired=asyncio.Event()
                async def scheduled_pass():
                    async with lock_wait(hass,'routine_async_lock',host.lock):
                        acquired.set()
                        await host.drained_io(host.maintain_storage,entry)
                async def competing_lock_user():
                    started=time.perf_counter()
                    async with lock_wait(hass,'routine_async_lock',host.lock):
                        return (time.perf_counter()-started)*1000
                try:
                    results=[]
                    for traced in (True,False):
                        host._maintenance_last={};acquired.clear()
                        if traced:tracemalloc.start()
                        started=time.perf_counter();task=asyncio.create_task(scheduled_pass());lags=[]
                        await acquired.wait()
                        competitor=asyncio.create_task(competing_lock_user())
                        while not task.done():
                            probe=time.perf_counter();await asyncio.sleep(.01)
                            lags.append(max(0,(time.perf_counter()-probe-.01)*1000))
                        await task
                        elapsed=(time.perf_counter()-started)*1000;lock_wait_ms=await competitor
                        result=dict(protected_roots=245000,checkpoint_bytes=checkpoint_bytes,unlinked=32,elapsed_ms=elapsed,
                                    max_loop_delay_ms=max(lags,default=0),lock_wait_ms=lock_wait_ms)
                        if traced:
                            _,peak=tracemalloc.get_traced_memory();result['python_peak_bytes']=peak;tracemalloc.stop()
                        results.append(result)
                    return results
                finally:
                    tracemalloc.stop()
                    await hass.async_stop(force=True)
            result,untraced=asyncio.run(measure())
            assert all(not (store.path/('body-'+root+'.bin')).exists() for root in roots[:count])
            state=store.state()
            assert state['legacy_body_roots']==roots[count:]
            assert state['retirement']['queue']==roots[count:]
            record_property('fpa_storage_large_queue_v2',json.dumps(result,allow_nan=False,separators=(',',':')))
            record_property('fpa_storage_large_queue_untraced_v1',json.dumps(untraced,allow_nan=False,separators=(',',':')))
        finally:store.close()


def test_native_one_time_legacy_events_preserve_accounting_on_head_failure(monkeypatch):
    from custom_components.fuel_prices_atlas.routine_journal import Journal,RETIREMENT
    # Enable the incomplete path only inside this disposable POSIX fixture.
    monkeypatch.setattr(routine_storage,'_LEGACY_EVENT_PROOF_IMPLEMENTED',True)
    with private_fixture_parent() as parent, TemporaryDirectory(prefix='fpa-ed32-once-',dir=parent) as temporary:
        store=routine_storage.Store(Path(temporary)/'NSW','NSW','fixture-account','fixture-connection',1000,create=True)
        try:
            for index in range(9):
                at=NOW+timedelta(minutes=index)
                request=store.reserve('full',at,timedelta(0));store.handoff(request,at);store.response(request,200,at)
                store.complete([request],'full','success',at,at)
            store.activate_checkpoint()
            first=sorted(store.path.rglob('e-*.json'))[0];raw=first.read_bytes()
            first.write_bytes(raw+b'changed')
            with pytest.raises(ValueError,match='routine_legacy_once_event_changed'):
                store.legacy_event_retirement_preview()
            assert len(list(store.path.rglob('e-*.json')))==36
            first.write_bytes(raw)
            review=store.legacy_event_retirement_preview()
            assert (review['remaining_slots'],review['batch_slots'])==(36,32)
            original=Journal._save_head;calls=[]
            def fail_second(handle,record):
                calls.append(True)
                if len(calls)==2:raise OSError('synthetic head failure')
                return original(handle,record)
            with monkeypatch.context() as failed:
                failed.setattr(Journal,'_save_head',fail_second)
                with pytest.raises(OSError,match='synthetic head failure'):
                    store.retire_legacy_events_once(review_token=review['review_token'])
            assert Journal._save_head is original
            assert len(list(store.path.rglob('e-*.json')))==4 and len(store.charges())==9
            with pytest.raises(ValueError,match='routine_legacy_once_intent_pending'):
                store.authorise_retirement()
            assert not (store._journal_path()/RETIREMENT).exists()
            retry=store.legacy_event_retirement_preview();assert retry['retry_intent']
            assert retry['review_token']!=review['review_token']
            assert store.retire_legacy_events_once(review_token=retry['review_token'])['processed_slots']==32
            assert not (store._journal_path()/RETIREMENT).exists()
            store.close()
            store=routine_storage.Store(Path(temporary)/'NSW','NSW','fixture-account','fixture-connection',1000)
            review=store.legacy_event_retirement_preview()
            assert (review['remaining_slots'],review['batch_slots'])==(4,4) and len(store.charges())==9
            assert store.retire_legacy_events_once(review_token=review['review_token'])['processed_slots']==4
            assert not list(store.path.rglob('e-*.json')) and len(store.charges())==9
            assert not (store._journal_path()/RETIREMENT).exists()
        finally:store.close()
        blocked=routine_storage.Store(Path(temporary)/'QLD','QLD','fixture-account','fixture-connection',1000,create=True)
        try:
            name='body-'+'d'*64+'.bin';blocked.io.write_once(name,b'protected-synthetic')
            request=blocked.reserve('prices',NOW,timedelta(0));blocked.handoff(request,NOW);blocked.response(request,200,NOW)
            blocked.complete([request],'prices','success',NOW,NOW);blocked.activate_checkpoint()
            with pytest.raises(ValueError,match='routine_legacy_once_body_classification_required'):
                blocked.legacy_event_retirement_preview()
            assert blocked.io.read(name)==b'protected-synthetic'
            assert len(list(blocked.path.rglob('e-*.json')))==4
        finally:blocked.close()

def test_native_storage_statistics_use_pinned_directory_without_changing_it(monkeypatch):
    from custom_components.fuel_prices_atlas.storage_statistics import measure
    from types import SimpleNamespace
    with private_fixture_parent() as parent, TemporaryDirectory(prefix='fpa-ed32-stats-',dir=parent) as temporary:
        store=routine_storage.Store(Path(temporary)/'NSW','NSW','fixture-account','fixture-connection',1000,create=True)
        try:
            name='body-'+'a'*64+'.bin';store.io.write_once(name,b'synthetic')
            assert store.io.exists(name) and not store.io.exists('absent.json')
            before=set(store.io.names())
            first=measure({'NSW':store})['providers'][0]
            second=measure({'NSW':store})['providers'][0]
            assert first==second
            assert first['coverage']=='complete' and first['files']==1 and first['logical_bytes']==9
            assert isinstance(first['allocated_bytes'],int) and first['allocated_bytes']>=0
            assert set(store.io.names())==before and store.io.read(name)==b'synthetic'
        finally:store.close()
    with private_fixture_parent() as parent, TemporaryDirectory(prefix='fpa-ed32-leaf-',dir=parent) as temporary:
        store=routine_storage.Store(Path(temporary)/'QLD','QLD','fixture-account','fixture-connection',1000,create=True)
        try:
            root='a'*64;name='body-'+root+'.bin'
            envelope=SimpleNamespace(body_sha256=root,public=lambda:{'body_sha256':root})
            document=SimpleNamespace(body=b'synthetic',envelope=envelope)
            monkeypatch.setattr(routine_storage.compliance,'receipt',lambda *args:{})
            monkeypatch.setattr(store.io,'names',lambda:(_ for _ in ()).throw(AssertionError('unexpected directory scan')))
            store._cache([document]);store._cache([document])
            assert store.io.read(name)==b'synthetic'
            document.body=b'changed'
            with pytest.raises(ValueError,match='routine_original_body_conflict'):store._cache([document])
            assert store.io.read(name)==b'synthetic'
            other='b'*64
            (store.path/('body-'+other+'.bin')).symlink_to(store.path/name)
            document.envelope=SimpleNamespace(body_sha256=other,public=lambda:{'body_sha256':other})
            with pytest.raises(ValueError):store._cache([document])
            assert store.io.read(name)==b'synthetic'
        finally:store.close()
    with private_fixture_parent() as parent, TemporaryDirectory(prefix='fpa-ed32-vic-scan-',dir=parent) as temporary:
        replay=Path(temporary)/'VIC-replay';replay.mkdir(mode=0o700)
        assert routine_storage.replay_may_have_caches(replay) is False
        cache=replay/'cache-000000001.json';cache.write_bytes(b'synthetic')
        assert routine_storage.replay_may_have_caches(replay) is True
        alias=Path(temporary)/'replay-alias';alias.symlink_to(replay,target_is_directory=True)
        with pytest.raises((OSError,ValueError)):
            routine_storage.replay_may_have_caches(alias)
        assert cache.read_bytes()==b'synthetic'

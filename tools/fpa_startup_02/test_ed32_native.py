"""Native Linux and Home Assistant executor verification for routine journal v2."""
import asyncio
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

import pytest

from custom_components.fuel_prices_atlas import routine_storage
from custom_components.fuel_prices_atlas.routine_journal import HEAD

pytestmark = pytest.mark.skipif(not sys.platform.startswith('linux'), reason='requires native Linux private storage')
NOW = datetime(2026, 12, 12, tzinfo=UTC)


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

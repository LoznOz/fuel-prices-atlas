"""Rehearse Atlas file replacement in isolated Core processes, with no provider access."""
import argparse
import asyncio
from importlib import import_module, metadata
import json
import logging
from pathlib import Path
import platform
import re
import shutil
import socket
import subprocess
import sys
import tempfile
from types import MappingProxyType
from uuid import uuid4

DOMAIN = "fuel_prices_atlas"


def offline(event, args):
    if event in {"subprocess.Popen", "os.system", "os.exec", "os.posix_spawn", "socket.sendto", "socket.sendmsg"}:
        frame=sys._getframe()
        while frame:
            name=frame.f_locals.get('name') if frame.f_code.co_name=='_findSoname_ldconfig' else None
            if isinstance(name,str) and re.fullmatch(r'[a-zA-Z0-9_.-]{1,80}',name):
                raise RuntimeError(f'Offline lifecycle denies library probe: {name}')
            frame=frame.f_back
        raise RuntimeError(f"Offline lifecycle denies {event}")
    if event in {"socket.getaddrinfo", "socket.gethostbyname", "socket.gethostbyaddr"}:
        if args[0] == "127.0.0.1":
            return
        raise RuntimeError("Offline lifecycle denies external DNS")
    if event in {"socket.connect", "socket.bind"}:
        address = args[-1]
        if not isinstance(address, tuple) or address[0] != "127.0.0.1":
            raise RuntimeError("Offline lifecycle denies non-loopback sockets")


async def core_stage(config, stage, state, port):
    from homeassistant import loader
    from homeassistant.bootstrap import async_from_config_dict
    from homeassistant.config_entries import ConfigSubentry
    from homeassistant.core import HomeAssistant
    from homeassistant.data_entry_flow import FlowResultType
    from homeassistant.helpers import entity_registry, issue_registry
    from homeassistant.setup import async_setup_component

    hass = HomeAssistant(str(config))
    loader.async_setup(hass)
    hass.config.skip_pip = True
    configuration = {"homeassistant": {"latitude": -33.87, "longitude": 151.2,
                                       "time_zone": "Australia/Sydney"},
                     "http": {"server_host": "127.0.0.1", "server_port": port}}
    if stage != "absent":
        configuration[DOMAIN] = {}

    async def flow_for(jurisdiction):
        flows = hass.config_entries.flow
        first = await flows.async_init(DOMAIN, context={"source": "user"})
        assert first["step_id"] == "consumer_country", first["step_id"]
        flow = first["flow_id"]
        step = await flows.async_configure(flow, {"country": "AU"})
        version=json.loads((config/'custom_components'/DOMAIN/'manifest.json').read_bytes())['version']
        assert step["step_id"] == "consumer_jurisdiction", ('unexpected setup step '+str(step.get('step_id'))+
            ' error '+str((step.get('errors') or {}).get('base','none'))+' version '+version)
        return flow, await flows.async_configure(flow, {"jurisdiction": jurisdiction})

    try:
        assert await async_from_config_dict(configuration, hass) is hass
        if stage != "absent" and DOMAIN not in hass.config.components:
            assert await async_setup_component(hass, DOMAIN, configuration)
        await hass.async_start()
        await hass.async_block_till_done()
        registry = entity_registry.async_get(hass)

        def entities():
            return sorted([entry.entity_id, entry.unique_id] for entry in registry.entities.values()
                          if entry.platform == DOMAIN)

        if stage == "absent":
            assert DOMAIN not in hass.config.components
            assert not hass.config_entries.async_entries(DOMAIN) and not entities()
            print("PASS restart after component removal")
            return

        loaded = await hass.async_add_import_executor_job(import_module, f"custom_components.{DOMAIN}")
        assert Path(loaded.__file__).is_relative_to(config)
        assert issue_registry.async_get(hass).async_get_issue(DOMAIN, "local_storage") is None
        flows = hass.config_entries.flow

        if stage == "install":
            assert not hass.config_entries.async_entries(DOMAIN)
            # Generate disposable values in this isolated Core process.
            access_fixture = {
                "client_id": uuid4().hex,
                "client_secret": uuid4().hex,
            }
            if config.name == 'candidate-config':
                # Current native setup selects coverage first and carries an
                # authenticated synthetic administrator across provider save.
                from homeassistant.auth.models import GROUP_ID_ADMIN
                from homeassistant.helpers.http import current_request
                user=await hass.auth.async_create_user('Synthetic rehearsal owner',
                    group_ids=[GROUP_ID_ADMIN],local_only=True)
                request_token=current_request.set({'hass_user':user})
                try:
                    first=await flows.async_init(DOMAIN,context={'source':'user'})
                    assert first['step_id']=='consumer_country'
                    flow=first['flow_id']
                    step=await flows.async_configure(flow,{'country':'AU','jurisdictions':['NSW']})
                    assert step['step_id']=='credentials',step.get('step_id')
                    keys={str(getattr(k,'schema',k)) for k in step['data_schema'].schema}
                    if 'initial_source_use' in keys:access_fixture['initial_source_use']=True
                    step=await flows.async_configure(flow,access_fixture)
                    assert step['type']==FlowResultType.CREATE_ENTRY,step.get('reason')
                    assert step.get('next_flow'),'provider save did not return the owner flow'
                    flow=step['next_flow'][1]
                    step=await flows.async_configure(flow,{'fuel_type':'u91','search_radius_km':17})
                    assert step['type']==FlowResultType.CREATE_ENTRY,step.get('step_id')
                finally:
                    current_request.reset(request_token)
            else:
                flow, step = await flow_for("NSW")
                assert "consumer_connect" in step["menu_options"]
                step = await flows.async_configure(flow, {"next_step_id": "consumer_connect"})
                assert step["step_id"] == "credentials"
                step = await flows.async_configure(flow, access_fixture)
                assert step["type"] == FlowResultType.CREATE_ENTRY
                flow, step = await flow_for("NSW")
                assert step["step_id"] == "consumer_access_ready"
                step = await flows.async_configure(flow, {})
                assert step["step_id"] == "consumer_defaults"
                step = await flows.async_configure(flow, {"fuel_type": "u91", "search_radius_km": 17})
                assert step["type"] == FlowResultType.CREATE_ENTRY
            place = {"schema_version": 1, "resource_id": "d" * 32, "name": "Synthetic saved location",
                     "latitude": -34.4, "longitude": 150.2, "radius_km": 12, "emit_status": False}
            hass.config_entries.async_add_subentry(
                step["result"], ConfigSubentry(data=MappingProxyType(place), subentry_type="saved_location",
                                               title=place["name"], unique_id=place["resource_id"])
            )
            await hass.async_block_till_done()

        entries = hass.config_entries.async_entries(DOMAIN)
        assert sorted(entry.data["kind"] for entry in entries) == ["owner", "provider"]
        assert all(entry.state.name == "LOADED" for entry in entries)
        install = hass.data[loaded.routine_runtime.KEY]
        assert not install.clients and not install.stores and not install.options("NSW")["enabled"]
        assert entities()
        from aiohttp.test_utils import make_mocked_request
        router = hass.http.app.router
        for name in ("fuelcheck_review", "settings_backup", "request_safety"):
            match = await router.resolve(make_mocked_request("POST", f"/api/{DOMAIN}/{name}", app=hass.http.app))
            assert match.http_exception is None, name

        import hashlib
        def fingerprint(value):
            return hashlib.sha256(json.dumps(value, sort_keys=True, default=dict).encode()).hexdigest()

        current = {"entries": sorted([entry.entry_id, entry.unique_id, fingerprint(dict(entry.data)),
                                     fingerprint(dict(entry.options))] for entry in entries),
                   "entities": entities(),
                   "saved_locations": sorted([item.subentry_id, fingerprint(dict(item.data))]
                                             for entry in entries for item in entry.subentries.values()
                                             if item.subentry_type == "saved_location")}
        assert len(current["saved_locations"]) == 1
        if stage == "install":
            state.write_text(json.dumps(current), encoding="utf-8")
        else:
            previous=json.loads(state.read_text(encoding="utf-8"))
            assert previous['entries']==current['entries'],stage
            assert previous['saved_locations']==current['saved_locations'],stage
            expected=[]
            mapping=[]
            for entity_id,unique_id in previous['entities']:
                parts=unique_id.split(':')
                renamed=entity_id
                if len(parts)==4 and parts[0] in ('fpa-provider','fpa-fuelcheck-family') and parts[2:]==['cache','v1']:
                    renamed='sensor.fpa_'+parts[1].lower()+'_status'
                expected.append([renamed,unique_id])
                mapping.append(dict(old=entity_id,new=renamed,unique_id=unique_id))
            assert sorted(expected)==current['entities'],(stage,expected,current['entities'])
            state.with_name('entity-mapping.json').write_text(json.dumps(mapping,indent=2),encoding='utf-8')

        installed = json.loads((config / "custom_components" / DOMAIN / "manifest.json").read_bytes())
        if stage == "remove-entries":
            for entry in sorted(entries, key=lambda value: value.data["kind"] != "owner"):
                await hass.config_entries.async_remove(entry.entry_id)
            await hass.async_block_till_done()
            assert not hass.config_entries.async_entries(DOMAIN) and not entities()
        from homeassistant.const import __version__ as core_version
        print(f"PASS {stage}: Core {core_version}, component {installed['version']}, "
              f"{len(current['entries'])} entries, {len(current['entities'])} entity identities and saved location")
    finally:
        await hass.async_stop()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", type=Path)
    parser.add_argument("--candidate", type=Path)
    parser.add_argument("--scratch-parent", type=Path)
    parser.add_argument("--child", nargs=5, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if sys.flags.optimize:
        parser.error("assertions must be active")
    if args.child:
        config, stage, state, port, token = args.child
        config, state = Path(config), Path(state)
        root = config.parent
        if (not root.name.startswith("marketplace-") or config.name not in {"config", "candidate-config"}
                or config.resolve(strict=True) != config or state.parent != root
                or (root / ".rehearsal-id").read_text(encoding="ascii") != token):
            parser.error("child requires the scratch allocation from this rehearsal")
        logging.basicConfig(level=logging.WARNING)
        # Cache lazy processor metadata before the hook blocks local subprocesses.
        platform.uname().processor
        if sys.platform=='linux':
            # Resolve common Core system libraries through the standard loader
            # before the guard; later lookups use the same cached results.
            import ctypes.util
            find_library=ctypes.util.find_library
            libraries={name:find_library(name) for name in
                ('c','turbojpeg','jpeg','ssl','crypto','z','avcodec','avformat','avutil')}
            if not libraries['c']:raise RuntimeError('Unable to establish libc location')
            ctypes.util.find_library=lambda name:libraries[name] if name in libraries else find_library(name)
        sys.path.insert(0, str(config))
        sys.addaudithook(offline)
        try:
            socket.getaddrinfo("fpa-offline.invalid", 443)
        except RuntimeError:
            pass
        else:
            raise RuntimeError("DNS guard unavailable")
        asyncio.run(core_stage(config, stage, state, int(port)))
        return
    if not all((args.baseline, args.candidate, args.scratch_parent)):
        parser.error("baseline, candidate and an existing disposable scratch parent are required")
    with tempfile.TemporaryDirectory(prefix="marketplace-", dir=args.scratch_parent) as tmp:
        root = Path(tmp).resolve()
        token = uuid4().hex
        (root / ".rehearsal-id").write_text(token, encoding="ascii")
        config = root / "config"
        component = config / "custom_components" / DOMAIN
        component.parent.mkdir(parents=True)
        state = root / "identities.json"

        def run(stage):
            with socket.socket() as listener:
                listener.bind(("127.0.0.1", 0))
                port = listener.getsockname()[1]
            subprocess.run([sys.executable, "-B", str(Path(__file__).resolve()), "--child",
                            str(config), stage, str(state), str(port), token], check=True, timeout=120)

        def copy(source):
            shutil.copytree(source, component, ignore=shutil.ignore_patterns("__pycache__"))

        copy(args.baseline)
        run("install")
        component.rename(root / "original-component")
        copy(args.candidate)
        # Exercise the selected candidate's actual version and bytes. Rewriting
        # the manifest here would turn this into a different installation.
        assert (component / "manifest.json").read_bytes() == (args.candidate / "manifest.json").read_bytes()
        run("update-restart")
        run("restart")
        component.rename(root / "updated-component")
        (root / "original-component").rename(component)
        run("rollback-restart")
        run("remove-entries")
        component.rename(root / "uninstalled-component")
        run("absent")
        config = root / "candidate-config"
        component = config / "custom_components" / DOMAIN
        component.parent.mkdir(parents=True)
        state = root / "candidate-identities.json"
        copy(args.candidate)
        run("install")


if __name__ == "__main__":
    main()

"""Extend the Dev65 disposable Core harness with the native FuelWatch flow."""

from pathlib import Path
import linecache
import sys


def main():
    harness = Path(sys.argv.pop(1)).resolve()
    sys.path.insert(0, str(harness.parent))
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "fpa_vic_station_drift"))
    source = harness.read_text(encoding="utf-8")
    count = '+ ["provider"] * 3'
    assert source.count(count) == 1
    source = source.replace(count, '+ ["provider"] * 4')
    insert = '            if not credential_only:\n'
    assert source.count(insert) == 1
    source = source.replace(insert, """            wa = await provider_entry(hass, "WA", {})
            assert wa.state.name == "LOADED"
            owner = await hass.auth.async_create_user("Synthetic WA owner")
            assert owner.is_owner
            opts = config_entries.options
            dormant_baseline = manifest["version"].endswith("+identity3")
            if manifest["version"].endswith(("+wa4", "+uxwa1", "+owner1", "+review1", "+ownerfinal1", "+nt1", "+nt2")):
                disallowed = await opts.async_init(wa.entry_id)
                disallowed = await opts.async_configure(disallowed["flow_id"], {"next_step_id":"routine_updates"})
                disallowed = await opts.async_configure(disallowed["flow_id"],
                    {"enabled":True,"resume_after_review":False,"rolling_limit":700})
                if manifest["version"].endswith(("+uxwa1", "+owner1", "+review1", "+ownerfinal1", "+nt1", "+nt2")):
                    assert disallowed["step_id"] == "wa_use"
                    assert wa.options.get("wa_explicit_activation_v1") is not True
                    if manifest["version"].endswith("+ownerfinal1"):
                        copy = disallowed["description_placeholders"]
                        assert "personal, non-commercial" in copy["personal_use"]
                        assert "Government of Western Australia" in copy["attribution"]
                        assert copy["terms_url"].startswith("https://www.wa.gov.au/")
                        assert not hass.data[package.routine_runtime.KEY].clients
                    if any(v in manifest["version"] for v in (".dev70+", ".dev72+")):
                        copy = disallowed["description_placeholders"]
                        assert copy["personal_use"] == "You may only use WA FuelWatch for personal, non-commercial purposes in your own Home Assistant installation."
                        assert copy["attribution"] == "You agree to acknowledge data sourced from FuelWatch, Government of Western Australia and to keep the source link with the data - as FPA does."
                        checkpoint("WA native form supplies the reviewed conditions")
                    review = await opts.async_configure(disallowed["flow_id"], {"acknowledge": True})
                    assert review["step_id"] == "wa_dormant"
                    assert not wa.options.get("routine_updates", {}).get("enabled")
                    fields = {item.schema:item.default() for item in review["data_schema"].schema}
                    assert fields["enabled"] is True and fields["rolling_limit"] == 700
                    opts.async_abort(review["flow_id"])
                else:
                    assert disallowed["errors"]["base"] == "wa_enable_confirmation_required"
                checkpoint("WA enable blocked without confirmation")
            menu = await opts.async_init(wa.entry_id)
            form = await opts.async_configure(menu["flow_id"], {"next_step_id": "provider_details"})
            if dormant_baseline:
                assert form["step_id"] == "provider_details"
                opts.async_abort(form["flow_id"])
                checkpoint("Dev65 dormant WA connection loaded")
            else:
                assert form["step_id"] == "wa_use"
                rejected = await opts.async_configure(form["flow_id"], {"acknowledge": False})
                assert rejected["errors"]["base"] == "provider_use_confirmation_required"
                accepted = await opts.async_configure(form["flow_id"], {"acknowledge": True})
                assert accepted["type"] == FlowResultType.CREATE_ENTRY
                checkpoint("WA native confirmation decline and save")
            if "review-drafts" in sys.argv[6:]:
                from importlib import import_module
                policy = import_module(f"custom_components.{domain}.routine_policy")
                for provider in ("QLD", "VIC"):
                    definition = policy.POLICIES[provider]
                    entry = next(e for e in config_entries.async_entries(domain)
                                 if e.data.get("service") == definition["service"])
                    flow = await opts.async_init(entry.entry_id)
                    flow = await opts.async_configure(flow["flow_id"], {"next_step_id":"routine_updates"})
                    draft = {k:v for k,v in policy.defaults(provider).items() if k != "version"}
                    draft.update(enabled=True, rolling_limit=32, resume_after_review=False)
                    review = await opts.async_configure(flow["flow_id"], draft)
                    assert review["step_id"] == "provider_use", (provider, review.get("errors"))
                    copy = review["description_placeholders"]
                    assert all(copy[key] for key in ("provider", "conditions", "licence_url"))
                    rejected = await opts.async_configure(review["flow_id"], {"acknowledge":False})
                    assert rejected["errors"]["base"] == "provider_use_confirmation_required"
                    resumed = await opts.async_configure(review["flow_id"], {"acknowledge":True})
                    assert resumed["step_id"] == "routine_updates", (provider, resumed.get("errors"))
                    fields = {item.schema:item.default() for item in resumed["data_schema"].schema}
                    assert fields["enabled"] is True and fields["rolling_limit"] == 32
                    assert not entry.options.get("routine_updates", {}).get("enabled")
                    opts.async_abort(resumed["flow_id"])
                    checkpoint("Provider confirmation resumes uncommitted update draft", provider)
""" + insert)
    if "nt-native" in sys.argv[6:]:
        count = '+ ["provider"] * 4'
        assert source.count(count) == 1
        source = source.replace(count, '+ ["provider"] * 5')
        source = source.replace(insert, """            nt = await provider_entry(hass, "NT", {"username":"synthetic-nt-user","password":"synthetic-nt-password"})
            assert nt.state.name == "LOADED"
            assert nt.data["service"] == "myfuel_nt"
            assert not nt.options.get("routine_updates", {}).get("enabled")
            nt_host = hass.data[package.routine_runtime.KEY]
            def reject_transport(_):
                raise AssertionError("unexpected provider transport")
            nt_host.session_factory = reject_transport
            assert not nt_host.enabled("NT")
            menu = await opts.async_init(nt.entry_id)
            form = await opts.async_configure(menu["flow_id"], {"next_step_id":"routine_updates"})
            values = {"enabled":True,"price_minutes":720,"catalogue_hours":168,"rolling_limit":35,"resume_after_review":False}
            review = await opts.async_configure(form["flow_id"], values)
            assert review["step_id"] == "provider_use", review.get("errors")
            form = await opts.async_configure(review["flow_id"], {"acknowledge":True})
            assert form["step_id"] == "routine_updates"
            assert "NT" not in nt_host.stores and not nt.options.get("routine_updates", {}).get("enabled")
            accepted = await opts.async_configure(form["flow_id"], {**values,"enabled":False})
            assert accepted["type"] == FlowResultType.CREATE_ENTRY, accepted.get("errors")
            await hass.async_block_till_done()
            assert await config_entries.async_reload(nt.entry_id)
            assert nt.state.name == "LOADED" and not nt_host.enabled("NT")
            assert nt_host.cached_states["NT"]["events"] == []
            checkpoint("NT masked credential flow, distinct approval and offline reload")
""" + insert)
    insert = '        checkpoint("Loaded entry IDs", sorted(e.entry_id for e in entries))\n'
    assert source.count(insert) == 1
    source = source.replace(insert, insert + """        wa = next(e for e in entries if e.data.get("service") == "wa_fuelwatch")
        from importlib import import_module
        reviews = import_module(f"custom_components.{domain}.provider_options")
        receipt_store = reviews.receipt_store(hass, wa)
        receipt = await receipt_store.async_load()
        if receipt is None and "wa-seed-on-upgrade" in sys.argv[6:]:
            assert not hass.data[package.routine_runtime.KEY].clients
            opts = config_entries.options
            menu = await opts.async_init(wa.entry_id)
            form = await opts.async_configure(menu["flow_id"], {"next_step_id": "provider_details"})
            assert form["step_id"] == "wa_use"
            accepted = await opts.async_configure(form["flow_id"], {"acknowledge": True})
            assert accepted["type"] == FlowResultType.CREATE_ENTRY
            assert not wa.options.get("routine_updates", {}).get("enabled")
            receipt = await receipt_store.async_load()
            checkpoint("Dev65 WA connection confirmed after upgrade with updates off")
        if receipt is not None:
            assert receipt["connection_id"] == wa.data["connection_id"]
        if manifest["version"].endswith(("+wa2", "+wa3", "+wa4", "+uxwa1", "+owner1", "+review1", "+ownerfinal1", "+nt1", "+nt2")):
            support = import_module(f"custom_components.{domain}.wa_support")
            assert receipt is not None
            assert support.review_status(hass) == "personal_use_confirmed"
            assert await config_entries.async_reload(wa.entry_id)
            assert support.review_status(hass) == "personal_use_confirmed"
            checkpoint("WA confirmation restored after native reload")
        elif receipt is not None:
            checkpoint("Older package retained the WA confirmation receipt")
        else:
            checkpoint("Dormant WA baseline has no confirmation receipt")
""")
    insert = '        assert not host.clients and not host.stores\n'
    assert source.count(insert) == 1
    source = source.replace(insert, """        assert not host.clients and not (set(host.stores) - {"WA", *({"NT"} if "nt-native" in sys.argv[6:] else set())})
        if "retained-journals" in sys.argv[6:]:
            from datetime import UTC, datetime
            from hashlib import sha256
            routine = import_module(f"custom_components.{domain}.routine_storage")
            storage = import_module(f"custom_components.{domain}.fuelcheck_storage")

            def check_journals():
                root = Path(hass.config.path(".storage", "fuel_prices_au_routine_v1"))
                storage.PrivateDirectory(root, create=stage == "new").close()
                created = datetime(2026, 11, 19, tzinfo=UTC)
                evidence = {}
                for provider, operation in (("NSW", "full"), ("QLD", "prices"), ("VIC", "prices")):
                    entry = host.entry(provider)
                    assert not host.enabled(provider)
                    path = root / provider
                    journal = routine.Store(path, provider, entry.data["account_id"],
                                            entry.data["connection_id"], host.options(provider)["rolling_limit"],
                                            create=stage == "new",
                                            seed=[(operation, created)] if stage == "new" else None)
                    try:
                        assert journal.charges() == [(operation, created)]
                    finally:
                        journal.close()
                    evidence[provider] = {p.name: sha256(p.read_bytes()).hexdigest()
                                          for p in path.iterdir() if p.is_file() and not p.name.endswith(".lock")}
                return evidence

            checkpoint("Retained NSW/ACT/TAS, QLD and VIC journal fingerprints",
                       await hass.async_add_executor_job(check_journals))
        if "wa-operational" in sys.argv[6:] and manifest["version"].endswith(("+wa4", "+uxwa1", "+owner1", "+review1", "+ownerfinal1", "+nt1", "+nt2")):
            from contextlib import asynccontextmanager
            from datetime import UTC, datetime
            from types import SimpleNamespace
            from yarl import URL
            requests = []
            sample = (b'<rss><channel><title>FuelWatch supplied selection</title><item>'
                      b'<trading-name>Synthetic Broome</trading-name><price>179.9</price>'
                      b'<address>1 Sample street</address><location>Broome</location>'
                      b'<latitude>-17.96</latitude><longitude>122.24</longitude>'
                      b'<date>2026-11-22</date></item></channel></rss>')

            @asynccontextmanager
            async def get(url, *, params, middlewares, allow_redirects, **kwargs):
                assert url == "https://www.fuelwatch.wa.gov.au/fuelwatch/fuelWatchRSS"
                assert params == {"Product": "4", "Day": "today"} and not allow_redirects
                async def content(_size):
                    yield sample
                async def send(_request):
                    requests.append(params)
                    return SimpleNamespace(status=200, headers={"Content-Type":"application/rss+xml"},
                                           content=SimpleNamespace(iter_chunked=content))
                middleware, = middlewares
                yield await middleware(SimpleNamespace(url=URL(url)), send)

            host.session_factory = lambda provider: SimpleNamespace(get=get)
            host.clock = lambda: datetime(2026, 11, 22, 7, tzinfo=UTC)
            if stage == "new" or "wa-seed-on-upgrade" in sys.argv[6:]:
                async def toggle(enabled):
                    menu = await config_entries.options.async_init(wa.entry_id)
                    form = await config_entries.options.async_configure(menu["flow_id"], {"next_step_id":"routine_updates"})
                    result = await config_entries.options.async_configure(form["flow_id"],
                        {"enabled":enabled,"resume_after_review":False,"rolling_limit":700})
                    assert result["type"] == FlowResultType.CREATE_ENTRY, result.get("errors")
                    await hass.async_block_till_done()
                assert not host.enabled("WA")
                await toggle(True)
                assert host.enabled("WA")
                await host.tick()
                assert len(requests) == 1 and len(host.stores["WA"].charges()) == 1
                assert host.snapshots["WA"].rows[0].station_name == "Synthetic Broome"
                await toggle(False)
                await host.tick()
                assert not host.enabled("WA") and len(requests) == 1
                checkpoint("WA explicit activation, synthetic publication and updates off")
            else:
                assert not host.enabled("WA")
                assert host.snapshots["WA"].rows[0].station_name == "Synthetic Broome"
                assert len(host.stores["WA"].charges()) == 1
                await host.tick()
                assert not requests
                checkpoint("WA retained publication and accounting restored with updates off")
""")
    name = str(harness) + " [FuelWatch fixture]"
    linecache.cache[name] = (len(source), None, source.splitlines(keepends=True), name)
    exec(compile(source, name, "exec"), {"__name__": "__main__", "__file__": str(harness)})


if __name__ == "__main__":
    main()

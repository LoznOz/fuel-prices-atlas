"""Offline backup contract and real disposable HA config/store verification."""
from copy import deepcopy
from datetime import UTC, datetime
import json
from types import MappingProxyType, SimpleNamespace

from aiohttp import web
from homeassistant.config_entries import ConfigEntries, ConfigEntry, ConfigSubentry
from homeassistant.core import HomeAssistant
from yarl import URL
import pytest

from custom_components.fuel_prices_atlas import monitor_model, routine_policy, settings_backup, settings_restore
from custom_components.fuel_prices_atlas.monitoring import KEY, PriceMonitors
from custom_components.fuel_prices_atlas.settings_backup_view import SettingsBackup

PLACE = {"schema_version": 1, "resource_id": "a" * 32, "name": "Synthetic cabin",
         "latitude": -36.12, "longitude": 146.78, "radius_km": 30, "emit_status": True}
FAVOURITE = {"id": "kept-favourite", "name": "Synthetic Fuel",
             "identity": ["NSW", "NSW", "station-1", "U91", "u91"], "retention_days": 90}
MONITOR = {"id": "fixed-cabin", "name": "Cabin", "origin": "saved:" + PLACE["resource_id"],
           "fuel": "u91", "radius": 23}
EXTREMA = {"fuel": "u91", "jurisdiction": "NSW", "sensors": True}
HELP = {page: False for page in sorted(settings_backup.HELP_PAGES)}
BROWSER = {"navigation": "waze", "appearance": {"fuel": "#447733"}, "section_colours": {"stats": "#227755"},
           "help": {**HELP, "stats": True}, "saved_search": {"origin": "saved:" + PLACE["resource_id"],
                                                         "fuel": "u91", "radius": 15, "rank": "cheapest"}}
DEFAULT_BROWSER = {"navigation": "google", "appearance": {}, "section_colours": {}, "help": HELP, "saved_search": None}
OWNER = {"default_radius_km": 12, "fuel_display_names": {"u91": "Everyday unleaded"},
         "consumer": {"country": "AU", "initial_jurisdiction": "NSW", "jurisdictions": ["NSW", "ACT"],
                      "fuel_type": "u91", "search_radius_km": 42}}
SECRET = "SYNTHETIC-CREDENTIAL-MUST-NEVER-EXPORT"


def document():
    return deepcopy({"format": "fpa.settings", "version": 1, "saved_places": [PLACE],
                     "favourites": [FAVOURITE], "area_monitors": [MONITOR], "extrema": EXTREMA,
                     "provider_options": {"NSW": {"price_minutes": 180, "catalogue_hours": 240}},
                     "owner_settings": OWNER, "browser": BROWSER})


def test_yaml_version_round_trip():
    assert settings_backup.loads(settings_backup.dumps(document())) == document()


@pytest.mark.parametrize("text", [
    "", "{ [", "format: fpa.settings\nformat: another", "format: &data fpa.settings\nversion: *data",
    "format: !!python/object/apply:os.system [echo]", "format: fpa.settings\nversion: 2",
    "format: fpa.settings\nversion: true", "format: fpa.settings\nversion: 1",
    " " * 65537, "[" * 14 + "]" * 14, "---\n{}\n---\n{}",
], ids=["empty", "syntax", "duplicate", "alias", "unsafe-tag", "version", "bool-version",
        "incomplete", "size", "depth", "multiple-documents"])
def test_reject_untrusted_documents(text):
    with pytest.raises(settings_backup.BackupError):
        settings_backup.loads(text)


@pytest.mark.parametrize(("key", "bad"), [
    ("saved_places", [dict(PLACE, latitude=91)]),
    ("saved_places", [PLACE, PLACE]),
    ("favourites", [FAVOURITE, dict(FAVOURITE, id="another")]),
    ("browser", dict(BROWSER, token=SECRET)),
    ("provider_options", {"NSW": {"enabled": True, "price_minutes": 120, "catalogue_hours": 168}}),
])
def test_reject_invalid_or_sensitive_fields(key, bad):
    with pytest.raises(settings_backup.BackupError):
        settings_backup.validate({**document(), key: bad})


def test_preview_conflicting_favourite_and_missing_dependencies():
    current = {**document(), "saved_places": [], "area_monitors": [], "provider_options": {},
               "favourites": [dict(FAVOURITE, id="from-other-install")]}
    incoming = {**document(), "saved_places": []}
    untouched = deepcopy(current)
    _, report = settings_backup.plan(current, incoming)
    assert not report["can_apply"] and current == untouched
    assert {change["category"] for change in report["changes"] if change["action"] == "conflict"} == {
        "favourites", "area_monitors", "provider_options", "browser"
    }


def entry(kind, entry_id, data, options=None):
    return ConfigEntry(data={"kind": kind, "schema_version": 1, **data}, options=options or {},
                       domain="fuel_prices_atlas", title="Disposable " + kind, source="user",
                       entry_id=entry_id, unique_id=entry_id, version=1, minor_version=1,
                       discovery_keys=MappingProxyType({}), subentries_data=None)


async def open_instance(path, *, seed=False, source=False):
    path.mkdir(exist_ok=True)
    hass = HomeAssistant(str(path))
    hass.config_entries = ConfigEntries(hass, {})
    await hass.config_entries.async_initialize()
    if seed:
        hass.config.latitude, hass.config.longitude = 20.0, 30.0
        owner_options = {}
        if source:
            owner_options = {"radius_km": 12, "fuel_display_names": OWNER["fuel_display_names"],
                             "consumer_preferences": {"schema_version": 1, **OWNER["consumer"],
                                                      "home": {"latitude": -85, "longitude": 150, "origin": "manual"}}}
        owner = entry("owner", "owner", {"resource_id": ("c" if source else "d") * 32}, owner_options)
        options = routine_policy.defaults("NSW")
        if source:
            options.update(document()["provider_options"]["NSW"])
        provider = entry("provider", "nsw", {"service": "fuelcheck_onegov",
                         "connection_id": "b" * 32, "account_id": "SYNTHETIC-ACCOUNT",
                         "credentials": {"client_secret": SECRET}}, {routine_policy.OPTION: options})
        for item in (owner, provider):
            hass.config_entries._entries[item.entry_id] = item
        if source:
            hass.config_entries.async_add_subentry(owner, ConfigSubentry(
                data=MappingProxyType(PLACE), subentry_type="saved_location",
                title=PLACE["name"], unique_id=PLACE["resource_id"]))
        await hass.config_entries._store.async_save(hass.config_entries._data_to_save())
    else:
        await settings_restore.recover(hass)
        owner = hass.config_entries.async_get_entry("owner")
    monitor = PriceMonitors(hass, owner, "disposable-user")
    if seed:
        config = monitor_model.empty()
        if source:
            config.update(monitors=[MONITOR], favourites=[FAVOURITE], statistics=EXTREMA)
        await monitor.persist(config)
    monitor.config = await monitor.store().async_load()
    # Keep the test focused on native stores, with no scheduled cache/acquisition work.
    monitor.async_queue_refresh = lambda: None
    hass.data[KEY] = monitor
    return hass, monitor


class Request:
    url = URL("http://disposable.invalid/api/fuel_prices_atlas/settings_backup")
    content_type = "application/json"
    headers = {}

    def __init__(self, hass, body, *, admin=True):
        self.app = {"hass": hass}
        self.payload = body
        self.content_length = len(json.dumps(body).encode())
        self.user = SimpleNamespace(is_admin=admin, is_active=True)

    async def json(self):
        return self.payload

    def get(self, key):
        return self.user if key == "hass_user" else None


async def call(hass, operation, browser=DEFAULT_BROWSER, **kwargs):
    response = await SettingsBackup().post(Request(hass, {"operation": operation, "browser": browser, **kwargs}))
    return response.status, json.loads(response.text)


@pytest.mark.parametrize('operation', ['export', 'preview', 'apply'])
async def test_backup_operations_reject_non_administrator_before_processing(operation):
    # No HA instance is needed: authorisation must precede payload processing
    # and access to either the server configuration or the restore journal.
    with pytest.raises(web.HTTPForbidden):
        await SettingsBackup().post(Request(None, {'operation': operation}, admin=False))


async def portable_yaml(path):
    source, monitor = await open_instance(path, seed=True, source=True)
    try:
        monitor.config["history"] = {"kept-favourite": [{"price": "DO-NOT-EXPORT-HISTORY"}]}
        code, result = await call(source, "export", BROWSER)
        assert code == 200
        text = result["yaml"]
        assert SECRET not in text and "SYNTHETIC-ACCOUNT" not in text and "DO-NOT-EXPORT-HISTORY" not in text
        assert "rolling_limit" not in text and "enabled" not in text and "connection_id" not in text
        assert settings_backup.loads(text) == document()
        assert "latitude: -85" not in text
        return text
    finally:
        await source.async_stop()


async def test_admin_round_trip_repeat_restore_and_restart(tmp_path):
    text = await portable_yaml(tmp_path / "source")
    path = tmp_path / "destination"
    target, monitor = await open_instance(path, seed=True)
    try:
        assert not monitor.entry.subentries
        with pytest.raises(web.HTTPForbidden):
            await SettingsBackup().post(Request(target, {"operation": "export", "browser": BROWSER}, admin=False))
        # A local existing Favourite retains independent valid price history.
        monitor.config["favourites"] = [dict(FAVOURITE, retention_days=28)]
        history = {"kept-favourite": [{"at": datetime.now(UTC).isoformat(), "price": "1.719",
                   "source_time": None, "temporal_class": "current", "kind": "price"}]}
        monitor.config["history"] = history
        await monitor.persist(monitor.config)
        code, preview = await call(target, "preview", yaml=text)
        assert code == 200 and preview["can_apply"]
        assert {r["action"] for r in preview["changes"]} == {"add", "replace"}
        code, _ = await call(target, "apply", yaml=text, fingerprint="not-reviewed")
        assert code == 400 and not monitor.entry.subentries
        code, result = await call(target, "apply", yaml=text, fingerprint=preview["fingerprint"])
        assert code == 200 and result["browser"] == BROWSER
        assert monitor.config["history"] == history
        revision = monitor.config["revision"]
        code, preview = await call(target, "preview", BROWSER, yaml=text)
        assert code == 200 and preview["changes"] == []
        code, _ = await call(target, "apply", BROWSER, yaml=text, fingerprint=preview["fingerprint"])
        assert code == 200 and monitor.config["revision"] == revision
    finally:
        await target.async_stop()
    reopened, monitor = await open_instance(path)
    try:
        config = settings_restore.snapshot(reopened, monitor, BROWSER)
        assert config["saved_places"] == [PLACE] and monitor.config["history"] == history
        assert MONITOR in config["area_monitors"] and config["extrema"] == EXTREMA
        assert config["favourites"] == [FAVOURITE] and config["owner_settings"] == OWNER
        assert monitor.entry.options["consumer_preferences"]["home"] == {
            "latitude": 20.0, "longitude": 30.0, "origin": "ha_copy"
        }
        entry = reopened.config_entries.async_get_entry("nsw")
        assert entry.data["credentials"]["client_secret"] == SECRET
        assert entry.options[routine_policy.OPTION] == {
            **routine_policy.defaults("NSW"), **document()["provider_options"]["NSW"]
        }
        assert await settings_restore._journal(reopened).async_load() is None
    finally:
        await reopened.async_stop()


async def test_staged_restore_recovers_after_interrupted_entry_write(tmp_path, monkeypatch):
    path = tmp_path / "destination"
    target, monitor = await open_instance(path, seed=True)
    text = settings_backup.dumps(document())
    async def interrupt(*args):
        raise OSError("synthetic write failure")
    try:
        code, preview = await call(target, "preview", yaml=text)
        assert code == 200
        with monkeypatch.context() as scope:
            scope.setattr(settings_restore, "_flush_entries", interrupt)
            code, error = await call(target, "apply", yaml=text, fingerprint=preview["fingerprint"])
        assert code == 400 and error == {"error": "restore_pending_recovery"}
        marker = await settings_restore._journal(target).async_load()
        assert marker and SECRET not in json.dumps(marker) and not monitor.entry.subentries
        assert MONITOR in (await monitor.store().async_load())["monitors"]
    finally:
        await target.async_stop()
    restarted, monitor = await open_instance(path)
    try:
        assert settings_restore.snapshot(restarted, monitor, BROWSER)["saved_places"] == [PLACE]
        assert await settings_restore._journal(restarted).async_load() is None
        assert list(monitor.entry.subentries.values())[0].unique_id == PLACE["resource_id"]
    finally:
        await restarted.async_stop()


async def test_unconfirmed_intent_write_never_changes_native_settings(tmp_path, monkeypatch):
    target, monitor = await open_instance(tmp_path / "destination", seed=True)
    text = settings_backup.dumps(document())
    before = deepcopy(monitor.config)
    original = settings_restore.Store.async_save

    async def refuse_marker(store, value):
        if store.key != settings_restore.JOURNAL_KEY:
            await original(store, value)
        # HA logs certain storage failures and returns without raising.

    try:
        _, review = await call(target, "preview", yaml=text)
        with monkeypatch.context() as scope:
            scope.setattr(settings_restore.Store, "async_save", refuse_marker)
            status, error = await call(target, "apply", yaml=text, fingerprint=review["fingerprint"])
        assert (status, error) == (400, {"error": "restore_write_not_confirmed"})
        assert await monitor.store().async_load() == before
        assert not monitor.entry.subentries
        assert await settings_restore._journal(target).async_load() is None
    finally:
        await target.async_stop()


async def test_provider_enablement_change_invalidates_review(tmp_path):
    target, monitor = await open_instance(tmp_path / "destination", seed=True)
    text = settings_backup.dumps(document())
    try:
        _, review = await call(target, "preview", yaml=text)
        provider = target.config_entries.async_get_entry("nsw")
        original = provider.options[routine_policy.OPTION]
        target.config_entries.async_update_entry(provider, options={routine_policy.OPTION: {**original, "enabled": True}})
        status, preview = await call(target, "preview", yaml=text)
        assert status == 200 and not preview["can_apply"]
        assert any(change.get("dependency") == "disable_acquisition_in_native_provider_settings" for change in preview["changes"])
        status, error = await call(target, "apply", yaml=text, fingerprint=review["fingerprint"])
        assert (status, error) == (400, {"error": "restore_preview_changed"})
        assert not monitor.entry.subentries
        assert await settings_restore._journal(target).async_load() is None
    finally:
        await target.async_stop()


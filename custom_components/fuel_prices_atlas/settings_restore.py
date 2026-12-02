"""Staged portable restore into existing Home Assistant settings stores."""
from .startup_observer import observed, phase, note, lock_wait, run_executor
from copy import deepcopy
from types import MappingProxyType

from homeassistant.config_entries import ConfigSubentry
from homeassistant.helpers.storage import Store

from . import consumer_settings, monitor_model, resource_schema, routine_policy, settings_backup
from .const import DOMAIN, LOCATION_TYPE
from .fuel_names import DEFAULTS, overrides
from .routine_options import provider as provider_for_entry

MONITOR_FIELDS = {"favourites": "favourites", "area_monitors": "monitors", "extrema": "statistics"}
JOURNAL_KEY = f"{DOMAIN}.settings_restore_pending_v1"
EMPTY_BROWSER = {"navigation": "google", "appearance": {}, "section_colours": {},
                 "help": {page: False for page in settings_backup.HELP_PAGES}, "saved_search": None}
BackupError = settings_backup.BackupError


def _providers(hass):
    providers = {}
    for entry in hass.config_entries.async_entries(DOMAIN):
        provider = provider_for_entry(entry) if entry.data.get("kind") == "provider" else None
        if provider is None or routine_policy.OPTION not in entry.options:
            continue
        if provider in providers:
            raise BackupError("duplicate_provider_entry")
        providers[provider] = entry
    return providers


def _places(owner):
    places = {}
    for subentry in owner.subentries.values():
        if subentry.subentry_type != LOCATION_TYPE:
            continue
        identity = subentry.data["resource_id"]
        if identity != subentry.unique_id or identity in places:
            raise BackupError("conflicting_saved_place_identity")
        places[identity] = subentry
    return places


def _place_data(subentry):
    return {**subentry.data, "name": subentry.title}


def _portable_provider(provider, entry):
    current = routine_policy.parse(provider, entry.options.get(routine_policy.OPTION))
    value = {key: current[key] for key in sorted(settings_backup.PORTABLE_PROVIDER_FIELDS)}
    if "request_safety" in entry.options:
        from .request_safety import parse as safety_parse
        value["request_safety"] = safety_parse(provider,entry.options["request_safety"])
    return value


def _portable_owner(options):
    consumer = options.get(consumer_settings.OPTION)
    if consumer is not None:
        consumer = consumer_settings.Preferences.parse(consumer).public()
        consumer.pop("home")
        consumer.pop("schema_version")
    return {"default_radius_km": options.get("radius_km", resource_schema.DEFAULT_RADIUS_KM),
            "consumer": consumer, "fuel_display_names": dict(overrides(options.get("fuel_display_names")))}


def _owner_options(hass, owner, prior, desired):
    current = _portable_owner(owner.options)
    if current == desired:
        return None
    if current != prior:
        raise BackupError("restore_configuration_changed")
    options = {**owner.options, "radius_km": desired["default_radius_km"],
               "fuel_display_names": desired["fuel_display_names"]}
    if desired["consumer"] is not None:
        existing = options.get(consumer_settings.OPTION)
        if existing:
            home = existing["home"]
        else:
            latitude, longitude = resource_schema.coordinates(hass.config.latitude, hass.config.longitude)
            home = {"latitude": latitude, "longitude": longitude, "origin": "ha_copy"}
        options[consumer_settings.OPTION] = consumer_settings.Preferences.parse(
            {"schema_version": 1, **desired["consumer"], "home": home}
        ).public()
    return options


def snapshot(hass, coordinator, browser):
    """Project settings without reading any original provider bodies or journals."""
    if coordinator._closed or coordinator.config is None:
        raise BackupError("settings_unavailable")
    registry=getattr(coordinator,"identity_registry",None)
    version=2 if registry is not None or "station_change_days" in browser else 1
    return settings_backup.validate({
        "format": settings_backup.FORMAT, "version": version,
        **({"station_identity":registry.export() if registry else None} if version==2 else {}),
        "saved_places": [_place_data(item) for item in _places(coordinator.entry).values()],
        "provider_options": {p: _portable_provider(p, entry) for p, entry in _providers(hass).items()},
        "browser": browser, "owner_settings": _portable_owner(coordinator.entry.options),
        **{category: coordinator.config[field] for category, field in MONITOR_FIELDS.items()},
    })


def preview(hass, current, incoming):
    from .monitoring import KEY as MONITORS
    coordinator=hass.data.get(MONITORS)
    registry=getattr(coordinator,"identity_registry",None)
    identity_key=(lambda i,ref,side:registry.import_key(i,incoming.get("station_identity") if side=="incoming" else None,ref)) if registry else None
    identity_needed=(registry.import_plan(incoming["station_identity"],incoming["favourites"])!=registry.state) if registry and incoming.get("station_identity") else None
    desired, report = settings_backup.plan(current, incoming,identity_key,identity_needed)
    if current["owner_settings"]["consumer"] is None and desired["owner_settings"]["consumer"] is not None:
        try:
            resource_schema.coordinates(hass.config.latitude, hass.config.longitude)
        except ValueError:
            report["changes"].append({"category": "owner_settings", "action": "conflict", "dependency": "destination_home"})
            report["can_apply"] = False
    for provider, entry in _providers(hass).items():
        if (current["provider_options"].get(provider) != desired["provider_options"].get(provider)
                and routine_policy.parse(provider, entry.options[routine_policy.OPTION])["enabled"]):
            report["changes"].append({"category": "provider_options", "id": provider, "action": "conflict",
                                      "dependency": "disable_acquisition_in_native_provider_settings"})
            report["can_apply"] = False
    return desired, report


def _journal(hass):
    return Store(hass, 1, JOURNAL_KEY, private=True, atomic_writes=True)


def _native(document):
    return {**document, "browser": EMPTY_BROWSER}


def _monitor_candidate(config, before, after):
    values = {key: config[field] for key, field in MONITOR_FIELDS.items()}
    target = {key: after[key] for key in MONITOR_FIELDS}
    if values == target:
        return config
    if values != {key: before[key] for key in MONITOR_FIELDS}:
        raise BackupError("restore_configuration_changed")
    candidate = deepcopy(config)
    candidate.update({field: deepcopy(after[key]) for key, field in MONITOR_FIELDS.items()})
    candidate["revision"] += 1
    return monitor_model.validate(candidate, DEFAULTS)


def _entry_changes(hass, owner, transaction):
    """Compare all touched native settings before making any ConfigEntries calls."""
    before, after = transaction["before"], transaction["after"]
    prior_places = {item["resource_id"]: item for item in before["saved_places"]}
    current_places = _places(owner)
    place_changes = []
    for item in after["saved_places"]:
        identity = item["resource_id"]
        prior = prior_places.get(identity)
        if prior == item:
            continue
        current = current_places.get(identity)
        actual = _place_data(current) if current else None
        if actual == item:
            continue
        if actual != prior or (current is None and any(s.unique_id == identity for s in owner.subentries.values())):
            raise BackupError("restore_configuration_changed")
        place_changes.append((current, item))

    providers = _providers(hass)
    provider_changes = []
    for provider, desired in after["provider_options"].items():
        previous = before["provider_options"][provider]
        if previous == desired:
            continue
        entry = providers.get(provider)
        if entry is None or entry.entry_id != transaction["provider_entries"].get(provider):
            raise BackupError("restore_configuration_changed")
        current = routine_policy.parse(provider, entry.options[routine_policy.OPTION])
        original = _portable_provider(provider, entry)
        if original == desired and not current["enabled"]:
            continue
        if original != previous or current["enabled"]:
            raise BackupError("restore_configuration_changed")
        scheduling={k:v for k,v in desired.items() if k in settings_backup.PORTABLE_PROVIDER_FIELDS}
        updated={**entry.options,routine_policy.OPTION:{**current,**scheduling}}
        if "request_safety" in desired:updated["request_safety"]=desired["request_safety"]
        provider_changes.append((entry,updated))
    owner_options = _owner_options(hass, owner, before["owner_settings"], after["owner_settings"])
    return place_changes, provider_changes, owner_options


@observed('restore_entries')
async def _flush_entries(hass, owner, transaction):
    entries = hass.config_entries
    places, providers, owner_options = _entry_changes(hass, owner, transaction)
    for existing, data in places:
        if existing is None:
            entries.async_add_subentry(owner, ConfigSubentry(
                data=MappingProxyType(data), subentry_type=LOCATION_TYPE,
                title=data["name"], unique_id=data["resource_id"],
            ))
        else:
            entries.async_update_subentry(owner, existing, data=MappingProxyType(data), title=data["name"])
    for entry, options in providers:
        entries.async_update_entry(entry, options=options)
    if owner_options is not None:
        entries.async_update_entry(owner, options=owner_options)
    # ConfigEntries schedules delayed writes. The pinned HA API has no public
    # durable flush. Flush its existing Store and verify only the touched state.
    before, after = transaction["before"], transaction["after"]
    if all(before[key] == after[key] for key in ("saved_places", "provider_options", "owner_settings")):
        return
    await entries._store.async_save(entries._data_to_save())
    note('commit_returned')
    on_disk = await entries._store.async_load()
    records = {entry["entry_id"]: entry for entry in on_disk["entries"]} if on_disk else {}
    owner_record = records.get(owner.entry_id, {})
    if _portable_owner(owner_record.get("options", {})) != after["owner_settings"]:
        raise BackupError("restore_write_not_confirmed")
    saved = {item["unique_id"]: {**item["data"], "name": item["title"]}
             for item in owner_record.get("subentries", []) if item["subentry_type"] == LOCATION_TYPE}
    if any(saved.get(item["resource_id"]) != item for item in after["saved_places"]):
        raise BackupError("restore_write_not_confirmed")
    for provider, value in after["provider_options"].items():
        if before["provider_options"][provider] == value:
            continue
        options = records.get(transaction["provider_entries"][provider], {}).get("options", {})
        if any((options.get("request_safety") if key=="request_safety" else options.get(routine_policy.OPTION, {}).get(key)) != item for key, item in value.items()):
            raise BackupError("restore_write_not_confirmed")


@observed('restore_finish')
async def _finish(hass, owner, transaction, config, monitor_store, journal, coordinator=None):
    before = settings_backup.validate(transaction["before"])
    after = settings_backup.validate(transaction["after"])
    _entry_changes(hass, owner, transaction)
    candidate = _monitor_candidate(config, before, after)
    if after.get("station_identity") is not None:
        from .identity_registry import Registry
        registry=getattr(coordinator,"identity_registry",None) if coordinator else None
        if registry is None:
            registry=Registry(hass,transaction["resource_id"]);await registry.load()
        await registry.import_capsule(after["station_identity"],after["favourites"])
        if coordinator is not None:coordinator.identity_registry=registry
    if candidate != config:
        with phase(hass,'restore_monitor_write'):
            await monitor_store.async_save(candidate)
            note('commit_returned')
        with phase(hass,'restore_monitor_readback'):
            confirmed=await monitor_store.async_load()==candidate
            note('readback_confirmed' if confirmed else 'readback_unconfirmed')
        if not confirmed:
            raise BackupError("restore_write_not_confirmed")
        if coordinator is not None:
            coordinator.config = candidate
    await _flush_entries(hass, owner, transaction)
    with phase(hass,'restore_journal_remove'):
        await journal.async_remove()
        note('commit_returned')
    if coordinator is not None:
        coordinator.async_queue_refresh()


async def apply(hass, coordinator, current, desired):
    """Stage a recovery record before changing native settings."""
    if coordinator._closed or hass.is_stopping:
        raise BackupError("settings_unavailable")
    journal = _journal(hass)
    if await journal.async_load() is not None:
        raise BackupError("restore_pending_recovery")
    before, after = _native(current), _native(desired)
    if before == after:
        return
    owner = coordinator.entry
    transaction = {
        "owner": owner.entry_id, "resource_id": resource_schema.identifier(owner.data["resource_id"]),
        "provider_entries": {key: entry.entry_id for key, entry in _providers(hass).items()},
        "before": before, "after": after,
    }
    _entry_changes(hass, owner, transaction)
    _monitor_candidate(coordinator.config, before, after)
    await journal.async_save(transaction)
    if await journal.async_load() != transaction:
        raise BackupError("restore_write_not_confirmed")
    try:
        await _finish(hass, owner, transaction, coordinator.config, coordinator.store(), journal, coordinator)
    except Exception:
        raise BackupError("restore_pending_recovery") from None


@observed('settings_recovery')
async def recover(hass):
    """Complete a staged restore before FPA registers any runtime consumers."""
    journal = _journal(hass)
    with phase(hass,'restore_journal_read'):
        transaction = await journal.async_load()
    if transaction is None:
        return
    owner = hass.config_entries.async_get_entry(transaction["owner"])
    if (owner is None or owner.domain != DOMAIN or owner.data.get("kind") != "owner"
            or owner.data.get("resource_id") != resource_schema.identifier(transaction["resource_id"])):
        raise BackupError("restore_owner_changed")
    store = Store(hass, 1, f"{DOMAIN}.monitors_" + transaction["resource_id"],
                  private=True, atomic_writes=True)
    with phase(hass,'restore_monitor_read'):
        config = await store.async_load()
    with phase(hass,'restore_validate'):
        monitor_model.validate(config, DEFAULTS)
    await _finish(hass, owner, transaction, config, store, journal)


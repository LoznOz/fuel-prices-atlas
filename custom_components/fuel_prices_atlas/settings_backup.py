"""Versioned portable settings and a non-mutating restoration plan."""
from copy import deepcopy
import hashlib
import json
import re

import yaml

from . import consumer_settings, monitor_model, resource_schema, routine_policy
from .fuel_names import DEFAULTS, overrides

FORMAT = "fpa.settings"
MAX_BYTES = 64 * 1024
PLACE_LIMIT = 100
CATEGORIES = ("saved_places", "favourites", "area_monitors", "extrema", "provider_options", "owner_settings", "browser")
APPEARANCE = {"station_name", "price", "distance", "border", "location", "fuel", "radius", "tomorrow", "delayed", "ACT", "NSW", "QLD", "SA", "TAS", "VIC", "WA", "NT"}
SECTION_COLOURS = {"find", "locations", "stats", "settings"}
HELP_PAGES = {"home", "find", "locations", "stats", "settings"}
PORTABLE_PROVIDER_FIELDS = {"price_minutes", "catalogue_hours"}


class BackupError(ValueError):
    """An error code safe to return without echoing submitted YAML."""


class UniqueLoader(yaml.SafeLoader):
    def construct_mapping(self, node, deep=False):
        result = {}
        for key_node, value_node in node.value:
            key = self.construct_object(key_node, deep=deep)
            if type(key) is not str or key in result:
                raise BackupError("invalid_yaml_mapping")
            result[key] = self.construct_object(value_node, deep=deep)
        return result


def _parse(text):
    if type(text) is not str or len(text.encode("utf-8", errors="surrogatepass")) > MAX_BYTES:
        raise BackupError("backup_too_large")
    depth = 0
    try:
        for index, event in enumerate(yaml.parse(text)):
            if (index >= 9000 or getattr(event, "anchor", None) is not None
                    or getattr(event, "tag", None) is not None):
                raise BackupError("unsupported_yaml")
            if isinstance(event, yaml.CollectionStartEvent):
                depth += 1
                if depth > 12:
                    raise BackupError("unsupported_yaml")
            elif isinstance(event, yaml.CollectionEndEvent):
                depth -= 1
        return yaml.load(text, Loader=UniqueLoader)
    except (yaml.YAMLError, ValueError, OverflowError, RecursionError) as error:
        if isinstance(error, BackupError):
            raise
        raise BackupError("malformed_yaml") from None


def validate_browser(browser,allow_change=False):
    if type(browser) is not dict or (set(browser)-({"station_change_days"} if allow_change else set())) != {"navigation", "appearance", "section_colours", "help", "saved_search"}:
        raise BackupError("invalid_browser_preferences")
    if "station_change_days" in browser and (type(browser["station_change_days"]) is not int or not 0<=browser["station_change_days"]<=3650):
        raise BackupError("invalid_browser_preferences")
    if browser["navigation"] not in ("google", "waze", "apple"):
        raise BackupError("invalid_browser_preferences")
    help_values = browser["help"]
    if type(help_values) is not dict or set(help_values) != HELP_PAGES or any(type(value) is not bool for value in help_values.values()):
        raise BackupError("invalid_browser_preferences")
    search = browser["saved_search"]
    if search is not None:
        if (type(search) is not dict or set(search) != {"origin", "fuel", "radius", "rank"}
                or search["rank"] not in ("nearest", "cheapest") or search["fuel"] not in DEFAULTS
                or type(search["origin"]) is not str or not 0 < resource_schema.positive_radius(search["radius"]) <= 500):
            raise BackupError("invalid_browser_preferences")
        if search["origin"] != "home":
            if not search["origin"].startswith("saved:"):
                raise BackupError("invalid_browser_preferences")
            resource_schema.identifier(search["origin"].removeprefix("saved:"))
    for category, keys in (("appearance", APPEARANCE), ("section_colours", SECTION_COLOURS)):
        colours = browser[category]
        extra = {"homeHighlight"} if category == "appearance" else set()
        if type(colours) is not dict or set(colours) - (keys | extra):
            raise BackupError("invalid_browser_preferences")
        for key, value in colours.items():
            if key == "homeHighlight":
                if type(value) is not bool:
                    raise BackupError("invalid_browser_preferences")
            elif type(value) is not str or not re.fullmatch(r"#[0-9a-fA-F]{6}", value):
                raise BackupError("invalid_browser_preferences")


def validate(document):
    if type(document) is not dict or document.get("format") != FORMAT:
        raise BackupError("invalid_backup_format")
    if type(document.get("version")) is not int or document["version"] not in (1,2):
        raise BackupError("unsupported_backup_version")
    if set(document) != {"format", "version", *CATEGORIES, *(["station_identity"] if document["version"]==2 else [])}:
        raise BackupError("invalid_backup_fields")
    if document["version"]==2 and document["station_identity"] is not None:
        from .identity_registry import checked
        try:checked(document["station_identity"],document["station_identity"]["payload"]["scope"])
        except Exception:raise BackupError("invalid_identity_capsule") from None
    places = document["saved_places"]
    if type(places) is not list or len(places) > PLACE_LIMIT:
        raise BackupError("invalid_saved_places")
    try:
        place_ids = set()
        for place in places:
            resource_schema.location(place)
            if (type(place) is not dict or place["resource_id"] in place_ids or
                    len(place["name"]) > 120 or place["name"] != place["name"].strip()):
                raise BackupError("invalid_saved_places")
            place_ids.add(place["resource_id"])
        monitor_model.validate({
            "version": 1, "revision": 0, "monitors": document["area_monitors"],
            "favourites": document["favourites"], "statistics": document["extrema"], "history": {},
        }, DEFAULTS)
        favourites = document["favourites"]
        if len({monitor_model.favourite_key(item["identity"]) for item in favourites}) != len(favourites):
            raise BackupError("duplicate_favourite")
        for item in (*favourites, *document["area_monitors"]):
            if not item["id"].isprintable():
                raise BackupError("invalid_resource_identity")
        for item in document["area_monitors"]:
            if item["origin"] != "home":
                resource_schema.identifier(item["origin"].removeprefix("saved:"))
        provider_options = document["provider_options"]
        if type(provider_options) is not dict:
            raise BackupError("invalid_provider_options")
        for provider, options in provider_options.items():
            if provider not in routine_policy.POLICIES or type(options) is not dict or set(options) not in (PORTABLE_PROVIDER_FIELDS, PORTABLE_PROVIDER_FIELDS | {"request_safety"}):
                raise BackupError("invalid_provider_options")
            routine_policy.parse(provider, {**routine_policy.defaults(provider), **{k:v for k,v in options.items() if k in PORTABLE_PROVIDER_FIELDS}})
            if "request_safety" in options:
                from .request_safety import parse as safety_parse
                safety_parse(provider, options["request_safety"])
        owner = document["owner_settings"]
        if type(owner) is not dict or set(owner) != {"default_radius_km", "consumer", "fuel_display_names"}:
            raise BackupError("invalid_owner_settings")
        resource_schema.positive_radius(owner["default_radius_km"])
        if dict(overrides(owner["fuel_display_names"])) != owner["fuel_display_names"]:
            raise BackupError("invalid_owner_settings")
        consumer = owner["consumer"]
        if consumer is not None:
            if type(consumer) is not dict or set(consumer) != {"country", "initial_jurisdiction", "jurisdictions", "fuel_type", "search_radius_km"}:
                raise BackupError("invalid_owner_settings")
            consumer_settings.Preferences.parse({"schema_version": 1, **consumer,
                                                  "home": {"latitude": 0, "longitude": 0, "origin": "ha_copy"}})
        validate_browser(document["browser"],allow_change=document["version"]==2)
    except (TypeError, KeyError, ValueError, OverflowError) as error:
        if isinstance(error, BackupError):
            raise
        raise BackupError("invalid_settings_values") from None
    return document


def loads(text):
    return validate(_parse(text))


def dumps(document):
    text = yaml.safe_dump(validate(document), allow_unicode=True, sort_keys=False)
    if len(text.encode("utf-8")) > MAX_BYTES:
        raise BackupError("backup_too_large")
    return text


def _digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=True).encode()).hexdigest()


def plan(current, incoming, identity_key=None, identity_needed=None):
    """Merge by stable identity. Omitting a setting never deletes it."""
    validate(current)
    validate(incoming)
    changes = []
    def station_key(item,side):
        return identity_key(item['identity'],item['id'],side) if identity_key else monitor_model.favourite_key(item['identity'])
    desired = deepcopy(current)
    for category, field, stable_fields in (
        ("saved_places", "resource_id", ()),
        ("favourites", "id", ("identity",)),
        ("area_monitors", "id", ("origin", "fuel", "radius")),
    ):
        items = {item[field]: item for item in desired[category]}
        alternative = ((identity_key or monitor_model.favourite_key) if category == "favourites" else None)
        aliases = {station_key(item,"current"): item[field] for item in items.values()} if alternative else {}
        for item in incoming[category]:
            identity = item[field]
            previous = items.get(identity)
            if previous == item and (not alternative or station_key(previous,"current")==station_key(item,"incoming")):
                continue
            conflicting_id = alternative and aliases.get(station_key(item,"incoming"))
            conflict = ((conflicting_id and conflicting_id != identity) or
                        (previous and (any(previous[key] != item[key] for key in stable_fields) or alternative and station_key(previous,"current")!=station_key(item,"incoming")) and not (alternative and station_key(previous,"current")==station_key(item,"incoming"))))
            changes.append({
                "category": category, "id": identity,
                "action": "conflict" if conflict else "replace" if previous else "add",
                "before": previous, "after": item,
            })
            if not conflict:
                items[identity] = deepcopy(item)
                if previous and alternative:items[identity]["identity"]=deepcopy(previous["identity"])
        desired[category] = list(items.values())

    places = {"saved:" + item["resource_id"] for item in desired["saved_places"]}
    for monitor in desired["area_monitors"]:
        if monitor["origin"] != "home" and monitor["origin"] not in places:
            changes.append({"category": "area_monitors", "id": monitor["id"], "action": "conflict",
                            "dependency": monitor["origin"]})
    for provider, options in incoming["provider_options"].items():
        previous = current["provider_options"].get(provider)
        options = deepcopy(options)
        if previous is not None:
            from .request_safety import parse as safety_parse
            # Old v1 documents never remove a later safety setting.
            if "request_safety" not in options and "request_safety" in previous:
                options["request_safety"] = deepcopy(previous["request_safety"])
            if ("request_safety" in options and options["request_safety"]["limit"] >
                    safety_parse(provider,previous.get("request_safety"))["limit"]):
                changes.append({"category":"provider_options","id":provider,"action":"conflict",
                                "dependency":"restore_cannot_increase_personal_limit"})
                continue
        if previous == options:
            continue
        if previous is None:
            changes.append({"category": "provider_options", "id": provider, "action": "conflict",
                            "dependency": "configured_provider_entry"})
        else:
            changes.append({"category": "provider_options", "id": provider, "action": "replace",
                            "before": previous, "after": options})
            desired["provider_options"][provider] = deepcopy(options)
    for category in ("extrema", "owner_settings", "browser"):
        candidate = deepcopy(incoming[category])
        if category == "owner_settings" and candidate["consumer"] is None:
            candidate["consumer"] = current[category]["consumer"]
        if category == "browser" and candidate["saved_search"] is None:
            candidate["saved_search"] = current[category]["saved_search"]
        if candidate is not None and current[category] != candidate:
            changes.append({"category": category, "action": "replace" if current[category] is not None else "add",
                            "before": current[category], "after": candidate})
            desired[category] = candidate
    if incoming["version"]==2 and incoming["station_identity"] is not None and identity_needed is not False:
        desired["version"]=2;desired["station_identity"]=deepcopy(incoming["station_identity"])
        if incoming["station_identity"]!=current.get("station_identity"):
            changes.append({"category":"station_identity","action":"review","dependency":"only locally verified associations are restored automatically"})
    search = desired["browser"]["saved_search"]
    if search and search["origin"] != "home" and search["origin"] not in places:
        changes.append({"category": "browser", "action": "conflict", "dependency": search["origin"]})
    if (len(desired["favourites"]) > monitor_model.MAX_FAVOURITES or
            len(desired["area_monitors"]) > monitor_model.MAX_MONITORS or
            len(desired["saved_places"]) > PLACE_LIMIT):
        changes.append({"category": "settings", "action": "conflict", "dependency": "destination_capacity"})
    return desired, {"changes": changes, "can_apply": all(row["action"] != "conflict" for row in changes),
                     "fingerprint": _digest([current, incoming])}


"""Saved Location subentries; every Home/Zone copy is an explicit snapshot."""

from uuid import uuid4

import voluptuous as vol
from homeassistant.config_entries import ConfigSubentryFlow, SOURCE_RECONFIGURE
from homeassistant.helpers import selector

from . import resource_schema as schema
from .const import DEFAULT_RADIUS_KM, SCHEMA_VERSION


class SavedLocationFlow(ConfigSubentryFlow):
    async def async_step_user(self, user_input=None):
        return self.async_show_menu(step_id="user", menu_options=["map", "home", "zone", "manual"])

    async def async_step_reconfigure(self, user_input=None):
        try:
            schema.location(self._get_reconfigure_subentry().data)
        except schema.SchemaError:
            return self.async_abort(reason="unsupported_schema")
        return self.async_show_menu(step_id="reconfigure", menu_options=["map", "home", "zone", "manual"])

    def _existing(self):
        if self.source != SOURCE_RECONFIGURE:
            return {}
        subentry = self._get_reconfigure_subentry()
        return {**subentry.data, "name": subentry.title}

    async def async_step_manual(self, user_input=None):
        return await self._form("manual", user_input)

    async def async_step_map(self, user_input=None):
        return await self._form("map", user_input)

    async def async_step_home(self, user_input=None):
        return await self._form("home", user_input)

    async def async_step_zone(self, user_input=None):
        return await self._form("zone", user_input)

    async def _form(self, source, values):
        entry = self._get_entry()
        try:
            schema.owner(entry.data)
            schema.defaults(entry.options)
            previous = self._existing()
        except schema.SchemaError:
            return self.async_abort(reason="unsupported_schema")
        errors = {}
        radius = previous.get("radius_km", entry.options.get("radius_km", DEFAULT_RADIUS_KM))
        if values is not None:
            try:
                if source == "home":
                    lat, lon = self.hass.config.latitude, self.hass.config.longitude
                elif source == "zone":
                    zone = self.hass.states.get(values.get("zone", ""))
                    if zone is None:
                        raise schema.SchemaError("invalid_coordinates")
                    lat, lon = zone.attributes.get("latitude"), zone.attributes.get("longitude")
                else:
                    point = values.get("point", {})
                    lat, lon = point.get("latitude"), point.get("longitude")
                lat, lon = schema.coordinates(lat, lon)
                schema.positive_radius(radius)  # Keep existing/default radius; place management never asks for one.
                data = {"schema_version": SCHEMA_VERSION, "resource_id": previous["resource_id"] if previous else uuid4().hex,
                        "name": schema.name(values["name"]), "latitude": lat, "longitude": lon,
                        "radius_km": radius, "emit_status": values.get("emit_status", previous.get("emit_status", False))}
                schema.location(data)
                if self.source == SOURCE_RECONFIGURE:
                    return self.async_update_and_abort(entry, self._get_reconfigure_subentry(), title=data["name"], data=data)
                if any(s.data.get("resource_id") == data["resource_id"] for s in entry.subentries.values()):
                    return self.async_abort(reason="duplicate_resource")
                return self.async_create_entry(title=data["name"], unique_id=data["resource_id"], data=data)
            except schema.SchemaError as error:
                errors["base"] = str(error)
            except (KeyError, TypeError):
                errors["base"] = "invalid_coordinates"
        fields = {vol.Required("name", default=previous.get("name", "")): str,
                  vol.Required("emit_status", default=previous.get("emit_status", False)): bool}
        if source in {"manual", "map"}:
            point = {"latitude": previous["latitude"], "longitude": previous["longitude"]} if previous else None
            if point is None and source == "map":
                try:
                    lat, lon = schema.coordinates(self.hass.config.latitude, self.hass.config.longitude)
                    point = {"latitude": lat, "longitude": lon}
                except schema.SchemaError:
                    pass  # Missing Home is not replaced by a made-up origin.
            fields[vol.Required("point", **({"default": point} if point is not None else {}))] = selector.LocationSelector(
                selector.LocationSelectorConfig(radius=False))
        if source == "zone":
            fields[vol.Required("zone")] = selector.EntitySelector(selector.EntitySelectorConfig(domain="zone"))
        return self.async_show_form(step_id=source, errors=errors, data_schema=vol.Schema(fields))

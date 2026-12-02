"""Lossless, versioned configuration validation; no HA, prices or station IDs."""

from collections.abc import Mapping
import math
from uuid import UUID

SCHEMA_VERSION = 1
DEFAULT_RADIUS_KM = 5.0


class SchemaError(ValueError):
    """A fixed error code; input values are never part of the exception."""


def identifier(value):
    if not isinstance(value, str):
        raise SchemaError("unsupported_schema")
    try:
        if UUID(value).hex != value:
            raise ValueError
    except ValueError:
        raise SchemaError("unsupported_schema") from None
    return value


def positive_radius(value):
    if type(value) not in (int, float) or not math.isfinite(value) or value <= 0:
        raise SchemaError("invalid_radius")
    return value


def coordinates(latitude, longitude):
    if (type(latitude) not in (int, float) or type(longitude) not in (int, float)
            or not math.isfinite(latitude) or not math.isfinite(longitude)
            or not -90 <= latitude <= 90 or not -180 <= longitude <= 180):
        raise SchemaError("invalid_coordinates")
    return latitude, longitude


def metres_to_km(value):
    return positive_radius(value) / 1000


def name(value):
    if not isinstance(value, str) or not value.strip() or not value.isprintable():
        raise SchemaError("invalid_name")
    return value.strip()


def envelope(data, keys):
    if (not isinstance(data, Mapping) or set(data) != keys
            or type(data.get("schema_version")) is not int or data["schema_version"] != SCHEMA_VERSION):
        raise SchemaError("unsupported_schema")


def owner(data):
    envelope(data, {"schema_version", "kind", "resource_id"})
    if data["kind"] != "owner":
        raise SchemaError("unsupported_schema")
    identifier(data["resource_id"])


def connection(data):
    envelope(data, {"schema_version", "kind", "connection_id", "service", "account_id", "credentials"})
    if data["kind"] != "provider":
        raise SchemaError("unsupported_schema")
    identifier(data["connection_id"])
    for key in ("service", "account_id"):
        if not isinstance(data[key], str) or not data[key] or not data[key].isprintable():
            raise SchemaError("unsupported_schema")
    if not isinstance(data["credentials"], Mapping) or any(
            not isinstance(k, str) or not isinstance(v, str) for k, v in data["credentials"].items()):
        raise SchemaError("unsupported_schema")


def location(data):
    envelope(data, {"schema_version", "resource_id", "name", "latitude", "longitude", "radius_km", "emit_status"})
    identifier(data["resource_id"])
    name(data["name"])
    coordinates(data["latitude"], data["longitude"])
    positive_radius(data["radius_km"])
    if type(data["emit_status"]) is not bool:
        raise SchemaError("unsupported_schema")


def defaults(options):
    secret_keys={'credentials','client_id','client_secret','token','access_token','api_key','authorization','password','bearer','subscriber_token','consumer_id'}
    def no_secrets(value):
        if isinstance(value,Mapping):
            for key,item in value.items():
                if isinstance(key,str) and key.casefold() in secret_keys:raise SchemaError('unsupported_schema')
                no_secrets(item)
        elif isinstance(value,(list,tuple)):
            for item in value:no_secrets(item)
    no_secrets(options)
    # Other non-secret options are preserved; this stage owns only radius_km.
    positive_radius(options.get("radius_km", DEFAULT_RADIUS_KM))
    if any(key in options for key in ("credentials", "client_id", "client_secret", "token")):
        raise SchemaError("unsupported_schema")

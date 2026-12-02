from __future__ import annotations
from dataclasses import dataclass
from enum import StrEnum
from .models import CanonicalProduct, ProviderId, Station, StationId

class AliasTarget(StrEnum):
    SAVED_LOCATION = "saved_location"
    STATION = "station"
    MONITORED_FUEL = "monitored_fuel"

@dataclass(frozen=True, slots=True)
class StationKey:
    provider: ProviderId
    station_id: StationId

@dataclass(frozen=True, slots=True)
class MonitoredFuelKey:
    station: StationKey
    product: CanonicalProduct

@dataclass(frozen=True, slots=True)
class SavedLocationName:
    location_id: str
    default_name: str
    alias: str | None = None

@dataclass(frozen=True, slots=True)
class StationName:
    key: StationKey
    provider_name: str
    alias: str | None = None

@dataclass(frozen=True, slots=True)
class MonitoredFuelName:
    key: MonitoredFuelKey
    default_name: str
    alias: str | None = None


def _clean_alias(alias: str | None) -> str | None:
    if alias is None:
        return None
    cleaned = " ".join(alias.split())
    return cleaned or None


def display_name(default_name: str, alias: str | None) -> str:
    """Return user alias when set, otherwise the current provider/FPA default."""
    return _clean_alias(alias) or default_name


def station_display_name(station: Station, alias: str | None = None) -> str:
    return display_name(station.name, alias)


def monitored_fuel_default_name(station_name: str, product: CanonicalProduct) -> str:
    return f"{station_name} {product.value.replace('_', ' ').title()}"


def stable_station_unique_id(key: StationKey) -> str:
    """Stable identity: deliberately independent of provider/display names."""
    return f"{key.provider}:{key.station_id}"


def stable_monitored_fuel_unique_id(key: MonitoredFuelKey) -> str:
    return f"{stable_station_unique_id(key.station)}:{key.product.value}"

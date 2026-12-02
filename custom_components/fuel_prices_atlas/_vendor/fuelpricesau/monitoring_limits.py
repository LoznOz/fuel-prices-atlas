from __future__ import annotations
from dataclasses import dataclass
from enum import StrEnum

class ResourceKind(StrEnum):
    SAVED_LOCATION = "saved_location"
    FAVOURITE_STATION = "favourite_station"
    MONITORED_FUEL = "monitored_fuel"

@dataclass(frozen=True, slots=True)
class MonitoringLimits:
    """FPA UX safeguards, not provider quotas.

    A monitored fuel is one persistent station/product entity. Provider request
    budgets remain independent and may impose a stricter effective constraint.
    """
    saved_locations: int = 10
    favourite_stations: int = 50
    monitored_fuels: int = 20

    def maximum(self, kind: ResourceKind) -> int:
        return {
            ResourceKind.SAVED_LOCATION: self.saved_locations,
            ResourceKind.FAVOURITE_STATION: self.favourite_stations,
            ResourceKind.MONITORED_FUEL: self.monitored_fuels,
        }[kind]

DEFAULT_LIMITS = MonitoringLimits()

@dataclass(frozen=True, slots=True)
class ResourceUsage:
    saved_locations: int = 0
    favourite_stations: int = 0
    monitored_fuels: int = 0

    def count(self, kind: ResourceKind) -> int:
        return {
            ResourceKind.SAVED_LOCATION: self.saved_locations,
            ResourceKind.FAVOURITE_STATION: self.favourite_stations,
            ResourceKind.MONITORED_FUEL: self.monitored_fuels,
        }[kind]


def can_add(kind: ResourceKind, usage: ResourceUsage, limits: MonitoringLimits = DEFAULT_LIMITS) -> bool:
    return usage.count(kind) < limits.maximum(kind)


def remaining(kind: ResourceKind, usage: ResourceUsage, limits: MonitoringLimits = DEFAULT_LIMITS) -> int:
    return max(0, limits.maximum(kind) - usage.count(kind))


def monitored_fuel_slots(selected_products: int) -> int:
    """Each persistent station/product pair consumes one monitored-fuel slot."""
    if selected_products < 0:
        raise ValueError("selected_products cannot be negative")
    return selected_products

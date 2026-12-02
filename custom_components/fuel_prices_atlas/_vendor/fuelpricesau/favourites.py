from __future__ import annotations
from dataclasses import dataclass

@dataclass(frozen=True, slots=True)
class FavouriteStation:
    """A persistently selected station with at least one monitored fuel."""
    station_key: str
    monitored_fuels: tuple[str, ...]
    alias: str | None = None

    def __post_init__(self) -> None:
        if not self.monitored_fuels:
            raise ValueError("A favourite station must monitor at least one fuel")
        if len(set(self.monitored_fuels)) != len(self.monitored_fuels):
            raise ValueError("Duplicate monitored fuels are not allowed")

    @property
    def monitor_count(self) -> int:
        return len(self.monitored_fuels)

def default_fuel_selection(
    available_fuels: tuple[str, ...],
    preferred_fuels: tuple[str, ...],
) -> tuple[str, ...]:
    """Preselect user preferences that are actually sold at this station.

    If none match, leave selection empty so the UI asks the user rather than
    silently choosing an arbitrary product.
    """
    available=set(available_fuels)
    return tuple(f for f in preferred_fuels if f in available)

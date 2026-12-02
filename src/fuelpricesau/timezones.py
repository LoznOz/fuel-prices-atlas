
from __future__ import annotations
from datetime import datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

class FPATimezoneError(ValueError):
    """Timezone data is missing, invalid or unsafe for temporal interpretation."""

def validate_iana_timezone(name: str) -> str:
    if not name or "/" not in name:
        raise FPATimezoneError("An IANA timezone identifier is required")
    try:
        ZoneInfo(name)
    except ZoneInfoNotFoundError as exc:
        raise FPATimezoneError(f"Unknown IANA timezone: {name}") from exc
    return name

def require_aware(value: datetime, *, field: str = "datetime") -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        raise FPATimezoneError(f"{field} must be timezone-aware")
    return value

def station_local_time(instant: datetime, station_timezone: str) -> datetime:
    """Represent one absolute instant using the station's civil-time rules."""
    require_aware(instant, field="instant")
    return instant.astimezone(ZoneInfo(validate_iana_timezone(station_timezone)))

def display_time(instant: datetime, display_timezone: str) -> datetime:
    """Presentation conversion; never used to interpret station-local rules."""
    require_aware(instant, field="instant")
    return instant.astimezone(ZoneInfo(validate_iana_timezone(display_timezone)))

def same_instant(a: datetime, b: datetime) -> bool:
    require_aware(a, field="a"); require_aware(b, field="b")
    return a.timestamp() == b.timestamp()

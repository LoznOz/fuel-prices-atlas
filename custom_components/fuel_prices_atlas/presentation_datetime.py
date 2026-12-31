"""Format instants only at human-facing Home Assistant presentation boundaries."""
from datetime import datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

MONTHS=('Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec')


def instant(value, zone, *, include_zone=False):
    try:
        parsed=datetime.fromisoformat(value.replace('Z','+00:00'))
        if parsed.tzinfo is None:
            return 'Time unavailable'
        local=parsed.astimezone(ZoneInfo(zone))
    except (AttributeError, TypeError, ValueError, ZoneInfoNotFoundError):
        return 'Time unavailable'
    hour=local.hour%12 or 12
    suffix='AM' if local.hour<12 else 'PM'
    result=f'{local.day} {MONTHS[local.month-1]} {local.year}, {hour}:{local.minute:02}:{local.second:02} {suffix}'
    return result+' '+local.tzname() if include_zone and local.tzname() else result

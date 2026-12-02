"""Personal limits restrict routine acquisition; immutable grants remain authoritative."""
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from .routine_policy import POLICIES, WINDOW, utc

OPTION = 'request_safety'


def parse(provider, value=None):
    ceiling = POLICIES[provider]['default_ceiling']
    if value is None:
        return {'version': 1, 'limit': ceiling, 'warning_percent': 80, 'critical_percent': 95}
    if (type(value) is not dict or set(value) != {'version','limit','warning_percent','critical_percent'}
            or any(type(v) is not int for v in value.values()) or value['version'] != 1
            or not 1 <= value['limit'] <= ceiling
            or not 1 <= value['warning_percent'] < value['critical_percent'] <= 99):
        raise ValueError('invalid_request_safety')
    return dict(value)


def effective(provider, immutable_ceiling, value=None):
    return min(immutable_ceiling, parse(provider, value)['limit'], POLICIES[provider]['default_ceiling'])


def projection(provider, immutable_ceiling, charges, now, value=None):
    now=utc(now);settings=parse(provider,value);limit=effective(provider,immutable_ceiling,settings)
    charges=tuple(charges)
    if any(utc(at)>now for _,at in charges):
        raise ValueError('future_usage_evidence')
    active=sorted(utc(at) for _,at in charges if now-WINDOW<utc(at)<=now)
    used=len(active)
    level=('blocked' if used>=limit else 'critical' if used*100>=limit*settings['critical_percent']
           else 'warning' if used*100>=limit*settings['warning_percent'] else 'normal')
    # A rolling expiration only frees a local slot; it is never dispatch clearance.
    return {'provider':provider,'settings':settings,'effective_limit':limit,'used':used,
            'remaining':max(0,limit-used),'window_days':31,'level':level,
            'fpa_ceiling':POLICIES[provider]['default_ceiling'],'original_ceiling':immutable_ceiling,
            'provider_quota':None,'next_local_slot':(active[used-limit]+WINDOW).isoformat() if used>=limit else None}


def notify(hass, snapshots, previous):
    """One stable notification per provider and threshold transition, no new counts."""
    from homeassistant.components import persistent_notification
    for item in snapshots:
        code=item['provider'];key='fuel_prices_atlas_request_limit_'+code.lower()
        marker=(item['level'],item['effective_limit'])
        if previous.get(code)==marker:
            continue
        previous[code]=marker
        if item['level']=='normal':
            persistent_notification.async_dismiss(hass,key)
            continue
        next_slot=item['next_local_slot']
        if next_slot:
            zone=ZoneInfo(hass.config.time_zone)
            local=utc(datetime.fromisoformat(next_slot)).astimezone(zone)
            next_slot=local.strftime('%d %b %Y, %I:%M %p %Z')
        persistent_notification.async_create(hass,
            f"{code}: {item['used']} of {item['effective_limit']} local API Requests in the rolling 31-day window; "
            f"{item['remaining']} remaining. Reservations include uncertain outcomes, not just HTTP responses. "
            'Provider account quota is unknown. Review Manage Sources → API Request Limits. '
            + ('Automatic requests are blocked by this local ceiling. ' if item['level']=='blocked' else '')
            + ('Next local slot: '+next_slot+'. Other holds and provider rules still apply.' if item['next_local_slot'] else ''),
            title=f'FPA {code} API Requests — {item["level"]}', notification_id=key)

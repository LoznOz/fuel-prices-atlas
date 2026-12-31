"""Read-only usage projection. The existing journals remain the sole authority.

Reservation evidence is deliberately not promoted to physical HTTP evidence.
No history file, account identity, source body or transport is used here.
"""
from .routine_sequence import numbered_events
from collections import Counter
from datetime import UTC, datetime, timedelta
from functools import cache
import json
from pathlib import Path
from threading import Lock
from zoneinfo import ZoneInfo

RETENTION_DAYS = 90
_POLICY_LOCK = Lock()


@cache
def _policies():
    """Read packaged display metadata once, in the history worker."""
    try:
        value = json.loads(Path(__file__).with_name('api_usage_policies.json').read_text(encoding='utf-8'))
        if (
            value['schema'] != 'fpa.api_usage_policy.v1'
            or not isinstance(value['evidence_reviewed_on'], str)
            or not isinstance(value['providers'], dict)
            or any(
                not isinstance(policy['documented_restrictions'], list)
                or not isinstance(policy['notes'], str)
                for policy in value['providers'].values()
            )
        ):
            return None
        return value
    except (OSError, ValueError, TypeError, KeyError):
        return None


def utc(value):
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise ValueError('aware_usage_timestamp_required')
    return value.astimezone(UTC)


def summarize(events, *, now, zone, allowance=None):
    """Aggregate a verified journal snapshot without persisting competing counts.

    Each input is one existing journal row, never an increment from a replay.
    UTC timestamps stay exact; civil-day boundaries use the requested HA zone.
    """
    events=tuple(events)
    now = utc(now)
    tz = ZoneInfo(zone)
    today = now.astimezone(tz).date()
    first = today - timedelta(days=RETENTION_DAYS - 1)
    month = today.replace(day=1)
    rolling = today - timedelta(days=27)
    daily = Counter()
    operations = Counter()
    last = None
    month_count = 0
    rolling_count = 0
    for operation, at in events:
        at = utc(at)
        if at > now:
            raise ValueError('future_usage_evidence')
        day = at.astimezone(tz).date()
        if day < first:
            continue
        daily[day] += 1
        operations[operation] += 1
        month_count += day >= month
        rolling_count += day >= rolling
        if last is None or at > last:
            last = at
    count = sum(daily.values())
    return {
        'status': 'recorded' if count else 'no_recorded_activity',
        'basis': 'durable_charged_reservations',
        'coverage': 'Recorded reservations only; unrecorded HTTP activity is unknown.',
        'time_zone': zone, 'window_days': RETENTION_DAYS,
        'today': daily[today], 'month': month_count, 'last_28_days': rolling_count,
        'daily': [{'date': (first + timedelta(days=i)).isoformat(),
                   'count': daily[first + timedelta(days=i)]} for i in range(RETENTION_DAYS)],
        'operations': dict(sorted(operations.items())),
        'outcomes': {'unknown': count}, 'uncertain': count,
        'actual_http_attempts': None,
        'last_recorded_reservation': last.isoformat() if last else None,
        'provider_limit': None, 'provider_account_remaining': None,
        'quota_warning': 'unavailable_without_authoritative_finite_quota',
        'local_allowance': allowance,
        'total_requests_charged':len(events),
        'http_responses_recorded':None,'successful_price_publications':None,
        'recorded_outcomes':None,'per_operation':{op:dict(charged=count,http_responses=None,
            http_success=None,http_error=None,completed_cycles=None,price_publications=None)
            for op,count in sorted(Counter(op for op,_ in events).items())},
    }


def local_allowance(limit, used, start, end, now, operations=None):
    start, end, now = utc(start), utc(end), utc(now)
    return {'classification': 'local_authorised_allowance_only',
            'limit': limit, 'charged': used, 'remaining': limit - used,
            'start': start.isoformat(), 'end': end.isoformat(),
            'period_status': 'active' if start <= now < end else 'expired' if now >= end else 'not_started',
            'remaining_by_operation': operations}


def unavailable(status):
    return {'status': status, 'today': None, 'month': None, 'last_28_days': None,
            'actual_http_attempts': None, 'provider_limit': None,
            'provider_account_remaining': None, 'local_allowance': None,
            'last_recorded_reservation': None, 'daily': [], 'operations': {}, 'outcomes': {},
            'total_requests_charged':None,'http_responses_recorded':None,
            'successful_price_publications':None,'recorded_outcomes':None,'per_operation':{}}

def price_publication(cycle):
    """A committed price-bearing cache, never a reservation or HTTP inference."""
    meta=cycle.get('cache')
    if not meta:return False
    if meta.get('type') in ('WA.Daily.v1','WA.Operational.v1'):
        return cycle['outcome']=='success' and any(
            item.get('operation')==cycle['operation'] for item in meta.get('documents',())
        )
    if meta.get('type')=='NT.Current.v1':
        return cycle['operation']=='prices' and cycle['outcome']=='success' and bool(meta.get('accepted')) and not meta.get('pending')
    if cycle['operation']=='prices':
        entries=meta.get('accepted',[]) if meta.get('type')=='VIC.Coherent.v1' else meta.get('documents',[])
        return any(e.get('operation')=='prices' for e in entries)
    if cycle['operation']=='full' and meta.get('type')=='OneGovCombined.v1':
        return any(key.endswith(':full') and value.get('status')=='accepted'
            for key,value in meta.get('outcomes',{}).items())
    return False

def routine_projection(state,charges,*,now,zone,operations):
    """Pure projection over validated journal events; no bodies, stores or writes."""
    now=utc(now);tz=ZoneInfo(zone);result=summarize(charges,now=now,zone=zone)
    names=set(operations)|{op for op,_ in charges}
    per={op:dict(charged=0,http_responses=0,http_success=0,http_error=0,
        completed_cycles=0,price_publications=0) for op in sorted(names)}
    for op,_ in charges:per[op]['charged']+=1
    days={d['date']:d for d in result['daily']}
    for d in days.values():d.update(http_responses=0,completed_cycles=0,price_publications=0)
    responses=[];requests={}
    for index,event in numbered_events(state):
        if utc(datetime.fromisoformat(event['at']))>now:raise ValueError('future_usage_evidence')
        if event['kind']=='reserve':requests[index]=event.get('endpoint_operation',event['operation'])
        if event['kind']=='response':
            op=requests[event['request']];status=event['status'];responses.append(status)
            per[op]['http_responses']+=1
            per[op]['http_success']+=200<=status<300;per[op]['http_error']+=status>=300
            day=utc(datetime.fromisoformat(event['at'])).astimezone(tz).date().isoformat()
            if day in days:days[day]['http_responses']+=1
    outcomes=Counter();publications=0
    for cycle in state['cycles']:
        outcomes[cycle['outcome']]+=1;op=cycle['operation'];published=price_publication(cycle)
        per[op]['completed_cycles']+=1;per[op]['price_publications']+=published;publications+=published
        day=utc(datetime.fromisoformat(cycle['at'])).astimezone(tz).date().isoformat()
        if day in days:
            days[day]['completed_cycles']+=1;days[day]['price_publications']+=published
    outcomes_tail=[c['outcome'] for c in state['cycles'][-10:]]
    archived=state.get('archived_usage')
    charged=len(charges)
    observed=len(responses)
    success=sum(200<=n<300 for n in responses)
    errors=sum(n>=300 for n in responses)
    completed=len(state['cycles'])
    handoffs=len(state['handoffs'])
    if archived is not None:
        # Preserve civil dates even when the reporting zone changes. A 90-day
        # civil window can start more than 90 UTC days before the report.
        if utc(datetime.fromisoformat(archived['through']))>=now-timedelta(days=RETENTION_DAYS+2):
            raise ValueError('compacted_usage_overlaps_reporting_window')
        for op,counts in archived['per_operation'].items():
            target=per.setdefault(op,dict.fromkeys(('charged','http_responses','http_success',
                'http_error','completed_cycles','price_publications'),0))
            for key in target:
                target[key]+=counts[key]
        charged+=sum(v['charged'] for v in archived['per_operation'].values())
        observed+=sum(v['http_responses'] for v in archived['per_operation'].values())
        success+=sum(v['http_success'] for v in archived['per_operation'].values())
        errors+=sum(v['http_error'] for v in archived['per_operation'].values())
        completed+=sum(v['completed_cycles'] for v in archived['per_operation'].values())
        publications+=sum(v['price_publications'] for v in archived['per_operation'].values())
        handoffs+=archived['transport_handoffs_recorded']
        outcomes.update(archived['recorded_outcomes'])
        outcomes_tail=(archived['processing_outcomes']+outcomes_tail)[-10:]
    result.update(total_requests_charged=charged,http_responses_recorded=observed,
        http_success_responses=success,http_error_responses=errors,
        successful_price_publications=publications,recorded_outcomes=dict(sorted(outcomes.items())),
        completed_processing_cycles=completed,per_operation=per,
        uncertain=max(0,charged-observed),transport_handoffs_recorded=handoffs,
        processing_outcomes=outcomes_tail,
        outcomes=dict(http_success=success,http_error=errors,unknown=max(0,charged-observed)),
        coverage='Totals cover retained journal evidence; daily rows cover 90 days. Responses and price publication cycles are separate recorded facts.')
    return result


def history(hass, *, now=None, zone='UTC'):
    """Executor-only adapter over already-open hosts. Never creates a store.

    Validate journals through their existing accounting parser under its lock.
    Do not restore datasets or read private bodies to render usage history.
    """
    from .fuelcheck_runtime import HOST as FAMILY
    from .provider_runtime import HOST as INDEPENDENT, DEFINITIONS
    from .fuelcheck_connection import DEFINITION
    from .flow_presentation import provider_label
    now = utc(now or datetime.now(UTC))
    ZoneInfo(zone)  # Validate before reading any journal.
    family = hass.data.get(FAMILY)
    host = hass.data.get(INDEPENDENT)
    result = []
    item = {'provider': DEFINITION.service, 'label': provider_label(DEFINITION, DEFINITION.regions),
            'scope': 'Shared FuelCheck journal; NSW/ACT and TAS are not separate allowances.'}
    try:
        if family is None:
            value = unavailable('not_configured')
        else:
            ledger = family.store.ledger()
            b = ledger.budget
            allowance = local_allowance(b.authorization_limit, len(ledger.events), b.period_start, b.period_end, now)
            # Neither a confirmed remaining input nor a published product tier
            # establishes current government-account remaining quota.
            value = summarize([(e['kind'], datetime.fromisoformat(e['at'])) for e in ledger.events],
                              now=now, zone=zone, allowance=allowance)
    except Exception:
        value = unavailable('unknown')
    result.append({**item, **value})
    definitions=DEFINITIONS
    if 'NT' in getattr(host,'options',{}):
        from .nt_runtime import DEFINITION as NT
        definitions=(*definitions,NT)
    for definition in definitions:
        code = definition.regions[0]
        item = {'provider': definition.service, 'label': provider_label(definition, definition.regions),
                'scope': 'Independent provider journal'}
        store = getattr(host, 'stores', {}).get(code)
        try:
            if store is None:
                state = getattr(host, 'states', {}).get(code, {})
                value = unavailable('unknown' if state.get('requires_review') else 'not_configured')
            else:
                with store.io.locked():
                    events, _, _, counts = store._events()
                    g = store.grant
                    allowance = local_allowance(g.total, len(events), g.start, g.end, now,
                                                {op: n - counts.get(op, 0) for op, n in g.limits.items()})
                    value = summarize([(e['operation'], datetime.fromisoformat(e['at'])) for e in events],
                                      now=now, zone=zone, allowance=allowance)
        except Exception:
            value = unavailable('unknown')
        if code == 'WA':
            value['acquisition_status'] = 'off'
        result.append({**item, **value})
    from .routine_policy import KEY as ROUTINE,POLICIES as ROUTINE_POLICIES
    routine=hass.data.get(ROUTINE)
    if routine is not None:
        for code,store in tuple(routine.stores.items()):
            item=next((v for v in result if v['provider']==ROUTINE_POLICIES[code]['service']),None)
            if item is None:
                continue
            try:
                state,charges,ceiling=routine.accounting_snapshot(code)
                value=routine_projection(state,charges,now=now,zone=zone,operations=ROUTINE_POLICIES[code]['operations'])
            except Exception:
                item.update(unavailable('unknown'));continue
            value['local_allowance']={'classification':'rolling_31_day_local_ceiling','limit':ceiling,
                'remaining':max(0,ceiling-sum(now-timedelta(days=31)<at<=now for op,at in charges)),
                'period_status':'rolling','start':(now-timedelta(days=31)).isoformat(),'end':now.isoformat()}
            try:
                enabled=routine.enabled(code)
                blocked=bool(state['pending'] or state['hold'] or code in routine.errors)
                value['acquisition_status']='paused_for_review' if blocked else 'off' if not enabled else 'local_limit_reached' if value['local_allowance']['remaining']==0 else 'scheduled'
                value['refreshing_operation']=routine.refreshing.get(code)
                # This is journal due evidence, not a promised dispatch or quota.
                due=state.get('next_due',{})
                if code=='NT':
                    due={code:datetime.fromisoformat(state['cycles'][-1]['next_due'])} if state['cycles'] else {}
                if code=='VIC':
                    from .vic_beta import bootstrap
                    next_op=bootstrap(state)['next_operation'];due={next_op:due[next_op]} if next_op in due else {}
                value['next_recorded_due_at']=utc(min(due.values())).isoformat() if enabled and not blocked and due and value['local_allowance']['remaining']>0 else None
            except (AttributeError,ValueError,KeyError):
                value['acquisition_status']='not_established';value['next_recorded_due_at']=None
            item.update(value)
    # Cache misses can overlap when two administrators open Stats together.
    with _POLICY_LOCK:
        policies = _policies()
    for item in result:
        policy = policies['providers'].get(item['provider'], {}) if policies else {}
        item['documented_restrictions'] = policy.get('documented_restrictions', [])
        if policies:
            item['policy_notes'] = policy.get('notes', 'Provider numerical limits have not been established.')
        else:
            item['policy_notes'] = 'Packaged provider policy information could not be read. Check the installed component files.'
        item['policy_evidence_reviewed_on'] = policies['evidence_reviewed_on'] if policies else None
    return {'schema': 'fpa.api_usage.v1', 'generated_at': now.isoformat(),
            'providers': result, 'history_provider_requests': 0,
            'retention': '90-day derived view; immutable accounting is not pruned or changed.'}

"""Bounded observed-price models. No network, HA, filesystem or interactive state."""
from copy import deepcopy
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from math import isfinite
from uuid import uuid4

VERSION = 1
MAX_FAVOURITES = 5
MAX_POINTS = 4096
MAX_MONITORS = 20


def instant(value):
    result = datetime.fromisoformat(value)
    if result.utcoffset() is None:
        raise ValueError('aware_time_required')
    return result.astimezone(UTC)


def name(value):
    if type(value) is not str or not 1 <= len(value.strip()) <= 120 or not value.isprintable():
        raise ValueError('invalid_name')
    return value.strip()


def identity(row):
    if row.get('consumer_identity') is not None:return list(row['consumer_identity'])
    return [row[k] for k in ('provider', 'source_domain', 'station_code', 'native_fuel', 'canonical_fuel')]


def favourite_key(identity):
    """Native fuel codes are provenance, not part of the saved product identity."""
    return (*identity[:3], identity[4])


def duplicate_favourite(value, payload):
    identity = payload.get('identity')
    return (type(identity) is list and len(identity) == 5
            and any(item['id'] != payload.get('id')
                    and favourite_key(item['identity']) == favourite_key(identity)
                    for item in value['favourites']))


def split_favourite_aliases(value):
    """Keep the first saved ID and preserve each legacy alias separately."""
    seen = {}
    aliases = {}
    for item in value['favourites']:
        key = favourite_key(item['identity'])
        if key in seen:
            aliases[item['id']] = {'primary': seen[key], 'item': item,
                                  'points': value['history'].get(item['id'], [])}
        else:
            seen[key] = item['id']
    if not aliases:
        return value, aliases
    result = deepcopy(value)
    result['favourites'] = [item for item in result['favourites'] if item['id'] not in aliases]
    for alias in aliases:
        result['history'].pop(alias, None)
    return result, deepcopy(aliases)


def empty(fuel='premium_diesel', radius=30):
    return {'version': VERSION, 'revision': 0, 'monitors': [
        {'id': 'home-default', 'name': 'Home', 'origin': 'home', 'fuel': fuel, 'radius': radius}],
        'favourites': [], 'statistics': None, 'history': {}}


def validate(value, fuels):
    if type(value) is not dict or set(value) != {'version','revision','monitors','favourites','statistics','history'}:
        raise ValueError('monitor_schema')
    if value['version'] != VERSION or type(value['revision']) is not int or value['revision'] < 0:
        raise ValueError('monitor_schema')
    if type(value['monitors']) is not list or len(value['monitors']) > MAX_MONITORS:
        raise ValueError('monitor_limit')
    seen = set()
    for m in value['monitors']:
        if type(m) is not dict or set(m) != {'id','name','origin','fuel','radius'}:
            raise ValueError('monitor_schema')
        if (type(m['id']) is not str or not m['id'] or m['id'] in seen or len(m['id']) > 64
                or type(m['origin']) is not str or not (m['origin']=='home' or m['origin'].startswith('saved:'))
                or m['fuel'] not in fuels or type(m['radius']) not in (int,float)
                or not isfinite(m['radius']) or not 0 < m['radius'] <= 500):
            raise ValueError('invalid_monitor')
        name(m['name']); seen.add(m['id'])
    if type(value['favourites']) is not list or len(value['favourites']) > MAX_FAVOURITES:
        raise ValueError('favourite_limit')
    seen = set(); keys = set()
    for f in value['favourites']:
        if type(f) is not dict or set(f) != {'id','name','identity','retention_days'}:
            raise ValueError('favourite_schema')
        if (type(f['id']) is not str or not f['id'] or f['id'] in seen or len(f['id']) > 64
                or type(f['identity']) is not list or len(f['identity']) != 5
                or any(type(x) is not str or not x or len(x)>256 for x in f['identity'])
                or f['identity'][-1] not in fuels or tuple(f['identity']) in keys
                or type(f['retention_days']) is not int or f['retention_days'] not in (28,90)):
            raise ValueError('invalid_favourite')
        name(f['name']); seen.add(f['id']); keys.add(tuple(f['identity']))
    stats=value['statistics']
    if stats is not None and (type(stats) is not dict or set(stats) != {'fuel','jurisdiction','sensors'}
            or stats['fuel'] not in fuels or stats['jurisdiction'] not in ('AU','NSW','ACT','TAS','QLD','VIC','WA','SA','NT')
            or type(stats['sensors']) is not bool):
        raise ValueError('invalid_statistics')
    history=value['history']
    if type(history) is not dict or set(history)-seen:
        raise ValueError('history_schema')
    for points in history.values():
        if type(points) is not list or len(points)>MAX_POINTS:
            raise ValueError('history_limit')
        last=None
        for point in points:
            if type(point) is not dict or set(point) != {'at','price','source_time','temporal_class','kind'}:
                raise ValueError('history_schema')
            at=instant(point['at'])
            if last is not None and at<=last:raise ValueError('history_time_order')
            last=at
            if point['kind'] not in ('price','gap') or (point['kind']=='gap') != (point['price'] is None):
                raise ValueError('history_schema')
            if point['price'] is not None:
                if type(point['price']) is not str or not Decimal(point['price']).is_finite() or Decimal(point['price'])<=0:
                    raise ValueError('history_price')
            if point['source_time'] is not None and (type(point['source_time']) is not str or len(point['source_time'])>256):
                raise ValueError('history_schema')
            if point['temporal_class'] not in ('current','delayed_24h','delayed','daily_locked','unavailable'):
                raise ValueError('history_schema')
    return value


def mutate(value, operation, payload, fuels):
    result=deepcopy(value)
    if operation in ('monitor_save','favourite_save'):
        collection='monitors' if operation=='monitor_save' else 'favourites'
        item=dict(payload); existing=item.get('id')
        if existing and not any(x['id']==existing for x in result[collection]):
            raise ValueError('item_removed')
        if operation == 'favourite_save':
            if duplicate_favourite(result, item):
                raise ValueError('favourite_duplicate')
            if not existing and len(result['favourites']) >= MAX_FAVOURITES:
                raise ValueError('favourite_limit')
        if not existing:item['id']=uuid4().hex
        result[collection]=[x for x in result[collection] if x['id']!=existing]+[item]
    elif operation in ('monitor_delete','favourite_delete'):
        if set(payload)!={'id'}:raise ValueError('invalid_delete')
        collection='monitors' if operation=='monitor_delete' else 'favourites'
        if not any(x['id']==payload['id'] for x in result[collection]):raise ValueError('item_removed')
        result[collection]=[x for x in result[collection] if x['id']!=payload['id']]
        if collection=='favourites':result['history'].pop(payload['id'],None)
    elif operation=='statistics_save':result['statistics']=dict(payload)
    else:raise ValueError('invalid_monitor_operation')
    result['revision']+=1
    return validate(result,fuels)


def temporal(row):
    if row.get('freshness',{}).get('publication_delayed') or row.get('interpretation')=='delayed':
        return 'delayed_24h' if row.get('temporal',{}).get('publication_delay_hours')==24 else 'delayed'
    return 'daily_locked' if row.get('effective_from') else 'current'


def observe(value, favourite, row, now, *, allowed=True, unavailable=False):
    """Append changes or real availability transitions, never synthetic daily prices."""
    points=value['history'].setdefault(favourite['id'],[])
    cutoff=now-timedelta(days=favourite['retention_days'])
    expired=0
    while expired<len(points) and instant(points[expired]['at'])<cutoff:expired+=1
    if expired:del points[:expired]
    if not allowed:
        # Provider stop-use means hide retained evidence, not silently erase it.
        return False
    if row:
        from .price_measurement import australian_row
        if not australian_row(row):return False
        at=row.get('acquired_utc')
        if not at:return False
        stamp=instant(at)
        if stamp>now:return False
        point={'at':stamp.isoformat(),'price':row['price_exact'],
               'source_time':row.get('source_update_original'),'temporal_class':temporal(row),'kind':'price'}
    elif unavailable:
        point={'at':now.isoformat(),'price':None,'source_time':None,'temporal_class':'unavailable','kind':'gap'}
    else:
        # An expired cache or interrupted refresh is not an unavailable pump.
        # Preserve legacy gaps unchanged; their original causes are not inferable.
        return False
    if points:
        old=points[-1]
        same_price=(old['price'] is None and point['price'] is None) or (old['price'] is not None and point['price'] is not None and Decimal(old['price'])==Decimal(point['price']))
        if instant(point['at'])<=instant(old['at']) or same_price and old['temporal_class']==point['temporal_class']:return False
    points.append(point);del points[:-MAX_POINTS]
    return True


def history_summary(points, now):
    prices=[p for p in points if p['price'] is not None]
    result={'points':points,'observed_min':min((Decimal(p['price']) for p in prices),default=None),
            'observed_max':max((Decimal(p['price']) for p in prices),default=None),
            'last_observed_change':next((after['at'] for before,after in reversed(list(zip(prices,prices[1:]))) if Decimal(before['price'])!=Decimal(after['price'])),None),
            'movement_7_days':None,'movement_28_days':None}
    # Change-only samples are step observations, not daily sampling. Require
    # a genuine observation at/before the comparison boundary and no gap since.
    for days in (7,28):
        boundary=now-timedelta(days=days)
        prior=next((p for p in reversed(points) if instant(p['at'])<=boundary),None)
        current=points[-1] if points else None
        if prior and current and prior['price'] is not None and current['price'] is not None and not any(
                p['kind']=='gap' and instant(p['at'])>instant(prior['at']) for p in points):
            result[f'movement_{days}_days']=Decimal(current['price'])-Decimal(prior['price'])
    return {k:str(v) if isinstance(v,Decimal) else v for k,v in result.items()}


def combined_extrema(groups, now):
    """Reduce cached temporal extrema, not the source dataset; no acquisition.

    The next candidate deadline bounds reuse. Expiry only needs another tiny
    reduction of these groups; the existing coordinator cadence is unchanged.
    """
    from .price_measurement import australian_row
    lows=[]; highs=[]; deadlines=[]
    for group in groups.values():
        for rank, candidates in (('lowest', lows), ('highest', highs)):
            row=group.get(rank)
            if not australian_row(row) or row.get('availability')=='reported_unavailable':continue
            if row.get('effective_from') and instant(row['effective_from'])>now:continue
            if row.get('effective_until') and instant(row['effective_until'])<=now:continue
            limits=[instant(row[key]) for key in ('display_until','effective_until') if row.get(key)]
            deadline=min(limits) if limits else None
            if deadline:
                if deadline<=now:continue
                deadlines.append(deadline)
            candidates.append(row)
    price=lambda row:Decimal(row['price_exact'])
    return ({'lowest':min(lows,key=price) if lows else None,
             'highest':max(highs,key=price) if highs else None},
            min(deadlines).isoformat() if deadlines else None)

"""Cautious relative-price flags. Never admission, ranking or corrected source data."""
from collections import defaultdict
from datetime import UTC
from decimal import Decimal
from math import floor, isfinite
from statistics import median


def flags(rows):
    """O(n) grouping and one sort per group, once per immutable generation.

    Same provider, fuel, temporal class, UTC acquisition day and one-degree cell.
    At least five distinct stations are required. Grid edges may lack comparators;
    no flag means unassessed, never a guarantee. Cross-border stations are allowed.
    """
    groups=defaultdict(dict)
    for row in rows:
        point=row.location
        lat=getattr(point,'latitude',None);lon=getattr(point,'longitude',None)
        stamp=getattr(row.envelope,'finished_at',None) or getattr(row.envelope,'finished',None)
        if (not all(type(v) in (int,float) and isfinite(v) for v in (lat,lon))
                or stamp is None or stamp.utcoffset() is None or not row.price.is_finite() or row.price<=0):
            continue
        key=(row.provider,row.canonical,row.kind,stamp.astimezone(UTC).date(),floor(lat),floor(lon))
        groups[key].setdefault(row.station_code,row)
    result={}
    for stations in groups.values():
        if len(stations)<5:continue
        peers=list(stations.values());middle=median(r.price for r in peers)
        deviation=median(abs(r.price-middle) for r in peers)
        # Require both a large relative deviation and a robust dispersion outlier.
        spread=max(middle*Decimal('0.5'),deviation*6)
        for row in peers:
            if abs(row.price-middle)>spread:
                result[id(row)]={'status':'unusual_reported_price','direction':'low' if row.price<middle else 'high',
                    'comparators':len(peers)-1,'method':'same-provider-fuel-period-cell-median-v1',
                    'message':'Unusual reported price — check with the station. Source value is unchanged.'}
    return result

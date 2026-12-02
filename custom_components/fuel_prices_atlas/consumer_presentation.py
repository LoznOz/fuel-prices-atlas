"""Read-only consumer capabilities and geographic scope; never acquisition demand.

Connector data owns coverage and publication meaning. No origin is retained and
no history, grant or transport is accessed by this module.
"""
from functools import lru_cache
from .core_bridge import core_module

# Connector declarations, not UI jurisdiction branches. Future connectors can
# supply coverage_jurisdictions or coverage_global in their status metadata.
SOURCE_COVERAGE = {
    'NSW': ('NSW', 'ACT'), 'ACT': ('ACT',), 'TAS': ('TAS',),
    'QLD': ('QLD',), 'VIC': ('VIC',), 'WA': ('WA',), 'NT': ('NT',),
}


@lru_cache(maxsize=1)
def geometry():
    return core_module('geometry_runtime').ABSJurisdictionGeometry()


def home_jurisdiction(point):
    """Use the packaged boundary dataset and decline ambiguous border points."""
    circle = core_module('provider_relevance').SearchCircle(point.latitude, point.longitude, .001)
    matches = [code for code in ('ACT','NSW','NT','QLD','SA','TAS','VIC','WA')
               if geometry().intersects_circle(code, circle)]
    return matches[0] if len(matches) == 1 else None


def freshness(row):
    """Publication delay is separate from cache age; preserve original times."""
    return {'publication_delayed': row.kind == 'delayed',
            'observation_original': row.raw_source_time,
            'publication_time': None}


def eligibility_mode(row, mode):
    if mode != 'unified':
        return mode
    return 'delayed' if freshness(row)['publication_delayed'] else 'current'


def scope(domains, origin, radius, intersects=None):
    circle = core_module('provider_relevance').SearchCircle(origin.latitude, origin.longitude, radius)
    intersects = intersects or geometry().intersects_circle
    result = {}
    for code, value in domains.items():
        regions = value.get('coverage_jurisdictions', SOURCE_COVERAGE.get(code))
        if regions and not any(intersects(r, circle) for r in regions):
            continue
        # Undeclared global/future source geography is unknown, never guessed
        # from station presence. Such a connector may explicitly declare global.
        item = dict(value)
        recovery = item.get('recovery')
        if recovery:
            affected = [m for m in recovery.get('affected_members', ())
                        if not SOURCE_COVERAGE.get(m) or any(intersects(r, circle)
                                                           for r in SOURCE_COVERAGE[m])]
            item['recovery'] = {**recovery, 'affected_members': affected}
        result[code] = item
    return result


def search_state(domains, count):
    if count:
        return 'prices_available'
    if any(value.get('coverage_status') in ('metropolitan_only','coverage_unverified') for value in domains.values()):
        return 'partial_coverage'
    if any(v.get('cache_state') in ('missing', 'expired', 'unknown_acquisition', 'future_acquisition')
           or v.get('recovery', {}).get('affected_members') for v in domains.values()):
        return 'prices_unavailable'
    return 'no_matching_stations'

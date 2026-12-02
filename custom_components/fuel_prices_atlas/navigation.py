"""Destination projection only; never routes, geocodes or acquires data."""
import math


def destination(row):
    """Bind an admitted source station point to its existing identity.

    Source-record validation is not an independent survey/entrance guarantee.
    Unknown provenance and the Null Island placeholder fail closed for handoff,
    without changing price eligibility, interpretation or Core order.
    """
    point = row.location
    latitude = getattr(point, 'latitude', None)
    longitude = getattr(point, 'longitude', None)
    if (not all(type(v) in (int, float) and math.isfinite(v)
                for v in (latitude, longitude))
            or not -90 <= latitude <= 90 or not -180 <= longitude <= 180
            or (latitude, longitude) == (0, 0)
            or row.original is None or not row.station_code or not row.source_domain):
        return None
    return {'station_key': row.station_fingerprint, 'provider': row.provider, 'station_code': row.station_code,
            'source_domain': row.source_domain, 'latitude': latitude,
            'longitude': longitude, 'coordinate_basis': 'provider_station_record'}

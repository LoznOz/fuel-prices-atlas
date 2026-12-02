"""NSW consumer-v2 compatibility v2: opt-in provisional interpretation only.

No transport, file access, clock, canonical publication or geographic ranking.
Raw bytes/fields remain private; separate types carry assumptions, never a fake
source unit, UTC event, geographic state or durable canonical identity.
"""
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
import hashlib
import json
import re

from ..exact_prices import PriceBasis
from ..models import Coordinates
from ..provisional_prices import ProvisionalPrice
from ..providers.nsw_tas import _CANONICAL

# Existing explicit FPA mapping; non-litre products require separate basis evidence.
LIQUID_CODES = frozenset(('U91','P95','P98','E10','E85','DL','PDL','B20','LPG'))
def canonical_for(code):
    return _CANONICAL[code].value if code in _CANONICAL else None

PROFILE_ID = 'fuelcheck.nsw-consumer-v2.provisional'
PROFILE_VERSION = '2'
CHECKPOINT_SCHEMA = 'fpa.provisional.nsw-v2.reference.v2'
SOURCE_DOMAIN = 'nsw-side-including-act'
FULL_OPERATION = 'GET /FuelPriceCheck/v2/fuel/prices?states=NSW'
ID = re.compile(r'(?:0|[1-9][0-9]*)\Z', re.ASCII)
TIMES = ((re.compile(r'\d{2}/\d{2}/\d{4} \d{2}:\d{2}:\d{2}\Z', re.ASCII), '%d/%m/%Y %H:%M:%S'),
         (re.compile(r'\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}\Z', re.ASCII), '%Y-%m-%d %H:%M:%S'))
EXPLANATION = ('Provisional NSW prices: we interpret FuelCheck values as cents per litre using the working v2 integration convention. '
               'These are archived prices from the stated acquisition time; source-update timezone and current stock are unknown. '
               'Live pump price & availability are not confirmed.')


class CompatibilityError(ValueError):
    """Closed safe error code; no input/exception text."""


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def unique(items):
    result = {}
    for key, value in items:
        if key in result:
            raise CompatibilityError('duplicate_json_member')
        result[key] = value
    return result


def invalid_constant(_):
    raise CompatibilityError('nonfinite_json_constant')


def parse(raw):
    if type(raw) is not bytes or not 0 < len(raw) <= 32 * 1024 * 1024:
        raise CompatibilityError('invalid_body_size_or_type')
    try:
        value = json.loads(raw.decode('utf-8-sig'), parse_float=Decimal,
                           object_pairs_hook=unique, parse_constant=invalid_constant)
    except (ValueError, UnicodeError, RecursionError):
        raise CompatibilityError('invalid_json_document') from None
    if type(value) is not dict or set(value) != {'stations', 'prices'} or any(
            type(value[key]) is not list for key in ('stations', 'prices')):
        raise CompatibilityError('unsupported_full_shape')
    return value


def code(value):
    return value if type(value) is str and ID.fullmatch(value) else None


def reference(value):
    # Compatible integer/string representation, never bool/float/wrapper/padding.
    return str(value) if type(value) is int and value >= 0 else code(value)


def wall_time(value):
    if type(value) is not str:
        return None
    for pattern, fmt in TIMES:
        if pattern.fullmatch(value):
            try:
                return datetime.strptime(value, fmt)  # deliberately no timezone
            except ValueError:
                return None
    return None


@dataclass(frozen=True, slots=True)
class Acquisition:
    body_sha256: str
    started_at: datetime | None
    finished_at: datetime | None
    operation: str = FULL_OPERATION

    def __post_init__(self):
        if type(self.body_sha256) is not str or not re.fullmatch('[0-9a-f]{64}', self.body_sha256):
            raise CompatibilityError('invalid_source_digest')
        if self.operation != FULL_OPERATION:
            raise CompatibilityError('unsupported_operation_domain')
        a, b = self.started_at, self.finished_at
        if (a is None) != (b is None) or (a is not None and
                (type(a) is not datetime or type(b) is not datetime or a.utcoffset() is None or b.utcoffset() is None or a > b)):
            raise CompatibilityError('invalid_acquisition_interval')


@dataclass(frozen=True, slots=True)
class Dataset:
    observations: tuple[ProvisionalPrice, ...] = field(repr=False)
    acquisition: Acquisition
    source_prices: int
    source_stations: int
    not_selected: int
    rejected: tuple[tuple[str, int], ...]
    rejected_stations: int
    raw_source: bytes = field(repr=False)
    profile_id: str = PROFILE_ID
    profile_version: str = PROFILE_VERSION

    def safe_summary(self):
        return {'profile': self.profile_id, 'version': self.profile_version,
                'source_prices': self.source_prices, 'source_stations': self.source_stations,
                'provisional_prices': len(self.observations), 'by_native_product': dict(Counter(r.native_product for r in self.observations)), 'not_selected': self.not_selected,
                'rejected_prices': dict(self.rejected), 'rejected_stations': self.rejected_stations,
                'fully_verified_prices': 0, 'canonical_prices_written': 0,
                'provider_requests': 0, 'source_timezone': 'unknown', 'availability': 'unknown'}


def build_dataset(raw, acquisition):
    if type(acquisition) is not Acquisition:
        raise TypeError('Typed source acquisition required')
    acquisition.__post_init__()
    if digest(raw) != acquisition.body_sha256:
        raise CompatibilityError('source_integrity_mismatch')
    data = parse(raw)
    stations, prices = data['stations'], data['prices']
    counts = Counter(code(s.get('code')) for s in stations if type(s) is dict)
    catalogue, rejected_stations = {}, 0
    for row in stations:
        key = code(row.get('code')) if type(row) is dict else None
        loc = row.get('location') if type(row) is dict else None
        valid = (key is not None and counts[key] == 1 and row.get('state') == 'NSW'
                 and type(row.get('name')) is str and bool(row['name'].strip())
                 and type(row.get('address')) is str and bool(row['address'].strip()) and type(loc) is dict)
        if valid:
            lat, lon = loc.get('latitude'), loc.get('longitude')
            valid = (type(lat) in (int, Decimal) and type(lon) in (int, Decimal)
                     and Decimal(lat).is_finite() and Decimal(lon).is_finite()
                     and -90 <= lat <= 90 and -180 <= lon <= 180)
        if not valid:
            rejected_stations += 1
            continue
        # A changed catalogue fingerprint gives a different provisional key.
        # No cross-snapshot canonical identity or migration is asserted.
        identity = json.dumps([key, row['name'], row['address'], str(lat), str(lon)], ensure_ascii=True).encode()
        catalogue[key] = row, Coordinates(float(lat), float(lon)), digest(identity)
    keys = Counter((reference(p.get('stationcode')), p.get('fueltype')) for p in prices
                   if type(p) is dict and type(p.get('fueltype')) is str)
    output, rejected, not_selected = [], Counter(), 0
    for index, row in enumerate(prices):
        if type(row) is not dict or type(row.get('fueltype')) is not str:
            rejected['malformed_price_record'] += 1
            continue
        if row['fueltype'] not in _CANONICAL:
            not_selected += 1
            continue
        if row['fueltype'] not in LIQUID_CODES:
            rejected['mapped_non_litre_basis_requires_evidence'] += 1
            continue
        key, amount = reference(row.get('stationcode')), row.get('price')
        stamp = wall_time(row.get('lastupdated'))
        reason = None
        if key is None or key not in catalogue:
            reason = 'invalid_or_ambiguous_station_join'
        elif keys[(key, row['fueltype'])] != 1:
            reason = 'duplicate_station_product'
        elif type(row.get('state')) is not str or row['state'] != 'NSW':
            reason = 'source_domain_conflict'
        elif any(k in row for k in ('status', 'availability', 'isavailable')):
            # Withhold all new status encodings rather than infer positive stock.
            reason = 'availability_or_status_requires_new_binding'
        elif type(amount) not in (int, Decimal) or not Decimal(amount).is_finite() or Decimal(amount) <= 0:
            reason = 'invalid_or_nonpositive_price'
        elif len(Decimal(amount).as_tuple().digits) > 20 or Decimal(amount).as_tuple().exponent not in (-1, 0):
            reason = 'unsupported_price_precision_or_size'
        elif ('currency' in row and row['currency'] != 'AUD') or ('priceunit' in row and row['priceunit'] != 'litre'):
            reason = 'conflicting_or_unknown_price_basis'
        elif stamp is None:
            reason = 'invalid_or_unsupported_source_time'
        if reason:
            rejected[reason] += 1
            continue
        station, point, fingerprint = catalogue[key]
        output.append(ProvisionalPrice(provider='fuelcheck', source_domain=SOURCE_DOMAIN, station_code=key,
            station_fingerprint=fingerprint, station_name=station['name'], source_address=station['address'], location=point,
            native_product=row['fueltype'], profile_id=PROFILE_ID, profile_version=PROFILE_VERSION,
            snapshot_sha256=acquisition.body_sha256, source_index=index, raw_amount=Decimal(amount),
            multiplier=Decimal('0.01'), basis=PriceBasis('AUD', Decimal('1'), 'L'),
            raw_source_time=row['lastupdated'], source_wall_time=stamp,
            acquisition_started_at=acquisition.started_at, acquisition_finished_at=acquisition.finished_at))
    return Dataset(tuple(output), acquisition, len(prices), len(stations), not_selected,
                   tuple(sorted(rejected.items())), rejected_stations, raw)


def checkpoint(dataset):
    """Reference-only checkpoint: no private body, station data or enable flag.

    Restore needs the independently retained original bytes and trusted original
    acquisition. A checksum is integrity evidence, not a signature or HTTP proof.
    """
    if type(dataset) is not Dataset:
        raise TypeError('Provisional dataset required')
    a = dataset.acquisition
    payload = {'schema': CHECKPOINT_SCHEMA, 'profile': PROFILE_ID, 'version': PROFILE_VERSION,
               'source_sha256': a.body_sha256, 'operation': a.operation,
               'started_at': a.started_at.isoformat() if a.started_at else None,
               'finished_at': a.finished_at.isoformat() if a.finished_at else None}
    raw = json.dumps(payload, sort_keys=True, separators=(',', ':')).encode()
    return json.dumps({'payload': payload, 'sha256': digest(raw)}, sort_keys=True).encode()


def restore_checkpoint(raw_checkpoint, *, original_raw, original_acquisition):
    dataset = build_dataset(original_raw, original_acquisition)
    if type(raw_checkpoint) is not bytes or raw_checkpoint != checkpoint(dataset):
        raise CompatibilityError('checkpoint_profile_or_lineage_mismatch')
    return dataset  # querying is still disabled by default

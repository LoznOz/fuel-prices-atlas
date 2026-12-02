"""Explicit provisional values and provider-independent local ranking.

No verified observation subclass, canonical repository write, provider transport,
timezone inference or implicit enablement. Geometry and tie ordering match the
existing exact Core query; provisional values cannot enter that query by type.
"""
from .timezones import _utc_instant, _elapsed
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from decimal import Decimal
from enum import StrEnum
import math

from .exact_prices import PriceBasis, multiply_exact
from .fixtures import _distance_km
from .models import Coordinates


class Interpretation(StrEnum):
    VERIFIED = 'verified_interpretation'
    PROVISIONAL = 'provisional_interpretation'
    REJECTED = 'rejected_or_ambiguous'


def _text(value):
    return type(value) is str and bool(value.strip()) and len(value) <= 2048


def _aware(value):
    return type(value) is datetime and value.utcoffset() is not None


def _point(value):
    return type(value) is Coordinates and all(type(v) in (int, float) and math.isfinite(v)
        for v in (value.latitude, value.longitude)) and -90 <= value.latitude <= 90 and -180 <= value.longitude <= 180


@dataclass(frozen=True, slots=True, kw_only=True)
class ProvisionalPrice:
    provider: str
    source_domain: str
    station_code: str
    station_fingerprint: str
    station_name: str = field(repr=False)
    source_address: str = field(repr=False)
    location: Coordinates = field(repr=False)
    native_product: str
    profile_id: str
    profile_version: str
    snapshot_sha256: str
    source_index: int
    raw_amount: Decimal = field(repr=False)
    multiplier: Decimal = field(repr=False)
    basis: PriceBasis
    raw_source_time: str = field(repr=False)
    source_wall_time: datetime = field(repr=False)
    acquisition_started_at: datetime | None
    acquisition_finished_at: datetime | None
    interpretation: Interpretation = field(default=Interpretation.PROVISIONAL, init=False)
    source_time_zone: None = field(default=None, init=False)
    source_instant: None = field(default=None, init=False)
    source_time_meaning: str = field(default='unknown', init=False)
    availability: str = field(default='unknown', init=False)
    presence: str = field(default='supplied_full_snapshot', init=False)

    def __post_init__(self):
        for value in (self.provider, self.source_domain, self.station_code, self.station_fingerprint,
                      self.station_name, self.source_address, self.native_product, self.profile_id,
                      self.profile_version, self.snapshot_sha256, self.raw_source_time):
            if not _text(value):
                raise ValueError('Invalid provisional text')
        if type(self.raw_amount) is not Decimal or not self.raw_amount.is_finite() or self.raw_amount <= 0:
            raise ValueError('Positive exact provisional amount required')
        if type(self.multiplier) is not Decimal or not self.multiplier.is_finite() or self.multiplier <= 0:
            raise ValueError('Exact positive scale required')
        if type(self.basis) is not PriceBasis or not _point(self.location):
            raise ValueError('Invalid provisional basis or geometry')
        if type(self.source_index) is not int or self.source_index < 0:
            raise ValueError('Invalid provisional source reference')
        if type(self.source_wall_time) is not datetime or self.source_wall_time.tzinfo is not None:
            raise ValueError('Unknown-zone source wall time must remain naive')
        start, end = self.acquisition_started_at, self.acquisition_finished_at
        if (start is None) != (end is None) or (start is not None and
                (not _aware(start) or not _aware(end) or _utc_instant(start) > _utc_instant(end))):
            raise ValueError('Invalid acquisition interval')

    @property
    def price(self):
        return multiply_exact(self.raw_amount, self.multiplier)

    @property
    def identity(self):
        # This is a provisional key only; it is never a canonical station ID.
        return self.provider, self.source_domain, self.station_code, self.station_fingerprint


@dataclass(frozen=True, slots=True, kw_only=True)
class ProvisionalPolicy:
    enabled: bool = False
    approval_reference: str | None = None
    purpose: str = 'offline_review'
    profile_id: str | None = None
    profile_version: str | None = None
    as_of: datetime | None = None
    maximum_acquisition_age: timedelta | None = None

    def __post_init__(self):
        if type(self.enabled) is not bool:
            raise ValueError('Explicit boolean enablement required')
        if self.enabled and (not _text(self.approval_reference) or self.purpose != 'offline_review'
                or not _text(self.profile_id) or not _text(self.profile_version) or not _aware(self.as_of)
                or type(self.maximum_acquisition_age) is not timedelta
                or self.maximum_acquisition_age <= timedelta(0)):
            raise ValueError('Explicit reviewed purpose, profile, clock and cache policy required')


@dataclass(frozen=True, slots=True)
class ProvisionalRank:
    observation: ProvisionalPrice = field(repr=False)
    distance_km: float


@dataclass(frozen=True, slots=True)
class ProvisionalQuery:
    results: tuple[ProvisionalRank, ...]
    eligible_count: int
    exclusions: tuple[tuple[str, int], ...]
    verified_canonical_results: int = 0


def rank_provisional(observations, *, centre, radius_km, policy=ProvisionalPolicy(),
                     ranking='cheapest', limit=5):
    """Strict circle; exact amount, unrounded distance and existing Core tie keys.

    A cache-age limit is an explicitly selected application review policy, not
    a provider validity guarantee or a source-update-age calculation. Unchanged
    source wall times never become expired simply because their text is old.
    """
    if type(policy) is not ProvisionalPolicy:
        raise TypeError('Typed provisional policy required')
    if not _point(centre) or type(radius_km) not in (int, float) or not math.isfinite(radius_km) or radius_km < 0:
        raise ValueError('Invalid query geometry')
    if ranking not in ('nearest', 'cheapest') or type(limit) is not int or not 1 <= limit <= 100:
        raise ValueError('Invalid provisional ordering or limit')
    rows = tuple(observations)
    if any(type(row) is not ProvisionalPrice for row in rows):
        raise TypeError('Provisional values cannot mix with verified or legacy observations')
    if not policy.enabled:
        return ProvisionalQuery((), 0, (('profile_disabled', len(rows)),) if rows else ())
    # Count aliases before eligibility so a stale/conflicting sibling cannot
    # make a second same-key row appear uniquely authoritative.
    keys = Counter((r.provider, r.source_domain, r.station_code, r.native_product) for r in rows)
    rejected, accepted = Counter(), []
    for row in rows:
        row.__post_init__()
        reason = None
        if row.profile_id != policy.profile_id or row.profile_version != policy.profile_version:
            reason = 'incompatible_profile'
        elif keys[(row.provider, row.source_domain, row.station_code, row.native_product)] != 1:
            reason = 'conflicting_station_observations'
        elif row.acquisition_finished_at is None:
            reason = 'unknown_acquisition_time'
        elif _utc_instant(row.acquisition_finished_at) > _utc_instant(policy.as_of):
            reason = 'acquisition_after_query'
        elif _elapsed(policy.as_of, row.acquisition_finished_at) > policy.maximum_acquisition_age:
            reason = 'expired_acquisition'
        if reason:
            rejected[reason] += 1
            continue
        distance = _distance_km(centre, row.location)
        if distance > radius_km:
            rejected['outside_radius'] += 1
            continue
        accepted.append(ProvisionalRank(row, distance))
    return ProvisionalQuery(_ordered_provisional(accepted,ranking=ranking,limit=limit), len(accepted), tuple(sorted(rejected.items())))


def _ordered_provisional(accepted, *, ranking, limit):
    # A query never compares different monetary bases under the same profile.
    if len({r.observation.basis for r in accepted}) > 1:
        raise ValueError('Incompatible provisional price bases')
    from .cached_ordering import ordered
    return tuple(ProvisionalRank(row,distance) for row,distance in ordered(
        ((item.observation,item.distance_km) for item in accepted),ranking=ranking,limit=limit))

"""Pure exact query. It neither acquires data nor asserts complete coverage."""
from collections import Counter
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
import math

from .core_contract import DataFreshness, ProviderStatus, SearchResponse, SearchResult
from .exact_prices import ExactPriceError, PriceBasis, validate_exact_observation
from .fixtures import FreshnessState, _distance_km
from .models import CanonicalProduct, TemporalClass
from .search_orchestration import ContributionKind, ProviderSearchOutcome
from .exact_admission import DelayedEligibilityPolicy


class ExclusionReason(StrEnum):
    LEGACY = "legacy_or_invalid_exact"
    BASIS = "incompatible_basis"
    PRODUCT = "unmapped_or_different_product"
    PROVIDER = "provider_not_contributing"
    UNAVAILABLE = "explicitly_unavailable"
    EXPIRED = "expired"
    TEMPORAL = "not_current_or_source_unknown"
    GEOMETRY = "invalid_geometry"
    OUTSIDE = "outside_radius"
    CONFLICT = "conflicting_station_observations"
    DELAYED_POLICY = "delayed_policy_not_satisfied"
    REPORTED_STATUS = "reported_availability_required"


@dataclass(frozen=True, slots=True)
class ExactQueryResult:
    response: SearchResponse
    exclusions: tuple[tuple[int, ExclusionReason], ...]
    exclusion_counts: tuple[tuple[ExclusionReason, int], ...]
    provider_outcomes: tuple[ProviderSearchOutcome, ...]
    coverage_complete: None = None
    temporal_policy_id: str = 'current-only-v1'

    @property
    def results(self):
        return self.response.results

    @property
    def temporal_counts(self):
        return tuple(sorted(Counter(r.observation.temporal_class.value for r in self.results).items()))

    @property
    def acquisition_kind_counts(self):
        return tuple(sorted(Counter(r.observation.provenance.admission_receipt.acquisition_kind for r in self.results
            if r.observation.provenance.admission_receipt is not None).items()))


def _coordinates(point):
    if not hasattr(point, "latitude") or not hasattr(point, "longitude"):
        return False
    return all(type(v) in (int, float) and math.isfinite(v) for v in (point.latitude, point.longitude)) and (
        -90 <= point.latitude <= 90 and -180 <= point.longitude <= 180)


def _search_exact(candidates, *, centre, radius_km, basis: PriceBasis,
                          provider_outcomes: tuple[ProviderSearchOutcome, ...],
                          canonical_product: CanonicalProduct | None = None,
                          native_product: tuple[str, str] | None = None,
                          boundary_tolerance_km=0.001, delayed_policy=None, ranking='cheapest') -> ExactQueryResult:
    """Explicit selection/basis; preserve eligibility and D-03 exact-path ties.

    Failed current acquisition may contribute only through an explicitly supplied
    cached contribution, as in the existing cache contract. Native scope is still
    unknown: the response never strengthens this into area-wide completeness.
    """
    if type(basis) is not PriceBasis:
        raise ExactPriceError("Exact query requires a basis")
    if delayed_policy is not None:
        if type(delayed_policy) is not DelayedEligibilityPolicy:raise ExactPriceError('Typed delayed eligibility required')
        delayed_policy.validate()
    if (canonical_product is None) == (native_product is None):
        raise ExactPriceError("Choose canonical or provider-native product")
    if canonical_product is not None and type(canonical_product) is not CanonicalProduct:
        raise ExactPriceError("Invalid canonical selection")
    if native_product is not None and (type(native_product) is not tuple or len(native_product) != 2
        or any(type(v) is not str or not v.strip() for v in native_product)):
        raise ExactPriceError("Invalid native selection")
    if (type(provider_outcomes) is not tuple or
        any(type(o) is not ProviderSearchOutcome or type(o.provider) is not str or not o.provider.strip()
            for o in provider_outcomes) or
        len({o.provider for o in provider_outcomes}) != len(provider_outcomes)):
        raise ExactPriceError("Explicit unique provider outcomes required")
    if any(type(o.configured) is not bool or type(o.succeeded) not in (bool, type(None))
           or type(o.contribution) is not ContributionKind for o in provider_outcomes):
        raise ExactPriceError("Invalid provider contribution evidence")
    if not _coordinates(centre) or type(radius_km) not in (int, float) or not math.isfinite(radius_km) or radius_km < 0:
        raise ExactPriceError("Invalid search geometry")
    if (type(boundary_tolerance_km) not in (int, float) or not math.isfinite(boundary_tolerance_km)
        or not 0 <= boundary_tolerance_km <= 0.01):
        raise ExactPriceError("Invalid boundary tolerance")
    outcomes = {o.provider: o for o in provider_outcomes}
    accepted, rejected, selected_keys = [], [], Counter()
    for index, item in enumerate(candidates):
        p, reason = item.observation, None
        freshness=item.freshness
        try:
            if type(p.price) is not Decimal:
                raise ExactPriceError("Legacy observation")
            validate_exact_observation(p)
        except (ExactPriceError, TypeError, AttributeError):
            reason = ExclusionReason.LEGACY
        if reason is None:
            # Count structurally valid selected observations before freshness or
            # availability filtering, so an unusable conflicting sibling cannot
            # silently make a different row look uniquely authoritative.
            selected = (p.basis == basis and not p.product.is_search_group and
                ((canonical_product is not None and p.product.canonical is canonical_product) or
                 (native_product is not None and (p.provider, p.product.native_code) == native_product)))
            if selected:
                selected_keys[(p.provider, p.provenance.namespace, p.station_id)] += 1
            if p.basis != basis:
                reason = ExclusionReason.BASIS
            elif (p.product.is_search_group or
                  (canonical_product is not None and p.product.canonical is not canonical_product) or
                  (native_product is not None and (p.provider, p.product.native_code) != native_product)):
                reason = ExclusionReason.PRODUCT
            elif p.provider not in outcomes or not outcomes[p.provider].may_rank:
                reason = ExclusionReason.PROVIDER
            elif item.availability is False:
                reason = ExclusionReason.UNAVAILABLE
            elif item.freshness is FreshnessState.EXPIRED:
                reason = ExclusionReason.EXPIRED
            elif type(item.freshness) is not FreshnessState or type(item.availability) not in (bool, type(None)):
                reason = ExclusionReason.LEGACY
            elif delayed_policy is None:
                if p.temporal_class is not TemporalClass.CURRENT or p.provenance.source_instant is None:
                    reason = ExclusionReason.TEMPORAL
            else:
                try:
                    freshness=delayed_policy.assess(p,item.station)
                    if item.availability is not True:reason=ExclusionReason.REPORTED_STATUS
                    elif freshness is FreshnessState.EXPIRED:reason=ExclusionReason.EXPIRED
                    elif item.freshness is FreshnessState.STALE:freshness=FreshnessState.STALE
                except (ExactPriceError,TypeError,AttributeError):reason=ExclusionReason.DELAYED_POLICY
            if reason is None and (
                item.station.provider != p.provider or item.station.native_id != p.station_id
                or not _coordinates(item.station.location) or type(item.station.name) is not str):
                reason = ExclusionReason.GEOMETRY
        if reason is None:
            distance = _distance_km(centre, item.station.location)
            if distance > radius_km + boundary_tolerance_km:
                reason = ExclusionReason.OUTSIDE
        if reason is not None:
            rejected.append((index, reason))
        else:
            accepted.append((index, item, distance, freshness))
    output = []
    for index, item, distance, freshness in accepted:
        p = item.observation
        if selected_keys[(p.provider, p.provenance.namespace, p.station_id)] > 1:
            rejected.append((index, ExclusionReason.CONFLICT))
        else:
            output.append(SearchResult(item.station, p, distance, DataFreshness(freshness.value)))
    def order(r):
        leading=(r.observation.price,r.straight_line_distance_km) if ranking=='cheapest' else (r.straight_line_distance_km,r.observation.price)
        return (*leading,r.station.name.casefold(),r.observation.provider,r.observation.provenance.namespace,
            r.observation.station_id,r.observation.product.native_code)
    output.sort(key=order)
    counts = Counter(reason for _, reason in rejected)
    statuses = tuple(ProviderStatus(o.provider, o.succeeded is True) for o in provider_outcomes)
    return ExactQueryResult(SearchResponse(tuple(output), statuses, False), tuple(sorted(rejected)[:32]),
                            tuple(sorted(counts.items())), provider_outcomes,
                            temporal_policy_id=delayed_policy.policy_id if delayed_policy is not None else 'current-only-v1')


def search_exact_cheapest(candidates, *, centre, radius_km, basis:PriceBasis,
                          provider_outcomes:tuple[ProviderSearchOutcome,...],
                          canonical_product:CanonicalProduct|None=None, native_product:tuple[str,str]|None=None,
                          boundary_tolerance_km=0.001, delayed_policy:DelayedEligibilityPolicy|None=None)->ExactQueryResult:
    """Existing CURRENT-only default; explicit policy selects DELAYED only."""
    return _search_exact(candidates,centre=centre,radius_km=radius_km,basis=basis,provider_outcomes=provider_outcomes,
        canonical_product=canonical_product,native_product=native_product,boundary_tolerance_km=boundary_tolerance_km,
        delayed_policy=delayed_policy,ranking='cheapest')


def search_exact_nearest(candidates, *, centre, radius_km, basis:PriceBasis,
                         provider_outcomes:tuple[ProviderSearchOutcome,...],
                         canonical_product:CanonicalProduct|None=None, native_product:tuple[str,str]|None=None,
                         boundary_tolerance_km=0.001, delayed_policy:DelayedEligibilityPolicy|None=None)->ExactQueryResult:
    """Same eligibility/geometry; distance, exact amount, then existing identity ties."""
    return _search_exact(candidates,centre=centre,radius_km=radius_km,basis=basis,provider_outcomes=provider_outcomes,
        canonical_product=canonical_product,native_product=native_product,boundary_tolerance_km=boundary_tolerance_km,
        delayed_policy=delayed_policy,ranking='nearest')

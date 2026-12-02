from __future__ import annotations
from dataclasses import dataclass
from enum import StrEnum
from typing import Iterable

from .coverage import SpatialCompleteness, ProviderCoverage, SearchCoverage, SearchResultMeta
from .fixtures import SearchPrice, SearchResult as RankedSearchResult, search_cheapest
from .models import Coordinates, ProviderId
from .provider_relevance import CoverageGeometry, JurisdictionCoverage, SearchCircle, relevant_providers


class SearchClaim(StrEnum):
    AREA_CHEAPEST = "area_cheapest"
    AVAILABLE_DATA_CHEAPEST = "available_data_cheapest"
    NO_MATCH_FOUND = "no_match_found"

class ContributionKind(StrEnum):
    LIVE = "live"
    CACHED_FRESH = "cached_fresh"
    CACHED_STALE = "cached_stale"
    NONE = "none"


@dataclass(frozen=True, slots=True)
class ProviderSearchOutcome:
    provider: ProviderId
    configured: bool
    succeeded: bool | None
    reason: str | None = None
    contribution: ContributionKind = ContributionKind.LIVE
    spatial_completeness: SpatialCompleteness = SpatialCompleteness.UNVERIFIED

    @property
    def may_rank(self) -> bool:
        return self.configured and self.contribution in {
            ContributionKind.LIVE,
            ContributionKind.CACHED_FRESH,
            ContributionKind.CACHED_STALE,
        } and (self.succeeded is True or self.contribution is not ContributionKind.LIVE)

    @property
    def coverage(self) -> ProviderCoverage:
        # Retain acquisition outcome independently of cached ranking eligibility.
        return ProviderCoverage(self.provider,self.configured,self.succeeded,self.reason,
            self.spatial_completeness,contribution_can_complete=self.contribution in {
                ContributionKind.LIVE,ContributionKind.CACHED_FRESH})

    @property
    def proves_complete(self) -> bool:
        return self.coverage.proves_complete


@dataclass(frozen=True, slots=True)
class OrchestratedSearchResult:
    ranked: tuple[RankedSearchResult, ...]
    meta: SearchResultMeta
    claim: SearchClaim
    headline: str


def _coverage_rows(relevant: frozenset[ProviderId], outcomes: Iterable[ProviderSearchOutcome]) -> tuple[ProviderCoverage, ...]:
    by_id = {o.provider: o for o in outcomes}
    rows=[]
    for pid in sorted(relevant, key=str):
        o=by_id.get(pid)
        if o is None:
            rows.append(ProviderCoverage(pid, False, None, "not_configured"))
        else:
            rows.append(o.coverage)
    return tuple(rows)


def _headline(*, radius_km: float, has_results: bool, complete: bool) -> tuple[SearchClaim, str]:
    radius=f"{radius_km:g} km"
    if not has_results:
        return SearchClaim.NO_MATCH_FOUND, f"No matching station found in available data within {radius}"
    if complete:
        return SearchClaim.AREA_CHEAPEST, f"Cheapest within {radius}"
    return SearchClaim.AVAILABLE_DATA_CHEAPEST, f"Cheapest found from available data within {radius}"


def orchestrate_cheapest_search(
    *,
    centre: Coordinates,
    radius_km: float,
    jurisdiction_coverages: tuple[JurisdictionCoverage, ...],
    geometry: CoverageGeometry,
    provider_outcomes: Iterable[ProviderSearchOutcome],
    candidates: Iterable[SearchPrice],
    native_fuel_code: str | None = None,
) -> OrchestratedSearchResult:
    """Join provider relevance, execution status, ranking and truthful result wording.

    Only providers that are both relevant and successfully contributed may supply
    ranking candidates. A missing/failed relevant provider degrades coverage rather
    than discarding successful data from other providers.
    """
    if radius_km < 0:
        raise ValueError("radius_km must be non-negative")
    # The public Iterable is consumed by coverage and ranking, exactly once each.
    provider_outcomes=tuple(provider_outcomes)
    search=SearchCircle(centre.latitude, centre.longitude, radius_km)
    relevant=relevant_providers(search, jurisdiction_coverages, geometry)
    rows=_coverage_rows(relevant, provider_outcomes)
    coverage=SearchCoverage(relevant, rows)
    meta=SearchResultMeta(coverage, radius_km)

    by_outcome={o.provider:o for o in provider_outcomes}
    ranking_providers={
        str(pid) for pid in relevant
        if (o:=by_outcome.get(pid)) is not None and o.may_rank
    }
    ranked=search_cheapest(
        candidates,
        centre=centre,
        radius_km=radius_km,
        enabled_providers=ranking_providers,
        native_fuel_code=native_fuel_code,
    )
    claim,headline=_headline(
        radius_km=radius_km,
        has_results=bool(ranked),
        complete=meta.can_claim_area_cheapest,
    )
    return OrchestratedSearchResult(ranked, meta, claim, headline)

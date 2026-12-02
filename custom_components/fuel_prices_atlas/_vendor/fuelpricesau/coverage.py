
from __future__ import annotations
from dataclasses import dataclass
from enum import StrEnum
from .models import ProviderId

class CoverageStatus(StrEnum):
    COMPLETE="complete"
    PARTIAL="partial"
    UNKNOWN="unknown"

class SpatialCompleteness(StrEnum):
    """Explicit evidence for this provider's requested area and fuel scope.

    Transport success and a requested radius never establish completeness.
    """
    UNVERIFIED="unverified"
    PARTIAL="partial"
    VERIFIED_COMPLETE="verified_complete"

@dataclass(frozen=True, slots=True)
class ProviderCoverage:
    provider: ProviderId
    configured: bool
    succeeded: bool | None = None
    reason: str | None = None
    spatial_completeness: SpatialCompleteness = SpatialCompleteness.UNVERIFIED
    contribution_can_complete: bool = True

    @property
    def proves_complete(self) -> bool:
        return (self.configured and self.succeeded is True
            and self.contribution_can_complete
            and self.spatial_completeness is SpatialCompleteness.VERIFIED_COMPLETE)

@dataclass(frozen=True, slots=True)
class SearchCoverage:
    """Completeness of provider coverage for one search.

    relevant_providers is supplied by search/provider orchestration from the
    jurisdictions/providers that can materially cover the requested area.
    """
    relevant_providers: frozenset[ProviderId]
    providers: tuple[ProviderCoverage, ...]

    def status(self) -> CoverageStatus:
        by_id={p.provider:p for p in self.providers}
        if not self.relevant_providers:
            return CoverageStatus.UNKNOWN
        for pid in self.relevant_providers:
            p=by_id.get(pid)
            if p is None or not p.proves_complete:
                return CoverageStatus.PARTIAL
        return CoverageStatus.COMPLETE

    def missing_or_failed(self) -> tuple[ProviderCoverage, ...]:
        by_id={p.provider:p for p in self.providers}
        out=[]
        for pid in sorted(self.relevant_providers, key=str):
            p=by_id.get(pid)
            if p is None:
                out.append(ProviderCoverage(pid,False,None,"not_configured"))
            elif not p.proves_complete:
                out.append(p)
        return tuple(out)

@dataclass(frozen=True, slots=True)
class SearchResultMeta:
    coverage: SearchCoverage
    radius_km: float | None = None

    @property
    def can_claim_area_cheapest(self) -> bool:
        """Only usable, successful, explicitly spatially proven contributions."""
        return self.coverage.status() is CoverageStatus.COMPLETE

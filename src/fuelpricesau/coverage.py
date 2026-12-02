
from __future__ import annotations
from dataclasses import dataclass
from enum import StrEnum
from .models import ProviderId

class CoverageStatus(StrEnum):
    COMPLETE="complete"
    PARTIAL="partial"
    UNKNOWN="unknown"

@dataclass(frozen=True, slots=True)
class ProviderCoverage:
    provider: ProviderId
    configured: bool
    succeeded: bool | None = None
    reason: str | None = None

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
            if p is None or not p.configured or p.succeeded is not True:
                return CoverageStatus.PARTIAL
        return CoverageStatus.COMPLETE

    def missing_or_failed(self) -> tuple[ProviderCoverage, ...]:
        by_id={p.provider:p for p in self.providers}
        out=[]
        for pid in sorted(self.relevant_providers, key=str):
            p=by_id.get(pid)
            if p is None:
                out.append(ProviderCoverage(pid,False,None,"not_configured"))
            elif not p.configured or p.succeeded is not True:
                out.append(p)
        return tuple(out)

@dataclass(frozen=True, slots=True)
class SearchResultMeta:
    coverage: SearchCoverage
    radius_km: float | None = None

    @property
    def can_claim_area_cheapest(self) -> bool:
        """True only when every provider relevant to the requested area succeeded."""
        return self.coverage.status() is CoverageStatus.COMPLETE

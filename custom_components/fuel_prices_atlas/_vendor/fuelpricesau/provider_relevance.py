
from __future__ import annotations
from dataclasses import dataclass
from typing import Protocol
from .models import ProviderId

@dataclass(frozen=True, slots=True)
class SearchCircle:
    latitude: float
    longitude: float
    radius_km: float

@dataclass(frozen=True, slots=True)
class JurisdictionCoverage:
    jurisdiction: str
    provider: ProviderId

class CoverageGeometry(Protocol):
    """Geometry backend; production implementation may use maintained ABS boundaries."""
    def intersects_circle(self, jurisdiction: str, search: SearchCircle) -> bool: ...

def relevant_providers(
    search: SearchCircle,
    coverages: tuple[JurisdictionCoverage, ...],
    geometry: CoverageGeometry,
) -> frozenset[ProviderId]:
    """Return providers whose maintained jurisdiction geometry intersects the search."""
    return frozenset(
        c.provider for c in coverages if geometry.intersects_circle(c.jurisdiction, search)
    )

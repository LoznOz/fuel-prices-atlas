
from __future__ import annotations
from dataclasses import dataclass
from enum import StrEnum
from .models import ProviderId, Station, PriceObservation, ProductAvailability
from .contract_review import AuthoritativeScope, FailureKind
CORE_CONTRACT_VERSION="1.0"
class DataFreshness(StrEnum):
    FRESH="fresh"; STALE="stale"; EXPIRED="expired"
class StationState(StrEnum):
    ACTIVE="active"; STALE="stale"; RETIRED="retired"
@dataclass(frozen=True,slots=True)
class ProviderStatus:
    provider: ProviderId
    succeeded: bool
    failure_kind: FailureKind|None=None
    retry_after_seconds: int|None=None
@dataclass(frozen=True,slots=True)
class ProviderBatch:
    scope: AuthoritativeScope
    status: ProviderStatus
    stations: tuple[Station,...]=()
    prices: tuple[PriceObservation,...]=()
    availability: tuple[ProductAvailability,...]=()
    quarantined_count: int=0
@dataclass(frozen=True,slots=True)
class SearchResult:
    station: Station
    observation: PriceObservation
    straight_line_distance_km: float
    freshness: DataFreshness
@dataclass(frozen=True,slots=True)
class SearchResponse:
    results: tuple[SearchResult,...]
    provider_status: tuple[ProviderStatus,...]
    complete: bool
    @classmethod
    def build(cls,results,statuses):
        return cls(results,statuses,all(s.succeeded for s in statuses))

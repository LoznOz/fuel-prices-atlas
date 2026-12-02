from __future__ import annotations
from dataclasses import dataclass
from enum import StrEnum
from math import isfinite
from decimal import Decimal
from .exact_prices import ExactPriceError, validate_exact_observation
from typing import Iterable
from .capabilities import ProviderCapabilities
from .core_contract import ProviderBatch
from .contract_review import AuthoritativeScope
from .models import PriceObservation, ProviderId, Station, TemporalClass

class ConformanceFailure(StrEnum):
    INVALID_SCOPE="invalid_scope"
    OUTSIDE_SCOPE="outside_scope"
    PROVIDER_ID_MISMATCH="provider_id_mismatch"
    DUPLICATE_STATION_ID="duplicate_station_id"
    INVALID_COORDINATES="invalid_coordinates"
    INVALID_PRICE="invalid_price"
    INVALID_UNIT="invalid_unit"
    NAIVE_TIMESTAMP="naive_timestamp"
    TEMPORAL_CAPABILITY_MISMATCH="temporal_capability_mismatch"
    ORPHAN_PRICE="orphan_price"

@dataclass(frozen=True, slots=True)
class ConformanceIssue:
    failure: ConformanceFailure
    detail: str

def _aware(dt) -> bool:
    return dt is None or (dt.tzinfo is not None and dt.utcoffset() is not None)


def validate_scope_metadata(provider: ProviderId, batch: ProviderBatch) -> tuple[ConformanceIssue,...]:
    """Checks shared by conformance and the repository before any mutation.

    Partial scopes can contain stations from several jurisdictions. A complete
    scope must explicitly cover every supplied station; native fuel subsets
    constrain price/availability records, never station identity.
    """
    scope=batch.scope
    if not isinstance(scope, AuthoritativeScope):
        return (ConformanceIssue(ConformanceFailure.INVALID_SCOPE,"missing scope model"),)
    try:
        scope.validate()
    except ValueError as exc:
        return (ConformanceIssue(ConformanceFailure.INVALID_SCOPE,str(exc)),)
    issues=[]
    if scope.provider != provider or batch.status.provider != provider:
        issues.append(ConformanceIssue(ConformanceFailure.PROVIDER_ID_MISMATCH,"scope/status"))
    for station in batch.stations:
        if station.provider != provider:
            issues.append(ConformanceIssue(ConformanceFailure.PROVIDER_ID_MISMATCH,str(station.native_id)))
        if scope.complete and not scope.covers_jurisdiction(station.jurisdiction):
            issues.append(ConformanceIssue(ConformanceFailure.OUTSIDE_SCOPE,str(station.native_id)))
    for record in (*batch.prices, *batch.availability):
        if record.provider != provider or record.product.provider != provider:
            issues.append(ConformanceIssue(ConformanceFailure.PROVIDER_ID_MISMATCH,str(record.station_id)))
        if scope.product_subset is not None and record.product.native_code not in scope.product_subset:
            issues.append(ConformanceIssue(ConformanceFailure.OUTSIDE_SCOPE,str(record.station_id)))
    return tuple(issues)


def validate_batch(provider: ProviderId, capabilities: ProviderCapabilities,
                   batch: ProviderBatch) -> tuple[ConformanceIssue,...]:
    """Provider-neutral structural checks for a normalised FPA batch."""
    issues=list(validate_scope_metadata(provider,batch))
    station_ids=set()
    for s in batch.stations:
        if s.native_id in station_ids:
            issues.append(ConformanceIssue(ConformanceFailure.DUPLICATE_STATION_ID,str(s.native_id)))
        station_ids.add(s.native_id)
        if not (-90 <= s.location.latitude <= 90 and -180 <= s.location.longitude <= 180):
            issues.append(ConformanceIssue(ConformanceFailure.INVALID_COORDINATES,str(s.native_id)))
    for p in batch.prices:
        if p.station_id not in station_ids:
            issues.append(ConformanceIssue(ConformanceFailure.ORPHAN_PRICE,str(p.station_id)))
        if type(p.price) is Decimal:
            try:
                validate_exact_observation(p)
                valid_price = True
            except (ExactPriceError, TypeError, AttributeError):
                valid_price = False
        else:
            valid_price = isfinite(p.price) and p.price >= 0
        if not valid_price:
            issues.append(ConformanceIssue(ConformanceFailure.INVALID_PRICE,str(p.station_id)))
        if not p.unit.strip():
            issues.append(ConformanceIssue(ConformanceFailure.INVALID_UNIT,str(p.station_id)))
        for dt in (p.retrieved_at,p.observed_at,p.published_at,p.effective_from,p.effective_until):
            if not _aware(dt):
                issues.append(ConformanceIssue(ConformanceFailure.NAIVE_TIMESTAMP,str(p.station_id)))
                break
        allowed={
            TemporalClass.CURRENT: capabilities.current_prices,
            TemporalClass.FUTURE: capabilities.future_prices,
            TemporalClass.DELAYED: capabilities.delayed_prices,
            TemporalClass.HISTORICAL: capabilities.history,
        }[p.temporal_class]
        if not allowed:
            issues.append(ConformanceIssue(ConformanceFailure.TEMPORAL_CAPABILITY_MISMATCH,
                                           f"{p.station_id}:{p.temporal_class.value}"))
    return tuple(issues)

def conforms(provider: ProviderId, capabilities: ProviderCapabilities, batch: ProviderBatch) -> bool:
    return not validate_batch(provider,capabilities,batch)

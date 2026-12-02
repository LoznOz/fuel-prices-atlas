
from __future__ import annotations
from dataclasses import dataclass
from enum import StrEnum
from math import isfinite
from .contract_review import AuthoritativeScope, FailureKind, ProviderOutcome
from .models import Coordinates, ProviderId

class ValidationReason(StrEnum):
    MISSING_NATIVE_ID = "missing_native_id"
    INVALID_COORDINATES = "invalid_coordinates"
    INVALID_PRICE = "invalid_price"
    INVALID_UNIT = "invalid_unit"

@dataclass(frozen=True, slots=True)
class RawPriceRecord:
    provider: ProviderId
    native_station_id: str
    latitude: float
    longitude: float
    native_fuel_code: str
    price: float
    unit: str

@dataclass(frozen=True, slots=True)
class QuarantinedRecord:
    provider: ProviderId
    native_station_id: str | None
    reason: ValidationReason
    # Deliberately diagnostic-safe: no precise coordinates, credentials or raw payload.
    native_fuel_code: str | None = None

@dataclass(frozen=True, slots=True)
class ValidatedRecord:
    record: RawPriceRecord
    coordinates: Coordinates

def validate_record(record: RawPriceRecord) -> ValidatedRecord | QuarantinedRecord:
    if not record.native_station_id.strip():
        return QuarantinedRecord(record.provider,None,ValidationReason.MISSING_NATIVE_ID,record.native_fuel_code or None)
    if (not isfinite(record.latitude) or not isfinite(record.longitude)
        or not -90 <= record.latitude <= 90 or not -180 <= record.longitude <= 180):
        return QuarantinedRecord(record.provider,record.native_station_id,ValidationReason.INVALID_COORDINATES,record.native_fuel_code or None)
    if not isfinite(record.price) or record.price <= 0 or record.price > 1000:
        return QuarantinedRecord(record.provider,record.native_station_id,ValidationReason.INVALID_PRICE,record.native_fuel_code or None)
    if record.unit not in {"c/L","c/kWh","$/kg"}:
        return QuarantinedRecord(record.provider,record.native_station_id,ValidationReason.INVALID_UNIT,record.native_fuel_code or None)
    return ValidatedRecord(record,Coordinates(record.latitude,record.longitude))

@dataclass(frozen=True, slots=True)
class ScopedProviderBatch:
    scope: AuthoritativeScope
    outcome: ProviderOutcome
    records: tuple[ValidatedRecord,...]
    quarantined: tuple[QuarantinedRecord,...]

def can_reconcile_authoritatively(batch: ScopedProviderBatch) -> bool:
    """Only a successful, explicitly scoped batch may drive destructive reconciliation."""
    return (batch.outcome.succeeded and batch.outcome.provider == batch.scope.provider
            and batch.scope.can_reconcile_absence and not batch.quarantined)

def aggregate_provider_batches(batches: tuple[ScopedProviderBatch,...]) -> tuple[ValidatedRecord,...]:
    """Partial success keeps valid records from successful providers; failures contribute none."""
    return tuple(record for batch in batches if batch.outcome.succeeded for record in batch.records)

def diagnostics_for_batch(batch: ScopedProviderBatch) -> dict[str,object]:
    """Safe summary only; precise coordinates and raw payloads are intentionally omitted."""
    return {
        "provider": str(batch.scope.provider),
        "jurisdiction": batch.scope.jurisdiction,
        "dataset": batch.scope.dataset,
        "succeeded": batch.outcome.succeeded,
        "failure_kind": batch.outcome.failure_kind.value if batch.outcome.failure_kind else None,
        "retry_after_seconds": batch.outcome.retry_after_seconds,
        "valid_record_count": len(batch.records),
        "quarantined_record_count": len(batch.quarantined),
        "quarantine_reasons": sorted({q.reason.value for q in batch.quarantined}),
    }

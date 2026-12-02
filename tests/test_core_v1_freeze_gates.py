
from fuelpricesau.contract_review import AuthoritativeScope, FailureKind, ProviderOutcome
from fuelpricesau.freeze_gates import RawPriceRecord, QuarantinedRecord, ScopedProviderBatch, ValidationReason, aggregate_provider_batches, can_reconcile_authoritatively, diagnostics_for_batch, validate_record
from fuelpricesau.models import ProviderId

P=ProviderId("fuelcheck")
SCOPE=AuthoritativeScope(P,"NSW","prices",complete=True)

def raw(**kw):
    d=dict(provider=P,native_station_id="123",latitude=-28.65,longitude=153.61,native_fuel_code="U91",price=180.9,unit="c/L")
    d.update(kw); return RawPriceRecord(**d)

def test_valid_record_passes_validation():
    v=validate_record(raw())
    assert not isinstance(v,QuarantinedRecord)

def test_bad_coordinate_is_quarantined_not_ingested():
    q=validate_record(raw(latitude=999))
    assert isinstance(q,QuarantinedRecord) and q.reason is ValidationReason.INVALID_COORDINATES

def test_impossible_price_is_quarantined():
    q=validate_record(raw(price=-1))
    assert isinstance(q,QuarantinedRecord) and q.reason is ValidationReason.INVALID_PRICE

def test_missing_native_station_identity_is_quarantined():
    q=validate_record(raw(native_station_id=" "))
    assert isinstance(q,QuarantinedRecord) and q.reason is ValidationReason.MISSING_NATIVE_ID

def test_unknown_unit_is_quarantined():
    q=validate_record(raw(unit="bananas"))
    assert isinstance(q,QuarantinedRecord) and q.reason is ValidationReason.INVALID_UNIT

def test_failed_provider_batch_cannot_drive_authoritative_reconciliation():
    b=ScopedProviderBatch(SCOPE,ProviderOutcome(P,False,FailureKind.TIMEOUT),(),())
    assert can_reconcile_authoritatively(b) is False

def test_successful_explicit_scope_can_drive_reconciliation():
    v=validate_record(raw())
    b=ScopedProviderBatch(SCOPE,ProviderOutcome(P,True),(v,),())
    assert can_reconcile_authoritatively(b) is True

def test_partial_success_aggregates_only_successful_provider_records():
    v=validate_record(raw())
    ok=ScopedProviderBatch(SCOPE,ProviderOutcome(P,True),(v,),())
    q=ProviderId("fpd_qld")
    fail=ScopedProviderBatch(AuthoritativeScope(q,"QLD","prices",complete=False),ProviderOutcome(q,False,FailureKind.RATE_LIMIT,60),(),())
    assert aggregate_provider_batches((ok,fail))==(v,)

def test_quarantine_of_one_record_does_not_discard_valid_sibling():
    v=validate_record(raw(native_station_id="GOOD"))
    q=validate_record(raw(native_station_id="BAD",longitude=999))
    b=ScopedProviderBatch(SCOPE,ProviderOutcome(P,True),(v,),(q,))
    assert len(aggregate_provider_batches((b,)))==1 and len(b.quarantined)==1

def test_diagnostics_expose_counts_reasons_not_precise_coordinates():
    q=validate_record(raw(longitude=999))
    b=ScopedProviderBatch(SCOPE,ProviderOutcome(P,True),(),(q,))
    d=diagnostics_for_batch(b)
    assert d["quarantined_record_count"]==1
    assert "invalid_coordinates" in d["quarantine_reasons"]
    forbidden={"latitude","longitude","api_key","token","password","raw_payload"}
    assert forbidden.isdisjoint(d)

def test_rate_limit_metadata_survives_safe_diagnostics():
    b=ScopedProviderBatch(SCOPE,ProviderOutcome(P,False,FailureKind.RATE_LIMIT,120),(),())
    d=diagnostics_for_batch(b)
    assert d["failure_kind"]=="rate_limit" and d["retry_after_seconds"]==120

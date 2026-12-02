from datetime import datetime, timezone
from fuelpricesau.adapter_conformance import ConformanceFailure, conforms, validate_batch
from fuelpricesau.capabilities import ProviderCapabilities
from fuelpricesau.contract_review import AuthoritativeScope
from fuelpricesau.core_contract import ProviderBatch, ProviderStatus
from fuelpricesau.models import *

PID=ProviderId("test")
P=ProviderProduct(PID,NativeProductCode("U91"),"Unleaded 91",CanonicalProduct.U91)
S=Station(PID,StationId("1"),"Station",Coordinates(-28.1,153.2),jurisdiction="NSW",timezone="Australia/Sydney")
STATUS=ProviderStatus(PID,True)
SCOPE=AuthoritativeScope(provider=PID,jurisdiction="NSW",dataset="prices",complete=True)
NOW=datetime(2026,10,5,12,tzinfo=timezone.utc)

def batch(price=None, stations=(S,)):
    prices=() if price is None else (price,)
    return ProviderBatch(SCOPE,STATUS,stations,prices)

def price(**kw):
    d=dict(provider=PID,station_id=StationId("1"),product=P,price=180.0,unit="c/L",
           temporal_class=TemporalClass.CURRENT,retrieved_at=NOW,observed_at=NOW)
    d.update(kw); return PriceObservation(**d)

def failures(b,caps=ProviderCapabilities()):
    return {i.failure for i in validate_batch(PID,caps,b)}

def test_valid_current_batch_conforms():
    assert conforms(PID,ProviderCapabilities(),batch(price()))

def test_future_requires_declared_capability():
    b=batch(price(temporal_class=TemporalClass.FUTURE))
    assert ConformanceFailure.TEMPORAL_CAPABILITY_MISMATCH in failures(b)
    assert conforms(PID,ProviderCapabilities(future_prices=True),b)

def test_naive_datetime_rejected():
    b=batch(price(observed_at=datetime(2026,10,5,12)))
    assert ConformanceFailure.NAIVE_TIMESTAMP in failures(b)

def test_orphan_price_rejected():
    b=batch(price(),stations=())
    assert ConformanceFailure.ORPHAN_PRICE in failures(b)

def test_invalid_coordinates_rejected():
    bad=Station(PID,StationId("1"),"Bad",Coordinates(-128,253))
    assert ConformanceFailure.INVALID_COORDINATES in failures(batch(price(),(bad,)))

def test_negative_price_and_empty_unit_rejected():
    f=failures(batch(price(price=-1,unit="")))
    assert {ConformanceFailure.INVALID_PRICE,ConformanceFailure.INVALID_UNIT} <= f

def test_provider_identity_mismatch_rejected():
    other=ProviderId("other")
    bad=Station(other,StationId("1"),"Bad",Coordinates(-28.1,153.2))
    assert ConformanceFailure.PROVIDER_ID_MISMATCH in failures(batch(price(),(bad,)))

def test_duplicate_station_ids_rejected():
    s2=Station(PID,StationId("1"),"Duplicate",Coordinates(-28.2,153.3))
    assert ConformanceFailure.DUPLICATE_STATION_ID in failures(batch(price(),(S,s2)))

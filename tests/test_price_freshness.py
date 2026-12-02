
from datetime import UTC, datetime, timedelta
from fuelpricesau.models import NativeProductCode, PriceObservation, ProviderId, ProviderProduct, StationId, TemporalClass
from fuelpricesau.fixtures import FreshnessState, RefreshOutcome, assess_price_freshness, cached_price_after_refresh

T0=datetime(2026,10,2,0,0,tzinfo=UTC)
P=ProviderId("test")
PRODUCT=ProviderProduct(P,NativeProductCode("U91"),"Unleaded 91",None)

def obs(temporal=TemporalClass.CURRENT,retrieved=T0,observed=None):
    return PriceObservation(P,StationId("1"),PRODUCT,180.0,"c/L",temporal,retrieved,observed)

def test_current_price_can_be_fresh():
    a=assess_price_freshness(obs(),now=T0+timedelta(minutes=5),stale_after_seconds=600,expire_after_seconds=3600)
    assert a.temporal_class is TemporalClass.CURRENT and a.freshness is FreshnessState.FRESH

def test_current_price_can_be_stale_without_becoming_delayed():
    a=assess_price_freshness(obs(),now=T0+timedelta(minutes=20),stale_after_seconds=600,expire_after_seconds=3600)
    assert a.temporal_class is TemporalClass.CURRENT and a.freshness is FreshnessState.STALE

def test_delayed_provider_data_can_be_freshly_retrieved():
    a=assess_price_freshness(obs(TemporalClass.DELAYED),now=T0+timedelta(seconds=30),stale_after_seconds=600,expire_after_seconds=3600)
    assert a.temporal_class is TemporalClass.DELAYED and a.freshness is FreshnessState.FRESH

def test_future_price_can_be_freshly_retrieved():
    a=assess_price_freshness(obs(TemporalClass.FUTURE),now=T0+timedelta(seconds=30),stale_after_seconds=600,expire_after_seconds=3600)
    assert a.temporal_class is TemporalClass.FUTURE and a.freshness is FreshnessState.FRESH

def test_cached_price_eventually_expires_but_value_is_preserved_for_diagnostics():
    a=assess_price_freshness(obs(),now=T0+timedelta(hours=2),stale_after_seconds=600,expire_after_seconds=3600)
    assert a.freshness is FreshnessState.EXPIRED and a.observation.price==180.0

def test_failed_refresh_preserves_last_valid_observation_and_reports_failure_separately():
    original=obs(retrieved=T0)
    failure=RefreshOutcome(False,T0+timedelta(minutes=5),503,"upstream unavailable")
    view=cached_price_after_refresh(original,now=T0+timedelta(minutes=20),stale_after_seconds=600,expire_after_seconds=3600,last_refresh=failure)
    assert view.assessment.observation is original
    assert view.assessment.freshness is FreshnessState.STALE
    assert view.last_refresh.succeeded is False and view.last_refresh.status_code==503

def test_429_does_not_create_fake_new_price_or_timestamp():
    original=obs(retrieved=T0)
    failure=RefreshOutcome(False,T0+timedelta(minutes=5),429,"rate limited")
    view=cached_price_after_refresh(original,now=T0+timedelta(minutes=6),stale_after_seconds=600,expire_after_seconds=3600,last_refresh=failure)
    assert view.assessment.observation.retrieved_at==T0
    assert view.assessment.observation.price==180.0
    assert view.last_refresh.status_code==429

def test_invalid_freshness_policy_is_rejected():
    try:
        assess_price_freshness(obs(),now=T0,stale_after_seconds=3600,expire_after_seconds=600)
    except ValueError:
        pass
    else:
        raise AssertionError("expected ValueError")

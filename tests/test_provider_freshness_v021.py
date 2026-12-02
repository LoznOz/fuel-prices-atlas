
from datetime import UTC, datetime, timedelta
import pytest
from fuelpricesau.freshness_policy import EvidenceLevel, assess_timeliness, require_cache_thresholds
from fuelpricesau.models import NativeProductCode, PriceObservation, ProviderId, ProviderProduct, StationId, TemporalClass
from fuelpricesau.provider_freshness import FUELCHECK, QLD, SAFPIS, VIC_SERVO_SAVER

def observation(provider="vic_servo_saver_open_data"):
    p=ProviderId(provider)
    product=ProviderProduct(p,NativeProductCode("U91"),"U91",None)
    return PriceObservation(
        p,StationId("1"),product,180.0,"c/L",TemporalClass.DELAYED,
        datetime(2026,10,5,0,0,tzinfo=UTC),
        datetime(2026,10,4,0,0,tzinfo=UTC),
    )

def test_victoria_publication_delay_is_documented_not_cache_threshold():
    assert VIC_SERVO_SAVER.publication_delay_seconds==86400
    assert VIC_SERVO_SAVER.publication_delay_evidence is EvidenceLevel.DOCUMENTED
    assert VIC_SERVO_SAVER.stale_after_seconds is None
    assert VIC_SERVO_SAVER.expire_after_seconds is None

def test_retrieval_age_and_source_age_are_separate():
    t=assess_timeliness(
        observation(),now=datetime(2026,10,5,0,5,tzinfo=UTC),policy=VIC_SERVO_SAVER
    )
    assert t.retrieval_age_seconds==300
    assert t.source_age_seconds==86700
    assert t.publication_delay_seconds==86400

def test_unknown_provider_thresholds_cannot_be_silently_used():
    for policy in (FUELCHECK,QLD,SAFPIS,VIC_SERVO_SAVER):
        with pytest.raises(ValueError):
            require_cache_thresholds(policy)

def test_publication_delay_does_not_become_expiry():
    with pytest.raises(ValueError):
        require_cache_thresholds(VIC_SERVO_SAVER)

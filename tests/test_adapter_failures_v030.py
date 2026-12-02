import pytest
from fuelpricesau.adapter_failures import *
from fuelpricesau.models import ProviderId

PID=ProviderId("test")

def test_auth_cannot_be_blindly_retryable():
    with pytest.raises(ValueError):
        ProviderFailure(PID,FailureKind.AUTH,True,"bad credentials")

def test_rate_limit_must_be_retryable_and_can_keep_hint():
    f=ProviderFailure(PID,FailureKind.RATE_LIMIT,True,"quota",retry_after_seconds=60)
    assert f.retry_after_seconds==60
    with pytest.raises(ValueError):
        ProviderFailure(PID,FailureKind.RATE_LIMIT,False,"quota")

def test_negative_retry_after_rejected():
    with pytest.raises(ValueError):
        ProviderFailure(PID,FailureKind.NETWORK,True,"network",retry_after_seconds=-1)

def test_incomplete_authoritative_scope_is_rejected():
    assert partial_disposition(False) is PartialDisposition.REJECT_SCOPE

def test_complete_scope_can_be_accepted_with_warning():
    assert partial_disposition(True) is PartialDisposition.ACCEPT_WITH_WARNING


from fuelpricesau.core_contract import CORE_CONTRACT_VERSION,DataFreshness,ProviderBatch,ProviderStatus,SearchResponse,StationState
from fuelpricesau.exceptions import *
from fuelpricesau.models import ProviderId
from fuelpricesau.contract_review import AuthoritativeScope
def test_version(): assert CORE_CONTRACT_VERSION=="1.0"
def test_error_base():
    assert all(issubclass(t,FPAError) for t in (FPAAuthenticationError,FPAConnectionError,FPAMalformedDataError,FPAProviderError,FPARateLimitError,FPAUnsupportedResponseError))
    assert issubclass(FPATimeoutError,FPAConnectionError)
def test_retry_after(): assert FPARateLimitError(retry_after_seconds=120).retry_after_seconds==120
def test_batch_scope():
    p=ProviderId("fuelcheck"); b=ProviderBatch(AuthoritativeScope(p,"NSW","prices",complete=True),ProviderStatus(p,True))
    assert b.scope.jurisdiction=="NSW"
def test_partial_incomplete():
    r=SearchResponse.build((),(ProviderStatus(ProviderId("fuelcheck"),True),ProviderStatus(ProviderId("fpd_qld"),False)))
    assert r.complete is False
def test_all_success_complete():
    assert SearchResponse.build((),(ProviderStatus(ProviderId("fuelcheck"),True),)).complete is True
def test_no_fixture_names():
    names={DataFreshness.__name__,StationState.__name__,ProviderStatus.__name__,ProviderBatch.__name__,SearchResponse.__name__}
    assert not any("Fixture" in n or "Test" in n for n in names)

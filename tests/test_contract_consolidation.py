
from fuelpricesau.models import ProviderId
from fuelpricesau.contract_review import AuthoritativeScope, FailureKind, ProviderOutcome, overall_search_usable, safe_diagnostics

def test_authoritative_scope_is_explicit_provider_jurisdiction_dataset():
    s=AuthoritativeScope(ProviderId("fuelcheck"),"ACT","prices",complete=True)
    assert (str(s.provider),s.jurisdiction,s.dataset)==("fuelcheck","ACT","prices")

def test_partial_provider_failure_can_still_yield_usable_search():
    outcomes=(ProviderOutcome(ProviderId("fuelcheck"),True),
              ProviderOutcome(ProviderId("fpd_qld"),False,FailureKind.RATE_LIMIT,60))
    assert overall_search_usable(outcomes,3) is True

def test_all_provider_failures_are_not_usable_even_with_no_results():
    outcomes=(ProviderOutcome(ProviderId("fuelcheck"),False,FailureKind.CONNECTION),
              ProviderOutcome(ProviderId("fpd_qld"),False,FailureKind.TIMEOUT))
    assert overall_search_usable(outcomes,0) is False

def test_rate_limit_carries_retry_metadata_separately():
    o=ProviderOutcome(ProviderId("vic"),False,FailureKind.RATE_LIMIT,60)
    assert o.failure_kind is FailureKind.RATE_LIMIT and o.retry_after_seconds==60

def test_diagnostics_shape_does_not_contain_secret_or_location_fields():
    d=safe_diagnostics(ProviderOutcome(ProviderId("vic"),False,FailureKind.AUTH))
    forbidden={"token","api_key","password","latitude","longitude","location"}
    assert forbidden.isdisjoint(d)

def test_product_subset_can_scope_authoritative_response_without_implying_global_snapshot():
    s=AuthoritativeScope(ProviderId("example"),"NSW","prices",frozenset({"U91","E10"}),complete=True)
    assert s.product_subset==frozenset({"U91","E10"})

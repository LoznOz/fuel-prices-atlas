
from fuelpricesau.coverage import SpatialCompleteness, CoverageStatus, ProviderCoverage, SearchCoverage, SearchResultMeta
from fuelpricesau.models import ProviderId

NSW=ProviderId("fuelcheck")
QLD=ProviderId("qld_fpps")


def test_success_without_spatial_evidence_is_partial_and_reported_as_unverified():
    row=ProviderCoverage(NSW,True,True)
    c=SearchCoverage(frozenset({NSW}),(row,))
    assert c.status() is CoverageStatus.PARTIAL
    assert not SearchResultMeta(c,25).can_claim_area_cheapest
    assert c.missing_or_failed()==(row,)
    assert row.succeeded is True
    assert row.spatial_completeness is SpatialCompleteness.UNVERIFIED

def test_single_relevant_provider_complete():
    c=SearchCoverage(frozenset({NSW}),(ProviderCoverage(NSW,True,True,spatial_completeness=SpatialCompleteness.VERIFIED_COMPLETE),))
    assert c.status() is CoverageStatus.COMPLETE
    assert SearchResultMeta(c,25).can_claim_area_cheapest

def test_cross_border_missing_qld_is_partial():
    c=SearchCoverage(frozenset({NSW,QLD}),(ProviderCoverage(NSW,True,True,spatial_completeness=SpatialCompleteness.VERIFIED_COMPLETE),))
    assert c.status() is CoverageStatus.PARTIAL
    assert not SearchResultMeta(c,100).can_claim_area_cheapest
    assert c.missing_or_failed()[0].provider==QLD

def test_configured_but_failed_provider_is_partial():
    c=SearchCoverage(
        frozenset({NSW,QLD}),
        (ProviderCoverage(NSW,True,True,spatial_completeness=SpatialCompleteness.VERIFIED_COMPLETE),ProviderCoverage(QLD,True,False,"timeout")),
    )
    assert c.status() is CoverageStatus.PARTIAL
    assert c.missing_or_failed()[0].reason=="timeout"

def test_unknown_provider_relevance_is_unknown_not_complete():
    c=SearchCoverage(frozenset(),(ProviderCoverage(NSW,True,True,spatial_completeness=SpatialCompleteness.VERIFIED_COMPLETE),))
    assert c.status() is CoverageStatus.UNKNOWN
    assert not SearchResultMeta(c,25).can_claim_area_cheapest

def test_all_cross_border_providers_success_is_complete():
    c=SearchCoverage(
        frozenset({NSW,QLD}),
        (ProviderCoverage(NSW,True,True,spatial_completeness=SpatialCompleteness.VERIFIED_COMPLETE),ProviderCoverage(QLD,True,True,spatial_completeness=SpatialCompleteness.VERIFIED_COMPLETE)),
    )
    assert c.status() is CoverageStatus.COMPLETE
    assert SearchResultMeta(c,100).can_claim_area_cheapest

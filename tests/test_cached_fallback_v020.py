
from datetime import UTC, datetime
from fuelpricesau.coverage import SpatialCompleteness, CoverageStatus
from fuelpricesau.fixtures import FreshnessState, SearchPrice
from fuelpricesau.models import Coordinates, NativeProductCode, PriceObservation, ProviderId, ProviderProduct, Station, StationId, TemporalClass
from fuelpricesau.provider_relevance import JurisdictionCoverage
from fuelpricesau.search_orchestration import ContributionKind, ProviderSearchOutcome, SearchClaim, orchestrate_cheapest_search

NSW=ProviderId("fuelcheck"); QLD=ProviderId("qld_fpps")
NOW=datetime(2026,10,5,0,0,tzinfo=UTC); CENTRE=Coordinates(-28.2,153.5)
COVERAGES=(JurisdictionCoverage("NSW",NSW),JurisdictionCoverage("QLD",QLD))

class Geometry:
    def intersects_circle(self,jurisdiction,search): return jurisdiction in {"NSW","QLD"}

def item(provider, sid, price, freshness):
    p=ProviderId(provider); product=ProviderProduct(p,NativeProductCode("U91"),"U91",None)
    jurisdiction="QLD" if provider=="qld_fpps" else "NSW"
    lat=-28.1 if jurisdiction=="QLD" else -28.3
    station=Station(p,StationId(sid),sid,Coordinates(lat,153.5),jurisdiction=jurisdiction)
    obs=PriceObservation(p,StationId(sid),product,price,"c/L",TemporalClass.CURRENT,NOW,NOW)
    return SearchPrice(station,obs,freshness,True)

def run(qld_outcome,qld_freshness):
    return orchestrate_cheapest_search(
        centre=CENTRE,radius_km=100,jurisdiction_coverages=COVERAGES,geometry=Geometry(),
        provider_outcomes=(
            ProviderSearchOutcome(NSW,True,True,contribution=ContributionKind.LIVE,spatial_completeness=SpatialCompleteness.VERIFIED_COMPLETE),
            qld_outcome,
        ),
        candidates=(
            item("fuelcheck","N",181,FreshnessState.FRESH),
            item("qld_fpps","Q",175,qld_freshness),
        ),
    )

def test_failed_qld_fresh_cache_can_rank_but_coverage_remains_partial():
    r=run(ProviderSearchOutcome(QLD,True,False,"timeout",ContributionKind.CACHED_FRESH,spatial_completeness=SpatialCompleteness.VERIFIED_COMPLETE),FreshnessState.FRESH)
    assert str(r.ranked[0].station.native_id)=="Q"
    assert r.ranked[0].freshness is FreshnessState.FRESH
    assert r.meta.coverage.status() is CoverageStatus.PARTIAL
    assert r.claim is SearchClaim.AVAILABLE_DATA_CHEAPEST

def test_failed_qld_stale_cache_can_rank_but_never_complete():
    r=run(ProviderSearchOutcome(QLD,True,False,"rate_limited",ContributionKind.CACHED_STALE,spatial_completeness=SpatialCompleteness.VERIFIED_COMPLETE),FreshnessState.STALE)
    assert str(r.ranked[0].station.native_id)=="Q"
    assert r.ranked[0].freshness is FreshnessState.STALE
    assert r.meta.coverage.status() is CoverageStatus.PARTIAL

def test_expired_cached_candidate_never_ranks():
    r=run(ProviderSearchOutcome(QLD,True,False,"timeout",ContributionKind.CACHED_STALE,spatial_completeness=SpatialCompleteness.VERIFIED_COMPLETE),FreshnessState.EXPIRED)
    assert [str(x.station.native_id) for x in r.ranked]==["N"]
    assert r.meta.coverage.status() is CoverageStatus.PARTIAL

def test_successful_live_both_is_complete():
    r=run(ProviderSearchOutcome(QLD,True,True,contribution=ContributionKind.LIVE,spatial_completeness=SpatialCompleteness.VERIFIED_COMPLETE),FreshnessState.FRESH)
    assert r.meta.coverage.status() is CoverageStatus.COMPLETE
    assert r.claim is SearchClaim.AREA_CHEAPEST

def test_successful_provider_explicit_fresh_cache_can_be_complete():
    r=run(ProviderSearchOutcome(QLD,True,True,contribution=ContributionKind.CACHED_FRESH,spatial_completeness=SpatialCompleteness.VERIFIED_COMPLETE),FreshnessState.FRESH)
    assert r.meta.coverage.status() is CoverageStatus.COMPLETE

def test_successful_but_stale_cache_does_not_prove_complete():
    r=run(ProviderSearchOutcome(QLD,True,True,contribution=ContributionKind.CACHED_STALE,spatial_completeness=SpatialCompleteness.VERIFIED_COMPLETE),FreshnessState.STALE)
    assert r.meta.coverage.status() is CoverageStatus.PARTIAL

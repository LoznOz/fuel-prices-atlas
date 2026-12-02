from datetime import UTC, datetime
from fuelpricesau.coverage import SpatialCompleteness, CoverageStatus
from fuelpricesau.fixtures import FreshnessState, SearchPrice
from fuelpricesau.models import Coordinates, NativeProductCode, PriceObservation, ProviderId, ProviderProduct, Station, StationId, TemporalClass
from fuelpricesau.provider_relevance import JurisdictionCoverage
from fuelpricesau.search_orchestration import ProviderSearchOutcome, SearchClaim, orchestrate_cheapest_search

NSW=ProviderId("fuelcheck"); QLD=ProviderId("qld_fpps")
NOW=datetime(2026,10,5,0,0,tzinfo=UTC)
CENTRE=Coordinates(-28.2,153.5)
COVERAGES=(JurisdictionCoverage("NSW",NSW),JurisdictionCoverage("QLD",QLD))

class Geometry:
    def __init__(self,hits): self.hits=set(hits)
    def intersects_circle(self,jurisdiction,search): return jurisdiction in self.hits

def item(provider,station_id,jurisdiction,lat,lon,price):
    p=ProviderId(provider); product=ProviderProduct(p,NativeProductCode("U91"),"U91",None)
    station=Station(p,StationId(station_id),station_id,Coordinates(lat,lon),jurisdiction=jurisdiction)
    obs=PriceObservation(p,StationId(station_id),product,price,"c/L",TemporalClass.CURRENT,NOW,NOW)
    return SearchPrice(station,obs,FreshnessState.FRESH,True)

def test_cross_border_complete_can_claim_area_cheapest():
    r=orchestrate_cheapest_search(
        centre=CENTRE,radius_km=100,jurisdiction_coverages=COVERAGES,geometry=Geometry({"NSW","QLD"}),
        provider_outcomes=(ProviderSearchOutcome(NSW,True,True,spatial_completeness=SpatialCompleteness.VERIFIED_COMPLETE),ProviderSearchOutcome(QLD,True,True,spatial_completeness=SpatialCompleteness.VERIFIED_COMPLETE)),
        candidates=(item("fuelcheck","N","NSW",-28.3,153.5,181),item("qld_fpps","Q","QLD",-28.1,153.5,179)),
    )
    assert r.meta.coverage.status() is CoverageStatus.COMPLETE
    assert r.claim is SearchClaim.AREA_CHEAPEST
    assert r.headline=="Cheapest within 100 km"
    assert str(r.ranked[0].station.native_id)=="Q"

def test_cross_border_unconfigured_qld_is_partial_and_qualified():
    r=orchestrate_cheapest_search(
        centre=CENTRE,radius_km=100,jurisdiction_coverages=COVERAGES,geometry=Geometry({"NSW","QLD"}),
        provider_outcomes=(ProviderSearchOutcome(NSW,True,True,spatial_completeness=SpatialCompleteness.VERIFIED_COMPLETE),),
        candidates=(item("fuelcheck","N","NSW",-28.3,153.5,181),item("qld_fpps","Q","QLD",-28.1,153.5,170)),
    )
    assert r.meta.coverage.status() is CoverageStatus.PARTIAL
    assert r.claim is SearchClaim.AVAILABLE_DATA_CHEAPEST
    assert r.headline=="Cheapest found from available data within 100 km"
    assert [str(x.station.native_id) for x in r.ranked]==["N"]
    assert r.meta.coverage.missing_or_failed()[0].reason=="not_configured"

def test_configured_qld_failure_is_partial_but_nsw_result_survives():
    r=orchestrate_cheapest_search(
        centre=CENTRE,radius_km=100,jurisdiction_coverages=COVERAGES,geometry=Geometry({"NSW","QLD"}),
        provider_outcomes=(ProviderSearchOutcome(NSW,True,True,spatial_completeness=SpatialCompleteness.VERIFIED_COMPLETE),ProviderSearchOutcome(QLD,True,False,"rate_limited")),
        candidates=(item("fuelcheck","N","NSW",-28.3,153.5,181),item("qld_fpps","Q","QLD",-28.1,153.5,170)),
    )
    assert r.meta.coverage.status() is CoverageStatus.PARTIAL
    assert [str(x.station.native_id) for x in r.ranked]==["N"]
    assert r.meta.coverage.missing_or_failed()[0].reason=="rate_limited"

def test_single_state_complete_does_not_require_irrelevant_qld():
    r=orchestrate_cheapest_search(
        centre=CENTRE,radius_km=25,jurisdiction_coverages=COVERAGES,geometry=Geometry({"NSW"}),
        provider_outcomes=(ProviderSearchOutcome(NSW,True,True,spatial_completeness=SpatialCompleteness.VERIFIED_COMPLETE),),
        candidates=(item("fuelcheck","N","NSW",-28.2,153.5,181),),
    )
    assert r.meta.coverage.status() is CoverageStatus.COMPLETE
    assert r.headline=="Cheapest within 25 km"

def test_no_result_wording_never_claims_nonexistence():
    r=orchestrate_cheapest_search(
        centre=CENTRE,radius_km=100,jurisdiction_coverages=COVERAGES,geometry=Geometry({"NSW","QLD"}),
        provider_outcomes=(ProviderSearchOutcome(NSW,True,True,spatial_completeness=SpatialCompleteness.VERIFIED_COMPLETE),),candidates=(),
    )
    assert r.claim is SearchClaim.NO_MATCH_FOUND
    assert r.headline=="No matching station found in available data within 100 km"

def test_failed_provider_candidates_cannot_leak_into_ranking():
    r=orchestrate_cheapest_search(
        centre=CENTRE,radius_km=100,jurisdiction_coverages=COVERAGES,geometry=Geometry({"NSW","QLD"}),
        provider_outcomes=(ProviderSearchOutcome(NSW,True,True,spatial_completeness=SpatialCompleteness.VERIFIED_COMPLETE),ProviderSearchOutcome(QLD,True,False,"timeout")),
        candidates=(item("fuelcheck","N","NSW",-28.3,153.5,181),item("qld_fpps","Q","QLD",-28.1,153.5,100)),
    )
    assert [str(x.station.native_id) for x in r.ranked]==["N"]

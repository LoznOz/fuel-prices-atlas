
from datetime import UTC, datetime
from fuelpricesau.models import CanonicalProduct, Coordinates, NativeProductCode, ProviderId, ProviderProduct
from fuelpricesau.fixtures import FixtureRepository, RequestAccounting, parse_fpd_prices, parse_fuelcheck_full, parse_fuelcheck_incremental

NOW=datetime(2026,10,2,1,0,tzinfo=UTC)
def fc_row(station,fuel,price,name="Test"):
    return {"stationcode":station,"stationname":name,"fuelcode":fuel,"fuelname":fuel,"price":price,
            "lastupdated":datetime(2026,10,2,0,55,tzinfo=UTC),"location":Coordinates(-35.28,149.13)}

def test_fuelcheck_full_then_incremental_merges_without_deleting_missing_prices():
    repo=FixtureRepository()
    repo.apply(parse_fuelcheck_full({"prices":[fc_row("ACT1","U91",181.9),fc_row("ACT1","P95",195.9)]},jurisdiction="ACT",acquired_at=NOW))
    repo.apply(parse_fuelcheck_incremental({"prices":[fc_row("ACT1","U91",179.9)]},jurisdiction="ACT",acquired_at=NOW))
    assert repo.prices[("fuelcheck","ACT1","U91")].price==179.9
    assert repo.prices[("fuelcheck","ACT1","P95")].price==195.9

def test_fuelcheck_act_is_a_jurisdiction_not_a_separate_provider():
    b=parse_fuelcheck_full({"prices":[fc_row("ACT1","U91",181.9,"Canberra")]},jurisdiction="ACT",acquired_at=NOW)
    assert str(b.provenance.provider)=="fuelcheck"
    assert b.provenance.jurisdiction=="ACT"
    assert b.stations[0].jurisdiction=="ACT"

def test_fpd_sa_9999_is_unavailable_not_a_price():
    p=ProviderId("fpd_sa")
    products={14:ProviderProduct(p,NativeProductCode("14"),"Premium Diesel",CanonicalProduct.PREMIUM_DIESEL)}
    b=parse_fpd_prices([{"S":61501045,"F":14,"P":9999,"T":NOW}],jurisdiction="SA",acquired_at=NOW,products=products)
    assert b.prices==()
    assert len(b.availability)==1 and b.availability[0].available is False

def test_fpd_unknown_fuel_id_survives_losslessly():
    b=parse_fpd_prices([{"S":1,"F":999,"P":1999,"T":NOW}],jurisdiction="QLD",acquired_at=NOW,products={})
    assert str(b.prices[0].product.native_code)=="999"
    assert b.prices[0].product.canonical is None
    assert b.prices[0].price==199.9

def test_qld_and_sa_share_fpd_family_but_keep_identity():
    q=parse_fpd_prices([],jurisdiction="QLD",acquired_at=NOW,products={})
    s=parse_fpd_prices([],jurisdiction="SA",acquired_at=NOW,products={})
    assert q.provenance.source_family==s.provenance.source_family=="FPD"
    assert str(q.provenance.provider)=="fpd_qld"
    assert str(s.provenance.provider)=="fpd_sa"

def test_request_accounting_separates_operation_from_attempts():
    a=RequestAccounting("fuelcheck_full_refresh",2,1,(503,200))
    assert a.attempts==2 and a.successful_http_calls==1

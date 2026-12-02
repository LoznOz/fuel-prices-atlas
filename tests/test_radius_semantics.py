
from datetime import UTC, datetime
from fuelpricesau.models import Coordinates, NativeProductCode, PriceObservation, ProviderId, ProviderProduct, Station, StationId, TemporalClass
from fuelpricesau.fixtures import FreshnessState, SearchPrice, search_cheapest

NOW=datetime(2026,10,2,8,0,tzinfo=UTC)
P=ProviderId("fuelcheck")
PRODUCT=ProviderProduct(P,NativeProductCode("U91"),"U91",None)
CENTRE=Coordinates(-28.65,153.61)

def item(station_id,lat,lon,price=180.0):
    station=Station(P,StationId(station_id),station_id,Coordinates(lat,lon),jurisdiction="NSW")
    obs=PriceObservation(P,StationId(station_id),PRODUCT,price,"c/L",TemporalClass.CURRENT,NOW,NOW)
    return SearchPrice(station,obs,FreshnessState.FRESH,True)

def test_result_field_explicitly_means_straight_line_distance():
    r=search_cheapest([item("A",-28.64,153.61)],centre=CENTRE,radius_km=10,enabled_providers={"fuelcheck"})
    assert r[0].straight_line_distance_km > 1.0
    assert r[0].straight_line_distance_km < 1.2

def test_radius_is_hard_constraint_not_cheapest_price_expansion():
    near=item("NEAR",-28.65,153.61,190.0)
    # Roughly 11.1 km north: deliberately cheaper but outside 10 km.
    cheap_outside=item("CHEAP_OUTSIDE",-28.55,153.61,150.0)
    r=search_cheapest([near,cheap_outside],centre=CENTRE,radius_km=10,enabled_providers={"fuelcheck"})
    assert [str(x.station.native_id) for x in r]==["NEAR"]

def test_tolerance_is_tiny_and_cannot_be_used_as_fuzzy_search():
    try:
        search_cheapest([item("A",-28.65,153.61)],centre=CENTRE,radius_km=10,
                        enabled_providers={"fuelcheck"},boundary_tolerance_km=1.0)
    except ValueError:
        pass
    else:
        raise AssertionError("large fuzzy radius expansion must be rejected")

def test_negative_radius_rejected():
    try:
        search_cheapest([],centre=CENTRE,radius_km=-1,enabled_providers={"fuelcheck"})
    except ValueError:
        pass
    else:
        raise AssertionError("negative radius must be rejected")

def test_equal_price_tie_break_uses_straight_line_distance():
    near=item("NEAR",-28.65,153.61,180.0)
    farther=item("FARTHER",-28.62,153.61,180.0)
    r=search_cheapest([farther,near],centre=CENTRE,radius_km=10,enabled_providers={"fuelcheck"})
    assert str(r[0].station.native_id)=="NEAR"

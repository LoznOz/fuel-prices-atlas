
from datetime import UTC, datetime
from fuelpricesau.models import Coordinates, NativeProductCode, PriceObservation, ProviderId, ProviderProduct, Station, StationId, TemporalClass
from fuelpricesau.fixtures import FreshnessState, SearchPrice, search_cheapest

NOW=datetime(2026,10,2,8,0,tzinfo=UTC)
U91="U91"

def candidate(provider, station_id, jurisdiction, lat, lon, price, *,
              freshness=FreshnessState.FRESH, available=True,
              temporal=TemporalClass.CURRENT, fuel=U91, name=None):
    p=ProviderId(provider)
    product=ProviderProduct(p,NativeProductCode(fuel),fuel,None)
    station=Station(p,StationId(station_id),name or station_id,Coordinates(lat,lon),jurisdiction=jurisdiction)
    obs=PriceObservation(p,StationId(station_id),product,price,"c/L",temporal,NOW,NOW)
    return SearchPrice(station,obs,freshness,available)

CENTRE=Coordinates(-28.65,153.61)

def test_only_enabled_providers_are_searched():
    c=[candidate("fuelcheck","A","NSW",-28.65,153.61,180),
       candidate("fpd_qld","B","QLD",-28.64,153.60,170)]
    r=search_cheapest(c,centre=CENTRE,radius_km=50,enabled_providers={"fuelcheck"})
    assert [x.station.native_id for x in r]==["A"]

def test_cross_border_search_can_aggregate_multiple_enabled_providers():
    c=[candidate("fuelcheck","NSW1","NSW",-28.65,153.61,181),
       candidate("fpd_qld","QLD1","QLD",-28.60,153.55,179)]
    r=search_cheapest(c,centre=CENTRE,radius_km=50,enabled_providers={"fuelcheck","fpd_qld"})
    assert [str(x.station.native_id) for x in r]==["QLD1","NSW1"]

def test_radius_filter_excludes_cheaper_station_outside_requested_area():
    c=[candidate("fuelcheck","NEAR","NSW",-28.65,153.61,185),
       candidate("fuelcheck","FAR","NSW",-27.50,153.00,160)]
    r=search_cheapest(c,centre=CENTRE,radius_km=20,enabled_providers={"fuelcheck"})
    assert [str(x.station.native_id) for x in r]==["NEAR"]

def test_unavailable_and_expired_prices_do_not_enter_cheapest_results():
    c=[candidate("fuelcheck","OK","NSW",-28.65,153.61,185),
       candidate("fuelcheck","UNAVAILABLE","NSW",-28.65,153.61,150,available=False),
       candidate("fuelcheck","EXPIRED","NSW",-28.65,153.61,140,freshness=FreshnessState.EXPIRED)]
    r=search_cheapest(c,centre=CENTRE,radius_km=20,enabled_providers={"fuelcheck"})
    assert [str(x.station.native_id) for x in r]==["OK"]

def test_delayed_and_future_prices_are_not_mixed_into_current_cheapest():
    c=[candidate("fuelcheck","CURRENT","NSW",-28.65,153.61,185),
       candidate("vic","DELAYED","VIC",-28.65,153.61,150,temporal=TemporalClass.DELAYED),
       candidate("fuelwatch","FUTURE","WA",-28.65,153.61,140,temporal=TemporalClass.FUTURE)]
    r=search_cheapest(c,centre=CENTRE,radius_km=20,enabled_providers={"fuelcheck","vic","fuelwatch"})
    assert [str(x.station.native_id) for x in r]==["CURRENT"]

def test_stale_but_not_expired_price_can_be_returned_and_remains_labelled_stale():
    c=[candidate("fuelcheck","STALE","NSW",-28.65,153.61,180,freshness=FreshnessState.STALE)]
    r=search_cheapest(c,centre=CENTRE,radius_km=20,enabled_providers={"fuelcheck"})
    assert len(r)==1 and r[0].freshness is FreshnessState.STALE

def test_cheapest_orders_by_price_not_distance():
    c=[candidate("fuelcheck","NEAR","NSW",-28.65,153.61,185),
       candidate("fuelcheck","CHEAPER","NSW",-28.60,153.56,180)]
    r=search_cheapest(c,centre=CENTRE,radius_km=20,enabled_providers={"fuelcheck"})
    assert [str(x.station.native_id) for x in r]==["CHEAPER","NEAR"]

def test_equal_price_uses_distance_as_deterministic_tie_break_not_value_formula():
    c=[candidate("fuelcheck","NEAR","NSW",-28.65,153.61,180),
       candidate("fuelcheck","FARTHER","NSW",-28.60,153.56,180)]
    r=search_cheapest(c,centre=CENTRE,radius_km=20,enabled_providers={"fuelcheck"})
    assert str(r[0].station.native_id)=="NEAR"

def test_requested_fuel_is_filtered_before_ranking():
    c=[candidate("fuelcheck","DIESEL","NSW",-28.65,153.61,160,fuel="DL"),
       candidate("fuelcheck","U91","NSW",-28.65,153.61,180,fuel="U91")]
    r=search_cheapest(c,centre=CENTRE,radius_km=20,enabled_providers={"fuelcheck"},native_fuel_code="U91")
    assert [str(x.station.native_id) for x in r]==["U91"]

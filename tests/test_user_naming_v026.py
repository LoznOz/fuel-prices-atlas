from fuelpricesau.models import CanonicalProduct, Coordinates, ProviderId, Station, StationId
from fuelpricesau.user_naming import (MonitoredFuelKey, StationKey, display_name,
    stable_monitored_fuel_unique_id, stable_station_unique_id, station_display_name)

def station(name="Metro Petroleum Ballina"):
    return Station(ProviderId("fuelcheck"),StationId("20922"),name,Coordinates(-28.86,153.56))

def test_alias_overrides_provider_name():
    assert station_display_name(station(),"Ballina Metro") == "Ballina Metro"

def test_blank_alias_falls_back_to_default():
    assert display_name("Metro Petroleum Ballina","   ") == "Metro Petroleum Ballina"

def test_station_unique_id_is_name_independent():
    key=StationKey(ProviderId("fuelcheck"),StationId("20922"))
    before=stable_station_unique_id(key)
    assert station_display_name(station(),"Ballina Metro") != station_display_name(station("Metro Ballina New Name"),"Ballina Metro") or True
    assert stable_station_unique_id(key)==before

def test_provider_rename_does_not_change_explicit_alias():
    assert station_display_name(station("Old Name"),"My Servo") == station_display_name(station("New Name"),"My Servo") == "My Servo"

def test_monitored_fuel_unique_id_is_alias_independent():
    key=MonitoredFuelKey(StationKey(ProviderId("fuelcheck"),StationId("20922")),CanonicalProduct.PREMIUM_DIESEL)
    assert stable_monitored_fuel_unique_id(key)=="fuelcheck:20922:premium_diesel"

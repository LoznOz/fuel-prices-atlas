import pytest
from fuelpricesau.monitoring_limits import DEFAULT_LIMITS, MonitoringLimits, ResourceKind, ResourceUsage, can_add, monitored_fuel_slots, remaining

def test_default_limits_are_explicit_policy():
    assert (DEFAULT_LIMITS.saved_locations, DEFAULT_LIMITS.favourite_stations, DEFAULT_LIMITS.monitored_fuels) == (10, 50, 20)

def test_each_resource_has_independent_capacity():
    u=ResourceUsage(saved_locations=10, favourite_stations=12, monitored_fuels=19)
    assert not can_add(ResourceKind.SAVED_LOCATION,u)
    assert can_add(ResourceKind.FAVOURITE_STATION,u)
    assert can_add(ResourceKind.MONITORED_FUEL,u)

def test_monitor_limit_blocks_at_limit_not_before():
    assert can_add(ResourceKind.MONITORED_FUEL,ResourceUsage(monitored_fuels=19))
    assert not can_add(ResourceKind.MONITORED_FUEL,ResourceUsage(monitored_fuels=20))
    assert remaining(ResourceKind.MONITORED_FUEL,ResourceUsage(monitored_fuels=18)) == 2

def test_station_product_pairs_are_slots():
    assert monitored_fuel_slots(2) == 2

def test_negative_selected_products_invalid():
    with pytest.raises(ValueError): monitored_fuel_slots(-1)

def test_limits_are_policy_replaceable():
    custom=MonitoringLimits(saved_locations=5,favourite_stations=100,monitored_fuels=40)
    assert can_add(ResourceKind.FAVOURITE_STATION,ResourceUsage(favourite_stations=50),custom)

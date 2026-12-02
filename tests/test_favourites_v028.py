import pytest
from fuelpricesau.favourites import FavouriteStation, default_fuel_selection

def test_favourite_requires_monitored_fuel():
    with pytest.raises(ValueError):
        FavouriteStation("station:1", ())

def test_one_or_more_fuels_are_valid():
    f=FavouriteStation("station:1", ("PDL","U91"))
    assert f.monitor_count == 2

def test_duplicate_fuels_rejected():
    with pytest.raises(ValueError):
        FavouriteStation("station:1", ("PDL","PDL"))

def test_available_preferred_fuels_are_preselected_in_preference_order():
    assert default_fuel_selection(("U91","PDL","E10"),("PDL","U91")) == ("PDL","U91")

def test_unavailable_preference_does_not_trigger_arbitrary_selection():
    assert default_fuel_selection(("U91","E10"),("PDL",)) == ()

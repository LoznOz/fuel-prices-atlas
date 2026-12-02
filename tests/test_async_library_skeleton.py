
from fuelpricesau.providers.fuelcheck import FuelCheckProvider,PRICES_PATH,PRICES_NEW_PATH,REFERENCE_PATH
def test_verified_paths_are_v2():
    assert PRICES_PATH=="/FuelPriceCheck/v2/fuel/prices"
    assert PRICES_NEW_PATH=="/FuelPriceCheck/v2/fuel/prices/new"
    assert REFERENCE_PATH=="/FuelCheckRefData/v2/fuel/lovs"

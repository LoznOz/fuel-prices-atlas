from types import SimpleNamespace
import pytest
from fuelpricesau import CanonicalProduct, Coordinates, SearchContext
from fuelpricesau.providers.nsw_tas import NSWTasProvider

class FakeBackend:
    def __init__(self):
        self.last_fuel = None
    async def get_reference_data(self, modified_since=None, states=None):
        return SimpleNamespace(fuel_types=[
            SimpleNamespace(code="U91", name="Unleaded 91"),
            SimpleNamespace(code="P95-P98", name="Premium 95/98"),
            SimpleNamespace(code="NEW", name="New provider product"),
        ])
    async def get_fuel_prices_within_radius(self, latitude, longitude, radius, fuel_type, brands=None, named_location=None, sort_by="price", sort_ascending=True):
        self.last_fuel = fuel_type
        station = SimpleNamespace(code=123, name="Test Servo", brand="Test", address="1 Test St", au_state="NSW", latitude=-28.68, longitude=153.52)
        price = SimpleNamespace(fuel_type="U91", price=179.9, price_unit="c/L", last_updated=None)
        return [SimpleNamespace(station=station, price=price)]

@pytest.mark.asyncio
async def test_reference_data_is_lossless_and_groups_are_not_physical_products():
    provider = NSWTasProvider(FakeBackend())
    products = await provider.async_products()
    assert [p.native_code for p in products] == ["U91", "P95-P98", "NEW"]
    assert products[0].canonical is CanonicalProduct.U91
    assert products[1].is_search_group is True
    assert products[2].canonical is None

@pytest.mark.asyncio
async def test_canonical_search_maps_to_native_code():
    backend = FakeBackend()
    provider = NSWTasProvider(backend)
    result = await provider.async_search(SearchContext(
        center=Coordinates(-28.68, 153.52), radius_km=10,
        products=frozenset({CanonicalProduct.U91}),
    ))
    assert backend.last_fuel == "U91"
    assert result.prices[0].price == 179.9
    assert result.stations[0].native_id == "123"

@pytest.mark.asyncio
async def test_native_search_group_can_be_passed_without_corrupting_product_model():
    backend = FakeBackend()
    provider = NSWTasProvider(backend)
    await provider.async_search(SearchContext(
        center=Coordinates(-28.68, 153.52), radius_km=10,
        native_product_code="P95-P98",
    ))
    assert backend.last_fuel == "P95-P98"

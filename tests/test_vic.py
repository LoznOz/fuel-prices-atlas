
from datetime import UTC, datetime
import pytest
from fuelpricesau import CanonicalProduct, Coordinates, SearchContext, TemporalClass
from fuelpricesau.providers.vic import VicFuelType, VicPrice, VicProvider, VicStation

class FakeBackend:
    async def async_validate(self): return None
    async def async_fuel_types(self):
        return [VicFuelType("U91","Unleaded 91"),VicFuelType("NEW","Future New Fuel")]
    async def async_stations(self):
        return [VicStation("V1","Test VIC","1 Test St","Test",-37.81,144.96)]
    async def async_prices(self):
        return [VicPrice("V1","U91",189.9,datetime(2026,9,30,2,0,0,tzinfo=UTC))]

@pytest.mark.asyncio
async def test_vic_price_is_explicitly_delayed():
    r=await VicProvider(FakeBackend()).async_search(SearchContext(
        center=Coordinates(-37.81,144.96),radius_km=10,
        products=frozenset({CanonicalProduct.U91})
    ))
    assert r.prices[0].temporal_class is TemporalClass.DELAYED
    assert r.prices[0].price==189.9

@pytest.mark.asyncio
async def test_unknown_vic_product_is_preserved():
    products=await VicProvider(FakeBackend()).async_products()
    p=next(x for x in products if str(x.native_code)=="NEW")
    assert p.canonical is None
    assert p.native_name=="Future New Fuel"

@pytest.mark.asyncio
async def test_vic_capabilities_do_not_claim_current_prices():
    caps=VicProvider(FakeBackend()).capabilities
    assert caps.current_prices is False
    assert caps.delayed_prices is True

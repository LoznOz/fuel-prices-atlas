
from datetime import datetime
import pytest
from fuelpricesau import CanonicalProduct, Coordinates, SearchContext
from fuelpricesau.providers.sa import SaFuelType, SaPrice, SaProvider, SaSite

class FakeBackend:
    async def async_validate(self): return None
    async def async_fuel_types(self):
        return [SaFuelType(5,"Premium Unleaded 95"),SaFuelType(14,"Premium Diesel"),
                SaFuelType(99,"Future New Fuel")]
    async def async_sites(self):
        return [SaSite(61501045,"Test SA","1 Test Rd","Test",-34.90,138.60)]
    async def async_prices(self):
        return [
            SaPrice(61501045,5,1959.0,datetime(2026,10,1,2,0,0),"T"),
            SaPrice(61501045,14,9999.0,datetime(2026,10,1,2,1,0),"T"),
        ]

@pytest.mark.asyncio
async def test_sa_current_price_and_utc_timestamp():
    r=await SaProvider(FakeBackend()).async_search(SearchContext(
        center=Coordinates(-34.90,138.60),radius_km=10,
        products=frozenset({CanonicalProduct.P95})
    ))
    assert r.prices[0].price==195.9
    assert r.prices[0].observed_at.utcoffset().total_seconds()==0

@pytest.mark.asyncio
async def test_9999_is_availability_not_a_fake_price():
    r=await SaProvider(FakeBackend()).async_search(SearchContext(
        center=Coordinates(-34.90,138.60),radius_km=10,
        products=frozenset({CanonicalProduct.PREMIUM_DIESEL})
    ))
    assert r.prices==()
    assert len(r.availability)==1
    assert r.availability[0].available is False

@pytest.mark.asyncio
async def test_unknown_reference_product_survives_losslessly():
    products=await SaProvider(FakeBackend()).async_products()
    p=next(p for p in products if str(p.native_code)=="99")
    assert p.native_name=="Future New Fuel"
    assert p.canonical is None

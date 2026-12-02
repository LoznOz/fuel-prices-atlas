
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
import pytest
from fuelpricesau import CanonicalProduct, Coordinates, SearchContext, TemporalClass
from fuelpricesau.providers.wa import WaPriceItem, WaProvider

PERTH=ZoneInfo("Australia/Perth")

class FakeBackend:
    def __init__(self): self.calls=0
    async def async_validate(self): return None
    async def async_prices(self, *, product_codes, include_today, include_tomorrow):
        self.calls+=1
        now=datetime.now(PERTH)
        today=now.replace(hour=0,minute=0,second=0,microsecond=0)
        tomorrow=today+timedelta(days=1)
        base=dict(station_id="-31.95,115.86",name="Test Fuel",address="1 Test St",
                  brand="Test",latitude=-31.95,longitude=115.86,product_code=1)
        return [
            WaPriceItem(**base,price_cpl=179.9,effective_date=today),
            WaPriceItem(**base,price_cpl=189.9,effective_date=tomorrow),
        ]

@pytest.mark.asyncio
async def test_current_and_future_prices_coexist():
    p=WaProvider(FakeBackend())
    r=await p.async_search(SearchContext(
        center=Coordinates(-31.95,115.86),radius_km=10,
        products=frozenset({CanonicalProduct.U91})
    ))
    assert {x.temporal_class for x in r.prices} == {TemporalClass.CURRENT,TemporalClass.FUTURE}
    assert len(r.stations)==1

@pytest.mark.asyncio
async def test_effective_windows_are_24_hours_from_6am_awst():
    p=WaProvider(FakeBackend())
    r=await p.async_search(SearchContext(center=Coordinates(-31.95,115.86),radius_km=10))
    for x in r.prices:
        assert x.effective_from.hour==6
        assert x.effective_until-x.effective_from==timedelta(days=1)
        assert x.effective_from.tzinfo is not None

@pytest.mark.asyncio
async def test_provider_contract_does_not_need_a_future_prices_method():
    backend=FakeBackend(); p=WaProvider(backend)
    r=await p.async_search(SearchContext(center=Coordinates(-31.95,115.86),radius_km=10))
    assert backend.calls==1
    assert len(r.prices)==2

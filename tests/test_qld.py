
from datetime import datetime
import pytest
from fuelpricesau import CanonicalProduct, Coordinates, SearchContext
from fuelpricesau.providers.qld import QldPrice, QldProvider, QldSite

class FakeBackend:
    def __init__(self):
        self.snapshot_calls = 0
    async def async_validate(self): return None
    async def async_snapshot(self):
        self.snapshot_calls += 1
        return (
            [
                QldSite(1, "Near", "1 Near St", "Brand", -28.0, 153.0),
                QldSite(2, "Far", "2 Far St", None, -20.0, 145.0),
            ],
            [
                QldPrice(1, 5, 1909, datetime(2026, 10, 1, 1, 2, 3)),
                QldPrice(1, 8, 1999, datetime(2026, 10, 1, 1, 2, 3)),
                QldPrice(2, 5, 1800, None),
            ],
        )

@pytest.mark.asyncio
async def test_bulk_snapshot_is_fetched_once_then_filtered_locally():
    backend=FakeBackend(); p=QldProvider(backend)
    result=await p.async_search(SearchContext(
        center=Coordinates(-28.0,153.0), radius_km=20,
        products=frozenset({CanonicalProduct.P95}),
    ))
    assert backend.snapshot_calls == 1
    assert [s.native_id for s in result.stations] == ["1"]
    assert len(result.prices) == 1
    assert result.prices[0].product.canonical is CanonicalProduct.P95
    assert result.prices[0].price == 190.9

@pytest.mark.asyncio
async def test_p95_and_p98_are_not_collapsed():
    p=QldProvider(FakeBackend())
    result=await p.async_search(SearchContext(
        center=Coordinates(-28.0,153.0), radius_km=20,
        products=frozenset({CanonicalProduct.P95, CanonicalProduct.P98}),
    ))
    assert {x.product.canonical for x in result.prices} == {CanonicalProduct.P95, CanonicalProduct.P98}

@pytest.mark.asyncio
async def test_transaction_date_utc_becomes_aware_utc():
    p=QldProvider(FakeBackend())
    result=await p.async_search(SearchContext(
        center=Coordinates(-28.0,153.0), radius_km=20,
        products=frozenset({CanonicalProduct.P95}),
    ))
    assert result.prices[0].observed_at.utcoffset().total_seconds() == 0

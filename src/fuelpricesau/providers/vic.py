
from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from math import asin, cos, radians, sin, sqrt
from typing import Protocol, Sequence

from ..capabilities import ProviderCapabilities
from ..models import (
    CanonicalProduct, Coordinates, NativeProductCode, PriceObservation, ProviderId,
    ProviderProduct, SearchContext, SearchResult, Station, StationId, TemporalClass,
)

PROVIDER_ID = ProviderId("vic_servo_saver_open_data")

# The public documentation confirms station metadata, fuel types and prices, but the
# exact authorised response schema/catalogue is onboarding material. Keep mapping
# name-based and lossless until a Consumer ID allows payload verification.
_CANONICAL_BY_NAME = {
    "Unleaded": CanonicalProduct.U91,
    "Unleaded 91": CanonicalProduct.U91,
    "E10": CanonicalProduct.E10,
    "Premium 95": CanonicalProduct.P95,
    "Premium Unleaded 95": CanonicalProduct.P95,
    "Premium 98": CanonicalProduct.P98,
    "Premium Unleaded 98": CanonicalProduct.P98,
    "Diesel": CanonicalProduct.DIESEL,
    "Premium Diesel": CanonicalProduct.PREMIUM_DIESEL,
    "LPG": CanonicalProduct.LPG,
}

@dataclass(frozen=True, slots=True)
class VicFuelType:
    native_code: str
    name: str

@dataclass(frozen=True, slots=True)
class VicStation:
    station_id: str
    name: str
    address: str
    brand: str | None
    latitude: float
    longitude: float

@dataclass(frozen=True, slots=True)
class VicPrice:
    station_id: str
    fuel_code: str
    price_cpl: float
    source_timestamp: datetime | None

class VicBackend(Protocol):
    """Authorised Servo Saver Open Data API backend.

    Public evidence establishes JSON, statewide station/price data, API Consumer ID,
    rate limiting, and an intentional ~24-hour publication delay. Exact endpoint and
    payload field names must be verified from authorised onboarding documentation.
    """
    async def async_validate(self) -> None: ...
    async def async_fuel_types(self) -> Sequence[VicFuelType]: ...
    async def async_stations(self) -> Sequence[VicStation]: ...
    async def async_prices(self) -> Sequence[VicPrice]: ...

def _distance_km(a: Coordinates, b: Coordinates) -> float:
    r=6371.0088
    lat1,lon1,lat2,lon2=map(radians,(a.latitude,a.longitude,b.latitude,b.longitude))
    h=sin((lat2-lat1)/2)**2+cos(lat1)*cos(lat2)*sin((lon2-lon1)/2)**2
    return 2*r*asin(sqrt(h))

class VicProvider:
    def __init__(self, backend: VicBackend) -> None:
        self._backend=backend

    @property
    def provider_id(self) -> ProviderId:
        return PROVIDER_ID

    @property
    def capabilities(self) -> ProviderCapabilities:
        return ProviderCapabilities(
            current_prices=False,
            delayed_prices=True,
            reference_products=True,
            bulk_acquisition=True,
        )

    async def async_validate(self) -> None:
        await self._backend.async_validate()

    async def async_products(self) -> tuple[ProviderProduct, ...]:
        return tuple(
            ProviderProduct(
                provider=PROVIDER_ID,
                native_code=NativeProductCode(x.native_code),
                native_name=x.name,
                canonical=_CANONICAL_BY_NAME.get(x.name),
            )
            for x in await self._backend.async_fuel_types()
        )

    async def async_search(self, context: SearchContext) -> SearchResult:
        products=await self.async_products()
        by_code={str(p.native_code):p for p in products}

        if context.native_product_code is not None:
            requested={str(context.native_product_code)}
        else:
            requested={
                code for code,p in by_code.items()
                if not context.products or p.canonical in context.products
            }

        stations_raw, prices_raw = await self._backend.async_stations(), await self._backend.async_prices()
        nearby={}
        for station in stations_raw:
            loc=Coordinates(station.latitude,station.longitude)
            d=_distance_km(context.center,loc)
            if d<=context.radius_km:
                nearby[station.station_id]=(station,d)

        stations=tuple(
            Station(
                provider=PROVIDER_ID,native_id=StationId(station.station_id),name=station.name,
                brand=station.brand,address=station.address,jurisdiction="VIC",
                location=Coordinates(station.latitude,station.longitude),distance_km=d
            )
            for station,d in sorted(nearby.values(),key=lambda x:x[1])
        )

        retrieved=datetime.now(UTC)
        observations=[]
        for row in prices_raw:
            if row.station_id not in nearby or row.fuel_code not in requested:
                continue
            product=by_code.get(row.fuel_code) or ProviderProduct(
                provider=PROVIDER_ID,native_code=NativeProductCode(row.fuel_code),
                native_name=row.fuel_code,canonical=None
            )
            observed=row.source_timestamp
            # Do not invent timezone semantics from an as-yet unverified payload.
            if observed is not None and observed.tzinfo is None:
                observed=None
            observations.append(PriceObservation(
                provider=PROVIDER_ID,station_id=StationId(row.station_id),product=product,
                price=float(row.price_cpl),unit="c/L",
                temporal_class=TemporalClass.DELAYED,retrieved_at=retrieved,
                observed_at=observed,
            ))
        return SearchResult(stations=stations,prices=tuple(observations))

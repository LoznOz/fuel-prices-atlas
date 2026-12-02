
from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from math import asin, cos, radians, sin, sqrt
from typing import Protocol, Sequence

from ..capabilities import ProviderCapabilities
from ..models import (
    CanonicalProduct, Coordinates, NativeProductCode, PriceObservation, ProductAvailability,
    ProviderId, ProviderProduct, SearchContext, SearchResult, Station, StationId, TemporalClass,
)

PROVIDER_ID = ProviderId("sa_safpis")

# Only mappings explicitly evidenced by the official guide / current SA consumer material are
# encoded here. The live GetCountryFuelTypes catalogue remains authoritative.
_CANONICAL_BY_NAME = {
    "Unleaded": CanonicalProduct.U91,
    "Unleaded 91": CanonicalProduct.U91,
    "Premium Unleaded 95": CanonicalProduct.P95,
    "Premium Unleaded 98": CanonicalProduct.P98,
    "Diesel": CanonicalProduct.DIESEL,
    "Premium Diesel": CanonicalProduct.PREMIUM_DIESEL,
    "E10": CanonicalProduct.E10,
    "E85": CanonicalProduct.E85,
    "LPG": CanonicalProduct.LPG,
}

@dataclass(frozen=True, slots=True)
class SaFuelType:
    fuel_id: int
    name: str

@dataclass(frozen=True, slots=True)
class SaSite:
    site_id: int
    name: str
    address: str
    brand: str | None
    latitude: float
    longitude: float

@dataclass(frozen=True, slots=True)
class SaPrice:
    site_id: int
    fuel_id: int
    price_tenths_cpl: float
    transaction_date_utc: datetime
    collection_method: str | None = None

class SaBackend(Protocol):
    """SAFPIS Direct API backend.

    Production implementation must use a registered Data Publisher Subscriber Token.
    Reference/site data should be cached around 24h; prices must not be polled more than
    once per minute, matching the official API guide.
    """
    async def async_validate(self) -> None: ...
    async def async_fuel_types(self) -> Sequence[SaFuelType]: ...
    async def async_sites(self) -> Sequence[SaSite]: ...
    async def async_prices(self) -> Sequence[SaPrice]: ...

def _distance_km(a: Coordinates, b: Coordinates) -> float:
    r=6371.0088
    lat1,lon1,lat2,lon2=map(radians,(a.latitude,a.longitude,b.latitude,b.longitude))
    h=sin((lat2-lat1)/2)**2+cos(lat1)*cos(lat2)*sin((lon2-lon1)/2)**2
    return 2*r*asin(sqrt(h))

class SaProvider:
    def __init__(self, backend: SaBackend) -> None:
        self._backend=backend

    @property
    def provider_id(self) -> ProviderId:
        return PROVIDER_ID

    @property
    def capabilities(self) -> ProviderCapabilities:
        return ProviderCapabilities(
            current_prices=True,
            availability=True,
            reference_products=True,
            bulk_acquisition=True,
        )

    async def async_validate(self) -> None:
        await self._backend.async_validate()

    async def async_products(self) -> tuple[ProviderProduct, ...]:
        fuels=await self._backend.async_fuel_types()
        return tuple(
            ProviderProduct(
                provider=PROVIDER_ID,
                native_code=NativeProductCode(str(f.fuel_id)),
                native_name=f.name,
                canonical=_CANONICAL_BY_NAME.get(f.name),
            ) for f in fuels
        )

    async def async_search(self, context: SearchContext) -> SearchResult:
        fuels=await self.async_products()
        by_id={int(str(p.native_code)):p for p in fuels}

        if context.native_product_code is not None:
            try:
                requested={int(str(context.native_product_code))}
            except ValueError as err:
                raise ValueError("SA native product code must be a numeric FuelId") from err
        else:
            requested={
                fuel_id for fuel_id,p in by_id.items()
                if not context.products or p.canonical in context.products
            }

        sites_raw, prices_raw = await self._backend.async_sites(), await self._backend.async_prices()
        nearby={}
        for site in sites_raw:
            loc=Coordinates(site.latitude,site.longitude)
            d=_distance_km(context.center,loc)
            if d<=context.radius_km:
                nearby[site.site_id]=(site,d)

        stations=tuple(
            Station(
                provider=PROVIDER_ID,native_id=StationId(str(site.site_id)),name=site.name,
                brand=site.brand,address=site.address,jurisdiction="SA",location=Coordinates(
                    site.latitude,site.longitude),distance_km=d
            )
            for site,d in sorted(nearby.values(),key=lambda x:x[1])
        )

        retrieved=datetime.now(UTC)
        observations=[]
        availability=[]
        for row in prices_raw:
            if row.site_id not in nearby or row.fuel_id not in requested:
                continue
            product=by_id.get(row.fuel_id) or ProviderProduct(
                provider=PROVIDER_ID,native_code=NativeProductCode(str(row.fuel_id)),
                native_name=f"FuelId {row.fuel_id}",canonical=None
            )
            observed=row.transaction_date_utc
            if observed.tzinfo is None:
                observed=observed.replace(tzinfo=UTC)

            # Official SAFPIS API: 9999 means the product is currently unavailable.
            if float(row.price_tenths_cpl)==9999.0:
                availability.append(ProductAvailability(
                    provider=PROVIDER_ID,station_id=StationId(str(row.site_id)),
                    product=product,available=False,retrieved_at=retrieved,observed_at=observed
                ))
                continue

            observations.append(PriceObservation(
                provider=PROVIDER_ID,station_id=StationId(str(row.site_id)),product=product,
                price=float(row.price_tenths_cpl)/10.0,unit="c/L",
                temporal_class=TemporalClass.CURRENT,retrieved_at=retrieved,observed_at=observed
            ))
            availability.append(ProductAvailability(
                provider=PROVIDER_ID,station_id=StationId(str(row.site_id)),
                product=product,available=True,retrieved_at=retrieved,observed_at=observed
            ))

        return SearchResult(stations=stations,prices=tuple(observations),availability=tuple(availability))

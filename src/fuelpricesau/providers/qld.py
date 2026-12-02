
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

PROVIDER_ID = ProviderId("qld_fpps")

# Evidence-backed Direct API IDs from the existing reference implementation.
# Keep 95 and 98 distinct: collapsing both to "premium" loses physical product identity.
_CANONICAL: dict[int, CanonicalProduct] = {
    2: CanonicalProduct.U91,
    3: CanonicalProduct.DIESEL,
    4: CanonicalProduct.LPG,
    5: CanonicalProduct.P95,
    8: CanonicalProduct.P98,
    10: CanonicalProduct.E85,
    11: CanonicalProduct.PREMIUM_DIESEL,
    12: CanonicalProduct.E10,
    14: CanonicalProduct.PREMIUM_DIESEL,
    19: CanonicalProduct.E85,
}

@dataclass(frozen=True, slots=True)
class QldSite:
    site_id: int
    name: str
    address: str
    brand: str | None
    latitude: float
    longitude: float

@dataclass(frozen=True, slots=True)
class QldPrice:
    site_id: int
    fuel_id: int
    price_tenths_cpl: int | float
    transaction_date_utc: datetime | None

class QldBackend(Protocol):
    """Backend returns one coherent statewide snapshot.

    A live implementation may fetch the sites and price endpoints concurrently and cache
    them as one snapshot. Search must not trigger one upstream call per station.
    """
    async def async_validate(self) -> None: ...
    async def async_snapshot(self) -> tuple[Sequence[QldSite], Sequence[QldPrice]]: ...

def _distance_km(a: Coordinates, b: Coordinates) -> float:
    r = 6371.0088
    lat1, lon1, lat2, lon2 = map(radians, (a.latitude, a.longitude, b.latitude, b.longitude))
    dlat, dlon = lat2-lat1, lon2-lon1
    h = sin(dlat/2)**2 + cos(lat1)*cos(lat2)*sin(dlon/2)**2
    return 2*r*asin(sqrt(h))

class QldProvider:
    def __init__(self, backend: QldBackend) -> None:
        self._backend = backend

    @property
    def provider_id(self) -> ProviderId:
        return PROVIDER_ID

    @property
    def capabilities(self) -> ProviderCapabilities:
        return ProviderCapabilities(current_prices=True, bulk_acquisition=True)

    async def async_validate(self) -> None:
        await self._backend.async_validate()

    async def async_search(self, context: SearchContext) -> SearchResult:
        if context.native_product_code is not None:
            try:
                requested_native = {int(str(context.native_product_code))}
            except ValueError as err:
                raise ValueError("QLD native product code must be a numeric FuelId") from err
        else:
            requested_native = {
                fuel_id for fuel_id, canonical in _CANONICAL.items()
                if not context.products or canonical in context.products
            }

        sites_raw, prices_raw = await self._backend.async_snapshot()
        nearby: dict[int, tuple[QldSite, float]] = {}
        for site in sites_raw:
            distance = _distance_km(
                context.center, Coordinates(site.latitude, site.longitude)
            )
            if distance <= context.radius_km:
                nearby[site.site_id] = (site, distance)

        stations = tuple(
            Station(
                provider=PROVIDER_ID,
                native_id=StationId(str(site.site_id)),
                name=site.name,
                brand=site.brand,
                address=site.address,
                jurisdiction="QLD",
                location=Coordinates(site.latitude, site.longitude),
                distance_km=distance,
            )
            for site, distance in sorted(nearby.values(), key=lambda item: item[1])
        )

        retrieved = datetime.now(UTC)
        observations: list[PriceObservation] = []
        for price in prices_raw:
            if price.site_id not in nearby or price.fuel_id not in requested_native:
                continue
            canonical = _CANONICAL.get(price.fuel_id)
            # Unknown IDs are preserved only when explicitly requested natively. Otherwise
            # there is no portable product selector for them yet.
            if canonical is None and context.native_product_code is None:
                continue
            observed = price.transaction_date_utc
            if observed is not None and observed.tzinfo is None:
                # Field is explicitly named TransactionDateutc by the source. Interpret a
                # naive parsed value as UTC rather than discarding a known UTC semantic.
                observed = observed.replace(tzinfo=UTC)
            observations.append(
                PriceObservation(
                    provider=PROVIDER_ID,
                    station_id=StationId(str(price.site_id)),
                    product=ProviderProduct(
                        provider=PROVIDER_ID,
                        native_code=NativeProductCode(str(price.fuel_id)),
                        native_name=f"FuelId {price.fuel_id}",
                        canonical=canonical,
                    ),
                    price=float(price.price_tenths_cpl) / 10.0,
                    unit="c/L",
                    temporal_class=TemporalClass.CURRENT,
                    retrieved_at=retrieved,
                    observed_at=observed,
                )
            )
        return SearchResult(stations=stations, prices=tuple(observations))

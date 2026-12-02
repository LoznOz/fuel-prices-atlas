from __future__ import annotations
from datetime import UTC, datetime
from typing import Any, Protocol

from ..capabilities import ProviderCapabilities
from ..models import (
    CanonicalProduct, Coordinates, NativeProductCode, PriceObservation, ProviderId,
    ProviderProduct, SearchContext, SearchResult, Station, StationId, TemporalClass,
)

PROVIDER_ID = ProviderId("nsw_tas_fuelcheck")

_CANONICAL: dict[str, CanonicalProduct] = {
    "U91": CanonicalProduct.U91, "P95": CanonicalProduct.P95,
    "P98": CanonicalProduct.P98, "E10": CanonicalProduct.E10,
    "E85": CanonicalProduct.E85, "DL": CanonicalProduct.DIESEL,
    "PDL": CanonicalProduct.PREMIUM_DIESEL, "B20": CanonicalProduct.B20,
    "LPG": CanonicalProduct.LPG, "CNG": CanonicalProduct.CNG,
    "LNG": CanonicalProduct.LNG, "H2": CanonicalProduct.HYDROGEN,
}
_SEARCH_GROUPS = {"E10-U91", "P95-P98"}

class NSWBackend(Protocol):
    async def get_fuel_prices_within_radius(
        self, latitude: float, longitude: float, radius: int, fuel_type: str,
        brands: list[str] | None = None, named_location: str | None = None,
        sort_by: str = "price", sort_ascending: bool = True,
    ) -> list[Any]: ...
    async def get_reference_data(
        self, modified_since: datetime | None = None, states: list[str] | None = None
    ) -> Any: ...

class NSWTasProvider:
    def __init__(self, backend: NSWBackend, *, state: str = "NSW") -> None:
        self._backend = backend
        self._state = state

    @property
    def provider_id(self) -> ProviderId:
        return PROVIDER_ID

    @property
    def capabilities(self) -> ProviderCapabilities:
        return ProviderCapabilities(
            current_prices=True, reference_products=True,
            server_side_radius_search=True,
        )

    async def async_validate(self) -> None:
        # A lightweight reference-data request validates credentials and schema.
        await self._backend.get_reference_data(states=[self._state])

    async def async_products(self) -> tuple[ProviderProduct, ...]:
        ref = await self._backend.get_reference_data(states=[self._state])
        return tuple(
            ProviderProduct(
                provider=PROVIDER_ID,
                native_code=NativeProductCode(ft.code),
                native_name=ft.name,
                canonical=_CANONICAL.get(ft.code),
                is_search_group=ft.code in _SEARCH_GROUPS,
            )
            for ft in ref.fuel_types
        )

    async def async_search(self, context: SearchContext) -> SearchResult:
        code = context.native_product_code
        if code is None:
            if len(context.products) != 1:
                raise ValueError(
                    "NSW/TAS nearby search requires one canonical product or a native product/search-group code"
                )
            canonical = next(iter(context.products))
            reverse = {value: key for key, value in _CANONICAL.items()}
            native = reverse.get(canonical)
            if native is None:
                raise ValueError(f"No NSW/TAS native mapping for {canonical}")
            code = NativeProductCode(native)

        rows = await self._backend.get_fuel_prices_within_radius(
            latitude=context.center.latitude,
            longitude=context.center.longitude,
            radius=max(1, round(context.radius_km)),
            fuel_type=str(code),
        )
        retrieved = datetime.now(UTC)
        stations: dict[StationId, Station] = {}
        prices: list[PriceObservation] = []

        for row in rows:
            source_station = row.station
            source_price = row.price
            sid = StationId(str(source_station.code))
            stations[sid] = Station(
                provider=PROVIDER_ID, native_id=sid, name=source_station.name,
                brand=source_station.brand, address=source_station.address,
                jurisdiction=source_station.au_state,
                location=Coordinates(source_station.latitude, source_station.longitude),
            )
            native_code = NativeProductCode(source_price.fuel_type)
            product = ProviderProduct(
                provider=PROVIDER_ID, native_code=native_code,
                native_name=source_price.fuel_type,
                canonical=_CANONICAL.get(source_price.fuel_type),
                is_search_group=source_price.fuel_type in _SEARCH_GROUPS,
            )
            observed = source_price.last_updated
            if observed is not None and observed.tzinfo is None:
                # Existing client returns provider local wall time without timezone.
                # Do not pretend it is UTC; timezone normalisation remains an adapter TODO.
                observed = None
            prices.append(
                PriceObservation(
                    provider=PROVIDER_ID, station_id=sid, product=product,
                    price=float(source_price.price),
                    unit=source_price.price_unit or "c/L",
                    temporal_class=TemporalClass.CURRENT,
                    retrieved_at=retrieved, observed_at=observed,
                )
            )
        return SearchResult(stations=tuple(stations.values()), prices=tuple(prices))

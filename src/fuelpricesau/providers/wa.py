
from __future__ import annotations
from dataclasses import dataclass
from datetime import datetime
from math import asin, cos, radians, sin, sqrt
from typing import Protocol, Sequence
from zoneinfo import ZoneInfo

from ..capabilities import ProviderCapabilities
from ..models import (
    CanonicalProduct, Coordinates, NativeProductCode, PriceObservation, ProviderId,
    ProviderProduct, SearchContext, SearchResult, Station, StationId, TemporalClass,
)

PROVIDER_ID=ProviderId("wa_fuelwatch")
PERTH=ZoneInfo("Australia/Perth")
_CANONICAL={1:CanonicalProduct.U91,2:CanonicalProduct.P95,4:CanonicalProduct.DIESEL,
            5:CanonicalProduct.LPG,6:CanonicalProduct.E10}

@dataclass(frozen=True, slots=True)
class WaPriceItem:
    station_id: str
    name: str
    address: str
    brand: str | None
    latitude: float
    longitude: float
    product_code: int
    price_cpl: float
    effective_date: datetime

class WaBackend(Protocol):
    async def async_validate(self) -> None: ...
    async def async_prices(
        self, *, product_codes: Sequence[int], include_today: bool, include_tomorrow: bool
    ) -> Sequence[WaPriceItem]: ...

def _distance_km(a:Coordinates,b:Coordinates)->float:
    r=6371.0088
    lat1,lon1,lat2,lon2=map(radians,(a.latitude,a.longitude,b.latitude,b.longitude))
    h=sin((lat2-lat1)/2)**2+cos(lat1)*cos(lat2)*sin((lon2-lon1)/2)**2
    return 2*r*asin(sqrt(h))

class WaProvider:
    def __init__(self, backend: WaBackend)->None:
        self._backend=backend

    @property
    def provider_id(self)->ProviderId: return PROVIDER_ID

    @property
    def capabilities(self)->ProviderCapabilities:
        return ProviderCapabilities(current_prices=True,future_prices=True,bulk_acquisition=True)

    async def async_validate(self)->None:
        await self._backend.async_validate()

    async def async_search(self, context:SearchContext)->SearchResult:
        if context.native_product_code is not None:
            try: requested={int(str(context.native_product_code))}
            except ValueError as err: raise ValueError("WA product code must be numeric") from err
        else:
            requested={code for code,canonical in _CANONICAL.items()
                       if not context.products or canonical in context.products}
        items=await self._backend.async_prices(
            product_codes=sorted(requested), include_today=True, include_tomorrow=True
        )
        now=datetime.now(PERTH)
        stations={}
        observations=[]
        for item in items:
            loc=Coordinates(item.latitude,item.longitude)
            distance=_distance_km(context.center,loc)
            if distance>context.radius_km: continue
            sid=StationId(item.station_id)
            stations[sid]=Station(
                provider=PROVIDER_ID,native_id=sid,name=item.name,brand=item.brand,
                address=item.address,jurisdiction="WA",location=loc,distance_km=distance
            )
            effective=item.effective_date
            if effective.tzinfo is None: effective=effective.replace(tzinfo=PERTH)
            temporal=TemporalClass.FUTURE if effective.date()>now.date() else TemporalClass.CURRENT
            # WA retail prices are locked from 06:00 for 24 hours.
            effective_from=effective.replace(hour=6,minute=0,second=0,microsecond=0)
            from datetime import timedelta
            effective_until=effective_from+timedelta(days=1)
            code=item.product_code
            observations.append(PriceObservation(
                provider=PROVIDER_ID,station_id=sid,
                product=ProviderProduct(
                    provider=PROVIDER_ID,native_code=NativeProductCode(str(code)),
                    native_name=f"FuelWatch product {code}",canonical=_CANONICAL.get(code)
                ),
                price=float(item.price_cpl),unit="c/L",temporal_class=temporal,
                retrieved_at=now,effective_from=effective_from,effective_until=effective_until
            ))
        return SearchResult(
            stations=tuple(sorted(stations.values(),key=lambda s:s.distance_km or 0)),
            prices=tuple(observations)
        )


from __future__ import annotations
import base64, uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

from ..contract_review import AuthoritativeScope
from ..core_contract import ProviderBatch, ProviderStatus
from ..exceptions import (
    FPAAuthenticationError, FPAConnectionError, FPAMalformedDataError,
    FPAProviderError, FPARateLimitError, FPATimeoutError,
)
from ..models import (
    CanonicalProduct, Coordinates, NativeProductCode, PriceObservation,
    ProviderId, ProviderProduct, Station, StationId, TemporalClass,
)
from ..product_normalisation import normalise_product
from ..transport import AsyncHTTPTransport, HTTPResponse

FUELCHECK_PROVIDER=ProviderId("fuelcheck")
BASE_URL="https://api.onegov.nsw.gov.au"
AUTH_PATH="/oauth/client_credential/accesstoken"
REFERENCE_PATH="/FuelCheckRefData/v2/fuel/lovs"
PRICES_PATH="/FuelPriceCheck/v2/fuel/prices"
PRICES_NEW_PATH="/FuelPriceCheck/v2/fuel/prices/new"
NEARBY_PATH="/FuelPriceCheck/v2/fuel/prices/nearby"
STATION_PATH="/FuelPriceCheck/v2/fuel/prices/station/{station_code}"

# Explicit, conservative mapping from FuelCheck native codes already established in FPA.
DEFAULT_PRODUCT_MAPPINGS={
    ("fuelcheck","U91"): CanonicalProduct.U91,
    ("fuelcheck","E10"): CanonicalProduct.E10,
    ("fuelcheck","P95"): CanonicalProduct.P95,
    ("fuelcheck","P98"): CanonicalProduct.P98,
    ("fuelcheck","E85"): CanonicalProduct.E85,
    ("fuelcheck","DL"): CanonicalProduct.DIESEL,
    ("fuelcheck","PDL"): CanonicalProduct.PREMIUM_DIESEL,
    ("fuelcheck","LPG"): CanonicalProduct.LPG,
}

def _parse_timestamp(value: Any) -> datetime | None:
    if not isinstance(value,str) or not value.strip(): return None
    for fmt in ("%d/%m/%Y %H:%M:%S","%Y-%m-%d %H:%M:%S"):
        try: return datetime.strptime(value,fmt).replace(tzinfo=UTC)
        except ValueError: pass
    return None

@dataclass(slots=True)
class FuelCheckProvider:
    transport: AsyncHTTPTransport
    client_id: str
    client_secret: str
    base_url: str=BASE_URL
    product_mappings: dict[tuple[str,str],CanonicalProduct]=field(default_factory=lambda:dict(DEFAULT_PRODUCT_MAPPINGS))
    _token: str | None=field(default=None,init=False,repr=False)
    _token_expiry: datetime | None=field(default=None,init=False,repr=False)
    _fuel_names: dict[str,str]=field(default_factory=dict,init=False,repr=False)

    @property
    def provider_id(self): return FUELCHECK_PROVIDER
    @property
    def jurisdictions(self): return frozenset({"NSW","TAS","ACT"})

    async def _token_value(self) -> str:
        now=datetime.now(UTC)
        if self._token and self._token_expiry and now < self._token_expiry-timedelta(seconds=60):
            return self._token
        basic=base64.b64encode(f"{self.client_id}:{self.client_secret}".encode()).decode()
        r=await self.transport.request_json(
            "GET",f"{self.base_url}{AUTH_PATH}",
            params={"grant_type":"client_credentials"},
            headers={"Accept":"application/json","Authorization":f"Basic {basic}"},
        )
        if r.status in (401,403): raise FPAAuthenticationError("FuelCheck credentials rejected")
        if r.status>=400: raise FPAProviderError(f"FuelCheck OAuth HTTP {r.status}")
        if not isinstance(r.data,dict) or not r.data.get("access_token"):
            raise FPAMalformedDataError("FuelCheck OAuth response missing access_token")
        self._token=str(r.data["access_token"])
        try: expires=int(r.data.get("expires_in",3600))
        except (TypeError,ValueError): expires=3600
        self._token_expiry=now+timedelta(seconds=expires)
        return self._token

    async def _request(self,path: str,*,params: dict[str,str]|None=None) -> HTTPResponse:
        token=await self._token_value()
        headers={
            "Authorization":f"Bearer {token}",
            "Content-Type":"application/json",
            "apikey":self.client_id,
            "TransactionID":str(uuid.uuid4()),
            "RequestTimestamp":datetime.now(UTC).isoformat(),
        }
        try:
            r=await self.transport.request_json("GET",f"{self.base_url}{path}",headers=headers,params=params)
        except TimeoutError as exc: raise FPATimeoutError(str(exc)) from exc
        except OSError as exc: raise FPAConnectionError(str(exc)) from exc
        if r.status in (401,403): raise FPAAuthenticationError("FuelCheck request authentication rejected")
        if r.status==429:
            raw=r.headers.get("Retry-After")
            raise FPARateLimitError(retry_after_seconds=int(raw) if raw and raw.isdigit() else None)
        if r.status>=500: raise FPAConnectionError(f"FuelCheck HTTP {r.status}")
        if r.status>=400: raise FPAProviderError(f"FuelCheck HTTP {r.status}")
        return r

    def _product(self,code: str) -> ProviderProduct:
        return normalise_product(FUELCHECK_PROVIDER,code,self._fuel_names.get(code,code),self.product_mappings)

    def _station(self,data: dict[str,Any]) -> Station:
        try:
            loc=data["location"]
            code=str(data["code"])
            return Station(
                provider=FUELCHECK_PROVIDER,native_id=StationId(code),name=str(data["name"]),
                location=Coordinates(float(loc["latitude"]),float(loc["longitude"])),
                brand=data.get("brand"),address=data.get("address"),
                jurisdiction=data.get("state") or "NSW",
            )
        except (KeyError,TypeError,ValueError) as exc:
            raise FPAMalformedDataError("Malformed FuelCheck station record") from exc

    def _price(self,data: dict[str,Any],retrieved_at: datetime) -> PriceObservation:
        try:
            code=str(data["fueltype"])
            return PriceObservation(
                provider=FUELCHECK_PROVIDER,station_id=StationId(str(data["stationcode"])),
                product=self._product(code),price=float(data["price"]),
                unit=str(data.get("priceunit") or "c/L"),temporal_class=TemporalClass.CURRENT,
                retrieved_at=retrieved_at,observed_at=_parse_timestamp(data.get("lastupdated")),
            )
        except (KeyError,TypeError,ValueError) as exc:
            raise FPAMalformedDataError("Malformed FuelCheck price record") from exc

    async def async_fetch_reference_data(self,state: str|None=None) -> ProviderBatch:
        r=await self._request(REFERENCE_PATH,params={"state":state} if state else None)
        if not isinstance(r.data,dict): raise FPAMalformedDataError("FuelCheck reference response is not an object")
        try:
            fuel_items=r.data["fueltypes"]["items"]
            station_items=r.data["stations"]["items"]
        except (KeyError,TypeError) as exc:
            raise FPAMalformedDataError("FuelCheck reference response missing fueltypes/stations items") from exc
        self._fuel_names={str(x["code"]):str(x["name"]) for x in fuel_items if isinstance(x,dict) and "code" in x and "name" in x}
        stations=tuple(self._station(x) for x in station_items)
        jurisdiction=state or "NSW+TAS"
        return ProviderBatch(AuthoritativeScope(FUELCHECK_PROVIDER,jurisdiction,"reference",jurisdictions=frozenset({state}) if state else frozenset({"NSW","TAS"}),complete=True),
                             ProviderStatus(FUELCHECK_PROVIDER,True),stations=stations)

    async def async_fetch_prices(self,state: str|None=None,*,incremental: bool=False) -> ProviderBatch:
        path=PRICES_NEW_PATH if incremental else PRICES_PATH
        r=await self._request(path,params={"state":state} if state else None)
        if not isinstance(r.data,dict) or not isinstance(r.data.get("stations"),list) or not isinstance(r.data.get("prices"),list):
            raise FPAMalformedDataError("FuelCheck prices response missing stations/prices arrays")
        now=datetime.now(UTC)
        stations=tuple(self._station(x) for x in r.data["stations"])
        prices=tuple(self._price(x,now) for x in r.data["prices"])
        dataset="prices_incremental" if incremental else "prices"
        return ProviderBatch(AuthoritativeScope(FUELCHECK_PROVIDER,state or "NSW+TAS",dataset,jurisdictions=frozenset({state}) if state else frozenset({"NSW","TAS"}),complete=not incremental),
                             ProviderStatus(FUELCHECK_PROVIDER,True),stations=stations,prices=prices)

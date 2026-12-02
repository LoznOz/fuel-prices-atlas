
from __future__ import annotations
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from ..contract_review import AuthoritativeScope
from ..core_contract import ProviderBatch, ProviderStatus
from ..exceptions import (
    FPAAuthenticationError, FPAConnectionError, FPAMalformedDataError,
    FPAProviderError, FPARateLimitError, FPATimeoutError,
)
from ..models import (
    CanonicalProduct, Coordinates, DailyTradingHours, NativeProductCode, PriceObservation,
    ProductAvailability, ProviderId, ProviderProduct, Station, StationId,
    StationTradingHours, TemporalClass,
)
from ..transport import AsyncHTTPTransport, HTTPResponse
from ..refresh import RefreshPolicy
from datetime import timedelta

SAFPIS_PROVIDER=ProviderId("safpis_sa")
BASE_URL="https://fppdirectapi-prod.safuelpricinginformation.com.au"
COUNTRY_ID="21"
GEO_REGION_LEVEL="3"
SA_GEO_REGION_ID="4"

BRANDS_PATH="/Subscriber/GetCountryBrands"
FUELS_PATH="/Subscriber/GetCountryFuelTypes"
REGIONS_PATH="/Subscriber/GetCountryGeographicRegions"
SITES_PATH="/Subscriber/GetFullSiteDetails"
PRICES_PATH="/Price/GetSitesPrices"

# IDs are corroborated by the current SA HA implementation; names are still
# fetched from provider reference data and retained as native names.
DEFAULT_PRODUCT_MAPPINGS={
    2:CanonicalProduct.U91, 3:CanonicalProduct.DIESEL, 4:CanonicalProduct.LPG,
    5:CanonicalProduct.P95, 8:CanonicalProduct.P98, 12:CanonicalProduct.E10,
    14:CanonicalProduct.PREMIUM_DIESEL, 19:CanonicalProduct.E85,
}
PRICE_UNAVAILABLE=9999.0
REFERENCE_REFRESH_SECONDS=86400
MIN_PRICE_REQUEST_INTERVAL_SECONDS=60
ACQUISITION_POLICY=RefreshPolicy(supports_incremental=False, reference_max_age=timedelta(seconds=REFERENCE_REFRESH_SECONDS))

def _parse_timestamp(value:Any)->datetime|None:
    if not isinstance(value,str) or not value.strip(): return None
    v=value.strip()
    # Provider examples/clients expose TransactionDateUtc. ISO is the expected
    # representation; accept a trailing Z without making local-time assumptions.
    try:
        return datetime.fromisoformat(v.replace("Z","+00:00"))
    except ValueError:
        return None

@dataclass(slots=True)
class SAFPISProvider:
    transport:AsyncHTTPTransport
    subscriber_token:str
    base_url:str=BASE_URL
    product_mappings:dict[int,CanonicalProduct]=field(default_factory=lambda:dict(DEFAULT_PRODUCT_MAPPINGS))
    _brands:dict[int,str]=field(default_factory=dict,init=False,repr=False)
    _fuels:dict[int,str]=field(default_factory=dict,init=False,repr=False)
    _regions:dict[tuple[int,int],str]=field(default_factory=dict,init=False,repr=False)

    @property
    def provider_id(self): return SAFPIS_PROVIDER
    @property
    def jurisdictions(self): return frozenset({"SA"})

    def _params(self)->dict[str,str]:
        return {"countryId":COUNTRY_ID,"geoRegionLevel":GEO_REGION_LEVEL,"geoRegionId":SA_GEO_REGION_ID}

    async def _request(self,path:str,*,params:dict[str,str])->HTTPResponse:
        headers={
            "Authorization":f"FPDAPI SubscriberToken={self.subscriber_token}",
            "Content-Type":"application/json",
            "Accept":"application/json",
        }
        try:
            r=await self.transport.request_json("GET",f"{self.base_url}{path}",headers=headers,params=params)
        except TimeoutError as exc: raise FPATimeoutError(str(exc)) from exc
        except OSError as exc: raise FPAConnectionError(str(exc)) from exc
        if r.status in (401,403): raise FPAAuthenticationError("SAFPIS subscriber token rejected")
        if r.status==429:
            raw=r.headers.get("Retry-After")
            raise FPARateLimitError(retry_after_seconds=int(raw) if raw and raw.isdigit() else None)
        if r.status>=500: raise FPAConnectionError(f"SAFPIS HTTP {r.status}")
        if r.status>=400: raise FPAProviderError(f"SAFPIS HTTP {r.status}")
        return r

    def _product(self,fuel_id:int)->ProviderProduct:
        name=self._fuels.get(fuel_id,f"Fuel {fuel_id}")
        return ProviderProduct(
            SAFPIS_PROVIDER,NativeProductCode(str(fuel_id)),name,self.product_mappings.get(fuel_id)
        )

    async def _load_reference_maps(self)->None:
        common={"countryId":COUNTRY_ID}
        brands=await self._request(BRANDS_PATH,params=common)
        fuels=await self._request(FUELS_PATH,params=common)
        regions=await self._request(REGIONS_PATH,params=common)
        if not isinstance(brands.data,dict) or not isinstance(fuels.data,dict) or not isinstance(regions.data,dict):
            raise FPAMalformedDataError("SAFPIS reference response is not an object")
        try:
            self._brands={int(x["BrandId"]):str(x["Name"]) for x in brands.data.get("Brands",[])}
            self._fuels={int(x["FuelId"]):str(x["Name"]) for x in fuels.data.get("Fuels",[])}
            self._regions={(int(x["GeoRegionLevel"]),int(x["GeoRegionId"])):str(x["Name"])
                           for x in regions.data.get("GeographicRegions",[])}
        except (KeyError,TypeError,ValueError) as exc:
            raise FPAMalformedDataError("Malformed SAFPIS reference data") from exc

    def _station(self,s:dict[str,Any])->Station:
        try:
            site_id=StationId(str(s["S"]))
            lat=s.get("Lat"); lon=s.get("Lng")
            if lat is None or lon is None: raise ValueError("missing coordinates")
            brand_id=int(s.get("B",0))
            address=str(s.get("A",""))
            postcode=str(s.get("P",""))
            if postcode: address=f"{address}, {postcode}" if address else postcode
            return Station(
                SAFPIS_PROVIDER,site_id,str(s.get("N") or f"Site {site_id}"),
                Coordinates(float(lat),float(lon)),
                brand=self._brands.get(brand_id),address=address,jurisdiction="SA",
            )
        except (KeyError,TypeError,ValueError) as exc:
            raise FPAMalformedDataError("Malformed SAFPIS site record") from exc

    def trading_hours(self,s:dict[str,Any])->StationTradingHours:
        """Parse the seven provider-reported local trading-day intervals."""
        try:
            site_id=StationId(str(s["S"]))
        except (KeyError,TypeError,ValueError) as exc:
            raise FPAMalformedDataError("Malformed SAFPIS site record") from exc
        fields=(
            ("monday","MO","MC"),("tuesday","TO","TC"),("wednesday","WO","WC"),
            ("thursday","THO","THC"),("friday","FO","FC"),("saturday","SO","SC"),
            ("sunday","SUO","SUC"),
        )
        days=tuple(
            DailyTradingHours(day, str(s.get(op) or "") or None, str(s.get(cl) or "") or None)
            for day,op,cl in fields
        )
        return StationTradingHours(SAFPIS_PROVIDER,site_id,days)

    def _price_or_availability(self,p:dict[str,Any],now:datetime):
        try:
            site_id=StationId(str(p["SiteId"]))
            fuel_id=int(p["FuelId"])
            raw=float(p.get("Price",PRICE_UNAVAILABLE))
            observed=_parse_timestamp(p.get("TransactionDateUtc"))
            product=self._product(fuel_id)
            if raw>=PRICE_UNAVAILABLE:
                return ProductAvailability(SAFPIS_PROVIDER,site_id,product,False,now,observed),None
            # Native SAFPIS price is tenths of a cent/L: 1579 => $1.579/L.
            obs=PriceObservation(
                SAFPIS_PROVIDER,site_id,product,round(raw/1000.0,3),"AUD/L",
                TemporalClass.CURRENT,now,observed_at=observed,
            )
            return None,obs
        except (KeyError,TypeError,ValueError) as exc:
            raise FPAMalformedDataError("Malformed SAFPIS price record") from exc

    async def async_fetch_reference_data(self,state:str|None=None)->ProviderBatch:
        if state not in (None,"SA"): raise FPAProviderError("SAFPIS only supports SA")
        await self._load_reference_maps()
        r=await self._request(SITES_PATH,params=self._params())
        if not isinstance(r.data,dict) or not isinstance(r.data.get("S"),list):
            raise FPAMalformedDataError("SAFPIS site response missing S array")
        stations=tuple(self._station(x) for x in r.data["S"])
        return ProviderBatch(
            AuthoritativeScope(SAFPIS_PROVIDER,"SA","reference",jurisdictions=frozenset({"SA"}),complete=True),
            ProviderStatus(SAFPIS_PROVIDER,True),stations=stations,
        )

    async def async_fetch_prices(self,state:str|None=None,*,incremental:bool=False)->ProviderBatch:
        if state not in (None,"SA"): raise FPAProviderError("SAFPIS only supports SA")
        # SAFPIS exposes a statewide current-price snapshot rather than the
        # FuelCheck /prices/new incremental contract.
        if not self._fuels:
            await self._load_reference_maps()
        r=await self._request(PRICES_PATH,params=self._params())
        if not isinstance(r.data,dict) or not isinstance(r.data.get("SitePrices"),list):
            raise FPAMalformedDataError("SAFPIS price response missing SitePrices array")
        now=datetime.now(UTC); prices=[]; availability=[]
        for item in r.data["SitePrices"]:
            av,obs=self._price_or_availability(item,now)
            if av: availability.append(av)
            if obs: prices.append(obs)
        return ProviderBatch(
            AuthoritativeScope(SAFPIS_PROVIDER,"SA","prices",jurisdictions=frozenset({"SA"}),complete=True),
            ProviderStatus(SAFPIS_PROVIDER,True),
            prices=tuple(prices),availability=tuple(availability),
        )

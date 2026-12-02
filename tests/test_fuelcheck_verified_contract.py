
import asyncio, base64
from fuelpricesau.exceptions import FPAMalformedDataError,FPARateLimitError
from fuelpricesau.models import CanonicalProduct
from fuelpricesau.providers.fuelcheck import *
from fuelpricesau.transport import HTTPResponse

class ScriptedTransport:
    def __init__(self,*responses): self.responses=list(responses); self.calls=[]
    async def request_json(self,method,url,**kwargs):
        self.calls.append((method,url,kwargs))
        item=self.responses.pop(0)
        if isinstance(item,Exception): raise item
        return item

TOKEN=HTTPResponse(200,{"access_token":"abc","expires_in":43199},{})
def run(coro): return asyncio.run(coro)

def test_oauth_contract_uses_basic_client_credentials_and_grant_type():
    t=ScriptedTransport(TOKEN,HTTPResponse(200,{"stations":[],"prices":[]},{}))
    run(FuelCheckProvider(t,"key","secret").async_fetch_prices(state="NSW"))
    method,url,k=t.calls[0]
    assert url.endswith("/oauth/client_credential/accesstoken")
    assert k["params"]=={"grant_type":"client_credentials"}
    assert k["headers"]["Authorization"]=="Basic "+base64.b64encode(b"key:secret").decode()

def test_data_headers_match_verified_existing_client():
    t=ScriptedTransport(TOKEN,HTTPResponse(200,{"stations":[],"prices":[]},{}))
    run(FuelCheckProvider(t,"key","secret").async_fetch_prices(state="NSW"))
    _,url,k=t.calls[1]; h=k["headers"]
    assert url.endswith("/FuelPriceCheck/v2/fuel/prices")
    assert h["Authorization"]=="Bearer abc" and h["apikey"]=="key"
    assert "TransactionID" in h and "RequestTimestamp" in h

def test_incremental_uses_verified_prices_new_endpoint():
    t=ScriptedTransport(TOKEN,HTTPResponse(200,{"stations":[],"prices":[]},{}))
    b=run(FuelCheckProvider(t,"key","secret").async_fetch_prices(state="NSW",incremental=True))
    assert t.calls[1][1].endswith("/FuelPriceCheck/v2/fuel/prices/new")
    assert b.scope.dataset=="prices_incremental"
    assert b.scope.complete is False

def test_verified_price_and_station_payload_maps_to_core():
    payload={"stations":[{"stationid":"x","brand":"BP","code":123,"name":"Example","address":"1 Road","location":{"latitude":-28.1,"longitude":153.2},"state":"NSW"}],
             "prices":[{"fueltype":"PDL","price":199.9,"lastupdated":"30/09/2026 12:34:56","priceunit":"c/L","stationcode":123}]}
    t=ScriptedTransport(TOKEN,HTTPResponse(200,payload,{}))
    b=run(FuelCheckProvider(t,"key","secret").async_fetch_prices(state="NSW"))
    assert b.stations[0].native_id=="123"
    assert b.scope.complete is True
    assert b.prices[0].product.canonical is CanonicalProduct.PREMIUM_DIESEL
    assert b.prices[0].price==199.9
    assert b.prices[0].unit=='c/L'
    # C-013/C-265/C-273: this legacy response has no evidenced source timezone
    # or event meaning. Transport success cannot manufacture an observed instant.
    assert b.prices[0].observed_at is None
    assert b.prices[0].published_at is None
    assert b.prices[0].retrieved_at.utcoffset() is not None
    assert b.prices[0].basis is None and b.prices[0].provenance is None
    assert len(t.calls)==2  # Existing synthetic OAuth + full call, no new dispatch.

def test_reference_lovs_binds_names_without_guessing():
    ref={"stations":{"items":[]},"brands":{"items":[]},"fueltypes":{"items":[{"code":"U91","name":"Unleaded 91"}]},"trendperiods":{"items":[]},"sortfields":{"items":[]}}
    t=ScriptedTransport(TOKEN,HTTPResponse(200,ref,{}),HTTPResponse(200,{"stations":[],"prices":[{"fueltype":"U91","price":180.0,"lastupdated":"2026-09-30 12:00:00","stationcode":1}]},{}))
    p=FuelCheckProvider(t,"key","secret")
    reference=run(p.async_fetch_reference_data(state="NSW")); b=run(p.async_fetch_prices(state="NSW"))
    assert reference.scope.complete is True
    assert b.prices[0].product.native_name=="Unleaded 91"

def test_malformed_payload_fails_typed():
    t=ScriptedTransport(TOKEN,HTTPResponse(200,{"oops":[]},{}))
    try: run(FuelCheckProvider(t,"key","secret").async_fetch_prices())
    except FPAMalformedDataError: pass
    else: raise AssertionError

def test_429_retry_after_remains_typed():
    t=ScriptedTransport(TOKEN,HTTPResponse(429,{},{"Retry-After":"60"}))
    try: run(FuelCheckProvider(t,"key","secret").async_fetch_prices())
    except FPARateLimitError as e: assert e.retry_after_seconds==60
    else: raise AssertionError


import asyncio
from fuelpricesau.models import CanonicalProduct,TemporalClass
from fuelpricesau.providers.safpis import *
from fuelpricesau.transport import HTTPResponse

class FakeTransport:
    def __init__(self): self.calls=[]
    async def request_json(self,method,url,*,headers=None,params=None):
        self.calls.append((method,url,headers,params))
        path=url.replace(BASE_URL,"")
        data={
          BRANDS_PATH:{"Brands":[{"BrandId":7,"Name":"Example Fuel"}]},
          FUELS_PATH:{"Fuels":[{"FuelId":2,"Name":"Unleaded"},{"FuelId":3,"Name":"Diesel"}]},
          REGIONS_PATH:{"GeographicRegions":[{"GeoRegionLevel":1,"GeoRegionId":101,"Name":"Adelaide"}]},
          SITES_PATH:{"S":[{"S":123,"N":"Example Adelaide","A":"1 Test Rd","P":"5000","B":7,
                            "G1":101,"G2":1,"Lat":-34.9285,"Lng":138.6007,"M":"x"}]},
          PRICES_PATH:{"SitePrices":[
              {"SiteId":123,"FuelId":2,"Price":1579,"TransactionDateUtc":"2026-10-03T04:00:00Z","CollectionMethod":"T"},
              {"SiteId":123,"FuelId":3,"Price":9999,"TransactionDateUtc":"2026-10-03T04:01:00Z","CollectionMethod":"T"},
          ]},
        }[path]
        return HTTPResponse(200,data,{})

def test_reference_snapshot_normalises_sa_station():
    t=FakeTransport();p=SAFPISProvider(t,"token")
    b=asyncio.run(p.async_fetch_reference_data())
    s=b.stations[0]
    assert s.native_id=="123" and s.jurisdiction=="SA" and s.brand=="Example Fuel"
    assert b.scope.jurisdiction_set==frozenset({"SA"})
    assert b.scope.complete is True

def test_price_snapshot_normalises_price_and_unavailability():
    t=FakeTransport();p=SAFPISProvider(t,"token")
    b=asyncio.run(p.async_fetch_prices())
    assert len(b.prices)==1 and len(b.availability)==1
    assert b.scope.complete is True
    x=b.prices[0]
    assert x.price==1.579 and x.unit=="AUD/L"
    assert x.product.canonical is CanonicalProduct.U91
    assert x.temporal_class is TemporalClass.CURRENT
    assert b.availability[0].available is False

def test_auth_header_and_sa_scope_are_sent():
    t=FakeTransport();p=SAFPISProvider(t,"secret")
    asyncio.run(p.async_fetch_prices())
    _,_,headers,params=t.calls[-1]
    assert headers["Authorization"]=="FPDAPI SubscriberToken=secret"
    assert params=={"countryId":"21","geoRegionLevel":"3","geoRegionId":"4"}

def test_incremental_request_degrades_to_authoritative_snapshot_not_fake_delta():
    t=FakeTransport();p=SAFPISProvider(t,"token")
    b=asyncio.run(p.async_fetch_prices(incremental=True))
    assert b.scope.dataset=="prices"
    assert b.scope.complete is True

def test_unknown_fuel_id_is_retained_without_false_canonical_mapping():
    t=FakeTransport()
    async def custom(method,url,*,headers=None,params=None):
        path=url.replace(BASE_URL,"")
        if path==BRANDS_PATH:return HTTPResponse(200,{"Brands":[]},{})
        if path==FUELS_PATH:return HTTPResponse(200,{"Fuels":[{"FuelId":77,"Name":"Mystery"}]},{})
        if path==REGIONS_PATH:return HTTPResponse(200,{"GeographicRegions":[]},{})
        if path==PRICES_PATH:return HTTPResponse(200,{"SitePrices":[{"SiteId":1,"FuelId":77,"Price":2000,"TransactionDateUtc":"2026-10-03T04:00:00Z"}]},{})
        raise AssertionError(path)
    t.request_json=custom
    p=SAFPISProvider(t,"token")
    b=asyncio.run(p.async_fetch_prices())
    assert b.prices[0].product.native_name=="Mystery"
    assert b.prices[0].product.canonical is None

def test_wrong_state_is_rejected_without_request():
    import pytest
    from fuelpricesau.exceptions import FPAProviderError
    t=FakeTransport();p=SAFPISProvider(t,"token")
    with pytest.raises(FPAProviderError): asyncio.run(p.async_fetch_prices("NSW"))
    assert not t.calls

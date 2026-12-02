
from fuelpricesau.providers.safpis import (
    MIN_PRICE_REQUEST_INTERVAL_SECONDS, REFERENCE_REFRESH_SECONDS, SAFPISProvider
)

class NullTransport:
    async def request_json(self,*args,**kwargs):
        raise AssertionError("not used")

def test_official_cadence_constants():
    assert MIN_PRICE_REQUEST_INTERVAL_SECONDS == 60
    assert REFERENCE_REFRESH_SECONDS == 86400

def test_trading_hours_capture_all_days_and_overnight_close():
    p=SAFPISProvider(NullTransport(),"token")
    site={"S":1,"MO":"00:00","MC":"23:59","FO":"06:00","FC":"02:00"}
    h=p.trading_hours(site)
    assert len(h.days)==7
    monday=h.days[0]; friday=h.days[4]
    assert (monday.opens,monday.closes)==("00:00","23:59")
    assert (friday.opens,friday.closes)==("06:00","02:00")
    assert h.days[6].opens is None and h.days[6].closes is None

def test_unknown_site_fields_do_not_break_station_parser():
    p=SAFPISProvider(NullTransport(),"token")
    p._brands={169:"OTR"}
    s=p._station({"S":61501045,"A":"20A Main North Rd","N":"OTR Thorngate","B":169,
                  "P":"5082","Lat":-34.896251,"Lng":138.599507,
                  "FutureProviderField":{"anything":True}})
    assert s.native_id=="61501045" and s.brand=="OTR"

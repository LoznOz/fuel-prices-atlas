from datetime import datetime, timezone
from zoneinfo import ZoneInfo
from fuelpricesau.adapter_conformance import conforms
from fuelpricesau.capabilities import ProviderCapabilities
from fuelpricesau.contract_review import AuthoritativeScope
from fuelpricesau.core_contract import ProviderBatch, ProviderStatus
from fuelpricesau.fuelcheck_fixture import *
from fuelpricesau.models import CanonicalProduct

NOW=datetime(2026,10,5,3,30,tzinfo=timezone.utc)

def row(jurisdiction="NSW",lat=-28.1,lon=153.5):
    return FuelCheckFixtureRow("1","Fixture",lat,lon,jurisdiction,"U91","Unleaded 91",
                               CanonicalProduct.U91,180.9,datetime(2026,10,5,14,0))

def test_nsw_fixture_conforms_to_generic_adapter_contract():
    s,p=normalise_row(row(),NOW)
    scope=AuthoritativeScope(provider=FUELCHECK,jurisdiction="NSW",dataset="prices",complete=True)
    b=ProviderBatch(scope,ProviderStatus(FUELCHECK,True),(s,),(p,))
    assert conforms(FUELCHECK,ProviderCapabilities(),b)

def test_act_identity_is_not_collapsed_to_nsw():
    s,p=normalise_row(row("ACT",-35.28,149.13),NOW)
    assert s.jurisdiction=="ACT"
    assert s.timezone=="Australia/Sydney"
    assert str(s.provider)=="fuelcheck"

def test_tas_identity_and_timezone_are_preserved():
    s,_=normalise_row(row("TAS",-42.88,147.33),NOW)
    assert s.jurisdiction=="TAS"
    assert s.timezone=="Australia/Hobart"

def test_nsw_border_station_uses_sydney_timezone_not_search_origin():
    s,p=normalise_row(row("NSW",-28.17,153.54),NOW)
    assert s.timezone=="Australia/Sydney"
    assert p.observed_at.utcoffset().total_seconds()==11*3600

def test_qld_and_nsw_offsets_differ_during_dst():
    nsw=ZoneInfo("Australia/Sydney")
    qld=ZoneInfo("Australia/Brisbane")
    wall=datetime(2026,10,5,14,0)
    assert wall.replace(tzinfo=nsw).utcoffset().total_seconds()==11*3600
    assert wall.replace(tzinfo=qld).utcoffset().total_seconds()==10*3600

def test_equivalent_monitor_demands_coalesce_to_same_key():
    assert acquisition_key("NSW","prices","PDL")==acquisition_key("NSW","prices","PDL")

def test_different_jurisdiction_or_fuel_does_not_coalesce():
    assert acquisition_key("NSW","prices","PDL")!=acquisition_key("TAS","prices","PDL")
    assert acquisition_key("NSW","prices","PDL")!=acquisition_key("NSW","prices","U91")

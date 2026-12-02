
import asyncio
from datetime import UTC,datetime,timedelta
from fuelpricesau.contract_review import AuthoritativeScope,FailureKind
from fuelpricesau.core_contract import ProviderBatch,ProviderStatus
from fuelpricesau.models import *
from fuelpricesau.repository import InMemoryRepository
from fuelpricesau.refresh import RefreshState,RequestAccounting,RefreshKind
from fuelpricesau.state_store import JSONRefreshStateStore,encode_refresh_state,decode_refresh_state
from fuelpricesau.providers.fuelcheck_lifecycle import FuelCheckLifecycle

P=ProviderId("fuelcheck"); NOW=datetime(2026,10,3,12,0,tzinfo=UTC)
PROD=ProviderProduct(P,NativeProductCode("U91"),"Unleaded 91",CanonicalProduct.U91)

def st(code,j="NSW"):
    return Station(P,StationId(code),code,Coordinates(-28.6,153.6),jurisdiction=j)
def pr(code,fuel="U91",price=180.0):
    prod=PROD if fuel=="U91" else ProviderProduct(P,NativeProductCode(fuel),fuel,None)
    return PriceObservation(P,StationId(code),prod,price,"c/L",TemporalClass.CURRENT,NOW,NOW)
def batch(dataset,stations=(),prices=(),j="NSW",ok=True,*,complete):
    return ProviderBatch(AuthoritativeScope(P,j,dataset,complete=complete),ProviderStatus(P,ok),tuple(stations),tuple(prices))

def test_refresh_state_round_trip():
    s=RefreshState(NOW.date(),True,NOW-timedelta(minutes=5),NOW,2)
    assert decode_refresh_state(encode_refresh_state(s))==s

def test_json_state_store_atomic_round_trip(tmp_path):
    store=JSONRefreshStateStore(tmp_path/"state.json")
    s=RefreshState(NOW.date(),True,NOW,NOW,0);store.save(s)
    assert store.load()==s and not (tmp_path/"state.json.tmp").exists()

def test_unknown_state_schema_is_rejected():
    try: decode_refresh_state({"schema_version":999})
    except ValueError: pass
    else: raise AssertionError

def test_incremental_is_upsert_only():
    r=InMemoryRepository()
    r.apply_batch(batch("prices",[st("A"),st("B")],[pr("A"),pr("B")],complete=True))
    result=r.apply_batch(batch("prices_incremental",[st("A")],[pr("A",price=175)],complete=False))
    assert (str(P),"B") in r.stations
    assert (str(P),"B","U91") in r.prices
    assert result.stations_removed==0 and result.prices_removed==0

def test_full_price_snapshot_retains_missing_station_but_removes_its_prices():
    r=InMemoryRepository()
    r.apply_batch(batch("prices",[st("A"),st("B")],[pr("A"),pr("B")],complete=True))
    result=r.apply_batch(batch("prices",[st("A")],[pr("A")],complete=True))
    assert (str(P),"B") in r.stations and result.stations_removed==0
    assert (str(P),"B","U91") not in r.prices and result.prices_removed==1

def test_full_snapshot_removes_disappeared_fuel_for_present_station():
    r=InMemoryRepository()
    r.apply_batch(batch("prices",[st("A")],[pr("A"),pr("A","E10")],complete=True))
    result=r.apply_batch(batch("prices",[st("A")],[pr("A")],complete=True))
    assert (str(P),"A","E10") not in r.prices and result.prices_removed==1

def test_scope_prevents_nsw_snapshot_deleting_tas_station():
    r=InMemoryRepository()
    r.apply_batch(batch("prices",[st("N","NSW")],[pr("N")],"NSW",complete=True))
    r.apply_batch(batch("prices",[st("T","TAS")],[pr("T")],"TAS",complete=True))
    r.apply_batch(batch("prices",[],[],"NSW",complete=True))
    assert (str(P),"T") in r.stations

def test_failed_snapshot_does_not_mutate_repository():
    r=InMemoryRepository();r.apply_batch(batch("prices",[st("A")],[pr("A")],complete=True))
    before=(dict(r.stations),dict(r.prices))
    r.apply_batch(batch("prices",[],[],"NSW",False,complete=False))
    assert r.stations==before[0] and r.prices==before[1]

class Fake:
    async def async_fetch_prices(self,state=None,incremental=False):
        return batch("prices_incremental" if incremental else "prices",[],[],state or "NSW",complete=not incremental)
    async def async_fetch_reference_data(self,state=None):
        return batch("reference",[],[],state or "NSW",complete=True)

def test_lifecycle_persists_successful_state(tmp_path):
    store=JSONRefreshStateStore(tmp_path/"refresh.json")
    lc=FuelCheckLifecycle(Fake(),RefreshState(),RequestAccounting(),store)
    asyncio.run(lc.async_refresh(now=NOW,state_code="NSW"))
    restored=store.load()
    assert restored.provider_day==NOW.date() and restored.full_completed_for_day

def test_empty_complete_snapshot_is_authoritative_within_scope():
    r=InMemoryRepository();r.apply_batch(batch("prices",[st("A")],[pr("A")],complete=True))
    result=r.apply_batch(batch("prices",[],[],"NSW",complete=True))
    assert (str(P),"A") in r.stations and not r.prices
    assert result.stations_removed==0 and result.prices_removed==1

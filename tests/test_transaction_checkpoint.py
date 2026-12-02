
import asyncio,json
from datetime import UTC,datetime
import pytest
from fuelpricesau.accounting_store import *
from fuelpricesau.checkpoint import FPACheckpoint,CheckpointError
from fuelpricesau.contract_review import AuthoritativeScope
from fuelpricesau.core_contract import ProviderBatch,ProviderStatus
from fuelpricesau.models import *
from fuelpricesau.refresh import RefreshState,RequestAccounting,RefreshKind
from fuelpricesau.repository import InMemoryRepository
from fuelpricesau.transaction import AcquisitionTransaction

P=ProviderId("fuelcheck");NOW=datetime(2026,10,3,12,tzinfo=UTC)
PROD=ProviderProduct(P,NativeProductCode("U91"),"Unleaded 91",CanonicalProduct.U91)
def station(code="A"):return Station(P,StationId(code),code,Coordinates(-28.6,153.6),jurisdiction="NSW")
def price(code="A"):return PriceObservation(P,StationId(code),PROD,180.0,"c/L",TemporalClass.CURRENT,NOW,NOW)
def batch(dataset="prices",*,complete):
    return ProviderBatch(AuthoritativeScope(P,"NSW",dataset,jurisdictions=frozenset({"NSW"}),complete=complete),ProviderStatus(P,True),(station(),),(price(),))

class Good:
    async def async_fetch_prices(self,state=None,incremental=False):return batch("prices_incremental" if incremental else "prices",complete=not incremental)
    async def async_fetch_reference_data(self,state=None):
        return ProviderBatch(AuthoritativeScope(P,"NSW","reference",jurisdictions=frozenset({"NSW"}),complete=True),ProviderStatus(P,True),(station(),),())
class FailReference(Good):
    async def async_fetch_reference_data(self,state=None):raise OSError("boom")

def test_accounting_round_trip(tmp_path):
    a=RequestAccounting();a.record(RefreshKind.FULL,True,at=NOW)
    s=JSONAccountingStore(tmp_path/"a.json");s.save(a);b=s.load()
    assert b.count(day=NOW.date(),kind=RefreshKind.FULL)==1

def test_checkpoint_round_trip_is_one_generation(tmp_path):
    from fuelpricesau.exact_checkpoint import ExactCheckpoint
    from startup03_fixtures import exact_repository
    r=exact_repository()
    st=RefreshState(NOW.date(),True,NOW,NOW,0);a=RequestAccounting();a.record(RefreshKind.FULL,True,at=NOW)
    cp=ExactCheckpoint(tmp_path/"cp.json");cp.save(r,st)
    accounting=JSONAccountingStore(tmp_path/'accounting.json');accounting.save(a)
    rr,ss=cp.load();aa=accounting.load()
    assert rr.stations==r.stations and rr.prices==r.prices
    assert ss==st and ss.full_completed_for_day and aa.count()==1
    assert 'accounting' not in json.loads(cp.path.read_text())

def test_corrupt_checkpoint_fails_closed(tmp_path):
    p=tmp_path/"cp.json";p.write_text("{bad")
    with pytest.raises(CheckpointError):FPACheckpoint(p).load()

def test_unknown_checkpoint_schema_fails_closed(tmp_path):
    p=tmp_path/"cp.json";p.write_text(json.dumps({"schema_version":999}))
    with pytest.raises(CheckpointError):FPACheckpoint(p).load()

def test_interrupted_tmp_does_not_replace_good_checkpoint(tmp_path):
    cp=FPACheckpoint(tmp_path/"cp.json");cp.save(InMemoryRepository(),RefreshState(),RequestAccounting())
    (tmp_path/"cp.json.tmp").write_text("{partial")
    r,s,a=cp.load();assert not r.stations and not s.full_completed_for_day

def test_legacy_priced_transaction_is_explicitly_refused_without_publication(tmp_path):
    # Original success contract retained at 32e2564. Current exact/provisional
    # codecs intentionally refuse this legacy float-ranked priced checkpoint.
    # Positive replacement/independent accounting coverage: test_startup03_acceptance.
    from fuelpricesau.repository_store import RepositoryStateError
    r=InMemoryRepository();s=RefreshState();a=RequestAccounting();cp=FPACheckpoint(tmp_path/"cp.json")
    tx=AcquisitionTransaction(Good(),r,s,a,cp)
    with pytest.raises(RepositoryStateError):asyncio.run(tx.async_refresh(now=NOW,state_code="NSW"))
    assert not r.stations and not r.prices and not s.full_completed_for_day
    assert not cp.path.exists() and a.count()==0

def test_second_step_failure_does_not_publish_uncommitted_full_snapshot(tmp_path):
    r=InMemoryRepository();s=RefreshState();a=RequestAccounting();cp=FPACheckpoint(tmp_path/"cp.json")
    cp.save(r,s,a)
    tx=AcquisitionTransaction(FailReference(),r,s,a,cp)
    with pytest.raises(OSError):asyncio.run(tx.async_refresh(now=NOW,state_code="NSW"))
    # Full acquisition succeeded in candidate state, but reference then failed:
    # live repository/lifecycle must not falsely publish the candidate full baseline.
    assert not r.stations and not s.full_completed_for_day
    rr,ss,aa=cp.load()
    assert not rr.stations and not ss.full_completed_for_day
    assert aa.count(day=NOW.date(),kind=RefreshKind.REFERENCE)==1

def test_checkpoint_write_failure_does_not_publish_candidates(tmp_path,monkeypatch):
    r=InMemoryRepository();s=RefreshState();a=RequestAccounting();cp=FPACheckpoint(tmp_path/"cp.json")
    def fail(*args,**kwargs):raise OSError("disk full")
    monkeypatch.setattr(cp,"save",fail)
    tx=AcquisitionTransaction(Good(),r,s,a,cp)
    with pytest.raises(OSError):asyncio.run(tx.async_refresh(now=NOW,state_code="NSW"))
    assert not r.stations and not s.full_completed_for_day and a.count()==0


import asyncio
from datetime import UTC,datetime,timedelta
from fuelpricesau.refresh import *
from fuelpricesau.providers.fuelcheck_lifecycle import FuelCheckLifecycle
from fuelpricesau.contract_review import AuthoritativeScope
from fuelpricesau.core_contract import ProviderBatch,ProviderStatus
from fuelpricesau.models import ProviderId
P=ProviderId("fuelcheck"); NOW=datetime(2026,10,3,12,0,tzinfo=UTC)
def kinds(s,now=NOW):return [x.kind for x in decide_refresh(s,now=now)]
def test_new_day_full():
    s=RefreshState((NOW-timedelta(days=1)).date(),True,NOW-timedelta(minutes=5),NOW)
    assert kinds(s)==[RefreshKind.FULL]
def test_restart_without_baseline_full():
    assert kinds(RefreshState(provider_day=NOW.date(),last_reference_success=NOW))==[RefreshKind.FULL]
def test_normal_incremental():
    s=RefreshState(NOW.date(),True,NOW-timedelta(minutes=5),NOW)
    assert kinds(s)==[RefreshKind.INCREMENTAL]
def test_gap_full():
    s=RefreshState(NOW.date(),True,NOW-timedelta(hours=2),NOW)
    assert kinds(s)==[RefreshKind.FULL]
def test_reference_independent():
    s=RefreshState(NOW.date(),True,NOW-timedelta(minutes=5),NOW-timedelta(days=2))
    assert kinds(s)==[RefreshKind.INCREMENTAL,RefreshKind.REFERENCE]
def test_accounting():
    a=RequestAccounting();a.record(RefreshKind.FULL,True,at=NOW);a.record(RefreshKind.INCREMENTAL,False,at=NOW)
    assert a.count(day=NOW.date())==2 and a.count(day=NOW.date(),kind=RefreshKind.FULL)==1
def test_backoff():
    assert (next_retry_delay(1),next_retry_delay(3),next_retry_delay(20))==(30,120,1800)
class Fake:
    def __init__(self):self.calls=[]
    async def async_fetch_prices(self,state=None,incremental=False):
        self.calls.append(("prices",incremental,state))
        return ProviderBatch(AuthoritativeScope(P,state or "NSW","prices_incremental" if incremental else "prices",complete=not incremental),ProviderStatus(P,True))
    async def async_fetch_reference_data(self,state=None):
        self.calls.append(("reference",False,state))
        return ProviderBatch(AuthoritativeScope(P,state or "NSW","reference",complete=True),ProviderStatus(P,True))
def test_lifecycle_baseline_reference_increment():
    p=Fake();lc=FuelCheckLifecycle(p,RefreshState(),RequestAccounting())
    asyncio.run(lc.async_refresh(now=NOW,state_code="NSW"))
    assert p.calls==[("prices",False,"NSW"),("reference",False,"NSW")]
    asyncio.run(lc.async_refresh(now=NOW+timedelta(minutes=5),state_code="NSW"))
    assert p.calls[-1]==("prices",True,"NSW")
def test_restored_state_continues_incrementally():
    s=RefreshState(NOW.date(),True,NOW-timedelta(minutes=10),NOW)
    assert kinds(s)==[RefreshKind.INCREMENTAL]

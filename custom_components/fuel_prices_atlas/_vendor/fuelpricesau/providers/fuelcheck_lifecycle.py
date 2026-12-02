
from __future__ import annotations
from dataclasses import dataclass
from datetime import UTC,datetime
from ..refresh import RefreshKind,RefreshState,RequestAccounting,decide_refresh
from .fuelcheck import FuelCheckProvider
from ..state_store import JSONRefreshStateStore

@dataclass(slots=True)
class FuelCheckLifecycle:
    provider: FuelCheckProvider
    state: RefreshState
    accounting: RequestAccounting
    state_store: JSONRefreshStateStore | None = None
    async def async_refresh(self,*,now:datetime|None=None,state_code:str|None=None):
        now=now or datetime.now(UTC)
        batches=[]
        for d in decide_refresh(self.state,now=now):
            try:
                if d.kind is RefreshKind.FULL:
                    b=await self.provider.async_fetch_prices(state=state_code,incremental=False)
                    self.state.provider_day=now.date()
                    self.state.full_completed_for_day=True
                    self.state.last_successful_incremental=now
                elif d.kind is RefreshKind.INCREMENTAL:
                    b=await self.provider.async_fetch_prices(state=state_code,incremental=True)
                    self.state.last_successful_incremental=now
                else:
                    b=await self.provider.async_fetch_reference_data(state=state_code)
                    self.state.last_reference_success=now
                self.accounting.record(d.kind,True,at=now)
                self.state.consecutive_failures=0
                batches.append(b)
            except Exception:
                self.accounting.record(d.kind,False,at=now)
                self.state.consecutive_failures+=1
                raise
        if self.state_store is not None:
            self.state_store.save(self.state)
        return tuple(batches)

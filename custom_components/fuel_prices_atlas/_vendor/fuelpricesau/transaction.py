
from __future__ import annotations
from copy import deepcopy
from dataclasses import dataclass
from datetime import UTC,datetime
from .checkpoint import FPACheckpoint
from .refresh import RefreshKind,RefreshState,RequestAccounting,decide_refresh
from .repository import InMemoryRepository

@dataclass(slots=True)
class AcquisitionTransaction:
    provider: object
    repository: InMemoryRepository
    state: RefreshState
    accounting: RequestAccounting
    checkpoint: FPACheckpoint

    async def async_refresh(self,*,now:datetime|None=None,state_code:str|None=None):
        """Acquire/reconcile against candidates and publish only after one durable checkpoint."""
        now=now or datetime.now(UTC)
        candidate_repo=deepcopy(self.repository)
        candidate_state=deepcopy(self.state)
        candidate_accounting=deepcopy(self.accounting)
        batches=[]
        for decision in decide_refresh(candidate_state,now=now):
            try:
                if decision.kind is RefreshKind.FULL:
                    batch=await self.provider.async_fetch_prices(state=state_code,incremental=False)
                    candidate_state.provider_day=now.date()
                    candidate_state.full_completed_for_day=True
                    candidate_state.last_successful_incremental=now
                elif decision.kind is RefreshKind.INCREMENTAL:
                    batch=await self.provider.async_fetch_prices(state=state_code,incremental=True)
                    candidate_state.last_successful_incremental=now
                else:
                    batch=await self.provider.async_fetch_reference_data(state=state_code)
                    candidate_state.last_reference_success=now
                candidate_repo.apply_batch(batch)
                candidate_accounting.record(decision.kind,True,at=now)
                candidate_state.consecutive_failures=0
                batches.append(batch)
            except Exception:
                # Failed request accounting is useful but cannot falsely advance repository/lifecycle state.
                self.accounting.record(decision.kind,False,at=now)
                self.state.consecutive_failures+=1
                self.checkpoint.save(self.repository,self.state,self.accounting)
                raise

        # Durable commit first. Only then publish candidates to the live in-memory objects.
        self.checkpoint.save(candidate_repo,candidate_state,candidate_accounting)
        self.repository.stations=candidate_repo.stations
        self.repository.prices=candidate_repo.prices
        self.state.provider_day=candidate_state.provider_day
        self.state.full_completed_for_day=candidate_state.full_completed_for_day
        self.state.last_successful_incremental=candidate_state.last_successful_incremental
        self.state.last_reference_success=candidate_state.last_reference_success
        self.state.consecutive_failures=candidate_state.consecutive_failures
        self.accounting.events=candidate_accounting.events
        return tuple(batches)


from __future__ import annotations
from .timezones import _elapsed, _utc_instant
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from enum import StrEnum

class RefreshKind(StrEnum):
    FULL="full"
    INCREMENTAL="incremental"
    REFERENCE="reference"

@dataclass(frozen=True,slots=True)
class RequestEvent:
    at: datetime
    kind: RefreshKind
    succeeded: bool

@dataclass(slots=True)
class RequestAccounting:
    events: list[RequestEvent]=field(default_factory=list)
    def record(self,kind: RefreshKind,succeeded: bool,*,at: datetime|None=None)->None:
        self.events.append(RequestEvent(at or datetime.now(UTC),kind,succeeded))
    def count(self,*,day: date|None=None,kind: RefreshKind|None=None)->int:
        return sum(1 for e in self.events if (day is None or e.at.date()==day) and (kind is None or e.kind is kind))

@dataclass(slots=True)
class RefreshState:
    provider_day: date|None=None
    full_completed_for_day: bool=False
    last_successful_incremental: datetime|None=None
    last_reference_success: datetime|None=None
    consecutive_failures: int=0

@dataclass(frozen=True,slots=True)
class RefreshDecision:
    kind: RefreshKind
    reason: str

@dataclass(frozen=True,slots=True)
class RefreshPolicy:
    """Provider-supplied acquisition policy consumed by the common scheduler.

    Core owns scheduling/coalescing mechanics; the provider boundary owns why a
    particular acquisition mode/cadence is required.
    """
    supports_incremental: bool = True
    reference_max_age: timedelta = timedelta(days=1)
    incremental_gap_limit: timedelta = timedelta(minutes=30)

def decide_refresh(state: RefreshState,*,now: datetime,
                   reference_max_age: timedelta=timedelta(days=1),
                   incremental_gap_limit: timedelta=timedelta(minutes=30),
                   policy: RefreshPolicy|None=None)->tuple[RefreshDecision,...]:
    # Legacy keyword arguments remain supported. New provider integrations should
    # supply RefreshPolicy so provider-specific rules do not leak into Core.
    p=policy or RefreshPolicy(
        reference_max_age=reference_max_age,
        incremental_gap_limit=incremental_gap_limit,
    )
    # Validate even inactive branches; preserve the existing provider-day policy.
    _utc_instant(now)
    for stamp in (state.last_successful_incremental, state.last_reference_success):
        if stamp is not None:
            _utc_instant(stamp)
            if _elapsed(now, stamp).total_seconds() < 0:
                raise ValueError("refresh success after query time")
    decisions=[]
    if not p.supports_incremental:
        decisions.append(RefreshDecision(RefreshKind.FULL,"provider_snapshot_refresh"))
    elif state.provider_day!=now.date() or not state.full_completed_for_day:
        decisions.append(RefreshDecision(RefreshKind.FULL,"new_day_or_no_daily_baseline"))
    elif state.last_successful_incremental is None:
        decisions.append(RefreshDecision(RefreshKind.INCREMENTAL,"baseline_exists_no_increment_yet"))
    elif _elapsed(now, state.last_successful_incremental)>p.incremental_gap_limit:
        decisions.append(RefreshDecision(RefreshKind.FULL,"incremental_gap_exceeded"))
    else:
        decisions.append(RefreshDecision(RefreshKind.INCREMENTAL,"normal_incremental"))
    if state.last_reference_success is None or _elapsed(now, state.last_reference_success)>=p.reference_max_age:
        decisions.append(RefreshDecision(RefreshKind.REFERENCE,"reference_refresh_due"))
    return tuple(decisions)

def next_retry_delay(failures:int,*,base_seconds:int=30,cap_seconds:int=1800)->int:
    if failures<=0:return 0
    return min(cap_seconds,base_seconds*(2**(failures-1)))

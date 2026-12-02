
from __future__ import annotations
from .timezones import _utc_instant
from dataclasses import asdict
from datetime import date, datetime
import json
from pathlib import Path
from .refresh import RefreshState

STATE_SCHEMA_VERSION=1

def encode_refresh_state(state: RefreshState) -> dict[str,object]:
    for value in (state.last_successful_incremental, state.last_reference_success):
        if value is not None:
            _utc_instant(value)
    return {
        "schema_version":STATE_SCHEMA_VERSION,
        "provider_day":state.provider_day.isoformat() if state.provider_day else None,
        "full_completed_for_day":state.full_completed_for_day,
        "last_successful_incremental":state.last_successful_incremental.isoformat() if state.last_successful_incremental else None,
        "last_reference_success":state.last_reference_success.isoformat() if state.last_reference_success else None,
        "consecutive_failures":state.consecutive_failures,
    }

def decode_refresh_state(data: dict[str,object]) -> RefreshState:
    if data.get("schema_version")!=STATE_SCHEMA_VERSION:
        raise ValueError("unsupported refresh-state schema")
    def dt(v):
        if v is None:
            return None
        if type(v) is not str or not v:
            raise ValueError("invalid refresh-state timestamp")
        try:
            result = datetime.fromisoformat(v)
            _utc_instant(result)
        except (ValueError, OverflowError):
            raise ValueError("invalid refresh-state timestamp") from None
        return result  # Validate without rewriting stored offsets or schema.
    def d(v): return date.fromisoformat(v) if isinstance(v,str) and v else None
    return RefreshState(
        provider_day=d(data.get("provider_day")),
        full_completed_for_day=bool(data.get("full_completed_for_day",False)),
        last_successful_incremental=dt(data.get("last_successful_incremental")),
        last_reference_success=dt(data.get("last_reference_success")),
        consecutive_failures=int(data.get("consecutive_failures",0)),
    )

class JSONRefreshStateStore:
    def __init__(self,path: str|Path): self.path=Path(path)
    def save(self,state: RefreshState)->None:
        self.path.parent.mkdir(parents=True,exist_ok=True)
        tmp=self.path.with_suffix(self.path.suffix+".tmp")
        tmp.write_text(json.dumps(encode_refresh_state(state),sort_keys=True))
        tmp.replace(self.path)
    def load(self)->RefreshState:
        if not self.path.exists(): return RefreshState()
        return decode_refresh_state(json.loads(self.path.read_text()))

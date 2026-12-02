
from __future__ import annotations
from datetime import datetime
import json
from pathlib import Path
from .refresh import RequestAccounting,RequestEvent,RefreshKind

ACCOUNTING_SCHEMA_VERSION=1

class AccountingStateError(ValueError): pass

def encode_accounting(value: RequestAccounting)->dict[str,object]:
    return {
        "schema_version":ACCOUNTING_SCHEMA_VERSION,
        "events":[{"at":e.at.isoformat(),"kind":e.kind.value,"succeeded":e.succeeded} for e in value.events],
    }

def decode_accounting(data:dict[str,object])->RequestAccounting:
    if data.get("schema_version")!=ACCOUNTING_SCHEMA_VERSION:
        raise AccountingStateError("unsupported accounting schema")
    try:
        return RequestAccounting([
            RequestEvent(datetime.fromisoformat(e["at"]),RefreshKind(e["kind"]),bool(e["succeeded"]))
            for e in data.get("events",[])
        ])
    except (KeyError,TypeError,ValueError) as exc:
        raise AccountingStateError("corrupt accounting state") from exc

class JSONAccountingStore:
    def __init__(self,path:str|Path): self.path=Path(path)
    def save(self,value:RequestAccounting)->None:
        self.path.parent.mkdir(parents=True,exist_ok=True)
        tmp=self.path.with_suffix(self.path.suffix+".tmp")
        tmp.write_text(json.dumps(encode_accounting(value),sort_keys=True))
        tmp.replace(self.path)
    def load(self)->RequestAccounting:
        if not self.path.exists(): return RequestAccounting()
        try: raw=json.loads(self.path.read_text())
        except (OSError,json.JSONDecodeError) as exc:
            raise AccountingStateError("accounting state is unreadable/corrupt") from exc
        return decode_accounting(raw)

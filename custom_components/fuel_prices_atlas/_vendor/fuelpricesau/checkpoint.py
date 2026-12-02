
from __future__ import annotations
import json
from pathlib import Path
from .accounting_store import encode_accounting,decode_accounting,AccountingStateError
from .repository import InMemoryRepository
from .repository_store import encode_repository,decode_repository,RepositoryStateError
from .refresh import RefreshState,RequestAccounting
from .state_store import encode_refresh_state,decode_refresh_state

CHECKPOINT_SCHEMA_VERSION=1

class CheckpointError(ValueError): pass

class FPACheckpoint:
    def __init__(self,path:str|Path): self.path=Path(path)

    def save(self,repo:InMemoryRepository,state:RefreshState,accounting:RequestAccounting)->None:
        """Commit all canonical acquisition state in one atomic replacement."""
        payload={
            "schema_version":CHECKPOINT_SCHEMA_VERSION,
            "repository":encode_repository(repo),
            "refresh_state":encode_refresh_state(state),
            "accounting":encode_accounting(accounting),
        }
        self.path.parent.mkdir(parents=True,exist_ok=True)
        tmp=self.path.with_suffix(self.path.suffix+".tmp")
        tmp.write_text(json.dumps(payload,sort_keys=True))
        tmp.replace(self.path)

    def load(self)->tuple[InMemoryRepository,RefreshState,RequestAccounting]:
        if not self.path.exists():
            return InMemoryRepository(),RefreshState(),RequestAccounting()
        try:
            raw=json.loads(self.path.read_text())
            if raw.get("schema_version")!=CHECKPOINT_SCHEMA_VERSION:
                raise CheckpointError("unsupported checkpoint schema")
            return (
                decode_repository(raw["repository"]),
                decode_refresh_state(raw["refresh_state"]),
                decode_accounting(raw["accounting"]),
            )
        except CheckpointError: raise
        except (OSError,json.JSONDecodeError,KeyError,TypeError,ValueError,
                RepositoryStateError,AccountingStateError) as exc:
            raise CheckpointError("checkpoint is unreadable/corrupt") from exc


from __future__ import annotations
from datetime import datetime
import json
from decimal import Decimal
from pathlib import Path
from .models import (
    CanonicalProduct, Coordinates, NativeProductCode, PriceObservation, ProviderId,
    ProviderProduct, Station, StationId, TemporalClass,
)
from .repository import InMemoryRepository

REPOSITORY_SCHEMA_VERSION=2

class RepositoryStateError(ValueError): pass

def _dt(v):
    return datetime.fromisoformat(v) if isinstance(v,str) and v else None

def encode_repository(repo: InMemoryRepository) -> dict[str,object]:
    if repo.prices:
        raise RepositoryStateError("Legacy temporal/ranking persistence retired; use evidence-backed exact or provisional storage")
    if any(isinstance(p.price, Decimal) or p.basis is not None or p.provenance is not None for p in repo.prices.values()):
        raise RepositoryStateError("Exact observations require the exact codec")
    return {
        "schema_version":REPOSITORY_SCHEMA_VERSION,"mode":"catalogue_only",
        "stations":[{
            "provider":str(s.provider),"native_id":str(s.native_id),"name":s.name,
            "latitude":s.location.latitude,"longitude":s.location.longitude,
            "brand":s.brand,"address":s.address,"jurisdiction":s.jurisdiction,
        } for s in repo.stations.values()],
        "prices":[{
            "provider":str(x.provider),"station_id":str(x.station_id),
            "native_code":str(x.product.native_code),"native_name":x.product.native_name,
            "canonical":x.product.canonical.value if x.product.canonical else None,
            "price":x.price,"unit":x.unit,"temporal_class":x.temporal_class.value,
            "retrieved_at":x.retrieved_at.isoformat(),
            "observed_at":x.observed_at.isoformat() if x.observed_at else None,
        } for x in repo.prices.values()],
    }

def decode_repository(data: dict[str,object]) -> InMemoryRepository:
    if type(data) is not dict or data.get("schema_version") not in (1,REPOSITORY_SCHEMA_VERSION):
        raise RepositoryStateError("unsupported repository schema")
    if data.get('prices'):
        raise RepositoryStateError('Legacy temporal/ranking restore retired; original evidence retained')
    if data.get('schema_version')==2 and data.get('mode')!='catalogue_only':
        raise RepositoryStateError('unsupported repository mode')
    try:
        repo=InMemoryRepository()
        for d in data.get("stations",[]):
            s=Station(
                ProviderId(d["provider"]),StationId(d["native_id"]),d["name"],
                Coordinates(float(d["latitude"]),float(d["longitude"])),
                brand=d.get("brand"),address=d.get("address"),jurisdiction=d.get("jurisdiction"),
            )
            repo.stations[(str(s.provider),str(s.native_id))]=s
        for d in data.get("prices",[]):
            if (d.get("basis") is not None or d.get("provenance") is not None or
                isinstance(d.get("price"), Decimal) or type(d.get("price")) is dict):
                raise RepositoryStateError("Exact observations require the exact codec")
            provider=ProviderId(d["provider"])
            product=ProviderProduct(
                provider,NativeProductCode(d["native_code"]),d["native_name"],
                CanonicalProduct(d["canonical"]) if d.get("canonical") else None,
            )
            x=PriceObservation(
                provider,StationId(d["station_id"]),product,float(d["price"]),d["unit"],
                TemporalClass(d["temporal_class"]),_dt(d["retrieved_at"]),_dt(d.get("observed_at")),
            )
            repo.prices[(str(x.provider),str(x.station_id),str(x.product.native_code))]=x
        return repo
    except (KeyError,TypeError,ValueError) as exc:
        raise RepositoryStateError("corrupt repository state") from exc

class JSONRepositoryStore:
    def __init__(self,path: str|Path): self.path=Path(path)
    def save(self,repo: InMemoryRepository)->None:
        self.path.parent.mkdir(parents=True,exist_ok=True)
        tmp=self.path.with_suffix(self.path.suffix+".tmp")
        tmp.write_text(json.dumps(encode_repository(repo),sort_keys=True))
        tmp.replace(self.path)
    def load(self)->InMemoryRepository:
        if not self.path.exists(): return InMemoryRepository()
        try:
            raw=json.loads(self.path.read_text())
        except (OSError,json.JSONDecodeError) as exc:
            raise RepositoryStateError("repository state is unreadable/corrupt") from exc
        return decode_repository(raw)

from __future__ import annotations
from .timezones import require_aware
from dataclasses import dataclass
from datetime import UTC, datetime
from zoneinfo import ZoneInfo
from .models import Coordinates, NativeProductCode, PriceObservation, ProviderId, ProviderProduct, Station, StationId, TemporalClass, CanonicalProduct

FUELCHECK=ProviderId("fuelcheck")
JURISDICTION_TZ={"NSW":"Australia/Sydney","ACT":"Australia/Sydney","TAS":"Australia/Hobart"}

@dataclass(frozen=True, slots=True)
class FuelCheckFixtureRow:
    station_id: str
    name: str
    latitude: float
    longitude: float
    jurisdiction: str
    native_fuel_code: str
    native_fuel_name: str
    canonical: CanonicalProduct
    price: float
    provider_local_observed_at: datetime

def normalise_row(row: FuelCheckFixtureRow, retrieved_at: datetime) -> tuple[Station, PriceObservation]:
    """Normalise a representative FuelCheck-family row.

    Fixture code intentionally requires an explicit jurisdiction; ACT must not
    be relabelled NSW merely because it shares the FuelCheck provider.
    """
    tz_name=JURISDICTION_TZ[row.jurisdiction]
    local=row.provider_local_observed_at
    require_aware(retrieved_at, field="retrieved_at")
    if local.tzinfo is None:
        # Explicit synthetic fixture convention only. This is NOT authority for
        # offsetless provider responses (which stay unresolved in NSW parsers).
        choices = {}
        for fold in (0, 1):
            candidate = local.replace(tzinfo=ZoneInfo(tz_name), fold=fold)
            utc = candidate.astimezone(UTC)
            back = utc.astimezone(ZoneInfo(tz_name))
            if back.replace(tzinfo=None) == local and back.fold == fold:
                choices[utc] = candidate
        if len(choices) != 1:
            raise ValueError("fixture local time is nonexistent or ambiguous")
        local = next(iter(choices.values()))
    else:
        require_aware(local, field="fixture source")
        back = local.astimezone(UTC).astimezone(local.tzinfo)
        if back.replace(tzinfo=None) != local.replace(tzinfo=None) or back.fold != local.fold:
            raise ValueError("invalid aware fixture civil time")
    product=ProviderProduct(FUELCHECK,NativeProductCode(row.native_fuel_code),row.native_fuel_name,row.canonical)
    station=Station(FUELCHECK,StationId(row.station_id),row.name,Coordinates(row.latitude,row.longitude),
                    jurisdiction=row.jurisdiction,timezone=tz_name)
    price=PriceObservation(FUELCHECK,station.native_id,product,row.price,"c/L",TemporalClass.CURRENT,
                           retrieved_at=retrieved_at,observed_at=local)
    return station,price

def acquisition_key(jurisdiction: str, scope: str, native_product_code: str | None=None) -> tuple[str,str,str|None]:
    """Key equivalent acquisitions so entity consumers can share one request."""
    return jurisdiction,scope,native_product_code

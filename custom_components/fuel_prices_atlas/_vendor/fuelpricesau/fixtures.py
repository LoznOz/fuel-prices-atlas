
from __future__ import annotations
from .timezones import _elapsed
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from typing import Iterable
from .models import (
    NativeProductCode, PriceObservation, ProductAvailability, ProviderId,
    ProviderProduct, Station, StationId, TemporalClass,
)

class Availability(StrEnum):
    AVAILABLE = "available"
    UNAVAILABLE = "unavailable"
    UNKNOWN = "unknown"
    NOT_OFFERED = "not_offered"

@dataclass(frozen=True, slots=True)
class FixtureProvenance:
    provider: ProviderId
    jurisdiction: str
    source_family: str
    acquired_at: datetime
    endpoint: str | None = None

@dataclass(frozen=True, slots=True)
class FixtureBatch:
    stations: tuple[Station, ...] = ()
    prices: tuple[PriceObservation, ...] = ()
    availability: tuple[ProductAvailability, ...] = ()
    provenance: FixtureProvenance | None = None
    authoritative_scope: bool = False

@dataclass(frozen=True, slots=True)
class RequestAccounting:
    logical_operation: str
    attempts: int
    successful_http_calls: int
    status_codes: tuple[int, ...]

def parse_fuelcheck_full(payload: dict, *, jurisdiction: str, acquired_at: datetime) -> FixtureBatch:
    provider = ProviderId("fuelcheck")
    stations: dict[str, Station] = {}
    prices: list[PriceObservation] = []
    for row in payload.get("prices", ()):
        sid = str(row["stationcode"])
        stations.setdefault(sid, Station(
            provider=provider, native_id=StationId(sid),
            name=row.get("stationname") or sid, location=row["location"],
            brand=row.get("brand"), address=row.get("address"), jurisdiction=jurisdiction,
        ))
        product = ProviderProduct(
            provider=provider, native_code=NativeProductCode(str(row["fuelcode"])),
            native_name=row.get("fuelname") or str(row["fuelcode"]),
            canonical=row.get("canonical"),
        )
        prices.append(PriceObservation(
            provider=provider, station_id=StationId(sid), product=product,
            price=float(row["price"]), unit="c/L", temporal_class=TemporalClass.CURRENT,
            retrieved_at=acquired_at, observed_at=row.get("lastupdated"),
        ))
    return FixtureBatch(
        stations=tuple(stations.values()), prices=tuple(prices),
        provenance=FixtureProvenance(provider, jurisdiction, "FuelCheck", acquired_at,
                                     "/FuelPriceCheck/v2/fuel/prices"),
        authoritative_scope=True,
    )

def parse_fuelcheck_incremental(payload: dict, *, jurisdiction: str, acquired_at: datetime) -> FixtureBatch:
    batch=parse_fuelcheck_full(payload,jurisdiction=jurisdiction,acquired_at=acquired_at)
    return FixtureBatch(
        stations=batch.stations, prices=batch.prices, availability=batch.availability,
        provenance=FixtureProvenance(ProviderId("fuelcheck"),jurisdiction,"FuelCheck",acquired_at,
                                     "/FuelPriceCheck/v2/fuel/prices/new"),
        authoritative_scope=False,
    )

def parse_fpd_prices(payload: Iterable[dict], *, jurisdiction: str, acquired_at: datetime,
                     products: dict[int, ProviderProduct]) -> FixtureBatch:
    provider=ProviderId(f"fpd_{jurisdiction.lower()}")
    prices=[]; availability=[]
    for row in payload:
        sid=StationId(str(row["S"])); fuel_id=int(row["F"])
        product=products.get(fuel_id) or ProviderProduct(
            provider=provider,native_code=NativeProductCode(str(fuel_id)),
            native_name=f"FuelId {fuel_id}",canonical=None)
        observed=row.get("T"); value=float(row["P"])
        if jurisdiction=="SA" and value==9999.0:
            availability.append(ProductAvailability(provider,sid,product,False,acquired_at,observed))
            continue
        prices.append(PriceObservation(
            provider,sid,product,value/10.0,"c/L",TemporalClass.CURRENT,acquired_at,observed))
        availability.append(ProductAvailability(provider,sid,product,True,acquired_at,observed))
    return FixtureBatch(
        prices=tuple(prices),availability=tuple(availability),
        provenance=FixtureProvenance(provider,jurisdiction,"FPD",acquired_at,"/Price/GetSitesPrices"),
        authoritative_scope=True,
    )

class FixtureRepository:
    def __init__(self) -> None:
        self.prices={}
        self.availability={}

    @staticmethod
    def _key(provider, station_id, native_code):
        return (str(provider),str(station_id),str(native_code))

    def apply(self,batch: FixtureBatch) -> None:
        if batch.authoritative_scope and batch.provenance is not None:
            provider=str(batch.provenance.provider)
            station_ids={str(s.native_id) for s in batch.stations}
            if station_ids:
                for key in list(self.prices):
                    if key[0]==provider and key[1] in station_ids:
                        del self.prices[key]
        for obs in batch.prices:
            self.prices[self._key(obs.provider,obs.station_id,obs.product.native_code)]=obs
        for av in batch.availability:
            self.availability[self._key(av.provider,av.station_id,av.product.native_code)]=av


class StationLifecycle(StrEnum):
    ACTIVE = "active"
    STALE = "stale"
    RETIRED = "retired"

@dataclass(frozen=True, slots=True)
class StationRecord:
    station: Station
    lifecycle: StationLifecycle
    last_seen_at: datetime
    missing_full_refreshes: int = 0

class LifecycleRepository(FixtureRepository):
    """Fixture repository proving conservative station lifecycle handling.

    A station is not retired merely because one price is absent or because one full
    refresh omits it. Retirement requires provider-specific policy/evidence.
    """
    def __init__(self, *, retire_after_missing_full_refreshes: int = 3) -> None:
        super().__init__()
        self.stations: dict[tuple[str, str], StationRecord] = {}
        self.retire_after_missing_full_refreshes = retire_after_missing_full_refreshes

    @staticmethod
    def _station_key(provider: ProviderId, station_id: StationId) -> tuple[str, str]:
        return (str(provider), str(station_id))

    def apply_station_batch(self, batch: FixtureBatch) -> None:
        if batch.provenance is None:
            raise ValueError("Lifecycle batches require provenance")
        provider = batch.provenance.provider
        seen = set()

        for station in batch.stations:
            key = self._station_key(station.provider, station.native_id)
            seen.add(key)
            self.stations[key] = StationRecord(
                station=station,
                lifecycle=StationLifecycle.ACTIVE,
                last_seen_at=batch.provenance.acquired_at,
                missing_full_refreshes=0,
            )

        # Incremental/non-authoritative batches cannot age or retire stations.
        if not batch.authoritative_scope:
            return

        # This fixture treats the batch as provider+jursidiction scoped. Only records in
        # the same jurisdiction are aged. Production code should carry an explicit scope.
        jurisdiction = batch.provenance.jurisdiction
        for key, record in list(self.stations.items()):
            if key in seen or key[0] != str(provider):
                continue
            if record.station.jurisdiction != jurisdiction:
                continue
            missing = record.missing_full_refreshes + 1
            lifecycle = (
                StationLifecycle.RETIRED
                if missing >= self.retire_after_missing_full_refreshes
                else StationLifecycle.STALE
            )
            self.stations[key] = StationRecord(
                station=record.station,
                lifecycle=lifecycle,
                last_seen_at=record.last_seen_at,
                missing_full_refreshes=missing,
            )

    def station_record(self, provider: str, station_id: str) -> StationRecord:
        return self.stations[(provider, station_id)]


class FreshnessState(StrEnum):
    FRESH = "fresh"
    STALE = "stale"
    EXPIRED = "expired"

@dataclass(frozen=True, slots=True)
class PriceAssessment:
    observation: PriceObservation
    freshness: FreshnessState
    age_seconds: float
    temporal_class: TemporalClass

def assess_price_freshness(observation: PriceObservation, *, now: datetime,
                           stale_after_seconds: int, expire_after_seconds: int) -> PriceAssessment:
    """Cache freshness is independent of provider temporal meaning."""
    if stale_after_seconds < 0 or expire_after_seconds < stale_after_seconds:
        raise ValueError("invalid freshness thresholds")
    age=_elapsed(now, observation.retrieved_at).total_seconds()
    if age < 0:
        raise ValueError("acquisition after query time")
    freshness=(FreshnessState.EXPIRED if age >= expire_after_seconds else
               FreshnessState.STALE if age >= stale_after_seconds else FreshnessState.FRESH)
    return PriceAssessment(observation,freshness,age,observation.temporal_class)

@dataclass(frozen=True, slots=True)
class RefreshOutcome:
    succeeded: bool
    attempted_at: datetime
    status_code: int | None = None
    error: str | None = None

@dataclass(frozen=True, slots=True)
class CachedPriceView:
    assessment: PriceAssessment
    last_refresh: RefreshOutcome | None

def cached_price_after_refresh(observation: PriceObservation, *, now: datetime,
                               stale_after_seconds: int, expire_after_seconds: int,
                               last_refresh: RefreshOutcome | None) -> CachedPriceView:
    """A failed refresh never mutates the last valid price into a new observation."""
    return CachedPriceView(
        assess_price_freshness(observation,now=now,stale_after_seconds=stale_after_seconds,
                               expire_after_seconds=expire_after_seconds),
        last_refresh,
    )


@dataclass(frozen=True, slots=True)
class SearchPrice:
    station: Station
    observation: PriceObservation
    freshness: FreshnessState
    availability: bool | None = None

@dataclass(frozen=True, slots=True)
class SearchResult:
    station: Station
    observation: PriceObservation
    straight_line_distance_km: float
    freshness: FreshnessState

def _distance_km(a, b) -> float:
    """Haversine distance. Ranking distance is a derived FPA value, not provider data."""
    from math import asin, cos, radians, sin, sqrt
    lat1, lon1, lat2, lon2 = map(radians, (a.latitude, a.longitude, b.latitude, b.longitude))
    dlat=lat2-lat1; dlon=lon2-lon1
    h=sin(dlat/2)**2 + cos(lat1)*cos(lat2)*sin(dlon/2)**2
    return 6371.0088 * 2 * asin(sqrt(h))

def search_cheapest(
    candidates: Iterable[SearchPrice], *, centre, radius_km: float,
    enabled_providers: set[str], native_fuel_code: str | None = None,
    boundary_tolerance_km: float = 0.001,
) -> tuple[SearchResult, ...]:
    """Return eligible observations ordered by retail price, then distance.

    'Cheapest' means lowest eligible pump price. Radius is straight-line geographic
    distance, not road distance. ``boundary_tolerance_km`` exists only to prevent
    numerical/coordinate jitter at the boundary; it is not fuzzy radius expansion.
    """
    if radius_km < 0:
        raise ValueError("radius_km must be non-negative")
    if boundary_tolerance_km < 0 or boundary_tolerance_km > 0.01:
        raise ValueError("boundary tolerance must be between 0 and 0.01 km")
    out=[]
    for item in candidates:
        obs=item.observation
        if isinstance(obs.price, Decimal) or obs.basis is not None or obs.provenance is not None:
            raise ValueError("Exact observations require the guarded exact query")
        if str(obs.provider) not in enabled_providers:
            continue
        if item.availability is False:
            continue
        if item.freshness is FreshnessState.EXPIRED:
            continue
        if obs.temporal_class is not TemporalClass.CURRENT:
            continue
        if native_fuel_code is not None and str(obs.product.native_code) != native_fuel_code:
            continue
        distance=_distance_km(centre,item.station.location)
        if distance > radius_km + boundary_tolerance_km:
            continue
        out.append(SearchResult(item.station,obs,distance,item.freshness))
    out.sort(key=lambda x:(x.observation.price,x.straight_line_distance_km,x.station.name.casefold()))
    return tuple(out)

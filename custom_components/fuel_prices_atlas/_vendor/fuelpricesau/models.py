from __future__ import annotations
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from typing import NewType
from .exact_prices import PriceBasis, PriceProvenance, validate_exact_observation

ProviderId = NewType("ProviderId", str)
NativeProductCode = NewType("NativeProductCode", str)
StationId = NewType("StationId", str)
NativeStationNamespace = NewType("NativeStationNamespace", str)


@dataclass(frozen=True, slots=True, kw_only=True)
class NativeStationId:
    """Native identity representation, independent of geographic jurisdiction.

    Validation establishes representation only, not whether a namespace mapping
    is factually correct. Raw IDs are retained exactly, without normalization.
    """

    provider: ProviderId
    namespace: NativeStationNamespace
    raw_id: str

    def __post_init__(self) -> None:
        for field_name in ("provider", "namespace", "raw_id"):
            value = getattr(self, field_name)
            if not isinstance(value, str):
                raise TypeError(f"{field_name} must be a string")
            if not value:
                raise ValueError(f"{field_name} must be non-empty")

        if not self.raw_id.strip():
            raise ValueError("raw_id must not be whitespace-only")

        for field_name in ("provider", "namespace"):
            value = getattr(self, field_name)
            if value != value.strip() or not value.isprintable():
                raise ValueError(f"{field_name} must be an unpadded printable identifier")

class TemporalClass(StrEnum):
    CURRENT = "current"
    FUTURE = "future"
    DELAYED = "delayed"
    HISTORICAL = "historical"

class CanonicalProduct(StrEnum):
    U91 = "u91"; P95 = "p95"; P98 = "p98"; E10 = "e10"; E85 = "e85"
    DIESEL = "diesel"; PREMIUM_DIESEL = "premium_diesel"; B20 = "b20"
    LPG = "lpg"; CNG = "cng"; LNG = "lng"; HYDROGEN = "hydrogen"; OTHER = "other"

@dataclass(frozen=True, slots=True)
class Coordinates:
    latitude: float
    longitude: float

@dataclass(frozen=True, slots=True)
class SearchContext:
    center: Coordinates
    radius_km: float
    products: frozenset[CanonicalProduct] = frozenset()
    native_product_code: NativeProductCode | None = None

@dataclass(frozen=True, slots=True)
class ProviderProduct:
    provider: ProviderId
    native_code: NativeProductCode
    native_name: str
    canonical: CanonicalProduct | None = None
    is_search_group: bool = False

@dataclass(frozen=True, slots=True)
class Station:
    provider: ProviderId
    native_id: StationId
    name: str
    location: Coordinates
    brand: str | None = None
    address: str | None = None
    jurisdiction: str | None = None
    distance_km: float | None = None
    timezone: str | None = None  # IANA zone, e.g. Australia/Sydney


@dataclass(frozen=True, slots=True)
class DailyTradingHours:
    """Provider-reported trading interval for one named local trading day.

    A close time earlier than the open time denotes closure after midnight on
    the following calendar day; providers may use 00:00-23:59 for 24-hour trade.
    """
    day: str
    opens: str | None
    closes: str | None

@dataclass(frozen=True, slots=True)
class StationTradingHours:
    provider: ProviderId
    station_id: StationId
    days: tuple[DailyTradingHours, ...]

@dataclass(frozen=True, slots=True)
class PriceObservation:
    provider: ProviderId
    station_id: StationId
    product: ProviderProduct
    price: float | Decimal
    unit: str
    temporal_class: TemporalClass
    retrieved_at: datetime
    observed_at: datetime | None = None
    published_at: datetime | None = None
    effective_from: datetime | None = None
    effective_until: datetime | None = None
    basis: PriceBasis | None = field(default=None, kw_only=True)
    provenance: PriceProvenance | None = field(default=None, kw_only=True, repr=False)

    def __post_init__(self):
        # Historical float/int constructors keep their behavior. The opt-in exact
        # branch requires the complete supplement; no silent Decimal substitution.
        if isinstance(self.price, Decimal) or self.basis is not None or self.provenance is not None:
            validate_exact_observation(self)



@dataclass(frozen=True, slots=True)
class ProductAvailability:
    provider: ProviderId
    station_id: StationId
    product: ProviderProduct
    available: bool
    retrieved_at: datetime
    observed_at: datetime | None = None

@dataclass(frozen=True, slots=True)
class SearchResult:
    stations: tuple[Station, ...]
    prices: tuple[PriceObservation, ...]
    availability: tuple[ProductAvailability, ...] = ()

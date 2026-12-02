"""Immutable native acquisition values, with no canonical or lifecycle authority.

Raw fields are business evidence, not safe diagnostic exports. Only safe_summary
is intended for diagnostics. No field name implies an evidenced provider binding.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field, fields
from datetime import UTC, datetime
from decimal import Decimal
from enum import StrEnum
from functools import cache
from types import UnionType
from typing import get_args, get_origin, get_type_hints

from .diagnostics import OperationEvidence
from .lossless import NativeDocument


@dataclass(frozen=True, slots=True)
class NativeField:
    """Presence is independent of value; present null is not a missing member."""

    present: bool
    value: NativeValue = field(default=None, repr=False)

    def __post_init__(self) -> None:
        _validate_value(self.value)
        if type(self.present) is not bool or (not self.present and self.value is not None):
            raise ValueError("Invalid native field presence")


@dataclass(frozen=True, slots=True)
class NativeObject:
    """Sorted object members; array order and source token text remain separate."""

    members: tuple[tuple[str, NativeValue], ...] = field(repr=False)

    def __post_init__(self) -> None:
        if type(self.members) is not tuple:
            raise TypeError("Native object requires immutable members")
        keys = []
        for pair in self.members:
            if type(pair) is not tuple or len(pair) != 2 or type(pair[0]) is not str:
                raise TypeError("Invalid native object member")
            keys.append(pair[0])
            _validate_value(pair[1])
        if keys != sorted(set(keys)):
            raise ValueError("Native object members must be unique and sorted")

    def field(self, name: str) -> NativeField:
        for key, value in self.members:
            if key == name:
                return NativeField(True, value)
        return NativeField(False)


@dataclass(frozen=True, slots=True)
class NativeArray:
    values: tuple[NativeValue, ...] = field(repr=False)

    def __post_init__(self) -> None:
        if type(self.values) is not tuple:
            raise TypeError("Native array requires immutable values")
        for value in self.values:
            _validate_value(value)


type NativeValue = None | bool | int | str | Decimal | NativeObject | NativeArray


def _validate_value(value: NativeValue) -> None:
    if type(value) not in (type(None), bool, int, str, Decimal, NativeObject, NativeArray):
        raise TypeError("Unsupported native value; floats and mutable values are forbidden")
    if type(value) is Decimal and not value.is_finite():
        raise ValueError("Non-finite native quantity")


def _freeze(value) -> NativeValue:
    if type(value) is dict:
        return NativeObject(tuple((key, _freeze(item)) for key, item in sorted(value.items())))
    if type(value) is list:
        return NativeArray(tuple(_freeze(item) for item in value))
    _validate_value(value)
    return value


# Root object counts as one level. Scan before either JSON or tree recursion.
_MAX_JSON_NESTING = 64


def validate_json_nesting(text: str) -> None:
    """Bound typed acquisitions without interpreting delimiters inside strings."""
    depth = 0
    quoted = escaped = False
    for character in text:
        if quoted:
            if escaped:
                escaped = False
            elif character == "\\":
                escaped = True
            elif character == '"':
                quoted = False
        elif character == '"':
            quoted = True
        elif character in "[{":
            depth += 1
            if depth > _MAX_JSON_NESTING:
                raise ValueError("Native JSON nesting limit exceeded")
        elif character in "]}":
            depth -= 1


def build_scope_claim(document: NativeDocument) -> NativeValue:
    """Retain a raw scope member, without validating the provider's claim."""
    return _freeze(document.data.get("scope"))


class NativeOperation(StrEnum):
    PRICES_FULL = "prices_full"
    REFERENCE = "reference"


class NativeOutcome(StrEnum):
    SUCCESS = "success"
    PARTIAL = "partial"


class NativeCollection(StrEnum):
    STATIONS = "stations"
    PRICES = "prices"
    PRODUCTS = "fueltypes"


class NativeRejectionReason(StrEnum):
    SCHEMA = "schema"
    INVALID_IDENTITY = "invalid_identity"
    INVALID_PRODUCT = "invalid_product"
    MALFORMED_PRICE = "malformed_price"


class NativeWarning(StrEnum):
    UNKNOWN_SCOPE = "unknown_scope"
    ASSOCIATION_UNVERIFIED = "association_unverified"
    PRICE_ENCODING_UNKNOWN = "price_encoding_unknown"
    COLLECTION_UNUSABLE = "collection_unusable"


class NativePriceState(StrEnum):
    NUMERIC = "numeric"  # Exact token, not evidence of currency, scale or eligibility.
    UNKNOWN_MISSING = "unknown_missing"
    UNINTERPRETED = "uninterpreted"  # No evidenced string/sentinel/status binding.


class NativeAssociationState(StrEnum):
    UNVERIFIED = "unverified"


class _Immutable:
    __slots__ = ()

    def __post_init__(self) -> None:
        _validate_fields(self)


@cache
def _hints(cls):
    return get_type_hints(cls)


def _check_type(value, expected) -> None:
    origin, args = get_origin(expected), get_args(expected)
    if origin is UnionType:
        for option in args:
            try:
                _check_type(value, option)
                return
            except TypeError:
                pass
        raise TypeError("Invalid native boundary field type")
    if origin is tuple:
        if type(value) is not tuple:
            raise TypeError("Native boundary requires tuples")
        if len(args) == 2 and args[1] is Ellipsis:
            for item in value:
                _check_type(item, args[0])
        else:
            if len(value) != len(args):
                raise TypeError("Invalid native boundary tuple")
            for item, item_type in zip(value, args, strict=True):
                _check_type(item, item_type)
    elif expected is float:
        if type(value) not in (float, int):
            raise TypeError("Invalid native boundary number")
        try:
            finite = math.isfinite(value)
        except OverflowError:
            finite = False
        if not finite:
            raise ValueError("Non-finite native boundary number")
    elif type(value) is not expected:
        raise TypeError("Invalid native boundary field type")


def _validate_fields(instance) -> None:
    hints = _hints(type(instance))
    for member in fields(instance):
        _check_type(getattr(instance, member.name), hints[member.name])


def _nonnegative(value: int | float) -> None:
    if value < 0:
        raise ValueError("Negative native boundary value")


def _validate_record(record, identity) -> None:
    _nonnegative(record.source_index)
    if not _valid_id(identity):
        raise ValueError("Invalid native record identity")


def _validate_evidence(evidence: OperationEvidence) -> None:
    # Validate the borrowed diagnostics DTO at this boundary, without changing it.
    _validate_fields(evidence)
    if not evidence.operation_id or not evidence.operation or evidence.outcome not in ("success", "failure", "cancelled"):
        raise ValueError("Invalid native operation evidence")
    for count in (evidence.acquisitions, evidence.oauth, evidence.data, evidence.retries, evidence.shared_oauth_reuses):
        _nonnegative(count)
    if evidence.acquisitions != 1:
        raise ValueError("Native acquisition requires one operation")
    for attempt in evidence.attempts:
        _validate_fields(attempt)
        if attempt.kind not in ("oauth", "data") or (attempt.retry and attempt.kind != "data"):
            raise ValueError("Invalid native attempt evidence")
    if (evidence.oauth != sum(a.kind == "oauth" for a in evidence.attempts)
        or evidence.data != sum(a.kind == "data" for a in evidence.attempts)
        or evidence.retries != sum(a.retry for a in evidence.attempts)):
        raise ValueError("Inconsistent native handoff evidence")
    if evidence.retry_after_seconds is not None:
        _nonnegative(evidence.retry_after_seconds)


@dataclass(frozen=True, slots=True)
class NativeStationRecord(_Immutable):
    source_index: int
    raw: NativeObject = field(repr=False)

    def __post_init__(self) -> None:
        _validate_fields(self)
        _validate_record(self, self.code.value)

    @property
    def code(self) -> NativeField:
        return self.raw.field("code")

    @property
    def station_id(self) -> NativeField:
        return self.raw.field("stationid")

    @property
    def jurisdiction(self) -> NativeField:
        return self.raw.field("state")

    @property
    def availability(self) -> NativeField:
        """Raw station/product coverage evidence, not stock or closure inference."""
        return self.raw.field("availability")


@dataclass(frozen=True, slots=True)
class NativePriceRecord(_Immutable):
    source_index: int
    raw: NativeObject = field(repr=False)
    price_state: NativePriceState
    association_state: NativeAssociationState = NativeAssociationState.UNVERIFIED

    def __post_init__(self) -> None:
        _validate_fields(self)
        _validate_record(self, self.product_code.value)
        if self.station_code.value is not None and not _valid_id(self.station_code.value):
            raise ValueError("Invalid native price association")
        quantity = self.quantity.value
        if self.price_state is NativePriceState.NUMERIC:
            valid = type(quantity) in (int, Decimal)
        elif self.price_state is NativePriceState.UNINTERPRETED:
            valid = type(quantity) is str and _textual_number(quantity)
        else:
            valid = quantity is None
        if not valid:
            raise ValueError("Inconsistent native price state")

    @property
    def station_code(self) -> NativeField:
        return self.raw.field("stationcode")

    @property
    def product_code(self) -> NativeField:
        return self.raw.field("fueltype")

    @property
    def quantity(self) -> NativeField:
        return self.raw.field("price")

    @property
    def unit(self) -> NativeField:
        return self.raw.field("priceunit")

    @property
    def jurisdiction(self) -> NativeField:
        return self.raw.field("state")

    @property
    def source_timestamp(self) -> NativeField:
        return self.raw.field("lastupdated")

    @property
    def status(self) -> NativeField:
        return self.raw.field("status")

    @property
    def availability(self) -> NativeField:
        """Uninterpreted source member; absence never establishes unavailability."""
        return self.raw.field("availability")


@dataclass(frozen=True, slots=True)
class NativeProductRecord(_Immutable):
    source_index: int
    raw: NativeObject = field(repr=False)

    def __post_init__(self) -> None:
        _validate_fields(self)
        _validate_record(self, self.code.value)

    @property
    def code(self) -> NativeField:
        return self.raw.field("code")

    @property
    def availability(self) -> NativeField:
        return self.raw.field("availability")


@dataclass(frozen=True, slots=True)
class NativeRejection(_Immutable):
    collection: NativeCollection | None
    source_index: int | None
    reason: NativeRejectionReason

    def __post_init__(self) -> None:
        _validate_fields(self)
        if self.source_index is not None:
            _nonnegative(self.source_index)
            if self.collection is None:
                raise ValueError("Record rejection requires a collection")


@dataclass(frozen=True, slots=True)
class NativeRejections(_Immutable):
    had_rejections: bool
    rejected_count: int | None
    reason_counts: tuple[tuple[NativeRejectionReason, int], ...]
    samples: tuple[NativeRejection, ...]
    samples_truncated: bool

    def __post_init__(self) -> None:
        _validate_fields(self)
        if self.rejected_count is not None:
            _nonnegative(self.rejected_count)
            if bool(self.rejected_count) != self.had_rejections:
                raise ValueError("Inconsistent native rejection signal")
        reasons = [reason for reason, _ in self.reason_counts]
        if len(reasons) != len(set(reasons)) or any(count <= 0 for _, count in self.reason_counts):
            raise ValueError("Invalid native rejection reasons")
        if len(self.samples) > 32 or len({(r.collection, r.source_index) for r in self.samples}) != len(self.samples):
            raise ValueError("Invalid native rejection samples")
        if not self.had_rejections and (self.reason_counts or self.samples or self.samples_truncated):
            raise ValueError("Rejection details require a rejection signal")
        if self.rejected_count is not None and (
            sum(count for _, count in self.reason_counts) > self.rejected_count
            or len(self.samples) > self.rejected_count
        ):
            raise ValueError("Native rejection details exceed total")
        if self.samples_truncated and (len(self.samples) != 32 or self.rejected_count is not None and self.rejected_count <= 32):
            raise ValueError("Inconsistent native sample truncation")


@dataclass(frozen=True, slots=True)
class NativeScope(_Immutable):
    """Request intent and raw source claims confer no canonical absence authority."""

    requested: NativeObject = field(repr=False)
    returned_claim: NativeField = field(repr=False)
    established: None = None
    complete: None = None
    exhausted: None = None


@dataclass(frozen=True, slots=True)
class NativeAcquisition(_Immutable):
    provider: str
    connection_id: str = field(repr=False)
    operation: NativeOperation
    operation_id: str = field(repr=False)
    retrieval_started_at: datetime
    retrieval_finished_at: datetime
    duration_seconds: float
    scope: NativeScope = field(repr=False)
    operation_evidence: OperationEvidence = field(repr=False)
    result_kind: str = "snapshot"
    cache_origin: str = "network"

    def __post_init__(self) -> None:
        _validate_fields(self)
        if not all(value.strip() for value in (self.provider, self.connection_id, self.operation_id)):
            raise ValueError("Empty native acquisition identity")
        for stamp in (self.retrieval_started_at, self.retrieval_finished_at):
            if stamp.utcoffset() is None:
                raise ValueError("Native retrieval time must be aware")
        if self.retrieval_finished_at.astimezone(UTC) < self.retrieval_started_at.astimezone(UTC):
            raise ValueError("Reversed native retrieval interval")
        _nonnegative(self.duration_seconds)
        _validate_evidence(self.operation_evidence)
        if self.operation_id != self.operation_evidence.operation_id:
            raise ValueError("Inconsistent native operation identity")
        if self.result_kind != "snapshot" or self.cache_origin != "network":
            raise ValueError("Unsupported native acquisition origin or kind")


@dataclass(frozen=True, slots=True)
class NativeBatch(_Immutable):
    """One acquisition. Retained native records are not canonical admissions.

    Payload includes all unknown fields, collection metadata, rejected rows and
    original timestamps. No join, product mapping or availability inference is
    performed. Original JSON text retains token spelling as internal evidence.
    """

    acquisition: NativeAcquisition = field(repr=False)
    outcome: NativeOutcome
    stations: tuple[NativeStationRecord, ...] = field(repr=False)
    prices: tuple[NativePriceRecord, ...] = field(repr=False)
    products: tuple[NativeProductRecord, ...] = field(repr=False)
    rejections: NativeRejections
    warnings: tuple[NativeWarning, ...]
    payload: NativeObject = field(repr=False)
    raw_text: str = field(repr=False)

    def __post_init__(self) -> None:
        _validate_fields(self)
        if self.acquisition.operation_evidence.outcome != "success":
            raise ValueError("Native batch requires successful transport processing")
        if (self.outcome is NativeOutcome.PARTIAL) != self.rejections.had_rejections:
            raise ValueError("Inconsistent native batch outcome")
        if self.outcome is NativeOutcome.PARTIAL and not (self.stations or self.prices or self.products):
            raise ValueError("Partial native batch requires usable records")
        if len(self.warnings) != len(set(self.warnings)):
            raise ValueError("Duplicate native warnings")
        for records in (self.stations, self.prices, self.products):
            indices = [record.source_index for record in records]
            if indices != sorted(set(indices)):
                raise ValueError("Native record indices must be unique and ordered")

    def safe_summary(self) -> dict[str, str | int | bool | None]:
        """Allowlisted local facts only; never payload, identities or quota totals."""
        return {
            "operation": self.acquisition.operation.value,
            "outcome": self.outcome.value,
            "stations": len(self.stations),
            "prices": len(self.prices),
            "products": len(self.products),
            "had_rejections": self.rejections.had_rejections,
            "rejected_count": self.rejections.rejected_count,
            "scope_established": False,
        }


class NativeFailureCategory(StrEnum):
    AUTH = "auth"
    RATE_LIMIT = "rate_limit"
    COMMUNICATION = "communication"
    PROVIDER_OR_OTHER = "provider_or_other"


class NativeFailureCode(StrEnum):
    ACQUISITION_FAILED = "acquisition_failed"
    AUTHENTICATION_FAILED = "authentication_failed"
    RATE_LIMITED = "rate_limited"
    COMMUNICATION_FAILED = "communication_failed"
    NATIVE_VALIDATION_FAILED = "native_validation_failed"
    REDIRECT_REJECTED = "redirect_rejected"


@dataclass(frozen=True, slots=True)
class NativeFailure(_Immutable):
    category: NativeFailureCategory
    code: NativeFailureCode
    acquisition: NativeAcquisition = field(repr=False)
    retry_after_seconds: float | None = None
    retry_hint: str = "no_automatic_retry"
    rejections: NativeRejections | None = None
    transport_cause: str | None = None

    def __post_init__(self) -> None:
        _validate_fields(self)
        permitted = {
            NativeFailureCategory.AUTH: (NativeFailureCode.AUTHENTICATION_FAILED,),
            NativeFailureCategory.RATE_LIMIT: (NativeFailureCode.RATE_LIMITED,),
            NativeFailureCategory.COMMUNICATION: (NativeFailureCode.COMMUNICATION_FAILED,),
            NativeFailureCategory.PROVIDER_OR_OTHER: (
                NativeFailureCode.ACQUISITION_FAILED, NativeFailureCode.NATIVE_VALIDATION_FAILED,
                NativeFailureCode.REDIRECT_REJECTED,
            ),
        }
        if self.code not in permitted[self.category] or self.acquisition.operation_evidence.outcome != "failure":
            raise ValueError("Inconsistent native failure")
        if self.retry_hint != "no_automatic_retry":
            raise ValueError("Unsupported native retry policy")
        if self.retry_after_seconds is not None:
            _nonnegative(self.retry_after_seconds)
        if self.retry_after_seconds != self.acquisition.operation_evidence.retry_after_seconds:
            raise ValueError("Inconsistent native retry guidance")
        if self.code is NativeFailureCode.NATIVE_VALIDATION_FAILED and (self.rejections is None or not self.rejections.had_rejections):
            raise ValueError("Native data failure requires rejection evidence")
        if self.transport_cause is not None and (
            self.category is not NativeFailureCategory.COMMUNICATION
            or self.transport_cause not in ("connection", "timeout", "payload")
        ):
            raise ValueError("Invalid native transport cause")


class NativeBatchValidationError(ValueError):
    """Local bounded schema failure; never include source values in its text."""

    def __init__(self, rejections: NativeRejections) -> None:
        super().__init__("No usable native records after validation")
        self.rejections = rejections


def _valid_id(value: NativeValue) -> bool:
    return type(value) is int or (type(value) is str and bool(value.strip()))


def _textual_number(value: str) -> bool:
    # Only retain numeric text as uninterpreted encoding; never claim a scale,
    # sentinel or unit. Clearly malformed/non-finite strings are rejected.
    return re.fullmatch(r"-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?", value) is not None


def build_native_batch(
    document: NativeDocument, acquisition: NativeAcquisition
) -> NativeBatch:
    """FuelCheck structural extraction only; independent of FPA and HA."""
    payload = _freeze(document.data)
    if type(payload) is not NativeObject:
        raise TypeError("Invalid native object")
    stations, prices, products = [], [], []
    samples = []
    counts = dict.fromkeys(NativeRejectionReason, 0)
    unknown_count = False
    issue_count = 0
    warnings = {NativeWarning.UNKNOWN_SCOPE}

    def reject(collection, index, reason):
        nonlocal unknown_count, issue_count
        issue_count += 1
        if index is None:
            unknown_count = True
        else:
            counts[reason] += 1
        if len(samples) < 32:
            samples.append(NativeRejection(collection, index, reason))

    collections = (
        (NativeCollection.STATIONS, stations),
        (NativeCollection.PRICES, prices),
        (NativeCollection.PRODUCTS, products),
    )
    for collection, target in collections:
        member = payload.field(collection.value)
        required = collection is NativeCollection.STATIONS or (
            collection is NativeCollection.PRICES
            if acquisition.operation is NativeOperation.PRICES_FULL
            else collection is NativeCollection.PRODUCTS
        )
        if not member.present and not required:
            continue
        rows = member.value
        # Inspected reference shape is {stations/fueltypes: {items: [...]}}.
        if acquisition.operation is NativeOperation.REFERENCE and type(rows) is NativeObject:
            rows = rows.field("items").value
        if type(rows) is not NativeArray:
            reject(collection, None, NativeRejectionReason.SCHEMA)
            warnings.add(NativeWarning.COLLECTION_UNUSABLE)
            continue
        for index, row in enumerate(rows.values):
            reason = None
            if type(row) is not NativeObject:
                reason = NativeRejectionReason.SCHEMA
            elif collection is NativeCollection.STATIONS:
                if not _valid_id(row.field("code").value):
                    reason = NativeRejectionReason.INVALID_IDENTITY
                else:
                    target.append(NativeStationRecord(index, row))
            elif collection is NativeCollection.PRODUCTS:
                if not _valid_id(row.field("code").value):
                    reason = NativeRejectionReason.INVALID_PRODUCT
                else:
                    target.append(NativeProductRecord(index, row))
            else:
                association = row.field("stationcode")
                quantity = row.field("price")
                if association.value is not None and not _valid_id(association.value):
                    reason = NativeRejectionReason.INVALID_IDENTITY
                elif not _valid_id(row.field("fueltype").value):
                    reason = NativeRejectionReason.INVALID_PRODUCT
                elif quantity.value is not None and type(quantity.value) not in (int, Decimal, str):
                    reason = NativeRejectionReason.MALFORMED_PRICE
                elif type(quantity.value) is str and not _textual_number(quantity.value):
                    reason = NativeRejectionReason.MALFORMED_PRICE
                else:
                    state = NativePriceState.UNKNOWN_MISSING
                    if type(quantity.value) in (int, Decimal):
                        state = NativePriceState.NUMERIC
                    elif type(quantity.value) is str:
                        state = NativePriceState.UNINTERPRETED
                        warnings.add(NativeWarning.PRICE_ENCODING_UNKNOWN)
                    target.append(NativePriceRecord(index, row, state))
                    warnings.add(NativeWarning.ASSOCIATION_UNVERIFIED)
            if reason is not None:
                reject(collection, index, reason)

    rejections = NativeRejections(
        bool(issue_count), None if unknown_count else sum(counts.values()),
        tuple((reason, count) for reason, count in counts.items() if count),
        tuple(samples), issue_count > len(samples),
    )
    if issue_count and not (stations or prices or products):
        raise NativeBatchValidationError(rejections)
    return NativeBatch(
        acquisition, NativeOutcome.PARTIAL if issue_count else NativeOutcome.SUCCESS,
        tuple(stations), tuple(prices), tuple(products), rejections,
        tuple(sorted(warnings)), payload, document.raw_text,
    )

"""Offline NativeBatch bridge; no acquisition, cache, persistence or policy owner.

Native business evidence is private, immutable and retained verbatim. Core v1's
float price boundary cannot satisfy the frozen exact-price contract: prices are
prepared here, never published as PriceObservation. Completeness is always false.
Bindings are caller assertions with evidence, not provider facts established here.
"""

from collections import Counter
from dataclasses import dataclass, field, replace
from datetime import datetime
from decimal import Decimal
from enum import StrEnum
import math

from .._native_client import module as _native_module
_native=_native_module()
(NativeAcquisition,NativeBatch,NativeFailure,NativeFailureCategory,NativeFailureCode,
 NativeOperation,NativePriceRecord,NativePriceState,NativeProductRecord,NativeStationRecord,
 NativeObject)=(_native.NativeAcquisition,_native.NativeBatch,_native.NativeFailure,
 _native.NativeFailureCategory,_native.NativeFailureCode,_native.NativeOperation,
 _native.NativePriceRecord,_native.NativePriceState,_native.NativeProductRecord,
 _native.NativeStationRecord,_native.NativeObject)
OperationEvidence=_native_module('diagnostics').OperationEvidence


from ..contract_review import AuthoritativeScope, FailureKind
from ..core_contract import ProviderBatch, ProviderStatus
from ..models import (
    CanonicalProduct, Coordinates, NativeProductCode, NativeStationId,
    NativeStationNamespace, ProviderId, ProviderProduct, Station, StationId,
    TemporalClass,
)
from ..observability import (
    Exhaustion, Failure, FailureCategory, FailureCode, LossEvidence, Outcome,
    ResultEvidence, ResultKind, ScopeKind, MAX_COUNT,
)
from ..exact_prices import (ExactPriceError, PriceBasis, PriceProvenance, SourceField,
                            TimeMeaning, exact_observation)


def _text(value):
    return type(value) is str and bool(value.strip())


@dataclass(frozen=True, slots=True, kw_only=True)
class ProductBinding:
    """Explicit code mapping/encoding declaration. No substring or PDL rule."""

    code: str
    name: str
    evidence: str = field(repr=False)
    canonical: CanonicalProduct | None = None
    native_unit: str | None = None
    currency: str | None = None
    denominator: str | None = None
    multiplier_to_major_unit: Decimal | None = None
    denominator_quantity: Decimal | None = None
    encoding_id: str | None = None
    encoding_version: str | None = None
    numeric_zero_evidence: str | None = field(default=None, repr=False)
    is_search_group: bool | None = None

    def __post_init__(self):
        if not all(_text(v) for v in (self.code, self.name, self.evidence)):
            raise ValueError("product binding requires text and evidence")
        if self.canonical is not None and type(self.canonical) is not CanonicalProduct:
            raise TypeError("invalid canonical product")
        for v in (self.native_unit, self.currency, self.denominator):
            if v is not None and not _text(v):
                raise ValueError("invalid encoding text")
        m = self.multiplier_to_major_unit
        if m is not None and (type(m) is not Decimal or not m.is_finite() or m <= 0):
            raise ValueError("encoding multiplier must be exact and positive")
        q = self.denominator_quantity
        if q is not None and (type(q) is not Decimal or not q.is_finite() or q <= 0):
            raise ValueError("denominator quantity must be exact and positive")
        for value in (self.encoding_id, self.encoding_version, self.numeric_zero_evidence):
            if value is not None and not _text(value):
                raise ValueError("Invalid exact binding evidence")
        if self.is_search_group is not None and type(self.is_search_group) is not bool:
            raise TypeError("Invalid product nature binding")


@dataclass(frozen=True, slots=True, kw_only=True)
class Bindings:
    provider: str
    namespace: str | None = None
    identity_evidence: str | None = field(default=None, repr=False)
    # Core v1 keys omit namespace. Admission requires an explicit single-domain
    # assertion for this provider; it is never derived from a request/state.
    legacy_namespace_exclusive: bool = False
    association_evidence: str | None = field(default=None, repr=False)
    station_layout_evidence: str | None = field(default=None, repr=False)
    name_field: str = "name"
    latitude_field: str = "latitude"
    longitude_field: str = "longitude"
    brand_field: str = "brand"
    address_field: str = "address"
    jurisdictions: tuple[tuple[str, str], ...] = ()
    products: tuple[ProductBinding, ...] = ()
    time_evidence: str | None = field(default=None, repr=False)
    temporal_class: TemporalClass | None = None
    time_meaning: TimeMeaning | None = None
    # Additive opt-in for documented nested coordinate containers. None retains
    # the existing flat fixture layout; a missing/malformed container never falls back.
    location_field: str | None = None
    # Experimental adapter-only opt-in. No Core/native public DTO changes.
    snapshot_policy: object | None = field(default=None, repr=False)

    def __post_init__(self):
        if not _text(self.provider) or self.provider != self.provider.strip():
            raise ValueError("invalid provider")
        for v in (self.namespace, self.identity_evidence, self.association_evidence,
                  self.station_layout_evidence, self.time_evidence):
            if v is not None and not _text(v):
                raise ValueError("binding requires nonempty text")
        if self.namespace is not None:
            NativeStationId(provider=ProviderId(self.provider),
                            namespace=NativeStationNamespace(self.namespace), raw_id="probe")
        if type(self.legacy_namespace_exclusive) is not bool:
            raise TypeError("exclusive namespace assertion must be boolean")
        for v in (self.name_field, self.latitude_field, self.longitude_field,
                  self.brand_field, self.address_field):
            if not _text(v):
                raise ValueError("invalid layout field")
        if type(self.jurisdictions) is not tuple or any(
            type(p) is not tuple or len(p) != 2 or not all(_text(v) for v in p)
            for p in self.jurisdictions
        ) or len({p[0] for p in self.jurisdictions}) != len(self.jurisdictions):
            raise ValueError("jurisdiction bindings must be unique immutable pairs")
        if type(self.products) is not tuple or any(type(p) is not ProductBinding for p in self.products):
            raise TypeError("product bindings must be immutable")
        if len({p.code for p in self.products}) != len(self.products):
            raise ValueError("duplicate product bindings")
        if self.temporal_class is not None and type(self.temporal_class) is not TemporalClass:
            raise TypeError("invalid temporal meaning")
        if self.time_meaning is not None and type(self.time_meaning) is not TimeMeaning:
            raise TypeError("invalid source-time meaning")
        if self.location_field is not None and not _text(self.location_field):
            raise ValueError("invalid coordinate container binding")
        if self.snapshot_policy is not None:
            from .nsw_snapshot import NSWSnapshotPolicy
            if type(self.snapshot_policy) is not NSWSnapshotPolicy:
                raise TypeError("Unknown snapshot identity policy")
            self.snapshot_policy.validate_bindings(self)


class Gap(StrEnum):
    IDENTITY = "identity_binding_missing"
    ID_TYPE = "legacy_core_requires_string_id"
    LEGACY_NAMESPACE = "legacy_core_namespace_not_exclusive"
    DUPLICATE = "ambiguous_duplicate"
    STATION_METADATA = "station_metadata_unresolved"
    JURISDICTION = "jurisdiction_unresolved"
    ASSOCIATION = "association_unresolved"
    PRODUCT = "product_unresolved"
    ENCODING = "encoding_unresolved"
    QUANTITY = "quantity_unresolved"
    TIME = "source_time_unresolved"
    AVAILABILITY = "raw_availability_uninterpreted"
    CORE_EXACT_PRICE = "core_exact_price_bridge_required"


@dataclass(frozen=True, slots=True)
class StationCandidate:
    acquisition: NativeAcquisition = field(repr=False)
    native: NativeStationRecord = field(repr=False)
    identity: NativeStationId | None = field(repr=False)
    station: Station | None = field(repr=False)
    gaps: tuple[Gap, ...]


@dataclass(frozen=True, slots=True)
class ProductCandidate:
    acquisition: NativeAcquisition = field(repr=False)
    native: NativeProductRecord = field(repr=False)
    product: ProviderProduct | None = field(repr=False)
    gaps: tuple[Gap, ...]


@dataclass(frozen=True, slots=True)
class ExactPriceCandidate:
    native: NativePriceRecord = field(repr=False)
    identity: NativeStationId | None = field(repr=False)
    product: ProviderProduct | None = field(repr=False)
    quantity: Decimal | None = field(repr=False)
    encoding: ProductBinding | None = field(repr=False)
    source_instant: datetime | None = field(repr=False)
    temporal_class: TemporalClass | None
    retrieved_at: datetime
    gaps: tuple[Gap, ...]


@dataclass(frozen=True, slots=True)
class Diagnostics:
    outcome: Outcome
    result: ResultEvidence
    failure: Failure | None
    # Terminal evidence, not replayed into Accounting as new dispatch events.
    handoffs: tuple[OperationEvidence, ...] = field(repr=False)
    native_losses: tuple[LossEvidence, ...]
    canonical_loss: LossEvidence
    gap_counts: tuple[tuple[Gap, int], ...]
    physical_http_exchanges: None = None
    provider_quota_usage: None = None
    policy_enforced: bool = False

    def safe_summary(self):
        """Explicit allowlist: never asdict() an adapter result or raw evidence."""
        return {
            "outcome": self.outcome.value,
            "complete": self.result.complete,
            "native_loss_counts": tuple(x.count for x in self.native_losses),
            "canonical_loss_count": self.canonical_loss.count,
            "gaps": tuple((g.value, n) for g, n in self.gap_counts),
            "session_handoffs": sum(e.total for e in self.handoffs),
            "oauth_handoffs": sum(e.oauth for e in self.handoffs),
            "data_handoffs": sum(e.data for e in self.handoffs),
            "retry_handoffs": sum(e.retries for e in self.handoffs),
            "shared_oauth_reuses": sum(e.shared_oauth_reuses for e in self.handoffs),
            "physical_http_exchanges": None, "provider_quota_usage": None,
            "policy_enforced": False,
            "failure_category": self.failure.category.value if self.failure else None,
            "failure_code": self.failure.code.value if self.failure else None,
            "http_status": self.failure.http_status if self.failure else None,
        }


@dataclass(frozen=True, slots=True)
class AdaptedBatch:
    core: ProviderBatch = field(repr=False)
    source: NativeBatch | NativeFailure = field(repr=False)
    reference: NativeBatch | None = field(default=None, repr=False)
    bindings: Bindings | None = field(default=None, repr=False)
    stations: tuple[StationCandidate, ...] = field(default=(), repr=False)
    products: tuple[ProductCandidate, ...] = field(default=(), repr=False)
    prices: tuple[ExactPriceCandidate, ...] = field(default=(), repr=False)
    diagnostics: Diagnostics | None = None
    # Immutable provider-specific decision receipts; safe_summary is aggregate.
    binding_decisions: object | None = field(default=None, repr=False)


def _scope(acquisition):
    # Empty membership is unknown, not a fictional country/state or authority.
    dataset = "prices" if acquisition.operation is NativeOperation.PRICES_FULL else "reference"
    return AuthoritativeScope(ProviderId(acquisition.provider), "", dataset, complete=False)


def _result(acquisition, loss):
    # Requested selectors and returned claims remain in source.scope; neither
    # establishes ALL, geographic truth, exhaustion or completeness.
    return ResultEvidence(ScopeKind.UNKNOWN, ScopeKind.UNKNOWN, ResultKind.SNAPSHOT,
                          Exhaustion.UNKNOWN, None, loss,
                          retrieved_at=acquisition.retrieval_finished_at)


def _loss(rejections):
    count = rejections.rejected_count
    return LossEvidence(rejections.had_rejections,
                        count if count is not None and count <= MAX_COUNT else None)


def _combined_loss(losses):
    occurred = any(x.occurred for x in losses)
    count = sum(x.count for x in losses) if all(x.count is not None for x in losses) else None
    return LossEvidence(occurred, count if count is not None and count <= MAX_COUNT else None)


def _identity(code, binding):
    if type(code) is not str:
        return None, [Gap.ID_TYPE]
    if not binding.namespace or not binding.identity_evidence:
        return None, [Gap.IDENTITY]
    return NativeStationId(provider=ProviderId(binding.provider),
                           namespace=NativeStationNamespace(binding.namespace), raw_id=code), []


def _coordinate(value, bound):
    if type(value) not in (int, Decimal) or not -bound <= value <= bound:
        return None
    # Core geographic calculations use floats; original coordinates stay native.
    result = float(value)
    return result if math.isfinite(result) else None


def _optional_text(raw, name):
    value = raw.field(name).value
    return value if _text(value) else None


def _duplicate_codes(records, field_name):
    counts = Counter((type(getattr(r, field_name).value), getattr(r, field_name).value) for _, r in records)
    return {key for key, n in counts.items() if n > 1}


def adapt_batch(batch: NativeBatch, bindings: Bindings, *, reference: NativeBatch | None = None) -> AdaptedBatch:
    """Map one full/reference snapshot; an optional reference supplies catalogue.

    Duplicate codes across supplied acquisitions are deliberately gated rather
    than resolved by time/order. The original acquisitions remain separately held.
    No publication/eligibility/accounting success is asserted by this function.
    """
    if type(batch) is not NativeBatch or type(bindings) is not Bindings:
        raise TypeError("expected NativeBatch and Bindings")
    if reference is not None and (type(reference) is not NativeBatch or
                                 reference.acquisition.operation is not NativeOperation.REFERENCE or
                                 batch.acquisition.operation is not NativeOperation.PRICES_FULL):
        raise ValueError("only a reference snapshot may supplement full prices")
    sources = (batch,) if reference is None else (batch, reference)
    if any(s.acquisition.provider != bindings.provider for s in sources):
        raise ValueError("provider binding mismatch")
    if len({s.acquisition.operation_id for s in sources}) != len(sources):
        raise ValueError("duplicate acquisition evidence")
    decisions = None
    station_decisions, price_decisions = {}, {}
    if bindings.snapshot_policy is not None:
        bindings.snapshot_policy.validate_bindings(bindings)
        decisions = bindings.snapshot_policy.resolve(batch, reference)
        station_decisions = {d.source_index:d for d in decisions.stations}
        price_decisions = {d.source_index:d for d in decisions.prices}
    stations = [(s.acquisition, r) for s in sources for r in s.stations]
    products = [(s.acquisition, r) for s in sources for r in s.products]
    station_duplicates = _duplicate_codes(stations, "code")
    product_duplicates = _duplicate_codes(products, "code")
    jurisdiction_map = dict(bindings.jurisdictions)
    product_map = {p.code: p for p in bindings.products}
    station_rows, product_rows, price_rows = [], [], []
    provider = ProviderId(bindings.provider)
    for acquisition, r in stations:
        identity, gaps = _identity(r.code.value, bindings)
        if decisions is not None:
            decision = station_decisions.get(r.source_index) if acquisition is batch.acquisition else None
            identity = decision.identity if decision is not None else None
            gaps = [] if identity is not None else [Gap.IDENTITY]
        if not bindings.legacy_namespace_exclusive:
            gaps.append(Gap.LEGACY_NAMESPACE)
        if (type(r.code.value), r.code.value) in station_duplicates:
            gaps.append(Gap.DUPLICATE)
        raw = r.raw
        name = _optional_text(raw, bindings.name_field)
        location = raw if bindings.location_field is None else raw.field(bindings.location_field).value
        lat = _coordinate(location.field(bindings.latitude_field).value, 90) if type(location) is NativeObject else None
        lon = _coordinate(location.field(bindings.longitude_field).value, 180) if type(location) is NativeObject else None
        if not bindings.station_layout_evidence or name is None or lat is None or lon is None:
            gaps.append(Gap.STATION_METADATA)
        jurisdiction = jurisdiction_map.get(r.jurisdiction.value) if type(r.jurisdiction.value) is str else None
        if jurisdiction is None:
            gaps.append(Gap.JURISDICTION)
        # Unknown jurisdiction does not invalidate otherwise reliable identity or
        # station metadata. It confers no authority to reconcile missing records.
        blockers = set(gaps) - {Gap.JURISDICTION}
        station = None if blockers else Station(
            provider, StationId(identity.raw_id), name, Coordinates(lat, lon),
            brand=_optional_text(raw, bindings.brand_field),
            address=_optional_text(raw, bindings.address_field), jurisdiction=jurisdiction)
        station_rows.append(StationCandidate(acquisition, r, identity, station, tuple(gaps)))
    for acquisition, r in products:
        code, gaps = r.code.value, []
        rule = product_map.get(code) if type(code) is str else None
        if decisions is not None and (code != "PDL" or not decisions.product_allowed):
            rule = None
            gaps.append(Gap.PRODUCT)
        name = rule.name if rule else _optional_text(r.raw, "name")
        if type(code) is not str:
            gaps.append(Gap.ID_TYPE)
        if (type(code), code) in product_duplicates:
            gaps.append(Gap.DUPLICATE)
        if name is None:
            gaps.append(Gap.PRODUCT)
        product = None if gaps else ProviderProduct(provider, NativeProductCode(code), name,
                                                    rule.canonical if rule else None)
        product_rows.append(ProductCandidate(acquisition, r, product, tuple(gaps)))
    resolved_stations = {r.identity.raw_id: r for r in station_rows if r.identity and r.station}
    resolved_products = {r.product.native_code: r.product for r in product_rows if r.product}
    # Duplicate price associations have no approved precedence, even if identical.
    keys = [(type(r.station_code.value), r.station_code.value, type(r.product_code.value), r.product_code.value)
            for r in batch.prices]
    duplicates = {key for key, n in Counter(keys).items() if n > 1}
    for r, key in zip(batch.prices, keys, strict=True):
        gaps = [Gap.CORE_EXACT_PRICE]
        station = resolved_stations.get(r.station_code.value) if type(r.station_code.value) is str else None
        identity = station.identity if station else None
        if decisions is not None:
            identity = price_decisions[r.source_index].identity
            if not bindings.legacy_namespace_exclusive:
                gaps.append(Gap.LEGACY_NAMESPACE)
        if identity is None or not bindings.association_evidence:
            gaps.append(Gap.ASSOCIATION)
        if key in duplicates:
            gaps.append(Gap.DUPLICATE)
        if r.jurisdiction.present and (type(r.jurisdiction.value) is not str or station is None or
            jurisdiction_map.get(r.jurisdiction.value) is None or
            jurisdiction_map[r.jurisdiction.value] != station.station.jurisdiction):
            gaps.append(Gap.JURISDICTION)
        code = r.product_code.value
        rule = product_map.get(code) if type(code) is str else None
        product = resolved_products.get(code) if type(code) is str else None
        if decisions is not None and (code != "PDL" or not decisions.product_allowed):
            rule = product = None
        if product is None and rule and (str, code) not in product_duplicates:
            product = ProviderProduct(provider, NativeProductCode(code), rule.name, rule.canonical)
        if product is None:
            gaps.append(Gap.PRODUCT)
        quantity = None
        if r.price_state is NativePriceState.NUMERIC and r.quantity.value >= 0:
            quantity = Decimal(r.quantity.value)  # int/Decimal only, never float/string
        else:
            gaps.append(Gap.QUANTITY)
        if (rule is None or rule.native_unit is None or rule.currency is None or
            rule.denominator is None or rule.multiplier_to_major_unit is None or
            r.unit.value != rule.native_unit or type(r.unit.value) is not str or
            (r.raw.field("currency").present and r.raw.field("currency").value != rule.currency)):
            gaps.append(Gap.ENCODING)
        stamp = None
        if bindings.time_evidence and bindings.temporal_class and type(r.source_timestamp.value) is str:
            try:
                parsed = datetime.fromisoformat(r.source_timestamp.value)
                if parsed.utcoffset() is not None:
                    stamp = parsed
            except ValueError:
                pass
        if stamp is None:
            gaps.append(Gap.TIME)
        if r.status.present or r.availability.present:
            gaps.append(Gap.AVAILABILITY)
        price_rows.append(ExactPriceCandidate(r, identity,
            product, quantity, rule, stamp, bindings.temporal_class if stamp else None,
            batch.acquisition.retrieval_finished_at, tuple(gaps)))
    # Count gated records once, not each issue. Native loss remains separate,
    # including unknown counts; the Core integer is only a conservative sentinel.
    gated = sum(r.station is None for r in station_rows) + sum(r.product is None for r in product_rows) + len(price_rows)
    losses = tuple(_loss(s.rejections) for s in sources)
    native_count = sum(x.count if x.count is not None else int(x.occurred) for x in losses)
    gap_counts = Counter(g for row in (*station_rows, *product_rows, *price_rows) for g in row.gaps)
    diagnostics = Diagnostics(Outcome.PARTIAL, _result(batch.acquisition, _combined_loss(losses)), None,
        tuple(s.acquisition.operation_evidence for s in sources), losses,
        LossEvidence(gated > 0, gated), tuple(sorted(gap_counts.items())))
    core = ProviderBatch(_scope(batch.acquisition), ProviderStatus(provider, True),
        tuple(r.station for r in station_rows if r.station), quarantined_count=gated + native_count)
    return AdaptedBatch(core, batch, reference, bindings, tuple(station_rows),
                        tuple(product_rows), tuple(price_rows), diagnostics, decisions)


def adapt_failure(failure: NativeFailure) -> AdaptedBatch:
    """Convert supplied typed failure evidence; never creates an empty success."""
    if type(failure) is not NativeFailure:
        raise TypeError("expected NativeFailure")
    kind = {
        NativeFailureCategory.AUTH: FailureKind.AUTH,
        NativeFailureCategory.RATE_LIMIT: FailureKind.RATE_LIMIT,
        NativeFailureCategory.COMMUNICATION: (FailureKind.TIMEOUT if failure.transport_cause == "timeout"
                                             else FailureKind.CONNECTION),
    }.get(failure.category, FailureKind.PROVIDER_ERROR)
    if failure.code is NativeFailureCode.NATIVE_VALIDATION_FAILED:
        kind = FailureKind.MALFORMED_DATA
    elif failure.code is NativeFailureCode.REDIRECT_REJECTED:
        kind = FailureKind.UNSUPPORTED_RESPONSE
    code = {FailureKind.AUTH: FailureCode.AUTHORIZATION, FailureKind.RATE_LIMIT: FailureCode.THROTTLED,
            FailureKind.TIMEOUT: FailureCode.TRANSPORT, FailureKind.CONNECTION: FailureCode.TRANSPORT,
            FailureKind.MALFORMED_DATA: FailureCode.MALFORMED_RESPONSE}.get(kind, FailureCode.OTHER)
    evidence = failure.acquisition.operation_evidence
    # Last received status may belong to OAuth before a data timeout. Only the
    # terminal handoff's response can be attributed to the terminal failure.
    status = evidence.attempts[-1].http_status if evidence.attempts else None
    if type(status) is not int or not 100 <= status <= 599:
        status = None
    delay = failure.retry_after_seconds
    safe_delay = delay if delay is not None and 0 <= delay <= 1e15 else None
    core_delay = int(delay) if delay is not None and delay.is_integer() else None
    loss = _loss(failure.rejections) if failure.rejections else LossEvidence()
    diagnostics = Diagnostics(Outcome.FAILURE, _result(failure.acquisition, loss),
        Failure(FailureCategory(failure.category.value.upper()), code, status,
                retry_after_seconds=safe_delay), (evidence,), (loss,), LossEvidence(), ())
    core = ProviderBatch(_scope(failure.acquisition), ProviderStatus(
        ProviderId(failure.acquisition.provider), False, kind, core_delay))
    return AdaptedBatch(core, failure, diagnostics=diagnostics)


class PublicationReason(StrEnum):
    PREPARATION_GATE = "preparation_gate_unresolved"
    ENCODING = "exact_encoding_evidence_missing"
    TIME = "time_meaning_unresolved"
    ZERO = "numeric_zero_semantics_unresolved"
    VALIDATION = "exact_conversion_or_validation_rejected"
    PRODUCT = "product_nature_unresolved_or_group"


@dataclass(frozen=True, slots=True)
class ExactPublication:
    core: ProviderBatch = field(repr=False)
    prepared: AdaptedBatch = field(repr=False)
    rejection_count: int
    samples: tuple[tuple[int, PublicationReason], ...]

    @property
    def canonical_loss(self):
        # Preparation includes every price's temporary exact-bridge gate. Report
        # the final admission stage separately; native rejection counts are not
        # reclassified as canonical loss or hidden in the Core guard integer.
        count = self.prepared.diagnostics.canonical_loss.count - len(self.prepared.prices) + self.rejection_count
        return LossEvidence(count > 0, count)

    def safe_summary(self):
        return {"stage": "exact_publication", "admitted_prices": len(self.core.prices),
            "price_rejections": self.rejection_count, "canonical_gated_records": self.canonical_loss.count,
            "native_loss_counts": tuple(x.count for x in self.prepared.diagnostics.native_losses),
            "complete": False,
            "session_handoffs": sum(e.total for e in self.prepared.diagnostics.handoffs),
            "physical_http_exchanges": None, "provider_quota_usage": None, "policy_enforced": False}


def publish_exact_candidates(prepared: AdaptedBatch) -> ExactPublication:
    """Opt-in offline publication; recheck original inputs, never clear evidence gates.

    Preparation's default Core subset stays unchanged. This separate result can
    enter the exact cache/query path; it establishes no complete geographic scope.
    """
    if type(prepared) is not AdaptedBatch or type(prepared.source) is not NativeBatch or prepared.bindings is None:
        raise ExactPriceError("Successful typed preparation required")
    prepared = adapt_batch(prepared.source, prepared.bindings, reference=prepared.reference)
    observations, rejected = [], []
    def source_field(raw):
        return SourceField(raw.present, raw.value)
    for row in prepared.prices:
        rule, b = row.encoding, prepared.bindings
        if set(row.gaps) - {Gap.CORE_EXACT_PRICE}:
            reason = PublicationReason.PREPARATION_GATE
        elif rule.denominator_quantity is None or not rule.encoding_id or not rule.encoding_version:
            reason = PublicationReason.ENCODING
        elif b.time_meaning is None or b.time_meaning is TimeMeaning.UNKNOWN:
            reason = PublicationReason.TIME
        elif rule.is_search_group is not False:
            reason = PublicationReason.PRODUCT
        elif row.quantity == 0 and not rule.numeric_zero_evidence:
            reason = PublicationReason.ZERO
        else:
            try:
                a = prepared.source.acquisition
                provenance = PriceProvenance(provider=a.provider, namespace=row.identity.namespace,
                    station_id=row.identity.raw_id, native_product=row.product.native_code,
                    source_amount=row.native.quantity.value, source_unit=source_field(row.native.unit),
                    source_currency=source_field(row.native.raw.field("currency")),
                    source_timestamp=source_field(row.native.source_timestamp),
                    source_timezone=source_field(row.native.raw.field("timezone")),
                    acquisition_id=a.operation_id, source_index=row.native.source_index,
                    encoding_id=rule.encoding_id, encoding_version=rule.encoding_version,
                    multiplier=rule.multiplier_to_major_unit,
                    encoding_basis=PriceBasis(rule.currency, rule.denominator_quantity, rule.denominator),
                    retrieval_started_at=a.retrieval_started_at, retrieval_finished_at=a.retrieval_finished_at,
                    source_instant=row.source_instant, time_meaning=b.time_meaning)
                observations.append(exact_observation(product=row.product, provenance=provenance,
                                                       temporal_class=row.temporal_class))
                continue
            except (ExactPriceError, TypeError, ValueError):
                reason = PublicationReason.VALIDATION
        rejected.append((row.native.source_index, reason))
    core = replace(prepared.core, prices=tuple(observations),
        quarantined_count=prepared.core.quarantined_count - len(prepared.prices) + len(rejected))
    return ExactPublication(core, prepared, len(rejected), tuple(rejected[:32]))

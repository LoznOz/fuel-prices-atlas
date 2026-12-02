"""Provider-neutral exact values. No native DTO, transport or HA dependency."""
from .timezones import _utc_instant, _same_instant
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal, DecimalException, InvalidOperation, localcontext
from enum import StrEnum


class ExactPriceError(ValueError):
    """Closed boundary error: never includes source values or exception text."""


def text(value, *, identifier=False):
    if type(value) is not str or not value.strip():
        raise ExactPriceError("Expected nonempty text")
    if identifier and (value != value.strip() or not value.isprintable()):
        raise ExactPriceError("Invalid binding identifier")


def aware(value, *, optional=False):
    if optional and value is None:
        return
    if type(value) is not datetime or value.utcoffset() is None:
        raise ExactPriceError("Expected aware timestamp")


def decimal(value, *, positive=False):
    if type(value) is not Decimal or not value.is_finite() or value < 0 or (positive and value == 0):
        raise ExactPriceError("Expected finite exact nonnegative quantity")


def multiply_exact(left: Decimal, right: Decimal) -> Decimal:
    """Multiply coefficients and add exponents without ambient Decimal arithmetic.

    Decimal(int) and Decimal(tuple) are exact constructors. No conversion through
    int text (and its digit limit), fixed precision, quantization or normalization.
    """
    decimal(left); decimal(right, positive=True)
    a, b = left.as_tuple(), right.as_tuple()
    def coefficient(digits):
        result = 0
        for digit in digits:
            result = result * 10 + digit
        return result
    try:
        digits = Decimal(coefficient(a.digits) * coefficient(b.digits)).as_tuple().digits
        with localcontext() as ctx:
            ctx.traps[InvalidOperation] = True
            result = Decimal((a.sign ^ b.sign, digits, a.exponent + b.exponent))
        if not result.is_finite():
            raise ExactPriceError("Exact conversion not representable")
        return result
    except (DecimalException, ValueError, OverflowError):
        raise ExactPriceError("Exact conversion not representable") from None


@dataclass(frozen=True, slots=True)
class SourceField:
    """Allowlisted source text; missing, explicit null and value stay distinct."""
    present: bool
    value: str | None = field(default=None, repr=False)

    def __post_init__(self):
        if type(self.present) is not bool or type(self.value) not in (str, type(None)):
            raise ExactPriceError("Invalid source field")
        if not self.present and self.value is not None:
            raise ExactPriceError("Absent field has a value")


@dataclass(frozen=True, slots=True)
class PriceBasis:
    currency: str
    denominator_quantity: Decimal
    denominator_unit: str

    def __post_init__(self):
        text(self.currency, identifier=True); text(self.denominator_unit, identifier=True)
        decimal(self.denominator_quantity, positive=True)

    @property
    def unit_label(self):
        # Text is presentation metadata only, never used as a comparison key.
        return f"{self.currency}/({self.denominator_quantity} {self.denominator_unit})"


class TimeMeaning(StrEnum):
    OBSERVED = "observed"
    PUBLISHED = "published"
    EFFECTIVE_FROM = "effective_from"
    EFFECTIVE_UNTIL = "effective_until"
    UNKNOWN = "unknown"
    SOURCE_CHANGED = "source_changed"


@dataclass(frozen=True, slots=True, kw_only=True)
class PriceProvenance:
    provider: str
    namespace: str
    station_id: str
    native_product: str
    source_amount: int | Decimal = field(repr=False)
    source_unit: SourceField = field(repr=False)
    source_currency: SourceField = field(repr=False)
    source_timestamp: SourceField = field(repr=False)
    acquisition_id: str = field(repr=False)
    source_index: int
    encoding_id: str
    encoding_version: str
    multiplier: Decimal = field(repr=False)
    encoding_basis: PriceBasis
    retrieval_started_at: datetime
    retrieval_finished_at: datetime
    source_instant: datetime | None
    time_meaning: TimeMeaning
    source_collection: str = "prices"
    source_timezone: SourceField = field(default=SourceField(False), repr=False)
    # Opt-in extension: never substitutes a present raw member for a missing one.
    declaration_receipt: object | None = field(default=None, repr=False)
    admission_receipt: object | None = field(default=None, repr=False)

    def __post_init__(self):
        for value in (self.provider, self.namespace, self.encoding_id, self.encoding_version):
            text(value, identifier=True)
        for value in (self.station_id, self.native_product, self.acquisition_id):
            text(value)
        if (type(self.source_index) is not int or self.source_index < 0 or
            type(self.source_collection) is not str or not self.source_collection or
            (self.declaration_receipt is None and self.source_collection != "prices")):
            raise ExactPriceError("Invalid source record reference")
        if type(self.encoding_basis) is not PriceBasis or type(self.time_meaning) is not TimeMeaning:
            raise ExactPriceError("Invalid typed provenance")
        self.encoding_basis.__post_init__()
        if type(self.source_amount) not in (int, Decimal):
            raise ExactPriceError("Native amount must be exact")
        decimal(Decimal(self.source_amount)); decimal(self.multiplier, positive=True)
        for value in (self.source_unit, self.source_currency, self.source_timestamp, self.source_timezone):
            if type(value) is not SourceField:
                raise ExactPriceError("Invalid source-field evidence")
            value.__post_init__()
        if self.declaration_receipt is None:
            if not self.source_unit.present or not self.source_unit.value:
                raise ExactPriceError("Native unit evidence required")
            text(self.source_unit.value)
        else:
            from .exact_declarations import ProviderDeclarationReceipt
            if type(self.declaration_receipt) is not ProviderDeclarationReceipt:
                raise ExactPriceError("Typed documentary receipt required")
            self.declaration_receipt.validate_provenance(self)
        if self.source_currency.present and self.source_currency.value != self.encoding_basis.currency:
            raise ExactPriceError("Currency evidence conflict")
        aware(self.retrieval_started_at); aware(self.retrieval_finished_at)
        aware(self.source_instant, optional=True)
        if _utc_instant(self.retrieval_started_at) > _utc_instant(self.retrieval_finished_at):
            raise ExactPriceError("Reversed retrieval interval")
        if self.source_instant is None:
            if self.time_meaning is not TimeMeaning.UNKNOWN:
                raise ExactPriceError("Missing source instant")
        elif (self.time_meaning is TimeMeaning.UNKNOWN or not self.source_timestamp.present
              or not self.source_timestamp.value):
            raise ExactPriceError("Missing source-time meaning")
        if self.admission_receipt is not None:
            from .exact_admission import ProviderAdmissionReceipt
            if type(self.admission_receipt) is not ProviderAdmissionReceipt:
                raise ExactPriceError('Typed admission receipt required')
            self.admission_receipt.validate_provenance(self)
        elif self.time_meaning is TimeMeaning.SOURCE_CHANGED:
            raise ExactPriceError('Source-change meaning requires versioned admission')


def validate_exact_observation(observation):
    """Validate cross-field consistency, including the exact normalized tuple."""
    from .models import CanonicalProduct, ProviderProduct, TemporalClass
    decimal(observation.price)
    basis, p = observation.basis, observation.provenance
    if type(basis) is not PriceBasis or type(p) is not PriceProvenance:
        raise ExactPriceError("Exact observation requires typed basis and provenance")
    basis.__post_init__(); p.__post_init__()
    if (type(observation.product) is not ProviderProduct or type(observation.product.is_search_group) is not bool
        or type(observation.product.native_name) is not str
        or (observation.product.canonical is not None and type(observation.product.canonical) is not CanonicalProduct)):
        raise ExactPriceError("Invalid exact product")
    # Equality alone admits mutable string wrappers into frozen canonical data.
    for value in (observation.provider, observation.product.provider):
        text(value, identifier=True)
    for value in (observation.station_id, observation.product.native_code, observation.unit):
        text(value)
    if (basis != p.encoding_basis or observation.provider != p.provider
        or observation.station_id != p.station_id or observation.product.provider != p.provider
        or observation.product.native_code != p.native_product or observation.unit != basis.unit_label):
        raise ExactPriceError("Inconsistent exact identity or basis")
    if multiply_exact(Decimal(p.source_amount), p.multiplier).as_tuple() != observation.price.as_tuple():
        raise ExactPriceError("Inconsistent normalized amount")
    aware(observation.retrieved_at)
    if not _same_instant(observation.retrieved_at, p.retrieval_finished_at):
        raise ExactPriceError("Retrieval evidence conflict")
    if type(observation.temporal_class) is not TemporalClass:
        raise ExactPriceError("Invalid temporal class")
    for name in ("observed_at", "published_at", "effective_from", "effective_until"):
        aware(getattr(observation, name), optional=True)
    if (observation.effective_from is not None and observation.effective_until is not None
        and _utc_instant(observation.effective_from) > _utc_instant(observation.effective_until)):
        raise ExactPriceError("Reversed effective interval")
    target = {TimeMeaning.OBSERVED: "observed_at", TimeMeaning.PUBLISHED: "published_at",
              TimeMeaning.EFFECTIVE_FROM: "effective_from", TimeMeaning.EFFECTIVE_UNTIL: "effective_until"}.get(p.time_meaning)
    if target and not _same_instant(getattr(observation, target), p.source_instant):
        raise ExactPriceError("Source-time evidence conflict")
    if p.declaration_receipt is not None:
        p.declaration_receipt.validate_observation(observation)
    if p.admission_receipt is not None:
        p.admission_receipt.validate_observation(observation)


def exact_observation(*, product, provenance: PriceProvenance, temporal_class):
    """Construct from evidenced typed source quantities, never recover a float."""
    from .models import PriceObservation
    if type(provenance) is not PriceProvenance:
        raise ExactPriceError("Typed provenance required")
    p = provenance
    times = {"observed_at": None, "published_at": None, "effective_from": None, "effective_until": None}
    target = {TimeMeaning.OBSERVED: "observed_at", TimeMeaning.PUBLISHED: "published_at",
              TimeMeaning.EFFECTIVE_FROM: "effective_from", TimeMeaning.EFFECTIVE_UNTIL: "effective_until"}.get(p.time_meaning)
    if target:
        times[target] = p.source_instant
    return PriceObservation(p.provider, p.station_id, product,
        multiply_exact(Decimal(p.source_amount), p.multiplier), p.encoding_basis.unit_label,
        temporal_class, p.retrieval_finished_at, **times, basis=p.encoding_basis, provenance=p)


def check_cache_compatibility(current, incoming):
    """The legacy key omits basis/namespace: reject collision before any mutation."""
    if current is None:
        return
    a, b = type(current.price) is Decimal, type(incoming.price) is Decimal
    if a or b:
        if not (a and b):
            raise ExactPriceError("Legacy and exact cache collision")
        validate_exact_observation(current); validate_exact_observation(incoming)
        if current.basis != incoming.basis or current.provenance.namespace != incoming.provenance.namespace:
            raise ExactPriceError("Exact cache identity or basis collision")

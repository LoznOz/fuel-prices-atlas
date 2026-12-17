"""Admission of coherent MyFuel NT current-price batches."""

from collections import Counter
from dataclasses import dataclass
from datetime import timedelta
from decimal import Decimal

from . import provider_snapshots as sources
from ._vendor.fuelpricesau.adapters import myfuel_nt as adapter
from ._vendor.fuelpricesau.models import Coordinates
from ._vendor.fuelpricesau._validation_context import generation

NAMESPACE = 'myfuel_nt.outlets.v1'
BATCH_SIZE = 10
MAX_OUTLETS = 500
MAX_AGE = timedelta(hours=30)
VALIDATION_REASONS = frozenset((
    'nt_reference_envelope', 'nt_reference_rejected', 'nt_fuel_mapping_conflict',
    'nt_price_envelope', 'nt_catalogue_after_price', 'nt_outlet_scope_conflict',
    'nt_price_shape_rejected', 'nt_price_payload_rejected', 'nt_cohort_incomplete',
    'nt_cohort_time_order', 'nt_cohort_without_usable_observations',
    'nt_price_outside_supported_range', 'nt_pending_cohort_invalid',
))
PRODUCTS = {
    'U91': ('Unleaded 91', 'u91'),
    'P95': ('Premium 95', 'p95'),
    'P98': ('Premium 98', 'p98'),
    'E10': ('Ethanol 94 (E10)', 'e10'),
    'E85': ('Ethanol 105 (E85)', 'e85'),
    'DL': ('Diesel', 'diesel'),
    'PD': ('Premium Diesel', 'premium_diesel'),
    'B20': ('Biodiesel 20', 'b20'),
    'LPG': ('LPG', 'lpg'),
}
SOURCE_URL = 'https://consumeraffairs.nt.gov.au/myfuel-nt'


@dataclass(frozen=True, slots=True)
class Cache:
    accepted: tuple = ()
    pending: tuple = ()
    pending_batch_total: int | None = None  # Derived from the verified catalogue, never persisted separately.


@dataclass(frozen=True, slots=True)
class Evidence:
    candidate: adapter.Candidate
    outlet: adapter.Entry
    brand: str


@dataclass(frozen=True, slots=True)
class Snapshot(sources.Snapshot):
    unavailable: tuple = ()


def reference(document):
    envelope = document.envelope
    if envelope.provider != 'NT' or envelope.operation != 'reference' or envelope.finished is None:
        raise ValueError('nt_reference_envelope')
    result = adapter.parse_reference(document.body, adapter.Acquisition(
        adapter.Operation.REFERENCE, 'reference-' + envelope.body_sha256,
        envelope.started, envelope.finished))
    if (not isinstance(result, adapter.Reference) or result.issues
            or not result.fuels or not 0 < len(result.outlets) <= MAX_OUTLETS):
        raise ValueError('nt_reference_rejected')
    for fuel in result.fuels:
        mapping = PRODUCTS.get(fuel.identifier.value)
        if mapping and fuel.raw.get('Description').value != mapping[0]:
            raise ValueError('nt_fuel_mapping_conflict')
    return result


def batches(catalogue):
    ids = sorted(outlet.identifier.value for outlet in catalogue.outlets)
    return tuple(tuple(ids[i:i + BATCH_SIZE]) for i in range(0, len(ids), BATCH_SIZE))


def normalize(quantity):
    # Live samples corroborate cents/L. Bound the accepted numeric form and
    # magnitude so a changed denomination cannot quietly enter ranking.
    if (type(quantity) is not Decimal or not quantity.is_finite()
            or not Decimal('20') <= quantity <= Decimal('800')
            or quantity.as_tuple().exponent < -6):
        raise ValueError('nt_price_outside_supported_range')
    return quantity.scaleb(-2)


def prepare(document, catalogue, ids):
    envelope = document.envelope
    if envelope.provider != 'NT' or envelope.operation != 'prices' or envelope.finished is None:
        raise ValueError('nt_price_envelope')
    if envelope.started < catalogue.acquisition.retrieval_finished_at:
        raise ValueError('nt_catalogue_after_price')
    acquisition = adapter.Acquisition(adapter.Operation.OUTLETS, 'prices-' + envelope.body_sha256,
                                      envelope.started, envelope.finished, requested_outlets=ids)
    # Exact selector membership also checks empty outlets, which carry no
    # candidate rows. Missing or extra outlets cannot replace a good snapshot.
    try:
        outlets = adapter.outlet_identifiers(document.body)
        if len(outlets) != len(ids) or set(outlets) != set(ids):
            raise ValueError('nt_outlet_scope_conflict')
    except (AttributeError, TypeError, UnicodeError, RecursionError, ArithmeticError):
        raise ValueError('nt_price_shape_rejected') from None
    result = adapter.prepare_prices(document.body, catalogue, acquisition)
    if result.failure is not None or any(issue.fuel_index is None for issue in result.issues):
        raise ValueError('nt_price_payload_rejected')
    return result


@generation
def build(documents):
    first, *prices = documents
    catalogue = reference(first)
    selections = batches(catalogue)
    if len(selections) != len(prices):
        raise ValueError('nt_cohort_incomplete')
    brands = {entry.identifier.value: entry.raw.get('BrandName').value for entry in catalogue.brands}
    rows, unavailable, rejected = [], [], Counter()
    last = first.envelope.finished
    for document, ids in zip(prices, selections, strict=True):
        if document.envelope.started is None or document.envelope.started < last:
            raise ValueError('nt_cohort_time_order')
        prepared = prepare(document, catalogue, ids)
        last = document.envelope.finished
        for c in prepared.candidates:
            code = c.fuel_code.value
            mapping = PRODUCTS.get(code) if type(code) is str else None
            if not c.accepted or mapping is None:
                rejected['invalid_record' if not c.accepted else 'unmapped_product'] += 1
                continue
            canonical = mapping[1]
            sid = c.outlet_id.value
            if c.availability.value is False:
                unavailable.append(((NAMESPACE, sid, canonical), last))
                continue
            try:
                price = normalize(c.quantity)
            except ValueError:
                rejected['ineligible_price'] += 1
                continue
            outlet = catalogue.outlets[c.receipt.reference_outlet_index]
            raw = outlet.raw
            brand = brands[raw.get('FuelBrandIdentifier').value]
            address = ', '.join(filter(None, (raw.get('Address').value.strip(),
                (' '.join(filter(None, (raw.get('Suburb').value.strip(), 'NT', raw.get('Postcode').value)))))))
            rows.append(sources.Row(
                'NT', NAMESPACE, sid, raw.get('OutletName').value.strip(), address,
                Coordinates(float(raw.get('Latitude').value), float(raw.get('Longitude').value)),
                code, canonical, price, c.raw_fuel.get('Price').value, None,
                None, document.envelope, 'provider_current', original=Evidence(c, outlet, brand),
                suburb=raw.get('Suburb').value.strip() or None,basis=sources.AU_BASIS))
    if not rows and not unavailable:
        raise ValueError('nt_cohort_without_usable_observations')
    return Snapshot('NT', tuple(documents), tuple(rows), tuple(sorted(rejected.items())),
                    'MyFuel NT catalogue and outlet selections. Territory completeness is unverified.',
                    'myfuel-nt.current.v1', unavailable=tuple(unavailable))


@generation
def restore(value):
    snapshot = build(value.accepted) if value.accepted else None
    batch_total = None
    if value.pending:
        catalogue = reference(value.pending[0])
        selections = batches(catalogue)
        batch_total = len(selections)
        if len(value.pending) > batch_total:
            raise ValueError('nt_pending_cohort_invalid')
        previous = value.pending[0].envelope.finished
        for document, ids in zip(value.pending[1:], selections):
            if document.envelope.started is None or document.envelope.started < previous:
                raise ValueError('nt_cohort_time_order')
            prepare(document, catalogue, ids)
            previous = document.envelope.finished
    return Cache(value.accepted, value.pending, batch_total), snapshot

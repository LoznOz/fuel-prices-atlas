"""Opt-in VIC partial-snapshot publication; no acquisition or ranking.

Reference-content namespace remains explicit. A new reference generation needs a
new isolated repository; no durable/global ID migration is asserted. Physical
jurisdiction stays unknown, independently of documented Victorian service scope.
"""
from ..coordinate_representation import equivalent
from ..timezones import _elapsed
from collections import Counter
from dataclasses import dataclass,field
from enum import StrEnum
from datetime import datetime
from decimal import Decimal
from . import servo_saver_vic as vic
from .servo_saver_vic_exact import prepare_documented_basis
from ._offline_json import Object
from ..exact_admission import (ProviderAdmissionReceipt,ADMISSION_ID,NAMESPACE_POLICY,GEOGRAPHY_POLICY,
    TIME_POLICY,MIN_DELAY,coordinates)
from ..exact_prices import (ExactPriceError,PriceProvenance,PriceBasis,SourceField,TimeMeaning,exact_observation,text)
from ..models import Station,Coordinates,TemporalClass
from ..core_contract import ProviderBatch,ProviderStatus
from ..contract_review import AuthoritativeScope

class AcquisitionKind(StrEnum):
    UNKNOWN='unknown'
    OPERATOR_ENVELOPE='operator_envelope'
    SYNTHETIC_TEST='synthetic_test'

class NamespaceMode(StrEnum):
    ISOLATED_REFERENCE_GENERATION=NAMESPACE_POLICY

def _coordinates(raw):
    loc=raw.get('location').value if type(raw) is Object else None
    return (loc.get('latitude').value,loc.get('longitude').value) if type(loc) is Object else None

@dataclass(frozen=True,slots=True)
class CatalogueDecision:
    index:int
    station:Station|None=field(repr=False)
    source_coordinates:tuple|None=field(repr=False)
    rejection_codes:tuple[str,...]

@dataclass(frozen=True,slots=True)
class AdmissionDecision:
    record_path:tuple[int,int]
    catalogue_coordinates:tuple|None=field(repr=False)
    price_coordinates:tuple|None=field(repr=False)
    receipt:ProviderAdmissionReceipt|None=field(repr=False)
    rejection_codes:tuple[str,...]

@dataclass(frozen=True,slots=True)
class VicPublication:
    prepared:vic.Prepared=field(repr=False)
    core:ProviderBatch=field(repr=False)
    catalogue:tuple[CatalogueDecision,...]=field(repr=False)
    decisions:tuple[AdmissionDecision,...]=field(repr=False)
    acquisition_kind:AcquisitionKind
    def safe_summary(self):
        return {'binding_id':ADMISSION_ID,'version':1,'source_candidates':len(self.decisions),
            'catalogue_admitted':len(self.core.stations),'canonical_prices':len(self.core.prices),
            'priced_rejected':sum(bool(d.rejection_codes) for d in self.decisions),
            'gate_counts':dict(Counter(k for d in self.decisions for k in d.rejection_codes)),
            'namespace_policy':NAMESPACE_POLICY,'geography_policy':GEOGRAPHY_POLICY,'source_service_scope':'VIC',
            'physical_jurisdiction':None,'time_policy':TIME_POLICY,'temporal_class':'delayed',
            'availability':'reported available in delayed snapshot; no present stock or closure claim',
            'acquisition_kind':self.acquisition_kind.value,'complete':False,'provider_requests':0}

def publish_vic(prepared:vic.Prepared,*,namespace_mode:NamespaceMode,
                acquisition_kind:AcquisitionKind,acquisition_evidence:str|None,
                metadata_floor=None)->VicPublication:
    """Caller-owned acquisition evidence must be genuine, or labelled synthetic.

    Unknown archived intervals remain blocked. This function never fills them.
    Freshness is evaluated later by the shared query's explicit age policy.
    """
    if type(namespace_mode) is not NamespaceMode or type(acquisition_kind) is not AcquisitionKind:
        raise ExactPriceError('Explicit typed VIC namespace and acquisition decisions required')
    if acquisition_kind is AcquisitionKind.UNKNOWN:
        if acquisition_evidence is not None:raise ExactPriceError('Unknown acquisition cannot claim an envelope')
    else:text(acquisition_evidence,identifier=True)
    basis=prepare_documented_basis(prepared)
    source=prepared.source;refs=prepared.references;stations=refs[0]
    brands={r.raw.get('id').value:r.raw.get('name').value for r in refs[2].rows if r.accepted} if len(refs)==3 else {}
    selected = {}
    for parent in source.rows:
        raw = parent.raw.get('fuelStation').value
        if parent.accepted and type(raw) is Object:
            selected[raw.get('id').value] = parent
    catalogue=[];station_map={}
    for row in stations.rows:
        raw=row.raw;coord=_coordinates(raw);errors=[i.code for i in row.issues];station=None
        if not coordinates(coord):errors.append('catalogue_coordinates_missing_or_invalid')
        if not errors:
            parent = selected.get(raw.get('id').value)
            choice = vic.station_metadata(parent, row, source, stations) if parent is not None else None
            display = choice[0] if choice is not None else raw
            # Only geographic values enter float-based Core geometry. Original
            # int/Decimal tuples stay in decisions/receipts and original bytes.
            station=Station(vic.PROVIDER,raw.get('id').value,display.get('name').value,
                Coordinates(*(float(v) for v in coord)),brand=brands.get(display.get('brandId').value),
                address=raw.get('address').value,jurisdiction=None,timezone=None)
            station_map[station.native_id]=station
        catalogue.append(CatalogueDecision(row.index,station,coord,tuple(dict.fromkeys(errors))))
    decisions=[];observations=[];acq=source.acquisition
    for c,b in zip(prepared.candidates,basis.decisions,strict=True):
        errors=list(b.rejection_codes);r=b.receipt
        prior = (metadata_floor or {}).get(c.embedded_station.get('id').value)
        parent = selected.get(c.embedded_station.get('id').value)
        choice = vic.station_metadata(parent, c.reference_station, source, stations) if parent is not None and c.reference_station is not None else None
        if prior is not None and choice is not None:
            raw, changed_at, _, _ = choice
            location = raw.get('location').value
            if (vic.metadata_text(raw.get('address').value) != vic.metadata_text(prior['address'])
                    or not equivalent(tuple(location.get(key).value for key in ('latitude','longitude')),
                                      tuple(Decimal(prior[key]) for key in ('latitude','longitude')))):
                errors.append('station_identity_continuity_conflict')
            different = (vic.metadata_text(raw.get('name').value) != vic.metadata_text(prior['current_name'])
                         or raw.get('brandId').value != prior['current_brand_id'])
            if different and changed_at <= datetime.fromisoformat(prior['changed_at']):
                errors.append('station_metadata_regression')
            if (raw.get('brandId').value == prior['current_brand_id']
                    and vic.metadata_text(brands.get(raw.get('brandId').value)) != vic.metadata_text(prior['current_brand'])
                    and (refs[2].acquisition.retrieval_finished_at is None
                         or refs[2].acquisition.retrieval_finished_at <= datetime.fromisoformat(prior['brand_acquired_at']))):
                errors.append('station_metadata_regression')
        original=_coordinates(c.reference_station.raw) if c.reference_station is not None else None
        embedded=_coordinates(c.embedded_station)
        if not coordinates(original) or not coordinates(embedded):errors.append('price_coordinates_missing_or_invalid')
        elif not equivalent(original,embedded):errors.append('coordinate_discrepancy')
        for gate in ('station_metadata_conflict','brand_reference_not_supplied','numeric_zero_meaning_unapproved'):
            if gate in c.gates:errors.append(gate)
        if c.availability.value is not True:errors.append('not_reported_available')
        if acq.retrieval_started_at is None:errors.append('original_acquisition_interval_missing')
        if acquisition_kind is AcquisitionKind.UNKNOWN:errors.append('acquisition_evidence_unknown')
        if c.source_instant is None:errors.append('source_change_time_missing')
        elif acq.retrieval_started_at is not None and _elapsed(acq.retrieval_started_at,c.source_instant)<MIN_DELAY:
            errors.append('minimum_delayed_age_not_demonstrated')
        receipt=None
        if not errors and r is not None:
            station=station_map.get(r.station_id)
            if station is None:errors.append('canonical_catalogue_station_missing')
            else:
                receipt=ProviderAdmissionReceipt.issue(version=2,binding_id=ADMISSION_ID,authority_sha256=vic.SPEC_SHA256,
                    basis_receipt_sha256=r.receipt_sha256,namespace_policy=NAMESPACE_POLICY,geography_policy=GEOGRAPHY_POLICY,
                    time_policy=TIME_POLICY,source_service_scope='VIC',physical_jurisdiction=None,
                    catalogue_coordinates=original,price_coordinates=embedded,station_name=station.name,brand=station.brand,
                    address=station.address,source_changed_at=c.source_instant,availability_meaning='reported-available-in-delayed-snapshot',
                    acquisition_kind=acquisition_kind.value,acquisition_evidence=acquisition_evidence)
                p=PriceProvenance(provider=r.provider,namespace=r.namespace,station_id=r.station_id,native_product=r.native_product,
                    source_amount=r.source_amount,source_unit=SourceField(False),source_currency=SourceField(False),
                    source_timestamp=SourceField(True,r.source_timestamp),acquisition_id=r.acquisition_id,
                    source_index=r.record_path[0],source_collection='fuelPriceDetails',encoding_id=r.binding_id,encoding_version=r.binding_version,
                    multiplier=r.multiplier,encoding_basis=PriceBasis(r.currency,r.denominator_quantity,r.denominator_unit),
                    retrieval_started_at=r.retrieval_started_at,retrieval_finished_at=r.retrieval_finished_at,
                    source_instant=c.source_instant,time_meaning=TimeMeaning.SOURCE_CHANGED,
                    declaration_receipt=r,admission_receipt=receipt)
                o=exact_observation(product=c.product,provenance=p,temporal_class=TemporalClass.DELAYED)
                receipt.validate_station(station,p);observations.append(o)
        decisions.append(AdmissionDecision(b.record_path,original,embedded,receipt,tuple(dict.fromkeys(errors))))
    core=ProviderBatch(AuthoritativeScope(vic.PROVIDER,'','prices',complete=False),ProviderStatus(vic.PROVIDER,True),
        stations=tuple(d.station for d in catalogue if d.station is not None),prices=tuple(observations),
        quarantined_count=sum(bool(d.rejection_codes) for d in decisions))
    return VicPublication(prepared,core,tuple(catalogue),tuple(decisions),acquisition_kind)

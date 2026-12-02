"""Versioned partial-snapshot admission and explicit delayed cache eligibility.

No clock, transport, jurisdiction inference, price arithmetic or ranking engine.
Physical jurisdiction is unknown; coordinates support geometric queries in a
non-authoritative scope. Snapshot namespace generations must never be merged.
"""
from .coordinate_representation import equivalent, valid_point, POLICY as COORDINATE_POLICY
from .timezones import _elapsed, _same_instant
from dataclasses import dataclass,field,fields
from datetime import datetime,timedelta
from decimal import Decimal
from .exact_prices import ExactPriceError,aware,text,TimeMeaning
from .exact_declarations import VIC_AUTHORITY_SHA256,_digest,_hash
from ._validation_context import receipt_digest

ADMISSION_ID='servo-saver-vic.partial-snapshot-admission'
NAMESPACE_POLICY='isolated-reference-generation-v1'
LEGACY_GEOGRAPHY_POLICY='exact-catalogue-price-agreement-v1; physical jurisdiction unknown'
GEOGRAPHY_POLICY=COORDINATE_POLICY+'; physical jurisdiction unknown'
TIME_POLICY='per-price-updatedAt-source-change-v1'
MIN_DELAY=timedelta(hours=24)

def coordinates(values):
    return valid_point(values)

@dataclass(frozen=True,slots=True,kw_only=True)
class ProviderAdmissionReceipt:
    receipt_sha256:str
    version:int
    binding_id:str
    authority_sha256:str
    basis_receipt_sha256:str
    namespace_policy:str
    geography_policy:str
    time_policy:str
    source_service_scope:str
    physical_jurisdiction:None
    catalogue_coordinates:tuple[int|Decimal,int|Decimal]=field(repr=False)
    price_coordinates:tuple[int|Decimal,int|Decimal]=field(repr=False)
    station_name:str=field(repr=False)
    brand:str|None=field(repr=False)
    address:str=field(repr=False)
    source_changed_at:datetime
    availability_meaning:str
    acquisition_kind:str
    acquisition_evidence:str=field(repr=False)

    @classmethod
    def issue(cls,**values):return cls(receipt_sha256=_digest(values),**values)
    def __post_init__(self):self.validate()
    def validate(self):
        fixed={'binding_id':ADMISSION_ID,'authority_sha256':VIC_AUTHORITY_SHA256,'namespace_policy':NAMESPACE_POLICY,
            'geography_policy':LEGACY_GEOGRAPHY_POLICY if self.version==1 else GEOGRAPHY_POLICY,'time_policy':TIME_POLICY,'source_service_scope':'VIC',
            'availability_meaning':'reported-available-in-delayed-snapshot'}
        if type(self.version) is not int or self.version not in (1,2) or any(type(getattr(self,k)) is not str or getattr(self,k)!=v for k,v in fixed.items()):
            raise ExactPriceError('Unsupported admission policy')
        if not _hash(self.basis_receipt_sha256) or self.physical_jurisdiction is not None:
            raise ExactPriceError('Invalid admission identity or jurisdiction claim')
        geometry_ok = (coordinates(self.catalogue_coordinates) and coordinates(self.price_coordinates)
                       and self.catalogue_coordinates==self.price_coordinates if self.version==1
                       else equivalent(self.catalogue_coordinates,self.price_coordinates))
        if not geometry_ok:
            raise ExactPriceError('Conflicting or missing admission geometry')
        text(self.station_name)
        if type(self.address) is not str or type(self.brand) not in (str,type(None)):
            raise ExactPriceError('Invalid admitted station metadata')
        if type(self.acquisition_kind) is not str or self.acquisition_kind not in ('operator_envelope','synthetic_test'):
            raise ExactPriceError('Acquisition evidence required')
        text(self.acquisition_evidence,identifier=True)
        aware(self.source_changed_at)
        if not _hash(self.receipt_sha256) or self.receipt_sha256!=receipt_digest(self,{f.name:getattr(self,f.name) for f in fields(ProviderAdmissionReceipt) if f.name!='receipt_sha256'},_digest):
            raise ExactPriceError('Admission receipt integrity conflict')

    def validate_provenance(self,p):
        from .exact_declarations import ProviderDeclarationReceipt
        self.validate();r=p.declaration_receipt
        if type(r) is not ProviderDeclarationReceipt:raise ExactPriceError('Documented basis receipt required')
        r.validate_provenance(p)
        try:source_time=datetime.fromisoformat(r.source_timestamp)
        except (TypeError,ValueError):raise ExactPriceError('Invalid source change timestamp') from None
        if (r.provider!='servo_saver_vic' or r.receipt_sha256!=self.basis_receipt_sha256
            or p.time_meaning is not TimeMeaning.SOURCE_CHANGED or not _same_instant(p.source_instant,self.source_changed_at)
            or not _same_instant(source_time,self.source_changed_at) or _elapsed(p.retrieval_started_at,self.source_changed_at)<MIN_DELAY):
            raise ExactPriceError('Source change, delay or admission provenance conflict')

    def validate_observation(self,o):
        self.validate_provenance(o.provenance)
        if any(getattr(o,n) is not None for n in ('observed_at','published_at','effective_from','effective_until')):
            raise ExactPriceError('Source change must not become observation, publication or effect time')

    def validate_station(self,station,p):
        from .models import Station,Coordinates
        self.validate_provenance(p)
        if (type(station) is not Station or type(station.location) is not Coordinates
            or type(station.provider) is not str or type(station.native_id) is not str
            or station.provider!=p.provider or station.native_id!=p.station_id
            or type(station.name) is not str or station.name!=self.station_name
            or type(station.brand) not in (str,type(None)) or station.brand!=self.brand
            or type(station.address) is not str or station.address!=self.address
            or station.jurisdiction is not None or station.timezone is not None or station.distance_km is not None
            or any(type(v) not in (float,int) for v in (station.location.latitude,station.location.longitude))
            or (station.location.latitude,station.location.longitude)!=tuple(float(v) for v in self.catalogue_coordinates)):
            raise ExactPriceError('Admitted station or geographic provenance conflict')

@dataclass(frozen=True,slots=True,kw_only=True)
class DelayedEligibilityPolicy:
    """Application cache-age limits, never provider guarantees or source age.

    An explicit opt-in selects DELAYED only. No mixed current/delayed comparison.
    Fresh includes fresh_for; expired is strictly beyond expire_after.
    """
    as_of:datetime
    fresh_for:timedelta
    expire_after:timedelta
    providers:tuple[str,...]
    policy_id:str=field(default='fpa.exact.delayed-acquisition-age.v1',init=False)
    def __post_init__(self):self.validate()
    def validate(self):
        aware(self.as_of)
        if type(self.policy_id) is not str or self.policy_id!='fpa.exact.delayed-acquisition-age.v1':raise ExactPriceError('Unsupported delayed policy')
        if (type(self.fresh_for) is not timedelta or type(self.expire_after) is not timedelta
            or not timedelta(0)<=self.fresh_for<=self.expire_after or self.expire_after<=timedelta(0)):
            raise ExactPriceError('Explicit ordered delayed cache limits required')
        if type(self.providers) is not tuple or not self.providers or any(type(v) is not str for v in self.providers):
            raise ExactPriceError('Explicit delayed provider selection required')
        for v in self.providers:text(v,identifier=True)
        if len(set(self.providers))!=len(self.providers):raise ExactPriceError('Duplicate delayed provider selection')
    def assess(self,o,station):
        from .models import TemporalClass
        from .fixtures import FreshnessState
        self.validate();r=o.provenance.admission_receipt
        if type(r) is not ProviderAdmissionReceipt or o.provider not in self.providers or o.temporal_class is not TemporalClass.DELAYED:
            raise ExactPriceError('Delayed admission receipt or provider required')
        r.validate_observation(o);r.validate_station(station,o.provenance)
        age=_elapsed(self.as_of,o.retrieved_at)
        if age<timedelta(0):raise ExactPriceError('Acquisition after delayed query time')
        if age>self.expire_after:return FreshnessState.EXPIRED
        return FreshnessState.FRESH if age<=self.fresh_for else FreshnessState.STALE

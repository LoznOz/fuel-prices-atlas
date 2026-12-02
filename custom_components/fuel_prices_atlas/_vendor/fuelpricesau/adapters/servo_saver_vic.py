"""Servo Saver v1.0 offline preparation, with captured-shape profile v1.

No transport, clock, credentials, ranking, geometry engine or canonical prices.
Provider-declared basis is distinct from unit metadata actually in a response.
"""
from ..coordinate_representation import equivalent
from ..timezones import _utc_instant
from collections import Counter
from dataclasses import dataclass,field
from datetime import datetime
from decimal import Decimal,InvalidOperation
from enum import StrEnum
import hashlib,re,unicodedata

from ._offline_json import Object,Array,Field,parse,same
from .._validation_context import parsed as _parsed, prepared as _prepared
from ..contract_review import AuthoritativeScope,FailureKind
from ..core_contract import ProviderBatch,ProviderStatus
from ..exact_prices import PriceBasis,multiply_exact
from ..models import CanonicalProduct,NativeStationId,NativeStationNamespace,ProviderId,ProviderProduct,TemporalClass
from ..observability import ResultEvidence,ScopeKind,ResultKind,Exhaustion,LossEvidence,Failure as CommonFailure,FailureCategory,FailureCode
from ..provider_profiles import SERVO_SAVER,PROVIDER_DATA_POLICIES

PROVIDER='servo_saver_vic'
BINDING_ID='servo-saver-vic.documented-and-captured'
VERSION='1'
SPEC_SHA256='ca35f38308ec6bf6432fe356b3c915993cb14f10c84e96ed246d7a95feb0c110'
SPEC_VERSION='1.0; 7 October 2025'
SPEC_SCOPE='Fair Fuel Open Data API: sections 7.4.2/7.4.5 pp12-17; 7.5 pp17-21; 7.6 pp22-24; 7.7.6 p27'
STATIONS_CAPTURE='de4031fdcfa439ca6127e58799a85f801281262723e20043c9d4c42443ab1179'
PRICES_CAPTURE='d88a9e3c0489e23197e5e9f7d5d720ab0699d79f3a002497bd5e89e167d227cf'
POLICY=PROVIDER_DATA_POLICIES[SERVO_SAVER]
TIME=re.compile(r'[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]{1,6})?(?:Z|[+-][0-9]{2}:[0-9]{2})\Z',re.ASCII)
MAPPINGS=(('U91','Unleaded 91',CanonicalProduct.U91),('P95','Premium Unleaded 95',CanonicalProduct.P95),
    ('P98','Premium Unleaded 98',CanonicalProduct.P98),('DSL','Diesel',CanonicalProduct.DIESEL),
    ('PDSL','Premium Diesel',CanonicalProduct.PREMIUM_DIESEL),('E10','Ethanol 10',CanonicalProduct.E10),
    ('E85','Ethanol 85',CanonicalProduct.E85),('B20','Biodiesel 20',CanonicalProduct.B20),
    ('LPG','Liquefied Petroleum Gas',CanonicalProduct.LPG),('LNG','Liquefied Natural Gas',CanonicalProduct.LNG),
    ('CNG','Compressed Natural Gas',CanonicalProduct.CNG))

class Operation(StrEnum):
    BRANDS='brands'
    TYPES='fuelTypes'
    STATIONS='fuelStations'
    PRICES='fuelPriceDetails'

class ErrorCode(StrEnum):
    BODY='invalid_body'
    SHAPE='unsupported_response_shape'
    PROVENANCE='source_provenance_conflict'
    PROVIDER='provider_error_response'
    AUTH='authentication_failure'
    RATE='rate_limited'
    TIMEOUT='timeout'
    CONNECTION='connection_failure'

def _text(v,limit=None):
    # Unicode space separators are valid display text (NBSP is captured).
    # Controls/format/surrogate/line separators remain disallowed; no rewriting.
    return type(v) is str and bool(v.strip()) and (limit is None or len(v)<=limit) and not any(
        unicodedata.category(c).startswith('C') or unicodedata.category(c) in ('Zl','Zp') for c in v)
def _id(v):return _text(v,50) and v==v.strip() and v.isascii()
def _aware(v):return type(v) is datetime and v.utcoffset() is not None
def _stamp(v):
    if type(v) is not str or TIME.fullmatch(v) is None:return None
    try:return datetime.fromisoformat(v)
    except ValueError:return None


def metadata_text(value):
    """Compare display text without converting native provider identities."""
    return ' '.join(unicodedata.normalize('NFKC', value or '').casefold().split())


def station_metadata(parent, station, source, catalogue):
    """Select original metadata under the owner-approved continuity policy.

    Record updatedAt is a record-change time, not a physical rebranding date.
    Neither input is rewritten. Equal-time contradictory metadata is unresolved.
    """
    if not parent.accepted or not station.accepted:
        return None
    embedded = parent.raw.get('fuelStation').value
    reference = station.raw
    location = reference.get('location').value
    embedded_location = embedded.get('location').value
    if (embedded.get('id').value != reference.get('id').value
            or not metadata_text(reference.get('address').value)
            or metadata_text(embedded.get('address').value) != metadata_text(reference.get('address').value)
            or type(location) is not Object or type(embedded_location) is not Object
            or not equivalent(tuple(location.get(k).value for k in ('latitude','longitude')),
                              tuple(embedded_location.get(k).value for k in ('latitude','longitude')))):
        return None
    if type(location) is not Object or any(location.get(k).value is None for k in ('latitude', 'longitude')):
        return None
    price_at = _stamp(parent.raw.get('updatedAt').value)
    reference_at = _stamp(reference.get('updatedAt').value)
    price_end = source.acquisition.retrieval_finished_at
    reference_end = catalogue.acquisition.retrieval_finished_at
    if (price_at is None or reference_at is None or price_end is None or reference_end is None
            or _utc_instant(price_at) > _utc_instant(price_end)
            or _utc_instant(reference_at) > _utc_instant(reference_end)):
        return None
    different = (metadata_text(embedded.get('name').value) != metadata_text(reference.get('name').value)
                 or embedded.get('brandId').value != reference.get('brandId').value)
    if _utc_instant(price_at) == _utc_instant(reference_at) and different:
        return None
    if _utc_instant(price_at) > _utc_instant(reference_at):
        # A later provider change cannot be established by an older acquisition.
        if _utc_instant(price_end) < _utc_instant(reference_end):
            return None
        return embedded, price_at, source.sha256, parent.index
    return reference, reference_at, catalogue.sha256, station.index

@dataclass(frozen=True,slots=True)
class Acquisition:
    operation:Operation
    acquisition_id:str=field(repr=False)
    retrieval_started_at:datetime|None=None
    retrieval_finished_at:datetime|None=None
    provider:str=field(default=PROVIDER,init=False)
    def __post_init__(self):self.validate()
    def validate(self):
        if type(self.operation) is not Operation or type(self.provider) is not str or self.provider!=PROVIDER or not _id(self.acquisition_id):
            raise ValueError('Invalid Victorian acquisition')
        a,b=self.retrieval_started_at,self.retrieval_finished_at
        if (a is None)!=(b is None) or (a is not None and (not _aware(a) or not _aware(b) or _utc_instant(a)>_utc_instant(b))):
            raise ValueError('Invalid Victorian acquisition interval')

@dataclass(frozen=True,slots=True)
class Issue:
    index:int
    code:str
    fuel_index:int|None=None

@dataclass(frozen=True,slots=True)
class Row:
    index:int
    raw:Object=field(repr=False)
    issues:tuple[Issue,...]=()
    @property
    def accepted(self):return not self.issues

@dataclass(frozen=True,slots=True)
class Document:
    body:bytes=field(repr=False)
    acquisition:Acquisition=field(repr=False)
    sha256:str
    raw:Object=field(repr=False)
    rows:tuple[Row,...]=field(repr=False)
    def safe_summary(self):return {'operation':self.acquisition.operation.value,'rows':len(self.rows),
        'accepted':sum(r.accepted for r in self.rows),'rejected':sum(not r.accepted for r in self.rows),
        'issues':dict(Counter(i.code for r in self.rows for i in r.issues))}

@dataclass(frozen=True,slots=True)
class BasisDeclaration:
    """Documented interpretation only; never pretends a raw unit was emitted."""
    binding_id:str=field(default='servo-saver-vic.aud-cents-per-litre',init=False)
    version:str=field(default='1',init=False)
    provider:str=field(default=PROVIDER,init=False)
    scope:str=field(default='fuelPriceDetails[].fuelPrices[].price; specification 7.4.5 p16',init=False)
    spec_sha256:str=field(default=SPEC_SHA256,init=False)
    basis:PriceBasis=field(default=PriceBasis('AUD',Decimal('1'),'L'),init=False)
    multiplier:Decimal=field(default=Decimal('0.01'),init=False)

BASIS=BasisDeclaration()

@dataclass(frozen=True,slots=True)
class Receipt:
    source_sha256:str
    sources:tuple[Document,...]=field(repr=False)
    index:int
    fuel_index:int
    station_index:int|None
    product_index:int|None
    binding_id:str=field(default=BINDING_ID,init=False)
    version:str=field(default=VERSION,init=False)
    spec_sha256:str=field(default=SPEC_SHA256,init=False)
    spec_version:str=field(default=SPEC_VERSION,init=False)
    evidence_scope:str=field(default=SPEC_SCOPE,init=False)
    confidence:str=field(default='verified documentary contract and retained captured-shape profile; canonical admission withheld',init=False)
    opening_hours_evidence:tuple[str,...]=field(default=(STATIONS_CAPTURE,PRICES_CAPTURE),init=False)
    limitations:tuple[str,...]=field(default=(
        'Supplied station-catalogue content namespace only; no lifetime uniqueness or legacy key exclusivity.',
        'Published API is provider-delayed, not current pump-price or consumer-app parity.',
        'openingHours is retained opaque capture evidence, not trading-hours/closure interpretation.',
        'Documented basis does not make absent response unit/currency metadata present; no canonical price admission.'),init=False,repr=False)
    def __post_init__(self):
        if type(self.source_sha256) is not str or re.fullmatch('[0-9a-f]{64}',self.source_sha256) is None:raise ValueError('Invalid source hash')
        if type(self.sources) is not tuple or any(type(d) is not Document for d in self.sources):raise TypeError('Immutable source receipts required')
        if len(self.sources) not in (3,4) or self.sources[0].sha256!=self.source_sha256 or tuple(d.acquisition.operation for d in self.sources)!=(Operation.PRICES,Operation.STATIONS,Operation.TYPES)+((Operation.BRANDS,) if len(self.sources)==4 else ()):
            raise ValueError('Receipt source domain conflict')
        for v in (self.index,self.fuel_index):
            if type(v) is not int or v<0:raise ValueError('Invalid required source index')
        for v in (self.station_index,self.product_index):
            if v is not None and (type(v) is not int or v<0):raise ValueError('Invalid source index')

@dataclass(frozen=True,slots=True)
class Failure:
    acquisition:Acquisition=field(repr=False)
    code:ErrorCode
    body:bytes|None=field(default=None,repr=False)
    http_status:int|None=None
    retry_after_seconds:int|None=None
    def __post_init__(self):
        if type(self.acquisition) is not Acquisition or type(self.code) is not ErrorCode:raise TypeError('Typed Victorian failure required')
        self.acquisition.validate()
        if self.body is not None and type(self.body) is not bytes:raise TypeError('Immutable response bytes required')
        if self.http_status is not None and (type(self.http_status) is not int or not 100<=self.http_status<=599):raise ValueError('Invalid HTTP evidence')
        if self.retry_after_seconds is not None and (type(self.retry_after_seconds) is not int or not 0<=self.retry_after_seconds<=2**31-1):raise ValueError('Invalid retry guidance')

def _station(raw,*,embedded=False):
    required={'id','name','brandId','address','location'}
    allowed=required|{'contactPhone','openingHours'}|({'updatedAt'} if not embedded else set())
    errors=[]
    if type(raw) is not Object:return ['malformed_station']
    if not required<=raw.keys() or raw.keys()-allowed:errors.append('missing_or_unsupported_station_fields')
    if not _id(raw.get('id').value) or not _id(raw.get('brandId').value):errors.append('invalid_station_or_brand_id')
    if not _text(raw.get('name').value,100):errors.append('invalid_station_name')
    if type(raw.get('address').value) is not str or len(raw.get('address').value)>400:errors.append('invalid_address')
    phone=raw.get('contactPhone')
    if phone.present and phone.value is not None and (type(phone.value) is not str or len(phone.value)>20):errors.append('invalid_contact_phone')
    loc=raw.get('location').value
    if type(loc) is not Object or loc.keys()!={'latitude','longitude'}:errors.append('invalid_location')
    else:
        for key,bound in (('latitude',90),('longitude',180)):
            v=loc.get(key).value
            if v is not None and (type(v) not in (int,Decimal) or not -bound<=v<=bound):errors.append('invalid_coordinates')
    stamp=raw.get('updatedAt')
    if stamp.present and _stamp(stamp.value) is None:errors.append('invalid_station_timestamp')
    # Observed undocumented extension. It is opaque, never a closure/stock fact.
    hours=raw.get('openingHours')
    if hours.present and hours.value is not None and (type(hours.value) is not Object or
        hours.value.keys()!=set(('mon','tue','wed','thu','fri','sat','sun'))):errors.append('unsupported_opening_hours_shape')
    return errors

def parse_document(body:bytes,acquisition:Acquisition)->Document|Failure:
    if type(acquisition) is not Acquisition or type(body) is not bytes:raise TypeError('Typed acquisition and original bytes required')
    acquisition.validate()
    try:raw=parse(body)
    except (ValueError,UnicodeError,RecursionError,InvalidOperation):return Failure(acquisition,ErrorCode.BODY,body)
    if type(raw) is Object and any(raw.get(k).present for k in ('error','errors','message')):return Failure(acquisition,ErrorCode.PROVIDER,body)
    key=acquisition.operation.value
    if type(raw) is not Object or raw.keys()!={key} or type(raw.get(key).value) is not Array:return Failure(acquisition,ErrorCode.SHAPE,body)
    rows=raw.get(key).value.values
    if any(type(r) is not Object for r in rows):return Failure(acquisition,ErrorCode.SHAPE,body)
    ids=Counter(r.get('fuelStation').value.get('id').value if acquisition.operation is Operation.PRICES and type(r.get('fuelStation').value) is Object
        else r.get('id').value for r in rows if (type(r.get('id').value) is str or acquisition.operation is Operation.PRICES))
    result=[]
    for i,r in enumerate(rows):
        errors=[];op=acquisition.operation
        if op is Operation.PRICES:
            if r.keys()!={'fuelStation','fuelPrices','updatedAt'}:errors.append('missing_or_unsupported_price_record_fields')
            errors+=_station(r.get('fuelStation').value,embedded=True)
            identifier=r.get('fuelStation').value.get('id').value if type(r.get('fuelStation').value) is Object else None
            if type(r.get('fuelPrices').value) is not Array:errors.append('invalid_price_array')
            if _stamp(r.get('updatedAt').value) is None:errors.append('invalid_record_timestamp')
        elif op is Operation.STATIONS:
            errors+=_station(r);identifier=r.get('id').value
        else:
            allowed={'id','name','type'} if op is Operation.BRANDS else {'id','name'}
            if r.keys()!=allowed:errors.append('missing_or_unsupported_reference_fields')
            identifier=r.get('id').value
            if not _id(identifier) or not _text(r.get('name').value,100):errors.append('invalid_reference_identity_or_name')
            if op is Operation.BRANDS and r.get('type').value not in ('major','independent'):errors.append('invalid_brand_type')
            if op is Operation.TYPES:
                known={c:n for c,n,_ in MAPPINGS}
                if type(identifier) is str and identifier in known and r.get('name').value!=known[identifier]:errors.append('product_name_conflict')
                if any(r.get('name').value==n and identifier!=c for c,n,_ in MAPPINGS):errors.append('ambiguous_product_alias')
        if ids[identifier]>1:errors.append('duplicate_identifier')
        result.append(Row(i,r,tuple(Issue(i,e) for e in dict.fromkeys(errors))))
    # A known product is also withheld when another supplied code claims its name.
    if acquisition.operation is Operation.TYPES:
        from dataclasses import replace
        ambiguous={r.raw.get('name').value for r in result if any(x.code=='ambiguous_product_alias' for x in r.issues)}
        result=[replace(r,issues=r.issues+(Issue(r.index,'ambiguous_product_alias'),)) if r.raw.get('name').value in ambiguous
            and not any(x.code=='ambiguous_product_alias' for x in r.issues) else r for r in result]
    return Document(body,acquisition,hashlib.sha256(body).hexdigest(),raw,tuple(result))

def _quantity(v):
    if type(v) not in (int,Decimal):return None
    q=Decimal(v)
    if not q.is_finite() or q<0 or q>Decimal('9999.9'):return None
    t=q.as_tuple();places=max(0,-t.exponent-1)
    if places and any(d!=0 for d in t.digits[-places:]):return None
    return q

@dataclass(frozen=True,slots=True)
class Candidate:
    raw:Object=field(repr=False)
    embedded_station:Object=field(repr=False)
    reference_station:Row|None=field(repr=False)
    identity:NativeStationId|None=field(repr=False)
    product:ProviderProduct|None=field(repr=False)
    source_amount:Field=field(repr=False)
    quantity:Decimal|None=field(repr=False)
    interpreted_major_amount:Decimal|None=field(repr=False)
    availability:Field=field(repr=False)
    source_timestamp:Field=field(repr=False)
    source_instant:datetime|None=field(repr=False)
    record_timestamp:Field=field(repr=False)
    receipt:Receipt=field(repr=False)
    issues:tuple[Issue,...]
    gates:tuple[str,...]
    source_unit:Field=field(default=Field(False),repr=False)
    source_currency:Field=field(default=Field(False),repr=False)
    declared_basis:BasisDeclaration=field(default=BASIS,repr=False)
    temporal_class:TemporalClass=TemporalClass.DELAYED
    source_time_kind:str='provider_price_last_changed_or_updated'
    @property
    def accepted(self):return not self.issues

@dataclass(frozen=True,slots=True)
class Prepared:
    core:ProviderBatch=field(repr=False)
    source:Document|Failure=field(repr=False)
    references:tuple[Document,...]=field(default=(),repr=False)
    candidates:tuple[Candidate,...]=field(default=(),repr=False)
    issues:tuple[Issue,...]=()
    evidence:ResultEvidence|None=None
    diagnostic_failure:CommonFailure|None=None
    def safe_summary(self):return {'provider':PROVIDER,'binding_id':BINDING_ID,'version':VERSION,
        'source_candidates':len(self.candidates),'accepted':sum(c.accepted for c in self.candidates),
        'rejected':sum(not c.accepted for c in self.candidates),'canonical_prices':0,'complete':False,
        'issue_counts':dict(Counter(i.code for i in self.issues)),
        'gate_counts':dict(Counter(g for c in self.candidates for g in c.gates)),
        'failure_code':self.source.code.value if type(self.source) is Failure else None,
        'physical_http_exchanges':None,'provider_quota_usage':None,'policy_enforced':False}

def _core(acquisition,count=0,failure=None):
    kinds={ErrorCode.AUTH:FailureKind.AUTH,ErrorCode.RATE:FailureKind.RATE_LIMIT,ErrorCode.TIMEOUT:FailureKind.TIMEOUT,
        ErrorCode.CONNECTION:FailureKind.CONNECTION,ErrorCode.PROVIDER:FailureKind.PROVIDER_ERROR}
    scope=AuthoritativeScope(ProviderId(PROVIDER),'','prices' if acquisition.operation is Operation.PRICES else 'reference',complete=False)
    return ProviderBatch(scope,ProviderStatus(ProviderId(PROVIDER),failure is None,
        kinds.get(failure.code,FailureKind.MALFORMED_DATA) if failure else None,failure.retry_after_seconds if failure else None),quarantined_count=count)

def prepare_failure(failure:Failure)->Prepared:
    if type(failure) is not Failure:raise TypeError('Typed Victorian failure required')
    failure.__post_init__()
    category=FailureCategory.AUTH if failure.code is ErrorCode.AUTH else FailureCategory.RATE_LIMIT if failure.code is ErrorCode.RATE else FailureCategory.COMMUNICATION if failure.code in (ErrorCode.TIMEOUT,ErrorCode.CONNECTION) else FailureCategory.PROVIDER_OR_OTHER
    code=FailureCode.AUTHORIZATION if failure.code is ErrorCode.AUTH else FailureCode.THROTTLED if failure.code is ErrorCode.RATE else FailureCode.TRANSPORT if category is FailureCategory.COMMUNICATION else FailureCode.MALFORMED_RESPONSE
    diagnostic=CommonFailure(category,code,failure.http_status,retry_after_seconds=failure.retry_after_seconds)
    evidence=ResultEvidence(ScopeKind.UNKNOWN,ScopeKind.UNKNOWN,ResultKind.UNKNOWN,Exhaustion.UNKNOWN,None,LossEvidence(None,None),retrieved_at=failure.acquisition.retrieval_finished_at)
    return Prepared(_core(failure.acquisition,failure=failure),failure,evidence=evidence,diagnostic_failure=diagnostic)

def prepare_prices(source:Document|Failure,*,stations:Document,types:Document,brands:Document|None=None)->Prepared:
    return _prepared(_prepare_prices,source,stations=stations,types=types,brands=brands)


def _prepare_prices(source:Document|Failure,*,stations:Document,types:Document,brands:Document|None=None)->Prepared:
    if type(source) is Failure:return prepare_failure(source)
    if type(source) is not Document or any(type(d) is not Document for d in (stations,types)) or (brands is not None and type(brands) is not Document):
        raise TypeError('Typed Victorian documents required')
    docs=(source,stations,types)+((brands,) if brands else ())
    try:
        for d,op in zip(docs,(Operation.PRICES,Operation.STATIONS,Operation.TYPES,Operation.BRANDS)):
            d.acquisition.validate()
            verified=_parsed(parse_document,d.body,d.acquisition)
            if d.acquisition.operation is not op or (d is not verified and not same(d,verified)):raise ValueError('Source mismatch')
        if len({d.acquisition.acquisition_id for d in docs})!=len(docs):raise ValueError('Reused acquisition ID')
    except (ValueError,TypeError):return prepare_failure(Failure(source.acquisition,ErrorCode.PROVENANCE,source.body))
    sm={r.raw.get('id').value:r for r in stations.rows if r.accepted}
    tm={r.raw.get('id').value:r for r in types.rows if r.accepted}
    bm={r.raw.get('id').value:r for r in brands.rows if r.accepted} if brands else {}
    candidates=[];issues=[];empty_losses=0
    for parent in source.rows:
        p=parent.raw;embedded=p.get('fuelStation').value;station_id=embedded.get('id').value if type(embedded) is Object else None
        station=sm.get(station_id);base=list(parent.issues)
        if station is None:base.append(Issue(parent.index,'unmatched_or_rejected_station'))
        rows=p.get('fuelPrices').value
        if type(rows) is not Array:
            issues.extend(base);empty_losses+=1;continue
        dupe=Counter(r.get('fuelType').value for r in rows.values if type(r) is Object and type(r.get('fuelType').value) is str)
        if not rows.values:issues.extend(base);empty_losses+=bool(base)
        for j,raw in enumerate(rows.values):
            errors=[i.code for i in base];gates=['canonical_publication_disabled','missing_unit_provenance_compatibility',
                'durable_namespace_admission_unresolved','geographic_jurisdiction_unapproved','source_time_mapping_and_freshness_unapproved']
            r=raw if type(raw) is Object else Object(())
            if type(raw) is not Object or r.keys()!={'fuelType','price','isAvailable','updatedAt'}:errors.append('missing_or_unsupported_fuel_fields')
            unit=r.get('priceunit') if r.get('priceunit').present else r.get('unit')
            currency=r.get('currency')
            if r.get('priceunit').present and r.get('unit').present:errors.append('ambiguous_source_unit_members')
            # Undocumented unit/currency fields never override the declaration;
            # their exact presence/types survive even in rejected candidates.
            if unit.present:errors.append('unsupported_source_unit_evidence')
            if currency.present:errors.append('unsupported_source_currency_evidence')
            code=r.get('fuelType').value;product_row=tm.get(code) if type(code) is str else None
            if not _id(code) or product_row is None:errors.append('unmatched_or_rejected_product')
            if type(code) is str and dupe[code]>1:errors.append('duplicate_station_product')
            amount=r.get('price');quantity=_quantity(amount.value)
            if amount.value is not None and quantity is None:errors.append('invalid_numeric_price')
            if quantity is None:gates.append('quantity_missing')
            if quantity==0:gates.append('numeric_zero_meaning_unapproved')
            available=r.get('isAvailable')
            if type(available.value) is not bool:errors.append('invalid_availability')
            if available.value is not True:gates.append('not_reported_available')
            stamp=r.get('updatedAt');instant=_stamp(stamp.value)
            if instant is None:errors.append('invalid_price_timestamp')
            if instant is not None and source.acquisition.retrieval_finished_at is not None and _utc_instant(instant)>_utc_instant(source.acquisition.retrieval_finished_at):gates.append('source_time_after_retrieval')
            if station is not None and type(embedded) is Object:
                selected = station_metadata(parent, station, source, stations)
                if selected is None:
                    if embedded.get('brandId').value != station.raw.get('brandId').value:
                        errors.append('station_metadata_unresolved')
                    if any(not same(embedded.get(k),station.raw.get(k)) for k in ('name','address','contactPhone')):
                        gates.append('station_metadata_conflict')
                if not same(embedded.get('location'),station.raw.get('location')):gates.append('coordinate_evidence_differs')
                loc=station.raw.get('location').value
                if type(loc) is not Object or any(loc.get(k).value is None for k in ('latitude','longitude')):gates.append('coordinates_missing')
                if brands is None:gates.append('brand_reference_not_supplied')
                elif (selected[0] if selected is not None else station.raw).get('brandId').value not in bm:
                    errors.append('unmatched_or_rejected_brand')
            product=None
            if product_row:
                mapping=next((c for k,n,c in MAPPINGS if k==code and product_row.raw.get('name').value==n),None)
                product=ProviderProduct(PROVIDER,code,product_row.raw.get('name').value,mapping,is_search_group=False)
            if product is None or product.canonical is None:gates.append('canonical_product_unmapped')
            identity=None if base or type(embedded) is not Object else NativeStationId(provider=ProviderId(PROVIDER),namespace=NativeStationNamespace('servo_saver_vic.stations.v1.'+stations.sha256),raw_id=station_id)
            receipt=Receipt(source.sha256,docs,parent.index,j,station.index if station else None,product_row.index if product_row else None)
            row_issues=tuple(Issue(parent.index,e,j) for e in dict.fromkeys(errors));issues.extend(row_issues)
            candidates.append(Candidate(r,embedded if type(embedded) is Object else Object(()),station,identity,product,amount,quantity,
                multiply_exact(quantity,BASIS.multiplier) if quantity is not None else None,available,stamp,instant,p.get('updatedAt'),receipt,
                row_issues,tuple(gates),source_unit=unit,source_currency=currency))
    loss=sum(not c.accepted for c in candidates)+empty_losses
    evidence=ResultEvidence(ScopeKind.UNKNOWN,ScopeKind.UNKNOWN,ResultKind.SNAPSHOT,Exhaustion.UNKNOWN,None,LossEvidence(loss>0,loss),retrieved_at=source.acquisition.retrieval_finished_at)
    return Prepared(_core(source.acquisition,len(candidates)+empty_losses),source,docs[1:],tuple(candidates),tuple(issues),evidence)

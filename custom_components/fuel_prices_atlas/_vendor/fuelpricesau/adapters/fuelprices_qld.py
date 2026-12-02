"""Opt-in Queensland Direct OUT v1.6 bytes-in preparation; no IO or publication.

Native integer IDs, exact JSON numbers and missing/null source fields survive.
FuelId 5 is named in the retained specification. Other canonical products
require a unique supplied fuel reference; genuine Brands/Fuels wrappers are verified.
Unqualified Unleaded, OPAL and composite fuels have no adapter canonical mapping.
The consumer may apply a separately versioned provisional compatibility policy.
The specification supplies UTC but no denomination or transaction-time meaning.
"""
from ..timezones import _utc_instant
from collections import Counter
from dataclasses import dataclass,field
from datetime import UTC,datetime
from decimal import Decimal,InvalidOperation
from enum import StrEnum
import hashlib,re,unicodedata

from ._offline_json import Object,Array,Field,parse,same
from .._validation_context import parsed as _parsed
from ..contract_review import AuthoritativeScope,FailureKind
from ..core_contract import ProviderBatch,ProviderStatus
from ..models import CanonicalProduct,NativeStationId,NativeStationNamespace,ProviderId,ProviderProduct
from ..observability import (ResultEvidence,ScopeKind,ResultKind,Exhaustion,LossEvidence,
    Failure as CommonFailure,FailureCategory,FailureCode)

PROVIDER='qld_fpps'
BINDING_ID='fuelprices-qld.direct-out'
VERSION='1'
SPEC_SHA256='63a81f64ca3fbf10d9c0bc99f23add54e231e043236f95434b28efdc9790dbad'
SPEC_VERSION='1.6; 3 March 2023'
SPEC_SCOPE='Direct API (OUT) pp8-16; fuel example p12; site identity/Last Modified pp13-14; prices/UTC/unavailable pp15-16'
STATIONS_CAPTURE='4666c723e6eeb55ad0e6a074d23b153079e60e9c04ed251f317cdf390be466f3'
PRICES_CAPTURE='07e35f4f4a3fb7d32c8f0663d0178cc52f649a1c45a61fdcf9919a9908d13baa'
TIME=re.compile(r'[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]{1,6})?(?:Z|\+00:00)?\Z',re.ASCII)
SCHEDULE=frozenset(('MO','MC','TO','TC','WO','WC','THO','THC','FO','FC','SO','SC','SUO','SUC'))
# Exact terminology only. No static assertion that QLD 11 or 14 means diesel.
# These names acquire a numeric code ONLY from the supplied unique reference.
NAMES={'Unleaded 91':CanonicalProduct.U91,'Premium Unleaded 95':CanonicalProduct.P95,
    'Premium Unleaded 98':CanonicalProduct.P98,'Diesel':CanonicalProduct.DIESEL,
    'Premium Diesel':CanonicalProduct.PREMIUM_DIESEL,'LPG':CanonicalProduct.LPG,
    'E10':CanonicalProduct.E10,'E85':CanonicalProduct.E85,'B20':CanonicalProduct.B20,
    # Exact genuine catalogue spellings, not numeric aliases or substring matching.
    'e10':CanonicalProduct.E10,'e85':CanonicalProduct.E85,'Bio-Diesel 20':CanonicalProduct.B20}

class Operation(StrEnum):
    BRANDS='brands'
    TYPES='fuel_types'
    REGIONS='geographic_regions'
    STATIONS='sites'
    PRICES='site_prices'

class ErrorCode(StrEnum):
    BODY='invalid_body'
    SHAPE='unsupported_response_shape'
    PROVENANCE='source_provenance_conflict'
    PROVIDER='provider_error_response'
    AUTH='authentication_failure'
    RATE='rate_limited'
    TIMEOUT='timeout'
    CONNECTION='connection_failure'

def _text(v):
    return type(v) is str and bool(v.strip()) and not any(
        unicodedata.category(c).startswith('C') or unicodedata.category(c) in ('Zl','Zp') for c in v)
def _id(v):return type(v) is int and 0<v<=2147483647
def _aware(v):return type(v) is datetime and v.utcoffset() is not None
def _stamp(v):
    if type(v) is not str or TIME.fullmatch(v) is None:return None
    try:return datetime.fromisoformat(v).replace(tzinfo=UTC)
    except ValueError:return None
def _numeric(v):return type(v) in (int,Decimal) and Decimal(v).is_finite()
def _key(r,op):
    if op is Operation.PRICES:return (r.get('SiteId').value,r.get('FuelId').value)
    if op is Operation.REGIONS:return (r.get('GeoRegionLevel').value,r.get('GeoRegionId').value)
    return r.get({Operation.STATIONS:'S',Operation.BRANDS:'BrandId',Operation.TYPES:'FuelId'}[op]).value
def _valid_key(k):
    return all(_id(v) for v in k) if type(k) is tuple else _id(k)

@dataclass(frozen=True,slots=True)
class Acquisition:
    operation:Operation
    acquisition_id:str=field(repr=False)
    retrieval_started_at:datetime|None=None
    retrieval_finished_at:datetime|None=None
    requested_scope:tuple[int,int,int]|None=None
    provider:str=field(default=PROVIDER,init=False)
    def __post_init__(self):self.validate()
    def validate(self):
        if type(self.operation) is not Operation or type(self.provider) is not str or self.provider!=PROVIDER or not _text(self.acquisition_id):
            raise ValueError('Invalid Queensland acquisition')
        if self.acquisition_id!=self.acquisition_id.strip():raise ValueError('Invalid acquisition identifier')
        a,b=self.retrieval_started_at,self.retrieval_finished_at
        if (a is None)!=(b is None) or (a is not None and (not _aware(a) or not _aware(b) or _utc_instant(a)>_utc_instant(b))):
            raise ValueError('Invalid acquisition interval')
        if self.requested_scope is not None and (type(self.requested_scope) is not tuple or
            len(self.requested_scope)!=3 or any(type(v) is not int for v in self.requested_scope) or
            self.requested_scope!=(21,3,1) or self.operation not in (Operation.STATIONS,Operation.PRICES)):
            raise ValueError('Unsupported or ambiguous Queensland scope')

@dataclass(frozen=True,slots=True)
class TimeDeclaration:
    binding_id:str=field(default='fuelprices-qld.transaction-utc',init=False)
    version:str=field(default='1',init=False)
    spec_sha256:str=field(default=SPEC_SHA256,init=False)
    field_scope:str=field(default='SitePrices[].TransactionDateUtc; v1.6 p16',init=False)
    timezone:str=field(default='UTC',init=False)
    meaning:str=field(default='source_transaction; observed/published/effective meaning unspecified',init=False)

TIME_DECLARATION=TimeDeclaration()

@dataclass(frozen=True,slots=True)
class Issue:
    index:int
    code:str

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
    raw:Object|Array=field(repr=False)
    rows:tuple[Row,...]=field(repr=False)
    profile:str
    def safe_summary(self):return {'operation':self.acquisition.operation.value,'profile':self.profile,
        'rows':len(self.rows),'accepted':sum(r.accepted for r in self.rows),'rejected':sum(not r.accepted for r in self.rows),
        'issues':dict(Counter(i.code for r in self.rows for i in r.issues))}

@dataclass(frozen=True,slots=True)
class Failure:
    acquisition:Acquisition=field(repr=False)
    code:ErrorCode
    body:bytes|None=field(default=None,repr=False)
    http_status:int|None=None
    retry_after_seconds:int|None=None
    def __post_init__(self):
        if type(self.acquisition) is not Acquisition or type(self.code) is not ErrorCode:raise TypeError('Typed QLD failure required')
        self.acquisition.validate()
        if self.body is not None and type(self.body) is not bytes:raise TypeError('Immutable body required')
        if self.http_status is not None and (type(self.http_status) is not int or not 100<=self.http_status<=599):raise ValueError('Invalid HTTP status')
        if self.retry_after_seconds is not None and (type(self.retry_after_seconds) is not int or not 0<=self.retry_after_seconds<=2**31-1):raise ValueError('Invalid retry evidence')

def _errors(r,op):
    errors=[]
    if not _valid_key(_key(r,op)):errors.append('invalid_native_identifier')
    if op in (Operation.BRANDS,Operation.TYPES,Operation.REGIONS):
        allowed={Operation.BRANDS:{'BrandId','Name'},Operation.TYPES:{'FuelId','Name'},
            Operation.REGIONS:{'GeoRegionLevel','GeoRegionId','Name','Abbrev','GeoRegionParentId'}}[op]
        if r.keys()!=allowed:errors.append('missing_or_unsupported_reference_fields')
        if not _text(r.get('Name').value):errors.append('invalid_reference_name')
        if op is Operation.TYPES and r.get('FuelId').value==5 and r.get('Name').value!='Premium Unleaded 95':errors.append('documented_product_conflict')
        if op is Operation.REGIONS:
            if type(r.get('GeoRegionLevel').value) is not int or r.get('GeoRegionLevel').value not in (1,2,3):errors.append('unsupported_region_level')
            if type(r.get('GeoRegionParentId').value) is not int or r.get('GeoRegionParentId').value<0 or type(r.get('Abbrev').value) is not str:errors.append('invalid_region_metadata')
    elif op is Operation.STATIONS:
        required={'S','A','N','B','P','G1','G2','G3','G4','G5'}
        allowed=required|{'Lat','Lng','M','GPI'}|SCHEDULE
        if not required<=r.keys() or r.keys()-allowed:errors.append('missing_or_unsupported_site_fields')
        if not _text(r.get('N').value) or type(r.get('A').value) is not str:errors.append('invalid_site_text')
        if not _id(r.get('B').value):errors.append('invalid_brand_identifier')
        if type(r.get('P').value) is not str or re.fullmatch(r'[0-9]{4}',r.get('P').value,re.ASCII) is None:errors.append('invalid_postcode')
        for k in ('G1','G2','G3','G4','G5'):
            v=r.get(k).value
            if type(v) is not int or v<0:errors.append('invalid_geographic_reference')
        if type(r.get('G3').value) is not int or r.get('G3').value!=1:errors.append('outside_documented_qld_scope')
        for k,bound in (('Lat',90),('Lng',180)):
            v=r.get(k)
            if v.present and v.value is not None and (not _numeric(v.value) or not -bound<=v.value<=bound):errors.append('invalid_coordinates')
        m=r.get('M')
        # Last Modified is not price time; no documented site timezone.
        if m.present and m.value is not None and (type(m.value) is not str or _stamp(m.value) is None):errors.append('invalid_site_modified_text')
        g=r.get('GPI')
        if g.present and g.value is not None and type(g.value) is not str:errors.append('invalid_place_id')
        for k in SCHEDULE:
            v=r.get(k)
            if v.present and v.value is not None and type(v.value) is not str:errors.append('invalid_opaque_schedule_field')
    else:
        if r.keys()!={'SiteId','FuelId','Price','TransactionDateUtc','CollectionMethod'}:errors.append('missing_or_unsupported_price_fields')
        v=r.get('Price').value
        if not _numeric(v) or v<0:errors.append('invalid_numeric_price')
        if r.get('CollectionMethod').value!='Q':errors.append('unsupported_collection_method')
        if _stamp(r.get('TransactionDateUtc').value) is None:errors.append('invalid_utc_transaction_timestamp')
    return errors

def parse_document(body:bytes,acquisition:Acquisition)->Document|Failure:
    if type(acquisition) is not Acquisition:raise TypeError('Typed QLD acquisition required')
    acquisition.validate()
    if type(body) is not bytes:raise TypeError('Original immutable response bytes required')
    try:raw=parse(body)
    except (ValueError,UnicodeError,RecursionError,InvalidOperation):return Failure(acquisition,ErrorCode.BODY,body)
    op=acquisition.operation
    if type(raw) is Object and raw.keys()&{'Error','Errors','error','errors'}:return Failure(acquisition,ErrorCode.PROVIDER,body)
    if op in (Operation.STATIONS,Operation.PRICES):
        key='S' if op is Operation.STATIONS else 'SitePrices'
        if type(raw) is not Object or raw.keys()!={key} or type(raw.get(key).value) is not Array:return Failure(acquisition,ErrorCode.SHAPE,body)
        rows=raw.get(key).value.values;profile='documented-fields.retained-envelope.v1'
    else:
        # Genuine 24 October catalogue bodies and public Swagger agree on wrappers.
        key={Operation.BRANDS:'Brands',Operation.TYPES:'Fuels',Operation.REGIONS:'GeographicRegions'}[op]
        if type(raw) is Object and raw.keys()=={key} and type(raw.get(key).value) is Array:
            rows=raw.get(key).value.values;profile='swagger.reference-envelope.v1'
        elif type(raw) is Array:
            # Preserve the original explicit synthetic/legacy compatibility profile.
            rows=raw.values;profile='documented-list.synthetic-envelope.v1'
        else:return Failure(acquisition,ErrorCode.SHAPE,body)
    if any(type(r) is not Object for r in rows):return Failure(acquisition,ErrorCode.SHAPE,body)
    counts=Counter(_key(r,op) for r in rows if _valid_key(_key(r,op)))
    names=Counter(r.get('Name').value for r in rows if type(r.get('Name').value) is str) if op is Operation.TYPES else {}
    result=[]
    for i,r in enumerate(rows):
        errors=_errors(r,op);key=_key(r,op)
        if _valid_key(key) and counts[key]>1:errors.append('duplicate_station_product' if op is Operation.PRICES else 'duplicate_reference_identifier')
        if op is Operation.TYPES and type(r.get('Name').value) is str and names[r.get('Name').value]>1:errors.append('ambiguous_fuel_reference_name')
        result.append(Row(i,r,tuple(Issue(i,e) for e in dict.fromkeys(errors))))
    return Document(body,acquisition,hashlib.sha256(body).hexdigest(),raw,tuple(result),profile)

@dataclass(frozen=True,slots=True)
class Receipt:
    sources:tuple[Document,...]=field(repr=False)
    index:int
    station_index:int|None
    product_index:int|None
    binding_id:str=field(default=BINDING_ID,init=False)
    version:str=field(default=VERSION,init=False)
    spec_sha256:str=field(default=SPEC_SHA256,init=False)
    spec_version:str=field(default=SPEC_VERSION,init=False)
    evidence_scope:str=field(default=SPEC_SCOPE,init=False)
    id_encoding:str=field(default='positive source int -> exact base-10 Core key; original primitive retained',init=False)
    limitations:tuple[str,...]=field(default=(
        'Catalogue-content namespace only; no lifetime identity or completeness claim.',
        'No documented denomination; no canonical price/availability/station admission.',
        'UTC transaction instant only; source-time meaning and freshness unapproved.',
        'Brands/Fuels wrappers verified; bare lists retain synthetic compatibility profile.'),init=False,repr=False)
    def __post_init__(self):
        if type(self.sources) is not tuple or len(self.sources)<2 or any(type(d) is not Document for d in self.sources):raise TypeError('Typed immutable source documents required')
        ops=tuple(d.acquisition.operation for d in self.sources)
        if ops[:2]!=(Operation.PRICES,Operation.STATIONS) or len(set(ops))!=len(ops) or any(o not in (Operation.TYPES,Operation.BRANDS,Operation.REGIONS) for o in ops[2:]):raise ValueError('Invalid receipt source domain')
        if type(self.index) is not int or self.index<0 or any(v is not None and (type(v) is not int or v<0) for v in (self.station_index,self.product_index)):raise ValueError('Invalid source index')
    @property
    def source_sha256(self):return self.sources[0].sha256

@dataclass(frozen=True,slots=True)
class Candidate:
    raw:Object=field(repr=False)
    reference_station:Row|None=field(repr=False)
    identity:NativeStationId|None=field(repr=False)
    product:ProviderProduct|None=field(repr=False)
    source_amount:Field=field(repr=False)
    quantity:Decimal|None=field(repr=False)
    source_timestamp:Field=field(repr=False)
    source_instant:datetime|None=field(repr=False)
    unavailable_sentinel:bool
    receipt:Receipt=field(repr=False)
    issues:tuple[Issue,...]
    gates:tuple[str,...]
    source_unit:Field=field(default=Field(False),repr=False)
    source_currency:Field=field(default=Field(False),repr=False)
    declared_basis:None=None
    time_declaration:TimeDeclaration=field(default=TIME_DECLARATION,repr=False)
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
        'physical_http_exchanges':None,'provider_quota_usage':None}

def _core(a,count=0,failure=None):
    kinds={ErrorCode.AUTH:FailureKind.AUTH,ErrorCode.RATE:FailureKind.RATE_LIMIT,ErrorCode.TIMEOUT:FailureKind.TIMEOUT,
        ErrorCode.CONNECTION:FailureKind.CONNECTION,ErrorCode.PROVIDER:FailureKind.PROVIDER_ERROR}
    return ProviderBatch(AuthoritativeScope(ProviderId(PROVIDER),'','prices' if a.operation is Operation.PRICES else 'reference',complete=False),
        ProviderStatus(ProviderId(PROVIDER),failure is None,kinds.get(failure.code,FailureKind.MALFORMED_DATA) if failure else None,
            failure.retry_after_seconds if failure else None),quarantined_count=count)

def prepare_failure(failure:Failure)->Prepared:
    if type(failure) is not Failure:raise TypeError('Typed QLD failure required')
    failure.__post_init__()
    category=FailureCategory.AUTH if failure.code is ErrorCode.AUTH else FailureCategory.RATE_LIMIT if failure.code is ErrorCode.RATE else FailureCategory.COMMUNICATION if failure.code in (ErrorCode.TIMEOUT,ErrorCode.CONNECTION) else FailureCategory.PROVIDER_OR_OTHER
    code=FailureCode.AUTHORIZATION if failure.code is ErrorCode.AUTH else FailureCode.THROTTLED if failure.code is ErrorCode.RATE else FailureCode.TRANSPORT if category is FailureCategory.COMMUNICATION else FailureCode.MALFORMED_RESPONSE
    e=ResultEvidence(ScopeKind.UNKNOWN,ScopeKind.UNKNOWN,ResultKind.UNKNOWN,Exhaustion.UNKNOWN,None,LossEvidence(None,None),retrieved_at=failure.acquisition.retrieval_finished_at)
    return Prepared(_core(failure.acquisition,failure=failure),failure,evidence=e,
        diagnostic_failure=CommonFailure(category,code,failure.http_status,retry_after_seconds=failure.retry_after_seconds))

def prepare_prices(source:Document|Failure,*,stations:Document,types:Document|None=None,
                   brands:Document|None=None,regions:Document|None=None)->Prepared:
    if type(source) is Failure:return prepare_failure(source)
    supplied=((source,Operation.PRICES),(stations,Operation.STATIONS))+tuple((d,op) for d,op in
        ((types,Operation.TYPES),(brands,Operation.BRANDS),(regions,Operation.REGIONS)) if d is not None)
    if any(type(d) is not Document for d,_ in supplied):raise TypeError('Typed QLD documents required')
    docs=tuple(d for d,_ in supplied)
    try:
        for d,op in supplied:
            d.acquisition.validate()
            verified=_parsed(parse_document,d.body,d.acquisition)
            if d.acquisition.operation is not op or (d is not verified and not same(d,verified)):raise ValueError('Source mismatch')
        if len({d.acquisition.acquisition_id for d in docs})!=len(docs):raise ValueError('Reused acquisition ID')
    except (TypeError,ValueError):return prepare_failure(Failure(source.acquisition,ErrorCode.PROVENANCE,source.body))
    sm={r.raw.get('S').value:r for r in stations.rows if r.accepted}
    tm={r.raw.get('FuelId').value:r for r in types.rows if r.accepted} if types else {}
    bm={r.raw.get('BrandId').value:r for r in brands.rows if r.accepted} if brands else {}
    rm={_key(r.raw,Operation.REGIONS):r for r in regions.rows if r.accepted} if regions else {}
    result=[];issues=[]
    for row in source.rows:
        r=row.raw;sid=r.get('SiteId').value;fid=r.get('FuelId').value
        station=sm.get(sid) if _id(sid) else None;product_row=tm.get(fid) if _id(fid) else None
        errors=[i.code for i in row.issues];gates=['canonical_publication_disabled','price_denomination_unverified',
            'durable_namespace_admission_unresolved','transaction_time_meaning_and_freshness_unapproved']
        if station is None:errors.append('unmatched_or_rejected_station')
        else:
            if any(not station.raw.get(k).present or station.raw.get(k).value is None for k in ('Lat','Lng')):gates.append('coordinates_missing')
            if brands is None:gates.append('brand_reference_not_supplied')
            elif station.raw.get('B').value not in bm:errors.append('unmatched_or_rejected_brand')
            if regions is None:gates.append('geographic_reference_not_supplied')
            else:
                for level in (1,2,3):
                    region=rm.get((level,station.raw.get('G'+str(level)).value))
                    if region is None:errors.append('unmatched_or_rejected_region')
                    elif level<3 and region.raw.get('GeoRegionParentId').value!=station.raw.get('G'+str(level+1)).value:errors.append('geographic_parent_conflict')
        if types is None:gates.append('fuel_reference_not_supplied')
        elif product_row is None:errors.append('unmatched_or_rejected_product')
        name=product_row.raw.get('Name').value if product_row else ('Premium Unleaded 95' if fid==5 else 'FuelId '+str(fid))
        canonical=NAMES.get(name) if product_row else CanonicalProduct.P95 if fid==5 and _id(fid) and types is None else None
        product=ProviderProduct(ProviderId(PROVIDER),str(fid),name,canonical,is_search_group=False) if _id(fid) else None
        if canonical is None:gates.append('canonical_product_unmapped')
        amount=r.get('Price');quantity=Decimal(amount.value) if _numeric(amount.value) and amount.value>=0 else None
        sentinel=quantity==Decimal(9999)
        if sentinel:gates.append('documented_product_unavailable')
        if quantity==0:gates.append('numeric_zero_meaning_unapproved')
        stamp=r.get('TransactionDateUtc');instant=_stamp(stamp.value)
        if instant and source.acquisition.retrieval_finished_at and _utc_instant(instant)>_utc_instant(source.acquisition.retrieval_finished_at):gates.append('source_time_after_retrieval')
        identity=NativeStationId(provider=ProviderId(PROVIDER),namespace=NativeStationNamespace('qld_fpps.sites.v1.'+stations.sha256),raw_id=str(sid)) if station else None
        ri=tuple(Issue(row.index,e) for e in dict.fromkeys(errors));issues.extend(ri)
        result.append(Candidate(r,station,identity,product,amount,quantity,stamp,instant,sentinel,
            Receipt(docs,row.index,station.index if station else None,product_row.index if product_row else None),ri,tuple(gates),
            source_unit=r.get('unit'),source_currency=r.get('currency')))
    loss=sum(not r.accepted for r in result)
    e=ResultEvidence(ScopeKind.UNKNOWN,ScopeKind.UNKNOWN,ResultKind.SNAPSHOT,Exhaustion.UNKNOWN,None,
        LossEvidence(loss>0,loss),retrieved_at=source.acquisition.retrieval_finished_at)
    return Prepared(_core(source.acquisition,len(result)),source,docs[1:],tuple(result),tuple(issues),e)

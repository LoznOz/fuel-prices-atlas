"""Opt-in MyFuel NT v4.2.0 offline preparation. No IO, clock or publication.

NT wire fields stay NT fields; no fabricated NSW NativeBatch translation. Typed
native receipts feed existing Core ProviderBatch/identity/product/diagnostic DTOs.
Raw bodies and candidate receipts are private business evidence, not safe logs.
"""
from ..timezones import _utc_instant
from .._validation_context import decoded_slot,_atom
from collections import Counter
from dataclasses import dataclass,field,fields,is_dataclass,replace
from datetime import datetime
from decimal import Decimal,InvalidOperation
from enum import StrEnum
import hashlib,json,re

from ..contract_review import AuthoritativeScope,FailureKind
from ..core_contract import ProviderBatch,ProviderStatus
from ..exact_prices import SourceField
from ..models import CanonicalProduct,NativeStationId,NativeStationNamespace,ProviderId,ProviderProduct
from ..observability import (ResultEvidence,ScopeKind,ResultKind,Exhaustion,LossEvidence,
    Failure as CommonFailure,FailureCategory,FailureCode)

PROVIDER='myfuel_nt'
BINDING_ID='myfuel-nt.reference-selection'
VERSION='1'
SPEC_VERSION='4.2.0'
SPEC_SHA256='d99118f0595d74f1340efd58fb575830d02df0a9b8573ff5033b9d0da14e32ff'
SPEC_LOCATOR='MyFuel NT Third Party API V4.2.0 (4 August 2026); Get Reference Data B21:G24; postcode/outlet B21:G23'
MAX_BODY=32*1024*1024
ID=re.compile(r'[0-9]+\Z',re.ASCII)
CODE=re.compile(r'[A-Za-z0-9]+\Z',re.ASCII)
NUMBER=re.compile(r'(?:0|[1-9][0-9]*)(?:\.[0-9]+)?\Z',re.ASCII)

class Operation(StrEnum):
    REFERENCE='reference'
    POSTCODE='postcode_prices'
    OUTLETS='outlet_prices'

class ErrorCode(StrEnum):
    BODY='invalid_body'
    SHAPE='unsupported_response_shape'
    PROVIDER='provider_error_response'
    REFERENCE='reference_provenance_conflict'
    AUTH='authentication_failure'
    RATE='rate_limited'
    TIMEOUT='timeout'
    CONNECTION='connection_failure'

def _text(v):return type(v) is str and bool(v) and v==v.strip() and v.isprintable()
def _id(v):return type(v) is str and ID.fullmatch(v) is not None
def _code(v):return type(v) is str and CODE.fullmatch(v) is not None
def _aware(v):return type(v) is datetime and v.utcoffset() is not None
def _same(a,b):
    if type(a) is not type(b):return False
    if type(a) is Decimal:return a.as_tuple()==b.as_tuple()
    if type(a) is tuple:return len(a)==len(b) and all(_same(x,y) for x,y in zip(a,b))
    if is_dataclass(a):return all(_same(getattr(a,f.name),getattr(b,f.name)) for f in fields(a))
    return a==b

@dataclass(frozen=True,slots=True)
class Acquisition:
    operation:Operation
    acquisition_id:str=field(repr=False)
    retrieval_started_at:datetime|None=None
    retrieval_finished_at:datetime|None=None
    requested_postcode:str|None=field(default=None,repr=False)
    requested_outlets:tuple[str,...]|None=field(default=None,repr=False)
    provider:str=field(default=PROVIDER,init=False)
    def __post_init__(self):self.validate()
    def validate(self):
        if type(self.operation) is not Operation or type(self.provider) is not str or self.provider!=PROVIDER or not _text(self.acquisition_id):
            raise ValueError('Invalid NT acquisition domain')
        a,b=self.retrieval_started_at,self.retrieval_finished_at
        if (a is None)!=(b is None) or (a is not None and (not _aware(a) or not _aware(b) or _utc_instant(a)>_utc_instant(b))):
            raise ValueError('Invalid NT acquisition interval')
        p,o=self.requested_postcode,self.requested_outlets
        if p is not None and (self.operation is not Operation.POSTCODE or not _id(p) or len(p)!=4):
            raise ValueError('Invalid NT postcode selector')
        if o is not None and (self.operation is not Operation.OUTLETS or type(o) is not tuple or
            not 1<=len(o)<=10 or not all(_id(x) for x in o) or len(set(o))!=len(o)):
            # Spec objective says 50; its error example says 10. Use lower bound
            # for caller intent until a later live-client decision resolves it.
            raise ValueError('Invalid or unsupported NT outlet selector')

@dataclass(frozen=True,slots=True)
class Object:
    members:tuple=field(repr=False)
    def __post_init__(self):
        if type(self.members) is not tuple or any(type(p) is not tuple or len(p)!=2 or type(p[0]) is not str for p in self.members):
            raise ValueError('Invalid immutable NT object')
        if len({p[0] for p in self.members})!=len(self.members):raise ValueError('Duplicate NT member')
        for _,v in self.members:_value(v)
    def get(self,key):
        for k,v in self.members:
            if k==key:return Field(True,v)
        return Field(False)
    def keys(self):return frozenset(k for k,_ in self.members)

@dataclass(frozen=True,slots=True)
class Array:
    values:tuple=field(repr=False)
    def __post_init__(self):
        if type(self.values) is not tuple:raise ValueError('Invalid immutable NT array')
        for v in self.values:_value(v)

def _value(v):
    if type(v) not in (type(None),bool,int,str,Decimal,Object,Array):raise ValueError('Invalid NT source value')
    if type(v) is Decimal and not v.is_finite():raise ValueError('Nonfinite NT source number')

@dataclass(frozen=True,slots=True)
class Field:
    present:bool
    value:object=field(default=None,repr=False)
    def __post_init__(self):
        if type(self.present) is not bool or (not self.present and self.value is not None):raise ValueError('Invalid NT presence')
        _value(self.value)

def _freeze(v):
    if type(v) is dict:return Object(tuple((k,_freeze(x)) for k,x in v.items()))
    if type(v) is list:return Array(tuple(_freeze(x) for x in v))
    _value(v);return v

def _parse(body):
    if type(body) is not bytes or not 0<len(body)<=MAX_BODY:raise ValueError('Invalid body')
    text=body.decode('utf-8-sig');depth=0;quoted=escaped=False
    for c in text:
        if quoted:
            if escaped:escaped=False
            elif c=='\\':escaped=True
            elif c=='"':quoted=False
        elif c=='"':quoted=True
        elif c in '[{':
            depth+=1
            if depth>64:raise ValueError('Nesting bound')
        elif c in ']}':depth-=1
    def pairs(items):
        result={}
        for k,v in items:
            if k in result:raise ValueError('Duplicate member')
            result[k]=v
        return result
    def nonfinite(_):raise ValueError('Nonfinite number')
    return _freeze(json.loads(text,parse_float=Decimal,object_pairs_hook=pairs,parse_constant=nonfinite))


def _tree_signature(value):
    # Frozen DTOs are not opaque trust tokens: detect object.__setattr__ changes
    # too, before reusing a decoder-minted tree. Exact scalar representations
    # retain Decimal exponent, bool/int and key ordering distinctions.
    if type(value) is Object:
        if type(value.members) is not tuple:raise TypeError('Invalid immutable NT object')
        return Object,tuple((_atom(key),_tree_signature(v)) for key,v in value.members)
    if type(value) is Array:
        if type(value.values) is not tuple:raise TypeError('Invalid immutable NT array')
        return Array,tuple(_tree_signature(v) for v in value.values)
    return _atom(value)

@dataclass(frozen=True,slots=True)
class Receipt:
    source_sha256:str
    reference_sha256:str
    acquisition:Acquisition=field(repr=False)
    reference_acquisition:Acquisition=field(repr=False)
    collection:str
    index:int
    fuel_index:int|None=None
    reference_outlet_index:int|None=None
    reference_fuel_index:int|None=None
    binding_id:str=field(default=BINDING_ID,init=False)
    version:str=field(default=VERSION,init=False)
    spec_version:str=field(default=SPEC_VERSION,init=False)
    spec_sha256:str=field(default=SPEC_SHA256,init=False)
    evidence_locator:str=field(default=SPEC_LOCATOR,init=False)
    field_scope:str=field(default='reference Outlets[].FuelOutletIdentifier, Fuels[].FuelCode/Description; selection[].FuelOutletIdentifier/AvailableFuel[]',init=False)
    confidence:str=field(default='verified supplied-reference association and exact PD terminology only',init=False)
    limitations:tuple[str,...]=field(default=(
        'Reference-content namespace only; no global/lifetime or legacy-key exclusivity assertion.',
        'Source boolean preserved; no closure, stock freshness or NOT_OFFERED inference.',
        'No denomination, unit, source instant, freshness, geographic completeness or price admission.'),init=False,repr=False)
    def __post_init__(self):
        if any(type(v) is not str or re.fullmatch('[0-9a-f]{64}',v) is None for v in (self.source_sha256,self.reference_sha256)):
            raise ValueError('Invalid NT evidence hash')
        if type(self.acquisition) is not Acquisition or type(self.reference_acquisition) is not Acquisition:
            raise TypeError('Typed NT acquisition provenance required')
        self.acquisition.validate();self.reference_acquisition.validate()
        if self.reference_acquisition.operation is not Operation.REFERENCE or type(self.collection) is not str or self.collection not in ('Brands','Fuels','Outlets','UnavailabilityCodes','prices'):
            raise ValueError('Invalid NT reference provenance')
        if type(self.index) is not int or self.index<0 or any(v is not None and (type(v) is not int or v<0)
            for v in (self.fuel_index,self.reference_outlet_index,self.reference_fuel_index)):
            raise ValueError('Invalid NT source index')
    @property
    def namespace(self):return 'myfuel_nt.reference.v1.'+self.reference_sha256

@dataclass(frozen=True,slots=True)
class Issue:
    collection:str
    index:int
    code:str
    fuel_index:int|None=None

@dataclass(frozen=True,slots=True)
class Entry:
    raw:Object=field(repr=False)
    identifier:Field=field(repr=False)
    receipt:Receipt=field(repr=False)
    issues:tuple[Issue,...]=()
    @property
    def accepted(self):return not self.issues

@dataclass(frozen=True,slots=True)
class Reference:
    body:bytes=field(repr=False)
    acquisition:Acquisition=field(repr=False)
    sha256:str
    raw:Object=field(repr=False)
    brands:tuple[Entry,...]=field(repr=False)
    fuels:tuple[Entry,...]=field(repr=False)
    outlets:tuple[Entry,...]=field(repr=False)
    unavailability_codes:tuple[Entry,...]=field(repr=False)
    issues:tuple[Issue,...]=()
    @property
    def core(self):
        count=sum(not r.accepted for rows in (self.brands,self.fuels,self.outlets,self.unavailability_codes) for r in rows)
        return _batch(self.acquisition,count)
    @property
    def evidence(self):
        count=sum(not r.accepted for rows in (self.brands,self.fuels,self.outlets,self.unavailability_codes) for r in rows)
        return ResultEvidence(ScopeKind.UNKNOWN,ScopeKind.UNKNOWN,ResultKind.SNAPSHOT,Exhaustion.UNKNOWN,
            None,LossEvidence(count>0,count),retrieved_at=self.acquisition.retrieval_finished_at)
    def safe_summary(self):
        return {name:{'accepted':sum(r.accepted for r in rows),'rejected':sum(not r.accepted for r in rows)}
            for name,rows in (('brands',self.brands),('fuels',self.fuels),('outlets',self.outlets),('unavailability_codes',self.unavailability_codes))}

_KINDS={ErrorCode.BODY:FailureKind.MALFORMED_DATA,ErrorCode.SHAPE:FailureKind.MALFORMED_DATA,
    ErrorCode.REFERENCE:FailureKind.MALFORMED_DATA,ErrorCode.PROVIDER:FailureKind.PROVIDER_ERROR,
    ErrorCode.AUTH:FailureKind.AUTH,ErrorCode.RATE:FailureKind.RATE_LIMIT,ErrorCode.TIMEOUT:FailureKind.TIMEOUT,
    ErrorCode.CONNECTION:FailureKind.CONNECTION}

@dataclass(frozen=True,slots=True)
class Failure:
    acquisition:Acquisition=field(repr=False)
    code:ErrorCode
    body:bytes|None=field(default=None,repr=False)
    http_status:int|None=None
    retry_after_seconds:int|None=None
    def __post_init__(self):
        if type(self.acquisition) is not Acquisition or type(self.code) is not ErrorCode:raise TypeError('Typed NT failure required')
        self.acquisition.validate()
        if self.body is not None and type(self.body) is not bytes:raise TypeError('Immutable NT body required')
        if self.http_status is not None and (type(self.http_status) is not int or not 100<=self.http_status<=599):raise ValueError('Invalid HTTP evidence')
        if self.retry_after_seconds is not None and (type(self.retry_after_seconds) is not int or not 0<=self.retry_after_seconds<=2**31-1):raise ValueError('Invalid retry evidence')

def _acquisition(a,operations):
    if type(a) is not Acquisition:raise TypeError('Typed NT acquisition required')
    a.validate()
    if a.operation not in operations:raise ValueError('NT operation mismatch')

def parse_reference(body:bytes,acquisition:Acquisition)->Reference|Failure:
    _acquisition(acquisition,(Operation.REFERENCE,))
    if type(body) is not bytes:raise TypeError('Original immutable NT bytes required')
    try:raw=decoded_slot(_parse,body,'nt-reference',_tree_signature)
    except (ValueError,UnicodeError,RecursionError,InvalidOperation):return Failure(acquisition,ErrorCode.BODY,body)
    if type(raw) is Object and raw.get('Errors').present:return Failure(acquisition,ErrorCode.PROVIDER,body)
    schema={'Brands':('BrandIdentifier',{'BrandIdentifier','BrandName'}),
        'Fuels':('FuelCode',{'FuelCode','Description'}),
        'Outlets':('FuelOutletIdentifier',{'FuelOutletIdentifier','OutletName','Address','Postcode','Suburb','FuelBrandIdentifier','Longitude','Latitude'}),
        'UnavailabilityCodes':('Code',{'Code','Description'})}
    if type(raw) is not Object or raw.keys()!=schema.keys() or any(type(raw.get(k).value) is not Array for k in schema):
        return Failure(acquisition,ErrorCode.SHAPE,body)
    digest=hashlib.sha256(body).hexdigest();tables={};issues=[]
    for collection,(key,allowed) in schema.items():
        rows=raw.get(collection).value.values
        if any(type(r) is not Object for r in rows):return Failure(acquisition,ErrorCode.SHAPE,body)
        duplicates=Counter(r.get(key).value for r in rows if type(r.get(key).value) is str)
        result=[]
        for i,row in enumerate(rows):
            errors=[];identifier=row.get(key);value=identifier.value
            if row.keys()!=allowed:errors.append('missing_or_unsupported_reference_fields')
            if not (_id(value) if collection=='Outlets' else _code(value)):errors.append('invalid_reference_identifier')
            if type(value) is str and duplicates[value]>1:errors.append('duplicate_reference_identifier')
            for k in allowed-{'Latitude','Longitude'}:
                # Blank address/suburb are retained as text; identity/code/name
                # fields must still be nonempty. No station closure inference.
                v=row.get(k).value
                if type(v) is not str:errors.append('invalid_reference_text')
            if collection=='Fuels' and (not _text(row.get('Description').value) or
                (value=='PD' and row.get('Description').value!='Premium Diesel')):errors.append('fuel_mapping_conflict')
            if collection=='Outlets':
                name=row.get('OutletName').value
                # Display text is retained verbatim, including observed edge
                # spaces. This never normalises or weakens identifier matching.
                if type(name) is not str or not name.strip() or not name.isprintable() or not _id(row.get('Postcode').value) or len(row.get('Postcode').value)!=4:
                    errors.append('invalid_outlet_metadata')
                for k,bound in (('Latitude',90),('Longitude',180)):
                    v=row.get(k).value
                    if type(v) not in (int,Decimal) or not -bound<=v<=bound:errors.append('invalid_coordinates')
            row_issues=tuple(Issue(collection,i,e) for e in dict.fromkeys(errors));issues.extend(row_issues)
            receipt=Receipt(digest,digest,acquisition,acquisition,collection,i)
            result.append(Entry(row,identifier,receipt,row_issues))
        tables[collection]=result
    brands={r.identifier.value for r in tables['Brands'] if r.accepted}
    # Immutable replacement avoids a dangling brand relation being silently used.
    for i,r in enumerate(tables['Outlets']):
        if r.raw.get('FuelBrandIdentifier').value not in brands:
            issue=Issue('Outlets',i,'unmatched_or_rejected_brand');issues.append(issue)
            tables['Outlets'][i]=replace(r,issues=r.issues+(issue,))
    premium=[r for r in tables['Fuels'] if r.raw.get('Description').value=='Premium Diesel']
    if len(premium)>1 or any(r.identifier.value!='PD' for r in premium):
        for i,r in enumerate(tables['Fuels']):
            if r.identifier.value=='PD' or r in premium:
                issue=Issue('Fuels',i,'ambiguous_premium_diesel_code');issues.append(issue)
                tables['Fuels'][i]=replace(r,issues=r.issues+(issue,))
    return Reference(body,acquisition,digest,raw,*(tuple(tables[k]) for k in schema),tuple(issues))

@dataclass(frozen=True,slots=True)
class Candidate:
    raw_outlet:Object=field(repr=False)
    raw_fuel:object=field(repr=False)
    outlet_id:Field=field(repr=False)
    fuel_code:Field=field(repr=False)
    identity:NativeStationId|None=field(repr=False)
    product:ProviderProduct|None=field(repr=False)
    quantity:Decimal|None=field(repr=False)
    availability:Field=field(repr=False)
    unavailable_code:Field=field(repr=False)
    unavailable_eta:Field=field(repr=False)
    receipt:Receipt=field(repr=False)
    issues:tuple[Issue,...]=()
    gates:tuple[str,...]=('numeric_basis_unresolved','source_unit_absent','source_time_unresolved',
        'freshness_unresolved','durable_namespace_unresolved','canonical_publication_disabled')
    source_unit:SourceField=field(default=SourceField(False),repr=False)
    source_currency:SourceField=field(default=SourceField(False),repr=False)
    source_timestamp:SourceField=field(default=SourceField(False),repr=False)
    @property
    def accepted(self):return not self.issues

@dataclass(frozen=True,slots=True)
class Prepared:
    core:ProviderBatch=field(repr=False)
    acquisition:Acquisition=field(repr=False)
    body:bytes|None=field(repr=False)
    reference:Reference|None=field(repr=False)
    candidates:tuple[Candidate,...]=field(default=(),repr=False)
    issues:tuple[Issue,...]=()
    failure:Failure|None=field(default=None,repr=False)
    evidence:ResultEvidence|None=None
    diagnostic_failure:CommonFailure|None=None
    def safe_summary(self):
        return {'provider':PROVIDER,'binding_id':BINDING_ID,'version':VERSION,'operation':self.acquisition.operation.value,
            'source_candidates':len(self.candidates),'accepted_source_candidates':sum(c.accepted for c in self.candidates),
            'rejected_source_candidates':sum(not c.accepted for c in self.candidates),'canonical_prices':0,
            'native_product_codes_mapped':sum(c.product is not None and c.product.canonical is CanonicalProduct.PREMIUM_DIESEL for c in self.candidates),
            'issue_counts':dict(Counter(i.code for i in self.issues)),
            'failure_code':self.failure.code.value if self.failure else None,'complete':False,
            'provider_quota_usage':None,'physical_http_exchanges':None,'policy_enforced':False}

def _batch(a,count=0,failure=None):
    scope=AuthoritativeScope(ProviderId(PROVIDER),'','reference' if a.operation is Operation.REFERENCE else 'prices',complete=False)
    status=ProviderStatus(ProviderId(PROVIDER),failure is None,_KINDS[failure.code] if failure else None,
        failure.retry_after_seconds if failure else None)
    return ProviderBatch(scope,status,quarantined_count=count)

def prepare_failure(failure:Failure)->Prepared:
    if type(failure) is not Failure:raise TypeError('Typed NT failure required')
    failure.__post_init__();a=failure.acquisition
    category=(FailureCategory.AUTH if failure.code is ErrorCode.AUTH else FailureCategory.RATE_LIMIT if failure.code is ErrorCode.RATE
        else FailureCategory.COMMUNICATION if failure.code in (ErrorCode.CONNECTION,ErrorCode.TIMEOUT) else FailureCategory.PROVIDER_OR_OTHER)
    code=(FailureCode.AUTHORIZATION if failure.code is ErrorCode.AUTH else FailureCode.THROTTLED if failure.code is ErrorCode.RATE
        else FailureCode.TRANSPORT if failure.code in (ErrorCode.CONNECTION,ErrorCode.TIMEOUT) else FailureCode.MALFORMED_RESPONSE)
    f=CommonFailure(category,code,failure.http_status,retry_after_seconds=failure.retry_after_seconds)
    evidence=ResultEvidence(ScopeKind.UNKNOWN,ScopeKind.UNKNOWN,ResultKind.UNKNOWN,Exhaustion.UNKNOWN,
        None,LossEvidence(None,None),retrieved_at=a.retrieval_finished_at)
    return Prepared(_batch(a,failure=failure),a,failure.body,None,failure=failure,evidence=evidence,diagnostic_failure=f)

def outlet_identifiers(body):
    """Inspect exact outlet membership using the same original price tree."""
    raw=decoded_slot(_parse,body,'nt-prices',_tree_signature)
    return tuple(item.get('FuelOutletIdentifier').value for item in raw.values)


def prepare_prices(body:bytes,reference:Reference,acquisition:Acquisition)->Prepared:
    _acquisition(acquisition,(Operation.POSTCODE,Operation.OUTLETS))
    if type(body) is not bytes or type(reference) is not Reference:raise TypeError('Original bytes and typed NT reference required')
    try:checked=parse_reference(reference.body,reference.acquisition)
    except (TypeError,ValueError):return prepare_failure(Failure(acquisition,ErrorCode.REFERENCE,body))
    if type(checked) is not Reference or not _same(reference,checked) or reference.acquisition.acquisition_id==acquisition.acquisition_id:
        return prepare_failure(Failure(acquisition,ErrorCode.REFERENCE,body))
    try:raw=decoded_slot(_parse,body,'nt-prices',_tree_signature)
    except (ValueError,UnicodeError,RecursionError,InvalidOperation):return prepare_failure(Failure(acquisition,ErrorCode.BODY,body))
    if type(raw) is Object and raw.get('Errors').present:return prepare_failure(Failure(acquisition,ErrorCode.PROVIDER,body))
    if type(raw) is not Array or any(type(o) is not Object or type(o.get('AvailableFuel').value) is not Array for o in raw.values):
        return prepare_failure(Failure(acquisition,ErrorCode.SHAPE,body))
    digest=hashlib.sha256(body).hexdigest();outlets={r.identifier.value:r for r in reference.outlets if r.accepted}
    fuels={r.identifier.value:r for r in reference.fuels if r.accepted}
    unavailable={r.identifier.value for r in reference.unavailability_codes if r.accepted}
    ids=Counter(o.get('FuelOutletIdentifier').value for o in raw.values if type(o.get('FuelOutletIdentifier').value) is str)
    candidates=[];issues=[];invalid_empty_outlets=0
    for i,o in enumerate(raw.values):
        oid=o.get('FuelOutletIdentifier');outlet=outlets.get(oid.value) if type(oid.value) is str else None
        base=[]
        if o.keys()!={'FuelOutletIdentifier','AvailableFuel'}:base.append('missing_or_unsupported_outlet_fields')
        if not _id(oid.value):base.append('invalid_outlet_id')
        elif ids[oid.value]>1:base.append('duplicate_price_outlet')
        if outlet is None:base.append('unmatched_or_rejected_outlet')
        if acquisition.requested_outlets is not None and oid.value not in acquisition.requested_outlets:base.append('outlet_selector_conflict')
        if acquisition.requested_postcode is not None and outlet is not None and outlet.raw.get('Postcode').value!=acquisition.requested_postcode:base.append('postcode_selector_conflict')
        rows=o.get('AvailableFuel').value.values
        duplicates=Counter(r.get('FuelCode').value for r in rows if type(r) is Object and type(r.get('FuelCode').value) is str)
        if not rows:
            issues.extend(Issue('prices',i,e) for e in base)
            invalid_empty_outlets+=bool(base)
            continue # Catalogue-only/empty fuel list says nothing about closure.
        for j,row in enumerate(rows):
            errors=list(base)
            if type(row) is not Object:
                errors.append('malformed_fuel_record');r=Object(())
            else:r=row
            if r.keys()!={'FuelCode','Price','IsAvailable','UnavailableCode','UnavailableEta'}:errors.append('missing_or_unsupported_fuel_fields')
            fc=r.get('FuelCode');fuel=fuels.get(fc.value) if type(fc.value) is str else None
            if not _code(fc.value) or fuel is None:errors.append('unmatched_or_rejected_fuel')
            elif duplicates[fc.value]>1:errors.append('duplicate_outlet_fuel')
            price=r.get('Price');quantity=None
            if type(price.value) is str and NUMBER.fullmatch(price.value) is not None:
                quantity=Decimal(price.value)
            elif price.value!='N/A' or type(price.value) is not str:errors.append('invalid_price_representation')
            available,uc,eta=r.get('IsAvailable'),r.get('UnavailableCode'),r.get('UnavailableEta')
            if type(available.value) is not bool:errors.append('unknown_or_invalid_availability')
            if uc.value is not None and (type(uc.value) is not str or (uc.value!='' and uc.value not in unavailable)):
                errors.append('unknown_or_invalid_unavailability_code')
            if eta.value is not None and type(eta.value) is not str:errors.append('invalid_unavailability_eta')
            if available.value is True and (quantity is None or uc.value not in (None,'') or eta.value not in (None,'')):
                errors.append('available_evidence_conflict')
            if available.value is False and quantity is not None:errors.append('unavailable_numeric_price_uninterpreted')
            row_issues=tuple(Issue('prices',i,e,j) for e in dict.fromkeys(errors));issues.extend(row_issues)
            receipt=Receipt(digest,reference.sha256,acquisition,reference.acquisition,'prices',i,j,
                reference_outlet_index=outlet.receipt.index if outlet else None,
                reference_fuel_index=fuel.receipt.index if fuel else None)
            identity=None if base else NativeStationId(provider=ProviderId(PROVIDER),namespace=NativeStationNamespace(receipt.namespace),raw_id=oid.value)
            product=None
            if fuel is not None:
                canonical=CanonicalProduct.PREMIUM_DIESEL if fc.value=='PD' and fuel.raw.get('Description').value=='Premium Diesel' else None
                product=ProviderProduct(PROVIDER,fc.value,fuel.raw.get('Description').value,canonical,is_search_group=False)
            gates=Candidate.__dataclass_fields__['gates'].default
            if quantity==0:gates+=('numeric_zero_meaning_unresolved',)
            if available.value is not True:gates+=('not_reported_available',)
            if product is None or product.canonical is None:gates+=('canonical_product_unmapped',)
            candidates.append(Candidate(o,row,oid,fc,identity,product,quantity,available,uc,eta,receipt,row_issues,gates))
    loss=sum(not c.accepted for c in candidates)+invalid_empty_outlets
    evidence=ResultEvidence(ScopeKind.SELECTION,ScopeKind.UNKNOWN,ResultKind.SELECTION,Exhaustion.UNKNOWN,
        None,LossEvidence(loss>0,loss),retrieved_at=acquisition.retrieval_finished_at)
    return Prepared(_batch(acquisition,len(candidates)+invalid_empty_outlets),acquisition,body,reference,tuple(candidates),tuple(issues),evidence=evidence)

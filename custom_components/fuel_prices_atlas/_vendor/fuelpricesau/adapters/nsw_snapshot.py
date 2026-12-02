"""FPA-BIND-03 v1: opt-in, content-addressed NSW full identity and PDL decisions.

No network, file IO, clock, price conversion or ranking. Evidence receipts are
immutable private business provenance, not ordinary diagnostic exports. The
legacy/default profile and every canonical price gate remain unchanged.
"""
from collections import Counter
from dataclasses import dataclass,field,fields,is_dataclass,replace
from decimal import Decimal
import hashlib,re

from .._native_client import module as _native_module
_native=_native_module()
(NativeBatch,NativeFailure,NativeField,NativeObject,NativeOperation,NativeDocument)=(
 _native.NativeBatch,_native.NativeFailure,_native.NativeField,_native.NativeObject,
 _native.NativeOperation,_native.NativeDocument)
build_native_batch=_native_module('native_batch').build_native_batch
from ..models import CanonicalProduct,NativeStationId,NativeStationNamespace,ProviderId
from .native_batch import ProductBinding

IDENTITY_ID='fuelcheck.nsw-full.snapshot-identity'
PRODUCT_ID='fuelcheck.nsw-full.exact-PDL'
VERSION='1'
PROVIDER='fuelcheck'
SCOPE='GET /FuelPriceCheck/v2/fuel/prices?states=NSW; stations[].code/state; prices[].stationcode/state/fueltype; one supplied full snapshot'
IDENTIFIER=re.compile(r'(?:0|[1-9][0-9]*)\Z',re.ASCII)
HEX=re.compile(r'[0-9a-f]{64}\Z',re.ASCII)

class BindingError(ValueError):pass

@dataclass(frozen=True,slots=True)
class Evidence:
    location:str
    locator:str
    sha256:str|None=None

EVIDENCE=(
    Evidence('private:NSW recovered full 2026-10-10','original UTF-8 body; date attributed, precise retrieval interval unknown',
        '224faf949540625f5334aaef062d9a0ee22082701afadd7e5845880ed6624d5b'),
    Evidence('private:FPA_Capture_20261019_001/full.body.json','LIVE-05 verified original entity',
        '28f7496a7733578ed12addc36b5557f827714cc48378c13f39001ac716e2e941'),
    Evidence('tools/fpa_nsw_act_bind_02_20261019/DECISION_REPORT.md','D2 FAQ p11; D3 answer (9); document review authority/limits',
        '18bae66754e6a4d7e7c5cef5b995e5f169f259819ec8211da55732a997ca16c0'),
    Evidence('https://www.fairtrading.nsw.gov.au/__data/assets/pdf_file/0010/371683/FuelCheck_API_technical_specs_V1.0.pdf',
        'V1.0, modification 10 June 2016; FAQ p11: PDL/Premium Diesel separately from DL; reviewed extracts, original PDF byte hash unavailable'),
    Evidence('https://www.parliament.nsw.gov.au/parliamentary-business/questions-answers-tracking-details?id=59482',
        'answer 8 June 2017 (9), Q&A Paper 114, 20 June 2017 p2154; reviewed extracts, original bytes unavailable'),
    Evidence('tools/fpa_live_05_20261019/CAPTURE_VERIFICATION_REPORT.md','independent identity/type analysis and unchanged canonical gates',
        '80f16f4259906e0ae7afeddebd4d07d0432f7bb8f08213d33ea4acc23dd36f48'),
)
LIMITATIONS=(
    'Content-addressed snapshot identity only; no physical/global/lifetime identity or migration assertion.',
    'Raw NSW is a checked source-domain marker, never ACT/NSW geographic jurisdiction.',
    'No stationid fallback, cross-snapshot/reference station joins or authoritative absence.',
    'PDL terminology is documentary; current provider reference-data corroboration remains outstanding.',
    'No currency, numeric scale, denominator, source-unit, source-time, freshness or availability inference.',
    'No permission for legacy-key admission; missing-unit/time/geography and exact-price gates remain active.')
PDL_RULE=ProductBinding(code='PDL',name='Premium Diesel',canonical=CanonicalProduct.PREMIUM_DIESEL,
    evidence=PRODUCT_ID+':v'+VERSION+'; BIND-02 D2 FAQ p11 / D3 answer (9); current reference outstanding',
    is_search_group=False)

def primitive_reference(value):
    """Only primitive nonnegative int; no equality, str-wrapper or numeric cast."""
    if type(value) is not int or value<0:return None
    return str(value)

def primitive_code(value):return type(value) is str and IDENTIFIER.fullmatch(value) is not None

def _same(a,b):
    # Native dataclass equality alone equates Decimal tuples/numeric types.
    if type(a) is not type(b):return False
    if type(a) is Decimal:return a.as_tuple()==b.as_tuple()
    if type(a) is tuple:return len(a)==len(b) and all(_same(x,y) for x,y in zip(a,b))
    if is_dataclass(a):return all(_same(getattr(a,f.name),getattr(b,f.name)) for f in fields(a))
    return a==b

def snapshot_digest(batch):
    if type(batch) is not NativeBatch or type(batch.raw_text) is not str:raise BindingError('typed_full_snapshot_required')
    return hashlib.sha256(batch.raw_text.encode('utf-8')).hexdigest()

def _source_check(batch,operation):
    if type(batch) is not NativeBatch or batch.acquisition.provider!=PROVIDER or batch.acquisition.operation is not operation:
        raise BindingError('provider_operation_domain_mismatch')
    rebuilt=build_native_batch(NativeDocument.parse(batch.raw_text),batch.acquisition)
    if not _same(batch,rebuilt):raise BindingError('native_snapshot_text_disagreement')

def _domain_ok(raw):
    # Unspecified new identity-domain claims need a later explicit policy.
    return not any(raw.field(key).present for key in ('provider','namespace','native_namespace','domain'))

def _scope_ok(batch):
    for raw in (batch.acquisition.scope.requested,batch.payload):
        for key in ('state','states'):
            value=raw.field(key)
            if value.present and (type(value.value) is not str or value.value!='NSW'):return False
    claim=batch.acquisition.scope.returned_claim
    if claim.present and type(claim.value) is not NativeObject:return False
    if claim.present and type(claim.value) is NativeObject:
        for key in ('state','states'):
            value=claim.value.field(key)
            if value.present and (type(value.value) is not str or value.value!='NSW'):return False
    return _domain_ok(batch.payload)

@dataclass(frozen=True,slots=True)
class Provenance:
    binding_id:str
    version:str
    provider:str
    field_scope:str
    snapshot_sha256:str
    namespace:str
    evidence:tuple[Evidence,...]=field(repr=False)
    limitations:tuple[str,...]=field(repr=False)
    confidence:str
    reference_sha256:str|None=None
    current_reference_corroborated:bool=False

@dataclass(frozen=True,slots=True)
class IdentityDecision:
    collection:str
    source_index:int
    native_reference:NativeField=field(repr=False)
    catalogue_code:NativeField=field(repr=False)
    catalogue_index:int|None
    identity:NativeStationId|None=field(repr=False)
    reason:str|None
    provenance:Provenance=field(repr=False)

@dataclass(frozen=True,slots=True)
class ProductDecision:
    source_index:int
    native_code:NativeField=field(repr=False)
    canonical:CanonicalProduct|None
    reason:str|None
    provenance:Provenance=field(repr=False)

@dataclass(frozen=True,slots=True)
class SnapshotDecisions:
    stations:tuple[IdentityDecision,...]=field(repr=False)
    prices:tuple[IdentityDecision,...]=field(repr=False)
    products:tuple[ProductDecision,...]=field(repr=False) # Price-row mapping decisions.
    product_allowed:bool
    product_reason:str|None
    def safe_summary(self):
        def counts(rows,key):return dict(Counter(getattr(row,key) or 'accepted' for row in rows))
        return {'identity_binding':IDENTITY_ID,'product_binding':PRODUCT_ID,'version':VERSION,
            'station_identity':counts(self.stations,'reason'),'price_association':counts(self.prices,'reason'),
            'price_product':counts(self.products,'reason'),'current_reference_corroborated':False,
            'canonical_publication_authorised':False}

@dataclass(frozen=True,slots=True)
class NSWSnapshotPolicy:
    snapshot_sha256:str
    binding_id:str=field(default=IDENTITY_ID,init=False)
    version:str=field(default=VERSION,init=False)
    def __post_init__(self):
        if type(self.snapshot_sha256) is not str or HEX.fullmatch(self.snapshot_sha256) is None:
            raise BindingError('invalid_snapshot_digest')
    @property
    def namespace(self):return 'fuelcheck.nsw-full.snapshot.v1.'+self.snapshot_sha256
    def validate_bindings(self,b):
        from .nsw_act_full import NSW_ACT_FULL_BINDINGS
        if (b.provider!=PROVIDER or b.namespace!=self.namespace or b.identity_evidence!=IDENTITY_ID+':v1'
            or b.association_evidence!=IDENTITY_ID+':v1' or b.products!=(PDL_RULE,)
            or b.legacy_namespace_exclusive is not False or b.jurisdictions!=()
            or b.time_evidence is not None or b.time_meaning is not None):
            raise BindingError('v1_is_identity_product_only_cannot_enable_publication')
        original=replace(b,namespace=None,identity_evidence=None,products=(),snapshot_policy=None,
            association_evidence=NSW_ACT_FULL_BINDINGS.association_evidence)
        if original!=NSW_ACT_FULL_BINDINGS:
            raise BindingError('v1_cannot_override_other_profile_interpretations')
    def resolve(self,batch,reference=None):
        _source_check(batch,NativeOperation.PRICES_FULL)
        if snapshot_digest(batch)!=self.snapshot_sha256:raise BindingError('snapshot_policy_not_transferable')
        if reference is not None:_source_check(reference,NativeOperation.REFERENCE)
        sources=(batch,) if reference is None else (batch,reference)
        native_loss=any(s.rejections.had_rejections for s in sources)
        scope_ok=all(_scope_ok(s) for s in sources)
        if reference is not None and any(not _domain_ok(r.raw) or type(r.jurisdiction.value) is not str
            or r.jurisdiction.value!='NSW' for r in reference.stations):scope_ok=False
        ref_hash=snapshot_digest(reference) if reference is not None else None
        identity_provenance=Provenance(IDENTITY_ID,VERSION,PROVIDER,SCOPE,self.snapshot_sha256,self.namespace,
            EVIDENCE,LIMITATIONS,'VERIFIED snapshot-local representation/association; not canonical admission',ref_hash)
        product_provenance=replace(identity_provenance,binding_id=PRODUCT_ID,
            field_scope='prices[].fueltype exact primitive PDL; supplied full/reference fueltypes[].code/name/group evidence',
            confidence='VERIFIED narrow documentary terminology; CONDITIONAL current reference')
        codes=[r.code.value for r in batch.stations]
        # Any malformed/duplicate catalogue code invalidates the identity scope;
        # no normalization is used to rescue a padded/leading-zero alias.
        valid_catalogue=all(primitive_code(c) for c in codes) and len(set(codes))==len(codes)
        global_reason=('native_extraction_loss' if native_loss else 'source_domain_conflict' if not scope_ok
            else 'catalogue_identity_not_unique_canonical_ascii_decimal' if not valid_catalogue else None)
        station_rows=[];catalogue={}
        for r in batch.stations:
            reason=global_reason
            if reason is None and (not _domain_ok(r.raw) or type(r.jurisdiction.value) is not str or r.jurisdiction.value!='NSW'):
                reason='station_raw_domain_or_state_conflict'
            identity=None if reason else NativeStationId(provider=ProviderId(PROVIDER),
                namespace=NativeStationNamespace(self.namespace),raw_id=r.code.value)
            decision=IdentityDecision('stations',r.source_index,r.code,r.code,r.source_index,identity,reason,identity_provenance)
            station_rows.append(decision)
            if identity is not None:catalogue[r.code.value]=decision
        # Invalid canonical-string price refs still collide diagnostically with
        # int refs, preventing a mixed-representation duplicate from winning.
        def diagnostic_key(r):
            v=r.station_code.value
            code=primitive_reference(v)
            if code is None and primitive_code(v):code=v
            return (code,r.product_code.value) if code is not None else None
        duplicates=Counter(diagnostic_key(r) for r in batch.prices)
        price_rows=[]
        for r in batch.prices:
            code=primitive_reference(r.station_code.value);station=catalogue.get(code)
            reason=global_reason
            key=diagnostic_key(r)
            if reason is None and key is not None and duplicates[key]>1:reason='duplicate_station_product_alias'
            if reason is None and code is None:reason='price_reference_not_primitive_nonnegative_integer'
            if reason is None and station is None:reason='orphan_or_rejected_catalogue_identity'
            if reason is None and (not _domain_ok(r.raw) or type(r.jurisdiction.value) is not str or r.jurisdiction.value!='NSW'):
                reason='price_raw_domain_or_state_conflict'
            price_rows.append(IdentityDecision('prices',r.source_index,r.station_code,
                station.catalogue_code if station else NativeField(False),station.catalogue_index if station else None,
                station.identity if reason is None else None,reason,identity_provenance))
        records=[r for s in sources for r in s.products if r.code.value=='PDL']
        product_reason='native_extraction_loss' if native_loss else 'source_domain_conflict' if not scope_ok else None
        if product_reason is None and any(s.payload.field('fueltypes').present for s in sources) and not records:
            product_reason='supplied_catalogue_missing_exact_PDL'
        if product_reason is None and len(records)>1:product_reason='duplicate_PDL_catalogue_code'
        if product_reason is None and any(r.code.value!='PDL' and r.raw.field('name').value=='Premium Diesel' for s in sources for r in s.products):
            product_reason='ambiguous_Premium_Diesel_catalogue_code'
        for r in records:
            name=r.raw.field('name');group=r.raw.field('is_search_group')
            if (type(r.code.value) is not str or type(name.value) is not str or name.value!='Premium Diesel'
                or (group.present and group.value is not False) or not _domain_ok(r.raw)
                or any(k not in ('code','name','is_search_group') for k,_ in r.raw.members)):
                product_reason='PDL_catalogue_conflict_or_uninterpreted_nature'
        product_rows=tuple(ProductDecision(r.source_index,r.product_code,
            CanonicalProduct.PREMIUM_DIESEL if type(r.product_code.value) is str and r.product_code.value=='PDL' and product_reason is None else None,
            product_reason if type(r.product_code.value) is str and r.product_code.value=='PDL' else 'not_exact_PDL',product_provenance)
            for r in batch.prices)
        return SnapshotDecisions(tuple(station_rows),tuple(price_rows),product_rows,product_reason is None,product_reason)

def prepare_nsw_snapshot(source:NativeBatch|NativeFailure,*,reference:NativeBatch|None=None):
    """Opt-in v1 integration; default prepare_nsw_act_full remains unchanged."""
    from .nsw_act_full import NSW_ACT_FULL_BINDINGS
    from .native_batch import adapt_batch,adapt_failure
    if type(source) is NativeFailure:
        if source.acquisition.provider!=PROVIDER or source.acquisition.operation is not NativeOperation.PRICES_FULL:
            raise BindingError('provider_operation_domain_mismatch')
        if reference is not None:raise BindingError('failure_cannot_merge_reference')
        return adapt_failure(source)
    policy=NSWSnapshotPolicy(snapshot_digest(source))
    bindings=replace(NSW_ACT_FULL_BINDINGS,namespace=policy.namespace,identity_evidence=IDENTITY_ID+':v1',
        association_evidence=IDENTITY_ID+':v1',products=(PDL_RULE,),snapshot_policy=policy)
    return adapt_batch(source,bindings,reference=reference)

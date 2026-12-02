"""Opt-in documentary basis receipts, not emitted response fields.

The mechanism is provider-neutral; the closed approval catalogue currently has
one authority. Receipts are consistency evidence, not signatures or proof of an
HTTP acquisition. Adapters must re-read originals before issuing them. No
runtime registration, caller-supplied authority approval, transport or clock.
"""
from .timezones import _utc_instant, _same_instant
from dataclasses import dataclass,field,fields
from datetime import datetime
from decimal import Decimal
import hashlib,json,re
from ._validation_context import receipt_digest

VIC_AUTHORITY_SHA256='ca35f38308ec6bf6432fe356b3c915993cb14f10c84e96ed246d7a95feb0c110'
VIC_LOCATOR='Fair Fuel Open Data API Documentation; section 7.4.5 p16; product scope section 7.7.6 p27'
VIC_VERSION='1.0; 7 October 2025'
VIC_OPERATION='GET /open-data/v1/fuel/prices'
VIC_PRICE_FIELD='fuelPriceDetails[].fuelPrices[].price'
# Immutable transcriptions of the approved authority, not observations.
VIC_PRODUCTS=(('U91','u91'),('P95','p95'),('P98','p98'),('DSL','diesel'),
    ('PDSL','premium_diesel'),('E10','e10'),('E85','e85'),('B20','b20'),
    ('LPG','lpg'),('LNG','lng'),('CNG','cng'))

def _hash(v):return type(v) is str and re.fullmatch('[0-9a-f]{64}',v) is not None
def _text(v):return type(v) is str and bool(v) and v==v.strip() and v.isprintable()
def _amount(v):
    if type(v) not in (int,Decimal):return False
    d=Decimal(v)
    if not d.is_finite() or d<0 or d>Decimal('9999.9'):return False
    t=d.as_tuple();extra=max(0,-t.exponent-1)
    return not extra or all(x==0 for x in t.digits[-extra:])
def same_amount(a,b):
    return type(a) is type(b) and (a.as_tuple()==b.as_tuple() if type(a) is Decimal else a==b)

@dataclass(frozen=True,slots=True,kw_only=True)
class ProviderDeclarationReceipt:
    receipt_sha256:str
    receipt_version:int
    binding_id:str
    binding_version:str
    authority_kind:str
    authority_locator:str
    authority_version:str
    authority_sha256:str
    provider:str
    operation:str
    source_price_field:str
    product_scope:tuple[str,...]
    native_product:str
    namespace:str
    station_id:str=field(repr=False)
    acquisition_id:str=field(repr=False)
    source_snapshots:tuple[tuple[str,str],...]=field(repr=False)
    record_path:tuple[int,int]
    source_amount:int|Decimal=field(repr=False)
    source_timestamp:str=field(repr=False)
    retrieval_started_at:datetime|None
    retrieval_finished_at:datetime|None
    currency:str
    multiplier:Decimal
    denominator_quantity:Decimal
    denominator_unit:str

    def __post_init__(self):self.validate()

    @classmethod
    def issue(cls,**values):
        """Integrity seal, not a provider signature or authority approval."""
        return cls(receipt_sha256=_digest(values),**values)

    def validate(self):
        from .exact_prices import ExactPriceError,aware
        fixed={'binding_id':'servo-saver-vic.aud-cents-per-litre','binding_version':'1',
            'authority_kind':'documented_consumer_contract','authority_locator':VIC_LOCATOR,
            'authority_version':VIC_VERSION,'authority_sha256':VIC_AUTHORITY_SHA256,
            'provider':'servo_saver_vic','operation':VIC_OPERATION,'source_price_field':VIC_PRICE_FIELD,
            'currency':'AUD','denominator_unit':'L'}
        if type(self.receipt_version) is not int or self.receipt_version!=1 or any(
            type(getattr(self,k)) is not str or getattr(self,k)!=v for k,v in fixed.items()):
            raise ExactPriceError('Unsupported documentary authority or scope')
        if (type(self.product_scope) is not tuple or any(type(v) is not str for v in self.product_scope)
            or self.product_scope!=tuple(k for k,_ in VIC_PRODUCTS) or type(self.native_product) is not str
            or self.native_product not in self.product_scope):
            raise ExactPriceError('Unsupported documentary product scope')
        for v in (self.namespace,self.station_id,self.acquisition_id,self.source_timestamp):
            if not _text(v):raise ExactPriceError('Invalid documentary source reference')
        if (type(self.source_snapshots) is not tuple or len(self.source_snapshots) not in (3,4)
            or any(type(p) is not tuple or len(p)!=2 or type(p[0]) is not str or not _hash(p[1]) for p in self.source_snapshots)
            or tuple(p[0] for p in self.source_snapshots)!=('fuelPriceDetails','fuelStations','fuelTypes')+
                (('brands',) if len(self.source_snapshots)==4 else ())):
            raise ExactPriceError('Invalid documentary snapshot provenance')
        if self.namespace!='servo_saver_vic.stations.v1.'+self.source_snapshots[1][1]:
            raise ExactPriceError('Documentary namespace conflict')
        if type(self.record_path) is not tuple or len(self.record_path)!=2 or any(type(i) is not int or i<0 for i in self.record_path):
            raise ExactPriceError('Invalid documentary record path')
        if not _amount(self.source_amount):raise ExactPriceError('Unsupported documentary native quantity')
        for name,value in (('multiplier','0.01'),('denominator_quantity','1')):
            d=getattr(self,name)
            if type(d) is not Decimal or d.as_tuple()!=Decimal(value).as_tuple():
                raise ExactPriceError('Unsupported documentary scale or denominator')
        a,b=self.retrieval_started_at,self.retrieval_finished_at
        if (a is None)!=(b is None):raise ExactPriceError('Partial documentary acquisition interval')
        if a is not None:
            aware(a);aware(b)
            if _utc_instant(a)>_utc_instant(b):raise ExactPriceError('Reversed documentary acquisition interval')
        if not _hash(self.receipt_sha256) or self.receipt_sha256!=receipt_digest(self,{f.name:getattr(self,f.name)
            for f in fields(ProviderDeclarationReceipt) if f.name!='receipt_sha256'},_digest):
            raise ExactPriceError('Documentary receipt integrity conflict')

    def validate_provenance(self,p):
        from .exact_prices import ExactPriceError
        self.validate()
        if (p.provider!=self.provider or p.namespace!=self.namespace or p.station_id!=self.station_id
            or p.native_product!=self.native_product or p.acquisition_id!=self.acquisition_id
            or p.source_index!=self.record_path[0] or p.source_collection!='fuelPriceDetails'
            or p.encoding_id!=self.binding_id or p.encoding_version!=self.binding_version
            or not same_amount(p.source_amount,self.source_amount)
            or p.source_unit.present or p.source_currency.present
            or not p.source_timestamp.present or p.source_timestamp.value!=self.source_timestamp
            or p.multiplier.as_tuple()!=self.multiplier.as_tuple()
            or p.encoding_basis.currency!=self.currency or p.encoding_basis.denominator_unit!=self.denominator_unit
            or p.encoding_basis.denominator_quantity.as_tuple()!=self.denominator_quantity.as_tuple()
            or self.retrieval_started_at is None or not _same_instant(p.retrieval_started_at,self.retrieval_started_at)
            or not _same_instant(p.retrieval_finished_at,self.retrieval_finished_at)):
            raise ExactPriceError('Documentary provenance conflict or missing acquisition evidence')

    def validate_observation(self,o):
        from .exact_prices import ExactPriceError
        from .models import TemporalClass
        self.validate_provenance(o.provenance)
        if (o.temporal_class is not TemporalClass.DELAYED or o.product.is_search_group
            or o.product.canonical is None or o.product.canonical.value!=dict(VIC_PRODUCTS)[self.native_product]):
            raise ExactPriceError('Documentary product or delayed-publication conflict')

def _digest(values):
    from .exact_prices import ExactPriceError
    def tagged(v):
        if type(v) is Decimal:return {'type':'Decimal','text':str(v)}
        if type(v) is datetime:return {'type':'datetime','text':v.isoformat()}
        if type(v) is tuple:return [tagged(x) for x in v]
        if type(v) in (str,int,type(None)):return v
        raise ExactPriceError('Invalid documentary receipt value')
    encoded=json.dumps({k:tagged(v) for k,v in values.items()},sort_keys=True,separators=(',',':'),ensure_ascii=True)
    return hashlib.sha256(encoded.encode('ascii')).hexdigest()


"""Opt-in document-declared basis step on the existing VIC preparation path.

Re-reads original immutable bytes. Does not approve namespace, geography, source
time/freshness or availability and does not construct a canonical observation.
Documentary unit receipts retain v1. Metadata selection follows the approved
station policy while every receipt remains bound to original source bytes.
"""
from dataclasses import dataclass,field,fields
from . import servo_saver_vic as vic
from ._offline_json import same
from ..exact_declarations import (ProviderDeclarationReceipt,VIC_AUTHORITY_SHA256,
    VIC_LOCATOR,VIC_VERSION,VIC_OPERATION,VIC_PRICE_FIELD,VIC_PRODUCTS)
from ..exact_prices import ExactPriceError
from decimal import Decimal

@dataclass(frozen=True,slots=True)
class BasisDecision:
    record_path:tuple[int,int]
    receipt:ProviderDeclarationReceipt|None=field(repr=False)
    rejection_codes:tuple[str,...]
    remaining_gates:tuple[str,...]

@dataclass(frozen=True,slots=True)
class DocumentedBasisPreparation:
    decisions:tuple[BasisDecision,...]=field(repr=False)
    def safe_summary(self):
        from collections import Counter
        return {'candidates':len(self.decisions),'basis_accepted':sum(d.receipt is not None for d in self.decisions),
            'basis_rejected':sum(d.receipt is None for d in self.decisions),
            'basis_rejections':dict(Counter(k for d in self.decisions for k in d.rejection_codes)),
            'remaining_gates':dict(Counter(k for d in self.decisions for k in d.remaining_gates)),
            'canonical_prices':0}

def prepare_documented_basis(prepared:vic.Prepared)->DocumentedBasisPreparation:
    if type(prepared) is not vic.Prepared or type(prepared.source) is not vic.Document:
        raise ExactPriceError('Original Victorian preparation required')
    if len(prepared.references) not in (2,3):raise ExactPriceError('Original Victorian references required')
    try:
        refs=prepared.references
        fresh=vic.prepare_prices(prepared.source,stations=refs[0],types=refs[1],brands=refs[2] if len(refs)==3 else None)
        if fresh.diagnostic_failure is not None or len(fresh.candidates)!=len(prepared.candidates):
            raise ExactPriceError('Victorian source revalidation failed')
        # Do not recursively compare the same multi-MiB source body thousands of
        # times through each receipt. Source documents were checked against
        # decoder-minted originals above (re-parsed outside a validation scope).
        for c,expected in zip(prepared.candidates,fresh.candidates,strict=True):
            if type(c) is not vic.Candidate or any(not same(getattr(c,f.name),getattr(expected,f.name))
                for f in fields(vic.Candidate) if f.name!='receipt'):
                raise ExactPriceError('Victorian candidate changed after preparation')
            c.receipt.__post_init__()
            if (any(not same(getattr(c.receipt,f.name),getattr(expected.receipt,f.name))
                for f in fields(vic.Receipt) if f.name!='sources') or len(c.receipt.sources)!=1+len(refs)
                or any(a is not b for a,b in zip(c.receipt.sources,(prepared.source,*refs),strict=True))):
                raise ExactPriceError('Victorian receipt changed after preparation')
        decisions=[]
        for c in fresh.candidates:
            r=c.receipt;codes=[i.code for i in c.issues]
            if c.quantity is None:codes.append('missing_or_null_numeric_quantity')
            if c.product is None or c.product.canonical is None:codes.append('unsupported_documentary_product')
            receipt=None
            if not codes:
                a=prepared.source.acquisition
                receipt=ProviderDeclarationReceipt.issue(receipt_version=1,
                    binding_id='servo-saver-vic.aud-cents-per-litre',binding_version='1',
                    authority_kind='documented_consumer_contract',authority_locator=VIC_LOCATOR,
                    authority_version=VIC_VERSION,authority_sha256=VIC_AUTHORITY_SHA256,provider=vic.PROVIDER,
                    operation=VIC_OPERATION,source_price_field=VIC_PRICE_FIELD,product_scope=tuple(k for k,_ in VIC_PRODUCTS),
                    native_product=c.product.native_code,namespace=c.identity.namespace,station_id=c.identity.raw_id,
                    acquisition_id=a.acquisition_id,source_snapshots=tuple((d.acquisition.operation.value,d.sha256) for d in r.sources),
                    record_path=(r.index,r.fuel_index),source_amount=c.source_amount.value,source_timestamp=c.source_timestamp.value,
                    retrieval_started_at=a.retrieval_started_at,retrieval_finished_at=a.retrieval_finished_at,
                    currency='AUD',multiplier=Decimal('0.01'),denominator_quantity=Decimal('1'),denominator_unit='L')
            gates=tuple(g for g in c.gates if g!='missing_unit_provenance_compatibility' or receipt is None)
            if prepared.source.acquisition.retrieval_started_at is None:gates+=('original_acquisition_interval_missing',)
            decisions.append(BasisDecision((r.index,r.fuel_index),receipt,tuple(dict.fromkeys(codes)),gates))
        return DocumentedBasisPreparation(tuple(decisions))
    except (ValueError,TypeError,AttributeError,IndexError,ArithmeticError):
        raise ExactPriceError('Victorian documentary basis validation failed') from None

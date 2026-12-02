
from __future__ import annotations
from dataclasses import dataclass
from .models import CanonicalProduct, NativeProductCode, ProviderId, ProviderProduct

@dataclass(frozen=True, slots=True)
class ProductMapping:
    provider: ProviderId
    native_code: NativeProductCode
    native_name: str
    canonical: CanonicalProduct | None
    evidence: str

# Conservative national vocabulary. Mapping is by explicit provider identity/code,
# never by loose substring guessing.
NATIONAL_PRODUCTS = frozenset({
    CanonicalProduct.U91, CanonicalProduct.E10, CanonicalProduct.P95, CanonicalProduct.P98,
    CanonicalProduct.E85, CanonicalProduct.DIESEL, CanonicalProduct.PREMIUM_DIESEL,
    CanonicalProduct.B20, CanonicalProduct.LPG, CanonicalProduct.CNG,
    CanonicalProduct.LNG, CanonicalProduct.HYDROGEN,
})

def normalise_product(provider: ProviderId, native_code: str, native_name: str,
                      mappings: dict[tuple[str,str], CanonicalProduct]) -> ProviderProduct:
    """Lossless provider product normalisation.

    A canonical match is attached only when an explicit provider/code mapping exists.
    Unknown/new products retain native code/name and canonical=None.
    """
    key=(str(provider),str(native_code))
    return ProviderProduct(
        provider=provider,
        native_code=NativeProductCode(str(native_code)),
        native_name=native_name,
        canonical=mappings.get(key),
    )

def canonical_matches(product: ProviderProduct, requested: CanonicalProduct) -> bool:
    return product.canonical is requested

def group_products(products: list[ProviderProduct]) -> dict[CanonicalProduct, tuple[ProviderProduct,...]]:
    out: dict[CanonicalProduct,list[ProviderProduct]]={}
    for p in products:
        if p.canonical is not None:
            out.setdefault(p.canonical,[]).append(p)
    return {k:tuple(v) for k,v in out.items()}

from __future__ import annotations
from dataclasses import dataclass
from .models import CanonicalProduct, NativeProductCode, ProviderId, ProviderProduct

@dataclass(frozen=True, slots=True)
class ProductMapResult:
    product: ProviderProduct | None
    unknown_native_code: NativeProductCode | None = None

    @property
    def mapped(self) -> bool:
        return self.product is not None

def map_product(provider: ProviderId, native_code: str, native_name: str,
                mapping: dict[str, CanonicalProduct]) -> ProductMapResult:
    """Map only explicit provider reference-data/canonical mappings.

    Unknown codes remain unknown; FPA must not infer equivalence from names.
    """
    code=NativeProductCode(native_code)
    canonical=mapping.get(native_code)
    if canonical is None:
        return ProductMapResult(None,code)
    return ProductMapResult(ProviderProduct(provider,code,native_name,canonical))

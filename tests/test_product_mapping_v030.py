from fuelpricesau.models import CanonicalProduct, ProviderId
from fuelpricesau.product_mapping import map_product

PID=ProviderId("test")

def test_explicit_native_mapping_is_canonicalised():
    r=map_product(PID,"P95","Premium Unleaded 95",{"P95":CanonicalProduct.P95})
    assert r.mapped
    assert r.product.canonical is CanonicalProduct.P95

def test_unknown_code_is_not_guessed_from_name():
    r=map_product(PID,"NEW95","Premium Unleaded 95",{})
    assert not r.mapped
    assert str(r.unknown_native_code)=="NEW95"

def test_similar_name_cannot_override_explicit_mapping():
    r=map_product(PID,"X","Looks like diesel",{"X":CanonicalProduct.U91})
    assert r.product.canonical is CanonicalProduct.U91

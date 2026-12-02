
from fuelpricesau.models import CanonicalProduct, ProviderId
from fuelpricesau.product_normalisation import NATIONAL_PRODUCTS, canonical_matches, group_products, normalise_product

MAP={
 ("fuelcheck","U91"):CanonicalProduct.U91,
 ("fuelcheck","E10"):CanonicalProduct.E10,
 ("fuelcheck","P95"):CanonicalProduct.P95,
 ("fuelcheck","P98"):CanonicalProduct.P98,
 ("fpd_qld","1"):CanonicalProduct.U91,
 ("fpd_qld","2"):CanonicalProduct.E10,
 ("fpd_sa","14"):CanonicalProduct.PREMIUM_DIESEL,
}

def test_core_national_vocabulary_contains_officially_evidenced_fuels():
    expected={CanonicalProduct.U91,CanonicalProduct.E10,CanonicalProduct.P95,CanonicalProduct.P98,
              CanonicalProduct.E85,CanonicalProduct.DIESEL,CanonicalProduct.PREMIUM_DIESEL,
              CanonicalProduct.B20,CanonicalProduct.LPG,CanonicalProduct.CNG,
              CanonicalProduct.LNG,CanonicalProduct.HYDROGEN}
    assert expected <= NATIONAL_PRODUCTS

def test_explicit_provider_code_maps_to_canonical():
    p=normalise_product(ProviderId("fuelcheck"),"U91","Unleaded 91",MAP)
    assert p.canonical is CanonicalProduct.U91
    assert str(p.native_code)=="U91"

def test_unknown_provider_product_survives_without_release_blocker():
    p=normalise_product(ProviderId("fuelcheck"),"NEW42","Future Biofuel 42",MAP)
    assert p.canonical is None
    assert str(p.native_code)=="NEW42"
    assert p.native_name=="Future Biofuel 42"

def test_name_similarity_does_not_guess_mapping():
    p=normalise_product(ProviderId("unknown"),"X","Premium Unleaded 98-ish",MAP)
    assert p.canonical is None

def test_same_human_fuel_can_have_different_native_codes_by_provider():
    a=normalise_product(ProviderId("fuelcheck"),"U91","Unleaded 91",MAP)
    b=normalise_product(ProviderId("fpd_qld"),"1","Unleaded 91",MAP)
    assert a.canonical is b.canonical is CanonicalProduct.U91
    assert str(a.native_code)!=str(b.native_code)

def test_premium_diesel_is_not_collapsed_into_diesel():
    p=normalise_product(ProviderId("fpd_sa"),"14","Premium Diesel",MAP)
    assert p.canonical is CanonicalProduct.PREMIUM_DIESEL
    assert p.canonical is not CanonicalProduct.DIESEL

def test_e10_is_not_collapsed_into_u91():
    p=normalise_product(ProviderId("fuelcheck"),"E10","E10",MAP)
    assert p.canonical is CanonicalProduct.E10
    assert p.canonical is not CanonicalProduct.U91

def test_grouping_only_groups_explicitly_mapped_products():
    products=[
      normalise_product(ProviderId("fuelcheck"),"U91","Unleaded 91",MAP),
      normalise_product(ProviderId("fpd_qld"),"1","Unleaded 91",MAP),
      normalise_product(ProviderId("fuelcheck"),"NEW42","Future Fuel",MAP),
    ]
    g=group_products(products)
    assert len(g[CanonicalProduct.U91])==2
    assert all(p.canonical is not None for group in g.values() for p in group)

def test_canonical_search_match_is_exact_not_family_guess():
    p=normalise_product(ProviderId("fuelcheck"),"P95","Premium 95",MAP)
    assert canonical_matches(p,CanonicalProduct.P95)
    assert not canonical_matches(p,CanonicalProduct.P98)

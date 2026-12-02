from fuelpricesau.national_readiness import NATIONAL_READINESS, JurisdictionReadiness, default_enableable, row_for

def test_all_eight_jurisdictions_are_explicit():
    assert {r.jurisdiction for r in NATIONAL_READINESS} == {"NSW","ACT","VIC","QLD","SA","WA","TAS","NT"}

def test_tas_routes_to_fuelcheck_and_is_verified():
    r=row_for("TAS")
    assert str(r.provider)=="fuelcheck"
    assert r.state is JurisdictionReadiness.VERIFIED
    assert default_enableable("TAS")

def test_wa_is_visible_but_not_default_ready():
    r=row_for("WA")
    assert str(r.provider)=="wa_fuelwatch"
    assert r.state is JurisdictionReadiness.PARTIAL
    assert not default_enableable("WA")
    assert any("automated" in x for x in r.unresolved)

def test_nt_is_visible_but_requires_machine_feed_evidence():
    r=row_for("NT")
    assert str(r.provider)=="nt_myfuel"
    assert r.state is JurisdictionReadiness.PARTIAL
    assert not default_enableable("NT")
    assert any("machine feed" in x for x in r.unresolved)

def test_wa_retains_tomorrow_semantics():
    assert any("today/tomorrow" in x for x in row_for("WA").confirmed)

from fuelpricesau.national_readiness import NATIONAL_READINESS, JurisdictionReadiness, default_enableable, row_for

def test_all_current_fpa_jurisdictions_are_visible():
    assert {"NSW","ACT","QLD","SA","VIC"}.issubset({r.jurisdiction for r in NATIONAL_READINESS})

def test_nsw_and_act_are_verified():
    assert row_for("NSW").state is JurisdictionReadiness.VERIFIED
    assert row_for("ACT").state is JurisdictionReadiness.VERIFIED
    assert default_enableable("NSW") and default_enableable("ACT")

def test_pending_authority_states_are_not_default_enableable():
    for j in ("QLD","SA","VIC"):
        assert row_for(j).state is JurisdictionReadiness.AWAITING_AUTHORITY
        assert not default_enableable(j)

def test_act_routes_to_fuelcheck_but_remains_act():
    r=row_for("ACT")
    assert r.jurisdiction=="ACT"
    assert str(r.provider)=="fuelcheck"

def test_victoria_keeps_publication_delay_distinct():
    r=row_for("VIC")
    assert "24 h publication delay" in r.data_access
    assert any("quota" in x for x in r.unresolved)

def test_sa_retains_audit_question():
    assert any("audit" in x for x in row_for("SA").unresolved)

def test_qld_does_not_claim_credentials_confirmed():
    assert row_for("QLD").credential_model.startswith("intended:")

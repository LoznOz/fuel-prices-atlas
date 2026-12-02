from fuelpricesau.national_readiness import JurisdictionReadiness, row_for

def test_wa_stays_partial_until_authority_confirmation():
    assert row_for("WA").state is JurisdictionReadiness.PARTIAL

def test_nt_stays_partial_until_machine_access_confirmed():
    assert row_for("NT").state is JurisdictionReadiness.PARTIAL

def test_wa_credential_requirement_remains_unresolved():
    assert "yet" in row_for("WA").credential_model.lower()

def test_nt_does_not_claim_public_developer_api():
    assert "developer" not in row_for("NT").data_access.lower()

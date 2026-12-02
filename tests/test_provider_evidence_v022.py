from fuelpricesau.models import ProviderId
from fuelpricesau.provider_evidence import EvidenceGateState, EvidenceItem, EvidenceKind, ProviderEvidenceGate
from fuelpricesau.provider_readiness import VIC_SERVO_SAVER_GATE, readiness_summary

def test_victoria_partial_pending_answers():
    assert VIC_SERVO_SAVER_GATE.state is EvidenceGateState.PARTIAL
    assert not VIC_SERVO_SAVER_GATE.may_enable_by_default()
    assert VIC_SERVO_SAVER_GATE.unresolved_keys == {
        "individual_credentials","derived_results","open_source_distribution","operational_rate_limit"}

def test_complete_evidence_closes_gate():
    g=ProviderEvidenceGate(ProviderId("x"),frozenset({"a","b"}),(
        EvidenceItem("a",EvidenceKind.OFFICIAL_DOCUMENTATION,True,"doc"),
        EvidenceItem("b",EvidenceKind.AUTHORITY_REPLY,True,"reply")))
    assert g.state is EvidenceGateState.CLOSED and g.may_enable_by_default()

def test_blocker_wins():
    g=ProviderEvidenceGate(ProviderId("x"),frozenset({"a"}),(
        EvidenceItem("a",EvidenceKind.OFFICIAL_DOCUMENTATION,True,"doc"),),
        blocker="terms prohibit intended use")
    assert g.state is EvidenceGateState.BLOCKED and not g.may_enable_by_default()

def test_observation_does_not_confirm_unrelated_requirement():
    g=ProviderEvidenceGate(ProviderId("x"),frozenset({"legal_permission"}),(
        EvidenceItem("rate_seen",EvidenceKind.OBSERVATION,True,"observed"),))
    assert g.state is EvidenceGateState.PARTIAL
    assert "legal_permission" in g.unresolved_keys

def test_summary_explicit():
    s=readiness_summary(VIC_SERVO_SAVER_GATE)
    assert s["state"]=="partial" and s["default_ready"] is False
    assert "derived_results" in s["unresolved"]

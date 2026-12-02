from __future__ import annotations
from .models import ProviderId
from .provider_evidence import EvidenceItem, EvidenceKind, ProviderEvidenceGate

VIC_REQUIRED=frozenset({
    "individual_credentials","derived_results","open_source_distribution","operational_rate_limit",
})
VIC_SERVO_SAVER_GATE=ProviderEvidenceGate(
    provider=ProviderId("vic_servo_saver_open_data"),
    required_keys=VIC_REQUIRED,
    items=(
        EvidenceItem("public_api_available",EvidenceKind.OFFICIAL_DOCUMENTATION,True,
                     "Service Victoria publishes a documented Servo Saver Public API."),
        EvidenceItem("publication_delay",EvidenceKind.OFFICIAL_DOCUMENTATION,True,
                     "Public API documentation describes approximately 24-hour delayed price data."),
        EvidenceItem("attribution_obligation",EvidenceKind.OFFICIAL_DOCUMENTATION,True,
                     "Published terms require State of Victoria / Service Victoria attribution."),
    ),
)
def readiness_summary(gate: ProviderEvidenceGate) -> dict[str, object]:
    return {"provider":str(gate.provider),"state":gate.state.value,
            "confirmed":tuple(sorted(gate.confirmed_keys)),
            "unresolved":tuple(sorted(gate.unresolved_keys)),
            "default_ready":gate.may_enable_by_default(),"blocker":gate.blocker}

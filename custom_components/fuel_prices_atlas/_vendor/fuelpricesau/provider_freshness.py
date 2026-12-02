
from __future__ import annotations
from .freshness_policy import EvidenceLevel, ProviderFreshnessPolicy
from .models import ProviderId

# Public Service Victoria Open Data documentation explicitly describes the
# published price dataset as delayed by approximately 24 hours.
VIC_SERVO_SAVER = ProviderFreshnessPolicy(
    provider=ProviderId("vic_servo_saver_open_data"),
    publication_delay_seconds=24*60*60,
    publication_delay_evidence=EvidenceLevel.DOCUMENTED,
    # No cache stale/expiry threshold is asserted here: publication delay is not
    # evidence for how long a successfully retrieved API response may be cached.
    evidence_note="Public Open Data API documents an approximately 24-hour publication delay.",
)

# These providers intentionally have no guessed national cache thresholds here.
# Their policies are completed only from provider documentation, authority advice,
# or measured behaviour explicitly accepted as observational evidence.
FUELCHECK = ProviderFreshnessPolicy(provider=ProviderId("fuelcheck"))
QLD = ProviderFreshnessPolicy(provider=ProviderId("qld_fpps"))
SAFPIS = ProviderFreshnessPolicy(provider=ProviderId("safpis_sa"))

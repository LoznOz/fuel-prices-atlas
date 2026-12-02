from __future__ import annotations
from dataclasses import dataclass
from enum import StrEnum
from .models import ProviderId
from .provider_evidence import EvidenceGateState

class JurisdictionReadiness(StrEnum):
    VERIFIED = "verified"
    PARTIAL = "partial"
    AWAITING_AUTHORITY = "awaiting_authority"

@dataclass(frozen=True, slots=True)
class ReadinessRow:
    jurisdiction: str
    provider: ProviderId
    state: JurisdictionReadiness
    credential_model: str
    data_access: str
    confirmed: tuple[str, ...]
    unresolved: tuple[str, ...]
    notes: str

NATIONAL_READINESS: tuple[ReadinessRow, ...] = (
    ReadinessRow("NSW",ProviderId("fuelcheck"),JurisdictionReadiness.VERIFIED,
        "user-owned NSW API credentials","live API path verified",
        ("API/client path verified","station/price model exercised"),
        ("production freshness/cache thresholds remain evidence-gated",),
        "NSW reference provider."),
    ReadinessRow("ACT",ProviderId("fuelcheck"),JurisdictionReadiness.VERIFIED,
        "same user-owned NSW API credentials","FuelCheck provider route",
        ("ACT evidence closure completed","live verification completed"),
        ("production freshness/cache thresholds remain evidence-gated",),
        "ACT remains a distinct Core jurisdiction."),
    ReadinessRow("TAS",ProviderId("fuelcheck"),JurisdictionReadiness.VERIFIED,
        "same Fuel API credential model","official Fuel API v2 supports TAS",
        ("official API.NSW v2 explicitly supports NSW and TAS","FuelCheck TAS is an official real-time service"),
        ("production freshness/cache thresholds remain evidence-gated",),
        "Tasmania is not a future provider: it is already part of the FuelCheck v2 provider family."),
    ReadinessRow("QLD",ProviderId("qld_fpps"),JurisdictionReadiness.AWAITING_AUTHORITY,
        "intended: each HA user owns credentials","Direct API documentation reviewed",
        ("provider contract/API structure reviewed",),
        ("authority confirmation of intended HA credential/use model","final operational limits/retry semantics","freshness/cache policy"),
        "Enquiry sent; intended credential model is not yet recorded as authority-confirmed."),
    ReadinessRow("SA",ProviderId("safpis_sa"),JurisdictionReadiness.AWAITING_AUTHORITY,
        "intended: each HA user owns credentials","official scheme/API contract reviewed",
        ("official contract captured",),
        ("CBS advice on individual/non-business HA scenario and Publisher terms","audit/compliance applicability","freshness/cache policy"),
        "CBS acknowledged receipt; application paused pending clarification."),
    ReadinessRow("VIC",ProviderId("vic_servo_saver_open_data"),JurisdictionReadiness.AWAITING_AUTHORITY,
        "intended: each HA user owns Consumer ID","documented Public API; ~24 h publication delay",
        ("public API documented","~24 h publication delay documented","attribution obligation documented"),
        ("individual HA credential confirmation","derived filtering/ranking permission","open-source distribution confirmation","operational quota/retry semantics"),
        "Targeted questions sent to Service Victoria."),
    ReadinessRow("WA",ProviderId("wa_fuelwatch"),JurisdictionReadiness.PARTIAL,
        "no credential requirement confirmed yet","official FuelWatch consumer service + official RSS tools route identified",
        ("statewide FuelWatch scheme","today/tomorrow price semantics","24-hour locked-price rule","official /tools/rss route exists"),
        ("confirm RSS/feed is supported for third-party automated application use","document feed schema/query contract","usage/rate limits and attribution","live adapter verification"),
        "Do not call the RSS route a supported API until WA confirms its intended machine-use contract."),
    ReadinessRow("NT",ProviderId("nt_myfuel"),JurisdictionReadiness.PARTIAL,
        "no public developer credential model identified","official MyFuel NT publishes real-time consumer prices",
        ("mandatory territory-wide reporting","official real-time consumer service","historical CC-BY datasets exist"),
        ("identify/obtain authorised current-price machine feed/API","third-party/open-source use terms","rate limits/attribution","live adapter verification"),
        "Official current consumer data exists, but no supported developer feed/API has yet been confirmed."),
)

def row_for(jurisdiction: str) -> ReadinessRow:
    key=jurisdiction.upper()
    return next(r for r in NATIONAL_READINESS if r.jurisdiction == key)

def default_enableable(jurisdiction: str) -> bool:
    return row_for(jurisdiction).state is JurisdictionReadiness.VERIFIED

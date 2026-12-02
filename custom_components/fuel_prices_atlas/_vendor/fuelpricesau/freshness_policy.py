
from __future__ import annotations
from .timezones import _elapsed
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from .models import PriceObservation, ProviderId

class EvidenceLevel(StrEnum):
    DOCUMENTED = "documented"
    OBSERVED = "observed"
    UNKNOWN = "unknown"

@dataclass(frozen=True, slots=True)
class ProviderFreshnessPolicy:
    """Provider-specific evidence, separate from cache-age classification.

    publication_delay_seconds describes intentional upstream delay between the
    provider's underlying event and public API publication. It must not be
    subtracted from or hidden inside FRESH/STALE cache age.
    """
    provider: ProviderId
    publication_delay_seconds: int | None = None
    publication_delay_evidence: EvidenceLevel = EvidenceLevel.UNKNOWN
    stale_after_seconds: int | None = None
    expire_after_seconds: int | None = None
    threshold_evidence: EvidenceLevel = EvidenceLevel.UNKNOWN
    evidence_note: str | None = None

    def has_safe_cache_thresholds(self) -> bool:
        return (
            self.stale_after_seconds is not None
            and self.expire_after_seconds is not None
            and 0 <= self.stale_after_seconds <= self.expire_after_seconds
        )

@dataclass(frozen=True, slots=True)
class PriceTimeliness:
    retrieval_age_seconds: float
    source_age_seconds: float | None
    publication_delay_seconds: int | None
    publication_delay_evidence: EvidenceLevel

def assess_timeliness(
    observation: PriceObservation, *, now: datetime, policy: ProviderFreshnessPolicy
) -> PriceTimeliness:
    retrieval_age=_elapsed(now, observation.retrieved_at).total_seconds()
    if retrieval_age < 0:
        raise ValueError("acquisition after query time")
    source_age=None
    if observation.observed_at is not None:
        source_age=max(0.0,_elapsed(now, observation.observed_at).total_seconds())
    return PriceTimeliness(
        retrieval_age_seconds=retrieval_age,
        source_age_seconds=source_age,
        publication_delay_seconds=policy.publication_delay_seconds,
        publication_delay_evidence=policy.publication_delay_evidence,
    )

def require_cache_thresholds(policy: ProviderFreshnessPolicy) -> tuple[int,int]:
    """Do not manufacture national freshness thresholds when evidence is absent."""
    if not policy.has_safe_cache_thresholds():
        raise ValueError(f"No evidence-backed cache freshness thresholds for {policy.provider}")
    return policy.stale_after_seconds, policy.expire_after_seconds


from __future__ import annotations
from dataclasses import dataclass, field
from enum import StrEnum
from .models import ProviderId

class FailureKind(StrEnum):
    AUTH = "auth"
    RATE_LIMIT = "rate_limit"
    CONNECTION = "connection"
    TIMEOUT = "timeout"
    MALFORMED_DATA = "malformed_data"
    UNSUPPORTED_RESPONSE = "unsupported_response"
    PROVIDER_ERROR = "provider_error"

@dataclass(frozen=True, slots=True)
class AuthoritativeScope:
    provider: ProviderId
    jurisdiction: str
    dataset: str
    product_subset: frozenset[str] | None = None
    jurisdictions: frozenset[str] | None = None
    complete: bool = field(kw_only=True)

    def __post_init__(self) -> None:
        self.validate()

    def validate(self) -> None:
        """Validate scope shape without interpreting provider-specific selectors.

        Completeness is an asserted acquisition property and must be declared
        explicitly; FPA never assumes completeness. The complete keyword has no
        default; geographic, incremental and partial acquisitions require False.
        """
        def nonempty_text(value: object) -> bool:
            return isinstance(value, str) and bool(value.strip()) and value == value.strip()

        if not nonempty_text(self.provider):
            raise ValueError("scope provider must be a non-empty identity")
        if not isinstance(self.dataset, str) or self.dataset not in {"prices", "prices_incremental", "reference"}:
            raise ValueError("scope dataset must be prices, prices_incremental or reference")
        if not isinstance(self.complete, bool):
            raise ValueError("scope complete must be a boolean")
        if not isinstance(self.jurisdiction, str) or (
            not nonempty_text(self.jurisdiction) and (self.complete or self.jurisdiction != "")
        ):
            raise ValueError("complete scope requires a non-empty jurisdiction label")
        for name, values in (("product_subset", self.product_subset), ("jurisdictions", self.jurisdictions)):
            if values is not None and (
                not isinstance(values, frozenset) or any(not nonempty_text(value) for value in values)
            ):
                raise ValueError(f"scope {name} must be a frozenset of non-empty strings or None")
        if self.complete and self.jurisdictions is not None and not self.jurisdictions:
            raise ValueError("complete scope requires jurisdiction membership")

    @property
    def can_reconcile_absence(self) -> bool:
        """Increments and partial/geographic responses never establish absence."""
        return self.complete and (
            self.dataset == "prices"
            or (self.dataset == "reference" and self.product_subset is None)
        )

    @property
    def jurisdiction_set(self) -> frozenset[str]:
        """Structured scope membership.

        `jurisdictions` is authoritative when supplied. Legacy single-jurisdiction
        callers remain valid; composite legacy labels are intentionally not parsed.
        """
        if self.jurisdictions is not None:
            return self.jurisdictions
        return frozenset({self.jurisdiction}) if self.jurisdiction else frozenset()

    def covers_jurisdiction(self, value: str | None) -> bool:
        return bool(value) and value in self.jurisdiction_set

@dataclass(frozen=True, slots=True)
class ProviderOutcome:
    provider: ProviderId
    succeeded: bool
    failure_kind: FailureKind | None = None
    retry_after_seconds: int | None = None

def overall_search_usable(outcomes: tuple[ProviderOutcome, ...], result_count: int) -> bool:
    """Partial provider failure does not erase valid results from successful providers."""
    return result_count > 0 and any(x.succeeded for x in outcomes)

def safe_diagnostics(outcome: ProviderOutcome) -> dict[str, object]:
    """Core diagnostic representation contains no token or location fields."""
    return {
        "provider": str(outcome.provider),
        "succeeded": outcome.succeeded,
        "failure_kind": outcome.failure_kind.value if outcome.failure_kind else None,
        "retry_after_seconds": outcome.retry_after_seconds,
    }

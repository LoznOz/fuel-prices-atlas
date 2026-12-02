from __future__ import annotations
from dataclasses import dataclass
from enum import StrEnum
from .models import ProviderId

class FailureKind(StrEnum):
    AUTH="auth"
    RATE_LIMIT="rate_limit"
    NETWORK="network"
    MALFORMED_DATA="malformed_data"
    PARTIAL_DATA="partial_data"
    UNKNOWN_PRODUCT="unknown_product"

@dataclass(frozen=True, slots=True)
class ProviderFailure:
    provider: ProviderId
    kind: FailureKind
    retryable: bool
    detail: str
    retry_after_seconds: int | None = None

    def __post_init__(self) -> None:
        if self.retry_after_seconds is not None and self.retry_after_seconds < 0:
            raise ValueError("retry_after_seconds cannot be negative")
        if self.kind is FailureKind.AUTH and self.retryable:
            raise ValueError("authentication failure must not be blindly retried")
        if self.kind is FailureKind.RATE_LIMIT and not self.retryable:
            raise ValueError("rate-limit failure must be retryable")

class PartialDisposition(StrEnum):
    ACCEPT_WITH_WARNING="accept_with_warning"
    REJECT_SCOPE="reject_scope"

def partial_disposition(authoritative_scope_complete: bool) -> PartialDisposition:
    return (PartialDisposition.ACCEPT_WITH_WARNING if authoritative_scope_complete
            else PartialDisposition.REJECT_SCOPE)

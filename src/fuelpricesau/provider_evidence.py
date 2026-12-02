from __future__ import annotations
from dataclasses import dataclass
from enum import StrEnum
from .models import ProviderId

class EvidenceGateState(StrEnum):
    OPEN="open"; PARTIAL="partial"; CLOSED="closed"; BLOCKED="blocked"

class EvidenceKind(StrEnum):
    OFFICIAL_DOCUMENTATION="official_documentation"
    AUTHORITY_REPLY="authority_reply"
    LIVE_VERIFICATION="live_verification"
    OBSERVATION="observation"

@dataclass(frozen=True, slots=True)
class EvidenceItem:
    key: str
    kind: EvidenceKind
    confirmed: bool
    note: str

@dataclass(frozen=True, slots=True)
class ProviderEvidenceGate:
    provider: ProviderId
    required_keys: frozenset[str]
    items: tuple[EvidenceItem, ...]
    blocker: str | None = None

    @property
    def confirmed_keys(self) -> frozenset[str]:
        return frozenset(i.key for i in self.items if i.confirmed)

    @property
    def unresolved_keys(self) -> frozenset[str]:
        return self.required_keys - self.confirmed_keys

    @property
    def state(self) -> EvidenceGateState:
        if self.blocker:
            return EvidenceGateState.BLOCKED
        if not self.unresolved_keys:
            return EvidenceGateState.CLOSED
        if self.confirmed_keys:
            return EvidenceGateState.PARTIAL
        return EvidenceGateState.OPEN

    def may_enable_by_default(self) -> bool:
        return self.state is EvidenceGateState.CLOSED

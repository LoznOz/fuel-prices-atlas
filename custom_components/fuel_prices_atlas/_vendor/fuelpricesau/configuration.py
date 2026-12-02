
from __future__ import annotations
from dataclasses import dataclass
from enum import StrEnum
from .models import ProviderId

class CredentialKind(StrEnum):
    TEXT="text"
    SECRET="secret"

@dataclass(frozen=True, slots=True)
class CredentialField:
    key: str
    label: str
    kind: CredentialKind = CredentialKind.SECRET
    required: bool = True

@dataclass(frozen=True, slots=True)
class ProviderConfiguration:
    """Provider-declared configuration contract consumed by an HA-facing layer.

    This describes what must be collected, not how provider authentication works.
    """
    provider: ProviderId
    display_name: str
    jurisdictions: frozenset[str]
    credential_fields: tuple[CredentialField, ...] = ()
    user_managed_credentials: bool = True

    def required_keys(self) -> frozenset[str]:
        return frozenset(f.key for f in self.credential_fields if f.required)

    def validate_values(self, values: dict[str, str]) -> tuple[str, ...]:
        return tuple(sorted(k for k in self.required_keys() if not str(values.get(k, "")).strip()))

@dataclass(frozen=True, slots=True)
class EnabledProvider:
    provider: ProviderId
    jurisdictions: frozenset[str]
    credentials: dict[str, str]

@dataclass(frozen=True, slots=True)
class FPAConfiguration:
    """A user's selected provider set. All Australian providers are optional."""
    providers: tuple[EnabledProvider, ...] = ()

    def enabled_ids(self) -> frozenset[ProviderId]:
        return frozenset(p.provider for p in self.providers)

    def with_provider(self, provider: EnabledProvider) -> "FPAConfiguration":
        remaining=tuple(p for p in self.providers if p.provider != provider.provider)
        return FPAConfiguration(remaining+(provider,))

    def without_provider(self, provider_id: ProviderId) -> "FPAConfiguration":
        return FPAConfiguration(tuple(p for p in self.providers if p.provider != provider_id))

    def credentials_for(self, provider_id: ProviderId) -> dict[str, str] | None:
        for p in self.providers:
            if p.provider == provider_id:
                return dict(p.credentials)
        return None

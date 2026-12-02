"""Injectable validation seam. The default catalogue is intentionally empty."""

import asyncio
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass, field

from homeassistant.core import HomeAssistant

from .const import DOMAIN


@dataclass(frozen=True, slots=True)
class ProviderPresentation:
    """Trusted connector-declared UI metadata; never credentials or policy."""
    provider_title: str
    connection_title: str
    credential_labels: tuple[tuple[str,str], ...] = ()
    help_text: str = ''
    completion_key: str | None = None
    legacy_titles: tuple[str, ...] = ()
    geography_titles: tuple[tuple[str,str], ...] = ()
    credential_term: str = 'credentials'
    credential_prompt: str = ''
    options_title: str = ''
    source_identity: str = ''
    source_label: str = ''
    source_colours: tuple[str, str] = ()


@dataclass(frozen=True, slots=True)
class ProviderDefinition:
    """Registration by a reviewed connector, never a user-configurable mock."""
    service: str
    title: str
    regions: tuple[str, ...]
    credential_fields: tuple[str, ...]
    presentation: ProviderPresentation | None = None


@dataclass(frozen=True, slots=True)
class ValidatedConnection:
    """Non-secret authorization identity. No inference from credential values."""
    account_id: str


class ValidationFailure(Exception):
    def __init__(self, reason):
        allowed = {"invalid_auth", "cannot_connect", "not_authorized", "unknown_account",
                   "invalid_compliance_review"}
        self.reason = reason if reason in allowed else "validation_failed"
        super().__init__(self.reason)


Validator = Callable[[str, Mapping[str, str]], Awaitable[ValidatedConnection]]


@dataclass(slots=True)
class FoundationRuntime:
    definitions: tuple[ProviderDefinition, ...] = ()
    validator: Validator | None = field(default=None, repr=False)
    connections: dict[str, str] = field(default_factory=dict)
    accepted: dict[str, ValidatedConnection] = field(default_factory=dict)
    # Explicit development-host registration only. No user-selected transport,
    # provider credentials or account identity is inferred from a snapshot.
    snapshot_factory: Callable | None = field(default=None, repr=False)
    snapshot_coordinator: object | None = field(default=None, repr=False)
    snapshot_views_registered: bool = False

    def definition(self, service):
        return next((p for p in self.definitions if p.service == service), None)

    async def validate(self, service, values):
        definition = self.definition(service)
        if definition is None or self.validator is None:
            raise ValidationFailure("cannot_connect")
        if (set(values) != set(definition.credential_fields)
                or any(not isinstance(v, str) or not v.strip() for v in values.values())):
            raise ValidationFailure("invalid_auth")
        result = await asyncio.wait_for(self.validator(service, dict(values)), timeout=10)
        if (not isinstance(result, ValidatedConnection) or not isinstance(result.account_id, str)
                or not result.account_id or not result.account_id.isprintable()):
            raise ValidationFailure("unknown_account")
        return result


def runtime(hass: HomeAssistant) -> FoundationRuntime:
    return hass.data.setdefault(DOMAIN, FoundationRuntime())

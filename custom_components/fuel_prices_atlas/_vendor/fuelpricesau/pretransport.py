"""Pure proof checks for a charged request interrupted before guarded transport.

The caller must supply facts from a freshly verified, owner-bound journal and
validated retained cohort. This module neither authenticates storage nor grants
dispatch permission. The attestation records a runtime contract: a durable,
read-back-verified handoff must precede any transport-handler invocation. Legacy
reservations without that contract are deliberately ineligible. The existing
private-journal threat model does not provide external anti-rollback protection.
"""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

GUARD_SCHEMA = "fuelpricesau.pretransport.v1"


def _utc(value: object) -> datetime | None:
    if not isinstance(value, datetime) or value.utcoffset() is None:
        return None
    return value.astimezone(UTC)


def reservation_guard(operation: str, reserved_at: datetime, minimum_gap: timedelta) -> dict[str, str]:
    """Describe the exact pre-handler ordering and original operation spacing."""
    at = _utc(reserved_at)
    if (type(operation) is not str or not operation or at is None
            or not isinstance(minimum_gap, timedelta) or minimum_gap < timedelta(0)):
        raise ValueError("invalid_pretransport_guard")
    return {"schema": GUARD_SCHEMA, "operation": operation,
            "minimum_not_before": (at + minimum_gap).isoformat()}


@dataclass(frozen=True, slots=True)
class Facts:
    request_id: int
    event_count: int
    pending_ids: tuple[int, ...]
    operation: str
    reserved_at: datetime
    guard: Mapping[str, object] | None
    handed_off: bool
    response_observed: bool
    held: bool
    owner_active: bool
    journal_verified: bool
    cohort_verified: bool
    clock_trusted: bool


@dataclass(frozen=True, slots=True)
class Candidate:
    request_id: int
    operation: str
    reserved_at: datetime
    minimum_not_before: datetime


def candidate(facts: Facts, now: datetime, allowed_operations: tuple[str, ...]) -> Candidate | None:
    """Return evidence for local terminal closure only; never a retry decision."""
    at = _utc(facts.reserved_at)
    current = _utc(now)
    if (at is None or current is None or at > current
            or type(facts.request_id) is not int or facts.request_id < 1
            or type(facts.event_count) is not int or facts.event_count != facts.request_id
            or facts.pending_ids != (facts.request_id,)
            or any(type(i) is not int for i in facts.pending_ids)
            or type(facts.operation) is not str or facts.operation not in allowed_operations
            or facts.handed_off is not False or facts.response_observed is not False
            or facts.held is not False or facts.owner_active is not False
            or facts.journal_verified is not True or facts.cohort_verified is not True
            or facts.clock_trusted is not True):
        return None
    guard = facts.guard
    if (not isinstance(guard, Mapping)
            or set(guard) != {"schema", "operation", "minimum_not_before"}
            or guard["schema"] != GUARD_SCHEMA or guard["operation"] != facts.operation
            or type(guard["minimum_not_before"]) is not str):
        return None
    try:
        floor = _utc(datetime.fromisoformat(guard["minimum_not_before"]))
    except ValueError:
        return None
    if floor is None or floor < at:
        return None
    return Candidate(facts.request_id, facts.operation, at, floor)

"""Provider-neutral, bounded accounting. No provider policy or HA presentation.

Own one Accounting instance per connection/runtime. Mutation is synchronous with
no await points: concurrent tasks on one event loop are supported, threads are not.
Enter HTTP measurements at transport dispatch, not when scheduling a request.
Native DTOs remain authoritative; ResultEvidence is their safe summary only.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable, Iterable
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from enum import StrEnum
import math
import re
from time import monotonic
from uuid import uuid4

SCHEMA_VERSION = 1
MAX_COUNT = 2**63 - 1
MAX_DURATION = 1e15


class Level(StrEnum):
    DEMAND = "demand"
    ACQUISITION = "acquisition"
    HTTP = "http"
    VALIDATION = "validation"
    PUBLICATION = "publication"


class Operation(StrEnum):
    REFERENCE = "reference"
    PRICES = "prices"
    SELECTION = "selection"
    DELTA = "delta"
    AUTHENTICATION = "authentication"
    OTHER = "other"


class HTTPKind(StrEnum):
    AUTHENTICATION = "authentication"
    DATA = "data"


class Outcome(StrEnum):
    SUCCESS = "success"
    PARTIAL = "partial"
    FAILURE = "failure"
    CANCELLED = "cancelled"


class FailureCategory(StrEnum):
    AUTH = "AUTH"
    RATE_LIMIT = "RATE_LIMIT"
    COMMUNICATION = "COMMUNICATION"
    PROVIDER_OR_OTHER = "PROVIDER_OR_OTHER"


class FailureCode(StrEnum):
    AUTHORIZATION = "authorization"
    THROTTLED = "throttled"
    TRANSPORT = "transport"
    MALFORMED_RESPONSE = "malformed_response"
    VALIDATION = "validation"
    PUBLICATION = "publication"
    OTHER = "other"


class ScopeKind(StrEnum):
    ALL = "all"
    SELECTION = "selection"
    UNKNOWN = "unknown"


class ResultKind(StrEnum):
    SNAPSHOT = "snapshot"
    SELECTION = "selection"
    DELTA = "delta"
    UNKNOWN = "unknown"


class Exhaustion(StrEnum):
    EXHAUSTED = "exhausted"
    INCOMPLETE = "incomplete"
    UNKNOWN = "unknown"


class CacheLayer(StrEnum):
    NATIVE = "native"
    CORE = "core"


class CacheOutcome(StrEnum):
    HIT_FRESH = "hit_fresh"
    HIT_STALE = "hit_stale"
    MISS = "miss"
    REFRESH = "refresh"
    COALESCED = "coalesced"


class LossStage(StrEnum):
    NATIVE = "native"
    CANONICAL = "canonical"
    ELIGIBILITY = "eligibility"


class History(StrEnum):
    NEW = "new"
    RESTORED = "restored"
    MISSING = "missing"
    CORRUPT = "corrupt"
    RESET = "reset"


class Degradation(StrEnum):
    MEASUREMENT = "measurement"
    CLOCK = "clock"
    SATURATED = "saturated"
    PERSISTENCE = "persistence"
    CHECKPOINT = "checkpoint"


def _enum(value, cls):
    if type(value) is not cls:
        raise ValueError(f"expected {cls.__name__}")


def _bool(value):
    if value is not None and type(value) is not bool:
        raise ValueError("expected boolean or unknown")


def _time(value):
    if value is not None and (type(value) is not datetime or value.utcoffset() is None):
        raise ValueError("expected aware datetime or unknown")


def _count(value):
    if value is not None and (type(value) is not int or not 0 <= value <= MAX_COUNT):
        raise ValueError("expected bounded count or unknown")


@dataclass(frozen=True, slots=True)
class Failure:
    category: FailureCategory
    code: FailureCode = FailureCode.OTHER
    http_status: int | None = None
    retryable: bool | None = None
    retry_after_seconds: float | None = None

    def __post_init__(self):
        _enum(self.category, FailureCategory)
        _enum(self.code, FailureCode)
        _bool(self.retryable)
        if self.http_status is not None and (type(self.http_status) is not int or not 100 <= self.http_status <= 599):
            raise ValueError("invalid HTTP status")
        delay = self.retry_after_seconds
        if delay is not None and (type(delay) not in (int, float) or not math.isfinite(delay) or not 0 <= delay <= MAX_DURATION):
            raise ValueError("invalid normalized retry guidance; use unknown")


@dataclass(frozen=True, slots=True)
class LossEvidence:
    occurred: bool | None = None
    count: int | None = None

    def __post_init__(self):
        _bool(self.occurred)
        _count(self.count)
        if self.count is not None and self.occurred is not (self.count > 0):
            raise ValueError("loss signal and measured count disagree")


@dataclass(frozen=True, slots=True)
class ResultEvidence:
    requested_scope: ScopeKind
    returned_scope: ScopeKind
    result_kind: ResultKind
    exhaustion: Exhaustion
    coverage_complete: bool | None
    native_loss: LossEvidence
    source_at: datetime | None = None
    retrieved_at: datetime | None = None
    contributed: bool | None = None

    def __post_init__(self):
        for name, cls in (("requested_scope", ScopeKind), ("returned_scope", ScopeKind),
                          ("result_kind", ResultKind), ("exhaustion", Exhaustion)):
            _enum(getattr(self, name), cls)
        for value in (self.coverage_complete, self.contributed):
            _bool(value)
        for value in (self.source_at, self.retrieved_at):
            _time(value)
        if type(self.native_loss) is not LossEvidence:
            raise ValueError("expected typed native loss")

    @property
    def complete(self):
        return (self.coverage_complete is True and self.native_loss.occurred is False
                and self.requested_scope is not ScopeKind.UNKNOWN
                and self.returned_scope is not ScopeKind.UNKNOWN
                and self.result_kind is not ResultKind.UNKNOWN
                and self.exhaustion is Exhaustion.EXHAUSTED)


@dataclass(frozen=True, slots=True)
class Metric:
    level: Level
    operation: Operation
    started: int = 0
    successes: int = 0
    partials: int = 0
    failures: int = 0
    cancellations: int = 0
    retries_scheduled: int = 0
    retries_dispatched: int = 0
    rate_limits: int = 0
    duration_seconds: float | None = 0.0
    last_attempt_at: datetime | None = None
    last_success_at: datetime | None = None
    last_failure: Failure | None = None


@dataclass(frozen=True, slots=True)
class Snapshot:
    epoch: str
    accounting_since: datetime | None
    process_started_at: datetime | None
    captured_at: datetime | None
    resets: int
    reset_at: datetime | None
    history: History
    history_complete: bool
    durable_through: datetime | None
    accounting_degraded: bool
    degradation_reasons: tuple[Degradation, ...]
    presentation_degraded: bool
    metrics: tuple[Metric, ...]
    measured_levels: tuple[Level, ...]
    measured_http: tuple[HTTPKind, ...]
    measured_cache_layers: tuple[CacheLayer, ...]
    authentication_attempts: int | None
    data_attempts: int | None
    authentication_retries: int | None
    data_retries: int | None
    caches: tuple[tuple[CacheLayer, CacheOutcome, int | None], ...]
    losses: tuple[tuple[LossStage, LossEvidence], ...]
    last_result: ResultEvidence | None

    @property
    def schema_version(self):
        return SCHEMA_VERSION

    @property
    def total_http_attempts(self):
        if self.authentication_attempts is None or self.data_attempts is None:
            return None
        return self.authentication_attempts + self.data_attempts


class Observation:
    """Operation-local context, finalized even on cancellation; never stores exceptions."""

    def __init__(self, owner, level, operation, http_kind, retry):
        self.owner, self.level, self.operation = owner, level, operation
        self.http_kind, self.retry = http_kind, retry
        self.epoch = owner._epoch
        self.active = False
        self.entered = False
        self.outcome = Outcome.SUCCESS
        self.failure = None
        self.result = None
        self.started = None

    def __enter__(self):
        if self.entered:
            self.owner._degrade()
            return self
        self.entered = True
        self.active = self.owner._start(self)
        return self

    def set_result(self, result: ResultEvidence):
        # Result is a measurement projection; malformed observers cannot stop acquisition.
        if type(result) is not ResultEvidence:
            self.owner._degrade()
            return
        self.result = result
        if not result.complete and self.outcome is Outcome.SUCCESS:
            self.outcome = Outcome.PARTIAL

    def fail(self, failure: Failure):
        if type(failure) is not Failure:
            self.owner._degrade()
            return
        self.failure = failure
        self.outcome = Outcome.FAILURE

    def __exit__(self, exc_type, exc, tb):
        if not self.active:
            return False
        self.active = False
        if exc_type is not None:
            if issubclass(exc_type, asyncio.CancelledError):
                self.outcome = Outcome.CANCELLED
            else:
                self.outcome = Outcome.FAILURE
                if self.failure is None:
                    communication = (self.level in (Level.HTTP, Level.ACQUISITION)
                                     and issubclass(exc_type, (TimeoutError, OSError)))
                    code = {Level.VALIDATION: FailureCode.VALIDATION,
                            Level.PUBLICATION: FailureCode.PUBLICATION}.get(self.level, FailureCode.OTHER)
                    self.failure = Failure(FailureCategory.COMMUNICATION if communication
                                           else FailureCategory.PROVIDER_OR_OTHER, code)
        self.owner._finish(self)
        return False


class Accounting:
    """Bounded aggregates independent of candidate publication and optional presentation.

    Measured levels/kinds declare instrumentation coverage; omit unsupported
    measurements explicitly. Zero means zero observed events in this epoch, not
    zero lifetime/provider-billed usage. No provider name or arbitrary metric key.
    """

    def __init__(self, *, measured_levels: Iterable[Level] = tuple(Level),
                 measured_http: Iterable[HTTPKind] = tuple(HTTPKind),
                 measured_cache_layers: Iterable[CacheLayer] = tuple(CacheLayer),
                 wall_clock: Callable[[], datetime] = lambda: datetime.now(UTC),
                 monotonic_clock: Callable[[], float] = monotonic):
        levels, kinds, layers = tuple(measured_levels), tuple(measured_http), tuple(measured_cache_layers)
        for value in levels:
            _enum(value, Level)
        for value in kinds:
            _enum(value, HTTPKind)
        for value in layers:
            _enum(value, CacheLayer)
        self._levels = tuple(level for level in Level if level in levels)
        self._kinds = tuple(kind for kind in HTTPKind if kind in kinds and Level.HTTP in levels)
        self._cache_layers = tuple(layer for layer in CacheLayer if layer in layers)
        self._wall, self._mono = wall_clock, monotonic_clock
        self._degraded = self._presentation_degraded = False
        self._degradation_reasons = set()
        self._process_start = self._now()
        self._resets = 0
        self._reset_at = None
        self._initialize(History.NEW)

    def _initialize(self, history):
        self._epoch = uuid4().hex
        self._since = self._now()
        self._history = history
        self._complete = history is History.NEW and not self._degraded
        self._durable = None
        self._metrics = {(level, op): Metric(level, op) for level in self._levels for op in Operation}
        self._attempts = {kind: 0 for kind in self._kinds}
        self._retries = {kind: 0 for kind in self._kinds}
        self._caches = {(layer, event): 0 if layer in self._cache_layers else None
                        for layer in CacheLayer for event in CacheOutcome}
        self._losses = {stage: LossEvidence() for stage in LossStage}
        self._loss_reported = set()
        self._last_result = None

    def _degrade(self, reason=Degradation.MEASUREMENT):
        self._degraded = True
        self._complete = False
        self._degradation_reasons.add(reason)

    def _now(self):
        try:
            value = self._wall()
            _time(value)
            if value is None:
                raise ValueError
            return value
        except (Exception, asyncio.CancelledError):
            self._degrade(Degradation.CLOCK)
            return None

    def _tick(self):
        try:
            value = self._mono()
            if type(value) not in (int, float) or not math.isfinite(value):
                raise ValueError
            return value
        except (Exception, asyncio.CancelledError):
            self._degrade(Degradation.CLOCK)
            return None

    def _add(self, value, increment=1):
        if value + increment > MAX_COUNT:
            self._degrade(Degradation.SATURATED)
            return MAX_COUNT
        return value + increment

    def measure(self, level: Level, operation: Operation, *, http_kind: HTTPKind = HTTPKind.DATA,
                retry: bool = False) -> Observation:
        return Observation(self, level, operation, http_kind, retry)

    def _key(self, level, operation):
        if type(level) is not Level or type(operation) is not Operation:
            self._degrade()
            return None
        return (level, operation) if level in self._levels else None

    def _start(self, observation):
        key = self._key(observation.level, observation.operation)
        if key is None:
            return False
        if type(observation.retry) is not bool or type(observation.http_kind) is not HTTPKind:
            self._degrade()
            return False
        if observation.level is Level.HTTP and observation.http_kind not in self._kinds:
            return False
        observation.epoch = self._epoch
        observation.started = self._tick()
        row = self._metrics[key]
        if row.started == MAX_COUNT or (observation.level is Level.HTTP
                and sum(self._attempts.values()) == MAX_COUNT):
            self._degrade(Degradation.SATURATED)
            return False
        self._metrics[key] = replace(row, started=self._add(row.started), last_attempt_at=self._now(),
                                    retries_dispatched=self._add(row.retries_dispatched) if observation.retry else row.retries_dispatched)
        if observation.level is Level.HTTP:
            kind = observation.http_kind
            self._attempts[kind] = self._add(self._attempts[kind])
            if observation.retry:
                self._retries[kind] = self._add(self._retries[kind])
        return True

    def _finish(self, observation):
        if observation.epoch != self._epoch:
            return  # Old in-flight work cannot contaminate a reset epoch.
        key = observation.level, observation.operation
        row = self._metrics[key]
        tick, now = self._tick(), self._now()
        elapsed = None if tick is None or observation.started is None else tick - observation.started
        duration = row.duration_seconds
        if elapsed is None or elapsed < 0:
            duration = None
            self._degrade(Degradation.CLOCK)
        elif duration is None:
            pass  # Preserve the reason for previously unavailable cumulative timing.
        elif duration + elapsed > MAX_DURATION:
            duration = None
            self._degrade(Degradation.SATURATED)
        else:
            duration += elapsed
        outcome = observation.outcome
        if observation.level is Level.VALIDATION and outcome is Outcome.SUCCESS and observation.result is None:
            outcome = Outcome.PARTIAL  # No unsupported claim of validated complete success.
        field = {Outcome.SUCCESS: "successes", Outcome.PARTIAL: "partials",
                 Outcome.FAILURE: "failures", Outcome.CANCELLED: "cancellations"}[outcome]
        changes = {field: self._add(getattr(row, field)), "duration_seconds": duration}
        if outcome is Outcome.SUCCESS:
            changes["last_success_at"] = now
        if observation.failure is not None and outcome is Outcome.FAILURE:
            changes["last_failure"] = observation.failure
            if observation.failure.category is FailureCategory.RATE_LIMIT:
                changes["rate_limits"] = self._add(row.rate_limits)
        self._metrics[key] = replace(row, **changes)
        if observation.result is not None:
            self._last_result = observation.result

    def retry_scheduled(self, level: Level, operation: Operation):
        key = self._key(level, operation)
        if key is not None:
            row = self._metrics[key]
            self._metrics[key] = replace(row, retries_scheduled=self._add(row.retries_scheduled))

    def cache(self, layer: CacheLayer, outcome: CacheOutcome):
        if type(layer) is not CacheLayer or type(outcome) is not CacheOutcome:
            self._degrade()
            return
        key = layer, outcome
        if self._caches[key] is not None:
            self._caches[key] = self._add(self._caches[key])

    def losses(self, stage: LossStage, evidence: LossEvidence):
        """Record each batch/stage once; inherited losses and warnings are not new losses."""
        if type(stage) is not LossStage or type(evidence) is not LossEvidence:
            self._degrade()
            return
        old = self._losses[stage]
        # The first report establishes measurement; subsequent unknown counts poison totals.
        if stage not in self._loss_reported:
            self._loss_reported.add(stage)
            self._losses[stage] = evidence
        else:
            occurred = True if True in (old.occurred, evidence.occurred) else (
                False if old.occurred is False and evidence.occurred is False else None)
            count = None if old.count is None or evidence.count is None else self._add(old.count, evidence.count)
            self._losses[stage] = LossEvidence(occurred, count)

    def reset(self):
        self._resets = self._add(self._resets)
        self._reset_at = self._now()
        self._loss_reported = set()
        self._initialize(History.RESET)

    def persistence_failed(self):
        self._degrade(Degradation.PERSISTENCE)  # Never a provider failure.

    def mark_persisted(self, through: datetime):
        _time(through)
        self._durable = through

    def checkpoint(self):
        """Serializable bounded payload; caller owns storage and acknowledges success.

        Does not write or claim durability. Save independently of canonical
        candidate rollback. Call persistence_failed() on storage failure.
        """
        return export_snapshot(self.snapshot())

    @classmethod
    def restore(cls, payload, **kwargs):
        """Restore a supplied durable checkpoint, with explicit crash uncertainty.

        Missing/corrupt/incompatible data starts visibly incomplete new history.
        No storage engine or exact crash-proof billing guarantee is implied.
        """
        result = cls(**kwargs)
        if payload is None:
            result._initialize(History.MISSING)
            return result
        try:
            restored = _decode_checkpoint(payload)
            if (restored.measured_levels != result._levels or restored.measured_http != result._kinds
                    or restored.measured_cache_layers != result._cache_layers):
                raise ValueError("instrumentation configuration changed")
            result._epoch = restored.epoch
            result._since = restored.accounting_since
            result._resets, result._reset_at = restored.resets, restored.reset_at
            result._history, result._complete = History.RESTORED, False
            result._durable = restored.captured_at
            result._degraded = restored.accounting_degraded or result._degraded
            result._degradation_reasons.update(restored.degradation_reasons)
            result._metrics = {(row.level, row.operation): row for row in restored.metrics}
            result._attempts = {kind: restored.authentication_attempts if kind is HTTPKind.AUTHENTICATION
                                else restored.data_attempts for kind in result._kinds}
            result._retries = {kind: restored.authentication_retries if kind is HTTPKind.AUTHENTICATION
                               else restored.data_retries for kind in result._kinds}
            result._caches = {(layer, event): count for layer, event, count in restored.caches}
            result._losses = dict(restored.losses)
            # Unknown persisted counts must remain unknown, even after later measured reports.
            result._loss_reported = set(LossStage)
            result._last_result = restored.last_result
        except (ValueError, TypeError, KeyError, OverflowError):
            result._initialize(History.CORRUPT)
            result._degrade(Degradation.CHECKPOINT)
        return result

    def snapshot(self) -> Snapshot:
        captured = self._now()
        return Snapshot(self._epoch, self._since, self._process_start, captured,
                        self._resets, self._reset_at, self._history, self._complete,
                        self._durable, self._degraded,
                        tuple(reason for reason in Degradation if reason in self._degradation_reasons),
                        self._presentation_degraded,
                        tuple(self._metrics.values()), self._levels, self._kinds, self._cache_layers,
                        self._attempts.get(HTTPKind.AUTHENTICATION), self._attempts.get(HTTPKind.DATA),
                        self._retries.get(HTTPKind.AUTHENTICATION), self._retries.get(HTTPKind.DATA),
                        tuple((layer, outcome, value) for (layer, outcome), value in self._caches.items()),
                        tuple(self._losses.items()), self._last_result)

    def diagnostics(self, *, enabled=False, sink=None):
        """Optional projection. Observer failure never changes measured operation outcomes."""
        if not enabled:
            return None
        try:
            data = export_snapshot(self.snapshot())
            if sink is not None:
                sink(data)
            return data
        except (Exception, asyncio.CancelledError):
            self._presentation_degraded = True
            return None


def _date(value):
    return value.isoformat() if value is not None else None


def _failure(value):
    if value is None:
        return None
    return {"category": value.category.value, "code": value.code.value, "http_status": value.http_status,
            "retryable": value.retryable, "retry_after_seconds": value.retry_after_seconds}


def _loss(value):
    return {"occurred": value.occurred, "count": value.count}


def _result(value):
    if value is None:
        return None
    return {"requested_scope": value.requested_scope.value, "returned_scope": value.returned_scope.value,
            "result_kind": value.result_kind.value, "exhaustion": value.exhaustion.value,
            "coverage_complete": value.coverage_complete, "native_loss": _loss(value.native_loss),
            "source_at": _date(value.source_at), "retrieved_at": _date(value.retrieved_at),
            "contributed": value.contributed}


def export_snapshot(value: Snapshot) -> dict[str, object]:
    """Explicit allowlist: no arbitrary dictionaries/DTOs, labels, headers or exceptions."""
    if type(value) is not Snapshot:
        raise ValueError("expected accounting snapshot")
    _validate_snapshot(value)
    return {
        "schema_version": SCHEMA_VERSION, "epoch": value.epoch,
        "accounting_since": _date(value.accounting_since), "process_started_at": _date(value.process_started_at),
        "captured_at": _date(value.captured_at), "reset_count": value.resets, "reset_at": _date(value.reset_at),
        "history": value.history.value, "history_complete": value.history_complete,
        "durable_through": _date(value.durable_through), "accounting_degraded": value.accounting_degraded,
        "degradation_reasons": [reason.value for reason in value.degradation_reasons],
        "presentation_degraded": value.presentation_degraded,
        "measured_levels": [v.value for v in value.measured_levels],
        "measured_http": [v.value for v in value.measured_http],
        "measured_cache_layers": [v.value for v in value.measured_cache_layers],
        "authentication_attempts": value.authentication_attempts, "data_attempts": value.data_attempts,
        "total_http_attempts": value.total_http_attempts,
        "authentication_retries": value.authentication_retries, "data_retries": value.data_retries,
        "metrics": [{"level": row.level.value, "operation": row.operation.value,
                     "started": row.started, "successes": row.successes, "partials": row.partials,
                     "failures": row.failures, "cancellations": row.cancellations,
                     "retries_scheduled": row.retries_scheduled, "retries_dispatched": row.retries_dispatched,
                     "rate_limits": row.rate_limits, "duration_seconds": row.duration_seconds,
                     "last_attempt_at": _date(row.last_attempt_at), "last_success_at": _date(row.last_success_at),
                     "last_failure": _failure(row.last_failure)} for row in value.metrics],
        "caches": [{"layer": layer.value, "outcome": outcome.value, "count": count}
                   for layer, outcome, count in value.caches],
        "losses": [{"stage": stage.value, **_loss(loss)} for stage, loss in value.losses],
        "last_result": _result(value.last_result),
    }


def _validate_snapshot(value):
    """Closed types/bounds also protect callers constructing or replacing snapshots."""
    if type(value.epoch) is not str or re.fullmatch(r"[0-9a-f]{32}", value.epoch) is None:
        raise ValueError("invalid generated epoch")
    for stamp in (value.accounting_since, value.process_started_at, value.captured_at,
                  value.reset_at, value.durable_through):
        _time(stamp)
    if type(value.resets) is not int:
        raise ValueError("invalid reset count")
    _count(value.resets)
    _enum(value.history, History)
    for flag in (value.history_complete, value.accounting_degraded, value.presentation_degraded):
        if type(flag) is not bool:
            raise ValueError("invalid history flag")
    for values, cls in ((value.measured_levels, Level), (value.measured_http, HTTPKind),
                        (value.measured_cache_layers, CacheLayer), (value.degradation_reasons, Degradation)):
        if type(values) is not tuple or len(values) > len(cls):
            raise ValueError("invalid measurements")
        for item in values:
            _enum(item, cls)
        if values != tuple(item for item in cls if item in values):
            raise ValueError("noncanonical measurements")
    if Level.HTTP not in value.measured_levels and value.measured_http:
        raise ValueError("HTTP kinds require HTTP measurement")
    for kind, attempts, retries in ((HTTPKind.AUTHENTICATION, value.authentication_attempts, value.authentication_retries),
                                    (HTTPKind.DATA, value.data_attempts, value.data_retries)):
        _count(attempts)
        _count(retries)
        if kind in value.measured_http:
            if attempts is None or retries is None or retries > attempts:
                raise ValueError("invalid attempt arithmetic")
        elif attempts is not None or retries is not None:
            raise ValueError("unmeasured attempts must be unknown")
    _count(value.total_http_attempts)
    expected = {(level, op) for level in value.measured_levels for op in Operation}
    if type(value.metrics) is not tuple or len(value.metrics) != len(expected):
        raise ValueError("invalid metric cardinality")
    keys = set()
    for row in value.metrics:
        if type(row) is not Metric:
            raise ValueError("invalid metric")
        _enum(row.level, Level)
        _enum(row.operation, Operation)
        keys.add((row.level, row.operation))
        for field in ("started", "successes", "partials", "failures", "cancellations",
                      "retries_scheduled", "retries_dispatched", "rate_limits"):
            number = getattr(row, field)
            if type(number) is not int:
                raise ValueError("invalid counter")
            _count(number)
        if (row.successes + row.partials + row.failures + row.cancellations > row.started
                or row.retries_dispatched > row.started or row.rate_limits > row.failures):
            raise ValueError("inconsistent terminal accounting")
        duration = row.duration_seconds
        if duration is not None and (type(duration) not in (float, int) or not math.isfinite(duration)
                                     or not 0 <= duration <= MAX_DURATION):
            raise ValueError("invalid duration")
        _time(row.last_attempt_at)
        _time(row.last_success_at)
        if row.last_failure is not None and type(row.last_failure) is not Failure:
            raise ValueError("invalid failure")
    if keys != expected:
        raise ValueError("duplicate or unknown metric keys")
    http_rows = [row for row in value.metrics if row.level is Level.HTTP]
    if sum(row.started for row in http_rows) != (value.authentication_attempts or 0) + (value.data_attempts or 0):
        raise ValueError("HTTP totals do not reconcile")
    if sum(row.retries_dispatched for row in http_rows) != (value.authentication_retries or 0) + (value.data_retries or 0):
        raise ValueError("HTTP retries do not reconcile")
    expected_cache = {(layer, event) for layer in CacheLayer for event in CacheOutcome}
    if type(value.caches) is not tuple or len(value.caches) != len(expected_cache):
        raise ValueError("invalid cache cardinality")
    for layer, event, count in value.caches:
        _enum(layer, CacheLayer)
        _enum(event, CacheOutcome)
        if layer in value.measured_cache_layers and type(count) is not int:
            raise ValueError("invalid cache count")
        if layer not in value.measured_cache_layers and count is not None:
            raise ValueError("unmeasured cache must be unknown")
        _count(count)
    if {(layer, event) for layer, event, _ in value.caches} != expected_cache:
        raise ValueError("invalid cache keys")
    if type(value.losses) is not tuple or len(value.losses) != len(LossStage):
        raise ValueError("invalid loss cardinality")
    for stage, evidence in value.losses:
        _enum(stage, LossStage)
        if type(evidence) is not LossEvidence:
            raise ValueError("invalid loss evidence")
    if {stage for stage, _ in value.losses} != set(LossStage):
        raise ValueError("invalid loss keys")
    if value.last_result is not None and type(value.last_result) is not ResultEvidence:
        raise ValueError("invalid result evidence")


def _object(value, fields):
    if type(value) is not dict or value.keys() != set(fields.split()):
        raise ValueError("unknown or missing checkpoint fields")
    return value


def _read_date(value):
    if value is None:
        return None
    if type(value) is not str or len(value) > 40:
        raise ValueError("invalid date")
    result = datetime.fromisoformat(value)
    _time(result)
    return result


def _read_failure(value):
    if value is None:
        return None
    value = _object(value, "category code http_status retryable retry_after_seconds")
    return Failure(FailureCategory(value["category"]), FailureCode(value["code"]),
                   value["http_status"], value["retryable"], value["retry_after_seconds"])


def _read_loss(value):
    value = _object(value, "occurred count")
    return LossEvidence(value["occurred"], value["count"])


def _read_result(value):
    if value is None:
        return None
    value = _object(value, "requested_scope returned_scope result_kind exhaustion coverage_complete native_loss source_at retrieved_at contributed")
    return ResultEvidence(ScopeKind(value["requested_scope"]), ScopeKind(value["returned_scope"]),
                          ResultKind(value["result_kind"]), Exhaustion(value["exhaustion"]),
                          value["coverage_complete"], _read_loss(value["native_loss"]),
                          _read_date(value["source_at"]), _read_date(value["retrieved_at"]), value["contributed"])


def _read_list(value, maximum):
    if type(value) is not list or len(value) > maximum:
        raise ValueError("invalid or unbounded checkpoint collection")
    return value


def _decode_checkpoint(data):
    data = _object(data, "schema_version epoch accounting_since process_started_at captured_at reset_count reset_at history history_complete durable_through accounting_degraded degradation_reasons presentation_degraded measured_levels measured_http measured_cache_layers authentication_attempts data_attempts total_http_attempts authentication_retries data_retries metrics caches losses last_result")
    if type(data["schema_version"]) is not int or data["schema_version"] != SCHEMA_VERSION:
        raise ValueError("unsupported schema")
    rows = []
    for row in _read_list(data["metrics"], len(Level) * len(Operation)):
        row = _object(row, "level operation started successes partials failures cancellations retries_scheduled retries_dispatched rate_limits duration_seconds last_attempt_at last_success_at last_failure")
        rows.append(Metric(Level(row["level"]), Operation(row["operation"]),
                           *(row[key] for key in ("started", "successes", "partials", "failures", "cancellations",
                                                 "retries_scheduled", "retries_dispatched", "rate_limits", "duration_seconds")),
                           _read_date(row["last_attempt_at"]), _read_date(row["last_success_at"]),
                           _read_failure(row["last_failure"])))
    caches = []
    for row in _read_list(data["caches"], len(CacheLayer) * len(CacheOutcome)):
        row = _object(row, "layer outcome count")
        caches.append((CacheLayer(row["layer"]), CacheOutcome(row["outcome"]), row["count"]))
    losses = []
    for row in _read_list(data["losses"], len(LossStage)):
        row = _object(row, "stage occurred count")
        losses.append((LossStage(row["stage"]), LossEvidence(row["occurred"], row["count"])))
    result = Snapshot(data["epoch"], _read_date(data["accounting_since"]), _read_date(data["process_started_at"]),
                      _read_date(data["captured_at"]), data["reset_count"], _read_date(data["reset_at"]),
                      History(data["history"]), data["history_complete"], _read_date(data["durable_through"]),
                      data["accounting_degraded"],
                      tuple(Degradation(v) for v in _read_list(data["degradation_reasons"], len(Degradation))),
                      data["presentation_degraded"], tuple(rows),
                      tuple(Level(v) for v in _read_list(data["measured_levels"], len(Level))),
                      tuple(HTTPKind(v) for v in _read_list(data["measured_http"], len(HTTPKind))),
                      tuple(CacheLayer(v) for v in _read_list(data["measured_cache_layers"], len(CacheLayer))),
                      data["authentication_attempts"], data["data_attempts"], data["authentication_retries"],
                      data["data_retries"], tuple(caches), tuple(losses), _read_result(data["last_result"]))
    _validate_snapshot(result)
    _count(data["total_http_attempts"])
    if data["total_http_attempts"] != result.total_http_attempts:
        raise ValueError("invalid total attempts")
    return result

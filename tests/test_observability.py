"""Deterministic acceptance tests for the common observability foundation."""

import asyncio
from copy import deepcopy
from dataclasses import FrozenInstanceError, replace
from datetime import UTC, datetime, timedelta
import json

import pytest

from fuelpricesau.observability import (
    Accounting, CacheLayer, CacheOutcome, Degradation, Exhaustion, Failure, FailureCategory,
    FailureCode, History, HTTPKind, Level, LossEvidence, LossStage, MAX_COUNT,
    Operation, ResultEvidence, ResultKind, ScopeKind, export_snapshot,
)

NOW = datetime(2026, 10, 9, tzinfo=UTC)


class Clock:
    def __init__(self):
        self.seconds = 0.0

    def wall(self):
        return NOW + timedelta(seconds=self.seconds)

    def tick(self):
        return self.seconds

    def advance(self, seconds):
        self.seconds += seconds


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def ledger(clock):
    return Accounting(wall_clock=clock.wall, monotonic_clock=clock.tick)


def metric(ledger, level, op=Operation.PRICES):
    return next(row for row in ledger.snapshot().metrics if row.level is level and row.operation is op)


def evidence(**kwargs):
    defaults = dict(requested_scope=ScopeKind.ALL, returned_scope=ScopeKind.ALL,
                    result_kind=ResultKind.SNAPSHOT, exhaustion=Exhaustion.EXHAUSTED,
                    coverage_complete=True, native_loss=LossEvidence(False, 0),
                    source_at=NOW - timedelta(hours=1), retrieved_at=NOW, contributed=True)
    return ResultEvidence(**(defaults | kwargs))


def acquire(ledger, clock):
    with ledger.measure(Level.ACQUISITION, Operation.PRICES) as acquisition:
        with ledger.measure(Level.HTTP, Operation.PRICES):
            clock.advance(2)
        acquisition.set_result(evidence())
    with ledger.measure(Level.VALIDATION, Operation.PRICES) as validation:
        validation.set_result(evidence())


def test_success_separates_demand_acquisition_http_validation_publication(ledger, clock):
    with ledger.measure(Level.DEMAND, Operation.PRICES):
        acquire(ledger, clock)
        with ledger.measure(Level.PUBLICATION, Operation.PRICES):
            clock.advance(1)
    assert ledger.snapshot().total_http_attempts == 1
    for level in Level:
        assert metric(ledger, level).started == metric(ledger, level).successes == 1
    assert metric(ledger, Level.HTTP).duration_seconds == 2
    assert metric(ledger, Level.ACQUISITION).duration_seconds == 2
    assert metric(ledger, Level.DEMAND).duration_seconds == 3
    assert metric(ledger, Level.VALIDATION).last_success_at == NOW + timedelta(seconds=2)
    assert metric(ledger, Level.PUBLICATION).last_success_at == NOW + timedelta(seconds=3)


def test_retry_is_additional_attempt_not_added_twice(ledger):
    with ledger.measure(Level.HTTP, Operation.PRICES) as first:
        first.fail(Failure(FailureCategory.COMMUNICATION))
    ledger.retry_scheduled(Level.HTTP, Operation.PRICES)
    with ledger.measure(Level.HTTP, Operation.PRICES, retry=True):
        pass
    snapshot = ledger.snapshot()
    assert snapshot.total_http_attempts == snapshot.data_attempts == 2
    assert snapshot.data_retries == 1
    assert metric(ledger, Level.HTTP).retries_dispatched == 1
    assert metric(ledger, Level.HTTP).retries_scheduled == 1


def test_oauth_plus_two_data_attempts_totals_three(ledger):
    with ledger.measure(Level.HTTP, Operation.AUTHENTICATION, http_kind=HTTPKind.AUTHENTICATION):
        pass
    with ledger.measure(Level.HTTP, Operation.PRICES):
        pass
    with ledger.measure(Level.HTTP, Operation.PRICES, retry=True):
        pass
    snapshot = ledger.snapshot()
    assert (snapshot.authentication_attempts, snapshot.data_attempts, snapshot.data_retries) == (1, 2, 1)
    assert snapshot.total_http_attempts == 3


def test_authentication_retry_is_not_data_retry(ledger):
    for retry in (False, True):
        with ledger.measure(Level.HTTP, Operation.AUTHENTICATION, http_kind=HTTPKind.AUTHENTICATION, retry=retry):
            pass
    snapshot = ledger.snapshot()
    assert snapshot.authentication_attempts == 2 and snapshot.authentication_retries == 1
    assert snapshot.data_attempts == snapshot.data_retries == 0


def test_failed_http_survives_acquisition_failure(ledger, clock):
    with pytest.raises(TimeoutError):
        with ledger.measure(Level.ACQUISITION, Operation.PRICES):
            with ledger.measure(Level.HTTP, Operation.PRICES):
                clock.advance(4)
                raise TimeoutError("sensitive transport internals")
    assert ledger.snapshot().total_http_attempts == 1
    for level in (Level.HTTP, Level.ACQUISITION):
        assert metric(ledger, level).failures == 1
        assert metric(ledger, level).duration_seconds == 4
        assert metric(ledger, level).last_success_at is None


def test_parse_failure_retains_successful_http_attempt(ledger):
    with pytest.raises(ValueError):
        with ledger.measure(Level.ACQUISITION, Operation.PRICES):
            with ledger.measure(Level.HTTP, Operation.PRICES):
                pass
            raise ValueError("raw payload parsing failed")
    assert metric(ledger, Level.HTTP).successes == 1
    assert metric(ledger, Level.ACQUISITION).failures == 1
    assert metric(ledger, Level.VALIDATION).last_success_at is None


def test_validation_failure_retains_acquisition_and_http(ledger, clock):
    with ledger.measure(Level.ACQUISITION, Operation.PRICES) as acquisition:
        with ledger.measure(Level.HTTP, Operation.PRICES):
            clock.advance(2)
        acquisition.set_result(evidence())
    with pytest.raises(ValueError):
        with ledger.measure(Level.VALIDATION, Operation.PRICES) as validation:
            validation.fail(Failure(FailureCategory.PROVIDER_OR_OTHER, FailureCode.VALIDATION))
            raise ValueError("sensitive raw record")
    assert ledger.snapshot().total_http_attempts == 1
    assert metric(ledger, Level.VALIDATION).failures == 1
    assert metric(ledger, Level.VALIDATION).last_success_at is None
    assert metric(ledger, Level.PUBLICATION).successes == 0


def test_publication_rollback_cannot_erase_attempts_or_publish_candidate(ledger, clock):
    live_repository = {"generation": 1}
    acquire(ledger, clock)
    candidate = {"generation": 2}
    with pytest.raises(OSError):
        with ledger.measure(Level.PUBLICATION, Operation.PRICES) as publication:
            publication.fail(Failure(FailureCategory.PROVIDER_OR_OTHER, FailureCode.PUBLICATION))
            raise OSError("synthetic checkpoint failure")
        live_repository.update(candidate)
    assert live_repository == {"generation": 1}
    assert ledger.snapshot().total_http_attempts == 1
    assert metric(ledger, Level.VALIDATION).successes == 1
    assert metric(ledger, Level.PUBLICATION).failures == 1
    assert metric(ledger, Level.PUBLICATION).last_success_at is None


def test_unmeasured_http_is_unknown_even_when_acquisitions_are_measured(clock):
    ledger = Accounting(measured_levels=(Level.ACQUISITION,), wall_clock=clock.wall)
    with ledger.measure(Level.HTTP, Operation.PRICES):
        pass
    with ledger.measure(Level.ACQUISITION, Operation.PRICES):
        pass
    exported = export_snapshot(ledger.snapshot())
    assert exported["total_http_attempts"] is None
    assert exported["authentication_attempts"] is exported["data_attempts"] is None
    assert len(exported["metrics"]) == len(Operation)


def test_partly_measured_http_never_implies_complete_total():
    ledger = Accounting(measured_http=(HTTPKind.DATA,))
    with ledger.measure(Level.HTTP, Operation.PRICES):
        pass
    snapshot = ledger.snapshot()
    assert snapshot.data_attempts == 1 and snapshot.authentication_attempts is None
    assert snapshot.total_http_attempts is None


def test_scheduled_but_cancelled_retry_is_not_an_attempt(ledger):
    ledger.retry_scheduled(Level.HTTP, Operation.PRICES)
    prepared = ledger.measure(Level.HTTP, Operation.PRICES, retry=True)
    assert not prepared.entered
    assert metric(ledger, Level.HTTP).retries_scheduled == 1
    assert ledger.snapshot().data_attempts == ledger.snapshot().data_retries == 0


@pytest.mark.parametrize("event", [CacheOutcome.HIT_FRESH, CacheOutcome.HIT_STALE])
def test_cache_hits_complete_acquisition_without_http_or_new_timestamps(ledger, clock, event):
    original = evidence()
    clock.advance(300)
    with ledger.measure(Level.ACQUISITION, Operation.PRICES) as span:
        ledger.cache(CacheLayer.NATIVE, event)
        span.set_result(original)
    assert ledger.snapshot().total_http_attempts == 0
    assert ledger.snapshot().last_result is original
    assert ledger.snapshot().last_result.retrieved_at == NOW
    assert ledger.snapshot().last_result.source_at == NOW - timedelta(hours=1)
    assert (CacheLayer.NATIVE, event, 1) in ledger.snapshot().caches


def test_miss_and_refresh_are_separate_nonexclusive_events(ledger, clock):
    ledger.cache(CacheLayer.NATIVE, CacheOutcome.MISS)
    ledger.cache(CacheLayer.NATIVE, CacheOutcome.REFRESH)
    acquire(ledger, clock)
    assert ledger.snapshot().total_http_attempts == 1
    for event in (CacheOutcome.MISS, CacheOutcome.REFRESH):
        assert (CacheLayer.NATIVE, event, 1) in ledger.snapshot().caches
        assert (CacheLayer.CORE, event, 0) in ledger.snapshot().caches


async def test_two_demands_share_one_acquisition_and_auth_exchange(ledger):
    started, release = asyncio.Event(), asyncio.Event()

    async def shared():
        with ledger.measure(Level.ACQUISITION, Operation.PRICES) as acquisition:
            ledger.cache(CacheLayer.NATIVE, CacheOutcome.REFRESH)
            with ledger.measure(Level.HTTP, Operation.AUTHENTICATION, http_kind=HTTPKind.AUTHENTICATION):
                started.set()
                await release.wait()
            with ledger.measure(Level.HTTP, Operation.PRICES):
                pass
            acquisition.set_result(evidence())
        return 42

    task = asyncio.create_task(shared())

    async def demand(waiter):
        with ledger.measure(Level.DEMAND, Operation.PRICES):
            if waiter:
                ledger.cache(CacheLayer.NATIVE, CacheOutcome.COALESCED)
            return await task

    first = asyncio.create_task(demand(False))
    await started.wait()
    second = asyncio.create_task(demand(True))
    release.set()
    assert await asyncio.gather(first, second) == [42, 42]
    assert metric(ledger, Level.DEMAND).started == 2
    assert metric(ledger, Level.ACQUISITION).started == 1
    assert ledger.snapshot().authentication_attempts == ledger.snapshot().data_attempts == 1
    assert (CacheLayer.NATIVE, CacheOutcome.COALESCED, 1) in ledger.snapshot().caches


def test_failed_refresh_preserves_retained_data_source_and_retrieval(ledger, clock):
    with ledger.measure(Level.ACQUISITION, Operation.PRICES) as span:
        span.set_result(evidence())
    original = ledger.snapshot().last_result
    clock.advance(50)
    with ledger.measure(Level.HTTP, Operation.PRICES) as span:
        span.fail(Failure(FailureCategory.COMMUNICATION))
    ledger.cache(CacheLayer.CORE, CacheOutcome.HIT_STALE)
    assert ledger.snapshot().last_result == original
    assert export_snapshot(ledger.snapshot())["last_result"]["retrieved_at"] == NOW.isoformat()


@pytest.mark.parametrize("category", list(FailureCategory))
def test_typed_failure_category_retained_without_exception_internals(ledger, category):
    failure = Failure(category, http_status=429 if category is FailureCategory.RATE_LIMIT else None,
                      retryable=True, retry_after_seconds=30 if category is FailureCategory.RATE_LIMIT else None)
    with ledger.measure(Level.HTTP, Operation.PRICES) as span:
        span.fail(failure)
    row = metric(ledger, Level.HTTP)
    assert row.failures == 1 and row.last_failure == failure
    assert row.rate_limits == (1 if category is FailureCategory.RATE_LIMIT else 0)


@pytest.mark.parametrize("invalid", [-1, float("nan"), float("inf"), "wait a bit", True])
def test_invalid_retry_after_is_not_invented(invalid):
    with pytest.raises(ValueError):
        Failure(FailureCategory.RATE_LIMIT, retry_after_seconds=invalid)
    assert Failure(FailureCategory.RATE_LIMIT).retry_after_seconds is None


def test_native_canonical_and_eligibility_loss_are_distinct(ledger):
    native = LossEvidence(True, 3)
    ledger.losses(LossStage.NATIVE, native)
    with ledger.measure(Level.VALIDATION, Operation.PRICES) as span:
        span.set_result(evidence(native_loss=native, coverage_complete=False))
    ledger.losses(LossStage.CANONICAL, LossEvidence(True, 1))
    ledger.losses(LossStage.ELIGIBILITY, LossEvidence(True, 5))
    losses = dict(ledger.snapshot().losses)
    assert losses == {LossStage.NATIVE: native, LossStage.CANONICAL: LossEvidence(True, 1),
                      LossStage.ELIGIBILITY: LossEvidence(True, 5)}
    # Inherited native loss is metadata, not another canonical/native rejection event.
    assert metric(ledger, Level.VALIDATION).successes == 0
    assert metric(ledger, Level.VALIDATION).partials == 1


def test_unknown_rejection_count_survives_later_measured_report(ledger):
    ledger.losses(LossStage.NATIVE, LossEvidence(True, None))
    ledger.losses(LossStage.NATIVE, LossEvidence(True, 4))
    assert dict(ledger.snapshot().losses)[LossStage.NATIVE] == LossEvidence(True, None)
    assert dict(ledger.snapshot().losses)[LossStage.CANONICAL] == LossEvidence()


def test_rejection_signal_does_not_fabricate_unsupported_count(ledger):
    ledger.losses(LossStage.NATIVE, LossEvidence(False, None))
    assert dict(ledger.snapshot().losses)[LossStage.NATIVE] == LossEvidence(False, None)


@pytest.mark.parametrize("kwargs", [dict(requested_scope=ScopeKind.UNKNOWN), dict(returned_scope=ScopeKind.UNKNOWN), dict(coverage_complete=None),
                                  dict(native_loss=LossEvidence(True, None)), dict(exhaustion=Exhaustion.INCOMPLETE)])
def test_exhaustion_or_http_success_does_not_establish_complete_native_success(ledger, kwargs):
    with ledger.measure(Level.HTTP, Operation.PRICES):
        pass
    with ledger.measure(Level.VALIDATION, Operation.PRICES) as span:
        span.set_result(evidence(**kwargs))
    assert metric(ledger, Level.HTTP).successes == 1
    assert metric(ledger, Level.VALIDATION).last_success_at is None
    assert metric(ledger, Level.VALIDATION).partials == 1


def test_export_has_no_path_for_nested_secrets_coordinates_labels_or_payloads(ledger, monkeypatch):
    marker = "DO-NOT-EXPORT-SYNTHETIC-SECRET"
    dangerous = {key: marker for key in ("Authorization", "api_key", "oauth_token", "headers", "payload",
                                        "cursor", "cursor_hash", "checkpoint", "saved_location_label", "favourite_alias")}
    dangerous["coordinates"] = {"latitude": -33.123456, "longitude": 151.123456}
    monkeypatch.setenv("FPA_TEST_SECRET", marker)
    ledger.private_client_data = {"nested": dangerous}
    with ledger.measure(Level.ACQUISITION, Operation.PRICES) as span:
        span.set_result(dangerous)
    with pytest.raises(ValueError):
        with ledger.measure(Level.HTTP, Operation.PRICES):
            raise ValueError(marker)
    data = json.dumps(ledger.diagnostics(enabled=True))
    assert marker not in data
    for key in dangerous:
        assert key not in data
    assert "-33.123456" not in data and "151.123456" not in data
    assert ledger.snapshot().accounting_degraded


@pytest.mark.parametrize("bad", ["https://provider.test/private?token=secret", "home nickname", {"nested": "secret"}])
def test_unknown_operations_cannot_create_keys_or_leak_values(ledger, bad):
    before = len(ledger.snapshot().metrics)
    with ledger.measure(Level.HTTP, bad):
        pass
    assert len(ledger.snapshot().metrics) == before
    assert ledger.snapshot().total_http_attempts == 0
    assert "secret" not in json.dumps(ledger.diagnostics(enabled=True))


def test_fabricated_snapshot_cannot_smuggle_free_form_fields(ledger):
    snapshot = ledger.snapshot()
    for forged in (replace(snapshot, epoch="user-secret"), replace(snapshot, last_result={"secret": "value"}),
                   replace(snapshot, metrics=(replace(snapshot.metrics[0], last_failure={"exception": "private"}),) + snapshot.metrics[1:])):
        with pytest.raises(ValueError):
            export_snapshot(forged)


def test_snapshot_and_export_mutation_cannot_change_internal_accounting(ledger):
    snapshot = ledger.snapshot()
    with pytest.raises(FrozenInstanceError):
        snapshot.metrics[0].started = 900
    exported = export_snapshot(snapshot)
    exported["metrics"][0]["started"] = 999
    assert ledger.snapshot().metrics[0].started == 0


def test_repeated_work_and_failures_have_fixed_cardinality(ledger):
    before = ledger.snapshot()
    for _ in range(2000):
        with ledger.measure(Level.HTTP, Operation.PRICES) as span:
            span.fail(Failure(FailureCategory.PROVIDER_OR_OTHER))
        ledger.cache(CacheLayer.NATIVE, CacheOutcome.MISS)
    after = ledger.snapshot()
    assert len(after.metrics) == len(before.metrics) == len(Level) * len(Operation)
    assert len(after.caches) == 10 and len(after.losses) == 3
    assert after.total_http_attempts == metric(ledger, Level.HTTP).failures == 2000
    assert len(json.dumps(export_snapshot(after))) < 20000


@pytest.mark.parametrize("presentation", ["disabled", "enabled", "broken", "cancelled"])
def test_presentation_never_controls_acquisition_cache_validation_publication(ledger, clock, presentation):
    def sink(data):
        if presentation == "broken":
            raise RuntimeError("synthetic export failure")
        if presentation == "cancelled":
            raise asyncio.CancelledError

    ledger.diagnostics(enabled=presentation != "disabled", sink=sink)
    ledger.cache(CacheLayer.CORE, CacheOutcome.MISS)
    acquire(ledger, clock)
    with ledger.measure(Level.PUBLICATION, Operation.PRICES):
        result = "published"
    assert result == "published" and ledger.snapshot().total_http_attempts == 1
    assert metric(ledger, Level.VALIDATION).successes == metric(ledger, Level.PUBLICATION).successes == 1
    assert ledger.snapshot().presentation_degraded == (presentation in {"broken", "cancelled"})


async def test_concurrent_async_operations_have_local_durations_and_correct_totals(ledger, clock):
    barrier = asyncio.Event()

    async def work(op, fail):
        with ledger.measure(Level.ACQUISITION, op) as span:
            with ledger.measure(Level.HTTP, op):
                await barrier.wait()
            if fail:
                span.fail(Failure(FailureCategory.PROVIDER_OR_OTHER))
            else:
                span.set_result(evidence())

    tasks = [asyncio.create_task(work(Operation.PRICES if i % 2 else Operation.REFERENCE, i % 2)) for i in range(100)]
    await asyncio.sleep(0)
    clock.advance(5)
    barrier.set()
    await asyncio.gather(*tasks)
    assert ledger.snapshot().total_http_attempts == 100
    assert metric(ledger, Level.ACQUISITION).failures == 50
    assert metric(ledger, Level.ACQUISITION, Operation.REFERENCE).successes == 50
    assert metric(ledger, Level.HTTP).duration_seconds == 250
    assert metric(ledger, Level.HTTP, Operation.REFERENCE).duration_seconds == 250


async def test_cancellation_propagates_and_finalizes_dispatched_attempt(ledger, clock):
    started = asyncio.Event()

    async def work():
        with ledger.measure(Level.ACQUISITION, Operation.PRICES):
            with ledger.measure(Level.HTTP, Operation.PRICES):
                started.set()
                await asyncio.Event().wait()

    task = asyncio.create_task(work())
    await started.wait()
    clock.advance(3)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    for level in (Level.HTTP, Level.ACQUISITION):
        row = metric(ledger, level)
        assert row.cancellations == 1 and row.duration_seconds == 3
        assert row.failures == row.successes == 0
    assert ledger.snapshot().total_http_attempts == 1


def test_json_checkpoint_restore_retains_epoch_with_explicit_crash_gap(ledger, clock):
    acquire(ledger, clock)
    payload = json.loads(json.dumps(ledger.checkpoint()))
    clock.advance(10)
    restored = Accounting.restore(payload, wall_clock=clock.wall, monotonic_clock=clock.tick)
    snapshot = restored.snapshot()
    assert snapshot.epoch == ledger.snapshot().epoch
    assert snapshot.total_http_attempts == 1
    assert snapshot.history is History.RESTORED and not snapshot.history_complete
    assert snapshot.process_started_at == NOW + timedelta(seconds=12)
    assert snapshot.accounting_since == NOW
    assert snapshot.durable_through == NOW + timedelta(seconds=2)
    with restored.measure(Level.HTTP, Operation.PRICES):
        pass
    assert restored.snapshot().total_http_attempts == 2


@pytest.mark.parametrize("change", ["missing", "schema", "nested_secret", "too_many", "negative", "retry_overcount", "duplicate"])
def test_invalid_persistence_becomes_explicit_incomplete_history(ledger, change):
    data = ledger.checkpoint()
    if change == "missing":
        data = None
    elif change == "schema":
        data["schema_version"] = 999
    elif change == "nested_secret":
        data["metrics"][0]["private"] = {"api_key": "synthetic-secret"}
    elif change == "too_many":
        data["metrics"] *= 2
    elif change == "negative":
        data["data_attempts"] = -1
    elif change == "retry_overcount":
        data["data_retries"] = 99
    else:
        data["metrics"][1] = deepcopy(data["metrics"][0])
    restored = Accounting.restore(data)
    assert restored.snapshot().history is (History.MISSING if change == "missing" else History.CORRUPT)
    assert not restored.snapshot().history_complete
    assert restored.snapshot().epoch != ledger.snapshot().epoch
    assert "synthetic-secret" not in json.dumps(restored.checkpoint())


def test_unfinished_dispatched_attempt_survives_checkpoint(ledger):
    span = ledger.measure(Level.HTTP, Operation.PRICES)
    span.__enter__()
    restored = Accounting.restore(ledger.checkpoint())
    row = metric(restored, Level.HTTP)
    assert row.started == 1 and row.successes + row.failures + row.cancellations == 0
    assert not restored.snapshot().history_complete
    span.__exit__(None, None, None)


def test_reset_excludes_old_inflight_completions_and_discloses_history_boundary(ledger):
    span = ledger.measure(Level.HTTP, Operation.PRICES)
    span.__enter__()
    old_epoch = ledger.snapshot().epoch
    ledger.reset()
    span.__exit__(None, None, None)
    snapshot = ledger.snapshot()
    assert snapshot.epoch != old_epoch and snapshot.resets == 1
    assert snapshot.history is History.RESET and not snapshot.history_complete
    assert snapshot.total_http_attempts == metric(ledger, Level.HTTP).successes == 0


def test_persistence_failure_degrades_coverage_not_provider_outcome(ledger, clock):
    acquire(ledger, clock)
    ledger.persistence_failed()
    assert ledger.snapshot().accounting_degraded and not ledger.snapshot().history_complete
    assert metric(ledger, Level.ACQUISITION).failures == 0
    assert metric(ledger, Level.VALIDATION).successes == 1


def test_bad_measurement_clocks_do_not_break_business_work():
    def broken():
        raise RuntimeError("clock observer broke")
    ledger = Accounting(wall_clock=broken, monotonic_clock=broken)
    with ledger.measure(Level.HTTP, Operation.PRICES):
        value = 123
    assert value == 123 and ledger.snapshot().total_http_attempts == 1
    assert metric(ledger, Level.HTTP).duration_seconds is None
    assert metric(ledger, Level.HTTP).last_attempt_at is None
    assert not ledger.snapshot().history_complete


def test_repeated_finalization_cannot_double_count(ledger):
    span = ledger.measure(Level.HTTP, Operation.PRICES)
    span.__enter__()
    span.__exit__(None, None, None)
    span.__exit__(None, None, None)
    assert ledger.snapshot().total_http_attempts == metric(ledger, Level.HTTP).successes == 1


def test_unmeasured_cache_layers_are_unknown_not_zero():
    ledger = Accounting(measured_cache_layers=(CacheLayer.NATIVE,))
    ledger.cache(CacheLayer.CORE, CacheOutcome.MISS)
    ledger.cache(CacheLayer.NATIVE, CacheOutcome.MISS)
    rows = ledger.checkpoint()["caches"]
    assert all(row["count"] is None for row in rows if row["layer"] == "core")
    restored = Accounting.restore(ledger.checkpoint(), measured_cache_layers=(CacheLayer.NATIVE,))
    assert restored.snapshot().history is History.RESTORED
    assert restored.snapshot().caches == ledger.snapshot().caches


def test_saturated_counters_disclose_truncation_and_remain_consistent(ledger):
    payload = ledger.checkpoint()
    row = next(row for row in payload["metrics"] if row["level"] == "http" and row["operation"] == "prices")
    row["started"] = row["successes"] = MAX_COUNT
    payload["data_attempts"] = payload["total_http_attempts"] = MAX_COUNT
    saturated = Accounting.restore(payload)
    assert saturated.snapshot().history is History.RESTORED
    with saturated.measure(Level.HTTP, Operation.PRICES):
        business_result = "still runs"
    assert business_result == "still runs"
    assert saturated.snapshot().total_http_attempts == MAX_COUNT
    assert Degradation.SATURATED in saturated.snapshot().degradation_reasons
    assert saturated.checkpoint()["accounting_degraded"]


def test_failed_result_cannot_be_overwritten_by_later_partial_metadata(ledger):
    with ledger.measure(Level.ACQUISITION, Operation.PRICES) as span:
        span.fail(Failure(FailureCategory.AUTH))
        span.set_result(evidence(coverage_complete=False))
    assert metric(ledger, Level.ACQUISITION).failures == 1
    assert metric(ledger, Level.ACQUISITION).partials == 0


def test_publication_io_failure_is_not_provider_communication_failure(ledger):
    with pytest.raises(OSError):
        with ledger.measure(Level.PUBLICATION, Operation.PRICES):
            raise OSError("synthetic disk failure")
    failure = metric(ledger, Level.PUBLICATION).last_failure
    assert failure.category is FailureCategory.PROVIDER_OR_OTHER
    assert failure.code is FailureCode.PUBLICATION


def test_monotonic_duration_survives_wall_clock_reversal(clock):
    wall = [NOW]
    ledger = Accounting(wall_clock=lambda: wall[0], monotonic_clock=clock.tick)
    with ledger.measure(Level.HTTP, Operation.PRICES):
        wall[0] -= timedelta(days=1)
        clock.advance(3)
    assert metric(ledger, Level.HTTP).duration_seconds == 3


def test_restart_preserves_unknown_rejection_count(ledger):
    ledger.losses(LossStage.NATIVE, LossEvidence(True, None))
    restored = Accounting.restore(ledger.checkpoint())
    restored.losses(LossStage.NATIVE, LossEvidence(True, 1))
    assert dict(restored.snapshot().losses)[LossStage.NATIVE] == LossEvidence(True, None)


def test_reset_starts_fresh_loss_measurement_without_reusing_prior_unknowns(ledger):
    ledger.losses(LossStage.NATIVE, LossEvidence(True, None))
    ledger.reset()
    ledger.losses(LossStage.NATIVE, LossEvidence(True, 3))
    assert dict(ledger.snapshot().losses)[LossStage.NATIVE] == LossEvidence(True, 3)


def test_instrumentation_change_starts_explicit_new_history(ledger):
    restored = Accounting.restore(ledger.checkpoint(), measured_levels=(Level.ACQUISITION,))
    assert restored.snapshot().history is History.CORRUPT
    assert not restored.snapshot().history_complete
    assert restored.snapshot().total_http_attempts is None


def test_checkpoint_generation_does_not_claim_it_was_saved(ledger):
    data = ledger.checkpoint()
    assert data["durable_through"] is None
    ledger.mark_persisted(NOW)
    assert ledger.snapshot().durable_through == NOW
    ledger.persistence_failed()
    assert ledger.snapshot().durable_through == NOW
    assert ledger.snapshot().degradation_reasons == (Degradation.PERSISTENCE,)


async def test_staggered_concurrent_timings_are_operation_local(ledger, clock):
    a_started, b_started, release_a, release_b = (asyncio.Event() for _ in range(4))

    async def work(operation, started, release):
        with ledger.measure(Level.HTTP, operation):
            started.set()
            await release.wait()

    a = asyncio.create_task(work(Operation.PRICES, a_started, release_a))
    await a_started.wait()
    clock.advance(2)
    b = asyncio.create_task(work(Operation.REFERENCE, b_started, release_b))
    await b_started.wait()
    clock.advance(2)
    release_a.set()
    await a
    clock.advance(3)
    release_b.set()
    await b
    assert metric(ledger, Level.HTTP).duration_seconds == 4
    assert metric(ledger, Level.HTTP, Operation.REFERENCE).duration_seconds == 5
    assert ledger.snapshot().total_http_attempts == 2


@pytest.mark.parametrize("kwargs", [dict(category="secret"), dict(category=FailureCategory.AUTH, code="secret"),
                                  dict(category=FailureCategory.AUTH, http_status="Authorization"),
                                  dict(category=FailureCategory.AUTH, retryable={"token": "secret"})])
def test_structured_failure_fields_reject_arbitrary_text_and_nested_data(kwargs):
    with pytest.raises(ValueError):
        Failure(**kwargs)


@pytest.mark.parametrize("occurred,count", [(False, 1), (True, 0), (None, 4), (True, -1), (True, True)])
def test_invalid_loss_counts_cannot_be_exported(occurred, count):
    with pytest.raises(ValueError):
        LossEvidence(occurred, count)

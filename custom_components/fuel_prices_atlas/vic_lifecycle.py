"""VIC routine phase evidence. The original accounting journal stays authoritative."""
from .routine_sequence import numbered_events, reversed_events

import logging
from collections import Counter
from dataclasses import replace
from datetime import datetime, timedelta
from functools import lru_cache

from . import fuelcheck_storage as storage, provider_snapshots as sources
from .routine_policy import utc

_LOGGER = logging.getLogger(__name__)
_SCHEMA = "fpa.vic.lifecycle.v1"
_PHASES = {
    "headers_uncommitted": ("http_status", "server_not_before"),
    "download_started": (),
    "download_interrupted": ("byte_count",),
    "download_completed": ("byte_count", "envelope"),
    "body_persisted": (),
    "validation_started": (),
    "validation_completed": ("reason_code", "accepted_records", "rejected_records"),
    "publication_started": (),
    "publication_completed": (),
    "publication_interrupted": (),
    "cancelled": (),
    "failure_observed": ("failed_stage", "failure_code", "exception_type"),
}
_FAILED_STAGES = {
    "preflight", "connection_or_headers", "response_metadata", "body_stream", "body_finalisation",
    "body_persistence", "publication_commit", "consumer_publication", "response_accounting",
}
_FAILURE_CODES = {
    "http_status_rejected", "content_type_rejected", "body_size_limit", "timeout",
    "body_stream_failed", "connection_or_headers_failed", "preflight_failed", "body_finalisation_failed",
    "response_metadata_failed", "body_persistence_failed", "publication_commit_failed",
    "consumer_publication_failed", "response_accounting_failed", "cancelled", "clock_anomaly",
}
_EXCEPTIONS = {
    "AcquisitionError", "CancelledError", "ClientConnectionError", "ClientConnectorError",
    "ClientConnectorDNSError", "ClientPayloadError", "ConnectionError", "OSError", "ServerDisconnectedError",
    "ServerTimeoutError", "StorageError", "TimeoutError", "TypeError", "ValueError", "other",
}


def _path(store, request_id):
    return store.path.parent / "VIC-lifecycle" / f"r-{request_id:09d}"


def _identity(store, request_id):
    return {
        "schema": _SCHEMA,
        "binding": storage.digest(storage.encode(store.origin)),
        "request_id": request_id,
        "correlation_id": f"vic-{request_id:09d}",
    }


def append(store, request_id, phase, at, details):
    if set(details) != set(_PHASES[phase]):
        raise storage.StorageError("vic_lifecycle_fields_invalid")
    path = _path(store, request_id)
    parent = storage.PrivateDirectory(path.parent, create=not path.parent.exists())
    if getattr(store,'_vic_flat_lifecycle',False):
        try:
            name=f'r-{request_id:09d}-'+phase.replace('_','-')+'.json'
            with parent.locked():
                if not parent.exists(name):
                    parent.write_once(name,storage.encode({
                        **_identity(store,request_id),'phase':phase,'at':utc(at).isoformat(),**details,
                    }))
        finally:parent.close()
        return
    parent.close()
    directory = storage.PrivateDirectory(path, create=not path.exists())
    try:
        name = phase.replace("_", "-") + ".json"
        with directory.locked():
            if name not in directory.names():
                directory.write_once(name, storage.encode({
                    **_identity(store, request_id), "phase": phase, "at": utc(at).isoformat(), **details,
                }))
    finally:
        directory.close()


def read(store, request_id):
    path = _path(store, request_id)
    flat=getattr(store,'_vic_flat_lifecycle',False)
    if flat:path=path.parent
    if not path.exists() and not path.is_symlink():
        return {}
    directory = storage.PrivateDirectory(path)
    try:
        phases = {}
        identity = _identity(store, request_id)
        names = None if flat else set(directory.names())
        for phase, fields in _PHASES.items():
            name = phase.replace("_", "-") + ".json"
            if flat:name=f'r-{request_id:09d}-'+name
            if not (directory.exists(name) if flat else name in names):
                continue
            row = storage.decode(directory.read(name))
            if (type(row) is not dict or set(row) != set(identity) | {"phase", "at", *fields}
                    or any(row[k] != v for k, v in identity.items()) or row["phase"] != phase):
                raise storage.StorageError("vic_lifecycle_identity_conflict")
            utc(datetime.fromisoformat(row["at"]))
            if "byte_count" in row and (type(row["byte_count"]) is not int or
                                        not 0 <= row["byte_count"] <= 33 * 1024 * 1024):
                raise storage.StorageError("vic_lifecycle_size_invalid")
            if phase == "download_completed":
                row["envelope"] = sources.Envelope.restore(row["envelope"]).public()
            if phase == "validation_completed":
                from .vic_beta import REASONS
                if (row["reason_code"] not in (*REASONS, "vic_internal_validation_failure", "vic_original_retention_failed")
                        or any(row[key] is not None and (type(row[key]) is not int or row[key] < 0)
                               for key in ("accepted_records", "rejected_records"))):
                    raise storage.StorageError("vic_lifecycle_validation_invalid")
            if phase == "failure_observed" and (row["failed_stage"] not in _FAILED_STAGES
                    or row["failure_code"] not in _FAILURE_CODES or row["exception_type"] not in _EXCEPTIONS):
                raise storage.StorageError("vic_lifecycle_failure_invalid")
            if phase == "headers_uncommitted":
                if type(row["http_status"]) is not int or not 100 <= row["http_status"] <= 599:
                    raise storage.StorageError("vic_lifecycle_http_status_invalid")
                if row["server_not_before"] is not None:
                    utc(datetime.fromisoformat(row["server_not_before"]))
            phases[phase] = {key: row[key] for key in ("at", *fields)}
        return phases
    finally:
        directory.close()


def retained_document(store, reservation, status, phases, now):
    """Only an exact, request-bound receipt may re-enter the admission path."""
    started = utc(datetime.fromisoformat(reservation["at"]))
    if now < started or any(not started <= utc(datetime.fromisoformat(row["at"])) <= now for row in phases.values()):
        raise storage.StorageError("vic_lifecycle_clock_conflict")
    completed = phases.get("download_completed")
    if completed is None:
        return None
    envelope = sources.Envelope.restore(completed["envelope"])
    if (status != 200 or envelope.provider != "VIC" or envelope.operation != reservation["operation"]
            or envelope.evidence != "trusted_transport" or envelope.started != started
            or not started <= envelope.finished <= utc(datetime.fromisoformat(completed["at"]))):
        raise storage.StorageError("vic_lifecycle_receipt_conflict")
    name = "body-" + envelope.body_sha256 + ".bin"
    if name not in store.io.names() and "body_persisted" not in phases:
        return None
    raw = store.io.read(name)
    if len(raw) != completed["byte_count"] or sources.sha(raw) != envelope.body_sha256:
        raise storage.StorageError("vic_lifecycle_body_conflict")
    return sources.Document(raw, envelope)


def retirement_failure_proven(store,cycle):
    """Prove a failed single request has one bound body, or failed before download."""
    requests=cycle.get('requests') or []
    if len(requests)!=1:return False
    try:phases=read(store,requests[0])
    except (OSError,ValueError,TypeError,KeyError,RecursionError,OverflowError):return False
    diagnostic=cycle.get('processing_diagnostic') or {}
    envelope=diagnostic.get('response_envelope')
    if (diagnostic.get('original_retained') is True
            and diagnostic.get('retention_verification')=='persistent_readback_sha256'
            and isinstance(envelope,dict)):
        return ('body_persisted' in phases and 'download_completed' in phases
                and phases['download_completed'].get('envelope')==envelope)
    failure=phases.get('failure_observed') or {}
    stage=failure.get('failed_stage')
    return (stage in ('preflight','connection_or_headers','response_metadata')
            and failure.get('failure_code') in (stage+'_failed','timeout')
            and set(phases)<={'failure_observed','headers_uncommitted'})


class Trace:
    """Record allowlisted checkpoints without putting response headers into logs."""

    def __init__(self, host, store):
        self.host = host
        self.store = store
        self.request_id = None
        self.phase = None
        self.failed = False
        self.failure = None
        self.document = None
        self.last_verified = None

    async def record(self, phase, **details):
        self.phase = phase
        if self.request_id is not None:
            await self.host.vic_io(self.write, phase, details)

    def write(self, phase, details):
        try:
            append(self.store, self.request_id, phase, self.host.clock(), details)
            if phase in ("download_completed", "body_persisted", "validation_completed", "publication_completed"):
                if phase != "validation_completed" or details["reason_code"] != "vic_internal_validation_failure":
                    self.last_verified = phase
        except Exception:
            if not self.failed:
                _LOGGER.warning("FPA VIC lifecycle checkpoint could not be persisted for request %s", self.request_id)
            self.failed = True
            self.host.vic_lifecycle_write_failed = True

    def observe_failure(self, stage, error, reason=None):
        if self.failure is not None:
            return
        kind = type(error).__name__
        safe_code = getattr(error, "code", None)
        code = reason or (safe_code if safe_code in ("cancelled", "clock_anomaly") else
                          "timeout" if isinstance(error, TimeoutError) else stage + "_failed")
        self.failure = {
            "failed_stage": stage,
            "failure_code": code,
            "exception_type": kind if kind in _EXCEPTIONS else "other",
        }
        if self.request_id is not None:
            self.write("failure_observed", self.failure)

    async def fail(self, stage, error, reason=None):
        if self.failure is None:
            await self.host.vic_io(self.observe_failure, stage, error, reason)

    def retain_download(self, document):
        """Hash and persistence are in the same drained worker after EOF."""
        self.document = document
        self.write("download_completed", {"byte_count": len(document.body), "envelope": document.envelope.public()})
        try:
            self.store.retain_vic_response(document)
        except Exception as error:
            self.observe_failure("body_persistence", error, "body_persistence_failed")
            raise
        self.write("body_persisted", {})
        return document


def public(store, state):
    """Report only the latest reservation and its correlated durable phases."""
    latest = next(((i,event) for i,event in reversed_events(state) if event["kind"] == "reserve"), None)
    if latest is None:
        return None
    request_id, reserve = latest
    result = {
        "request_id": request_id, "correlation_id": f"vic-{request_id:09d}",
        "operation": reserve["operation"], "reserved_at": reserve["at"],
    }
    for sequence, event in numbered_events(state):
        if sequence <= request_id:
            continue
        if event.get("request") == request_id and event["kind"] in ("handoff", "response"):
            result[event["kind"] + "_at"] = event["at"]
            if event["kind"] == "response":
                result["http_status"] = event["status"]
                result["server_not_before"] = event.get("server_not_before")
        if event["kind"] == "finish" and request_id in event["requests"]:
            result["terminal_at"] = event["at"]
            result["terminal_outcome"] = (event.get("processing_diagnostic") or {}).get(
                "lifecycle_outcome", event["outcome"])
            result["durable_cache_committed"] = event.get("cache") is not None
    try:
        result["phases"] = read(store, request_id)
        result["evidence_status"] = "available" if result["phases"] else "no_checkpoints"
    except Exception:
        result["evidence_status"] = "unavailable"
    return result


def validation_fields(processing):
    return {key: processing.get(key) for key in _PHASES["validation_completed"]}


@lru_cache(maxsize=1)
def _build():
    from .fuelcheck_view import installed_version
    return installed_version()


def incident(processing, request_id, at, state, next_due, hold):
    """Bind a bounded, safe technical summary to the authoritative finish."""
    result = dict(processing)
    terminal = result.get("lifecycle_outcome")
    evidence = result.get("observed_failure") or result.get("reconciled_previous_failure")
    if terminal in ("published", "reference_staged") and evidence is None:
        return result
    if terminal is None:
        return result
    evidence = evidence or {}
    category = (
        "implementation" if terminal == "internal_validation_failure" else
        "publication" if evidence.get("failed_stage") in ("consumer_publication", "publication_commit") else
        "persistence" if terminal == "storage_failure" or evidence.get("failed_stage") == "response_accounting" else
        "validation" if terminal in ("validation_rejected", "response_rejected") else
        "lifecycle" if terminal in ("publication_stopped", "cancelled") else
        "uncertain" if terminal == "unknown_outcome" else "provider_or_transport"
    )
    stage = evidence.get("failed_stage") or (None if terminal == "unknown_outcome" else result.get("validation_stage"))
    code = evidence.get("failure_code") or result.get("reason_code")
    kind = evidence.get("exception_type") or result.get("exception_type")
    signature = "|".join(str(part or "unknown") for part in (result["operation"], category, stage, code, kind))
    correction = {
        "body_persistence": "VIC-PREV-02",
        "response_accounting": "VIC-PREV-05",
        "publication_commit": "VIC-PREV-02",
        "consumer_publication": "VIC-PREV-01",
    }.get(stage, "VIC-PREV-03" if category == "implementation" else None)
    verified = result.get("last_verified_stage") or (
        "body_persisted" if result.get("original_retained") else
        "headers_received" if request_id in state["responses"] else
        "handoff" if request_id in state["handoffs"] else "reservation"
    )
    result["incident"] = {
        "correlation_id": f"vic-{request_id:09d}", "request_id": request_id, "build": _build(),
        "recorded_at": utc(at).isoformat(), "category": category, "signature": signature,
        "failed_stage": stage, "last_verified_stage": verified, "reason_code": code,
        "exception_type": kind, "certainty": "undetermined" if terminal == "unknown_outcome" else "observed",
        "controls": ["durable_reservation", "single_get", "strict_admission"],
        "register_reference": correction, "terminal_outcome": terminal,
        "disposition": "hold" if hold else "local_recovery" if terminal in ("published", "reference_staged") else "scheduler_evaluates",
        "recorded_next_due": utc(next_due).isoformat(),
    }
    return result


def recurrence(state):
    """Summarise recent incident signatures and later successful operation evidence."""
    grouped = {}
    success = {}
    for cycle in reversed(state["cycles"][-32:]):
        operation = cycle["operation"]
        if cycle["outcome"] == "success":
            success[operation] = cycle["at"]
        item = (cycle.get("processing_diagnostic") or {}).get("incident")
        if item is None:
            continue
        signature = item["signature"]
        row = grouped.setdefault(signature, {
            "signature": signature, "category": item["category"], "occurrences": 0,
            "last_seen_at": item["recorded_at"], "latest_request_id": item["request_id"],
            "latest_build": item["build"], "resolved_at": success.get(operation),
            "status": "historical_recovered" if operation in success else "active",
        })
        row["occurrences"] += 1
    return list(grouped.values())[:12]


def accepted(document, evidence):
    op = document.envelope.operation
    prices = op == "prices"
    result = dict(
        schema="fpa.vic.diagnostic.v1", operation=op,
        validation_stage="full_validation" if prices else "reference_validation",
        reason_code="vic_snapshot_accepted" if prices else "vic_reference_staged",
        http_status=200, http_success=True, validation_success=True, snapshot_published=prices,
        data_action="published" if prices else "staged", cause="validated", field_names=[],
        response_envelope=document.envelope.public(), original_retained=True,
        retention_verification="persistent_readback_sha256",
        lifecycle_outcome="published" if prices else "reference_staged",
        **evidence,
    )
    if prices:
        result.update(
            publication_decision="publish_partial_snapshot" if evidence.get("excluded_observations") else "publish_snapshot",
            published_observations=evidence["accepted_records"], unpublished_eligible_observations=0,
            runtime_publication="accepted_cache_commit",
        )
    return result


def failure_outcome(stage, phase, status):
    if stage == "publication_authorization":
        return "publication_stopped"
    if stage in ("original_retention", "cache_load"):
        return "storage_failure"
    if stage in ("full_validation", "reference_validation"):
        return "validation_rejected"
    if phase == "download_interrupted":
        return "incomplete_body"
    return "http_failure" if status is not None and status != 200 else "transport_failure"


def reconcile(host, store, state, now, *, restoring):
    """Resolve a stale read-only reservation without a new send or a guessed receipt."""
    from . import recovery_runtime as recovery, vic_beta as vic

    if len(state["pending"]) != 1:
        raise storage.StorageError("vic_reconciliation_reservation_conflict")
    request_id, reserve = next(iter(state["pending"].items()))
    op = reserve["operation"]
    if op not in ("brands", "types", "stations", "prices"):
        raise storage.StorageError("vic_reconciliation_operation_invalid")
    status = state["responses"].get(request_id)
    phases = read(store, request_id)
    observed = phases.get("failure_observed")
    if status is None and ("headers_uncommitted" in phases or
                           (observed and observed["failed_stage"] == "response_accounting")):
        raise storage.StorageError("vic_response_accounting_requires_review")
    document = retained_document(store, reserve, status, phases, now)
    if observed and observed["failed_stage"] == "body_persistence" and document is None:
        raise storage.StorageError("vic_body_persistence_requires_review")
    trace = Trace(host, store)
    trace.request_id = request_id
    hold = None
    value = None
    outcome = "automatic_reconciliation_unknown_charges_retained"
    terminal = ("cancelled" if "cancelled" in phases else
                "incomplete_body" if "download_interrupted" in phases else "unknown_outcome")
    processing = dict(
        schema="fpa.vic.diagnostic.v1", operation=op, validation_stage="reconciliation",
        reason_code="vic_unfinished_request_reconciled", lifecycle_outcome=terminal,
        validation_success=None, snapshot_published=False, http_status=status, http_success=status == 200,
        last_recorded_phase=max(phases, key=lambda phase: (phases[phase]["at"], list(_PHASES).index(phase)))
        if phases else "headers_received" if status is not None else
        "handoff" if request_id in state["handoffs"] else "reserved",
    )
    validation = phases.get("validation_completed", {})
    if document is not None and validation.get("reason_code") == "vic_internal_validation_failure":
        hold = "vic_processing_review"
        outcome = "processing_or_transport_failure"
        processing.update(reason_code="vic_internal_validation_failure", validation_stage="full_validation" if op == "prices"
                          else "reference_validation", lifecycle_outcome="internal_validation_failure",
                          original_retained=True, response_envelope=document.envelope.public())
    elif document is not None:
        old = store.load_cache()
        evidence = {}
        trace.write("validation_started", {})
        try:
            value = vic.advance(old, document, evidence=evidence)
        except ValueError as error:
            processing = vic.failure(op, "full_validation" if op == "prices" else "reference_validation",
                                     error, status, retained=bool(vic.cache(old).accepted))
            processing.update(lifecycle_outcome="validation_rejected", original_retained=True,
                              response_envelope=document.envelope.public(),
                              retention_verification="persistent_readback_sha256")
            outcome = "processing_or_transport_failure"
        else:
            outcome = "success"
            processing = accepted(document, evidence)
        trace.write("validation_completed", validation_fields(processing))
        if trace.last_verified:processing['last_verified_stage']=trace.last_verified
    elif status is not None and status != 200:
        processing["lifecycle_outcome"] = "http_failure"
        outcome = "processing_or_transport_failure"
        if status in (401, 403):
            outcome, hold = "invalid_auth", "invalid_auth"
        elif status in (301, 302, 303, 307, 308, 400, 404):
            hold = "request_rejected"
    processing.update(reconciled=True, request_id=request_id)
    if observed:
        safe_failure={key: observed[key] for key in _PHASES["failure_observed"]}
        processing["reconciled_previous_failure"]=safe_failure
        if outcome != "success":
            processing["observed_failure"]=safe_failure
    if not host.enabled("VIC", restoring=restoring):
        return state
    if value is not None:
        trace.write("publication_started", {})
    at = utc(host.clock())
    reservation = reserve.get("recovery_reservation")
    charges = store._charges(state["events"])
    prior = recovery.decision(host, "VIC", state, charges, store.ceiling, at)
    purpose = reservation["purpose"] if reservation else "recovery" if prior.affected_members else "normal"
    scheduling = recovery.evidence(host, "VIC", replace(prior, mode=purpose),
                                   op, outcome, at, 0, value, document, processing, state)
    if reservation:
        scheduling["recovery_episode"] = reservation["recovery_episode"]
    if document is None and status in (None, 200):
        scheduling["validation_code"] = None
    gap = (timedelta(minutes=host.options("VIC")["price_minutes"]) if op == "prices"
           else timedelta(hours=host.options("VIC")["catalogue_hours"]))
    if value is not None:
        delay = gap
    elif purpose == "normal":
        failures = sum(row["outcome"] not in ("success", "partial_jurisdiction_retained")
                       for row in state["cycles"][-4:])
        delay = min(gap, timedelta(minutes=host.options("VIC")["price_minutes"])) * 2 ** min(failures + 1, 4)
    else:
        delay = timedelta(seconds=scheduling["local_delay_seconds"])
    deadline = (document.envelope.started if value is not None else at) + delay
    store.complete([request_id], op, outcome, at, deadline, value=value, hold=hold,
                   processing_diagnostic=processing, scheduling=scheduling)
    if value is not None:
        trace.write("publication_completed", {})
    return store.state()

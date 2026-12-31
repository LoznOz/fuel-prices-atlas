"""FuelWatch daily scheduling and journal orchestration, independent of HA.

The caller owns activation and the verified selector set. The engine has no
way to open a session, create a grant or enable a provider on its own.
"""
import asyncio
from datetime import datetime, timedelta
from functools import partial

from . import provider_snapshots as snapshots
from .provider_transport import AcquisitionError
from .routine_policy import WINDOW, utc


# A policy for the reviewed metro scope and synthetic development fixtures.
# These are local conservative polling controls, not provider rate limits.
RETRY_DELAY = timedelta(hours=6)
MAX_PERIOD_ATTEMPTS = 2
RETRYABLE_HTTP = frozenset({429, 502, 503, 504})
MINIMUM_DISPATCH_SPACING = timedelta(minutes=1)


def pending_operation(now, operations, snapshot, state, charges, ceiling):
    """Return one due operation or the reason the journal must wait."""
    now = utc(now)
    if state['pending']:
        return None, 'uncertain_dispatch'
    if state['hold']:
        return None, state['hold']
    if any(at > now for _, at in charges):
        return None, 'clock_review'
    if sum(now - WINDOW < at <= now for _, at in charges) >= ceiling:
        return None, 'local_allowance_exhausted'
    if charges and now - max(at for _, at in charges) < MINIMUM_DISPATCH_SPACING:
        return None, 'polling_spacing'
    if any(event.get('server_not_before') and utc(datetime.fromisoformat(event['server_not_before'])) > now
           for event in state['events'] if event['kind'] == 'response'):
        return None, 'server_cooldown'

    accepted = {
        (row.native_product, row.effective_from.astimezone(snapshots.PERTH).date())
        for row in snapshot.rows
        if row.envelope.finished is not None
        and timedelta(0) <= now - row.envelope.finished <= snapshots.MAX_AGE['WA']
    } if snapshot else set()
    attempts = {}
    last_attempts = {}
    for operation, at in charges:
        if operation not in operations:
            continue
        key = (operation.split('-')[0], snapshots.fuelwatch.request_day(operation, at))
        attempts[key] = attempts.get(key, 0) + 1
        last_attempts[key] = max(at, last_attempts.get(key, at))
    for operation in operations:
        day = snapshots.fuelwatch.request_day(operation, now)
        if day is None:
            continue
        key = (operation.split('-')[0], day)
        if key in accepted or attempts.get(key, 0) >= MAX_PERIOD_ATTEMPTS:
            continue
        last_attempt = last_attempts.get(key)
        if last_attempt is not None and now - last_attempt < RETRY_DELAY:
            continue
        if operation in state['next_due'] and state['next_due'][operation] > now:
            continue
        return operation, 'due'
    return None, 'awaiting_publication_or_cache_eligible'


class Attempt:
    def __init__(self, engine):
        self.engine = engine
        self.request_id = None
        self.status = None
        self.handed_off = False
        self.server_not_before = None

    async def handoff(self, at):
        await self.engine.io(self.engine.store.handoff, self.request_id, at)
        self.handed_off = True

    def active(self):
        return self.engine.active()

    async def response(self, status, at, server_not_before):
        await self.engine.io(self.engine.store.response, self.request_id, status, at, server_not_before)
        self.status = status
        self.server_not_before = server_not_before

    async def record(self, _stage, **_facts):
        # Handoff/headers/accepted commit already have dedicated journal rows.
        pass

    async def fail(self, _stage, _error, _reason):
        pass

    def retain_download(self, document):
        return document


class Engine:
    """One writer and one publication per generation; async work is injected."""

    def __init__(self, store, create_client, io, clock, authorization, operations, *, cache=None):
        self.store = store
        self.create_client = create_client
        self.io = io
        self.clock = clock
        self.authorization = authorization
        self.cache = cache
        self.operations = tuple(operations)
        if (not self.operations or len(set(self.operations)) != len(self.operations)
                or not set(self.operations) <= set(snapshots.OPERATIONS['WA'])):
            raise ValueError('unreviewed_wa_operation_scope')
        self.snapshot = None
        self.cache_metadata = None
        self.journal_state = None
        self.client = None
        self.closed = False
        self.preflight_review_required = False
        self.preflight_review_guard = None
        self.lock = asyncio.Lock()
        self.status = 'off'

    def stop(self):
        self.closed = True
        if self.client is not None:
            self.client.enabled = False

    def report(self):
        return {'acquisition_status': self.status, 'coverage_complete': False}

    def active(self):
        return not self.closed and self.authorization() == 'enabled'

    async def tick(self):
        if self.closed or self.lock.locked():
            return
        if self.preflight_review_required:
            from . import provider_compliance as compliance
            try:compliance.require_legacy_transport_guard('WA',self.preflight_review_guard)
            except compliance.ComplianceError:
                self.status='admission_or_transport_review'
                return
            self.preflight_review_required=False
            self.preflight_review_guard=None
        async with self.lock:
            self.status = self.authorization()
            try:
                if self.journal_state is None:
                    state, charges = await self.io(self.store.read_accounting)
                else:
                    state = self.journal_state
                    charges = self.store._charges(state['events'])
                self.journal_state = state
                previous = self.snapshot
                if state['cache'] != self.cache_metadata:
                    pointer = state['cache']
                    if self.cache is not None and pointer and pointer.get('type') == 'WA.Operational.v1':
                        docs = await self.cache.restore(pointer)
                    else:
                        docs = (await self.io(partial(self.store.load_cache, state=state))) or ()
                    previous = await self.io(snapshots.build, 'WA', docs) if docs else None
            except (ValueError, OSError):
                self.status = 'storage_review'
                return
            if self.closed:
                return
            self.snapshot = previous
            self.cache_metadata = state['cache']
            if not self.active():
                return
            docs = previous.documents if previous is not None else ()
            now = utc(self.clock())
            operation, self.status = pending_operation(
                now, self.operations, previous, state, charges, self.store.ceiling,
            )
            if operation is None:
                return
            attempt = Attempt(self)
            client = self.client = self.create_client()
            try:
                document = await client.acquire(operation, lifecycle=attempt)
                if not self.active():
                    return
                live_envelopes = {row.envelope for row in previous.rows if row.effective_until > now} if previous else set()
                revised = {doc.envelope.operation: doc for doc in docs if doc.envelope in live_envelopes}
                revised[operation] = document
                proposed = tuple(revised.values())
                candidate = await self.io(snapshots.build, 'WA', proposed)
                fresh = any(row.envelope == document.envelope for row in candidate.rows)
                if fresh:
                    value = await self.cache.stage(state['cache'], proposed,guard=self.active) if self.cache is not None else proposed
                    if await self.finish(attempt, operation, 'success', value=value) and self.active():
                        self.snapshot = candidate
                else:
                    individual = await self.io(snapshots.build, 'WA', (document,))
                    if individual.rows:
                        await self.finish(attempt, operation, 'conflicting_selection', hold='wa_acquisition_review')
                    else:
                        await self.finish(attempt, operation, 'empty_selection')
            except asyncio.CancelledError:
                self.stop()
                raise
            except AcquisitionError as error:
                if self.active() and attempt.request_id is None and error.code=='not_authorized':
                    from . import provider_compliance as compliance
                    try:compliance.require_legacy_transport_guard('WA',getattr(client,'_legacy_compliance_guard',None))
                    except compliance.ComplianceError:
                        self.preflight_review_required=True
                        self.preflight_review_guard=getattr(client,'_legacy_compliance_guard',None)
                        self.status='admission_or_transport_review'
                if self.active() and attempt.request_id is not None:
                    from .failure_evidence import describe
                    processing=describe('WA',operation,'acquisition',error)
                    processing['request_id']=attempt.request_id
                    if processing['http_status'] is None:processing['http_status']=attempt.status
                    processing['last_verified_stage']=('headers_received' if attempt.status is not None else
                        'handoff' if attempt.handed_off else 'reservation')
                    import logging
                    try:logging.getLogger(__name__).warning('FPA acquisition failure: %s',processing)
                    except Exception:pass
                    if attempt.status in RETRYABLE_HTTP:
                        await self.finish(attempt, operation, 'retryable_http',processing_diagnostic=processing)
                    elif (attempt.handed_off and attempt.status in (None, 200)
                          and error.reason in ('timeout', 'connection_error', 'body_read_error')):
                        # A terminal network failure is not evidence that the
                        # journal or retained publication is corrupt. The
                        # reservation remains charged and finish preserves the
                        # normal retry floor and per-period attempt limit.
                        await self.finish(attempt, operation, 'retryable_transport',processing_diagnostic=processing)
                    else:
                        await self.finish(attempt, operation, 'admission_or_transport_review', hold='wa_acquisition_review',processing_diagnostic=processing)
            except (ValueError, OSError):
                self.status = 'storage_or_admission_review'
            finally:
                self.client = None
                if not self.closed:
                    try:self.journal_state = await self.io(self.store.state)
                    except (ValueError,OSError):self.status = 'storage_review'

    async def finish(self, attempt, operation, outcome, **values):
        if not self.active():
            return
        now = utc(self.clock())
        due = max(now + RETRY_DELAY, attempt.server_not_before or now)
        if attempt.request_id is None:
            raise ValueError('wa_completion_without_reservation')
        try:
            metadata = await self.io(partial(self.store.complete,[attempt.request_id],operation,outcome,
                                             now,due,commit_guard=self.active,**values))
        except (ValueError,OSError):
            self.status = 'storage_review'
            return False
        if self.active():
            self.status = outcome
            if metadata is not None:
                self.cache_metadata = metadata
        return True

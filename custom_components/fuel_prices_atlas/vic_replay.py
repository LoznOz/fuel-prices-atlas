"""Recover one historically over-rejected VIC body without a new reservation."""
from .routine_sequence import event_at,reversed_events,sequence_tip
from .startup_observer import observed
from datetime import datetime

from . import fuelcheck_storage as storage, provider_snapshots as sources, vic_beta, vic_lifecycle
from .routine_policy import utc
from .vic_validation_evidence import source_context

_EXPIRED_VALIDATION = 'expired-validation.json'
_EXPIRED_SCHEMA = 'fpa.vic.expired_validation.v1'


def _base(state):
    return next((i for i,event in reversed_events(state) if event.get('cache') is not None), None)


def eligible(cycle):
    p = cycle.get('processing_diagnostic') or {}
    return (cycle['operation'] == 'prices' and cycle['cache'] is None and len(cycle['requests']) == 1
            and p.get('lifecycle_outcome') == 'validation_rejected'
            and p.get('reason_code') == 'vic_snapshot_malformed' and p.get('validation_stage') == 'candidate_validation'
            and p.get('original_retained') is True and p.get('retention_verification') == 'persistent_readback_sha256'
            and bool(p.get('issue_counts'))
            and set(p['issue_counts']) <= {'unmatched_or_rejected_station','station_brand_identity_conflict'})


def _path(store):
    return store.path.parent / 'VIC-replay'


def _name(base):
    return f'cache-{base:09d}.json'


def read(store, state):
    """Check the local publication against the currently active journal cache."""
    active = state['cache']
    carried = active.get('local_replay_base') if active else None
    base = _base(state) if carried is None else carried
    path = _path(store)
    if base is None or carried is None and not path.exists():return None
    if type(base) is not int or not 1 <= base <= sequence_tip(state):
        raise storage.StorageError('vic_local_replay_integrity')
    directory = storage.PrivateDirectory(path)
    try:
        if not directory.exists(_name(base)):
            if carried is not None:raise storage.StorageError('vic_local_replay_integrity')
            return None
        record = storage.decode(directory.read(_name(base)))
    finally:directory.close()
    if (type(record) is not dict or set(record) != {'schema','base','request_id','cache','published_observations'}
            or record['schema'] != 'fpa.vic.local_replay.v1' or record['base'] != base
            or type(record['request_id']) is not int or type(record['published_observations']) is not int
            or record['published_observations'] <= 0):
        raise storage.StorageError('vic_local_replay_integrity')
    cycle = next((v for v in reversed(state['cycles']) if v['requests'] == [record['request_id']]), None)
    meta = record['cache']
    base_cache = event_at(state,base).get('cache')
    if not base_cache:raise storage.StorageError('vic_local_replay_integrity')
    original = base_cache['pending'] or base_cache['accepted']
    original_refs = {d['operation']:d for d in original if d['operation'] != 'prices'}
    if (cycle is None or not eligible(cycle) or type(meta) is not dict or meta.get('type') != 'VIC.Coherent.v1'
            or meta.get('pending') != [] or len(meta.get('accepted',())) != 4):
        raise storage.StorageError('vic_local_replay_integrity')
    sources = {d['operation']:d for d in meta['accepted']}
    if (sources != cycle['processing_diagnostic']['source_envelopes']
            or {op:d for op,d in sources.items() if op != 'prices'} != original_refs
            or carried is not None and active['accepted'] != meta['accepted']):
        raise storage.StorageError('vic_local_replay_integrity')
    return {**record,'resolved_through':cycle['at']}


def _verified_price(store, state, cycle, now):
    request, = cycle['requests']
    prior = cycle['processing_diagnostic']
    phases = vic_lifecycle.read(store, request)
    document = vic_lifecycle.retained_document(store, event_at(state,request),
                                                state['responses'].get(request), phases, now)
    checkpoint = phases.get('validation_completed', {})
    if (document is None or 'body_persisted' not in phases
            or document.envelope.public() != prior.get('response_envelope')
            or any(checkpoint.get(k) != prior.get(k) for k in ('reason_code','accepted_records','rejected_records'))):
        raise storage.StorageError('vic_local_replay_evidence_missing')
    return document


def _verify_context(cycle, references, document):
    context = source_context((*references, document))
    if any(cycle['processing_diagnostic'].get(k) != v for k,v in context.items()):
        raise storage.StorageError('vic_local_replay_reference_conflict')


def _reference_envelopes(original):
    """Validate the existing VIC operation set before opening any body files."""
    items=original['pending'] or original['accepted']
    operations=sources.OPERATIONS['VIC']
    if type(items) not in (list,tuple) or len(items)>len(operations):
        raise storage.StorageError('vic_local_replay_reference_conflict')
    envelopes=tuple(sources.Envelope.restore(item) for item in items)
    if (any(e.provider!='VIC' or e.operation not in operations for e in envelopes)
            or len({e.operation for e in envelopes})!=len(envelopes)):
        raise storage.StorageError('vic_local_replay_reference_conflict')
    return tuple(e for e in envelopes if e.operation!='prices')


def close_expired_validation(store, state):
    """Seal a verified validation outcome once a later full price cache replaces it."""
    if state.get('closed_vic_validation') is not None or state['pending'] or state['hold']:
        return None
    active = state['cache']
    if not active or active.get('pending') or active.get('local_replay_base') is not None:
        return None
    publication = next((cycle for cycle in reversed(state['cycles'])
                        if cycle.get('cache') == active and cycle['operation'] == 'prices'
                        and cycle['outcome'] == 'success'), None)
    if publication is None or not state['cycles']:
        return None
    receipt = read_expired_validation(store, state)
    if receipt is None or utc(datetime.fromisoformat(publication['at'])) <= max(
            utc(datetime.fromisoformat(receipt['resolved_through'])),
            utc(datetime.fromisoformat(receipt['verified_at']))):
        return None
    cycle = next(cycle for cycle in state['cycles'] if cycle['requests'] == [receipt['request_id']])
    envelope = cycle['processing_diagnostic']['response_envelope']
    return {**receipt, 'superseded_at': publication['at'],
            'retained_price_sha256': envelope['body_sha256']}


def read_expired_validation(store, state):
    """Restore the scheduling receipt independently of any publishable cache."""
    closed = state.get('closed_vic_validation')
    if closed is not None:
        return closed
    path = _path(store)
    if not path.exists():return None
    directory = storage.PrivateDirectory(path)
    try:
        if not directory.exists(_EXPIRED_VALIDATION):return None
        receipt = storage.decode(directory.read(_EXPIRED_VALIDATION))
    finally:directory.close()
    record = receipt.get('record') if type(receipt) is dict else None
    if (type(record) is not dict or set(receipt) != {'record','sha256'}
            or storage.digest(storage.encode(record)) != receipt['sha256']
            or set(record) != {'schema','base','request_id','verified_at','original_expiry','validated_observations'}
            or record['schema'] != _EXPIRED_SCHEMA):
        raise storage.StorageError('vic_expired_validation_integrity')
    base, request, count = (record[k] for k in ('base','request_id','validated_observations'))
    if any(type(v) is not int for v in (base,request,count)) or not 0 < base < request <= sequence_tip(state) or count <= 0:
        raise storage.StorageError('vic_expired_validation_integrity')
    cycle = next((v for v in state['cycles'] if v['requests'] == [request]), None)
    original = event_at(state,base).get('cache')
    if not cycle or not eligible(cycle) or not original:
        raise storage.StorageError('vic_expired_validation_integrity')
    verified = utc(datetime.fromisoformat(record['verified_at']))
    expiry = utc(datetime.fromisoformat(record['original_expiry']))
    document = _verified_price(store, state, cycle, verified)
    prior = cycle['processing_diagnostic']
    if (expiry != document.envelope.finished + vic_beta.EXPIRE or verified <= expiry
            or verified < utc(datetime.fromisoformat(cycle['at']))
            or count > prior['accepted_records'] + prior['rejected_records']):
        raise storage.StorageError('vic_expired_validation_integrity')
    refs = _reference_envelopes(original)
    references = tuple(sources.Document(store.io.read('body-'+e.body_sha256+'.bin'),e) for e in refs)
    _verify_context(cycle, references, document)
    return {**record,'resolved_through':cycle['at']}


def validation_status(record):
    if record is None:return None
    return {**{k:record[k] for k in ('request_id','verified_at','original_expiry','validated_observations')},
            'published_observations':0}


@observed('routine_VIC_replay')
def reconcile(store, state, now):
    """Validate exact retained evidence; keep expired observations off the publication path."""
    if (store.local_replay is not None or store.expired_validation is not None
            or state['pending'] or state['hold'] or not state['cycles'] or not eligible(state['cycles'][-1])):
        return False
    with store.io.locked():
        if store.state() != state:raise storage.StorageError('vic_local_replay_state_changed')
        old = store.load_cache(state=state)
        if old is None or store.local_replay is not None or store.expired_validation is not None:return False
        cycle = state['cycles'][-1]
        request, = cycle['requests']
        document = _verified_price(store, state, cycle, now)
        if now < utc(datetime.fromisoformat(cycle['at'])):
            raise storage.StorageError('vic_local_replay_clock_conflict')
        original = old.pending or old.accepted
        refs = tuple(d for d in original if d.envelope.operation != 'prices')
        _verify_context(cycle, refs, document)
        evidence = {}
        value = vic_beta.advance(old, document, evidence=evidence,detected_at=now)
        if not evidence['eligible_observations']:return False
        base = _base(state)
        expiry = document.envelope.finished + vic_beta.EXPIRE
        if now > expiry:
            # One write-once receipt for this historical correction. The
            # anchor is the old failed finish, never this restart's clock.
            record = {'schema':_EXPIRED_SCHEMA,'base':base,'request_id':request,
                      'verified_at':now.isoformat(),'original_expiry':expiry.isoformat(),
                      'validated_observations':evidence['eligible_observations']}
            name = _EXPIRED_VALIDATION
            raw = storage.encode({'record':record,'sha256':storage.digest(storage.encode(record))})
        else:
            record = {'schema':'fpa.vic.local_replay.v1','base':base,'request_id':request,
                      'cache':store._cache(value),'published_observations':evidence['eligible_observations']}
            name, raw = _name(base), storage.encode(record)
        path = _path(store)
        directory = storage.PrivateDirectory(path,create=not path.exists())
        try:directory.write_once(name,raw)
        finally:directory.close()
    return True

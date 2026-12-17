"""Durable, explicitly requested recovery attempts over existing journals.

The grant is consumed by its reservation, never by a timer or a UI refresh.
All source authority and request accounting remain the scheduler's responsibility.
"""
from datetime import datetime, timedelta
from .routine_sequence import numbered_events

SCHEMA='fpa.recovery.manual.v1'
COOLDOWN=timedelta(hours=1)
PRIOR_STATES=frozenset(('retry_limit_reached','repeated_validation_failure','deterministic_validation_review','authentication_failure','processing_review_required'))


def episode(state, provider):
    operation='full' if provider=='NSW' else 'prices'
    published=[cycle['at'] for cycle in state['cycles'] if cycle['operation']==operation
        and cycle['outcome']=='success' and cycle.get('cache') is not None]
    return max(published,default='no_published_generation')


def inspect(state, provider):
    """Return the latest grant and its charged reservation for this episode."""
    anchor=episode(state,provider); grant=None; reserved=None; last_manual=None; previous_manual=None; reviewed=[]; reviewed_auth=[]; reviewed_processing=[]
    for sequence,event in numbered_events(state):
        if event['kind']=='resume' and 'manual_recovery' in event:
            value=event['manual_recovery']
            if (type(value) is not dict or not {'schema','episode'}<=set(value) or set(value)-{'schema','episode','reviewed_validation','reviewed_authentication','reviewed_processing','previous_state'}
                    or value['schema']!=SCHEMA or type(value['episode']) is not str):
                raise ValueError('invalid_manual_recovery_record')
            if value.get('previous_state') is not None and (type(value['previous_state']) is not str or value['previous_state'] not in PRIOR_STATES):
                raise ValueError('invalid_manual_recovery_record')
            review=value.get('reviewed_validation',[])
            auth=value.get('reviewed_authentication',[])
            processing=value.get('reviewed_processing',[])
            if any(type(items) is not list or any(type(i) is not int or i<=0 for i in items) for items in (review,auth,processing)):
                raise ValueError('invalid_manual_recovery_record')
            if value['episode']==anchor:grant=sequence;reserved=None;previous_manual=last_manual;reviewed=review;reviewed_auth=auth;reviewed_processing=processing
        if event['kind']=='reserve':
            identity=(event.get('recovery_reservation') or {}).get('manual_grant')
            if identity is not None:
                if type(identity) is not int or identity<=0 or identity>=sequence:
                    raise ValueError('invalid_manual_recovery_reservation')
                at=datetime.fromisoformat(event['at'])
                last_manual=max(last_manual,at) if last_manual else at
                if identity==grant:reserved=sequence
    return {'episode':anchor,'grant':grant,'reservation':reserved,'last_manual':last_manual,'previous_manual':previous_manual,'reviewed_validation':reviewed,'reviewed_authentication':reviewed_auth,'reviewed_processing':reviewed_processing}


def latest(state):
    """Keep the most recent authorisation visible after a successful publication."""
    grant=None; reservation=None; recorded_at=None; anchor=None; previous_state=None
    for sequence,event in numbered_events(state):
        if event['kind']=='resume' and 'manual_recovery' in event:
            value=event['manual_recovery']
            if type(value) is not dict or value.get('schema')!=SCHEMA:
                raise ValueError('invalid_manual_recovery_record')
            grant=sequence;reservation=None;recorded_at=event['at'];anchor=value.get('episode');previous_state=value.get('previous_state')
        elif event['kind']=='reserve' and grant is not None:
            if (event.get('recovery_reservation') or {}).get('manual_grant')==grant:
                reservation=sequence
    return {'grant':grant,'reservation':reservation,'recorded_at':recorded_at,'episode':anchor,'previous_state':previous_state}


def validation_requests(state,provider):
    anchor=episode(state,provider);requests=[]
    for cycle in state['cycles']:
        if anchor!='no_published_generation' and cycle['at']<=anchor:continue
        record=cycle.get('scheduling') or {}; cause=cycle.get('processing_diagnostic') or {}
        if record.get('acquisition_outcome')=='failed_validation' and (provider!='QLD' or record.get('body_sha256') or cause or
                record.get('validation_code') not in (None,'publication_rejected')):
            requests.extend(cycle.get('requests',()))
    return sorted(set(requests))


def authentication_requests(state,provider):
    anchor=episode(state,provider);requests=[]
    for cycle in state['cycles']:
        if anchor!='no_published_generation' and cycle['at']<=anchor:continue
        ids=cycle.get('requests',())
        if (cycle.get('scheduling',{}).get('acquisition_outcome')=='authentication_failure' or
                cycle.get('hold')=='invalid_auth' or any(state['responses'].get(i) in (401,403) for i in ids)):
            requests.extend(ids)
    return sorted(set(requests))


def processing_requests(state,provider):
    anchor=episode(state,provider);requests=[]
    for cycle in state['cycles']:
        if anchor!='no_published_generation' and cycle['at']<=anchor:continue
        if _processing_failure(state,cycle):
            requests.extend(cycle.get('requests',()))
    return sorted(set(requests))


def _processing_failure(state,cycle):
    outcome=(cycle.get('scheduling') or {}).get('acquisition_outcome')
    if outcome in ('internal_processing_failure','failed_publication'):return True
    if outcome!='http_failure':return False
    statuses=[state['responses'][i] for i in cycle.get('requests',()) if i in state['responses']]
    return bool(statuses and statuses[-1] not in (401,403,408,425,429,500,502,503,504))


def ineligibility(state, provider, reviewed_validation=(), reviewed_authentication=(), reviewed_processing=()):
    """Explain why a new user attempt is not safely established."""
    if state['pending']:return 'A previous request is unresolved and remains charged. Review its outcome first.'
    if state['hold']:return 'A separate provider or storage hold remains. Resolve that hold before requesting another attempt.'
    if not state['cycles']:return 'No recorded failed acquisition establishes a recovery attempt.'
    anchor=episode(state,provider)
    last=next((cycle for cycle in reversed(state['cycles']) if
        (anchor=='no_published_generation' or cycle['at']>anchor) and
        cycle.get('outcome') not in ('success','partial_jurisdiction_retained')),None)
    if last is None:return 'No recorded failed acquisition establishes a recovery attempt.'
    info=last.get('scheduling') or {}; diag=last.get('processing_diagnostic') or {}
    for cycle in state['cycles']:
        if anchor!='no_published_generation' and cycle['at']<=anchor:continue
        record=cycle.get('scheduling') or {}; cause=cycle.get('processing_diagnostic') or {}
        outcome=record.get('acquisition_outcome')
        auth=(outcome=='authentication_failure' or cycle.get('hold')=='invalid_auth' or
              any(state['responses'].get(i) in (401,403) for i in cycle.get('requests',())))
        if auth and (not cycle.get('requests') or not set(cycle['requests'])<=set(reviewed_authentication)):
            return 'Provider access was rejected. Correct or review the provider access conditions and resolve the accounting hold before requesting another attempt.'
        if _processing_failure(state,cycle) and (not cycle.get('requests') or not set(cycle['requests'])<=set(reviewed_processing)):
            return 'Processing, publication or a non-transient provider response failed. Review the recorded cause and address the problem before authorising another attempt.'
        if outcome=='failed_validation' and (provider!='QLD' or record.get('body_sha256') or cause or
                record.get('validation_code') not in (None,'publication_rejected')) and (not cycle.get('requests') or not set(cycle['requests'])<=set(reviewed_validation)):
            return 'A response failed validation. Review the issue report and address the identified problem, then use the review action in FPA Issues. Seek help if the report does not identify a correction.'
    if info.get('acquisition_outcome')=='transport_failure':return None
    if last.get('requests') and set(last['requests'])<=set(reviewed_authentication):return None
    if last.get('requests') and set(last['requests'])<=set(reviewed_processing):return None
    if info.get('acquisition_outcome')=='failed_validation' and last.get('requests') and set(last['requests'])<=set(reviewed_validation):return None
    statuses=[state['responses'][request] for request in last.get('requests',()) if request in state['responses']]
    status=statuses[-1] if statuses else None
    if info.get('acquisition_outcome')=='rate_limited' and status==429:return None
    if info.get('acquisition_outcome')=='http_failure' and status in (408,425,500,502,503,504):return None
    # Older QLD software sometimes inferred validation from HTTP 200 despite
    # retaining neither body nor validation evidence. Preserve that uncertainty.
    unknown=(provider=='QLD' and last.get('outcome')=='processing_or_transport_failure'
        and info.get('acquisition_outcome')=='failed_validation'
        and info.get('validation_code')=='publication_rejected'
        and not info.get('body_sha256') and not diag)
    return None if unknown else 'The latest failure is not established as a safely retryable transport condition. Review its diagnostic report.'


def eligible(state, provider, reviewed_validation=(), reviewed_authentication=(), reviewed_processing=()):
    return ineligibility(state,provider,reviewed_validation,reviewed_authentication,reviewed_processing) is None

"""Trusted runtime adapters for the pure source-family recovery policy.

Only validated source-wide cache evidence is considered. Search requests, origins,
fuel choices and radius never enter this module. Projection is memory-only.
"""
from .routine_sequence import numbered_events,reversed_events,event_at
from dataclasses import replace
from datetime import datetime,timedelta
from . import recovery_policy as m,provider_snapshots as s
from .routine_policy import WINDOW,utc

LABELS={'NSW':'FuelCheck','QLD':'Queensland Fuel Price Reporting','VIC':'Servo Saver'}

def policy(provider,options):
    members=('NSW','TAS') if provider=='NSW' else (provider,)
    prices='full' if provider=='NSW' else 'prices'
    references=() if provider=='NSW' else ('brands','types','stations')
    ops=tuple(m.Operation(op,'auth' if op=='oauth' else 'prices' if op==prices else 'reference',
        86400 if provider=='QLD' and op in references else 60 if provider=='QLD' else None,
        3600 if provider=='NSW' and op=='full' else 60,
        'approved-recovery-decisions-2026-11-02; inherited connector operation minimum')
        for op in (('oauth','full','reference') if provider=='NSW' else (*references,prices)))
    return m.Policy(provider,members,(('ACT','NSW'),) if provider=='NSW' else (),ops,prices,references,
        options['price_minutes']*60,60,'fpa_local_policy',worst_case_price_cost=2 if provider=='NSW' else 1)

def domains(host,p,now):
    if p=='NSW':
        from .fuelcheck_consumer import MAXIMUM_AGE
        result=[]
        for member in ('NSW','TAS'):
            d=host.datasets.get(member);end=d.acquisition.finished_at if d else None
            health=(m.Health.NEVER if d is None else m.Health.INELIGIBLE if end is None or utc(end)>now else
                m.Health.EXPIRED if now-utc(end)>MAXIMUM_AGE else
                m.Health.CURRENT if d.observations else m.Health.INELIGIBLE)
            # OneGov's existing admission rejects empty/missing jurisdiction.
            # Its absence cannot be promoted to authoritative no-coverage.
            result.append(m.Domain(member,health))
        return tuple(result)
    snap=host.snapshots.get(p)
    if snap is None:return (m.Domain(p,m.Health.NEVER),)
    ends=[d.envelope.finished for d in snap.documents if d.envelope.operation=='prices' and d.envelope.finished]
    if not ends or max(ends)>now:health=m.Health.INELIGIBLE
    elif now-max(ends)>s.MAX_AGE[p]:health=m.Health.EXPIRED
    elif p=='VIC' and now-max(ends)>timedelta(hours=24):health=m.Health.STALE
    else:health=m.Health.CURRENT
    usable=any(s.eligibility(row,'delayed' if p=='VIC' else 'current',now) is None for row in snap.rows)
    # Validated empty or explicit unavailable-only snapshots establish no current
    # coverage, whereas rejected/join-ineligible rows do not establish emptiness.
    empty=not snap.rows and (not snap.rejected or p=='VIC' and
        all(code in ('not_reported_available','missing_or_null_numeric_quantity','numeric_zero_meaning_unapproved') for code,_ in snap.rejected))
    coverage=m.Coverage.EMPTY if empty and health in (m.Health.CURRENT,m.Health.STALE) else m.Coverage.EXPECTED
    if not usable and not empty and health in (m.Health.CURRENT,m.Health.STALE):health=m.Health.INELIGIBLE
    return (m.Domain(p,health,coverage),)

def response_status(state,requests,operation,reserved=None):
    if reserved is None:reserved={i:e for i,e in numbered_events(state) if e['kind']=='reserve'}
    statuses=[state['responses'][r] for r in requests if r in state['responses'] and
        reserved[r].get('endpoint_operation',reserved[r]['operation'])==operation]
    if statuses:return statuses[-1]
    # A successful OAuth response is not a full-dataset HTTP response. Rejected
    # authentication remains relevant to the whole acquisition transaction.
    return next((state['responses'][r] for r in reversed(requests) if r in state['responses']
        and not 200<=state['responses'][r]<300),None)

def attempts(state,p):
    result=[]
    # Index once for the whole projection, rather than replaying every event
    # once per completed cycle. Preserve reservation IDs and endpoint semantics.
    reserved={i:e for i,e in numbered_events(state) if e['kind']=='reserve'}
    for cycle in state['cycles']:
        info=cycle.get('scheduling',{});op=cycle['operation']
        status=response_status(state,cycle['requests'],op,reserved)
        diagnostic=cycle.get('processing_diagnostic') or {}
        outcome=info.get('acquisition_outcome')
        if outcome is None:
            outcome=(m.Outcome.AUTH if cycle.get('hold')=='invalid_auth' else m.Outcome.RATE if status==429 else
                m.Outcome.HTTP if status is not None and status!=200 else
                m.Outcome.PUBLISHED if cycle['outcome'] in ('success','partial_jurisdiction_retained') and op in ('prices','full') else
                m.Outcome.REFERENCE if cycle['outcome']=='success' else
                m.Outcome.VALIDATION if status==200 else m.Outcome.TRANSPORT)
        published=info.get('published_members',('NSW','TAS') if p=='NSW' else (p,)) if outcome==m.Outcome.PUBLISHED else ()
        completed=cycle['at']
        if p=='VIC' and outcome==m.Outcome.PUBLISHED and diagnostic.get('reconciled'):
            completed=diagnostic['response_envelope']['finished']
        result.append(m.Attempt(op,datetime.fromisoformat(completed),m.Outcome(outcome),
            m.Purpose(info.get('purpose','initial')),http_status=status,published_members=tuple(published),
            body_fingerprint=info.get('body_sha256') or diagnostic.get('response_body_sha256'),
            validation_code=info.get('validation_code') or diagnostic.get('reason_code') or diagnostic.get('diagnostic_code'),
            server_not_before=datetime.fromisoformat(info['server_not_before']) if info.get('server_not_before') else None))
    return tuple(result)

def journal_facts(state,p,pol):
    """Derive immutable history once; never cache clock/consent/budget decisions."""
    meta=state['cache'] or {}
    refs=tuple(e['operation'] for e in (meta.get('pending') or meta.get('accepted') or meta.get('documents',())) if e['operation'] in pol.references)
    # A partial QLD bundle has validated references even without a snapshot.
    # Preserve unattributed failure holds source-wide, and price deadlines for
    # their operation. A successful reference cadence is not a price hold.
    legacy=max((datetime.fromisoformat(c['next_due']) for c in state['cycles'] if 'scheduling' not in c
        and (c['operation']==pol.price_operation or c['outcome'] not in ('success','partial_jurisdiction_retained')
            and not (p=='NSW' and c['operation']=='reference'))),default=None)
    server=max((datetime.fromisoformat(c['scheduling']['server_not_before']) for c in state['cycles']
        if c.get('scheduling',{}).get('server_not_before')),default=None)
    server=max([v for v in (server,*(datetime.fromisoformat(e['server_not_before']) for e in state['events']
        if e['kind']=='response' and e.get('server_not_before'))) if v is not None],default=None)
    return dict(refs=refs,legacy=legacy,server=server,attempts=attempts(state,p))

def decision(host,p,state,charges,ceiling,now,*,history=None,restoring=False,manual_inflight=None):
    options=host.options(p);pol=policy(p,options)
    history=journal_facts(state,p,pol) if history is None else history
    active=[at for _,at in charges if now-WINDOW<at<=now]
    cost=2 if p=='NSW' else 1
    client=host.clients.get(p)
    if p=='NSW' and client is not None and client.token_lifecycle['reusable_now']:cost=1
    latest=state['cycles'][-1] if p=='VIC' and state['cycles'] else None
    store=host.stores.get('VIC') if p=='VIC' and hasattr(host,'stores') else None
    replay=getattr(store,'local_replay',None)
    expired_validation=getattr(store,'expired_validation',None)
    if expired_validation and 'superseded_at' in expired_validation:
        expired_validation=None
    valid_clock=not expired_validation or datetime.fromisoformat(expired_validation['verified_at'])<=now
    expired_through=datetime.fromisoformat(expired_validation['resolved_through']) if expired_validation and valid_clock else None
    validated_cycle=next((cycle for cycle in state['cycles']
                          if expired_validation and expired_validation['request_id'] in cycle['requests']),None)
    preserve_budget=bool(validated_cycle and 'station_brand_identity_conflict' in
                         (validated_cycle.get('processing_diagnostic') or {}).get('issue_counts',{}))
    local_publication=None
    if replay and host.snapshots.get('VIC') is not None:
        envelope=next(d for d in replay['cache']['accepted'] if d['operation']=='prices')
        local_publication=m.LocalPublication(datetime.fromisoformat(envelope['finished']),
                                             datetime.fromisoformat(replay['resolved_through']))
    local_backoff=datetime.fromisoformat(latest['next_due']) if latest and latest['outcome']!='success' else None
    from . import manual_recovery as manual
    grant=manual.inspect(state,p)
    authorised=(grant['grant'] is not None and
        (grant['reservation'] is None or grant['grant']==manual_inflight) and manual.eligible(state,p,grant['reviewed_validation'],grant['reviewed_authentication'],grant['reviewed_processing']))
    facts=m.Facts(domains(host,p,now),history['attempts'],history['refs'],enabled=options['enabled'],
        consent=(host.enabled(p,restoring=True) if restoring else host.enabled(p)) if options['enabled'] else True,pending=bool(state['pending']),
        authentication_hold=bool(state['hold']),clock_trusted=valid_clock and not any(at>now for _,at in charges),
        budget=m.Budget(max(0,ceiling-len(active)),min((at+WINDOW for at in active),default=None)),
        verified_price_cost=cost,legacy_unattributed_not_before=history['legacy'],provider_not_before=history['server'],
        local_failed_next_due=local_backoff,local_publication=local_publication,expired_validation_through=expired_through,
        preserve_recovery_budget=preserve_budget,manual_authorized=authorised,
        manual_validation_reviewed=bool(authorised and (grant['reviewed_validation'] or grant['reviewed_processing'])),
        manual_authentication_reviewed=bool(authorised and grant['reviewed_authentication']),
        manual_processing_reviewed=bool(authorised and grant['reviewed_processing']),
        manual_not_before=((grant['previous_manual'] if manual_inflight else grant['last_manual'])+manual.COOLDOWN
            if authorised and (grant['previous_manual'] if manual_inflight else grant['last_manual']) else None))
    # Seed reservations remain accounting and operation floors even when older
    # test grants have no finish events. They do not become publication evidence.
    result=m.evaluate(pol,facts,now)
    if p=='QLD' and options['enabled'] and str(getattr(host,'errors',{}).get(p,'')).startswith('qld_'):
        return replace(result,state='integrity_review_required',action='hold',
                       explanation='QLD accounting needs review before another request.')
    if p=='VIC' and options['enabled']:
        if state['hold']=='vic_integrity_review' or str(getattr(host,'errors',{}).get(p,'')).startswith('vic_'):
            return replace(result,state='integrity_review_required',action='hold',
                           explanation='VIC accounting, evidence or publication needs review before another request.')
        if state['hold']=='request_rejected':
            return replace(result,state='provider_rejection',action='hold',
                           explanation='The provider rejected the request. Correct the cause before retrying.')
        latest_review=next((event['kind'] for event in reversed(state['events'])
                            if event['kind'] in ('finish','resume')),None)
        if result.recovery_enabled and latest_review=='finish':
            if state['hold']=='vic_processing_review' or (latest and
                    (latest.get('processing_diagnostic') or {}).get('reason_code')=='vic_internal_validation_failure'):
                return replace(result,state='processing_review_required',action='hold',operation=None,permitted_at=None,
                               explanation='A recorded FPA validation fault needs correction before another download.')
            from .vic_beta import DETERMINISTIC_ISSUES
            from .vic_replay import eligible
            processing=(latest.get('processing_diagnostic') or {}) if latest else {}
            covers_latest=latest and any(proof and proof['request_id'] in latest['requests'] for proof in (replay,expired_validation))
            if ((processing.get('original_retained') and processing.get('lifecycle_outcome')=='validation_rejected'
                    and DETERMINISTIC_ISSUES.intersection(processing.get('issue_counts',{})))
                    or latest and eligible(latest) and not covers_latest and result.state!='retry_limit_reached'):
                return replace(result,state='deterministic_validation_review',action='hold',operation=None,permitted_at=None,
                               explanation='A retained response failed an integrity rule. Review the recorded validation before another download.')
            resolved=max((at for at in (local_publication.resolved_through if local_publication else None,expired_through)
                          if at is not None),default=None)
            tail=tuple(a for a in history['attempts'] if resolved is None or a.at>resolved)[-2:]
            if len(tail)==2 and not covers_latest:
                a,b=tail
                if (a.outcome==b.outcome==m.Outcome.VALIDATION and a.operation==b.operation and
                        a.body_fingerprint and a.body_fingerprint==b.body_fingerprint and a.validation_code and
                        a.validation_code==b.validation_code):
                    return replace(result,state='repeated_validation_failure',action='hold',operation=None,permitted_at=None,
                                   explanation='The same retained body failed the same validation twice.')
        if result.state=='uncertain_request':
            return replace(result,explanation='A charged request is awaiting durable evidence reconciliation.')
    if result.operation and result.action in ('ready','wait'):
        op=next(o for o in pol.operations if o.name==result.operation)
        prev=max((at for kind,at in charges if kind==op.name),default=None)
        floor=prev+op.floor if prev else now
        spacing=max((at for _,at in charges),default=now-timedelta(seconds=60))+timedelta(seconds=60)
        at=max(result.permitted_at,floor,spacing)
        extras=tuple(m.Constraint(code,'fpa_local_policy',until) for code,until in
            (('operation_minimum',floor),('global_request_spacing',spacing)) if until>now)
        result=replace(result,permitted_at=at,action='wait' if at>now else 'ready',constraints=result.constraints+extras)
    return result

def evidence(host,p,decision,op,outcome,at,retry_after,value,document,processing,state):
    status=response_status(state,sorted(state['pending']),op)
    published=[]
    if outcome in ('success','partial_jurisdiction_retained') and op in ('full','prices'):
        if p=='NSW':published=[d for d in ('NSW','TAS') if value.outcomes.get(d+':full',{}).get('status')=='accepted']
        else:published=[p]
    kind=(m.Outcome.PUBLISHED if published else m.Outcome.REFERENCE if outcome=='success' else
        m.Outcome.AUTH if status in (401,403) else m.Outcome.RATE if status==429 else
        m.Outcome.HTTP if status is not None and status!=200 else
        m.Outcome.INTERNAL if processing and processing.get('reason_code')=='vic_internal_validation_failure' else
        m.Outcome.TRANSPORT if p in ('VIC','QLD') and (processing or {}).get('lifecycle_outcome') in
            ('transport_failure','response_rejected','incomplete_body','unknown_outcome','cancelled','interrupted_before_handoff') else
        m.Outcome.VALIDATION if status==200 else m.Outcome.TRANSPORT)
    purpose=decision.mode if decision and decision.mode else 'normal'
    used=(decision.attempts_used if decision else 0)+int(purpose=='recovery' and kind not in (m.Outcome.PUBLISHED,m.Outcome.REFERENCE))
    delay=(60,900,3600)[min(used,2)] if not published and kind is not m.Outcome.REFERENCE else 0
    anchor=max((i for i,c in enumerate(state['cycles']) if set(c.get('scheduling',{}).get('published_members',()))>=set(policy(p,host.options(p)).members)),default=-1)
    first=next((c['scheduling']['recovery_episode'] for c in reversed(state['cycles'][anchor+1:])
        if c.get('scheduling',{}).get('recovery_episode')),None)
    if decision and decision.attempts_used==0 and purpose!='recovery':first=None
    return dict(schema='fpa.recovery.schedule.v1',purpose=purpose,
        recovery_episode=first or at.isoformat(),attempts_used=used,
        local_delay_seconds=delay,server_not_before=(at+timedelta(seconds=retry_after)).isoformat() if retry_after else None,
        acquisition_outcome=kind.value,published_members=published,
        body_sha256=(getattr(getattr(document,'envelope',None),'body_sha256',None) or
            s.sha(document.raw_text.encode('utf-8')) if p=='NSW' and document is not None else
            getattr(getattr(document,'envelope',None),'body_sha256',None)),
        validation_code=(processing or {}).get('reason_code') or (processing or {}).get('diagnostic_code') or
            ('publication_rejected' if kind is m.Outcome.VALIDATION else None),
        reason='bounded_missing_price_recovery' if purpose in ('initial','recovery') else 'normal_refresh_cadence')

def public(host,p,result,now):
    value=result.public();label=LABELS.get(p,p)
    value['evaluated_at']=now.isoformat()
    if p in ('NSW','QLD','VIC') and p in host.cached_states:
        from . import manual_recovery as manual
        state=host.cached_states[p];marker=manual.latest(state)
        observation=getattr(host,'manual_recovery_observations',{}).get(p)
        if observation is not None:value['last_recovery_authorisation_observation']=observation.copy()
        if result.state in ('retry_limit_reached','repeated_validation_failure','deterministic_validation_review','authentication_failure','processing_review_required'):
            reason=manual.ineligibility(state,p)
            reviewed=manual.validation_requests(state,p)
            auth=manual.authentication_requests(state,p)
            processing=manual.processing_requests(state,p)
            value['manual_recovery_eligibility']={'eligible':reason is None,'reason':reason,
                'validation_review_available':bool(reviewed) and manual.ineligibility(state,p,reviewed) is None,
                'authentication_review_available':bool(auth) and manual.ineligibility(state,p,(),auth) is None,
                'combined_review_available':bool(auth and reviewed) and manual.ineligibility(state,p,reviewed,auth) is None,
                'review_categories':([name for name,ids in (('validation',reviewed),('authentication',auth),('processing',processing)) if ids]
                    if (reviewed or auth or processing) and manual.ineligibility(state,p,reviewed,auth,processing) is None else [])}
        if marker['grant'] is not None:
            request=marker['reservation']
            completed=next((c for c in reversed(state['cycles']) if request in c['requests']),None) if request else None
            current=manual.inspect(state,p)
            superseded=request is None and current['grant']!=marker['grant']
            reservation=event_at(state,request) if request is not None else None
            response=(state['responses'].get(request) if completed and reservation and
                reservation.get('endpoint_operation',reservation['operation'])==completed['operation'] else None)
            value['manual_recovery']={'authorisation_id':marker['grant'],'episode':marker['episode'],
                'previous_state':marker['previous_state'],
                'authorised_at':marker['recorded_at'],'request_id':request,'state':('superseded' if superseded else 'completed' if completed else 'reserved' if request else 'authorised'),
                'outcome':('superseded_by_publication' if superseded else
                    'unknown_outcome' if completed and completed.get('outcome')=='operator_reviewed_unknown_outcome_charges_retained' else
                    completed.get('scheduling',{}).get('acquisition_outcome') if completed else None),
                'http_status':response,
                'scheduler_state':result.state,'scheduler_action':result.action,
                'next_operation':result.operation,'next_permitted_attempt':value['next_permitted_attempt'],
                'restriction':result.explanation}
            if current['last_manual'] is not None:
                value['manual_recovery']['next_review_after']=(current['last_manual']+manual.COOLDOWN).isoformat()
    if p in ('VIC','QLD'):
        state=host.cached_states[p];cycles=state['cycles']
        latest=cycles[-1] if cycles else None
        if p=='QLD':
            request=next((i for i,event in reversed_events(state) if event['kind']=='reserve'),None)
            latest=next((cycle for cycle in reversed(cycles) if request in cycle['requests']),None) if request is not None else None
        terminal=(latest.get('processing_diagnostic') or {}).get('lifecycle_outcome') if latest else None
        value['last_lifecycle_outcome']=terminal
        if terminal in ('cancelled','response_rejected','incomplete_body','unknown_outcome','interrupted_before_handoff'):
            value['acquisition_outcome']=terminal
        # Older QLD records inferred validation failure from HTTP 200 alone.
        # Correct the display without changing persisted accounting or retry policy.
        if (p=='QLD' and latest and latest.get('outcome')=='processing_or_transport_failure'
                and not latest.get('processing_diagnostic')
                and latest.get('scheduling',{}).get('acquisition_outcome')=='failed_validation'
                and value.get('acquisition_outcome')=='failed_validation'
                and any(host.cached_states[p]['responses'].get(request)==200
                        for request in latest.get('requests',()))):
            value['acquisition_outcome']='unknown_outcome'
            if value.get('state')=='failed_validation':value['state']='outcome_unconfirmed'
            value['explanation']='The recorded HTTP response does not establish why processing failed; recovery controls remain in effect.'
    if p=='VIC' and getattr(host,'vic_publication_pending',False) and result.state!='integrity_review_required':
        message=label+' is restoring the committed cache locally before another request.'
    elif host.refreshing.get(p):message=label+' automatic recovery is in progress.'
    elif result.state=='operator_disabled':message=label+' recovery paused because updates are OFF.'
    elif result.state in ('retry_limit_reached','repeated_validation_failure','processing_review_required'):
        message=label+' recovery stopped; investigation required.'
    elif result.action in ('ready','wait') and result.affected_members:
        seconds=max(0,(result.permitted_at-now).total_seconds())
        minutes=max(1,int((seconds+59)//60))
        interval=('1 minute' if minutes==1 else str(minutes)+' minutes')
        manual_pending=value.get('manual_recovery',{}).get('state')=='authorised'
        message=label+' prices temporarily unavailable. '+('Your authorised' if manual_pending else 'Automatic')+' recovery attempt '+('is due.' if seconds==0 else 'scheduled in '+interval+'.')
    elif result.affected_members:message=label+' recovery paused; '+result.explanation
    else:
        restored=any(c.get('scheduling',{}).get('purpose')=='recovery' and c.get('scheduling',{}).get('published_members')
            for c in host.cached_states[p]['cycles'][-1:])
        message=(label+' prices successfully restored.' if restored else label+' prices available.') if result.state!='no_matching_coverage' else label+' has no reported price coverage.'
    value['message']=message
    return value

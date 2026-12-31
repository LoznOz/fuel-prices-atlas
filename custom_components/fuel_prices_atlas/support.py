"""GitHub-ready support data built from an allowlist, never generic redaction."""
from .routine_sequence import numbered_events
from datetime import UTC, datetime
import platform
import re
import time
from .routine_policy import utc
from .startup import OPTION_FAILURES,WORKER_TIMINGS

SCHEMA='fpa.support.v1'
STATES=frozenset(('available','acquired_cache','missing','expired','unknown_acquisition','future_acquisition',
    'acquired','not_configured','not_fetched','acquisition_disabled','acquisition_failed','invalid_auth',
    'unavailable','not_started','accepted','rejected','write_failed','not_measured','use_not_cleared',
    'eligible_by_review_policy','updating'))
TIMING_KEYS=('component_setup','config_entry','owner_entry_setup','owner_cache_setup','owner_nsw_cache_setup',
    'owner_monitor_setup','owner_initial_monitor_evaluation','owner_sensor_setup','monitor_evaluation',
    'local_review_restore','local_private_storage','managed_provider_extension','local_NSW_restore',
    'family_store_restore','local_provider_restore','independent_store_restore','routine_restore',
    'owner_family_source','owner_family_projection','owner_search_index')
REVIEW_STATES={
    'integrity_review_required':'FPA cannot verify part of this source’s configuration, storage or accounting.',
    'uncertain_request':'The latest unresolved reservation remains charged. The recorded evidence does not establish a completed acquisition.',
    'authentication_failure':'Provider access requires review before another attempt.',
    'processing_review_required':'An internal processing fault needs correction before another download.',
    'repeated_validation_failure':'The same response repeatedly failed the same validation.',
    'deterministic_validation_review':'A retained response failed a validation rule. Review the recorded failure before another download.',
    'provider_rejection':'The provider rejected the request.',
    'retry_limit_reached':'The bounded recovery attempts have been used.',
    'clock_untrusted':'Recorded acquisition times conflict with the clock.',
    'consent_required':'Acquisition permission is missing or withdrawn.',
    'consent_expired':'Acquisition permission has expired.',
    'policy_unverified':'The source’s recovery constraints are unverified.',
}
OPERATIONS={'token','oauth','full','reference','brands','types','stations','prices',
            *(f'{product}-{day}' for product in (1,2,4,5,6,10,11) for day in ('today','tomorrow'))}
STAGE_TEXT={'reservation':'A request was reserved and charged. No transport handoff is recorded.',
    'handoff':'Transport handoff is recorded. No response status is recorded.',
    'headers_received':'HTTP response headers were recorded. This alone does not establish a complete body.',
    'body_complete':'A complete response body was received; validation and publication are separate.',
    'download_completed':'A complete response body was recorded.',
    'body_persisted':'The response body was verified in private storage.',
    'validation_completed':'Validation of the retained response was recorded.',
    'references_staged':'Validated reference data was saved.',
    'price_batch_staged':'A validated NT price batch was saved. Publication waits for the complete cohort.',
    'snapshot_committed':'An accepted snapshot was committed.',
    'publication_completed':'Publication of the accepted snapshot was recorded.'}


def state(value):return value if type(value) is str and value in STATES else 'unavailable'
def number(value):return value if type(value) in (int,float) and value==value and abs(value)<1e15 else None
def stamp(value):
    try:
        result=datetime.fromisoformat(value)
        return result.astimezone(UTC).isoformat() if result.utcoffset() is not None else None
    except (ValueError,TypeError):return None
def public_version(value):return value if type(value) is str and re.fullmatch(r'v?[0-9][0-9A-Za-z.+-]{0,70}',value) else 'unavailable'


def background(source,facts,cache):
    action=facts.get('action');reason=facts.get('recovery_state');error=facts.get('runtime_error')
    configured=facts.get('updates_configured',cache['updates_configured'])
    permitted=facts.get('acquisition_permitted')
    attempt=stamp(facts.get('next_permitted_attempt')) if action in ('ready','wait') else None
    evidence=facts.get('last_verified_acquisition');failure=facts.get('configuration_failure')
    intervention=None if action is None else reason in REVIEW_STATES or action=='hold' and reason=='budget_constrained'
    if reason=='uncertain_request' and source=='VIC' and facts.get('runtime_enabled'):
        intervention=False
    if source=='WA' and facts.get('operational_message'):
        explanation=facts['operational_message']
        next_action=('Review the recorded FuelWatch state before authorising another request.' if intervention else
                     'Allow the existing FuelWatch scheduler to check eligible daily selections.' if configured else None)
    elif error in ('vic_options_requires_review','qld_options_requires_review'):
        explanation='FPA could not apply the saved provider options. New acquisition is blocked.'
        if failure and failure['reason'] in ('routine_compliance_receipt_conflict','compliance_receipt_integrity'):
            explanation+=' The saved cache receipt did not match the active provider conditions.'
        elif failure and failure['category']=='PermissionError':
            explanation+=' The recorded operation was denied access.'
        next_action=('Check the recorded configuration operation before retrying the options.' if failure else
                     'Check the Home Assistant log and native FPA diagnostics. This process did not record the failing operation.')
    elif facts.get('in_progress') and reason=='uncertain_request':
        explanation='An acquisition is in progress. Its reservation is charged.';next_action='Wait for the recorded outcome.'
        intervention=False
    elif reason in REVIEW_STATES:
        explanation=REVIEW_STATES[reason]
        next_action=('Keep the journal and review the recorded failure before authorising another request.' if intervention else
                     'Wait for FPA to reconcile the charged request before the next attempt.')
    elif facts.get('in_progress'):
        explanation='An acquisition is in progress.';next_action='Wait for the recorded outcome.'
    elif action in ('ready','wait'):
        progress=facts.get('nt_batch_progress')
        if progress and progress['reference_staged']:
            explanation='The NT catalogue is staged. FPA is collecting the remaining price batches before publication.'
        else:
            explanation='The scheduler has a permitted next attempt.' if attempt else 'The scheduler is evaluating acquisition.'
        next_action='Allow the background scheduler to apply the recorded cadence and restrictions.'
    elif action=='reevaluate':
        explanation='Local accounting restricts the next attempt.';next_action='Wait for the scheduled accounting recheck.'
    elif configured is False:
        explanation='Routine updates are off.';next_action=None
    elif reason=='budget_constrained':
        explanation='The local allowance cannot cover another request.';next_action='Review the local allowance and existing authority.'
    else:
        explanation='No routine acquisition decision is available.';next_action=None
    impact={'expired':'The saved prices have expired and are excluded from current results.',
            'missing':'There are no accepted saved prices for this source.',
            'acquired_cache':'Saved prices remain available under their eligibility rules.',
            'eligible_by_review_policy':'Saved prices remain eligible under FuelCheck’s review policy.'}.get(cache['cache_state'])
    expired_validation=facts.get('expired_validation')
    if expired_validation:
        explanation+=' An exact retained VIC response passed local validation after its expiry. It supplied recovery evidence only.'
    return {'updates_configured':configured,'acquisition_permitted':permitted,
        'active_hold':action=='hold' and intervention is True,
        'recovery_state':reason,'recovery_action':action,'runtime_error':error,'next_permitted_attempt':attempt,
        'recovery_mode':facts.get('recovery_mode'),'recovery_attempts_used':number(facts.get('attempts_used')),
        'recovery_attempts_remaining':number(facts.get('attempts_remaining')),'next_operation':facts.get('next_operation'),
        'next_evaluation_at':stamp(facts.get('next_evaluation_at')),'operator_intervention_required':intervention,
        'explanation':explanation,'data_impact':impact,'next_action':next_action,'configuration_failure':failure,
        'last_processing_failure':facts.get('last_processing_failure'),
        'manual_recovery':facts.get('manual_recovery'),
        'manual_recovery_eligibility':facts.get('manual_recovery_eligibility'),
        'last_recovery_authorisation_observation':facts.get('last_recovery_authorisation_observation'),
        'validation':facts.get('validation'),'local_replay':facts.get('local_replay'),'expired_validation':expired_validation,
        'last_verified_acquisition':evidence,'last_verified_stage_explanation':STAGE_TEXT.get(evidence['stage']) if evidence else None,
        **({'schedule_explanation':facts['schedule_explanation']} if facts.get('schedule_explanation') else {}),
        **({'nt_batch_progress':facts['nt_batch_progress']} if facts.get('nt_batch_progress') is not None else {})}


def identity_summary(value):
    if not value:return None
    return {'status':value.get('status') if value.get('status') in ('ready','unloaded','identity_registry_requires_review','identity_registry_capacity_requires_review','identity_registry_reload_required','identity_registry_commit_requires_review') else 'unavailable',
        **{k:number(value.get(k)) for k in ('revision','stations','aliases','unresolved','affected_favourites','actionable_issues')},
        'next_action':'Settings > Edit Locations > Favourite stations > Review station associations' if value.get('actionable_issues') else None}


def project(domains,*,versions,timings=None,worker_timings=None,activity=None,recovery=None,monitor=None,shared_process=None,profile=None):
    sources={}
    for code in ('NSW','ACT','TAS','QLD','VIC','WA',*(['NT'] if 'NT' in domains else [])):
        d=domains.get(code,{})
        sources[code]={'cache_state':state(d.get('cache_state')),'fetch_status':state(d.get('fetch_status')),
            'updates_configured':d.get('automatic_updates_configured') if type(d.get('automatic_updates_configured')) is bool else None,
            'requires_attention':d.get('requires_review') is True,
            'last_successful_acquisition':stamp(d.get('acquisition_finished_at')),
            'acquisition_age_seconds':number(d.get('age_seconds')),
            'source_prices':number(d.get('source_prices',d.get('accepted'))),
            'rejected_records':number(d.get('rejected')),'coverage_complete':False}
        if code=='WA':
            review=d.get('personal_use_status')
            sources[code]['personal_use_status']=review if review in (
                'confirmation_required','personal_use_confirmed','owner_review_required','review_unavailable',
            ) else 'unavailable'
            sources[code]['activation_requires_review']=(d.get('acquisition_activation')=='explicit_authorisation_required'
                                                         and d.get('acquisition_enabled') is not True)
            sources[code]['coverage_status']='unverified'
    counts={}
    for code in ('NSW','QLD','VIC','WA',*(['NT'] if 'NT' in sources else [])):
        d=(activity or {}).get(code,{})
        counts[code]={key:number(d.get(key)) for key in ('attempts','rolling_used','rolling_remaining','local_ceiling','last_http_status','last_recorded_http_status','latest_request_http_status','pending_reservations')}
        counts[code]['latest_request_outcome']=d.get('latest_request_outcome')
        counts[code]['last_recorded_http_at']=stamp(d.get('last_recorded_http_at'))
        counts[code]['accounting_scope']='One shared NSW/ACT/TAS source' if code=='NSW' else 'Independent source'
        counts[code]['allowance_meaning']='FPA effective rolling 31-day routine allowance; provider account remaining unknown'
        counts[code]['last_request_at']=stamp(d.get('last_request_at'))
        counts[code]['server_not_before']=stamp(d.get('server_not_before'))
        counts[code]['next_due']=stamp(d.get('next_due'))
    updates={p:background(p,(recovery or {}).get('NSW' if p in ('ACT','TAS') else p,{}),s) for p,s in sources.items()}
    for p,item in updates.items():
        account='NSW' if p in ('ACT','TAS') else p
        item['server_not_before']=counts[account]['server_not_before']
        item['last_recorded_due']=counts[account]['next_due']
        item['next_due']=item['next_permitted_attempt']
        sources[p]['requires_attention'] |= item['active_hold']
        if item['validation']:
            sources[p]['rejected_records']=item['validation']['rejected_records']
    return {'schema':SCHEMA,'generated_utc':datetime.now(UTC).isoformat(),
        'health_performance':{'versions':{k:public_version(versions.get(k)) for k in ('fpa','ha_core','python','ha_os')},
            'measured_operation_seconds':{k:number((timings or {}).get(k)) for k in TIMING_KEYS},
            'startup_executor_worker_seconds':{k:number(v) for k,v in (worker_timings or {}).items() if k in TIMING_KEYS},
            'event_loop_lag':'not measured in this installation',
            'shared_ha_process':{'rss_bytes':number((shared_process or {}).get('rss_bytes')),
                'cpu_seconds':number((shared_process or {}).get('cpu_seconds')),
                'scope':'Entire shared Home Assistant process; not exclusive FPA CPU or RAM'},
            'explicit_cache_profile_seconds':number(profile)},
        'provider_api_activity':counts,'cache_data_quality':sources,
        'background_updates_recovery':updates,
        'integration_environment':{'station_identity':identity_summary((monitor or {}).get('identity_registry')),
            'monitor_storage':state((monitor or {}).get('storage')),
            'monitor_schema':1,'history_max_points_per_favourite':4096,'configured_monitors':number((monitor or {}).get('monitors')),
            'configured_favourites':number((monitor or {}).get('favourites')),'private_journal_health':'See authenticated native HA diagnostics; no original files read by support export'},
        'troubleshooting_support':{'recent_safe_errors':[{'provider':p,'category':updates[p]['runtime_error'] or updates[p]['recovery_state'] or d['fetch_status']}
            for p,d in sources.items() if updates[p]['active_hold'] or d['fetch_status'] in ('acquisition_failed','invalid_auth','rejected')],
            'reproduction_steps':['Record the FPA screen and action','Describe expected and actual behaviour','Include this sanitised summary'],
            'excluded':'Credentials, account/connection IDs, places, coordinates, private paths, raw provider bodies and personal logs'}}


def processing_for_request(state, request_id):
    """Return only the diagnostic belonging to this request, if recorded."""
    if request_id is None:
        return None
    cycle = next((row for row in reversed(state['cycles'])
                  if request_id in row['requests']), None)
    return cycle.get('processing_diagnostic') if cycle else None


def existing_failure(value,provider):
    """Expose only connector-defined codes from existing diagnostic schemas."""
    if type(value) is not dict:return None
    raw_requests=value.get('request_ids')
    requests=([i for i in raw_requests if type(i) is int and 0<i<1000000000][:4]
        if type(raw_requests) is list else [])
    if provider=='NSW' and value.get('schema')=='fpa.processing.diagnostic.v1':
        from .processing_diagnostics import CODES,STAGES,EXCEPTIONS
        reason=value.get('diagnostic_code');stage=value.get('validation_stage');exception=value.get('exception_type')
        if reason not in CODES or reason in ('success','partial_jurisdiction_retained'):return None
        rules={'invalid_reference_fuels':('A usable fuel reference catalogue','The fuel reference catalogue failed validation.'),
            'invalid_reference_catalogue':('A usable reference catalogue','The reference catalogue failed validation.'),
            'unsupported_combined_shape':('A supported combined response structure','The response structure was not supported.'),
            'unsupported_reference_shape':('A supported reference response structure','The reference structure was not supported.'),
            'response_json_invalid':('A valid response document','The response could not be decoded as valid JSON.'),
            'local_processing_timeout':('Local accounting or processing to finish within its bounded wait',
                'The local wait expired; any durable worker must finish draining before ownership is released.'),
            'authentication_rejected':('Provider access to be accepted','The provider rejected authentication.')}
        expected,observed=rules.get(reason,('An accepted source response and successful processing.',
            'The recorded processing result is '+reason.replace('_',' ')+'.'))
        return {'provider':'NSW','reason_code':reason,'request_ids':requests,
            'processing_stage':stage if stage in STAGES else 'unknown',
            'exception_type':exception if exception in EXCEPTIONS else 'OtherException',
            'expected_condition':expected,'observed_condition':observed,
            'next_action':'Review this request and its recovery status before another attempt.'}
    if provider=='VIC' and value.get('schema')=='fpa.vic.diagnostic.v1':
        from .vic_beta import REASONS
        reason=value.get('reason_code')
        extra=('vic_publication_stopped','vic_clock_conflict','vic_cache_load_failed','vic_original_retention_failed',
            'vic_authentication_rejected','vic_rate_limited','vic_service_error','vic_http_rejected',
            'vic_internal_validation_failure','vic_transport_failure','vic_response_invalid')
        if type(reason) is not str or reason not in (*REASONS,*extra) or reason in ('vic_snapshot_accepted','vic_reference_staged'):return None
        stage=value.get('validation_stage')
        rules={'vic_snapshot_coverage_loss':('Previously supported source coverage','The proposed snapshot lost required coverage.'),
            'vic_snapshot_empty':('An eligible source snapshot','The proposed snapshot contained no eligible data.'),
            'vic_reference_cycle_incomplete':('A complete compatible reference cycle','The reference cycle was incomplete.'),
            'vic_response_invalid':('A supported provider response','The response was not accepted.'),
            'vic_authentication_rejected':('Provider access to be accepted','The provider rejected authentication.')}
        expected,observed=rules.get(reason,('An accepted source response and successful processing.',
            'The recorded processing result is '+reason.replace('_',' ')+'.'))
        return {'provider':'VIC','reason_code':reason,'request_ids':requests,
            'processing_stage':stage if stage in ('preflight','acquisition','cache_load','original_retention',
                'full_validation','reference_validation','publication_authorization') else 'unknown',
            'expected_condition':expected,'observed_condition':observed,
            'next_action':'Review this request and its recovery status before another attempt.'}
    if provider=='NT':
        reasons={'response_body_empty':('A nonempty provider response body','The response body was empty.'),
            'response_body_exceeds_limit':('A response within the configured operation limit','The response exceeded that limit.'),
            'nt_reference_envelope':('A valid NT reference envelope','The reference envelope was invalid.'),
            'nt_reference_rejected':('A usable NT reference catalogue','The reference catalogue was rejected.'),
            'nt_fuel_mapping_conflict':('Fuel metadata to match the reviewed mapping','A fuel mapping conflicted with the reviewed mapping.'),
            'nt_price_envelope':('A valid NT price envelope','The price envelope was invalid.'),
            'nt_catalogue_after_price':('Reference data acquired before prices','The reference catalogue was acquired after the price request began.'),
            'nt_outlet_scope_conflict':('Returned outlets to match the requested outlet set','The returned outlet set differed from the requested set.'),
            'nt_price_shape_rejected':('A supported outlet-price structure','The outlet-price structure was rejected.'),
            'nt_price_payload_rejected':('An acceptable price payload','The price payload failed validation.'),
            'nt_cohort_incomplete':('A complete set of price batches','The price batch cohort was incomplete.'),
            'nt_cohort_time_order':('Price batches in acquisition order','The cohort acquisition times were out of order.'),
            'nt_cohort_without_usable_observations':('At least one usable or explicitly unavailable observation','The cohort contained neither.'),
            'nt_price_outside_supported_range':('A price within the supported numeric range','The price was outside the supported range.'),
            'nt_pending_cohort_invalid':('A pending cohort within the expected batch count','The pending cohort exceeded the expected batch count.')}
        reason=value.get('reason_code')
        if type(reason) is not str or reason not in reasons:return None
        expected,observed=reasons[reason]
        return {'provider':'NT','reason_code':reason,'request_ids':requests,
            'processing_stage':'validation' if reason.startswith('nt_') else 'acquisition',
            'expected_condition':expected,'observed_condition':observed,
            'next_action':'Review this request and its recovery status before another attempt.'}
    return None


def acquisition_evidence(state,request,*,provider=None):
    if request is None:return None
    request_id,event=request
    operation=event['operation']
    cycle=next((v for v in reversed(state['cycles']) if request_id in v['requests']),None)
    processing=processing_for_request(state,request_id) or {}
    observed=state['responses'].get(request_id)
    phase='headers_received' if observed is not None else 'handoff' if request_id in state['handoffs'] else 'reservation'
    verified=(processing.get('incident') or {}).get('last_verified_stage') or processing.get('last_verified_stage')
    if processing.get('lifecycle_outcome')=='validation_rejected' and processing.get('exception_type')=='ValidationError':
        verified='validation_completed'  # Older incident summaries understated a completed rejection.
    order=('reservation','handoff','headers_received','body_complete','download_completed',
           'body_persisted','validation_completed','references_staged','price_batch_staged',
           'snapshot_committed','publication_completed')
    if verified in order and order.index(verified)>=order.index(phase):phase=verified
    if cycle and cycle.get('cache') is not None:
        cache=cycle['cache']
        if operation in ('reference','brands','types','stations'):
            phase='references_staged'
        elif operation=='prices' and cache.get('type')=='NT.Current.v1' and cache.get('pending'):
            phase='price_batch_staged'
        else:
            phase='snapshot_committed'
    response=next((e for sequence,e in numbered_events(state) if sequence > request_id and e['kind']=='response' and e['request']==request_id),None)
    reason={}
    if provider=='NT' and processing.get('lifecycle_outcome')=='validation_rejected':
        from .nt_snapshots import VALIDATION_REASONS
        code=processing.get('reason_code')
        if type(code) is str and code in VALIDATION_REASONS:reason['reason_code']=code
    return {'request_id':request_id,'operation':operation if operation in OPERATIONS else None,
        'stage':phase,'http_status':observed,'outcome':processing.get('lifecycle_outcome') or ('success' if cycle and cycle['outcome']=='success' else None),
        'reserved_at':stamp(event['at']),'handed_off':request_id in state['handoffs'],
        'response_at':stamp(response['at']) if response else None,'terminal_at':stamp(cycle['at']) if cycle else None,**reason}


def vic_validation(cycles):
    from .vic_beta import FIELDS,REASONS
    processing=(cycles[-1].get('processing_diagnostic') or {}) if cycles else {}
    if processing.get('reason_code') not in REASONS:return None
    return {'reason_code':processing['reason_code'],
        'cause':processing['cause'] if processing.get('cause') in FIELDS else None,
        **{key:number(processing.get(key)) for key in ('total_records','accepted_records','rejected_records','published_observations')},
        'issue_counts':{k:number(v) for k,v in processing.get('issue_counts',{}).items() if k in FIELDS}}


def routine_facts(routine,configuration_failures):
    """Use the same loaded accounting and policy decision as native status, without file reads."""
    activity={};recovery={}
    if routine is None:return activity,recovery
    with routine._io_lock:
        now=utc(routine.clock())
        for p in ('NSW','QLD','VIC','WA','NT'):
            s=routine.cached_states.get(p);error=routine.errors.get(p)
            if s is None and error is None:continue
            reserve=[(i,e) for i,e in numbered_events(s) if e.get('kind')=='reserve'] if s else []
            responses=[e for e in s['events'] if e.get('kind')=='response'] if s else []
            cycles=s['cycles'] if s else ();store=routine.stores.get(p) if s else None
            allowance=routine.routine_request_allowance(p,now) or {}
            archived=(s or {}).get('archived_usage',{})
            prior=sum(value['charged'] for value in archived.get('per_operation',{}).values())
            activity[p]={'attempts':len(reserve)+prior if s else None,'last_request_at':reserve[-1][1]['at'] if reserve else None,
                'last_http_status':responses[-1].get('status') if responses else None,
                'last_recorded_http_status':responses[-1].get('status') if responses else None,
                'last_recorded_http_at':responses[-1].get('at') if responses else None,
                'latest_request_http_status':s['responses'].get(reserve[-1][0]) if s and reserve else None,
                'server_not_before':max((e['server_not_before'] for e in responses if e.get('server_not_before')),default=None),
                'next_due':cycles[-1].get('next_due') if cycles else None,'pending_reservations':len(s['pending']) if s else None,
                'local_ceiling':allowance.get('limit'),'rolling_used':allowance.get('used'),'rolling_remaining':allowance.get('remaining')}
            try:
                configured=routine.options(p)['enabled'];decision=(routine.recovery_status(p) or {}) if s else {}
            except (TypeError,ValueError,KeyError):
                configured=None;decision={}
            if not decision and error:decision={'action':'hold','state':'integrity_review_required'}
            enabled=routine.enabled(p);active=routine.acquisition_in_progress(p)
            if p=='WA':active=decision.get('acquisition_in_progress') is True
            failure=max((v for v in configuration_failures if v['provider']==p),key=lambda v:v['at_utc'],default=None)
            if failure:
                cause=failure['causes'][0]
                failure={'operation':failure['operation'],'category':cause['category'],'reason':cause['reason'],'at_utc':failure['at_utc']}
            expired_validation=None
            if p=='VIC' and store:
                from .vic_replay import validation_status
                expired_validation=validation_status(getattr(store,'expired_validation',None))
            from .failure_evidence import public as public_failure
            request_id=reserve[-1][0] if reserve else None
            cycle=next((c for c in reversed(cycles) if request_id in c['requests']),None) if request_id is not None else None
            processing=(processing_for_request(s,request_id) if cycle and
                cycle.get('outcome') not in ('success','partial_jurisdiction_retained') else None)
            latest_failure=(public_failure(processing.get('failure_evidence',processing)) or existing_failure(processing,p)
                            if type(processing) is dict else None)
            outcome=(latest_failure or {}).get('lifecycle_outcome')
            allowed=('transport_failure','response_rejected','validation_rejected','unknown_outcome')
            activity[p]['latest_request_outcome']=(outcome if outcome in allowed else
                'success' if cycle and cycle.get('outcome')=='success' else
                'unknown_outcome' if cycle else None)
            recovery[p]={'updates_configured':configured,'acquisition_permitted':enabled and not active and decision.get('action')=='ready',
                'runtime_enabled':enabled,'in_progress':active,'action':decision.get('action'),'recovery_state':decision.get('state'),
                'recovery_mode':decision.get('mode'),'attempts_used':decision.get('attempts_used'),
                'manual_recovery':decision.get('manual_recovery'),
                'manual_recovery_eligibility':decision.get('manual_recovery_eligibility'),
                'last_recovery_authorisation_observation':decision.get('last_recovery_authorisation_observation'),
                'attempts_remaining':decision.get('attempts_remaining'),'next_operation':decision.get('next_operation'),
                'validation':vic_validation(cycles) if p=='VIC' else None,
                'local_replay':{k:store.local_replay[k] for k in ('request_id','published_observations')}
                    if p=='VIC' and store and store.local_replay else None,
                'expired_validation':expired_validation,
                'next_permitted_attempt':decision.get('next_permitted_attempt'),'next_evaluation_at':decision.get('next_evaluation_at'),
                'runtime_error':error,'configuration_failure':failure,'last_processing_failure':latest_failure,
                'last_verified_acquisition':acquisition_evidence(s,reserve[-1] if reserve else None,provider=p)}
            if p=='NT':recovery[p]['nt_batch_progress']=routine.nt_batch_progress(decision)
            if p=='WA':
                recovery[p]['operational_message']=decision.get('message')
                recovery[p]['schedule_explanation']=decision.get('schedule_explanation')
    return activity,recovery


async def snapshot(hass,viewer_id,*,profile=False):
    from .fuelcheck_consumer import DATA
    from .status_projection import async_status
    from .routine_policy import KEY as ROUTINE
    from .monitoring import KEY as MONITORS
    from .fuelcheck_view import installed_version
    from homeassistant.const import __version__ as ha_version
    cache=hass.data.get(DATA)
    projection_status='Available' if cache else 'Unavailable: no source cache is loaded.'
    try:
        domains=await async_status(hass,cache,viewer_id) if cache else {}
    except ValueError as error:
        if str(error)!='status_inputs_changed':raise
        domains={};projection_status='Temporarily unavailable while source data changes; try again shortly.'
    routine=hass.data.get(ROUTINE)
    failures=list(dict(hass.data.get(OPTION_FAILURES,{})).values())
    coordinator=hass.data.get(MONITORS)
    def measure():
        shared={};elapsed=None
        try:
            import psutil
            process=psutil.Process();cpu=process.cpu_times()
            shared={'rss_bytes':process.memory_info().rss,'cpu_seconds':cpu.user+cpu.system}
        except (ImportError,OSError):pass
        if profile and cache and hasattr(cache,'eligible_projected_rows'):
            start=time.perf_counter();cache.eligible_projected_rows(viewer_id=viewer_id);elapsed=time.perf_counter()-start
        return shared,elapsed,installed_version(),routine_facts(routine,failures)
    shared,elapsed,build,(activity,recovery)=await hass.async_add_executor_job(measure)
    timings=dict(hass.data.get('_fpa_measured_timings',{}))
    if coordinator:timings['monitor_evaluation']=coordinator.last_evaluation_seconds
    result=project(domains,versions={'fpa':build,'ha_core':ha_version,'python':platform.python_version(),'ha_os':None},
        timings=timings,worker_timings=hass.data.get(WORKER_TIMINGS),activity=activity,recovery=recovery,shared_process=shared,profile=elapsed,
        monitor={'identity_registry':coordinator.identity_registry.summary() if getattr(coordinator,'identity_registry',None) else None,'storage':coordinator.storage_state,'monitors':len(coordinator.config['monitors']),
                 'favourites':len(coordinator.config['favourites'])} if coordinator else {})
    result['health_performance']['source_status_projection']=projection_status
    if hass.data.get('_fpa_issue_diagnostic_status')=='preferences_require_review':
        result['health_performance']['issue_preferences_status']='Saved issue preferences require review. Existing provider operations continue.'
    return result

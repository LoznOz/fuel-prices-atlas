"""Allowlisted native diagnostic projection; read-only, no transport methods."""
from datetime import UTC,datetime
from .fuelcheck_consumer import DATA
from .fuelcheck_runtime import HOST,DisabledSession,provider
from .provider_runtime import HOST as PROVIDER_HOST
from .managed_profiles import SOURCE_POLICIES,SOURCE_DOMAINS
from .status_projection import async_status
from .startup import OPTION_FAILURES,startup_timings


def durable_family(host):
    ledger=host.store.ledger()
    clone=provider.FullScheduler(DisabledSession(),intervals=host.scheduler.intervals)
    unresolved=host.store.restore(clone)
    lock=getattr(host.scheduler.session,'_lock',None)
    pending=bool(lock is not None and lock.locked())
    return {**ledger.summary(),'journal_status':'pending' if unresolved and pending else 'unresolved' if unresolved else 'verified',
        'requires_review':unresolved and not pending or host.requires_review,'government_remaining_known':False,
        'remaining_scope':'local_authorised_allowance_only'},clone


def durable_independent(host):
    result={}
    for code in host.options:
        scope={'storage_scope':'independent_provider_original_finite_grant',
            'routine_storage_reported_separately':True}
        store=getattr(host,'stores',{}).get(code)
        if store is None:
            state=host.states.get(code,{})
            result[code]={**scope,'status':state.get('status','not_configured'),
                'journal_status':'not_installed','requires_review':bool(state.get('requires_review')),
                'attempts':None if state.get('requires_review') else 0,'counts':{},'observations':0}
            continue
        try:
            state=store.restore()
        except Exception as error:
            from .fuelcheck_storage import StorageError
            busy=isinstance(error,BlockingIOError) or (isinstance(error,StorageError) and error.args==('private_store_busy',))
            result[code]={**scope,'status':'storage_busy' if busy else 'storage_unavailable',
                'journal_status':'not_checked_busy' if busy else 'unreadable',
                'requires_review':True,'attempts':None,'counts':{},'observations':0,
                'government_remaining_known':False}
            continue
        try:
            g=store.grant
            client=host.clients.get(code);pending=bool(client and client.lock.locked())
            result[code]={**scope,'status':state['status'],'requires_review':state['requires_review'],
                'attempts':state['attempts'],'counts':dict(state['counts']),
                'authorized_remaining':g.total-state['attempts'],
                'remaining_by_operation':{op:n-state['counts'].get(op,0) for op,n in g.limits.items()},
                'journal_status':'pending' if state['requires_review'] and pending else 'unresolved' if state['requires_review'] else 'verified',
                'source_evidence_present':any(d.envelope.operation=='prices' for d in state['documents']),
                'original_acquisitions':{d.envelope.operation:{'started_utc':d.envelope.started.isoformat() if d.envelope.started else None,
                    'finished_utc':d.envelope.finished.isoformat() if d.envelope.finished else None,'evidence':d.envelope.evidence} for d in state['documents']},
                'observations':len(host.snapshots[code].rows) if code in host.snapshots else 0,
                'government_remaining_known':False,'remaining_scope':'local_authorised_allowance_only'}
        except Exception:
            result[code]={**scope,'status':'diagnostic_projection_unavailable','journal_status':'readable',
                'requires_review':True,'attempts':None,'counts':{},'observations':0,
                'government_remaining_known':False}
    return result


async def async_get_config_entry_diagnostics(hass,entry):
    host=hass.data.get(HOST);cache=hass.data.get(DATA);providers=hass.data.get(PROVIDER_HOST)
    from .local_installation import KEY
    installation=hass.data.get(KEY)
    accounting=None;family_datasets={}
    if host is not None:
        try:
            accounting,clone=await hass.async_add_executor_job(durable_family,host)
            family_datasets=clone.datasets
            from .routine_policy import KEY as ROUTINE_KEY
            current=hass.data.get(ROUTINE_KEY)
            if current is not None:family_datasets={**family_datasets,**current.datasets}
        except Exception:
            accounting={'journal_status':'unreadable','requires_review':True,'attempts':None,'government_remaining_known':False}
    independent=await hass.async_add_executor_job(durable_independent,providers) if providers else {}
    operational={}
    if installation is not None:
        for code in installation.options:
            try:
                v=installation.status(code)
                operational[code]={k:v[k] for k in ('credentials_configured','credentials_validated','credential_status',
                    'acquisition_enabled','requires_review','remaining_scope','compliance_status') if k in v}
            except Exception:operational[code]={'requires_review':True,'status':'unavailable'}
    projection_status='Available' if cache is not None else 'Unavailable: no source cache is loaded.'
    try:
        statuses=await async_status(hass,cache) if cache is not None else {}
    except ValueError as error:
        if str(error)!='status_inputs_changed':raise
        statuses={};projection_status='Temporarily unavailable while source data changes; try again shortly.'
    domains={}
    for code,policy in SOURCE_POLICIES.items():
        domain=SOURCE_DOMAINS[code];state=statuses.get(domain,{})
        d=family_datasets.get(domain);a=d.acquisition if d is not None else None
        domains[code]={'source_policy':policy,'source_domain':domain,'coverage_complete':False,
            **{k:state[k] for k in ('cache_state','fetch_status','age_seconds','acquisition_finished_at','requires_review',
                'by_fuel','rejections','rejected','profile','not_selected','rejected_stations','geographical_station_counts',
                'publication_delay_hours','publication_model','acquisition_freshness','source_price_changed_at_min','source_price_changed_at_max','dataset_published_at','last_processing_diagnostic','bootstrap_progress','source_timezone','source_timezone_interpretation','validated_provisional','source_prices','stations','verified_canonical_prices') if k in state}}
        if a is not None:
            domains[code].update(source_domain_observations=len(d.observations),acquisition_evidence=a.evidence,
                original_acquisition_started_at=a.started_at.isoformat() if a.started_at else None,
                original_acquisition_finished_at=a.finished_at.isoformat() if a.finished_at else None,
                source_event_timezone=state.get('source_timezone','unknown'),
                source_event_meaning='unknown; inferred timezone does not establish price-effective time')
            if code==domain:domains[code]['observations']=len(d.observations)
            else:domains[code].update(classified_station_count=state.get('geographical_station_counts',{}).get(code),coverage_basis='geographic classification within source domain; completeness unproven')
        elif domain not in independent:
            domains[code].update(observations=0,acquisition_evidence='missing',original_acquisition_finished_at=None)
    for code in ('NSW','TAS'):
        if code in operational and code in statuses:
            for key in ('acquisition_enabled','requires_review','credentials_validated','credential_status','validation_evidence','fetch_status','legacy_acquisition_enabled'):
                if key in statuses[code]:operational[code][key]=statuses[code][key]
    from .data import runtime
    from .flow_presentation import provider_label
    definition=runtime(hass).definition(entry.data.get('service'))
    from .routine_policy import KEY as ROUTINE
    routine=hass.data.get(ROUTINE)
    routine_status=await hass.async_add_executor_job(routine.diagnostics) if routine is not None else {}
    # Local installation status and the newer routine connector are separate
    # paths. Label their fields instead of implying one path describes both.
    for code,value in operational.items():
        if code not in ('NSW','TAS'):
            value['acquisition_enabled_scope']='legacy_local_installation_only'
            value['credential_validation_scope']='legacy_local_installation_only'
        current=routine_status.get('NSW' if code in ('ACT','TAS') else code)
        if current is not None:
            value['routine_updates_configured']=current.get('enabled')
            value['routine_credentials_validated_in_process']=current.get('credentials_validated_in_process')
    return {'routine_updates':routine_status,'startup_performance':startup_timings(hass),
        'provider_configuration_failures':list(dict(hass.data.get(OPTION_FAILURES,{})).values()),
        'entry_kind':entry.data.get('kind'),'service':entry.data.get('service'),
        'provider':provider_label(definition,getattr(entry,'options',{}).get('regions',())) if definition else None,
        'credentials':'**REDACTED**','oauth_tokens':'runtime_only','account_identity':'**REDACTED**',
        'client_search_context':'excluded','acquisition_enabled':any(v.get('enabled',False) for v in routine_status.values()) or (any(v.get('acquisition_enabled',False) for v in operational.values()) if installation else bool(host and host.authorization) or any(v.get('acquisition_enabled',False) for v in getattr(providers,'options',{}).values())),
        'operational':operational,'accounting':accounting,'independent_providers':independent,'domains':domains,
        'source_status_projection':projection_status,
        'status_scopes':{'routine_updates':'Routine acquisition and recovery; configured does not mean a request is currently permitted.',
            'independent_providers':'Original finite-grant storage and state only; routine storage is reported separately.',
            'operational':'Connection configuration and legacy local-installation status; see field scopes and routine_updates for routine operation.'},
        'government_account_remaining':'unknown; local journals are not government account telemetry',
        'diagnostics_provider_requests':0}

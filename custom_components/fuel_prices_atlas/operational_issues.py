"""Correlated actionable issues from existing status, with no acquisition work."""
import asyncio
import logging
from datetime import UTC, datetime, timedelta
from homeassistant.helpers.storage import Store

KEY = '_fpa_operational_issues_v1'
_LOGGER=logging.getLogger(__name__)
HOLD_TEXT = {
    'authentication_failure': ('Provider access needs review', 'The provider rejected the configured access.', 'Review the connection credentials and provider access conditions.'),
    'uncertain_request': ('An interrupted update needs review', 'An update stopped without a confirmed result. Its request is still counted.', 'Open Update management to review the saved evidence before resuming updates.'),
    'clock_untrusted': ('Recorded time needs review', 'Recorded acquisition times conflict with the current clock.', 'Check Home Assistant time and retained evidence before resuming updates.'),
    'consent_expired': ('Acquisition authority expired', 'The local acquisition authorisation has ended.', 'Review the source conditions and obtain the applicable bounded authorisation before resuming.'),
    'repeated_validation_failure': ('Repeated response validation failure', 'The retained response failed the same validation repeatedly.', 'Review response validation and the supported recovery action.'),
    'deterministic_validation_review': ('Response validation needs review', 'A retained response failed validation and needs investigation.', 'Review validation evidence before authorising recovery.'),
    'processing_review_required': ('Response processing needs review', 'Response processing stopped before usable prices were published.', 'Review the retained stage evidence and recovery guidance.'),
    'integrity_review_required': ('Stored evidence needs review', 'FPA cannot verify stored accounting or publication evidence.', 'Preserve diagnostics and restore or review the affected store before resuming.'),
    'retry_limit_reached': ('Automatic recovery stopped', 'FPA has used the available automatic recovery attempts. This is separate from the provider account quota.', 'Download the issue report and request support before changing settings or authorising another attempt.'),
    'credential_review_required': ('Provider access needs review', 'The provider rejected the configured access.', 'Review the connection credentials and provider access conditions.'),
}

ISSUE_STATES = (*HOLD_TEXT, 'acquisition_review', 'expired_prices')

MANUAL_OUTCOME = {
    'transport_failure':'The last authorised attempt failed during transport or response handling.',
    'http_failure':'The last authorised attempt received an unsuccessful provider response.',
    'rate_limited':'The provider rate-limited the last authorised attempt.',
    'authentication_failure':'The provider rejected access during the last authorised attempt.',
    'failed_validation':'The last authorised response did not pass validation.',
    'failed_publication':'The last authorised attempt did not publish accepted prices.',
    'internal_processing_failure':'The last authorised attempt encountered a processing failure.',
    'reference_staged':'The last authorised attempt updated reference data, but did not restore prices.',
    'unknown_outcome':'The last authorised attempt was interrupted and its outcome is not established.',
}


def _connection_scope(provider):
    """Use the connector's declared regions and existing accounting owner."""
    from .managed_profiles import ACCOUNT_FOR_SERVICE, DEFINITIONS
    for definition in DEFINITIONS:
        account=ACCOUNT_FOR_SERVICE.get(definition.service)
        if account is not None and (provider==account or provider in definition.regions):
            return account,tuple(dict.fromkeys((account,*definition.regions)))
    return provider,(provider,)


def connection(provider):
    """One notification owner per declared provider connection."""
    return _connection_scope(provider)[0]


def classify(provider, details, enabled=True):
    provider=connection(provider)
    if provider=='Station':
        if not details.get('actionable_issues'):return None
        return dict(id='Station:association_review',provider='Station',severity='warning',
                    title='Saved station association needs review',cause='A saved station cannot be linked confidently to the current source record.',
                    impact='Your favourites and recorded history are retained. Unaffected station associations continue to work.',
                    automatic_recovery=False,remedy='Review the station association under Favourites before linking it to another station.',
                    target='station_associations',evidence='Accepted station continuity and saved consumer associations')
    recovery = details.get('recovery') or {}
    state = recovery.get('state')
    manual=recovery.get('manual_recovery') or {}
    disabled=(not enabled or details.get('automatic_updates_configured') is False or state=='operator_disabled')
    if disabled and manual.get('state') not in ('authorised','reserved'):return None
    if disabled and manual.get('state')=='authorised':
        manual={**manual,'scheduler_action':'hold','restriction':'Updates or the provider are off. Enable them before the authorised attempt can proceed.'}
    if details.get('credential_status') in ('invalid_auth', 'rejected') or details.get('fetch_status') == 'invalid_auth':
        state = 'credential_review_required'
    # A reservation is pending throughout an ordinary transaction. Only the
    # active runtime owner can identify that work as progressing; stale refresh
    # labels, cache availability and elapsed time confer no such authority.
    if manual.get('state')=='authorised' or manual.get('state')=='reserved' and details.get('acquisition_in_progress') is True:
        waiting=manual.get('state')=='authorised'
        blocked=waiting and manual.get('scheduler_action') not in (None,'ready','wait','reevaluate')
        return dict(id=provider+':retry_limit_reached',provider=provider,severity='warning',
            title='Recovery authorised' if waiting else 'Recovery in progress',
            cause=('One reviewed attempt is blocked by another restriction.' if blocked else 'One reviewed attempt is waiting for its permitted time.' if waiting else 'The reviewed attempt is in progress.'),
            impact=('Saved prices remain unavailable until a valid update is published. Other eligible sources continue to work.'
                if details.get('cache_state') in ('expired','expired_acquisition','missing') else
                'Existing prices remain subject to their usual eligibility and expiry rules.'),
            automatic_recovery=False,remedy=(manual.get('restriction') if blocked and manual.get('restriction') else 'Wait for the recorded outcome; the issue remains open until recovery succeeds.'),
            target='update_management',evidence='Recorded recovery authorisation and scheduler state',manual_recovery_pending=True,
            next_permitted_attempt=manual.get('next_permitted_attempt') if waiting else None)
    if manual.get('state')=='reserved' and details.get('acquisition_in_progress') is not True:
        state='uncertain_request'
    if state=='uncertain_request' and details.get('acquisition_in_progress') is True:
        return None
    if state in HOLD_TEXT:
        title, cause, remedy = HOLD_TEXT[state]
        if state=='retry_limit_reached':
            eligibility=recovery.get('manual_recovery_eligibility') or {}
            if eligibility.get('eligible') is True:
                remedy='Review the recovery action to authorise one further attempt. All charges and provider restrictions remain in force.'
            elif eligibility.get('reason'):
                remedy=eligibility['reason']
        if manual.get('state')=='completed':
            cause=(('The last authorised attempt published some data, but required prices remain unavailable.' if manual.get('outcome')=='published' else
                MANUAL_OUTCOME.get(manual.get('outcome'),'The last authorised attempt did not establish restored prices.'))+' All previous requests remain counted.')
            status=manual.get('http_status')
            if type(status) is int and 100<=status<=599:cause+=' Its recorded HTTP status was '+str(status)+'.'
        severity = 'warning' if state=='consent_expired' else 'error'
    elif recovery.get('operator_intervention_required') is True:
        state = 'acquisition_review'
        title, cause, remedy = ('Updates need review', 'Automatic acquisition is paused and requires intervention.',
                                'Open Update management and review the recorded reason before resuming.')
        severity = 'warning'
    elif details.get('cache_state') in ('expired', 'expired_acquisition') and recovery.get('action') not in ('ready', 'wait'):
        state = 'expired_prices'
        title, cause, remedy = ('Saved prices expired', 'Previously accepted prices have reached their display deadline.',
                                'Review Update management for the next permitted acquisition or required action.')
        severity = 'warning'
    else:
        return None
    impact=('Saved prices from this source have expired and are excluded from current results.'
            if details.get('cache_state') in ('expired','expired_acquisition') else
            'This source may have fewer eligible prices; saved prices remain subject to their expiry rules.')
    return dict(id=provider + ':' + state, provider=provider, severity=severity, title=title,
                cause=cause, impact=impact+' Other eligible sources continue to work.',
                automatic_recovery=False, remedy=remedy, target='update_management',
                evidence='Existing provider status and retained recovery accounting',
                manual_recovery_available=(recovery.get('manual_recovery_eligibility') or {}).get('eligible'),
                manual_validation_review_available=(recovery.get('manual_recovery_eligibility') or {}).get('validation_review_available',False),
                manual_authentication_review_available=(recovery.get('manual_recovery_eligibility') or {}).get('authentication_review_available',False),
                manual_combined_review_available=(recovery.get('manual_recovery_eligibility') or {}).get('combined_review_available',False),
                manual_review_categories=(recovery.get('manual_recovery_eligibility') or {}).get('review_categories',[]))


class Issues:
    def __init__(self, hass):
        self.hass=hass
        self.store=Store(hass,1,'fuel_prices_atlas.issues_v1',private=True,atomic_writes=True)
        self.outcome_store=Store(hass,1,'fuel_prices_atlas.recovery_outcomes_v1',private=True,atomic_writes=True)
        self.lock=asyncio.Lock()
        self.loaded=False
        self.preferences={'notifications':True,'reminder_minutes':0}
        self.decisions={}
        self.recovery_outcomes={}
        self.outcome_available=True
        self.outcome_write_failed=False
        self.active={}
        self.notified={}
        self.notified_content={}
        self.cleaned=set()
        self.reminder_timers={}
        self.issue_current={}

    def _cancel_reminder(self,key):
        scheduled=self.reminder_timers.pop(key,None)
        if scheduled is not None:
            try:scheduled[1]()
            except Exception:_LOGGER.warning('FPA issue reminder could not be cancelled')

    def _schedule_reminder(self,key):
        self._cancel_reminder(key)
        decision=self.decisions.get(key,{})
        until=decision.get('until')
        if key not in self.active or decision.get('action')!='remind' or until is None:return
        deadline=datetime.fromisoformat(until)
        if deadline<=datetime.now(UTC):return
        from homeassistant.helpers.event import async_track_point_in_utc_time
        token=object()
        async def fire(_):
            async with self.lock:
                scheduled=self.reminder_timers.get(key)
                if scheduled is None or scheduled[0] is not token:return
                self.reminder_timers.pop(key,None)
                current=self.issue_current.get(key)
                try:
                    if current is not None and not current():return
                except Exception:
                    _LOGGER.warning('FPA issue reminder owner could not be checked')
                    return
                issue=self.active.get(key)
                decision=self.decisions.get(key,{})
                if issue is not None and decision.get('action')=='remind' and decision.get('until')==until:
                    try:self.notify(issue)
                    except Exception:_LOGGER.warning('FPA issue reminder could not be displayed')
        try:cancel=async_track_point_in_utc_time(self.hass,fire,deadline)
        except Exception:
            _LOGGER.warning('FPA issue reminder could not be scheduled')
            return
        self.reminder_timers[key]=(token,cancel)

    async def load(self):
        if self.loaded:return
        async with self.lock:
            if self.loaded:return
            raw=await self.store.async_load()
            if raw is not None:
                if (type(raw) is not dict or set(raw)!={'preferences','decisions'} or
                        type(raw['decisions']) is not dict):
                    raise ValueError('issue_preferences_require_review')
                self.validate_preferences(raw['preferences'])
                for key,value in raw['decisions'].items():
                    if (type(key) is not str or type(value) is not dict or
                            set(value)!={'action','until'} or value['action'] not in ('acknowledge','dismiss','remind')):
                        raise ValueError('issue_preferences_require_review')
                    if value['until'] is not None:
                        until=datetime.fromisoformat(value['until'])
                        if until.tzinfo is None:raise ValueError('issue_preferences_require_review')
                self.preferences=raw['preferences'];self.decisions=raw['decisions']
            try:
                outcomes=await self.outcome_store.async_load() or {}
                if (type(outcomes) is not dict or any(type(k) is not str or type(v) is not dict or
                    set(v)!={'authorisation_id','episode','notified'} or type(v['authorisation_id']) is not int or
                    (v['episode'] is not None and type(v['episode']) is not str) or
                    type(v['notified']) is not bool for k,v in outcomes.items())):
                    raise ValueError('recovery_outcomes_require_review')
                self.recovery_outcomes=outcomes
            except Exception:
                # A diagnostic store must not disable issue or provider operation.
                self.outcome_available=False
                self.recovery_outcomes={}
                _LOGGER.warning('Recovery outcome notification history could not be read; it was preserved for review')
            self.loaded=True

    @staticmethod
    def validate_preferences(value):
        if (type(value) is not dict or set(value)!={'notifications','reminder_minutes'} or
                type(value['notifications']) is not bool or type(value['reminder_minutes']) is not int or
                value['reminder_minutes'] not in (0,60,1440)):
            raise ValueError('invalid_issue_preferences')

    async def update(self, provider, details, enabled=True, current=None):
        await self.load()
        async with self.lock:
            if current is not None and not current():return
            await self._update(provider,details,enabled,current)

    async def _update(self, provider, details, enabled, current):
        provider,aliases=_connection_scope(provider)
        await self._recovery_outcome(provider,details,current)
        issue=classify(provider,details,enabled)
        old=[key for key,item in self.active.items() if item['provider'] in aliases]
        resolved=[]
        for key in old:
            if issue is None or key!=issue['id']:
                resolved.append(key)
        # Resolve retained decisions at restart too, so a later fault is a new episode.
        resolved.extend(key for key in self.decisions if key.split(':',1)[0] in aliases and
                        (issue is None or key!=issue['id']))
        # A newly loaded manager has no in-memory active/notified history. Clear
        # only our finite known IDs, including the former regional aliases.
        if provider not in self.cleaned:
            states=('association_review',) if provider=='Station' else ISSUE_STATES
            resolved.extend(alias+':'+state for alias in aliases for state in states
                            if issue is None or alias+':'+state!=issue['id'])
        resolved=list(dict.fromkeys(resolved))
        if resolved:
            decisions={key:value for key,value in self.decisions.items() if key not in resolved}
            if issue and issue['id'] not in decisions:
                prior=next((self.decisions[alias+':'+issue['id'].split(':',1)[1]] for alias in aliases
                            if alias+':'+issue['id'].split(':',1)[1] in self.decisions),None)
                if prior is not None:decisions[issue['id']]=prior
            if decisions!=self.decisions:
                packet=dict(preferences=self.preferences,decisions=decisions)
                await self.store.async_save(packet)
                if await self.store.async_load()!=packet:raise ValueError('issue_preferences_commit_unconfirmed')
                self.decisions=decisions
            if current is not None and not current():return
            from homeassistant.components import persistent_notification
            for key in resolved:
                self.active.pop(key,None);self.notified.pop(key,None);self.notified_content.pop(key,None)
                self._cancel_reminder(key);self.issue_current.pop(key,None)
                persistent_notification.async_dismiss(self.hass,'fpa_issue_'+key)
            self.cleaned.add(provider)
        if issue:
            if current is not None and not current():return
            from .data import runtime
            from .managed_profiles import ACCOUNT_FOR_SERVICE
            definition=next((d for d in runtime(self.hass).definitions
                if ACCOUNT_FOR_SERVICE.get(d.service)==provider),None)
            if definition is not None:
                view=definition.presentation
                issue['service']=(view.options_title or view.provider_title) if view else definition.title
            self.active[issue['id']]=issue
            self.issue_current[issue['id']]=current
            self._schedule_reminder(issue['id'])
            self.notify(issue)

    async def _recovery_outcome(self,provider,details,current):
        """Remember manual recovery and notify once when its outcome is known."""
        if not self.outcome_available:return
        manual=(details.get('recovery') or {}).get('manual_recovery') or {}
        grant=manual.get('authorisation_id');state=manual.get('state');episode=manual.get('episode')
        if type(grant) is not int or (episode is not None and type(episode) is not str) or state not in ('authorised','reserved','completed','superseded'):
            return
        previous=self.recovery_outcomes.get(provider)
        same=bool(previous and previous['authorisation_id']==grant and previous['episode']==episode)
        pending=state in ('authorised','reserved')
        if pending:
            if same:return
            replacement={'authorisation_id':grant,'episode':episode,'notified':False}
        else:
            if same and previous['notified']:return
            if current is not None and not current():return
            if self.preferences['notifications']:
                from homeassistant.components import persistent_notification
                outcome=manual.get('outcome')
                if outcome=='published' and (details.get('recovery') or {}).get('price_state')=='valid_current':
                    message='The last authorised recovery published eligible prices.'
                elif state=='superseded' and (details.get('recovery') or {}).get('price_state')=='valid_current':
                    message='Eligible prices were restored before the authorised attempt was needed.'
                else:
                    message=MANUAL_OUTCOME.get(outcome,'The authorised attempt finished, but restored prices have not been confirmed.')
                try:
                    persistent_notification.async_create(self.hass,message+' Review FPA issues for details.',
                        title='FPA '+provider+' — recovery outcome',notification_id='fpa_recovery_outcome_'+provider)
                except Exception:
                    return  # Retry on a later status update without affecting acquisition.
            replacement={'authorisation_id':grant,'episode':episode,'notified':True}
        outcomes={**self.recovery_outcomes,provider:replacement}
        try:
            await self.outcome_store.async_save(outcomes)
            if await self.outcome_store.async_load()!=outcomes:raise ValueError('issue_outcome_commit_unconfirmed')
            self.outcome_write_failed=False
            if current is None or current():self.recovery_outcomes=outcomes
        except Exception:
            self.outcome_write_failed=True
            _LOGGER.warning('Recovery outcome notification history could not be saved')

    def notify(self, issue):
        from homeassistant.components import persistent_notification
        key=issue['id'];decision=self.decisions.get(key,{})
        if not self.preferences['notifications']:
            persistent_notification.async_dismiss(self.hass,'fpa_issue_'+key)
            return
        now=datetime.now(UTC)
        until=decision.get('until')
        if until is not None and now<datetime.fromisoformat(until):
            persistent_notification.async_dismiss(self.hass,'fpa_issue_'+key)
            return
        if decision.get('action') in ('acknowledge','dismiss') and until is None:
            persistent_notification.async_dismiss(self.hass,'fpa_issue_'+key)
            return
        reminder=self.preferences['reminder_minutes']
        last=self.notified.get(key)
        # An explicit reminder is independent of the recurring preference.
        # Once its deadline is reached it must notify once even when the user
        # chose "Only new faults" or changed the recurring interval meanwhile.
        explicit_due=(decision.get('action')=='remind' and until is not None
                      and (last is None or last<datetime.fromisoformat(until)))
        content=issue['cause']+' '+issue['impact']+' '+issue['remedy']
        content+=' [Review FPA issues](/fuel-prices-atlas?fpa_issue='+key+')'
        if not explicit_due and last is not None and self.notified_content.get(key)==content and (not reminder or now<last+timedelta(minutes=reminder)):return
        persistent_notification.async_create(self.hass,content,title='FPA '+issue.get('service',issue['provider'])+' — '+issue['title'],notification_id='fpa_issue_'+key)
        self.notified[key]=now
        self.notified_content[key]=content

    def public(self):
        return dict(issues=[{**item,'acknowledged':self.decisions.get(key,{}).get('action')=='acknowledge',
                            'dismissed':self.decisions.get(key,{}).get('action')=='dismiss',
                            'remind_at':self.decisions.get(key,{}).get('until')} for key,item in sorted(self.active.items())],
                    preferences=dict(self.preferences),recovery_outcomes_available=self.outcome_available and not self.outcome_write_failed)

    async def action(self,payload):
        await self.load()
        async with self.lock:
            preferences=dict(self.preferences);decisions=dict(self.decisions)
            if set(payload)=={'preferences'}:
                self.validate_preferences(payload['preferences']);preferences=dict(payload['preferences'])
            elif set(payload)=={'id','action'} and payload['id'] in self.active and payload['action'] in ('acknowledge','dismiss','remind','review'):
                action=payload['action']
                if action=='review':decisions.pop(payload['id'],None)
                else:
                    minutes=preferences['reminder_minutes'] or 60
                    decisions[payload['id']]=dict(action=action,until=(datetime.now(UTC)+timedelta(minutes=minutes)).isoformat() if action=='remind' else None)
            else:raise ValueError('invalid_issue_action')
            # No publication of acknowledgement until atomic persistence succeeds.
            packet=dict(preferences=preferences,decisions=decisions)
            await self.store.async_save(packet)
            if await self.store.async_load()!=packet:raise ValueError('issue_preferences_commit_unconfirmed')
            self.preferences,self.decisions=preferences,decisions
            from homeassistant.components import persistent_notification
            for key in self.active:
                persistent_notification.async_dismiss(self.hass,'fpa_issue_'+key)
                self._schedule_reminder(key)
                decision=self.decisions.get(key,{})
                if (decision.get('action')=='remind' and decision.get('until') is not None
                        and datetime.fromisoformat(decision['until'])<=datetime.now(UTC)):
                    current=self.issue_current.get(key)
                    try:
                        if current is None or current():self.notify(self.active[key])
                    except Exception:
                        _LOGGER.warning('FPA issue reminder could not be displayed')
            return self.public()


def manager(hass):
    if KEY not in hass.data:hass.data[KEY]=Issues(hass)
    return hass.data[KEY]

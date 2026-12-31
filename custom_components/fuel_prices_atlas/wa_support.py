"""Managed FuelWatch setup for offline development and retained prices."""
from .startup_observer import observed, phase, note, lock_wait, run_executor
import asyncio
from datetime import UTC, datetime
from hashlib import sha256
import re
from uuid import uuid4
from homeassistant.helpers.storage import Store
from .const import DOMAIN
from .provider_options import receipt_store, write_receipt

WA_ENABLE_OPTION='wa_explicit_activation_v1'
SERVICE='wa_fuelwatch'
REVIEW_KEY='_fpa_wa_use_review'
REVIEW_REVISION=1
SOURCE_NAME='FuelWatch, Government of Western Australia'
SOURCE_URL='https://www.fuelwatch.wa.gov.au/'
TERMS_URL='https://www.wa.gov.au/organisation/department-of-local-government-industry-regulation-and-safety/lgirs-terms-and-conditions-of-use'
PERSONAL_USE='You may only use WA FuelWatch for personal, non-commercial purposes in your own Home Assistant installation.'
ATTRIBUTION='You agree to acknowledge data sourced from FuelWatch, Government of Western Australia and to keep the source link with the data - as FPA does.'
PERMISSION_GAP=(
    'FuelWatch supports infrequent, attributed personal use of its RSS feed. '
    'Use FuelWatch data only in your own Home Assistant installation for non-commercial purposes. '
    'Enable updates only after authorising live FuelWatch requests for this installation. '
    'Source: FuelWatch, Government of Western Australia.'
)


def source_information(notices):
    return {
        'source': SOURCE_NAME, 'licence_url': SOURCE_URL, 'link_label': 'FuelWatch source',
        'status': 'fuelwatch_live_use_pending',
        'notices': [{'id': sha256(notice.encode()).hexdigest(), 'text': notice} for notice in notices],
        'freshness': 'Published daily periods start at 6 am AWST. Live pump price & availability are not confirmed.',
    }


def operational_status(host, state):
    """Read loaded WA facts for presentation; never plan, reconcile or acquire.

    A recorded retry deadline is only a lower bound for one selector. It is not
    the next daily publication/download time, so no next update is invented.
    """
    engine = host.wa_engine
    active = bool(host.running and engine is not None and not engine.closed
                  and engine.client is not None and engine.lock.locked())
    raw = engine.status if engine is not None else None
    configured = host.options('WA')['enabled']
    cache = state.get('cache') is not None
    fetch = 'acquired' if cache else 'not_fetched'
    reason, action, review = 'scheduled', 'wait', False
    explanation = 'FuelWatch daily selections are saved; FPA checks for the next eligible selection.' if cache else 'FPA is waiting for an eligible daily selection.'
    if host.errors.get('WA'):
        fetch, reason, action, review = 'unavailable', 'integrity_review_required', 'hold', True
        explanation = 'FuelWatch storage or configuration needs review before another update.'
    elif state.get('pending') and not active:
        fetch, reason, action, review = 'acquisition_failed', 'uncertain_request', 'hold', True
        explanation = 'A FuelWatch request stopped without a confirmed outcome. Its charge is retained.'
    elif state.get('hold') or raw in ('storage_review', 'storage_or_admission_review', 'admission_or_transport_review', 'conflicting_selection'):
        fetch, reason, action, review = 'acquisition_failed', 'integrity_review_required', 'hold', True
        explanation = 'FuelWatch acquisition or saved evidence needs review before another update.'
    elif active:
        fetch, reason = 'updating', 'acquisition_in_progress'
        explanation = 'A FuelWatch update is in progress.'
    elif not configured or raw in ('off', 'acquisition_disabled'):
        fetch, reason, action = 'acquisition_disabled', 'operator_disabled', 'none'
        explanation = 'FuelWatch automatic updates are not active.'
    elif raw == 'clock_review':
        fetch, reason, action, review = 'acquisition_failed', 'clock_untrusted', 'hold', True
        explanation = 'Recorded FuelWatch request times conflict with the clock.'
    elif raw == 'local_allowance_exhausted':
        reason, action, review = 'budget_constrained', 'hold', True
        explanation = 'The local FuelWatch request allowance cannot cover another update.'
    elif raw == 'uncertain_dispatch':
        fetch, reason, action, review = 'acquisition_failed', 'uncertain_request', 'hold', True
        explanation = 'A FuelWatch request stopped without a confirmed outcome. Its charge is retained.'
    elif raw == 'retryable_transport':
        fetch = 'acquisition_failed'
        explanation = 'The latest FuelWatch download was interrupted. The request remains counted; FPA will check again within the existing restrictions.'
    elif raw in ('retryable_http', 'empty_selection'):
        fetch = 'acquisition_failed'
        explanation = 'The latest FuelWatch selection did not supply usable prices. FPA will recheck within the existing restrictions.'
    elif raw in (None, 'enabled', 'due'):
        reason = 'not_started'
        explanation = 'FPA is checking the FuelWatch daily update schedule.'
    elif raw not in ('success', 'awaiting_publication_or_cache_eligible', 'polling_spacing', 'server_cooldown'):
        fetch, reason, action, review = 'unavailable', 'integrity_review_required', 'hold', True
        explanation = 'FuelWatch reported an unrecognised acquisition state; review diagnostics.'
    return {'fetch_status': fetch, 'state': reason, 'action': action,
            'acquisition_in_progress': active, 'operator_intervention_required': review,
            'next_permitted_attempt': None, 'next_evaluation_at': None,
            'next_operation': None, 'mode': 'normal', 'message': explanation,
            'schedule_explanation': 'The next download time depends on daily publication, cached selections and request restrictions; no exact time is established.'}


def _bound_receipt(value, entry):
    if type(value) is not dict or set(value) != {
        'revision', 'account_id', 'connection_id', 'owner_id', 'confirmed_at',
    }:
        return False
    if (type(value['revision']) is not int or value['revision'] != REVIEW_REVISION
        or value['account_id'] != entry.data.get('account_id')
        or value['connection_id'] != entry.data.get('connection_id')
        or not isinstance(value['owner_id'], str)
        or re.fullmatch('[0-9a-f]{32}', value['owner_id']) is None):
        return False
    try:
        confirmed = datetime.fromisoformat(value['confirmed_at'])
        return confirmed.utcoffset() is not None and confirmed <= datetime.now(UTC)
    except (TypeError, ValueError):
        return False


def review_status(hass):
    reviews = hass.data.get(REVIEW_KEY, {}).copy()
    if len(reviews) != 1:
        return 'review_unavailable' if reviews else 'confirmation_required'
    return next(iter(reviews.values()))['status']


async def attach_entry(hass, entry):
    """Keep the durable review separate from grants and HA's batched options."""
    from .startup import report_options

    try:
        receipt = await receipt_store(hass, entry).async_load()
        owner = await hass.auth.async_get_owner()
        if receipt is None:
            status = 'confirmation_required'
        elif not _bound_receipt(receipt, entry):
            status = 'review_unavailable'
        elif owner is None or not owner.is_active or receipt['owner_id'] != owner.id:
            status = 'owner_review_required'
        else:
            status = 'personal_use_confirmed'
    except Exception as error:
        report_options(hass, 'WA', 'fuelwatch_review_restore', error)
        status = 'review_unavailable'
    state = {'status': status}
    reviews = hass.data.setdefault(REVIEW_KEY, {})
    reviews[entry.entry_id] = state

    def unload():
        if reviews.get(entry.entry_id) is state:
            reviews.pop(entry.entry_id)

    entry.async_on_unload(unload)


async def confirm_initial_use(hass, entry, owner_id):
    """Persist the same bound receipt as the ordinary FuelWatch review."""
    from .provider_options import LOCK

    async with hass.data.setdefault(LOCK, asyncio.Lock()):
        reviews = hass.data.get(REVIEW_KEY, {})
        state = reviews.get(entry.entry_id)
        if (len(reviews) != 1 or state is None or state['status'] != 'confirmation_required'
                or entry.data.get('service') != SERVICE):
            raise ValueError('fuelwatch_connection_changed')
        owner = await hass.auth.async_get_owner()
        if owner is None or not owner.is_active or owner.id != owner_id:
            raise ValueError('provider_owner_changed')
        await write_receipt(hass, entry, {
            'revision': REVIEW_REVISION, 'account_id': entry.data['account_id'],
            'connection_id': entry.data['connection_id'], 'owner_id': owner_id,
            'confirmed_at': datetime.now(UTC).isoformat(),
        })
        owner = await hass.auth.async_get_owner()
        if (reviews.get(entry.entry_id) is not state or owner is None
                or not owner.is_active or owner.id != owner_id):
            raise ValueError('fuelwatch_connection_changed')
        state['status'] = 'personal_use_confirmed'


async def confirmation_step(flow, user_input=None):
    import voluptuous as vol
    from .provider_options import LOCK
    from .startup import report_options

    entry = flow.config_entry
    hass = flow.hass
    owner = await hass.auth.async_get_owner()
    if owner is None or not owner.is_active:
        return flow.async_abort(reason='provider_use_owner_unavailable')
    errors = {}
    if user_input is not None:
        if type(user_input) is not dict or set(user_input) != {'acknowledge'} or user_input['acknowledge'] is not True:
            errors['base'] = 'provider_use_confirmation_required'
        else:
            try:
                async with hass.data.setdefault(LOCK, asyncio.Lock()):
                    reviews = hass.data.get(REVIEW_KEY, {})
                    state = reviews.get(entry.entry_id)
                    if state is None or len(reviews) != 1 or entry.data.get('service') != SERVICE:
                        raise ValueError('fuelwatch_connection_changed')
                    if state['status'] in ('owner_review_required', 'review_unavailable'):
                        return flow.async_abort(reason='provider_use_stop_hold')
                    latest_owner = await hass.auth.async_get_owner()
                    if latest_owner is None or not latest_owner.is_active or latest_owner.id != owner.id:
                        raise ValueError('provider_owner_changed')
                    if reviews.get(entry.entry_id) is not state:
                        raise ValueError('fuelwatch_connection_changed')
                    receipt = {
                        'revision': REVIEW_REVISION, 'account_id': entry.data['account_id'],
                        'connection_id': entry.data['connection_id'], 'owner_id': owner.id,
                        'confirmed_at': datetime.now(UTC).isoformat(),
                    }
                    await write_receipt(hass, entry, receipt)
                    if reviews.get(entry.entry_id) is not state:
                        raise ValueError('fuelwatch_connection_changed')
                    latest_owner = await hass.auth.async_get_owner()
                    if latest_owner is None or not latest_owner.is_active or latest_owner.id != owner.id:
                        state['status'] = 'owner_review_required'
                        return flow.async_abort(reason='provider_use_stop_hold')
                    if reviews.get(entry.entry_id) is not state:
                        raise ValueError('fuelwatch_connection_changed')
                    state['status'] = 'personal_use_confirmed'
            except Exception as error:
                report_options(hass, 'WA', 'fuelwatch_review_save', error)
                errors['base'] = 'provider_use_save_failed'
            else:
                if getattr(flow, '_routine_review_draft', None) is not None:
                    return await flow.async_step_wa_dormant()
                return flow.async_create_entry(title='', data=dict(entry.options))
    return flow.async_show_form(
        step_id='wa_use', errors=errors,
        data_schema=vol.Schema({vol.Required('acknowledge',
            default=review_status(hass) == 'personal_use_confirmed'): bool}),
        description_placeholders={'source_url': SOURCE_URL, 'terms_url': TERMS_URL,
            'personal_use': PERSONAL_USE, 'attribution': ATTRIBUTION,
            'review_prompt': ('Confirm saves acceptance for this connection and returns to your unsaved Routine updates draft. Review and submit that draft to apply settings.'
                if getattr(flow, '_routine_review_draft', None) is not None else '')},
    )


@observed('wa_connection_restore')
async def attach(hass,installation):
    # Separate additive HA Store; do not rewrite the immutable NSW/QLD/VIC
    # installation identity, grants, or a legacy metropolitan feed journal.
    store=Store(hass,1,f'{DOMAIN}.wa_dormant_connection',private=True,atomic_writes=True)
    value=await store.async_load()
    if value is None:
        value={'version':1,'account':'local-'+uuid4().hex}
        with phase(hass,'storage_commit'):
            await store.async_save(value)
            note('commit_returned')
        check=await Store(hass,1,f'{DOMAIN}.wa_dormant_connection',private=True,atomic_writes=True).async_load()
        note('readback_confirmed' if check==value else 'readback_unconfirmed')
        if check!=value:raise ValueError('wa_identity_not_persisted')
    if type(value) is not dict or set(value)!={'version','account'} or value['version']!=1 or type(value['account']) is not str or not value['account'].startswith('local-') or len(value['account'])!=38:
        raise ValueError('wa_identity_invalid')
    installation.accounts['WA']=value['account']
    installation.options['WA']={'enabled':False,'grant':None}
    from .provider_runtime import HOST,DEFINITIONS
    host=hass.data[HOST]
    host.options.setdefault('WA',{'acquisition_enabled':False})
    host.states.setdefault('WA',{'status':'acquisition_disabled','requires_review':False})
    from .data import runtime
    state=runtime(hass);definition=next(d for d in DEFINITIONS if 'WA' in d.regions)
    if state.definition(definition.service) is None:state.definitions=(*state.definitions,definition)


async def options_step(flow,user_input=None):
    import voluptuous as vol
    from .routine_policy import KEY,OPTION,POLICIES,parse,defaults
    from .routine_options import native_input, advanced_fields, advanced_defaults, accounting_summary, reset_draft, validation_error
    entry=flow.config_entry
    current=parse('WA',entry.options.get(OPTION))
    current['enabled']=current['enabled'] and entry.options.get(WA_ENABLE_OPTION) is True
    errors={}
    if user_input is not None:
        try:
            reset=reset_draft('WA',current,user_input)
            if reset is not None:
                flow._routine_review_draft=reset
                return await options_step(flow)
            user_input = native_input('WA', user_input, getattr(flow, '_routine_review_draft', None) or current)
            if type(user_input) is not dict or set(user_input)-{'enabled','price_minutes','rolling_limit','resume_after_review'}:
                raise ValueError('invalid_routine_options')
            resume=user_input.get('resume_after_review',False)
            if type(resume) is not bool or type(user_input.get('enabled')) is not bool:
                raise ValueError('invalid_routine_options')
            value=parse('WA',{**current,**{k:v for k,v in user_input.items() if k!='resume_after_review'}})
            status = review_status(flow.hass) if value['enabled'] else None
            if value['enabled'] and status != 'personal_use_confirmed':
                if status == 'confirmation_required':
                    flow._routine_review_draft = {**value, 'resume_after_review': resume}
                    return await flow.async_step_wa_use()
                errors['base']='wa_enable_confirmation_required'
            else:
                host=flow.hass.data.get(KEY)
                existing=host is not None and 'WA' in host.stores
                settings={**entry.options,OPTION:value,WA_ENABLE_OPTION:value['enabled']}
                if value['enabled'] and host is None or resume and not existing:
                    raise ValueError('routine_storage_unavailable')
                if value['enabled'] or resume or existing and settings!=dict(entry.options):
                    await host.apply_provider_options('WA',value,first=not existing,resume=resume,
                        await_update=settings!=dict(entry.options))
                return flow.async_create_entry(title='',data=settings)
        except (ValueError,TypeError,OSError):errors['base']=validation_error('WA',user_input) or 'routine_configuration_rejected'
    current = getattr(flow, '_routine_review_draft', current)
    explanation=accounting_summary('WA',current)+' Saving with updates off schedules no requests.'
    return flow.async_show_form(step_id='wa_dormant',errors=errors,
        description_placeholders={'permission_gap':PERMISSION_GAP,'estimate':explanation,
            'default_rolling_limit':str(defaults('WA')['rolling_limit'])},
        data_schema=vol.Schema({vol.Required('enabled',default=current['enabled']):bool,
            vol.Optional('advanced', default=advanced_defaults('WA',current)): advanced_fields('WA', current),
            vol.Optional('restore_defaults',default=False):bool}))

"""Native provider Options Flow; explicit enablement, no credential/grant fields."""
import asyncio
import voluptuous as vol
from homeassistant.data_entry_flow import section
from . import provider_compliance as compliance
from .fuelcheck_storage import StorageError
from .routine_policy import KEY,OPTION,POLICIES,defaults,parse,estimates

def provider(entry):
    return next((p for p,v in POLICIES.items() if v['service']==entry.data.get('service')),None)

def native_input(p, value, current=None):
    """Flatten a native Advanced section into the unchanged operational schema."""
    if type(value) is not dict:
        return value
    value=dict(value)
    reset=value.pop('restore_defaults',False)
    if type(reset) is not bool or reset:
        raise ValueError('invalid_routine_options')
    required = {'enabled'} | ({'price_minutes'} if p != 'WA' else set())
    if 'advanced' not in value and (current is None or set(value) != required):
        return value  # Preserve the legacy flat submission contract.
    outer = required | {'advanced'}
    inner = {'rolling_limit', 'resume_after_review'} | ({'catalogue_hours'} if p != 'WA' else set())
    advanced = value.get('advanced', {})
    if not required <= set(value) or set(value) - outer or type(advanced) is not dict or set(advanced) - inner:
        raise ValueError('invalid_routine_options')
    if current is None and set(advanced) != inner:
        raise ValueError('invalid_routine_options')
    saved = ({key: current[key] for key in inner if key != 'resume_after_review'}
             | {'resume_after_review': False}) if current is not None else {}
    return {key: item for key, item in value.items() if key != 'advanced'} | saved | advanced


def advanced_fields(p, current):
    fields = {}
    if p != 'WA':
        fields[vol.Optional('catalogue_hours', default=current['catalogue_hours'])] = vol.All(
            int, vol.Range(min=24, max=720))
    fields[vol.Optional('rolling_limit', default=current['rolling_limit'])] = vol.All(
        int, vol.Range(min=1, max=POLICIES[p]['maximum_ceiling']))
    fields[vol.Optional('resume_after_review', default=current.get('resume_after_review', False))] = bool
    return section(vol.Schema(fields), {'collapsed': True})

def advanced_defaults(p, current):
    """Seed the native section with effective saved values, not empty fields."""
    values={'rolling_limit':current['rolling_limit'],'resume_after_review':False}
    if p!='WA':values['catalogue_hours']=current['catalogue_hours']
    return values

def reset_draft(p,current,user_input):
    """Prepare, but never save, defaults when the native reset control is chosen."""
    if type(user_input) is not dict:return None
    selected=user_input.get('restore_defaults',False)
    if type(selected) is not bool:raise ValueError('invalid_routine_options')
    if not selected:return None
    # Validate shape without accepting a recovery or authority change.
    candidate=native_input(p,{**user_input,'restore_defaults':False},current)
    expected=({'enabled','rolling_limit','resume_after_review'} if p=='WA' else
              set(defaults(p)) - {'version'} | {'resume_after_review'})
    if (type(candidate) is not dict or set(candidate)!=expected
            or type(candidate.get('enabled')) is not bool
            or type(candidate.get('resume_after_review')) is not bool):
        raise ValueError('invalid_routine_options')
    return {**defaults(p),'enabled':candidate['enabled'],'resume_after_review':False}


def validation_error(p, value):
    """Identify an invalid submitted value without changing the saved settings."""
    if type(value) is not dict:return None
    checks=(('price_minutes',POLICIES[p]['minimum_minutes'],1440,'routine_price_interval_invalid'),
            ('catalogue_hours',24,720,'routine_catalogue_interval_invalid'),
            ('rolling_limit',1,POLICIES[p]['maximum_ceiling'],'routine_request_limit_invalid'))
    for key,minimum,maximum,reason in checks:
        if key in value and (type(value[key]) is not int or not minimum<=value[key]<=maximum):
            return reason
    return None


async def step(flow,user_input=None):
    p=provider(flow.config_entry);host=flow.hass.data.get(KEY)
    if p=='NT':
        from .nt_runtime import options_step
        return await options_step(flow,user_input)
    if p=='WA':
        from .wa_support import options_step
        return await options_step(flow,user_input)
    if p is None or host is None:return flow.async_abort(reason='no_approved_providers')
    current=parse(p,flow.config_entry.options.get(OPTION));errors={}
    if user_input is not None:
        try:
            reset=reset_draft(p,current,user_input)
            if reset is not None:
                flow._routine_review_draft=reset
                return routine_form(flow,reset,{},accounting_summary(p,reset))
            user_input = native_input(p, user_input, getattr(flow, '_routine_review_draft', None) or current)
            if type(user_input) is not dict or set(user_input)!={'enabled','price_minutes','catalogue_hours','rolling_limit','resume_after_review'}:
                raise ValueError('invalid_routine_options')
            value=parse(p,{**{k:v for k,v in user_input.items() if k!='resume_after_review'},'version':1})
            if type(user_input['resume_after_review']) is not bool:raise ValueError('invalid_routine_options')
            if value['enabled']:
                from .local_installation import KEY as LOCAL
                installation=flow.hass.data[LOCAL]
                if installation.options[p]['enabled'] or p=='NSW' and installation.options['TAS']['enabled']:
                    raise ValueError('legacy_and_routine_acquisition_cannot_mix')
                policy_id = compliance.binding(p)
                if policy_id is not None:
                    reason = compliance.reason(policy_id, host.controls(p), action='acquire')
                    if reason in ('compliance_review_missing', 'personal_use_review_incomplete',
                                  'compliance_terms_changed', 'compliance_review_expired_or_invalid'):
                        flow._routine_review_draft = {**value, 'resume_after_review': user_input['resume_after_review']}
                        return await flow.async_step_provider_use()
                    compliance.require(policy_id, host.controls(p), action='acquire')
            first=OPTION not in flow.config_entry.options
            if p in ('VIC','QLD') and not first and value==current and not user_input['resume_after_review']:
                return flow.async_create_entry(title='',data=dict(flow.config_entry.options))
            if p in ('VIC','QLD') and user_input['resume_after_review']:
                async def authorise():
                    await host.apply_provider_options(p,value,first=first,resume=True,
                                                      await_update=first or value!=current,avoid_empty_resume=True)
                    return (await host.authorise_recovery(p),{**flow.config_entry.options,OPTION:value})
                flow._routine_recovery_task=flow.hass.async_create_task(authorise())
                return await recovery_progress(flow)
            if p in ('VIC','QLD'):
                await host.apply_provider_options(p,value,first=first,resume=user_input['resume_after_review'],
                                             await_update=first or value!=current)
                return flow.async_create_entry(title='',data={**flow.config_entry.options,OPTION:value})
            if p=='NSW' and user_input['resume_after_review'] and value==current:
                async def authorise_shared():
                    return (await host.review_accounting_and_authorise(p),dict(flow.config_entry.options))
                flow._routine_recovery_task=flow.hass.async_create_task(authorise_shared())
                return await recovery_progress(flow)
            host.paused.add(p)
            store=await flow.hass.async_add_executor_job(lambda:host.prepare(p,value,first=first))
            if user_input['resume_after_review']:
                await flow.hass.async_add_executor_job(store.resume,host.clock())
            host.clients.pop(p,None)
            if user_input['resume_after_review']:
                result={'accepted':False,'state':'settings_pending',
                    'explanation':'The changed settings will be saved when you finish. Recovery was not authorised; after the settings are applied, return and authorise the attempt again.'}
                flow._routine_recovery_result=(result,{**flow.config_entry.options,OPTION:value})
                return await recovery_result(flow)
            return flow.async_create_entry(title='',data={**flow.config_entry.options,OPTION:value})
        except StorageError as error:
            errors['base'] = ('routine_identity_conflict' if error.args == ('routine_identity_conflict',)
                              else 'routine_configuration_rejected')
        except Exception:
            errors['base']=validation_error(p,user_input) or 'routine_configuration_rejected'
    draft = getattr(flow, '_routine_review_draft', None)
    presentation = draft if draft is not None else current
    estimate_options = {key: presentation[key] for key in current}
    return routine_form(flow,presentation,errors,accounting_summary(p,estimate_options))

def accounting_summary(p,current,*,proposed=False):
    current={key:current[key] for key in defaults(p)}
    estimate=estimates(p,current)
    worst=estimate.get('worst_case_cold_dispatches',estimate.get('total'))
    percent=100*worst/current['rolling_limit']
    if p=='WA':
        return (f"Normal FuelWatch schedule: about {worst:,} requests in 31 days against an FPA limit of "
                f"{current['rolling_limit']:,} ({percent:.1f}%). A cold cache can need up to "
                f"{estimate['bootstrap_extra']} additional current-day requests; retries and recovery may add more. "
                'This is projected usage, not the actual remaining allowance. Publication, daily restrictions, provider conditions and holds still apply.'
                + (' The normal estimate reaches or exceeds the FPA limit.' if worst>=current['rolling_limit'] else ''))
    introduction='Conservative estimate for these proposed settings' if proposed else 'Conservative estimate when this form opened'
    summary=(f"{introduction}: up to {worst:,} scheduled requests in 31 days "
             f"against an FPA limit of {current['rolling_limit']:,} ({percent:.1f}%). "
             'This is projected usage, not the actual remaining allowance. Validation, recovery and '
             'other attempted operations can also consume the allowance. Provider limits and holds still apply.')
    if worst>=current['rolling_limit']:
        summary+=' The estimate reaches or exceeds the FPA limit.'
    if p=='NSW':
        summary+=' NSW, ACT and TAS share this allowance; the estimate includes a conservative token and catalogue assumption.'
    if p=='NT':
        summary+=' The upper bound assumes up to 50 outlet batches per cohort; actual use depends on catalogue size and token expiry.'
    if not proposed:
        summary+=' Reopen the form to recalculate if live estimation is unavailable.'
    return summary


async def recovery_progress(flow,user_input=None):
    """Show progress while the real durable authorisation task runs."""
    task=getattr(flow,'_routine_recovery_task',None)
    if task is None:return flow.async_abort(reason='routine_configuration_rejected')
    if not task.done():
        return flow.async_show_progress(step_id='routine_recovery_progress',
            progress_action='routine_recovery',progress_task=task)
    try:
        flow._routine_recovery_result=task.result()
    except (Exception, asyncio.CancelledError):
        flow._routine_recovery_result=({'accepted':False,'state':'unknown',
            'explanation':'The authorisation result could not be confirmed. Review the provider status before trying again; an attempt may already have been authorised.'},dict(flow.config_entry.options))
    flow._routine_recovery_task=None
    return flow.async_show_progress_done(next_step_id='routine_recovery_result')


async def recovery_result(flow,user_input=None):
    """Show the evaluated scheduler outcome before finishing the native flow."""
    saved=getattr(flow,'_routine_recovery_result',None)
    if saved is None:return flow.async_abort(reason='routine_configuration_rejected')
    result,data=saved
    if user_input is not None:
        flow._routine_recovery_result=None
        return flow.async_create_entry(title='',data=data)
    when=result.get('next_permitted_attempt')
    if when:
        from .presentation_datetime import instant
        when=instant(when,getattr(flow.hass.config,'time_zone',None),include_zone=True)
    message=(result.get('explanation') if result.get('accepted') and result.get('action') not in ('ready','wait') else
             ('Recovery authorised. The next attempt is permitted no earlier than '+when+'. All restrictions will be checked again.' if when else
             'Recovery authorised. FPA will check the next scheduler opportunity; all restrictions remain in force.')
             if result.get('accepted') else result.get('explanation','Recovery is still blocked. Review the provider status.'))
    return flow.async_show_form(step_id='routine_recovery_result',data_schema=vol.Schema({}),
                                description_placeholders={'recovery_result':message+' Authorisation is separate from acquiring and publishing prices. Check FPA issues for the eventual outcome.'})

def routine_form(flow,current,errors,summary):
    p=provider(flow.config_entry)
    initial=defaults(p)
    return flow.async_show_form(step_id='routine_updates',errors=errors,
        description_placeholders={**flow._provider_options_copy(),'estimate':summary,
            'default_price_minutes':str(initial['price_minutes']),
            'default_catalogue_hours':str(initial['catalogue_hours']),
            'default_rolling_limit':str(initial['rolling_limit'])},
        data_schema=vol.Schema({
            vol.Required('enabled',default=current['enabled']):bool,
            vol.Required('price_minutes',default=current['price_minutes']):vol.All(int,vol.Range(min=POLICIES[p]['minimum_minutes'],max=1440)),
            vol.Optional('advanced', default=advanced_defaults(p,current)): advanced_fields(p, current),
            vol.Optional('restore_defaults',default=False):bool}))


async def help_step(flow,user_input=None):
    p=provider(flow.config_entry)
    if p is None or KEY not in flow.hass.data:
        return flow.async_abort(reason='no_approved_providers')
    if user_input is not None:
        return await flow.async_step_provider_settings()
    current=parse(p,flow.config_entry.options.get(OPTION))
    return flow.async_show_form(step_id='routine_help',data_schema=vol.Schema({}),
        description_placeholders={**flow._provider_options_copy(),
            'estimate':accounting_summary(p,current),
            'documentation_url':'https://github.com/LoznOz/fuel-prices-atlas/blob/main/docs/user/CONFIGURATION.md'})

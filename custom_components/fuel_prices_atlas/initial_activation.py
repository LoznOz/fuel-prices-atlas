"""Activate only connections created and confirmed in the current native setup."""
from datetime import UTC, datetime

from homeassistant.config_entries import ConfigEntryState
from homeassistant.helpers.http import current_request

from . import provider_compliance as compliance
from . import wa_support
from .local_installation import KEY as INSTALLATION
from .routine_policy import KEY, OPTION, POLICIES, defaults
from .startup import report_options

PENDING = 'fpa_initial_connections'


def disclosure(service):
    provider = next((p for p, policy in POLICIES.items() if policy['service'] == service), None)
    if provider is None:
        return None
    policy_id = compliance.binding(provider)
    if policy_id:
        policy = compliance.REGISTRY['policies'][policy_id]
        source_use = policy['acknowledgement']['text']
        link = policy['licence_url']
        revision = (policy['revision'], policy['licence_sha256'])
    elif provider == 'WA':
        source_use = f'{wa_support.PERSONAL_USE} {wa_support.ATTRIBUTION}'
        link = wa_support.TERMS_URL
        revision = (wa_support.REVIEW_REVISION,)
    else:
        source_use = ''
        link = 'https://api.nsw.gov.au/Home/Terms'
        revision = (1,)
    terms = f'{source_use} [Provider terms]({link}).' if source_use else f'[Provider terms]({link})'
    return ((provider, *revision), bool(source_use),
            f'{terms}\n\nCompleting initial setup starts automatic fuel price updates at the '
            'recommended schedule and local request limit. You can pause updates later.')


async def current_actor(hass):
    request = current_request.get()
    user = request.get('hass_user') if request is not None else None
    if user is None:
        return None
    current = await hass.auth.async_get_user(user.id)
    return current if current is not None and current.is_active and current.is_admin else None


async def activate(hass, owner, pending):
    """Use the existing account-bound journals and routine scheduler."""
    host = hass.data.get(KEY)
    installation = hass.data.get(INSTALLATION)
    started = []
    held = []
    for entry_id, connection_id, consent in pending:
        provider = consent[0]
        title = provider if provider != 'NSW' else 'NSW/ACT/TAS FuelCheck'
        try:
            entry = hass.config_entries.async_get_entry(entry_id)
            if entry is None or entry.data.get('connection_id') != connection_id:
                raise ValueError('initial_connection_changed')
            if not host or not installation or host.entry(provider) is not entry:
                raise ValueError('initial_provider_unavailable')
            before = dict(entry.options)
            connection = entry.data
            preferences = owner.options
            # Even an explicit disabled routine option belongs to ordinary administration.
            if set(before) != {'regions'}:
                continue
            if disclosure(entry.data['service'])[0] != consent[:-1]:
                raise ValueError('initial_disclosure_changed')

            def current():
                return (hass.data.get(KEY) is host and hass.data.get(INSTALLATION) is installation
                        and hass.config_entries.async_get_entry(owner.entry_id) is owner
                        and owner.state is ConfigEntryState.LOADED and host.owner is owner
                        and owner.options is preferences
                        and host.running and host.entry(provider) is entry
                        and entry.state is ConfigEntryState.LOADED and entry.disabled_by is None
                        and entry.data is connection
                        and not installation.options[provider]['enabled']
                        and (provider != 'NSW' or not installation.options['TAS']['enabled']))

            if not current():
                raise ValueError('initial_provider_not_ready')
            actor = await current_actor(hass)
            if actor is None or actor.id != consent[-1]:
                raise ValueError('initial_activation_admin_changed')
            account_owner = await hass.auth.async_get_owner()
            if account_owner is None or not account_owner.is_active:
                raise ValueError('provider_owner_unavailable')
            policy_id = compliance.binding(provider)
            if policy_id:
                from .provider_options import async_save_review
                review = compliance.acknowledged_review(policy_id, entry, account_owner.id)
                await async_save_review(hass, entry, review)
                before = {**before, compliance.REVIEW_OPTION: review}
                compliance.require(policy_id, host.controls(provider), action='acquire')
            elif provider == 'WA':
                await wa_support.confirm_initial_use(hass, entry, account_owner.id)

            value = {**defaults(provider), 'enabled': True}
            if not current() or dict(entry.options) != before:
                raise ValueError('initial_provider_settings_changed')
            # Leave the scheduler paused until HA's normal options listener
            # applies the committed options. No dispatch occurs in this flow.
            await host.apply_provider_options(provider, value, first=True, await_update=True)
            latest = await hass.auth.async_get_owner()
            final_actor = await current_actor(hass)
            if (final_actor is None or final_actor.id != actor.id or not current() or dict(entry.options) != before or latest is None
                    or not latest.is_active or latest.id != account_owner.id):
                raise ValueError('initial_provider_settings_changed')
            options = {**before, OPTION: value}
            if provider == 'WA':
                options[wa_support.WA_ENABLE_OPTION] = True
            hass.config_entries.async_update_entry(entry, options=options)
            started.append(title)
        except Exception as error:
            report_options(hass, provider, 'initial_routine_activation', error)
            held.append(title)
    messages = []
    if started:
        messages.append('Automatic fuel price updates are enabled for ' + ', '.join(started)
                        + '. First prices appear after the provider responds and FPA checks the data.')
    if held:
        messages.append('Updates could not be enabled for ' + ', '.join(held)
                        + '. The connection and accounting evidence were retained. '
                          'Check the provider in Home Assistant Settings.')
    return ' '.join(messages) or 'Existing provider update settings were retained.'

"""Read-only native setup progress from existing cached acquisition facts."""
from homeassistant.helpers import entity_registry as er

from .const import DOMAIN
from .data import runtime
from .price_measurement import AU_PRICE_UNIT
from .operational_issues import classify
from .routine_options import provider
from .routine_policy import KEY, OPTION, parse


async def summary(hass, owner):
    host = hass.data.get(KEY)
    states = {}
    if host is not None:
        def read():
            with host._io_lock:
                return host.consumer_states(include_recovery=True)
        try:
            states = await hass.async_add_executor_job(read)
        except Exception:
            states = None  # Diagnostics cannot interrupt an existing acquisition.
    lines = []
    for entry in hass.config_entries.async_entries(DOMAIN):
        if entry.data.get('kind') != 'provider':
            continue
        code = provider(entry)
        definition = runtime(hass).definition(entry.data.get('service'))
        if code is None or definition is None:
            continue
        title = definition.presentation.provider_title if definition.presentation else definition.title
        state = (states or {}).get(code, {})
        try:
            enabled = parse(code, entry.options.get(OPTION))['enabled']
        except ValueError:
            lines.append(f'**{title}** — Saved update settings need attention.')
            continue
        issue = classify(code, {**state, 'fetch_status': state.get('status'),
                               'automatic_updates_configured': enabled}, enabled)
        if states is None:
            status = 'Status is temporarily unavailable; saved settings are retained.'
        elif not enabled:
            status = 'Automatic updates are off. Saved credentials, settings and eligible prices are retained.'
        elif issue is not None:
            status = issue['title'] + '. ' + issue['cause'] + ' Review the existing Home Assistant notification.'
        elif state.get('acquisition_in_progress'):
            status = 'Initial fuel data is being acquired.' if state.get('status') == 'not_fetched' else 'Fuel data is updating.'
        elif (state.get('recovery') or {}).get('action') == 'reevaluate':
            status = 'Local request safeguards temporarily restrict updates. The scheduler will recheck automatically.'
        elif state.get('status') == 'acquired':
            status = 'Automatic updates are on; saved data is available under its normal eligibility rules.'
        else:
            status = 'Automatic updates are on. The existing scheduler will acquire data when permitted.'
        if definition.credential_fields and not (host is not None and code in host.validated):
            status += ' Saved credentials have not yet been validated in this Home Assistant session.'
        if state.get('accepted_batches') is not None:
            status += f" Completed price batches: {state['accepted_batches']}."
        lines.append(f'**{title}** — {status}')
    registry = er.async_get(hass)
    entities = er.async_entries_for_config_entry(registry, owner.entry_id)
    ready = sum(1 for item in entities if (state := hass.states.get(item.entity_id))
                and state.state not in ('unknown', 'unavailable')
                and state.attributes.get('unit_of_measurement') == AU_PRICE_UNIT)
    lines.append(f'Native fuel-price sensors with a usable value: **{ready}**. '
                 'Use your Home Assistant entities without opening the FPA interface. '
                 'Refresh this screen to check progress; doing so makes no provider request.')
    return '\n\n'.join(lines)

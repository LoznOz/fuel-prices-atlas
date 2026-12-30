"""Keep newly configured connections paused until the owner explicitly enables them."""
from homeassistant.helpers.http import current_request

from . import provider_compliance as compliance
from . import wa_support
from .routine_policy import POLICIES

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
            f'{terms}\n\nNew connections start with automatic updates off. Review request '
            'accounting and provider restrictions before explicitly enabling updates.')


async def current_actor(hass):
    request = current_request.get()
    user = request.get('hass_user') if request is not None else None
    if user is None:
        return None
    current = await hass.auth.async_get_user(user.id)
    return current if current is not None and current.is_active and current.is_admin else None


async def activate(hass, owner, pending):
    """Complete setup without authorising, preparing or scheduling requests.

    Existing options and account-bound accounting are untouched. The separate
    provider update controls remain the only route to explicit enablement.
    """
    return ('New provider connections are saved with automatic updates off. '
            'Review request accounting and provider holds before enabling updates.')

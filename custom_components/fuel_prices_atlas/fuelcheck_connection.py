"""One provider-family registration in the existing HA connection foundation.

No credential lookup or validation is performed by registration. The reviewed
host supplies the existing secure validator and the single shared source factory.
"""
from .data import ProviderDefinition,ProviderPresentation,runtime
from .fuelcheck_consumer import FACTORY

SERVICE='fuelcheck_onegov'
DEFINITION=ProviderDefinition(SERVICE,'FuelCheck NSW, ACT and Tasmania',('NSW','ACT','TAS'),('client_id','client_secret'),
    ProviderPresentation('New South Wales / Australian Capital Territory / Tasmania — FuelCheck API','NSW / ACT / TAS — FuelCheck',
        credential_labels=(('client_id','API Key'),('client_secret','API Secret')),
        help_text='New South Wales, the Australian Capital Territory and Tasmania share this OneGov connection and credential set. Geographic support does not authorise acquisition or confirm coverage or fuel-price availability.',
        completion_key='onegov_credentials',legacy_titles=('FuelCheck NSW, ACT and Tasmania','FuelCheck API — OneGov Connection'),
        geography_titles=(('NSW','New South Wales — FuelCheck API'),('ACT','Australian Capital Territory — FuelCheck API'),('TAS','Tasmania — FuelCheck API')),
        options_title='NSW / ACT / TAS - FuelCheck',
        source_identity='fuelcheck_onegov', source_label='FuelCheck API / OneGov',
        source_colours=('#1767ad', '#68b5fa'),
        credential_term='API credentials',
        credential_prompt='Enter your FuelCheck API Key and API Secret. Saving does not validate credentials or enable fuel-price updates.'))

def register(hass,*,validator,source_factory):
    if not callable(validator) or not callable(source_factory):raise ValueError('reviewed_connector_required')
    state=runtime(hass)
    if state.definition(SERVICE) is not None or FACTORY in hass.data:raise ValueError('family_already_registered')
    previous=state.validator
    async def route(service,values):
        if service==SERVICE:return await validator(service,values)
        if previous is None:raise ValueError('unregistered_provider')
        return await previous(service,values)
    state.definitions=(*state.definitions,DEFINITION)
    state.validator=route
    hass.data[FACTORY]=source_factory

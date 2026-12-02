"""Preserve a differing legacy FPA Home as a native Saved Place, once.

Original preferences remain intact for dev47 rollback. HA Home is authoritative
in the successor. Existing browser Home selections can follow the preserved point.
"""
from uuid import NAMESPACE_URL, uuid5
from .consumer_settings import Preferences
from .resource_schema import coordinates

MIGRATED='_fpa_legacy_home_preserved_v1'


def legacy_point(hass,entry):
    raw=entry.options.get('consumer_preferences')
    if not raw:return None
    previous=Preferences.parse(raw).home
    current=coordinates(hass.config.latitude,hass.config.longitude)
    if (previous.latitude,previous.longitude)==current:return None
    identity=uuid5(NAMESPACE_URL,'fpa-legacy-home:'+entry.data['resource_id']+':'+str(previous.latitude)+':'+str(previous.longitude)).hex
    return identity,previous


def preserve(hass,entry):
    if entry.options.get(MIGRATED) is True:return
    point=legacy_point(hass,entry)
    if point is not None:
        identity,previous=point
        if not any(s.unique_id==identity for s in entry.subentries.values()):
            from homeassistant.config_entries import ConfigSubentry
            from types import MappingProxyType
            data={'schema_version':1,'resource_id':identity,'name':'Previous FPA Home',
                'latitude':previous.latitude,'longitude':previous.longitude,
                'radius_km':entry.options.get('radius_km',5),'emit_status':False}
            hass.config_entries.async_add_subentry(entry,ConfigSubentry(data=MappingProxyType(data),
                subentry_type='saved_location',title=data['name'],unique_id=identity))
    # An additive native option remembers the decision even after the user
    # deletes the preserved point, or HA Home changes later. Original preference
    # values stay intact for rollback; provider stores/accounting are untouched.
    hass.config_entries.async_update_entry(entry,options={**entry.options,MIGRATED:True})


async def authoritative_defaults(flow,user_input=None):
    """Managed preferences use HA Home; legacy Home routes stay compatible."""
    import voluptuous as vol
    from homeassistant.helpers import selector
    from .consumer_flow import ha_home,preferences,finish,choice,required
    from .fuel_names import DEFAULTS,label
    previous=flow._consumer_previous;home=ha_home(flow);errors={}
    if user_input is not None:
        try:
            if type(user_input) is not dict or set(user_input)!={'fuel_type','search_radius_km'}:raise ValueError()
            fuel=user_input['fuel_type'];radius=user_input['search_radius_km']
            if fuel not in DEFAULTS or type(radius) not in (int,float) or not __import__('math').isfinite(radius) or not 0<radius<=500:raise ValueError()
            if home is None:raise ValueError()
            flow._consumer_fuel=fuel;flow._consumer_radius=radius
            return await finish(flow,preferences(flow,home))
        except (ValueError,TypeError):errors['base']='invalid_consumer_settings'
    return flow.async_show_form(step_id='consumer_defaults',errors=errors,
        description_placeholders={'home_summary':'Home follows Home Assistant Home. Edit Home in Home Assistant; use Saved Places for other fixed locations.'},
        data_schema=vol.Schema({required('fuel_type',previous.fuel_type if previous else 'premium_diesel'):choice({k:label(k) for k in DEFAULTS}),
            required('search_radius_km',previous.search_radius_km if previous else 30):selector.NumberSelector(
                selector.NumberSelectorConfig(mode=selector.NumberSelectorMode.BOX,min=.1,max=500,step='any',unit_of_measurement='km'))}))

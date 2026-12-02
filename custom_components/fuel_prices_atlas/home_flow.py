"""Native Home-only options step: no fuel/radius prompts or acquisition."""
from dataclasses import replace
import voluptuous as vol
from homeassistant.helpers import selector
from . import consumer_settings as model


async def step(flow, user_input=None):
    try:
        previous = model.Preferences.parse(flow.config_entry.options[model.OPTION])
    except (KeyError, ValueError, TypeError):
        return flow.async_abort(reason='unsupported_schema')
    errors = {}
    if user_input is not None:
        try:
            if type(user_input) is not dict or set(user_input) != {'home'}:
                raise ValueError
            point = user_input['home']
            if type(point) is not dict or set(point) != {'latitude', 'longitude'}:
                raise ValueError
            home = model.Home(point['latitude'], point['longitude'], 'manual')
            value = replace(previous, home=home)
        except (ValueError, TypeError, KeyError):
            errors['base'] = 'invalid_home'
        else:
            return flow.async_create_entry(title='', data={**flow.config_entry.options, model.OPTION: value.public()})
    return flow.async_show_form(step_id='home_only', errors=errors, data_schema=vol.Schema({
        vol.Required('home', default={'latitude': previous.home.latitude, 'longitude': previous.home.longitude}):
            selector.LocationSelector(selector.LocationSelectorConfig(radius=False))}))

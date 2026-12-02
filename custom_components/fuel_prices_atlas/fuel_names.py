"""Canonical, localisable presentation metadata; never a provider-code mapper."""
from types import MappingProxyType
import unicodedata
import logging
from .const import DOMAIN

LOGGER=logging.getLogger(__name__)

OPTION='fuel_display_names'
# Translation keys use canonical identities, never native API codes.
DEFAULTS=MappingProxyType({'u91':'Unleaded 91','p95':'Premium Unleaded 95',
    'p98':'Premium Unleaded 98','e10':'E10','e85':'E85','diesel':'Diesel',
    'premium_diesel':'Premium Diesel','b20':'B20','lpg':'LPG','cng':'CNG',
    'lng':'LNG','hydrogen':'Hydrogen'})
UNKNOWN='Unidentified fuel'

def overrides(value=None):
    """Take an immutable copy, with blank values resetting to the default."""
    if value is None:return MappingProxyType({})
    if type(value) is not dict:raise ValueError('invalid_fuel_names')
    result={}
    for key,label in value.items():
        if type(key) is not str or key not in DEFAULTS or type(label) is not str:
            raise ValueError('invalid_fuel_names')
        if len(label)>80 or any(unicodedata.category(c).startswith('C') for c in label):
            raise ValueError('invalid_fuel_names')
        clean=' '.join(label.split())
        if clean:result[key]=clean
    return MappingProxyType(result)

def label(product,names=None,translations=None):
    # Unknown/native codes cannot acquire a guessed name through an override.
    if type(product) is not str or product not in DEFAULTS:return UNKNOWN
    return (names or {}).get(product) or (translations or {}).get(product) or DEFAULTS[product]

async def configure(hass,coordinator,options):
    from homeassistant.helpers.translation import async_get_translations
    names=overrides(options.get(OPTION))
    values=await async_get_translations(hass,hass.config.language or 'en','selector',{DOMAIN})
    prefix=f'component.{DOMAIN}.selector.canonical_product.options.'
    coordinator.fuel_names=names
    coordinator.fuel_translations={key:values[prefix+key] for key in DEFAULTS if prefix+key in values}

def selected_label(coordinator):
    product=coordinator.data.get('diagnostics',{}).get('canonical_product')
    # The source definition fixes this canonical selection, including empty results.
    if product is None and getattr(coordinator,'offline_source_config',None) is not None:
        product=coordinator.offline_source_config.product
    return label(product,getattr(coordinator,'fuel_names',None),getattr(coordinator,'fuel_translations',None))

async def options_step(flow,user_input=None):
    """Keep unexpected failures visible, with input-free diagnostic stage/class."""
    flow._fuel_name_stage='load_saved_names'
    try:return await _options_step(flow,user_input)
    except Exception as error:
        # No input values, exception text, traceback, paths or credential context.
        LOGGER.error('Fuel display name failed: stage=%s exception=%s; input omitted',
            flow._fuel_name_stage,type(error).__name__)
        raise

async def _options_step(flow,user_input=None):
    import voluptuous as vol
    from homeassistant.helpers import selector
    errors={};saved=dict(overrides(dict(flow.config_entry.options).get(OPTION)))
    if user_input is not None:
        flow._fuel_name_stage='validate_submission'
        try:
            if set(user_input)-{'product','display_name','reset'} or user_input.get('product') not in DEFAULTS:
                raise ValueError('invalid_fuel_names')
            if type(user_input.get('reset',False)) is not bool:raise ValueError('invalid_fuel_names')
            key=user_input['product'];candidate={} if user_input.get('reset') else dict(overrides({key:user_input.get('display_name','')}))
            saved.pop(key,None);saved.update(candidate)
        except (ValueError,TypeError):errors['base']='invalid_fuel_names'
        else:
            flow._fuel_name_stage='create_entry'
            return flow.async_create_entry(title='',data={**flow.config_entry.options,OPTION:saved})
    flow._fuel_name_stage='render_form'
    selected=user_input.get('product') if isinstance(user_input,dict) else None
    if type(selected) is not str or selected not in DEFAULTS:selected='premium_diesel'
    schema=vol.Schema({vol.Required('product',default=selected):selector.SelectSelector(
        selector.SelectSelectorConfig(options=list(DEFAULTS),translation_key='canonical_product')),
        vol.Optional('display_name'):selector.TextSelector(),vol.Optional('reset',default=False):selector.BooleanSelector()})
    return flow.async_show_form(step_id='fuel_names',data_schema=schema,errors=errors,
        description_placeholders={'overrides':', '.join(label(k)+': '+v for k,v in saved.items()) or 'None'})

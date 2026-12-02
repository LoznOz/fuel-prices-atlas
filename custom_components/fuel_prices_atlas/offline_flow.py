"""Native offline-source Config/Options Flow; never an authentication path."""
from uuid import uuid4
import re
import voluptuous as vol
from homeassistant.helpers import selector
from .const import DEFAULT_RADIUS_KM,OWNER_UNIQUE_ID,SCHEMA_VERSION
from .core_bridge import beta_available,snapshot_api
from .offline_source import SOURCE,SOURCES,FIELDS,SourceConfig,preflight

def seconds(value):
    if type(value) is int:return value
    if type(value) is str and re.fullmatch('[0-9]{1,8}',value):return int(value)
    raise ValueError('explicit_integer_seconds_required')

def text():return selector.TextSelector()
def choice(options):return selector.SelectSelector(selector.SelectSelectorConfig(options=options,mode=selector.SelectSelectorMode.DROPDOWN))
def number():return selector.NumberSelector(selector.NumberSelectorConfig(mode=selector.NumberSelectorMode.BOX,step='any'))
def field(name,defaults):return vol.Required(name,default=defaults[name]) if name in defaults else vol.Required(name)

async def source_step(flow,user_input=None,*,options=False):
    if not beta_available():return flow.async_abort(reason='offline_package_required')
    flow._offline_options=options
    if not options:
        await flow.async_set_unique_id(OWNER_UNIQUE_ID);flow._abort_if_unique_id_configured()
    defaults=dict(flow.config_entry.options.get('offline_snapshot',{})) if options else {}
    errors={}
    if user_input is not None:
        try:
            if set(user_input)!=set(FIELDS)|{'source'}:raise ValueError('unsupported_source_fields')
            config=SourceConfig.parse({**user_input,'schema_version':1,'product':'premium_diesel'})
            acquired=await flow.hass.async_add_executor_job(preflight,config)
        except Exception:
            errors['base']='offline_source_unavailable'
        else:
            flow._offline_config=config;flow._offline_acquired=acquired
            return await settings_step(flow)
    schema={field('source',{**{'source':SOURCE},**defaults}):choice([
        selector.SelectOptionDict(value=key,label=value['title']) for key,value in SOURCES.items()])}
    schema.update({field(k,defaults):text() for k in FIELDS})
    return flow.async_show_form(step_id='offline_source',data_schema=vol.Schema(schema),errors=errors)

async def settings_step(flow,user_input=None):
    defaults=dict(flow.config_entry.options.get('development_snapshot',{})) if flow._offline_options else {}
    suggestions={'mode':'historical','latitude':-38.32405165395786,'longitude':144.31739364327652,'radius_km':30,
        'product':'premium_diesel',**defaults}
    for key in ('fresh_seconds','expire_seconds'):
        if key in suggestions:suggestions[key]=str(suggestions[key])
    errors={}
    if user_input is not None:
        try:
            if set(user_input)!={'mode','latitude','longitude','radius_km','fresh_seconds','expire_seconds','product'}:
                raise ValueError('unsupported_settings')
            if type(user_input['product']) is not str or user_input['product']!='premium_diesel':raise ValueError('unsupported_product')
            settings=snapshot_api().Settings(user_input['mode'],seconds(user_input['fresh_seconds']),seconds(user_input['expire_seconds']),
                flow._offline_acquired,user_input['latitude'],user_input['longitude'],user_input['radius_km'])
        except Exception:
            errors['base']='invalid_offline_settings'
        else:
            options={**(dict(flow.config_entry.options) if flow._offline_options else {'radius_km':DEFAULT_RADIUS_KM}),
                'offline_snapshot':flow._offline_config.public(),'development_snapshot':settings.public()}
            if flow._offline_options:return flow.async_create_entry(title='',data=options)
            flow._abort_if_unique_id_configured()
            return flow.async_create_entry(title='FPA offline snapshot resources',data={'kind':'owner',
                'schema_version':SCHEMA_VERSION,'resource_id':uuid4().hex},options=options)
    from .fuel_names import label,overrides
    names=overrides(dict(flow.config_entry.options).get('fuel_display_names')) if flow._offline_options else None
    schema={field('product',suggestions):choice([selector.SelectOptionDict(value='premium_diesel',label=label('premium_diesel',names))]),
        field('mode',suggestions):choice([selector.SelectOptionDict(value='historical',label='Historical at original acquisition'),
            selector.SelectOptionDict(value='current',label='Current-as-of delayed cache (expiry enforced)')]),
        **{field(k,suggestions):number() for k in ('latitude','longitude','radius_km')},
        **{field(k,suggestions):text() for k in ('fresh_seconds','expire_seconds')}}
    return flow.async_show_form(step_id='offline_settings',data_schema=vol.Schema(schema),errors=errors)

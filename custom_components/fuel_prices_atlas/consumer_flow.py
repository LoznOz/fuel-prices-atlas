"""Native consumer setup. Preferences never acquire data or change price policy."""
from uuid import uuid4
import voluptuous as vol
from homeassistant.config_entries import OptionsFlow
from homeassistant.helpers import selector
from .const import DOMAIN, OWNER_UNIQUE_ID, SCHEMA_VERSION
from .data import runtime
from .fuel_names import DEFAULTS, label, overrides
from . import consumer_settings as model
from .core_bridge import beta_available
from .consumer_diagnostics import observe
from .startup import async_ready,LOGGER
from .flow_presentation import OWNER_TITLE,provider_label,credential_copy


ACCESS_LABELS={
    model.AccessState.REQUIRED:'Access details required',
    model.AccessState.CONFIGURED:'Access details already configured',
    model.AccessState.ATTENTION:'Access needs attention',
    model.AccessState.NO_ACCOUNT:'No account required',
    model.AccessState.UNSUPPORTED:'Access not yet supported',
}
STATUS_LABELS={'operational':'Operational provider connection',
    'configured':'Credentials saved; live acquisition not asserted',
    'setup_required':'Provider connection setup required',
    'preview':'Development preview', 'unavailable':'Not yet available'}


def availability(flow,code):
    """Reviewed connector metadata only; fixtures never establish connectivity."""
    state=runtime(flow.hass)
    definitions=[d for d in state.definitions if code in d.regions]
    if state.validator is not None and len(definitions)==1:
        definition=definitions[0]
        from .local_installation import KEY
        if KEY in flow.hass.data and any(e.data.get('kind')=='provider' and
            e.data.get('service')==definition.service for e in flow.hass.config_entries.async_entries(DOMAIN)):
            return 'configured'
        if definition.service in state.connections.values():
            return 'configured' if KEY in flow.hass.data else 'operational'
        # Managed setup is independent of retained snapshots. Historical evidence
        # must never route an ordinary registered connection into developer UX.
        if KEY in flow.hass.data:return 'setup_required'
    from .provider_runtime import HOST as PROVIDER_HOST
    if PROVIDER_HOST in flow.hass.data and code in flow.hass.data[PROVIDER_HOST].snapshots:return 'preview'
    from .fuelcheck_runtime import HOST as FAMILY_HOST
    if FAMILY_HOST in flow.hass.data and ('TAS' if code=='TAS' else 'NSW' if code in ('NSW','ACT') else None) in flow.hass.data[FAMILY_HOST].scheduler.datasets:return 'preview'
    if state.validator is not None and len(definitions)==1:return 'setup_required'
    # Only VIC has an admitted offline preview in this package. Other offline
    # adapters do not become consumer connections or previews by their presence.
    from .local_installation import KEY
    existing=owner(flow)
    if code=='VIC' and beta_available() and (KEY not in flow.hass.data or
        existing is not None and 'offline_snapshot' in existing.options):return 'preview'
    return 'unavailable'


def choice(values):
    return selector.SelectSelector(selector.SelectSelectorConfig(
        options=[selector.SelectOptionDict(value=k,label=v) for k,v in values.items()],
        mode=selector.SelectSelectorMode.DROPDOWN))


def required(key,default=None):
    return vol.Required(key) if default is None else vol.Required(key,default=default)


def owner(flow):
    if isinstance(flow,OptionsFlow):return flow.config_entry
    explicit=getattr(flow,'_consumer_entry',None)
    if explicit is not None:return explicit
    return next((e for e in flow.hass.config_entries.async_entries(DOMAIN)
                 if e.data.get('kind')=='owner' and e.unique_id==OWNER_UNIQUE_ID),None)


def access_summary(flow,code):
    """Only connector registration/status metadata, never credential contents."""
    state=runtime(flow.hass)
    definitions=[d for d in state.definitions if code in d.regions]
    definition=definitions[0] if len(definitions)==1 else None
    implemented=definition is not None and state.validator is not None
    saved=False;validated=False
    if definition is not None:
        for entry in flow.hass.config_entries.async_entries(DOMAIN):
            if entry.data.get('kind')=='provider' and entry.data.get('service')==definition.service:
                saved=True
                # Populated only after the accepted connector validation succeeds.
                validated |= state.connections.get(entry.entry_id)==definition.service
    from .local_installation import KEY
    if KEY in flow.hass.data and definition is not None:
        install=flow.hass.data[KEY]
        validated=install.status(install.provider(definition.service))['credentials_validated']
    status=model.access_state(implemented=implemented,
        requires_account=bool(definition.credential_fields) if definition else None,
        saved_connection=saved,validated_connection=validated)
    available=availability(flow,code)
    jurisdiction=model.JURISDICTIONS[code]
    guidance=(f'Fuel-price services for {jurisdiction} are not yet supported by FPA.'
        if available=='unavailable' else
        'Set up the registered provider through the native connection flow. '
        'Credential validation is a real charged request and requires separately authorised acquisition. '
        'After saving the connection, continue to fuel-search preferences. '
        'Owner options can review cached evidence without credentials.'
        if available=='setup_required' else
        'This development preview uses cached evidence or labelled synthetic demonstration data. '
        'It does not connect to fuel-price services. Continue to save preferences '
        'for the preview only. Live pump price & availability are not confirmed.'
        if available=='preview' else
        'Your provider connection is ready. Continue to choose your preferences.')
    from .local_installation import KEY
    if KEY in flow.hass.data and available in ('setup_required','configured'):
        guidance=('Save your credentials using masked Home Assistant fields. Setup does not send an API or OAuth request. '
            'Acquisition stays disabled until an explicit finite provider grant and enable switch are configured. '
            'After saving, continue to fuel, radius and fixed Home preferences. '
            'Live pump price & availability are not confirmed.')
        if available=='configured':
            guidance=('Credentials are saved; no live validation is asserted. Continue to choose fuel, radius and fixed Home. '
                'Continuing does not send an API or OAuth request. Acquisition requires its separate reviewed finite grant and enable switch. '
                'The FPA panel shows current acquisition and credential-validation status separately. Live pump price & availability are not confirmed.')
    access_label=ACCESS_LABELS[status]
    if KEY in flow.hass.data and definition is not None:
        if not definition.credential_fields:
            guidance='No credentials are required. Saving a connection does not validate prices, enable acquisition or establish reuse permission. Review source conditions and Routine Updates; updates remain OFF until authorised.'
        else:
            guidance=guidance.replace('fixed Home preferences','Home Assistant Home').replace('fuel, radius and fixed Home','fuel, radius and Home Assistant Home')
            guidance=guidance.replace('an explicit finite provider grant and enable switch are configured','authorised source use and Routine Updates are configured')
            guidance=guidance.replace('its separate reviewed finite grant and enable switch','separate reviewed authorisation and Routine Updates')
        if saved and not validated and definition.credential_fields:access_label='Credentials saved; not yet validated'
    return {'access_status':access_label, 'guidance':guidance,
        'provider':provider_label(definition,(code,)) if definition else jurisdiction,
        'jurisdiction':jurisdiction, 'status':STATUS_LABELS[available],
        'setup_action':credential_copy(definition,(code,))['setup_action'] if definition else 'Set up connection'}



@observe('begin')
async def begin(flow,*,add=False,entry=None):
    if not await async_ready(flow.hass):return flow.async_abort(reason='setup_failed')
    owners=[e for e in flow.hass.config_entries.async_entries(DOMAIN) if e.data.get('kind')=='owner']
    if len(owners)>1:
        LOGGER.warning('FPA multiple owner entries detected; all identities retained; manual review required')
        return flow.async_abort(reason='duplicate_owners')
    if entry is not None:flow._consumer_entry=entry
    current=owner(flow)
    value=current.options.get(model.OPTION) if current else None
    try:previous=model.Preferences.parse(value) if value is not None else None
    except ValueError:return flow.async_abort(reason='unsupported_schema')
    flow._consumer_previous=previous
    flow._consumer_add=add and previous is not None
    flow._consumer_country=previous.country if previous else None
    return await jurisdiction_step(flow) if flow._consumer_add else await country_step(flow)


async def resume_setup(flow, data):
    """Resume after a native provider save, without repeating country/coverage."""
    if (type(data) is not dict or set(data) != {
            'connection_entry_id', 'country', 'jurisdiction', 'coverage'}
            or type(data['connection_entry_id']) is not str
            or type(data['country']) is not str
            or type(data['jurisdiction']) is not str
            or data['country'] not in model.COUNTRIES
            or data['jurisdiction'] not in model.JURISDICTIONS
            or type(data['coverage']) is not list or not data['coverage']
            or any(type(code) is not str
                   for code in data['coverage'])
            or len(set(data['coverage'])) != len(data['coverage'])
            or data['jurisdiction'] not in data['coverage']):
        return flow.async_abort(reason='unsupported_schema')
    supported = await flow.hass.async_add_executor_job(supported_coverage, runtime(flow.hass).definitions)
    if any(code not in supported for code in data['coverage']):
        return flow.async_abort(reason='unsupported_schema')
    entry = flow.hass.config_entries.async_get_entry(data['connection_entry_id'])
    definition = runtime(flow.hass).definition(entry.data.get('service')) if entry else None
    if (entry is None or entry.data.get('kind') != 'provider' or definition is None
            or data['jurisdiction'] not in definition.regions):
        return flow.async_abort(reason='no_approved_providers')
    initial = await begin(flow)
    if initial['type'] == 'abort':
        return initial
    previous = flow._consumer_previous
    if previous is not None and previous.country != data['country']:
        return flow.async_abort(reason='unsupported_country')
    flow._consumer_country = data['country']
    flow._consumer_jurisdiction = data['jurisdiction']
    flow._consumer_add = previous is not None
    flow._onboarding_connection = entry.entry_id
    flow._onboarding_coverage = tuple(data['coverage'])
    return await plan_connections(flow)


def supported_coverage(definitions):
    from .provider_onboarding import catalog
    return {code for item in catalog(definitions)
            for code in item['regions'] if code in model.JURISDICTIONS}


async def plan_connections(flow):
    """Save each independent connection once; shared coverage reuses its entry."""
    definitions = runtime(flow.hass).definitions
    entries = flow.hass.config_entries.async_entries(DOMAIN)
    for code in flow._onboarding_coverage:
        matching = [d for d in definitions if code in d.regions]
        if len(matching) != 1:
            return flow.async_abort(reason='no_approved_providers')
        definition = matching[0]
        configured = [e for e in entries if e.data.get('kind') == 'provider'
                      and e.data.get('service') == definition.service]
        if len(configured) > 1:
            return flow.async_abort(reason='duplicate_connections')
        if configured:
            from .resource_schema import connection, SchemaError
            try:
                connection(configured[0].data)
            except SchemaError:
                return flow.async_abort(reason='unsupported_schema')
        if not configured:
            flow._consumer_jurisdiction = code
            flow._onboarding_credentials = True
            regions = [r for r in flow._onboarding_coverage if r in definition.regions]
            return await flow.async_step_provider({'regions': regions})
    flow._consumer_jurisdiction = flow._onboarding_coverage[0]
    if flow._consumer_previous is not None:
        value = flow._consumer_previous
        for code in flow._onboarding_coverage:
            value = model.add_jurisdiction(value, code)
        return await finish(flow, value)
    return await defaults_step(flow)


@observe('country_step')
async def country_step(flow, user_input=None):
    errors = {}
    supported = await flow.hass.async_add_executor_job(supported_coverage, runtime(flow.hass).definitions)
    if user_input is not None:
        if (type(user_input) is not dict or set(user_input) != {'country', 'jurisdictions'}
                or type(user_input['country']) is not str
                or user_input['country'] not in model.COUNTRIES
                or type(user_input['jurisdictions']) is not list
                or not user_input['jurisdictions']
                or any(type(code) is not str or code not in supported
                       for code in user_input['jurisdictions'])
                or len(set(user_input['jurisdictions'])) != len(user_input['jurisdictions'])):
            errors['base'] = 'invalid_coverage'
        else:
            flow._consumer_country = user_input['country']
            flow._onboarding_coverage = tuple(user_input['jurisdictions'])
            return await plan_connections(flow)
    suggested = flow._consumer_country or model.country_suggestion(flow.hass.config.country)
    previous = flow._consumer_previous
    selected = [code for code in previous.jurisdictions if code in supported] if previous else []
    return flow.async_show_form(step_id='consumer_country', errors=errors,
        data_schema=vol.Schema({required('country', suggested): choice(model.COUNTRIES),
            required('jurisdictions', selected): selector.SelectSelector(
                selector.SelectSelectorConfig(multiple=True,
                    options=[selector.SelectOptionDict(value=code, label=model.JURISDICTIONS[code])
                             for code in model.JURISDICTIONS if code in supported]))}))


@observe('jurisdiction_step')
async def jurisdiction_step(flow,user_input=None):
    errors={}
    if user_input is not None:
        try:
            if not isinstance(user_input,dict) or set(user_input)!={'jurisdiction'}:raise ValueError
            flow._consumer_jurisdiction=model.jurisdiction(user_input['jurisdiction'])
            flow._consumer_preview_confirmed=False
        except (ValueError,TypeError):errors['base']='invalid_jurisdiction'
        else:return await access_step(flow)
    previous=flow._consumer_previous
    suggested=previous.initial_jurisdiction if previous and not flow._consumer_add else None
    configured=', '.join(model.JURISDICTIONS[k] for k in previous.jurisdictions) if previous else 'None yet'
    # An unavailable jurisdiction is not an Add-provider selection. Keep the
    # legacy step route and persisted values readable without advertising it.
    statuses={k:availability(flow,k) for k in model.JURISDICTIONS}
    labels={k:f'{name} — {STATUS_LABELS[statuses[k]]}' for k,name in model.JURISDICTIONS.items()
            if statuses[k]!='unavailable'}
    return flow.async_show_form(step_id='consumer_jurisdiction',errors=errors,
        description_placeholders={'configured':configured},
        data_schema=vol.Schema({required('jurisdiction',suggested):choice(labels)}))


@observe('access_step')
async def access_step(flow,user_input=None):
    status=availability(flow,flow._consumer_jurisdiction)
    summary=access_summary(flow,flow._consumer_jurisdiction)
    if status=='unavailable':
        return flow.async_show_menu(step_id='consumer_unavailable',
            description_placeholders=summary,menu_options=['consumer_jurisdiction'])
    if status=='preview':
        menu=['consumer_preview','consumer_jurisdiction']
        if not isinstance(flow,OptionsFlow) and any(flow._consumer_jurisdiction in d.regions for d in runtime(flow.hass).definitions):menu.insert(1,'consumer_connect')
        return flow.async_show_menu(step_id='consumer_access',
            description_placeholders=summary,
            menu_options=menu)
    if status=='setup_required':
        return flow.async_show_menu(step_id='consumer_connection',description_placeholders=summary,
            menu_options=['consumer_connect','consumer_jurisdiction','help'])
    return await continue_access(flow)


@observe('preview_step')
async def preview_step(flow,user_input=None):
    if availability(flow,flow._consumer_jurisdiction)!='preview':
        return await access_step(flow)
    flow._consumer_preview_confirmed=True
    return await continue_access(flow)


async def continue_access(flow):
    if flow._consumer_add:
        return await finish(flow,model.add_jurisdiction(flow._consumer_previous,flow._consumer_jurisdiction))
    return await defaults_step(flow)


def ha_home(flow):
    try:return model.Home(flow.hass.config.latitude,flow.hass.config.longitude,'ha_copy')
    except (ValueError,TypeError,AttributeError):return None


def home_summary(previous,available):
    if previous:
        return ('Saved FPA Home — a fixed copy of Home Assistant Home.'
            if previous.home.origin=='ha_copy' else 'Saved FPA Home — the location chosen on the map.')
    return ('Home Assistant Home — a fixed copy will be saved.' if available else
        'Home Assistant Home is unavailable. Choose a location on the map.')


@observe('defaults_step')
async def defaults_step(flow,user_input=None):
    from .local_installation import KEY
    if KEY in flow.hass.data:
        from .home_compatibility import authoritative_defaults
        return await authoritative_defaults(flow,user_input)
    errors={};previous=flow._consumer_previous
    current=owner(flow)
    names=overrides(current.options.get('fuel_display_names')) if current else None
    available_home=ha_home(flow)
    suggestions={'fuel_type':previous.fuel_type if previous else 'premium_diesel',
        'search_radius_km':previous.search_radius_km if previous else model.DEFAULT_SEARCH_RADIUS_KM,
        'home_choice':'keep' if previous else 'ha_home' if available_home else 'manual'}
    choices={'ha_home':'Use Home Assistant Home','manual':'Choose another location'}
    if previous:choices={'keep':'Keep configured FPA Home',**choices}
    if user_input is not None:
        try:
            if not isinstance(user_input,dict) or set(user_input)!={'fuel_type','search_radius_km','home_choice'}:raise ValueError
            product=user_input['fuel_type'];radius=model.number(user_input['search_radius_km'])
            if type(product) is not str or product not in DEFAULTS or radius<=0:raise ValueError
            home_choice=user_input['home_choice']
            if type(home_choice) is not str or home_choice not in choices:raise ValueError
            flow._consumer_fuel=product;flow._consumer_radius=radius
            if home_choice=='manual':return await home_step(flow)
            if home_choice=='ha_home' and available_home is None:
                errors['base']='ha_home_unavailable'
            else:
                home=previous.home if home_choice=='keep' else available_home
                return await finish(flow,preferences(flow,home))
        except (ValueError,TypeError,KeyError):
            errors['base']='invalid_consumer_settings'
            if isinstance(user_input,dict):suggestions.update({k:v for k,v in user_input.items() if k in suggestions})
    return flow.async_show_form(step_id='consumer_defaults',errors=errors,
        description_placeholders={'home_summary':home_summary(previous,available_home)},
        data_schema=vol.Schema({required('fuel_type',suggestions['fuel_type']):choice({k:label(k,names) for k in DEFAULTS}),
            required('search_radius_km',suggestions['search_radius_km']):selector.NumberSelector(
                selector.NumberSelectorConfig(mode=selector.NumberSelectorMode.BOX,min=0,step='any',unit_of_measurement='km')),
            required('home_choice',suggestions['home_choice']):choice(choices)}))


def preferences(flow,home):
    previous=flow._consumer_previous
    jurisdictions=previous.jurisdictions if previous else ()
    code=flow._consumer_jurisdiction
    for selected in getattr(flow, '_onboarding_coverage', (code,)):
        if selected not in jurisdictions:jurisdictions=(*jurisdictions,selected)
    return model.Preferences(flow._consumer_country,code,jurisdictions,
        flow._consumer_fuel,flow._consumer_radius,home)


@observe('home_step')
async def home_step(flow,user_input=None):
    errors={}
    if user_input is not None:
        try:
            if not isinstance(user_input,dict) or set(user_input)!={'home'}:raise ValueError
            value=user_input['home']
            if not isinstance(value,dict) or set(value)!={'latitude','longitude'}:raise ValueError
            home=model.Home(value['latitude'],value['longitude'],'manual')
        except (ValueError,TypeError,KeyError):errors['base']='invalid_home'
        else:return await finish(flow,preferences(flow,home))
    current=flow._consumer_previous.home if flow._consumer_previous else ha_home(flow)
    default={'latitude':current.latitude,'longitude':current.longitude} if current else None
    return flow.async_show_form(step_id='consumer_home',errors=errors,
        data_schema=vol.Schema({required('home',default):selector.LocationSelector(
            selector.LocationSelectorConfig(radius=False))}))


@observe('finish')
async def finish(flow,value):
    if not await async_ready(flow.hass):return flow.async_abort(reason='setup_failed')
    status=availability(flow,flow._consumer_jurisdiction)
    if status=='unavailable' or (status=='preview' and not getattr(flow,'_consumer_preview_confirmed',False)):
        return flow.async_abort(reason='jurisdiction_unavailable')
    current=owner(flow)
    options={**(dict(current.options) if current else {}),model.OPTION:value.public(),
             'radius_km':value.search_radius_km}
    from .local_installation import KEY
    if KEY in flow.hass.data:options['fuelcheck_family_review']={'version':1,'enabled':True}
    if isinstance(flow,OptionsFlow):return flow.async_create_entry(title='',data=options)
    from .initial_activation import PENDING, activate
    pending = getattr(flow, 'context', {}).get(PENDING, ())
    if current:
        flow.hass.config_entries.async_update_entry(current,options=options)
        if pending:
            return flow.async_abort(reason='consumer_activation_finished',
                description_placeholders={'activation_summary': await activate(flow.hass, current, pending)})
        return flow.async_abort(reason='consumer_settings_saved')
    await flow.async_set_unique_id(OWNER_UNIQUE_ID)
    flow._abort_if_unique_id_configured()
    presentation = {'description': 'initial_activation'} if pending else {}
    return flow.async_create_entry(title=OWNER_TITLE,data={'kind':'owner',
        'schema_version':SCHEMA_VERSION,'resource_id':uuid4().hex},options=options, **presentation)



class ConsumerFlowMixin:
    async def async_step_consumer_connect(self,user_input=None):
        code=self._consumer_jurisdiction
        if len([d for d in runtime(self.hass).definitions if code in d.regions])!=1:return self.async_abort(reason='no_approved_providers')
        if isinstance(self,OptionsFlow):
            # A native owner OptionsFlow cannot create a separate provider entry.
            # Keep secrets out of owner options; explain the native Add flow.
            if user_input is not None:return await jurisdiction_step(self)
            return self.async_show_form(step_id='consumer_connection_setup',data_schema=vol.Schema({}),
                description_placeholders=access_summary(self,code))
        return await self.async_step_provider({'regions':[code]})
    async def async_step_consumer_connection_setup(self,user_input=None):return await self.async_step_consumer_connect(user_input)
    async def async_step_consumer_connection(self,user_input=None):return await access_step(self,user_input)
    async def async_step_consumer_country(self,user_input=None):return await country_step(self,user_input)
    async def async_step_consumer_jurisdiction(self,user_input=None):return await jurisdiction_step(self,user_input)
    async def async_step_consumer_access(self,user_input=None):return await access_step(self,user_input)
    async def async_step_consumer_unavailable(self,user_input=None):return await access_step(self,user_input)
    async def async_step_consumer_access_ready(self,user_input=None):return await access_step(self,user_input)
    async def async_step_consumer_preview(self,user_input=None):return await preview_step(self,user_input)
    async def async_step_consumer_defaults(self,user_input=None):return await defaults_step(self,user_input)
    async def async_step_consumer_home(self,user_input=None):return await home_step(self,user_input)
    async def async_step_preferences(self,user_input=None):
        initial = await begin(self)
        if initial['type'] == 'abort' or self._consumer_previous is None:
            return initial
        self._consumer_country = self._consumer_previous.country
        self._consumer_jurisdiction = self._consumer_previous.initial_jurisdiction
        return await defaults_step(self)
    async def async_step_add_jurisdiction(self,user_input=None):return await begin(self,add=True)
    async def async_step_help(self,user_input=None):
        if user_input is not None:return await self.async_step_init()
        return self.async_show_form(step_id='help',data_schema=vol.Schema({}),
            description_placeholders={'documentation_url': 'https://github.com/LoznOz/fuel-prices-atlas/blob/main/docs/user/PROVIDERS.md'})

"""Architecture B: independent connections and a separate durable owner."""

from uuid import uuid4
import asyncio

import voluptuous as vol
from homeassistant.config_entries import ConfigFlow, OptionsFlow, FlowType, SOURCE_USER
from homeassistant.core import callback
from homeassistant.helpers import selector

from . import resource_schema as schema
from .const import DEFAULT_RADIUS_KM, DOMAIN, LOCATION_TYPE, OWNER_UNIQUE_ID, SCHEMA_VERSION
from .data import ValidationFailure, runtime
from .resource_flow import SavedLocationFlow
from .core_bridge import beta_available
from .consumer_flow import ConsumerFlowMixin, begin as begin_consumer
from .startup import async_ready
from .flow_presentation import OWNER_TITLE,connection_title,completion_key,credential_copy,completion_copy


def developer_tools(hass,entry=None):
    # Existing explicit offline entries remain manageable. New managed local
    # installations do not advertise or accept the historical VIC workflow.
    from .local_installation import KEY
    return beta_available() and (DOMAIN in hass.config.components and KEY not in hass.data or
        entry is not None and 'offline_snapshot' in entry.options)


def region_selector(regions):
    return selector.SelectSelector(selector.SelectSelectorConfig(options=sorted(regions), multiple=True))


def radius_selector():
    return selector.NumberSelector(selector.NumberSelectorConfig(mode=selector.NumberSelectorMode.BOX,
                                                                  step="any", unit_of_measurement="km"))


class FPAConfigFlow(ConsumerFlowMixin, ConfigFlow, domain=DOMAIN):
    VERSION = 1
    MINOR_VERSION = 1

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        return FPAOptionsFlow()

    @classmethod
    @callback
    def async_get_supported_subentry_types(cls, config_entry):
        return {LOCATION_TYPE: SavedLocationFlow} if config_entry.data.get("kind") == "owner" else {}

    async def async_step_user(self, user_input=None):
        if user_input:
            from .consumer_flow import resume_setup
            return await resume_setup(self, user_input)
        return await begin_consumer(self)

    async def async_on_create_entry(self, result):
        """Continue through supported HA flows after HA has saved the entry.

        Only entry identities and selected geography cross this boundary.
        Credentials stay solely in the independently created provider entry.
        No callback validates, grants or dispatches a provider request.
        """
        entry = result['result']
        coverage = getattr(self, '_onboarding_coverage', ())
        if entry.data.get('kind') == 'owner' and coverage:
            following = await self._onboarding_options(entry)
            if following is not None and 'flow_id' in following:
                result['next_flow'] = (FlowType.OPTIONS_FLOW, following['flow_id'])
        elif (entry.data.get('kind') == 'provider'
                and getattr(self, '_consumer_country', None)
                and getattr(self, '_consumer_jurisdiction', None)):
            following = await self.hass.config_entries.flow.async_init(DOMAIN,
                context={'source': SOURCE_USER}, data={
                    'connection_entry_id': entry.entry_id,
                    'country': self._consumer_country,
                    'jurisdiction': self._consumer_jurisdiction,
                    'coverage': list(getattr(self, '_onboarding_coverage',
                                             (self._consumer_jurisdiction,)))})
            if 'flow_id' in following:
                result['next_flow'] = (FlowType.CONFIG_FLOW, following['flow_id'])
            elif following.get('reason') == 'consumer_settings_saved':
                from .consumer_flow import owner
                current = owner(self)
                following = await self._onboarding_options(current) if current else None
                if following is not None and 'flow_id' in following:
                    result['next_flow'] = (FlowType.OPTIONS_FLOW, following['flow_id'])
        return result

    async def _onboarding_options(self, owner):
        selected = []
        entries = self.hass.config_entries.async_entries(DOMAIN)
        for code in getattr(self, '_onboarding_coverage', ()):
            definitions = [d for d in runtime(self.hass).definitions if code in d.regions]
            if len(definitions) != 1:
                continue
            matching = [e for e in entries if e.data.get('kind') == 'provider'
                        and e.data.get('service') == definitions[0].service]
            if len(matching) == 1 and matching[0].entry_id not in selected:
                selected.append(matching[0].entry_id)
        if not selected:
            return None
        return await self.hass.config_entries.options.async_init(selected[0], context={
            'source': SOURCE_USER, 'fpa_onboarding': True,
            'fpa_onboarding_remaining': selected[1:], 'fpa_onboarding_owner': owner.entry_id})

    async def async_step_development(self, user_input=None):
        if not developer_tools(self.hass):return self.async_abort(reason='development_only')
        if not runtime(self.hass).definitions and runtime(self.hass).snapshot_factory is None and not beta_available():
            return self.async_abort(reason="no_approved_providers")
        menu=(["provider", "owner"] if runtime(self.hass).definitions else ["owner"] if runtime(self.hass).snapshot_factory is not None else [])
        if beta_available():menu.append('offline_source')
        return self.async_show_menu(step_id="development", menu_options=menu)

    async def async_step_offline_source(self,user_input=None):
        if not developer_tools(self.hass):return self.async_abort(reason='development_only')
        from .offline_flow import source_step
        return await source_step(self,user_input)

    async def async_step_offline_settings(self,user_input=None):
        if not developer_tools(self.hass):return self.async_abort(reason='development_only')
        from .offline_flow import settings_step
        return await settings_step(self,user_input)

    async def async_step_provider(self, user_input=None):
        state = runtime(self.hass)
        regions = {r for p in state.definitions for r in p.regions}
        errors = {}
        if user_input is not None:
            chosen = user_input.get("regions", [])
            services = [p for p in state.definitions if set(chosen) <= set(p.regions)]
            if not chosen or not set(chosen) <= regions or len(services) != 1:
                errors["base"] = "choose_one_service"
            else:
                self._service = services[0].service
                self._regions = list(chosen)
                await self.async_set_unique_id(f"provider:{self._service}")
                existing = next((e for e in self._async_current_entries()
                                 if e.unique_id == self.unique_id), None)
                if existing:
                    try:
                        schema.connection(existing.data)
                    except schema.SchemaError:
                        return self.async_abort(reason="unsupported_schema")
                    self._reuse_entry = existing
                    return await self.async_step_reuse_connection()
                return await self.async_step_credentials()
        return self.async_show_form(step_id="provider", errors=errors,
                                    data_schema=vol.Schema({vol.Required("regions"): region_selector(regions)}))

    async def async_step_reuse_connection(self, user_input=None):
        if user_input is not None:
            entry = self._reuse_entry
            return self.async_abort(reason="connection_reused", description_placeholders=
                credential_copy(runtime(self.hass).definition(entry.data['service']),self._regions))
        return self.async_show_form(step_id="reuse_connection", data_schema=vol.Schema({}),
            description_placeholders=credential_copy(runtime(self.hass).definition(self._service),self._regions))

    def _credential_schema(self, service):
        definition = runtime(self.hass).definition(service)
        if definition is None:
            return vol.Schema({})
        # No secret values are used as defaults or title/description placeholders.
        return vol.Schema({vol.Required(key): selector.TextSelector(selector.TextSelectorConfig(
            type=selector.TextSelectorType.PASSWORD)) for key in definition.credential_fields})

    async def _validate(self, service, values):
        try:
            return await runtime(self.hass).validate(service, values), None
        except ValidationFailure as error:
            return None, error.reason
        except Exception:
            return None, "validation_failed"

    def _active(self):
        return any(p["flow_id"] == self.flow_id for p in self.hass.config_entries.flow.async_progress())

    async def async_step_credentials(self, user_input=None):
        if not await async_ready(self.hass):return self.async_abort(reason='setup_failed')
        errors = {}
        if user_input is not None:
            result, error = await self._validate(self._service, user_input)
            if not self._active():
                return self.async_abort(reason="cancelled")
            if error:
                errors["base"] = error
            else:
                self._abort_if_unique_id_configured()
                connection_id = uuid4().hex
                runtime(self.hass).accepted[connection_id] = result
                definition=runtime(self.hass).definition(self._service)
                return self.async_create_entry(title=connection_title(definition),
                    description=completion_key(definition),
                    description_placeholders=completion_copy(self.hass,definition,self._regions),
                    data={"kind": "provider", "schema_version": SCHEMA_VERSION,
                          "connection_id": connection_id, "service": self._service,
                          "account_id": result.account_id, "credentials": dict(user_input)},
                    options={"regions": self._regions})
        definition=runtime(self.hass).definition(self._service)
        return self.async_show_form(step_id="credentials", data_schema=self._credential_schema(self._service), errors=errors,
            description_placeholders=credential_copy(definition,self._regions))

    async def async_step_owner(self, user_input=None):
        await self.async_set_unique_id(OWNER_UNIQUE_ID)
        self._abort_if_unique_id_configured()
        if not runtime(self.hass).connections and runtime(self.hass).snapshot_factory is None:
            return self.async_abort(reason="no_working_provider")
        if user_input is not None:
            return self.async_create_entry(title=OWNER_TITLE, data={"kind": "owner",
                "schema_version": SCHEMA_VERSION, "resource_id": uuid4().hex}, options={"radius_km": DEFAULT_RADIUS_KM})
        return self.async_show_form(step_id="owner", data_schema=vol.Schema({}))

    async def async_step_reauth(self, entry_data):
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(self, user_input=None):
        return await self._repair(self._get_reauth_entry(), "reauth_confirm", user_input)

    async def async_step_reconfigure(self, user_input=None):
        entry=self._get_reconfigure_entry()
        if entry.data.get('kind')=='owner':return await begin_consumer(self,entry=entry)
        return await self._repair(self._get_reconfigure_entry(), "reconfigure", user_input)

    async def _repair(self, entry, step, values):
        if not await async_ready(self.hass):return self.async_abort(reason='setup_failed')
        if entry.data.get("kind") != "provider" or runtime(self.hass).definition(entry.data.get("service")) is None:
            return self.async_abort(reason="no_approved_providers")
        try:
            schema.connection(entry.data)
        except schema.SchemaError:
            return self.async_abort(reason="unsupported_schema")
        await self.async_set_unique_id(entry.unique_id)
        errors = {}
        if values is not None:
            from .local_installation import KEY
            from .fuelcheck_runtime import HOST
            from .fuelcheck_connection import SERVICE
            if KEY in self.hass.data:
                # Native reauth/reconfigure saves locally, even when a grant
                # exists. Validation must remain part of deliberate acquisition.
                result,error=await self._validate(entry.data['service'],values)
            elif entry.data['service']==SERVICE and HOST in self.hass.data:
                try:result=await asyncio.wait_for(self.hass.data[HOST].reauthenticate(entry,values),timeout=10);error=None
                except ValidationFailure as failure:result=None;error=failure.reason
                except Exception:result=None;error='validation_failed'
            else:
                from .provider_runtime import HOST as PROVIDER_HOST,SERVICES
                if entry.data['service'] in SERVICES.values() and PROVIDER_HOST in self.hass.data:
                    try:result=await asyncio.wait_for(self.hass.data[PROVIDER_HOST].reauthenticate(entry,values),timeout=10);error=None
                    except ValidationFailure as failure:result=None;error=failure.reason
                    except Exception:result=None;error='validation_failed'
                else:result,error=await self._validate(entry.data['service'],values)
            if not self._active():
                return self.async_abort(reason="cancelled")
            if not error and result.account_id != entry.data["account_id"]:
                error = "account_mismatch"
            if error:
                errors["base"] = error
            else:
                runtime(self.hass).accepted[entry.data["connection_id"]] = result
                # An explicit reason uses this integration's translation, rather
                # than HA's generic successful-reauthentication message.
                result=self.async_update_reload_and_abort(entry, data_updates={"credentials": dict(values)},
                    reason='reconfigure_successful' if step=='reconfigure' else 'reauth_successful',
                    reload_even_if_entry_is_unchanged=False)
                result['description_placeholders']=credential_copy(
                    runtime(self.hass).definition(entry.data['service']),entry.options.get('regions',()))
                return result
        definition=runtime(self.hass).definition(entry.data['service'])
        return self.async_show_form(step_id=step, data_schema=self._credential_schema(entry.data["service"]), errors=errors,
            description_placeholders=credential_copy(definition,entry.options.get('regions',())))


class FPAOptionsFlow(ConsumerFlowMixin, OptionsFlow):
    async def async_step_init(self, user_input=None):
        if not await async_ready(self.hass):return self.async_abort(reason='setup_failed')
        if self.config_entry.data.get("kind") == "provider":
            if self.context.get('fpa_onboarding'):
                return await self.async_step_routine_updates(user_input)
            return await self.async_step_provider_info(user_input)
        if self.context.get('fpa_onboarding_status'):
            return await self.async_step_readiness()
        menu=['preferences','home_only','add_jurisdiction','fuel_names','interface','readiness','backup_restore','help']
        from .local_installation import KEY as LOCAL
        if LOCAL in self.hass.data:menu.remove('home_only')
        from .nsw_consumer import FACTORY
        if callable(self.hass.data.get(FACTORY)):menu.append('nsw_review')
        from .fuelcheck_consumer import FACTORY as FAMILY_FACTORY
        if callable(self.hass.data.get(FAMILY_FACTORY)):menu.append('fuelcheck_review')
        if developer_tools(self.hass,self.config_entry):menu.append('development')
        return self.async_show_menu(step_id='init',menu_options=menu)

    async def async_step_readiness(self, user_input=None):
        from .native_status import summary
        return self.async_show_menu(step_id='readiness',
            description_placeholders={'summary': await summary(self.hass, self.config_entry)},
            menu_options=['refresh_readiness', 'finish_setup'])

    async def async_step_refresh_readiness(self, user_input=None):
        return await self.async_step_readiness()

    async def async_step_finish_setup(self, user_input=None):
        return self.async_create_entry(title='', data=dict(self.config_entry.options))

    async def _continue_onboarding(self, result):
        if result['type'] != 'create_entry' or not self.context.get('fpa_onboarding'):
            return result
        remaining = list(self.context.get('fpa_onboarding_remaining', ()))
        owner_id = self.context.get('fpa_onboarding_owner')
        following = None
        while remaining:
            identity = remaining.pop(0)
            entry = self.hass.config_entries.async_get_entry(identity)
            if entry is not None and entry.data.get('kind') == 'provider':
                following = await self.hass.config_entries.options.async_init(identity,
                    context={'source': SOURCE_USER, 'fpa_onboarding': True,
                        'fpa_onboarding_remaining': remaining,
                        'fpa_onboarding_owner': owner_id})
                break
        if following is None and owner_id:
            entry = self.hass.config_entries.async_get_entry(owner_id)
            if entry is not None and entry.data.get('kind') == 'owner':
                following = await self.hass.config_entries.options.async_init(owner_id,
                    context={'source': SOURCE_USER, 'fpa_onboarding_status': True})
        if following is not None and 'flow_id' in following:
            result['next_flow'] = (FlowType.OPTIONS_FLOW, following['flow_id'])
        return result

    async def async_step_backup_restore(self, user_input=None):
        from .fuelcheck_view import BACKUP_PANEL_REGISTERED

        if (self.config_entry.data.get('kind') != 'owner'
                or not self.hass.data.get(BACKUP_PANEL_REGISTERED)):
            return self.async_abort(reason='backup_restore_unavailable')
        # Use a normal HA navigation link. The flow carries no backup data.
        return self.async_abort(reason='backup_restore_link')

    async def async_step_interface(self, user_input=None):
        if self.config_entry.data.get("kind") != "owner":
            return self.async_abort(reason="no_working_provider")
        from .fuelcheck_view import PANEL_OPTION
        errors = {}
        if user_input is not None:
            if (type(user_input) is not dict or set(user_input) != {PANEL_OPTION}
                    or type(user_input[PANEL_OPTION]) is not bool):
                errors['base'] = 'invalid_interface_setting'
            else:
                return self.async_create_entry(title='', data={
                    **self.config_entry.options, PANEL_OPTION: user_input[PANEL_OPTION]})
        return self.async_show_form(step_id='interface', errors=errors,
            data_schema=vol.Schema({vol.Required(PANEL_OPTION,
                default=self.config_entry.options.get(PANEL_OPTION, True) is True): bool}))

    async def async_step_home_only(self,user_input=None):
        from .home_flow import step
        return await step(self,user_input)

    async def async_step_development(self,user_input=None):
        if not developer_tools(self.hass,self.config_entry):return self.async_abort(reason='development_only')
        return self.async_show_menu(step_id='development',menu_options=['offline_source'])

    async def async_step_fuelcheck_review(self,user_input=None):
        from .fuelcheck_consumer import options_step
        return await options_step(self,user_input)

    async def async_step_nsw_review(self,user_input=None):
        from .nsw_consumer import options_step
        return await options_step(self,user_input)

    async def async_step_legacy_defaults(self,user_input=None):
        try:
            schema.owner(self.config_entry.data)
            schema.defaults(self.config_entry.options)
        except schema.SchemaError:
            return self.async_abort(reason="unsupported_schema")
        errors = {}
        if user_input is not None:
            try:
                schema.owner(self.config_entry.data)
                if set(user_input) != {"radius_km"}:
                    raise schema.SchemaError("unsupported_schema")
                schema.positive_radius(user_input["radius_km"])
                updated = {**self.config_entry.options, **user_input}
                schema.defaults(updated)
                return self.async_create_entry(title="", data=updated)
            except (schema.SchemaError, KeyError):
                errors["base"] = "invalid_radius"
        return self.async_show_form(step_id="init", errors=errors, data_schema=vol.Schema({
            vol.Required("radius_km", default=self.config_entry.options.get("radius_km", DEFAULT_RADIUS_KM)): radius_selector()}))

    async def async_step_offline_source(self,user_input=None):
        if not developer_tools(self.hass,self.config_entry):return self.async_abort(reason='development_only')
        from .offline_flow import source_step
        return await source_step(self,user_input,options=True)

    async def async_step_fuel_names(self,user_input=None):
        from .fuel_names import options_step
        return await options_step(self,user_input)

    async def async_step_offline_settings(self,user_input=None):
        if not developer_tools(self.hass,self.config_entry):return self.async_abort(reason='development_only')
        from .offline_flow import settings_step
        return await settings_step(self,user_input)

    async def async_step_regions(self, user_input=None):
        # Retain the old step route, without exposing or rewriting legacy values.
        return await self.async_step_provider_info(user_input)

    async def async_step_provider_info(self, user_input=None):
        # Retain the historical route; displayed steps own their submissions.
        return await self.async_step_provider_settings(user_input)

    async def async_step_provider_settings(self, user_input=None):
        from .routine_policy import KEY as ROUTINE
        from .routine_options import provider
        if ROUTINE in self.hass.data and provider(self.config_entry) is not None:
            definition=runtime(self.hass).definition(self.config_entry.data.get('service'))
            from .flow_presentation import options_copy
            return self.async_show_menu(step_id='provider_settings',
                menu_options=['routine_updates','provider_details','routine_help'],
                description_placeholders=options_copy(definition))
        return await self.async_step_provider_details(user_input)

    async def async_step_routine_help(self,user_input=None):
        from .routine_options import help_step
        return await help_step(self,user_input)

    async def async_step_routine_updates(self,user_input=None):
        from .routine_options import step
        return await self._continue_onboarding(await step(self,user_input))

    async def async_step_wa_dormant(self,user_input=None):
        from .wa_support import options_step
        return await self._continue_onboarding(await options_step(self,user_input))

    async def async_step_provider_details(self,user_input=None):
        from .wa_support import SERVICE as WA_SERVICE
        if self.config_entry.data.get('service') == WA_SERVICE:
            return await self.async_step_wa_use(user_input)
        definition = runtime(self.hass).definition(self.config_entry.data.get("service"))
        if definition is None:
            return self.async_abort(reason="no_approved_providers")
        from .local_installation import KEY
        from . import provider_compliance as compliance
        installation=self.hass.data.get(KEY)
        if installation is not None:
            p=installation.provider(definition.service)
            pid=compliance.binding(p)
            if pid is not None and 'acknowledgement' in compliance.REGISTRY['policies'][pid]:
                return await self.async_step_provider_use(user_input)
        from .flow_presentation import options_copy
        copy={**credential_copy(definition,self.config_entry.options.get('regions',())),**options_copy(definition)}
        if user_input is not None:
            return self.async_abort(reason="provider_settings_unchanged",description_placeholders=copy)
        return self.async_show_form(step_id="provider_details",data_schema=vol.Schema({}),
            description_placeholders=copy)

    def _provider_options_copy(self):
        from .flow_presentation import options_copy
        return options_copy(runtime(self.hass).definition(self.config_entry.data['service']))

    async def async_step_wa_use(self, user_input=None):
        from .wa_support import confirmation_step
        return await confirmation_step(self, user_input)

    async def async_step_provider_use(self,user_input=None):
        from .local_installation import KEY
        from .provider_runtime import HOST
        from . import provider_compliance as compliance
        installation=self.hass.data.get(KEY)
        if installation is None:return self.async_abort(reason='no_approved_providers')
        p=installation.provider(self.config_entry.data['service']);pid=compliance.binding(p)
        policy=compliance.REGISTRY['policies'].get(pid,{})
        if 'acknowledgement' not in policy:return self.async_abort(reason='no_approved_providers')
        previous=installation.options[p].get('compliance',{})
        saved=compliance.review_for_entry(self.config_entry,pid)
        host=self.hass.data.get(HOST)
        if (any(c.get('authorisation') in ('terminated','revoked') for c in (previous,saved))
            or getattr(host,'states',{}).get(p,{}).get('status')=='invalid_auth'):
            return self.async_abort(reason='provider_use_stop_hold')
        owner=await self.hass.auth.async_get_owner()
        if owner is None or not owner.is_active:return self.async_abort(reason='provider_use_owner_unavailable')
        if any(c.get('owner_user_id',owner.id)!=owner.id for c in (previous,saved)):
            return self.async_abort(reason='provider_use_stop_hold')
        errors={}
        if user_input is not None:
            if type(user_input) is not dict or set(user_input)!={'acknowledge'} or user_input['acknowledge'] is not True:
                errors['base']='provider_use_confirmation_required'
            else:
                review=compliance.acknowledged_review(pid,self.config_entry,owner.id)
                from .provider_options import async_save_review
                try:
                    await async_save_review(self.hass,self.config_entry,review)
                except Exception:
                    errors['base']='provider_use_save_failed'
                else:
                    if getattr(self, '_routine_review_draft', None) is not None:
                        return await self.async_step_routine_updates()
                    return self.async_create_entry(title='',data=dict(self.config_entry.options))
        return self.async_show_form(step_id='provider_use',data_schema=vol.Schema({
            vol.Required('acknowledge',default=bool(saved) and compliance.reason(pid,saved,action='metadata') is None):bool}),errors=errors,
            description_placeholders={**self._provider_options_copy(),'provider':policy['source'],'licence_url':policy['licence_url'],
                'conditions':policy['acknowledgement']['text'],
                'review_prompt': ('Confirm saves acceptance for this connection and returns to your unsaved Routine updates draft. Review and submit that draft to apply settings.'
                    if getattr(self, '_routine_review_draft', None) is not None else '')})

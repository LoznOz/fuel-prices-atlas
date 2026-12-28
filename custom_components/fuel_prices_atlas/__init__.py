"""Native configuration foundation, independent of FuelCheck/client transport."""

from .startup_observer import import_stage, observed, phase, safe

with import_stage():
    import logging
    from time import perf_counter

    from homeassistant.config_entries import ConfigEntryState
    from homeassistant.const import Platform
    from homeassistant.exceptions import ConfigEntryAuthFailed, ConfigEntryError, ConfigEntryNotReady
    from homeassistant.helpers import issue_registry as ir

    from . import resource_schema as schema
    from .const import DOMAIN, LEGACY_DOMAIN, LOCATION_TYPE
    from .data import ValidationFailure, runtime
    from .flow_presentation import upgrade_title
    import voluptuous as vol

    # HA imports the component in its import executor. Load runtime dependencies
    # here so Config Flow/options/entry callbacks do not perform cold disk imports.
    from . import (local_installation, fuelcheck_runtime, provider_runtime,
        development_snapshot, development_view, offline_flow, multi_consumer,
        fuelcheck_view, nsw_view, sensor, provider_options, routine_runtime, routine_options,
        monitoring, home_compatibility, monitor_sensor, settings_restore)
    from .startup import elapsed, mark, report

CONFIG_SCHEMA = vol.Schema({vol.Optional(DOMAIN): vol.Any(None,dict)}, extra=vol.ALLOW_EXTRA)


@observed('component',root=True)
async def async_setup(hass, config):
    """Compose local or explicit legacy hosts; no acquisition by default."""
    if (LEGACY_DOMAIN in config or LEGACY_DOMAIN in hass.config.components
            or hass.config_entries.async_entries(LEGACY_DOMAIN)):
        logging.getLogger(__name__).error(
            "Remove the Fuel Prices Australia integration and its YAML configuration before setting up Atlas"
        )
        return False
    mark(hass,'component_configuration')
    try:
        await elapsed(hass,'settings_recovery',settings_restore.recover(hass))
        result=await elapsed(hass,'component_setup',_async_setup(hass,config))
    except Exception as error:
        category=report(hass,hass.data.get('_fpa_startup_stage','component_setup'),error)
        ir.async_create_issue(hass,DOMAIN,'local_storage',is_fixable=False,
            severity=ir.IssueSeverity.ERROR,translation_key='local_storage',
            translation_placeholders={'category':category})
        return False
    if result:mark(hass,'component_ready')
    return result


async def _async_setup(hass,config):
    options = config.get(DOMAIN)
    if options is None:options={}
    if not options or 'local_installation' in options:
        if options and set(options)!={'local_installation'}:
            raise ValueError('local_and_legacy_configuration_cannot_mix')
        from .local_installation import setup as setup_local
        await setup_local(hass,options.get('local_installation',{}))
        await routine_runtime.setup(hass)
        fuelcheck_view.register_panel(hass)
        safe(ir.async_delete_issue,hass,DOMAIN,'local_storage')
        return True
    if 'fuelcheck' in options:
        from .fuelcheck_runtime import setup as setup_fuelcheck
        await setup_fuelcheck(hass,options['fuelcheck'])
        options={k:v for k,v in options.items() if k!='fuelcheck'}
    if 'providers' in options:
        from .provider_runtime import setup as setup_providers
        await setup_providers(hass,options['providers'])
        options={k:v for k,v in options.items() if k!='providers'}
    if options:
        from .development_snapshot import setup
        await setup(hass, options)
    return True


def validate_entry(entry):
    if entry.version != 1 or entry.minor_version != 1:
        raise schema.SchemaError("unsupported_schema")
    schema.defaults(entry.options)
    from .routine_policy import OPTION as ROUTINE_OPTION,parse as routine_parse
    if ROUTINE_OPTION in entry.options:
        p=routine_options.provider(entry)
        if entry.data.get('kind')!='provider' or p is None:raise schema.SchemaError('unsupported_schema')
        try:routine_parse(p,entry.options[ROUTINE_OPTION])
        except (TypeError,ValueError):raise schema.SchemaError('unsupported_schema') from None
    from .nsw_consumer import OPTION, settings
    if OPTION in entry.options:
        try:
            if entry.data.get('kind')!='owner':raise ValueError()
            settings(entry.options)
        except ValueError:raise schema.SchemaError('unsupported_schema') from None
    from .fuelcheck_consumer import OPTION as FAMILY_OPTION,settings as family_settings
    if FAMILY_OPTION in entry.options:
        try:
            if entry.data.get('kind')!='owner':raise ValueError()
            family_settings(entry.options)
        except ValueError:raise schema.SchemaError('unsupported_schema') from None
    if 'consumer_preferences' in entry.options:
        try:
            from .consumer_settings import Preferences
            if entry.data.get('kind')!='owner':raise ValueError
            Preferences.parse(entry.options['consumer_preferences'])
        except (ValueError,TypeError):raise schema.SchemaError('unsupported_schema') from None
    try:
        from .fuel_names import overrides
        overrides(entry.options.get('fuel_display_names'))
    except ValueError:raise schema.SchemaError('unsupported_schema') from None
    if 'offline_snapshot' in entry.options:
        if entry.data.get('kind')!='owner':raise schema.SchemaError('unsupported_schema')
        try:
            from .offline_source import validate_options
            validate_options(entry.options)
        except Exception:raise schema.SchemaError('unsupported_schema') from None
    if entry.data.get("kind") == "owner":
        schema.owner(entry.data)
        resource_ids = set()
        for subentry in entry.subentries.values():
            if subentry.subentry_type != LOCATION_TYPE:
                raise schema.SchemaError("unsupported_schema")
            schema.location(subentry.data)
            resource_id = subentry.data["resource_id"]
            if resource_id in resource_ids or subentry.unique_id != resource_id:
                raise schema.SchemaError("unsupported_schema")
            resource_ids.add(resource_id)
    else:
        schema.connection(entry.data)
        if entry.subentries:
            raise schema.SchemaError("unsupported_schema")


@observed('entry',root=True)
async def async_setup_entry(hass, entry):
    started=perf_counter()
    stage='entry_provider' if entry.data.get('kind')=='provider' else 'entry_owner'
    try:
        result=await _async_setup_entry(hass,entry)
        if result and local_installation.KEY in hass.data:
            fuelcheck_view.register_panel(hass)
        timings=hass.data.setdefault('_fpa_measured_timings',{})
        timings['config_entry']=perf_counter()-started
        if stage=='entry_owner':timings['owner_entry_setup']=timings['config_entry']
        return result
    except (ConfigEntryAuthFailed,ConfigEntryNotReady,ConfigEntryError):
        raise
    except Exception as error:
        report(hass,stage,error)
    # Do not pass sensitive backend exception contexts to HA's default logger.
    raise ConfigEntryNotReady('FPA entry setup failed; see safe startup-stage error') from None


async def _async_setup_entry(hass,entry):
    try:
        validate_entry(entry)
    except schema.SchemaError:
        ir.async_create_issue(hass, DOMAIN, f"schema_{entry.entry_id}", is_fixable=False,
                              severity=ir.IssueSeverity.ERROR, translation_key="unsupported_schema")
        raise ConfigEntryError("Incompatible FPA configuration; saved data retained") from None
    ir.async_delete_issue(hass, DOMAIN, f"schema_{entry.entry_id}")
    upgrade_title(hass,entry)
    if entry.data["kind"] == "provider":
        state = runtime(hass)
        result = state.accepted.pop(entry.data["connection_id"], None)
        failure = None
        try:
            from .local_installation import KEY
            if KEY in hass.data:
                result=hass.data[KEY].restore_connection(entry)
            from .fuelcheck_runtime import HOST
            from .fuelcheck_connection import SERVICE
            if result is None and entry.data['service']==SERVICE and HOST in hass.data:
                result=hass.data[HOST].restore_connection(entry)
            from .provider_runtime import HOST as PROVIDER_HOST,SERVICES
            if result is None and entry.data['service'] in SERVICES.values() and PROVIDER_HOST in hass.data:
                result=hass.data[PROVIDER_HOST].restore_connection(entry)
            if result is None:
                result = await state.validate(entry.data["service"], entry.data["credentials"])
            if result.account_id != entry.data["account_id"]:
                raise ValidationFailure("unknown_account")
        except ValidationFailure as error:
            if error.reason in {"invalid_auth", "not_authorized"}:
                failure = ConfigEntryAuthFailed
            elif error.reason == "invalid_compliance_review":
                failure = ConfigEntryError
            else:
                failure = ConfigEntryNotReady
        except Exception as error:
            report(hass,'entry_provider_restore',error)
            failure = ConfigEntryNotReady
        if failure is not None:
            # Raise outside the handler: no sensitive backend exception context.
            raise failure("Provider validation requires attention")
        from .wa_support import SERVICE as WA_SERVICE, attach_entry as attach_wa_entry
        if entry.data['service'] == WA_SERVICE:
            await attach_wa_entry(hass, entry)
        state.connections[entry.entry_id] = entry.data["service"]
        entry.async_on_unload(entry.add_update_listener(provider_options.async_provider_updated))
    else:
        timings=hass.data.setdefault('_fpa_measured_timings',{})
        stage_started=perf_counter()
        if 'offline_snapshot' in entry.options:
            from .offline_source import validate_options,factory
            from .development_snapshot import setup
            config,settings=validate_options(entry.options)
            runtime(hass).snapshot_factory=factory(config)
            await setup(hass,{'development_sealed_snapshot':True,'settings':settings.public()},entry=entry)
            runtime(hass).snapshot_coordinator.offline_source_config=config
            from .fuel_names import configure
            await configure(hass,runtime(hass).snapshot_coordinator,entry.options)
        elif runtime(hass).snapshot_coordinator is not None:
            from .development_snapshot import restore_options
            await restore_options(hass, entry)
        from .nsw_consumer import setup as setup_nsw
        await elapsed(hass,'owner_nsw_cache_setup',setup_nsw(hass,entry))
        from .fuelcheck_consumer import setup as setup_family
        home_compatibility.preserve(hass,entry)
        await elapsed(hass,'owner_family_cache_setup',setup_family(hass,entry,startup_profile=True))
        timings['owner_cache_setup']=perf_counter()-stage_started
        from .fuelcheck_consumer import DATA as MONITOR_CACHE
        stage_started=perf_counter()
        if MONITOR_CACHE in hass.data:
            coordinator=await elapsed(hass,'owner_monitor_setup',monitoring.setup(hass,entry))
            timings['owner_initial_monitor_evaluation']=getattr(coordinator,'last_evaluation_seconds',None)
        timings['owner_monitor_setup']=perf_counter()-stage_started if MONITOR_CACHE in hass.data else None
        from .provider_runtime import HOST as PROVIDER_HOST
        if PROVIDER_HOST in hass.data:hass.data[PROVIDER_HOST].attach_owner(entry)
        from .routine_policy import KEY as ROUTINE
        if ROUTINE in hass.data:hass.data[ROUTINE].attach_owner(entry)
        stage_started=perf_counter()
        await elapsed(hass,'owner_sensor_setup',hass.config_entries.async_forward_entry_setups(entry, [Platform.SENSOR]))
        timings['owner_sensor_setup']=perf_counter()-stage_started
        entry.async_on_unload(entry.add_update_listener(_owner_updated))
    return True


async def _owner_updated(hass, entry):
    fuelcheck_view.register_panel(hass)
    from .nsw_consumer import DATA, settings
    from .fuelcheck_consumer import DATA as FAMILY_DATA, settings as family_settings
    family=hass.data.get(FAMILY_DATA)
    from .fuelcheck_consumer import OPTION as FAMILY_OPTION
    from .local_installation import KEY as LOCAL
    expected_family=family_settings(entry.options)
    if LOCAL in hass.data and FAMILY_OPTION not in entry.options:expected_family=True
    if family is not None and expected_family!=family.enabled:
        hass.config_entries.async_schedule_reload(entry.entry_id)
        return
    cache=hass.data.get(DATA)
    if cache is not None and settings(entry.options)!=cache.enabled:
        hass.config_entries.async_schedule_reload(entry.entry_id)
        return
    if isinstance(family,multi_consumer.Cache) and 'offline_snapshot' not in entry.options:
        # Native Saved Place changes need a cheap authoritative reread, not a
        # complete provider/cache teardown and expensive config-entry restore.
        from .consumer_settings import Preferences
        from .fuel_names import overrides
        family.owner=entry
        family.preferences=Preferences.parse(entry.options['consumer_preferences']) if 'consumer_preferences' in entry.options else None
        family.names=family.family.names=overrides(entry.options.get('fuel_display_names'))
        await hass.async_add_executor_job(family._index)
        await sensor.async_sync_locations(hass,entry)
        coordinator=hass.data.get(monitoring.KEY)
        if coordinator is not None:coordinator.async_queue_refresh()
        return
    if 'offline_snapshot' in entry.options:
        try:
            from .offline_source import validate_options
            config,settings=validate_options(entry.options)
            coordinator=runtime(hass).snapshot_coordinator
            if coordinator is not None and getattr(coordinator,'offline_source_config',None)==config:
                coordinator.settings=settings
                from .fuel_names import configure
                await configure(hass,coordinator,entry.options)
                await coordinator.async_refresh()
                return
        except Exception:
            pass # Reload will retain and reject incompatible saved configuration.
    hass.config_entries.async_schedule_reload(entry.entry_id)


def _remove_panel_if_last_entry(hass, entry):
    if (local_installation.KEY in hass.data and hass.data.get(fuelcheck_view.PANEL_REGISTERED)
            and not any(other is not entry and other.state is ConfigEntryState.LOADED
                        for other in hass.config_entries.async_entries(DOMAIN))):
        fuelcheck_view.remove_panel(hass)


async def async_unload_entry(hass, entry):
    from .routine_policy import KEY as ROUTINE
    if entry.data.get("kind") == "owner":
        unloaded=await hass.config_entries.async_unload_platforms(entry, [Platform.SENSOR])
        if unloaded and ROUTINE in hass.data:
            await hass.data[ROUTINE].drain_owner(entry)
        if unloaded and (coordinator := hass.data.get(monitoring.KEY)) is not None:
            await coordinator.async_shutdown()
        if unloaded and 'offline_snapshot' in entry.options:
            from .development_snapshot import stop
            await stop(hass)
        if unloaded:
            fuelcheck_view.remove_backup_panel(hass)
            _remove_panel_if_last_entry(hass, entry)
            from .nsw_consumer import DATA
            cache=hass.data.pop(DATA,None)
            if cache is not None:cache.enabled=False
            from .fuelcheck_consumer import DATA as FAMILY_DATA
            family=hass.data.pop(FAMILY_DATA,None)
            if family is not None:family.enabled=False
        return unloaded
    runtime(hass).connections.pop(entry.entry_id, None)
    if ROUTINE in hass.data:hass.data[ROUTINE].detach(entry)
    from .fuelcheck_runtime import HOST as FAMILY_HOST
    from .fuelcheck_connection import SERVICE
    if entry.data.get('service')==SERVICE and FAMILY_HOST in hass.data:
        hass.data[FAMILY_HOST].detach_connection(entry)
    from .provider_runtime import HOST as PROVIDER_HOST,SERVICES
    if entry.data.get('service') in SERVICES.values() and PROVIDER_HOST in hass.data:
        host=hass.data[PROVIDER_HOST]
        if hasattr(host,'detach_connection'):host.detach_connection(entry)
    _remove_panel_if_last_entry(hass, entry)
    return True


async def async_remove_entry(hass, entry):
    ir.async_delete_issue(hass, DOMAIN, f"schema_{entry.entry_id}")


async def async_migrate_entry(hass, entry):
    # Presentation-only reconciliation; retain the existing schema and data.
    try:
        validate_entry(entry)
    except schema.SchemaError:
        return False
    upgrade_title(hass, entry)
    return True

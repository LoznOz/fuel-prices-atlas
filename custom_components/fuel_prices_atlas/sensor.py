"""Explicitly opted-in configuration status, never a price/data-coverage entity."""

from homeassistant.components.sensor import SensorEntity
from homeassistant.helpers import entity_registry as er

from homeassistant.helpers.entity import EntityCategory

from .const import DOMAIN, LOCATION_TYPE
from .data import runtime
from .status_projection import async_status

CACHE_STATES=('ready','partial','stale','not_configured','disabled','no_data','error','blocked','unknown')
CACHE_ATTRIBUTES=('acquired_utc','coverage_complete','credential_status','acquisition_enabled',
    'local_requests_remaining','request_attempts','routine_requests_remaining_31d','routine_requests_reserved_31d',
    'source_prices','validated_provisional','stations',
    'source_selector','source_domain','source_timezone','fetch_status','compliance_status')


def operational_attributes(details):
    """Concise public projection; detailed methods and accounting remain in Advanced."""
    result={key:details[key] for key in ('credential_status','acquisition_enabled',
        'source_prices','validated_provisional','stations','fetch_status','compliance_status') if key in details}
    if 'fetch_status' in result:
        result['fetch_status_description']={
            'acquired':'A saved acquisition is available.',
            'acquisition_failed':'The latest acquisition failed; saved data may still be available.',
            'acquisition_disabled':'Automatic acquisition is disabled.',
            'not_fetched':'No acquisition has been completed.',
            'not_configured':'This source is not configured.',
            'updating':'An acquisition is in progress.',
            'invalid_auth':'Provider access was rejected.',
        }.get(result['fetch_status'],'See diagnostics for this source status.')
    if 'credential_status' in result:
        result['credential_status_description']={
            'configured_unvalidated':'Connection details are saved but have not been checked in this process.',
            'validated':'Connection details were validated in this process.',
            'not_configured':'Connection details have not been configured.',
            'not_required':'This source does not require connection credentials.',
            'invalid':'The provider rejected access.',
        }.get(result['credential_status'],'See diagnostics for connection status.')
    if details.get('grant_installed') is not False:
        if 'authorized_remaining' in details:result['local_requests_remaining']=details['authorized_remaining']
        if 'attempts' in details:result['request_attempts']=details['attempts']
    allowance=details.get('routine_request_allowance')
    if allowance is not None:
        result['routine_requests_remaining_31d']=allowance['remaining']
        result['routine_requests_reserved_31d']=allowance['used']
    return result


def cache_status(details,enabled=True,exists=True):
    if not exists:return 'unknown'
    if not enabled:return 'disabled'
    if details.get('compliance_status')=='use_not_cleared':return 'blocked'
    count=details.get('current_price_count',0)+details.get('delayed_price_count',0)
    phase=details.get('cache_state')
    if count>0:return 'ready' if details.get('coverage_complete') is True else 'partial'
    if phase in ('expired','expired_acquisition'):return 'stale'
    if details.get('credential_status')=='not_configured' or details.get('fetch_status')=='not_configured':return 'not_configured'
    if phase=='missing':return 'no_data'
    if details.get('requires_review') or details.get('fetch_status') in ('invalid_auth','incomplete_or_malformed','transport_error'):return 'error'
    if phase in ('unknown_acquisition','future_acquisition'):return 'unknown'
    # Dev53: review-policy eligibility is usable, not an unavailable condition.
    if phase in ('eligible_by_review_policy','acquired_cache'):
        return 'no_data' if 'current_price_count' in details or 'delayed_price_count' in details else 'partial'
    return 'no_data' if phase=='empty' else 'unknown'


def resource_unique_id(resource_id):
    return f"saved-location:{resource_id}:configuration"


async def async_setup_entry(hass, entry, async_add_entities):
    from .entity_naming import migrate
    await migrate(hass,entry)
    from .storage_sensor import StorageAllocated
    async_add_entities([StorageAllocated(hass, entry)])
    from .monitor_sensor import setup as setup_monitors
    await setup_monitors(hass,entry,async_add_entities)
    from .fuelcheck_consumer import DATA as FAMILY_DATA
    if FAMILY_DATA in hass.data:
        async_add_entities([FuelCheckDomainStatus(hass,s) for s in ('NSW','TAS')])

    from .provider_runtime import HOST as PROVIDER_HOST
    if PROVIDER_HOST in hass.data:
        async_add_entities([IndependentProviderStatus(hass,p) for p in hass.data[PROVIDER_HOST].options])

    registry=er.async_get(hass)
    for record in list(er.async_entries_for_config_entry(registry,entry.entry_id)):
        if record.domain=='sensor' and record.platform==DOMAIN and record.unique_id.startswith('fpa-provider:') and record.unique_id.endswith(':original-acquisition:v1'):
            registry.async_remove(record.entity_id)
    from .nsw_consumer import DATA
    if DATA in hass.data:
        async_add_entities([NSWReviewStatus(hass,entry)])
    coordinator = runtime(hass).snapshot_coordinator
    if coordinator is not None:
        async_add_entities([DevelopmentPrice(coordinator,mode,rank) for mode in ('nearest','cheapest') for rank in range(5)]
                           + [DevelopmentStatus(coordinator),DevelopmentStatus(coordinator,current_cache=True)])
    hass.data['_fpa_location_entity_callback']=(entry.entry_id,async_add_entities)
    def clear_location_state():
        hass.data.pop('_fpa_location_entity_callback', None)
        hass.data.pop('_fpa_location_status_entities', None)

    entry.async_on_unload(clear_location_state)
    await async_sync_locations(hass,entry)


async def async_sync_locations(hass,entry):
    binding=hass.data.get('_fpa_location_entity_callback')
    if binding is None or binding[0]!=entry.entry_id:return
    tracked=hass.data.setdefault('_fpa_location_status_entities',{})
    desired={s.data['resource_id']:s for s in entry.subentries.values() if s.subentry_type==LOCATION_TYPE and s.data['emit_status']}
    for key,entity in list(tracked.items()):
        if key not in desired:
            tracked.pop(key)
            entity_id=entity.entity_id
            await entity.async_remove()
            registry=er.async_get(hass)
            if entity_id and (record:=registry.async_get(entity_id)) and record.config_entry_id==entry.entry_id:registry.async_remove(entity_id)
    for subentry in entry.subentries.values():
        if subentry.subentry_type == LOCATION_TYPE and subentry.data["emit_status"]:
            key=subentry.data['resource_id']
            if key not in tracked:
                tracked[key]=SavedLocationConfiguration(subentry)
                binding[1]([tracked[key]],config_subentry_id=subentry.subentry_id)
            else:
                tracked[key]._attr_name=f'FPA {subentry.title} settings'
                if tracked[key].entity_id:tracked[key].async_write_ha_state()
        elif subentry.subentry_type == LOCATION_TYPE:
            registry = er.async_get(hass)
            entity_id = registry.async_get_entity_id("sensor", DOMAIN, resource_unique_id(subentry.data["resource_id"]))
            if entity_id and (record := registry.async_get(entity_id)) and record.config_entry_id == entry.entry_id:
                registry.async_remove(entity_id)


class SavedLocationConfiguration(SensorEntity):
    _attr_entity_category=EntityCategory.DIAGNOSTIC
    _attr_has_entity_name=True
    _attr_should_poll = False
    _attr_native_value = "saved"
    _attr_icon = "mdi:map-marker-check"

    def __init__(self, subentry):
        self._attr_unique_id = resource_unique_id(subentry.data["resource_id"])
        self._attr_name = f"FPA {subentry.title} settings"
        self._attr_extra_state_attributes = {"configuration_only": True}


from decimal import Decimal
from homeassistant.helpers.update_coordinator import CoordinatorEntity

class DevelopmentPrice(CoordinatorEntity,SensorEntity):
    _attr_entity_category=EntityCategory.DIAGNOSTIC
    _attr_has_entity_name=True
    """A shared FPA rank slot; HA values never feed back into Core ordering."""
    _attr_native_unit_of_measurement='AUD/L'
    _attr_suggested_display_precision=3
    _attr_should_poll=False
    def __init__(self,coordinator,mode,rank):
        super().__init__(coordinator);self.mode=mode;self.rank=rank
        self._attr_unique_id=f'fpa-development-sealed-vic:{mode}:{rank+1}'
        self._attr_icon='mdi:gas-station'
    @property
    def name(self):
        from .fuel_names import selected_label
        return f'FPA VIC {self.mode} {selected_label(self.coordinator)} {self.rank+1} price'
    @property
    def row(self):
        c=self.coordinator
        if (c.settings.mode=='current' and c.source is not None and
            c.source.phase(c.settings,c.clock()) in ('expired','future_acquisition')):return None
        rows=c.data[self.mode]
        return rows[self.rank] if self.rank<len(rows) else None
    @property
    def native_value(self):return Decimal(self.row['price_exact']) if self.row else None
    @property
    def extra_state_attributes(self):
        d=self.coordinator.data['diagnostics']
        row=self.row or {}
        return {**{key:row[key] for key in ('station_id','station_name','provider','namespace','distance_km','source_changed_at','acquired_at') if key in row},
            'development_only':True,'mode':d['mode'],'as_of':d.get('as_of'),
            'historical':d['mode']=='historical','current_as_of_cache_state':d['current_as_of_cache_state'],
            'cache_state':row.get('cache_state',d['cache_state']),
            'temporal_class':'delayed','ranking':self.mode,'rank':self.rank+1,
            'result_status':'delayed_price' if row else 'no_eligible_match',
            'snapshot_manifest_sha256':d.get('snapshot_manifest_sha256'),'coverage_complete':False}

class DevelopmentStatus(CoordinatorEntity,SensorEntity):
    _attr_entity_category=EntityCategory.DIAGNOSTIC
    _attr_has_entity_name=True
    _attr_should_poll=False
    def __init__(self,coordinator,current_cache=False):
        super().__init__(coordinator);self.current_cache=current_cache
        suffix='current cache' if current_cache else 'snapshot status'
        self._attr_unique_id='fpa-development-sealed-vic:'+suffix
        self._attr_name='FPA VIC '+('saved price status' if current_cache else 'snapshot status');self._attr_icon='mdi:clock-alert-outline'
    @property
    def native_value(self):
        d=self.coordinator.data['diagnostics']
        return d['current_as_of_cache_state'] if self.current_cache else d['outcome']
    @property
    def extra_state_attributes(self):
        details=self.coordinator.data['diagnostics']
        return {**{key:details[key] for key in ('mode','outcome','cache_state','current_as_of_cache_state','as_of','acquired_at','snapshot_manifest_sha256','eligible_in_radius') if key in details},'development_only':True}


class NSWReviewStatus(SensorEntity):
    _attr_entity_category=EntityCategory.DIAGNOSTIC
    _attr_has_entity_name=True
    """Installation status only; never stores a client's location/fuel/results."""
    _attr_should_poll=False
    _attr_name='FPA NSW review status'
    _attr_unique_id='fpa-nsw-provisional-review:profile-status:v2'
    _attr_icon='mdi:gas-station'
    def __init__(self,hass,entry):self._host=hass
    @property
    def native_value(self):
        from .nsw_consumer import DATA
        cache=self._host.data.get(DATA)
        return 'unavailable' if cache is None else 'enabled_offline_review' if cache.enabled else 'profile_disabled'
    @property
    def extra_state_attributes(self):
        return {'interpretation':'provisional','profile_version':'2','provider_calls':0,
                'client_search_context':'request_local_only','verified_canonical_prices':0}


class FuelCheckDomainStatus(SensorEntity):
    _attr_entity_category=EntityCategory.DIAGNOSTIC
    """Domain status only; never stores client location or query results."""
    _attr_should_poll=False
    _attr_icon='mdi:gas-station'
    _attr_has_entity_name=True
    from homeassistant.components.sensor import SensorDeviceClass
    _attr_device_class=SensorDeviceClass.ENUM
    _attr_options=list(CACHE_STATES)
    _attr_translation_key='provider_cache'
    def __init__(self,hass,selector):
        self._host=hass;self.selector=selector
        self._details={};self._source_available=False;self._profile_enabled=False;self._projection_unavailable=False
        self._projection_viewer=None
        self._refresh_task=None;self._refresh_pending=False;self._removed=False
        self._attr_name='FPA '+selector+' status'
        self._attr_suggested_object_id='fpa_'+selector.lower()+'_status'
        self._attr_unique_id='fpa-fuelcheck-family:'+selector+':cache:v1'
    async def async_added_to_hass(self):
        from datetime import timedelta
        from homeassistant.helpers.dispatcher import async_dispatcher_connect
        from homeassistant.helpers.event import async_track_time_interval
        from homeassistant.core import callback
        @callback
        def update(*args):
            if self._removed:return
            if self._refresh_task is not None and not self._refresh_task.done():
                self._refresh_pending=True
                return
            self._refresh_task=self._host.async_create_task(self._async_refresh())
            def finished(task):
                if self._refresh_task is not task:return
                self._refresh_task=None
                if self._removed:return
                if self._refresh_pending:
                    self._refresh_pending=False
                    update()
            self._refresh_task.add_done_callback(finished)
        def remove():
            self._removed=True
            if self._refresh_task is not None:self._refresh_task.cancel()
        self.async_on_remove(remove)
        # Entity properties are read synchronously by HA. Precompute their
        # shared domain projection outside the event loop, including at setup.
        initial=await self._async_refresh()
        self.async_on_remove(async_dispatcher_connect(self.hass,'fpa_fuelcheck_family_updated',update))
        self.async_on_remove(async_track_time_interval(self.hass,update,timedelta(minutes=1)))
        if initial is False:update()
    async def _async_refresh(self):
        from datetime import UTC,datetime
        from .fuelcheck_consumer import DATA
        cache=self._host.data.get(DATA)
        from .status_projection import signature
        revision=signature(cache) if cache is not None else None
        from .monitoring import KEY
        owner=self._host.data.get(KEY)
        viewer=getattr(owner,'owner_id',None)
        if self._source_available and self._projection_viewer!=viewer:
            self._details={};self._source_available=False;self._projection_unavailable=True
            if not self._removed and self.hass is not None and self.entity_id is not None:self.async_write_ha_state()
        try:
            domains=await async_status(self._host,cache,viewer,include_counts=True) if cache is not None else {}
        except ValueError as error:
            if str(error)!='status_inputs_changed':raise
            if self._removed or self._host.data.get(DATA) is not cache:return False
            if not self._owner_is_current(KEY,viewer):return False
            # Retain the last details, but don't present them as current while
            # the source is changing. A later event or timer requests a retry.
            changed=not self._projection_unavailable
            self._projection_unavailable=True
            if changed and self.hass is not None and self.entity_id is not None:self.async_write_ha_state()
            return False
        if self._removed:return
        if self._host.data.get(DATA) is not cache:return
        if not self._owner_is_current(KEY,viewer):return False
        if cache is not None and signature(cache)!=revision:return
        profile_enabled=bool(cache is not None and cache.enabled)
        try:
            from .operational_issues import manager
            from .operational_issues import connection
            source=connection(self.selector)
            await manager(self._host).update(source,domains.get(source,{}),profile_enabled,
                current=lambda:not self._removed and self._host.data.get(DATA) is cache
                    and getattr(self._host.data.get(KEY),'owner_id',None)==viewer
                    and (cache is None or signature(cache)==revision))
        except Exception:
            # Diagnostic preferences must not interrupt provider status or prices.
            self._host.data['_fpa_issue_diagnostic_status']='preferences_require_review'
        if self._removed:return
        if self._host.data.get(DATA) is not cache:return
        if not self._owner_is_current(KEY,viewer):return False
        if cache is not None and signature(cache)!=revision:return
        self._source_available=cache is not None
        self._profile_enabled=profile_enabled
        self._details=domains.get(self.selector,{})
        self._projection_viewer=viewer
        self._projection_unavailable=False
        self.async_write_ha_state()
    def _owner_is_current(self,key,viewer):
        if getattr(self._host.data.get(key),'owner_id',None)==viewer:return True
        # Never retain another owner's viewer-specific projection as current.
        self._details={};self._source_available=False;self._projection_unavailable=True
        if self._refresh_task is not None:self._refresh_pending=True
        if not self._removed and self.hass is not None and self.entity_id is not None:self.async_write_ha_state()
        return False
    @property
    def native_value(self):
        if self._projection_unavailable:return 'unknown'
        return cache_status(self._details,self._profile_enabled,self._source_available)
    @property
    def extra_state_attributes(self):
        from .operational_issues import connection
        details=self._details
        return {'source_selector':self.selector,
            'projection_status':('temporarily_unavailable_source_changed' if self._projection_unavailable else
                                 'available' if self._source_available else 'unavailable'),
            'source_domain':'nsw-side-including-act' if self.selector=='NSW' else 'tas-side' if self.selector=='TAS' else self.selector,
            'coverage_complete':details.get('coverage_complete',False),
            'source_timezone':details.get('source_timezone','unknown'),
            'acquired_utc':details.get('acquisition_finished_at'),
            'operational_issue_count':sum(item['provider']==connection(self.selector) for item in
                getattr(self._host.data.get('_fpa_operational_issues_v1'),'active',{}).values()),
            **operational_attributes(details)}

class IndependentProviderStatus(FuelCheckDomainStatus):
    def __init__(self,hass,provider):
        super().__init__(hass,provider)
        self._attr_name='FPA '+provider+' status'
        self._attr_unique_id='fpa-provider:'+provider+':cache:v1'

class ProviderAcquiredTimestamp(FuelCheckDomainStatus):
    """Original acquisition only; unknown source times never become sensor instants."""
    from homeassistant.components.sensor import SensorDeviceClass
    _attr_device_class=SensorDeviceClass.TIMESTAMP
    _attr_options=None
    def __init__(self,hass,provider):
        super().__init__(hass,provider)
        self._attr_name='FPA '+provider+' original acquisition'
        self._attr_unique_id='fpa-provider:'+provider+':original-acquisition:v1'
    @property
    def native_value(self):
        value=self._details.get('acquisition_finished_at')
        if value is None:return None
        from datetime import datetime
        from .provider_snapshots import utc
        return utc(datetime.fromisoformat(value))
    @property
    def extra_state_attributes(self):
        return {'provider':self.selector,'meaning':'original response acquisition; not station update or freshness guarantee',
                'projection_status':('temporarily_unavailable_source_changed' if self._projection_unavailable else
                                     'available' if self._source_available else 'unavailable')}

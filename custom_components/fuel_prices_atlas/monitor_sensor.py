"""A few stable automatable HA price sensors, never one entity per station."""
from decimal import Decimal
from homeassistant.components.sensor import SensorEntity, SensorStateClass
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.helpers import entity_registry as er
from .const import DOMAIN
from .price_measurement import AU_PRICE_UNIT, australian_row
from .monitoring import KEY

TEMPORAL_CLASSES=('current','daily_locked','delayed_24h','delayed')
STATISTICS_CLASSES=('combined',)


def statistics_unique_id(resource_id, item, rank):
    """Identity describes a measurement, never the current settings slot."""
    return (f"fpa-monitor:{resource_id}:statistics:v2:{item['jurisdiction']}:"
            f"{item['fuel']}:{item['id']}:{rank}")


class MonitorPrice(CoordinatorEntity,SensorEntity):
    _attr_should_poll=False
    _attr_has_entity_name=True
    _attr_native_unit_of_measurement=AU_PRICE_UNIT
    _attr_suggested_display_precision=3
    _attr_state_class=SensorStateClass.MEASUREMENT
    _attr_icon='mdi:gas-station'

    def __init__(self,coordinator,kind,item,rank):
        super().__init__(coordinator)
        from .fuel_names import label
        self.kind=kind;self.item_id=item['id'];self.rank=rank
        fuel=item.get('fuel',item.get('identity',['','','','',''])[-1])
        self.measurement=(item['fuel'],item['jurisdiction']) if kind=='statistics' else None
        resource=coordinator.entry.data['resource_id']
        self._attr_unique_id=(statistics_unique_id(resource,item,rank) if self.measurement else
                              f"fpa-monitor:{resource}:{kind}:{self.item_id}:{rank}")
        self.set_label(item)

    @property
    def suggested_object_id(self):
        from homeassistant.util import slugify
        if self.measurement:
            fuel,area=self.measurement
            # Recorder keys native statistics by entity_id, not unique_id.
            # A fresh namespace cannot inherit a legacy mutable slot's history.
            from .entity_naming import statistics_object_id
            return statistics_object_id(area,fuel,self.item_id,self.rank)
        return slugify(self._fallback_name)

    def set_label(self,item):
        from .fuel_names import label
        if self.measurement and ((item['fuel'],item['jurisdiction'])!=self.measurement or item['id']!=self.item_id):
            raise ValueError('statistics_identity_changed')
        fuel=item.get('fuel',item.get('identity',['','','','',''])[-1])
        product=label(fuel);name=item['name'].strip()
        # Default names historically included the selected product already.
        if name.casefold().endswith(' '+product.casefold()):name=name[:-len(product)].rstrip()
        if self.measurement:
            area=self.measurement[1]
            period={'current':'','daily_locked':'daily','delayed_24h':'24h delayed','delayed':'delayed','combined':'combined'}[self.item_id]
            name=' '.join(part for part in (area,period) if part)
        prefix=f"FPA {name} {product}"
        suffix='Price' if self.kind=='favourites' else self.rank.title()+' Price'
        self._attr_translation_key='favourite_price' if self.kind=='favourites' else self.rank+'_price'
        self._attr_translation_placeholders={'label':prefix}
        self._fallback_name=prefix+' '+suffix

    @property
    def name(self):
        if self.platform_data:
            translated=self._name_internal(None,self.platform_data.platform_translations)
            if isinstance(translated,str):return translated
        return self._fallback_name

    @property
    def icon(self):
        return 'mdi:clock-outline' if self.row and self.row.get('freshness',{}).get('publication_delayed') else 'mdi:gas-station'

    @property
    def statistics(self):
        """Reject stale results/configuration even before reconciliation runs."""
        if self.item_id=='combined' and getattr(self.coordinator,'_closed',False):return {}
        config=self.coordinator.config['statistics']
        stats=(self.coordinator.data or {}).get('statistics') or {}
        selection=stats.get('selection') or {}
        if (not config or not config['sensors'] or
                (config['fuel'],config['jurisdiction'])!=self.measurement or
                (selection.get('fuel'),selection.get('jurisdiction'))!=self.measurement):
            return {}
        return stats

    @property
    def row(self):
        data=self.coordinator.data or {}
        if self.kind=='monitors':row=data.get('monitors',{}).get(self.item_id,{}).get(self.rank)
        elif self.kind=='favourites':
            alias = self.coordinator.favourite_aliases.get(self.item_id)
            item_id = alias['primary'] if alias else self.item_id
            row=data.get('favourites',{}).get(item_id,{}).get('current')
        else:
            from .monitor_model import temporal
            stats=self.statistics
            if self.item_id=='combined':
                row=self.coordinator.statistics_extrema(stats)[0].get(self.rank)
            else:row=stats.get('temporal_groups',{}).get(self.item_id,{}).get(self.rank)
            if row:
                fuel,area=self.measurement
                geography=row.get('geographical_jurisdiction') or row.get('source_state') or row['provider']
                if (row['canonical_fuel']!=fuel or (self.item_id!='combined' and temporal(row)!=self.item_id) or
                        area not in ('AU',geography)):row=None
        if not australian_row(row):return None
        return row if self.coordinator.permitted(row['provider'],**({'surface':'statistics'} if self.kind=='statistics' and self.item_id=='combined' else {})) else None

    @property
    def available(self):
        from datetime import UTC,datetime
        row=self.row
        if not self.coordinator.last_update_success or not row or row.get('availability')=='reported_unavailable':return False
        deadline=row.get('display_until')
        return not deadline or datetime.fromisoformat(deadline)>datetime.now(UTC)

    @property
    def native_value(self):return Decimal(self.row['price_exact']) if self.available else None

    @property
    def extra_state_attributes(self):
        from .monitor_model import temporal
        row=self.row
        result={'status':'price_data_available' if self.available else 'no_eligible_price',
            'scope':'Configured eligible cache only; coverage incomplete'}
        if self.kind=='monitors':
            monitor=(self.coordinator.data or {}).get('monitors',{}).get(self.item_id,{})
            result.update(matches=monitor.get('matches'),
                          canonical_fuel=monitor.get('fuel'),radius_km=monitor.get('radius_km'))
        if self.kind=='statistics':
            stats=self.statistics
            result.update(canonical_fuel=self.measurement[0],jurisdiction=self.measurement[1],
                          temporal_class=self.item_id if self.item_id!='combined' else None,covered_jurisdictions=stats.get('jurisdictions',[]),
                          measurement_scope=self.item_id,
                          matches=(stats.get('matches',0) if self.item_id=='combined' else (stats.get('temporal_groups') or {}).get(self.item_id,{}).get('count',0)) if stats else None)
        if self.kind=='statistics' and self.item_id=='combined' and not self.available:
            if not self.coordinator.last_update_success:result['status']='evaluation_unavailable'
            elif not self.statistics:result['status']='selection_inactive'
        if self.kind=='favourites' and not self.available:
            state=(self.coordinator.data or {}).get('favourites',{}).get(self.item_id,{}).get('status')
            if state in ('fuel_reported_unavailable','source_use_not_cleared','evaluation_unavailable'):result['status']=state
        result['status_description']={
            'price_data_available':'An eligible saved price is available.',
            'no_eligible_price':'No eligible saved price is available.',
            'evaluation_unavailable':'Price evaluation is unavailable.',
            'selection_inactive':'This statistics selection is not active.',
            'fuel_reported_unavailable':'The source reported this fuel unavailable.',
            'source_use_not_cleared':'Use of this source is not currently cleared.',
        }.get(result['status'],'Price status is unavailable.')
        if row:
            keys=('station_name','station_code','provider','source_domain','canonical_fuel',
                  'distance_km','acquired_utc','source_update_original','source_update_zone','effective_from','effective_until')
            if self.kind=='statistics' and self.item_id=='combined':
                keys+=('address','suburb','source_instant','freshness','temporal','display_until')
                result['station_jurisdiction']=row.get('geographical_jurisdiction') or row.get('source_state') or row['provider']
                if link:=(row.get('compliance') or {}).get('licence_url'):result['source_link']=link
            for key in keys:
                if row.get(key) is not None:result[key]=row[key]
            zone=row.get('source_timezone_interpretation')
            if type(zone) is not dict:zone={}
            if zone.get('status')=='inferred':
                result['source_update_zone_description']='The time zone is inferred. The source did not specify what this time represents.'
            elif zone.get('status')=='unknown':
                result['source_update_zone_description']='The source time zone is not known.'
            if type(result.get('distance_km')) in (int,float):result['distance_km']=round(result['distance_km'],1)
            result['temporal_class']=temporal(row)
            result['temporal_description']={
                'current':'Source-reported price; current pump price is not confirmed.',
                'daily_locked':'Published daily price for its effective period.',
                'delayed_24h':'The source publishes this price at least 24 hours late.',
                'delayed':'The source publishes this price after a delay.',
            }.get(result['temporal_class'],'The publication timing is not known.')
            if row.get('compliance'):
                result['source_attribution']=row['compliance'].get('source')
                from .provider_compliance import notices,binding
                policy=binding(row['provider'])
                fresh=notices(policy,{}) if row['provider']=='QLD' else row['compliance'].get('notices',[])
                result['source_notices']=[{'id':n.get('id'),'text':n.get('text')} for n in fresh]
            if temporal(row)=='daily_locked' and self.item_id=='combined':result['price_label']='Daily'
            elif temporal(row)=='delayed_24h':result['price_label']='24h delayed'
            elif temporal(row)=='delayed':result['price_label']='Delayed'
        return result


async def setup(hass,entry,async_add_entities):
    coordinator=hass.data.get(KEY)
    if coordinator is None:return
    import asyncio
    registry=er.async_get(hass)
    resource=coordinator.entry.data['resource_id']
    legacy={f'fpa-monitor:{resource}:statistics:{temporal}:{rank}'
            for temporal in TEMPORAL_CLASSES for rank in ('lowest','highest')}
    for record in tuple(registry.entities.values()):
        parts=record.unique_id.split(':')
        retired=(len(parts)==8 and parts[:4]==['fpa-monitor',resource,'statistics','v2']
                 and parts[6] in TEMPORAL_CLASSES and parts[7] in ('lowest','highest'))
        if (record.domain=='sensor' and record.platform==DOMAIN and
                record.config_entry_id in (None,entry.entry_id) and
                (record.unique_id in legacy or retired) and record.disabled_by is None):
            # Keep the old entity_id reserved and all historical samples intact.
            # Its past selections cannot safely be reconstructed or relabelled.
            registry.async_update_entity(record.entity_id,disabled_by=er.RegistryEntryDisabler.INTEGRATION)
    entities={};pending={};desired_current={};closed=False
    async def shutdown():
        nonlocal closed
        closed=True
        if pending:await asyncio.gather(*tuple(pending.values()))
    entry.async_on_unload(shutdown)
    def sync():
        if closed:return
        desired={}
        for kind in ('monitors','favourites'):
            for item in coordinator.config[kind]:
                for rank in ('cheapest','nearest') if kind=='monitors' else ('observed',):
                    desired[(kind,item['id'],rank)]=item
        for alias_id, alias in coordinator.favourite_aliases.items():
            if ('favourites', alias['primary'], 'observed') in desired:
                desired[('favourites', alias_id, 'observed')] = alias['item']
        stats=coordinator.config['statistics']
        if stats and stats['sensors']:
            for temporal in STATISTICS_CLASSES:
                for rank in ('lowest','highest'):
                    item={'id':temporal,'name':stats['jurisdiction']+' '+temporal.replace('_',' '),
                          'fuel':stats['fuel'],'jurisdiction':stats['jurisdiction']}
                    desired[('statistics',statistics_unique_id(resource,item,rank),rank)]=item
        desired_current.clear();desired_current.update(desired)
        additions=[]
        for key,item in desired.items():
            if key not in entities:
                entity=MonitorPrice(coordinator,key[0],item,key[2]);entities[key]=entity;additions.append(entity)
            else:
                from .fuel_names import label
                fuel=item.get('fuel',item.get('identity',['','','','',''])[-1])
                entities[key].set_label(item)
        if additions:async_add_entities(additions)
        for key,entity in list(entities.items()):
            if key not in desired and key not in pending:
                async def remove(key=key,entity=entity):
                    try:
                        # A rapid OFF/ON before removal starts retains the same entity.
                        if key in desired_current:return
                        entity_id=entity.entity_id
                        await entity.async_remove()
                        registry=er.async_get(hass)
                        record=registry.async_get(entity_id) if entity_id else None
                        if record and record.unique_id==entity.unique_id and entity.kind!='statistics':registry.async_remove(entity_id)
                        if entities.get(key) is entity:entities.pop(key)
                    finally:
                        pending.pop(key,None)
                        # Recreate only after the old entity/registry removal completed.
                        if not closed:sync()
                if hasattr(entry,'async_create_task'):
                    task=entry.async_create_task(hass,remove(),'FPA entity reconciliation',eager_start=False)
                else:task=hass.async_create_task(remove(),eager_start=False)
                pending[key]=task
    sync();entry.async_on_unload(coordinator.async_add_listener(sync))

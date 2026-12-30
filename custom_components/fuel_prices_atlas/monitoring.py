"""HA-native persistent monitors, covered-data stats and bounded observed history.

All calculations are cache reads in HA's executor. Nothing queues acquisition.
Configuration is independent of a browser's interactive search preferences.
"""
from .startup_observer import observed, phase, note, lock_wait, run_executor
import asyncio
from copy import deepcopy
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from functools import partial

from homeassistant.core import callback
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator

from .const import DOMAIN
from . import monitor_model as model
from .price_measurement import australian_row
from .fuelcheck_consumer import DATA

KEY='_fpa_price_monitors_v1'
STATISTICS_AREAS = ('AU','NSW','ACT','TAS','QLD','VIC','WA','SA','NT')


def wa_preview_allowed(hass, owner_id, viewer_id):
    from .wa_support import review_status
    return viewer_id is not None and owner_id == viewer_id and review_status(hass) == 'personal_use_confirmed'


def wa_preview_current(row, now):
    from .provider_snapshots import MAX_AGE
    try:
        start, end, acquired = (model.instant(row[key]) for key in ('effective_from','effective_until','acquired_utc'))
    except (KeyError, TypeError, ValueError):
        return False
    return start <= now < end and timedelta(0) <= now-acquired <= MAX_AGE['WA']


def price_statistics(rows, selection, *, now=None):
    def jurisdiction(row):
        return row.get('geographical_jurisdiction') or row.get('source_state') or row['provider']

    selected = [row for row in rows if australian_row(row) and row['canonical_fuel'] == selection['fuel']
                and selection['jurisdiction'] in ('AU', jurisdiction(row))]
    groups = {}
    for row in selected:
        groups.setdefault(model.temporal(row), []).append(row)

    def price(row):
        return Decimal(row['price_exact'])

    temporal_groups={kind:{'count':len(group),'lowest':min(group,key=price),
                           'highest':max(group,key=price)} for kind,group in groups.items()}
    combined,deadline=model.combined_extrema(temporal_groups,now or datetime.now(UTC))
    partial_wa = any(row['provider']=='WA' for row in selected)
    return {'selection':selection,'coverage_complete':False,**({'partial_sources':['WA']} if partial_wa else {}),'scope':(
                'Saved provider prices. Geographic completeness of the FuelWatch responses is unverified.' if partial_wa
                else 'Configured covered provider data only; not the whole market'),
            'jurisdictions':sorted({jurisdiction(row) for row in selected}),
            'temporal_groups':temporal_groups,'combined':combined,'combined_until':deadline,
            'matches':len(selected)}

class FavouriteSaveRejected(ValueError):
    """Stable reasons for a save rejected before a configuration write."""


class PriceMonitors(DataUpdateCoordinator):
    def __init__(self,hass,entry,owner_id):
        import logging
        super().__init__(hass,logging.getLogger(__name__),name='FPA price monitors',
                         update_interval=timedelta(minutes=1),config_entry=entry)
        self.entry=entry;self.owner_id=owner_id;self.config=None;self.lock=asyncio.Lock()
        self.store_key=f'{DOMAIN}.monitors_'+entry.data['resource_id']
        self.storage_state='available';self.last_evaluation_seconds=None
        self._closed = False
        self._refresh_handle = None
        self.favourite_aliases = {}
        self.alias_storage_state = 'available'
        self.identity_registry = None

    @callback
    def async_queue_refresh(self):
        """Batch signals from the current loop turn before HA's refresh debouncer."""
        if not self._closed and not self.hass.is_stopping and self._refresh_handle is None:
            self._refresh_handle = self.hass.loop.call_soon(self._async_start_refresh)

    @callback
    def _async_start_refresh(self):
        self._refresh_handle = None
        if not self._closed and not self.hass.is_stopping:
            self.entry.async_create_background_task(
                self.hass, self.async_request_refresh(), "FPA monitor refresh"
            )

    async def async_shutdown(self):
        """Cancel queued work and drain an evaluation or history write in progress."""
        self._closed = True
        if getattr(self,'identity_registry',None):self.identity_registry.closed=True
        if self._refresh_handle is not None:
            self._refresh_handle.cancel()
            self._refresh_handle = None
        await super().async_shutdown()
        async with lock_wait(self.hass,'monitor_lock',self.lock):
            if self.hass.data.get(KEY) is self:
                self.hass.data.pop(KEY)

    @callback
    def async_update_listeners(self):
        if not self._closed:
            super().async_update_listeners()

    def store(self):return Store(self.hass,1,self.store_key,private=True,atomic_writes=True)

    def alias_store(self):
        return Store(self.hass, 1, self.store_key + '_favourite_aliases', private=True, atomic_writes=True)

    @observed('monitor_initialise')
    async def initialise(self):
        value=await self.store().async_load()
        cache=self.hass.data.get(DATA)
        from .fuel_names import DEFAULTS
        if value is None:
            prefs=getattr(cache,'preferences',None)
            value=model.empty(prefs.fuel_type if prefs else 'premium_diesel',prefs.search_radius_km if prefs else 30)
            await self.persist(value)
        self.config=await self.hass.async_add_executor_job(model.validate,value,DEFAULTS)
        await self.reconcile_favourites()
        from .identity_registry import Registry
        self.identity_registry=Registry(self.hass,self.entry.data['resource_id'])
        await self.identity_registry.load()
        await self.async_refresh()

    async def reconcile_favourites(self):
        store = self.alias_store()
        self.favourite_aliases = await store.async_load() or {}
        candidate, aliases = model.split_favourite_aliases(self.config)
        if not aliases:
            return
        # Save all original IDs and samples before removing any alias from the
        # active schema. Replaying after interruption produces the same split.
        archived = {**self.favourite_aliases, **aliases}
        await store.async_save(archived)
        if await store.async_load() != archived:
            raise ValueError('favourite_alias_write_not_confirmed')
        candidate['revision'] += 1
        await self.persist(candidate)
        self.config = candidate
        self.favourite_aliases = archived

    async def expire_alias_history(self, now):
        active = {item['id'] for item in self.config['favourites']}
        retained = {}
        for alias_id, alias in self.favourite_aliases.items():
            if alias['item']['identity'][0]=='WA' and not self.permitted('WA'):
                retained[alias_id]=alias
                continue
            if alias['primary'] not in active:
                continue
            cutoff = now - timedelta(days=alias['item']['retention_days'])
            retained[alias_id] = {**alias, 'points': [point for point in alias['points']
                                                      if model.instant(point['at']) >= cutoff]}
        if retained == self.favourite_aliases:
            return
        store = self.alias_store()
        await store.async_save(retained)
        if await store.async_load() != retained:
            raise ValueError('favourite_alias_write_not_confirmed')
        self.favourite_aliases = retained

    async def persist(self,value):
        await self.store().async_save(value)
        if await self.store().async_load()!=value:
            self.storage_state='write_failed'
            raise ValueError('monitor_write_not_confirmed')
        self.storage_state='available'

    def permitted(self,provider,viewer=None,*,surface='persistent'):
        if provider=='WA':
            return surface in ('preview','statistics') and wa_preview_allowed(
                self.hass,self.owner_id,self.owner_id if surface=='statistics' and viewer is None else viewer)
        cache=self.hass.data.get(DATA)
        if cache is None:return False
        return not cache.compliance_reason(provider,viewer_id=viewer or self.owner_id)

    def evaluate(self,config,now):
        cache=self.hass.data.get(DATA);values={};favourites={};stats=None
        if cache is None:return {'monitors':{},'favourites':{},'statistics':None}
        permissions = {}
        owner_id = getattr(self, 'owner_id', None)
        preview_wa = wa_preview_allowed(self.hass, owner_id, owner_id)
        wa_previews = {}

        def permitted(provider):
            if provider not in permissions:
                permissions[provider] = self.permitted(provider)
            return permissions[provider]

        for item in config['monitors']:
            try:
                result=cache.query({'enabled':True,'mode':'unified','fuel':item['fuel'],
                    'radius_km':item['radius'],'origin':{'preset':item['origin']}},now=now,viewer_id=self.owner_id)
                values[item['id']]={'cheapest':next(iter(result['cheapest']),None),
                    'nearest':next(iter(result['nearest']),None),'matches':result['eligible'],
                    'status':result['search_state'],'fuel':item['fuel'],'radius_km':item['radius']}
                if preview_wa:
                    current = {rank: values[item['id']][rank] for rank in ('cheapest','nearest')
                               if values[item['id']][rank] and values[item['id']][rank]['provider']=='WA'}
                    if current:
                        wa_previews[item['id']] = current
                for rank in ('cheapest','nearest'):
                    if values[item['id']][rank] and not permitted(values[item['id']][rank]['provider']):
                        values[item['id']][rank]=None;values[item['id']]['status']='source_use_not_cleared'
            except (ValueError,KeyError):
                values[item['id']]={'cheapest':None,'nearest':None,'matches':None,
                    'status':'location_unavailable','fuel':item['fuel'],'radius_km':item['radius']}
        # Snapshot iteration is request-local and uses the same eligibility
        # function as interactive queries, with no radius pretending to be AU.
        needs_rows=bool(config['favourites'] or config['statistics'] and config['statistics']['sensors'])
        rows=[]
        if needs_rows and hasattr(cache,'eligible_projected_rows'):
            if hasattr(cache,'monitor_projected_rows'):
                rows=cache.monitor_projected_rows(config,now=now,viewer_id=self.owner_id)
            else:rows=cache.eligible_projected_rows(now=now,viewer_id=self.owner_id)
        wa_rows={model.favourite_key(model.identity(r)):r for r in rows if preview_wa and australian_row(r) and r['provider']=='WA'}
        statistics_rows=[]; persistent_rows=[]
        statistics_wa=bool(config['statistics'] and config['statistics']['sensors'] and preview_wa)
        for row in rows:
            if not australian_row(row):continue
            if permitted(row['provider']):
                persistent_rows.append(row);statistics_rows.append(row)
            elif row['provider']=='WA' and statistics_wa:
                # Owner-approved extrema/normal HA measurement history only.
                # Favourites, area monitors and private observed history stay held.
                statistics_rows.append(row)
        rows=persistent_rows
        wa_favourites={}
        indexed={}; by_native={}
        for row in rows:
            identity = model.identity(row)
            identity_key=getattr(cache,'identity_key',model.favourite_key)
            indexed.setdefault(identity_key(identity), row)
            by_native[tuple(identity)] = row
        for favourite in config['favourites']:
            allowed=permitted(favourite['identity'][0])
            identity = favourite['identity']
            if identity[0]=='WA' and (preview_row:=wa_rows.get(model.favourite_key(identity))) is not None:
                wa_favourites[favourite['id']]=preview_row
            row=indexed.get(cache.identity_key(identity,favourite['id']) if hasattr(cache,'identity_key') else model.favourite_key(identity)) if allowed else None
            unavailable=allowed and row is None and hasattr(cache,'favourite_unavailable') and (cache.favourite_unavailable(identity,now=now,viewer_id=self.owner_id,reference_id=favourite['id']) if hasattr(cache,'identity_key') else cache.favourite_unavailable(identity,now=now,viewer_id=self.owner_id))
            if allowed or identity[0]!='WA':
                model.observe(config,favourite,row,now,allowed=allowed,unavailable=bool(unavailable))
            association=cache.identity_info(identity,favourite['id']) if hasattr(cache,'identity_info') else {}
            favourites[favourite['id']]={**association,'current':row,'status':'available' if row else 'fuel_reported_unavailable' if unavailable else 'station_association_needs_review' if allowed and association.get('association_status')=='needs_review' else 'no_eligible_price' if allowed else 'source_use_not_cleared',
                'history_revision':len(config['history'].get(favourite['id'],[]))}
        selection=config['statistics']
        if selection and selection['sensors']:
            stats=price_statistics(statistics_rows,selection,now=now)
        return {'monitors':values,'favourites':favourites,'statistics':stats,
                **({'wa_monitor_preview':wa_previews} if wa_previews else {}),
                **({'wa_favourite_preview':wa_favourites} if wa_favourites else {})}

    def statistics_extrema(self, stats):
        """Reuse one reduction per published statistics snapshot/deadline.

        A single tuple replacement keeps the cache coherent for event-loop
        sensor reads and executor-side public snapshots. Nothing is persisted.
        """
        now=datetime.now(UTC)
        cached=getattr(self,'_statistics_extrema_cache',None)
        if cached is not None and cached[0] is stats:
            _,result,deadline=cached
        else:
            result=stats.get('combined');deadline=stats.get('combined_until')
        if result is None or deadline and model.instant(deadline)<=now:
            result,deadline=model.combined_extrema(stats.get('temporal_groups',{}),now)
        self._statistics_extrema_cache=(stats,result,deadline)
        return result,deadline

    def preview_statistics(self, selection, viewer_id):
        from .fuel_names import DEFAULTS
        if (set(selection) != {'fuel', 'jurisdiction'} or selection['fuel'] not in DEFAULTS
                or selection['jurisdiction'] not in STATISTICS_AREAS):
            raise ValueError('invalid_statistics')
        cache = self.hass.data.get(DATA)
        if self._closed or cache is None:
            raise ValueError('monitor_unavailable')
        rows = cache.eligible_projected_rows(viewer_id=viewer_id)
        permitted = {provider for provider in {row['provider'] for row in rows}
                     if (self.permitted(provider, viewer_id, surface='preview') if provider=='WA'
                         else self.permitted(provider, viewer_id))}
        return price_statistics([row for row in rows if row['provider'] in permitted], selection)

    async def _async_update_data(self):
        import time
        async with lock_wait(self.hass,'monitor_lock',self.lock):
            if self._closed or self.config is None:return {}
            candidate=await self.hass.async_add_executor_job(deepcopy,self.config);start=time.monotonic()
            now = datetime.now(UTC)
            registry=getattr(self,'identity_registry',None)
            cache=self.hass.data.get(DATA)
            if registry is not None and hasattr(cache,'identity_legacy_evidence'):
                try:
                    await registry.sync(cache,self.config,self.favourite_aliases)
                    cache=self.hass.data.get(DATA)
                    if hasattr(cache,'identity_legacy_evidence'):await registry.sync(cache,self.config,self.favourite_aliases)
                except Exception:registry.status='identity_registry_requires_review'
                try:registry.notify()
                except Exception:pass # Notification failure cannot interrupt price/history work.
            value=await self.hass.async_add_executor_job(self.evaluate,candidate,now)
            self.last_evaluation_seconds=time.monotonic()-start
            if candidate!=self.config:
                await self.persist(candidate);self.config=candidate
            if self.favourite_aliases:
                try:
                    await self.expire_alias_history(now)
                except (OSError, ValueError):
                    if self.alias_storage_state == 'available':
                        self.logger.error('FPA Favourite archive retention write could not be verified')
                    self.alias_storage_state = 'write_failed'
                else:
                    self.alias_storage_state = 'available'
            return value

    async def mutate(self,operation,payload):
        from .fuel_names import DEFAULTS
        async with lock_wait(self.hass,'monitor_lock',self.lock):
            if set(payload)!={'revision','value'} or type(payload['revision']) is not int or type(payload['value']) is not dict:
                raise ValueError('invalid_monitor_operation')
            if self._closed:raise ValueError('monitor_unavailable')
            if payload['revision']!=self.config['revision']:raise ValueError('monitor_configuration_changed')
            cache=self.hass.data.get(DATA)
            registry=getattr(self,'identity_registry',None)
            if registry is not None and hasattr(cache,'identity_legacy_evidence'):
                await registry.sync(cache,self.config,self.favourite_aliases)
                if cache is not self.hass.data.get(DATA) or registry.status=='ready' and registry.generation!=registry.token(cache,self.config,self.favourite_aliases):raise ValueError('local_cache_changed_retry')
            identity_key=getattr(cache,'identity_key',model.favourite_key)
            resolved_duplicate=(operation=='favourite_save' and 'identity' in payload['value'] and any(
                f['id']!=payload['value'].get('id') and (cache.identity_key(f['identity'],f['id']) if hasattr(cache,'identity_key') else model.favourite_key(f['identity']))==identity_key(payload['value']['identity'])
                for f in self.config['favourites']))
            if resolved_duplicate or operation == 'favourite_save' and model.duplicate_favourite(self.config, payload['value']):
                raise FavouriteSaveRejected('favourite_duplicate')
            if payload['revision'] != self.config['revision']:
                raise ValueError('monitor_configuration_changed')
            if self._closed:
                raise ValueError('monitor_unavailable')
            if operation=='favourite_save' and 'id' not in payload['value']:
                registry=getattr(self,'identity_registry',None)
                if registry is not None and registry.status!='ready':
                    raise FavouriteSaveRejected('station_association_needs_review')
            try:
                candidate=await self.hass.async_add_executor_job(model.mutate,self.config,operation,payload['value'],DEFAULTS)
            except ValueError as error:
                if operation == 'favourite_save' and str(error) in ('favourite_duplicate', 'favourite_limit'):
                    raise FavouriteSaveRejected(str(error)) from error
                raise
            if operation=='monitor_save':
                cache=self.hass.data.get(DATA)
                catalog=await self.hass.async_add_executor_job(cache.catalog) if cache else {'presets':[]}
                available={p['id'] for p in catalog['presets']}
                if any(m['origin'] not in available for m in candidate['monitors']):raise ValueError('location_unavailable')
            if operation=='favourite_save':
                cache=self.hass.data.get(DATA)
                if cache is None:
                    raise ValueError('monitor_unavailable')
                rows=await self.hass.async_add_executor_job(partial(cache.eligible_projected_rows,viewer_id=self.owner_id))
                target=payload['value']['identity']
                if 'id' not in payload['value'] and any(model.identity(r)==target and r.get('association_status')=='needs_review' for r in rows):
                    raise FavouriteSaveRejected('station_association_needs_review')
                if 'id' not in payload['value'] and not any(model.identity(r)==target for r in rows):
                    raise ValueError('station_or_fuel_unavailable')
                if 'id' in payload['value'] and not any(
                    f['id']==payload['value']['id'] and f['identity']==target for f in self.config['favourites']
                ):
                    raise ValueError('favourite_identity_changed')
            await self.persist(candidate);self.config=candidate
        await self.async_request_refresh()

    async def identity_action(self,operation,payload):
        """Called only through the existing authenticated administrator boundary."""
        async with lock_wait(self.hass,'monitor_lock',self.lock):
            registry=getattr(self,'identity_registry',None)
            cache=self.hass.data.get(DATA)
            if self._closed or registry is None or cache is None:
                raise ValueError('identity_registry_unavailable')
            if operation=='identity_options':registry._legacy_cache.clear();registry.generation=None
            await registry.sync(cache,self.config,self.favourite_aliases)
            if cache is not self.hass.data.get(DATA) or registry.status=='ready' and registry.generation!=registry.token(cache,self.config,self.favourite_aliases):raise ValueError('local_cache_changed_retry')
            if operation=='identity_options':
                if set(payload)-{'text'}:raise ValueError('identity_review_input')
                text=payload.get('text','')
                if type(text) is not str or len(text)>120:raise ValueError('identity_review_input')
                return registry.review_options(text)
            if operation=='identity_retire':
                if set(payload)!={'digest'} or type(payload['digest']) is not str:raise ValueError('identity_review_input')
                await registry.retire(payload['digest'])
            elif operation=='identity_rollback':
                if set(payload)!={'revision'} or type(payload['revision']) is not int:
                    raise ValueError('identity_review_input')
                await registry.rollback(payload['revision'])
            elif operation=='identity_review':
                if (set(payload)-{'key','action','target','revision','confirm_location_change','reference_id'}
                        or not {'key','action','target','revision'}<=set(payload)
                        or type(payload['revision']) is not int
                        or type(payload.get('confirm_location_change',False)) is not bool
                        or type(payload['key']) is not list or len(payload['key'])!=3):
                    raise ValueError('identity_review_input')
                await registry.review(payload['key'],payload['action'],payload['target'],payload['revision'],
                    confirm_location_change=payload.get('confirm_location_change',False),
                    reference_id=payload.get('reference_id'))
            else:raise ValueError('identity_review_action')
        await self.async_request_refresh()
        return await self.public_snapshot(self.owner_id)

    def public_locations(self, viewer_id):
        """Bounded configured identities; never wait for price/history evaluation.

        Configuration/data are replaced, not mutated, on the event loop. The HTTP
        owner/generation check rejects replacement or unload during serialisation.
        No catalogue scan is needed just to show saved names.
        """
        if self._closed:
            raise ValueError('monitor_unavailable')
        favourites = deepcopy(self.config['favourites'])
        values = {}
        for item in favourites:
            current = (self.data or {}).get('favourites', {}).get(item['id'], {})
            permitted = self.permitted(item['identity'][0], viewer_id)
            point = current.get('location') or (current.get('current') or {}).get('directions')
            values[item['id']] = {'location': deepcopy(point) if permitted else None}
        monitors = [{key: item[key] for key in ('id', 'name', 'origin')}
                    for item in self.config.get('monitors', ())]
        return {'revision': self.config['revision'], 'favourites': favourites, 'monitors': monitors,
                'max_favourites': model.MAX_FAVOURITES, 'values': {'favourites': values}}

    def public(self,viewer_id,include_history=True):
        cache = self.hass.data.get(DATA)
        wa_snapshot = getattr(getattr(cache,'host',None),'snapshots',{}).get('WA')
        value={'identity_registry':self.identity_registry.summary() if getattr(self,'identity_registry',None) else None,'version':1,'revision':self.config['revision'],'monitors':deepcopy(self.config['monitors']),
            'favourites':deepcopy(self.config['favourites']),'statistics':deepcopy(self.config['statistics']),
            'values':deepcopy(self.data or {}),'storage':self.storage_state,'max_favourites':model.MAX_FAVOURITES,
            'history_max_points_per_favourite':model.MAX_POINTS,'alias_storage':self.alias_storage_state}
        wa_previews = value['values'].pop('wa_monitor_preview', {})
        wa_favourites = value['values'].pop('wa_favourite_preview', {})
        allow_wa_preview = wa_snapshot is not None and self.permitted('WA',viewer_id,surface='preview')
        if allow_wa_preview:
            value['preview_only_providers']=['WA']
        if not self.last_update_success:
            for monitor in value['values'].get('monitors',{}).values():
                monitor.update(cheapest=None,nearest=None,status='evaluation_unavailable')
            for favourite in value['values'].get('favourites',{}).values():
                favourite.update(current=None,status='evaluation_unavailable')
            value['values']['statistics']=None
        for monitor in value['values'].get('monitors',{}).values():
            for rank in ('cheapest','nearest'):
                row=monitor[rank]
                if row and not self.permitted(row['provider'],viewer_id):monitor[rank]=None
        if allow_wa_preview and self.last_update_success:
            now = datetime.now(UTC)
            for monitor_id, ranks in wa_previews.items():
                monitor = value['values']['monitors'].get(monitor_id)
                eligible = {rank: row for rank, row in ranks.items() if wa_preview_current(row, now)}
                if monitor is not None and eligible:
                    monitor.update(eligible, status='available')
        for f in value['favourites']:
            if not self.permitted(f['identity'][0],viewer_id):
                value['values'].setdefault('favourites',{})[f['id']]={'current':None,'points':[],'status':'source_use_not_cleared'}
        if allow_wa_preview and self.last_update_success:
            for favourite_id,row in wa_favourites.items():
                if wa_preview_current(row,now):
                    value['values']['favourites'][favourite_id].update(current=row,status='available')
        missing = [f for f in value['favourites'] if self.permitted(f['identity'][0],viewer_id)
                   and not value['values'].get('favourites',{}).get(f['id'],{}).get('current')]
        locations = (cache.favourite_locations([f['identity'] for f in missing],viewer_id,reference_ids=[f['id'] for f in missing]) if hasattr(cache,'identity_key') else cache.favourite_locations([f['identity'] for f in missing],viewer_id)) if missing and hasattr(cache,'favourite_locations') else {}
        for f in missing:
            point = locations.get((f['id'],),locations.get(tuple(f['identity'][:3])))
            if point:
                value['values'].setdefault('favourites',{}).setdefault(f['id'],{})['location'] = point
        if include_history:
            now=datetime.now(UTC)
            for f in value['favourites']:
                if self.permitted(f['identity'][0],viewer_id):
                    value['values'].setdefault('favourites',{}).setdefault(f['id'],{}).update(model.history_summary(self.config['history'].get(f['id'],[]),now))
        active = {item['id']: item for item in value['favourites']}
        value['favourite_history_aliases'] = [
            {'id': alias_id, 'name': alias['item']['name'], 'primary': alias['primary'],
             'points': deepcopy(alias['points'])}
            for alias_id, alias in self.favourite_aliases.items()
            if include_history and alias['primary'] in active and self.permitted(alias['item']['identity'][0], viewer_id)
        ]
        stats=value['values'].get('statistics')
        if stats and any(not self.permitted(r['provider'],viewer_id,surface='statistics') for g in stats['temporal_groups'].values() for r in (g['lowest'],g['highest'])):
            value['values']['statistics']=None
        elif stats:
            original=(self.data or {}).get('statistics') or {}
            combined,stats['combined_until']=self.statistics_extrema(original)
            stats['combined']=deepcopy(combined)
        return value

    def public_generation(self,viewer_id):
        cache=self.hass.data.get(DATA)
        return (id(cache),cache.compact_generation(viewer_id) if hasattr(cache,'compact_generation') else None,self.config['revision'],self._closed)

    async def public_snapshot(self,viewer_id,include_history=True):
        async with lock_wait(self.hass,'monitor_lock',self.lock):
            if self._closed:raise ValueError('monitor_unavailable')
            generation=self.public_generation(viewer_id)
            value=await self.hass.async_add_executor_job(self.public,viewer_id,include_history)
            if self._closed or self.public_generation(viewer_id)!=generation:raise ValueError('monitor_inputs_changed')
            return value


async def setup(hass,entry):
    owner=await hass.auth.async_get_owner()
    coordinator=PriceMonitors(hass,entry,owner.id if owner else None)
    await coordinator.initialise();hass.data[KEY]=coordinator
    from homeassistant.helpers.dispatcher import async_dispatcher_connect
    from homeassistant.config_entries import SIGNAL_CONFIG_ENTRY_CHANGED

    @callback
    def entry_changed(_change, changed_entry):
        # The owner update listener refreshes after applying saved-place changes.
        if changed_entry.domain == entry.domain and changed_entry.entry_id != entry.entry_id:
            coordinator.async_queue_refresh()

    entry.async_on_unload(async_dispatcher_connect(
        hass, 'fpa_fuelcheck_family_updated', coordinator.async_queue_refresh
    ))
    entry.async_on_unload(async_dispatcher_connect(
        hass, SIGNAL_CONFIG_ENTRY_CHANGED, entry_changed
    ))
    return coordinator

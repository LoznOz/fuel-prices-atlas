"""One request-local consumer over independent FuelCheck source snapshots."""
from collections import Counter
from datetime import UTC,datetime,timedelta
from pathlib import Path
import hashlib
import math

from .core_bridge import core_module
from .nsw_consumer import Cache as NSWCache
from .source_time_interpretation import timezone_metadata, source_projection
from dataclasses import dataclass,field

adapter=core_module('adapters.fuelcheck_family')
core=core_module('provisional_prices')
geometry=core_module('geometry_runtime')
Coordinates=core_module('models').Coordinates
OPTION='fuelcheck_family_review'
FACTORY='_fpa_fuelcheck_family_offline_factory'
DATA='_fpa_fuelcheck_family_review'
REGISTERED='_fpa_fuelcheck_family_registered'
MAXIMUM_AGE=timedelta(hours=6) # Existing explicit review policy; not a provider TTL or approved live cadence.

@dataclass(slots=True)
class Source:
    """Approved host supplies restored datasets and, optionally, one shared scheduler."""
    datasets:tuple=field(repr=False)
    scheduler:object|None=field(default=None,repr=False)
    persist:object|None=field(default=None,repr=False)
    selectors:tuple=('NSW','TAS')

def settings(options):
    value=options.get(OPTION,{'version':1,'enabled':False})
    if type(value) is not dict or set(value)!={'version','enabled'} or type(value['version']) is not int or value['version']!=1 or type(value['enabled']) is not bool:
        raise ValueError('invalid_family_options')
    return value['enabled']

class Classification:
    """Existing ABS-derived 100 m polygons, with an uncertainty buffer at edges."""
    def __init__(self,states=('NSW','ACT','TAS')):
        codes={'NSW':'1','VIC':'2','QLD':'3','TAS':'6','ACT':'8'}
        if type(states) is not tuple or not states or any(s not in codes for s in states):raise ValueError('classification_states_invalid')
        self.states=states;self.codes=codes
        self.asset=Path(geometry.__file__).with_name('data')/'au_states_abs_asgs2026_100m.geojson'
        self.sha256=hashlib.sha256(self.asset.read_bytes()).hexdigest()
        self.geometry=geometry.ABSJurisdictionGeometry(self.asset)
        self.polygons={};self.edges={}
        for state,code in ((state,codes[state]) for state in states):
            f=self.geometry._features[code]
            self.polygons[state]=[(p,geometry._bbox((p,))) for p in f.polygons]
            for polygon in f.polygons:
                for ring in polygon:
                    for a,b in zip(ring,ring[1:]+ring[:1]):
                        for x in range(math.floor((min(a[0],b[0])-.004)*10),math.floor((max(a[0],b[0])+.004)*10)+1):
                            for y in range(math.floor((min(a[1],b[1])-.004)*10),math.floor((max(a[1],b[1])+.004)*10)+1):
                                self.edges.setdefault((x,y),[]).append((a,b))
    def classify(self,point):
        hits=[];near=False
        for state in self.states:
            f=self.geometry._features[self.codes[state]]
            lon,lat=point.longitude,point.latitude
            if not f.bbox[0]-.01<=lon<=f.bbox[2]+.01 or not f.bbox[1]-.01<=lat<=f.bbox[3]+.01:continue
            if any(box[0]<=lon<=box[2] and box[1]<=lat<=box[3] and geometry._point_in_polygon(lon,lat,p)
                   for p,box in self.polygons[state]):hits.append(state)
        for a,b in self.edges.get((math.floor(point.longitude*10),math.floor(point.latitude*10)),()):
            if geometry._segment_distance_km(point.longitude,point.latitude,a,b)<=.2:
                near=True;break
        return {'geographical_jurisdiction':hits[0] if len(hits)==1 and not near else None,
            'classification_confidence':'inside_packaged_boundary' if len(hits)==1 and not near else 'boundary_uncertain_or_unclassified',
            'boundary_asset_sha256':self.sha256,'boundary_uncertainty_km':.2}

class Cache(NSWCache):
    def __init__(self,datasets,*,enabled=False,names=None):
        if type(enabled) is not bool:raise ValueError('explicit_enablement_required')
        rows=tuple(datasets)
        if any(type(d) is not adapter.Dataset for d in rows) or len({d.acquisition.selector for d in rows})!=len(rows):
            raise ValueError('distinct_typed_source_domains_required')
        self.datasets={d.acquisition.selector:d for d in rows};self.enabled=enabled
        from .fuel_names import overrides
        self.names=overrides(names);self.classifier=Classification();self.classifications={}
        self.pools={code:tuple(r for d in rows for r in d.observations if r.native_product==code) for code in sorted(adapter.LIQUID_CODES)}
        self.places={r.station_fingerprint:r for d in rows for r in d.observations}
        for key,row in self.places.items():self.classifications[key]=self.classifier.classify(row.location)
        self.presets={
            'bangalow':('Bangalow public test point',Coordinates(-28.686,153.520)),
            'canberra':('Canberra public test point',Coordinates(-35.2809,149.1300)),
            'queanbeyan':('Queanbeyan public test point',Coordinates(-35.354,149.232)),
            'hobart':('Hobart public test point',Coordinates(-42.8821,147.3272)),
            'launceston':('Launceston public test point',Coordinates(-41.4332,147.1441))}
        self.fetch_status={s:'retained_snapshot' for s in self.datasets}
    def catalog(self):
        from .fuel_names import label
        return {'profile':adapter.PROFILE,'version':adapter.VERSION,'enabled':self.enabled,
            'products':[{'code':c,'canonical':adapter.canonical_for(c),'label':label(adapter.canonical_for(c),self.names),
                'validated_records':len(rows)} for c,rows in self.pools.items() if rows],
            'presets':[{'id':k,'label':v[0]} for k,v in self.presets.items()],
            'source':'FuelCheck provider family; separate NSW-side and TAS snapshots',
            'geocoding':'Offline retained station-address selection; no general geocoder.',
            'coverage':'Supplied NSW-side (including classified ACT) and TAS records; completeness unproven.'}
    def domain_status(self,now):
        now=adapter.utc(now);result={}
        for selector in adapter.DOMAINS:
            d=self.datasets.get(selector)
            if d is None:
                result[selector]={'cache_state':'missing','fetch_status':self.fetch_status.get(selector,'not_fetched')};continue
            a=d.acquisition;age=(now-adapter.utc(a.finished_at)).total_seconds() if a.finished_at else None
            phase='unknown_acquisition' if age is None else 'future_acquisition' if age<0 else 'expired' if age>MAXIMUM_AGE.total_seconds() else 'eligible_by_review_policy'
            counts=Counter(self.classifications[r.station_fingerprint]['geographical_jurisdiction'] or 'uncertain'
                for r in {r.station_fingerprint:r for r in d.observations}.values())
            result[selector]={**d.summary(),'cache_state':phase,'fetch_status':self.fetch_status.get(selector,'not_fetched'),
                'age_seconds':age,'geographical_station_counts':dict(counts),'coverage_complete':False,**timezone_metadata(selector)}
        return result
    def query(self,value,*,now=None):
        request=self.parse(value);now=adapter.utc(now if now is not None else datetime.now(UTC))
        rows=self.pools[request.product];enabled=self.enabled and request.enabled
        domains=self.domain_status(now)
        if request.mode=='current':
            policy=core.ProvisionalPolicy(enabled=True,approval_reference='FPA-FUELCHECK-LIVE-01:offline-verified-path',
                profile_id=adapter.PROFILE,profile_version=adapter.VERSION,as_of=now,maximum_acquisition_age=MAXIMUM_AGE) if enabled else core.ProvisionalPolicy()
            views={kind:core.rank_provisional(rows,centre=request.origin,radius_km=request.radius_km,policy=policy,ranking=kind)
                for kind in ('nearest','cheapest')}
            ranked={k:v.results for k,v in views.items()};matched=views['nearest'].eligible_count
            exclusions=dict(views['nearest'].exclusions)
        else:
            # Historical inspection is a separate operation, never current eligibility.
            # No synthetic acquisition timestamp or cache freshness is assigned.
            candidates=[]
            if enabled:
                for row in rows:
                    distance=core._distance_km(request.origin,row.location)
                    if distance<=request.radius_km:candidates.append(core.ProvisionalRank(row,distance))
            ranked={k:core._ordered_provisional(candidates,ranking=k,limit=5) for k in ('nearest','cheapest')}
            matched=len(candidates);exclusions={}
        def project(item):
            r=item.observation;selector=next(s for s,d in adapter.DOMAINS.items() if d==r.source_domain)
            return {'station_name':r.station_name,'address':r.source_address,'station_code':r.station_code,
                'source_state':selector,'source_domain':r.source_domain,'price_exact':str(r.price),'distance_km':item.distance_km,
                'native_fuel':r.native_product,'canonical_fuel':adapter.canonical_for(r.native_product),
                'source_update_original':r.raw_source_time,'availability':'unknown',
                **source_projection(selector,r.raw_source_time,r.acquisition_finished_at),
                'interpretation':'provisional','acquired_utc':r.acquisition_finished_at.isoformat() if r.acquisition_finished_at else None,
                **self.classifications[r.station_fingerprint]}
        return {'nearest':[project(r) for r in ranked['nearest']],'cheapest':[project(r) for r in ranked['cheapest']],
            'status':'profile_disabled' if not enabled else 'historical_snapshot_inspection' if request.mode=='archive' else 'current_eligibility',
            'mode':request.mode,'fuel':request.product,'radius_km':request.radius_km,'eligible':matched,
            'matched_records':matched,'eligibility_basis':'not_evaluated_historical_only' if request.mode=='archive' else 'original_acquisition_age',
            'domains':domains,'exclusions':exclusions,'source':'FuelCheck NSW/ACT/TAS family',
            'explanation':adapter.EXPLANATION+(' Historical snapshots may have different or unknown acquisition times; these are not current-price results.' if request.mode=='archive' else ''),
            'acquired_utc':None,'acquisition_age_seconds':None,'archive_as_of_utc':None,
            'current_cache':'see_independent_domains','coverage_complete':False,'provider_calls':0,'verified_canonical_prices':0}

async def setup(hass,entry,*,still_current=None,startup_profile=False):
    factory=hass.data.get(FACTORY);enabled=settings(entry.options)
    from .local_installation import KEY as LOCAL_KEY
    if LOCAL_KEY in hass.data and OPTION not in entry.options:
        # Failed dev14 flows could save the owner before local setup existed.
        # Restore its cache consumer without changing saved options or grants.
        enabled=True
    if not callable(factory):
        if enabled:raise ValueError('approved_family_source_unavailable')
        return
    from .startup import executor
    async def run(operation,fn,*args):
        if startup_profile:return await executor(hass,operation,fn,*args)
        return await hass.async_add_executor_job(fn,*args)
    loaded=await run('owner_family_source',factory)
    source=loaded if type(loaded) is Source else Source(tuple(loaded))
    if source.scheduler is not None:
        Scheduler=core_module('providers.fuelcheck_family').FullScheduler
        if type(source.scheduler) is not Scheduler:raise ValueError('reviewed_family_scheduler_required')
        if {s:adapter.checkpoint(d) for s,d in source.scheduler.datasets.items()}!={d.acquisition.selector:adapter.checkpoint(d) for d in source.datasets}:
            raise ValueError('scheduler_source_lineage_mismatch')
        if enabled and source.scheduler.session.enabled and not callable(source.persist):raise ValueError('durable_source_state_required')
    cache=await run('owner_family_projection',lambda:Cache(source.datasets,enabled=enabled,names=entry.options.get('fuel_display_names')))
    cache.source=source
    from .multi_consumer import wrap
    cache=await run('owner_search_index',wrap,hass,entry,cache)
    if source.scheduler is not None:cache.fetch_status=dict(source.scheduler.status)
    if still_current is not None and not still_current():return
    owned=[cache]
    def discard_cache():
        current=owned[0]
        current.enabled=False
        if hass.data.get(DATA) is current:hass.data.pop(DATA,None)
    # Bind cleanup before publication; Core invokes it even if later setup fails.
    # Keep only the latest cache from this generation, never another publisher.
    entry.async_on_unload(discard_cache)
    hass.data[DATA]=cache
    if not hass.data.get(REGISTERED):
        from .fuelcheck_view import register
        register(hass);hass.data[REGISTERED]=True
    from .local_installation import KEY as LOCAL_KEY
    local=hass.data.get(LOCAL_KEY)
    permitted=source.scheduler is not None and (source.scheduler.session.enabled or
        local is not None and local.family_enabled())
    if enabled and permitted:
        from homeassistant.helpers.event import async_track_time_interval
        from homeassistant.helpers.dispatcher import async_dispatcher_send
        active=True
        def stop():
            nonlocal active
            active=False
            if source.scheduler.session.enabled:source.scheduler.session.pause_reason='unloaded'
            source.scheduler.session.enabled=False
        entry.async_on_unload(stop)
        refreshing=False
        async def scheduled_refresh(_now):
            nonlocal refreshing
            if not active or refreshing:return
            refreshing=True
            try:await refresh_once(_now)
            finally:refreshing=False
        async def refresh_once(_now):
            if not active:return
            await source.scheduler.tick(selectors=source.selectors)
            # Save acquisition/status lineage before publishing a refreshed cache.
            try:await hass.async_add_executor_job(source.persist,source.scheduler.checkpoint())
            except Exception:
                stop()
                current=hass.data.get(DATA)
                if current is not None and getattr(current,'source',None) is source:
                    current.fetch_status={s:'state_persistence_failed' for s in adapter.DOMAINS}
                    async_dispatcher_send(hass,'fpa_fuelcheck_family_updated')
                return
            from .fuelcheck_runtime import HOST
            if HOST in hass.data:hass.data[HOST].request_reauthentication()
            if not active:return
            datasets=tuple(source.scheduler.datasets.values())
            replacement=await hass.async_add_executor_job(lambda:Cache(datasets,enabled=True,names=entry.options.get('fuel_display_names')))
            if not active:return
            replacement.source=source;replacement.fetch_status=dict(source.scheduler.status)
            replacement=await hass.async_add_executor_job(wrap,hass,entry,replacement)
            if not active:return
            owned[0]=replacement
            hass.data[DATA]=replacement
            async_dispatcher_send(hass,'fpa_fuelcheck_family_updated')
        entry.async_on_unload(async_track_time_interval(hass,scheduled_refresh,timedelta(minutes=1)))

async def options_step(flow,user_input=None):
    import voluptuous as vol
    if not callable(flow.hass.data.get(FACTORY)):return flow.async_abort(reason='nsw_offline_source_unavailable')
    if user_input is not None:
        if type(user_input) is not dict or set(user_input)!={'enabled'} or type(user_input['enabled']) is not bool:
            return flow.async_show_form(step_id='fuelcheck_review',errors={'base':'invalid_nsw_review'},
                data_schema=vol.Schema({vol.Required('enabled',default=False):bool}))
        return flow.async_create_entry(title='',data={**flow.config_entry.options,OPTION:{'version':1,'enabled':user_input['enabled']}})
    return flow.async_show_form(step_id='fuelcheck_review',data_schema=vol.Schema({vol.Required('enabled',default=settings(flow.config_entry.options)):bool}))

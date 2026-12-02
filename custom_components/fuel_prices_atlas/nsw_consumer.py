"""Request-local cached NSW review; no transport, persistence or location logging."""
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import math

from .core_bridge import core_module

adapter=core_module('adapters.nsw_provisional_v2')
core=core_module('provisional_prices')
Coordinates=core_module('models').Coordinates
OPTION='nsw_provisional_review'
FACTORY='_fpa_nsw_consumer_offline_factory'
DATA='_fpa_nsw_consumer_review'
REGISTERED='_fpa_nsw_consumer_registered'


def settings(options):
    value=options.get(OPTION,{'version':2,'enabled':False})
    if (type(value) is not dict or set(value)!={'version','enabled'} or type(value['version']) is not int
            or value['version']!=2 or type(value['enabled']) is not bool):
        raise ValueError('invalid_nsw_review_options')
    return value['enabled']


@dataclass(frozen=True,slots=True)
class Search:
    enabled:bool
    mode:str
    product:str
    radius_km:float
    origin:object


class Cache:
    def __init__(self,dataset,*,enabled=False,names=None):
        if type(dataset) is not adapter.Dataset or dataset.profile_version!='2':
            raise ValueError('compatible_offline_dataset_required')
        self.dataset=dataset
        self.enabled=enabled
        from .fuel_names import overrides
        self.names=overrides(names)
        # Immutable per-product pools: filtering cannot leak another fuel into Core.
        self.pools={code:tuple(r for r in dataset.observations if r.native_product==code)
                    for code in sorted(adapter.LIQUID_CODES)}
        self.places={r.station_fingerprint:r for r in dataset.observations}
        self.presets={'bangalow':('Bangalow public test point',Coordinates(-28.686,153.520))}
        for label,code in (('ballina','20162'),('byron_bay','683')):
            row=next((r for r in dataset.observations if r.station_code==code),None)
            if row:self.presets[label]=(label.replace('_',' ').title()+' - '+row.station_name+' station point',row.location)

    def catalog(self):
        from .fuel_names import label
        return {'profile':adapter.PROFILE_ID,'version':'2','enabled':self.enabled,
                'products':[{'code':code,'canonical':adapter.canonical_for(code),
                             'label':label(adapter.canonical_for(code),self.names), 'validated_records':len(rows)}
                            for code,rows in self.pools.items() if rows],
                'presets':[{'id':key,'label':value[0]} for key,value in self.presets.items()],
                'source':'NSW Government FuelCheck v2; retained offline capture',
                'geocoding':'Offline retained station-name/address lookup only; select a match. No general geocoder.',
                'coverage':'NSW-side supplied snapshot, including some ACT; no QLD availability/completeness assertion.'}

    def lookup(self,text):
        if type(text) is not str or not 2<=len(text.strip())<=120 or not text.isprintable():
            raise ValueError('invalid_location_search')
        terms=text.casefold().split()
        hits=[(key,row) for key,row in self.places.items()
              if all(t in (row.station_name+' '+row.source_address).casefold() for t in terms)]
        hits.sort(key=lambda hit:(hit[1].source_address.casefold(),hit[1].station_name.casefold(),hit[0]))
        return {'matches':[{'id':key,'label':row.station_name+' / '+row.source_address,
                            'latitude':float(row.location.latitude),'longitude':float(row.location.longitude)} for key,row in hits[:12]],
                'total_matches':len(hits),'limited':len(hits)>12,'method':'retained_station_address',
                'instruction':'Select a specific station point. Address text is not a verified suburb boundary or general geocode.'}

    def parse(self,value):
        if type(value) is not dict or set(value)!={'enabled','mode','fuel','radius_km','origin'}:
            raise ValueError('invalid_search')
        enabled,mode,fuel,radius=value['enabled'],value['mode'],value['fuel'],value['radius_km']
        if type(enabled) is not bool or mode not in ('archive','current') or fuel not in self.pools:
            raise ValueError('invalid_search')
        if type(radius) not in (int,float) or not 0<=radius<=500 or not math.isfinite(radius):
            raise ValueError('invalid_radius')
        origin=value['origin']
        if type(origin) is not dict:raise ValueError('invalid_origin')
        if set(origin)=={'preset'} and type(origin['preset']) is str and origin['preset'] in self.presets:
            point=self.presets[origin['preset']][1]
        elif set(origin)=={'place'} and type(origin['place']) is str and origin['place'] in self.places:
            point=self.places[origin['place']].location
        elif set(origin)=={'latitude','longitude'}:
            lat,lon=origin['latitude'],origin['longitude']
            if (type(lat) not in (int,float) or type(lon) not in (int,float) or not -90<=lat<=90
                    or not -180<=lon<=180 or not math.isfinite(lat) or not math.isfinite(lon)):
                raise ValueError('invalid_coordinates')
            point=Coordinates(lat,lon)
        else:raise ValueError('invalid_origin')
        return Search(enabled,mode,fuel,radius,point)

    def query(self,value,*,now=None):
        request=self.parse(value)
        now=now or datetime.now(timezone.utc)
        acquired=self.dataset.acquisition.finished_at
        archive_at=acquired+timedelta(minutes=1) if acquired else None
        enabled=self.enabled and request.enabled
        effective=archive_at if request.mode=='archive' else now
        enabled=enabled and effective is not None
        policy=(core.ProvisionalPolicy(enabled=True,approval_reference='FPA-NSW-CONSUMER-04:local-offline-review',
                    profile_id=adapter.PROFILE_ID,profile_version='2',as_of=effective,
                    maximum_acquisition_age=timedelta(hours=6)) if enabled else core.ProvisionalPolicy())
        pool=self.pools[request.product]
        views={kind:core.rank_provisional(pool,centre=request.origin,radius_km=request.radius_km,
                     policy=policy,ranking=kind) for kind in ('nearest','cheapest')}
        def project(result):
            row=result.observation
            return {'station_name':row.station_name,'address':row.source_address,'station_code':row.station_code,
                    'price_exact':str(row.price),'distance_km':result.distance_km,'native_fuel':row.native_product,
                    'canonical_fuel':adapter.canonical_for(row.native_product),'source_update_original':row.raw_source_time,
                    'source_update_zone':'unknown','availability':'unknown','interpretation':'provisional'}
        age=(now-acquired).total_seconds() if acquired else None
        phase=('unknown_acquisition' if acquired is None else 'future_acquisition' if age<0
               else 'expired' if age>21600 else 'eligible_by_review_policy')
        state=('profile_disabled' if not self.enabled or not request.enabled else 'unknown_acquisition' if acquired is None
               else 'archived_provisional' if request.mode=='archive' else phase)
        return {'nearest':[project(r) for r in views['nearest'].results],
                'cheapest':[project(r) for r in views['cheapest'].results],
                'status':state,'mode':request.mode,'fuel':request.product,
                'canonical_fuel':adapter.canonical_for(request.product),'radius_km':request.radius_km,
                'eligible':views['nearest'].eligible_count,'exclusions':dict(views['nearest'].exclusions),
                'acquired_utc':acquired.isoformat() if acquired else None,'acquisition_age_seconds':age,
                'archive_as_of_utc':archive_at.isoformat() if archive_at else None,'current_cache':phase,
                'source':'NSW Government FuelCheck v2; retained capture','profile':adapter.PROFILE_ID,'version':'2',
                'explanation':adapter.EXPLANATION,'source_timezone':'unknown','availability':'unknown',
                'coverage_complete':False,'qld_data_availability':'not_asserted',
                'provider_calls':0,'verified_canonical_prices':0}


async def setup(hass,entry):
    factory=hass.data.get(FACTORY)
    enabled=settings(entry.options)
    if not callable(factory):
        if enabled:raise ValueError('approved_local_offline_source_unavailable')
        return
    dataset=await hass.async_add_executor_job(factory)
    cache=Cache(dataset,enabled=enabled,names=entry.options.get('fuel_display_names'))
    def discard_cache():
        cache.enabled=False
        if hass.data.get(DATA) is cache:hass.data.pop(DATA,None)
    # Core runs entry callbacks after failed/cancelled setup as well as unload.
    entry.async_on_unload(discard_cache)
    hass.data[DATA]=cache
    if not hass.data.get(REGISTERED):
        from .nsw_view import register
        register(hass)
        hass.data[REGISTERED]=True


async def options_step(flow,user_input=None):
    import voluptuous as vol
    if not callable(flow.hass.data.get(FACTORY)):
        return flow.async_abort(reason='nsw_offline_source_unavailable')
    if user_input is not None:
        if type(user_input) is not dict or set(user_input)!={'enabled'} or type(user_input['enabled']) is not bool:
            return flow.async_show_form(step_id='nsw_review',errors={'base':'invalid_nsw_review'},
                                        data_schema=vol.Schema({vol.Required('enabled',default=False):bool}))
        return flow.async_create_entry(title='',data={**flow.config_entry.options,
                      OPTION:{'version':2,'enabled':user_input['enabled']}})
    return flow.async_show_form(step_id='nsw_review',data_schema=vol.Schema({
        vol.Required('enabled',default=settings(flow.config_entry.options)):bool}))

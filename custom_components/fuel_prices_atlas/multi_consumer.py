"""One request-local search interface; source eligibility precedes shared Core ordering."""
from collections import Counter
from copy import copy
from dataclasses import replace
from datetime import UTC,datetime,timedelta
from decimal import Decimal
import hashlib,json
from pathlib import Path
from . import provider_snapshots as s
from . import provider_compliance as compliance
from .navigation import destination
from . import consumer_presentation as presentation
from .core_bridge import core_module
from .price_measurement import AU_BASIS, PriceBasis, basis_label
from .nsw_consumer import Cache as BaseCache
from .fuelcheck_consumer import MAXIMUM_AGE,DATA
from .source_time_interpretation import source_projection

rank=core_module('provisional_prices')
Coordinates=core_module('models').Coordinates
ordering=core_module('cached_ordering')
NOTICE_PRESENTATION=json.loads(Path(__file__).with_name('notice_presentation.json').read_text(encoding='utf-8'))
FAMILY_PRODUCTS={'PDL':'premium_diesel','U91':'u91','P95':'p95','P98':'p98','E10':'e10','E85':'e85','DL':'diesel','B20':'b20','LPG':'lpg'}
_RELATED_SCOPES=object()

def fuel_availability(row):
    """Only admitted consumer semantics; missing consumer fields are not stock claims."""
    explicit=getattr(row,'fuel_availability',None)
    if explicit in ('reported_available','reported_unavailable','not_provided','unknown'):return explicit
    if row.provider in ('VIC','NT'):return 'reported_available'
    return 'not_provided'  # FuelCheck/QLD normal prices and WA RSS have no admitted stock field


class Cache(BaseCache):
    def __init__(self,family,host,names=None,home=None,preferences=None,owner=None):
        self.family=family;self.host=host;self.names=family.names;self.presets=dict(family.presets)
        self.preferences=preferences
        for key,label,lat,lon in (('brisbane','Brisbane',-27.4698,153.0251),('gold_coast','Gold Coast',-28.0167,153.4),
            ('tweed','Tweed Heads border',-28.176,153.54),('melbourne','Melbourne',-37.8136,144.9631),
            ('geelong','Geelong',-38.1499,144.3617),('perth','Perth',-31.9523,115.8613),('fremantle','Fremantle',-32.0569,115.7439),
            ('coolangatta','Coolangatta (QLD–NSW border)',-28.168,153.536),
            ('albury_wodonga','Albury–Wodonga (NSW–VIC border)',-36.098,146.905),
            ('goondiwindi','Goondiwindi (QLD–NSW border)',-28.548,150.307),
            ('border_village','Border Village (SA–WA border)',-31.639,129.006),
            ('kununurra','Kununurra (WA–NT border area)',-15.774,128.739)):
            self.presets[key]=(label+' public test point',Coordinates(lat,lon))
        if home is not None:self.presets['home']=('Home',Coordinates(home.latitude,home.longitude))
        self.owner=owner;self.reference_presets=dict(self.presets)
        from threading import RLock
        self._row_cache={'lock':RLock(),'key':None,'rows':None,'sources':None}
        self._availability_cache={}
        self._family_metadata={}
        self.pools={};self.places={};self._index()
    @property
    def enabled(self):return self.family.enabled
    @enabled.setter
    def enabled(self,value):self.family.enabled=value
    @property
    def datasets(self):return self.family.datasets
    @property
    def source(self):return self.family.source if hasattr(self.family,'source') else None
    @property
    def fetch_status(self):return self.family.fetch_status
    @fetch_status.setter
    def fetch_status(self,value):self.family.fetch_status=value
    def _rows(self):
        datasets=tuple(self.family.datasets.items());snapshots=tuple(self.host.snapshots.items())
        family_decisions=tuple((key,value,self.compliance_reason(key,action='store')) for key,value in datasets)
        # Compliance/status may acquire the routine lock. Resolve it before
        # the row-cache lock: status projection holds the routine lock while
        # reading these rows, so the opposite order can deadlock both requests.
        decisions=[]
        for k,v in snapshots:
            key_reason=self.compliance_reason(k,action='store')
            provider=v.provider
            store_reason=(key_reason if provider==k else
                self.compliance_reason(provider,action='store'))
            decisions.append((k,v,key_reason,store_reason))
        key=(tuple((k,id(v),reason) for k,v,reason in family_decisions),tuple((k,id(v),a,b) for k,v,a,b in decisions))
        allowed_family=tuple((k,v) for k,v,reason in family_decisions if not reason)
        allowed=tuple((k,v) for k,v,_,reason in decisions if not reason)
        with self._row_cache['lock']:
            if self._row_cache['key']==key:
                self._prepared=self._row_cache['prepared']
                self._future_rows=self._row_cache['future']
                return self._row_cache['rows']
            rows=self._build_rows(allowed_family,allowed)
            from .prepared_consumer import PreparedGeneration
            self._prepared=PreparedGeneration()
            from .price_quality import flags
            future = {}
            for row in rows:
                if row.basis == AU_BASIS and row.kind in s.FUTURE_PRICE_CALENDARS:
                    future.setdefault(row.canonical, []).append(row)
            self._future_rows = future
            self._row_cache.update(key=key,rows=rows,sources=(datasets,snapshots),prepared=self._prepared,
                                   quality=flags(rows),policy_quality={},future=future)
            return rows

    def _build_rows(self,datasets,snapshots):
        result=[]
        retained_metadata={}
        for _,d in datasets:
            a=d.acquisition
            metadata=self._family_metadata.get(a.body_sha256)
            if metadata is None:
                native=json.loads(d.raw_source)
                metadata={str(v.get('code')):v.get('brand') for v in native.get('stations',[]) if type(v) is dict}
            retained_metadata[a.body_sha256]=metadata
            for r in d.observations:
                result.append(s.Row('TAS' if a.selector=='TAS' else 'NSW',r.source_domain,r.station_code,r.station_name,r.source_address,
                    r.location,r.native_product,self.family.adapter.canonical_for(r.native_product) if hasattr(self.family,'adapter') else core_module('adapters.fuelcheck_family').canonical_for(r.native_product),
                    r.price,str(r.raw_amount),r.raw_source_time,None,a,'provisional',original=r,basis=r.basis,identity_metadata=dict(brand=metadata.get(r.station_code),source=a.body_sha256)))
        self._family_metadata=retained_metadata
        for _,snapshot in snapshots:
            result.extend(snapshot.rows)
        return tuple(result)
    def identity_legacy_evidence(self,identities):
        from .identity_evidence import retained
        return retained(self,identities)
    def identity_key(self,identity,reference_id=None):
        registry=getattr(self,'identity_registry',None)
        return registry.key(identity,reference_id) if registry else (*identity[:3],identity[4])
    def identity_info(self,identity,reference_id=None,current_record=False):
        registry=getattr(self,'identity_registry',None)
        return registry.info(identity,reference_id,current_record) if registry else {}
    def favourite_unavailable(self,identity,*,now,viewer_id,reference_id=None):
        provider=identity[0];snapshot=self.host.snapshots.get(provider)
        if snapshot is None or self.compliance_reason(provider,viewer_id=viewer_id):return False
        if provider=='NT':
            return any(key==(*identity[1:3],identity[4]) and end<=now<=end+s.MAX_AGE['NT']
                       for key,end in snapshot.unavailable)
        from .consumer_availability import unavailable_keys
        # At most one immutable generation per provider; expiry checked on every read.
        prices=next((d for d in snapshot.documents if d.envelope.operation=='prices'),None)
        end=prices.envelope.finished if prices else None
        if end is None or not end<=now<=end+s.MAX_AGE[provider]:return False
        with self._row_cache['lock']:
            cached=self._availability_cache.get(provider)
            if cached is None or cached[0] is not snapshot:
                try:keys=unavailable_keys(snapshot,now)
                except (ValueError,TypeError,KeyError,AttributeError) as error:
                    import logging
                    logging.getLogger(__name__).warning('FPA retained consumer availability interpretation unavailable for %s (%s); no stock assertion; inspect retained-source diagnostics',provider,type(error).__name__)
                    keys=frozenset()
                # A deterministic interpretation failure is not retried for the
                # same immutable generation and never queues provider acquisition.
                self._availability_cache[provider]=(snapshot,keys)
            else:keys=cached[1]
        saved=self.identity_key(identity,reference_id)
        return any(self.identity_key([*key[:3],'_',key[3]])==saved for key in keys)

    def controls(self,p):
        return getattr(self.host,'compliance_options',{}).get(p,self.host.options.get(p,{}).get('compliance')) if hasattr(self.host,'options') else None
    def compliance_reason(self,p,action='display',viewer_id=None):
        policy=compliance.binding(p)
        if policy is None:
            hass=getattr(self,'hass',None) or getattr(self.host,'hass',None)
            return compliance.legacy_use_reason(p,action,getattr(hass,'data',None))
        return compliance.reason(policy,self.controls(p),action=action,viewer_id=viewer_id,
            status=self.host.states.get(p,{}).get('status'))
    def row_use_reason(self,row,action,viewer_id,decisions):
        reason=decisions.get(row.provider)
        if reason:return reason
        scopes=decisions[_RELATED_SCOPES].get(row.provider,())
        if scopes:
            classifications=getattr(getattr(self,'family',None),'classifications',{})
            fingerprint=getattr(getattr(row,'original',None),'station_fingerprint',None)
            region=classifications.get(fingerprint,{}).get('geographical_jurisdiction')
            if region in scopes:return decisions.get(region,'legacy_use_metadata_missing')
            if not region:
                return next((decisions.get(scope,'legacy_use_metadata_missing') for scope in scopes
                             if decisions.get(scope,'legacy_use_metadata_missing')),None)
        return None
    def use_decisions(self,providers,action,viewer_id):
        scopes=set(providers)
        related={p:compliance.legacy_geographic_scopes(p) for p in scopes}
        for values in related.values():scopes.update(values)
        decisions={p:self.compliance_reason(p,action=action,viewer_id=viewer_id) for p in scopes}
        decisions[_RELATED_SCOPES]=related
        return decisions
    def quality_for_viewer(self,viewer_id):
        """Do not derive a visible anomaly from rows the viewer cannot use."""
        rows=getattr(self,'rows',())
        row_cache=getattr(self,'_row_cache',{})
        lock=row_cache.get('lock')
        decisions=Cache.use_decisions(self,{row.provider for row in rows},'display',viewer_id)
        if not any(reason for key,reason in decisions.items() if key is not _RELATED_SCOPES):
            if lock is None:return row_cache.get('quality',{})
            with lock:
                if row_cache.get('rows') is rows:return row_cache.get('quality',{})
            from .price_quality import flags
            return flags(rows)
        from .price_quality import flags
        selected=lambda:[row for row in rows if not Cache.row_use_reason(self,row,'display',viewer_id,decisions)]
        if lock is None or row_cache.get('rows') is not rows:return flags(selected())
        signature=(tuple(sorted((p,reason) for p,reason in decisions.items() if p is not _RELATED_SCOPES)),
                   tuple(sorted(decisions[_RELATED_SCOPES].items())))
        with lock:
            # Another generation may have replaced the rows before this lock.
            if row_cache.get('rows') is not rows:return flags(selected())
            cache=row_cache.setdefault('policy_quality',{})
            if signature not in cache:
                if len(cache)>=8:cache.pop(next(iter(cache)))
                cache[signature]=flags(selected())
            return cache[signature]
    def source_licences(self):
        return [self.source_licence(p) for p in ('NSW','ACT','TAS','QLD','VIC','WA','NT')]
    def source_licence(self,provider):
        if provider=='WA':
            from .wa_support import source_information
            snapshot=self.host.snapshots.get(provider)
            return source_information(getattr(snapshot,'source_notices',()))
        return compliance.information(provider,self.controls(provider),self.host.states.get(provider,{}).get('status'))
    def catalog_private(self,viewer_id):
        view=copy(self);value=view.catalog()
        decisions=Cache.use_decisions(view,{r.provider for r in view.rows},'display',viewer_id)
        counts=Counter(r.canonical for r in view.rows if not Cache.row_use_reason(view,r,'display',viewer_id,decisions))
        for product in value['products']:
            product['validated_records']=counts[product['canonical']]
        return value
    def favourite_locations(self, identities, viewer_id, reference_ids=None):
        """Read verified station coordinates independently of the saved fuel price.

        One bounded scan of the already prepared rows; no query, acquisition,
        geographic search, history write or admission-policy change.
        """
        key_fn=getattr(self,'identity_key',lambda i,reference_id=None:(*i[:3],i[4]))
        requested={((reference_ids[n],) if reference_ids else tuple(i[:3])):(i,reference_ids[n] if reference_ids else None) for n,i in enumerate(identities)}
        decisions=Cache.use_decisions(self,{i[0] for i in identities},'lookup',viewer_id)
        result = {}
        for row in self._rows():
            key = (row.provider, row.source_domain, row.station_code)
            aliases=[saved for saved,(i,ref) in requested.items() if key_fn([*i[:3],'_','_'],ref)==key_fn([*key,'_','_'])]
            if not aliases or Cache.row_use_reason(self,row,'lookup',viewer_id,decisions):
                continue
            point = destination(row)
            if point:
                for saved_key in aliases:
                    result[saved_key] = {**point, 'station_name': row.station_name}
                    requested.pop(saved_key)
                if not requested:
                    break
        return result

    def lookup_private(self,text,viewer_id):
        view=copy(self);view._index()
        decisions=Cache.use_decisions(view,{r.provider for r in view.places.values()},'lookup',viewer_id)
        view.places={k:r for k,r in view.places.items() if not Cache.row_use_reason(view,r,'lookup',viewer_id,decisions)}
        return BaseCache.lookup(view,text)
    def _index(self,*,places=True,phones=True):
        # Resolve native resources on every catalogue/query, including after a
        # rename/edit/delete. Existing preset IDs and all reference points stay.
        from .location_catalog import saved_places
        self.presets=dict(self.reference_presets)
        hass=getattr(self,'hass',None) or getattr(self.host,'hass',None)
        if hass is not None and hasattr(hass,'config'):
            self.presets['home']=('Home',Coordinates(hass.config.latitude,hass.config.longitude))
        self.preset_kinds={k:'home' if k=='home' else 'public_test' for k in self.presets}
        for resource_id,name,lat,lon in saved_places(self.owner):
            key='saved:'+resource_id
            self.presets[key]=(name,Coordinates(lat,lon));self.preset_kinds[key]='saved'
        self.rows=self._rows();self.places={r.station_fingerprint:r for r in self.rows} if places else {}
        if phones:self._index_phones()
        products=set(FAMILY_PRODUCTS.values())
        products.update(r.canonical for r in self.rows if r.provider in ('VIC','NT'))
        self.pools={p:() for p in products}
        self.pools.update({code:() for code,p in FAMILY_PRODUCTS.items() if p in products})

    def _index_phones(self):
        # Optional connector-declared contact metadata from the same validated
        # generation. Never look up or infer a station's telephone number.
        snap=self.host.snapshots.get('VIC')
        reference=next((d for d in snap.documents if d.envelope.operation=='stations'),None) if snap else None
        revision=reference.envelope.body_sha256 if reference else None
        if not hasattr(self,'phone_revision') or revision!=self.phone_revision:
            self.phone_revision=revision;self.station_phones={}
            if reference and not self.compliance_reason('VIC',action='store'):
                from .vic_beta import document
                for station in document(reference).rows:
                    phone=station.raw.get('contactPhone').value
                    if type(phone) is str and phone.strip():self.station_phones[('VIC',station.raw.get('id').value)]=phone.strip()
    def catalog(self):
        from .fuel_names import label
        from .fuelcheck_connection import DEFINITION as family_definition
        from .provider_runtime import DEFINITIONS
        from .nt_runtime import DEFINITION as nt_definition
        from .flow_presentation import provider_label
        self._index(places=False,phones=False)
        from .local_installation import KEY
        local=getattr(self.host,'hass',None)
        local=local.data.get(KEY) if local is not None else getattr(self.host,'local_installation',None)
        vic_configured=bool(self.host.snapshots.get('VIC'))
        if local is not None:
            try:vic_configured=vic_configured or bool(local.status('VIC').get('credentials_configured'))
            except (ValueError,KeyError,AttributeError):pass
        home=self.presets.get('home')
        home_jurisdiction=presentation.home_jurisdiction(home[1]) if home else None
        product_counts=Counter(r.canonical for r in self.rows)
        definitions=(family_definition,*DEFINITIONS,nt_definition)
        return {'enabled':self.enabled,'profile':'six-jurisdiction.review.v1','version':1,
            'delayed_victoria_available':vic_configured,
            'release_readiness':{'NSW':'implemented; prior NSW-only live verified; combined acceptance pending','ACT':'NSW-side coverage; combined live acceptance pending','TAS':'implemented and offline tested; live acceptance pending','QLD':'implemented and offline tested; routine live acceptance pending','VIC':'private-beta implementation; delayed data; separate live activation required'},
            'installation_mode':'local_ha' if local is not None else 'review',
            'default_fuel':self.preferences.fuel_type if self.preferences else 'premium_diesel',
            'default_radius':self.preferences.search_radius_km if self.preferences else 30,
            'compact_results':True,'default_origin':'home' if 'home' in self.presets else 'bangalow',
            'products':[{'code':c,'canonical':c,'label':label(c,self.names),'validated_records':product_counts[c]} for c in sorted(self.pools) if c not in FAMILY_PRODUCTS],
            'presets':[{'id':k,'label':v[0],'kind':self.preset_kinds[k]} for k,v in self.presets.items()],
            'test_locations':[{'id':k,'label':v[0].removesuffix(' public test point'),
                               'latitude':v[1].latitude,'longitude':v[1].longitude}
                              for k,v in self.presets.items() if self.preset_kinds[k]=='public_test'],
            'location_management':{'owner_title':self.owner.title if self.owner is not None else None,
                'owner_entry_id':getattr(self.owner,'entry_id',None),
                'home_jurisdiction':home_jurisdiction,
                'fixed_home':{'latitude':self.presets['home'][1].latitude,'longitude':self.presets['home'][1].longitude} if 'home' in self.presets else None},
            'source_licences':self.source_licences(),
            'paged_results':True,
            'notice_presentation':NOTICE_PRESENTATION,
            'provider_labels':{code:provider_label(d,(code,)) for d in definitions for code in d.regions},
            'source_presentations':{code:{'id':d.presentation.source_identity,
                'label':d.presentation.source_label,'colours':list(d.presentation.source_colours)}
                for d in definitions if d.presentation and d.presentation.source_identity
                for code in d.regions},
            'source':'FuelCheck NSW/ACT/TAS, Queensland, Victoria, WA FuelWatch and MyFuel NT',
            'geocoding':'Retained station-address lookup; manual coordinates; fixed Home; user-initiated current-device location where supported. No general geocoder.',
            'coverage':'Supplied caches only. ACT coverage is partial, Victoria is delayed and national completeness is unverified.'}
    def parse(self,value):
        self._index()
        return self._parse(value)
    def _parse(self,value):
        if type(value) is not dict or value.get('mode') not in ('archive','current','unified','delayed','comparison','tomorrow'):raise ValueError('invalid_price_view')
        mode=value['mode'];request=super().parse({**value,'mode':'current'})
        return replace(request,mode=mode,product=FAMILY_PRODUCTS.get(request.product,request.product))
    def domain_status(self,now,viewer_id=None,*,include_accounting=True):
        result=self.family.domain_status(now)
        nt_codes=('NT',) if 'NT' in self.host.states or 'NT' in self.host.snapshots else ()
        for provider in (*s.PROVIDERS,*nt_codes):
            snap=self.host.snapshots.get(provider);state=self.host.states.get(provider,{})
            times=[d.envelope.finished for d in snap.documents if (d.envelope.operation=='prices' or provider=='WA' and d.envelope.operation.endswith(('-today','-tomorrow'))) and d.envelope.finished] if snap else []
            ages=[(s.utc(now)-s.utc(t)).total_seconds() for t in times]
            phase='missing' if snap is None else 'unknown_acquisition' if not ages else 'future_acquisition' if min(ages)<0 else 'expired' if max(ages)>s.MAX_AGE[provider].total_seconds() else 'acquired_cache'
            result[provider]={**(snap.summary() if snap else {}),'cache_state':phase,'fetch_status':state.get('status','not_configured'),
                'requires_review':state.get('requires_review',False),'acquisition_finished_at':max(times,key=s.utc).isoformat() if times else None,
                'age_seconds':max(ages) if ages else None,'coverage_complete':False}
            if provider=='WA' and snap is not None:
                result[provider]['coverage_status']='coverage_unverified'
        local=getattr(self.host,'local_installation',None)
        if local is None:
            from .local_installation import KEY
            hass=getattr(self.host,'hass',None)
            local=hass.data.get(KEY) if hass is not None else None
        if local is not None:
            for p in ('NSW','TAS','QLD','VIC','WA','NT'):
                if p in ('WA','NT') and p not in getattr(local,'options',{}):continue
                result[p].update(local.status(p))
                # No routine binding means automatic routine updates are OFF;
                # one-off collection remains a separate legacy control.
                result[p]['automatic_updates_configured']=False
        routine=getattr(self.host,'routine',None)
        if routine is not None:
            states=routine.consumer_states()
            for p,state in states.items():
                account='NSW' if p=='TAS' else p
                if p not in result:continue
                result[p].update(legacy_acquisition_enabled=result[p].get('acquisition_enabled',False),acquisition_enabled=routine.enabled(account),
                    requires_review=state['requires_review'],fetch_status=state['status'],routine_updates=True,automatic_updates_configured=state.get('automatic_updates_configured'),recovery=state.get('recovery'),
                    acquisition_in_progress=state.get('acquisition_in_progress',False))
                if state.get('nt_batch_progress') is not None:
                    result[p]['nt_batch_progress']=state['nt_batch_progress']
                if account in routine.validated:
                    result[p].update(credentials_validated=True,credential_status='validated',
                        validation_evidence='successful routine transport with this connection in this HA process')
            if include_accounting:
                for account in {('NSW' if p=='TAS' else p) for p in states.keys() & result.keys()}:
                    allowance=routine.routine_request_allowance(account,s.utc(now))
                    if allowance is not None:
                        for p in ('NSW','ACT','TAS') if account=='NSW' else (account,):
                            if p in result:result[p]['routine_request_allowance']=allowance
        if routine is not None:
            if 'NSW' in result and 'ACT' not in result:
                result['ACT']={**result['NSW'],'source_domain':'NSW'}
                for key in ('validated_provisional','source_prices','stations','by_fuel','rejections','rejected_stations'):result['ACT'].pop(key,None)
            for jurisdiction in ('NSW','ACT','TAS'):
                facts=routine.admission_status(jurisdiction,now,dataset=self.family.datasets.get('NSW' if jurisdiction=='ACT' else jurisdiction))
                if facts is not None:result[jurisdiction]['admission_status']=facts
        if 'QLD' in result and routine is not None and 'QLD' in states:
            d=result['QLD'];operation=states['QLD'].get('refreshing_operation')
            phase=d['cache_state']
            message=('Refreshing prices; existing cache eligibility still applies.' if operation=='prices' else
                'Prices have expired and are excluded from current results.' if phase=='expired' else
                'No prices collected yet; waiting for scheduled acquisition.' if phase=='missing' else
                'Price retrieval time is unverified; current prices are unavailable.' if phase in ('unknown_acquisition','future_acquisition') else
                'Prices available from eligible cache.')
            if operation and operation!='prices':message+=' Refreshing catalogue data.'
            if not d.get('acquisition_enabled'):message+=' Routine acquisition is off or blocked; see provider settings.'
            d.update(price_status_message=message+' Live pump price & availability is not confirmed.',refreshing_operation=operation)
        from .vic_beta import status as vic_status
        result['VIC'].update(vic_status(self.host.snapshots.get('VIC'),now))
        if routine is not None and 'VIC' in getattr(routine,'cached_states',{}):
            from .vic_beta import bootstrap
            state=routine.cached_states['VIC'];cycles=state['cycles']
            result['VIC']['last_processing_diagnostic']=cycles[-1].get('processing_diagnostic') if cycles else None
            store=getattr(routine,'stores',{}).get('VIC')
            result['VIC']['bootstrap_progress']=bootstrap(state,getattr(routine,'refreshing',{}).get('VIC'),
                                                        replay=getattr(store,'local_replay',None))
        for p in result:
            if self.compliance_reason(p,action='store') or self.compliance_reason(p,viewer_id=viewer_id):
                for key in ('accepted','by_fuel','rejected','geographical_station_counts'):result[p].pop(key,None)
                result[p]['compliance_status']='use_not_cleared'
        return result

    def source_status(self,now,viewer_id):
        """Summarise accepted prices across the saved sources for this viewer."""
        view=copy(self)
        view._index(places=False,phones=False)
        status=view.domain_status(now,viewer_id)
        nsw=status.get('NSW',{})
        if 'ACT' not in status and nsw.get('geographical_station_counts',{}).get('ACT'):
            status['ACT']={k:nsw[k] for k in ('cache_state','fetch_status','acquisition_finished_at',
                'automatic_updates_configured','requires_review','recovery') if k in nsw}
        rows,_=view._eligible_rows(None,'unified',s.utc(now),viewer_id,enabled=view.enabled)
        counts=Counter()
        for row in rows:
            code=row.provider
            if code=='NSW':
                code=view.family.classifications[row.original.station_fingerprint]['geographical_jurisdiction'] or 'NSW'
            counts[code,row.kind=='delayed']+=1
        for code,source in status.items():
            if source.get('compliance_status')=='use_not_cleared':continue
            source.update(current_price_count=counts[code,False],delayed_price_count=counts[code,True])
        return status

    def _eligible_rows(self,product,mode,now,viewer_id,enabled=True,required=None):
        accepted=[];excluded=Counter()
        rows=self.rows
        eligibility=self._prepared.eligibility_reader(now)
        decisions=Cache.use_decisions(self,{r.provider for r in rows},'display',viewer_id)
        for r in rows:
            if Cache.row_use_reason(self,r,'display',viewer_id,decisions):
                excluded['compliance_use_not_cleared']+=1;continue
            if product is not None and r.canonical!=product:continue
            if required is not None and not required(r):continue
            if fuel_availability(r)=='reported_unavailable' and mode!='archive':
                excluded['fuel_reported_unavailable']+=1;continue
            basis=getattr(r,'basis',None)
            if type(basis) is not PriceBasis or basis != AU_BASIS:
                excluded['incompatible_basis']+=1;continue
            if not enabled:excluded['profile_disabled']+=1;continue
            if r.provider in ('NSW','TAS'):
                if mode=='archive':reason=None
                elif mode not in ('current','comparison','unified'):reason='incompatible_price_view'
                else:
                    a=r.envelope;end=a.finished_at
                    reason='unknown_acquisition' if end is None else 'future_acquisition' if s.utc(end)>now else 'expired_acquisition' if now-s.utc(end)>MAXIMUM_AGE else None
            else:reason=eligibility(r,presentation.eligibility_mode(r,'unified' if mode=='comparison' else mode))
            if reason:excluded[reason]+=1;continue
            accepted.append(r)
        return accepted,excluded

    def future_period(self, req, now, viewer_id, accepted):
        """Describe supported, retained stations independently of today's quote eligibility."""
        def available(rows):
            # Every station in a retained envelope and effective window shares
            # the same display deadline. Compute it once per such window.
            windows = {(id(row.envelope), row.effective_from, row.effective_until): row for row in rows}
            period = min(row.effective_from for row in windows.values())
            deadline = max(self.display_deadline(row, 'tomorrow') for row in windows.values())
            return period, {'future_supported': True, 'state': 'available', 'available_until': deadline}

        if req.mode == 'tomorrow' and accepted:
            return available([row for row, _ in accepted])
        candidates = self._future_rows.get(req.product, ())
        if not candidates:
            return None, {}
        permitted = {provider: not self.compliance_reason(provider, viewer_id=viewer_id)
                     for provider in {row.provider for row in candidates}}
        openings = {}
        for kind in {row.kind for row in candidates}:
            zone, opens = s.FUTURE_PRICE_CALENDARS[kind]
            local = now.astimezone(zone)
            if local.time() < opens:
                openings[kind] = local.replace(hour=opens.hour, minute=opens.minute, second=0, microsecond=0)
        publication = None
        supported = False
        future = []
        eligibility = self._prepared.eligibility_reader(now) if req.mode == 'unified' else None
        # The daily periods may share a station point. Distances are valid
        # only for this search origin and must never be retained across queries.
        distances = {row.location: distance for row, distance in accepted
                     if row.kind in s.FUTURE_PRICE_CALENDARS}
        for row in candidates:
            if not permitted[row.provider]:
                continue
            distance = distances.get(row.location)
            if distance is None:
                distance = distances[row.location] = rank._distance_km(req.origin, row.location)
            if distance > req.radius_km:
                continue
            supported = True
            expected = openings.get(row.kind)
            if expected:
                publication = min(publication, expected) if publication else expected
            elif eligibility is not None and fuel_availability(row) != 'reported_unavailable' and not eligibility(row, 'tomorrow'):
                future.append(row)
        if not supported:
            return None, {}
        if future:
            return available(future)
        if publication:
            return None, {'future_supported': True, 'state': 'not_yet_published',
                          'expected_publication': publication.isoformat()}
        return None, {'future_supported': True, 'state': 'no_eligible_saved_prices'}

    def project_row(self,r,d,mode):
        a=r.envelope
        quality=getattr(self,'_request_quality',self._row_cache.get('quality',{}))
        end=a.finished_at if r.provider in ('NSW','TAS') else a.finished
        geography=(self.family.classifications.get(r.original.station_fingerprint,{})
            if r.provider in ('NSW','TAS') else self._prepared.geography(r.location) if r.provider=='VIC' else {'geographical_jurisdiction':None})
        if r.provider=='WA':
            from .wa_support import source_information
            attribution={'compliance':source_information((r.source_notice,) if r.source_notice else ())}
            attribution.update(source_selection=r.source_selection,station_brand=r.original[0])
        elif r.provider=='NT':
            attribution={'station_brand':r.original.brand}
        else:
            attribution={}
        identity=self.identity_info([r.provider,r.source_domain,r.station_code,r.native_product,r.canonical],current_record=True)
        uid=identity.get('consumer_station_ref')
        if identity.get('resolved_brand') is not None:attribution['station_brand']=identity['resolved_brand']
        if uid and r.provider in ('QLD','WA'):
            identity['consumer_identity']=[r.provider,'fpa.identity.v1',uid,r.native_product,r.canonical]
        return {**identity,'station_name':identity.get('resolved_name') or r.station_name,'station_brand':identity.get('resolved_brand'),'address':r.source_address,'station_code':r.station_code,
            'station_phone':self.station_phones.get((r.provider,r.station_code)),
            'suburb':getattr(r,'suburb',None),
            'directions':destination(r),
            **({'price_quality':dict(quality[id(r)])} if id(r) in quality else {}),
            'source_state':r.provider if r.provider in ('NSW','TAS','VIC','NT') else None,
            'provider':r.provider,'source_domain':r.source_domain,'price_exact':str(r.price),'price_basis':basis_label(r.basis) if type(r.basis) is PriceBasis else None,'distance_km':d,
            'canonical_fuel':r.canonical,'native_fuel':r.native_product,'source_update_original':r.raw_source_time,
            'source_fuel_name':r.original.product.native_name if r.provider in ('QLD','VIC') else
                r.original.candidate.product.native_name if r.provider=='NT' else r.native_product,
            'product_interpretation_profile':s.QLD_U91_PROFILE if r.provider=='QLD' and r.native_product=='2' and r.canonical=='u91' else None,
            'interpretation_evidence':('QLD provisional Direct API interpretation: exact raw Price x 0.001 AUD/L, corroborated by the government CSV tenths-of-cent explanation; not an explicit API unit declaration. Supplied fuel references govern mappings; catalogue dates do not refresh prices.' + (' '+s.QLD_U91_EVIDENCE if r.native_product=='2' and r.canonical=='u91' else '') if r.provider=='QLD' else
                'Documented exact cents/L; verified delayed admission and 24-hour minimum source-change guard.' if r.provider=='VIC' else
                'FuelWatch published daily cents/L; Australia/Perth price period; station update time and stock unasserted.' if r.provider=='WA' else
                'MyFuel NT current response; recorded prices support cents/L. Source update and effective instants are absent.' if r.provider=='NT' else
                'FuelCheck provisional profile; source timestamp zone/event unresolved.'),
            'source_update_zone':'UTC (transaction meaning unresolved)' if r.provider=='QLD' else 'original explicit offset' if r.provider=='VIC' else 'Australia/Perth price date; no station update instant' if r.provider=='WA' else 'unknown',
            'source_instant':s.utc(r.source_instant).isoformat() if r.source_instant else None,
            **(source_projection(r.provider,r.raw_source_time,end) if r.provider in ('NSW','TAS') else {}),
            'acquired_utc':s.utc(end).isoformat() if end else None,
            'interpretation':('tomorrow_effective_published' if mode=='tomorrow' else 'current_effective_published' if mode in ('current','unified','comparison') else 'historical_published_daily') if r.kind=='published_daily' else r.kind,
            'availability':fuel_availability(r),
            'freshness':presentation.freshness(r),
            'temporal':{'class':r.kind,'publication_delay_hours':24 if r.provider=='VIC' and r.kind=='delayed' else None},
            'effective_from':r.effective_from.isoformat() if r.effective_from else None,
            'effective_until':r.effective_until.isoformat() if r.effective_until else None,
            **({'compliance':compliance.row_metadata(r,self.controls(r.provider),**({'reference_metadata':self._prepared.references(r.original)} if r.provider=='QLD' else {}))} if compliance.binding(r.provider) is not None else {}),
            **attribution,
            **geography}

    def eligible_projected_rows(self,*,now=None,viewer_id=None,required=None):
        view=copy(self);view._index(places=False,phones=False);now=s.utc(now or datetime.now(UTC))
        rows,_=view._eligible_rows(None,'unified',now,viewer_id,view.enabled,required)
        view._request_quality=Cache.quality_for_viewer(view,viewer_id)
        return [{**view.project_row(r,None,'unified'),'display_until':view.display_deadline(r,'unified')} for r in rows]

    def monitor_projected_rows(self,config,*,now,viewer_id):
        """Project only saved Favourite products and enabled statistics scope."""
        from .monitor_model import favourite_key
        view=copy(self);view._index(places=False,phones=False);now=s.utc(now)
        favourites={self.identity_key(item['identity'],item['id']) for item in config['favourites']}
        selection=config['statistics']
        if selection is not None and not selection['sensors']:selection=None
        def required(row):
            if self.identity_key([row.provider,row.source_domain,row.station_code,row.native_product,row.canonical]) in favourites:return True
            if selection is None or row.canonical!=selection['fuel']:return False
            if selection['jurisdiction']=='AU':return True
            geography=(view.family.classifications.get(row.original.station_fingerprint,{})
                if row.provider in ('NSW','TAS') else view._prepared.geography(row.location) if row.provider=='VIC' else {})
            return selection['jurisdiction']==(geography.get('geographical_jurisdiction') or row.provider)
        rows,_=view._eligible_rows(None,'unified',now,viewer_id,view.enabled,required)
        view._request_quality=Cache.quality_for_viewer(view,viewer_id)
        return [{**view.project_row(row,None,'unified'),'display_until':view.display_deadline(row,'unified')} for row in rows]

    def query(self,value,*,now=None,viewer_id=None):
        # Mutable catalogue/origin projections belong to this request. Another
        # viewer's lookup must never replace its private station-point map.
        return copy(self)._query(value,now=now,viewer_id=viewer_id)

    def identity_generation(self):
        registry=getattr(self,'identity_registry',None)
        return (registry.view[0]['revision'],registry.status) if registry else None

    def compact_generation(self,viewer_id):
        """Identify the published inputs and display authority across an executor read."""
        from .location_catalog import saved_places
        hass=getattr(self,'hass',None) or getattr(self.host,'hass',None)
        home=(hass.config.latitude,hass.config.longitude) if hasattr(hass,'config') else None
        legacy=compliance.REGISTRY.get('legacy_use_policies')
        if type(legacy) is not dict:raise compliance.ComplianceError('legacy_use_metadata_missing')
        providers=tuple(dict.fromkeys((*s.PROVIDERS,'NT',*legacy)))
        return (self.enabled,home,tuple(saved_places(self.owner)),self.identity_generation(),
                tuple((key,id(item)) for key,item in self.family.datasets.items()),
                tuple((key,id(item)) for key,item in self.host.snapshots.items()),
                tuple((p,self.compliance_reason(p,viewer_id=viewer_id),
                       json.dumps(self.controls(p),sort_keys=True)) for p in providers),
                json.dumps(compliance.REGISTRY.get('legacy_geographic_scopes'),sort_keys=True))

    def display_deadline(self,row,mode):
        """Upper bound for displaying an already-eligible projection while refreshing."""
        deadlines=[]
        if mode!='archive':
            family=row.provider in ('NSW','TAS')
            acquired=row.envelope.finished_at if family else row.envelope.finished
            deadlines.append(s.utc(acquired)+(MAXIMUM_AGE if family else s.MAX_AGE[row.provider]))
            if row.effective_until:deadlines.append(s.utc(row.effective_until))
            if mode=='tomorrow' and row.effective_from:deadlines.append(s.utc(row.effective_from))
        if compliance.binding(row.provider) is not None:
            deadlines.append(datetime.fromisoformat(self.controls(row.provider)['valid_until']))
        return min(deadlines).isoformat() if deadlines else None

    def _query(self,value,*,now=None,viewer_id=None):
        # Additive, bounded, request-local browsing; legacy top-five callers keep
        # their top-five shape and order. Eligibility and Core tie breaks are unchanged.
        registry=getattr(self,'identity_registry',None)
        if registry is not None:self.identity_registry=copy(registry) # One committed view for this request.
        identity_generation=self.identity_generation()
        browse=value.get('browse') if type(value) is dict else None
        compact=False
        if browse is not None:
            if (type(browse) is not dict or set(browse) not in ({'ranking','offset','limit'},{'ranking','offset','limit','compact'})
                    or ('compact' in browse and browse['compact'] is not True)
                    or browse['ranking'] not in ('nearest','cheapest')
                    or type(browse['offset']) is not int or browse['offset']<0
                    or type(browse['limit']) is not int or not 1<=browse['limit']<=100):
                raise ValueError('invalid_browse')
            compact=browse.get('compact',False)
            value={k:v for k,v in value.items() if k!='browse'}
        elif type(value) is dict and 'browse' in value:raise ValueError('invalid_browse')
        place=value.get('origin',{}).get('place') if type(value) is dict and type(value.get('origin')) is dict else None
        if compact:self._index(places=type(place) is str,phones=False)
        else:self._index()
        selected=self.places.get(place) if type(place) is str else None
        decisions=Cache.use_decisions(self,{selected.provider},'lookup',viewer_id) if selected is not None else {}
        if selected is not None and Cache.row_use_reason(self,selected,'lookup',viewer_id,decisions):
            raise ValueError('private_source_origin_unavailable')
        origin_label={'origin_label':selected.station_name+' / '+selected.source_address} if compact and selected else {}
        req=self._parse(value);now=s.utc(now or datetime.now(UTC));enabled=self.enabled and req.enabled
        candidates,excluded=self._eligible_rows(req.product,req.mode,now,viewer_id,enabled)
        self._request_quality=Cache.quality_for_viewer(self,viewer_id)
        accepted=[]
        for r in candidates:
            distance=rank._distance_km(req.origin,r.location)
            if distance>req.radius_km:excluded['outside_radius']+=1;continue
            accepted.append((r,distance))
        period, future_support = (self.future_period(req, now, viewer_id, accepted)
                                  if compact and enabled and req.mode in ('unified', 'tomorrow') else (None, {}))
        def project(r,d):
            row=self.project_row(r,d,req.mode)
            if compact:row['display_until']=self.display_deadline(r,req.mode)
            return row
        page={}
        if browse is not None:
            selected=ordering.ordered(accepted,ranking=browse['ranking'],limit=browse['limit'],offset=browse['offset'])
            # Detect a changed cache between pages without retaining search state.
            envelopes={}
            def envelope_key(envelope):
                key=id(envelope)
                if key not in envelopes:envelopes[key]=str(envelope)
                return envelopes[key]
            identity=[(r.provider,r.source_domain,r.station_code,r.native_product,
                       str(r.price),d,envelope_key(r.envelope),r.raw_source_time) for r,d in accepted]
            if compact:
                providers={r.provider for r,_ in accepted}
                sources=[]
                for p in sorted(providers):
                    snapshot=self.host.snapshots.get(p)
                    if snapshot is not None:
                        sources.append((p,self.controls(p),[doc.envelope.body_sha256 for doc in snapshot.documents]))
                identity=[req.mode,req.product,req.origin.latitude,req.origin.longitude,sources,identity]
            if identity_generation is not None:identity.append(['station_identity',identity_generation])
            revision=hashlib.sha256(json.dumps(identity,sort_keys=True).encode()).hexdigest()
            if compact and any(r.provider=='VIC' for r,_ in selected):self._index_phones()
            page={'results':[project(r,d) for r,d in selected],
                  'page':{**browse,'total':len(accepted),'revision':revision}}
        def ordered(kind):
            return [project(r,d) for r,d in ordering.ordered(accepted,ranking=kind,limit=5)]
        domains=self.domain_status(now,viewer_id,include_accounting=False)
        if req.mode=='unified':domains=self._prepared.scope(domains,req.origin,req.radius_km)
        period_support = {'price_period': future_support} if future_support else {}
        legacy={} if compact else {'nearest':ordered('nearest'),'cheapest':ordered('cheapest')}
        return {**page,**legacy,**origin_label,**period_support,
            **({'origin_point':{'latitude':req.origin.latitude,'longitude':req.origin.longitude}} if compact else {}),**({'tomorrow_effective_from':period.isoformat()} if period else {}),
            'status':'profile_disabled' if not enabled else 'historical_snapshot_inspection' if req.mode=='archive' else req.mode+'_eligibility',
            'mode':req.mode,'fuel':req.product,'eligible':len(accepted),'matched_records':len(accepted),'radius_km':req.radius_km,
            'domains':domains,'search_state':presentation.search_state(domains,len(accepted)),'source_licences':self.source_licences(),'exclusions':dict(excluded),'provider_calls':0,'verified_canonical_prices':0,
            'source':'Six-jurisdiction cached review','acquired_utc':None,'acquisition_age_seconds':None,'archive_as_of_utc':None,
            'current_cache':'see_independent_domains','coverage_complete':False,
            'explanation':'Views separate provisional current, verified delayed and future daily prices. Archive is historical inspection. Live pump price & availability are not confirmed.'}

def wrap(hass,entry,family):
    from .provider_runtime import HOST
    host=hass.data.get(HOST)
    if host is None:return family
    from .routine_policy import KEY as ROUTINE
    routine=hass.data.get(ROUTINE)
    if routine is not None:host=routine.view(host)
    from .consumer_settings import Preferences
    raw=entry.options.get('consumer_preferences');preferences=Preferences.parse(raw) if raw else None
    from .consumer_settings import Home
    home=Home(hass.config.latitude,hass.config.longitude,'ha_copy') if hasattr(hass,'config') else preferences.home if preferences else None
    result=Cache(family,host,home=home,preferences=preferences,owner=entry)
    result.hass=hass
    from .identity_registry import KEY as IDENTITIES
    registry=hass.data.get(IDENTITIES,{}).get(entry.data['resource_id'])
    if registry is not None and not registry.closed:result.identity_registry=registry
    return result

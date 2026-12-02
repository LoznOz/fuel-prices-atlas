"""Opt-in sealed VIC source. No transport, credentials, HA or alternate ranker.

Caller supplies protected local reads/checkpoint IO. All source bytes are hashed
before semantic parsing. Admission and ordering remain in the accepted adapter
and exact Core. Checkpoint restore must equal a new original-byte admission.
"""
from ..timezones import _elapsed
from dataclasses import dataclass,replace
from datetime import datetime,timedelta,UTC
from decimal import Decimal
import hashlib,math,re,uuid
from ..adapters import servo_saver_vic as vic
from ..adapters.servo_saver_vic_admission import publish_vic,NamespaceMode,AcquisitionKind
from ..exact_repository_store import read_json
from ..exact_admission import DelayedEligibilityPolicy
from ..exact_prices import PriceBasis
from ..exact_search import search_exact_nearest,search_exact_cheapest
from ..repository import InMemoryRepository
from ..models import Coordinates,CanonicalProduct
from ..fixtures import SearchPrice,FreshnessState
from ..search_orchestration import ProviderSearchOutcome
from ..refresh import RefreshState

MANIFEST_SHA='670b30f9f577017be5f02f31b399abb80ab361514ef090819a05cbc500f3c3fb'
REFS={'brands':'be0da658530ce740f80fa0e92041fc35361e1566d0b40b5a09325e3dcdf3e26c',
      'types':'eabe8afab4157ce57822b3fa8f426fe4f8c9033ed2ee14954f9fab07a86f7124'}
POLICY='fpa.sealed-vic-development.v1'
class SnapshotError(ValueError):pass
def fail(code):raise SnapshotError(code)
def sha(raw):return hashlib.sha256(raw).hexdigest()
def stamp(value):
    if type(value) is not str:fail('invalid_as_of')
    try:result=datetime.fromisoformat(value)
    except ValueError:fail('invalid_as_of')
    if result.utcoffset() is None:fail('aware_as_of_required')
    return result.astimezone(UTC)

@dataclass(frozen=True,slots=True)
class Settings:
    mode:str
    fresh_seconds:int
    expire_seconds:int
    historical_as_of:str
    latitude:float
    longitude:float
    radius_km:float
    def __post_init__(self):
        if type(self.mode) is not str or self.mode not in ('historical','current'):fail('invalid_mode')
        if type(self.fresh_seconds) is not int or type(self.expire_seconds) is not int or not 0<=self.fresh_seconds<self.expire_seconds<=31536000:
            fail('explicit_cache_limits_required')
        stamp(self.historical_as_of)
        for value,low,high in ((self.latitude,-90,90),(self.longitude,-180,180),(self.radius_km,0,1000)):
            if type(value) not in (int,float) or not math.isfinite(value) or not low<=value<=high:fail('invalid_geometry')
    @classmethod
    def parse(cls,data):
        if type(data) is not dict or set(data)!=set(cls.__dataclass_fields__):fail('explicit_development_settings_required')
        try:return cls(**data)
        except TypeError:fail('invalid_settings')
    def public(self):return {key:getattr(self,key) for key in self.__dataclass_fields__}

def verify(reader,pin):
    if type(pin) is not str or pin!=MANIFEST_SHA:fail('unapproved_snapshot')
    raw=reader.read('manifest.json')
    if sha(raw)!=pin:fail('manifest_hash_mismatch')
    m=read_json(raw)
    if m.get('schema')!='fpa.vic.capture.v1':fail('unsupported_capture')
    names={'preflight.json','ledger.json','stations.body.json','prices.body.json',
        'stations-envelope.json','prices-envelope.json',*('event-%03d.json'%i for i in range(1,5))}
    if set(m['files'])!=names or set(reader.names())!=names|{'manifest.json'}:fail('capture_inventory_mismatch')
    # Complete hash/size verification BEFORE either provider body is parsed.
    files={}
    for name in sorted(names):
        payload=reader.read(name);entry=m['files'][name]
        if type(payload) is not bytes or len(payload)>32*1024*1024 or len(payload)!=entry['bytes'] or sha(payload)!=entry['sha256']:
            fail('capture_file_integrity')
        files[name]=payload
    ledger=read_json(files['ledger.json'])
    if (ledger!=m['ledger'] or ledger['attempts']!={'stations':1,'prices':1} or ledger['total_attempted']!=2
        or ledger['outcome']!='success' or ledger['stop_reason'] is not None or ledger['oauth_attempts']!=0
        or ledger['retries']!=0 or ledger['redirects_followed']!=0 or ledger['http_write_attempts']!=2
        or ledger['response_heads_observed']!=2):fail('capture_outcome_invalid')
    documents={};envelopes={}
    for name,op,path in (('stations',vic.Operation.STATIONS,'/open-data/v1/fuel/reference-data/stations'),
                          ('prices',vic.Operation.PRICES,'/open-data/v1/fuel/prices')):
        e=read_json(files[name+'-envelope.json']);body=files[name+'.body.json']
        if (e['schema']!='fpa.vic.acquisition.v1' or e['clock']!='real_utc_and_monotonic' or e['status']!=200
            or e['method']!='GET' or e['host']!='api.fuel.service.vic.gov.au' or e['path']!=path or e['query'] is not None
            or e['sha256']!=sha(body) or e['bytes']!=len(body) or not 0<=e['duration_seconds']<=30):fail('acquisition_invalid')
        a,b=stamp(e['started_at']),stamp(e['finished_at'])
        if b<a or abs((b-a).total_seconds()-float(e['duration_seconds']))>2:fail('acquisition_interval_invalid')
        try:transaction=uuid.UUID(e['transaction_id'])
        except (ValueError,TypeError):fail('transaction_invalid')
        if transaction.version!=4 or str(transaction)!=e['transaction_id']:fail('transaction_invalid')
        doc=vic.parse_document(body,vic.Acquisition(op,('VIC01S-' if name=='stations' else 'VIC01P-')+str(transaction),a,b))
        if type(doc) is not vic.Document:fail('source_schema_invalid')
        documents[name]=doc;envelopes[name]=e
    if (envelopes['stations']['transaction_id']==envelopes['prices']['transaction_id'] or
        stamp(envelopes['prices']['started_at'])-stamp(envelopes['stations']['finished_at'])<timedelta(seconds=60)):
        fail('capture_operation_separation')
    for key,op in (('brands',vic.Operation.BRANDS),('types',vic.Operation.TYPES)):
        body=reader.reference(key)
        if type(body) is not bytes or sha(body)!=REFS[key]:fail('reference_integrity')
        doc=vic.parse_document(body,vic.Acquisition(op,'sealed-reference-'+key))
        if type(doc) is not vic.Document:fail('reference_schema_invalid')
        documents[key]=doc
    return documents,envelopes

class Source:
    def __init__(self,repo,summary,envelopes,pin,restored):
        self.repo=repo;self.summary=summary;self.envelopes=envelopes;self.pin=pin;self.restored=restored;self.cache={}
        self.acquired=stamp(envelopes['prices']['finished_at'])
        self.candidates=tuple(SearchPrice(repo.stations[k[:2]],o,FreshnessState.FRESH,True)
            for k,o in repo.prices.items() if o.product.canonical is CanonicalProduct.PREMIUM_DIESEL)
    @classmethod
    def open(cls,reader,checkpoint,pin=MANIFEST_SHA):
        try:
            docs,envelopes=verify(reader,pin)
            prepared=vic.prepare_prices(docs['prices'],stations=docs['stations'],types=docs['types'],brands=docs['brands'])
            pub=publish_vic(prepared,namespace_mode=NamespaceMode.ISOLATED_REFERENCE_GENERATION,
                acquisition_kind=AcquisitionKind.OPERATOR_ENVELOPE,acquisition_evidence='manifest-sha256-'+pin)
            expected=InMemoryRepository();expected.apply_batch(pub.core)
            metadata={'policy':POLICY,'manifest_sha256':pin,'summary':pub.safe_summary(),
                'acquisition_started_at':envelopes['prices']['started_at'],'acquisition_finished_at':envelopes['prices']['finished_at']}
            loaded=checkpoint.load()
            if loaded is None:
                checkpoint.save(expected,RefreshState(),metadata)
                loaded=checkpoint.load()
                restored=False
            else:restored=True
            repo,state,saved=loaded
            if saved!=metadata or state!=RefreshState() or repo.prices!=expected.prices or repo.stations!=expected.stations:
                fail('checkpoint_source_mismatch')
            return cls(repo,pub.safe_summary(),envelopes,pin,restored)
        except SnapshotError:raise
        except Exception:fail('snapshot_or_checkpoint_unavailable')
    def phase(self,settings,as_of):
        age=_elapsed(as_of,self.acquired).total_seconds()
        if age<0:return 'future_acquisition'
        if age>settings.expire_seconds:return 'expired'
        return 'fresh' if age<=settings.fresh_seconds else 'stale'
    def view(self,settings,now):
        if type(settings) is not Settings or type(now) is not datetime or now.utcoffset() is None:fail('invalid_query_context')
        as_of=stamp(settings.historical_as_of) if settings.mode=='historical' else now
        phase=self.phase(settings,as_of);current=self.phase(settings,now)
        key=(settings.mode,settings.historical_as_of,settings.latitude,settings.longitude,settings.radius_km,
             settings.fresh_seconds,settings.expire_seconds,phase)
        if key not in self.cache:
            policy=DelayedEligibilityPolicy(as_of=as_of,fresh_for=timedelta(seconds=settings.fresh_seconds),
                expire_after=timedelta(seconds=settings.expire_seconds),providers=(vic.PROVIDER,))
            args={'centre':Coordinates(settings.latitude,settings.longitude),'radius_km':settings.radius_km,
                'basis':PriceBasis('AUD',Decimal('1'),'L'),'canonical_product':CanonicalProduct.PREMIUM_DIESEL,
                'provider_outcomes':(ProviderSearchOutcome(vic.PROVIDER,True,True),),'boundary_tolerance_km':0,'delayed_policy':policy}
            self.cache[key]=(search_exact_nearest(self.candidates,**args),search_exact_cheapest(self.candidates,**args))
        nearest,cheapest=self.cache[key]
        def present(r):
            o=r.observation;p=o.provenance
            return {'station_id':r.station.native_id,'station_name':r.station.name,'price_exact':str(o.price),
                'native_product':o.product.native_code,'product':'Premium Diesel','currency':'AUD','basis':'1 L',
                'source_quantity':str(p.source_amount),'source_numeric_type':type(p.source_amount).__name__,
                'source_unit_present':p.source_unit.present,'source_currency_present':p.source_currency.present,
                'provider':o.provider,'namespace':p.namespace,'temporal_class':o.temporal_class.value,
                'distance_km':r.straight_line_distance_km,'source_changed_at':p.source_timestamp.value,
                'acquisition_started_at':p.retrieval_started_at.isoformat(),'acquired_at':p.retrieval_finished_at.isoformat(),
                'cache_state':r.freshness.value,'physical_jurisdiction':None,
                'availability':'reported available in delayed snapshot; current stock unknown'}
        diagnostic={**self.summary,'snapshot_manifest_sha256':self.pin,'mode':settings.mode,'historical':settings.mode=='historical',
            'as_of':as_of.isoformat(),'wall_clock_utc':now.isoformat(),'acquired_at':self.acquired.isoformat(),
            'cache_state':phase,'current_as_of_cache_state':current,'acquisition_age_seconds':_elapsed(now,self.acquired).total_seconds(),
            'fresh_seconds':settings.fresh_seconds,'expire_seconds':settings.expire_seconds,'checkpoint_schema':2,
            'cache_age_basis':'genuine_acquisition_completion',
            'cache_limits_scope':'explicit_development_test_settings_not_operational_recommendation',
            'provider_publication':'DELAYED; approximately 24 hours; separate from acquisition-cache age',
            'source_time_meaning':'SOURCE_CHANGED',
            'checkpoint_restored':self.restored,'native_product':'PDSL','canonical_product':'premium_diesel',
            'eligible_in_radius':len(nearest.results),'radius_km':settings.radius_km,'boundary_tolerance_km':0,
            'latitude':settings.latitude,'longitude':settings.longitude,'live_retrieval':False,'provider_requests':0,
            'outcome':'historical_snapshot' if settings.mode=='historical' else 'expired_no_results' if phase in ('expired','future_acquisition') else 'current_as_of_delayed_snapshot'}
        return {'nearest':[present(r) for r in nearest.results[:5]],'cheapest':[present(r) for r in cheapest.results[:5]],
                'diagnostics':diagnostic,'settings':settings.public()}

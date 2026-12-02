"""Fixed-origin GET connectors; public aiohttp middleware guards actual sends.

No OAuth implementation here: OneGov retains its maintained native client.
Every operation requires a provider-specific durable reservation, including
Config Flow validation. Internal HTTP retry is rejected before a second send.
"""
from .startup_observer import request_boundary, acquisition
import asyncio,time,uuid
from datetime import UTC,datetime,timedelta
from dataclasses import dataclass,field
from email.utils import parsedate_to_datetime
import re
from . import provider_snapshots as sources
from . import provider_compliance as compliance

class AcquisitionError(Exception):
    def __init__(self,code):
        self.code=code if code in ('invalid_auth','acquisition_failed','cancelled','clock_anomaly','not_authorized') else 'acquisition_failed'
        super().__init__(self.code)

class OneDispatchSession:
    """Public session facade: native client's existing reservation stays sole owner."""
    def __init__(self,session):self.session=session
    def request(self,*args,**kwargs):
        called=False
        async def once(request,handler):
            nonlocal called
            if called:raise AcquisitionError('acquisition_failed')
            called=True
            return await handler(request)
        request_boundary(self.session)
        return self.session.request(*args,**kwargs,middlewares=(once,))
    def get(self,*args,**kwargs):return self.request('GET',*args,**kwargs)

ORIGINS={'QLD':'https://fppdirectapi-prod.fuelpricesqld.com.au','VIC':'https://api.fuel.service.vic.gov.au',
    'WA':'https://www.fuelwatch.wa.gov.au'}
PATHS={'QLD':{'brands':'/Subscriber/GetCountryBrands','types':'/Subscriber/GetCountryFuelTypes',
    'stations':'/Subscriber/GetFullSiteDetails','prices':'/Price/GetSitesPrices'},
    'VIC':{'brands':'/open-data/v1/fuel/reference-data/brands','types':'/open-data/v1/fuel/reference-data/types',
    'stations':'/open-data/v1/fuel/reference-data/stations','prices':'/open-data/v1/fuel/prices'}}
FIELDS={'QLD':('subscriber_token',),'VIC':('consumer_id',),'WA':()}

def request_definition(provider,operation):
    if operation not in sources.OPERATIONS[provider]:raise ValueError('operation_rejected')
    if provider=='WA':
        product,day=operation.split('-')
        return ORIGINS[provider]+'/fuelwatch/fuelWatchRSS',{'Product':product,'Day':day}
    params={'countryId':'21'} if provider=='QLD' else {}
    if provider=='QLD' and operation in ('stations','prices'):params.update(geoRegionLevel='3',geoRegionId='1')
    return ORIGINS[provider]+PATHS[provider][operation],params

def minimum_gap(provider,operation):
    return timedelta(days=1) if provider=='QLD' and operation!='prices' else timedelta(hours=6) if provider=='WA' else timedelta(minutes=1)

def retry_after(headers,now):
    value=headers.get('Retry-After','').strip()
    if not value or len(value)>128:return None
    try:
        if re.fullmatch('[0-9]+',value):
            return now+timedelta(seconds=int(value))
        deadline=sources.utc(parsedate_to_datetime(value))
    except (ValueError,TypeError,OverflowError):
        return None
    return deadline if deadline>now else None

def credentials(provider,values):
    if type(values) is not dict or set(values)!=set(FIELDS[provider]) or any(type(v) is not str or not v or len(v)>4096 or any(ord(c)<33 or ord(c)>126 for c in v) for v in values.values()):raise AcquisitionError('invalid_auth')
    return dict(values)

@dataclass(slots=True,repr=False)
class Client:
    provider:str
    session:object=field(repr=False)
    store:object=field(repr=False)
    values:dict=field(repr=False)
    persist:object=field(repr=False) # async executor bridge around durable reserve
    clock:object=field(default=lambda:datetime.now(UTC),repr=False)
    monotonic:object=field(default=time.monotonic,repr=False)
    enabled:bool=False
    lock:object=field(default_factory=asyncio.Lock,repr=False)
    def __post_init__(self):
        self.values=credentials(self.provider,self.values)
        if self.store.provider!=self.provider:raise ValueError('provider_account_conflict')
    def compliance_check(self):
        pid=compliance.binding(self.provider)
        if pid is not None:
            compliance.require(pid,getattr(self.store,'compliance_controls',None),action='acquire',
                status=self.store.restore()['status'],now=self.clock())
    def _document(self, operation, raw, started, finished):
        if any(v.encode() in raw for v in self.values.values()):
            raise AcquisitionError('acquisition_failed')
        return sources.Document(bytes(raw), sources.Envelope(
            self.provider, operation, sources.sha(raw), started, finished, 'trusted_transport'))

    def _wa_document(self, operation, raw, started, finished):
        self.compliance_check()
        document=self._document(operation,raw,started,finished)
        sources.build('WA',(document,))
        return document

    async def acquire(self,operation,*,lifecycle=None):
        acquisition(kind='acquire_entered')
        code=None;result=None
        stage='preflight'
        reason=None
        try:
            async with self.lock:
                if not self.enabled:raise AcquisitionError('not_authorized')
                await self.persist(self.compliance_check)
                url,params=request_definition(self.provider,operation)
                wa_day=None
                if self.provider=='WA':
                    wa_day=sources.fuelwatch.request_day(operation,self.clock())
                    if wa_day is None:raise AcquisitionError('not_authorized')
                headers={'Accept':'application/rss+xml, application/xml' if self.provider=='WA' else 'application/json'}
                if self.provider=='QLD':headers['Authorization']='FPDAPI SubscriberToken='+self.values['subscriber_token']
                elif self.provider=='VIC':headers.update({'x-consumer-id':self.values['consumer_id'],'x-transactionid':str(uuid.uuid4()),'User-Agent':'FuelPricesAtlas/0.2 ServoSaver-PersonalUse'})
                called=False;started=None;tick=None
                async def reserve(request,handler):
                    nonlocal called,started,tick
                    if called or not self.enabled or str(request.url.origin())!=ORIGINS[self.provider]:raise AcquisitionError('not_authorized')
                    await self.persist(self.compliance_check)
                    called=True
                    started=sources.utc(self.clock());tick=self.monotonic()
                    if wa_day is not None and sources.fuelwatch.request_day(operation,started)!=wa_day:
                        raise AcquisitionError('not_authorized')
                    if wa_day is not None and lifecycle is not None and not lifecycle.active():
                        raise AcquisitionError('not_authorized')
                    request_id=await self.persist(self.store.reserve,operation,started,minimum_gap(self.provider,operation))
                    if lifecycle is not None:
                        lifecycle.request_id = request_id
                    if not self.enabled:raise AcquisitionError('not_authorized')
                    await self.persist(self.compliance_check)
                    if wa_day is not None and (
                        not self.enabled or sources.fuelwatch.request_day(operation,self.clock())!=wa_day
                    ):raise AcquisitionError('not_authorized')
                    if wa_day is not None and lifecycle is not None:
                        if not lifecycle.active():raise AcquisitionError('not_authorized')
                        await lifecycle.handoff(sources.utc(self.clock()))
                        if not lifecycle.active() or not self.enabled or sources.fuelwatch.request_day(operation,self.clock())!=wa_day:
                            raise AcquisitionError('not_authorized')
                    return await handler(request)
                import aiohttp
                stage='connection_or_headers'
                request_boundary(self.session)
                async with self.session.get(url,params=params,headers=headers,allow_redirects=False,
                    timeout=aiohttp.ClientTimeout(total=30),middlewares=(reserve,),
                    **({'lifecycle':lifecycle} if lifecycle is not None and wa_day is None else {})) as response:
                    stage='response_metadata'
                    if not called:raise AcquisitionError('acquisition_failed')
                    if wa_day is not None and lifecycle is not None:
                        at=sources.utc(self.clock())
                        await lifecycle.response(response.status,at,retry_after(response.headers,at))
                    if response.status!=200:reason='http_status_rejected'
                    if response.status in (401,403):raise AcquisitionError('invalid_auth')
                    if response.status!=200:raise AcquisitionError('acquisition_failed')
                    content=response.headers.get('Content-Type','').split(';')[0].strip().lower()
                    allowed=('application/rss+xml','application/xml','text/xml') if self.provider=='WA' else ('application/json',)
                    if content not in allowed:
                        reason='content_type_rejected'
                        raise AcquisitionError('acquisition_failed')
                    raw=bytearray()
                    stage='body_stream'
                    if lifecycle is not None:
                        await lifecycle.record('download_started')
                    try:
                        async for chunk in response.content.iter_chunked(65536):
                            raw.extend(chunk)
                            if len(raw)>32*1024*1024:
                                reason='body_size_limit'
                                raise AcquisitionError('acquisition_failed')
                    except (Exception, asyncio.CancelledError):
                        if lifecycle is not None:
                            await lifecycle.record('download_interrupted', byte_count=len(raw))
                        raise
                    finished=sources.utc(self.clock())
                    stage='body_finalisation'
                    if not self.enabled:raise AcquisitionError('cancelled')
                    if self.monotonic()<tick or finished<started:raise AcquisitionError('clock_anomaly')
                    # Credentials must never be reflected into an original body/store.
                    if lifecycle is None and any(v.encode() in raw for v in self.values.values()):raise AcquisitionError('acquisition_failed')
                    if self.provider=='WA':
                        result=await self.persist(self._wa_document,operation,raw,started,finished)
                        if not self.enabled:raise AcquisitionError('cancelled')
                        if lifecycle is not None:
                            result=await self.persist(lifecycle.retain_download,result)
                    elif lifecycle is None:
                        await self.persist(self.compliance_check)
                        result=sources.Document(bytes(raw),sources.Envelope(self.provider,operation,sources.sha(raw),started,finished,'trusted_transport'))
                    else:
                        def retain():
                            self.compliance_check()
                            document=self._document(operation,raw,started,finished)
                            return lifecycle.retain_download(document)
                        result=await self.persist(retain)
        except asyncio.CancelledError:
            self.enabled=False;raise
        except Exception as error:
            if lifecycle is not None:
                from .routine_storage import BudgetHold
                if isinstance(error,BudgetHold):
                    raise
                await lifecycle.fail(stage,error,reason)
            code=error.code if isinstance(error,AcquisitionError) else 'acquisition_failed'
        if code is not None:
            self.enabled=False
            raise AcquisitionError(code)
        return result
    def replace(self,values):
        if self.lock.locked():raise AcquisitionError('not_authorized')
        self.values=credentials(self.provider,values)

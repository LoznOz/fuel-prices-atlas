"""QLD/VIC/WA fixed-origin protocol, independent of Home Assistant.

The caller owns session lifetime, durable accounting, compliance and document
identity. Required callbacks run at the original execution stages. No retry,
timer, cache, session creation or persistent state is introduced here.
"""
import asyncio, time, uuid, re
from datetime import UTC, datetime, timedelta
from dataclasses import dataclass, field
from email.utils import parsedate_to_datetime
from .timezones import _utc_instant as utc
from .adapters import fuelwatch_wa as fuelwatch
from . import network_budget

WA_VALIDATION_FAILURES=frozenset(('wa_response_period_conflict','wa_no_independent_price_rows',
    'invalid_wa_rss_xml','unsupported_rss','invalid_wa_xml_encoding','xml_declarations_forbidden',
    'invalid_wa_copyright','unreviewed_wa_scope'))

OPERATIONS = {'QLD': ('brands', 'types', 'stations', 'prices'),
              'VIC': ('brands', 'types', 'stations', 'prices'),
              'WA': tuple(f'{p}-{d}' for p in fuelwatch.PRODUCTS for d in ('today', 'tomorrow'))}

class AcquisitionError(Exception):
    def __init__(self,code,*,stage=None,reason=None,http_status=None,content_type=None):
        self.code=code if code in ('invalid_auth','acquisition_failed','cancelled','clock_anomaly','not_authorized') else 'acquisition_failed'
        # Only fixed vocabulary and an HTTP status cross the transport boundary.
        # Never retain exception text, response content, URLs or credentials.
        self.stage=stage if stage in ('preflight','connection_or_headers','response_metadata','body_stream','body_finalisation') else None
        self.reason=reason if reason in ('http_status_rejected','content_type_rejected','body_size_limit',
            'body_read_error','timeout','local_operation_timeout','connection_error','processing_error',*WA_VALIDATION_FAILURES) else None
        self.http_status=http_status if type(http_status) is int and 100<=http_status<=599 else None
        self.content_type=content_type if content_type in ('json','xml','other','missing') else None
        super().__init__(self.code)

ORIGINS={'QLD':'https://fppdirectapi-prod.fuelpricesqld.com.au','VIC':'https://api.fuel.service.vic.gov.au',
    'WA':'https://www.fuelwatch.wa.gov.au'}
PATHS={'QLD':{'brands':'/Subscriber/GetCountryBrands','types':'/Subscriber/GetCountryFuelTypes',
    'stations':'/Subscriber/GetFullSiteDetails','prices':'/Price/GetSitesPrices'},
    'VIC':{'brands':'/open-data/v1/fuel/reference-data/brands','types':'/open-data/v1/fuel/reference-data/types',
    'stations':'/open-data/v1/fuel/reference-data/stations','prices':'/open-data/v1/fuel/prices'}}
FIELDS={'QLD':('subscriber_token',),'VIC':('consumer_id',),'WA':()}

def request_definition(provider,operation):
    if operation not in OPERATIONS[provider]:raise ValueError('operation_rejected')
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
        deadline=utc(parsedate_to_datetime(value))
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
    check_compliance:object=field(kw_only=True,repr=False)
    document_factory:object=field(kw_only=True,repr=False)
    validate_document:object=field(kw_only=True,repr=False)
    passthrough_errors:tuple=field(default=(),kw_only=True,repr=False)
    observer:object=field(default=None,kw_only=True,repr=False)
    def _observe(self,event):
        if self.observer is not None:
            try:self.observer(event,self.session)
            except Exception:pass # Diagnostics never interrupt acquisition.
    def __post_init__(self):
        self.values=credentials(self.provider,self.values)
        if self.store.provider!=self.provider:raise ValueError('provider_account_conflict')
    def compliance_check(self):
        return self.check_compliance()
    def _document(self,operation,raw,started,finished):
        if any(v.encode() in raw for v in self.values.values()):
            raise AcquisitionError('acquisition_failed')
        return self.document_factory(operation,bytes(raw),started,finished)
    def _wa_document(self,operation,raw,started,finished):
        self.compliance_check()
        document=self._document(operation,raw,started,finished)
        self.validate_document(document)
        return document

    async def acquire(self,operation,*,lifecycle=None):
        self._observe('acquire_entered')
        code=None;result=None
        stage='preflight'
        reason=None;http_status=None;content_type=None
        try:
            async with self.lock:
                if not self.enabled:raise AcquisitionError('not_authorized')
                await network_budget.local_io(self.persist(self.compliance_check))
                url,params=request_definition(self.provider,operation)
                wa_day=None
                if self.provider=='WA':
                    wa_day=fuelwatch.request_day(operation,self.clock())
                    if wa_day is None:raise AcquisitionError('not_authorized')
                headers={'Accept':'application/rss+xml, application/xml' if self.provider=='WA' else 'application/json'}
                if self.provider=='QLD':headers['Authorization']='FPDAPI SubscriberToken='+self.values['subscriber_token']
                elif self.provider=='VIC':headers.update({'x-consumer-id':self.values['consumer_id'],'x-transactionid':str(uuid.uuid4()),'User-Agent':'FuelPricesAtlas/0.2 ServoSaver-PersonalUse'})
                called=False;started=None;tick=None
                async def reserve(request,handler):
                    nonlocal called,started,tick
                    if called or not self.enabled or str(request.url.origin())!=ORIGINS[self.provider]:raise AcquisitionError('not_authorized')
                    await network_budget.local_io(self.persist(self.compliance_check))
                    called=True
                    started=utc(self.clock());tick=self.monotonic()
                    if wa_day is not None and fuelwatch.request_day(operation,started)!=wa_day:
                        raise AcquisitionError('not_authorized')
                    if wa_day is not None and lifecycle is not None and not lifecycle.active():
                        raise AcquisitionError('not_authorized')
                    request_id=await network_budget.local_io(self.persist(self.store.reserve,operation,started,minimum_gap(self.provider,operation)))
                    if lifecycle is not None:
                        lifecycle.request_id = request_id
                    if not self.enabled:raise AcquisitionError('not_authorized')
                    await network_budget.local_io(self.persist(self.compliance_check))
                    if wa_day is not None and (
                        not self.enabled or fuelwatch.request_day(operation,self.clock())!=wa_day
                    ):raise AcquisitionError('not_authorized')
                    if wa_day is not None and lifecycle is not None:
                        if not lifecycle.active():raise AcquisitionError('not_authorized')
                        await network_budget.local_io(lifecycle.handoff(utc(self.clock())))
                        if not lifecycle.active() or not self.enabled or fuelwatch.request_day(operation,self.clock())!=wa_day:
                            raise AcquisitionError('not_authorized')
                    return await handler(request)
                import aiohttp
                stage='connection_or_headers'
                self._observe('request_boundary')
                async with self.session.get(url,params=params,headers=headers,allow_redirects=False,
                    timeout=aiohttp.ClientTimeout(total=30),middlewares=(reserve,),
                    **({'lifecycle':lifecycle} if lifecycle is not None and wa_day is None else {})) as response:
                    stage='response_metadata'
                    if not called:raise AcquisitionError('acquisition_failed')
                    http_status=response.status
                    if wa_day is not None and lifecycle is not None:
                        at=utc(self.clock())
                        await network_budget.local_io(lifecycle.response(response.status,at,retry_after(response.headers,at)))
                    if response.status!=200:reason='http_status_rejected'
                    if response.status in (401,403):raise AcquisitionError('invalid_auth')
                    if response.status!=200:raise AcquisitionError('acquisition_failed')
                    content=response.headers.get('Content-Type','').split(';')[0].strip().lower()
                    content_type=('json' if content=='application/json' else 'xml' if content in
                        ('application/rss+xml','application/xml','text/xml') else 'other' if content else 'missing')
                    allowed=('application/rss+xml','application/xml','text/xml') if self.provider=='WA' else ('application/json',)
                    if content not in allowed:
                        reason='content_type_rejected'
                        raise AcquisitionError('acquisition_failed')
                    raw=bytearray()
                    stage='body_stream'
                    if lifecycle is not None:
                        await network_budget.local_io(lifecycle.record('download_started'))
                    try:
                        async for chunk in response.content.iter_chunked(65536):
                            raw.extend(chunk)
                            if len(raw)>32*1024*1024:
                                reason='body_size_limit'
                                raise AcquisitionError('acquisition_failed')
                    except (Exception, asyncio.CancelledError):
                        if lifecycle is not None:
                            await network_budget.local_io(lifecycle.record('download_interrupted', byte_count=len(raw)))
                        raise
                    finished=utc(self.clock())
                    stage='body_finalisation'
                    if not self.enabled:raise AcquisitionError('cancelled')
                    if self.monotonic()<tick or finished<started:raise AcquisitionError('clock_anomaly')
                    # Credentials must never be reflected into an original body/store.
                    with network_budget.local_work():
                        if lifecycle is None and any(v.encode() in raw for v in self.values.values()):raise AcquisitionError('acquisition_failed')
                    if self.provider=='WA':
                        result=await network_budget.local_io(self.persist(self._wa_document,operation,raw,started,finished))
                        if not self.enabled:raise AcquisitionError('cancelled')
                        if lifecycle is not None:
                            result=await network_budget.local_io(self.persist(lifecycle.retain_download,result))
                    elif lifecycle is None:
                        await network_budget.local_io(self.persist(self.compliance_check))
                        with network_budget.local_work():
                            result=self.document_factory(operation,bytes(raw),started,finished)
                    else:
                        def retain():
                            self.compliance_check()
                            document=self._document(operation,raw,started,finished)
                            return lifecycle.retain_download(document)
                        result=await network_budget.local_io(self.persist(retain))
        except asyncio.CancelledError:
            self.enabled=False;raise
        except Exception as error:
            if lifecycle is not None:
                if isinstance(error,self.passthrough_errors):
                    raise
                await network_budget.local_io(lifecycle.fail(stage,error,reason))
            code=error.code if isinstance(error,AcquisitionError) else 'acquisition_failed'
            if reason is None:
                reason=(error.args[0] if self.provider=='WA' and type(error) is ValueError and
                    len(error.args)==1 and type(error.args[0]) is str and error.args[0] in WA_VALIDATION_FAILURES else
                    'local_operation_timeout' if isinstance(error,network_budget.LocalOperationTimeout) else
                    'timeout' if isinstance(error,TimeoutError) else
                    'body_read_error' if stage=='body_stream' else
                    'connection_error' if isinstance(error,OSError) else 'processing_error')
        if code is not None:
            self.enabled=False
            raise AcquisitionError(code,stage=stage,reason=reason,http_status=http_status,content_type=content_type)
        return result
    def replace(self,values):
        if self.lock.locked():raise AcquisitionError('not_authorized')
        self.values=credentials(self.provider,values)

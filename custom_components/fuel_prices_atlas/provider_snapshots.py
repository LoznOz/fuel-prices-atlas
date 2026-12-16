"""Provider-specific bytes-in boundaries; original bodies are never projections.

Consumer rows do not constitute canonical publication. VIC's exact publication
and admission receipts remain intact and are reassessed by its original policy.
"""
from collections import Counter
from dataclasses import dataclass,field
from datetime import UTC,datetime,timedelta
from decimal import Decimal
import hashlib,re
from .core_bridge import core_module
from .price_measurement import AU_BASIS, PriceBasis

qld=core_module('adapters.fuelprices_qld')
vic=core_module('adapters.servo_saver_vic')
admit=core_module('adapters.servo_saver_vic_admission')
exact=core_module('exact_admission')
fuelwatch=core_module('adapters.fuelwatch_wa')
Coordinates=core_module('models').Coordinates
multiply=core_module('exact_prices').multiply_exact
utc=core_module('timezones')._utc_instant
validation=core_module('_validation_context')
PERTH=fuelwatch.PERTH
PROVIDERS=('QLD','VIC','WA')
QLD_PROFILE='qld.direct-out.catalogue-provisional-decimilli-aud.v3'
QLD_U91_PROFILE='qld.unleaded-u91.provisional.v1'
QLD_U91_EVIDENCE=(QLD_U91_PROFILE+': original FuelId 2 / Unleaded mapped to the regular unleaded/U91 consumer category using the ACCC Australian RULP convention. The QLD API does not declare RON. This is provisional compatibility, not verified canonical authority.')
# Preserve dev11 fallback for bundles without fuel references. New fuels require
# the supplied unique catalogue. Direct API denomination is corroborated by the
# government CSV explanation, not explicitly defined by the API specification.
QLD_PRODUCTS={5:'p95',14:'premium_diesel'}
# Official RSS Product table + Consumer Protection's Brand Diesel explanation.
WA_PRODUCTS=fuelwatch.PRODUCTS
# Published daily schedules carry their calendar through the retained row kind.
FUTURE_PRICE_CALENDARS = {'published_daily': (PERTH, fuelwatch.PUBLISHED_BY)}
# Codes 1 and 2 use the reviewed FuelWatch mapping recorded in the build evidence.
# WA's explicit 6am–6am effective period is authoritative. A yesterday-2:30pm
# published tomorrow quote must survive the next 6am rollover. This bounded
# acquisition horizon is an FPA engineering choice, not a provider retention rule.
MAX_AGE={'QLD':timedelta(hours=6),'VIC':timedelta(hours=30),'WA':timedelta(hours=48),'NT':timedelta(hours=30)}

def sha(raw):return hashlib.sha256(raw).hexdigest()

@dataclass(frozen=True,slots=True)
class Envelope:
    provider:str
    operation:str
    body_sha256:str
    started:datetime|None=None
    finished:datetime|None=None
    evidence:str='historical_unknown'
    def __post_init__(self):
        if self.provider not in OPERATIONS or self.operation not in OPERATIONS[self.provider] or not re.fullmatch('[0-9a-f]{64}',self.body_sha256):raise ValueError('invalid_source_identity')
        if (self.started is None)!=(self.finished is None):raise ValueError('incomplete_acquisition')
        if self.started is None:
            if self.evidence!='historical_unknown':raise ValueError('unknown_acquisition_evidence')
        elif self.evidence not in ('trusted_transport','retained_utc_manifest') or utc(self.started)>utc(self.finished):raise ValueError('invalid_acquisition')
        if self.started is not None:
            object.__setattr__(self,'started',utc(self.started));object.__setattr__(self,'finished',utc(self.finished))
    def public(self):
        return {'provider':self.provider,'operation':self.operation,'body_sha256':self.body_sha256,
            'started':utc(self.started).isoformat() if self.started else None,
            'finished':utc(self.finished).isoformat() if self.finished else None,'evidence':self.evidence}
    @classmethod
    def restore(cls,value):
        if type(value) is not dict or set(value)!={'provider','operation','body_sha256','started','finished','evidence'}:raise ValueError('invalid_envelope_schema')
        return cls(value['provider'],value['operation'],value['body_sha256'],
            datetime.fromisoformat(value['started']) if value['started'] is not None else None,
            datetime.fromisoformat(value['finished']) if value['finished'] is not None else None,value['evidence'])

OPERATIONS={'QLD':('brands','types','stations','prices'),'VIC':('brands','types','stations','prices'),
    'WA':tuple(f'{p}-{d}' for p in WA_PRODUCTS for d in ('today','tomorrow')), 'NT':('reference','prices')}

@dataclass(frozen=True,slots=True)
class Document:
    body:bytes=field(repr=False)
    envelope:Envelope
    def __post_init__(self):
        if type(self.body) is not bytes or not 0<len(self.body)<=32*1024*1024 or type(self.envelope) is not Envelope or sha(self.body)!=self.envelope.body_sha256:raise ValueError('original_body_integrity')

@dataclass(frozen=True,slots=True)
class Row:
    provider:str
    source_domain:str
    station_code:str
    station_name:str=field(repr=False)
    source_address:str=field(repr=False)
    location:object=field(repr=False)
    native_product:str
    canonical:str
    price:Decimal
    raw_amount:str
    raw_source_time:str
    source_instant:datetime|None
    envelope:Envelope
    kind:str
    effective_from:datetime|None=None
    effective_until:datetime|None=None
    original:object=field(default=None,repr=False,compare=False)
    station:object=field(default=None,repr=False,compare=False)
    source_notice:str|None=None
    source_selection:str|None=None
    identity_metadata:dict|None=field(default=None,repr=False,compare=False)
    suburb:str|None=field(default=None,repr=False,compare=False)
    basis:PriceBasis|None=field(default=None,kw_only=True)
    _fingerprint:str=field(init=False,repr=False,compare=False)
    def __post_init__(self):
        object.__setattr__(self,'_fingerprint',sha((self.provider+'\0'+self.source_domain+'\0'+self.station_code).encode()))
    @property
    def station_fingerprint(self):return self._fingerprint

@dataclass(frozen=True,slots=True)
class Snapshot:
    provider:str
    documents:tuple=field(repr=False)
    rows:tuple=field(repr=False)
    rejected:tuple
    coverage:str
    profile:str
    source_notices:tuple[str,...]=()
    source_selections:tuple[str,...]=()
    def summary(self):return {'provider':self.provider,'accepted':len(self.rows),'by_fuel':dict(Counter(r.canonical for r in self.rows)),
        'rejected':dict(self.rejected),'coverage':self.coverage,'coverage_complete':False,'profile':self.profile}

def _documents(provider,documents):
    docs=tuple(documents)
    if any(type(d) is not Document or d.envelope.provider!=provider for d in docs):raise ValueError('source_domain_conflict')
    for d in docs:d.__post_init__()
    result={d.envelope.operation:d for d in docs}
    if len(result)!=len(docs):raise ValueError('duplicate_operation')
    return result

class SourceDocumentRejected(ValueError):
    """A fixed-vocabulary decoder failure without original response content."""
    REASONS=frozenset(('invalid_body','unsupported_response_shape','source_provenance_conflict',
        'provider_error_response','authentication_failure','rate_limited','timeout','connection_failure'))
    def __init__(self,reason):
        super().__init__('source_document_rejected')
        self.reason_code=reason if reason in self.REASONS else 'unclassified_decoder_rejection'


def validate_document(provider,document):
    """Connector-owned decoder profiles; shared compliance never assumes QLD."""
    profiles={
        'QLD':(qld,{'brands':qld.Operation.BRANDS,'types':qld.Operation.TYPES,
                    'stations':qld.Operation.STATIONS,'prices':qld.Operation.PRICES}),
        'VIC':(vic,{'brands':vic.Operation.BRANDS,'types':vic.Operation.TYPES,
                    'stations':vic.Operation.STATIONS,'prices':vic.Operation.PRICES}),
    }
    if provider not in profiles:raise ValueError('source_decoder_not_declared')
    adapter,operations=profiles[provider]
    a=document.envelope
    # VIC's documented boundary limits local acquisition IDs to 50 characters.
    # The complete SHA-256 remains in the immutable envelope and body validation.
    identity='compliance-'+(a.body_sha256[:39] if provider=='VIC' else a.body_sha256)
    parsed=adapter.parse_document(document.body,adapter.Acquisition(operations[a.operation],
        identity,a.started,a.finished))
    if type(parsed) is not adapter.Document:
        raise SourceDocumentRejected(str(parsed.code) if type(parsed) is adapter.Failure else None)
    return parsed

@validation.generation
def build_qld(documents):
    docs=_documents('QLD',documents)
    if not {'stations','prices'}<=docs.keys():raise ValueError('qld_references_missing')
    parsed={}
    for name,d in docs.items():
        op={'stations':qld.Operation.STATIONS,'prices':qld.Operation.PRICES,'types':qld.Operation.TYPES,'brands':qld.Operation.BRANDS}[name]
        parsed[name]=validation.parsed(qld.parse_document,d.body,qld.Acquisition(op,name+'-'+d.envelope.body_sha256,d.envelope.started,d.envelope.finished))
        if type(parsed[name]) is not qld.Document:raise ValueError('qld_document_rejected')
    prepared=qld.prepare_prices(parsed['prices'],stations=parsed['stations'],types=parsed.get('types'),brands=parsed.get('brands'))
    rows=[];rejected=Counter();a=docs['prices'].envelope
    for c in prepared.candidates:
        if not c.accepted:rejected['invalid_join_or_record']+=1;continue
        if c.unavailable_sentinel:rejected['unavailable_9999']+=1;continue
        if c.quantity is None or c.quantity<=0:rejected['nonpositive_price']+=1;continue
        code=c.raw.get('FuelId').value
        canonical=c.product.canonical.value if c.product and c.product.canonical else QLD_PRODUCTS.get(code) if 'types' not in docs else None
        if code in QLD_PRODUCTS and canonical!=QLD_PRODUCTS[code]:raise ValueError('qld_reviewed_product_conflict')
        # Consumer compatibility only: never set the adapter product's canonical
        # authority or publish a verified Core price. Require the exact ID/name pair
        # in a valid supplied reference; OPAL, blends and bare numeric aliases fail.
        if canonical is None and code==2 and c.product and c.product.native_name=='Unleaded' and 'types' in docs:
            canonical='u91'
        if canonical is None:rejected['unmapped_product']+=1;continue
        s=c.reference_station.raw;lat,lon=s.get('Lat').value,s.get('Lng').value
        if lat is None or lon is None:rejected['coordinates_missing']+=1;continue
        if a.finished and utc(c.source_instant)>utc(a.finished):rejected['future_source_time']+=1;continue
        rows.append(Row('QLD',str(c.identity.namespace),str(s.get('S').value),s.get('N').value,s.get('A').value,
            Coordinates(float(lat),float(lon)),str(code),canonical,multiply(c.quantity,Decimal('.001')),
            str(c.quantity),c.source_timestamp.value,c.source_instant,a,'provisional',original=c,basis=AU_BASIS,identity_metadata=dict(
                point=[str(lat),str(lon)],brand=next((r.raw.get('Name').value for r in parsed.get('brands',()).rows
                if r.raw.get('BrandId').value==s.get('B').value),None) if 'brands' in parsed else None,
                source=docs['stations'].envelope.body_sha256,source_at=docs['stations'].envelope.finished.isoformat())))
    return Snapshot('QLD',tuple(documents),tuple(rows),tuple(sorted(rejected.items())),
        'Supplied Queensland subscription snapshot; catalogue completeness unproven.',QLD_PROFILE)

@validation.generation
def build_vic(documents,*,admission_evidence=None,metadata_floor=None,identity_namespace=None):
    docs=_documents('VIC',documents)
    if set(docs)!={'stations','prices','types','brands'}:raise ValueError('vic_references_missing')
    parsed={}
    for name,d in docs.items():
        op={'stations':vic.Operation.STATIONS,'prices':vic.Operation.PRICES,'types':vic.Operation.TYPES,'brands':vic.Operation.BRANDS}[name]
        parsed[name]=validation.parsed(vic.parse_document,d.body,vic.Acquisition(op,name+'-'+d.envelope.body_sha256[:40],d.envelope.started,d.envelope.finished))
        if type(parsed[name]) is not vic.Document:raise ValueError('vic_document_rejected')
    prepared=vic.prepare_prices(parsed['prices'],stations=parsed['stations'],types=parsed['types'],brands=parsed['brands'])
    a=docs['prices'].envelope
    pub=admit.publish_vic(prepared,namespace_mode=admit.NamespaceMode.ISOLATED_REFERENCE_GENERATION,
        acquisition_kind=admit.AcquisitionKind.OPERATOR_ENVELOPE if a.finished else admit.AcquisitionKind.UNKNOWN,
        acquisition_evidence='original-envelope-sha256-'+sha(str(a.public()).encode()),
        metadata_floor=metadata_floor)
    if admission_evidence is not None:
        from .vic_validation_evidence import canonical
        admission_evidence.update(canonical(pub,tuple(docs.values())))
    stations={s.native_id:s for s in pub.core.stations};rows=[]
    for o in pub.core.prices:
        s=stations[o.station_id];p=o.provenance
        rows.append(Row('VIC',identity_namespace or p.namespace,o.station_id,s.name,s.address,s.location,o.product.native_code,
            o.product.canonical.value,o.price,str(p.source_amount),p.source_timestamp.value,p.source_instant,a,
            'delayed',original=o,station=s,basis=o.basis))
    return Snapshot('VIC',tuple(documents),tuple(rows),tuple(sorted(Counter(code for d in pub.decisions for code in d.rejection_codes).items())),
        'Supplied partial Victorian delayed snapshot; physical jurisdiction not asserted.',exact.ADMISSION_ID)

def wa_period(value):
    start,end=fuelwatch.effective_period(value)
    return utc(start),utc(end)

def _build_wa(documents,*,title,source_domain,coverage,profile,validate_request_day=False):
    docs=_documents('WA',documents);rows=[];rejected=Counter();groups={};notices=set();selections=set()
    for operation,d in docs.items():
        items,notice,label=fuelwatch.rss_feed(d.body,title)
        selections.add(label)
        if notice is not None:notices.add(notice)
        code=int(operation.split('-')[0]);a=d.envelope
        if validate_request_day and a.started is not None:
            fuelwatch.validate_response_day(items,operation,a.started)
        selection=Counter()
        for item in items:
            try:
                if len({n.tag for n in item})!=len(list(item)):raise ValueError('duplicate_rss_field')
                raw=fuelwatch.item_text(item,'price')
                if not re.fullmatch(r'\d{1,4}\.\d',raw):raise ValueError('invalid_price')
                amount=Decimal(raw)
                if not 0<amount<Decimal('9999'):raise ValueError('invalid_price')
                name,address,suburb=(fuelwatch.item_text(item,k) for k in ('trading-name','address','location'))
                brand_node=item.find('brand')
                brand=fuelwatch.item_text(item,'brand') if brand_node is not None and brand_node.text else None
                lat,lon=(Decimal(fuelwatch.item_text(item,k)) for k in ('latitude','longitude'))
                if not lat.is_finite() or not lon.is_finite() or not -90<=lat<=90 or not -180<=lon<=180:raise ValueError('invalid_coordinates')
                source=fuelwatch.item_text(item,'date');start,end=wa_period(source)
                # Feed has no station ID: isolated content-derived fingerprint only.
                sid=sha(('\0'.join((name,address,suburb,str(lat),str(lon)))).encode())
                row=Row('WA',source_domain,sid,name,address+', '+suburb,Coordinates(float(lat),float(lon)),
                    str(code),WA_PRODUCTS[code],multiply(amount,Decimal('.01')),raw,source,None,a,
                    'published_daily',start,end,original=(brand,),source_notice=notice,source_selection=label,suburb=suburb,basis=AU_BASIS,
                    identity_metadata=dict(point=[str(lat),str(lon)],brand=brand,source=a.body_sha256))
                key=(sid,code,source)
                selection[key]+=1
                groups.setdefault(key,[]).append(row)
            except (ValueError,ArithmeticError):rejected['invalid_rss_item']+=1
        if items and 1 not in selection.values():raise ValueError('wa_no_independent_price_rows')
    for candidates in groups.values():
        if len({r.envelope.operation for r in candidates})!=len(candidates) or len({(r.price,r.original) for r in candidates})!=1:
            rejected['duplicate_station_product_period']+=len(candidates)
            continue
        # Yesterday's "tomorrow" and refreshed "today" may refer to the same
        # period. Coalesce only identical quotes; keep the selected original
        # envelope and all original documents. No invented/rebased freshness.
        rows.append(max(candidates,key=lambda r:(r.envelope.finished is not None,
            utc(r.envelope.finished) if r.envelope.finished else datetime.min.replace(tzinfo=UTC),r.envelope.operation)))
    accepted=tuple(rows)
    return Snapshot('WA',tuple(documents),accepted,tuple(sorted(rejected.items())),coverage,profile,
                    tuple(sorted(notices)),tuple(sorted(selections)))


def build_wa(documents,*,validate_request_day=False):
    """Project valid returned prices, retaining RSS titles as source evidence."""
    return _build_wa(documents,title=None,source_domain='fuelwatch-metro',
        coverage='FuelWatch returned prices for this request. Geographic completeness is unverified.',
        profile='fuelwatch.metro.daily-price.v1',validate_request_day=validate_request_day)


def build_wa_offline_statewide(documents):
    """Authored test input only; never selected by build(), transport or runtime.

    Exercises regional/current/future behaviour without pretending a synthetic
    title, selection or geographic completeness is a verified public RSS contract.
    Original fixture bytes/envelopes remain intact and use a separate namespace.
    """
    return _build_wa(documents,title='SYNTHETIC WA statewide fixture',source_domain='fuelwatch-offline-statewide',
        coverage='SYNTHETIC statewide test selection; actual RSS scope unverified. Source attribution example: FuelWatch, Government of Western Australia; https://www.fuelwatch.wa.gov.au/',
        profile='fuelwatch.offline-statewide.daily-price.v1')

def build(provider,documents):
    documents=tuple(documents)
    if provider=='WA':return build_wa(documents,validate_request_day=True)
    return {'QLD':build_qld,'VIC':build_vic}[provider](documents)

def eligibility(row,mode,now):
    return _eligibility(row,mode,now,lambda policy,observation,station:policy.assess(observation,station))


def _eligibility(row,mode,now,assess_delayed,delayed_policy=None):
    now=utc(now)
    if mode=='archive':return None
    a=row.envelope
    if a.finished is None:return 'unknown_acquisition'
    age=now-utc(a.finished)
    if age<timedelta(0):return 'future_acquisition'
    if age>MAX_AGE[row.provider]:return 'expired_acquisition'
    if row.kind=='delayed':
        if mode!='delayed':return 'delayed_requires_separate_view'
        policy=(delayed_policy() if delayed_policy is not None else
                exact.DelayedEligibilityPolicy(as_of=now,fresh_for=timedelta(hours=24),expire_after=MAX_AGE['VIC'],providers=(vic.PROVIDER,)))
        assess_delayed(policy,row.original,row.station)
    elif row.kind=='published_daily':
        start,end=utc(row.effective_from),utc(row.effective_until)
        if mode=='tomorrow':
            local=now.astimezone(PERTH)
            if local.time()<fuelwatch.PUBLISHED_BY or start.astimezone(PERTH).date()!=local.date()+timedelta(days=1):return 'not_tomorrow_publication'
        elif mode!='current' or not start<=now<end:return 'future_or_expired_price_period'
    elif mode!='current':return 'incompatible_price_view'
    return None

"""FuelCheck full snapshots: shared provisional nine-fuel rules, separate domains.

No transport, credentials, clock, canonical publication or source-time inference.
"""
from collections import Counter
from dataclasses import dataclass,field
from datetime import UTC,datetime
from decimal import Decimal
import json
import re

from . import nsw_provisional_v2 as reviewed
from ..exact_prices import PriceBasis
from ..models import Coordinates
from ..provisional_prices import ProvisionalPrice

PROFILE='fuelcheck.consumer-v2.family.provisional'
VERSION='1'
DOMAINS={'NSW':'nsw-side-including-act','TAS':'tas-side'}
EXPLANATION=('Provisional FuelCheck prices: the reviewed working convention interprets selected liquid-fuel values as cents per litre. '
 'Source-update timezone and event meaning, current stock and full geographical coverage remain unconfirmed. '
 'Live pump price & availability are not confirmed.')
LIQUID_CODES=reviewed.LIQUID_CODES
canonical_for=reviewed.canonical_for

def utc(value):
    if type(value) is not datetime or value.utcoffset() is None:raise ValueError('aware_instant_required')
    return value.astimezone(UTC)

@dataclass(frozen=True,slots=True)
class Acquisition:
    selector:str
    body_sha256:str
    started_at:datetime|None
    finished_at:datetime|None
    evidence:str
    def __post_init__(self):
        if self.selector not in DOMAINS or not re.fullmatch('[0-9a-f]{64}',self.body_sha256):raise ValueError('invalid_acquisition')
        if self.evidence not in ('trusted_transport','retained_utc_manifest','operator_attested_undated'):
            raise ValueError('invalid_acquisition_evidence')
        a,b=self.started_at,self.finished_at
        if (a is None)!=(b is None):raise ValueError('partial_acquisition')
        if a is not None and utc(a)>utc(b):raise ValueError('reversed_acquisition')
        if self.evidence=='operator_attested_undated' and a is not None:raise ValueError('undated_evidence_has_no_instant')
        if self.evidence!='operator_attested_undated' and a is None:raise ValueError('trusted_interval_required')
    @property
    def source_domain(self):return DOMAINS[self.selector]

@dataclass(frozen=True,slots=True)
class Dataset:
    observations:tuple=field(repr=False)
    acquisition:Acquisition
    source_stations:int
    source_prices:int
    not_selected:int
    rejected_stations:int
    rejected:tuple
    raw_source:bytes=field(repr=False)
    def summary(self):
        a=self.acquisition
        return {'source_domain':a.source_domain,'selector':a.selector,'stations':self.source_stations,
            'source_prices':self.source_prices,'validated_provisional':len(self.observations),
            'by_fuel':dict(Counter(r.native_product for r in self.observations)),
            'not_selected':self.not_selected,'rejected_stations':self.rejected_stations,'rejections':dict(self.rejected),
            'source_timezone':'unknown','availability':'unknown','verified_canonical_prices':0,
            'acquisition_evidence':a.evidence,'acquisition_finished_at':a.finished_at.isoformat() if a.finished_at else None}

def _trace(audit, kind, row, index, key=None, fuel=None, reason=None, fields=()):
    # Observation cannot change admission, exception handling or raw data.
    if audit is not None:
        try:audit(kind,row,index,key,fuel,reason,fields)
        except Exception:pass

def _station_failure(row,key,counts,selector):
    if key is None:return 'station_code_invalid',('code',)
    if counts[key]!=1:return 'duplicate_station_code',('code',)
    if row.get('state')!=selector:return 'station_domain_conflict',('state',)
    for field in ('name','address'):
        if type(row.get(field)) is not str or not row[field].strip():return 'station_'+field+'_invalid',(field,)
    loc=row.get('location')
    if type(loc) is not dict:return 'station_location_invalid',('location',)
    fields=[]
    for field,limit in (('latitude',90),('longitude',180)):
        value=loc.get(field)
        if type(value) not in (int,Decimal) or not Decimal(value).is_finite() or not -limit<=value<=limit:fields.append('location.'+field)
    return 'station_coordinates_invalid',tuple(fields)

def build_dataset(raw,acquisition,*,audit=None):
    if type(acquisition) is not Acquisition:raise ValueError('typed_family_acquisition_required')
    acquisition.__post_init__()
    if reviewed.digest(raw)!=acquisition.body_sha256:raise ValueError('source_integrity_mismatch')
    data=reviewed.parse(raw);stations,prices=data['stations'],data['prices']
    counts=Counter(reviewed.code(s.get('code')) for s in stations if type(s) is dict)
    catalogue={};rejected_stations=0
    for station_index,row in enumerate(stations):
        key=reviewed.code(row.get('code')) if type(row) is dict else None
        loc=row.get('location') if type(row) is dict else None
        valid=(key is not None and counts[key]==1 and row.get('state')==acquisition.selector and
            type(row.get('name')) is str and bool(row['name'].strip()) and type(row.get('address')) is str and
            bool(row['address'].strip()) and type(loc) is dict)
        if valid:
            lat,lon=loc.get('latitude'),loc.get('longitude')
            valid=(type(lat) in (int,Decimal) and type(lon) in (int,Decimal) and Decimal(lat).is_finite() and
                Decimal(lon).is_finite() and -90<=lat<=90 and -180<=lon<=180)
        if not valid:
            rejected_stations+=1
            reason,fields=_station_failure(row,key,counts,acquisition.selector)
            _trace(audit,'station_rejected',row,station_index,key,reason=reason,fields=fields)
            continue
        identity=json.dumps([acquisition.source_domain,key,row['name'],row['address'],str(lat),str(lon)]).encode()
        catalogue[key]=(row,Coordinates(float(lat),float(lon)),reviewed.digest(identity))
        _trace(audit,'station_valid',row,station_index,key)
    keys=Counter((reviewed.reference(p.get('stationcode')),p.get('fueltype')) for p in prices
        if type(p) is dict and type(p.get('fueltype')) is str)
    # Identical source text has identical parsing semantics. Keep a bounded
    # per-build memo only; acquisition time and timezone policy remain separate.
    output=[];rejected=Counter();not_selected=0;times={}
    for index,row in enumerate(prices):
        if type(row) is not dict or type(row.get('fueltype')) is not str:
            rejected['malformed_price_record']+=1
            _trace(audit,'price_rejected',row,index,reason='malformed_price_record',fields=('fueltype',))
            continue
        fuel=row['fueltype']
        if fuel not in reviewed._CANONICAL:
            not_selected+=1
            _trace(audit,'price_unselected',row,index,reviewed.reference(row.get('stationcode')),fuel,'unknown_fuel_code',('fueltype',))
            continue
        if fuel not in LIQUID_CODES:
            rejected['mapped_non_litre_basis_requires_evidence']+=1
            _trace(audit,'price_rejected',row,index,reviewed.reference(row.get('stationcode')),fuel,'mapped_non_litre_basis_requires_evidence',('fueltype',))
            continue
        key=reviewed.reference(row.get('stationcode'));amount=row.get('price');text=row.get('lastupdated')
        if type(text) is str and text in times:stamp=times[text]
        else:
            stamp=reviewed.wall_time(text)
            if type(text) is str and len(times)<256:times[text]=stamp
        reason=None
        if key is None or key not in catalogue:reason='invalid_or_ambiguous_station_join'
        elif keys[(key,fuel)]!=1:reason='duplicate_station_product'
        elif row.get('state')!=acquisition.selector:reason='source_domain_conflict'
        elif any(k in row for k in ('status','availability','isavailable')):reason='availability_or_status_requires_new_binding'
        elif type(amount) not in (int,Decimal) or not Decimal(amount).is_finite() or Decimal(amount)<=0:reason='invalid_or_nonpositive_price'
        elif len(Decimal(amount).as_tuple().digits)>20 or Decimal(amount).as_tuple().exponent not in (-1,0):reason='unsupported_price_precision_or_size'
        elif ('currency' in row and row['currency']!='AUD') or ('priceunit' in row and row['priceunit']!='litre'):reason='conflicting_or_unknown_price_basis'
        elif stamp is None:reason='invalid_or_unsupported_source_time'
        if reason:
            rejected[reason]+=1
            _trace(audit,'price_rejected',row,index,key,fuel,reason)
            continue
        station,point,fingerprint=catalogue[key];a=acquisition
        output.append(ProvisionalPrice(provider='fuelcheck',source_domain=a.source_domain,station_code=key,
            station_fingerprint=fingerprint,station_name=station['name'],source_address=station['address'],location=point,
            native_product=fuel,profile_id=PROFILE,profile_version=VERSION,snapshot_sha256=a.body_sha256,source_index=index,
            raw_amount=Decimal(amount),multiplier=Decimal('0.01'),basis=PriceBasis('AUD',Decimal(1),'L'),
            raw_source_time=row['lastupdated'],source_wall_time=stamp,
            acquisition_started_at=utc(a.started_at) if a.started_at else None,
            acquisition_finished_at=utc(a.finished_at) if a.finished_at else None))
        _trace(audit,'price_valid',row,index,key,fuel)
    return Dataset(tuple(output),acquisition,len(stations),len(prices),not_selected,rejected_stations,tuple(sorted(rejected.items())),raw)

def checkpoint(dataset):
    a=dataset.acquisition
    return {'schema':'fpa.fuelcheck.family.reference.v1','profile':PROFILE,'version':VERSION,'selector':a.selector,
        'source_domain':a.source_domain,'body_sha256':a.body_sha256,'evidence':a.evidence,
        'started_at':a.started_at.isoformat() if a.started_at else None,'finished_at':a.finished_at.isoformat() if a.finished_at else None}

def restore(reference,*,original_raw,original_acquisition):
    if type(reference) is not dict:raise ValueError('unsupported_reference_checkpoint')
    dataset=build_dataset(original_raw,original_acquisition)
    if reference!=checkpoint(dataset):raise ValueError('checkpoint_lineage_mismatch')
    return dataset

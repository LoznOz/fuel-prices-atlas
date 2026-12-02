"""Combined transport evidence with independent fail-closed cache publication.

The original full/reference body is retained once. Domain projections preserve
exact JSON numbers and the existing adapter/identity rules. No source time zone
is inferred. A missing domain is never evidence of an authoritative empty result.
"""
from dataclasses import dataclass,field
from datetime import datetime
from decimal import Decimal
import json
from functools import lru_cache
from .fuelcheck_consumer import adapter
from ._vendor.nsw_tas_fuel.lossless import NativeDocument
from .provider_snapshots import sha
from .source_time_interpretation import timezone_metadata


def encode(value):
    if isinstance(value,Decimal):
        if not value.is_finite():raise ValueError('nonfinite_combined_number')
        return str(value)
    if type(value) is dict:return '{'+','.join(json.dumps(k)+':'+encode(v) for k,v in value.items())+'}'
    if type(value) is list:return '['+','.join(encode(v) for v in value)+']'
    return json.dumps(value,allow_nan=False)

@dataclass(frozen=True)
class Bundle:
    datasets:tuple=field(default=(),repr=False)
    references:dict=field(default_factory=dict,repr=False)
    evidence:dict=field(default_factory=dict,repr=False)
    outcomes:dict=field(default_factory=dict)


def wrap(value):
    return value if isinstance(value,Bundle) else Bundle((value,)) if value is not None else Bundle()


def _observe(audit,method,*args):
    if audit is not None:
        try:return getattr(audit,method)(*args)
        except Exception:audit.incomplete=True

def coverage_witnesses(dataset):
    """Count exact geographic-class/native-fuel witnesses, not completeness.

    Classification errors propagate: admission must not silently lose a guard.
    No identity mapping, churn threshold or historical price mixing is used.
    """
    from collections import Counter
    result=Counter()
    if dataset is not None:
        for row in dataset.observations:
            geo=classify(row.location.latitude,row.location.longitude)
            if geo not in ('NSW','ACT','TAS'):geo='unclassified'
            result[geo,row.native_product]+=1
    return result


def full_coverage_valid(prior,candidate):
    # Independently compare each source domain against its own last generation.
    return coverage_witnesses(prior).keys()<=coverage_witnesses(candidate).keys()


def update(previous,raw,started,finished,operation,*,audit=None):
    old=wrap(previous);data=NativeDocument.parse(raw.decode('utf-8-sig')).data
    _observe(audit,'document',data,raw,old)
    if operation=='full':
        if set(data)!={'stations','prices'} or any(type(data[k]) is not list for k in ('stations','prices')):
            raise ValueError('unsupported_combined_shape')
        tables=data
    elif operation=='reference':
        tables={}
        for key in ('stations','fueltypes','brands'):
            v=data.get(key)
            if type(v) is not dict or type(v.get('items')) is not list:raise ValueError('unsupported_reference_shape')
            tables[key]=v['items']
        for key in ('fueltypes','brands'):
            if not tables[key] or any(type(r) is not dict or not isinstance(r.get('name'),str) or not r['name'].strip() for r in tables[key]):
                raise ValueError('invalid_reference_catalogue')
        codes=[r.get('code') for r in tables['fueltypes']]
        if any(type(code) is not str or not code for code in codes):raise ValueError('invalid_reference_fuels')
        # v2 reference_data_v2 declares fueltype.state. Equal fuel codes in
        # different source domains are not duplicate identities. Historical
        # unscoped catalogues remain shared; never infer a missing source state.
        if any('state' in row and (type(row['state']) is not str or row['state'] not in ('NSW','TAS')) for row in tables['fueltypes']):
            raise ValueError('invalid_reference_fuels')
        fuel_tables={state:[r for r in tables['fueltypes'] if 'state' not in r or r['state']==state] for state in ('NSW','TAS')}
        for state,rows in fuel_tables.items():
            domain_codes=[r['code'] for r in rows]
            if len(set(domain_codes))!=len(domain_codes):raise ValueError('invalid_reference_fuels')
        if any(r.get('state') in ('NSW','TAS') and not fuel_tables[r['state']] for r in tables['stations'] if type(r) is dict):
            raise ValueError('invalid_reference_fuels')
    else:raise ValueError('unsupported_combined_operation')
    # Unattributable rows cannot safely be charged to a particular jurisdiction.
    for key in ('stations','prices') if operation=='full' else ('stations',):
        if any(type(r) is not dict or r.get('state') not in ('NSW','TAS') for r in tables[key]):
            raise ValueError('unattributable_combined_row')
    datasets={d.acquisition.selector:d for d in old.datasets};refs=dict(old.references)
    outcomes=dict(old.outcomes);accepted=0
    for state in ('NSW','TAS'):
        stations=[r for r in tables['stations'] if r['state']==state]
        prices=[r for r in tables.get('prices',[]) if r['state']==state]
        status='missing_jurisdiction' if not stations and not prices else 'incomplete_or_malformed'
        d=None;valid=False;prior=datasets.get(state) if operation=='full' else refs.get(state)
        if stations:
            projected=encode(dict(stations=stations,prices=prices)).encode()
            d=adapter.build_dataset(projected,adapter.Acquisition(state,sha(projected),started,finished,'trusted_transport'),
                audit=_observe(audit,'observer',state))
            valid=not d.rejected_stations and not d.rejected
            if operation=='full':
                prior=datasets.get(state)
                # Approved NSW/ACT whole-domain replacement. Missing pairs remain
                # diagnostic deltas. Every previous geographic-class/fuel,
                # including ACT and unclassified, must retain a witness.
                valid=valid and bool(prices) and bool(d.observations) and full_coverage_valid(prior,d)
                if valid:datasets[state]=d
            elif valid:
                keys={r['code'] for r in stations}
                prior=refs.get(state)
                valid=valid and (prior is None or set(prior['station_codes'])<=keys)
                if valid:refs[state]=dict(station_codes=sorted(keys),stations=len(stations),
                    fuel_types=[dict(code=r['code'],name=r['name']) for r in fuel_tables[state]],
                    body_sha256=sha(raw),started_at=started.isoformat(),finished_at=finished.isoformat())
            if valid:status='accepted';accepted+=1
        _observe(audit,'domain',state,stations,prices,d,prior,valid,status)
        outcomes[state+':'+operation]=dict(status=status,received_stations=len(stations),received_prices=len(prices),
            observed_at=finished.isoformat(),valid_empty=False)
    evidence=dict(old.evidence);evidence[operation]=dict(raw=raw,started_at=started.isoformat(),finished_at=finished.isoformat())
    return Bundle(tuple(datasets.values()),refs,evidence,outcomes)


@lru_cache(maxsize=1)
def classifier():
    from .fuelcheck_consumer import Classification
    return Classification()

@lru_cache(maxsize=50000)
def classify(latitude,longitude):
    from .fuelcheck_consumer import Coordinates
    return classifier().classify(Coordinates(latitude,longitude))['geographical_jurisdiction']

def summary(value):
    b=wrap(value);result={}
    for state in ('NSW','ACT','TAS'):
        domain='NSW' if state=='ACT' else state
        d=next((d for d in b.datasets if d.acquisition.selector==domain),None)
        rows=[r for r in d.observations if classify(r.location.latitude,r.location.longitude)==state] if d else []
        result[state]=dict(cache_state='retained' if d else 'missing',observations=len(rows),
            classified_stations=len({r.station_fingerprint for r in rows}),source_state=domain,
            source_domain_station_metadata_count=d.source_stations if d else 0,
            acquisition_finished_at=d.acquisition.finished_at.isoformat() if d and d.acquisition.finished_at else None,
            source_event_timezone='unknown',availability='unknown',
            **timezone_metadata(domain),
            last_full_outcome=b.outcomes.get(domain+':full'),last_reference_outcome=b.outcomes.get(domain+':reference'),reference={k:v for k,v in b.references.get(domain,{}).items() if k!='station_codes'} or None)
    return result

"""Private-beta Victoria policy over original documents and the existing exact Core.

No transport, credentials or alternative ranker. Pending references never replace
the accepted generation before a coherent price response passes admission.
"""
from dataclasses import dataclass
from datetime import timedelta
from collections import Counter
from functools import lru_cache
from .core_bridge import core_module
validation=core_module('_validation_context')

FRESH=timedelta(hours=24)
EXPIRE=timedelta(hours=30)
LABEL='Victoria — 24-hour-delayed public data'
REASONS=('vic_response_invalid','vic_reference_invalid','vic_reference_cycle_incomplete',
    'vic_snapshot_empty','vic_snapshot_coverage_loss','vic_snapshot_malformed',
    'vic_snapshot_accepted','vic_reference_staged','vic_rate_limited','vic_authentication_rejected',
    'vic_service_error','vic_http_rejected','vic_transport_failure','vic_publication_stopped',
    'vic_cache_load_failed','vic_clock_conflict')

DETERMINISTIC_ISSUES=frozenset(('duplicate_identifier','duplicate_station_product','invalid_numeric_price',
    'available_price_missing_or_nonpositive','ambiguous_source_unit_members','unsupported_source_unit_evidence',
    'unsupported_source_currency_evidence','source_provenance_conflict','integrity_or_envelope_failure','coverage_loss',
    'station_metadata_unresolved','station_metadata_regression','station_identity_continuity_conflict'))

@lru_cache(maxsize=1)
def _classifier():
    from .fuelcheck_consumer import Classification
    return Classification(('VIC','NSW'))

def classify(point):return _classifier().classify(point)

@dataclass(frozen=True,slots=True)
class CacheState:
    accepted:tuple=()
    pending:tuple=()
    metadata:tuple=()
    identity_namespace:str|None=None

def cache(value):
    if value is None:return CacheState()
    if type(value) is CacheState:return value
    # A retained dev41 first-live tuple may seed the new journal without rebasing.
    if type(value) is tuple:return CacheState(value,())
    raise ValueError('vic_response_invalid')

# Only connector-declared codes and field paths enter durable/public diagnostics.
# Raw exception text, unknown member names, row identities and values never do.
FIELDS={
    'invalid_body':('response',), 'unsupported_response_shape':('response',),
    'provider_error_response':('response',), 'source_provenance_conflict':('envelope',),
    'missing_or_unsupported_price_record_fields':('fuelPriceDetails[]',),
    'missing_or_unsupported_station_fields':('fuelStation',),
    'invalid_station_or_brand_id':('fuelStation.id','fuelStation.brandId'),
    'invalid_station_name':('fuelStation.name',),'invalid_address':('fuelStation.address',),
    'invalid_contact_phone':('fuelStation.contactPhone',),'invalid_location':('fuelStation.location',),
    'invalid_coordinates':('fuelStation.location',),'invalid_station_timestamp':('fuelStation.updatedAt',),
    'unsupported_opening_hours_shape':('fuelStation.openingHours',),
    'invalid_price_array':('fuelPrices',),'invalid_record_timestamp':('updatedAt',),
    'missing_or_unsupported_reference_fields':('reference',),
    'invalid_reference_identity_or_name':('reference.id','reference.name'),
    'invalid_brand_type':('brands[].type',),'product_name_conflict':('fuelTypes[].name',),
    'ambiguous_product_alias':('fuelTypes[].id','fuelTypes[].name'),
    'duplicate_identifier':('id',),'unmatched_or_rejected_station':('fuelStation.id',),
    'missing_or_unsupported_fuel_fields':('fuelPrices[]',),
    'ambiguous_source_unit_members':('fuelPrices[].priceunit','fuelPrices[].unit'),
    'unsupported_source_unit_evidence':('fuelPrices[].unit',),
    'unsupported_source_currency_evidence':('fuelPrices[].currency',),
    'unmatched_or_rejected_product':('fuelPrices[].fuelType',),
    'duplicate_station_product':('fuelPrices[].fuelType',),'invalid_numeric_price':('fuelPrices[].price',),
    'invalid_availability':('fuelPrices[].isAvailable',),'invalid_price_timestamp':('fuelPrices[].updatedAt',),
    'station_brand_identity_conflict':('fuelStation.brandId',),'unmatched_or_rejected_brand':('fuelStation.brandId',),
    'station_metadata_unresolved':('fuelStation.id','fuelStation.brandId','updatedAt','fuelStations[].updatedAt'),
    'station_metadata_regression':('fuelStation.name','fuelStation.brandId','updatedAt'),
    'station_identity_continuity_conflict':('fuelStation.id','fuelStation.address','fuelStation.location'),
    'available_price_missing_or_nonpositive':('fuelPrices[].price','fuelPrices[].isAvailable'),
    'not_reported_available':('fuelPrices[].isAvailable',),
    'missing_or_null_numeric_quantity':('fuelPrices[].price',),
    'numeric_zero_meaning_unapproved':('fuelPrices[].price',),
    'unsupported_documentary_product':('fuelPrices[].fuelType',),
    'price_coordinates_missing_or_invalid':('fuelStation.location',),
    'coordinate_discrepancy':('fuelStation.location',),
    'station_metadata_conflict':('fuelStation.name','fuelStation.address','fuelStation.contactPhone'),
    'brand_reference_not_supplied':('brands',),'original_acquisition_interval_missing':('envelope',),
    'acquisition_evidence_unknown':('envelope',),'source_change_time_missing':('fuelPrices[].updatedAt',),
    'minimum_delayed_age_not_demonstrated':('fuelPrices[].updatedAt','envelope.started'),
    'canonical_catalogue_station_missing':('fuelStation.id',),
    'reference_cycle_incomplete':('brands','fuelTypes','fuelStations'),
    'empty_snapshot':('fuelPriceDetails',),'coverage_loss':('fuelPriceDetails',),
    'internal_validation_error':(), 'integrity_or_envelope_failure':('envelope',),
}

class ValidationError(ValueError):
    """Stable public reason plus bounded structural evidence, never raw values."""
    def __init__(self,reason,stage,counts,*,total=None,accepted=None,rejected=None):
        super().__init__(reason)
        safe=Counter({k:v for k,v in counts.items() if k in FIELDS and type(v) is int and v>0})
        if len(safe)!=len(counts):safe['internal_validation_error']+=1
        self.detail=dict(validation_stage=stage,issue_counts=dict(sorted(safe.items())),
            field_names=sorted({field for code in safe for field in FIELDS[code]}),
            total_records=total,accepted_records=accepted,rejected_records=rejected,
            count_scope='station_fuel_candidates' if stage in ('candidate_validation','canonical_admission') else 'document_rows')

def _reject(reason,stage,codes,*,total=None,accepted=None,rejected=None):
    raise ValidationError(reason,stage,Counter(codes),total=total,accepted=accepted,rejected=rejected)

def document(value):
    from . import provider_snapshots as s
    try:
        value.__post_init__();a=value.envelope
        if a.provider!='VIC':raise ValueError('source_domain_conflict')
        op={'brands':s.vic.Operation.BRANDS,'types':s.vic.Operation.TYPES,
            'stations':s.vic.Operation.STATIONS,'prices':s.vic.Operation.PRICES}[a.operation]
        parsed=validation.parsed(s.vic.parse_document,value.body,s.vic.Acquisition(op,a.operation+'-'+a.body_sha256[:40],a.started,a.finished))
    except (ValueError,TypeError,KeyError):
        _reject('vic_response_invalid','document_integrity',('integrity_or_envelope_failure',))
    if type(parsed) is not s.vic.Document:
        _reject('vic_response_invalid','response_decode',(parsed.code.value,))
    bad=[row for row in parsed.rows if not row.accepted]
    if bad:_reject('vic_reference_invalid' if a.operation!='prices' else 'vic_snapshot_malformed',
        'record_validation',(i.code for row in bad for i in row.issues),total=len(parsed.rows),
        accepted=len(parsed.rows)-len(bad),rejected=len(bad))
    if not parsed.rows:_reject('vic_snapshot_empty','record_validation',('empty_snapshot',),total=0,accepted=0,rejected=0)
    return parsed

@validation.generation
def admit(documents,previous=(),*,evidence=None,metadata=(),identity_namespace=None,metadata_observations=None,metadata_baseline=None):
    from .vic_validation_evidence import source_context
    documents=tuple(documents)
    detail=source_context(documents)
    try:
        snapshot=_admit(documents,previous,evidence=detail,metadata=metadata,identity_namespace=identity_namespace,
                        metadata_observations=metadata_observations,metadata_baseline=metadata_baseline)
    except ValidationError as error:
        detail.update(publication_decision='reject_snapshot',published_observations=0,
            runtime_publication='not_committed')
        if detail.get('first_fatal_condition') is None:
            detail['first_fatal_condition']={'scope':'snapshot_fatal',
                'validation_stage':error.detail['validation_stage'],
                'first_fatal_code':next(iter(error.detail['issue_counts']), 'internal_validation_error')}
        error.detail.update(detail)
        raise
    if evidence is not None:evidence.update(detail)
    return snapshot

def _admit(documents,previous=(),*,evidence,metadata=(),identity_namespace=None,metadata_observations=None,metadata_baseline=None):
    from . import provider_snapshots as s
    from .core_bridge import core_module
    adapter=core_module('adapters.servo_saver_vic')
    docs=s._documents('VIC',documents)
    if set(docs)!={'brands','types','stations','prices'}:_reject('vic_reference_cycle_incomplete','reference_join',('reference_cycle_incomplete',))
    parsed={op:document(d) for op,d in docs.items()}
    # Structural/identity errors remain fatal. A missing brand is row-local:
    # exact Core excludes every affected candidate, never inventing a brand.
    from .vic_validation_evidence import ROW_EXCLUSIONS
    prepared=adapter.prepare_prices(parsed['prices'],stations=parsed['stations'],
        types=parsed['types'],brands=parsed['brands'])
    if prepared.diagnostic_failure is not None:
        _reject('vic_response_invalid','reference_join',('source_provenance_conflict',))
    if not prepared.candidates:_reject('vic_snapshot_empty','candidate_preparation',('empty_snapshot',),total=0,accepted=0,rejected=0)
    invalid=[c for c in prepared.candidates if any(i.code not in ROW_EXCLUSIONS for i in c.issues) or
        c.availability.value is True and (c.quantity is None or c.quantity<=0)]
    if invalid:
        first=invalid[0]
        evidence['first_fatal_condition']={'scope':'snapshot_fatal','validation_stage':'candidate_validation',
            'record_path':[first.receipt.index,first.receipt.fuel_index],
            'first_fatal_code':next((i.code for i in first.issues if i.code not in ROW_EXCLUSIONS),
                'available_price_missing_or_nonpositive')}
        _reject('vic_snapshot_malformed','candidate_validation',
            (code for c in invalid for code in ([i.code for i in c.issues] or ['available_price_missing_or_nonpositive'])),
            total=len(prepared.candidates),accepted=len(prepared.candidates)-len(invalid),rejected=len(invalid))
    unjoined=sum(c.reference_station is None for c in prepared.candidates)
    if unjoined*2>len(prepared.candidates):
        _reject('vic_snapshot_coverage_loss','coverage_validation',('coverage_loss','unmatched_or_rejected_station'),
                total=len(prepared.candidates),accepted=len(prepared.candidates)-unjoined,rejected=unjoined)
    from .vic_metadata import floor
    snapshot=s.build_vic(tuple(docs.values()),admission_evidence=evidence,
                         metadata_floor=floor(metadata,metadata_baseline),identity_namespace=identity_namespace)
    if evidence['fatal_issue_counts']:
        raise ValidationError('vic_snapshot_malformed','canonical_admission',
            evidence['fatal_issue_counts'],
            total=len(prepared.candidates),accepted=len(snapshot.rows),rejected=len(prepared.candidates)-len(snapshot.rows))
    current_count=len(parsed['prices'].rows)
    if previous:
        old={d.envelope.operation:d for d in previous}
        prior_count=len(document(old['prices']).rows)
        # FPA catastrophe guard, not a provider completeness guarantee. Ordinary
        # turnover replaces old rows; >50% abrupt parent-count loss needs review.
        if current_count*2<prior_count:_reject('vic_snapshot_coverage_loss','coverage_validation',('coverage_loss',),
            total=current_count,accepted=current_count,rejected=0)
    if not snapshot.rows and any(c.availability.value is not False for c in prepared.candidates):
        metadata_causes=[code for code,count in snapshot.rejected
                         if code in ('station_metadata_unresolved','station_metadata_regression','station_identity_continuity_conflict') for _ in range(count)]
        _reject('vic_snapshot_empty','canonical_admission',('empty_snapshot',*metadata_causes),
                total=len(prepared.candidates),accepted=0,rejected=len(prepared.candidates))
    if metadata_observations is not None:
        from .vic_metadata import observations
        metadata_observations.update(observations(parsed))
    return snapshot

def advance(previous,value,*,evidence=None,detected_at=None):
    prior=cache(previous);parsed=document(value);op=value.envelope.operation
    if op!='prices':
        pending={} if op=='brands' else {d.envelope.operation:d for d in prior.pending}
        required={'brands':set(),'types':{'brands'},'stations':{'brands','types'}}[op]
        if set(pending)!=required:raise ValueError('vic_reference_cycle_incomplete')
        pending[op]=value
        if evidence is not None:evidence.update(total_records=len(parsed.rows),accepted_records=len(parsed.rows),rejected_records=0,count_scope='document_rows')
        return CacheState(prior.accepted,tuple(pending.values()),prior.metadata,prior.identity_namespace)
    refs={d.envelope.operation:d for d in (prior.pending or prior.accepted) if d.envelope.operation!='prices'}
    if set(refs)!={'brands','types','stations'}:raise ValueError('vic_reference_cycle_incomplete')
    refs['prices']=value
    documents=tuple(refs.values())
    from .vic_metadata import observations,changes
    def observed(items):
        return observations({d.envelope.operation:document(d) for d in items}) if items else {}
    previous_observations=observed(prior.accepted)
    namespace=prior.identity_namespace
    if namespace is None:
        original=next((d for d in prior.accepted if d.envelope.operation=='stations'),refs['stations'])
        namespace='servo_saver_vic.stations.v1.'+original.envelope.body_sha256
    current_observations={}
    snapshot=admit(documents,prior.accepted,evidence=evidence,metadata=prior.metadata,identity_namespace=namespace,
                   metadata_observations=current_observations,metadata_baseline=previous_observations)
    metadata=changes(prior.metadata,previous_observations,current_observations,
                     detected_at or value.envelope.finished)
    if evidence is not None:
        total=sum(len(row.raw.get('fuelPrices').value.values) for row in parsed.rows)
        evidence.update(accepted_records=len(snapshot.rows),total_records=total,
            rejected_records=total-len(snapshot.rows),issue_counts=dict(snapshot.rejected),count_scope='station_fuel_candidates')
    return CacheState(documents,(),metadata,namespace)

def bootstrap(state,refreshing=None,*,replay=None):
    """Metadata only: never reads source bytes, changes a schedule or dispatches."""
    meta=state.get('cache') or {}
    if replay and 'local_replay_base' not in meta:meta=replay['cache']
    have={e['operation'] for e in meta.get('pending',[])}
    published=bool(meta.get('accepted'));order=('brands','types','stations','prices')
    completed=order if published and not have else tuple(op for op in order if op in have)
    next_operation=next((op for op in order if op not in have),None) if have or not published else 'prices'
    latest=next((c.get('processing_diagnostic') for c in reversed(state.get('cycles',[])) if c.get('processing_diagnostic')),None)
    return dict(completed_operations=list(completed),staged_reference_operations=[op for op in order if op in have],
        next_operation=next_operation,refreshing_operation=refreshing,has_published_snapshot=published,
        minimum_operation_spacing_seconds=60,
        message=('Initial acquisition needs brands, fuel types, stations and prices, at least 60 seconds apart. '
            'Prices appear only after all four operations pass validation. '
            + ('Validated references are saved; the next eligible price request can reuse them. ' if have=={'brands','types','stations'} else '')
            + ('The last response failed validation; inspect the recorded reason before authorising another request.'
                if latest and not (replay and replay['request_id'] in state['cycles'][-1]['requests'])
                and not latest.get('validation_success',latest.get('reason_code') in ('vic_snapshot_accepted','vic_reference_staged')) else '')))

def status(snapshot,now):
    from . import provider_snapshots as s
    ends=[d.envelope.finished for d in snapshot.documents if d.envelope.operation=='prices' and d.envelope.finished] if snapshot else []
    age=(s.utc(now)-s.utc(max(ends))).total_seconds() if ends else None
    phase='missing' if snapshot is None else 'unknown_acquisition' if age is None else 'future_acquisition' if age<0 else 'fresh_acquisition' if age<=FRESH.total_seconds() else 'stale_acquisition' if age<=EXPIRE.total_seconds() else 'expired_acquisition'
    times=[r.source_instant for r in snapshot.rows if r.source_instant] if snapshot else []
    return dict(publication_delay_hours=24,publication_model='unverified',
        acquisition_freshness=phase,source_price_changed_at_min=min(times).isoformat() if times else None,
        source_price_changed_at_max=max(times).isoformat() if times else None,
        dataset_published_at=None,live_pump_price_and_availability_confirmed=False,
        price_status_message=LABEL+'. '+('Saved acquisition is stale. ' if phase=='stale_acquisition' else 'Saved acquisition expired and is excluded. ' if phase=='expired_acquisition' else '')+'Live pump price & availability is not confirmed.')

def metadata(row,controls):
    from . import provider_compliance as pc
    p=row.original.provenance
    return dict(source='Service Victoria — Servo Saver',policy_id=pc.binding('VIC'),
        notices=pc.notices(pc.binding('VIC'),controls),licence_url=pc.REGISTRY['policies'][pc.binding('VIC')]['licence_url'],
        source_fields=dict(raw_price_cents_per_litre=pc.source_value(p.source_amount),
            price_change_original=row.raw_source_time,unit_present=p.source_unit.present,currency_present=p.source_currency.present),
        transformation=dict(profile='vic.private-beta.exact-cents.v1',factor='0.01',
            derived_AUD_per_L=str(row.price),native_fuel=row.native_product,canonical_fuel=row.canonical,
            augmentation='FPA exact unit conversion, fuel category, straight-line distance and ordering; original API bytes unchanged.'),
        source_document=row.envelope.public())

def failure(operation,stage,error,status=None,*,retained=False):
    code=(str(error) if isinstance(error,ValueError) and str(error) in REASONS else
        'vic_publication_stopped' if type(error) is ValueError and error.args==('routine_stopped_before_publication',) else
        'vic_clock_conflict' if getattr(error,'code',None)=='clock_anomaly' else
        'vic_cache_load_failed' if stage=='cache_load' else 'vic_original_retention_failed' if stage=='original_retention' else
        'vic_authentication_rejected' if status in (401,403) else 'vic_rate_limited' if status==429 else
        'vic_service_error' if status is not None and 500<=status<=599 else
        'vic_http_rejected' if status is not None and status!=200 else
        'vic_internal_validation_failure' if stage in ('full_validation','reference_validation') else 'vic_transport_failure')
    detail=error.detail if type(error) is ValidationError else {}
    causes=detail.get('issue_counts',{})
    return dict(schema='fpa.vic.diagnostic.v1',operation=operation,
        validation_stage=detail.get('validation_stage',stage),reason_code=code,http_status=status,
        http_success=status==200,validation_success=False,snapshot_published=False,
        data_action='retained_previous' if retained else 'no_publication',
        cause=next(iter(causes)) if len(causes)==1 else 'multiple_validation_issues' if causes else code,
        exception_type=type(error).__name__ if type(error) in (ValidationError,ValueError,TypeError,KeyError,IndexError,AttributeError,ArithmeticError,TimeoutError) else 'other',
        issue_counts=causes,field_names=detail.get('field_names',[]),
        count_scope=detail.get('count_scope'),
        total_records=detail.get('total_records'),accepted_records=detail.get('accepted_records'),
        rejected_records=detail.get('rejected_records'),
        **{k:v for k,v in detail.items() if k in (
            'source_envelopes','reference_generation','all_issue_counts','excluded_observations',
            'eligible_observations','issue_samples','issue_sample_limit','issue_samples_truncated',
            'first_fatal_condition','publication_decision','published_observations',
            'unpublished_eligible_observations','core_admission','runtime_publication')})

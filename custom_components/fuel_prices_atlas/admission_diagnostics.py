"""Bounded validation evidence from in-memory attempts; no transport or private I/O.

Row traces are transient. Only closed codes, disjoint aggregate counts and ephemeral
per-attempt HMAC examples cross the diagnostic boundary. No key is persisted.
"""
from collections import Counter,defaultdict
from copy import deepcopy
from datetime import UTC,datetime,timedelta
from functools import lru_cache
import hashlib,hmac,json,re,secrets,uuid
from pathlib import Path
from .fuelcheck_consumer import adapter,MAXIMUM_AGE
from . import processing_diagnostics

SCHEMA='fpa.onegov.admission.v1'
REVISION='FPA-ONEGOV-SNAPSHOT-ADMISSION-41.v1'
MAX_EXAMPLES=24
EXAMPLES_PER_REASON=2
REASONS={
 'attempt_in_progress':'The acquisition started; its completion has not yet been recorded.',
 'accepted':'The source domain passed every required admission guard.',
 'accepted_coverage_changed':'The coherent source snapshot passed admission with changed station/fuel coverage; missing pairs were removed, not independently confirmed as closures or withdrawals.',
 'geographic_fuel_witness_lost':'A previously represented geographic-class/fuel combination has no valid witness; the whole source-domain candidate was rejected and previous data retained.',
 'missing_jurisdiction':'The response contained no records for this source domain; an empty result is not authoritative.',
 'station_catalogue_missing':'Price records were returned without the required station catalogue.',
 'station_validation_failed':'Station records failed validation; see the recorded field and reason counts.',
 'price_validation_failed':'Price records failed validation; see the recorded reason counts.',
 'price_records_missing':'The station catalogue was returned without any price records.',
 'no_supported_observations':'No supported, valid liquid-fuel observations remained after validation.',
 'prior_pairs_missing':'Previously admitted station/fuel pairs are missing from the new valid dataset; the completeness guard blocked replacement.',
 'reference_station_codes_missing':'Previously accepted station codes are missing from the new reference catalogue.',
 'station_code_invalid':'A station code failed the required canonical identifier format.',
 'duplicate_station_code':'Duplicate station codes made station identity ambiguous.',
 'station_domain_conflict':'A station record conflicted with the requested source domain.',
 'station_name_invalid':'A station name was missing, blank or had an invalid type.',
 'station_address_invalid':'A station address was missing, blank or had an invalid type.',
 'station_location_invalid':'A station location had an invalid structure.',
 'station_coordinates_invalid':'Station coordinates were missing, nonnumeric, nonfinite or outside valid ranges.',
 'malformed_price_record':'A price record or its fuel-type field had an invalid structure or type.',
 'mapped_non_litre_basis_requires_evidence':'A mapped non-litre fuel requires a separately supported price basis.',
 'invalid_or_ambiguous_station_join':'Price records could not be joined unambiguously to a valid station in their source domain.',
 'duplicate_station_product':'Duplicate price records made a station/fuel pair ambiguous.',
 'source_domain_conflict':'A price record conflicted with the requested source domain.',
 'availability_or_status_requires_new_binding':'A returned availability or status field requires a reviewed interpretation.',
 'invalid_or_nonpositive_price':'A price had an invalid type or was not a finite positive number.',
 'unsupported_price_precision_or_size':'A price had unsupported precision or numeric size.',
 'conflicting_or_unknown_price_basis':'An explicit price currency or unit was not supported.',
 'invalid_or_unsupported_source_time':'A source timestamp had an invalid or unsupported format.',
 'unknown_fuel_code':'An unmapped fuel code was excluded; unknown codes do not establish malformed prices.',
 'geography_unclassified':'Geographic classification was uncertain or unavailable; this is not an admission blocker.',
 'geography_source_mismatch':'Physical geography differed from the expected source scope; this is a warning, not an admission blocker.',
 'publication_authorization_changed':'Publication was prevented because acquisition authorisation changed during the attempt.',
 'unsupported_combined_shape':'The response did not have the supported full-response structure.',
 'unsupported_reference_shape':'The response did not have the supported reference-response structure.',
 'invalid_reference_catalogue':'The reference catalogue did not meet the required name/structure rules.',
 'invalid_reference_fuels':'The reference fuel catalogue had invalid or ambiguous fuel codes.',
 'unattributable_combined_row':'At least one response row could not be attributed to an accepted source state.',
 'response_json_invalid':'The response was not an unambiguous supported JSON document.',
 'response_document_invalid':'The transport did not supply a valid source document.',
 'authentication_rejected':'Authentication was rejected before jurisdiction validation could complete.',
 'transport_or_http_failure':'The acquisition failed before a source dataset could be assessed.',
 'cache_load_failed':'The previous cache could not be loaded for the required comparison.',
 'routine_clock_conflict':'The acquisition clock interval was inconsistent; publication was prevented.',
 'source_integrity_mismatch':'The projected source failed its integrity check; publication was prevented.',
 'not_assessed':'Jurisdiction validation did not complete; the exact data cause is unknown.',
 'diagnostic_capture_incomplete':'Some diagnostic detail could not be captured; it is not an admission decision.',
 'decision_reason_unavailable':'The update was not accepted, but its exact validation reason was not captured.',
 'publication_not_recorded':'Validation evidence was captured, but the final publication outcome was not recorded.',
 'prior_pair_absent_raw':'A previously admitted native station/fuel pair has no corresponding raw price tuple in this response.',
 'reference_station_code_absent':'A previously accepted station code is absent from this reference catalogue.',
}
PRICE_FIELDS={
 'malformed_price_record':('fueltype',),'mapped_non_litre_basis_requires_evidence':('fueltype',),
 'invalid_or_ambiguous_station_join':('stationcode',),'duplicate_station_product':('stationcode','fueltype'),
 'source_domain_conflict':('state',),'availability_or_status_requires_new_binding':('status','availability','isavailable'),
 'invalid_or_nonpositive_price':('price',),'unsupported_price_precision_or_size':('price',),
 'conflicting_or_unknown_price_basis':('currency','priceunit'),'invalid_or_unsupported_source_time':('lastupdated',)}
UNKNOWN=('provider_omission_semantics','live_pump_price_and_availability','source_time_event_meaning','structurally_valid_incomplete_response_may_pass')
GEO=('NSW','ACT','TAS','unclassified')
STATION_ORDER=('station_code_invalid','duplicate_station_code','station_domain_conflict','station_name_invalid','station_address_invalid','station_location_invalid','station_coordinates_invalid')
PRICE_ORDER=('malformed_price_record','unknown_fuel_code','mapped_non_litre_basis_requires_evidence','invalid_or_ambiguous_station_join','duplicate_station_product','source_domain_conflict','availability_or_status_requires_new_binding','invalid_or_nonpositive_price','unsupported_price_precision_or_size','conflicting_or_unknown_price_basis','invalid_or_unsupported_source_time')
RULES=dict(station_identifier_policy='canonical_ascii_nonnegative_integer_string',
    reference_identifier_policy='canonical_string_or_nonnegative_integer_excluding_boolean',
    price_representation='json_integer_or_decimal_exponent_minus_one_or_zero',price_maximum_coefficient_digits=20,
    price_minimum_exclusive=0,present_currency_must_equal='AUD',present_priceunit_must_equal='litre',
    station_coordinate_range_policy='finite_earth_coordinates',prior_pair_policy='NSW_ACT_coherent_snapshot_geographic_fuel_witnesses',
    tas_prior_pair_policy='coherent_snapshot_geographic_fuel_witnesses',coverage_baseline='previous_accepted_snapshot_no_history_reset',
    unknown_mapping_policy='unselected_not_malformed',mapped_non_litre_policy='requires_separate_basis_evidence',
    geometric_uncertainty_metres=200,accepted_empty_policy='not_authoritative_no_empty_admission',
    accepted_source_states=['NSW','TAS'],supported_liquid_codes=sorted(adapter.LIQUID_CODES),
    source_time_formats=[fmt for pattern,fmt in adapter.reviewed.TIMES],
    admission_scope='raw_source_domain_geography_does_not_split_publication')

def coverage(total,valid,reasons,order):
    known=valid+sum(reasons.values());stopped=0;result=[]
    for code in order:
        failed=reasons.get(code,0);evaluated=known-stopped;blocking=code!='unknown_fuel_code'
        result.append(dict(rule_code=code,evaluated_records=evaluated,passed_records=evaluated-failed,
            blocking_failures=failed if blocking else 0,warning_failures=failed if not blocking else 0,
            not_evaluated_records=stopped,unrecorded_records=max(0,total-known),denominator_records=total,blocking=blocking))
        stopped+=failed
    return result

def instant(value):return value.astimezone(UTC).isoformat() if value is not None else None

def generation(dataset):
    if dataset is None:return None
    a=dataset.acquisition
    return hashlib.sha256(json.dumps([a.body_sha256,instant(a.started_at),instant(a.finished_at)],separators=(',',':')).encode()).hexdigest()

@lru_cache(maxsize=1)
def build():
    # Called only in executor validation, or on cold executor import, never a getter.
    path=Path(__file__).parent
    version=json.loads((path/'manifest.json').read_bytes())['version']
    code=b''.join((path/name).read_bytes() for name in ('admission_diagnostics.py','onegov_combined.py','_vendor/fuelpricesau/adapters/fuelcheck_family.py'))
    return dict(component_version=version,diagnostic_revision=REVISION,code_sha256=hashlib.sha256(code).hexdigest())

def cache_facts(dataset,at):
    timestamp=dataset.acquisition.finished_at if dataset is not None else None
    age=(at-timestamp).total_seconds() if timestamp is not None else None
    state=('missing' if dataset is None else 'unknown_acquisition' if age is None else 'future_acquisition' if age<0 else
        'expired' if age>MAXIMUM_AGE.total_seconds() else 'eligible_by_acquisition_age')
    return dict(generation_id=generation(dataset),acquired_at=instant(timestamp),age_seconds=age if age is not None and age>=0 else None,
        acquisition_age_state=state,expired_for_find_fuel=True if state=='expired' else False if state=='eligible_by_acquisition_age' else None,
        maximum_acquisition_age_seconds=int(MAXIMUM_AGE.total_seconds()))

def pairs(dataset):return {(r.station_code,r.native_product) for r in dataset.observations} if dataset is not None else set()

def _geo(point):
    from .onegov_combined import classify
    try:value=classify(point.latitude,point.longitude)
    except Exception:return 'unclassified'
    return value if value in GEO else 'unclassified'

def _ratio(n,d):return round(n/d,8) if d else None

def _guard(name,measured,threshold,passed,evaluated=True,blocking=True,denominator=None):
    return dict(name=name,measured=measured,threshold=threshold,evaluated=evaluated,
        passed=bool(passed) if evaluated else None,blocking=blocking,denominator=denominator,
        ratio=_ratio(measured,denominator) if type(measured) is int and denominator is not None else None)

class Attempt:
    def __init__(self,previous,operation,started,*,correlation_id=None):
        self.operation=operation;self.started=started;self.key=secrets.token_bytes(32)
        self.incomplete=False;self.tables=None;self.domains={};self.raw_hash=None;self.completed_domains=set()
        self.examples=[];self.example_counts=Counter();self.traces={};self.decisions={}
        self.bind(previous)
        self.report=dict(schema=SCHEMA,provider='fuelcheck_onegov',operation=operation,
            correlation_id=correlation_id or uuid.uuid4().hex,retrieval_started_at=instant(started),retrieval_finished_at=None,recorded_at=instant(started),
            code_build=build(),phase='started',reservation_ids=[],dispatches=[],http_status=None,response_sha256=None,response_shape=None,source_state_counts=None,
            capture_complete=True,dispatch_evidence_complete=False,candidate_outcomes={},validation_stage='preflight',validation_rules=RULES,examples=[],jurisdictions={},unknown=list(UNKNOWN))
        self._initial()

    def bind(self,previous):
        from .onegov_combined import wrap
        self.previous=wrap(previous);self.priors={d.acquisition.selector:d for d in self.previous.datasets}

    def _initial(self):
        for state in ('NSW','ACT','TAS'):
            domain='NSW' if state=='ACT' else state
            old=self.priors.get(domain)
            self.report['jurisdictions'][state]=dict(jurisdiction=state,source_domain=domain,
                decision='not-assessed',reason_code='attempt_in_progress',operator_explanation=REASONS['attempt_in_progress'],
                source_domain_shared=domain=='NSW',guards=[],actual_trigger=None,records=None,reconciliation=None,
                geography=None,previous_cache=cache_facts(old,self.started),current_cache=cache_facts(old,self.started),
                data_action='none',known=[],unknown=list(UNKNOWN))

    def document(self,data,raw,previous):
        self.bind(previous);self.raw_hash=hashlib.sha256(raw).hexdigest()
        self.report['response_sha256']=self.raw_hash
        self.report['response_shape']=processing_diagnostics.structure(raw.decode('utf-8-sig'))
        tables={}
        for key in ('stations','prices'):
            value=data.get(key)
            if self.operation=='reference' and key=='stations' and type(value) is dict:value=value.get('items')
            tables[key]=value if type(value) is list else []
        self.tables=tables
        states={}
        for key,rows in tables.items():
            if self.operation=='reference' and key=='prices':states[key]=None;continue
            counts=Counter()
            for row in rows:
                category=('non_object' if type(row) is not dict else 'missing' if 'state' not in row else 'null' if row['state'] is None else
                    row['state'] if type(row['state']) is str and row['state'] in ('NSW','ACT','TAS') else 'other')
                counts[category]+=1
            states[key]={key:counts[key] for key in ('NSW','ACT','TAS','non_object','missing','null','other')}
        self.report['source_state_counts']=states
        for key,rows in tables.items():
            for index,row in enumerate(rows):
                if type(row) is not dict or row.get('state') not in ('NSW','TAS'):
                    self.sample('unattributed',key,None,None,index,'unattributable_combined_row',('state',))
        self._initial()

    def raw_evidence(self,text):
        if type(text) is not str or self.raw_hash is not None:return
        from ._vendor.nsw_tas_fuel.lossless import NativeDocument
        raw=text.encode('utf-8');self.report['response_sha256']=hashlib.sha256(raw).hexdigest()
        if self.report['response_shape'] is None:self.report['response_shape']=processing_diagnostics.structure(text)
        try:self.document(NativeDocument.parse(text).data,raw,self.previous)
        except Exception:pass # document/transport code supplies the actual failure

    def sample(self,domain,kind,key,fuel,index,reason,fields,geo='unclassified'):
        if reason not in REASONS:reason='diagnostic_capture_incomplete'
        if len(self.examples)>=MAX_EXAMPLES or self.example_counts[reason]>=EXAMPLES_PER_REASON:return
        token=json.dumps([domain,kind,key,fuel,index if key is None else None],separators=(',',':')).encode()
        self.examples.append(dict(source_domain=domain,geographical_jurisdiction=geo,category=reason,
            field_names=list(fields or PRICE_FIELDS.get(reason,())),fingerprint=hmac.new(self.key,token,'sha256').hexdigest()))
        self.example_counts[reason]+=1

    def observer(self,state):
        trace=dict(station=Counter(),price=Counter(),station_reasons=Counter(),price_reasons=Counter(),
            geography=Counter(),locations={},valid_stations=set(),slice_price=defaultdict(Counter),warnings=Counter(),joins=Counter())
        trace['catalogue_ids']={adapter.reviewed.code(r.get('code')) for r in self.tables['stations'] if type(r) is dict and r.get('state')==state}
        trace['catalogue_ids'].discard(None)
        self.traces[state]=trace
        def event(kind,row,index,key,fuel,reason,fields):
            try:
                if kind.startswith('station_'):
                    trace['station'][kind]+=1
                    geo='unclassified'
                    if kind=='station_valid':
                        from .fuelcheck_consumer import Coordinates
                        loc=row['location'];geo=_geo(Coordinates(float(loc['latitude']),float(loc['longitude'])))
                        trace['valid_stations'].add(key)
                    else:trace['station_reasons'][reason if reason in REASONS else 'diagnostic_capture_incomplete']+=1
                    trace['locations'][key]=geo;trace['geography'][geo]+=1
                    if reason:self.sample(state,kind,key,None,index,reason,fields,geo)
                    if kind=='station_valid' and (geo=='unclassified' or (state=='TAS' and geo!='TAS') or (state=='NSW' and geo=='TAS')):
                        warning='geography_unclassified' if geo=='unclassified' else 'geography_source_mismatch'
                        trace['warnings'][warning]+=1;self.sample(state,kind,key,None,index,warning,('location.latitude','location.longitude'),geo)
                else:
                    trace['price'][kind]+=1;geo=trace['locations'].get(key,'unclassified')
                    trace['slice_price'][geo][kind]+=1
                    if kind=='price_rejected':trace['price_reasons'][reason if reason in REASONS else 'diagnostic_capture_incomplete']+=1
                    if reason=='invalid_or_ambiguous_station_join':
                        trace['joins']['invalid_station_reference' if key is None else 'source_station_absent' if key not in trace['catalogue_ids'] else 'station_rejected_or_ambiguous']+=1
                    if reason:
                        if reason=='availability_or_status_requires_new_binding':fields=tuple(k for k in ('status','availability','isavailable') if k in row)
                        elif reason=='conflicting_or_unknown_price_basis':fields=tuple(k for k,v in (('currency','AUD'),('priceunit','litre')) if k in row and row[k]!=v)
                        self.sample(state,kind,key,fuel,index,reason,fields,geo)
            except Exception:self.incomplete=True
        return event

    def domain(self,state,stations,prices,d,prior,valid,status):
        trace=self.traces.get(state)
        self.decisions[state]=(d,valid,status)
        old=self.priors.get(state);old_pairs=pairs(old);new_pairs=pairs(d)
        raw_pairs=Counter((adapter.reviewed.reference(r.get('stationcode')),r.get('fueltype')) for r in prices
            if type(r) is dict and type(r.get('fueltype')) is str)
        station_ids={adapter.reviewed.code(r.get('code')) for r in stations if type(r) is dict};station_ids.discard(None)
        missing=old_pairs-new_pairs;absent={p for p in missing if not raw_pairs[p]};invalid=missing-absent
        present_valid=old_pairs&new_pairs;added=new_pairs-old_pairs
        prior_geo={(r.station_code,r.native_product):_geo(r.location) for r in old.observations} if old is not None else {}
        new_geo={(r.station_code,r.native_product):_geo(r.location) for r in d.observations} if d is not None else {}
        evaluated=True;guards=[_guard(name,1,1,True) for name in ('document_shape_supported','source_attribution_supported','retrieval_clock_valid')];trigger=None;reason='accepted'
        if self.operation=='reference':guards.extend(_guard(name,1,1,True) for name in ('reference_catalogue_valid','reference_fuel_codes_unique'))
        def guard(name,measurement,threshold,passed,code,denominator=None):
            nonlocal evaluated,trigger,reason
            guards.append(_guard(name,measurement,threshold,passed,evaluated,denominator=denominator))
            if evaluated and not passed:trigger=name;reason=code;evaluated=False
        guard('stations_present',len(stations),1,bool(stations),'missing_jurisdiction' if not prices else 'station_catalogue_missing')
        guards.append(_guard('projected_source_integrity',1 if d is not None else None,1,True,d is not None))
        if d is not None:
            station_reason=next(iter(trace['station_reasons'])) if trace and len(trace['station_reasons'])==1 else 'station_validation_failed'
            price_reason=next(iter(dict(d.rejected))) if len(d.rejected)==1 else 'price_validation_failed'
            guard('no_rejected_stations',d.rejected_stations,0,not d.rejected_stations,station_reason)
            guard('no_rejected_prices',sum(n for _,n in d.rejected),0,not d.rejected,price_reason)
            if self.operation=='full':
                guard('prices_present',len(prices),1,bool(prices),'price_records_missing')
                guard('observations_present',len(d.observations),1,bool(d.observations),'no_supported_observations')
                if state in ('NSW','TAS'):
                    from .onegov_combined import coverage_witnesses
                    before=coverage_witnesses(old);after=coverage_witnesses(d)
                    guard('geographic_fuel_witnesses_preserved',len(before.keys()&after.keys()),len(before),before.keys()<=after.keys(),'geographic_fuel_witness_lost',len(before))
                    guards.append(_guard('prior_pairs_preserved',len(present_valid),len(old_pairs),old_pairs<=new_pairs,True,False,len(old_pairs)))
                    if evaluated and (missing or added or before!=after):reason='accepted_coverage_changed'
                else:
                    guard('prior_pairs_preserved',len(present_valid),len(old_pairs),old_pairs<=new_pairs,'prior_pairs_missing',len(old_pairs))
            else:
                previous=set(prior['station_codes']) if prior is not None else set()
                guard('prior_reference_codes_preserved',len(previous&station_ids),len(previous),previous<=station_ids,'reference_station_codes_missing',len(previous))
        else:
            guard('no_rejected_stations',None,0,False,'station_validation_failed')
            guard('no_rejected_prices',None,0,False,'price_validation_failed')
            if self.operation=='full':
                guard('prices_present',len(prices),1,bool(prices),'price_records_missing')
                guard('observations_present',None,1,False,'no_supported_observations')
                if state in ('NSW','TAS'):
                    guard('geographic_fuel_witnesses_preserved',None,None,False,'geographic_fuel_witness_lost')
                    guards.append(_guard('prior_pairs_preserved',None,len(old_pairs),False,False,False,len(old_pairs)))
                else:guard('prior_pairs_preserved',None,len(old_pairs),False,'prior_pairs_missing',len(old_pairs))
            else:
                previous=set(prior['station_codes']) if prior is not None else set()
                guard('prior_reference_codes_preserved',None,len(previous),False,'reference_station_codes_missing',len(previous))
        if reason not in REASONS:reason='price_validation_failed'
        if trace is not None and d is not None and (sum(trace['station'].values())!=len(stations) or
                sum(trace['price'].values())!=len(prices) or trace['station']['station_rejected']!=d.rejected_stations or
                trace['price']['price_rejected']!=sum(n for _,n in d.rejected)):self.incomplete=True
        warning_count=sum(trace['warnings'].values()) if trace else 0
        if d is not None and self.operation=='full':
            for index,pair in enumerate(sorted(absent)[:EXAMPLES_PER_REASON]):
                self.sample(state,'prior_pair',pair[0],pair[1],index,'prior_pair_absent_raw',('stationcode','fueltype'),prior_geo.get(pair,'unclassified'))
        elif d is not None and self.operation=='reference':
            previous_codes=set(prior['station_codes']) if prior is not None else set()
            for index,code in enumerate(sorted(previous_codes-station_ids)[:EXAMPLES_PER_REASON]):
                geo=next((g for p,g in prior_geo.items() if p[0]==code),'unclassified')
                self.sample(state,'reference_station',code,None,index,'reference_station_code_absent',('code',),geo)
        guards.append(_guard('geographic_classification_warnings',warning_count,0,warning_count==0,True,False,len(stations)))
        witnesses=None
        if self.operation=='full' and d is not None:
            from .onegov_combined import coverage_witnesses
            before=coverage_witnesses(old);after=coverage_witnesses(d)
            witnesses=[dict(geographical_jurisdiction=geo,native_product=fuel,
                prior_pairs=before[geo,fuel],candidate_pairs=after[geo,fuel],
                witness_lost=bool(before[geo,fuel] and not after[geo,fuel]))
                for geo,fuel in sorted(before.keys()|after.keys())]
        for jurisdiction in (('NSW','ACT') if state=='NSW' else ('TAS',)):
            match=lambda pair:prior_geo.get(pair,'unclassified')==jurisdiction
            # Watermark partitions use PREVIOUS geography, so a moved station is
            # not counted as absent in one slice and new in another.
            group_old={p for p in old_pairs if match(p)}
            group_valid=present_valid&group_old;group_absent=absent&group_old;group_invalid=invalid&group_old
            group_added={p for p in added if new_geo.get(p)==jurisdiction}
            record=self.report['jurisdictions'][jurisdiction]
            records=dict(candidate_built=d is not None,source_station_records=len(stations),source_price_records=len(prices),
                source_valid_station_records=len(stations)-d.rejected_stations if d is not None else None,
                source_rejected_station_records=d.rejected_stations if d is not None else None,
                source_admitted_price_records=len(d.observations) if d is not None else None,
                source_rejected_price_records=sum(n for _,n in d.rejected) if d is not None else None,
                source_unselected_price_records=d.not_selected if d is not None else None,
                station_rejections=dict(trace['station_reasons']) if trace else {},price_rejections=dict(d.rejected) if d is not None else {},
                slice_price_records=dict(trace['slice_price'][jurisdiction]) if trace else {},
                duplicate_pair_keys=sum(k is not None and count>1 for (k,f),count in raw_pairs.items()),
                duplicate_pair_excess_records=sum(count-1 for (k,f),count in raw_pairs.items() if k is not None and count>1),
                join_failure_breakdown=dict(trace['joins']) if trace else {},
                rule_evaluations=dict(stations=coverage(len(stations),trace['station']['station_valid'],trace['station_reasons'],STATION_ORDER),
                    prices=coverage(len(prices),trace['price']['price_valid'],Counter(trace['price_reasons'])+Counter({'unknown_fuel_code':trace['price']['price_unselected']}),PRICE_ORDER)) if trace else None)
            reconciliation=dict(source_prior_admitted_pairs=len(old_pairs),source_still_valid_pairs=len(present_valid),
                source_absent_raw_pairs=len(absent),source_present_but_rejected_pairs=len(invalid),source_new_valid_pairs=len(added),
                source_absent_station_and_pair=sum(p[0] not in station_ids for p in absent),
                source_station_present_pair_absent=sum(p[0] in station_ids for p in absent),
                prior_admitted_pairs=len(group_old),still_valid_pairs=len(group_valid),absent_raw_pairs=len(group_absent),
                present_but_rejected_pairs=len(group_invalid),new_valid_pairs=len(group_added),
                prior_acquisition_age_eligible_pairs=len(group_old) if record['previous_cache']['acquisition_age_state']=='eligible_by_acquisition_age' else 0,
                prior_preserved_ratio=_ratio(len(group_valid),len(group_old)),
                source_preserved_ratio=_ratio(len(present_valid),len(old_pairs)),
                prior_eligibility_as_of=instant(self.started),
                classification_changed_pairs=sum(prior_geo.get(p)!=new_geo.get(p) for p in present_valid))
            if d is None:
                known_prior={'source_prior_admitted_pairs','prior_admitted_pairs','prior_acquisition_age_eligible_pairs','prior_eligibility_as_of'}
                reconciliation={k:v if k in known_prior else None for k,v in reconciliation.items()}
            record.update(reason_code=reason,operator_explanation=REASONS[reason],guards=deepcopy(guards),actual_trigger=trigger,
                records=records,reconciliation=reconciliation if self.operation=='full' else None,
                geography=dict(source_station_classifications={g:trace['geography'][g] if trace else 0 for g in GEO},
                    source_coverage_witnesses=witnesses,
                    source_unclassified_prior_pairs=sum(g=='unclassified' for g in prior_geo.values()),
                    source_unclassified_new_pairs=sum(g=='unclassified' for g in new_geo.values()) if d is not None else None,
                    warnings=dict(trace['warnings']) if trace else {},classification_scope='packaged_geographic_boundaries'),
                known=['admission_guards','source_record_counts','prior_pair_watermark'],unknown=list(UNKNOWN))
            if d is None:record['unknown'].append('candidate_dataset_not_built')
        self.completed_domains.add(state)

    def reconcile_outcomes(self,value):
        """Keep an actual commit result even if an observer detail callback failed."""
        for domain in ('NSW','TAS'):
            if domain in self.completed_domains:continue
            outcome=value.outcomes.get(domain+':'+self.operation) if value is not None else None
            decision=self.decisions.get(domain)
            if outcome is None and decision is None:continue
            valid=outcome['status']=='accepted' if outcome is not None else decision[1]
            d=next((d for d in value.datasets if d.acquisition.selector==domain),None) if value is not None and valid else decision[0] if decision else None
            status=outcome['status'] if outcome is not None else decision[2]
            self.decisions[domain]=(d,valid,status);self.incomplete=True
            reason='accepted' if valid else 'decision_reason_unavailable'
            for jurisdiction in (('NSW','ACT') if domain=='NSW' else ('TAS',)):
                self.report['jurisdictions'][jurisdiction].update(reason_code=reason,operator_explanation=REASONS[reason],known=['admission_result'],
                    guards=[],actual_trigger=None,records=None,reconciliation=None,geography=None)

    def checkpoint(self,at,shape,processing,requests,http_status,finished):
        """Durable candidate evidence before the separate accounting/cache commit."""
        report=deepcopy(self.report);report.update(phase='assessed',recorded_at=instant(at),
            retrieval_finished_at=instant(finished),response_shape=shape or report['response_shape'],reservation_ids=list(requests),
            http_status=http_status,capture_complete=not self.incomplete,examples=deepcopy(self.examples))
        report['validation_stage']=(processing or {}).get('validation_stage','full_validation' if self.operation=='full' else 'reference_validation')
        candidates={}
        for jurisdiction,record in report['jurisdictions'].items():
            domain=record['source_domain'];old=self.priors.get(domain);decision=self.decisions.get(domain)
            reason=record['reason_code'] if decision else (processing or {}).get('diagnostic_code','not_assessed')
            if reason not in REASONS:reason='not_assessed'
            candidates[jurisdiction]=dict(decision='not-assessed' if decision is None else 'accepted' if decision[1] else 'retained-previous' if old is not None else 'rejected',
                reason_code=reason,operator_explanation=REASONS[reason],actual_trigger=record['actual_trigger'])
            record.update(decision='not-assessed',reason_code='publication_not_recorded',operator_explanation=REASONS['publication_not_recorded'],data_action='none')
            record['previous_cache']=cache_facts(old,at);record['current_cache']=cache_facts(old,at)
        self.report['candidate_outcomes']=candidates;report['candidate_outcomes']=deepcopy(candidates)
        return report

    def finish(self,at,*,shape=None,processing=None,requests=(),http_status=None,published=False,previous=None):
        self.report.update(phase='completed',recorded_at=instant(at),dispatch_evidence_complete=True,retrieval_finished_at=instant(at) if shape is not None else None,
            reservation_ids=list(requests),http_status=http_status,
            response_shape=shape if shape is not None else self.report['response_shape'],
            capture_complete=not self.incomplete,examples=self.examples)
        self.report['validation_stage']=(processing or {}).get('validation_stage','full_validation' if self.operation=='full' else 'reference_validation')
        if previous is not None:self.bind(previous)
        code=(processing or {}).get('diagnostic_code')
        for state,record in self.report['jurisdictions'].items():
            domain=record['source_domain'];old=self.priors.get(domain)
            d,valid,status=self.decisions.get(domain,(None,False,None))
            if domain not in self.decisions:
                reason=code if code in REASONS else 'not_assessed'
                record.update(decision='not-assessed',reason_code=reason,operator_explanation=REASONS[reason],
                    guards=[_guard('document_or_transport_assessment',None,None,False,True)],actual_trigger='document_or_transport_assessment')
            elif not published:
                reason='publication_authorization_changed' if code=='routine_stopped_before_publication' else code if code in REASONS else 'not_assessed'
                record.update(decision='retained-previous' if old is not None else 'rejected',reason_code=reason,
                    operator_explanation=REASONS[reason],actual_trigger='publication_authorization')
                record['guards'].append(_guard('publication_authorization',0,1,False))
            else:
                record['guards'].append(_guard('publication_authorization',1,1,True))
                record['decision']='accepted' if valid else 'retained-previous' if old is not None else 'rejected'
            current=d if published and valid and self.operation=='full' else old
            record['data_action']='reference_only' if published and valid and self.operation=='reference' else 'published' if current is d and d is not None else 'retained_previous' if old is not None else 'none'
            record['previous_cache']=cache_facts(old,at);record['current_cache']=cache_facts(current,at)
            if self.incomplete:record['unknown'].append('diagnostic_capture_incomplete')
        self.key=b'' # no HMAC key survives the completed in-memory attempt
        return deepcopy(self.report)

def public_status(report,jurisdiction,dataset,now):
    """Consumer-safe facts only; timestamps are formatted by the HA client."""
    if not report or report.get('operation')!='full':return None
    record=report['jurisdictions'].get(jurisdiction)
    if not record or record['current_cache']['generation_id']!=generation(dataset):return None
    facts=cache_facts(dataset,now)
    return dict(decision=record['decision'],reason_code=record['reason_code'],explanation=record['operator_explanation'],
        source_domain=record['source_domain'],operation='full',downloaded=report.get('http_status')==200,
        cached_at=facts['acquired_at'],expired=facts['expired_for_find_fuel'],cache_state=facts['acquisition_age_state'],
        assessment_complete=report['phase']=='completed',retrieved_at=report['retrieval_finished_at'])

# Closed durable/export schema. Stored messages must be exact controlled text;
# arbitrary provider strings, keys or exception messages are rejected on restore.
_KEYS=set('''schema provider operation correlation_id retrieval_started_at retrieval_finished_at code_build component_version diagnostic_revision code_sha256 phase reservation_ids http_status response_sha256 response_shape capture_complete examples jurisdictions unknown jurisdiction source_domain decision reason_code operator_explanation source_domain_shared guards actual_trigger records reconciliation geography previous_cache current_cache data_action known name measured threshold evaluated passed blocking denominator ratio source_station_records source_price_records source_valid_station_records source_rejected_station_records source_admitted_price_records source_rejected_price_records source_unselected_price_records station_rejections price_rejections slice_price_records duplicate_pair_keys duplicate_pair_excess_records source_prior_admitted_pairs source_still_valid_pairs source_absent_raw_pairs source_present_but_rejected_pairs source_new_valid_pairs source_absent_station_and_pair source_station_present_pair_absent prior_admitted_pairs still_valid_pairs absent_raw_pairs present_but_rejected_pairs new_valid_pairs prior_acquisition_age_eligible_pairs prior_preserved_ratio source_preserved_ratio classification_changed_pairs source_station_classifications source_unclassified_prior_pairs source_unclassified_new_pairs warnings classification_scope generation_id acquired_at age_seconds acquisition_age_state expired_for_find_fuel maximum_acquisition_age_seconds source_domain geographical_jurisdiction category field_names fingerprint json_status root_type top_level_fields unknown_top_level_keys collections container_type items_type count item_types state_fields station_code_types missing_station_codes missing_name_fields NSW ACT TAS missing null other non_object object array string integer number boolean prices stations fueltypes brands trendperiods sortfields Stations FuelTypes Brands data result response error errorDetails message station_valid station_rejected price_valid price_rejected price_unselected'''.split())
_KEYS.update(REASONS);_KEYS.update(GEO)
_KEYS.update(('source_state_counts','dispatches','reservation_id','handed_off','join_failure_breakdown','invalid_station_reference','source_station_absent','station_rejected_or_ambiguous'))
_KEYS.update(('recorded_at','dispatch_evidence_complete','candidate_outcomes','prior_eligibility_as_of','validation_stage','validation_rules','rule_evaluations','rule_code','evaluated_records','passed_records','blocking_failures','warning_failures','not_evaluated_records','unrecorded_records','denominator_records'))
_KEYS.update(RULES)
_KEYS.add('reference_code_counts')
_KEYS.update(processing_diagnostics.REFERENCE_CODE_FIELDS)
_KEYS.add('candidate_built')
_KEYS.update(('source_coverage_witnesses','native_product','prior_pairs','candidate_pairs','witness_lost'))
_VALUES=set(REASONS)|set(REASONS.values())|set(GEO)|set(UNKNOWN)|set(processing_diagnostics.TYPES)|set(processing_diagnostics.FIELDS)
_VALUES.update((SCHEMA,REVISION,'fuelcheck_onegov','full','reference','started','completed','accepted','accepted-empty','retained-previous','rejected','not-assessed',
    'none','published','retained_previous','reference_only','missing','unknown_acquisition','future_acquisition','expired','eligible_by_acquisition_age',
    'stations_present','no_rejected_stations','no_rejected_prices','prices_present','observations_present','prior_pairs_preserved','prior_reference_codes_preserved',
    'geographic_classification_warnings','publication_authorization','document_or_transport_assessment','packaged_geographic_boundaries',
    'admission_guards','source_record_counts','prior_pair_watermark','parsed_for_structure_only','invalid','code','name','address','location','location.latitude','location.longitude',
    'stationcode','fueltype','price','state','status','availability','isavailable','currency','priceunit','lastupdated'))
_VALUES.update(('oauth','document_shape_supported','source_attribution_supported','retrieval_clock_valid','projected_source_integrity','reference_catalogue_valid','reference_fuel_codes_unique'))
_VALUES.add('unattributed')
_VALUES.update(v for v in RULES.values() if type(v) is str)
_VALUES.update(item for value in RULES.values() if type(value) is list for item in value)
_VALUES.add('admission_result')
_VALUES.add('candidate_dataset_not_built')
_VALUES.update(processing_diagnostics.STAGES)
_VALUES.add('assessed')
_VALUES.add('geographic_fuel_witnesses_preserved')
# Existing durable v1 sidecars remain readable across the upgrade/rollback.
_VALUES.add('FPA-ONEGOV-VALIDATION-DIAGNOSTICS-02.v1')
_VALUES.update(('FPA-ONEGOV-SNAPSHOT-ADMISSION-39.v1','subset_without_disappearance'))

def validate_report(report):
    if type(report) is not dict or report.get('schema')!=SCHEMA or set(report)!=set(('schema','provider','operation','correlation_id','retrieval_started_at','retrieval_finished_at','recorded_at','code_build','phase','reservation_ids','dispatches','http_status','response_sha256','response_shape','source_state_counts','capture_complete','dispatch_evidence_complete','candidate_outcomes','validation_stage','validation_rules','examples','jurisdictions','unknown')):
        raise ValueError('admission_report_schema_invalid')
    if len(report['examples'])>MAX_EXAMPLES or set(report['jurisdictions'])!={'NSW','ACT','TAS'}:raise ValueError('admission_report_limit')
    for example in report['examples']:
        if set(example)!=set(('source_domain','geographical_jurisdiction','category','field_names','fingerprint')) or not re.fullmatch('[0-9a-f]{64}',example['fingerprint']):raise ValueError('admission_example_invalid')
    for jurisdiction,record in report['jurisdictions'].items():
        required=set(('jurisdiction','source_domain','decision','reason_code','operator_explanation','source_domain_shared','guards','actual_trigger','records','reconciliation','geography','previous_cache','current_cache','data_action','known','unknown'))
        if type(record) is not dict or set(record)!=required or record['jurisdiction']!=jurisdiction or record['source_domain']!=('NSW' if jurisdiction=='ACT' else jurisdiction):raise ValueError('admission_slice_invalid')
        if record['reason_code'] not in REASONS or record['operator_explanation']!=REASONS[record['reason_code']]:raise ValueError('admission_explanation_invalid')
        for key in ('previous_cache','current_cache'):
            if type(record[key]) is not dict or set(record[key])!=set(('generation_id','acquired_at','age_seconds','acquisition_age_state','expired_for_find_fuel','maximum_acquisition_age_seconds')):raise ValueError('admission_cache_facts_invalid')
    def check(value,depth=0,field=None):
        if depth>16:raise ValueError('admission_report_depth')
        if value is None or type(value) is bool:return
        if type(value) is int and 0<=value<=2**53:return
        if type(value) is float and 0<=value<=2**53 and value==value:return
        if type(value) is dict:
            if any(k not in _KEYS for k in value):raise ValueError('admission_report_key')
            for key,v in value.items():check(v,depth+1,key)
            return
        if type(value) is list:
            if len(value)>64:raise ValueError('admission_report_list_limit')
            for v in value:check(v,depth+1)
            return
        if type(value) is str:
            if field=='component_version' and re.fullmatch(r'v?\d+\.\d+\.\d+[a-zA-Z0-9.+-]{0,64}',value):return
            if value in _VALUES or re.fullmatch('[0-9a-f]{32}|[0-9a-f]{64}',value) or re.fullmatch(r'\d+\.\d+\.\d+[a-zA-Z0-9.+-]{0,64}',value):return
            try:
                parsed=datetime.fromisoformat(value)
                if parsed.utcoffset() is not None and parsed.isoformat()==value:return
            except (ValueError,TypeError):pass
        raise ValueError('admission_report_value')
    check(report)
    if len(json.dumps(report,separators=(',',':')).encode())>98304:raise ValueError('admission_report_size')
    return report

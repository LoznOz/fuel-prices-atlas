"""Synthetic failure evidence must be specific, correlated and privacy-safe."""
import pytest
from custom_components.fuel_prices_atlas import failure_evidence, provider_snapshots, support
from custom_components.fuel_prices_atlas.provider_transport import AcquisitionError


@pytest.mark.parametrize(('error','stage','expected_reason','expected_outcome'),[
    (AcquisitionError('acquisition_failed',stage='body_stream',reason='timeout',http_status=200),
     'acquisition','timeout','transport_failure'),
    (AcquisitionError('acquisition_failed',stage='response_metadata',reason='content_type_rejected',http_status=200,content_type='other'),
     'acquisition','content_type_rejected','response_rejected'),
    (provider_snapshots.SourceDocumentRejected('unsupported_response_shape'),
     'document_validation','unsupported_response_shape','validation_rejected'),
    (ValueError('qld_reviewed_product_conflict'),
     'bundle_validation','qld_reviewed_product_conflict','validation_rejected'),
    (ValueError('synthetic secret and private body'),
     'bundle_validation','cause_unconfirmed','unknown_outcome'),
])
def test_safe_failure_evidence(error,stage,expected_reason,expected_outcome):
    value=failure_evidence.describe('QLD','prices',stage,error)
    assert value['reason_code']==expected_reason and value['lifecycle_outcome']==expected_outcome
    assert value['expected_condition'] and value['observed_condition']
    assert 'synthetic secret' not in repr(value) and 'private body' not in repr(value)


def test_unknown_provider_or_operation_never_echoed():
    value=failure_evidence.describe('private-value','private-value','private-value',ValueError('private-value'))
    assert 'private-value' not in repr(value)


def test_support_failure_projection_rebuilds_allowlisted_fields():
    value=failure_evidence.describe('QLD','prices','acquisition',
        AcquisitionError('acquisition_failed',stage='body_stream',reason='timeout',http_status=200))
    value.update(expected_condition='private secret',observed_condition='private body',extra='private value')
    projected=failure_evidence.public(value)
    assert projected['reason_code']=='timeout' and projected['http_status']==200
    assert 'private' not in repr(projected)
    assert failure_evidence.public({'schema':'fpa.failure.evidence.v1','reason_code':[]}) is None
    value['operation']=[];value['processing_stage']=[]
    assert failure_evidence.public(value)['operation']=='other'


def test_sanitised_support_report_explains_recorded_timeout():
    failure=failure_evidence.public(failure_evidence.describe('QLD','prices','acquisition',
        AcquisitionError('acquisition_failed',stage='body_stream',reason='timeout',http_status=200)))
    report=support.project({},versions={},recovery={'QLD':{'action':'hold',
        'recovery_state':'retry_limit_reached','last_processing_failure':failure}})
    item=report['background_updates_recovery']['QLD']
    assert item['active_hold'] and item['last_processing_failure']['reason_code']=='timeout'
    assert 'local accounting' in item['last_processing_failure']['observed_condition']
    assert item['last_processing_failure']['http_status']==200
    report=support.project({},versions={},activity={'WA':{
        'last_http_status':200,'last_recorded_http_status':200,
        'last_recorded_http_at':'2026-12-31T10:00:00+00:00',
        'latest_request_http_status':None,'latest_request_outcome':'transport_failure'}})
    activity=report['provider_api_activity']['WA']
    assert activity['last_recorded_http_status']==200
    assert activity['latest_request_http_status'] is None
    assert activity['latest_request_outcome']=='transport_failure'


@pytest.mark.parametrize(('provider','value','reason'),[
    ('NSW',{'schema':'fpa.processing.diagnostic.v1','diagnostic_code':'invalid_reference_fuels',
        'validation_stage':'reference_validation','exception_type':'ValueError'},'invalid_reference_fuels'),
    ('VIC',{'schema':'fpa.vic.diagnostic.v1','reason_code':'vic_internal_validation_failure',
        'validation_stage':'full_validation'},'vic_internal_validation_failure'),
])
def test_existing_connector_failure_codes_are_safe_and_specific(provider,value,reason):
    value['response_structure']={'private':'secret'}
    safe=support.existing_failure(value,provider)
    assert safe['reason_code']==reason and 'private' not in repr(safe)


def test_successful_connector_outcomes_are_not_reported_as_failures():
    assert support.existing_failure({'schema':'fpa.vic.diagnostic.v1',
        'reason_code':'vic_snapshot_accepted'},'VIC') is None
    assert support.existing_failure({'schema':'fpa.processing.diagnostic.v1',
        'diagnostic_code':'success'},'NSW') is None


def test_fuelcheck_local_timeout_is_not_reported_as_network_timeout():
    from custom_components.fuel_prices_atlas import processing_diagnostics
    from custom_components.fuel_prices_atlas._vendor.nsw_tas_fuel.client import NSWFuelApiClientLocalProcessingError
    value=processing_diagnostics.failure('full','acquisition',NSWFuelApiClientLocalProcessingError('synthetic detail'))
    safe=support.existing_failure(value,'NSW')
    assert safe['reason_code']=='local_processing_timeout'
    assert 'synthetic detail' not in repr(safe)

@pytest.mark.parametrize(('status','reason'),[(401,'authentication_failure'),(403,'access_rejected'),(429,'rate_limited')])
def test_http_rejection_records_specific_available_classification(status,reason):
    value=failure_evidence.describe('QLD','prices','acquisition',
        AcquisitionError('acquisition_failed',stage='response_metadata',reason='http_status_rejected',http_status=status))
    assert value['reason_code']==reason and value['lifecycle_outcome']=='response_rejected'
    assert value['http_status']==status and failure_evidence.public(value)['reason_code']==reason

"""Diagnostics must never associate an older incident with a newer request."""
from custom_components.fuel_prices_atlas import support
from custom_components.fuel_prices_atlas import provider_snapshots as snapshots
from custom_components.fuel_prices_atlas import recovery_runtime
from datetime import datetime, timezone
from types import SimpleNamespace
import pytest


def test_processing_diagnostic_is_selected_by_request_not_by_recency():
    old={'reason_code':'qld_reservation_without_handoff','lifecycle_outcome':'interrupted_before_handoff'}
    state={'cycles':[{'requests':[1], 'processing_diagnostic':old},
                     {'requests':[2], 'outcome':'processing_or_transport_failure'}]}
    assert support.processing_for_request(state, 1)==old
    assert support.processing_for_request(state, 2) is None
    assert support.processing_for_request(state, 3) is None
    assert support.processing_for_request(state, None) is None


def test_newer_http_response_does_not_inherit_old_reservation_cause():
    old={'reason_code':'qld_reservation_without_handoff',
         'lifecycle_outcome':'interrupted_before_handoff',
         'last_verified_stage':'reservation'}
    at='2028-02-28T07:00:00+00:00'
    state={'events':[{'kind':'reserve','operation':'prices','at':at},
                     {'kind':'reserve','operation':'prices','at':at},
                     {'kind':'response','request':2,'status':200,'at':at}],
           'cycles':[{'requests':[1],'processing_diagnostic':old},
                     {'requests':[2],'outcome':'processing_or_transport_failure','at':at}],
           'responses':{2:200},'handoffs':{2}}
    evidence=support.acquisition_evidence(state,(2,state['events'][1]),provider='QLD')
    assert evidence['stage']=='headers_received'
    assert evidence['http_status']==200 and evidence['outcome'] is None
    assert support.processing_for_request(state,2) is None


def test_older_processing_stage_cannot_hide_recorded_http_headers():
    at='2028-02-28T07:00:00+00:00'
    state={'events':[{'kind':'reserve','operation':'prices','at':at},
        {'kind':'response','request':1,'status':200,'at':at}],
        'responses':{1:200},'handoffs':{1},
        'cycles':[{'requests':[1],'outcome':'response_size_rejected','at':at,
        'processing_diagnostic':{'last_verified_stage':'reservation'}}]}
    assert support.acquisition_evidence(state,(1,state['events'][0]),provider='NT')['stage']=='headers_received'


@pytest.mark.parametrize(('body','reason'),[
    (b'not-json','invalid_body'),
    (b'{"unrelated":[]}','unsupported_response_shape'),
])
def test_qld_document_rejection_exposes_only_fixed_reason(body,reason):
    now=datetime(2028,2,28,tzinfo=timezone.utc)
    doc=snapshots.Document(body,snapshots.Envelope('QLD','prices',snapshots.sha(body),now,now,'trusted_transport'))
    with pytest.raises(ValueError) as caught:
        snapshots.validate_document('QLD',doc)
    assert caught.value.reason_code==reason
    assert str(caught.value)=='source_document_rejected'


def test_legacy_http_200_does_not_claim_unobserved_validation_failure():
    at=datetime(2028,2,28,tzinfo=timezone.utc)
    state={'events':[{'kind':'reserve','operation':'prices','at':at.isoformat()}],
        'responses':{1:200}, 'cycles':[{'requests':[1], 'outcome':'processing_or_transport_failure',
        'scheduling':{'acquisition_outcome':'failed_validation'}}]}
    host=SimpleNamespace(cached_states={'QLD':state},refreshing={})
    result=SimpleNamespace(state='failed_validation',action='wait',affected_members=('QLD',),
        permitted_at=at,public=lambda:{'state':'failed_validation','action':'wait',
        'acquisition_outcome':'failed_validation','publication_outcome':'failed',
        'explanation':'Eligible source prices are missing.'})
    public=recovery_runtime.public(host,'QLD',result,at)
    assert public['state']=='outcome_unconfirmed'
    assert public['acquisition_outcome']=='unknown_outcome'
    assert public['action']=='wait' and public['publication_outcome']=='failed'
    assert 'not establish' in public['explanation']


def test_legacy_uncertain_cause_does_not_remove_exhausted_retry_hold():
    at=datetime(2028,2,28,tzinfo=timezone.utc)
    state={'events':[{'kind':'reserve','operation':'prices','at':at.isoformat()}], 'pending':{}, 'hold':None,
        'responses':{1:200}, 'cycles':[{'requests':[1], 'operation':'prices', 'at':at.isoformat(),
        'outcome':'processing_or_transport_failure',
        'scheduling':{'acquisition_outcome':'failed_validation'}}]}
    host=SimpleNamespace(cached_states={'QLD':state},refreshing={})
    result=SimpleNamespace(state='retry_limit_reached',action='hold',affected_members=('QLD',),
        public=lambda:{'state':'retry_limit_reached','action':'hold',
        'acquisition_outcome':'failed_validation','publication_outcome':'failed'})
    value=recovery_runtime.public(host,'QLD',result,at)
    assert value['state']=='retry_limit_reached' and value['action']=='hold'
    assert value['acquisition_outcome']=='unknown_outcome'


def test_recovery_lifecycle_does_not_attach_old_failure_to_pending_request():
    at=datetime(2028,2,28,tzinfo=timezone.utc)
    state={'events':[{'kind':'reserve'}, {'kind':'reserve'}], 'responses':{1:200},
        'cycles':[{'requests':[1], 'outcome':'processing_or_transport_failure',
        'processing_diagnostic':{'lifecycle_outcome':'interrupted_before_handoff'}}]}
    host=SimpleNamespace(cached_states={'QLD':state},refreshing={'QLD':'prices'})
    result=SimpleNamespace(state='uncertain_request',action='hold',affected_members=('QLD',),
        public=lambda:{'state':'uncertain_request','action':'hold','acquisition_outcome':None})
    value=recovery_runtime.public(host,'QLD',result,at)
    assert value['last_lifecycle_outcome'] is None

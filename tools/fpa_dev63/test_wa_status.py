"""WA status presentation uses existing evidence and never schedules a request."""
from copy import deepcopy
from datetime import UTC, datetime
from threading import RLock
from types import SimpleNamespace
import json
from pathlib import Path
from runpy import run_path

import pytest

from custom_components.fuel_prices_atlas import managed_profiles, support, wa_support


def lane(raw='success', *, cache=True, pending=False, running=True, active=False, enabled=True, hold=None):
    state = {'cache': {'type': 'WA.Operational.v1'} if cache else None,
             'pending': {1: {'operation': '11-today'}} if pending else {}, 'hold': hold}
    engine = SimpleNamespace(status=raw, closed=False, client=object() if active else None,
                             lock=SimpleNamespace(locked=lambda: active))
    host = SimpleNamespace(wa_engine=engine, running=running, errors={}, options=lambda p: {'enabled': enabled})
    return host, state


@pytest.mark.parametrize('raw', ['success', 'awaiting_publication_or_cache_eligible', 'polling_spacing', 'server_cooldown'])
def test_healthy_daily_states_preserve_cache_and_do_not_invent_a_download_time(raw):
    host, state = lane(raw)
    before = deepcopy(state)
    value = wa_support.operational_status(host, state)
    assert value['fetch_status'] == 'acquired'
    assert value['state'] == 'scheduled' and value['action'] == 'wait'
    assert not value['operator_intervention_required']
    assert value['next_permitted_attempt'] is None and value['next_evaluation_at'] is None
    assert 'no exact time' in value['schedule_explanation']
    assert state == before


def test_recorded_transport_failure_waits_without_claiming_integrity_damage():
    host, state = lane('retryable_transport')
    value = wa_support.operational_status(host, state)
    assert value['fetch_status'] == 'acquisition_failed'
    assert value['state'] == 'scheduled' and value['action'] == 'wait'
    assert not value['operator_intervention_required']


def test_in_progress_stopped_and_restarted_pending_have_distinct_meaning():
    host, state = lane('due', pending=True, active=True)
    value = wa_support.operational_status(host, state)
    assert value['fetch_status'] == 'updating' and value['acquisition_in_progress']
    assert not value['operator_intervention_required']
    host.running = False
    stopped = wa_support.operational_status(host, state)
    assert not stopped['acquisition_in_progress']
    assert stopped['state'] == 'uncertain_request' and stopped['action'] == 'hold'
    assert stopped['operator_intervention_required']
    host.running = True
    host.wa_engine.client = None
    restarted = wa_support.operational_status(host, state)
    assert restarted['state'] == 'uncertain_request'
    state['pending'].clear()
    host.wa_engine.status = 'success'
    assert not wa_support.operational_status(host, state)['operator_intervention_required']


@pytest.mark.parametrize(('raw', 'reason'), [
    ('storage_review', 'integrity_review_required'),
    ('storage_or_admission_review', 'integrity_review_required'),
    ('uncertain_dispatch', 'uncertain_request'),
    ('clock_review', 'clock_untrusted'),
    ('local_allowance_exhausted', 'budget_constrained'),
    ('not-a-known-state', 'integrity_review_required'),
])
def test_attention_states_remain_explicit_and_unknown_states_fail_closed(raw, reason):
    host, state = lane(raw)
    value = wa_support.operational_status(host, state)
    assert value['state'] == reason and value['action'] == 'hold'
    assert value['operator_intervention_required']


def test_disabled_updates_do_not_erase_saved_cache_or_claim_readiness():
    host, state = lane('acquisition_disabled', enabled=False)
    value = wa_support.operational_status(host, state)
    assert value['fetch_status'] == 'acquisition_disabled'
    assert not value['operator_intervention_required'] and state['cache']
    host.wa_engine = None
    assert wa_support.operational_status(host, state)['state'] == 'operator_disabled'


def test_runtime_error_and_durable_hold_are_not_hidden_by_active_client():
    host, state = lane('due', active=True, hold='wa_acquisition_review')
    assert wa_support.operational_status(host, state)['operator_intervention_required']
    state['hold'] = None
    host.errors['WA'] = 'wa_acquisition_requires_review'
    assert wa_support.operational_status(host, state)['state'] == 'integrity_review_required'


def test_support_reports_operational_wait_separately_from_retry_floor_and_coverage():
    host, state = lane('awaiting_publication_or_cache_eligible')
    now = datetime(2026, 12, 6, 10, tzinfo=UTC)
    stamp = now.isoformat()
    state.update(events=[], cycles=[], pending={}, responses={})
    host.clock = lambda: now
    host._io_lock = RLock()
    host.cached_states = {'WA': state}
    host.stores = {'WA': SimpleNamespace()}
    host.refreshing = {}
    host.routine_request_allowance = lambda p, at: {'used': 7, 'remaining': 693, 'limit': 700}
    host.enabled = lambda p: True
    host.acquisition_in_progress = lambda p: False
    host.recovery_status = lambda p: wa_support.operational_status(host, state)
    activity, facts = support.routine_facts(host, ())
    activity['WA']['next_due'] = stamp  # A last-cycle retry floor, not a planned daily fetch.
    public = support.project({'WA': {'fetch_status': 'acquired', 'cache_state': 'acquired_cache',
        'automatic_updates_configured': True, 'source_prices': 6802, 'acquisition_finished_at': stamp}},
        versions={'fpa': 'v0.2.0b5'}, activity=activity, recovery=facts)
    wa = public['cache_data_quality']['WA']
    schedule = public['background_updates_recovery']['WA']
    assert wa['fetch_status'] == 'acquired' and wa['source_prices'] == 6802
    assert wa['last_successful_acquisition'] == stamp
    assert wa['coverage_complete'] is False and wa['coverage_status'] == 'unverified'
    assert not wa['requires_attention'] and not schedule['active_hold']
    assert 'daily' in schedule['explanation'] and 'no exact time' in schedule['schedule_explanation']
    assert schedule['next_due'] is None and schedule['last_recorded_due'] == stamp
    assert public['health_performance']['versions']['fpa'] == 'v0.2.0b5'


@pytest.mark.parametrize('value', ['v0.2.0b5', '0.2.0b5', '2026.12.0', '3.14.10'])
def test_versions_accept_safe_public_release_prefix(value):
    assert support.public_version(value) == value


@pytest.mark.parametrize('value', ['vnot-a-version', '<script>0.2</script>', 'v0.2\nsecret', None])
def test_version_allowlist_still_rejects_arbitrary_text(value):
    assert support.public_version(value) == 'unavailable'


def test_wa_is_in_native_diagnostic_domain_metadata_without_coverage_promise():
    assert managed_profiles.SOURCE_DOMAINS['WA'] == 'WA'
    assert 'daily' in managed_profiles.SOURCE_POLICIES['WA']
    assert 'unconfirmed' in managed_profiles.SOURCE_POLICIES['WA']


async def test_native_diagnostics_emit_the_same_wa_status_without_transport(monkeypatch):
    from custom_components.fuel_prices_atlas import diagnostics, fuelcheck_consumer

    async def loaded_status(hass, cache):
        return {'WA': {'cache_state': 'acquired_cache', 'fetch_status': 'acquired',
                       'source_prices': 6802, 'requires_review': False,
                       'acquisition_finished_at': '2026-12-06T06:55:18+00:00'}}

    monkeypatch.setattr(diagnostics, 'async_status', loaded_status)
    hass = SimpleNamespace(data={fuelcheck_consumer.DATA: object()})
    entry = SimpleNamespace(data={'kind': 'owner'}, options={})
    native = await diagnostics.async_get_config_entry_diagnostics(hass, entry)
    wa = native['domains']['WA']
    assert wa['fetch_status'] == 'acquired' and wa['source_prices'] == 6802
    assert not wa['requires_review'] and not wa['coverage_complete']
    assert native['diagnostics_provider_requests'] == 0


async def test_native_diagnostics_keep_other_evidence_when_status_changes(monkeypatch):
    from custom_components.fuel_prices_atlas import diagnostics, fuelcheck_consumer
    async def changing(*args,**kwargs):raise ValueError('status_inputs_changed')
    monkeypatch.setattr(diagnostics,'async_status',changing)
    hass=SimpleNamespace(data={fuelcheck_consumer.DATA:object()})
    entry=SimpleNamespace(data={'kind':'owner'},options={})
    native=await diagnostics.async_get_config_entry_diagnostics(hass,entry)
    assert 'Temporarily unavailable' in native['source_status_projection']
    assert native['diagnostics_provider_requests']==0 and native['credentials']=='**REDACTED**'
    async def broken(*args,**kwargs):raise ValueError('synthetic_deterministic_defect')
    monkeypatch.setattr(diagnostics,'async_status',broken)
    with pytest.raises(ValueError,match='synthetic_deterministic_defect'):
        await diagnostics.async_get_config_entry_diagnostics(hass,entry)


async def test_support_summary_reports_temporary_status_churn_without_losing_other_sections(monkeypatch):
    from custom_components.fuel_prices_atlas import fuelcheck_consumer,status_projection
    async def changing(*args,**kwargs):raise ValueError('status_inputs_changed')
    async def executor(fn,*args):return fn(*args)
    monkeypatch.setattr(status_projection,'async_status',changing)
    hass=SimpleNamespace(data={fuelcheck_consumer.DATA:object()},async_add_executor_job=executor)
    result=await support.snapshot(hass,'synthetic-user')
    assert 'Temporarily unavailable' in result['health_performance']['source_status_projection']
    assert result['provider_api_activity'] and result['troubleshooting_support']
    async def broken(*args,**kwargs):raise ValueError('synthetic_deterministic_defect')
    monkeypatch.setattr(status_projection,'async_status',broken)
    with pytest.raises(ValueError,match='synthetic_deterministic_defect'):
        await support.snapshot(hass,'synthetic-user')


async def test_native_diagnostics_distinguish_legacy_and_routine_status(monkeypatch):
    from custom_components.fuel_prices_atlas import diagnostics, local_installation, routine_policy
    installation=SimpleNamespace(options={'QLD':{}},status=lambda code:{'credentials_configured':True,
        'credentials_validated':False,'acquisition_enabled':False})
    routine=SimpleNamespace(diagnostics=lambda:{'QLD':{'enabled':True,'credentials_validated_in_process':True}})
    async def executor(fn,*args):return fn(*args)
    hass=SimpleNamespace(data={local_installation.KEY:installation,routine_policy.KEY:routine},async_add_executor_job=executor)
    entry=SimpleNamespace(data={'kind':'owner'},options={})
    native=await diagnostics.async_get_config_entry_diagnostics(hass,entry)
    qld=native['operational']['QLD']
    assert qld['acquisition_enabled'] is False and qld['acquisition_enabled_scope']=='legacy_local_installation_only'
    assert qld['routine_updates_configured'] is True and qld['routine_credentials_validated_in_process'] is True
    assert native['routine_updates']['QLD']['enabled'] is True
    assert 'finite-grant' in native['status_scopes']['independent_providers']


def test_native_wa_diagnostics_use_fresh_pending_evidence_not_old_healthy_projection():
    from custom_components.fuel_prices_atlas.routine_runtime import Host
    host, cached = lane('success')
    now = datetime(2026, 12, 6, 10, tzinfo=UTC)
    event = {'kind': 'reserve', 'operation': '11-today', 'at': now.isoformat()}
    fresh = {**cached, 'pending': {1: event}, 'events': [event], 'hold': None,
             'handoffs': set(), 'responses': {}, 'cycles': [], 'next_due': {}}
    host.hass = SimpleNamespace(data={})
    host._io_lock = RLock()
    host.clock = lambda: now
    host.stores = {'WA': SimpleNamespace(read_accounting=lambda: (fresh, [('11-today', now)]),
                                        origin={'seed': []}, ceiling=700)}
    host.cached_states = {'WA': cached}
    host.effective_ceiling = lambda p: 700
    host.recovery_status = lambda p: wa_support.operational_status(host, cached)
    host.validated = set()
    host.admission_records = []
    native = Host.diagnostics(host)['WA']
    assert native['pending_reservations'] == 1 and native['requires_review']
    assert native['recovery']['state'] == 'uncertain_request'
    assert native['acquisition_lifecycle']['stage'] == 'reservation'
    assert not cached['pending']


def test_admission_sidecar_roundtrips_actual_release_version_and_preserves_validation(monkeypatch, tmp_path):
    from custom_components.fuel_prices_atlas import admission_diagnostics as diagnostic, admission_storage
    disk = run_path(str(Path(__file__).parents[1]/'fpa_vic_station_drift/disk_fixture.py'))['DiskDirectory']

    class Directory(disk):
        def remove(self, name): (self.path/name).unlink()
        def replace(self, stage, name): (self.path/stage).replace(self.path/name)

    monkeypatch.setattr(admission_storage, 'Directory', Directory)
    manifest = json.loads((Path(diagnostic.__file__).parent/'manifest.json').read_text(encoding='utf-8'))
    current = diagnostic.Attempt(None, 'full', datetime(2026, 12, 6, tzinfo=UTC)).report
    assert current['code_build']['component_version'] == manifest['version']
    store = admission_storage.Store(tmp_path/'sidecar', admission_storage.binding('synthetic-account','synthetic-connection'), create=True)
    try:
        for version in (manifest['version'], '0.2.0b3.dev76'):
            report = deepcopy(current)
            report['code_build']['component_version'] = version
            store.save(report, datetime(2026, 12, 6, tzinfo=UTC))
            assert store.load(datetime(2026, 12, 6, tzinfo=UTC)) == [report]
        report['code_build']['component_version'] = 'v0.2.0b5\nprivate text'
        with pytest.raises(ValueError, match='admission_report_value'):
            store.save(report, datetime(2026, 12, 6, tzinfo=UTC))
    finally:
        store.close()

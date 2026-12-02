
from datetime import UTC, datetime, timedelta
from pathlib import Path
from fuelpricesau.refresh import RefreshKind, RefreshPolicy, RefreshState, decide_refresh
from fuelpricesau.providers.safpis import ACQUISITION_POLICY

def test_snapshot_provider_does_not_get_incremental_decision():
    state=RefreshState(
        provider_day=datetime(2026,10,5,tzinfo=UTC).date(),
        full_completed_for_day=True,
        last_successful_incremental=datetime(2026,10,5,0,0,tzinfo=UTC),
        last_reference_success=datetime(2026,10,5,0,0,tzinfo=UTC),
    )
    decisions=decide_refresh(
        state, now=datetime(2026,10,5,0,10,tzinfo=UTC),
        policy=RefreshPolicy(supports_incremental=False, reference_max_age=timedelta(days=1))
    )
    assert decisions[0].kind is RefreshKind.FULL
    assert all(d.kind is not RefreshKind.INCREMENTAL for d in decisions)

def test_safpis_declares_snapshot_policy_and_daily_reference_age():
    assert ACQUISITION_POLICY.supports_incremental is False
    assert ACQUISITION_POLICY.reference_max_age == timedelta(days=1)

def test_provider_modules_do_not_import_homeassistant():
    providers=Path(__file__).parents[1]/"src"/"fuelpricesau"/"providers"
    for path in providers.glob("*.py"):
        assert "homeassistant" not in path.read_text()

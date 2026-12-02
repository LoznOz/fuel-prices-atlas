
from datetime import UTC, datetime, timedelta
from fuelpricesau.models import Coordinates
from fuelpricesau.fixtures import (
    LifecycleRepository, StationLifecycle,
    parse_fuelcheck_full, parse_fuelcheck_incremental,
)

T0=datetime(2026,10,2,1,0,tzinfo=UTC)

def row(station="NSW1", price=180.0):
    return {
        "stationcode":station,"stationname":"Lifecycle Test",
        "fuelcode":"U91","fuelname":"U91","price":price,
        "lastupdated":T0,"location":Coordinates(-28.65,153.61),
    }

def full(rows, at, jurisdiction="NSW"):
    return parse_fuelcheck_full({"prices":rows},jurisdiction=jurisdiction,acquired_at=at)

def incremental(rows, at):
    return parse_fuelcheck_incremental({"prices":rows},jurisdiction="NSW",acquired_at=at)

def test_one_missing_full_refresh_marks_stale_not_retired():
    r=LifecycleRepository(retire_after_missing_full_refreshes=3)
    r.apply_station_batch(full([row()],T0))
    r.apply_station_batch(full([],T0+timedelta(hours=1)))
    rec=r.station_record("fuelcheck","NSW1")
    assert rec.lifecycle is StationLifecycle.STALE
    assert rec.missing_full_refreshes==1

def test_repeated_missing_authoritative_refresh_can_retire_under_explicit_policy():
    r=LifecycleRepository(retire_after_missing_full_refreshes=3)
    r.apply_station_batch(full([row()],T0))
    for n in range(1,4):
        r.apply_station_batch(full([],T0+timedelta(days=n)))
    rec=r.station_record("fuelcheck","NSW1")
    assert rec.lifecycle is StationLifecycle.RETIRED
    assert rec.missing_full_refreshes==3

def test_incremental_absence_never_ages_station():
    r=LifecycleRepository()
    r.apply_station_batch(full([row()],T0))
    for n in range(1,6):
        r.apply_station_batch(incremental([],T0+timedelta(minutes=n)))
    rec=r.station_record("fuelcheck","NSW1")
    assert rec.lifecycle is StationLifecycle.ACTIVE
    assert rec.missing_full_refreshes==0

def test_reappearing_station_returns_active_and_resets_missing_count():
    r=LifecycleRepository(retire_after_missing_full_refreshes=3)
    r.apply_station_batch(full([row()],T0))
    r.apply_station_batch(full([],T0+timedelta(days=1)))
    assert r.station_record("fuelcheck","NSW1").lifecycle is StationLifecycle.STALE
    r.apply_station_batch(full([row(price=179.0)],T0+timedelta(days=2)))
    rec=r.station_record("fuelcheck","NSW1")
    assert rec.lifecycle is StationLifecycle.ACTIVE
    assert rec.missing_full_refreshes==0
    assert rec.last_seen_at==T0+timedelta(days=2)

def test_other_jurisdiction_full_refresh_does_not_age_station():
    r=LifecycleRepository()
    r.apply_station_batch(full([row()],T0,"NSW"))
    r.apply_station_batch(full([],T0+timedelta(hours=1),"ACT"))
    assert r.station_record("fuelcheck","NSW1").lifecycle is StationLifecycle.ACTIVE

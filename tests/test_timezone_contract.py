
from datetime import UTC, datetime
import pytest
from fuelpricesau.timezones import (
    FPATimezoneError, display_time, same_instant, station_local_time,
    validate_iana_timezone,
)

def test_tweed_coolangatta_differ_during_nsw_dst():
    instant=datetime(2026,10,4,23,0,tzinfo=UTC)
    tweed=station_local_time(instant,"Australia/Sydney")
    coolangatta=station_local_time(instant,"Australia/Brisbane")
    assert (tweed.hour,tweed.utcoffset().total_seconds())==(10,39600)
    assert (coolangatta.hour,coolangatta.utcoffset().total_seconds())==(9,36000)
    assert same_instant(tweed,coolangatta)

def test_nsw_dst_start_skips_0200_hour():
    before=station_local_time(datetime(2026,10,3,15,59,tzinfo=UTC),"Australia/Sydney")
    after=station_local_time(datetime(2026,10,3,16,1,tzinfo=UTC),"Australia/Sydney")
    assert (before.hour,before.minute)==(1,59)
    assert (after.hour,after.minute)==(3,1)

def test_nsw_dst_end_repeats_0200_hour_with_different_offsets():
    first=station_local_time(datetime(2026,4,4,15,30,tzinfo=UTC),"Australia/Sydney")
    second=station_local_time(datetime(2026,4,4,16,30,tzinfo=UTC),"Australia/Sydney")
    assert (first.hour,first.minute)==(2,30)
    assert (second.hour,second.minute)==(2,30)
    assert first.utcoffset()!=second.utcoffset()

def test_cross_midnight_is_station_local_not_display_local():
    instant=datetime(2026,10,4,13,30,tzinfo=UTC)
    station=station_local_time(instant,"Australia/Brisbane")
    display=display_time(instant,"Australia/Sydney")
    assert (station.day,station.hour,station.minute)==(4,23,30)
    assert (display.day,display.hour,display.minute)==(5,0,30)

def test_naive_datetime_is_rejected():
    with pytest.raises(FPATimezoneError):
        station_local_time(datetime(2026,10,4,10,0),"Australia/Sydney")

def test_fixed_offset_and_invalid_names_are_not_station_timezone_contract():
    with pytest.raises(FPATimezoneError):
        validate_iana_timezone("UTC+10")
    with pytest.raises(FPATimezoneError):
        validate_iana_timezone("Australia/NotAZone")

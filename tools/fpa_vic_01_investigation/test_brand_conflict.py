"""Authored VIC brand conflict cases. No captured provider data or transport."""
from copy import deepcopy
from datetime import UTC, datetime, timedelta
import json

import pytest

from custom_components.fuel_prices_atlas import provider_snapshots as sources
from custom_components.fuel_prices_atlas import vic_beta, vic_replay, vic_validation_evidence

NOW = datetime(2026, 11, 26, tzinfo=UTC)


def documents(count=8, conflicts=0, *, coherent_rebrand=False, duplicate=False):
    stations = [
        dict(id=f"SYNTHETIC-{index}", name=f"Authored station {index}",
             brandId="BRAND-A", address="Authored address",
             location=dict(latitude=-37.814, longitude=144.963),
             updatedAt="2026-11-20T00:00:00Z")
        for index in range(count)
    ]
    prices = []
    for index, station in enumerate(stations):
        embedded = {key: value for key, value in station.items() if key != "updatedAt"}
        if index < conflicts:
            embedded["brandId"] = "BRAND-B"
            if coherent_rebrand:
                station["brandId"] = "BRAND-B"
        prices.append(dict(fuelStation=embedded, updatedAt="2026-11-23T00:00:00Z",
                           fuelPrices=[dict(fuelType="U91", price=159.9, isAvailable=True,
                                            updatedAt="2026-11-23T00:00:00Z")]))
    if duplicate:
        stations.append(deepcopy(stations[0]))
    values = dict(
        brands=dict(brands=[dict(id=brand, name=f"Authored {brand}", type="independent")
                            for brand in ("BRAND-A", "BRAND-B")]),
        types=dict(fuelTypes=[dict(id="U91", name="Unleaded 91")]),
        stations=dict(fuelStations=stations),
        prices=dict(fuelPriceDetails=prices),
    )
    result = []
    for operation, value in values.items():
        raw = json.dumps(value).encode()
        result.append(sources.Document(raw, sources.Envelope(
            "VIC", operation, sources.sha(raw), NOW, NOW, "trusted_transport")))
    return tuple(result)


def test_seven_of_7344_reconciled_observations_are_admitted():
    snapshot = vic_beta.admit(documents(7344, 7))
    assert len(snapshot.rows) == 7344
    assert snapshot.rows[0].station.brand == "Authored BRAND-B"


def test_rejected_advance_preserves_original_cache():
    original = documents()
    cache = vic_beta.CacheState(original, ())
    price = original[-1]
    value = json.loads(price.body)
    value["fuelPriceDetails"][0]["fuelPrices"][0]["price"] = -1
    raw = json.dumps(value).encode()
    failed = sources.Document(raw, sources.Envelope("VIC", "prices", sources.sha(raw), NOW, NOW, "trusted_transport"))
    with pytest.raises(vic_beta.ValidationError):
        vic_beta.advance(cache, failed)
    assert cache.accepted is original and cache.pending == ()


def test_coherent_rebrand_preserves_expiry():
    snapshot = vic_beta.admit(documents(conflicts=1, coherent_rebrand=True))
    assert len(snapshot.rows) == 8
    assert vic_beta.status(snapshot, NOW + timedelta(hours=31))["acquisition_freshness"] == "expired_acquisition"


def test_duplicate_station_identity_remains_fatal():
    with pytest.raises(vic_beta.ValidationError) as caught:
        vic_beta.admit(documents(duplicate=True))
    assert "duplicate_identifier" in caught.value.detail["issue_counts"]


def test_bound_existing_replay_accepts_metadata_conflict():
    cycle = dict(operation="prices", cache=None, requests=[37], processing_diagnostic=dict(
        lifecycle_outcome="validation_rejected", reason_code="vic_snapshot_malformed",
        validation_stage="candidate_validation", original_retained=True,
        retention_verification="persistent_readback_sha256",
        issue_counts={"station_brand_identity_conflict": 7}))
    assert vic_replay.eligible(cycle) is True
    cycle["processing_diagnostic"]["issue_counts"] = {"unmatched_or_rejected_station": 7}
    assert vic_replay.eligible(cycle) is True


def test_identical_rejections_hold_with_one_recovery_attempt_remaining():
    from custom_components.fuel_prices_atlas import recovery_policy as recovery

    policy = recovery.Policy(
        source="VIC", members=("VIC",), aliases=(),
        operations=(recovery.Operation("prices", "prices", None, 60, "synthetic declared floor"),),
        price_operation="prices", references=(), normal_seconds=3600,
        global_spacing_seconds=60, global_spacing_evidence="synthetic declared spacing")
    attempts = tuple(recovery.Attempt(
        operation="prices", at=NOW + timedelta(minutes=index),
        outcome=recovery.Outcome.VALIDATION, purpose=recovery.Purpose.RECOVERY,
        http_status=200, body_fingerprint="1" * 64, validation_code="vic_snapshot_malformed")
        for index in range(2))
    facts = recovery.Facts(
        domains=(recovery.Domain("VIC", recovery.Health.EXPIRED),),
        attempts=attempts, budget=recovery.Budget(54))
    result = recovery.evaluate(policy, facts, NOW + timedelta(hours=2))
    assert result.state == "repeated_validation_failure"
    assert result.action == "hold" and result.operation is None
    assert result.attempts_remaining == 1

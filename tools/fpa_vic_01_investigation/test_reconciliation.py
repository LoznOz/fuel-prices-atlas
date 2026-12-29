"""Synthetic reconciliation, persistence, replay and stable identity boundaries."""
from dataclasses import asdict
from datetime import timedelta
import json
from types import SimpleNamespace
import pytest

from custom_components.fuel_prices_atlas import (
    provider_snapshots as sources, vic_beta, vic_metadata, routine_storage,
    fuelcheck_storage, provider_compliance, vic_replay,
)
from test_brand_conflict import documents, NOW


def changed(document, edit, at=NOW):
    value = json.loads(document.body)
    edit(value)
    raw = json.dumps(value).encode()
    return sources.Document(raw, sources.Envelope(
        "VIC", document.envelope.operation, sources.sha(raw), at, at, "trusted_transport"))


def rename(value, *, name="Authored replacement", brand="BRAND-B", stamp="2026-11-24T00:00:00Z"):
    row = value["fuelPriceDetails"][0]
    row["fuelStation"].update(name=name, brandId=brand)
    row["updatedAt"] = stamp


def old_cache():
    return vic_beta.CacheState(documents(), ())


def updated():
    old = old_cache()
    return old, vic_beta.advance(old, changed(old.accepted[-1], rename),
                                detected_at=NOW + timedelta(minutes=1))


def test_material_change_detection_and_stable_consumer_identity():
    old, new = updated()
    before = vic_beta.admit(old.accepted).rows[0]
    after = vic_beta.admit(new.accepted, metadata=new.metadata, identity_namespace=new.identity_namespace).rows[0]
    assert (after.station_code, after.station_fingerprint) == (before.station_code, before.station_fingerprint)
    assert after.station_name == "Authored replacement"
    record, = new.metadata
    assert record.previous_name == "Authored station 0"
    assert record.current_brand_id == "BRAND-B" and record.awareness
    assert record.detected_at == (NOW + timedelta(minutes=1)).isoformat()
    assert vic_metadata.restore([asdict(record)]) == new.metadata


def test_stale_metadata_is_quarantined_without_reverting_watermark():
    old, current = updated()
    replayed = vic_beta.advance(current, old.accepted[-1], detected_at=NOW + timedelta(minutes=2))
    detail = {}
    snapshot = vic_beta.admit(replayed.accepted, metadata=replayed.metadata, evidence=detail)
    assert len(snapshot.rows) == 7
    assert detail["all_issue_counts"]["station_metadata_regression"] == 1
    assert replayed.metadata == current.metadata
    restored = vic_metadata.restore([asdict(record) for record in replayed.metadata])
    assert len(vic_beta.admit(replayed.accepted, metadata=restored).rows) == 7


@pytest.mark.parametrize("name", ["  AUTHORED   station 0 ", "\uff21\uff55\uff54\uff48\uff4f\uff52\uff45\uff44 station 0"])
def test_initial_discovery_and_formatting_do_not_create_awareness(name):
    old = old_cache()
    initial = None
    for doc in old.accepted:
        initial = vic_beta.advance(initial, doc)
    assert initial.metadata == ()
    result = vic_beta.advance(old, changed(old.accepted[-1], lambda value: rename(value, name=name, brand="BRAND-A")))
    assert result.metadata == ()


@pytest.mark.parametrize("damage", ["address", "coordinates", "equal_time", "unknown_brand"])
def test_unresolved_metadata_is_observation_quarantine(damage):
    old = old_cache()
    def modify(value):
        rename(value)
        row = value["fuelPriceDetails"][0]
        if damage == "address":
            row["fuelStation"]["address"] = "Another address"
        elif damage == "coordinates":
            row["fuelStation"]["location"]["latitude"] = -38.0
        elif damage == "equal_time":
            row["updatedAt"] = "2026-11-20T00:00:00Z"
        else:
            row["fuelStation"]["brandId"] = "UNKNOWN"
    current = vic_beta.advance(old, changed(old.accepted[-1], modify))
    snapshot = vic_beta.admit(current.accepted, metadata=current.metadata)
    assert len(snapshot.rows) == 7
    assert not any(row.station_code == "SYNTHETIC-0" for row in snapshot.rows)


def test_reference_refresh_preserves_namespace_and_detection():
    _, current = updated()
    before = vic_beta.admit(current.accepted, metadata=current.metadata, identity_namespace=current.identity_namespace)
    def catalogue(value):
        value["fuelStations"][0].update(name="Authored replacement", brandId="BRAND-B",
                                       updatedAt="2026-11-25T00:00:00Z")
    refreshed = current
    for doc in current.accepted[:3]:
        refreshed = vic_beta.advance(refreshed, changed(doc, catalogue) if doc.envelope.operation == "stations" else doc)
    refreshed = vic_beta.advance(refreshed, current.accepted[-1], detected_at=NOW + timedelta(hours=2))
    after = vic_beta.admit(refreshed.accepted, metadata=refreshed.metadata, identity_namespace=refreshed.identity_namespace)
    assert before.rows[0].station_fingerprint == after.rows[0].station_fingerprint
    assert refreshed.metadata[0].detected_at == current.metadata[0].detected_at


@pytest.mark.parametrize(("field","bad"), [("body_sha256","invalid"),("latitude",True),("longitude","NaN")])
def test_metadata_record_rejects_corruption_and_duplicates(field, bad):
    _, current = updated()
    payload = asdict(current.metadata[0])
    with pytest.raises(ValueError, match="duplicate"):
        vic_metadata.restore([payload, payload])
    payload[field] = bad
    with pytest.raises(ValueError):
        vic_metadata.restore([payload])


@pytest.fixture
def store(tmp_path, monkeypatch):
    from tools.fpa_vic_station_drift.disk_fixture import DiskDirectory
    monkeypatch.setattr(routine_storage, "PrivateDirectory", DiskDirectory)
    monkeypatch.setattr(fuelcheck_storage, "PrivateDirectory", DiskDirectory)
    entry = SimpleNamespace(data=dict(account_id="local-"+"c"*32, connection_id="d"*32))
    controls = provider_compliance.acknowledged_review(
        provider_compliance.binding("VIC"), entry, "a"*32, now=NOW)["controls"]
    value = routine_storage.Store(tmp_path / "VIC", "VIC", entry.data["account_id"], entry.data["connection_id"],
                                  64, create=True, compliance_controls=controls)
    try:
        yield value
    finally:
        value.close()


def test_cache_metadata_is_committed_with_generation_and_restored(store):
    _, current = updated()
    request = store.reserve("prices", NOW, timedelta(minutes=1))
    store.handoff(request, NOW)
    store.response(request, 200, NOW)
    store.complete([request], "prices", "success", NOW, NOW + timedelta(days=1), value=current)
    events = store.state()["events"]
    loaded = store.load_cache()
    assert loaded.metadata == current.metadata and loaded.identity_namespace == current.identity_namespace
    store.close()
    restored = routine_storage.Store(store.path, "VIC", store.origin["account"], store.origin["connection"],
                                    64, compliance_controls=store.compliance_controls)
    assert restored.load_cache().metadata == current.metadata
    assert restored.state()["events"] == events and len(restored.charges()) == 1
    restored.close()


def test_fresh_vic_lifecycle_uses_shared_private_directory(tmp_path,monkeypatch):
    from custom_components.fuel_prices_atlas import vic_lifecycle
    from tools.fpa_vic_station_drift.disk_fixture import DiskDirectory
    monkeypatch.setattr(fuelcheck_storage,'PrivateDirectory',DiskDirectory)
    store=SimpleNamespace(path=tmp_path/'VIC',origin={'provider':'VIC','connection':'synthetic'},
                          _vic_flat_lifecycle=True)
    document=documents()[-1]
    vic_lifecycle.append(store,1,'download_completed',NOW,
                         {'byte_count':len(document.body),'envelope':document.envelope.public()})
    vic_lifecycle.append(store,1,'body_persisted',NOW,{})
    phases=vic_lifecycle.read(store,1)
    assert phases['download_completed']['envelope']==document.envelope.public()
    assert 'body_persisted' in phases
    directory=tmp_path/'VIC-lifecycle'
    assert (directory/'r-000000001-download-completed.json').is_file()
    assert not (directory/'r-000000001').exists()
    assert vic_lifecycle.read(store,2)=={}


def test_fresh_vic_receipt_retirement_resumes_after_partial_removal(tmp_path,monkeypatch):
    from custom_components.fuel_prices_atlas import vic_lifecycle
    from tools.fpa_vic_station_drift.disk_fixture import DiskDirectory
    monkeypatch.setattr(fuelcheck_storage,'PrivateDirectory',DiskDirectory)
    monkeypatch.setattr(routine_storage,'PrivateDirectory',DiskDirectory)
    store=object.__new__(routine_storage.Store)
    store.path=tmp_path/'VIC';store.origin={'provider':'VIC','connection':'synthetic'}
    store._vic_flat_lifecycle=True
    document=documents()[-1]
    vic_lifecycle.append(store,1,'download_completed',NOW,
                         {'byte_count':len(document.body),'envelope':document.envelope.public()})
    vic_lifecycle.append(store,1,'body_persisted',NOW,{})
    state={'retirement':{'scope':'vic_fresh_v1','queue':[],'protected':[],
                         'uncertain':False,'receipts':[1]}}
    monkeypatch.setattr(routine_storage,'os',SimpleNamespace(name='posix'))
    removed=[]
    def interrupted(io,name):
        path=io.path/name
        if path.exists():
            path.unlink();removed.append(name)
            if len(removed)==1:raise OSError('interrupted receipt retirement')
    monkeypatch.setattr(store,'_unlink_private_artifact',interrupted)
    with pytest.raises(OSError,match='interrupted receipt retirement'):
        store._retire_vic_receipt(state)
    assert state['retirement']['receipts']==[1]
    monkeypatch.setattr(store,'_unlink_private_artifact',lambda io,name:(io.path/name).unlink(missing_ok=True))
    after,changed=store._retire_vic_receipt(state)
    assert changed and after['retirement']['receipts']==[]
    assert vic_lifecycle.read(store,1)=={}


def test_vic_failed_receipt_proof_requires_bound_evidence(tmp_path,monkeypatch):
    from custom_components.fuel_prices_atlas import vic_lifecycle
    from tools.fpa_vic_station_drift.disk_fixture import DiskDirectory
    monkeypatch.setattr(fuelcheck_storage,'PrivateDirectory',DiskDirectory)
    store=SimpleNamespace(path=tmp_path/'VIC',origin={'provider':'VIC','connection':'synthetic'},
                          _vic_flat_lifecycle=True)
    document=documents()[-1];envelope=document.envelope.public()
    cycle={'requests':[1],'processing_diagnostic':{'original_retained':True,
           'retention_verification':'persistent_readback_sha256','response_envelope':envelope}}
    assert not vic_lifecycle.retirement_failure_proven(store,cycle)
    vic_lifecycle.append(store,1,'download_completed',NOW,
                         {'byte_count':len(document.body),'envelope':envelope})
    vic_lifecycle.append(store,1,'body_persisted',NOW,{})
    assert vic_lifecycle.retirement_failure_proven(store,cycle)
    assert not vic_lifecycle.retirement_failure_proven(store,{**cycle,'requests':[1,2]})
    vic_lifecycle.append(store,2,'failure_observed',NOW,{'failed_stage':'preflight',
                          'failure_code':'preflight_failed','exception_type':'other'})
    assert vic_lifecycle.retirement_failure_proven(store,{'requests':[2]})
    monkeypatch.setattr(vic_lifecycle,'read',lambda *args:(_ for _ in ()).throw(RecursionError()))
    assert not vic_lifecycle.retirement_failure_proven(store,cycle)


def failed_metadata_cycle(store):
    from custom_components.fuel_prices_atlas import vic_lifecycle, vic_validation_evidence
    old = old_cache()
    request = store.reserve("prices", NOW, timedelta(minutes=1))
    store.handoff(request, NOW)
    store.response(request, 200, NOW)
    store.complete([request], "prices", "success", NOW, NOW + timedelta(days=1), value=old)
    at = NOW + timedelta(minutes=1)
    price = changed(old.accepted[-1], rename, at)
    request = store.reserve("prices", at, timedelta(minutes=1))
    store.handoff(request, at)
    store.response(request, 200, at)
    store.io.write_once("body-"+price.envelope.body_sha256+".bin", price.body)
    context = vic_validation_evidence.source_context((*old.accepted[:3], price))
    diagnostic = dict(context, operation="prices", lifecycle_outcome="validation_rejected",
                      reason_code="vic_snapshot_malformed", validation_stage="candidate_validation",
                      original_retained=True, retention_verification="persistent_readback_sha256",
                      issue_counts={"station_brand_identity_conflict":1}, response_envelope=price.envelope.public(),
                      accepted_records=7, rejected_records=1, total_records=8)
    for phase, values in (
        ("download_completed", dict(byte_count=len(price.body), envelope=price.envelope.public())),
        ("body_persisted", {}),
        ("validation_completed", dict(reason_code="vic_snapshot_malformed", accepted_records=7, rejected_records=1)),
    ):
        vic_lifecycle.append(store, request, phase, at, values)
    store.complete([request], "prices", "processing_or_transport_failure", at, at + timedelta(hours=1),
                   processing_diagnostic=diagnostic)
    return store.state(), at


@pytest.mark.parametrize("expired", [False, True])
def test_bound_local_replay_preserves_accounting_expiry_and_restart(store, expired):
    state, at = failed_metadata_cycle(store)
    events, charges = state["events"], store.charges()
    now = at + timedelta(hours=31) if expired else at + timedelta(minutes=1)
    assert vic_replay.reconcile(store, state, now)
    loaded = store.load_cache()
    assert store.state()["events"] == events and store.charges() == charges
    if expired:
        assert store.expired_validation["validated_observations"] == 8
        assert store.expired_validation["original_expiry"] == (at + vic_beta.EXPIRE).isoformat()
        assert loaded.accepted[-1].envelope.finished == NOW
    else:
        assert len(loaded.metadata) == 1 and loaded.metadata[0].awareness
        assert loaded.accepted[-1].envelope.finished == at
    assert vic_replay.reconcile(store, store.state(), now) is False
    assert store.load_cache() == loaded


def test_replay_write_failure_preserves_prior_generation_and_can_retry(store, monkeypatch):
    from tools.fpa_vic_station_drift.disk_fixture import DiskDirectory
    state, at = failed_metadata_cycle(store)
    events = state["events"]
    write = DiskDirectory.write_once
    def fail_receipt(directory, name, raw):
        if name.startswith("cache-"):
            raise OSError("synthetic interrupted receipt")
        return write(directory, name, raw)
    with monkeypatch.context() as patch:
        patch.setattr(DiskDirectory, "write_once", fail_receipt)
        with pytest.raises(OSError):
            vic_replay.reconcile(store, state, at + timedelta(minutes=1))
    assert store.state()["events"] == events
    assert store.load_cache().accepted[-1].envelope.finished == NOW
    assert vic_replay.reconcile(store, store.state(), at + timedelta(minutes=2))


def test_overlapping_replay_has_one_immutable_receipt(store):
    from concurrent.futures import ThreadPoolExecutor
    state, at = failed_metadata_cycle(store)
    now = at + timedelta(minutes=1)
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: vic_replay.reconcile(store, state, now), range(2)))
    assert sorted(results) == [False, True]
    assert len(store.charges()) == 2


def test_changed_provider_identity_location_is_quarantined_across_restart():
    old = old_cache()
    staged = old
    def move_catalogue(value):
        value["fuelStations"][0]["location"]["latitude"] = -38.0
        value["fuelStations"][0]["updatedAt"] = "2026-11-25T00:00:00Z"
    for doc in old.accepted[:3]:
        staged = vic_beta.advance(staged, changed(doc, move_catalogue) if doc.envelope.operation == "stations" else doc)
    def move_price(value):
        value["fuelPriceDetails"][0]["fuelStation"]["location"]["latitude"] = -38.0
        value["fuelPriceDetails"][0]["updatedAt"] = "2026-11-25T00:00:00Z"
    current = vic_beta.advance(staged, changed(old.accepted[-1], move_price))
    detail = {}
    snapshot = vic_beta.admit(current.accepted, metadata=current.metadata, evidence=detail)
    assert len(snapshot.rows) == 7
    assert detail["all_issue_counts"]["station_identity_continuity_conflict"] == 1
    marker, = current.metadata
    assert marker.awareness is False and marker.latitude == "-37.814"
    assert len(vic_beta.admit(current.accepted, metadata=vic_metadata.restore([asdict(marker)])).rows) == 7


def test_metadata_change_is_recorded_even_when_fuel_is_unavailable():
    old = old_cache()
    def unavailable(value):
        rename(value)
        value["fuelPriceDetails"][0]["fuelPrices"][0].update(price=None, isAvailable=False)
    evidence = {}
    current = vic_beta.advance(old, changed(old.accepted[-1], unavailable), evidence=evidence)
    record, = current.metadata
    assert record.awareness and record.current_name == "Authored replacement"
    assert evidence["eligible_observations"] == 7
    assert set(evidence["all_issue_counts"]) == {"missing_or_null_numeric_quantity","not_reported_available"}


@pytest.mark.parametrize("known_acquisition", [False, True])
def test_recognised_brand_label_change_and_older_catalogue_reversal(known_acquisition):
    old = old_cache()
    at = NOW + timedelta(minutes=1)
    def label(value):
        value["brands"][0]["name"] = "Authored renamed brand"
    staged = vic_beta.advance(old, changed(old.accepted[0], label, at))
    for doc in old.accepted[1:3]:
        staged = vic_beta.advance(staged, doc)
    price = changed(old.accepted[-1], lambda _: None, at + timedelta(minutes=1))
    current = vic_beta.advance(staged, price)
    assert len(current.metadata) == 8 and all(record.awareness for record in current.metadata)
    staged = current
    for doc in old.accepted[:3]:
        if doc.envelope.operation == "brands" and not known_acquisition:
            doc = sources.Document(doc.body, sources.Envelope("VIC", "brands", sources.sha(doc.body)))
        staged = vic_beta.advance(staged, doc)
    with pytest.raises(vic_beta.ValidationError) as caught:
        vic_beta.advance(staged, price)
    assert caught.value.detail["issue_counts"]["station_metadata_regression"] == 8
    assert "updatedAt" in caught.value.detail["field_names"]


@pytest.mark.parametrize("legacy", [False, True, "metadata-v1"])
def test_replay_count_is_policy_aware_without_rewriting_history(store, legacy):
    state, at = failed_metadata_cycle(store)
    assert vic_replay.reconcile(store, state, at + timedelta(minutes=1))
    folder = store.path.parent / "VIC-replay"
    path, = folder.glob("cache-*.json")
    receipt = json.loads(path.read_bytes())
    receipt["published_observations"] = 7
    if legacy == "metadata-v1":
        receipt["cache"]["metadata_policy"]="VIC.mutable_metadata.v1"
    elif legacy:
        for key in ("metadata_policy","station_metadata","identity_namespace"):
            receipt["cache"].pop(key, None)
    path.write_text(json.dumps(receipt), encoding="utf-8")
    if legacy:
        assert len(store.load_cache().accepted) == 4
        assert json.loads(path.read_bytes())["published_observations"] == 7
    else:
        with pytest.raises(fuelcheck_storage.StorageError, match="vic_local_replay_integrity"):
            store.load_cache()
    assert len(store.charges()) == 2


@pytest.mark.parametrize("transition", ["unload","reload","options","replacement"])
async def test_metadata_publication_stops_for_retired_owner_or_generation(monkeypatch, transition):
    import asyncio
    from custom_components.fuel_prices_atlas import routine_runtime
    host = object.__new__(routine_runtime.Host)
    store = object()
    host.stores = {"VIC":store}
    host.owner = object()
    host.generations = {"VIC":0}
    host.cached_states = {"VIC":dict(pending={},cycles=[])}
    host.validated = set()
    host.errors = {}
    host.vic_publication_pending = True
    host.vic_publication_failures = 0
    active = [True]
    host.enabled = lambda _: active[0]
    host.hass = SimpleNamespace()
    entered, release = asyncio.Event(), asyncio.Event()
    async def io(*args):
        entered.set()
        await release.wait()
    host.vic_io = io
    calls = []
    async def setup(*args, **kwargs):
        calls.append(args)
    monkeypatch.setattr(routine_runtime.family, "setup", setup)
    task = asyncio.create_task(host.publish_vic(store, generation=0))
    await entered.wait()
    if transition == "unload":
        host.owner = None
    elif transition == "reload":
        host.generations["VIC"] = 1
    elif transition == "options":
        active[0] = False
    else:
        host.stores["VIC"] = object()
    release.set()
    await task
    assert not calls and not host.validated and host.vic_publication_failures == 0


async def test_cancelled_metadata_worker_is_drained_before_owner_can_finish():
    import asyncio
    from threading import Event
    from custom_components.fuel_prices_atlas.routine_runtime import Host
    old = old_cache()
    price = changed(old.accepted[-1], rename)
    entered, release, completed = Event(), Event(), Event()
    def work():
        entered.set()
        assert release.wait(timeout=10)
        value = vic_beta.advance(old, price)
        assert value.metadata
        completed.set()
    async def io(function, *args):
        return await asyncio.to_thread(function, *args)
    task = asyncio.create_task(Host.drained_io(SimpleNamespace(io=io), work))
    await asyncio.to_thread(entered.wait)
    task.cancel()
    await asyncio.sleep(0)
    assert not task.done()
    release.set()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert completed.is_set() and old.metadata == ()


def recovery_budget_case():
    from custom_components.fuel_prices_atlas import recovery_policy as policy
    rule = policy.Policy(
        source="VIC", members=("VIC",), aliases=(),
        operations=(policy.Operation("prices","prices",None,60,"synthetic floor"),),
        price_operation="prices", references=(), normal_seconds=3600,
        global_spacing_seconds=60, global_spacing_evidence="synthetic spacing")
    attempts = tuple(policy.Attempt(
        operation="prices", at=NOW+timedelta(minutes=index),
        outcome=policy.Outcome.VALIDATION, purpose=policy.Purpose.RECOVERY,
        http_status=200, body_fingerprint="1"*64, validation_code="vic_snapshot_malformed")
        for index in range(2))
    return policy, rule, attempts


def test_expired_metadata_replay_preserves_attempt_budget_across_restart_and_failure():
    policy, rule, attempts = recovery_budget_case()
    now = NOW+timedelta(hours=31)
    def facts(values):
        return policy.Facts(
            domains=(policy.Domain("VIC",policy.Health.EXPIRED),),
            attempts=values, budget=policy.Budget(54),
            expired_validation_through=attempts[-1].at,preserve_recovery_budget=True)
    before = policy.evaluate(rule,facts(attempts),now)
    restarted = policy.evaluate(rule,facts(attempts),now+timedelta(minutes=1))
    assert before.action == restarted.action == "ready"
    assert before.attempts_used == restarted.attempts_used == 2
    assert before.attempts_remaining == restarted.attempts_remaining == 1
    failed = policy.Attempt("prices",now,policy.Outcome.VALIDATION,policy.Purpose.RECOVERY,
                            http_status=200,body_fingerprint="2"*64,validation_code="vic_snapshot_empty")
    after = policy.evaluate(rule,facts((*attempts,failed)),now+timedelta(minutes=1))
    assert after.state == "retry_limit_reached" and after.attempts_remaining == 0


def test_runtime_wires_expired_brand_receipt_to_preserved_budget():
    from custom_components.fuel_prices_atlas import recovery_runtime
    from custom_components.fuel_prices_atlas.routine_policy import defaults
    policy, _, attempts = recovery_budget_case()
    now = NOW+timedelta(hours=31)
    receipt = dict(request_id=37,verified_at=now.isoformat(),resolved_through=attempts[-1].at.isoformat())
    store = SimpleNamespace(expired_validation=receipt,local_replay=None)
    options = {**defaults("VIC"),"enabled":True}
    host = SimpleNamespace(
        options=lambda _: options, clients={},stores={"VIC":store},
        snapshots={"VIC":vic_beta.admit(documents())},enabled=lambda *args,**kwargs:True,errors={})
    diagnostic = dict(lifecycle_outcome="validation_rejected",reason_code="vic_snapshot_malformed",
                      validation_stage="candidate_validation",original_retained=True,
                      retention_verification="persistent_readback_sha256",
                      issue_counts={"station_brand_identity_conflict":7})
    cycle = dict(operation="prices",requests=[37],cache=None,at=attempts[-1].at.isoformat(),
                 outcome="processing_or_transport_failure",next_due=(NOW+timedelta(hours=1)).isoformat(),
                 processing_diagnostic=diagnostic)
    state = dict(cycles=[cycle],events=[dict(kind="finish")],pending={},hold=None)
    history = dict(attempts=attempts,refs=("brands","types","stations"),legacy=None,server=None)
    result = recovery_runtime.decision(
        host,"VIC",state,[("prices",a.at) for a in attempts],64,now,history=history)
    assert result.action == "ready" and result.attempts_used == 2 and result.attempts_remaining == 1

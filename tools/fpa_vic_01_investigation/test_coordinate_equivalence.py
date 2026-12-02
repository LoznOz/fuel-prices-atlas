"""Synthetic VIC enforcement, persistence and bounded representation changes."""
from dataclasses import fields, replace
from datetime import timedelta
from decimal import Decimal
import math
import pytest

from custom_components.fuel_prices_atlas import vic_beta, vic_metadata
from custom_components.fuel_prices_atlas.core_bridge import core_module
from test_brand_conflict import documents, NOW
from test_reconciliation import changed, rename, store


def shifted(value):
    row = value['fuelPriceDetails'][0]
    row['fuelStation']['location']['latitude'] = math.nextafter(-37.814, -90)
    rename(value)


def test_receipt_versions_raw_operands_and_canonical_binding():
    old = vic_beta.CacheState(documents(), ())
    new = vic_beta.advance(old, changed(old.accepted[-1], shifted))
    snapshot = vic_beta.admit(new.accepted, metadata=new.metadata)
    row = snapshot.rows[0]
    assert row.station_fingerprint == vic_beta.admit(old.accepted).rows[0].station_fingerprint
    receipt = row.original.provenance.admission_receipt
    assert len(snapshot.rows) == 8 and receipt.version == 2
    assert receipt.catalogue_coordinates != receipt.price_coordinates
    receipt.validate_station(row.station, row.original.provenance)
    # Canonical station must still be the exact selected catalogue projection.
    point=replace(row.station.location, latitude=math.nextafter(row.station.location.latitude,-90))
    with pytest.raises(ValueError):receipt.validate_station(replace(row.station,location=point),row.original.provenance)
    codec = core_module('exact_repository_store')
    assert codec._read_admission(codec._admission(receipt)) == receipt
    admission = core_module('exact_admission')
    values = {f.name: getattr(receipt, f.name) for f in fields(receipt) if f.name != 'receipt_sha256'}
    values.update(version=1, geography_policy=admission.LEGACY_GEOGRAPHY_POLICY)
    with pytest.raises(ValueError):
        admission.ProviderAdmissionReceipt.issue(**values)
    values['price_coordinates'] = values['catalogue_coordinates']
    legacy = admission.ProviderAdmissionReceipt.issue(**values)
    assert codec._read_admission(codec._admission(legacy)) == legacy
    values.update(version=2, geography_policy=admission.LEGACY_GEOGRAPHY_POLICY)
    with pytest.raises(ValueError):
        admission.ProviderAdmissionReceipt.issue(**values)


def test_coordinate_neighbours_restart_cache_and_immutable_accounting(store):
    old = vic_beta.CacheState(documents(), ())
    new = vic_beta.advance(old, changed(old.accepted[-1], shifted))
    request = store.reserve('prices', NOW, timedelta(minutes=1))
    store.handoff(request,NOW)
    store.response(request,200,NOW)
    store.complete([request],'prices','success',NOW,NOW+timedelta(days=1),value=new)
    restored = store.load_cache()
    result = vic_beta.admit(restored.accepted, metadata=restored.metadata,
                            identity_namespace=restored.identity_namespace)
    assert len(result.rows) == 8
    assert restored.metadata == new.metadata
    assert len(store.charges()) == 1
    assert result.rows[0].price == Decimal('1.599')


def test_catalogue_coordinate_anchor_prevents_successive_neighbour_creep():
    old = vic_beta.CacheState(documents(), ())
    original = -37.814
    def move(doc, latitude):
        def edit(value):
            rows = value.get('fuelStations', value.get('fuelPriceDetails'))
            row = rows[0]
            target = row.get('fuelStation', row)
            target['location']['latitude'] = latitude
        return changed(doc, edit)
    def refresh(prior, latitude):
        result = prior
        for doc in prior.accepted:
            result = vic_beta.advance(result, move(doc, latitude) if doc.envelope.operation in ('stations','prices') else doc)
        return result
    one = math.nextafter(original, -90)
    accepted = refresh(old, one)
    assert len(vic_beta.admit(accepted.accepted, metadata=accepted.metadata).rows) == 8
    assert accepted.metadata[0].latitude == str(original)
    # Restart retains the anchor, including after a later material rename.
    restored = vic_beta.CacheState(accepted.accepted, (), vic_metadata.restore(
        [__import__('dataclasses').asdict(r) for r in accepted.metadata]), accepted.identity_namespace)
    renamed = vic_beta.advance(restored, changed(restored.accepted[-1], lambda v: rename(v, brand='BRAND-A')))
    assert renamed.metadata[0].latitude == str(original)
    rejected = refresh(renamed, math.nextafter(one, -90))
    evidence = {}
    result = vic_beta.admit(rejected.accepted, metadata=rejected.metadata, evidence=evidence)
    assert len(result.rows) == 7
    assert evidence['all_issue_counts']['station_identity_continuity_conflict'] == 1


def test_expiry_and_genuine_location_difference_still_exclude():
    old = vic_beta.CacheState(documents(), ())
    result = vic_beta.advance(old, changed(old.accepted[-1], shifted))
    snap = vic_beta.admit(result.accepted, metadata=result.metadata)
    assert vic_beta.status(snap, NOW + timedelta(hours=31))['acquisition_freshness'] == 'expired_acquisition'
    def real_move(value):
        value['fuelPriceDetails'][0]['fuelStation']['location']['latitude'] = -37.815
    evidence = {}
    reduced = vic_beta.admit((*old.accepted[:-1], changed(old.accepted[-1], real_move)), evidence=evidence)
    assert len(reduced.rows) == 7 and evidence['all_issue_counts']['coordinate_discrepancy'] == 1


@pytest.mark.parametrize('expired',[False,True])
def test_coordinate_metadata_replay_is_idempotent_and_keeps_expiry_and_charges(store,monkeypatch,expired):
    import test_reconciliation as fixtures
    from custom_components.fuel_prices_atlas import vic_replay
    original=fixtures.rename
    def both(value):
        original(value)
        value['fuelPriceDetails'][0]['fuelStation']['location']['latitude']=math.nextafter(-37.814,-90)
    monkeypatch.setattr(fixtures,'rename',both)
    state,at=fixtures.failed_metadata_cycle(store)
    events=state['events'];charges=store.charges()
    now=at+timedelta(hours=31) if expired else at+timedelta(minutes=1)
    assert vic_replay.reconcile(store,state,now)
    assert store.state()['events']==events and store.charges()==charges
    loaded=store.load_cache()
    if expired:
        assert store.expired_validation['validated_observations']==8
        assert store.local_replay is None
    else:
        loaded=store.load_cache()
        snap=vic_beta.admit(loaded.accepted,metadata=loaded.metadata,identity_namespace=loaded.identity_namespace)
        assert len(snap.rows)==8
        assert vic_beta.status(snap,at+timedelta(hours=31))['acquisition_freshness']=='expired_acquisition'
    assert not vic_replay.reconcile(store,state,now)
    assert store.charges()==charges

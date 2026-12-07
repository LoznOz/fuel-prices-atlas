"""Restore optimisations retain original evidence and fresh later validation."""
from datetime import UTC,datetime,timedelta
from pathlib import Path
from runpy import run_path

import pytest

from custom_components.fuel_prices_atlas import admission_storage,admission_diagnostics,routine_storage
from custom_components.fuel_prices_atlas import nt_snapshots as nt,provider_snapshots as sources
from tools.fpa_dev72.test_myfuel_nt import reference,price_rows,wire

NOW=datetime(2026,12,6,tzinfo=UTC)


@pytest.fixture
def sidecar(tmp_path,monkeypatch):
    disk=run_path(str(Path(__file__).parents[1]/'fpa_vic_station_drift/disk_fixture.py'))['DiskDirectory']
    class Directory(disk):
        reads=[]
        def read(self,name):
            if name.startswith('attempt-'):self.reads.append(name)
            return super().read(name)
        def remove(self,name):(self.path/name).unlink()
    monkeypatch.setattr(admission_storage,'Directory',Directory)
    store=admission_storage.Store(tmp_path/'sidecar','authored-binding',create=True)
    for index in range(4):
        report=admission_diagnostics.Attempt(None,'full',NOW,correlation_id=f'{index:032x}').report
        raw=routine_storage.encode(dict(schema='fpa.validation.private.v1',binding=store.binding,
            sha256=routine_storage.digest(routine_storage.encode(report)),report=report))
        store.io.write_once(f'attempt-{index:032x}.json',raw)
    Directory.reads.clear()
    try:yield store,Directory
    finally:store.close()


def test_unchanged_sidecar_load_reads_once_and_preserves_files(sidecar):
    store,cls=sidecar
    before={p.name:p.read_bytes() for p in store.path.iterdir() if p.is_file()}
    assert len(store.load(NOW))==4 and len(cls.reads)==4
    assert {p.name:p.read_bytes() for p in store.path.iterdir() if p.is_file()}==before
    cls.reads.clear()
    assert len(store.load(NOW))==4 and len(cls.reads)==4  # No persistent memo.


def test_sidecar_pruning_keeps_post_mutation_revalidation(sidecar):
    store,cls=sidecar
    assert store.load(NOW+timedelta(days=8))==[]
    assert len(cls.reads)==4 and not any(store.path.glob('attempt-*.json'))
    # Expired records were removed, not reinstated from an earlier projection.
    assert store.load(NOW+timedelta(days=8))==[]


def test_sidecar_removal_revalidates_remaining_records(sidecar):
    store,cls=sidecar
    name=next(store.path.glob('attempt-*.json'))
    value=routine_storage.decode(name.read_bytes())
    value['report']['retrieval_started_at']=(NOW-timedelta(days=8)).isoformat()
    value['sha256']=routine_storage.digest(routine_storage.encode(value['report']))
    name.write_bytes(routine_storage.encode(value))
    assert len(store.load(NOW))==3
    assert len(cls.reads)==7  # First pass4, then post-prune verification3.


def test_later_corrupt_sidecar_is_not_hidden_by_previous_success(sidecar):
    store,_=sidecar
    assert len(store.load(NOW))==4
    next(store.path.glob('attempt-*.json')).write_bytes(b'{broken')
    with pytest.raises(ValueError):store.load(NOW)


@pytest.mark.parametrize('batches',[1,22])
def test_nt_restore_decodes_each_body_once_without_retaining_trees(monkeypatch,batches):
    reference_raw=wire(reference(batches*10))
    docs=[sources.Document(reference_raw,sources.Envelope('NT','reference',sources.sha(reference_raw),NOW,NOW,'trusted_transport'))]
    for index in range(batches):
        raw=wire(price_rows(tuple(f'{i:05d}' for i in range(index*10,index*10+10))))
        start=NOW+timedelta(seconds=index*2+1)
        docs.append(sources.Document(raw,sources.Envelope('NT','prices',sources.sha(raw),start,start+timedelta(seconds=1),'trusted_transport')))
    original=nt.adapter._parse;calls=[]
    def decode(raw):calls.append(raw);return original(raw)
    monkeypatch.setattr(nt.adapter,'_parse',decode)
    value=nt.Cache(tuple(docs))
    restored,snapshot=nt.restore(value)
    assert restored.accepted==tuple(docs) and len(snapshot.rows)==batches*10
    assert len(calls)==batches+1
    assert all(a is b for a,b in zip(restored.accepted,docs,strict=True))
    nt.restore(value)
    assert len(calls)==2*(batches+1)


def test_nt_partial_cohort_retains_exact_originals_without_publication():
    raw=wire(reference(11))
    ref=sources.Document(raw,sources.Envelope('NT','reference',sources.sha(raw),NOW,NOW,'trusted_transport'))
    raw=wire(price_rows(tuple(f'{i:05d}' for i in range(10))))
    price=sources.Document(raw,sources.Envelope('NT','prices',sources.sha(raw),NOW+timedelta(seconds=1),NOW+timedelta(seconds=2),'trusted_transport'))
    value=nt.Cache((),(ref,price))
    restored,snapshot=nt.restore(value)
    assert snapshot is None and restored.pending==(ref,price)
    assert restored.pending[1].envelope.started==NOW+timedelta(seconds=1)


def test_nt_missing_outlet_remains_rejected_before_admission():
    raw=wire(reference(2))
    ref=sources.Document(raw,sources.Envelope('NT','reference',sources.sha(raw),NOW,NOW,'trusted_transport'))
    raw=wire(price_rows(('00000',)))
    price=sources.Document(raw,sources.Envelope('NT','prices',sources.sha(raw),NOW+timedelta(seconds=1),NOW+timedelta(seconds=2),'trusted_transport'))
    with pytest.raises(ValueError,match='nt_outlet_scope_conflict'):nt.restore(nt.Cache((ref,price)))

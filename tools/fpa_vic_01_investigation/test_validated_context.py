"""Offline validation reuse, adversarial boundaries and restored-store checks."""
import asyncio
from concurrent.futures import ThreadPoolExecutor
from contextvars import copy_context
from dataclasses import asdict, replace
from datetime import timedelta
from decimal import Decimal
from threading import Barrier
import json
import pytest

from custom_components.fuel_prices_atlas import provider_snapshots as s, vic_beta, routine_storage
from custom_components.fuel_prices_atlas.core_bridge import core_module
from test_brand_conflict import documents, NOW
from test_reconciliation import store, changed, rename

v=core_module('_validation_context')
vic=s.vic
declarations=core_module('exact_declarations')
admission=core_module('exact_admission')


@v.generation
def restore(docs):
    restored=tuple(s.Document(d.body,s.Envelope.restore(d.envelope.public())) for d in docs)
    for d in restored:vic_beta.document(d)
    return vic_beta.admit(restored)


def counted(monkeypatch,module,name):
    original=getattr(module,name);calls=[]
    def run(*args,**kwargs):
        calls.append(args)
        return original(*args,**kwargs)
    monkeypatch.setattr(module,name,run)
    return calls


def test_exact_output_and_operation_counts_match_uncached_reference(monkeypatch):
    docs=documents(8)
    with monkeypatch.context() as m:
        m.setattr(v,'_current',lambda:None)
        parses=counted(m,vic,'parse_document')
        baseline=restore(docs)
        assert len(parses)==24
    parses=counted(monkeypatch,vic,'parse_document')
    preparation=counted(monkeypatch,vic,'_prepare_prices')
    result=restore(docs)
    assert len(parses)==4 and len(preparation)==1
    # asdict includes compare=False original exact observations/receipt fields.
    assert asdict(result)==asdict(baseline)
    assert v._current() is None


@pytest.mark.parametrize('change',['body','interval','operation'])
def test_changed_decoder_inputs_cannot_reuse_generation(monkeypatch,change):
    doc=documents()[0];parsed=vic_beta.document(doc)
    calls=counted(monkeypatch,vic,'parse_document')
    with v._generation():
        first=v.parsed(vic.parse_document,doc.body,parsed.acquisition)
        assert v.parsed(vic.parse_document,doc.body,parsed.acquisition) is first
        body=doc.body;acquisition=parsed.acquisition
        if change=='body':body=body+b' '
        elif change=='interval':acquisition=replace(acquisition,retrieval_finished_at=NOW+timedelta(seconds=1))
        else:acquisition=replace(acquisition,operation=vic.Operation.TYPES)
        other=v.parsed(vic.parse_document,body,acquisition)
        assert other is not first and len(calls)==2


@pytest.mark.parametrize('field',['sha256','rows','acquisition'])
def test_forged_caller_document_still_requires_original_provenance(field):
    raw={d.envelope.operation:d for d in documents()}
    with v._generation():
        parsed={op:vic_beta.document(d) for op,d in raw.items()}
        source=parsed['prices']
        wrong=dict(sha256='0'*64,rows=(),acquisition=replace(source.acquisition,operation=vic.Operation.BRANDS))[field]
        forged=replace(source,**{field:wrong})
        result=vic.prepare_prices(forged,stations=parsed['stations'],types=parsed['types'],brands=parsed['brands'])
        assert result.diagnostic_failure is not None


def test_forged_candidate_cannot_reuse_preparation():
    raw={d.envelope.operation:d for d in documents()}
    exact=core_module('adapters.servo_saver_vic_exact')
    with v._generation():
        parsed={op:vic_beta.document(d) for op,d in raw.items()}
        prepared=vic.prepare_prices(parsed['prices'],stations=parsed['stations'],types=parsed['types'],brands=parsed['brands'])
        forged=replace(prepared,candidates=(replace(prepared.candidates[0],quantity=Decimal('1')), *prepared.candidates[1:]))
        with pytest.raises(ValueError):exact.prepare_documented_basis(forged)


@pytest.mark.parametrize('which',['declaration','admission'])
def test_receipt_digest_reuse_never_hides_tampered_fields_or_hash(monkeypatch,which):
    row=restore(documents(1)).rows[0]
    receipt=row.original.provenance.declaration_receipt if which=='declaration' else row.original.provenance.admission_receipt
    module=declarations if which=='declaration' else admission
    calls=counted(monkeypatch,module,'_digest')
    with v._generation():
        receipt.validate();receipt.validate()
        assert len(calls)==1
        # Deliberately bypass frozen dataclass protection to test stale memo keys.
        field='source_amount' if which=='declaration' else 'station_name'
        old=getattr(receipt,field)
        object.__setattr__(receipt,field,Decimal('159.90') if which=='declaration' else 'Forged station')
        with pytest.raises(ValueError):receipt.validate()
        object.__setattr__(receipt,field,old)
        receipt.validate()
        object.__setattr__(receipt,'receipt_sha256','0'*64)
        with pytest.raises(ValueError):receipt.validate()


def test_relational_validation_runs_on_cached_receipt_and_policy_changes():
    row=restore(documents(1)).rows[0];p=row.original.provenance;r=p.declaration_receipt
    with v._generation():
        r.validate_provenance(p)
        with pytest.raises(ValueError):r.validate_provenance(replace(p,station_id='WRONG'))
        with pytest.raises(ValueError):r.validate_provenance(replace(p,source_amount=Decimal('159.90')))
        with pytest.raises(ValueError):
            p.admission_receipt.validate_station(replace(row.station,name='WRONG'),p)


@pytest.mark.parametrize('error',[ValueError,asyncio.CancelledError])
def test_failure_cancellation_nested_scope_and_late_context_are_cleared(error):
    captured=None;current=None
    with pytest.raises(error):
        with v._generation():
            current=v._current();captured=copy_context()
            restore(documents(1))
            with v._generation():raise error()
    assert not current.active and not current.parsed and not current.receipts
    assert v._current() is None and captured.run(v._current) is None


def test_concurrent_threads_and_copied_context_cannot_share_validation():
    barrier=Barrier(2)
    def job(index):
        with v._generation():
            context=v._current();barrier.wait()
            result=restore(documents(2+index))
            assert v._current() is context
            return context,len(result.rows)
    with v._generation():
        parent=v._current();copy=copy_context()
        with ThreadPoolExecutor(max_workers=2) as pool:
            first=pool.submit(copy.run,job,0);second=pool.submit(job,1)
            a,b=first.result(),second.result()
        assert a[0] is not b[0] and a[0] is not parent
        assert [a[1],b[1]]==[2,3]


async def test_async_child_task_and_late_callbacks_do_not_inherit_trust():
    async def child():
        assert v._current() is None
        with v._generation():return v._current()
    with v._generation():
        parent=v._current();other=await asyncio.create_task(child())
        assert other is not parent
        late=copy_context()
    assert late.run(v._current) is None


def test_scope_requires_sync_and_bounds_receipt_retention():
    async def invalid():pass
    with pytest.raises(TypeError):v.generation(invalid)
    with v._generation():
        result=restore(documents(96))
        assert len(result.rows)==96 and len(v._current().receipts)<=64


def test_expiry_and_metadata_changes_are_not_cached():
    docs=documents();baseline=restore(docs)
    updated=list(docs);updated[-1]=changed(docs[-1],rename)
    with v._generation():
        current=vic_beta.admit(updated)
        assert current.rows[0].station_name!=baseline.rows[0].station_name
        assert vic_beta.status(current,NOW+timedelta(hours=31))['acquisition_freshness']=='expired_acquisition'


def test_qld_equivalent_reparse_eliminated_without_changing_output(monkeypatch):
    from tools.provider_validation import test_identity_continuity as fixture
    calls=counted(monkeypatch,s.qld,'parse_document')
    result=fixture.rows('QLD')
    assert len(calls)==2
    with monkeypatch.context() as m:
        m.setattr(v,'_current',lambda:None)
        baseline=fixture.rows('QLD')
    assert asdict(result[0])==asdict(baseline[0]) and len(calls)==6


def test_restart_reload_compliance_and_corrupt_original_remain_fail_closed(store):
    value=vic_beta.CacheState(documents(),())
    store.seed_cache(value,NOW)
    before=store.state()
    store.load_cache();first=store._validated_vic_load[1]
    store.close()
    with_copy=routine_storage.Store(store.path,'VIC',store.origin['account'],store.origin['connection'],64,
                                  compliance_controls=store.compliance_controls)
    try:
        with_copy.load_cache();second=with_copy._validated_vic_load[1]
        assert asdict(first)==asdict(second) and before==with_copy.state()
        assert first is not second
        controls=with_copy.compliance_controls;with_copy.compliance_controls={}
        assert with_copy.load_cache() is None and with_copy._validated_vic_load is None
        with_copy.compliance_controls=controls
        doc=value.accepted[-1]
        path=store.path/('body-'+doc.envelope.body_sha256+'.bin')
        path.write_bytes(doc.body+b' ')
        with pytest.raises(ValueError):with_copy.load_cache()
        assert with_copy._validated_vic_load is None and before==with_copy.state()
        path.unlink()
        with pytest.raises(FileNotFoundError):with_copy.load_cache()
    finally:with_copy.close()

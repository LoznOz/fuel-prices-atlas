
from datetime import UTC,datetime
import json
import pytest
from fuelpricesau.contract_review import AuthoritativeScope
from fuelpricesau.core_contract import ProviderBatch,ProviderStatus
from fuelpricesau.models import *
from fuelpricesau.repository import InMemoryRepository
from fuelpricesau.repository_store import JSONRepositoryStore,RepositoryStateError,encode_repository,decode_repository

P=ProviderId("fuelcheck"); NOW=datetime(2026,10,3,12,tzinfo=UTC)
PROD=ProviderProduct(P,NativeProductCode("U91"),"Unleaded 91",CanonicalProduct.U91)
def st(code,j):
    return Station(P,StationId(code),code,Coordinates(-28.6,153.6),jurisdiction=j)
def pr(code):
    return PriceObservation(P,StationId(code),PROD,180.0,"c/L",TemporalClass.CURRENT,NOW,NOW)
def b(jlabel,jset,stations,prices):
    return ProviderBatch(AuthoritativeScope(P,jlabel,"prices",jurisdictions=frozenset(jset),complete=True),ProviderStatus(P,True),tuple(stations),tuple(prices))

def test_structured_scope_covers_multiple_jurisdictions():
    s=AuthoritativeScope(P,"NSW+TAS","prices",jurisdictions=frozenset({"NSW","TAS"}),complete=True)
    assert s.covers_jurisdiction("NSW") and s.covers_jurisdiction("TAS") and not s.covers_jurisdiction("QLD")

def test_legacy_composite_label_is_not_parsed():
    s=AuthoritativeScope(P,"NSW+TAS","prices",complete=True)
    assert s.jurisdiction_set==frozenset({"NSW+TAS"}) and not s.covers_jurisdiction("NSW")

def test_structured_combined_snapshot_can_reconcile_both_members():
    r=InMemoryRepository()
    r.apply_batch(b("NSW",{"NSW"},[st("N","NSW")],[pr("N")]))
    r.apply_batch(b("TAS",{"TAS"},[st("T","TAS")],[pr("T")]))
    result=r.apply_batch(b("NSW+TAS",{"NSW","TAS"},[st("N","NSW")],[pr("N")]))
    assert (str(P),"T") in r.stations and result.stations_removed==0
    assert (str(P),"T","U91") not in r.prices and result.prices_removed==1

def test_structured_scope_never_deletes_outside_membership():
    r=InMemoryRepository()
    r.apply_batch(b("QLD",{"QLD"},[st("Q","QLD")],[pr("Q")]))
    r.apply_batch(b("NSW+TAS",{"NSW","TAS"},[],[]))
    assert (str(P),"Q") in r.stations

def test_repository_round_trip_preserves_domain_records(tmp_path):
    from fuelpricesau.exact_repository_store import ExactRepositoryStore
    from startup03_fixtures import exact_repository
    r=exact_repository()
    store=ExactRepositoryStore(tmp_path/"repo.json");store.save(r);x=store.load()
    assert list(x.stations.values())[0].jurisdiction=="NSW"
    assert list(x.prices.values())[0].product.canonical is CanonicalProduct.U91
    assert x.stations==r.stations and x.prices==r.prices
    restored=list(x.prices.values())[0]
    assert restored.price.as_tuple()==list(r.prices.values())[0].price.as_tuple()
    assert restored.provenance.namespace=='SYNTHETIC.NSW.v1'

def test_repository_save_is_atomic(tmp_path):
    r=InMemoryRepository();store=JSONRepositoryStore(tmp_path/"repo.json");store.save(r)
    assert (tmp_path/"repo.json").exists() and not (tmp_path/"repo.json.tmp").exists()

def test_corrupt_repository_file_fails_closed(tmp_path):
    p=tmp_path/"repo.json";p.write_text("{broken")
    with pytest.raises(RepositoryStateError): JSONRepositoryStore(p).load()

def test_unknown_repository_schema_fails_closed():
    with pytest.raises(RepositoryStateError): decode_repository({"schema_version":999})

def test_truncated_domain_record_fails_closed():
    with pytest.raises(RepositoryStateError):
        decode_repository({"schema_version":1,"stations":[{"provider":"x"}],"prices":[]})

def test_interrupted_tmp_file_does_not_replace_last_good_state(tmp_path):
    from fuelpricesau.exact_repository_store import ExactRepositoryStore
    from startup03_fixtures import exact_repository
    r=exact_repository()
    store=ExactRepositoryStore(tmp_path/"repo.json");store.save(r)
    (tmp_path/"repo.json.tmp").write_text("{partial")
    restored=store.load()
    assert (str(P),"A") in restored.stations
    assert restored.stations==r.stations and restored.prices==r.prices

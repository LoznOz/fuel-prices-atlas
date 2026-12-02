from dataclasses import replace
from datetime import UTC, datetime

import pytest

from fuelpricesau.adapter_conformance import ConformanceFailure, validate_batch
from fuelpricesau.capabilities import ProviderCapabilities
from fuelpricesau.contract_review import AuthoritativeScope, ProviderOutcome
from fuelpricesau.core_contract import ProviderBatch, ProviderStatus
from fuelpricesau.freeze_gates import ScopedProviderBatch, can_reconcile_authoritatively
from fuelpricesau.models import (
    Coordinates, NativeProductCode, PriceObservation, ProductAvailability,
    ProviderId, ProviderProduct, Station, StationId, TemporalClass,
)
from fuelpricesau.repository import InMemoryRepository


P=ProviderId("fuelcheck")
OTHER=ProviderId("other")
NOW=datetime(2026,10,5,tzinfo=UTC)


def scope(*,complete,**changes):
    values=dict(provider=P,jurisdiction="NSW",dataset="prices",complete=complete)
    values.update(changes)
    return AuthoritativeScope(**values)


def station(sid="N",jurisdiction="NSW",provider=P):
    return Station(provider,StationId(sid),sid,Coordinates(-35.0,149.0),jurisdiction=jurisdiction)


def price(sid="N",fuel="U91",value=180.0,provider=P):
    product=ProviderProduct(provider,NativeProductCode(fuel),fuel)
    return PriceObservation(provider,StationId(sid),product,value,"c/L",TemporalClass.CURRENT,NOW)


def batch(*,acquisition_scope,stations=(),prices=(),**changes):
    return ProviderBatch(
        scope=acquisition_scope,
        status=changes.pop("status",ProviderStatus(P,True)),
        stations=tuple(stations),prices=tuple(prices),**changes,
    )


def failures(value):
    return {issue.failure for issue in validate_batch(P,ProviderCapabilities(),value)}


def repository():
    repo=InMemoryRepository()
    # Two NSW stations, another FuelCheck jurisdiction, and another provider
    # deliberately sharing a native station ID exercise all key dimensions.
    for s in (station(),station("N2"),station("A","ACT"),station("N",provider=OTHER)):
        repo.apply_batch(batch(
            stations=(s,),prices=(price(s.native_id,provider=s.provider),price(s.native_id,"PDL",provider=s.provider)),
            acquisition_scope=scope(provider=s.provider,jurisdiction=s.jurisdiction,complete=False),
            status=ProviderStatus(s.provider,True),
        ))
    return repo


@pytest.mark.parametrize("changes",[
    {"provider":""},{"provider":" "},{"provider":None},
    {"jurisdiction":""},{"jurisdiction":" "},{"jurisdiction":None},
    {"dataset":""},{"dataset":"NSW"},{"dataset":None},
    {"product_subset":True},{"product_subset":"U91"},{"product_subset":{"U91"}},
    {"product_subset":frozenset({""})},{"product_subset":frozenset({" "})},
    {"product_subset":frozenset({91})},
    {"jurisdictions":"NSW"},{"jurisdictions":{"NSW"}},
    {"jurisdictions":frozenset()},{"jurisdictions":frozenset({""})},
    {"complete":1},
])
def test_malformed_scope_fails_at_construction(changes):
    with pytest.raises(ValueError):
        scope(**({"complete":True} | changes))


def test_swapped_scope_arguments_cannot_silently_pass():
    with pytest.raises(ValueError,match="dataset"):
        AuthoritativeScope(P,"prices","NSW",True,complete=True)


def test_existing_valid_positional_scope_remains_compatible():
    assert AuthoritativeScope(P,"NSW","prices",frozenset({"U91"}),complete=True) == scope(complete=True,product_subset=frozenset({"U91"}))


@pytest.mark.parametrize("dataset",["prices","reference","prices_incremental"])
def test_completeness_omission_fails_without_dataset_inference(dataset):
    with pytest.raises(TypeError,match="required keyword-only argument: 'complete'"):
        AuthoritativeScope(provider=P,jurisdiction="NSW",dataset=dataset)


def test_completeness_cannot_be_passed_positionally():
    with pytest.raises(TypeError):
        AuthoritativeScope(P,"NSW","prices",None,None,True)


@pytest.mark.parametrize("jurisdiction",["NSW",""])
def test_nearby_scope_cannot_gain_deletion_authority_by_omitting_completeness(jurisdiction):
    repo=repository(); before=(dict(repo.stations),dict(repo.prices))
    # A nearby result may know its jurisdiction, but omitting completeness must
    # fail before a batch can reach reconciliation, even for an empty response.
    with pytest.raises(TypeError,match="required keyword-only argument: 'complete'"):
        repo.apply_batch(batch(acquisition_scope=AuthoritativeScope(
            provider=P,jurisdiction=jurisdiction,dataset="prices",product_subset=frozenset({"U91"}))))
    assert (repo.stations,repo.prices)==before


@pytest.mark.parametrize("complete",[True,False])
def test_explicit_completeness_controls_exact_scope_absence_reconciliation(complete):
    repo=repository(); before_stations=dict(repo.stations); before_prices=dict(repo.prices)
    result=repo.apply_batch(batch(stations=(station(),),prices=(price(value=175.0),),
        acquisition_scope=scope(complete=complete,product_subset=frozenset({"U91"}))))
    assert repo.prices[(P,"N","U91")].price==175.0
    assert result.prices_removed==(1 if complete else 0)
    assert result.stations_removed==0 and repo.stations==before_stations
    assert ((P,"N2","U91") in repo.prices) is (not complete)
    for key,old in before_prices.items():
        if key != (P,"N","U91") and (not complete or key != (P,"N2","U91")):
            assert repo.prices[key] is old


def test_conformance_reports_malformed_scope_explicitly():
    assert ConformanceFailure.INVALID_SCOPE in failures(batch(acquisition_scope="prices"))


def test_repository_rejects_malformed_scope_before_mutation():
    repo=repository()
    before=(dict(repo.stations),dict(repo.prices))
    with pytest.raises(ValueError,match="invalid_scope"):
        repo.apply_batch(batch(acquisition_scope="prices"))
    assert (repo.stations,repo.prices)==before


@pytest.mark.parametrize("value",[float("nan"),float("inf"),float("-inf")],ids=["nan","positive_inf","negative_inf"])
def test_nonfinite_price_is_rejected(value):
    assert ConformanceFailure.INVALID_PRICE in failures(batch(stations=(station(),),prices=(price(value=value),),acquisition_scope=scope(complete=True)))


@pytest.mark.parametrize("value",[0.0,0.001,180.0,1001.0])
def test_finite_nonnegative_prices_keep_existing_conformance_semantics(value):
    assert not failures(batch(stations=(station(),),prices=(price(value=value),),acquisition_scope=scope(complete=True)))


@pytest.mark.parametrize("mismatch",["scope","status","station","price","product","availability","availability_product"])
def test_provider_mismatch_is_rejected(mismatch):
    s=station(); p=price()
    av=ProductAvailability(P,s.native_id,p.product,True,NOW)
    value=batch(stations=(s,),prices=(p,),availability=(av,),acquisition_scope=scope(complete=True))
    if mismatch=="scope": value=replace(value,scope=scope(provider=OTHER,complete=True))
    elif mismatch=="status": value=replace(value,status=ProviderStatus(OTHER,True))
    elif mismatch=="station": value=replace(value,stations=(replace(s,provider=OTHER),))
    elif mismatch=="price": value=replace(value,prices=(replace(p,provider=OTHER),))
    elif mismatch=="product": value=replace(value,prices=(replace(p,product=replace(p.product,provider=OTHER)),))
    elif mismatch=="availability": value=replace(value,availability=(replace(av,provider=OTHER),))
    else: value=replace(value,availability=(replace(av,product=replace(av.product,provider=OTHER)),))
    assert ConformanceFailure.PROVIDER_ID_MISMATCH in failures(value)
    repo=repository(); before=(dict(repo.stations),dict(repo.prices))
    with pytest.raises(ValueError): repo.apply_batch(value)
    assert (repo.stations,repo.prices)==before


def test_complete_scope_rejects_station_from_other_jurisdiction():
    value=batch(stations=(station("A","ACT"),),prices=(price("A"),),acquisition_scope=scope(complete=True))
    assert ConformanceFailure.OUTSIDE_SCOPE in failures(value)
    repo=repository(); before=(dict(repo.stations),dict(repo.prices))
    with pytest.raises(ValueError): repo.apply_batch(value)
    assert (repo.stations,repo.prices)==before


def test_complete_price_only_batch_cannot_overwrite_other_jurisdiction_cache():
    repo=repository(); before=(dict(repo.stations),dict(repo.prices))
    with pytest.raises(ValueError): repo.apply_batch(batch(prices=(price("A",value=1.0),),acquisition_scope=scope(complete=True)))
    assert (repo.stations,repo.prices)==before


def test_fuel_outside_declared_subset_is_rejected():
    value=batch(stations=(station(),),prices=(price(fuel="PDL"),),
                acquisition_scope=scope(product_subset=frozenset({"U91"}),complete=True))
    assert ConformanceFailure.OUTSIDE_SCOPE in failures(value)
    repo=repository(); before=(dict(repo.stations),dict(repo.prices))
    with pytest.raises(ValueError): repo.apply_batch(value)
    assert (repo.stations,repo.prices)==before


def test_u91_snapshot_updates_and_removes_only_nsw_u91_preserving_stations():
    repo=repository()
    repo.apply_batch(batch(stations=(station(),),prices=(price(fuel="E10"),),
                          acquisition_scope=scope(complete=False)))
    before_stations=dict(repo.stations); before_prices=dict(repo.prices)
    result=repo.apply_batch(batch(stations=(station(),),prices=(price(value=175.0),),
        acquisition_scope=scope(product_subset=frozenset({"U91"}),complete=True)))
    assert repo.prices[(P,"N","U91")].price==175.0
    assert (P,"N2","U91") not in repo.prices
    for key,old in before_prices.items():
        if key not in {(P,"N","U91"),(P,"N2","U91")}:
            assert repo.prices[key] is old
    assert repo.stations==before_stations
    assert result.prices_removed==1 and result.stations_removed==0


def test_empty_u91_snapshot_removes_only_declared_subset():
    repo=repository(); before=dict(repo.stations)
    result=repo.apply_batch(batch(acquisition_scope=scope(product_subset=frozenset({"U91"}),complete=True)))
    assert result.prices_removed==2 and result.stations_removed==0
    assert set(repo.prices)=={(P,"N","PDL"),(P,"N2","PDL"),(P,"A","U91"),(P,"A","PDL"),
                             (OTHER,"N","U91"),(OTHER,"N","PDL")}
    assert repo.stations==before


def test_empty_product_subset_does_not_mean_all_fuels():
    repo=repository(); before=(dict(repo.stations),dict(repo.prices))
    result=repo.apply_batch(batch(acquisition_scope=scope(product_subset=frozenset(),complete=True)))
    assert (repo.stations,repo.prices)==before
    assert result.prices_removed==result.stations_removed==0


def test_unknown_cached_station_membership_cannot_authorize_removal():
    repo=repository(); orphan=price("unknown")
    repo.prices[(P,"unknown","U91")]=orphan
    repo.apply_batch(batch(acquisition_scope=scope(complete=True)))
    assert repo.prices[(P,"unknown","U91")] is orphan


@pytest.mark.parametrize("dataset",["prices","reference"])
def test_partial_geographic_update_is_upsert_only(dataset):
    repo=repository(); before_stations=dict(repo.stations); before_prices=dict(repo.prices)
    value=batch(stations=(station(),station("A","ACT")),prices=(price(value=175.0),price("A",value=176.0)),
        acquisition_scope=scope(jurisdiction="",dataset=dataset,complete=False,product_subset=frozenset({"U91"})))
    assert not failures(value)
    result=repo.apply_batch(value)
    assert repo.stations==before_stations
    assert set(repo.prices)==set(before_prices)
    assert repo.prices[(P,"N","U91")].price==175.0
    assert repo.prices[(P,"A","U91")].price==176.0
    for key,old in before_prices.items():
        if key not in {(P,"N","U91"),(P,"A","U91")}:
            assert repo.prices[key] is old
    assert result.prices_removed==result.stations_removed==0


def test_empty_partial_response_does_not_reconcile_absence():
    repo=repository(); before=(dict(repo.stations),dict(repo.prices))
    repo.apply_batch(batch(acquisition_scope=scope(complete=False)))
    assert (repo.stations,repo.prices)==before


def test_explicitly_incomplete_incremental_subset_is_upsert_only():
    repo=repository(); before=dict(repo.prices)
    result=repo.apply_batch(batch(stations=(station(),),prices=(price(value=175.0),),
        acquisition_scope=scope(complete=False,dataset="prices_incremental",product_subset=frozenset({"U91"}))))
    assert set(repo.prices)==set(before)
    assert result.prices_removed==result.stations_removed==0
    assert repo.prices[(P,"N2","U91")] is before[(P,"N2","U91")]


def test_complete_multi_jurisdiction_snapshot_preserves_other_provider():
    repo=repository(); before_stations=dict(repo.stations)
    result=repo.apply_batch(batch(acquisition_scope=scope(
        jurisdiction="NSW+ACT",jurisdictions=frozenset({"NSW","ACT"}),complete=True)))
    assert result.prices_removed==6 and result.stations_removed==0
    assert set(repo.prices)=={(OTHER,"N","U91"),(OTHER,"N","PDL")}
    assert repo.stations==before_stations


def test_complete_structured_multi_jurisdiction_batch_conforms():
    value=batch(stations=(station(),station("A","ACT")),prices=(price(),price("A")),
        acquisition_scope=scope(jurisdiction="NSW+ACT",jurisdictions=frozenset({"NSW","ACT"}),complete=True))
    assert not failures(value)


def test_legacy_composite_label_never_implies_membership_for_removal():
    repo=repository(); before=(dict(repo.stations),dict(repo.prices))
    repo.apply_batch(batch(acquisition_scope=scope(jurisdiction="NSW+ACT",complete=True)))
    assert (repo.stations,repo.prices)==before


def test_complete_reference_retains_existing_station_reconciliation_behavior():
    repo=repository()
    result=repo.apply_batch(batch(stations=(station(),),acquisition_scope=scope(dataset="reference",complete=True)))
    assert (P,"N2") not in repo.stations and result.stations_removed==1
    assert (P,"N2","U91") not in repo.prices
    assert (P,"A") in repo.stations and (OTHER,"N") in repo.stations
    assert (P,"N","PDL") in repo.prices


def test_product_filtered_reference_cannot_remove_stations_or_their_prices():
    repo=repository(); before=(dict(repo.stations),dict(repo.prices))
    repo.apply_batch(batch(acquisition_scope=scope(dataset="reference",product_subset=frozenset({"U91"}),complete=True)))
    assert (repo.stations,repo.prices)==before


@pytest.mark.parametrize("dataset",["prices","reference"])
def test_quarantined_batch_cannot_use_omissions_for_deletion(dataset):
    repo=repository(); before_stations=dict(repo.stations); before_prices=dict(repo.prices)
    repo.apply_batch(batch(stations=(station(),),prices=(price(value=175.0),),
                          acquisition_scope=scope(dataset=dataset,complete=True),quarantined_count=1))
    assert repo.stations==before_stations
    assert set(repo.prices)==set(before_prices)
    assert repo.prices[(P,"N","U91")].price==175.0
    assert all(repo.prices[key] is old for key,old in before_prices.items() if key != (P,"N","U91"))


@pytest.mark.parametrize("acquisition_scope,outcome",[
    (scope(complete=False),ProviderOutcome(P,True)),
    (scope(complete=False,dataset="prices_incremental"),ProviderOutcome(P,True)),
    (scope(dataset="reference",product_subset=frozenset({"U91"}),complete=True),ProviderOutcome(P,True)),
    (scope(complete=True),ProviderOutcome(OTHER,True)),
])
def test_fixture_reconciliation_gate_respects_completeness_and_identity(acquisition_scope,outcome):
    assert not can_reconcile_authoritatively(ScopedProviderBatch(acquisition_scope,outcome,(),()))

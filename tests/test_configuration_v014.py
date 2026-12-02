
from fuelpricesau.configuration import EnabledProvider, FPAConfiguration
from fuelpricesau.models import ProviderId
from fuelpricesau.provider_configuration import FUELCHECK, QLD, SAFPIS

def test_single_provider_is_valid_configuration():
    c=FPAConfiguration().with_provider(
        EnabledProvider(ProviderId("fuelcheck"),frozenset({"NSW"}),{"client_id":"a","client_secret":"b"})
    )
    assert c.enabled_ids()==frozenset({ProviderId("fuelcheck")})

def test_add_and_remove_provider_does_not_disturb_other_credentials():
    n=EnabledProvider(ProviderId("fuelcheck"),frozenset({"NSW"}),{"client_id":"n","client_secret":"s"})
    q=EnabledProvider(ProviderId("qld_fpps"),frozenset({"QLD"}),{"subscriber_token":"q"})
    c=FPAConfiguration().with_provider(n).with_provider(q)
    c2=c.without_provider(ProviderId("qld_fpps"))
    assert c2.credentials_for(ProviderId("fuelcheck"))=={"client_id":"n","client_secret":"s"}
    assert c2.credentials_for(ProviderId("qld_fpps")) is None

def test_reconfigure_one_provider_replaces_only_that_provider():
    n=EnabledProvider(ProviderId("fuelcheck"),frozenset({"NSW"}),{"client_id":"old","client_secret":"s"})
    q=EnabledProvider(ProviderId("qld_fpps"),frozenset({"QLD"}),{"subscriber_token":"q"})
    c=FPAConfiguration((n,q))
    updated=EnabledProvider(ProviderId("fuelcheck"),frozenset({"NSW"}),{"client_id":"new","client_secret":"s"})
    c2=c.with_provider(updated)
    assert c2.credentials_for(ProviderId("fuelcheck"))["client_id"]=="new"
    assert c2.credentials_for(ProviderId("qld_fpps"))["subscriber_token"]=="q"

def test_provider_declares_only_its_required_fields():
    assert FUELCHECK.required_keys()==frozenset({"client_id","client_secret"})
    assert QLD.required_keys()==frozenset({"subscriber_token"})
    assert SAFPIS.required_keys()==frozenset({"subscriber_token"})

def test_missing_required_fields_are_reported_without_auth_logic():
    assert FUELCHECK.validate_values({"client_id":"x"})==("client_secret",)
    assert QLD.validate_values({})==("subscriber_token",)

def test_capabilities_are_not_part_of_credential_contract():
    assert not hasattr(QLD,"current_prices")
    assert not hasattr(SAFPIS,"future_prices")

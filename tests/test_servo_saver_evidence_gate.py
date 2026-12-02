
import asyncio
from datetime import timedelta
import pytest
from fuelpricesau.data_policy import PublicationModel
from fuelpricesau.provider_profiles import PROVIDER_DATA_POLICIES,FUELCHECK,SERVO_SAVER
from fuelpricesau.providers.servo_saver import *

def test_servo_saver_public_contract_is_victoria_only():
    assert PUBLIC_CONTRACT.jurisdiction=="VIC"

def test_public_contract_requires_authorised_consumer_id():
    assert PUBLIC_CONTRACT.requires_consumer_id

def test_public_dataset_is_24_hour_delayed_not_live():
    assert PUBLIC_CONTRACT.published_delay==timedelta(hours=24)

def test_rate_limiting_is_known_but_numeric_quota_is_not_publicly_confirmed():
    assert PUBLIC_CONTRACT.rate_limited and PUBLIC_CONTRACT.rate_limit_status==429
    assert not PUBLIC_CONTRACT.quota_numbers_publicly_confirmed

def test_compliance_obligations_are_explicit():
    assert PUBLIC_CONTRACT.attribution_required
    assert PUBLIC_CONTRACT.redistribution_permitted
    assert PUBLIC_CONTRACT.raw_data_modification_restricted

def test_provider_policy_distinguishes_delayed_from_current_data():
    vic=PROVIDER_DATA_POLICIES[SERVO_SAVER]
    nsw=PROVIDER_DATA_POLICIES[FUELCHECK]
    assert vic.publication_model is PublicationModel.PROVIDER_DELAYED
    assert vic.expected_publication_delay==timedelta(hours=24)
    assert nsw.publication_model is PublicationModel.REALTIME_OR_PROVIDER_CURRENT

def test_adapter_refuses_to_guess_endpoint_contract():
    p=ServoSaverProvider(object(),"secret")
    with pytest.raises(ServoSaverEvidenceRequired):
        asyncio.run(p.async_fetch_prices())

def test_adapter_is_structurally_a_second_jurisdiction_provider():
    p=ServoSaverProvider(object(),"secret")
    assert p.jurisdictions==frozenset({"VIC"})

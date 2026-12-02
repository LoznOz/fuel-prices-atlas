
from fuelpricesau.provider_profiles import *
from fuelpricesau.providers.act_fuelcheck import *
def test_act_service(): assert "ACT" in FUELCHECK_SERVICE_JURISDICTIONS and ACT_EVIDENCE.service_operated_by_nsw_fuelcheck
def test_shared_provider(): assert not ACT_EVIDENCE.separate_act_provider_required and act_provider_strategy()=="fuelcheck_shared_provider"
def test_voluntary(): assert ACT_EVIDENCE.retailer_participation_voluntary
def test_geo_verified(): assert "ACT" in FUELCHECK_GEOGRAPHIC_ACQUISITION_JURISDICTIONS and ACT_EVIDENCE.geographic_nearby_acquisition_confirmed and act_acquisition_strategy()=="fuelcheck_geographic_nearby"
def test_selector_not_required(): assert not ACT_EVIDENCE.explicit_act_state_selector_required
def test_bulk_not_claimed(): assert "ACT" not in FUELCHECK_DOCUMENTED_V2_BULK_JURISDICTIONS and not ACT_EVIDENCE.explicit_act_bulk_selector_confirmed

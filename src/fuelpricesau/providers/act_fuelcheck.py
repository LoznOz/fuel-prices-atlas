
from __future__ import annotations
from dataclasses import dataclass

@dataclass(frozen=True,slots=True)
class ACTFuelCheckEvidence:
    service_operated_by_nsw_fuelcheck: bool = True
    retailer_participation_voluntary: bool = True
    separate_act_provider_required: bool = False
    geographic_nearby_acquisition_confirmed: bool = True
    explicit_act_state_selector_required: bool = False
    explicit_act_bulk_selector_confirmed: bool = False
ACT_EVIDENCE=ACTFuelCheckEvidence()
def act_provider_strategy()->str: return "fuelcheck_shared_provider"
def act_acquisition_strategy()->str: return "fuelcheck_geographic_nearby"

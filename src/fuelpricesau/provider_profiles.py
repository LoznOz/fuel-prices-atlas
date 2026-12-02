
from __future__ import annotations
from datetime import timedelta
from .data_policy import ProviderDataPolicy,PublicationModel
from .models import ProviderId

FUELCHECK=ProviderId("fuelcheck")
SERVO_SAVER=ProviderId("servo_saver_vic")

PROVIDER_DATA_POLICIES={
    FUELCHECK:ProviderDataPolicy(PublicationModel.REALTIME_OR_PROVIDER_CURRENT),
    SERVO_SAVER:ProviderDataPolicy(
        PublicationModel.PROVIDER_DELAYED,
        expected_publication_delay=timedelta(hours=24),
        requires_source_attribution=True,
        raw_data_modification_restricted=True,
    ),
}


# Jurisdiction membership is not identical to a documented acquisition contract.
# ACT is confirmed as a FuelCheck service jurisdiction, while exact public-v2
# bulk query semantics remain an evidence gate.
FUELCHECK_SERVICE_JURISDICTIONS=frozenset({"NSW","ACT"})
FUELCHECK_GEOGRAPHIC_ACQUISITION_JURISDICTIONS=frozenset({"NSW","ACT"})
FUELCHECK_DOCUMENTED_V2_BULK_JURISDICTIONS=frozenset({"NSW","TAS"})

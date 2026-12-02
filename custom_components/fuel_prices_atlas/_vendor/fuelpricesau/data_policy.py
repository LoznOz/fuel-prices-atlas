
from __future__ import annotations
from dataclasses import dataclass
from datetime import timedelta
from enum import StrEnum

class PublicationModel(StrEnum):
    REALTIME_OR_PROVIDER_CURRENT="realtime_or_provider_current"
    PROVIDER_DELAYED="provider_delayed"

@dataclass(frozen=True,slots=True)
class ProviderDataPolicy:
    publication_model:PublicationModel
    expected_publication_delay:timedelta|None=None
    requires_source_attribution:bool=False
    raw_data_modification_restricted:bool=False

    def delayed_by_design(self)->bool:
        return self.publication_model is PublicationModel.PROVIDER_DELAYED


from __future__ import annotations
from dataclasses import dataclass
from datetime import timedelta
from ..models import ProviderId

SERVO_SAVER_PROVIDER=ProviderId("servo_saver_vic")

@dataclass(frozen=True,slots=True)
class ServoSaverPublicContract:
    """Only facts verified from current Service Victoria public material.

    Concrete endpoint paths/header names/response schema are intentionally absent
    until the developer onboarding specification or authorised sample is available.
    """
    jurisdiction:str="VIC"
    requires_consumer_id:bool=True
    read_only:bool=True
    statewide_dataset:bool=True
    published_delay:timedelta=timedelta(hours=24)
    rate_limited:bool=True
    quota_numbers_publicly_confirmed:bool=False
    rate_limit_status:int=429
    redistribution_permitted:bool=True
    raw_data_modification_restricted:bool=True
    attribution_required:bool=True
    provider_may_change_or_remove_api:bool=True

PUBLIC_CONTRACT=ServoSaverPublicContract()

class ServoSaverEvidenceRequired(RuntimeError):
    pass

@dataclass(slots=True)
class ServoSaverProvider:
    """Second-provider boundary.

    This adapter deliberately cannot perform HTTP yet. Public Service Victoria
    material confirms the service semantics but not enough of the authorised
    developer contract to implement endpoint/header/payload details without guessing.
    """
    transport:object
    consumer_id:str

    @property
    def provider_id(self): return SERVO_SAVER_PROVIDER

    @property
    def jurisdictions(self): return frozenset({"VIC"})

    @property
    def public_contract(self): return PUBLIC_CONTRACT

    async def async_fetch_prices(self,*args,**kwargs):
        raise ServoSaverEvidenceRequired(
            "Servo Saver endpoint/header/payload contract requires authorised developer documentation"
        )

    async def async_fetch_reference_data(self,*args,**kwargs):
        raise ServoSaverEvidenceRequired(
            "Servo Saver endpoint/header/payload contract requires authorised developer documentation"
        )

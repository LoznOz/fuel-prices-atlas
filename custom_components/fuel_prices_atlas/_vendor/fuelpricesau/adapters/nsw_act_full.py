"""Evidence-bounded NSW-side full-snapshot preparation. No network or defaults to live.

Swagger Fuel API 2.0.05 supports the shape below. The recovered 10 October
snapshot instead has integer price stationcodes versus string station codes.
That original establishes observed fields, not an automatic type/namespace,
encoding, product-equivalence or source-time binding.
Consequently this profile deliberately cannot publish canonical exact prices.
"""
from dataclasses import dataclass
from enum import StrEnum

from .._native_client import module as _native_module
_native=_native_module()
NativeBatch,NativeFailure,NativeOperation=_native.NativeBatch,_native.NativeFailure,_native.NativeOperation

from ..models import TemporalClass
from .native_batch import AdaptedBatch, Bindings, adapt_batch, adapt_failure

SWAGGER = "https://apinsw.onegov.nsw.gov.au/api/swagger/spec/22"
SWAGGER_VERSION = "2.0.05"
RECOVERED = "NSW full snapshot 2026-10-10; SHA256 224faf949540625f5334aaef062d9a0ee22082701afadd7e5845880ed6624d5b"
PROVIDER = "fuelcheck"
SELECTED_NATIVE_PRODUCT = "PDL"  # requested selection, not an accepted equivalence
FULL_PATH = "/FuelPriceCheck/v2/fuel/prices"
REFERENCE_PATH = "/FuelCheckRefData/v2/fuel/lovs"


class BindingStatus(StrEnum):
    VERIFIED = "VERIFIED"
    CONDITIONAL = "CONDITIONALLY VERIFIED"
    BLOCKED = "BLOCKED"


@dataclass(frozen=True, slots=True)
class BindingDecision:
    field: str
    status: BindingStatus
    sources: tuple[str, ...]
    condition: str


DECISIONS = (
    BindingDecision("provider", BindingStatus.VERIFIED, ("Core:provider_profiles", "ACT_EVIDENCE_CLOSURE_v0.8"),
                    "One FuelCheck provider family; ACT geography does not imply an ACT endpoint."),
    BindingDecision("layout", BindingStatus.VERIFIED, (SWAGGER + "#/definitions/current_prices_v2",),
                    "Nested location.latitude/longitude; no flat-field fallback."),
    BindingDecision("station_code", BindingStatus.CONDITIONAL, (SWAGGER + "#/definitions/current_prices_v2",),
                    "Preserve exact primitive strings; stationid is distinct; uniqueness beyond a snapshot is unverified."),
    BindingDecision("catalogue_join", BindingStatus.BLOCKED, (SWAGGER + "#/definitions/current_prices_v2", RECOVERED),
                    "Recovered station codes are strings, all price stationcodes integers. Lexical correspondence is observed, but no coercion binding is approved."),
    BindingDecision("namespace", BindingStatus.BLOCKED, ("C-256", "VERIFY-02"),
                    "NSW/ACT code-domain equivalence and exclusive legacy key domain not established."),
    BindingDecision("jurisdiction", BindingStatus.BLOCKED, (RECOVERED,),
                    "All raw states NSW; 69 ACT-address tokens. No NSW fallback, address heuristic or geofence classification."),
    BindingDecision("product", BindingStatus.BLOCKED, (RECOVERED,),
                    "1453 PDL records observed; no reference catalogue, canonical equivalence or individual-product proof."),
    BindingDecision("encoding", BindingStatus.BLOCKED, (RECOVERED,),
                    "Original numeric tokens retained; every price lacks unit and currency. No multiplier/denominator/default inferred."),
    BindingDecision("source_time", BindingStatus.BLOCKED, (RECOVERED,),
                    "Every lastupdated is naive dd/MM/yyyy HH:mm:ss; timezone and observed/published meaning unresolved."),
    BindingDecision("retrieval_time", BindingStatus.VERIFIED, ("NativeAcquisition", "exact supplement E2"),
                    "Use caller's original aware acquisition interval; preparation never stamps a new time."),
    BindingDecision("availability", BindingStatus.BLOCKED, ("native contract section 11", RECOVERED),
                    "900 zero values all carry EV in this snapshot; status/availability absent. No sentinel or closure inference."),
    BindingDecision("scope", BindingStatus.CONDITIONAL, (SWAGGER + "#/paths/~1FuelPriceCheck~1v2~1fuel~1prices",),
                    "Documented states query NSW/TAS; no ACT selector acceptance or completeness authority."),
)

# No identity namespace, exclusive-domain assertion, canonical mapping, numeric
# encoding or time interpretation is supplied. These existing gates stay active.
NSW_ACT_FULL_BINDINGS = Bindings(
    provider=PROVIDER,
    station_layout_evidence=f"Fuel API Swagger {SWAGGER_VERSION}: current_prices_v2.stations.location",
    association_evidence=f"Fuel API Swagger {SWAGGER_VERSION}: exact code/stationcode within one full snapshot",
    location_field="location",
    temporal_class=TemporalClass.CURRENT,
)


def prepare_nsw_act_full(source: NativeBatch | NativeFailure) -> AdaptedBatch:
    """Accept an externally supplied full NativeBatch/failure without acquisition.

    Reference merging stays on the existing generic adapter path; no unlocated
    reference capture is implicitly trusted or joined here.
    """
    if type(source) not in (NativeBatch, NativeFailure):
        raise TypeError("Typed native full acquisition required")
    if source.acquisition.provider != PROVIDER or source.acquisition.operation is not NativeOperation.PRICES_FULL:
        raise ValueError("NSW-side FuelCheck full acquisition required")
    if type(source) is NativeFailure:
        return adapt_failure(source)
    return adapt_batch(source, NSW_ACT_FULL_BINDINGS)


# Fuel Prices AU (FPA) — Core Contract v1.0
Status: **FROZEN BASELINE**

> Evolution note - 7 October 2026: this remains the historical Core baseline. [v0.33](FPA_ARCHITECTURE_AND_UX_v0.33.md)
> approves structured station identity and Saved Location/fuel/radius product scope; migration is not implemented.
> Live mobile origins and route corridors remain future-only. v0.32 conformance invariants remain unchanged.

## Stable semantics
Provider identity is distinct from jurisdiction; native identities are retained; canonical product mapping is explicit and lossless; unknown products survive unmapped; authoritative scope is explicit; snapshots and increments reconcile differently; station lifecycle is distinct from product availability; provider temporal meaning is distinct from cache freshness; failed refreshes never manufacture fresh observations; partial provider success is retained; malformed individual records are quarantined; credentials and precise search/mobile coordinates are excluded from normal diagnostics; and `cheapest within radius` means lowest eligible current pump price inside a hard straight-line geographic radius.

## Stable public vocabulary
Production consumers use ProviderBatch, ProviderStatus, SearchResponse, SearchResult, DataFreshness, StationState, AuthoritativeScope, canonical domain models and the typed FPA exception hierarchy. Fixture-only types are test implementation details.

## Exception taxonomy
FPAError is the common base. Stable categories distinguish authentication, rate limit (with optional Retry-After), connection, timeout, malformed data, unsupported response/schema and provider/service error.

## Home Assistant boundary
Core contains no HA entity/config-entry availability semantics. The HA adapter maps Core facts to reauthentication, setup retry, coordinator/update failure, entity state and diagnostics.

## Retained stretch objectives
Multiple saved locations, configurable radii, mobile/vehicle/wearable search origins, fuel preferences, navigation hand-off and travel/detour economics remain valid product objectives, but are not Core-v1 requirements.

## Freeze decision
The pre-freeze executable suite covered reconciliation, lifecycle, freshness, rate limits, cross-border search, hard-radius semantics, product normalisation, explicit scope, partial provider failure, typed failures, quarantine and privacy-safe diagnostics. The final API review removed fixture-oriented naming from the production surface and found no architectural contradiction requiring redesign.

## Next phase
Build the real async Python package against this contract, beginning with provider protocols, HTTP/session injection, typed exceptions, deterministic repository/cache behaviour and FuelCheck as the first production adapter.

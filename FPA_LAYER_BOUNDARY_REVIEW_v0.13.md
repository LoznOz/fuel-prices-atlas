
# FPA Layer Boundary Review — v0.13

## Review objective
> Evolution note - 7 October 2026: [v0.33](FPA_ARCHITECTURE_AND_UX_v0.33.md#fuelcheck-client-boundary) refines the
> preferred FuelCheck boundary into a maintained external client and one FPA adapter. Maintenance intent is
> PROVISIONALLY AGREED; exact contract/release responsibilities remain open. The audit below is historical.

Apply the simplicity test prompted by Chris's architecture feedback before adding more live providers.

Target dependency direction:

`provider API/client -> provider adapter -> FPA common data layer -> Home Assistant`

This is a responsibility boundary, not a requirement for excessive classes.

## Provider boundary owns
- provider authentication mechanics and HTTP endpoints;
- native request/response schema and parsing;
- provider-native product/station identifiers;
- interpretation of documented provider sentinels and timestamps;
- provider-specific error translation;
- provider-mandated acquisition constraints/cadence;
- provider acquisition/reference cache where the reason for that cache is provider contract.

It returns normalised FPA domain objects and declares capabilities/policy.

## FPA common data layer owns
- canonical station/product/price/availability model;
- provenance and freshness;
- common repository and canonical working cache;
- request coalescing/shared runtime state;
- cross-provider search/ranking;
- straight-line radius semantics;
- timezone contract;
- partial-provider-failure semantics;
- generic scheduling/retry machinery driven by provider policy.

Core must not contain provider endpoints, credentials, native JSON field names, or provider-specific polling constants.

## Home Assistant layer owns
- Config Flow/options/reconfigure UI;
- secure collection/storage of the credential fields declared for a provider;
- entities/devices/services/diagnostics and presentation;
- HA lifecycle and DataUpdateCoordinator integration.

HA may know *which fields* a provider requires, but not how its HTTP authentication works.

## Two cache meanings
1. **Acquisition cache**: exists because the upstream provider/API requires or benefits from it. Owned at the
   provider boundary.
2. **Canonical/runtime cache**: exists so FPA/HA consumers share normalised state and searches. Owned by the
   common data layer.

A UI read must never fan out into one upstream request per entity/station.

## v0.12 code audit findings

### PASS — no Home Assistant dependency in provider modules
Static inspection found no `homeassistant` imports under `fuelpricesau.providers`.

### PASS — common repository is provider-neutral
Repository keys use provider/station/product identity and authoritative scope rather than endpoint/schema knowledge.

### FIXED — generic refresh logic assumed an incremental provider
The common refresh engine defaulted to a FuelCheck-like daily-baseline/incremental model. That is not valid for
snapshot providers such as SAFPIS. v0.13 introduces provider-supplied `RefreshPolicy`; the scheduler owns mechanics,
while the provider owns the reason/capability.

### ACCEPTABLE FOR NOW — top-level package re-exports provider classes
`fuelpricesau.__init__` imports concrete providers for convenience. This is packaging/API surface, not Core runtime
logic. Do not let it evolve into provider selection/behaviour in Core.

### REVIEW BEFORE LIVE QLD — QLD prototype combines snapshot acquisition contract and radius search
The current `providers/qld.py` is an evidence-backed prototype. Its backend returns a coherent snapshot and the
adapter performs radius filtering/normalisation. Before production QLD work, split upstream acquisition/caching from
common cross-provider radius/ranking where practical. Do not rewrite merely for layering aesthetics.

### REVIEW BEFORE LIVE SA — two SA-era modules exist
`providers/sa.py` and `providers/safpis.py` reflect different development stages. `safpis.py` is the official
specification-backed path. Do not carry duplicate SA implementations into a production package; consolidate after
CBS resolves the credential/licence model.

## Simplicity gate
A new abstraction is justified only when at least two providers or one explicit provider contract require it.
Provider quirks should not be promoted into Core merely to make adapters look uniform.

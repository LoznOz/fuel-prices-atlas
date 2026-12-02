# Provider validation test framework requirements

Status: required reusable test and acceptance design, with implemented numeric
and identity characterization starting coverage recorded below. The full
provider certification framework remains future work.

Apply the [permanent requirements](../requirements/PROVIDER_VALIDATION_AND_RECONCILIATION.md)
and future [provider interface scope](PROVIDER_INTERFACE_SPECIFICATION.md).
Build shared parameterised conformance cases with connector-owned fixture profiles
and documented exceptions. Preserve existing coverage; use synthetic or expressly
rights-cleared inputs. Private provider bodies cannot become repository fixtures.

| Reusable test family | Required evidence |
|---|---|
| Identity | Stable ID, namespace isolation, duplicate/ambiguous joins, ID reuse, no-ID limits; favourites, monitoring and history continuity |
| Coordinates | Type/range/non-finite/missing data, axis order, representation equivalence, documented precision, real location changes, ambiguity; no arbitrary threshold |
| Mutable metadata | Initial discovery, material/formatting changes, names/brands/ownership, timestamp ties, stale reversal prevention, detected-change provenance |
| Admission | Eligible and ineligible prices, all-row exclusion accounting, bounded row quarantine, snapshot-wide integrity rejection, usable degraded coverage |
| Receipts and persistence | Source hashes/indices, policy versions, canonical validation, atomic publication, partial/corrupt writes, restore and idempotent replay |
| Lifecycle | Restart, unload/reload/options changes, cancellation, overlapping work, replacement and late completion; no committed orphan metadata |
| Recovery | Deterministic versus transient failure, no futile requests, local replay and original expiry, consent/holds/cooldown, immutable charges and recovery budgets |
| Geography consumers | Identity reconciliation separate from radius/ranking, boundary and jurisdiction handling, directions provenance; no search-triggered request |
| Exceptions | Provider-specific evidence, approved scope, positive/negative/boundary cases; no assumed waiver |

Acceptance requires a per-provider matrix of pass/fail/not-applicable and untested
cases with evidence. A not-applicable result needs a semantic explanation, such
as a price response containing no second coordinate source. A passing generic
suite cannot conceal connector-specific gaps. Reuse existing lifecycle and
provider regression seams where valid; specify missing harness work in
[FPA-PROVIDER-01](../planning/FPA_PROVIDER_01.md) before implementation.


## Implemented reusable starting coverage — 27 November 2026

`tools/provider_validation/test_coordinate_representation.py` exercises shared
numeric policy types, bounds, symmetry, adjacent and beyond-adjacent values,
non-transitivity, near-zero/endpoints and decimal-context independence.
`test_identity_continuity.py` characterizes current projections and real saved
favourite/history evaluation under independent name, brand, coordinate and
precision changes across QLD, WA, NSW/ACT/TAS and NT. It includes alias duplicate
handling. These are regression/acceptance building blocks, not a completed
universal provider certification harness. Do not turn known-defect expectations
into future provider acceptance criteria: approved migrations must replace the
characterization outcome with demonstrated continuity and retained history.
VIC enforcement/restart/receipt/replay tests remain in
`tools/fpa_vic_01_investigation`. Private exact-body replays remain outside Git.


## Identity design specifications

`tools/provider_validation/test_identity_design_contract.py` is a non-production
executable specification using reviewed synthetic aliases. It demonstrates
compatibility outcomes, ambiguity/reuse/scoping, history preservation and abstract
commit boundaries. It also characterizes current settings-import alias gaps.
It neither implements automatic identity matching nor migrates user stores.
[FPA-IDENTITY-01](FPA_IDENTITY_01_DESIGN.md) lists the real persistence/lifecycle,
backup/entity/UI and fault-injection tests required before implementation acceptance.
Passing the specification model is not proof of real HAOS transaction durability.


## Implemented identity compatibility acceptance

`tools/provider_validation/test_identity_registry_runtime.py` exercises the actual
resolver, HA atomic Store, migration compatibility, cancellation/restart, corruption,
closed episodes, co-location/partial feeds, retained-body backfill, separate history
streams, duplicate guards, portable capsules, staged restore recovery, rollback,
admin boundaries and safe retirement. A synthetic future native-ID connector uses
the same production reconciliation contract. Preserve the earlier characterization
and design tests as evidence of the original failure mechanism; their raw-key
expectations are not acceptance criteria for resolved consumers.

`verify_retained_identity.py` takes an explicit private evidence index and emits
counts only. `verify_identity_ui.cjs` uses isolated synthetic Chromium/WebKit
contexts and blocks external routes. `benchmark_identity_registry.py` measures
actual HA Store costs at representative and expanded generated sizes.
Read the [implementation traceability](FPA_IDENTITY_01_IMPLEMENTATION.md).
Future onboarding must add connector-native positive/negative cases rather than
claiming full certification merely because the shared suite passes.

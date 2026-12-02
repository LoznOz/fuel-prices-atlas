# FPA-PROVIDER-01 development register

Current 3 December publication review: this is a dated engineering history and future-provider requirements register. Current Dev76 implementation and limited physical correction acceptance are described in the user guides and engineering register. Earlier pending-delivery statements below retain their historical scope; no entry grants live-use or public-distribution clearance.

27 November 2026: permanent provider validation/reconciliation requirements approved.
The full Provider Interface Specification and certification framework remain
future work; reusable coordinate and production identity tests are implemented. The approved VIC numerical policy is linked in the dated implementation
checkpoint below; the subsequently approved identity workstream is recorded below. The VIC correction at a5d2ad4807c16a725d0a0bffe1bfd2d5dcb18c07 is accepted at
offline technical verification level; live recovery, main integration and
consolidated Dev73 acceptance remain outstanding.

| Item | Status and acceptance requirement |
|---|---|
| Permanent cross-provider applicability | Required for every subsequently approved improvement; assess all existing connectors and carry approved requirements into future onboarding |
| Shared validation/reconciliation | Required wherever technically appropriate; map reused infrastructure and justify provider-specific exceptions |
| Provider development/acceptance | New providers must demonstrate compliance with the permanent gate before acceptance |
| Future Provider Interface Specification | Required scope recorded; concrete contract/API, versioning and migration design pending review |
| Reusable validation framework | Shared numeric/identity runtime coverage implemented; full connector certification remains pending |
| Coordinate policy | VIC representation correction accepted offline at a5d2ad4; QLD/WA identity compatibility is approved for offline implementation; no universal arbitrary tolerance |
| Existing provider reconciliation | Assess source semantics and all enforcement layers; preserve accepted evidence and disclose untested paths |

Authoritative requirements: [provider validation and reconciliation](../requirements/PROVIDER_VALIDATION_AND_RECONCILIATION.md).
Design records: [future interface](../development/PROVIDER_INTERFACE_SPECIFICATION.md)
and [test framework](../development/PROVIDER_VALIDATION_TEST_FRAMEWORK.md).
Implementation must preserve compliance, provenance, accounting, private originals,
expiry and owner gates. No live provider request, HAOS modification or packaging
is authorized. FPA-CLOUD-01 remains deferred and unauthorised.


## Approved coordinate correction checkpoint work — 27 November 2026

VIC opts into the shared binary64-neighbour representation policy; v2 admission
receipts and coherent-cache policy preserve original values and legacy semantics.
Reusable numeric conformance and cross-provider identity characterization tests
are implemented. Approved QLD/WA compatibility is implemented in the identity workstream below.
Full provider certification infrastructure remains future work. The approved policy and mandatory
continuity principles apply to future onboarding with evidenced exceptions.
Read [identity consequences and safeguards](../development/PROVIDER_IDENTITY_ASSESSMENT.md)
and the [coordinate decision](../decisions/FPA_COORDINATE_REPRESENTATION_01.md).
VIC final acceptance, main integration and Dev73 handover remain withheld.


## FPA-IDENTITY-01 — historical assessment and design

[Proposal and decisions D1-D5](../development/FPA_IDENTITY_01_DESIGN.md) completed
for owner review. Permanent durable-association/migration-safety requirements
recorded; common resolver/QLD compatibility/conservative WA adoption are proposed,
not implemented. Existing NSW/ACT/TAS, VIC and NT keys need no initial rekey.
Scope for Dev73 requires explicit implementation approval and completed rollback,
private migration preflight and combined acceptance. Existing user-data impact
counts are unknown until a separately authorised read-only inventory is supplied.


## FPA-IDENTITY-01 — approved bounded implementation

D1, D2, revised D3, D4 and D5 are approved. The
[implementation and acceptance record](../development/FPA_IDENTITY_01_IMPLEMENTATION.md)
supersedes the earlier design-only status and conservative D3 recommendation.
The shared production resolver, real HA Store regressions, future-provider native
profile scenario, source-bound alias backfill, consumer compatibility and UI-05A
are implemented for offline review. Full future-provider certification and live
installation acceptance are not claimed. Every new connector must declare and
verify its identity profile, metadata chronology, ID reuse/relocation policy,
source evidence, safe aliases, unresolved UX and data compatibility.
Names, brands, ownership, products, availability and prices are mutable; no exact
fuel-product-set requirement is allowed. Reuse common machinery where appropriate.
NSW/ACT/TAS, VIC and NT retain their native consumer keys with documented reasons.

## Shared Dev73 acceptance obligations

Future providers inherit the approved common validation and reconciliation
contract, persistent continuity profiles with justified exceptions, material
metadata awareness, concise HA entity naming, and reusable runtime acceptance
tests. Fuel sets, prices and availability remain mutable metadata. Every new
provider must also supply contextual Help and provider/conditional Help review
coverage under REV-HELP-01 and REV-HELP-01A. The broader Provider Builder and
extensibility implementation remain deferred.

## Permanent provider startup acceptance — DIAG-34–41

Every existing/future provider must integrate with shared independent startup
observability and demonstrate the [DIAG-34–41 contract](../development/ARCHITECTURE.md).
Declare meaningful provider-neutral restore/validate/migrate/reconcile/readback
phases and resource bounds. Report slow/outstanding work without inventing causes;
retain truthful committed/unconfirmed state and rollback precautions. No provider
may depend solely on an operational UI/coordinator or create requests for diagnosis.

Reusable acceptance must include representative persisted journals/caches and
identity states under disabled acquisition and concurrent Core startup, stalled
locks/workers, corrupt/incompatible/large input, interrupted migration,
cancellation/restart and reporting failure. Assert safe, bounded actual diagnostic
output with normal provider startup unavailable; preserve fail-closed essential
guards. Exceptions require evidence and review. Current Dev73 lacks this complete
architecture; [STARTUP-01](../development/ARCHITECTURE.md) records the design
and open approval. Broader provider-building work remains deferred.

### Implemented observer integration

startupopt1 applies private generation-scoped decoder reuse to VIC restoration
and QLD's equivalent build/prepare boundary, plus shared exact declaration/
admission receipt digest reuse. Provider rights, body integrity, provenance,
freshness, identity and publication controls remain independent checks. NT's
outlet-scope parse and prepared-price parse establish different guarantees;
WA XML restoration and NSW/ACT/TAS original/rebuilt dataset checks use different
representations/contracts. No equivalent memoisation was applied there without
a measured duplicate and a demonstrated shared trust boundary. Their existing
offline regressions remain required. New connectors should reuse this scoped
mechanism only for immutable identical inputs and retain untrusted-boundary
validation. See the [correction record](../development/ARCHITECTURE.md).


startupdiag1 provides a provider-neutral observation foundation; see the
[instrumentation record](../development/ARCHITECTURE.md).
New provider acceptance must declare trusted stage/provider metadata and exercise
populated restore, failed validation, interrupted writes, unavailable normal
runtime, lock/worker contention and logging failure. Diagnostic request counts
are invocation observations, never replacement provider accounting or evidence
of receipt/publication. Preserve admission and compliance gates and require
physical acceptance appropriate to the provider's storage and startup impact.

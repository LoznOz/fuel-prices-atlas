# Permanent provider validation and reconciliation requirements

Owner-approved process and acceptance requirements,27 November 2026. Applies to
all existing and future FPA service providers and international implementations.
VIC now implements the separately approved coordinate representation policy
linked below. Other numerical policies and identity migrations retain their
owner approval gates.

## Required development approach

For every subsequently approved improvement to station identity, coordinate
reconciliation, mutable station metadata, data admission, quarantine or recovery:

- Assess applicability across NSW/ACT/TAS, QLD, VIC, WA, NT and every other existing
  connector. Record applicable changes, unaffected paths and evidence gaps.
- Make the approved improvement a standard requirement for future connectors.
- Use common reusable validation/reconciliation infrastructure wherever technically
  appropriate. Avoid unnecessary provider-specific copies of the same rules.
- Respect verified provider semantics, data-use restrictions and source-specific
  identity, numeric representation, field ownership and update chronology.
- Justify, document and verify provider-specific exceptions. An exception must
  identify its source evidence, scope, owner decision and test coverage.
- Supply reusable regression and acceptance coverage for future onboarding.

Separate station identity, mutable location metadata, coordinate representation,
source integrity, price eligibility, geographic jurisdiction and search-radius
calculations. Do not infer that one universal distance tolerance is appropriate.
Do not invent distance thresholds without supporting evidence and approval.
Exact monetary arithmetic, original evidence, receipts, provider limits, privacy,
expiry, accounting and existing protected contracts remain in force.

## Provider development and acceptance gate

Before accepting a new provider or a materially changed connector, require:

1. A connector applicability/conformance assessment with verified identity scope,
   identifier stability/reuse limitations, coordinate source, units, axis order,
   datum/precision where documented, and unknown semantics clearly marked.
2. Explicit rules for duplicate/conflicting identity, mutable names/brands and
   locations, chronology, provenance, quarantine scope and usable/degraded data.
3. A shared-infrastructure mapping and justified, tested provider exceptions.
4. Consistent enforcement through decoding, admission receipts where present,
   canonical publication, persistence/restore, replay and recovery. Integrity
   equality is not a substitute for semantic geographic reconciliation.
5. Reusable conformance tests and provider-specific regression evidence, including
   deterministic failure prevention, original expiry and unchanged accounting.
6. Documentation, privacy/rights review, identified gaps and explicit acceptance.
   Unknown semantics or unverified exceptions cannot be represented as compliant.

The gate supplements provider compliance and established owner integration,
activation and distribution approvals. It grants no live access or release power.
Existing providers must be assessed when approved improvements are introduced;
this direction does not silently revoke accepted builds or authorize migrations.

## Related authoritative records

- [Architecture](../development/ARCHITECTURE.md#provider-neutral-boundaries)
- [Provider interface specification requirements](../development/PROVIDER_INTERFACE_SPECIFICATION.md)
- [Provider validation framework requirements](../development/PROVIDER_VALIDATION_TEST_FRAMEWORK.md)
- [FPA-PROVIDER-01 register](../planning/FPA_PROVIDER_01.md)
- [Mutable station metadata decision](../decisions/FPA_STATION_METADATA_RECONCILIATION_01.md)

The private coordinate investigation supplies evidence for proposed numerical
improvements. It remains outside source control and installation packages.


## Approved representation policy and continuity assessment

Apply [coordinate representation equivalence](../decisions/FPA_COORDINATE_REPRESENTATION_01.md)
where source semantics make it applicable; never infer a universal metre tolerance.
VIC implements the versioned policy. Single-point sources need no invented
catalogue/price comparison. The bounded QLD/WA compatibility workstream is subsequently approved;
use the [identity assessment](../development/PROVIDER_IDENTITY_ASSESSMENT.md) to
address saved associations, history and future metadata detection at onboarding.


## Persistent identity acceptance requirements — FPA-IDENTITY-01

All applicable existing and future providers must preserve durable consumer
associations through legitimate mutable metadata changes, keep original provider
identity/provenance distinct from consumer association, and avoid unrelated
catalogue changes rekeying existing stations. Stable provider IDs are preferred
where supported; no-ID providers require an explicit justified continuity strategy.
Prevent unsafe merges and disclose relocation, reuse or ambiguous evidence.

Existing data compatibility must cover saved references, favourites, history,
monitoring, duplicate prevention, HA entities and configuration, imports/exports,
restart, idempotence and rollback. Unknown aliases must not be silently mapped
or erased. Common reusable resolution and regression contracts are required
where appropriate; source-specific exceptions need evidence and verification.
These are permanent outcome requirements. The owner approved the bounded
[FPA-IDENTITY-01 implementation](../development/FPA_IDENTITY_01_IMPLEMENTATION.md),
including revised D3 automatic material WA metadata reconciliation. Existing and
future providers must pass reusable continuity, ambiguity, persistence, rollback,
consumer and mutable-product tests with justified provider-specific exceptions.
This approval grants no live access or unrelated identity migration.

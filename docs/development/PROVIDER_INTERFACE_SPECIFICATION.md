# Future Provider Interface Specification: required scope

Status: normative requirements for future specification work; no new executable
interface or validation algorithm is implemented by this document.

Apply the [permanent provider validation requirements](../requirements/PROVIDER_VALIDATION_AND_RECONCILIATION.md).
The future interface must let shared infrastructure consume connector-declared,
evidence-backed identity scope, source fields, coordinate semantics, mutable
metadata ordering, admission/quarantine and recovery policy. Keep provider-specific
wire decoding and verified restrictions in the connector. Share appropriate
semantic checks, decision evidence, persistence/replay validation and diagnostics.

Specify contracts for accepted, degraded/quarantined and snapshot-rejected data;
correlated provenance and stage/cause evidence; versioned policy/receipt handling;
atomic generation publication; restart and cancellation; unchanged expiry,
accounting and restrictions. Preserve original numeric values separately from
any approved geographic comparison or display projection. Do not conflate
canonical money arithmetic with floating-point geographic calculations.

Distinguish stable native identifiers from source generation and mutable fields.
Where no stable ID exists, require an explicit limited identity strategy and
ambiguity handling; proximity alone cannot establish identity. Unknown field
precision or update semantics must remain explicit. A specific numerical
comparison, relocation allowance, schema or migration requires its own review.

Every provider must map to the common contracts, document and verify exceptions,
and pass the [reusable validation framework](PROVIDER_VALIDATION_TEST_FRAMEWORK.md)
before acceptance. Track implementation in [FPA-PROVIDER-01](../planning/FPA_PROVIDER_01.md).


The approved [coordinate policy](../decisions/FPA_COORDINATE_REPRESENTATION_01.md)
provides a reusable representation primitive with explicit connector opt-in.
The future interface must keep identity matching and source-generation provenance
separate, expose documented coordinate anchors and policy versions, and reuse
consistent receipt/publication/restore semantics. See the
[identity assessment](PROVIDER_IDENTITY_ASSESSMENT.md) for migration gates.


[FPA-IDENTITY-01](FPA_IDENTITY_01_IMPLEMENTATION.md) supplies an approved implemented
resolution/legacy-alias compatibility baseline for the future interface. The future interface must
make durable association, source provenance and mutable fingerprints distinct,
require unique scoped resolution and preserve existing saved-data access.
Future connectors must declare native-ID scope, no-ID evidence, metadata ordering,
reuse/episode termination, and tested exceptions. Reuse the common registry and
acceptance tests wherever appropriate. Any material new migration still requires
owner approval. Mutable fuel sets cannot be a station identity equality test.

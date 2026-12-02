# Approved coordinate representation equivalence

Owner-approved implementation direction, 27 November 2026. Numerical policy
`binary64-adjacent-coordinate-representation-v1` is implemented in shared Core
`coordinate_representation.py`; VIC explicitly opts into this policy. No metre
threshold, coordinate snapping, price rounding or cross-provider migration.

## Comparison and justification

Require original int/Decimal operands, finite values, latitude [-90,90] and
longitude [-180,180]. Project each validated axis to IEEE-754 binary64, as used
by the existing geographic consumer. Two axes are representation-equivalent
when their projections are identical or immediate neighbours under nextafter.
Both axes must pass. Invalid types (including bool, float and string at this
source boundary), non-finite and out-of-range values fail before comparison.

The retained VIC pairs show adjacent binary64 projections, including decimal
text differences slightly larger than the binary spacing because independently
written decimal endpoints round into adjacent cells. Comparing an exact decimal
delta to one floating-point ULP would incorrectly reject some observed cases.
The policy therefore compares projections, not a decimal delta or arbitrary
geographic epsilon. It accepts only the same or neighbouring representation
cells. It does not assert physical precision, station identity or GPS accuracy.
Raw originals, coordinates, source hashes, indices and timestamps remain exact.
Monetary quantities and arithmetic do not enter this comparison.

This bounded relation is symmetric but not transitive. Never use it for fuzzy
identity clustering, namespace merging or chaining nearby points. VIC retains a
catalogue coordinate anchor when a subsequent accepted catalogue first differs
numerically. Later comparisons and material metadata events preserve that anchor
across restart; another neighbour step cannot gradually move the identity.
New versus prior station continuity also requires the established ID/address
and metadata chronology checks. Genuine location change or ambiguity remains
quarantined and requires its own policy/evidence, not this equivalence rule.
Initial acquisition creates no rename awareness. Coordinate-only representation
changes create an integrity watermark without a name/brand awareness event.

## Consistent enforcement and compatibility

VIC uses the same helper in station metadata selection, admission and persisted
continuity floors. Admission receipt version 2 declares this geography policy;
version 1 remains readable and retains its former exact numeric equality rule.
Unknown versions and mismatched policy/version pairs fail. Both original
coordinate tuples remain sealed in the receipt. Canonical Station coordinates
must still equal the exact selected catalogue float projection: changing a
canonical point to an adjacent value does not satisfy the receipt binding.
The exact codec, publication and query validators reuse receipt validation.

New coherent cache pointers mark `VIC.reconciliation.v2`. Restore/replay rebuilds
and validates original sources under the current policy; prior unmarked and
`VIC.mutable_metadata.v1` pointers remain supported. Their historical replay
counts remain immutable while bound sources are revalidated; current v2 counts
must match exactly. Unknown policies hold. Original envelope acquisition times,
expiry, journal events, request charges and failed recovery budgets are unchanged.
Fresh and expired local replay follows the existing tightly bound eligibility
and locking rules. Historical prices never become current by replay.

An old reader can safely hold on an unsupported policy or newly accepted
geometry. Consolidated installation/rollback acceptance must account for this
boundary; do not downgrade by rewriting receipts or accounting.

## Other providers and onboarding

Apply the shared semantic requirements and tests to all existing/future providers.
A connector must explicitly justify applicability using its source representation
and field ownership. Current QLD, FuelCheck and NT price rows supply no second
point; WA supplies a single RSS point. No comparison is manufactured for them.
Their mutable identity/fingerprint concerns are separately assessed in
[identity findings](../development/PROVIDER_IDENTITY_ASSESSMENT.md).
They are not blanket exceptions from identity continuity and metadata requirements.
Material identity migrations require owner review of aliases, collision handling,
history, saved associations, rollback, provenance and provider semantics.

[FPA-PROVIDER-01](../planning/FPA_PROVIDER_01.md) tracks adoption and the reusable
[validation framework](../development/PROVIDER_VALIDATION_TEST_FRAMEWORK.md).

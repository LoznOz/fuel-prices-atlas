# FPA station identity and mutable metadata

Owner-approved direction, 27 November 2026. Applies to all FPA providers and
countries according to each connector's documented semantics.

## Permanent identity rule

Names, brands and ownership are mutable provider-reported metadata. Changes
to these fields alone do not invalidate station identity. Independent physical
verification is outside FPA's responsibilities.

Use provider-native station IDs where the provider supports them, with address,
geography and other identity continuity checks appropriate to that source.
Keep original documents and provenance separate from derived display metadata.
Preserve saved associations and historical identity across metadata updates.
Initial discovery establishes a baseline, with no rename awareness event.

Prefer demonstrably newer metadata over older catalogue values. Preserve a
monotonic accepted metadata watermark so stale later downloads cannot reverse
accepted names or brands. Quarantine independently identifiable observations
when continuity, chronology or recognised-brand evidence is unresolved.
Canonical price, freshness, expiry, provenance, schema and coverage checks
still apply. Whole-snapshot integrity failures retain their own authority.
An accepted-record percentage cannot establish station identity.

## Victorian implementation

The retained Fair Fuel Open Data API specification v1.0, dated 7 October 2025,
describes station IDs as unique station identifiers and names as display
values. Sections 7.4.2 and 7.5.2 distinguish station/brand identity fields,
geography, contact information and record-change timestamps. It does not
establish lifetime ID non-reuse or a general cross-endpoint precedence rule.
The following precedence is an explicit approved FPA policy over that evidence.

The exact adapter compares the same unique station ID, nonempty normalised
address, and exact valid coordinates. Names are compared using Unicode NFKC,
case folding and collapsed whitespace solely to classify material display
changes. Native IDs and original source strings remain exact.

The newer record-change timestamp selects metadata only within genuine,
chronologically consistent acquisition envelopes. A newer embedded record
also requires a price acquisition at least as recent as the catalogue
acquisition. Both timestamps must be within their respective acquisition
finish times. Equal-time contradictory name/brand values are unresolved.
The selected brand must exist in the validated brand catalogue.
Phone changes may follow the selected record without being rename events. Recognised brand-label changes use the brand-catalogue acquisition order and retain that catalogue hash separately from the station source.
These rules derive canonical display metadata without rewriting either body.

The original exact price and admission receipts retain their source quartet,
indices, quantities, timestamps, coordinates and namespace evidence. Integration
consumer keys anchor their existing VIC source namespace through subsequent
reference generations. Internal exact receipts continue to identify the actual
reference generation. This preserves favourites and monitor keys while keeping
provenance explicit.

Unresolved metadata and older metadata reversals are observation exclusions
with bounded diagnostics. A completely unusable otherwise-available snapshot
is rejected. When metadata is the recorded cause of such a rejection, recovery
requires diagnosis rather than another identical price request. Existing
normal catalogue maintenance still obeys all operation floors, consent,
budgets, cooldowns and server restrictions.

## Generation-bound metadata state

The VIC coherent-cache pointer may add station_metadata and identity_namespace
fields. Existing pointers remain readable. Metadata records are immutable,
bounded to one latest event/watermark per changed or quarantined known station rather than a history
entry per price. Each records the old/current name and recognised brand,
provider record-change time, FPA detection time, original body hash and row
index. Initial metadata drift can establish a watermark with awareness false.
Normal formatting differences do not restart awareness.

Metadata records retain the established address and coordinates across reference changes. Quarantined or temporarily missing known stations preserve that continuity watermark. Metadata and the source generation share the append-only finish commit.
Failed validation or interrupted publication cannot commit metadata alone.
Refreshes retain the latest event until another material change. Watermarks
continue independently of the future UI visibility period so hiding an
indicator cannot permit stale identity presentation. This state is private
provider-derived metadata and follows source-specific retention and rights.

The revised local replay accepts only the previously recorded missing-station
or brand-conflict rejection classes with exact journal, receipt, body and
reference bindings. It preserves reservation accounting and attempt history.
Expired validation may create an immutable historical recovery receipt, while
expired prices remain outside current results. For historical brand-conflict recovery,
resolving the deterministic validation hold does not replenish failed recovery
attempts: the budget remains anchored to actual successful price publication.
Request 37 therefore retains two used attempts and one remaining across restart.

An older installed NT2 reader cannot validate a newly accepted metadata
disagreement using its former fatal rule. Downgrade may therefore enter a
safe validation hold. The original bytes and event history are retained.
The consolidated Dev73 installation and rollback procedure must account for
this policy compatibility boundary.

## Provider scope and change awareness

VIC now implements the revised reconciliation. Other connectors retain their
own source-specific joins and validation. Apply this principle to their future
changes after reviewing their native identifiers and timestamp semantics.
A VIC precedence rule is not evidence about another provider.

[Dev73 UI-05A](../development/ARCHITECTURE.md)
defines the deferred presentation. Metadata changes are normal events and
must not generate fault notifications or increment operational issue counts.
Capture changes during acquisition processing. Searches read accepted state.


## Approved coordinate representation amendment — 27 November 2026

The [versioned coordinate policy](FPA_COORDINATE_REPRESENTATION_01.md) supersedes
exact numeric coordinate equality for representation-equivalent VIC values.
Genuine location changes and identity ambiguity retain quarantine. Preserve the
catalogue coordinate anchor across equivalent updates and metadata events.
All other mutable metadata, provenance and acceptance requirements remain.

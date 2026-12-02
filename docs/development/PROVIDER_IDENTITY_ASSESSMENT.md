# Provider identity continuity assessment

Historical defect characterization is preserved below. The subsequently approved
[identity implementation](FPA_IDENTITY_01_IMPLEMENTATION.md) supersedes the
QLD/WA raw-consumer failure outcome through a compatibility resolver; it does not
rewrite native source keys or unnecessarily rekey other providers.

27 November 2026. Authored offline characterization of existing projections and
real favourite/history evaluation; no identity migration or changed provider
policy. Original private provider evidence remains outside Git and packages.

| Provider | Reproduced behaviour under independent name, brand, coordinate and coordinate-precision mutations |
|---|---|
| QLD | Every station catalogue content change changes its hash namespace. Even a stable native SiteId no longer matches a saved favourite. Changed station names, brand IDs, coordinates or numeric formatting reproduce this. A change elsewhere in the catalogue also changes the common namespace by construction. |
| WA | Name, coordinate or numeric precision changes alter the content-derived station ID. Saved favourites stop matching. Brand label alone is not an ID input and stays matched in the scenario. No native station ID is supplied by this RSS binding. |
| NSW/ACT/TAS | Name/coordinate/precision changes alter provisional fingerprints, while current consumer favourite keys use provider/domain/code/product and remain matched. Brand alone is not a fingerprint input. ACT is the NSW-side source domain, not a fabricated separate API selector. |
| NT | Stable outlet identifiers and the consumer namespace retain favourite matching for each mutation. The tests also show a materially changed valid location is accepted with the same ID; continuity is assumed by this existing path, not independently established as lifetime identity. |

## Consequences established by code and regression scenarios

The reusable matrix calls actual provider projections, monitor-model identity
and duplicate-favourite rules, and PriceMonitors.evaluate. QLD/WA saved favourites
are not deleted, but their current row becomes no_eligible_price after the key
changes. Their stored observed history is retained; new samples stop attaching.
Saving the renamed alias can evade the duplicate guard and create a second
logical favourite with a new history. Existing history may still age out under
its unchanged retention policy; no evidence is erased by this assessment.

NSW/ACT/TAS and NT remain matched and append subsequent observations in the
scenarios. A changed provisional fingerprint is not by itself proof that the
current consumer lost a favourite. Low-level provisional identities can still
split in consumers that use the full fingerprint; no such loss is claimed for
the current saved favourite path.

Configured radius/cheapest/nearest Price Monitors query origin/fuel/radius, not
a saved native station key, and are not inherently disconnected by these key
changes. Favourite-specific monitoring is affected as described above. Sensor
unique IDs derive from resource/configuration item IDs and rank; the tested
station key churn does not by itself recreate registry entities. A favourite
entity can remain present while its current value becomes unavailable. Recorder
entity history and private station-observation history are distinct.

Current-generation provider replacement does not automatically imply duplicate
simultaneously active stations. Confirmed duplication here is the saved-alias
case. Concurrent or real-world duplicate provider records, physical ID reuse and
actual installed favourite loss are not established by these authored scenarios.

VIC has the approved generation-bound metadata awareness state. Other connectors
do not yet implement that state machine. Their missing equivalent rename/brand
tracking is an implementation gap against the permanent future requirements,
not proof of an existing false HA fault notification. Key churn could make a
future naive detector misclassify a rename as initial discovery; stable IDs alone
could make it join a reused ID. Both require onboarding regression coverage.

## Retained evidence and limits

The earlier scoped offline review inspected retained NSW/TAS, QLD, WA and NT
response shapes and coordinate validity. Price bodies outside VIC do not supply
coordinate pairs requiring this new comparator. Two retained NT catalogues have
214 common IDs with unchanged coordinates, with 26 older-only IDs; this is not
permission to retire stations. No ACT original was available. No live favourite,
entity registry or current provider endpoint was inspected. The regression
scenarios establish reproducible mechanisms, not observed owner data loss.

## Proposed safeguards requiring owner decision

- QLD: consider a stable provider-scoped SiteId consumer namespace, retaining
  source-generation hashes solely as provenance. Inventory saved references and
  migrate explicit aliases atomically; handle conflicting/reused IDs and prevent
  old/new favourites duplicating. Preserve histories and rollback mappings.
- WA: first establish whether a trustworthy native identity is available under
  the approved provider contract. Otherwise design a conservative, explicit
  alias/continuity strategy; names, proximity or address alone cannot prove
  identity. Preserve ambiguity and never silently merge historical outlets.
- FuelCheck: retain stable consumer code keys and separate mutable fingerprints
  used for evidence/classification. Assess every lower-level consumer before
  changing provisional identity or geography-cache keys.
- NT: preserve stable consumer keys, but design provider-evidenced relocation/ID
  reuse and mutable metadata tracking safeguards. Do not infer lifetime ID reuse
  rules from two unchanged catalogues.

No proposed migration is implemented. Require before/after saved-key inventories,
collision/alias tests, non-destructive history continuity, classification cache
invalidation, diagnostics, versioned storage, interrupted migration/restart and
rollback evidence. Apply the same reviewed approach to future providers through
[FPA-PROVIDER-01](../planning/FPA_PROVIDER_01.md).


## FPA-IDENTITY-01 follow-up — 27 November 2026

The owner accepted VIC checkpoint a5d2ad4807c16a725d0a0bffe1bfd2d5dcb18c07
at offline technical verification level. Its runtime remains unchanged. The
[persistent identity design](FPA_IDENTITY_01_DESIGN.md) now inventories consumers,
legacy configuration/alias stores, backup/import gaps and a compatibility-first
migration proposal. This is assessment/design only; owner approval is required
before a production resolver, identity migration or material WA matching policy.
Live recovery, main integration, final VIC acceptance and Dev73 handover remain open.

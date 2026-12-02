# FPA-IDENTITY-01 persistent station identity correction design

Historical design version 0.1, 27 November 2026. The original assessment below
is preserved as design history. Its implementation boundary and conservative D3
recommendation were superseded by the owner approval of D1, D2, revised D3, D4
and D5. The [current implemented contract and traceability](FPA_IDENTITY_01_IMPLEMENTATION.md)
are authoritative for this workstream. Statements below about unimplemented
features or pending implementation authority describe the earlier assessment.
Baseline: a5d2ad4807c16a725d0a0bffe1bfd2d5dcb18c07. The owner accepts its VIC
metadata and coordinate corrections at offline technical verification level.
Live VIC recovery, main integration and consolidated Dev73 acceptance remain open.

## Recommendation

Introduce a shared identity resolution/compatibility layer for affected QLD/WA
consumers, keeping native source identities and original evidence separate from
persistent consumer associations. Preserve existing favourite/item/entity IDs
and historical streams. Do not replace all stored five-element identity arrays.
Leave resilient NSW/ACT/TAS, VIC and NT consumer keys unchanged in the first phase.
Recommend including the bounded correction in Dev73 after owner design approval;
do not combine it with a wholesale provider or global identity migration.

For QLD, use the provider-scoped native SiteId with a separate continuity episode,
not a catalogue content hash, as the identity reference. Use a persisted local
opaque handle for affected station associations and their proven legacy aliases.
The generation hash remains acquisition/provenance evidence. Native IDs must
remain exact; casting arbitrary strings, trimming or dropping leading zeros is
not an identity repair. A native ID is not proof of lifetime non-reuse.

For WA, the reviewed RSS binding supplies no stable station ID. Allocate a local
handle and retain exact content-derived IDs as aliases after continuity is
established. Initially automate only unchanged identity-bearing metadata and
insignificant formatting/approved coordinate representation equivalence with
unique, non-conflicting evidence. A new name, changed address or genuine point
change cannot be joined solely by distance, address, brand or disappearance from
a partial feed. Hold materially changed ambiguous records for explicit alias
review, while independent prices and historical references remain usable.
This supports legitimate changes without promising that every no-ID rename can
be inferred. Physical rebranding verification is not required; ambiguity is
about record association, not whether a provider-reported new name is true.

A more automatic WA physical-site-continuity profile is a separate owner decision
requiring documented source semantics, unique temporal association, collision
and co-location evidence, and negative tests. Feed absence is not retirement.

## Current mechanism and consumer inventory

The [previous assessment](PROVIDER_IDENTITY_ASSESSMENT.md) and existing synthetic
matrix establish the following mechanisms. These are reproducible source
behaviours, not evidence that the owner's live favourites have been lost.

| Provider | Current persistent-consumer consequence | Proposed first-phase treatment |
|---|---|---|
| QLD | `qld_fpps.sites.v1.<catalogue hash>` changes for every reference body change, including unrelated station additions or numeric formatting; stable SiteId no longer matches old favourites | Qualified SiteId/episode reference and legacy-generation aliases; preserve original declaration namespace |
| WA | Hash of name,address,suburb,str(Decimal latitude/longitude) changes for names, points and precision; brand label alone is not an input | Local persistent handle; evidence-based aliases, no unsupported native-ID claim |
| NSW/ACT/TAS | Provisional fingerprints include names/address/coordinate strings, but current saved keys use provider/domain/code/product and remain matched | No rekey; retain fingerprint as mutable evidence/classification cache identity; ACT remains NSW-side domain |
| VIC | Reviewed consumer namespace anchor preserves associations through accepted reference refreshes; coordinate/metadata policies are accepted offline | No change to verified correction; later resolver adapter must preserve existing keys and receipt semantics |
| NT | Fixed outlet namespace plus exact outlet ID preserves associations across metadata changes | No rekey; separately assess material moves/reused IDs before adding new continuity policy |

| Consumer or store | Current behaviour and required integration |
|---|---|
| Favourite configuration | `monitor_model.identity` saves provider/domain/code/native-fuel/canonical-fuel; favourite_key omits native-fuel. Keep item IDs, labels, retention and legacy arrays readable; resolve station identity before matching |
| Favourite values/history | PriceMonitors.evaluate indexes raw legacy keys. QLD/WA aliases stop matching; old samples remain but new samples stop. Resolve both sides uniquely before observe; never fabricate a price or gap for an unresolved alias |
| Duplicate prevention | favourite_save and settings imports use current keys. Renamed QLD/WA alias can be saved again under another item ID. Compare resolved station plus canonical fuel; keep existing duplicate histories accessible |
| Edit operations | monitoring.mutate rejects a changed identity for an existing favourite ID. Identity migration cannot be disguised as an ordinary UI edit |
| Existing alias archive | Separate `_favourite_aliases` Store preserves prior duplicate favourite IDs/points and maps entity aliases to a primary. Its normal expiry/removal rules are not a station-identity migration ledger. Inventory and preserve it; do not reuse its pruning as migration cleanup |
| Radius Price Monitors | Query origin/fuel/radius, not a selected station identity; no inherent disconnection. Preserve origins/config IDs and ranking; resolved station references must not change eligibility or acquisition |
| HA entities/Recorder | Unique IDs use installation resource, configuration item and rank. Preserve item IDs and entity registry links. Current favourite entities can remain but become unavailable; source key churn does not itself recreate them. Recorder history is distinct from the private observed-price stream |
| Station details/cards | JS stationKey is the legacy five-element array; details/focus/expanded state can reset after rekey. Dialog currently closes on changed row content even with stable key. A stable reference alone does not fix every refresh UX issue |
| Details without price/directions | favourite_locations uses provider/domain/code; rekey can remove destination fallback even when catalogue data exists. Resolve legacy references, then revalidate current permitted native record and destination; do not weaken coordinate/provenance guards |
| Lookup/paging/classification | station_fingerprint keys lookup rows; content changes can invalidate transient selections and page revisions. Preserve freshness/generation checks; identity stability must not freeze stale row metadata or geography classification |
| Portable settings | Version-1 exports include favourites, not observed history or an identity ledger. Same favourite ID/new key is a conflict; a different ID/new key can be added. Add resolver-aware preview/duplicates and a separately versioned, scoped compatibility export; do not claim existing YAML is a complete history recovery backup |
| UI-05A | Only VIC has the reviewed persisted metadata-change tracking. Future provider tracking must use resolved station/episode, seed initial discovery without awareness, retain provider/detection times, and treat normal changes as informational. Alias confirmation alone is not a verified historic rename event |

Sources: [snapshot identity](../../custom_components/fuel_prices_atlas/provider_snapshots.py),
[consumer projections/lookups](../../custom_components/fuel_prices_atlas/multi_consumer.py),
[favourite model](../../custom_components/fuel_prices_atlas/monitor_model.py),
[coordinator/alias stores](../../custom_components/fuel_prices_atlas/monitoring.py),
[entity identity](../../custom_components/fuel_prices_atlas/monitor_sensor.py),
[settings import](../../custom_components/fuel_prices_atlas/settings_backup.py),
and [panel keys/details](../../custom_components/fuel_prices_atlas/fuelcheck_panel.js).

## Proposed shared contract and data boundaries

Use one reusable resolution contract, not independent matching in favourites,
directions, backup and metadata tracking. Connector policy owns native identifier
scope, representation, coordinate semantics and chronology; common code owns
unique resolution, alias integrity, generation publication and diagnostics.

Required conceptual records (names/schema are not final API approval):

- Station handle scoped to the installation and verified provider identifier
  namespace, with an explicit lifecycle/continuity episode. It must not encode
  mutable name, brand, coordinates, fuel or catalogue hash.
- Native association and immutable source-generation reference, including source
  hashes/indices and valid evidence intervals where known. Keep these exact.
- Legacy alias with its full typed key, provenance, source scope, decision and
  bounded validity. One key cannot silently map to two episodes. Do not guess
  a validity interval from filesystem times or carry historic prices forward.
- Versioned registry generation, decision policy, predecessor/plan digest and
  supported reader range. A checksum is integrity evidence, not provider identity
  proof or authentication. Store under existing private protected storage rules.
- Resolution result: unique match, unresolved, or ambiguous, with bounded reason
  and correlated evidence. Permissions/expiry are checked independently after
  resolution; a match never authorises provider use or data publication.

```mermaid
flowchart LR
  A[Validated native records and original provenance] --> B[Connector continuity evidence]
  C[Saved legacy references] --> D[Shared versioned alias resolver]
  B --> D
  D --> E[Unique persistent consumer reference]
  D --> F[Unresolved or ambiguous association held]
  E --> G[Favourites, history, details, duplicate checks and awareness]
  E --> H[Unchanged permission and price eligibility gates]
```

Do not use coordinate equivalence as fuzzy clustering. Preserve the approved
coordinate anchor, provider ID scope and non-transitive comparison boundaries.
Changes beyond representation equivalence are not authorised by this design.
A genuinely relocated/reused ID needs a provider-evidenced continuity decision;
create a separate episode when identity breaks. Old historical samples stay with
their original episode. If a timeless old key could refer to multiple episodes,
hold its match rather than attach it automatically to the newest outlet.

## Compatibility-first migration proposal

1. **Read-only preflight.** Inventory monitor config, history, alias archive,
   installation/resource identifiers, current and retained reference generations,
   settings-export versions and affected consumers. Produce exact counts and a
   dry-run plan with conflict reasons and hash-bound recovery coverage. The owner
   has not supplied or authorised inspection of live identity stores in this
   task; counts of actual impacted owner favourites are unknown.
2. **Establish evidence.** For QLD verify typed legacy namespace/hash, native
   SiteId and retained reference association. Missing old generations or possible
   ID reuse stays unresolved unless supported by an explicit reviewed decision.
   For WA only evidenced unique aliases enter the plan. Never strip a hash and
   join by the remaining text alone. Preserve all unverifiable old references.
3. **Prepare a sidecar generation.** Keep version-1 favourite arrays, item IDs,
   histories and existing alias archives unchanged. Stage the reviewed mapping
   and integrity manifest in a separate private namespace. Old and new references
   can resolve to one handle without rewriting historical source records.
4. **Verify and commit.** Use immutable generations and one atomic committed
   pointer under a shared lock/generation token. Validate source/consumer config
   revisions immediately before commit. Publish the complete resolver generation
   atomically; a reader sees old or new, never half a mapping. Do not assume that
   multiple independent HA Store saves form one transaction. Abandoned staging
   remains inactive and is reviewed under housekeeping, not erased on startup.
5. **Compatibility operation.** Consumers resolve both saved keys and current
   records through the same committed generation. Keep native identifiers and
   canonical receipt coordinates/provenance untouched. Add a consumer reference
   to projections rather than replacing native fields. Persist a new favourite's
   necessary alias before saving its configuration; interrupted saves can leave
   an unused alias, not an unrecoverable favourite. Reject mutations on an unknown
   resolver version, but preserve independent core pricing where safe.
6. **Conflict-safe history access.** Preserve every favourite/entity ID. Existing
   duplicate aliases may read the same resolved outlet but retain distinct sample
   streams. Prevent new duplicates; offer an explicit reconciled view with source
   stream labels. Do not destructively concatenate same-time conflicting prices,
   delete duplicates or redirect entities to a chosen primary automatically.
   Normal retention remains governed by existing rights and owner settings; any
   temporary migration retention change requires its own authority.
7. **Restart and repeat.** Prepared-but-uncommitted generations do not activate.
   Committed generations reload only after checksum/schema/source binding checks.
   Re-running the same plan returns the same handles and aliases without adding
   events or resetting budgets. Concurrent config edits invalidate the old plan;
   incomplete/corrupt states hold the affected resolution and retain diagnostics.
8. **Rollback and export.** Preserve the pre-change software/config/registry
   manifest and subsequent history. Reverting the compatibility pointer does not
   delete new data; temporarily missing matches under the old reader are disclosed.
   An old reader must not mutate an unsupported new identity generation. A true
   downgrade may need a compatible reader or explicit export/reconciliation;
   restoring stale whole config files would lose post-upgrade edits/history.
   Version portable alias export separately, qualify installation/source scope,
   validate target bindings and preview ambiguity. Unknown provenance on another
   installation cannot silently become a trusted station match.

No actual migration is performed. The pointer protocol is a proposal; executable
specification tests simulate its boundaries, not real power loss or HAOS atomicity.
The existing atomic-write/locked-store implementations must be exercised during
implementation with interruption and concurrency injection before acceptance.

## Security, CPU, memory and retention

No provider request, geocoding service, credential copy, background service or
browser tracking is required. Treat station mappings and historic associations
as private provider-derived data under existing access and source-rights checks.
Do not log raw aliases, precise points or history in normal diagnostics. Validate
user/import alias requests server-side against scoped evidence, not a client-
submitted stable token alone. A malicious alias must not expose another user's
favourites or bypass provider permissions.

Build/index accepted mappings once per generation, O(N+A), with dictionary lookup
for consumers. Do not parse source bodies or scan all station histories on every
search. Keep one handle/episode per supported outlet, bounded latest metadata and
only required persisted legacy aliases. In particular, do not persist every QLD
catalogue-hash/station combination on every refresh: retain referenced favourite,
archive/import/migration aliases; current unreferenced keys resolve from verified
current generation evidence. Episode/tombstone pruning needs referential and
provider-rights review; no unbounded diary or unattended deletion is proposed.
Memory is O(N+A), storage proportional to retained episodes/aliases and small
manifests; exact production bytes/peak memory and timings require implementation
benchmarks. Existing retained samples (1,806 QLD sites and 455 WA feed items) are
sizing inputs, not guaranteed provider maxima. No production performance result
is claimed for this design-only task.

## Verification and delivery scope

Existing provider characterization exercises actual projections, duplicate checks
and PriceMonitors.evaluate. The new design-contract cases use reviewed synthetic
aliases to show existing five-field config/history can stay unchanged while a
future resolver can link observations. They cover ambiguity, reuse, cross-scope
isolation, idempotence, and old/new-only transaction visibility. They contain no
automatic WA matching algorithm and no production resolver.

Implementation acceptance must add all of the following:

- Real ledger persistence/corruption/unknown-version, interruption at every write,
  reader/unload/reload/options changes, cancelled writes, concurrent favourite
  edits, provider response replacement, and migration replay/rollback tests.
- Full old/new favourite, history and alias inventories; same-time contradictory
  streams, current retention boundaries, renamed alias duplicate rejection,
  settings import preview, cross-install restore and missing source evidence.
- Name/brand/precision changes, unrelated QLD additions, true moves, co-located
  outlets, multiple candidate aliases, ID reuse, missing/partial feeds and no-ID
  provider collisions. Preserve existing provider identities unless required.
- Stable configuration and HA entity unique IDs/Recorder continuity, station
  details/focus/directions, generation freshness, saved-location independence,
  UI-05A initial/changed/ambiguous states and accessible review UX.
- Existing VIC canonical receipts, expiry, restart, recovery budgets/accounting,
  credential/privacy/compliance checks, unaffected providers and no search-
  triggered provider requests. Use offline fixtures and rights-cleared inputs.

Estimated implementation scope, before private-data preflight: a medium-to-large
integration change across one shared registry/resolver module group, two affected
provider adapters, and approximately 8-12 consumer/configuration/frontend paths.
These are scope estimates, not promised file counts or delivery times:

| Work package | Relative scope and dependency |
|---|---|
| Shared resolver, immutable ledger and capability gate | Large; must establish fault/concurrency/rollback contracts first |
| QLD typed-ID compatibility | Medium; depends on old-generation evidence and shared resolver |
| WA conservative continuity and alias review | Medium to large; largest semantic/UX uncertainty, no automatic material matching implied |
| Consumer, history and portable backup compatibility | Large; all matching/write paths must agree before enabling mutations |
| Integration verification and performance | Large; focused provider lanes plus affected shared regressions and fault injection |

Missing source evidence and broader automatic WA matching can materially expand
the work. A QLD-only shortcut must still cover every consumer and imports; it is
not safely just a namespace string replacement.

Recommend a gated Dev73 workstream: approve the common compatibility contract,
QLD persistent matching and conservative WA representation/alias handling first;
keep automatic material WA rename/relocation and unrelated resilient-provider
rekeys outside that bounded implementation. Require completed migration and
rollback evidence before installable Dev73 acceptance. Preserve all accumulated
UI/UX/diagnostics/notification requirements and UI-05A; do not let this proposal
imply permission to build, install or activate a provider.

## Material owner decisions before implementation

D1: Approve the shared compatibility sidecar and stable consumer reference contract
with native fields, existing favourite IDs and histories preserved.

D2: Approve QLD typed SiteId/episode resolution and evidence-bound legacy aliases;
choose explicit review for missing-generation or identifier-reuse ambiguity.

D3: Approve conservative WA local handles with automatic representation/formatting
continuity only, and reviewed material aliases; a more automatic physical-site
identity policy requires separate evidence and approval.

D4: Approve non-destructive duplicate-history compatibility and a versioned
backup/rollback capability gate; no silent primary selection or series merging.

D5: Approve inclusion/scope and delivery sequencing within consolidated Dev73.
No identity implementation or migration may start based on this assessment alone.

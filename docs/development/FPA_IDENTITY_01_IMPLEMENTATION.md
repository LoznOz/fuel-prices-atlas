# FPA-IDENTITY-01 implementation and acceptance record

27 November 2026. Approved bounded Dev73 workstream, implemented on a dedicated
private development branch. D1, D2, revised D3, D4 and D5 are approved. This
record supersedes the earlier design-only status and conservative D3 in the
[preserved assessment](FPA_IDENTITY_01_DESIGN.md). Offline technical verification
is distinct from consolidated acceptance, authoritative integration and installation.

## Implemented contract

`station_identity.py` owns common pure reconciliation and validation;
`identity_registry.py` owns owner-scoped atomic persistence and compatibility;
`identity_evidence.py` reads retained local source generations without transport.
Policy/schema is `fpa.station-identity.v1`; new consumer references use
`[provider, fpa.identity.v1, opaque_handle, native_fuel, canonical_fuel]`.
Native provider fields and original bodies remain unchanged. A local handle is
random and excludes mutable names, brands, locations, products and catalogue hashes.

An owner resource has one private HA Store payload containing the current
complete registry and one predecessor, scope, version and SHA-256 integrity
manifest. A checksum detects inconsistency; it does not authenticate imported
provider claims. Unknown schemas, corrupt payloads, unsupported scope, capacity
faults or unconfirmed writes hold mutations and retain evidence. Existing native
price eligibility, permissions, provenance, expiry and exact monetary arithmetic
remain independent. Association uncertainty does not quarantine independent prices.

```mermaid
flowchart LR
  A[Validated source records and retained generations] --> B[Connector continuity evidence]
  C[Saved favourites and archive references] --> D[Shared compatibility resolver]
  B --> D
  D --> E[Prepared complete registry generation]
  E --> F[Atomic private HA Store commit and readback]
  F --> G[Committed immutable resolver view]
  G --> H[Favourites and separate history streams]
  G --> I[Details, duplicate prevention and UI-05A]
  D --> J[Ambiguous association retained for admin review]
  K[Independent permission and price eligibility] --> H
  K --> I
```

## D1 — Shared compatibility resolver

The implemented policy separates source-generation identity, persistent consumer
association and mutable metadata. Shared profiles declare native-ID continuity,
no-ID site evidence or existing resilient consumer keys. Generation indexes are
built during metadata processing; searches read the committed view without source
parsing or writes. The coordinator serialises configuration changes; a shared
owner lock serialises registry readers/writers across replacement instances.
Source/configuration generation checks discard stale work. Each query pins one
committed resolver view; paging revisions and response-generation tokens include
identity status/revision. A concurrent alias commit invalidates the response with
the existing HTTP 409 freshness mechanism even if the price snapshot is unchanged. Late unloaded owners
cannot publish; cancelled saves are drained before replacement readers load.
Checksums, capacity serialization and normal reconciliation execute in workers.

Original native fields, point representations and provenance remain in source
records. The registry retains the anchored point and its source hash separately
from the accepted metadata watermark. Comparison reuses the approved coordinate
representation primitive, not a geographic metre threshold or transitive clustering.

## D2 — QLD continuity episodes

The scoped native SiteId resolves to a local handle within an uninterrupted
verified continuity episode. Unrelated catalogue changes, material name/brand
changes and equivalent point representations do not change that handle. The
station reference catalogue supplies identity even when no fuel price is usable.

A saved content-derived namespace is recognised only through its exact verified
reference generation, or an established committed binding. The backfill reads
existing routine journal caches and legacy finite-grant snapshot chains; it never
strips a hash and guesses from SiteId text. Missing, corrupt or ambiguous evidence
stays unresolved. Explicitly reopening association review retries local evidence;
it makes no provider request.

An episode is the uninterrupted association of a scoped native identifier with
one continuing outlet. Missing/partial feeds, fuel range changes and temporary
unavailability do not end it. A genuine site discrepancy pauses automatic
association. An explicit reviewed separation ends the previous episode and
allocates a new handle. Existing favourite bindings remain pinned to the ended
episode, including when a timeless native alias is reused. They cannot silently
start sampling the new outlet. A separate favourite is required for that outlet.
A reviewed continuing relocation can retain the handle with explicit location
confirmation and retained previous-site evidence. Physical ownership continuity
cannot be inferred from an ID alone.

## Revised D3 — WA material metadata continuity

WA has no verified stable native outlet identifier in this RSS binding. A unique
normalised address and approved representation-equivalent anchored point, with
ordered provider acquisition evidence and no conflicting association, retains a
local handle. This automatically supports material provider-reported names and
brands. It does not require independent physical rebranding confirmation.
Names, brands, ownership, products, availability and prices are mutable. Fuel
sets are absent from the identity comparison; equal fuel-product ranges are never
required. An unchanged point/address with a legitimate fuel range change remains
eligible for reconciliation.

Contradictory co-located outlet records, multiple matching handles, equal-time
material conflicts and genuine moves require review. A partial later feed cannot
silently clear an established co-location ambiguity. Older metadata cannot revert
a newer watermark. Missing brand data does not erase a known brand or assert an
unverified current brand; disclosures distinguish unavailable/current information
from last reported metadata. Formatting changes update accepted metadata without
creating rename awareness. Initial discovery and first supplied brand establish
a baseline rather than a change event. No absence-based retirement or fuzzy
location/name-only automatic merge is implemented.

## D4 — Existing user data, restore and rollback

Favourite item IDs, configuration resource IDs, historical sample streams,
existing HA unique IDs and the separate favourite alias archive remain intact.
Compatibility is a sidecar transaction; it does not rewrite provider evidence or
old history samples. Existing duplicate favourite histories remain independent;
new duplicate saves/imports compare resolved station plus canonical fuel.
Manual associations do not concatenate streams or silently choose a history primary.

Version-1 settings remain readable. Version 2 adds only active favourite
compatibility claims and station-change preferences. Portable claims are checked
against locally trusted evidence before association. Unknown claims remain pending
and preserve their favourite; newly available retained evidence can resolve them.
A forged checksum alone grants no authority. Strict capsule field validation
rejects private extra fields. Exports omit provider bodies, credentials, archives,
price history and acquisition authority. The existing 64 KiB settings limit and
strict YAML/tag/depth/duplicate-key protections remain.

Registry association is durably saved before a referencing configuration restore.
The existing staged settings recovery journal completes interrupted restore on
restart; repeated equivalent imports do not write new registry generations.
Rollback restores the predecessor's associations with a new monotonic revision,
retaining current configuration and subsequent histories. It refuses rollback
that would strand an active or archived new-style reference. It does not provide
a lossless downgrade to older code that cannot read persistent references.
Keep a compatible reader and full HA backup for that scenario. The same source
frame is not immediately reapplied by a query after rollback; a later changed
source/configuration frame may reconcile again through the normal contract.

Current aliases are ephemeral unless referenced by favourites, archives, imports
or reviewed decisions. Unreferenced generation aliases and obsolete bindings are
pruned during reconciliation, without scanning full history. Ended unreferenced
records can be retired explicitly through an admin digest-bound plan; active,
blocked, referenced, redirected and current records are protected. This removes
sidecar records only; it never deletes original bodies, real HA storage or sample
streams. One predecessor remains for rollback. There is no unattended disposal.
Limits are 20,000 station records, 10,000 entries per alias/binding/decision/issue/
pending map and 32 MiB encoded envelope; reaching a cap requires review rather
than silent truncation. Active unknown-lifetime outlets are not automatically
retired merely to free capacity.

## D5 — Dev73 delivery, consumers and awareness

Compatibility is integrated into favourite matching/history sampling, duplicate
saves/imports, monitoring projections, station details, missing-fuel location
fallbacks, cached unavailable-price matching, safe support counts and backup.
New QLD/WA consumer references remain stable through accepted metadata changes.
Radius Price Monitor origins/ranking and provider price admission are unchanged.

UI-05A shows a small light-blue circled N, with optional muted previous-name text
where card width permits. Keyboard/touch disclosure shows previous/current names,
brands and the FPA detection date, without asserting a physical rebranding date.
Visibility defaults to 30 days and allows 0 (Off) through 3,650 days; preference
scope is HA user/server/browser, with disclosed session fallback if storage fails.
Favourites, results and station details share the presentation primitive.

Normal metadata changes create no HA fault notification. Unresolved saved
associations or registry faults produce one actionable notification per owner
scope and safe diagnostic counts; resolution dismisses it. Admin review searches
server-owned local evidence, confirms continuity/relocation, or creates a separate
episode. Saved favourites and their history remain accessible throughout review.
Notifications neither retry providers nor clear holds; diagnostic failure cannot
interrupt otherwise eligible pricing/history work.

HA-ENTITY-01 remains a separate owner-approved user-facing entity naming task.
This workstream changes no HA entity ID or internal unique-ID algorithm and does
not replace the required entity audit/mapping or permit history loss. All earlier
Dev73 feedback, UI/UX/notification work and accepted NT2 resources remain required.
No Dev73 package or installation has been produced by this workstream.

## Provider applicability and exceptions

| Provider | Applied profile and justified boundary |
|---|---|
| QLD | Native SiteId episode + exact-generation legacy aliases; no catalogue-hash consumer churn |
| WA | No-ID local site handles with automatic uniquely evidenced material metadata continuity; no invented native ID or fuzzy merge |
| NSW/ACT/TAS | Keep provider/domain/code consumer keys; shared metadata awareness and validation. ACT remains NSW-side coverage. Existing provisional fingerprints remain source/classification evidence |
| VIC | Preserve the accepted native namespace, metadata floor, v1/v2 receipts, coordinate equivalence, expiry and recovery/accounting. Shared awareness consumes its existing accepted ledger |
| NT | Keep exact outlet identifiers/native consumer namespace; shared awareness. New lifetime ID-reuse/relocation enforcement is not imposed without provider evidence and review |
| Future | Declare verified scope, mutable fields, chronology, reuse/episode, ambiguity and migration contracts. Reuse common infrastructure and connector-specific positive/negative acceptance cases; justify exceptions |

The [provider onboarding register](../planning/FPA_PROVIDER_01.md),
[requirements](../requirements/PROVIDER_VALIDATION_AND_RECONCILIATION.md),
[future interface](PROVIDER_INTERFACE_SPECIFICATION.md) and
[test framework](PROVIDER_VALIDATION_TEST_FRAMEWORK.md) make these permanent
requirements. A shared passing test alone is not full provider certification.

## Verification traceability

| Decision or requirement | Production paths | Evidence |
|---|---|---|
| D1 shared scoped resolution, provenance and integrity | station_identity, identity_registry, identity_evidence | Real HA Store corruption, schema/scope, cancellation, readback, restart, unload and source-replacement tests |
| D2 QLD SiteId episodes and legacy compatibility | catalogue/backfill, native profile, reference bindings | Retained 1,806-station reference; authored unrelated/name/precision/true-move and split/ended-history cases |
| Revised D3 automatic material WA changes, mutable fuel sets | site profile, ordered metadata and collision indexes | Retained 455-record feed; authored name/brand/formatting/missing-brand, co-location/partial-feed, genuine-move cases; fuel inputs absent from identity contract |
| D4 saved data, aliases, duplicate guards, backup and rollback | monitoring, settings_backup/restore, registry admin API | Actual favourite/history evaluator, independent streams, strict v2 round-trip, local-proof/pending import, interrupted restore recovery, idempotence, stale revision and protected retirement tests |
| D5 bounded delivery and UI-05A | shared panel/Atlas/monitor UX, support projection, docs | Chromium/WebKit phone/tablet/desktop keyboard/focus/Off/isolation checks; affected provider regressions; HA-ENTITY-01 requirements preserved |
| Future provider compliance | shared profile registry + onboarding requirements | Authored future native provider uses the production resolver contract; connector-specific certification still required |

The existing raw-key characterization and abstract design tests are preserved;
implementation tests use the actual resolver and HA Store. Original provider
bodies, local paths and station-level private findings remain outside GitHub.
Retained QLD/WA input archives were hash-verified before and after the check.
Authored changes applied to those records are labelled scenarios, not observed
provider rebrandings. The accepted VIC request-37 evidence remains 7,344 total,
7,114 admitted and 230 excluded; historical prices remain expired. Its applicable
exact replay and private evidence verification are reused rather than acquired anew.

Verification results and performance measurements are recorded below after the
final source checks. These are offline results, not live user-store migration or
physical power-loss testing on HAOS. Core reference-environment `httpx2`
provisioning remains an outstanding item when that reference lane is required.


## Final offline verification and measured costs

Broad affected-component run: **804 passed and 3 subtests passed**, 97.11 s.
A subsequent identity/query-generation correction passed **83 focused consumer,
registry and restore tests**, including a raced HTTP response rejected with 409.
Applicable unchanged acquisition, VIC and browser evidence is reused.
Five dependency deprecation warnings remain; no new failing test remains.
The prior broad run (795 plus 3 subtests) and focused fault/recovery iterations
are retained locally, including corrected failures. Final identity UI checks pass
in Chromium and WebKit at phone, iPad and desktop widths, including admin review
and ended-episode guidance, with no external request or personal profile access.
The existing Chromium search, favourites/stats and details/notices journeys also
pass at all three widths (9 journeys). Marketplace source-layout, metadata, English-flow and brand-pin readiness checks
pass. This is a readiness snapshot; no release tag was created or tested for
publication. Hosted Marketplace acceptance remains required before distribution.

Measurements below use generated metadata and the actual HA Store on this Windows
development workstation. Cold/reconciliation timings include tracemalloc overhead.
Retained/peak figures are Python allocations, not total shared HA RSS. Warm OS
caches, tracing and other workstation activity limit extrapolation to HAOS.
The lookup workload deliberately performs 100,000 uninterrupted resolver lookups;
it is not a normal search request or full query benchmark.

| Actual measurement | 2,500 stations | 10,000 stations |
|---|---:|---:|
| Empty registry startup (s) | 0.0007 | 0.0031 |
| Cold reconcile + atomic save/readback, traced (s) | 2.083 | 9.590 |
| Cold process CPU, traced (s) | 1.641 | 6.391 |
| Restart Store load (s) | 0.259 | 0.602 |
| Restart index rebuild (s) | 0.785 | 1.862 |
| Metadata update + save/readback, traced (s) | 3.306 | 11.155 |
| Metadata process CPU, traced (s) | 2.281 | 9.359 |
| Price-only generation reconcile (s) | 0.784 | 1.746 |
| Price-only registry writes | 0 | 0 |
| 100,000 resolver lookups (s) | 1.060 | 0.535 |
| Retained Python allocations after cold pass (MiB) | 4.11 | 15.55 |
| Cold traced peak (MiB) | 40.14 | 159.81 |
| Metadata update traced peak (MiB) | 75.77 | 303.29 |
| Two-generation serialized payload (MiB) | 3.26 | 13.06 |
| Two-generation HA Store disk size (MiB) | 4.85 | 19.43 |
| Rollback save/readback (s) | 0.301 | 1.239 |
| Maximum observed aggregate heartbeat lag (s) | 1.113 | 1.180 |

There are no provider calls or body parses in the measured lookup loop and zero
registry writes for the measured price-only generation. Metadata acquisition
remains O(N) with indexed matching; consumer lookup avoids a history/source scan.
The aggregate heartbeat includes the deliberately blocking lookup stress loop,
serialization and tracing; it must not be represented as normal query latency.

The expanded metadata update reaches about 303 MiB traced peak. This is a real
resource risk for a constrained installation, not a passed HAOS efficiency gate.
The small retained steady-state footprint does not eliminate transient costs of
full generation validation, serialization and readback. Consolidated Dev73 review
must assess practical installed-size memory, startup responsiveness and shared HA
load before installation acceptance; further optimization may be required if those
measurements identify a blocker. No live resource claim is made here.

## Remaining acceptance and known limits

- Authoritative main integration, live VIC recovery, real user-store migration
  inventory/acceptance and consolidated Dev73 handover remain outstanding. No
  package, install, provider request, hold clearing or counter reset is authorised
  or performed by this offline workstream.
- The retained datasets establish real source decoding and idempotence, with
  labelled authored mutations. They do not establish that every possible future
  provider rebrand, identifier reuse or relocation can be inferred. WA successive
  businesses at indistinguishable sites remain a semantic limit of no-ID data;
  genuine contradictory evidence triggers review rather than invented certainty.
- Full HAOS power-loss/filesystem semantics, shared-process RSS and constrained
  device performance need separately authorised practical acceptance. Offline
  interruption/cancellation tests exercise real HA Store calls and restart paths.
- Without an exact retained legacy generation or a reviewed association, an old
  QLD/WA reference remains unresolved. Its favourite and history remain intact.
  Feed absence does not prove retirement. Capacity faults retain evidence for
  review; the implementation does not silently remove active records.
- A downgrade to software that cannot read new persistent references requires
  compatible recovery planning. Registry rollback preserves histories/config but
  cannot make an unsupported older reader understand every new reference.
- HA-ENTITY-01 and all accumulated Dev73 feedback remain separate obligations.
  The reference Core `httpx2` provisioning issue remains open when needed.
- FPA-GITHUB-01, FPA-STORAGE-01 and FPA-GITHUB-02A remain closed. FPA-GITHUB-02B
  retains its separate external acceptance gate. Atlas remains private;
  FPA-CLOUD-01 remains deferred and unauthorised.

## Dev73 consolidated supersession — 28 November 2026

The original implementation-stage restrictions and measurements above describe
that checkpoint. Later owner authority covers consolidated offline Dev73 and
controlled installation ZIP delivery after verification. Current verification,
resource optimisation and installation/rollback acceptance are recorded in
[Dev73 verification](ARCHITECTURE.md) and the
[resource report](DEV73_RESOURCE_EFFICIENCY.md). Main integration, live recovery,
HAOS operations and external publication keep their separate gates. The private
Core 2026.11.3 lifecycle rehearsal now runs with compatible existing dependencies;
its optional frontend dependency limits are disclosed in the current report.

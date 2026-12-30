# Atlas integration architecture and contributor guide

Fuel Prices Atlas integrates independently maintained shared Python functionality
with Home Assistant. The integration domain is `fuel_prices_atlas`. The standalone
library is functional authority; the integration bundles a reviewed complete copy
under `_vendor/fuelpricesau`. Users need no private repository access. Historical
`src/fuelpricesau` is retained reference source, not the integration test target.
Do not migrate domains, rekey entities or change contracts as incidental cleanup.

## Integrated development lifecycle

Start from verified main or an approved exact source pin. Record requirements,
impact, actual acceptance artifact and proportionate checks before implementation.
Maintain code, tests, requirements, documentation and provenance together. Local
offline development, guarded private checkpoints, approved main promotion and
external distribution are distinct stages. Apply [MAINTAINING](../../MAINTAINING.md),
[engineering verification](../decisions/FPA_ENGINEERING_WORKING_AGREEMENT_2026-11-03.md),
[release management](MARKETPLACE_RELEASE.md) and [housekeeping](HOUSEKEEPING.md).

### Responsibility and approval matrix

| Activity | Required authority |
| --- | --- |
| Offline implementation and private development checks/checkpoints | Approved task scope, destination/privacy guard and source-bound checks |
| Material contract, identity or architecture change | Explicit decision before implementation |
| Protected main promotion | Exact candidate and target approval |
| Visibility, permissions/protection, history changes, tags/releases, external trials | Separate explicit approval for each applicable action |
| Provider calls, credential handling or production HAOS | Separately bounded operational authority |
| Scratch cleanup | Registered, classified, reproducible, stopped consumers and matching dry-run digest |
| Historical worktree/environment/recovery retirement | Separate exact-scope approval; unresolved holds remain |

## Routine journal storage (ED-32 development)

The Home Assistant integration owns private journal files, authority and lifecycle.
The v2 journal stores a checked checkpoint and a bounded tail. An independent
legacy-root fence is created only after the v2 state is verified. An old reader
rejects that artifact, which prevents it from using the frozen v1 accounting.
Restoring v1 files after cutover requires a verified accounting reconciliation.

Migration and retirement have separate explicit entry points. Normal setup and
reload do not migrate stores or retire files. The existing post-startup timer
runs at most one due provider's maintenance pass off the event loop and drains it
on cancellation. A loaded store has at least five minutes between maintenance
starts; the timer continues to check each minute and retries missed turns. This
does not alter provider acquisition schedules. Recurring body retirement and
the legacy marker have separate authority; the broad legacy marker does not
authorise automatic legacy deletion. The legacy journal remains intact until
separately authorised retirement.
Open VIC replay and unresolved identity dependencies retain source evidence.
A later coherent VIC publication permits a verified expired-validation result
to remain as a compact outcome. QLD historical catalogues can be retired once
the committed local registry no longer needs them. Physical Home Assistant
acceptance remains separate.

For genuinely new VIC stores, request-bound phase records share one private
directory. Compaction checks up to eight old closed cycles per pass and records
verified successful receipts for later bounded removal. Retirement removes at
most one successful receipt and one obsolete body per pass, after checking the
retained journal, live replay and a bounded identity snapshot. Failed or
unverified evidence holds VIC retirement; existing stores retain their former
layout and are not implicitly migrated. Accounting summaries survive compaction.

At most 64 queued roots are examined and 32 selected for body retirement per
pass; legacy event retirement remains separately controlled and processes at
most eight events per pass. Those are selection limits, not a complete CPU,
memory or I/O bound: checkpoint parsing/serialization and protected-reference
work also contribute. Native and physical performance acceptance remains open.

### Operational-data restoration: assessed direction

The owner prefers processing once and durably restoring a compatible,
integrity-verified canonical operational generation, while keeping source
evidence, provenance and accounting independently authoritative. This is an
architectural direction for assessment, not a new storage format or permission
to migrate. Apply it to every provider. A future design must bind any derived
generation to its exact sources, schema, processing and identity policy; verify
integrity and current rights/freshness; publish atomically; retain recovery and
accounting evidence; and rebuild or fail closed on incompatibility or corruption.
Do not treat a persisted trust assertion as a substitute for these safeguards.

Current restored data is reconstructed from retained originals: FuelCheck
NSW/ACT/TAS rebuilds datasets from reference-bound bodies; QLD builds from
verified documents; VIC re-admits accepted documents; NT rebuilds its accepted
and pending cohorts; WA decodes its two-slot documents and builds a snapshot.
The full provider restore is currently awaited before panel registration. Exact
requirements differ by provider; evaluate lazy historical material and staged
readiness without presenting unavailable data as missing or triggering recovery.

ED-32 supplies verified journal checkpoints and a bounded subsequent tail, not a
persisted canonical price generation. Checkpoint projections can retain history
for accounting, recovery and identity, so the tail limit is not a blanket bound
on all restore work. Legacy stores still scan until explicit authorised migration.
Existing b5 physical startup measurements and later candidate measurements show
similar slow VIC/FuelCheck restore; matched synthetic comparisons and limitations
are recorded in the [engineering register](FPA_STARTUP_03_DEFERRED.md). Evaluate
benefits on representative stores and the target HAOS before claiming a startup
improvement. Physical acceptance and any architectural implementation retain
their separate gates.

## Provider-neutral boundaries

### Permanent architectural conformance — FPA-ARCH-01

Owner D1–D4, 5 December 2026, approve the two-repository direction and bounded
QLD/VIC/WA transport extraction. Identify the owner of every affected provider,
application and HA responsibility before implementation. Reusable provider/domain
logic belongs in the independent library. HA retains configuration/entries,
credential storage and session lifetime, scheduling/tasks, entities/devices and
Recorder, permissions/authenticated interfaces, dedicated UI, platform storage
wiring and lifecycle-safe publication. Library candidates include protocol/auth,
provider policy, models/validation, search/comparison, calculations, application
logic and persistence/transaction contracts; this direction does not authorise
their wholesale migration.

Keep the interface minimal and each shared responsibility authoritative in one
place. Prefer the simplest maintainable implementation. Material departures need
explicit owner approval and a recorded rationale/boundary. Assess conformance in
relevant changes and PRs; functional passes alone do not establish it. Verify HA
independence with the existing all-module import gate and enforce the extracted
scope with `tools/engineering/test_transport_boundary.py`, including negative
witnesses. Do not add parallel frameworks, acquisition engines or CI lanes.

The pilot's `provider_transport.Client` is library-owned. The HA module is a small
adapter for existing compliance stages, Document/Envelope identity, WA validation,
budget-hold identity and optional observations. Session injection and the existing
reserve/handoff/response/retain/failure sequence remain intact; the host store is
the only durable charge owner. Observer failures cannot block core work. Host
storage formats, lifecycle/generation protection and publication remain unchanged.
FuelCheck's existing single-dispatch facade and NT transport are unchanged.
These are bounded pilot exceptions, not a new permanent compatibility framework.
Later credential validation/setup progress must reuse the same guarded path.

BETA-02–05, the approved product overview and remaining BETA-07/08 work remain
retained independent slices; onboarding need not await the complete architecture
programme. None of those user-facing changes is implemented by this extraction.

Connector metadata owns country, coverage, credential labels, source conditions,
freshness and supported setup. Shared orchestration consumes it without regional
presentation branches. Country selection means desired fuel-price country, never
Home/IP/device restriction. FuelCheck NSW/ACT/TAS shares one connection/accounting.
Saving access details, validation, agreement, acquisition authority, enabled
updates and usable prices are distinct. Unknown reuse rights do not default to
unrestricted permission. No search, map selection or Help action calls providers.

### Cumulative network and local-work deadlines — owner approval, 16 December 2026

The acquisition owner gives each provider operation one cumulative 30-second
network budget. FuelCheck's OAuth and data requests share the same budget for
one combined acquisition; the deadline does not restart between network stages.
The session wrapper pauses that budget only for explicitly identified local
accounting, durable journal writes and local document processing. Existing
connection and socket-specific limits remain in force. Local asynchronous work
has a separate 60-second wait; a timed-out or cancelled durable worker must
drain before its owner releases the operation, so this is not a hard guarantee
that a blocked filesystem worker will terminate within 60 seconds. A local
timeout is diagnosed separately from a network timeout.

Reservations remain charged and durable before handoff; recorded responses,
provider limits, compliance checks, holds and recovery authority remain intact.
No deadline change grants a retry or a provider request. Budget state belongs to
the acquisition task: child tasks cannot pause another task's deadline. The
earlier physical QLD exception was not recorded, so the journal timing supports
the timeout mechanism without proving the particular historical exception.

Core uses exact canonical fuels, eligibility and ranking over retained local data.
Fixed Home and client-specific current/saved/temporary origins coexist. Denied,
stale, inaccurate or unavailable GPS falls back to manual map selection. Directions
use verified destinations with official HTTPS URLs and no FPA journey origin.
Shared HA sensors retain fixed monitoring origins; client search does not move them.
Format at presentation boundaries using effective HA locale/timezone; retain raw
aware timestamps/UTC calculations and distinguish source, acquisition and effective
times. Delayed/stale data does not confirm Live pump price & availability.

The approved December efficiency slice retains synchronous generation ownership.
It bounds immutable receipt atoms and NT decoder roles, clears them at generation
exit and validates mutable or forged inputs again. Per-build timestamp reuse does
not persist. Unchanged admission records avoid an unnecessary second scan; pruning
still reverifies the remaining records and later loads read fresh evidence.

The library's pure `pretransport` predicate consumes freshly verified facts; HA
owns storage locks, live-worker exclusion and journal writes. Only newly marked
eligible NT/FuelCheck data reservations use the durable handoff/readback contract
before transport-handler invocation. Closure retains charges, original evidence,
request spacing, deadlines and retry budgets. Authentication/compound, old,
handed-off, unknown and unverifiable outcomes remain excluded. Same-authority
valid-prefix rollback remains the documented D-06 limitation, without an external
anti-rollback claim. No startup deferral or wider recovery policy is introduced.

## Identity, persistence and recovery

Use [shared identity contracts](FPA_IDENTITY_01_IMPLEMENTATION.md), versioned
[coordinate representation](../decisions/FPA_COORDINATE_REPRESENTATION_01.md),
[provider validation](../requirements/PROVIDER_VALIDATION_AND_RECONCILIATION.md)
and the [entity reference](../HA_ENTITY_REFERENCE.md). Mutable prices, fuels,
availability, names and brands are not station equality gates. Retain native
provenance, aliases, favourite IDs and independent history; ambiguity requires
review, not silent merging. Feed absence alone does not retire a station.

Storage transitions require validation, atomic write/readback, crash-consistent
journal/publication and idempotent replay. Count attempted operations truthfully;
local allowance is not government quota telemetry. Never rewind immutable charges
for rollback. Separate transient transport failures from deterministic software,
permission and validation defects. Preserve eligible data and bound safe retries.

Owner-approved recovery policy, 16 December 2026: an exhausted automatic episode
does not reset on restart or review. An informed administrator may record a
single-use manual authorisation for a safely retryable failure. Its reservation
consumes the authorisation durably and remains charged; an additional attempt
requires a fresh action and the existing one-hour cooldown. All consent, provider
floors, server deadlines, quota and integrity checks still apply. NSW/ACT/TAS
share one source-family transaction and accounting; WA daily publication and NT
batch restrictions remain provider-specific. Known deterministic failures stay
held pending verified correction or review; historical unknowns remain unknown.
Diagnostics distinguish recorded authorisation, reservation and outcome.
An explicit validation, authentication or processing review confirmation is bound to existing failed
request identities, not treated as proof of a fix; a new validation failure
or access rejection requires a new review. An active accounting hold is never
cleared by the new review action. Current-runtime rejected authorisation observations are
labelled as volatile; accepted grants are separately recorded in the journal.

Generation-scoped validation reuse is synchronous and thread/task owned. It clears
on completion, error and cancellation; copied or expired scopes cannot confer
trust. Reuse decoder-minted immutable documents only with exact source cohort and
typed fields. Rights, namespace/metadata, freshness, publication ownership and
accounting are rechecked. Original bytes and integrity anchors remain authoritative.
No trust assertion, new cache or schema is persisted.

## Assurance and current limitations

Test overlapping refreshes, owner replacement/unload, late results, interrupted
storage/publication, corrupt/newer/partial data, retry classification and provider
limits. Diagnostics preserve completed stage and safe correlated facts independently
of UI readiness; cancellation does not prove a worker stopped. Resilient reporting
must not weaken essential integrity/compliance gates. Retain deterministic work,
resource and independent-library checks; disclose unmeasured real-load risks.

The [engineering register](FPA_STARTUP_03_DEFERRED.md) tracks unresolved findings.
Historical installation/delivery narratives and private evidence are maintained
outside the proposed public tree; Git history is preserved and independently
requires disclosure clearance. Current user guidance describes accepted Dev76;
targeted physical correction acceptance is not exhaustive device/provider or
actual Marketplace-installation acceptance. See [distribution preparation](PUBLICATION.md).


## FPA-BETA-01 combined statistics

The integration reduces its existing cached temporal extrema to two combined
winners. The same result is used by the configured Stats preview and HA sensors;
on-demand previews for other selections retain the existing eligible-cache path.
Reduction is bounded by four groups, reused per snapshot until a candidate's
expiry, and introduces no timer, acquisition or persisted dataset/history cache.
The library/provider admission boundaries and accepted source pins are unchanged.
WA permission is widened only for combined extrema and normal HA measurement
history. Favourite and area-monitor persistence retain their prior policy.
See the bounded decision in ARCHITECTURE_DECISIONS.md and the entity transition
in the entity reference. New combined IDs preserve old temporal histories intact.


## FPA-ARCH-01 physical acceptance and v0.2.0b5

On 6 December 2026 the owner accepted all eleven HAOS checks: restart/load,
no new errors/Repairs, QLD prices, VIC delayed prices, WA Today/Tomorrow,
interstate searches, favourites/area monitors, Stats/combined extrema sensors,
existing entities/dashboards, reload retention and scheduled QLD/VIC/WA updates.
This closes the bounded transport pilot within that physical scope. The runtime
library pin remains fc37987ef0911174e14a74b855ee3df03dd6c49f; independent native
verification checkpoint 69d5fbe59093830b68f49018b7ade782ee4a68b5 has identical
runtime/dependency/test/workflow bytes. Release changes only four version stamps
in installation contents; no schema, setting or entity transition is introduced.
ARCH-02–07, BETA-02–05, FPA-OVERVIEW-01 and other retained requirements remain
separate. Owner acceptance does not grant Codex provider or operational HAOS access.

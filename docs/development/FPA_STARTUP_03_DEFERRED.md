# FPA consolidated engineering defects, risks and improvements

## Dev7 review finding — phone diagnostic overflow

The exact Dev7 package review detected horizontal overflow in Cache & data
quality on the 390 px synthetic phone. Nested diagnostic definition lists each
reserve a fixed-width label column, clipping the data. Impact is support-screen
presentation only; fix the phone layout and exercise the actual nested cache
view on phone, tablet and desktop, preserving the raw export and all prior
reviews. The Dev7 ZIP and its failed preflight remain retained. As this requires
a distinct installable build after Dev7 was assembled, the next build is Dev8
under the owner's incrementing version rule.

The phone layout stacks support details and wraps long values within their
container; wider layouts retain their existing grid. Synthetic source captures
show no horizontal overflow on phone, tablet or desktop. The changed support
journey and raw JSON export passed WebKit and Chromium at all three sizes and
both themes. Final source, package and exact-ZIP review gates remain required.

## Physical Dev startup identity and log-volume investigation

The owner reports a completed `slow_success` owner-entry setup of 80.213 s,
including monitor initialisation 21.323 s, identity load/validation 8.781 s
and one identity reconciliation 8.964 s (8.644 s executor worker). Sampled
routine locks were acquired quickly. These observations do not prove deadlock
or identify lock contention. The owner also reports 36 verbose routine startup
diagnostic log occurrences.

Impact before implementation: owner-entry lifecycle, persistent station
identity, monitor/favourite references and logging. Trace repeated parsing,
validation, registry reconciliation, storage/locking and actual consumers
before changing behaviour; retain atomicity, alias/identity continuity and
two-repository boundaries. Verify any correction on representative populated
stores through startup/restart, readiness and event-loop responsiveness, with
failure and interruption coverage. Normal diagnostics may be less verbose but
slow, failure and recovery evidence must remain actionable. No live requests or
physical restart are authorised by this investigation.

The existing registry load parses the HA Store, verifies its envelope hash and
capacity, and validates both current and retained previous identity generations.
Reconciliation rebuilds candidates and indexes, validates/copies the previous
state, resolves references and validates the result; a final validation is
needed after metadata/import changes. The previous packet check serialized its
large payload twice. VIC metadata awareness also scanned every current station
for every event. Both repeated operations are now reduced: reuse the already
encoded payload for the exact canonical packet-size check, and index current VIC
stations once by native ID. The same checks, identities, references, commit and
readback are retained. Routine root-start messages are debug-level and slow
outstanding warnings are rate-limited; provider completions remain visible
even if the recent-event ring rolls over, and failures and holds remain warnings.

Existing isolated synthetic 4,096-station/2,048-history-point profiles show the
1,024-event VIC metadata case at 1.171 s before and 0.635 s after in single warm
Windows runs; restart registry load was 0.247 s and 0.199 s respectively. A
separate post-change run reached populated monitor readiness on startup in
0.845 s and restart in 1.201 s with 62 heartbeat samples and 0.141 s maximum
observed loop delay. It used a real HA Store and coordinator with an authored
cache seam; the heartbeat includes test work, and neither measurement is a
physical HAOS prediction. Registry/favourite identity survived restart and no
provider requests were made. Focused integrity, interruption, restart and
logging checks passed; physical re-acceptance remains outstanding. Without the
owner's complete 36 log entries the exact contribution of each logging branch
is unverified; the throttling is supported by a repeated-state witness.

The first complete local suite exposed that suppressing normal provider
completion logs would lose evidence after the 64-event memory ring rolls over.
That suppression was reverted; provider completion records remain, with shorter
routine details, and the failed retention test and affected regressions pass.
The previously rejected isolated browser launch was retried once after the
approval-review reset time and both synthetic engines passed. No guard or
security setting was changed. The corrected local full suite passed 1,675
cases and 21 subtests with 26 Windows platform skips; native Linux acceptance
52680393820 passed 45 cases and hosted runtime 52680364386 passed 1,701 cases
and 21 subtests. Final source-bound browser and package review remain required.

## Dev6 physical observations — 30 December

Owner reports active checkpoint and routine housekeeping authority, separate
recurring-body markers present and broad legacy markers absent in the displayed
NSW/ACT/TAS, QLD, VIC, WA and NT reviews. This is activation evidence, not a
deletion or sustained-growth result. Known-location allocated storage was
15,671,296 bytes at 11:20 PM on 29 December and 42,598,400 bytes at 11:19 AM
on 30 December; preserve the original screenshots and exclusions and do not
extrapolate a long-term rate.

Impact before implementation: support-centre presentation only for timestamps
and age precision; no stored or machine-readable data change. Check component
setup and nested routine-restore timing semantics against existing sanitised
evidence and investigate the owner-reported 214 VIC rejections without provider
requests. Exercise local time, seconds, invalid/missing values and raw-export
preservation, plus relevant browser presentation and diagnostics tests. A
shared HA process RSS is not an FPA-specific memory measurement.

Evidence reviewed: `async_setup` measures `component_setup` around `_async_setup`;
that operation awaits `routine_runtime.setup`, whose `routine_restore` timer
includes executor queue and the `Host.restore` worker. The worker timer measures
the worker itself, not another independent stage; provider restore spans are
nested in it. Do not add these measurements. The retained 6 December b5 report
measured 98.374 s component setup and 96.018 s routine restore (96.016 s worker,
about 45.95 s worker CPU); it is not a measurement of the current installation.
Existing synthetic warm-run comparisons and the previously corrected WA lock
inversion do not establish the cause or a present performance defect. Current
stage breakdown and workload evidence remain needed for a defensible diagnosis.

The 30 December owner screenshot reports component setup 70.8891 s, config
and owner entry setup 34.9630 s (the same measurement under two labels), owner
cache 17.7719 s, owner monitor 10.5513 s, routine restore 59.3985 s and its
executor worker 43.3443 s. These overlap and must not be summed. For a single
matched invocation the approximately 16.0542 s difference is elapsed outside
the measured worker, which can include executor queueing and coroutine
resumption; the screenshot does not isolate those causes or event-loop lag.
The displayed RSS is for the shared HA process, not FPA. The cache screenshot
shows 7,156 source prices, 214 rejected and last successful VIC acquisition
2026-12-29T12:20:43.727725+00:00; it gives no reason breakdown. The earlier
supplied native diagnostic is a separate reference-staging operation, not a
matching price event. Current matching issue counts remain unknown.

The available sanitised 6 December report has 239 VIC excluded records, with
issue counts of 235 unavailable, 235 missing/null price and four identity
continuity conflicts. Issue counts can overlap; they are not additive. This
older report cannot identify the owner-reported 214. VIC evidence distinguishes
independent row exclusions from fatal snapshot issues; the corresponding
current `issue_counts`, totals and decision are required before classifying the
214 as expected filtering or defect. Do not weaken identity or admission checks.

The cache presentation correction formats the recognised last successful
acquisition locally with seconds and formats the reported age into whole units.
The support object and downloaded JSON retain the exact machine timestamp and
numeric seconds. Offline WebKit and Chromium synthetic journeys checked the
actual screen and raw downloadable blob across phone, tablet and desktop; native
Windows HA dialogs remain unavailable and physical acceptance is separate.

## Dev6 physical acceptance: blocking onboarding catalogue read

The owner observed Home Assistant reporting blocking `read_text` and `open`
from `provider_onboarding.py:14` during fresh native setup. Impact is native
setup responsiveness and onboarding catalogue loading; definitions, provider
controls and storage must remain unchanged. Scope: fresh and continuation
coverage paths plus the adjacent panel catalogue consumer. Reproduce with the
actual Home Assistant flow and blocking-operation detection, exercise first and
repeat setup with offline data, then run affected flow and source/package gates.
No live HAOS access or provider requests are authorised for this correction.

The correction runs both native country selection and resumed setup catalogue
resolution on the HA executor; the panel catalogue already used that executor.
The existing `lru_cache` and the onboarding JSON definitions are unchanged.
Affected offline onboarding, compliance and CI-preparation checks pass 174 cases,
including one cold
worker-thread read followed by cache reuse. The real HA blocking-detector
journey on desktop and phone passed run 52518878699 after the correction;
before-fix run 52518432112 reproduced the warning. Isolated native Linux
acceptance 52519271147 passed 45 cases. Hosted runtime run 52518941620 passed
1,698 cases and 21 subtests, but evidence export correctly refused the stale
collection pin; the reviewed inventory adds exactly the one new test and
removes none. A Windows local full run had five private-directory inventory
failures in the sandbox (1,667 passed, 26 skipped, 21 subtests); the hosted
Linux suite passed those tests. Final source/package gates remain pending.

## VIC fresh-data retirement continuation — protected-reference guard

### Current implementation and remaining verification

The corrected isolated Linux acceptance run 52480462060 passed all 45 native
cases, including real private-file corruption, interrupted receipt removal,
restart, accounting, Stats before/after and event-loop progress. The matching
runtime/test fingerprint also passed the complete hosted contribution run
52480852955, including Chromium and WebKit; its commit adds only the reviewed
owner-decision record to the native source. Full local lanes passed 1,671 Atlas
cases plus 21 subtests (26 Linux-only skips) and 926 library cases. The
checksum-verified and locally restored receipts pass investigation gates
G-01 through G-06. Exact final-package review, physical HAOS storage outcomes,
the owner-operated installation decision and public b6 remain outstanding.

Native run 52479830021 passed the new retirement, partial-interruption,
restart, accounting and event-loop assertions, then failed its combined Stats
file/byte comparison. The authored price bodies were only a few bytes each;
checkpoint metadata may have outweighed their removal. The fixture now uses
larger synthetic bodies and the two Stats assertions are separate, so any
remaining mismatch is identifiable. This is a test-fixture hypothesis pending
the next native run, not a physical-storage result or a passing native claim.

Fresh VIC origins now establish a separate retirement scope before their first
request. Superseded cache roots enter the existing durable checkpoint plan;
the retained journal, current/pending cache, identity snapshot and replay
receipts protect references. Compaction considers at most eight closed cycles
per pass, validates their request-bound lifecycle phases, and queues only
verified successful receipts. An ambiguous failure or missing/conflicting
phase evidence holds VIC retirement. Proven failed originals and hashes in
their supporting diagnostics are protected; accounting compaction is
independent. A bounded saved-identity snapshot is
taken under the existing monitor and registry locks. If it is unavailable or
over its limit, body retirement is held.

New VIC phase receipts share one private directory and lock, allowing one
closed receipt and one obsolete body to be removed per maintenance pass without
removing lock files. Each body is rehashed through its pinned file descriptor;
corrupt or changed originals are held and accounting compaction continues.
Receipt removal and body removal are restartable after
interruption; the committed queue remains the authority. Current, pending,
replay, identity and uncertain evidence remain retained. Existing stores and
their legacy receipt directories do not acquire this fresh-only scope. An older
build does not understand the new flat fresh-store receipt layout, so rollback
after new acquisitions requires a separately reviewed recovery plan; do not
silently downgrade or discard accounting.

Local affected verification passed 159 cases and 53 subtests, including
synthetic generation rollover, a failed checkpoint switch, receipt interruption,
identity and replay holds. The native POSIX case is enrolled for real private
locks, fsync, restart and interrupted receipt removal. Final-source full,
native, package and review gates and physical storage acceptance remain open.
An unresolved lifecycle or identity hold can retain data indefinitely; it is
not reported as successful retirement. No live changes or requests were made.

### Historical original-byte consumers and retention boundary

`Store.load_cache` rereads and validates the current VIC accepted and pending
documents, the station namespace anchor and source bodies named by current
station metadata. These remain necessary for restart and identity continuity
for as long as those references remain active. `vic_lifecycle.reconcile` uses
the exact request-bound downloaded body for an unfinished reservation. It must
remain available until that uncertainty is closed. `vic_replay._verified_price`
uses the exact original of an eligible rejected price cycle, while
`read_expired_validation` also rereads that cycle's bound reference quartet.
Open replay or unclosed validation therefore retains those originals and its
journal addresses; a closed validation receipt can supply scheduling metadata
without reading its former body. Failures and incomplete or corrupt evidence
remain protected unless their status is proven.

`vic_lifecycle.public` reads the latest request's phase records for diagnostics,
not all old response bodies. `vic_beta.bootstrap` reads the latest diagnostic
metadata. Routine usage accounting uses journal events and the existing
`archived_usage` projection, not the source bytes. An old successful price body
that is no longer a cache, metadata, identity, diagnostic or replay input does
not have a discovered runtime byte consumer solely because a historical phase
receipt still records its hash. That observation is not permission to leave a
receipt falsely claiming availability: retiring its source must leave truthful
retention evidence or expire the now-unneeded receipt under a crash-safe rule.

Existing `compact_prefix` establishes a conservative 92-day accounting and
recent-cycle boundary, and refuses compaction during pending work, holds or
active replay. It does not currently establish the lifecycle-receipt boundary,
classify shared roots, or retire any VIC originals. The simplest candidate
direction is to use its closed successful prefix and retain compact accounting
and diagnostic evidence, while preserving open/failed/replay and identity roots.
It still requires a bounded proof for hash reuse across newer and uncertain
requests, atomic ordering around checkpoint and receipt retirement, and
protection of VIC identity claims outside the current cache. No deletion rule
or bounded-growth result is claimed until those transitions are implemented
and verified.

Focused source-consumer checks: the existing synthetic reference-refresh,
metadata restore, replay/expired-replay restart and interrupted replay-receipt
tests passed (five cases). These verify the present consumers, not a new
retention rule or sustained storage bound. No provider calls were made.

Continuation: the VIC fresh-store proof also needs to cover sibling evidence.
The original host logic allowed a new routine store while an orphaned
`VIC-lifecycle` or `VIC-replay` existed. Both cases were reproduced in
isolated tests before correction. Preparation now holds a missing store with
either sibling, and holds an interrupted fresh initialization if such evidence
appears before completion; a completed store can still reopen normally with
its evidence. This does not classify or delete any old files. A file-backed
head-switch failure and reopen test also confirms the interim VIC body hold
survives checkpoint interruption. The combined affected lane passed 117 tests
and 53 subtests locally; native/POSIX and real HA lifecycle checks remain.
An additional injected sibling-creation race passed in the 23-case focused
fresh-store lane: setup rechecks under its parent lock before writing intent.
This resolves neither the obsolete-body reference proof nor VIC body growth.

The identity boundary is not limited to the active VIC cache: saved or
imported associations may outlive a provider store, and VIC's identity
namespace embeds the original station-body hash. The existing bounded
`unresolved_qld_sources` lookup is QLD-specific; it is not evidence that VIC
claims have been covered. A fresh-only deletion design must either prove a
candidate cannot be an identity source across those claims or take an
appropriately bounded, lifecycle-safe VIC claim snapshot. If that proof is
unavailable, retain the body. This is a concrete dependency, not authority to
classify or remove old installation data.

Impact: VIC routine storage, replay and lifecycle originals, diagnostics,
identity, crash recovery and accounting; no acquisition-policy change. The
required rule must apply only to provably fresh data, retain any shared,
failed, active, replay, identity or uncertain reference, and bound the whole
maintenance pass. Existing journal checkpoint and retirement machinery and the
fresh-store origin binding remain the intended foundation; this is not a
legacy-cleanup project.

An isolated regression demonstrated that the existing VIC replay retirement
queue can remove a queued root without checking independent lifecycle receipts
for another reference to that content hash. A provisional guard now holds VIC
body retirement rather than making that unsupported assumption. It leaves the
queue unchanged, performs no queue scan, and leaves normal journal compaction
independent. This is a conservative safety fix, **not** a VIC growth fix.
The new direct test first failed on the original code and passed with the guard;
the focused VIC/storage lane passed 35 tests, fresh-store/inventory lane 20,
and ED-32/storage lane 94 plus 53 subtests. The additional hold/recreation
test proves an opaque queue is neither iterated nor changed; it is not a native
restart, interruption or whole-pass workload measurement.

The unresolved proof is that old successful receipt references may be retired
without losing active/failed/replay/identity evidence, including when content
hashes are shared. Prefix compaction archives journal events but does not
retire request-bound lifecycle receipts. A bounded incremental proof needs a
durable recovery boundary that remains valid if acquisition or a crash occurs
between slices. Before implementing removal, specify and test those transitions
and their treatment of incomplete or corrupt receipts. Retain uncertain bodies.
Then verify complete isolated first acquisition, restart, interruptions, long
workload and Stats; run source-bound full/native/package/review gates before a
new candidate. No claims of bounded VIC growth or physical acceptance are made.

This continuation lives in `codex/fpa-dev6-vic-fresh-retention` based on
`909a24f`; the prior candidate and matching review remain preserved. Current
work is uncommitted and not an installable candidate. No live HAOS, provider,
migration or deletion action was performed.

## Fresh-store automatic housekeeping — impact and verification scope

**VIC body-growth limitation:** the fresh v2 checkpoint enables the existing
timer and journal compaction, but `seed_retirement` creates recurring body
queues only for NSW, QLD and NT. VIC retains ordinary superseded bodies unless
the separate expired-validation case applies. Its replay receipts and identity
references require protection; no generic safe deletion rule has been verified.
WA normally uses two HA operational cache slots rather than a body queue.
Therefore do not claim bounded VIC source-body growth or completion of the
broader low-storage outcome. This does not justify legacy deletion or a new
general-purpose cleanup framework. A narrow VIC fresh-data rule remains an
engineering obligation requiring source-bound evidence and focused tests.

**Fresh-store source-bound verification:** Windows local verification at the
matching runtime/test fingerprint passed 1,658 Atlas cases with 24 native-only
skips and 21 subtests, plus 926 library cases. Linux Contribution runtime
52322483581 passed its complete 1,682-case collection and exported verified
source-bound receipts. Isolated Linux acceptance 52322506181 passed all 43 native
cases, including new-store preparation and restart for all five providers,
WA missing-accounting refusal, interrupted intent recovery and Stats inventory.
Its synthetic lifecycle made zero provider dispatches. The 14,000-file inventory
recorded 55 slices and 5.10 ms maximum loop delay on a warm runner; physical HAOS
and long-term growth remain unmeasured. G-01 through G-06 investigation passes
after receipt and decision enrollment. Hosted browser jobs and exact-ZIP review
are still required before candidate handover. Existing VIC body-growth hold and
all live-operation approvals remain unchanged.

An additional WA accounting safeguard holds first preparation if an existing WA
operational cache slot is present but its routine store is missing. It does not
create an empty accounting origin in that case. A completed fresh store whose
fence, active checkpoint or body authority disappears is also held, including
before its first request; it is not silently reauthorised. The isolated WA/fresh
regression passed 43 cases; corresponding native filesystem cases are selected
for CI. A source-bound full verification interrupted by this correction is retained
as incomplete, not treated as a pass for the changed source.

**Current continuation supersedes the earlier recovery checkpoint below.** A
local candidate implementation now binds a parent initialization intent and
completion record to each genuinely new provider store, then creates and verifies
the empty v2 checkpoint and recurring-body authority before dispatch. Recovery
can finish after interruption before or after the provider directory is created;
a completed but missing store, unknown artifacts, existing legacy source, seeded
accounting or an existing WA cache is held from fresh classification. Existing
stores are not migrated and the broad legacy marker does not authorise deletion.
The parent records are retained with the provider's accounting; any future reset
manifest must review them with that store. This extra durable parent binding is
needed to distinguish an interrupted fresh directory creation from an unknown
pre-existing empty directory. It introduces a provider-root lock during setup,
not during ordinary housekeeping, and adds no provider request authority.

The first complete Windows offline run passed 1,656 tests and 21 subtests with
23 native-only skips; a subsequent WA path-validation correction requires an
affected rerun and final-source full evidence. The distinct fresh-store tests
cover five provider hosts, legacy-source refusal, WA existing cache, parent and
local interruption, restart, and lost original refusal. The real POSIX/HA tests
and visible Stats inventory/responsiveness checks have been added but have not
yet run on Linux. Full source-bound, native, packaging and matching UI Review
gates remain open. No candidate or physical storage acceptance is claimed.

Owner direction: initialise genuinely new, empty provider stores for automatic
checkpointing and ordinary bounded housekeeping before first acquisition,
including WA. Existing, migrated, held, seeded or ambiguous stores must not be
reclassified as fresh or implicitly migrated. Preserve provider authorization,
accounting, legacy evidence and the independent approval boundaries. No live
HAOS work, provider requests or general legacy-cleanup framework is authorised.

Affected components: routine store creation and crash recovery, provider setup
and restart, accounting, v2 checkpoint and body-retirement authorities, Stats,
maintenance scheduling, documentation and the exact-source delivery gates.
Verification must use isolated stores for all providers, including WA; exercise
empty versus seeded/held/ambiguous inputs, interruption at each durable write,
restart, first reservation and acquisition, compaction, protected body roots,
Stats, timer responsiveness and unload/concurrent operations. Reuse unchanged
provider evidence but run full and native source-bound gates for final delivery.

Current finding: `first` in the options flow means options have not previously
been saved; it does not by itself prove that account history or a store is new.
The existing `seed()` can return inherited accounting or cached data. New-store
initialisation must prove absence of both, verify the sibling v2 journal and
recover interrupted writes without treating unknown existing files as empty.
Neither the old broad retirement marker nor a fresh setup may authorise legacy
deletion. The first existing options-save path currently creates the store, so
setup and WA-specific routing must also be checked before choosing the trigger.

**Recovery checkpoint, this continuation:** no runtime change or new candidate
has been made. Current source remains `b6b3cee` with this register edit. The
provisioned Python 3.14 validation environment was located;
using the supported offline runner, `tests/test_dev6_first_setup_paused.py` and
`tests/test_dev6_storage_statistics.py` passed 57 tests. These are baseline
results, not evidence of automatic fresh-store setup. The earlier inaccessible
Windows Store Python alias and a different environment without pytest were
resolved by locating the retained validation environment.

The WA options path currently prepares a store when enabling or resuming, not on
a disabled first save; the ordinary flow's `first` flag is about options and
may coexist with legacy accounting. `seed_retirement` does not create the same
body queue for WA or VIC as NSW/QLD/NT, so their actual cache and retention paths
need explicit end-to-end coverage. A safe recovery design must make initialization
intent durable before any origin/checkpoint writes, bind it to the provider and
account, refuse unknown artifacts or existing sibling authority, and ensure a
crash cannot allow acquisition to resume through the v1 path. The exact proof
and recovery algorithm, WA initialization, implementation, tests, source-bound
candidate and matching UI Review remain outstanding. The existing b6b3cee ZIP
and review are preserved; it does not satisfy this new objective.

Interruption classification: execution/verification limitation; no owner or
provider decision has been requested or identified as necessary. Next action is
to implement and test that narrow fresh-only initialization, including injected
interruptions and every provider, using the retained offline environment; then
run the required source-bound gates. No live installation or network provider
request was made. The separate reset-plan note now labels the old manual step as
superseded by the owner direction, while preserving it as b6b3cee history.

## Dev6 safeguard continuation — impact before implementation

**Owner continuation and Dev5 API activity feedback — impact before implementation:**
Allow ordinary v2 journal compaction while treating the historical broad marker as
no authority to delete legacy bodies or event files. Preserve accounting and
crash consistency; validate restart, failed head switches, separate recurring-body
authority, and no legacy unlinks with synthetic data. Update activity main text,
Help bullets and truthful enabled/off/held/unknown labels, with isolated browser
coverage and unchanged local limits. Native time uses the approved HA instance
IANA zone, seconds and AM/PM; retain the existing frontend preference behavior
where the HA frontend already supplies it, with no new preference system. Test
midnight, noon, DST, interstate and invalid values; preserve UTC data. Finish
existing Help, compliance, native, package and matching review gates. No live
provider requests or live HAOS changes are authorised.

**28 December continuation — supersedes the earlier hold/format status below:**
Native onboarding run 52252298667 failed: the synthetic helper searched for
"confirm/acknowledge" while the actual source-use checkbox is labelled "I agree
to comply with supplier terms and conditions". The unchanged product form is
correct; the helper now targets its exact accessible name. Preserve the failure
and rerun the affected exact-source native journey and browser gates.
Full offline consolidation passed 1,638 Atlas tests and 21 subtests (nine
Linux-only skips), plus 926 library tests; native Linux and package gates remain.
The owner confirmed the native outcome as human-readable HA-local time with
seconds and AM/PM. The existing server presentation uses the HA IANA zone and
passes six midnight, noon, DST, interstate and invalid-value cases; shared
notifications use the same instance fallback. The already implemented frontend
continues to use HA locale settings when supplied. No new preference system.
The old broad marker now grants no automatic legacy deletion. Journal compaction
continues independently; a separate recurring body marker only operates when
pre-cutover roots are verified. Otherwise body retirement remains held, while
legacy event files and bodies remain for the separately approved reset. Offline
ED-32: 56 passed/43 subtests, plus the added head-failure and combined-marker
cases passed independently; the changed native Core/Linux fixture remains due.
Provider activity wording and Help bullets follow the supplied Dev5 screenshot;
Chromium/WebKit focused tests cover ON/OFF/held/unknown and the local limit.
The unchanged existing compliance and paused-setup focused suite passed 105;
it does not alone prove every output or retention path. Full source-bound,
physical storage, all-screen Help and public b6 acceptance remain outstanding.
The native collection remains 28 cases, with the legacy deletion timing case
replaced by the synthetic broad-marker protection and compaction case.

**Current Dev6 criterion reconciliation — 28 December 2026:**

This table updates the existing register without closing historical findings.
Current code was checkpointed at `409fbe7d28eccded54cdd2c4d13d537f36bfbadd`;
the register-only successor contains the same product bytes. The current offline
Atlas lane is `d7c86f2c8ca57c6d6296ed7c3e35600b61c6d5eac9a9b0c5b32d8184376a374a`
(1,638 passed, 21 subtests, nine native-only Windows skips) and the library lane
is `45a56f0c4cd3fa02e44addd38d0126ad7b559c7f6e56d27396970ad12eb93ebe`
(926 passed). Historical CI/browser/native evidence applies to `70c789b`, not
a substitute for final-source gates. No synthetic evidence establishes owner
or physical acceptance.

| Criterion | Status | Evidence and remaining limitation |
| --- | --- | --- |
| ED-32 activation and protection | Implemented; locally verified | Token-bound preview and activation remain separately approved. Broad marker cannot trigger legacy unlink; focused ED-32 passed 57 tests plus 43 subtests, and native run 52252300302 preserved 32 synthetic events and 32 bodies across two passes and restart. Live confirmation pending. |
| ED-32 ongoing reduction | Implemented; locally verified | Compaction continues with the broad marker; a distinct body marker plus verified roots controls new-body retirement. Existing missing roots hold body cleanup, not journal compaction. Physical reduction and growth remain unmeasured. |
| ED-32 legacy backlog | Incomplete by owner direction | No general legacy-classification or cleanup workflow is promised. Legacy bodies/events remain protected for separately reviewed one-off reset; future upgrade cleanup remains separate. |
| Whole-pass responsiveness | Implemented; partially verified | Prior native 70c789b evidence covers bounded batches and protected queues. Matching runtime native run 52252300302 compacted while protecting legacy data in two passes (31.1 ms combined, 1.75 ms maximum loop-delay probe); physical latency is unmeasured. |
| FPA-STORAGE-02 statistics | Implemented; partially verified | On-demand inventory gives known roots, logical/allocated bytes, categories and partial status; Recorder excluded. Counts by logical price, trends and reclaimed bytes remain incomplete; physical measurement/growth and owner acceptance pending. |
| FPA-PROVIDER-COMPLIANCE-01 | Implemented; partially verified | Existing QLD/VIC/NT declarations and FuelCheck/WA operational adapters retained. test_dev6_compliance.py plus paused-setup cases: 105 passed on current source. Full retention and all-output notice coverage remain unverified; no new permission or live clearance inferred. |
| FPA-UX-01 recovery interaction | Implemented; partially verified | Selected acknowledgement, duplicate and outcome journeys have offline/older native evidence. Complete lifecycle, notification-disabled and actual physical delay remain open. |
| FPA-QLD-01 recovery | Implemented; partially verified | Existing bounded recovery, accounting and holds have offline tests; original physical exception cause remains unknown. No live provocation authorised. |
| FPA-UI-DIAG-01 operational status | Implemented; partially verified | Selected state and accounting tests pass; complete provider/state/colour matrix and physical acceptance remain open. |
| FPA-UI-DIAG-02 issue journey | Implemented; partially verified | Selected native and panel journeys exist; end-to-end notification through outcome and owner acceptance remain open. |
| FPA-UI-DIAG-03 diagnostics readability | Implemented; partially verified | Structured support and selected copy/download paths exist; cross-surface precision and readability remain open. |
| FPA-UI-DIAG-04 acknowledgement | Implemented; partially verified | Reminder/dismissal/restart have synthetic and prior native evidence; end-to-end comprehension and physical acceptance remain open. |
| FPA-UI-DIAG-05 headings and Help | Implemented; partially verified | Selected issue and diagnostics corrections and prior captures exist; all-screen Help acceptance remains open. |
| FPA-UI-DIAG-06 notification preferences | Implemented; partially verified | Preferences moved to Diagnostics with selected load/save journeys; permissions, discoverability and physical acceptance remain open. |
| FPA-UI-DIAG-07 presentation defect | Implemented; partially verified | Icon positioning is corrected and synthetic browsers measured; original physical oval/checkbox cause and owner acceptance are not established. |
| FPA-UI-DIAG-08 support guidance | Implemented; partially verified | Public issue links and sanitised export have focused tests; complete export and user journey remain open. |
| FPA-UI-DATETIME-01 | Implemented; partially verified | Owner clarified human-readable local date/time with seconds; no per-browser preference project. Native HA instance IANA zone and AM/PM passed six midnight/noon/DST/interstate/invalid cases; existing frontend uses HA preferences when supplied and WA publication retains Perth semantics. Machine timestamps unchanged. All-screen and physical checks remain open. |
| FPA-DIAG-01 diagnostics accuracy | Implemented; partially verified | Selected status, accounting and export paths have suite coverage; full native/panel/export matrix remains open. |
| FPA-DIAG-02 fault/root-cause evidence | Implemented; partially verified | Selected correlation and privacy cases pass; full injected-failure/restart/subsequent-success matrix and historical QLD cause remain open. |
| WA journey | Implemented; partially verified | Earlier 70c789b Chromium/WebKit journeys covered phone/tablet/desktop and today/tomorrow wording. Final-source UI CI and physical WA operation remain pending. |
| FPA-UI-SOURCES-01 standard/advanced | Implemented; partially verified | Source states, delayed labels and selected responsive flows exist; exhaustive provider/hold/notice matrix and physical acceptance remain open. |
| Update management and Help | Implemented; partially verified | Native and panel controls and selected Help are exercised; all provider variants and physical presentation remain open. |
| Advanced defaults and restore | Implemented; partially verified | Reviewable unsaved drafts and preservation of accounting have focused tests; all provider combinations and physical save/cancel remain open. |
| Advanced validation | Implemented; partially verified | Existing server limits and selected invalid-value cases are exercised; full field/provider/hold matrix remains open. |
| Advanced usage estimate | Implemented; partially verified | Local draft estimates and shared FuelCheck/NT qualifications exist; WA and provider-specific exception matrix remain open. Estimate is not remaining quota. |
| Advanced explanatory Help | Implemented; partially verified | Selected limit/settings explanations are covered; all controls and source-specific qualifications remain to verify. |
| FPA-UI-HELP-01 coverage | Implemented; partially verified | Previous 70c789b manifest has 50 current entries with phone/tablet/desktop captures and Further assistance text. It does not establish every link, native schema, instruction or readability. Final exact-ZIP capture and owner review pending. |
| FPA-UI-HELP-01 links | Implemented; partially verified | Local links in 10 user/contributor guides pass check_docs.py. Every external target and native Help screen has not been independently established. |
| FPA-UI-LOCATIONS-01 | Implemented; partially verified | Four categories and Edit Locations have selected navigation, monitor and favourite tests; complete edit/delete/cancel, entity/history and physical acceptance remain open. |
| Core location and mobile search | Implemented; partially verified | Home, saved/temporary and client-location/manual fallback flows have selected synthetic coverage; client isolation, denied/stale/inaccurate and Companion matrix remain open. |
| External directions | Implemented; partially verified | Synthetic external handoff exists. Google/Waze/Apple device, fallback, isolation and return matrix remains open. |
| FPA-GEO-SEARCH-01 | Incomplete or scope unresolved | Saved-station matching and manual map selection are labelled; general locality/address selection and b6 applicability remain unresolved; no geocoder authorised. |
| FPA-UNCERTAIN-03 | Incomplete | Only attested pre-transport subset is wired; ambiguous, handed-off, compound and legacy work stays held. Full original scope remains unresolved. |
| BETA-02 coverage/status | Implemented; partially verified | Selected FuelCheck/source availability paths covered; complete provider/state matrix and physical acceptance remain open. |
| BETA-03 fresh setup | Implemented; partially verified | New connections remain off; blocked-socket tests cover five providers and 26 setup/review cases. Accounting review is an explicit owner procedure, not machine proof of human review. Changed actual HA journey and first-install/restart matrix remain pending; no live setup authorised. |
| BETA-04 provider configuration | Implemented; partially verified | Selected forms and pause/restart coverage exist; all forms, permissions and retained-identity matrix plus physical acceptance remain open. |
| BETA-05 public documentation | Implemented; partially verified | Current local guides and links checked; final public wording/screenshots remain tied to existing Overview decision. |
| BETA-06 native HA operation | Implemented; partially verified | Prior source native boot/restart/reload/cancel and management witnesses retained; final-source native gate and full upgrade/identity/permission matrix remain open. |
| FPA-ARCH-UNITS-01 | Implemented; partially verified | Library suite passed 926 current cases; selected measurement/series identity tests exist. Physical and remaining candidate-specific checks remain open. |
| FPA-OVERVIEW-01 / FPA-DOCS-01 | Awaiting owner decision | Revision 9 and final public documentation remain separately controlled; this candidate grants no publication approval. |
| BETA-07/08, ARCH-02–07, Phase 2 | Incomplete or later phase | Retain their recorded boundaries; detailed BETA-07/08 original criteria are unavailable and are not invented. |
| Provider API activity Dev5 feedback | Implemented; locally verified | Main explanatory paragraph and two specified phrases removed; Help has three requested bullets and explains FPA limit versus provider allowance. ON/OFF/held/unknown states and meaningful uncertainty checked in Chromium and WebKit across three viewports. Reference supplied JPG; separately named (1).webp was not present in the owner-feedback folder. |
| Final source/package and UI Review | Awaiting verification | Current runtime Linux suite passed 1,647 cases plus 21 subtests; matching native Atlas run 52252300302 and library run 52252188677 passed. G-01–G-06 investigation passes on enrolled receipts. Exact-source browser, deterministic ZIP and exact-ZIP capture/activation remain mandatory. Prior 70c789b ZIP and review preserved. |
| Physical storage, reset and public b6 | Awaiting physical acceptance / separate approval | No physical savings, installation, reset, provider activation, legacy deletion or public release is authorised or claimed. Public b6 remains NO-GO. |

**Reused Help capture evidence:** The existing verified `70c789b` Help
manifest contains 50 current entries with desktop, tablet and phone captures;
all 50 contain the Further assistance wording. Its 51st entry is the removed
Dev5 `settings.favourites` label; Dev6 has `settings.favourite-stations`.
This text/capture count does not verify every link target, native schema variant,
readability, setting-specific completeness, or the later changed source.
Those remain open until the corresponding source-bound checks and audit.

**Interruption:** No installable candidate was proposed. The immediate technical
blocker is unresolved native per-user instant formatting: current server-side
formatting fails the requirement, while the standard native datetime selector
does not convert instants to the client zone. The supported frontend/client
presentation path and recipient-independent notification need implementation
and verification; this is not a provider-policy or owner-approval blocker.
Help/compliance reconciliation and final source-bound gates also remain.
Next resume from local recovery continuation 162 and continue those tasks.

**Continuation checkpoint:** Receipt-before-accounting is now covered for explicit
QLD/VIC/NT and WA enablement, including a failed review save; 26 setup tests
passed. The native UI journey was changed for paused setup but has not run in
Core. The native broad-marker fixture and portable collector now report a
restart hold instead of obsolete legacy-deletion timings; their offline receipt
validation tests passed 59, but native Linux execution is still required. The
new storage status wording passed isolated Chromium and WebKit checks.
Native date/time is unresolved: the HA frontend stores per-user preferences,
but local device zone and system hour format are client-only; backend-formatted
flow text cannot infer them. Shared notifications also have no single viewer.
The installed Core native datetime selector was inspected: it renders separate
locale-aware date/time inputs but treats its value as a wall clock, so it is not
by itself an instant-to-user-zone formatter. The frontend preference is stored
under the per-user `language` key, but browser local zone and system hour cycle
are not supplied in native flow data. A safe implementation must account for
these cases and the recipient-independent notification separately.
Complete a supported presentation design and real Core tests rather than claim
instance-zone English formatting meets the user preference requirement. Help
completeness and each provider use/retention path remain unverified. Previous
ZIP and UI Review are preserved and are not approved for installation.

**In-progress evidence:** the old broad-marker deletion and automatic first
activation were reproduced in offline fixtures. The current development source
holds all automatic maintenance for a store with a broad legacy marker; it
does not rewrite the marker or accounting. This is deliberately conservative:
compaction for that store is held and sustained acquisition can later reach a
journal safety limit. Separate recurring authority on a store without the
broad marker remains independently exercised. The affected journal suite passed
55 tests and 43 subtests after updating old broad-deletion expectations.
New setup completion leaves new connections off, and five local credential-save
paths passed synthetic blocked-socket tests. Revised onboarding plus pause tests
passed 53; storage statistics and advanced controls passed 89. These are focused
local tests, not proof of the full no-request setup or explicit accounting review.
Native/browser setup and revised native evidence collection require real Core/Linux
verification. Native per-user time semantics, Help and compliance remain open. No candidate build,
live HAOS change, provider request, migration or deletion was performed.

Owner requires the existing broad-marker retirement to be held, fresh provider
setup to remain paused pending accounting review and explicit enablement,
correct native user time presentation, and applicable Help/compliance work.
Affected: journal maintenance, legacy bodies/events, entry and scheduler
lifecycle, request accounting, native presentation, provider policy and docs.
Preserve existing markers, accounting, holds, configured options and approved
provider decisions; no live migration, deletion or provider requests. Reproduce
broad-marker retirement and automatic initial activation with disposable
fixtures. Add negative witnesses for old markers, restart, no request/enable,
later explicit enable, cancellation and accounting; run affected regressions,
full source-bound Atlas/library, Linux lifecycle and UI, package and review.
Use a separate worktree to preserve the existing ZIP and verified UI Review.

## Physical acceptance blocker — v0.2.0b6.dev1, 15 December 2026

Impact under investigation: existing-installation panel startup and local
catalogue HTTP response, populated-store restoration and monitor initialisation.
The owner reports the panel remained on “Loading FPA settings” hours after
setup. The supplied startup log records completed component and entry setup,
including 96.44 seconds in routine restoration (VIC load 48.85 seconds and NSW
prepare 23.94 seconds); it does not establish a deadlock or show a catalogue
request outcome. The actual panel uses authenticated HTTP for its initial
catalogue, not an FPA WebSocket command. Establish the specific failure before
changing runtime. Compare the published b5 baseline and a populated synthetic
upgrade; preserve credentials, stored data, identities and request safeguards.
Verification must cover real Core plus the actual panel and pending/error paths,
not solely the UI Review's mocked catalogue. No physical installation, provider
request or operational data modification is authorised by this investigation.

The owner confirmed the catalog POST remained pending and native diagnostics
also failed to download. A controlled concurrency witness reproduces the actual
row-cache/routine-lock inversion with configured WA and VIC in the candidate;
the same witness does not reproduce it against b5. Candidate WA status added a
routine-lock acquisition to compliance evaluation while the row-cache lock was
held; the status broker can hold those locks in reverse order. This is a
confirmed code-level deadlock consistent with both symptoms, although no live
thread dump was available to prove that exact interleaving on the owner's HAOS.
Resolve compliance before taking the row lock and retain the decisions in the
generation key. A bounded initial-catalog warning prevents an indefinite loading
message without automatic duplicate requests. Physical verification remains open.
The deterministic witness exercises the candidate's actual WA status and row
construction: it reproduced the opposite lock order in dev1 but not b5; the
corrected order completes both catalog and native diagnostic paths. A separate
synthetic upgrade using stores authored by b5 restored 8,192 observations each
for NSW and TAS, 2,048 VIC and 500 NT rows and returned HTTP 200 from the actual
catalog handler. It did not reproduce the owner's hang and did not include a WA
store, so it cannot substitute for physical acceptance. In single synthetic
large-workload samples, b5 and dev1 routine restore were 18.45s and 10.16s;
these Windows warm-cache measurements do not establish HAOS performance or
explain the observed 96.44s physical restore.

## Verification compatibility — 14 December 2026

Impact: offline test isolation and source-bound verification evidence; no product
runtime or provider behaviour changes. The UI Review Git-discovery test cleared
and restored the complete process environment. On Windows this removed inherited
empty Git configuration values from later child processes, causing unrelated
synthetic Git tests to fail. Limit the test override to an isolated environment
mapping. The original failure was reproduced with the UI test followed by the
Git test; both affected Git tests pass after the correction. Complete applicable
suite and native acceptance remain required. Workflow evidence retention and
approval remain open; a hosted aggregate pass is not a G-01–G-06 acceptance.

The proposed targeted-native acceptance scope reuses the isolated STARTUP-04
runner and adds a reviewed export of JUnit outcomes, approved collection and
source-relative import observations. Raw runner paths and test output remain in
the isolated run. The export checks the source fingerprint, enrolled collection
and fixture profile, actual imported bytes and complete passing outcomes; local
rebinding independently checks source bytes again. The proposed workflow is not
activated or verified on GitHub. Review the exact workflow and guard changes,
synthetic node identifiers and artifact privacy before any activation; do not
infer native or packaging acceptance from the local proposal tests.

The first isolated native run `49192505733` failed collecting two WA test
modules: their shared synthetic helper used a top-level import supported by the
ordinary runner's extra search paths but absent from the isolated worker. Use
its repository-qualified module name, retaining the isolated runner and all
test coverage. The failed run is not acceptance evidence; rerun native checks.

The second native run `49193018906` collected the suite but failed the native
UI receipt test because it executes Node while the isolated verification guard
permits only Python and Git subprocesses. The required test must not be marked
as passed without running its actual assertions, and the existing guard must not
be bypassed. The namespace also clears `GITHUB_ACTIONS`; the ED-32 fixture then
uses the runner's existing private home without invoking sudo. Adjacent test
subprocesses were inspected: the Node collector is the identified additional
executable conflict. Hosted Contribution has separately exercised the collector,
but its aggregate result does not replace the gate's native observations.

FPA-GOV-01 / FPA-CI-EFFICIENCY-01: independently reproducible verification,
consistent collection across supported environments, early downstream delivery
dependency checks, and end-to-end development-to-installation integrity remain
required. Remove unnecessary overlap without omitting required observations.
Broader process simplification remains deferred until after candidate delivery.

Implementation proposal: retain the complete Python/Node suite in Contribution
with source-bound, sanitized per-test receipts for guarded internal branches;
retain native Linux, ED-32 and Core lifecycle checks in the existing isolated
runner. Both results are required; the library's independent native lane is
unchanged. The protected workflows and exact guard allowlist still require their
specific activation approval before either hosted result can be claimed.

## Development candidate identity

Impact: change only the local candidate's manifest, build metadata and matching
frontend asset identifiers to `v0.2.0b6.dev1`, distinguishing it from published
v0.2.0b5. Verify version consistency, startup, UI cache identity and the complete
applicable release suite. This does not publish, tag or authorise production use.

## ED-32 synthetic Core restart — verification scope

Before release, exercise the real isolated Home Assistant restart with a
checkpoint migrated while that synthetic Core is stopped. Preserve the existing
private-store validation, exact accounting and sensor identity checks. This is
test-fixture work only; no runtime activation, provider access or live migration.
Run both native browser lanes and affected runtime checks with source receipts.
Run 49110583173 correctly failed both browser lanes: the new test helper assumed
v1 event lists exposed the v2 `.tip` attribute. Reuse the existing sequence-tip
adapter for both representations and repeat the affected verification.

## ED-32 native fixture placement — 13 December 2026

Impact: native Linux test fixture placement only; product storage, ACL checks,
provider requests and accounting are unchanged. Hosted run 49107392995 failed
two ED-32 tests with `private_posix_acl_rejected` beneath the runner home; 1,348
other tests and 21 subtests passed. Existing native UI evidence records inherited
ACLs under runner home and uses an approved fresh private `/var/lib` fixture.
Use the existing CI fixture provisioning routine, preserving real hardened storage
checks. Verify the two tests on native Linux and repeat the affected full run.
Run 49108106197 reached the fixture cleanup after both tests' assertions but
failed because the runner cannot remove an entry from root-owned `/var/lib`.
Use non-recursive privileged `rmdir` solely for the validated empty test leaf;
retain the failure until the corrected source completes native verification.

## FPA-DOCS-01 — editorial continuation

Impact: public configuration, entity, search, support and provider guidance removes historical
development-build labels while retaining operational behavior and provider
conditions. Documentation-only verification covers changed paragraphs, local
links and the Git diff; no acquisition, storage or lifecycle behavior changes.

## BETA onboarding acceptance — 12 December 2026

Run 48908027783 passed Contribution for head
`5161e539d750f89d79328449b4cb54a409fdc650` and tested merge
`1924d831896279539d958f2398af391e8352f842`: 1,346 runtime tests, 21
subtests, 36 native browser journeys, and three source receipts. Native
favourites, statistics, bidirectional monitor changes, backup interchange and
browser-write retry, and provider pause/reload/resume passed across both engines
and independently initialised desktop and phone. A subsequent local offline
test uses synthetic QLD and WA responses through one real routine host and
separate accounting journals, then restores both caches while disabled without
new requests. A full synthetic Core restart journey is prepared and requires
hosted execution. Physical HA acceptance remains separate.

FPA-DEV-EFFICIENCY-02: continue authorised development through hosted results,
inspect job logs, distinguish product, test and external failures, correct
routine defects and repeat affected verification. Use bounded waiting and
preserve all repository, provider, security and owner approval boundaries.

Run 48899720879 passed 1,326 runtime tests and 21 subtests, while both browser
lanes reached the new native favourite and statistics paths then failed because
the test attempted to use a hidden Settings link from Stats. Run 48906229970
passed the corrected navigation and reached provider pause; both engines then
showed that hidden Advanced fields blocked form submission. The provider forms
now allow the Advanced section to be omitted and retain saved limits and timing;
omission never authorises recovery. The change applies to all provider forms,
with focused checks for explicit and omitted sections, limits and pause paths.
Hosted browser acceptance and Contribution remain outstanding.

Owner independently reviewed run 48894712281: runtime passed 1,319 tests and
21 subtests, impact and metadata passed; Chromium could not install dependencies
because Microsoft's Ubuntu repository returned HTTP 403. WebKit exposed a real
native favourite defect: an optional name was required by both form and handler.
The form and handler now accept an omitted or blank name and use the station
name; explicit names remain supported. Adjacent native administration forms were
reviewed for equivalent optional-label inconsistencies. Mandatory Contribution
failed correctly; the corrected candidate requires hosted browser verification.

Owner independently verified run 48791368234 for head `3b33c70a02ac5927a3c7d80001c5ce0c49b24e04`
and merge `70a84e8347b091e22443cf19d51f0fd85841a893`: 1,315 runtime tests,
21 subtests, 32 native browser journeys, all three source receipts and mandatory
Contribution passed. Subsequent verification adds an offline multi-provider
planning check and non-administrator backup operation checks. It extends genuine
HA journeys to cover native administration, changes in both interfaces, provider
pause/resume and browser preference isolation; these additions require hosted
execution and are not yet accepted. Corrected update-help wording that incorrectly
required separate approval after automatic initial setup. Existing offline tests
cover interrupted server restore and recovery; the earlier hosted journeys cover
both backup entry points and browser-write failure with retry. Genuine multi-provider
acquisition and physical HA acceptance are not established by this evidence.

## FPA-BETA-ONBOARDING-01 — approved consolidated candidate, 8 December 2026

Baseline is verified Draft PR #6 at `4aefb4e260adce6f3f0b426ddb2a95aff7b41333`.
Published b5 `3e456db2e8389cba495298286f67b830837ce432` remains the operational
reference. PR #6 remains intact; the additive `codex/fpa-beta-onboarding-01`
checkpoint branch starts at that exact pin, without history rewriting. Reuse
its 1,209 tests/21 subtests, independent library 883 tests/88 imports and genuine
Linux Chromium/WebKit journeys only where subsequent changes leave them applicable.
Complete library provenance and all provider/accounting/privacy safeguards remain.

### Priority dependency — FPA-ARCH-UNITS-01

Owner instruction, 8 December: international currency, fuel quantity/volume,
price-scale and distance independence is an existing requirement. It precedes
final BETA-06 and BETA-05 acceptance. Continue existing checkpoints; no restart,
overview redraft, overseas provider or conversion infrastructure expansion.

Impact recorded before correction: shared measurement/basis validation and
comparisons, HA-owned native sensor/presentation boundaries, panel price/distance/
radius display, user measurement preferences, explicit stored/history contracts
and documentation. Preserve Australian numeric values, ranking, km calculations,
entity/unique IDs, `AUD/L` measurement series and existing `radius_km`/`distance_km`
attributes. No FX conversion, incompatible currency comparison, schema migration
or history reinterpretation. A material measurement-contract migration needs a
specific owner decision before implementation.

Reviewed authority: product vision section 7 explicitly preserves provider-native
units, explicit canonical quantities and independent display units; C-018/C-060
establish kilometre straight-line calculations; C-266 requires exact scale,
currency and quantity evidence. Canonical `PriceBasis`/provenance and exact queries
already represent non-Australian bases and reject incompatible selections.
Australian adapter declarations are legitimate, not generic defaults to remove.
Confirmed presentation assumptions: the dedicated panel accepts only AUD/L,
uses a fixed Australian dollar label and always renders kilometre distances;
native monitor sensors assign AUD/L globally. Kilometre field names alone are
not a conformance defect: their explicit canonical meaning and existing attributes
must remain compatible. Generic cached ordering and HA row projections need
explicit basis-boundary review before future measurements can be accepted.

Verification scope: exact synthetic AUD/L, USD per US gallon and GBP/pence per
litre; explicit US versus imperial gallon distinctions; same-currency volume
conversion and scale without display rounding in ranking; mixed/unknown currency
or quantity rejection; metric/imperial distance presentation independent of price;
native unit/state/attribute/identity and Recorder contract preservation. Reuse
unchanged acquisition/accounting/lifecycle evidence. Expanded affected regressions,
complete library provenance and independent native verification precede candidate
acceptance. Original pending native administration draft is retained unwired while
this priority correction proceeds.

Measurement integration checkpoint: runtime `db55e8956d8a389c1331999c07e720eab5733a70`
and Linux verification commit `795c986fb951bc50bfa6123c138872a30cf458f9` have
identical runtime bytes. [Private native run 48521361491](https://github.com/LoznOz/fuel-prices-atlas-lib/actions/runs/48521361491)
passed 908 tests and 89 isolated imports. Atlas bundles the complete 84 Core and
eight SDK files from committed objects and matches their manifest hashes.

Retained Australian source bodies rebuild typed bases at their admission
boundaries. FuelCheck and VIC carry their existing observation bases. QLD, WA
and NT declare the basis of their existing evidenced scale. Atlas excludes
missing or incompatible bases before cached ranking and monitoring, including
future prices. Existing Australian price entities and favourite history accept
only AUD/L. The shared library retains its historical homogeneous-caller API
for external unannotated projections. Atlas does not rely on that fallback.

The real Core authored-cache comparison with published b5 matched 154 eligible
rows and four usable price entities exactly, including states, entity/unique IDs,
units, state class and all attributes. Both runs retained 75 checked original
body/journal files byte for byte and attempted zero provider sessions. The
comparison exercises NSW/ACT-side, Tasmania, VIC and NT projections with the
existing synthetic storage and provisioning seams. Separate affected tests cover
FuelWatch and incompatible prices; it is not a physical or production database
migration test. Existing `AUD/L` measurement series and the kilometre meanings of
`distance_km` and `radius_km` are stable. HA requires consistent comparable values
for recorded statistics. See [sensor guidance](https://contributors.home-assistant.io/core/entities/sensor/)
and [long-term statistics](https://www.home-assistant.io/docs/configuration/long-term-statistics/).

Panel presentation follows HA length units for distance and radius summaries.
Radius input and stored kilometre values keep their existing contract. Synthetic
AUD/L, USD/US gal, GBP/L displayed as British pence, and ambiguous gallon cases
passed in Chromium and WebKit. There are no overseas providers or foreign HA
entities. Independent Linux library plus local 169 affected Atlas tests and six
frontend profiles per browser passed. The remaining onboarding integration and
full candidate verification retain their checkpoints. The native administration
working draft remains unwired and unverified.

### Checkpoint A — impact and user journey

Impact recorded before implementation: HA configuration/options/subentry flows,
provider-status presentation, acquisition consent and existing scheduler wiring,
monitor administration, optional panel registration, portable settings entry points,
translations/Help, public documentation and synthetic native journeys. Acquisition,
credentials, lifecycle, persistence and identities require expanded affected tests;
UI-only checks cannot establish these properties. No live requests, operational
changes, main merge, release/version advance or intermediate installation ZIP.
ED-31/32 acquisition/storage assessment is read-only: no changed retention,
provider conditions, fixed schedules or request-limit policies.

The retained tester feedback in FPA-OVERVIEW-01 sections 7/9 identifies unclear
purpose, excessive documentation, opaque code organisation, persistent-storage
questions and preference for native HA sensors. This task's BETA-02–06 requirements
are the current implementation authority. Approved Overview Revision 6, supplied by the owner on 8 December, supersedes
Revision 5. Its exact source SHA-256 is
`cf73bbe33bd7bdf95cec0c4aa415747a4c469a25288ae6d87899f8b95e1c82a3`.
Use it as the product/editorial reference; qualify implementation-specific claims
against this verified candidate. Preserve the supplied reference unchanged.

| Journey | Baseline behaviour | Required candidate behaviour |
| --- | --- | --- |
| Install/configure | Native Add FPA → country → one jurisdiction → connection guidance → credentials save; add FPA again, repeat country/region → access confirmation → fuel/radius. | One guided native journey; choose coverage, save each required independent connection, select preferences once and continue without repeating Add/country. Shared NSW/ACT/TAS uses one connection. |
| First prices | Saving is local only; source-use review and Routine updates enablement are separate; panel exposes more operational status. | Explain source conditions and defaults, collect explicit acquisition authority, reuse charged scheduler acquisition, show honest validation/progress/readiness and native sensors without opening panel. Saving alone never implies authentication. |
| Provider administration | Independent provider options include all routine/recovery controls together; coverage and acquisition meaning can be confused. | Independent pause/resume retains credentials/evidence/prices; factual status and optional Advanced settings, preserving provider-specific limits/timing and guarded recovery. |
| Consumer administration | Preferences and saved places are native; favourites/area/extrema/history/portable backup are primarily panel routes. | Native menus/actions reuse existing authoritative monitor/settings/restore functions; dedicated panel remains complementary and independently optional. |

Native mechanisms: ConfigFlow for connection creation and supported follow-on flows;
reconfigure for existing connection data, reauth for expired/revoked credentials;
OptionsFlow for behaviour/preferences; existing saved-location subentries for places;
authenticated native actions/options for monitor/history/portable settings; native
diagnostics and Repairs retain their established roles. Use genuine progress tasks,
not success before usable data. Match APIs to installed Core 2026.12.0 and retain
minimum-version compatibility or report a specific unsupported requirement.
Official references reviewed: [config flow](https://contributors.home-assistant.io/core/integrations/config-flow/),
[options flow](https://contributors.home-assistant.io/core/integrations/options-flow/),
[progress](https://contributors.home-assistant.io/core/integrations/flow-steps/).

HA owns entries, credentials, owner/admin permissions, consent presentation,
lifecycle, entities, storage wiring and UI. Reusable domain/provider decisions remain
library-owned. Do not duplicate stores, sensors, acquisition paths or settings.
New native entry points call existing functions with the same checks. Preserve all
entry/resource identities and upgrade history. Material contract or policy changes
require a specific owner decision before implementation.

Verification plan: focused flow/schema/status/monitor/panel/settings tests during
changes; expanded offline concurrency/cancellation/restart/accounting/failure cases
where touched; existing Linux native Contribution checks at consolidation. Extend
genuine desktop AND independently initialised phone setup with synthetic credential
and credential-free providers, shared coverage, NT progress, authority/cancellation,
first native sensor values, pause/resume, panel off/restart, both backup entry points,
upgrade identities and nonadmin/security boundaries. Keep b5 and Dev76 unchanged;
new candidate review binds intended public version plus exact commit/date/status.
Do not expand Windows native dependency or local Linux infrastructure scope.

Native administration slice C1: optional panel implemented in the existing owner
options and registration boundary. Default remains enabled; false removes only
the panel. Shared routes/runtime remain independent. Malformed/duplicate owner
preferences fail closed for panel exposure without stopping acquisition. Fourteen
focused offline cases pass (toggle/idempotence, saved-disabled startup projection,
strict input, provider-entry isolation and retained runtime/settings). These are
component tests, not a complete restart/native-browser acceptance claim. Full
native restart/permission/upgrade verification remains due at consolidation.

#### BETA-06 portable backup entry point decision (10 December 2026)

The native options draft remains unwired. Its empty browser input creates a
valid-looking but incomplete YAML export, and its restore discards the
browser fields returned by the shared restore planner. The private restore
journal deliberately covers only installation settings. Startup replay cannot
restore browser data. Each browser stores its own preferences using keys scoped
to the HA server and signed-in user.

The [HA flow guidance](https://contributors.home-assistant.io/core/integrations/flow-steps/)
documents forms, menus and external steps. Forms submit declared fields. The
Core frontend owns the selector registry and custom flow preview allow-list.
File and text fields can carry YAML but cannot capture or apply another
component's browser preferences. A standard HA system backup has a different
scope and cannot substitute for portable FPA YAML.

Recommended decision: allow HA Settings to launch a separate administrator-only
backup screen within HA, even when the optional FPA panel is disabled. The
[documented custom panel mechanism](https://contributors.home-assistant.io/frontend/custom-ui/panel/)
can provide the same authenticated HA frontend context and no sidebar entry.
Both entry points should use one browser backup component and the existing API,
YAML v1/v2 validator, preview fingerprint, server journal and recovery. Keep the
existing storage keys, no new persistence, no payloads in URLs, and enforce
authorization at the API on every operation. Verify the Settings link on supported
HA and Companion clients. This would add a custom frontend surface to the native
journey, so obtain owner agreement on that boundary before implementation.

Alternatives: a strictly stock native-flow implementation needs an upstream HA
frontend extension; meanwhile full backup remains in the optional FPA panel.
A labelled server-only native export and restore changes scope and cannot be
called equivalent; representing missing preferences as real defaults risks
overwriting the destination browser. Server-side browser preference storage
requires a migration, device identity and revised privacy/retention contracts.
Neither alternative is recommended for BETA-06.

Owner approved the Settings-launched backup screen on 10 December, including
operation without the dedicated interface. The implementation registers an
admin-only HA custom panel without a sidebar title and links from the owner
options result. It uses the same browser component and API from both routes.
It keeps the existing YAML v1/v2 validation, data exclusions, storage keys,
preview fingerprint and recovery journal. It distinguishes unreadable browser
preferences, failed browser writes after confirmed HA completion, and unconfirmed
server outcomes. The administration draft remains unwired pending verification.

Potential Core inclusion: the browser-owned preference scope and the portable
settings contract can remain independent of the frontend route. The custom
screen uses HA's existing panel contract, but integration-owned JavaScript and
the private ConfigEntries flush already used by restore would require upstream
maintainer review. Check whether a first-party frontend surface and supported
durable config-entry write can be provided before proposing Core inclusion.
This checkpoint changes neither the recovery journal nor its persistence APIs.

Verification on Windows: 37 affected tests passed, including existing YAML,
permissions, lifecycle and disposable HA store recovery tests. Chromium and
WebKit each passed the shared component through the dedicated desktop and
Settings phone paths using synthetic HA transport, with profile isolation,
failed browser writes, rollback and retry. The Linux native journey still requires
evidence. Physical HAOS and Companion acceptance remain distinct.

The first Linux Contribution run (48536777756) stopped before frontend tests.
Forty-one identity checks shared a projection fixture that omitted the explicit
Australian price basis. The fixture now projects its source row's basis and
asserts that it is Australian. No production code or measurement pins changed.
All 98 cases across the three affected identity suites passed locally afterward.

Run 48538359986 passed all 1,281 runtime cases and 21 subtests, then saved the
provider and Fuel Search entry using the real HA frontend with zero provider
dispatches observed during owner setup. It exposed an onboarding compatibility
issue in the pinned HA frontend (20261125.4). The frontend passes both a handler
and a continuation ID when chaining into Options Flow, and gives the handler
priority, opening ordinary owner options. The verification driver now records
that outcome and continues checking backup from the saved entry through normal
Settings navigation. The automated onboarding gate remains failed when the
continuation is not verified. No runtime onboarding workaround was introduced.

Onboarding slice B1: one country/coverage form groups shared FuelCheck coverage;
missing independent connections are saved once, then supported Core follow-on
flows continue to shared preferences and each provider's existing update options.
Existing provider schemas/identities are verified, duplicates/corruption held and
no credentials cross the continuation boundary. Source-use review and accounted
acquisition remain authoritative; no standalone validation/download is added.
Native readiness reuses the existing issue classifier, bounded loaded projections
in the executor and actual HA price-entity state. Active pending reservations are
not classified as errors. Current local affected verification: 62 cases pass;
existing notification/lifecycle evidence reused where source is unchanged. Prior
fixture/wording witness failures remain retained. Genuine native multi-provider,
independent phone, first-price and lifecycle acceptance are still outstanding.
Official minimum Core 2026.11.3 source supports async_on_create_entry/next_flow;
matching Core 2026.12.0 drives the existing Linux frontend checks.

Provider-control slice B2: native Advanced sections flatten into the unchanged
operational schema before the existing provider-specific options handlers. Approved
labels and local-limit explanation are updated; FuelWatch keeps its fixed schedule
and no interval fields. First-save ceilings, later restrictions, consent, accounting
and retention are unchanged. Eighteen focused cases cover saved/default roundtrip,
strict section boundaries and actual pause submissions across all five connections;
75 affected cases passed before adding those five submission cases. Original
provider tests retain their semantic defaults/bounds checks for the new form shape.
Native visual/keyboard and expanded active-operation/upgrade checks remain due.

Recoverable local checkpoints: A `d4b1e32`, C1 `92b74c0`, B1 `5aa5d14`.
No source rewrite; shared library runtime remains the exact PR #6 bundle.

Checkpoint state: A source/journey/impact review recorded; B/C implementation and
D assessment in progress; E final editorial consolidation uses the supplied approved Overview Revision 6.
Exact baseline is above; subsequent recoverable commits and evidence belong here.
Next activity: implement native onboarding continuation against existing connection,
review, routine scheduler and consumer preference boundaries; focused synthetic tests.

### BETA-06 native monitoring administration

The existing monitoring coordinator provides native options for favourites,
area monitors and statistics. Actions recheck the authenticated administrator
and active owner, use coordinator revision checks, and persist through the
existing monitor authority. Backup and Restore remains the shared authorised
screen. The obsolete server-only backup draft is excluded. Native browser and
complete lifecycle verification remain pending.

### Initial provider activation decision

The owner accepted Home Assistant's normal deferred Config Entry saving for
initial setup. The Config Flow carries the administrator and identities of
only connections created in that journey. Completion uses the existing
provider receipts, routine defaults and accounting preparation. It commits
enablement through the provider Config Entry after rechecking both loaded
entries, the administrator and the original settings. Normal HA option updates
apply the configuration. Existing connections, including paused providers,
keep their settings. The old automatic Options Flow chain is superseded.

FuelCheck's unresolved subscriber terms scope predates this checkpoint. NSW,
ACT and TAS still use one OneGov connection and one accounting budget. Initial
activation uses the same scheduler, operations and bounds as manual activation.
Setup links the provider terms and discloses that updates will start. QLD, VIC,
NT and WA retain their existing FPA source-use receipt requirements. Owner
acceptance of the HA persistence window confers no additional provider rights.

If HA loses the entry in a crash, the routine journal remains bound to its
original account and connection. A replacement identity fails the existing
origin check and the journal is retained for review. An interrupted flow
before enablement leaves any already created provider disabled. Explicit
disabled options take priority over pending setup. Native and crash-recovery
acceptance remain subject to targeted verification.

## FPA-CI-EFFICIENCY-01 — assessment and proposal, 11 December 2026

Review only. No workflow, hook, guard, protection, acceptance policy or runtime
change is authorised by this assessment. Preserve branch
`codex/fpa-beta06-backup-verification` at `eb4e114d3a4ecbbea797da925db537c2bf4a4287`,
PR #7, original development branches and the unwired native administration draft.

### Current evidence and limits

Contribution `impact` classifies documentation, frontend assets and all other
paths. An unknown path, workflow or test driver is `runtime`; its PR diff is
against the target base, so a test-only follow-up on a PR already containing
runtime changes remains `runtime`. `verify` combines metadata, the full runtime
suite and both browsers into a single job. Chromium runs before WebKit under
shell fail-fast. The native browser script combines unrelated journeys and fails
at completion for the independently observed onboarding continuation defect.
Consequently Chromium's failure prevented WebKit in run 48540943999 despite
separately passing Chromium backup journeys. That run completed 1,281 tests and
21 subtests; the test summary reported 23.93 seconds, excluding installation,
runner allocation and frontend execution. This is one measurement, not an
estimate of the total time or a universal benchmark. Initial run 48536777756
failed 41 identity tests because a synthetic projection omitted the required
price basis; the corrected 98 affected identity tests passed locally, and the
later full run passed. These are source-specific observations.

`required` already runs with `always()` and checks both prerequisite job results
for success. Skipped, failed, cancelled or missing prerequisite results cannot
pass that check. The push guard inspects the outgoing history and rejects any
unapproved Actions workflow blob even if later restored. A guarded push also
failed closed on repeated GitHub HTTP 503. Do not weaken either control. The
existing rerun-job feature operates at job granularity and retains the original
SHA and ref; the current combined job therefore repeats its full contents and
cannot test a corrected new commit. GitHub hosted execution and remote guard
verification remain dependent on GitHub availability.

Existing tools to retain: Windows offline targeted pytest and synthetic isolated
Playwright; `tools/visual_review/test_native_ui.cjs` with real pinned Core/frontend,
loopback isolation and an engine argument; synthetic `test_backup_ui.cjs`;
`tools/readiness/test_ui.cjs`; the `native_review.py` fixture and its restricted
private CI location; `tools/engineering/verify_local.py`, collection/import
receipts and G-01 through G-06. Linux CI already provides actual HA dependencies.
Windows genuine native dialogs remain blocked by missing official dependency
wheels. No existing general-purpose on-demand targeted Linux workflow was found;
`startup04-native.yml` is restricted to its separately controlled proposal
branch and cannot be repurposed without review.

### Recommended design — proposed, not implemented

1. Keep the protected `Contribution verification` required check and strict
   branch protection. In `.github/workflows/contribution.yml`, split metadata,
   runtime and browser engine execution into distinct jobs, with Chromium and
   WebKit independent and matrix `fail-fast: false`, or two explicit jobs if
   that makes the final result easier to audit. Split onboarding and backup
   journey reporting using the same `test_native_ui.cjs` implementation and
   shared fixture; no cloned frontend or duplicate backend. Preserve all current
   required cases in consolidated acceptance. A failure in one journey must not
   stop independent evidence collection, but must fail its own result and the
   aggregate gate. Decide explicit scope/profile before running; no conditional
   test selection may silently reduce the existing final suite.
2. Add a small, explicitly selected targeted development entry point to the
   existing `tools/visual_review/test_native_ui.cjs` and `tools/readiness/`
   runner, with named allowlisted journeys and engine, no dynamic shell commands.
   A genuine backup journey must have a separately initialised synthetic HA owner
   fixture and expose which setup was used. Each run needs fresh isolated user,
   browser and storage, no provider session, real HA API and actual frontend.
   Retain the complete consolidated driver for release and preserve cancellation,
   permissions, restart and adversarial test coverage. Selection must identify
   executed, failed and omitted cases, never present omitted work as passed.
3. Prefer a separately named `workflow_dispatch` development-only workflow,
   with read-only permissions, reviewed pins, explicit target commit, engine and
   journey allowlist, and no publication or deployment privilege. GitHub requires
   a dispatch workflow file on the default branch; its activation therefore needs
   the normal protected PR, guard and owner approval first. Until then, reuse the
   existing approved workflow and Windows synthetic tools. Evaluate a manually
   triggered existing-runner job only after authority and availability are known.
   A targeted workflow must never supply the mandatory check name or imply release
   readiness. Retain source commit and tested merge SHA separately, workflow/blob,
   dependency lock hashes, HA/frontend versions, engine, fixture/profile hashes,
   selected and actual cases, outcomes, timestamps and evidence digest. Preserve
   privacy and avoid uploading synthetic credentials, auth profiles or private
   storage; logs and traces require redaction and bounded artifact retention.
4. Reuse source-bound results during development only when runtime, library,
   transitive dependency, test harness, fixture and environment inputs relevant
   to that result are demonstrably identical. Test-driver-only changes require
   the affected browser journey again. A manually asserted match or a cached
   green badge is insufficient. Missing provenance forces an appropriate rerun.
   Existing G-04/G-05 complete-suite/native receipts remain the release authority;
   this proposal does not relax their exact source, coverage or platform checks.
   Keep PR-base/merge SHA and candidate head distinct.
5. Final aggregation must know the expected applicable job set for the declared
   change scope and release profile, and require success for every mandatory
   entry. Missing, cancelled, failed or unexpectedly skipped mandatory jobs must
   fail. Only explicitly non-applicable optional jobs may be skipped; a docs-only
   profile is not equivalent to a release profile. Preserve `Contribution
   verification` name and strict branch requirements. Verify matrix aggregation,
   cancellation, stale results and skipped-job negative witnesses before adoption.
   Investigate GitHub's status-check aggregation semantics with a protection-safe
   disposable PR and retain existing native and source gates independently.
6. Reduce model polling by using the existing GitHub Actions status UI or a
   bounded `gh run watch`/job wait for one known run, exiting on completion,
   cancellation, timeout or new input. Record run IDs and a compact result once.
   Never claim a queued, skipped or absent lane passed. Notification automation
   is optional and would need a separate explicit request; avoid new services.

### Local Linux options and trade-offs

Home Assistant recommends a dev container and supports manual Linux setup. On
Windows this can use WSL2 and a Linux container, or an isolated Linux VM. Both
require separately scoped owner approval under FPA's existing local-Linux boundary.
A VM is more isolated but needs more maintenance; WSL2/container is convenient
but adds Windows/WSL/Docker configuration and host resource use. Neither is an
independent GitHub runner or physical HAOS acceptance. Any local option must
use disposable offline synthetic data, approved dependency pins, nonroot private
storage, network/provider isolation and no personal browser profile. Native ACL
semantics, browser binaries, port binding, Windows filesystem mounts, snapshots
and source receipts need a small feasibility test before promising equivalence.
Official HA environment guidance: https://contributors.home-assistant.io/core/development/environment/

### Efficiency, controls and acceptance

Parallel engine lanes can shorten wall time when runners are available and stop
one engine hiding the other; they may increase concurrent runner minutes, queue
pressure, artifact storage and maintenance. Per-journey runs avoid unrelated
repeated work during diagnosis. No cost or speed savings have been measured for
the proposed design. GitHub job reruns and artifact retention have access and
retention implications; protect credentials and never elevate PR code privilege.
See https://docs.github.com/en/actions/how-tos/manage-workflow-runs/re-run-workflows-and-jobs
and https://docs.github.com/en/actions/tutorials/store-and-share-data . Playwright
supports isolated browser contexts and API tracing for this existing non-Test
Runner driver: https://playwright.dev/docs/browser-contexts and
https://playwright.dev/docs/trace-viewer . HA recommends scoped component tests:
https://contributors.home-assistant.io/core/development/testing/ .

Implementation requires an owner decision on protected workflow/guard changes,
the targeted workflow's exposure and destination, and separately on local Linux
experimentation. Review exact workflow and guard blob changes and staged activation;
retain administrator enforcement, required-check identity and rollback. Test on a
dedicated protected-safe development PR, including independent failure, skipped,
cancelled, missing and stale-evidence witnesses; both engines and all selected
journeys; true native HA versus synthetic labels; redaction; reruns and concurrency;
and unchanged collection of mandatory release suites and G-01–G-06. Demonstrate a
full final Contribution run only at the meaningful consolidation boundary.
Measure baseline and proposed wall time, runner minutes and artifact sizes across
comparable commits before claiming efficiency. Keep onboarding continuation as a
release blocker. No implementation decision has been made by this review.

## FPA-CI-EFFICIENCY-01 verification trust boundary — design only

Decision: use a repository-scoped GitHub App as the sole publisher of the
existing required context, `Contribution verification`, from a metadata-only
workflow on protected main. This keeps execution in GitHub Actions and needs no
external service or self-hosted runner. The current personal public repository
cannot use an organization/enterprise required-workflow ruleset as a drop-in.
Do not migrate repository ownership to obtain one.

The retained main protection snapshot records strict freshness, administrator
enforcement and the required context from Actions app 15368. Verify live
settings read-only before activation. An Actions app pin identifies the app,
not the file that emitted the check. A PR workflow is loaded from its merge
revision, and the local pre-push hook only covers pushes that invoke it. Keep
these safeguards, but place the acceptance decision outside that trust domain.
GitHub documents that skipped/neutral required statuses may be accepted by
branch protection, so the independent publisher emits only pending, failure,
or literal success. An absent result remains blocking.

### Execution and review boundaries

- `.github/workflows/contribution.yml` remains a `pull_request` worker with
  existing strict isolation, pinned actions, independent jobs and no publisher
  secret. Its aggregation is diagnostic only and must use a different job
  display name from the required check. It includes the exact platform-provided
  merge, head and base SHAs and scope in service-generated job names/metadata.
  Use a fixed job identifier per lane. The existing manual targeted workflow
  remains a different identity and is excluded from publication.
- Proposed `.github/workflows/contribution-publish.yml` uses default-branch
  `workflow_run` requested, in-progress and completion metadata. In-progress
  covers same-SHA reruns, which do not emit requested. A name filter is only a wakeup signal.
  Re-fetch the expected numeric repository/workflow IDs, canonical path, event,
  run ID and attempt, PR association, exact current head/base/merge and API job
  conclusions for that attempt. Paginate, reject ambiguous associations and
  reject mismatches, missing/duplicate jobs, stale attempts or changed refs.
  Require the reported tested merge object to match the current PR merge object
  and verify its parents and the reviewed worker control manifest using GitHub
  read APIs. Do not use current head as a stand-in for the tested merge. Verify
  on a canary that GitHub metadata exposes these bindings, including fork
  associations and superseded attempts. If any authoritative field is missing
  or ambiguous, publish no success. Job names alone are never authoritative.
- Use only evaluator, impact policy and control manifest from the publisher's
  protected-main commit. Suggested paths are
  `tools/readiness/contribution_publish.py`,
  `tools/readiness/contribution_gate.py`, `tools/readiness/impact.py` and
  `tools/readiness/contribution_controls.json`. Compute impact from the exact
  base-to-tested-merge path diff with rename pairs/deletions included.
  Incomplete diff or unrecognised classification denies success. Unknown file
  paths retain the existing conservative runtime classification. The trusted
  manifest pins the worker workflow blob and the control closure (CI launchers,
  job-result generation, test inventory/collector configuration, fixtures and
  dependency manifests that can change what a green job means). Reject changes
  to those inputs until the owner enrolls exact reviewed bytes. Define and test
  the closure during implementation. A test-driver change may still run in the
  development lane before enrollment. Test execution remains scoped evidence,
  not proof that arbitrary application code is harmless.
- The publisher runs on a fresh hosted runner. Its ordinary token has only
  required read scopes. App credentials live only in a dedicated environment
  whose allowed deployment ref is protected main, with no PR refs or bypass.
  Give the App Checks write on Atlas alone and use short-lived installation
  tokens. Fetch only API metadata and blobs as data. The publisher never
  checks out PR code, runs candidate scripts, consumes artifacts/caches from
  workers, interpolates event text as executable code, or shares a workspace
  with worker jobs. Verify repository, ref and protected environment policy
  before releasing credentials. Use no `pull_request_target` execution path.
- Publish on the exact merge SHA accepted by GitHub for the required context.
  Confirm that binding on a canary, including base movement and fork PRs.
  Serialize publication per PR without cancelling an in-flight publisher and
  recheck current PR and attempt immediately before writing. Update one logical
  App check per revision and never let stale events post success or overwrite
  a newer decision. Mark the current attempt pending on start and require
  confirmation of the latest completed run before owner promotion because
  asynchronous event delivery can delay a same-SHA pending update. Explicitly fail on any mandated lane other than success.
  Accept skipped only for lanes known inapplicable from the independently
  computed scope. Do not trust worker-declared impact as authority.

### Guard and later activation

The installed `FPA-GITHUB-01-local/startup04_development_pre_push.py` already
checks exact workflow blobs by path throughout outgoing history. No hook code
change is required. After implementation and separate owner approval, update
only `approved_workflow_blobs` in the installed
`startup04-development-guard-policy.json`: retain the existing Contribution
blob `94e00c0123034792975b6cda488f06fb5e18d4bf` for history, add the exact
reviewed replacement for that path, and add one exact blob each for the new
publisher and manual targeted workflow paths. Leave STARTUP-04 and all other
policy fields unchanged. Hash candidate blobs only after implementation.
The protected manifest is the server-side evaluation control for forks,
independent of those local pins.

Activation needs separate approval for workflow blobs, control manifest,
App install and key environment, and required-check source change from 15368
to the new App ID. Stage with a diagnostic publisher context and a protected
canary branch, confirm merge SHA and expected-source enforcement, then switch
the production check source without an unprotected interval. Keep strict
freshness, administrator enforcement, review requirements and G-01–G-06.
For later worker changes, pre-enroll the exact new control blobs through a
separately reviewed protected-main policy update tested by the current worker.
Keep publisher-only policy files out of the worker control closure unless the
worker consumes them. Then validate the new worker through the enrolled manifest.
Stop promotion if exact binding or atomic protection update cannot be
demonstrated. Rollback holds merges and disables publication/key access,
retains historical blob pins, then restores the previously approved workflow
and source enforcement via reviewed changes only.

### Required negative verification

Use synthetic metadata locally, then proof on a protected test branch before
activation: same-name success from Actions/manual workflow; edited workflow,
evaluator, classifier, runner, collection or fixture; replay of an older
success, duplicate runs/jobs and cross-repository events; changed head/base or
merge parents; missing fork association, malformed or truncated API responses
and unavailable GitHub; failure, cancellation, timeout, neutral or unexpected
skip in each mandatory lane; omitted jobs and unknown impact; untrusted
artifact/input and PR inability to access publisher credentials. Positives
must include only the precisely inapplicable skips plus current same-repo and
fork merge revisions with all mandatory lanes green. Verify protected branches
reject lookalike contexts even when GitHub Actions reports success.

Official references: [GitHub secure use](https://docs.github.com/en/actions/reference/security/secure-use),
[workflow events](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#workflow_run),
[protected branches](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-protected-branches/about-protected-branches),
[Checks API](https://docs.github.com/en/rest/checks/runs),
[environment protections](https://docs.github.com/en/actions/how-tos/deploy/configure-and-manage-deployments/manage-environments),
[required workflow availability](https://docs.github.com/en/enterprise-cloud@latest/repositories/configuring-branches-and-merges-in-your-repository/managing-rulesets/available-rules-for-rulesets#require-workflows-to-pass-before-merging).

## FPA-CI-EFFICIENCY-01 publisher decision and independent preparation

Retain the independent publisher design at local commit `7e88b59`. The
release protection snapshot records strict status freshness, Actions app
15368, administrator enforcement, conversation resolution and stale review
dismissal. It records zero required approvals and no CODEOWNERS or last-push
review requirement. Treat this as retained evidence, not a live readback.
Owner approval has been applied operationally to protected promotion and
release. It is a procedural control on the merge decision.

| Option | GitHub-enforced guarantee | Cost and operation |
| --- | --- | --- |
| Existing protection plus exact owner review (recommended now) | GitHub requires the named Actions check from app 15368 on current source and enforces existing protections. The proposed inline gate requires every applicable job and uses the base classifier. An alternate PR workflow from the same app can still present a lookalike result. | No new service, App key or plan. Owner verifies the exact head, base and tested merge, intended workflow run, job outcomes and CI control changes before promotion. Hold on any mismatch, stale run or unresolved onboarding. Review latest state immediately before merging. |
| Add required CODEOWNERS and last-push approval | Adds a server-enforced independent review requirement. It still does not identify the workflow that published the check. | Public branch protection supports these controls. Needs a second eligible reviewer for owner-authored PRs and CODEOWNERS maintenance. A settings change needs separate approval. Confirm staffing before relying on this. |
| Require a centrally sourced workflow through rulesets | The platform can require a particular trusted workflow where organization/enterprise workflow rulesets are available. A regular named status rule, reusable workflow call alone or repository-local push hook cannot provide this source guarantee. | The current personal repository cannot use the organization/enterprise rule directly. Organization ownership and an eligible plan must be confirmed. A repository move and governance changes are disproportionate to this preparation. |
| Dedicated App with protected-main metadata publisher | Pinning the required result to the App excludes Actions lookalikes. Protected execution still has to prove the exact PR merge revision, current attempt, control files and job outcomes before publishing. | GitHub documents personal App registration and protected environments for public repositories on current plans. No additional subscription is identified for this design. It needs a repository-scoped installation, Checks write, protected private-key storage, rotation/revocation, one-hour installation tokens, API and publisher maintenance, and another hosted job. No external server is necessary. GitHub availability remains a dependency. |

GitHub guidance: [protected branches](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-protected-branches/about-protected-branches),
[required workflows](https://docs.github.com/en/enterprise-cloud@latest/repositories/configuring-branches-and-merges-in-your-repository/managing-rulesets/available-rules-for-rulesets#require-workflows-to-pass-before-merging),
[App registration](https://docs.github.com/en/apps/creating-github-apps/registering-a-github-app/registering-a-github-app),
[private keys](https://docs.github.com/en/apps/creating-github-apps/authenticating-with-a-github-app/managing-private-keys-for-github-apps),
[installation tokens](https://docs.github.com/en/apps/creating-github-apps/authenticating-with-a-github-app/generating-an-installation-access-token-for-a-github-app),
[environments](https://docs.github.com/en/actions/how-tos/deploy/configure-and-manage-deployments/manage-environments).

Owner decision: retain the existing publisher and accept the explicitly documented
procedural trust boundary for the current owner-controlled contribution model, or
approve separate preparation of the App if automated publisher independence is
required now. Revisit the App if the repository moves to delegated or automated
merging or substantial external contribution. Do not describe the first option
as machine enforcement of workflow identity.

Independent proposal on `codex/fpa-ci-efficiency-01`: Contribution keeps the
existing required context and splits metadata, runtime, Chromium and WebKit.
The final job runs without checking out candidate code. Impact uses the exact
PR base classifier and an exact base-to-merge diff. Both browser jobs depend
only on impact, so one failure does not suppress the other. Runtime scope and
complete browser coverage stay conservative. The dispatch workflow verifies the
repository ID, development ref and full event SHA and allowlists engines and
journeys. The driver uses the same native HA fixture and real guided setup
through owner save, treating that as setup only for targeted non-onboarding
runs. It still uses separate browser contexts on one synthetic HA instance.
Default consolidated runs retain the onboarding failure and all journeys.

Successful jobs write a one-day development receipt with checked Git/tree identity,
PR parents where applicable, workflow/driver/fixture/dependency input hashes,
observed package-environment digest, browser package revision and native device
completion counts. It exports no raw fixture, screenshot, log or credential.
Compare source and relevant input evidence explicitly before reusing a result
during development. The receipt is not an attestation or cache that suppresses
Contribution or G-01–G-06 checks. For a single remote run, use one bounded
status watch (for example `gh run watch <run-id> --interval 20 --exit-status`
under a 25-minute process timeout), record its conclusion once and stop on
timeout or cancellation. Do not repeatedly poll during a service incident.

Exact proposed policy delta for
`FPA-GITHUB-01-local/startup04-development-guard-policy.json`, after owner approval:

```diff
     ".github/workflows/contribution.yml": [
-      "94e00c0123034792975b6cda488f06fb5e18d4bf"
+      "94e00c0123034792975b6cda488f06fb5e18d4bf",
+      "ea1d28c0babb021d59c24732724eff22124e2e81"
+    ],
+    ".github/workflows/targeted-native.yml": [
+      "975cbc9a1228a9ea2c5bacac311b68c1cf7a66b8"
     ]
```

Retain all other pins and the installed guard implementation. The pins are
additive because the guard checks historical commits. Activation requires
owner approval of the protected workflow diff and the precise policy delta,
local guard negative witnesses, approved push availability, and a protected
canary checking both engine results, default-branch dispatch availability,
source receipts and the failed onboarding legacy witness. Retain strict
protection and expected source. For rollback, keep merges held, disable targeted
dispatch if active, revert via a reviewed commit to the previous workflow bytes,
and verify the restored required result before promotion. Keep both reviewed
workflow pins when necessary to pass history scanning, and never force-push.
If the App option is approved, the separate publisher design and its activation
and rollback requirements remain in force.

## FPA-CI-EFFICIENCY-01 final activation approval record

**Decision pending.** The owner accepted prepared commit
`7e2be0b48cbaab75654a2c6cb1ca0f26fa238e16` for review and retained GitHub
Actions app 15368 as publisher. Apply the exact revision and intended workflow
review in [CONTRIBUTING.md](../../CONTRIBUTING.md#owner-verification-before-protected-merge).
This owner procedure does not give GitHub independent enforcement of the
intended workflow's identity.
The alternative App design remains recorded at `7e88b59`.

**Proposed authorization for owner signature.** Approve enrollment of only
the workflow blobs below in the installed guard policy and one guarded
development push for a protected canary, under the conditions in this record.
This grant does not authorize a main merge, hosted dispatch activation on main,
any branch-protection change, or release. Record the selected canary PR,
target ref and exact head and base before starting.

| Workflow path | Current approved blob | Proposed blob |
| --- | --- | --- |
| `.github/workflows/contribution.yml` | `94e00c0123034792975b6cda488f06fb5e18d4bf` | `ea1d28c0babb021d59c24732724eff22124e2e81` |
| `.github/workflows/targeted-native.yml` | Absent | `975cbc9a1228a9ea2c5bacac311b68c1cf7a66b8` |

**Exact policy delta.** In the local
`FPA-GITHUB-01-local/startup04-development-guard-policy.json`, append only
the proposed Contribution blob to its existing `approved_workflow_blobs`
array and add the targeted path with only its proposed blob. Retain old pins,
all STARTUP-04 pins, the guard script and hook, and every other setting.
The candidate also changes `tools/visual_review/test_native_ui.cjs`,
`tools/readiness/ci_evidence.py` and `tools/readiness/test_ci_preparation.py`.
The review record and contribution procedure are documentation changes.

**Protected canary and hosted Linux.** Bind approval to the actual canary
head, base, resulting merge object and both workflow blobs. Read back current
strict protection and publisher and confirm guarded push availability. Before
enrolling, verify on an isolated policy copy that only the exact proposed
blobs become eligible and that changed or additional workflow blobs remain
denied. Use an existing suitable protected development target with the same
required check, or stop for a separate target-protection decision. Preserve
PR #7 and the BETA-06 verification branch. Run the approved PR workflow on
GitHub-hosted Linux. Verify independent Chromium and WebKit job conclusions
even when one fails, source receipts for successful lanes, and a failed
aggregate for any failed or unexpectedly absent required lane. Use the
known onboarding continuation failure as a negative witness if it is still
present. That failure blocks promotion. Confirm a positive aggregate on
applicable all-pass evidence before requesting default-branch promotion.
Use the retained 17 successful focused tests for the local preparation
witnesses. Hosted execution and live guard behavior are pending.

**Default-branch and dispatch steps.** The manual workflow must exist on
the default branch before real dispatch can be verified. Request separate
approval for protected promotion of the exact reviewed candidate only after
mandatory Contribution passes and applicable holds, including the onboarding
continuation blocker, are resolved. Then request bounded dispatch authority
for an enrolled `codex/*` ref containing the same approved workflow and its
full event SHA. Test the selected native Backup & Restore journey in Chromium
and WebKit, confirm the genuine HA sources and receipts, and confirm the
development result never supplies the mandatory check. The dispatch design
does not allow running the targeted job directly on `main`.

**Rollback and risks.** Stop promotion on a source mismatch, unexpected skip,
wrong publisher or GitHub/guard failure. Disable targeted dispatch if activated.
If the workflow was promoted, restore the exact previous Contribution bytes
and remove the targeted workflow through an approved, protected revert PR.
Keep approved pins needed to scan retained history. Restore the pre-change
policy only if no reachable reviewed history needs the new pins. Verify the
restored protection and required check before resuming merges. No force-push,
guard bypass, protection exception or alternate check. The Actions publisher
does not distinguish lookalike workflow names, GitHub availability still
constrains hosted verification, and a known onboarding failure can keep the
full gate red while independent browser results are available.

## FPA-CI-EFFICIENCY-01 canary defect resolution — local proposal

Run 48685390548 attempt 1 tested merge
`5bafe0f42bd38ed8b43e749b47bfd058f6b144fd`, base
`dd8bf62f24d6f27386ebdb058ebe1175683dd92d` and head
`99d61f5a762c1fb9c5102b808e444bdc9c6188a6`. The isolated guard
accepted the approved path/blob pairs and rejected altered and extra workflows.
The guard policy was enrolled and the guarded push succeeded. Runtime executed
1,289 tests and 21 subtests successfully, then its receipt failed. Both browser
jobs ran independently and completed the individual native backup journeys on
desktop and phone, including interchange, server radius, partial browser write
failure and retry. Each browser's overall native acceptance failed on the known
onboarding continuation defect, so Contribution failed closed. The phone shares
the synthetic HA instance with desktop in a separate browser context. Individual
journey passes are development evidence, not overall acceptance or a substitute
for a separately initialised phone installation.

The runtime receipt used `git show -s --format=%P`, which returns an empty
parent list for a depth-one shallow checkout. A real synthetic shallow merge
reproduces that result; `git cat-file commit` exposes the original commit
headers and the exact ordered base/head parents. The local correction reads
those headers while retaining the exact checkout SHA and two-parent equality
checks. Tests reject swapped, missing and incorrect parents, mismatched checkout,
changed committed input and missing native evidence.

Both browser jobs set the literal `${ runner.temp }/ui-profile` rather than
a GitHub expression. GitHub's detailed logs confirm the literal was passed.
The local protected workflow proposal changes exactly those two values to
`${{ runner.temp }}/ui-profile`. No other workflow byte is changed. Old
enrolled Contribution blob: `ea1d28c0babb021d59c24732724eff22124e2e81`.
Proposed replacement: `eb5bc512ac53933549d7433c1c8a46174d193de4`. Original
release blob `94e00c0123034792975b6cda488f06fb5e18d4bf` and targeted workflow
blob `975cbc9a1228a9ea2c5bacac311b68c1cf7a66b8` remain unchanged. Retain
all previous enrolled pins for history. Adding the replacement requires a new
owner approval of this exact protected workflow blob and policy enrollment.

The GitHub job metadata labels the multi-command browser step by its first
command, `Run npm ci --ignore-scripts`. Detailed logs show npm and both native
HA test scripts actually ran. Both browser step failures are the onboarding
acceptance failure, not an npm failure. The driver printed a per-device PASS
even with a BLOCKED subjourney. The local correction labels such device output
INCOMPLETE; the existing overall nonzero result remains unchanged.

The proposed receipt is emitted only after its corresponding job succeeds.
Therefore the failed runtime receipt and blocked browser jobs produced no
successful new CI receipt. The run's logs and independently verified GitHub
merge parents remain evidence, but do not establish a passing source-bound
receipt. Local verification covered the related workflow YAML, input allowlist,
aggregate negative cases and receipt checks. Hosted verification remains required
after the approval boundary. No runtime or browser suites were repeated.
The mandatory full suite and G-01–G-06 remain in force. No protected change was
pushed or enrolled during this correction.

## FPA-PARALLEL-ENGINEERING-02 — approved implementation, 7 December 2026

This supersedes the implementation holds in the historical assessment below only
for owner-approved D1 restoration efficiency, D2 positively proven pre-transport
closure and D3 isolated genuine native HA dialog review. Baseline is Draft PR #6
`8a0c27f27dbc4d871120948feac9cbc9beb8fce9`; operational comparison remains published
b5 `3e456db2e8389cba495298286f67b830837ce432`. Previous notification, WA diagnostic
and version-format corrections remain. Staged startup deferral, broader recovery,
provider requests, operational changes, version advance, packages, main merge and
release remain excluded. BETA-02–05, FPA-OVERVIEW-01, geographical search and other
retained architectural requirements are not closed by this cycle.

D1 reduces immutable signature work, bounds NT JSON reuse to reference/current
price roles within a synchronous generation and bounds FuelCheck timestamp reuse
to each build. Mutable timezone and forged decoded-tree witnesses preserve fresh
validation. Admission diagnostics read unchanged records once; pruning reverifies
survivors and later loads read fresh evidence. No decoded cache survives its
validation owner. Existing b5 initial journal/VIC replay reuse is a baseline, not
a new improvement. Performance and staged-initialisation conclusions follow the
matched measurement receipts; physical HAOS savings are not inferred.

Matched performance verification completed: nine fresh-process Windows/Core
2026.12.0 samples alternate three sources over identical authored bodies and
journal chains. Each has 256 stations per NSW/TAS/VIC domain, 220 NT outlets/22
batches, 1,000 completed journal events per connection and 32 admission reports.
Actual component, ConfigEntryManager, native sensors and eligible owner projection
execute. The explicit private-directory and pre-seeded Installation seams exclude
native privacy/filesystem performance; warm imports/base HA boot are outside the
measurement. QLD/WA do not have populated histories in this workload.

| Measured seconds, median of three | Published b5 | PR #6 baseline | Candidate |
| --- | ---: | ---: | ---: |
| Component setup | 1.982 | 1.983 | 1.786 |
| Routine restore | 1.982 | 1.982 | 1.786 |
| Component/entries/first eligible owner projection | 4.107 | 4.088 | 3.832 |
| Process CPU, measured work | 3.844 | 3.859 | 3.734 |
| Owner entry setup | 1.656 | 1.652 | 1.630 |

Routine restoration is about 10% faster and first usable projection about 7%
faster than b5 for this fixture. Provider wall medians (b5 → candidate) are NT
0.980 → 0.902 s, FuelCheck 0.300 → 0.242 s and VIC 0.701 → 0.643 s. Provider
thread CPU and executor durations are retained, alongside process CPU. RSS/peak
RSS remain approximately 279 MiB; no material retained-memory increase is shown.
Median maximum 10 ms heartbeat gaps are 0.167 → 0.160 s; this is bounded-workload
observation, not a full-boot lag guarantee. Nested timings must not be summed.

Three single larger interrupted/count probes use 2,048 stations per domain and
the same journals/NT batches. Exact fixtures and eligible outputs match. NT JSON
decodes fall 67 → 23, admission record reads 64 → 32; journal event reads stay
3,005. Existing NSW/NT uncertain reservations stay pending without invented proof.
Observed ready times are 15.77 → 14.78 s, with counting instrumentation and one
sample per source; these are not repeated throughput statistics. Peak memory is
about 364 MiB on both. Original timings, source/tool/input hashes, CPU, memory,
logical reads and limitations remain in the existing private audit. Windows probes
do not independently measure physical I/O or predict the owner's HAOS savings.

Revised staged-initialisation recommendation: retain the objective, but first
address the remaining owner projection/index/monitor costs (large candidate owner
entry 7.73 s versus routine restore 5.65 s). Keep journal/accounting verification,
rights/expiry, ownership and eligible projection ahead of any ready/publication
signal. Future staging can consider optional diagnostics/maintenance and derived
views after their dependencies are safe, with explicit loading states and atomic
generation publication. Never silently defer integrity checks or claim usable
search before eligibility succeeds. Full restart, owner reload and empty initial
setup need distinct acceptance. No deferral is implemented or authorised here.

The measured local runtime checkpoint `630edd7` remains retained in a local
recovery branch. Uploaded clean checkpoint `55dda4f469306caeecd7a4a5b0e895dfc38189ca`
has identical complete component bytes (no runtime change). The publication guard
rejected fixed synthetic credential assignments in developer fixtures before any
upload. Per-instance/per-test generated credentials replace them; the unpublished
checkpoint range was reassembled with its original history retained locally.
No remote history, guard, exception or protected-main rule was changed.

D2 adds a library-owned pure proof decision and HA-owned durable ordering. Only
newly attested NT reference/prices and shared FuelCheck full/reference reservations
qualify. A read-back-verified durable handoff precedes the actual transport handler.
Fresh origin, journal, cohort, owner and clock checks plus atomic terminal recheck
retain charges, evidence, original spacing, server floors and retry budgets.
Legacy/unmarked, auth/compound, unknown, handed-off and unverifiable work remains
held. The D-06 same-authority valid-prefix rollback limitation remains; this is not
external anti-rollback protection. The owner's supplied incident evidence has no
pending requests and requires no recovery action.

Authoritative runtime: library `7e56a2ea5630b2a8da5a40556bb1e80dd39dc18e`, complete
83-file Core/eight-file SDK bundle consumed from committed Git objects. Independent
verification/enrolment checkpoint `7875331dde4b4c3d47c9cead52ae2ba5ce49ba6d` has
identical runtime. Windows independent suite: 883 passes. Private Linux run
[47757333414](https://github.com/LoznOz/fuel-prices-atlas-lib/actions/runs/47757333414)
passes 883 cases and 88 isolated module imports with loopback-only networking.
Exact source, hashes and fixed-schema native receipt are retained in the existing
FPA-UNCERTAIN-01 audit. Unrelated historical library policy edits remain untouched.

D3 reuses the maintained reviewer and exact version-bound component, genuine
matching Core/frontend and a separate owned synthetic installation. Published b5
remains the default/reference; development candidates identify intended version,
complete source and generation date; Dev76 remains historical. Network/storage
isolation and complete desktop/phone journeys are mandatory before delivery.
Native reviewer work does not confer physical acceptance or external geocoding.

D3 local prototype status: 18 focused isolation/provenance/blocked-page checks
pass. Actual WebKit desktop/phone rendering confirms both source identities and
the truthful blocked state, without a native-journey pass claim. Core's genuine
`get_services` service-schema validation imports all base component classes;
Assist pulls in `pymicro-vad==1.0.1` and `pyspeex-noise==1.0.2`. Official source
and wheel receipts show no compatible Windows wheels or documented MSVC route;
no compiler/toolchain is installed. This also affects a minimal frontend/config/
http/FPA installation, so removing unrelated configured integrations cannot solve
it. No fake command response, Core patch or guard relaxation is used. Both native
backends remain synthetic, exact-source and loopback-only; published b5 remains
the verified gallery/default. Linux genuine journey verification uses the existing
Contribution lane and official development pins. Local owner-interactive native
D3 acceptance is incomplete; further Windows dependency/platform work needs an
explicit scope decision before expansion.

## Parallel engineering — approved b5 baseline, 6 December 2026

Baseline `3e456db2e8389cba495298286f67b830837ce432`. Notification correction
(FPA-UNCERTAIN-02) and WA/related diagnostic projection correction (BETA-02) are
authorised offline implementation. Startup, NT/FuelCheck automatic reconciliation
(FPA-UNCERTAIN-03) and interactive-review work below are assessment only.
No version advance, installation ZIP, provider request, recovery action, production
accounting change, HAOS modification, main merge or release is authorised here.
The separate library and its complete consumed manifest remain unchanged. Status,
notification ownership and lifecycle wiring are HA responsibilities; existing
transport pilot exceptions are not expanded by these presentation corrections.

### Implemented corrections — local verification, 7 December 2026

FPA-UNCERTAIN-02 uses live task/generation ownership across reservation, transport,
validation and terminal publication. Source-cache keys invalidate on ownership,
stop and cancellation changes. Active work does not create an uncertain error;
cancelled or genuinely unfinished charged work remains actionable. This is a
presentation fact, never permission to acquire, reconcile or refund. The existing
host and NT transaction pipeline ASTs match b5 after unwrapping the added scope;
cancelled NT reservation work refreshes its loaded status without inventing finish.

One connector-labelled FuelCheck issue owns NSW/ACT/TAS; known old regional native
notifications clear without enumerating private HA notifications. Matching saved
acknowledgments survive canonicalisation. Completion/verified resolution clears
both issue and native notification, including fresh manager/reload and stale-owner
races. Shared status counts agree; regional price/cache facts remain regional.
Connection ownership/aliases consume existing connector/account declarations;
a second authored shared service verifies that the mechanism is not tied to a
hardcoded jurisdiction tuple.
Sensor writes recheck source revision after notification awaits. Interrupted-update
wording explains the counted request and review action without the internal code.

BETA-02 maps WA daily wait, live update, available saved prices and real holds
consistently in status and Support, includes WA in native diagnostic domains,
and retains the last successful acquisition separately from an unproven next
download time. A selector retry floor is not a scheduled daily update. Coverage
remains unverified. The same bounded diagnostic correction accepts current
leading-v public versions in Support and the admission component-version field;
an actual-manifest sidecar save/load reproduction, old versions and malicious-text
rejection are verified. Earlier diagnostic originals remain unchanged.

Local affected verification covers the real NT/shared journal reservation/body/
terminal/cancellation boundaries, shared notification dedup/clearance, stale
status cache/sensor owners, WA acquisition/status and fresh-versus-loaded evidence,
admission privacy/round-trip, existing startup/entry/recovery paths and transport
architecture checks. Consolidation initially passed 361 cases with one new Broker
test-host mock failure; the fixture was corrected and all 46 final notification/
sensor/metadata cases passed. Together the final affected results cover 371 distinct cases
with no outstanding failure. WA agent's focused 76-case and final 26-case runs are
retained, not added to that distinct count. Documentation/layout checks passed.
Library/runtime bundle and provenance are unchanged; independent b5 evidence is
reused. Linux Contribution verification and later physical/build acceptance are
separate gates. No release suite/package/version or production action is implied.

Prepared files: HA host/NT progress wiring, status cache/consumer/sensors and
notification manager; WA/status/Support and admission diagnostic presentation;
affected issue/lifecycle/WA tests; README, user support guide, MAINTAINING,
changelog and this register. No stored-data or entity-identity migration. These
corrections are unreleased and await subsequent development-build consolidation.

### Startup performance — source assessment and offline measurements

Owner's retained native evidence: component 98.374229 s, routine restoration
96.017719 s, routine worker CPU 45.951112 s and negligible queue. Serial provider
restore spans sum to 96.015183 s; VIC 45.860900 s and shared FuelCheck 23.880612 s
are about 72.6% of routine restoration. This accounts for the observed component
work, not a measured 98-second addition to global HA startup's critical path.

| Confirmed work | Finding / cost-first recommendation |
| --- | --- |
| NT reference/22 price batches | Authored actual-function witness: 67 JSON parses of 23 distinct bodies; reference parsed 23 times, each price batch twice. Library-owned decoder-minted, generation-scoped reference/parsed-document reuse is a concrete candidate. Preserve forged-reference, exact-selector, hashes, cohort and freshness witnesses. |
| Diagnostic admission sidecar | Four records cause eight reads; 32 cause 64, even when no record is pruned. Reuse the first verified result within the same pinned/locked load if nothing changed. Do not weaken retention, binding or external-mutation detection. Pruning does not always rewrite files. |
| VIC validation/provenance | Existing decoder reuse is effective: eight document checks invoke four decoders. A 2,048-row profile still records 16,384 declaration validations, 14,336 provenance calls, 26,624 receipt digests and 1,044,592 recursive atom calls. Cumulative frames overlap; do not sum them as independent costs. Assess immutable-object/provenance reuse in the library before changing trust rules. |
| OneGov restore | Original shared transport bytes are read/hash-checked; NSW and TAS are distinct projected bodies and legitimately decoded separately. Do not claim duplicate full-response deserialisation. Assess retained timestamp/validation and later consumer geographic classification costs independently. |
| Journal/private directory operations | b5 already uses the single initial replay and validated VIC restore context. Every native event/body read still has mandatory pinned-path/ACL/integrity checks. Do not remove these essential guards or persist a trust assertion to improve timings. |

Reused immutable b5 tooling in a quiet window, sequentially, with authored input:
100/1,000-event single replay medians 0.017262/0.166838 s and 100/1,000 event reads;
historical double-replay control 0.038274/0.338860 s and 200/2,000 reads. This
confirms an optimisation already implemented in b5, not a new proposed saving.
Synthetic VIC compute: 256 rows 0.516753 s wall / 0.468750 s CPU; 2,048 rows
3.724142 s / 3.718750 s. Inputs/output equivalence and source hashes retained.
Windows warm filesystem seams omit native POSIX security and physical disk costs;
these small samples are descriptive, not HAOS throughput or accepted savings.

Full HA startup awaits serial routine restoration and WA local build before
component readiness; owner entry separately builds consumer projection/index,
monitor/identity state and sensors before attaching its timer. Ordinary owner
reload drains it and rebuilds consumer/monitor state while retaining the routine
Host; provider reload/options may reprepare that provider. First configuration
has no populated operational history until explicit activation and follows seed
and first-write/readback paths. Measure these separately, not one generic startup.

Recommendation order: reduce proved duplicate computation, verify unchanged
integrity/outputs, then propose explicit per-provider staged readiness. Mandatory
accounting/origin/binding/rights checks and accepted-cache validation precede
provider dispatch, mutations and exposure of prices. Keep stable entities visibly
restoring/unavailable until their inputs are verified; never call a deferred cache
missing and trigger recovery. Gate/drain background work by generation on reload,
unload and cancellation, with no duplicate restoration or acquisition. Optional
diagnostic sidecar enrichment/pruning and historical replay-scheduling analysis
can follow essential readiness under their own mutation barrier. Consumer index
and monitor warm-up need explicit ready dependencies before any optional deferral.
Deferral alone reduces neither CPU nor total work, and global HA availability
benefit must be measured on the actual dependency critical path. No startup
implementation is made; owner approval and native Linux lifecycle/source tests
are required for the proposed library reuse and any staged-initialisation change.
Existing private audit retains recipes, source/input hashes, profiles and counts.

### FPA-UNCERTAIN-03 — automatic recovery assessment, not implemented

Current NT cancellation can retain a charged pending reservation; OneGov may own
OAuth plus a full/reference request in one shared transaction. The first task is
to distinguish active owner work from an orphan, not to add an automatic retry.
Reuse the existing journal/charge owner, generation checks, drained workers and
ordinary scheduler. Do not create a second acquisition or accounting engine.

| Recorded evidence | Safe future scope / remaining constraint |
| --- | --- |
| Verified lone latest reservation, no handoff/response, no live owner, trustworthy writer/clock/chain | Candidate for the existing QLD-style terminal interrupted-before-handoff event, retaining its charge. Recheck the ordinary policy afterward; this is no refund or dispatch permission. |
| Handoff or response without complete request-bound retained body | Outcome remains unknown. VIC can close such read-only work with its charge retained, but NT token issuance, price-query semantics and OneGov OAuth/compound transactions require an explicit operation-specific policy first. Never call an HTTP 200 a published acquisition. |
| Exact retained body and envelope tied to operation/reservation, complete byte/hash verification | Candidate for local validation only; current NT/OneGov do not provide VIC's full per-request durable phase receipts. An unreferenced body or another successful cache is insufficient proof. |
| Accepted NT partial cohort | Retain its original reference/batch identity and two-hour window measured from the first staged price batch. Expiry restarts price collection using a still-valid reference; it does not require deleting/refetching that reference. Never combine expired/mismatched batches or publish a partial catalogue. |
| Shared NSW/ACT/TAS response | Reuse shared transaction accounting and per-jurisdiction admission/outcomes. Do not independently retry TAS or imply all jurisdictions published after partial acceptance. |
| Corrupt/ambiguous sequence, binding/clock conflict, uncommitted accounting/body write, deterministic validation failure, authentication rejection | Preserve evidence and a real hold. Automatic reconciliation must not hide these failures. |

Existing QLD reconciliation is deliberately narrow; VIC additionally has durable
download/body/validation/publication receipts and idempotent local replay. Shared
reuse should factor a minimal journal-resolution contract in the authoritative
library when approved, with HA retaining lifecycle/publication wiring. Do not
copy VIC-specific state interpretation into two new parallel implementations.
Before automatic resolution: prove the old owner and workers have stopped, hold
one transaction lock, validate original bindings/chain, enumerate every pending
request and preserve each charge, server deadline, local spacing, retry budget
and authorisation. Reconciliation must be idempotent across repeated restart and
interruption of its own append. Publication must preserve original acquisition
time, expiry and source rights. No persisted token recovery or credential change.
NT price lookup also uses POST; HTTP method alone does not establish safe
read-only semantics. Absence of handoff requires trustworthy complete writer
instrumentation and an unchanged sequence, not merely a missing event. The
existing D-06 same-authority journal-tail rollback threat-model limitation remains.

Recommendation: first approve a bounded unhanded-reservation design and receipt
coverage, then separately decide whether operation-specific charged unknown
outcomes may be closed automatically. Require offline phase/failure witnesses and
native Linux lifecycle verification before any build/physical acceptance. This
cycle implements no recovery policy. The supplied owner evidence needs no recovery.

### Interactive UI Review — assessment completed, implementation held

The existing version-bound reviewer already serves the exact FPA JavaScript and
assets with selectable journeys/scenarios, working controls and screenshot/Help
review. Published b5 remains its default; Dev76 stays historical. Retain local
reviewer checkpoint `bb8999980a98f79825f21f105173e5ff6e8304e7` (carried into this
branch) and existing source-bound 33-view/48-Help verification instead of recapture.

| Journey capability | Existing implementation / actual limit |
| --- | --- |
| Dropdowns, dependent FPA screens, navigation, Back, dirty-form confirmation, validation and focus | Actual shipped frontend with synthetic API responses; existing Playwright journeys cover representative actions. It is interactive, not just screenshots. Some test setup directly invokes panel methods; that alone is not an end-to-end control journey. |
| Configured/empty/acquiring/publication/failure/issue scenarios | Existing journey picker and provider fixture provide explicit synthetic state, isolated browser storage and local feedback. Preserve their limits and provenance. |
| Provider options/conditions and saved-place native flow responses | Actual FPA dialog consumes authored contracts; Python native HA tests separately verify schemas/flows. This does not execute the genuine HA frontend dialog and backend together. |
| Map and HA selectors | Current review substitutes an explicit synthetic map/editor. It does not establish actual HA dropdown, geographical search, map interaction or device/Companion parity. |
| Notifications/recovery | Synthetic presentation scenarios are possible. They cannot establish journal reconciliation, live provider recovery or HAOS correctness. |

Recommendation: extend this tool, retaining screenshot mode and one exact source
per review. Use the existing representative scenarios and reset their storage
between journeys; keep entry/exit, dependent selections, confirm/cancel, validation
failure and recovery visible. Never maintain a copied FPA UI. For genuine native
dialogs, bridge the same exact frontend to disposable real HA flows/configuration,
synthetic users/entries and fake provider transports, with outbound traffic denied.
Treat map tiles/geocoding separately and block external searches. Keep server/user
isolation, revision-bound state/export names and native-versus-simulated labels.

The local verification environment has Core 2026.12.0 but not the HA frontend
distribution. Current synthetic browser lane cannot silently become a genuine
native-dialog lane. Provisioning the matching official frontend and the small
isolated HA fixture bridge needs implementation approval; reuse existing HA test
fixtures, Playwright and CI infrastructure rather than add an imitation or a new
general testing system. Start with one affected native dialog and its negative
witness; expand by impact, not an all-screen matrix on every change. Native Linux
CI and physical HAOS acceptance remain distinct. No native reviewer implementation,
new dependency, personal-browser access or default-review activation in this cycle.

## FPA-UNCERTAIN-01 — NT / shared FuelCheck outcomes, 6 December 2026

Owner reports NT and TAS uncertain_request notifications on published b5.
**Diagnostic review complete: owner Support export at 21:14:27 AEDT and native
diagnostics show zero pending requests across all five routine scopes, no active
holds, and successful NT/shared NSW/ACT/TAS publication. NT completed 22/22
batches. No recovery or further incident evidence is required now.** Retain the
in-progress classification defect as the adequate explanation for transient
alerts, without claiming exact notification-to-request correlation. Source inputs,
checksums and HA log evidence are retained in the existing private audit.
Do not infer reservation dates from notification dates or refund/reset/delete
accounting. TAS projects the shared NSW/ACT/TAS connection; a genuine unfinished
shared reservation blocks that connection's acquisition, while eligible retained
data remains independently governed. NT and OneGov both retain pending requests
after cancellation; existing QLD/VIC automatic reconciliation is provider-specific.
The eleven relevant accounting/recovery/NT/OneGov/notification files are identical
in b4/b5; no direct b5 regression is established. Update-time interruption remains
a possible trigger, not a diagnosis.

Read-only isolated classifier witness confirms active pending work can also be
reported as an uncertain error; Support correctly distinguishes in-progress work.
Correlate durable terminal state before treating either alert as a persistent
fault. Retain plain-English wording, accurate originating time/stage/shared scope,
in-flight suppression, and evidence-based automatic reconciliation/prevention
requirements for the consolidated cycle. Existing resume-after-review appends an
unknown-outcome terminal record with charges retained; it may enable acquisition
and is not authorised by this investigation. Preserve every pending event and
review each before any future recovery. Full evidence and safe collection/review
procedure retained in the local FPA-UNCERTAIN-01 audit. No build/implementation,
provider call, journal change, recovery approval or HAOS action.

Correction remains open: suppress in-progress fault classification; verify native
notification and internal issue clearance after terminal completion, shared-source
updates and restart; use plain-English status/impact/action. Diagnostics establish
accounting success, not physical notification dismissal. Request more evidence
only if an alert persists after resolution or a new persistent fault occurs.

### WA and diagnostic status consistency — retained finding

WA's successful acquisition and 6,802 eligible saved source prices coexist with
Support fetch_status unavailable. Routine WA engine states success and
awaiting_publication_or_cache_eligible are not in Support's status allowlist and
fall back to unavailable. Missing generic recovery projection also hides normal
WA scheduling information. This is a presentation/diagnostic defect; no acquisition
recovery warranted. Correct explicit WA status/scheduling mappings in the future
cycle, preserving allowlists, daily-period rules, accounting and permission gates.
Native diagnostics omit WA from domains; Support also rejects the manifest's
leading-v version. Retain these related diagnostic consistency gaps, no build.

### Separately agreed startup investigation — measured evidence retained

Owner evidence: routine restoration 96.017719 s within component setup 98.374229 s;
executor worker 96.015793 s. HA log confirms completed work, 0.000669 s queue and
45.951112 s worker CPU. Provider restore spans: NT 10.290400, WA 8.488171,
VIC 45.860900, NSW 23.880612, QLD 7.495100 s. Preserve sampled guarded file/journal,
validation/cache and admission paths for the separate investigation; do not infer
deadlock, FPA-exclusive process memory/CPU or measured event-loop blocking.
Owner entry 29.732532 s and nested monitor/projection timings remain separate;
do not add overlapping stages. Full timings and 24 observer records retained in
the existing FPA-UNCERTAIN-01 evidence. No performance implementation or extra
testing initiated by this diagnostic review.

## FPA-GEO-SEARCH-01 — geographical selection, 6 December 2026

Read-only investigation completed against published v0.2.0b5 at
`3e456db2e8389cba495298286f67b830837ce432`; implementation remains open for
the consolidated cycle. Temporary/test-location search is casefolded all-term
substring matching of retained station names/addresses, first 12 in address/name
order. “Ballina” can match Ballina Road elsewhere. The address/suburb label
overpromises; no independent locality geocode or historical geocoder regression
was found in available reviewed source. Panel saved-place editing is map/Home/zone
selection; native integration forms use HA LocationSelector instead.

HA 2026.12.0's released frontend 20261125.4 includes genuine place/address search
in LocationSelector, via browser requests to external OSM Nominatim, without
credentials or extra integration. This is distinct from low-level map rendering,
stored zones, current device location and reverse geocoding. Existing fuel data
is not an authoritative geographical index. Default recommendation under the
owner's constraints: independent map pin/drag and explicit use/save, Home/zone
reuse and optional current position; clearly separate station-point lookup.
Native HA search is a conditional future option only if the owner accepts its
external query/IP disclosure, coverage limitations and service usage policy;
not a new direct geocoder client. No extra dataset or manual coordinates required.
Retain full read-only findings and pinned HA source evidence in the local
FPA-GEO-SEARCH-01 audit. No runtime, build, release, provider or HAOS action.

## FPA-UI-RELEASE-01 — review source identification, 6 December 2026

The owner requires the existing reviewer to follow the latest published FPA
release source, rather than retaining a historical Dev build as the current view.
Public-version identification, complete source commit, generation date and
Published release/Development candidate/Historical status are part of the review
acceptance artifact. Candidates identify their intended version and exact revision.
Keep Dev76, other historical captures and feedback; do not reinterpret their
limited physical acceptance as acceptance of a new review. This is local developer
tooling and procedure work only, with focused source/render/export verification.
The FPA component, published v0.2.0b5, provider rules and HAOS are unchanged.

Completed locally: the verified immutable published source at
`3e456db2e8389cba495298286f67b830837ce432` supplies the default v0.2.0b5
review (33 views, 48 Help entries). Dev76 and 803 historical files remain intact.
Focused reviewer verification passed: 37 tests, 18 subtests, displayed image/hash
checks and desktop/phone identity, export and source-mismatch checks. The existing
MAINTAINING procedure now requires release/candidate identity and source evidence.
Simulated HA/data/map and device/physical acceptance limitations remain visible;
this completion does not extend earlier owner visual acceptance.

Consolidated 2 December 2026. Stable identifiers and unresolved limitations are
retained here; detailed historical logs and operational evidence remain private.
Deferred means unresolved. This record does not grant publication or live authority.

| ID | Finding, correction and current status |
| --- | --- |
| DEV75 | Country/provider setup, zero-count bell, contextual Help and review navigation consolidated; offline/native checks passed. Revised test-location Help wording still needs owner editorial review. |
| S04-LIB-IMPORT-01 | Atlas-relative SDK imports broke independent library imports. Corrected via co-distributed MIT client and lazy import consumers; 86 intended module imports and independent native acceptance passed. |
| D-06 | Hash-chained accounting can validate a surviving prefix after tail removal/rollback. Ownership, permissions, locks and write-once evidence constrain normal access but cannot prove completeness against same-authority compromise. **Open threat-model limitation**; no external trusted anchor implemented. |
| S04-SOURCE-CONTRACT-01 | SpatialCompleteness was overwritten, not deliberately retired. Restored default-unverified, qualified cached/spatial and iterable semantics; historical regressions preserved and independent library/Atlas acceptance passed. |
| S04-GATE-EVIDENCE-01 | Evidence enrolment self-invalidated fingerprints and coupled independent lanes. Corrected source/evidence separation and complete component asset binding; negative controls and independent suites passed. |
| S04-SOURCE-BYTES-01 | Windows conversion changed reviewed source/notice bytes. Corrected repository-local byte preservation; committed-blob G-02 comparison and real CRLF negative witness passed. |
| S04-CI-PREREQUISITES-01 | Native newline/refusal/locking/loader/discovery differences invalidated earlier evidence. Corrected platform assertions and setup without weakening guards; native library/Core and Windows checks passed. Failed runs remain retained as failures. |
| S04-OWNER-CANCEL-01 | Failed partial setup left owner caches active. Registered cleanup before publication, bound to exact owner/replacement; five focused tests and subsequent native lifecycle passed. |
| FPA-UI-PARITY-01 | Preview/direct-mount checks did not establish displayed-review fidelity; evidence retained with limited scope. Superseded by PARITY-02 correction, not blanket physical acceptance. |
| FPA-UI-PARITY-02 | UTF-8 boundary, root typography, focus and animation fixture corrected; actual served-artifact negative checks passed. Owner accepted only the presented Dev74 dark/Nearest desktop Overview startup frame on 2 December. Other physical frames/devices remain unqualified. |
| FPA-READINESS-01/DEV75-UI-01..05 | Selected borders, location Back/unsaved choices, one Adelaide no-results message, history chart, Settings/status/support corrected in Dev76. All nine targeted physical checks accepted 2 December; **closed within that scope**. |
| FPA-READINESS-01/DEV75-PERF-01 | Favourite names read independently of price/history work, with stale-owner rejection. Focused lifecycle checks and owner loading-speed check accepted; **closed**, no universal latency guarantee. |
| FPA-PUBLICATION-01 | Owner-approved public immutable v0.2.0b3 published after protected PR and server-enforcement proof. Owner accepted Marketplace upgrade over Dev76/restart/version/data and subsequent named-beta selection. Existing provider decisions reused. Default-disabled switch and discovery-mode update mismatch tracked below; no blanket physical/data acceptance. See [publication record](PUBLICATION.md). |
| MP-ACCEPTANCE-01 | **Closed within verified scope, 3 December 2026:** owner on Core 2026.12.0 confirms v0.2.0b3 installed/set up, pre-releases included and misleading same-commit update eliminated. Earlier Core 2026.11.3 registry/source evidence proves switch creation with default-disabled state; 25 focused cases establish discovery-mode mismatch and remedy. Public install journey simplified; optional exact-ID enable/On route retained. Evidence and scope limits in [publication record](PUBLICATION.md). No broader Core/device, fresh-install, recovery or provider acceptance inferred; no runtime/release/tag change. |

Expanded installed-load memory/performance, broader physical device/Companion/map
acceptance, NT physical first-use and provider-specific rights/entitlement/retention
uncertainties remain separate risks. No item above clears them by implication.


## FPA-BETA-01 — combined extrema, v0.2.0b4

Replace eight temporal extrema with two combined eligible-price series. Eligible
WA daily and VIC 24h delayed prices participate with their source notices,
freshness and publication meaning. Separate combined identities preserve earlier
series and history; earlier entries are retained disabled. Shared library,
provider acquisition, schedules and persistence boundaries are unchanged.

Runtime ad9a125717a3fad5cd139bc58fb302a879f0a847 passed 76 focused checks,
Contribution verification (1,097 tests and 21 subtests) on Core 2026.12.0,
Chromium/WebKit journeys and 29 exact-overlay checks. The owner accepted the
eight-file correction on HAOS/Core 2026.12.0 on 4 December 2026. Release metadata
changes do not change the accepted runtime logic. No broader device/load acceptance
is inferred. See [transition/update guidance](../releases/v0.2.0b4.md).

## FPA-ARCH-01 — bounded transport candidate, 5 December 2026

Owner D1–D4 authorise the ARCH-01 pilot and permanent architectural conformance
against b4 `717f05f1a84ef1e5467bb724fbc9126cfb4fad57`. Library implementation
`fc37987ef0911174e14a74b855ee3df03dd6c49f` owns the existing QLD/VIC/WA helpers
and Client. The complete 82-file Core/eight-file SDK bundle matches committed
library objects; SDK and other library runtime bytes remain unchanged. HA retains
compliance stages, Document/Envelope identity, WA validation, durable accounting,
session/lifecycle and publication. No new engine, timer, persistent schema or cache.
The unrelated pre-existing library policy edit is excluded from this candidate.

New offline verification: independent library 827 passing tests; isolated imports
87/87 without HA or an integration fallback; 202 exact b4/candidate synthetic
transport comparisons (including every operation); 62 initial affected checks;
15 final boundary/real host-journal checks. QLD/VIC tests exercise actual host
ObservedSession and durable reservation/handoff/response, interrupted/cancelled
bodies, generation invalidation and restart preservation with synthetic inputs.
The complete Windows integration lane passed 1,101 cases and 21 subtests, with
one inherited Git-environment failure; all five tests in that affected file
passed unchanged on rerun. Later additions are test coverage only. Native
Contribution run 47501652429 at runtime checkpoint `ec01748` passed 1,112 tests
and 21 subtests on Python 3.14.10 / Core 2026.12.0, plus Chromium/WebKit journeys,
documentation/installation checks and required Contribution verification.
Owner explicitly superseded the historical STARTUP-04 upload hold for this
bounded action. Independent native-library run 47513709225 correctly failed
the stale collection enrolment after adding the transport tests. Isolated
verification checkpoint `69d5fbe59093830b68f49018b7ade782ee4a68b5` corrects only
that enrolment and its changelog: all 722 prior nodes plus exactly 105 new nodes
are retained. Enforcement, fixtures, workflow, runtime and tests are unchanged;
the unrelated policy edit remains untouched in its original checkout.

Corrected private native run 47513986716 passed all 827 tests and 87 isolated
imports on Python 3.14.10 with loopback-only networking. Its complete exported
evidence matches collection `6da8a5a0d181bd70b31667655e1e7d316b2f36c8068daab1227d1b076bff4ecd`
and unchanged code fingerprint `04aed0e26469dedc88dd668d68e0f66f17e22a3386eb4dbdd9890f21a3249a90`.
The consumed runtime pin remains `fc37987`: its complete runtime, dependency,
test and workflow bytes are identical to the native verification checkpoint.
The existing three-file acceptance overlay is unchanged. Reuse native integration
run 47502128543 (1,112 tests and 21 subtests), differential and resource evidence;
no successful local suites were rerun for the metadata-only correction.

Matched Windows resource envelope: two batches of five fresh processes per
variant, existing 100-event replay, 64-station variable-fuel parsing/validation,
two drained queue/lock rounds and actual component imports. Exact output hashes,
logical replay reads/charges and balanced directory operations agree. Compute
CPU median is 0.297s for both; component import median wall 2.268s / 2.272s,
CPU 2.172s / 2.141s, settled RSS 134.55 / 134.34 MiB (b4/candidate).
No material regression is established within this small matched envelope;
normal process/timer variation is not an improvement claim or statewide/HAOS
acceptance. Existing expanded-load, identity-memory and physical risks remain.

A matched 2,500-station authored QLD bytes/admission/cache workload also ran in
two batches of five fresh processes per variant. Complete outputs and operation
counts agree. Ten cached queries used median 0.305s / 0.313s CPU; batch-two medians
were equal at 0.313s, within the baseline envelope and timer variability. Two
source JSON decodes occur during admission; repeated queries perform zero JSON
decodes, file reads/writes or provider requests. Synthetic permission projection
matches the existing measurement method; it grants no production permission.

ARCH-01 implementation and applicable automated verification are complete.
The existing overlay is cleared for owner-controlled local acceptance against
v0.2.0b4; physical acceptance and any release remain pending. This clearance
does not authorise Codex to change HAOS or issue provider requests. ARCH-02–07
retain their assessment findings and subsequent approval boundaries; no broad
planner, admission/query, monitoring, storage or legacy-path migration is implied.
BETA-02–05, the product overview and remaining BETA-07/08 requirements remain
retained independent slices. Architectural conformance is now a permanent part
of the existing architecture/contribution guidance and verification lane.
No provider request, HAOS change, protected-main merge or release is performed.

### Physical b6 acceptance and incomplete execution — 15 December 2026

The owner reported the b6.dev1 panel and native provider diagnostics stalled;
component startup completed slowly. A controlled test reproduced a row-cache /
routine-lock inversion in dev1 but not b5; the live lock interleaving has not
been observed. The correction and regression tests remain subject to hosted,
packaging and physical acceptance. The physical startup latency remains
unexplained: sampled stage timings show slow restoration, not a proven deadlock.
Review of both row-cache lock sites found the other site interprets retained
snapshot data without acquiring the routine lock; this is a scoped inspection,
not a claim that every possible concurrency defect has been eliminated.

The owner reported usage exhaustion before delivery. Classification: usage,
execution or platform limitation. The retained checkpoint and hosted receipts
enabled resumption without repeating valid tests. Earlier hosted failures exposed
incorrect assumptions in the new multi-provider browser fixture; these were
avoidable verification-planning deficiencies, independent of the reported
usage limit. Prevention: verify that multi-provider selections and the populated
restart scenario actually reach the intended native flow before relying on that
journey; continue to test concurrent real interface and diagnostic paths. The
previous automated suite and simulated UI review did not control this lock
interleaving or exercise both actual paths on a populated installation. Full
causal attribution of the physical incident remains open pending acceptance.

Strategic restore review: the durable VIC and NT cache records retain source
bytes, envelopes and compliance receipts; VIC re-runs admission to reconstruct
its in-memory canonical snapshot. NSW stores a reference checkpoint and original
bytes and rebuilds its dataset to verify lineage. A previously admitted complete
canonical generation is therefore not presently available as a durable object to
load directly. Some checks protect source lineage, current rights, identity and
recovery; repeated full preparation is not thereby proven necessary. Evaluate
a versioned, source- and policy-bound derived generation with integrity checks,
safe fallback and current-rights re-evaluation before proposing a change.

ED-32 verifies a checkpoint and at most 256 tail events, but its projection may
still contain retained historical events. Compaction is deliberately held for
unresolved recovery, holds or live VIC replay dependencies and otherwise preserves
required accounting and identity evidence. Legacy restore still scans the
legacy chain; checkpoint activation is an explicit operation, not automatic
startup migration. The physical NSW worker sample shows the legacy scan during
that startup. Existing checkpoint maintenance is post-readiness. Runtime setup currently
awaits sequential provider restoration before registering the panel. Explore
lazy historical loading and staged readiness only with explicit lifecycle,
fail-closed, freshness, identity, monitoring and provider-accounting guarantees;
no architecture change or weakening of these safeguards is implied here.

Verification efficiency: the native browser harness waits on observed states,
not a fixed acquisition delay, but currently supplies 1,024 synthetic QLD
stations to every journey. Acquisition and user-flow scenarios exercise real
accounting and setup, while the multi-provider panel/diagnostic regression needs
a populated restart. A validated isolated stored fixture could establish that
second state independently; smaller data could suffice for other journeys if
their coverage is preserved. No timing breakdown yet establishes acquisition as
the dominant cost. The high-risk multi-provider journey now runs first. Defer
fixture restructuring until after delivery; changing the shared Python harness
would invalidate source-bound native evidence and require re-verification.

Further strategic assessment: this performance issue was already identified in
the retained 7 December b5 assessment above, including repeated NT preparation,
VIC validation, serial provider readiness and deferred staged startup. The prior
assessment did not establish or adopt a directly restorable durable canonical
generation. The reason that alternative was not previously selected is not
established by the reviewed records; avoid treating a deferred recommendation as
completed work or inventing a rationale.

The earlier b5 physical sample recorded routine restore 96.018 s, VIC 45.861 s
and FuelCheck 23.881 s; the current dev1 sample recorded 96.441 s, VIC load
48.850 s and NSW preparation 23.935 s. These are uncontrolled physical samples,
not a controlled regression measurement. Matching synthetic legacy stores in a
warm Windows fixture took 11.196 s on b5 and 9.962 s on the candidate; after
explicit synthetic checkpoint migration the candidate took 7.895 s and read no
legacy event files (versus 9,003 in the b5 fixture). Private I/O was a disposable
test seam, and neither physical disk behavior nor migration cost was measured.
ED-32 therefore demonstrates its bounded-tail/accounting design in the tested
scope, not a verified improvement to total installed startup or canonical rebuild.

QLD and WA also reconstruct snapshots from retained documents, and NT rebuilds
accepted and pending cohorts. Apply the proposed operational/source-data
separation across all providers; evaluate compatible generation integrity,
fallback, corruption, policy changes, identities, provenance, atomic publication
and recovery before any architectural implementation. Record readiness and
verification-preparation costs separately from the behavior being verified.


## Corrective candidate — retained public engineering summary

The dev3 corrective candidate reduces repeated verified journal replay during
reservation and handoff, improves request-correlated sanitised diagnostics, and
adds issue reporting and Help corrections. Controlled offline tests demonstrate
the timeout exposure and preserve charged accounting and existing data. The
historical physical exception was not recorded and remains unconfirmed. Native
hosted verification, source-bound packaging gates and physical acceptance are
still required; no public release or production operation is implied.

### FPA-ARCH-01 closure — owner acceptance, 6 December 2026

The owner reports all eleven physical HAOS checks passed and accepts FPA-ARCH-01:
restart/load; no new errors/Repairs; QLD prices; correctly labelled VIC delayed
prices; WA Today/Tomorrow; combined interstate searches; favourites/area monitors;
Stats/combined extrema sensors; existing entities/dashboards; reload retention;
normal scheduled QLD/VIC/WA updates. **Closed within this bounded scope.**
Owner authorises protected PR #5 promotion and v0.2.0b5 beta publication under the
unchanged safeguards. The accepted installation is b4 plus the exact three-file
overlay; only four release/cache stamps change. Complete library pin and native
evidence above remain authoritative; final-head mandatory verification still gates
the protected merge. No new configuration, entity or manual data migration.
Retain expanded-load/device/other-provider limitations, ARCH-02–07, BETA-02–05,
FPA-OVERVIEW-01 and remaining BETA-07/08 requirements. No further refactoring,
onboarding change, provider call or HAOS action by Codex is part of this release.

## Owner-approved substantive requirements and acceptance criteria — dev5

Owner recovered and reaffirmed these previously approved requirements on
17 December 2026. Phase 1 for DIAG, UI-DIAG and DATETIME; implementation is in
progress on dev5; final candidate verification and physical acceptance remain open.
The entries below record existing work and remaining evidence; no item is closed
solely by synthetic testing.

### FPA-UI-DIAG-01 — Operational status and price availability

Clearly distinguish automatic provider updates enabled, acquisition operational
or held, eligible saved fuel prices, and the most recent acquisition outcome. Do
not show reassuring green operational status when acquisition is blocked; avoid
"blocked or waiting" when the condition is known. Dev4 status separates several
facts; the ambiguous message is corrected locally. Verify representative actual
normal, waiting, blocked and available-cache states and colour in the final UI.

### FPA-UI-DIAG-02 — Actionable issue presentation

Provide a consistent understandable fault-resolution journey from native HA
notification through FPA Issues and Review. Explain what happened, established
cause, user impact, what FPA is doing, and the next user action if any. Distinguish
the underlying failure from subsequent restrictions including exhausted automatic
attempts. Avoid assuming knowledge of internal recovery, journals or provider
acquisition. Dev4 supplies cause/impact/remedy and review; full rendered and native
end-to-end outcome, plain-language and physical acceptance remain open.

### FPA-UI-DIAG-03 — Readable technical diagnostics

Use structured readable technical information, not extensive raw JSON or a
database-style dump; retain downloadable details. Avoid unnecessary numerical
precision and distinguish confirmed facts, supported interpretations and unknowns.
Verify copying and downloading. Dev4 contains structured sections and exports;
complete representative diagnostic, precision and copy/download checks remain open.

### FPA-UI-DIAG-04 — Issue acknowledgement and dismissal

Review Acknowledge, Dismiss and Remind: each retained control needs a distinct,
understandable purpose, redundant controls should be removed, and acknowledgement
or dismissal must not imply the operational issue is resolved. Dev4 presents
Dismiss and Remind and preserves historical acknowledgements; validate meanings,
persistence, reminders and unresolved state in the consumed journey.

### FPA-UI-DIAG-05 — Clear headings and Help presentation

Remove duplicated or confusing section headings; each screen needs a clear purpose
and contextual Help. Remove redundant Issues Help, including the unrelated saved-
location guidance, and ensure the remaining Help describes the actual screen and
its actions. Dev3 included an Issues Help correction; representative synthetic
render shows one control. Review headings, content, actual HA and owner views.

### FPA-UI-DIAG-06 — Notification preferences

Separate notification preference management from the operational fault-resolution
journey. Avoid unrelated settings while investigating an active issue, while
providing a clearly identified appropriate location. Dev5 locally moves controls
to Diagnostics; synthetic load/save passed. Native, permissions and final rendered
acceptance remain outstanding.

### FPA-UI-DIAG-07 — Visual presentation defect

Investigate and remove the large dark oval behind the Issues dialog reported on
physical HAOS, and review associated defects including oversized checkboxes. Check
actual rendered phone, tablet and desktop views, not DOM assertions alone. The
dev3 record identified and corrected a navigation-icon positioning mechanism;
current isolated WebKit renders at three viewport sizes show no oval. The original
physical appearance, device rendering and final owner acceptance remain open.

### FPA-UI-DIAG-08 — Repository and support guidance

Remove obsolete suggestions that a private integration repository is required;
provide public-repository support and reporting guidance with an identifiable
GitHub link. Explain sanitised diagnostic download and attachment without automatic
disclosure; ordinary users do not need the private shared library. Dev3 includes
public issue links and a sanitised export. Verify all guidance and the complete
reporting journey against the final candidate and public documentation.

### FPA-UI-DATETIME-01 — Consistent human-facing date and time

Audit all user-facing FPA screens, not only Issues, and use a reusable consistent
format exemplified by **16 Dec 2026, 11:23:05 PM**: day, abbreviated month,
four-digit year, 12-hour hours/minutes/seconds and uppercase AM/PM. Use HA's
configured local timezone and correct daylight saving; use provider-local time
for events specifically tied to it, including WA FuelWatch publication. Identify
the timezone where needed for clarity and explicitly handle unknown/unavailable
times. Preserve precise UTC and existing machine representations in diagnostic
exports, storage, APIs and accounting. Verify midnight, noon, DST and interstate
differences. Shared frontend and affected native formatting are changed locally;
focused timezone boundary checks pass. All-screen/provider-zone audit, genuine
native checks, final source-bound verification and physical acceptance remain open.

### FPA-DIAG-01 — Accurate diagnostics reflecting current architecture

All diagnostic outputs must accurately reflect actual operation and the current
architecture. Reconcile native HA integration diagnostics, user-facing diagnostics,
downloadable reports and internal diagnostic representations. Eliminate obsolete,
contradictory and misleading legacy status, or clearly identify its scope and
relevance when retained. Ensure consistency across acquisition, available prices,
publication, accounting, recovery restrictions and scheduled operations. Distinguish
configuration enabled from actual availability; HTTP success from processing,
validation and publication; and current conditions from historical failures.
Successful recovery must be consistent across applicable interfaces. Report unknown
or unavailable facts honestly without unsupported conclusions. Preserve evidence,
privacy, provider compliance and machine precision. Acceptance demonstrates the
consistency against actual runtime state in representative normal, failed, held and
recovered conditions. Dev3/dev4 added substantial source-bound diagnostics; full
cross-interface acceptance remains open.

### FPA-DIAG-02 — Actionable fault and root-cause diagnostics

Provide specific, actionable maintainer information across all providers and
applicable subsystems so failures can be investigated without avoidable repeat
requests for user information. At the point of failure capture and report, where
available: actual observed failure; provider, subsystem, operation and attempt;
precise failed or last verified stage; specific rule, restriction or operation;
expected and observed conditions; exception classification and sanitised evidence;
occurrence time; affected data, functionality and user impact; relevant preceding
events and contributing mechanisms; automatic recovery attempted; restrictions and
reasons; next permitted operation and required intervention; and whether recovery
succeeded. Generic failed-validation, processing-failure or acquisition-failure
labels are insufficient where more specific evidence exists. Correlate to the
attempt and recovery episode; later unrelated success must not obscure unresolved
failure. Distinguish confirmed cause, supported possible cause, external/provider
limitation, recovered transient and unknown/indeterminable cause. Never infer the
original root cause from successful recovery. Verify deliberately reproduced
transport, authentication, validation, processing, persistence, accounting,
recovery and publication failures and whether a maintainer can understand the
failure, context, impact and next action from the sanitised report; demonstrate
accuracy across recovery, restart and subsequent operations. Protect credentials,
private information, restricted provider response contents and security. Dev3/dev4
contain improvements and source-bound synthetic evidence, not complete acceptance;
the physical Queensland exception remains unconfirmed.

### FPA-STORAGE-02 — Product statistics and physical acceptance

Permanent owner-approved product feature, Phase 3: through existing Diagnostics
provide ongoing meaningful storage consumption, record counts, retention and
automatic-housekeeping effectiveness. Where reliably measured report total FPA
disk use; provider/shared categories; current and historical price counts; retained
provider responses and accounting records; applicable retention periods and limits;
automatic housekeeping status, last successful time, obsolete records/files
removed and storage reclaimed; and trends over time. Separate FPA-managed storage
from HA Recorder. Reuse existing accounting, metadata and housekeeping where
practicable; avoid repeated scans, unnecessary database queries, provider requests
and expensive background work. Use inexpensive cached statistics and on-demand
refresh when needed, display measurement date/time, and label unavailable or
unmeasured values rather than zero. Offer a concise user summary and technical
existing diagnostics; follow approved terminology and date/time standards. No
implementation is authorised in dev5; source and measurement limitations above
must guide Phase 3 verification.

Separate Phase 1 physical verification, owner-approved read-only and in progress:
provide an efficient HAOS measurement procedure, compare actual improvements
with the historical physical baseline, determine whether existing automatic
retirement and housekeeping are active and effective, and quantify current
consumption, retained records and outstanding legacy storage. Distinguish file
counts from logical records and file modification from acquisition/record ages;
include ED-32 journals/checkpoints and other FPA-managed locations without double
counting, with Recorder separate. Preserve privacy and use aggregate evidence;
provide shell-compatible temporary-file output. Do not modify, delete, migrate,
compact or request provider data. Physical storage results establish growth but not v2 activation, housekeeping
effectiveness, logical price counts or safely reclaimable bytes. Storage operational
acceptance is a mandatory b6 release gate and must not be deferred to Phase 3. Exact further evidence and any
operational activation retain their separate approval boundaries.


## Dev5 operational and acceptance status

Owner approved the permanent four-stage outcome-based standard in MAINTAINING.
BETA-07 (remaining architectural consolidation) and BETA-08 (future Home Assistant
Core suitability) remain Phase 3 obligations; their detailed original criteria
are not recovered and must not be invented.

ED-32 provides gated checkpoint and retirement machinery, but no product activation
caller is established and physical operational benefit has not been demonstrated.
Separate approval remains required before live migration or retirement. The owner
confirmed FPA-STORAGE-02 as a mandatory b6 release gate: measurable physical
retention and housekeeping outcomes and owner acceptance are required.

Dev5 changes remain under development; exact-source hosted verification, native
HA lifecycle, package gates, physical acceptance, approved product overview and
final external documentation remain outstanding. Synthetic results are not
physical acceptance. Shared compliance declarations for NSW/ACT/TAS and WA are
explicitly incomplete; separate WA controls do not establish universal compliance.
Provider rights and applicable per-use activation/release gates remain open.

## Owner-approved acceptance and outstanding integration

The complete four-stage standard is maintained in MAINTAINING. Only the owner-
accepted outcome completes a requirement; implemented code or synthetic tests do
not establish operational benefit. BETA-07 (remaining architectural consolidation)
and BETA-08 (future Home Assistant Core suitability) remain Phase 3 obligations;
their original detailed criteria remain unconfirmed and are not silently redefined.

FPA-STORAGE-02 is an owner-approved mandatory b6 release acceptance gate. ED-32
checkpoint and retirement mechanisms require a supported, reviewed activation
path, separately approved live operations and owner-accepted physical outcomes.
The current marker couples ongoing retirement with legacy backlog retirement;
that distinction must be resolved before authorisation. The status is incomplete.
The owner identified and reported a serious delivery and outcome-acceptance failure;
the absence of an owner follow-up never constitutes approval or completion.

The integrated compliance registry has no policy binding for NSW, ACT, TAS or WA;
WA has a separate review control, but null bindings do not establish universal
provider compliance. Per-use release and activation gates remain. BETA-07/08,
provider-specific recovery limits, actual physical performance and applicable owner
approvals remain outstanding; no provider request or operational action is implied.


## FPA-UX-01 — recovery interaction acceptance

The physical acceptance feedback establishes a complete absence of acknowledgement,
progress, explanation, authorisation result and eventual recovery outcome in the
observed journey. The interface appeared potentially locked up. This is a failure
of the approved requirement, not a minor refinement. Acceptance requires immediate
acknowledgement, visible processing feedback, explicit authorisation result,
meaningful ongoing recovery status and confirmation of the eventual outcome.
Distinguish recorded authorisation from successful acquisition and publication,
show failure or unknown outcomes honestly, investigate the observed delay and
correct any established performance defect. Preserve the successful recovery
mechanism, accounting, provider controls and data. Dev5 implements a candidate
correction; exact-source hosted and owner physical acceptance remain outstanding.

## ED-32 — substantive retention and recovery criteria

ED-32 intended retention and recovery details retained from the existing local
12 December owner-decision checkpoint: preserve active or staged independent
last-good data, WA publication slots, NT cohorts and VIC reference/namespace
requirements; retain original bodies and trusted evidence for open, interrupted,
held or ambiguous episodes until checked closure; after closure retain compact
provenance and accounting and retire originals only after all current, recovery,
identity, rights, backup/rollback and audit dependencies are cleared. A digest
cannot reconstruct or independently revalidate the original. Preserve existing
favourite identity/history and HA Recorder separately; do not use hypothetical
future imports to justify unbounded catalogues. Keep exact applicable rolling
charges, pending and holds, schedules, 90-day daily views, lifetime aggregates,
seed and consent/permission evidence; no inferred provider reset or invented TTL.
Follow per-provider rights and notices; unknown rights do not become permission.

The intended transaction and acceptance protect pre-handoff durable accounting,
atomic verified source/pointer publication, origin and account checks, generation
and reachability revalidation before deletion, bounded crash-resumable work, and
versioned checked checkpoint plus bounded tail. Post-readiness maintenance should
be off-loop, bounded, avoid active operations and stop on unload; failures must
fail safely without budget bypass. Migration must validate a stable graph, build
and verify v2 without destroying v1, switch authority atomically and retain
post-cutover charges. Rollback after new charges requires a tested current-data
reconciliation or fail-closed downgrade, not simply restoring a stale backup.
Separate owner approval for actual migration and eventual retirement remains.
Verify multi-provider partial/failed acquisition, all retention and identity
boundaries, crash/interruption, accounting, corrupt data, concurrency, rollback,
startup and performance, then establish physical benefits. These are substantive
requirements and outstanding acceptance obligations, not authorisation to operate
on live data. The detailed assessment and owner decisions are retained in the local evidence record.

## Targeted operational activation and delivery reconciliation — 17 December

This is a focused review of the existing records and dev4 source c70aed2, not a
full codebase audit. Physical installation is the owner's reported dev4. Local
origin/main is last known at public b5 3e456db; a fresh GitHub read is blocked by
sandbox networking, so remote current state is not independently established.
Absence of a later owner question is not acceptance, cancellation or closure.

* ED-32 / STORAGE-02 — objective, implementation, physical evidence, omitted
  activation, approval boundary, dissatisfaction and mandatory b6 gate are detailed
  immediately above. Confirmed delivery/acceptance deficiency: explicit checkpoint
  and retirement functions exist but no product callers were found; physical v2
  paths reported absent or inaccessible. Synthetic 88%-plus savings have no
  demonstrated physical counterpart. Record had stated separate approval, but the
  owner reasonably understood benefits were operational; why the dependency was
  not resolved or communicated clearly is unknown. Prepare exact bounded activation,
  ongoing-versus-legacy and rollback plan; obtain necessary separate owner approval
  and physical outcome acceptance before b6 release readiness.
* FPA-PROVIDER-COMPLIANCE-01 — objective: per-provider assessment and shared
  enforcement, unknown rights never defaulting to unrestricted use. Dev4 contains
  declared QLD/VIC/NT policies and enforcement, but registry bindings for NSW, ACT,
  TAS and WA are explicit null; routine acquisition and several display/lookup paths
  skip the integrated policy check for a null binding. WA has a separate personal-use
  review gate; null is explicitly labelled not compliance clearance. Thus universal
  shared enforcement is not fully integrated for those providers, not proof of any
  provider terms breach or absence of all safeguards. This limitation was identified
  in the standing compliance instructions; the record does not establish that its
  practical release consequence was clearly communicated at dev4 handoff. Complete
  provider-specific assessments and connector-declared shared enforcement or
  document a justified compliant exception, with owner decisions for unresolved
  rights and material policy/security changes. It is an intended-use activation and
  release gate; do not issue provider requests or silently treat null as clearance.
* BETA-07/08 — objective and criteria are retained as outstanding, but their
  substantive definitions and closure evidence are absent from the reviewed register
  and local owner-request record. An earlier checkpoint explicitly recorded this
  uncertainty; whether the owner was informed is not established. This is a
  requirements-management gap, not evidence the features were cancelled or built.
  Owner wording/location requested; map actual implementation and acceptance before
  claiming b6 readiness. No implementation or approval inference in the interim.
* FPA-GEO-SEARCH-01 — objective: meaningful locality/address selection and an
  honest local search boundary. The recorded 6 December investigation found only
  matching against retained station names/addresses; dev4 source still labels and
  implements station-point lookup, plus manual map selection. A reported physical
  search passed within that scope, not general locality/geocoding acceptance. The
  distinction was recorded previously, but whether the owner understood the precise
  limitation is not established. A live external geocoding service entails a separate
  privacy/service decision; retain this open and reconcile the approved b6 criterion
  before release. No unapproved network use.
* FPA-UNCERTAIN-03 — objective: safe recovery of interrupted operations without
  duplicate requests or erased charges. The 7 December approved D2 subset is wired
  in dev4: newly attested pre-transport NT and shared FuelCheck operations can be
  reconciled with checked evidence and retained charges. Broader handed-off, legacy,
  ambiguous and compound cases intentionally remain held; existing records report
  this distinction and owner awareness of each case is not established. Preserve
  the hold; any broader automatic recovery needs operation-specific evidence,
  applicable policy approval and lifecycle tests. Do not label the whole requirement
  complete on D2 evidence; assess any b6 criterion separately.
* Performance / persistence — objective: lower restoration and request-processing
  cost while preserving validation and accounting. D1 and dev3 reuse reductions are
  present in the candidate and have scoped synthetic evidence; dev4 physical HAOS
  stability and QLD recovery are reported, but physical component-specific savings
  have not been measured. The archived records explicitly limited synthetic claims,
  though whether the owner received that distinction consistently is unknown.
  Canonical persistence/restoration and broader startup/runtime work are agreed Phase
  3, not proof of an implemented performance guarantee. Measure affected HAOS
  outcomes when authorised and avoid claims based on synthetic timings alone.
* Native administration and provider initial activation — historical records say
  an early draft was unwired. Current dev4 source wires NativeAdministrationMixin,
  backup/restore entry and initial activation into the HA config flow; later native
  browser and candidate verification are recorded. Therefore the old unwired-draft
  statement is superseded, not an additional dormant implementation. Physical
  acceptance across all devices/providers remains incomplete; any acquisition still
  follows existing consent and accounting. No new approval is required merely to
  recognise existing wiring; retain applicable physical/provider gates.
* Development infrastructure / security — CI-EFFICIENCY and native-review records
  contain historical proposal and activation states; dev4 branch contains targeted
  workflow files. The official main at 7767df16a6bd7c3a8d8f6e111cac410155e05453
  was verified to contain targeted-native.yml; the older local b5 tracking record
  is stale. Workflow presence alone does not prove the remaining CI objectives or
  security decisions are complete. Existing
  agreed Phase 2 work, exact workflow/security approvals and main protection remain;
  do not call a branch proposal integrated on main. The checkpoint records an owner-
  accepted temporary FPA-SECURITY-01 risk and outstanding response, but the current
  status and terms of that acceptance require verification rather than assuming
  closure. Workflow promotion or security-policy changes retain explicit approval.

These findings include known deferrals and genuine completeness gaps; they do not
establish additional undiscovered omissions. Continue dev5 product corrections;
record exact source and evidence, prepare protected actions for review, and hold
b6 release on the mandatory storage gate, unresolved provider compliance, required
acceptance, Overview approval and explicit release approval. This review itself made
no live provider request, HAOS change, migration, deletion, merge or release.


## FPA-GOV-01 — requirements traceability deficiency

The absence of substantive approved acceptance criteria from the authoritative
register is a confirmed governance deficiency; the owner had to reconstruct
requirements from historical discussions. The permanent SOP now requires each
approved requirement's definition, criteria, approval and phase, implementation
status, verification evidence and outstanding obligations, and the four-stage
outcome standard. Maintain history and the complete approved substance while
keeping owner-specific operational evidence in its private local record. No broad
governance audit is implied by this correction.

Dev5 collection reconciliation: 1,429 collected cases retain all 1,409 dev4
cases and add 20 recovery, notification, diagnostic and timestamp cases. The
canonical inventory SHA-256 is
`80a56b201a782992950c13c3ff514ac6763b2c0184c38e59e6f8b3a3c5d544fa`.
The first hosted runtime executed all 1,429 cases and 21 subtests successfully,
but receipt export correctly rejected the previous collection fingerprint. The
fingerprint is updated to the reviewed complete collection; no case is removed and
no gate is relaxed. A corrected source-bound hosted result remains required.

### Controlled Dev8 evidence binding

Dev8 carries the physical-startup identity efficiency and concise diagnostic
logging corrections, plus the cache-quality phone layout correction. The
source-bound hosted runtime at `34b9d3cd0134b83b49a911da6b54284e79505990`
passed 1,701 cases and 21 subtests (run 52682229227); native isolated Linux
verification passed 45 cases (run 52682220687). G-01 through G-06 passed for
the unchanged combined code identity
`0eaa1bdd8c37a4ba9680fd54e4d83c1dcf1c7ada368f17dd0e9d426443ecae58`.
Browser, exact-package review and physical acceptance are separate gates; these
results do not establish physical storage savings or public b6 readiness.

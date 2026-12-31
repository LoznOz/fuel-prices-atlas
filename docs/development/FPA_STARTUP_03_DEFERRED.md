# FPA consolidated engineering defects, risks and improvements

## Consolidated b7 corrective cycle — owner approval, 1 January 2027

Before implementation: base `d9a3c192d4f89f8973bdf59e749e79f3e919de7c`;
the owner now approves offline correction and one consolidated candidate. This
supersedes the record-only holds on the three b7 feedback sections below, not
the separate restrictions on live recovery, provider activation or releases.
The WA physical timeout investigation is retained privately. Its required
work covers safely recorded transient failure recovery, charged accounting,
accurate request/status notification and shared acquisition-age semantics.
The other outstanding b7 requests are Station Details wording, HA sensor
attribute readability/compatibility, storage table and graphable storage
sensors. Existing physical/device/journey, privacy, provider and storage
acceptance limitations above remain open; do not claim them from synthetic tests
or reopen unrelated settled provider decisions. The illustrative storage image
is a design reference, not an acceptance of unsupported housekeeping status.

Impact and test scope: provider scheduling/restart, accounting and recovery;
shared diagnostics; HA entity identities, state/availability and Recorder;
frontend, Help and storage measurement responsiveness. Preserve raw timestamps,
existing entity contracts, eligible prices, prior data, source attribution and
the independent library boundary. Use offline fixtures to exercise timeout,
interruption, restart, retained charge/cache and real holds across applicable
providers; verify source/age pairing, partial scans, sensor availability and
frequency, and phone/tablet/desktop layouts. Source-bound full, native,
packaging and exact-ZIP review gates precede one versioned installable delivery.
The owner has not authorised HAOS writes, requests, provider activation, tag,
release or protected-main promotion.

The next candidate is labelled Dev10 with intended integration version
`v0.2.0b8`, newer than installed `v0.2.0b7` under HA's version comparator.
This is an unpublished development candidate, not authorisation to create a
tag or release. Retain the published b7 tag, package, review and history.

Expanded Atlas test collection enrolment: the prior b7 evidence contains 1,703
approved nodes. Contribution run 52986401086 executed 1,714 tests successfully
but correctly rejected the unchanged collection fingerprint. Collection-only
probe 52987818833 was deliberately non-passing; its observed 1,714 nodes were
compared with the retained b7 collection: zero removals and eleven additions.
The Atlas policy hash was updated to the observed list. This changes no gate
logic, fixture, native collection or library collection; final-source full and
independent/native evidence remain required. The Chromium native setup failure
from the first run is retained as a failure pending investigation and rerun.

## v0.2.0b7 Dev9 tester candidate — official validation correction

The first official validator trial passed Marketplace validation but hassfest
rejected literal URLs in three native Help translation descriptions. Dev9
preserves their public links through supported description placeholders. The
`v0.2.0b6` ZIP and review remain retained as an unpublished candidate. The
successor requires new source-bound checks, packaging and UI Review; physical
and real-tester acceptance remain separate.

## v0.2.0b6 Dev8 tester candidate — retained scope

The owner directed preparation of the verified Dev8 functionality for a
third-party tester prerelease. Home Assistant's pinned AwesomeVersion comparator
orders `v0.2.0b6.dev8` below `v0.2.0b5`, so it is unsuitable for the normal
update journey. The owner selected the existing-gate-compatible `v0.2.0b6`
prerelease, labelled Dev8 tester; subsequent beta tags must be newer. Previous
development packages and release tags are retained unchanged.

The candidate includes paused first setup, provider activity and Help revisions,
local timestamp/age presentation, storage Stats, fresh-store housekeeping,
bounded fresh-VIC retention and the broad legacy-retirement safeguard. It also
corrects a physical setup blocking-file-access report and reduces duplicate
startup identity work. User journeys and source limitations are described in
the [Overview](../PRODUCT_ARCHITECTURE_OVERVIEW.md) and current user guides.
Detailed owner-specific operational observations and diagnostic evidence remain
private; this register does not publish them.

Physical storage savings, sustained growth and responsiveness remain open.
Locations, Sources, Advanced, recovery, Help and device journeys have selected
synthetic evidence but not complete physical acceptance. Uncertain evidence can
hold retirement and cause retained storage growth. Provider rules and recorded
decisions remain unchanged. Synthetic checks do not constitute provider-use
authority, live migration, legacy-data removal or blanket production acceptance.
The exact final source, native, release, package and tester-distribution gates
must pass before publication; a missing result is not a pass.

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

### Station Details wording — owner b7 feedback, 31 December 2026

**Status: recorded for the next development build; not implemented or verified.**
Owner reference: `FPA b7 Station Details feedback 2026-12-31.jpg`. The owner
asked to stop implementation now and carry this feedback forward to the next
Dev build. The observed screen uses `event meaning unknown`, `Provisional price`,
`Availability: not_provided`, a provisional-interpretation paragraph, and a
standalone live-pump confirmation sentence.

For that build:

- Explain an unknown event in plain English, such as “The source did not specify
  what this time represents”; move diagnostic-only explanation into Advanced /
  Technical diagnostics where appropriate. Preserve the distinction between a
  reported and an inferred time zone.
- Replace “Provisional price” with concise wording that reflects the underlying
  status without claiming the price is confirmed or current.
- Rename “Availability” to “Fuel availability”, render values in plain English,
  and show `not_provided` as “Not reported”.
- Remove or rewrite “Provisional price interpretation” in plain English; where
  further explanation is needed, end with “See Advanced diagnostics for station
  source details.” Remove the standalone “Live pump price & availability are
  not confirmed” sentence from this view.
- Apply consistent wording to applicable providers and states; retain detailed
  source evidence in Advanced diagnostics and update affected Help. Preserve
  price eligibility, source data, attribution and provider controls.
- Verify Station Details at phone and desktop sizes, including missing fuel
  availability and uncertain timestamps, and include the result in the next
  applicable source-bound development build and matching UI Review.

Initial source trace: the screenshot wording is present in
`custom_components/fuel_prices_atlas/fuelcheck_panel.js` `stationDetails`;
`multi_consumer.py` supplies the interpretation and availability values. This
trace is not implementation or verification. The b7 release remains unchanged;
no HAOS access, provider request or new release is authorised by this record.

### Sensor attribute readability — owner feedback, 31 December 2026

**Status: recorded for the next development build; review, implementation and
verification have not started. Wait for the owner’s instruction to proceed.**
Alongside the Station Details feedback above, review all FPA Home Assistant
sensor attributes and their possible values for technical, coded or unclear
wording. The owner’s example is `sensor.fpa_home_premium_diesel_cheapest_price`:
its **Source update zone** can display `UTC (inferred; event meaning unknown)`.
Identify other affected values and propose concise, human-readable wording.

Preserve source timestamp accuracy and the meaning of each state, including
reported versus inferred time zones and uncertain event semantics. Before any
attribute value changes, assess compatibility with existing dashboards,
automations and history; do not silently break machine consumers. Record the
proposed wording, compatibility implications and any needed migration or
presentation-only alternative for review in the next build’s work. No code
changes, build, tests or other verification are authorised by this record-only
instruction.

### FPA Storage layout and graphable sensors — owner feedback, 31 December 2026

**Status: recorded for the next development build; design, implementation and
verification have not started. Do not start a build until instructed.**
Owner visual reference: `FPA b7 stats - FPA Storage 2026-12-31.jpg`.
Illustrative layout only: `FPA b7 Storage example only 2026-12-31.jpg`.
The example suggests a compact category/files/disk-space table with total,
measurement time and a separate overlapping provider table. Its proposed
housekeeping labels are illustrative; show an active state only where current
evidence establishes it, and do not infer activity from unknown markers.

- Replace repetitive Stats storage paragraphs with a readable table showing
  storage categories, file counts and filesystem-allocated disk space, followed
  by the measured total. Use sensible KB/MB/GB units without repeating exact
  bytes in the ordinary view.
- Put technical details, logical sizes, exclusions and measurement limitations
  in Help or diagnostics. Clearly identify partial measurements and unavailable
  allocated sizes; retain the measurement time and make Recorder’s exclusion
  clear.
- Present the provider breakdown separately and clearly state that it overlaps
  the main total. Simplify housekeeping status without presenting an old review
  or an unknown marker as current activity.
- Consider suitable numeric HA storage sensor(s) so users can graph FPA storage
  through Recorder. Assess an appropriate measurement interval and ensure an
  incomplete scan is not presented as a reliable complete total.

No implementation, build or verification is authorised by this record-only
instruction. Review this request with the retained Station Details and sensor
attribute feedback when the owner instructs development to proceed.

Physical incident follow-up: the owner reports recovery on b7, supported by a
subsequent supplied WA diagnostic showing the hold clear, prior charged requests
retained, zero pending and the prior cached price counts unchanged. FPA is
waiting for the daily schedule; a successful subsequent live acquisition has
not been established. This does not verify the offline correction or authorise
further live actions. The owner-specific diagnostic remains private.

### Dev10 consolidated feedback reconciliation — verification in progress

- WA timeout recovery: implemented for terminal recorded network timeout,
  connection and body-read failures after handoff. Charges and existing cache
  remain; recorded retry floors, attempt caps, rate limits and other holds still
  apply. Focused synthetic restart/cache/accounting cases passed. Physical b7
  hold recovery is separately recorded above; a later live acquisition and this
  corrective behaviour are not physically accepted.
- Acquisition age and request diagnostics: implemented same-response age and
  timestamp pairing, with cache eligibility still based on each source time.
  Last recorded response is distinguished from latest-request response/outcome.
  Full installed-data/provider matrix and physical acceptance remain open.
- Station Details: plain-language price, availability and source-time wording
  implemented without changing eligibility; detailed evidence remains in
  Advanced diagnostics. Synthetic phone/desktop states passed. Owner visual
  acceptance remains open.
- Sensor readability: existing machine values and identifiers are retained;
  additional plain-language source-time, status, temporal and provider-status
  descriptions cover the relevant ordinary sensor projections. The entity guide
  documents compatibility. Physical sensor and automation acceptance remains open.
- Storage: compact category and provider tables, overlap and partial-scan
  labelling, measurement time and Recorder exclusions implemented. A diagnostic
  allocated-bytes measurement sensor uses the bounded inventory on a six-hour
  interval and reuses manual measurements; partial/unavailable scans do not yield
  a reliable sensor value. Focused coverage and cancellation cases passed. No
  physical growth, savings or owner acceptance is inferred.
- Exact package, captured/activated matching UI Review and source-bound final
  browser gates remain pending. Historical broader Locations, Sources, Advanced,
  recovery, Help and device-matrix limitations above remain open where not
  specifically verified in this cycle.

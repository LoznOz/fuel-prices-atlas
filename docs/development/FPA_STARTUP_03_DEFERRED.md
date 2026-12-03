# FPA consolidated engineering defects, risks and improvements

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


## FPA-BETA-01 — approved development, 3 December 2026

Replace eight temporal extrema with two combined eligible-price series; include
WA within the owner's bounded local-extrema/normal Recorder-history decision.
Owner selected new combined IDs so earlier identities/history are retained intact
and disabled, not repurposed. Runtime ad9a125717a3fad5cd139bc58fb302a879f0a847
passed 76 focused local checks, mandatory Contribution verification (1,097 cases
and 21 subtests) on Core 2026.12.0 and both browser engines. The 4 December owner
standard authorises an eight-file overlay for installed v0.2.0b3, with original
files for rollback. Release-qualified packaging receipts are outside this local
acceptance lane, not claimed as passed. Controlled-native workflow/security
registration remains proposed and unactivated; it is not needed for this overlay.
Existing code gates impose source/native/package requirements, not a new provider
permission decision. The recurring procedural blocker was applying release
requirements to local changed-file acceptance; AGENTS, MAINTAINING and the working
agreement now distinguish those lanes permanently. Settled WA/VIC decisions are
implemented, not reopened. Public b3/main and HAOS remain unchanged. Owner physical
acceptance is pending; no broader native boot or installed-load acceptance claimed.

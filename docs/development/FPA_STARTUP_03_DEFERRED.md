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
| FPA-PUBLICATION-01 | Owner-approved public immutable v0.2.0b3 published after protected PR and server-enforcement proof. Owner accepted commit-based Marketplace upgrade over Dev76/restart/version/existing data. Existing provider decisions reused. Named-release channel and missing switch tracked below; no blanket physical/data acceptance. See [publication record](PUBLICATION.md). |
| MP-ACCEPTANCE-01 | **Open, targeted:** Core 2026.11.3 prerelease-only defaults to main/commit with beta opt-out. Official switch setup has no release gate and schedules all installed repositories; missing FPA switch is not explained by release filtering. Owner registry metadata/setup errors requested read-only; no live access or resets. Documentation correction prepared; managed normal-publication beta channel requires owner decision. |

Expanded installed-load memory/performance, broader physical device/Companion/map
acceptance, NT physical first-use and provider-specific rights/entitlement/retention
uncertainties remain separate risks. No item above clears them by implication.

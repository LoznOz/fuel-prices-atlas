# Developing and verifying Fuel Prices Atlas

## Portable contributor setup

Use a fresh clone and a Python 3.14.10 virtual environment. Provision dependencies
before running offline tests. Node.js and Playwright are needed only for UI work.
The integration bundles the separately maintained Python library; integration
tests select that reviewed bundle, never the historical top-level src tree.

```text
git clone https://github.com/LoznOz/fuel-prices-atlas.git
cd fuel-prices-atlas
python -m venv .venv
python -m pip install -r requirements-dev.txt
python -X utf8 -B tools/fpa_startup_02/run_offline.py -q tests tools/readiness
npm ci
npx playwright install chromium webkit
node tools/readiness/test_ui.cjs dist/ui chromium
node tools/readiness/test_ui.cjs dist/ui webkit
python -X utf8 -B tools/marketplace/verify_release.py
python -X utf8 -B tools/readiness/check_docs.py
```

Activate the environment using your platform's normal procedure before installing.
The official integration repository is public. Ordinary tests use
synthetic inputs and reject external network access. No provider credentials,
owner workstation, private evidence or AI tool is required. Set FPA_UI_TEMP to a
fresh disposable directory; tests launch fresh headless profiles, never personal
browser profiles. FPA_PLAYWRIGHT optionally selects a provisioned package.

Acceptance combines independently source-bound results: Contribution executes
the complete Atlas suite, including actual Node tests, and exports only reviewed
synthetic collection, import and JUnit facts. The isolated native lane runs the
Linux storage cases and actual Core lifecycle without broadening its subprocess
or network guard; the library retains its separate full native lane. Inspect and
enrol both receipts for the same applicable source fingerprints before G-01–G-06
and packaging. A skipped case, an aggregate count or a different source is not
a replacement for the required evidence. Fork contributions do not export the
internal full-suite receipt. Physical HAOS acceptance remains separate.

For exact-frontend interactive review of two retained installation ZIPs:

```text
python -X utf8 -B tools/visual_review/fpa_ui_review.py --baseline previous.zip --candidate candidate.zip --revision Dev76 --workspace .ui-review --capture-only
python -X utf8 -B tools/visual_review/fpa_ui_review.py --revision Dev76 --workspace .ui-review --port 8768
```

Open the printed loopback URL. Primary/secondary screens, journeys, synthetic
provider states, contextual Help and per-journey marks are selectable. Screen and
Help filters are optional; use affected journeys for routine changes. Feedback,
Help and decisions export with the reviewed revision and local timestamp. Exact
package assets and visible simulation limits are mandatory. A synthetic map or
native-flow fixture does not establish physical Home Assistant acceptance.
Preserve existing review feedback; use a new workspace for independent testing.

Interactive review uses the shipped version-bound frontend. Existing screenshot,
Help, journey and scenario views remain available and explicitly synthetic. Native
HA dialog review uses the genuine matching Core 2026.12.0 and official frontend
20261125.4, provisioned as development dependencies only. It is a separate owned
synthetic HA installation, without operational credentials, provider access or
production runtime dependencies. An ordinary gallery fixture is not native proof.

Native sessions use an exact committed component snapshot and an explicit
published release or intended-version development candidate identity. They show
version, complete commit, generation date and status. Keep published b5 as the
verified default/reference and Dev76 historical. Preserve all captures and
feedback. Use fresh headless test profiles; never attach personal browser sessions.
The isolated backend denies external and undeclared local networking and access
to operational storage. Map tiles/search remain blocked; native selectors do not
establish geographical geocoding or physical Companion/HAOS acceptance.

### Genuine native review: platform and source checks

Native review is developer tooling, separate from the verified gallery/default.
Use `tools/visual_review/native_review.py prepare` with `--workspace` pointing to
an explicitly owned `FPA_UI_Review_Native` outside Git, `--source`, exact `--commit`
and `--status`. Candidates also require `--intended-version`; the manifest stays
unchanged. `serve <descriptor>` starts only its loopback synthetic Core. `register
--review-workspace <existing-workspace> <descriptor>` adds an explicit native
selection without changing the gallery/default. A published selection must match
the existing verified published gallery identity and source commit. Use only the
printed synthetic login and `SYNTHETIC-` credential values.

The maintained reviewer exposes `/native?revision=<exact-revision>`, validates
source hashes and live identity, and shows the actual Core service-bootstrap
preflight separately from backend health. Missing dependencies produce an explicit
blocked page; an HTTP listener or successful login does not establish working
native dialogs. Retain the existing FPA preview/gallery and historical feedback.

Current Windows limitation: genuine Core `get_services` validates supported
features by importing all base component classes, including Assist. Its official
`pymicro-vad==1.0.1` and `pyspeex-noise==1.0.2` dependencies have no compatible
Windows wheels and no documented Windows build route. No native compiler is
installed. Do not fabricate service responses, replace native controls, patch
Core or relax storage/network guards to clear this blocker. Local interactive
native journeys remain incomplete pending a separately agreed platform/build
approach; the native page accurately reports this. This is unrelated to the
published integration's HAOS operation.

Existing Linux Contribution CI provisions the official development-only pins
before offline execution and runs `test_native_ui.cjs` through the existing
Chromium/WebKit readiness lane. The stock Linux compiler builds the official
vendored C++ dependencies; no new workflow, local Linux infrastructure or production dependency
is introduced. Required Linux native failures fail Contribution verification.
The native CI configuration uses a fresh, bounded, nonroot-owned 0700 directory
under `/var/lib`, following the existing native verification placement. The
runner `/home` ancestry has a default ACL which FPA correctly rejects. Only the
new synthetic CI directory is created; existing ACLs/modes and all storage guards
remain unchanged. Browser profiles continue to use `FPA_UI_TEMP`.

Windows readiness reports native coverage as **BLOCKED**, separately from the
existing frontend journey results. `FPA_PYTHON` optionally selects the provisioned
interpreter; `FPA_FRONTEND_ASSETS` selects a verified development overlay only.

Build only after source/provenance, independent tests, applicable native lifecycle
and packaging authority pass G-01..G-06. The deterministic builder is
`python -X utf8 -B tools/fpa_dev73/package.py <new-output-directory>`; it fails
closed without source-bound acceptance. Contributors can propose/verify changes
without release authority. Official packaging and publication remain maintainer
operations. The shared library's own repository documents its independent tests.


## Authoritative source and checkpoints

Begin with verified main or an explicitly approved source pin, and use a focused
development branch. Record exact source, impact, dependencies, acceptance artifact
and test scope. Maintain the integration and library independently. The complete
library manifest, actual imports and notices must agree before packaging.
Never replace maintained library functionality from historical prototypes.

Before a private development push, review outgoing commits, rights, metadata and
fixtures; verify remote URL/ref, destination/privacy guard and expected remote
tip. Push an explicit refspec and verify the resulting SHA. Main promotion,
visibility, protection, tags, releases and external trials retain separate gates.
Keep private operational/recovery evidence outside outgoing commits.

## Development acceptance checklist

- Before every delivery, reconcile the original approved instructions and every
  subsequent amendment against the actual candidate, the delivery report and
  source-bound evidence. Account for each substantive acceptance criterion,
  artifact, decision and approval boundary; distinguish implemented, engineering
  verified, operationally verified and owner-accepted outcomes. Record omissions,
  failures, exclusions, dependencies, the reason where known, owner notification
  and remaining obligations in the authoritative register. Do not treat silence,
  related code or passing isolated tests as completion. Reuse existing evidence and
  apply proportionate effort without duplicating documentation or tests.
- Record every approved requirement's substantive definition, acceptance criteria,
  approval and phase, implementation status, source-bound verification and remaining
  obligations in the existing authoritative engineering register or its linked
  authoritative record. Update it when decisions or evidence change; an identifier
  alone is not a requirement or closure record. Preserve history and avoid duplicates.
- Apply the four-stage outcome-based acceptance standard below to every material
  requirement, improvement, defect correction and engineering initiative.
- FPA-STORAGE-02 is a mandatory b6 release acceptance gate: do not declare it
  complete or b6 release-ready until the owner accepts demonstrated operational
  retention, housekeeping and physical outcomes, as specified in the register.
- Record scope, exact source and affected-component verification before changes.
- Identify responsibility ownership, verify architectural conformance and library
  independence, and record approved exceptions before relevant PR review.
- Preserve contracts, tests, data integrity, accounting and user functionality.
- Exercise relevant lifecycle, concurrency, failure and recovery boundaries.
- Update authoritative docs, Help and changelog with implementation.
- Verify the consumed artifact itself, including rendered pictures and UTF-8.
- Run affected checks and retain source-bound results; do not claim skipped work.
- Check Marketplace layout, compatibility and dependency closure proportionately.
- Complete guarded checkpoints and [housekeeping](docs/development/HOUSEKEEPING.md).

## Permanent FPA Help standard — FPA-UI-HELP-01

Every panel and native HA Help surface must be readable, complete, relevant and accurate for its associated settings, controls, statuses, values, restrictions and actions. Use short spaced paragraphs, bullets for distinct choices, numbered steps for sequences, bold topic headings and plain English; consistent typography, colours and placement should explain what safeguards mean, why they apply, their effect and which applicable restriction takes precedence. Remove irrelevant or duplicated text. Each Help screen ends with a clearly identifiable clickable link to relevant public FPA user documentation, preferably its specific section, accessible without private-library permissions. Review Help and links whenever related behaviour or documentation changes. Verify phone, tablet and desktop, and document genuine native HA presentation limits. Links must be real and verified; the approved Overview and FPA-DOCS-01 sequencing governs final external documentation. Full criteria are in the engineering register's Dev6 owner instruction, section 8.

## Four-stage outcome-based acceptance

Owner approved 17 December 2026. Record the current stage, source-bound evidence
and outstanding obligations in the engineering register. Only stage 4 completes
an owner-approved requirement.

1. **Implemented:** approved requirements are satisfied in source, necessary
   production integration, invocation and activation paths exist, dependencies
   and approvals are identified, no approved requirement is silently omitted or
   deferred, and the work is traceable to its source revision. Code existence
   alone does not establish operational completion.
2. **Engineering verified:** proportionate risk-based functional and regression
   checks and representative end-to-end scenarios pass; applicable security,
   integrity, compliance and release gates are satisfied; warnings, failures,
   exclusions and limitations are resolved or explicitly accepted; evidence
   matches the candidate and relevant environment. Distinguish synthetic results
   from physical measurements. Automated tests do not establish deployment.
3. **Operationally verified:** the functionality is integrated, activated and
   accessible in the delivered product; required configuration, migration and
   activation are complete; representative real-world behaviour and applicable
   physical HAOS checks are demonstrated; remaining limitations and risks are
   identified. Do not call dormant or gated functionality operational. For work
   outside HAOS runtime, verify its actual operational environment. Operation alone
   does not prove the original improvement objective was achieved.
4. **Outcome accepted:** compare actual outcomes with the approved objective;
   measure quantitative improvements against suitable baselines where applicable;
   demonstrate qualitative improvements in representative user journeys or other
   appropriate evidence; identify material differences; resolve or obtain owner
   acceptance of remaining obligations, limitations and dependencies; record the
   evidence and owner approval in the engineering register.

Do not equate implementation with completion or automated success with operational
success; do not represent synthetic performance as physical measurement or infer
acceptance from missing owner follow-up. Proactively identify activation, migration,
configuration and approval dependencies; keep incomplete requirements open. Apply
proportionate verification and reuse valid evidence without unnecessary repetition
or administrative overhead. FPA-STORAGE-02 remains a mandatory b6 release gate
until the approved storage, retention and housekeeping outcomes are demonstrated on
physical HAOS and accepted by the owner.

## Mandatory verified UI Review: releases and development candidates

Owner decision, 30 December 2026: every distinct installable development build
must increment its development version. Following the previously delivered
`v0.2.0b6.dev6` candidates, Dev7 was assigned; do not reuse a version already
used for a distinct assembled build, even if that build was not delivered.
Match the manifest, visible interface,
package filename, delivery directory, UI Review and verification record; bind
each delivery to its exact source and ZIP SHA-256. Preserve historical ZIPs,
review revisions and references. Rollback guidance must account for changed
data formats, provider accounting, holds and storage changes after upgrade.

Identify reviews by FPA's public release version, for example `v0.2.0b5`.
Development candidates use `<intended-version>-candidate-<commit12>` and display
the intended release plus the complete exact source commit. Dev identifiers are
historical references only; retain their original captures, feedback and exports.
Every screen, Help and interactive preview must clearly show the FPA version,
full source commit, review generation date and status: Published release,
Development candidate or Historical reference. Distribution status is separate
from controlled rendering and explicit owner visual acceptance.

For a published release, retrieve its immutable GitHub source archive directly.
Verify repository identity, published/non-draft release, tag/commit, manifest
version, original archive SHA-256 and complete component contents against the
exact clean Git source. Retain the unmodified archive and a bound publication
record (`fpa.published-release-source.v1`), not a newly built installation ZIP.
Use `--published-source --candidate <source-archive> --publication-record <record>`
with `--revision <public-version> --source-worktree <exact-release-checkout>` and
`--expected-version`, `--expected-commit`, `--expected-package-sha256`.
This captures the release alone; it does not use an old Dev baseline. A comparison
may be selected separately. Use the existing provisioned Python/Playwright lane
for the metadata fixture and isolated, network-blocked synthetic browser profiles.

For a development comparison, retain `--baseline`/`--candidate` and additionally
provide `--review-status development_candidate --intended-version <version>`,
the exact captured `--expected-version` and full `--expected-commit`. Never label
an unverified candidate as published. Keep source-bound asset/fixture hashes.

Generate into staging and validate all selected captures before publication to
the existing shared review workspace. Activate with the same source/version/
commit/archive parameters plus `--activate`; published activation also requires
the bound publication record. Only a successfully verified activation changes
the default. Preserve the preceding default for recovery and leave historical
references/feedback intact on failure. Do not rebuild FPA to correct its reviewer.

The Startup launcher must resolve the maintained reviewer implementation from
the verified marker's `reviewer_path`, independently of the immutable reviewed
`source_path`. Historical markers retain their existing fallback. Neither the
launcher nor default may hardcode a Dev number or release version. When an
installable Dev/candidate is delivered, review its exact final artifact through
the same verification procedure; published releases use their published source.

Inspect served pictures and UTF-8 text for the selected revision, with matched
HA 14px root typography, viewport/scale, state, focus and theme. Keep real keyboard
focus defects visible. Fixture/native-map/theme limitations must be explicit.
Check source and asset hashes separately from physical visual acceptance.
`test_displayed_review.cjs` verifies served capture bytes and acceptance binding;
`test_parity.cjs` checks preview mounting only. Neither substitutes for requested
owner visual acceptance. A missing/mismatched revision or asset must fail closed.

Verify the listener is loopback-only, `/review-status.json` and the pinned URL
select the intended build, served captures match their manifest, and the previous
revision and feedback remain accessible. Include that verified URL in delivery.
Review exports exclusively create public-version/candidate-revision-specific
local-second filenames with _02/_03 collisions, retaining the original extension:
`FPA_UI_Review_<revision>[_Help|_Decisions]_YYYY-MM-DD_HH-MM-SS.ext`.
Keep legacy Dev export/import compatibility. Verify the default/pinned release,
historical selection, served image hashes and identity metadata on desktop and
phone; test wrong-source/hash/identity refusal and failed activation recovery.
Reviewer-only work needs focused reviewer checks, not a full FPA regression or
release. Never change machine/user execution policies or access personal browsers.

## Release acceptance

Follow [Marketplace release management](docs/development/MARKETPLACE_RELEASE.md).
G-01..G-06 require source/functional authority, complete manifest/import identity,
preserved requirements/tests, independent library and integration acceptance,
native/adversarial evidence and exact packaging approval. Build only after these
pass; failed evidence must stop before package/version side effects.
Windows is the local offline regression lane; authorised GitHub Actions supplies
native Linux/POSIX and real Core lifecycle evidence. Physical HAOS is separate.
No credential or live provider access is part of contributor verification.

At each close reconcile worktrees, dependencies, artifacts, checkpoint and recovery
coverage. Report local, committed, uploaded, verified, integrated, packaged,
released and physical states separately. Hold uncertain storage and consumers.


FPA-BETA-01 contribution verification targets Core 2026.12.0 through
requirements-dev.txt. The unchanged mandatory workflow discovers the combined
extrema regressions in tools/fpa_dev73. The minimum supported HA version and
immutable published b3 release are unchanged.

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
Source access requires repository permission while private. Ordinary tests use
synthetic inputs and reject external network access. No provider credentials,
owner workstation, private evidence or AI tool is required. Set FPA_UI_TEMP to a
fresh disposable directory; tests launch fresh headless profiles, never personal
browser profiles. FPA_PLAYWRIGHT optionally selects a provisioned package.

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

Interactive review uses the shipped version-bound frontend; the journey picker
and scenario controls supply development-only data, not replacement FPA markup.
Exercise dropdown selections and dependent screens through their real controls,
then navigation, confirmation/cancel, validation failures and recovery states.
Preserve screenshot/Help review and distinguish a synthetic API contract from a
genuine native HA dialog. Current fixtures emulate HA map/native responses; Python
flow tests alone do not establish native frontend/backend journeys. A future
native-dialog bridge needs a disposable real HA instance, matching official HA
frontend, synthetic users/data and fake transports with external traffic blocked.
That assessment is retained in the engineering record; its implementation remains
separately controlled. Reuse the existing browser/HA tooling, not a copied FPA UI.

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

## Mandatory verified UI Review: releases and development candidates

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

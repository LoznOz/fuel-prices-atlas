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
- Preserve contracts, tests, data integrity, accounting and user functionality.
- Exercise relevant lifecycle, concurrency, failure and recovery boundaries.
- Update authoritative docs, Help and changelog with implementation.
- Verify the consumed artifact itself, including rendered pictures and UTF-8.
- Run affected checks and retain source-bound results; do not claim skipped work.
- Check Marketplace layout, compatibility and dependency closure proportionately.
- Complete guarded checkpoints and [housekeeping](docs/development/HOUSEKEEPING.md).

## Mandatory installable Dev delivery: verified UI Review

Use the existing `tools/visual_review/fpa_ui_review.py` capture/activation procedure
with the exact final ZIP, preceding ZIP and retained workspace. Do not rebuild
runtime code to correct a reviewer. Preserve previous captures and owner feedback.
The latest verified delivery becomes the generic verified default, never a fixed
Dev number in a launcher. Activation requires `--candidate`, `--source-worktree`,
`--expected-version`, `--expected-commit` and `--expected-package-sha256`.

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
Review exports exclusively create revision-specific local-second filenames with
_02/_03 collisions. Preserve historical imports. Never change machine or user
execution policies or attach to personal browser sessions.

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


## Local owner acceptance overlays — standing standard, 4 December 2026

The default local delivery is a baseline-bound overlay of changed/new required
files. Include relative paths, exact baseline/source identity, dependencies,
manual removal list, original affected files or rollback steps, concise changes,
focused results and installation instructions. Verify that baseline plus overlay
reproduces the tested component; reuse applicable successful evidence. A transport
ZIP containing the overlay is not a complete installation/release package.
Full G-01..G-06 packaging receipts, complete-ZIP reviewer activation and unrelated
regression reruns are not prerequisites for this owner acceptance lane. The earlier
complete-package builder and UI Review requirements apply to complete installation/
release builds. Use a complete candidate only when the partial form is technically
unsuitable, explaining why. Release preparation, workflow/security changes, main,
provider calls and live HAOS retain separate authority. See AGENTS for the permanent
owner directives superseding earlier local-delivery requirements.

Settled provider permissions and recorded decisions are reused, never routinely
renewed. Technical verification preserves operating safeguards without reassessing
rights. Raise a provider decision only for genuinely new material evidence directly
contradicting it; correct recurring reapproval requirements permanently. BETA-01
includes approved WA daily and VIC delayed prices without new provider access,
dataset retention or mixing of historical measurement series.

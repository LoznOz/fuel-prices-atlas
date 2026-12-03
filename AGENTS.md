# Fuel Prices Atlas contributor instructions

Read [MAINTAINING](MAINTAINING.md), [CONTRIBUTING](CONTRIBUTING.md), the
[architecture](docs/development/ARCHITECTURE.md) and the
[engineering agreement](docs/decisions/FPA_ENGINEERING_WORKING_AGREEMENT_2026-11-03.md).
The project maintains the integration and shared Python library separately.
Shared changes originate in the library; consume a complete reviewed manifest.
Preserve domain, entity identities, storage compatibility, provider provenance,
accounting, compliance, privacy and geography-neutral connector metadata.

Record impact, affected components and verification scope before implementation.
Use synthetic offline fixtures; no live provider requests or production changes.
Exercise relevant cancellation, unload/reload, replacement, overlapping work,
atomic persistence, interruption/replay, deterministic failure and safe recovery.
Diagnostic failure must not unnecessarily interrupt core functionality. Preserve
the last completed stage and distinguish unknown outcomes from confirmed causes.
Check adjacent consumers of the same mechanism. Keep all existing test coverage.
Use focused tests during changes and affected-component regressions afterwards.
Expand checks for acquisition, expiry, credentials, accounting, identities,
migrations, startup/unload or broadly shared infrastructure. A final installable
package requires the full suite and applicable native lifecycle/source gates.
Do not repeat unrelated runtime suites for documentation-only work.

Maintain authoritative documentation and CHANGELOG alongside changes. Separate
implemented, proposal-only, verified and physically accepted states. Review the
actual acceptance artifact with a meaningful negative witness. Use explicit UTF-8
file operations and `python -X utf8 -B` on Windows. UI review uses exact package
assets, synthetic data and isolated browser profiles; no personal browser access.
Retain previous captures and feedback. Review exports use the actual revision,
local YYYY-MM-DD_HH-MM-SS and sequential collision suffixes, never overwrite.

G-01..G-06 source, independent library/integration verification, native evidence
and packaging-authority gates remain mandatory. Missing/skipped checks are not
passes. Correct confirmed defects within approved scope and record unresolved
findings in the [engineering register](docs/development/FPA_STARTUP_03_DEFERRED.md).
Material architecture/contracts, provider rights, credentials/security, protected
main, visibility, permissions, history changes, releases, external distribution
and production operations require the applicable maintainer/owner approval.
Dedicated private development commits/pushes follow the authorised scope and
destination/privacy guard; never infer release approval from a CI pass.

Register scratch before use and review housekeeping at every close. Preserve
unique evidence, credentials, journals and recovery records. Historical worktree,
environment and storage retirement is separate from routine scratch cleanup.
No unattended removal. Public software licensing grants no provider account or
fuel-data redistribution rights. FPA supports personal non-commercial use within
the user's own authorised Home Assistant installation.


## Permanent owner directives — 4 December 2026

### Settled provider decisions

Existing provider permissions, compliance assessments and recorded owner decisions
remain authoritative. Do not reopen, reassess, revalidate or seek approval again
during routine development. Eligible WA daily and VIC delayed prices are approved
for combined HA extrema and their normal HA measurement history within the bounded
WA decision. Preserve existing operating conditions, attribution, request limits,
retention boundaries and safeguards. Only genuinely new, material evidence directly
contradicting an existing approval justifies raising provider compliance again.
Technical tests verify software and safeguards, not renewed provider permission.
Reuse applicable successful evidence. Correct recurring procedural reapproval
requirements permanently. Outgoing privacy/source checks and new third-party
material checks do not reopen settled provider rights.

### Local owner acceptance deliveries

Unless explicitly requested otherwise, deliver changed and newly required files
only, ready for manual copying to the owner's existing installation. Preserve
relative paths; identify the compatible installed baseline and all dependencies.
List superseded files for manual removal, without deleting them. Provide original
affected files or concise rollback steps, a short change summary, focused results
and installation instructions. Verify baseline/overlay dependency closure and reuse
applicable successful evidence. A transport ZIP may contain this file overlay;
it is not a complete installation/release package. Full release-qualified
G-01..G-06 packaging receipts, complete-ZIP UI Review activation and unrelated
regression reruns are not prerequisites for this local acceptance lane. Review
changed frontend behaviour proportionately using applicable existing evidence.
If a partial delivery is technically unsuitable, explain why and prepare the
appropriate complete candidate. Full installation/release packaging retains its
existing gates; public release follows separate owner acceptance and approval.
This explicit directive supersedes conflicting earlier local delivery rules.
Security-policy/workflow approval, source integrity, Recorder history, provider
safeguards, live HAOS, protected main and release boundaries remain unchanged.

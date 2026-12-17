# Fuel Prices Atlas contributor instructions

Read [MAINTAINING](MAINTAINING.md), [CONTRIBUTING](CONTRIBUTING.md), the
[architecture](docs/development/ARCHITECTURE.md) and the
[engineering agreement](docs/decisions/FPA_ENGINEERING_WORKING_AGREEMENT_2026-11-03.md).
The project maintains the integration and shared Python library separately.
Shared changes originate in the library; consume a complete reviewed manifest.
Preserve domain, entity identities, storage compatibility, provider provenance,
accounting, compliance, privacy and geography-neutral connector metadata.

Record impact, affected components and verification scope before implementation.
Challenge the necessity of work before optimising it, reassess delivery
dependencies during execution, and verify the outcome the user consumes. Reuse
applicable evidence and validated fixtures; finish authorised work autonomously.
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


Begin each pull request description with a plain-English, user-facing paragraph
explaining the problem, resulting behaviour and benefit. Technical details and
verification evidence follow separately; see CONTRIBUTING.md.

Whenever an authorised task remains incomplete when control returns to the
owner, provide a concise Incomplete Execution Statement: original objective,
outstanding work, precise stopping condition and evidence, recovery attempted,
why delegated authority could not resolve it, preventability and the exact next
action. Classify the primary cause accurately, acknowledge uncertainty and record
the interruption and later-established cause in the existing engineering
register. Classify as mandatory owner approval; material decision outside
delegated authority; external dependency or service failure; usage, execution
or platform limitation; unresolved technical blocker after reasonable recovery;
avoidable planning, implementation or verification deficiency; failure to retain
or follow an instruction or SOP; or cause unknown. Ordinary correctable defects
are not blockers. Reassess recurring interruptions and continue all reasonable
authorised work before stopping.

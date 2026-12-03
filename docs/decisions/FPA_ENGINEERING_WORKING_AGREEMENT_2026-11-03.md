# FPA Engineering Working Agreement

Adopted 3 November 2026; consolidated amendments through 4 December 2026.
This is the current working standard. Prior wording and decision evidence remain
in private development history. Maintainer approval gates are unchanged.

## 1. Product and source authority

Preserve personal, non-commercial operation in the user's own authorised Home
Assistant installation. Keep integration and shared-library source authority
separate, with complete provenance, notices and independent acceptance. Preserve
the domain, identities, provider policies and accounting. Discuss material
architecture or contract changes before implementation. Correct confirmed defects
and behaviour-preserving improvements within approved scope without routine reapproval.

## 2. Evidence and provider protection

Distinguish facts, assumptions, restrictions, local safeguards and proposals.
Unknown rights cannot default to unrestricted use. A configured connection is not
authentication, acquisition authority or usable prices. Preserve original evidence
subject to retention rights; do not publish operational bodies or credentials.
Use provider metadata and common orchestration rather than geographic UI branches.
Never create extra provider calls from searches, Help or diagnostics.

## 3. Integrity, lifecycle and recovery

Test active reconfiguration, unload/reload/restart, cancellation, overlapping work,
owner replacement and late results. Protect shared state and in-use resources.
Test interruption between acquisition, validation, storage and publication; atomic
writes, crash consistency, corrupt/partial/newer data, replay and journal/cache/API
accounting consistency. Preserve eligible existing data. Separate transient network
failures from deterministic software, permission and validation failures; retry only
when the cause can resolve. Preserve charges, cooldowns and original journals.

## 4. Diagnostics and efficiency

Record the last completed stage and safe correlated evidence, known cause versus
unknown outcome, recovery decision and next action. Reporting failure must not
unnecessarily interrupt core functionality; essential privacy/integrity/compliance
guards remain fail closed. Independent startup evidence must work before panel
readiness and describe pending phases, safe worker/lock facts and commit/readback.
Cancellation does not prove a worker stopped; do not cancel atomic work to meet a
diagnostic timeout. Apply [startup/resource verification](../../tools/fpa_startup_03/README.md)
to affected changes, using realistic persisted states and concurrent startup.

## 5. Development and release discipline

### Dev58 verification checkpoints

Record impact categories, components and test scope before implementation. Run
focused checks during changes and affected regressions after related changes.
Preserve coverage. Expand verification for requests/safeguards, eligibility/expiry,
credentials/storage, accounting, HA identities, migrations, startup/unload and
broad shared infrastructure. Use synthetic offline fixtures; no live requests.
Before a final installable ZIP, run the full suite once and verify packaging,
startup and storage compatibility. After fixes rerun failed checks and affected
dependencies; repeat the full suite if the fix can affect other components.
Reuse unchanged source-bound evidence rather than unrelated successful-suite reruns.
G-01..G-06 independent source/native/packaging gates remain mandatory.

Define the actual consumed acceptance artifact before choosing checks. Inspect
served/displayed pictures and text with matched state, typography, viewport, scale
and environment, plus negative witnesses. Preview comparisons alone do not prove
displayed-review fidelity. Physical, native Core and automated synthetic acceptance
are distinct. Keep explicit owner visual acceptance where requested. Preserve
feedback and exact packages; exports never overwrite. Use UTF-8 explicitly.

## 6. User experience and Help

Use concise plain language, accurate freshness/provenance and visible mandatory
source notices. Delayed prices remain visibly delayed; do not imply confirmed
Live pump price & availability for historical/stale data. Use eligible local data
without search-triggered calls. Fixed Home, client-specific current/saved/temporary
origins, canonical fuel/radius and shared ranking coexist with manual GPS fallback.
Monitor entities retain fixed origins. Format at presentation boundaries using
effective HA locale/timezone and preserve raw timestamps/UTC calculations.

Review changed contextual Help separately from screen presentation, preserve
previous wording/decisions and record stable identifiers/digests. New workflows
need Help and affected journey coverage. Reviewer edits are proposals until source
implementation and verification. Do not hide genuine focus/selection defects.

## 7. Provider and identity assurance

Apply [provider validation](../requirements/PROVIDER_VALIDATION_AND_RECONCILIATION.md)
and [persistent identity](../development/FPA_IDENTITY_01_IMPLEMENTATION.md) across
existing and future connectors. Reuse mechanisms; justify/test exceptions. Prices,
fuel sets and availability are mutable, not identity equality gates. Preserve
native evidence, aliases and independent histories; ambiguous continuity needs
review. No universal geographic tolerance or feed-absence retirement is inferred.

## 8. Documentation and governance

Maintain authoritative user, provider, configuration, entity, support, architecture
and contributor docs and CHANGELOG with implementation. Keep current wording,
examples, permissions, assets and package consistent. Preserve meaningful version
history. Clearly label implemented, experimental, blocked and proposal-only work.
Record defects/risks in the existing [engineering register](../development/FPA_STARTUP_03_DEFERRED.md).
Do not hide failed/skipped checks. Main, visibility, remote policy changes, tags,
release/distribution, live access and production changes retain explicit gates.

## 9. Housekeeping and reporting

Review scratch/evidence at task close and worktrees/dependencies/artifacts/recovery
at cycle close. Use registration, classification, retained evidence, current-consumer
and Git-boundary checks plus matching dry-run digest for eligible scratch removal.
Hold historical/uncertain scope and active consumers; never schedule unattended
removal. Report useful outcomes, actual source/verification/distribution states,
remaining risks and specific decisions concisely. No redundant reports or backup
exercises without a demonstrated need. Maintainer amendments must be explicit,
dated and justified.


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

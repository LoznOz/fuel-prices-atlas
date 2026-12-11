# Marketplace release management

## v0.2.0b5 — accepted transport separation

The owner accepted all eleven FPA-ARCH-01 physical HAOS checks and authorised
protected PR #5 promotion and this beta pre-release on 6 December 2026. Preserve
the accepted b4-plus-three-file installation, apart from the four necessary
release version/cache stamps. Reuse the exact library provenance and independent
verification; mandatory final-head Contribution checks and protected merge remain.
Tagged-source distribution continues with no ZIP asset or separate library
publication. No configuration, entity or manual data migration is required from
b4/the accepted candidate. See [release notes](../releases/v0.2.0b5.md).
Earlier release/acceptance records below retain their historical scope.

## v0.2.0b4 — combined extrema

The combined-extrema correction passed automated verification and owner testing
on HAOS/Core 2026.12.0. Release metadata aligns the manifest, build record, frontend
and asset-cache version. The Core compatibility floor remains 2026.11.3.
See the [transition and update notes](../releases/v0.2.0b4.md).

Marketplace installs this release from its tagged source tree. A separate
installation ZIP is unnecessary for this layout; the historical checklist's ZIP
item applies only when distributing an installation archive. Preserve source
integrity, applicable verification, protected-main checks and release authority.
Reuse successful source-bound evidence for unchanged code. Existing provider
permissions and decisions remain authoritative; routine release verification
preserves safeguards without renewing those decisions.

Initial retained beta: **v0.2.0b3**, promoting accepted Dev76 with four version-stamp
changes and scoped documentation. Use the immutable GitHub pre-release source tree,
no ZIP asset or new Dev build. See [publication and native acceptance](PUBLICATION.md)
and [preserving upgrade](../user/INSTALLATION.md#upgrade-an-existing-installation).
Owner acceptance confirms commit-based installation over Dev76, restart, the beta
header and existing data, followed by manual named-pre-release selection through
**Install another version**. The FPA switch exists but is disabled by default.
Use **Include pre-releases** on the full repository page, or enable the exact switch
entity and turn it On. Beta discovery off explains the same-commit update offer.
Retain the current GitHub pre-release flag, immutable tag and runtime unchanged.
See the targeted source findings in PUBLICATION.md. Original main enforcement was
demonstrated before candidate merge. On 3 December 2026 the owner confirmed on
Core 2026.12.0 that v0.2.0b3 is installed/set up, pre-releases are included and
the misleading same-commit update is gone. MP-ACCEPTANCE-01 is closed within that
configuration/update-discovery scope, without broader compatibility or recovery
claims. No new release or channel change is needed for Chris.
The archive/library remain private; no provider or live HAOS action is implied.
The historical assessment below is limited to its recorded checkpoint; it does not establish public installation acceptance.


**FPA-GITHUB-02A — Marketplace preparation** applies throughout development.
It covers repository compliance, metadata, local verification, release
procedures, documentation, automated validation preparation and permanent
workflow integration. Use the [preparation assessment](MARKETPLACE_READINESS.md)
for the current evidence and compatibility floor.

**FPA-GITHUB-02B — External distribution acceptance** covers actual native
Marketplace installation, hosted validation acceptance, external provider-rights
clearance, approved external releases and eventual catalog submission. The FPA-PUBLICATION-01 owner approved the bounded initial beta execution; other
external distribution, catalogue and release actions retain their own approval gates.
Marketplace is the intended external distribution route. Atlas uses the source tree of
the release tag with one custom_components/fuel_prices_atlas directory.
Keep the root hacs.json at every release ref. No Marketplace ZIP asset or
persistent_directory is needed with this layout. The separate checksum-verified
manual-trial ZIP remains an independently built and labelled artifact.

## Release acceptance checklist

- [ ] Establish the approved source pin, channel, exact version, compatibility
  floor and intended audience. Record the required decisions against the
  [approval matrix](ARCHITECTURE.md#responsibility-and-approval-matrix).
- [ ] Verify the exact candidate against the current official requirements.
  Atlas's intended source layout is a single component in
  `custom_components/fuel_prices_atlas` with a valid integration manifest and
  root `hacs.json` at each installable ref. Retain legacy-named metadata and
  validation conventions only as required by current Marketplace specifications.
  At this review, those include the Marketplace's use of `hacs.json` and the
  catalog's `hacs/action` validator. Run current hassfest and applicable
  Marketplace/catalog checks through the approved validation route.
- [ ] Align the integration version, release metadata and exact tag. Confirm
  stable or opt-in pre-release selection and the Home Assistant compatibility
  floor. Review inventory, licence and notices, provider-specific intended-use
  rights and attribution, and privacy of outgoing source, release notes and
  artifacts. Keep runtime credentials, fuel payloads and restricted records
  out of distribution.
- [ ] Run offline affected regressions and the pre-final-package full suite
  required by the [engineering agreement](../decisions/FPA_ENGINEERING_WORKING_AGREEMENT_2026-11-03.md#5-development-and-release-discipline).
  Test packaging, startup and stored-state compatibility. Record install,
  configuration, update, restart, rollback and uninstall results on the
  supported Home Assistant matrix with disposable synthetic instances. Include
  identity, storage, and provider safeguard checks as applicable. A local
  file-install rehearsal establishes only local lifecycle evidence. Track
  native discovery, download, update, rollback and uninstall separately and
  complete them through an owner-approved publication and test path before
  declaring native end-to-end acceptance.
- [ ] For every installable Dev handover, execute the mandatory verified UI Review
  delivery procedure in MAINTAINING.md: exact delivered ZIP source, retained
  previous revision, new verified default, displayed build/source hash checks,
  loopback HTTP verification and pinned current revision URL. No separate routine
  approval is required; stale historical review alone is incomplete delivery.
- [ ] Prepare one final versioned installable ZIP with a verified SHA-256 for
  the authorised release procedure. Retain the source and package pins,
  manifest, results, release notes and rollback instructions. For the
  intended Marketplace source-tree layout, a GitHub release can serve its
  tagged source. Attach a ZIP only if the approved distribution procedure and
  current Marketplace configuration call for an asset. Keep the existing
  sealed NT2 source and checksum intact.
- [ ] Obtain owner approval for the exact integration into Atlas `main`.
  Obtain separate approval to start FPA-GITHUB-02B and for each applicable
  protected action before tagging, publishing, changing visibility, giving
  tester access or submitting to the catalog. Confirm the documented public
  repository, release, Issues, project metadata and validator prerequisites
  before an authorised catalog submission. Confirm provider activation and
  production HAOS authority separately where relevant.
- [ ] After approved execution, verify the resulting version, channel,
  audience and artifact checksum where applicable. Record release/check
  links and outstanding gates, retain rollback coverage, and complete
  [cycle housekeeping](HOUSEKEEPING.md#task-and-development-cycle-close).

## Release sequence

1. Record the approved source commit, target release channel, exact version,
   supported Core range and any compatibility or migration limitations.
   The first Marketplace candidate targets 2026.11.3. Test the minimum
   claimed version, a current approved version, and an upcoming beta when
   available. Published compatibility requires the matrix results. The
   historical NT2 sealed ZIP and checksum retain their original source pin.
2. For a new release, use the identical version string in the GitHub release
   tag, `manifest.json` version and `integration-build.json` release_version,
   including the `v` required by the Atlas push guard. Use `vX.Y.Z` for stable
   releases and `vX.Y.ZaN`, `vX.Y.ZbN` or `vX.Y.ZrcN` for opt-in pre-releases.
   Mark those releases as pre-releases on GitHub. Keep internal `.dev` and
   `+build` labels for development checkpoints. The official Marketplace
   guide requires exact manifest/tag parity and the Core loader accepts these
   forms via AwesomeVersion. Test the approved exact release on the native
   path in FPA-GITHUB-02B. The existing privacy guard and tag approval apply.
   Write user-facing release notes with upgrade actions and recovery limits
   first. Keep previous compatible releases available. [Marketplace version
   guidance](https://contributors.home-assistant.io/marketplace/guides/releases/#publish-github-releases)
   · [Manifest version reference](https://contributors.home-assistant.io/core/integrations/manifest/#custom-integrations-only)
3. Run the local gate from the checkout:

   `python -B tools/marketplace/verify_release.py --tag <version>`

   Add `--prerelease` for a pre-release. Run the local version regressions with
   `python -B -m pytest tools/marketplace/test_verify_release.py` in a provisioned
   Home Assistant test environment. For a metadata-only readiness check
   omit `--tag`. On an approved hosted branch, run the official hassfest and
   catalog validator and the offline regression suite. The prepared
   [workflow template](marketplace-validation.yml) stays outside GitHub's active
   workflow path pending the repository's established workflow approval. Its
   validator originates from HACS and is the official catalog check. It adds no
   integration dependency or user installation requirement.
4. Rehearse clean install, setup, operation, update, restart, rollback and
   uninstall with synthetic data in a disposable Home Assistant instance.
   Use `tools/marketplace/rehearse_lifecycle.py` for local Core file-replacement
   verification. Supply the baseline and candidate component directories with
   `--baseline` and `--candidate` and an existing test-only `--scratch-parent`.
   It requires a provisioned Core version and skips dependency installation.
   On Windows, use a disposable parent whose existing directory ancestry passes
   the production private-storage ACL checks. A rejection means that lane cannot
   verify startup. Retain the diagnostic and retry in a compatible test location.
   For a real Marketplace test, separately verify the approved public
   repository, GitHub release discovery, download, clean installation,
   update repair, rollback version selection and uninstall through the UI.
   Confirm provider activation, accounting integrity and entity identity
   continuity without issuing unnecessary calls.
5. Require owner authorisation before tags, releases, visibility changes or
   catalog submission. For the private trial, independently verify the exact
   ZIP checksum, provenance, approved participants, rights, individually
   authorised provider use and rollback. Keep provider secrets, diagnostics,
   backups, raw fuel responses and rights records in their controlled stores.
6. Record the exact release receipt, automated check links, archive digest
   where applicable, minimum Core results, fresh and retained-state test
   results, and each explicit open gate. Catalog submission requires public
   visibility, GitHub metadata and Issues, a full release, passing hassfest
   and catalog validator with no ignored checks, and an authorised owner or
   major contributor. Keep the existing GitHub publication and privacy guard.

## Future Core compatibility

Keep the domain, config-entry, entity and storage contracts stable. Keep
the released custom English translation under translations/en.json.
Core inclusion would require contributor review, the Bronze quality rules,
Core strings.json conventions, upstream brands placement, documentation and
provider rights. Preserve architecture decisions and obtain separate approval
for any restructuring or upstream proposal.

[Marketplace user guide](https://www.home-assistant.io/integrations/marketplace/) · [Official release guide](https://contributors.home-assistant.io/marketplace/guides/releases/) · [Official validation](https://contributors.home-assistant.io/marketplace/reference/validation/) · [Catalog criteria](https://contributors.home-assistant.io/marketplace/guides/catalog/) · [Core integration guidance](https://contributors.home-assistant.io/core/integrations/create/#does-it-belong-in-core)

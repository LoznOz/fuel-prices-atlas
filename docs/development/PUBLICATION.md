# Public distribution preparation

Owner-approved bounded publication, 3 December 2026. The official active integration
is `LoznOz/fuel-prices-atlas` (ID 1481403530), beginning at clean root
`68262c501dcfbd7d48187fadfa55370fe29bbd08`. The original integration repository
is the private/read-only historical archive; the separately maintained Python
library remains private. Existing provider decisions and notices are authoritative.

## Beta source and acceptance scope

The approved initial public pre-release is **v0.2.0b3**, based on accepted Dev76.
The manifest, current build release record and frontend/cache stamps match the tag.
All other component bytes are unchanged: no data migration, acquisition, credentials,
identity, history or accounting change. The beta uses its immutable GitHub release
source tree with one component and root `hacs.json`; no ZIP asset or new Dev build.
Core minimum remains 2026.11.3. Preserve historical build and contributor provenance.

Public visibility is followed immediately by the agreed main protection, then the
exact ongoing guard's visibility field changes to public. Demonstrate server controls
using bounded disposable probes before the protected metadata/docs PR merge/release.
Routine verified codex branches and PRs use standing authority; direct main pushes,
force/deletion, tags/releases, security exceptions and protected operations keep gates.

Publication/source verification reuses accepted Dev76 native/physical evidence within
its scope. The owner has accepted the observed commit-based Marketplace install/restart and
existing data presence. The current targeted findings below distinguish manual named-version selection,
beta discovery and default-disabled entity visibility. No broader state/device acceptance is inferred.
No personal-browser automation, production HAOS modification or provider request is
part of publication. See [installation/upgrade](../user/INSTALLATION.md).

## Approved GitHub main protection

Use a classic branch protection rule for exact `main`, immediately after the approved public visibility change. [GitHub documents public Free support](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-protected-branches/about-protected-branches).

| Setting | Proposed value |
| --- | --- |
| Require a pull request before merging | Enabled |
| Required approving reviews | 0 while there is one maintainer |
| Require code-owner approval / most recent push approval | Disabled while the owner is the sole maintainer |
| Require status checks | Enabled: exact `Contribution verification`, expected source GitHub Actions |
| Require branches up to date | Enabled (strict) |
| Require conversation resolution | Enabled |
| Do not allow bypassing the above settings / include administrators | Enabled |
| Allow force pushes / allow deletions | Disabled / disabled |
| Require signed commits / linear history / deployments / merge queue | Disabled; no unsupported extra gate |
| Restrict who can push / PR bypass lists | No bypass list; do not rely on organisation-only controls in this personal repository |
| Lock branch | Disabled; ordinary verified PR merges remain possible |

CODEOWNERS assigns review responsibility; it is not an independent approval guarantee.
The owner reviews external changes, especially workflows, tests, engineering gates,
credential/storage/accounting and provider code, then merges only after the exact
required result passes. Owner-authored PRs use a recorded self-review and passing
checks; no impossible second-person approval is required. Do not enable an admin
bypass to compensate. With a trusted second maintainer, revisit one required review
and code-owner approval. An administrator can still edit policy; branch protection
does not protect against a malicious repository administrator.

The approved contribution workflow uses `pull_request`, hosted ephemeral runners,
read-only permissions, pinned Actions, no persisted checkout credentials and no
secrets. Keep it unchanged. Treat fork code as untrusted: review/approve fork workflow
runs as applicable, never add secrets, private source, privileged caches, production
access or self-hosted runners. Never use `pull_request_target` to execute fork code.
Required result names can be imitated in a modified workflow from the same app:
manual review of workflow/test changes remains essential with this configuration.
Do not auto-merge unreviewed fork changes. Release approval remains separate.

## Demonstrate merge enforcement after approval

1. Confirm the approved current tree, safe history, visibility and exact main source.
   Configure only the approved rule and read it back through the protection API.
   Bind the check to the observed GitHub Actions app; do not select an unrelated
   similarly named check. Confirm admin enforcement, strictness, PR requirement and
   force/delete refusal. Check overlapping rules and repository write access.
2. Use an approved disposable branch/PR with a deliberate harmless check failure.
   Confirm its exact merge state is blocked for the owner without invoking merge.
   Then fix it and confirm the same required result succeeds and eligibility changes.
   Prior private positive/failure runs prove propagation, not remote merge enforcement.
3. Exercise direct-push/force/delete rejection on a separately approved disposable
   branch with the identical rule, never destructively probe main. Record server
   rejection and unchanged target refs. Dry-run client output alone is insufficient.
4. A separately approved harmless PR merge to main establishes the normal owner
   route; retain the rule snapshot, check IDs/results, merge receipt and source SHA.
   Do not remove the rule or use bypass to make a failing demonstration pass.

## Marketplace installation acceptance procedure

After the approved clean-source publication and applicable installation authority:

1. Confirm the exact public repository/default source and intended version before
   opening the README badge. Test its official `marketplace_repository` redirect
   and the manual **Settings → Marketplace → Add from link** GitHub-URL fallback.
   Use an isolated supported Core with no production credentials or personal data.
2. Connect GitHub through the user's own native consent process. Verify integration
   classification, version/commit discovery and the warning. Download and compare
   all component files with the approved source. Verify dependency resolution with
   no access to the private library and no pre-existing local dependency shortcuts.
3. Restart when prompted and add FPA natively. Exercise country/provider selection,
   shared NSW/ACT/TAS connection, credential-free WA and SA exclusion. Use synthetic
   offline provider fixtures and explicitly disabled acquisition; do not validate
   real credentials or call providers. Verify search, favourites, sensors and Help.
4. Persist synthetic entries, entity IDs, settings, history and charged accounting
   canaries. Restart/reload and verify exact identities/state and no extra dispatch.
   Upgrade from an approved preceding source, follow restart repair and compare
   these canaries again. Record actual native download and dependency results.
5. Disable updates, uninstall through Marketplace/native entry removal and restart.
   Verify the intended code/entries/entities are removed and retention behaviour is
   understood. Keep private backup/journals outside the component folder.
6. Rehearse compatible complete-code rollback with current journals preserved. A
   no-release trial may need a retained verified ZIP/source; it cannot claim
   released-version selection. The first beta has no earlier public release; do not use version selection as a generic downgrade.
   Never restore old accounting to obtain a successful rollback. Test fresh setup
   again, record limits and obtain separate live/physical/external-trial approvals.

Passing a file-replacement rehearsal or the accepted physical Dev76 checks does
not pass discovery, download, release selection, dependency provisioning, Marketplace
restart repairs or actual removal. Do not mark those checks complete in advance.

## Support and rights

Use [sanitised support](../user/DIAGNOSTICS_AND_SUPPORT.md) and the issue template.
No support service or response time is promised. The software MIT licence and
bundled notices do not grant provider access or fuel-data redistribution. Keep
credentials, raw responses, private correspondence, journals and recovery evidence
outside distribution. Synthetic demonstrations grant no live-use clearance.

Official references: [Marketplace user guide](https://www.home-assistant.io/integrations/marketplace/),
[integration layout](https://contributors.home-assistant.io/marketplace/guides/integrations/),
[metadata](https://contributors.home-assistant.io/marketplace/reference/hacs-json/),
[branch rule setup](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-protected-branches/managing-a-branch-protection-rule),
[workflow security](https://docs.github.com/en/actions/reference/security/secure-use).

## Core 2026.11.3 targeted Marketplace acceptance — 3 December 2026

Owner environment: Core 2026.11.3, Supervisor 2026.11.0, OS 18.4, frontend
20261028.8. Initial custom-link install offered 5da5e7a, matching the immutable
v0.2.0b3 commit; upgrade/restart/header/existing data and Up-to-date commit versions
passed. Owner subsequently selected the named pre-release via the repository menu's
**Install another version**. With discovery still off, Marketplace offered the same
5da5e7a commit as a misleading update from v0.2.0b3.

Read-only registry evidence proves `switch.fuel_prices_atlas_pre_release` exists,
unique_id 1481403530, disabled_by integration, hidden_by null, name null. The update
entity is enabled with the same repository ID. Creation failure is disproven; no
stable-release requirement suppresses switch creation. The exact reason a display
name search did not list it is not inferred from this metadata; use the exact-ID
supported link/enable controls documented in the installation guide.

Pinned Core commit `92da9f154079459b9e547126f9bd9fce726de16a` and frontend commit
`1ea5f1ab4f487eee3e4042099d3bc8806e0c68fa` were checked at blob identity. The release
refresh knows prereleases (`data.releases=True`) but no normal publication populates
`last_version`; beta opt-out therefore advertises main/last commit. Switch creation
is unconditional for installed repos and its default enabled state follows show_beta.
The manual release-list endpoint returns prereleases regardless of opt-in. The
frontend chooser lists them without filtering, while its full repository menu also
has **Include pre-releases**, which sets the same show_beta preference as switch On.

Sources: [release refresh](https://github.com/home-assistant/core/blob/92da9f154079459b9e547126f9bd9fce726de16a/homeassistant/components/marketplace/repositories/base.py#L1592-L1627),
[availability](https://github.com/home-assistant/core/blob/92da9f154079459b9e547126f9bd9fce726de16a/homeassistant/components/marketplace/repositories/base.py#L542-L556),
[switch setup/default](https://github.com/home-assistant/core/blob/92da9f154079459b9e547126f9bd9fce726de16a/homeassistant/components/marketplace/switch.py#L19-L58),
[manual releases endpoint](https://github.com/home-assistant/core/blob/92da9f154079459b9e547126f9bd9fce726de16a/homeassistant/components/marketplace/websocket/repository.py#L431-L484),
[chooser](https://github.com/home-assistant/frontend/blob/1ea5f1ab4f487eee3e4042099d3bc8806e0c68fa/src/panels/marketplace/dialogs/dialog-marketplace-install.ts#L618-L681),
[full-page opt-in menu](https://github.com/home-assistant/frontend/blob/1ea5f1ab4f487eee3e4042099d3bc8806e0c68fa/src/panels/marketplace/components/ha-marketplace-repository-overflow-menu.ts#L253-L286).

Recommendation: **retain the existing immutable GitHub pre-release unchanged**.
Use **Install another version → v0.2.0b3**, and **Include pre-releases** on the full
repository page for future beta discovery. Optional entity controls: exact-ID search,
Enabled/save, follow HA notice, then On. Enabling alone does not opt in. The earlier
normal-publication flag proposal is withdrawn; no release, tag, runtime or build
change is warranted. Source-method/scheduling reproduction passed 25 focused cases,
including the same-commit false update and its correction through beta opt-in.
**MP-ACCEPTANCE-01 closed within the verified scope — 3 December 2026.**
After upgrading to Core **2026.12.0**, the owner confirmed in the actual Marketplace
interface: FPA **v0.2.0b3 installed and set up**, **pre-releases included**, and the
misleading same-commit update notification eliminated. This accepts the beta
configuration/update-discovery journey; it does not establish broader Core/device,
fresh-install, uninstall, rollback, history/accounting or provider acceptance.
The exact-ID entity enable/delay flow remains optional source-backed troubleshooting,
not a separately observed owner UI acceptance. No release, runtime or live HAOS
change was made by Codex. Public README/installation now focus on the user journey;
technical source identities and original observations remain in this record.


## v0.2.0b4 - combined extrema, 4 December 2026

The combined-extrema correction passed automated verification and owner testing
on HAOS/Core 2026.12.0. This release uses matching version metadata and the tagged
source tree; b3 stays available. Repository visibility/protection, the shared
library and provider acquisition safeguards are unchanged. See the
[user-facing release notes](../releases/v0.2.0b4.md).


## v0.2.0b5 — FPA-ARCH-01 final acceptance, 6 December 2026

The owner accepted all eleven bounded physical checks and authorised protected
PR #5 promotion and this beta pre-release. It releases the exact accepted shared
QLD/VIC/WA transport with only release-version/cache metadata changes. The reviewed
library runtime remains fc37987; its independent native verification is complete.
The library remains private and bundled; no standalone library publication occurs.
Existing repository protections, provider controls and tagged-source Marketplace
layout remain. No configuration, entity or manual data migration is required from
b4/the accepted candidate. Broader acceptance and retained requirements stay open.
See [user-facing release notes](../releases/v0.2.0b5.md).

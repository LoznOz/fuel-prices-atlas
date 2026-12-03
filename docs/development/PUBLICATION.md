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
existing data presence. Named-release update tracking and the missing FPA
Pre-release entity require the targeted findings below before promising managed
beta updates. No broader state/device acceptance is inferred.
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
20261028.8. Custom-link install offered commit 5da5e7a, matching the immutable
v0.2.0b3 commit; upgrade over Dev76/restart/header/existing data and Up-to-date
commit versions passed. The FPA Pre-release entity is absent despite other disabled
Marketplace switches being visible. Do not attribute that absence to release
filtering without runtime evidence.

Pinned official Core commit: `92da9f154079459b9e547126f9bd9fce726de16a`.
Its release fetch includes prereleases and sets `data.releases=True`, but without a
normal publication leaves `last_version=None`; default beta opt-out filters the
eligible tag list and falls back to main/last commit. Switch setup separately
schedules every installed repository, with no release gate. Focused offline
execution of those unmodified extracted methods passed 22 cases; entity registry
persistence is not simulated or claimed diagnosed.

Sources: [release refresh](https://github.com/home-assistant/core/blob/92da9f154079459b9e547126f9bd9fce726de16a/homeassistant/components/marketplace/repositories/base.py#L1592-L1627),
[version fallback](https://github.com/home-assistant/core/blob/92da9f154079459b9e547126f9bd9fce726de16a/homeassistant/components/marketplace/repositories/base.py#L1888-L1909),
[switch setup/default](https://github.com/home-assistant/core/blob/92da9f154079459b9e547126f9bd9fce726de16a/homeassistant/components/marketplace/switch.py#L19-L58).

Recommendation, not executed: approve the existing beta release's normal-publication
flag while retaining its beta name/version, immutable tag and exact source. This
supplies a default version-based channel without depending on a switch. It is a
release-channel decision, not proof that a missing registry entry will be created.
No new release, retag, source rebuild, live HAOS or FPA runtime change is authorised
by this documentation correction. Hold main promotion of this docs PR while the
current installation follows main, to avoid an unapproved commit update.

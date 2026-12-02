# Public distribution preparation

Preparation checkpoint, 2 December 2026. The integration is private; publication,
main promotion, remote protection and external installation remain unapproved.
The separate shared library and private development resources remain private.
This guide is an acceptance procedure, not evidence that Marketplace installation
has passed. See [installation](../user/INSTALLATION.md) and [release management](MARKETPLACE_RELEASE.md).

## Distribution source and version

The proposed identity is `LoznOz/fuel-prices-atlas`. Use one integration directory,
`custom_components/fuel_prices_atlas`, and root `hacs.json`. The manifest and build
record both identify `0.2.0b3.dev76`; the complete reviewed library/client is bundled.
Home Assistant supplies aiohttp; the manifest separately requires tzdata 2026.5.
No private package or Git repository is needed at installation. The declared Core
floor is 2026.11.3; qualification does not automatically extend to future Core versions.

The [official release guide](https://contributors.home-assistant.io/marketplace/guides/releases/)
allows a repository without releases to install its default-branch commit, displayed
as a commit hash. Dev76 can therefore be an explicitly approved initial Add from
link trial without cosmetic renumbering or a new ZIP. Promote the verified source
before public visibility; the older current main must never be the trial download.
This path has weaker immutable-version/rollback discovery than published releases.
The `homeassistant` floor is only enforced for repositories with releases, so check
the trial Core version explicitly. Any source update changes the moving trial target.

A versioned release is a separate decision. The existing release gate accepts exact
`vX.Y.Z` or `vX.Y.ZaN/bN/rcN` parity across tag, manifest and build record, not `.dev`
versions. Do not bypass it or tag Dev76. A later approved beta release needs justified
version metadata changes, renewed source-bound acceptance and a published GitHub
release, with opt-in pre-release discovery. No ZIP asset is required by this source
layout. Keep prior compatible versions for rollback.

## Proposed GitHub Free protection

Use a classic branch protection rule for exact `main`, after public visibility and
explicit approval. [GitHub documents public Free support](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-protected-branches/about-protected-branches).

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

After disclosure/rights clearance and the applicable publication/test approvals:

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
   released-version selection. A release path must test **Install another version**.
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

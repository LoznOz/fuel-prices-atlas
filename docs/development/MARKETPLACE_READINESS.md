# FPA-GITHUB-02A Marketplace preparation assessment

Current 2 December preparation: see [distribution source, version and native acceptance](PUBLICATION.md).
The historical assessment below is limited to its recorded checkpoint; it does not establish public installation acceptance.


Verification date: 26 November 2026, Australia/Sydney. Baseline: private
LoznOz/fuel-prices-atlas, main at
3ad92eea009d4a66d361b4b6cb18cb9e3de7e47e. This branch is a readiness
checkpoint. The internal NT2 version is ineligible for the stable or
pre-release tag gate. FPA-GITHUB-02B covers native installation, hosted
validation acceptance, external provider-rights clearance, approved external
releases and eventual catalog submission. The owner must separately approve
external distribution activities. See the [release procedure](MARKETPLACE_RELEASE.md).

## Acceptance register

| ID | Status and evidence |
| --- | --- |
| MP-01 | Reviewed authoritative Atlas against the official references below. The source-based install layout fits the Marketplace. Public reachability and hosted validation remain open. |
| MP-02 | One component under custom_components/fuel_prices_atlas. Its folder and manifest domain match. The 2026.11.3 Core tree has no built-in collision. User installation must still check competing repositories on the same instance. |
| MP-03 | Root hacs.json declares name and the candidate minimum, 2026.11.3. Source-tag layout uses no ZIP-release or in-component persistence setting. Local metadata gate passed. |
| MP-04 | Catalog keys, config flow, local_services category, complete English runtime translation and brand names, sizes and hashes verified locally. The removed strings.json duplicated en.json byte for byte. A future release must match its exact tag and build metadata. |
| MP-05 | 2026.11.3 is the verified Core lane for the offline rehearsal. Earlier 2026.11 versions and future branches have not been qualified for this candidate. NT2's historical 2026.10.4 evidence applies to that checkpoint only. |
| MP-06 | Source-tag stable and opt-in pre-release procedures drafted, including exact version parity and GitHub release requirements. The prior sealed manual ZIP remains historical. The local verifier accepts the guard-compatible exact `v`-prefixed forms. Native distribution and tag approval remain part of FPA-GITHUB-02B. |
| MP-07 | Local gate passed. The 27 November follow-up covered 605 offline runtime tests and 14 loopback reviewer tests. Official catalog action and hassfest plus offline regression jobs are prepared in a review template. The current repository guard requires separate workflow approval. No hosted pass is claimed. |
| MP-08 | README has native Marketplace and config-flow links, plus official exclusion markers for the Marketplace renderer from Core 2026.12. The private branch's links cannot install FPA today. |
| MP-09 | First setup and source-specific rights, onboarding and safe acquisition checkpoints are documented. Synthetic Core setup exercised NSW access details and the Fuel Search owner flow. |
| MP-10 | Native update, restart repair, backup, version rollback and uninstall guidance prepared. Local Core file replacement exercised update, restart, rollback and removal. Native repairs, version selection, and full HA backup restoration require separate end-to-end evidence. |
| MP-11 | Two entry identities and settings, eight entity identities and one saved location matched across replacement/restart and rollback. Fresh candidate setup also passed. Acquisition remained disabled. This did not qualify future schema migrations or prove preservation of populated live-provider journals. |
| MP-12 | Selected-user private ZIP procedure prepared. Invitations, package distribution and live activation remain gated. Private GitHub access cannot be used as a native Marketplace trial path. |
| MP-13 | Reviewed credential and data boundaries and the recorded provider-specific obligations. No redistribution, provider access, live fuel collection or public-rights clearance was inferred. Review individual terms before external distribution. |
| MP-14 | Public catalog entry is blocked by private visibility, hosted validation and approved full release. Description, topics and Issues must be confirmed on the approved public target. No catalog submission prepared as a live change. |
| MP-15 | Domain, integration architecture, state layout and provider policies are preserved. Future Core inclusion still needs Bronze-rule work, official brands, translated strings conventions, documentation and maintainer review. |
| MP-16 | Marketplace requirements are linked from the engineering working agreement and the maintainer guide into the permanent release acceptance procedure. |

## Runtime and packaging evidence

The disposable Windows rehearsal booted official Core 2026.11.3 with the
production Atlas storage backend. It used seven independent, loopback-only
processes with a fresh configuration for the baseline and the candidate.
It exercised stock HA config entry and entity registries, three Atlas HTTP
routes, idle provider transport, a saved location, replacement by a
test-version candidate, restart, rollback and entry/file removal. The changed
version was isolated to scratch. Config-entry and saved-location payloads
were compared by digest, and entity IDs and unique IDs were compared exactly.
After removing the entries and component, a separate Core process loaded
without Atlas entries or entities. Tests also exercised a clean candidate
with the finished English translation only.

This local lane lacked the frontend package and some optional Core
dependencies. The Marketplace UI and user-facing restart repairs did not
run there. GitHub discovery and download are blocked by the repository's
private visibility. Real public distribution requires the approved public
target, an actual GitHub release and an isolated native Marketplace session.
No test classified as a local file-install rehearsal counts as Marketplace
end-to-end acceptance.

Use the [installation and lifecycle guide](../user/INSTALLATION.md) and the
[release acceptance procedure](MARKETPLACE_RELEASE.md) for the retained
verification and release sequence. Preserve the historical NT2 release pin
when reproducing that package.

## Validator compatibility

The previously provisioned local hassfest rejected the new categories key.
The official 2026.11.3 hassfest manifest source includes that key, and the
published category register assigns fuel prices to local_services. This
preparation retains the supported Marketplace metadata. It does not treat
the old validator or source inspection as the required current hosted pass.
[Core 2026.11.3 hassfest schema](https://github.com/home-assistant/core/blob/2026.11.3/script/hassfest/manifest.py)

## Rights and privacy review

The MIT software licence does not grant rights to provider data or an API
account. Existing third-party notices remain with the integration. Each user
needs their own authority and the provider-specific limits and notices apply.
Review the exact outbound source archive and any package before release.
Exclude private correspondence, credentials, raw responses, user history,
logs, backups and activation records. The private trial uses redacted results.
Maintain the existing review of source data, cache eligibility and prevention
of additional provider calls.

Public material reviewed on 26 November 2026 included the NSW API terms,
Queensland Treasury access guidance, WA departmental terms, NT Consumer
Affairs access page and SA scheme information. The Victoria AUP endpoint
returned HTTP 403. The repository's recorded terms assessment was used as a
reference for that source. NSW/ACT/TAS depend on the shared OneGov entitlement.
QLD and VIC remain subject to the individually approved access terms. WA RSS
has recorded personal-use and attribution conditions. NT access and
attribution do not imply successful physical acceptance. SA remains
unavailable under the recorded model. These observations do not replace
owner review of the actual access agreements or clear external distribution.

[Provider guidance](../user/PROVIDERS.md) · [NSW API terms](https://api.nsw.gov.au/Home/Terms) · [Queensland Treasury access](https://www.treasury.qld.gov.au/research-and-publications/fuel-price-data/) · [Victoria AUP](https://www.service.vic.gov.au/find-services/transport-and-driving/servo-saver/help-centre/servo-saver-public-api/terms-and-acceptable-use-policy) · [WA departmental terms](https://www.wa.gov.au/organisation/department-of-local-government-industry-regulation-and-safety/lgirs-terms-and-conditions-of-use) · [NT Consumer Affairs](https://consumeraffairs.nt.gov.au/myfuel-nt) · [SA scheme](https://www.sa.gov.au/topics/driving-and-transport/fuel-pricing/fuel-price-reporting)

## Local checkpoint and onward review

On 27 November 2026, the corrected checkpoint passed 605 offline regressions on
Core 2026.11.3, 14 loopback reviewer regressions, and 13 Windows housekeeping
tests. The initial lifecycle retry failed safely when Windows rejected the
scratch ancestry for private storage. The rehearsal uses a parent with an
existing compatible ACL, preserving the production storage checks.

The committed source layout was archived in memory. It passed ZIP integrity,
single-component layout and the Marketplace download and unpacked size limits.
The sealed NT2 ZIP SHA-256 still matches the original checkpoint.

The outbound privacy guard flagged hard-coded synthetic placeholders in
the offline NSW setup rehearsal. The fixture now generates disposable input
inside the isolated process and still exercises the same Config Flow step,
registry, stored-state and restart assertions. The unpublished preparation
commits were rebuilt to remove the placeholders from outgoing history.
The owner-authenticated checkpoint uses the existing guard and its full
history scan. The owner accepted FPA-GITHUB-02A on 27 November 2026. The Marketplace
readiness checkpoint `90394c3` is the direct parent of the consolidated
framework integrated at `2811a18`. FPA-GITHUB-02B remains separately controlled. Workflow activation, visibility, releases and catalog
submission remain subject to their respective approvals.

## Official sources checked on 26 November 2026

- Marketplace introduction and private access limitation. [Core 2026.11 release notes](https://www.home-assistant.io/blog/2026/11/04/release-202611/) · [Marketplace user documentation](https://www.home-assistant.io/integrations/marketplace/)
- One integration at its domain, categories, finished translations and local branding. [Custom integration publishing](https://contributors.home-assistant.io/marketplace/guides/integrations/) · [Integration categories](https://contributors.home-assistant.io/core/integrations/categories/) · [Brand assets](https://contributors.home-assistant.io/core/integrations/brands/)
- Per-release root metadata, source paths and README rendering. [hacs.json](https://contributors.home-assistant.io/marketplace/reference/hacs-json/) · [Repository structure](https://contributors.home-assistant.io/marketplace/reference/repository-structure/)
- Stable and opt-in pre-release selection, compatibility floors and version rollback. [Release guide](https://contributors.home-assistant.io/marketplace/guides/releases/)
- Installer checks, official hosted validators, publishing and catalog prerequisites. [Validation](https://contributors.home-assistant.io/marketplace/reference/validation/) · [Catalog guide](https://contributors.home-assistant.io/marketplace/guides/catalog/)

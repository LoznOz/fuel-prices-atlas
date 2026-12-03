# Install and maintain Fuel Prices Atlas

FPA's initial public beta is **v0.2.0b3**, based on accepted Dev76 functionality.
Use Home Assistant Core **2026.11.3 or later** and an administrator account.
The accepted native baseline is Core 2026.11.3; later Core/device combinations
remain beta compatibility observations. The shared Python library is bundled;
you need no private library repository or development tools.

## Marketplace installation

1. Back up your own Home Assistant instance before installation. Open
   **Settings → Marketplace → Add from link** and enter
   `https://github.com/LoznOz/fuel-prices-atlas`. Select **Add**, then **Integration**
   if asked. Default catalogue inclusion is unnecessary. The
   [FPA Marketplace link](https://my.home-assistant.io/redirect/marketplace_repository/?owner=LoznOz&repository=fuel-prices-atlas&category=integration)
   is a shortcut to the same repository.
2. Complete GitHub device consent yourself when prompted and read the Marketplace
   notice. This uses public GitHub information; it is not provider authentication.
3. On Core 2026.11.3 the current repository contains only the `v0.2.0b3`
   GitHub pre-release. With beta opt-in off, Marketplace offers commit **5da5e7a**
   from the default branch. This is the same source commit as the immutable beta
   tag. The owner installed this commit through Marketplace over Dev76, restarted
   and confirmed FPA v0.2.0b3 with existing data. For this initial beta verify that
   exact commit before **Install**; if a different commit is offered, stop and
   obtain its approval/identity rather than assume it is the released beta.
4. Follow the restart prompt. For a genuinely first FPA setup, select **Add
   integration** or use **Settings → Devices & services → Add integration → Fuel
   Prices Atlas**. Existing Dev76 users keep their entries and do not add FPA again.
   Confirm the header is **v0.2.0b3** with no frontend mismatch.

### Open the hidden Marketplace system integration

Marketplace is a system integration and may be hidden from the normal Integrations
listing. The owner-confirmed direct route is
[open Marketplace integration](https://my.home-assistant.io/redirect/integration?domain=marketplace).
This opens its devices/configuration in your own HA; the separate
[custom-repository install link](https://my.home-assistant.io/redirect/marketplace_repository/?owner=LoznOz&repository=fuel-prices-atlas&category=integration)
adds/opens FPA. They serve different purposes. Complete any My Home Assistant
instance selection yourself.

The owner has no FPA **Pre-release** entity, including disabled entities, while
other repositories' disabled Pre-release entities are visible. Searching for or
enabling a nonexistent entity is not an installation prerequisite. Do not remove,
re-add or reset FPA to make it appear. This observation is recorded separately
from the successful commit-based installation.

In the pinned Core 2026.11.3 implementation a Pre-release switch is scheduled for
**every installed repository**, disabled by default when beta opt-in is off. There
is no stable-release requirement in that switch setup. Its absence on this instance
therefore needs entity-registration/runtime evidence; the pre-release-only filter
must not be presented as its proven cause.

## Upgrade an existing Dev76 installation

This is a same-domain code upgrade with **no data migration**. Only four version
stamps differ in the component. Credentials, configuration entries, entity IDs,
favourites, monitors, saved prices, history and provider journals/accounting remain
in their existing HA/FPA storage outside the component folder. The domain stays
`fuel_prices_atlas` and storage/identity/credential/accounting code is unchanged.

1. Record current FPA/Core versions, existing source and entity counts, favourites,
   monitors and update/safety state. Make a **full HA backup**, including FPA storage
   and Recorder/history. Optionally export portable FPA settings as an extra aid;
   that export omits credentials and provider journals and cannot replace the full
   backup. Keep everything private. Retain the verified Dev76 ZIP.
2. Pause routine provider updates and record which schedules were previously
   authorised. Do not revalidate credentials, reset grants/budgets or acquire extra
   data to perform this code upgrade.
3. Keep every existing FPA integration/configuration entry. Do not remove entries,
   uninstall FPA, delete `.storage` files, clear Recorder/history, reset FPA or import
   old settings/backups over current state. Add the canonical repository in
   Marketplace and verify/install current commit **5da5e7a** as above. Marketplace
   replaces component code; retain existing configuration and stored state. If it
   reports a conflicting repository/domain or asks to delete an existing setup,
   stop and report the exact prompt.
4. Restart when prompted and reload the FPA page to obtain the new cached frontend.
   **Do not add FPA again**. Confirm the existing sidebar/entries and version, original
   entity IDs, favourites, monitors, saved prices/history and provider activity/safety
   records remain present. Check Diagnostics & support for unexpected errors.
5. Restore only the previously authorised update schedules after those checks;
   keep previously disabled sources off. Credentials should already be present:
   re-entry or validation is not part of the upgrade. If data or accounting appears
   missing, leave acquisition off and contact the maintainer before any recovery.

## First setup

1. Open **Settings → Devices & services → Add integration → Fuel Prices Atlas**.
   Choose the country whose fuel prices you want, then the relevant registered provider. For a source that requires access,
   connect it using your individual authorised account. Follow
   [source-specific requirements](PROVIDERS.md) before entering details.
2. Save your connection and configure Fuel Search with your default fuel and
   radius. Open the **Fuel Prices Atlas** sidebar. Use
   **Settings → Manage sources → Manage updates → Connection & source use**
   to review provider access and confirmations.
3. Leave **Routine updates** off until you have confirmed provider rights,
   limits and the request plan. Saving a credential, validating access and
   enabling acquisition are separate actions. Validation can make a provider
   request. Start with [configuration](CONFIGURATION.md) and the
   [provider controls](PROVIDERS.md).
4. Once eligible prices are available, open **Find fuel**, choose a fuel and
   radius, and search using Home or another location. Optionally save a station
   and fuel as a Favourite to create a price sensor. [Find fuel](FIND_FUEL.md)

## Updates and recovery

The observed installation tracks **commits**, not a named release: both installed
and latest are `5da5e7a`, so **Up-to-date** is correct. FPA's own header reads its
manifest and still displays `v0.2.0b3`; the two displays describe different things.

A pre-release-only repository has no default normal release when beta opt-in is
off. Marketplace falls back to the default branch. Future main commits, including
documentation-only commits, can therefore become offered updates without a new
FPA release. The immutable tag does not pin a default-branch installation. Do not
assume the next offered commit has received release approval.

The recommended managed beta channel is a normal GitHub publication flag with an
explicit beta version/title, so Marketplace can follow approved immutable tags
without relying on the missing switch. That channel change requires owner approval;
it has **not** been made. Software maturity remains beta. Existing commit/branch
installations may need a one-time explicit selection of the approved version after
that decision; verify installed/latest version tracking, and keep all FPA data.
No automatic conversion from a selected `main` branch is promised.

Until then, keep the current verified installation and consult the maintainer before
an offered commit update. With a GitHub connection, Add-from-link refresh can take
up to 48 hours. Provider calls cannot diagnose Marketplace discovery. Read approved
update notes, back up and restart as required.

There is no earlier public FPA release for this first beta. **Install another
version** is not a general recovery procedure. Stop routine updates and agree a
compatible code/system recovery plan with the maintainer. Preserve current provider
journals, grants and immutable API accounting: restoring an older complete backup
can rewind them. A code-only return to the retained Dev76 component must preserve
current HA/FPA storage and requires the compatible recovery procedure. Never reset
accounting or restore old journals simply to make a recovery appear successful.

## First-time beta acceptance and reporting

Confirm exact version, setup/sidebar navigation, fuel/radius and manual-location
fallback, then favourites/settings persistence across a restart. Empty searches
without eligible saved data are expected. Use your own permitted provider access;
validation can make requests, and software installation grants no provider rights.
Victoria data is delayed; it does not confirm live pump availability. SA is excluded.

Report through [GitHub Issues](https://github.com/LoznOz/fuel-prices-atlas/issues)
using the bug template. Include FPA/Core versions, install type, browser/device,
steps, expected/actual behaviour and impact. Review support summaries and pictures.
Do not post credentials/tokens, exact locations, account/station identifiers, raw
provider data, journals or backups. No extra provider calls are needed for a report.

## Remove FPA

Use removal only when you intend to remove FPA and its setup. Pause acquisition,
retain your private backup/settings/journals, remove the FPA entries in
**Devices & services**, then use Marketplace **Uninstall** and restart when asked.
**Delete and uninstall** also removes setup/devices/entities. This removal path is
not part of the Dev76 upgrade.

## Controlled owner ZIP recovery

Retain each authorised ZIP and checksum. With HA stopped, a maintainer-approved
compatible code recovery replaces only the complete component directory, preserving
entries, registries, settings, Recorder/history and current provider journals outside
it. Restart and verify state before acquisition. Never supply backups or credentials
with a public report. Codex does not modify the owner's live HAOS for publication.

[Official Marketplace guidance](https://www.home-assistant.io/integrations/marketplace/)

Owner acceptance now establishes native custom-repository addition, commit-based
installation over Dev76, restart, displayed beta version, existing data presence and
an Up-to-date update entity. It does not establish named-release tracking, creation
of the missing FPA switch, or every separate history/accounting/device check.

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
3. On FPA's Marketplace device page under **Settings → Devices & services →
   Marketplace**, enable its disabled **Pre-release** entity, then turn the switch
   on. Return to the repository page and confirm **v0.2.0b3** before selecting
   **Install**. If the beta control or exact version is not offered by your Core UI,
   stop and report the screen; do not silently install a moving branch commit.
4. Follow any restart repair under **Settings → System → Repairs**. For a first
   setup, select **Add integration** when offered, or open
   **Settings → Devices & services → Add integration → Fuel Prices Atlas**.
   The [setup link](https://my.home-assistant.io/redirect/config_flow_start/?domain=fuel_prices_atlas)
   also opens this flow. Confirm the FPA header shows the beta without a frontend
   version mismatch warning.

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
   Marketplace, opt in to pre-releases and install **v0.2.0b3** as above. Marketplace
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

Keep the Pre-release switch on to receive subsequent separately approved beta
updates through **Settings → Updates**. Read notes, back up and follow restart
instructions. Add-from-link update discovery uses the GitHub connection and can
take up to 48 hours; do not repeatedly call a provider to investigate it.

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

These instructions describe the approved route. Actual native owner Marketplace
discovery/download/installation acceptance is recorded separately; publication and
source equivalence alone do not establish a successful physical upgrade.

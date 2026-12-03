# Install and maintain Fuel Prices Atlas

FPA's initial public beta is **v0.2.0b3**, based on accepted Dev76 functionality.
Use Home Assistant Core **2026.11.3 or later** and an administrator account.
The accepted native baseline is Core 2026.11.3; later Core/device combinations
remain beta compatibility observations. The shared Python library is bundled;
you need no private library repository or development tools.

## Marketplace installation

1. Back up your own HA instance. Open the
   [FPA custom-repository link](https://my.home-assistant.io/redirect/marketplace_repository/?owner=LoznOz&repository=fuel-prices-atlas&category=integration).
   Alternatively use **Settings → Marketplace → Add from link** with
   `https://github.com/LoznOz/fuel-prices-atlas`, then **Add** and **Integration**
   if asked. FPA need not appear in catalogue search; after addition/installation
   it appears in Marketplace's normal Installed listing. Complete your own GitHub
   device consent and read the Marketplace notice.
2. Open FPA's **full repository details page**. In its three-dot menu choose
   **Include pre-releases** and confirm. **Exclude pre-releases** means opt-in is
   already on. The Installed-list card menu may lack this control; use the full
   details page. This is the supported beta setting and does not require locating
   a disabled entity first.
3. Use the repository's three-dot menu → **Install another version** →
   **v0.2.0b3**, then confirm installation/update. The owner verified this route
   offers the published pre-release even while its switch entity is disabled.
   The exact frontend also exposes this version chooser before first installation.
4. Follow the restart prompt and reload FPA. A first FPA setup uses **Settings →
   Devices & services → Add integration → Fuel Prices Atlas**. Existing Dev76
   users keep their entries and do not add FPA again. Confirm the FPA header is
   **v0.2.0b3** with no frontend mismatch, and Marketplace installed/latest are the
   named beta after opt-in, with Up-to-date.

The initial owner installation offered commit **5da5e7a** while beta opt-in was
off. It is exactly the immutable v0.2.0b3 commit: install over Dev76, restart and
existing data passed. The owner then used **Install another version** to adopt
the named beta. Do not install 5da5e7a again as an apparent update from v0.2.0b3;
see update-mode correction below. No release/tag or FPA runtime change is needed.

### Hidden Marketplace system integration and optional switch entity

Marketplace is a system integration and can be hidden from the normal Integrations
listing. The owner-confirmed route is
[open Marketplace integration](https://my.home-assistant.io/redirect/integration?domain=marketplace).
This opens its devices/configuration in your own HA; it is distinct from the
custom-repository install link above.

The owner verified both FPA registry entries under repository ID 1481403530:
`update.fuel_prices_atlas` is enabled, and
`switch.fuel_prices_atlas_pre_release` **exists** with `disabled_by: integration`
and `hidden_by: null`. It was created correctly, disabled by default. Not finding
it with a display-name search for Pre-release did not establish creation failure.

To expose this specific control through supported HA UI:

1. [Open the disabled FPA beta entity](https://my.home-assistant.io/redirect/entities/?search=switch.fuel_prices_atlas_pre_release&status=disabled&domain=marketplace),
   or open **Settings → Devices & services → Entities**, clear retained filters,
   include disabled entries and search exact ID `switch.fuel_prices_atlas_pre_release`.
   The direct link replaces search/filters and selects the disabled entity by ID.
2. Open the row, set **Enabled**, save, and follow HA's exact wait/restart notice.
   The entry disappearing from a disabled-only result after enabling is expected.
3. Turn the now-enabled switch **On**. **Enabling** a registry entity and **turning
   it on** are separate operations. Only the latter enables beta discovery.
   Alternatively use **Include pre-releases** on FPA's repository details page;
   that sets the same Marketplace beta preference without enabling the entity.

Do not delete/recreate entries, alter registry/storage files or repeatedly validate
provider credentials to resolve this presentation/update-mode issue. Codex has not
changed live HAOS. The exact-ID enabling route is source-backed; owner confirmation
of its displayed enable/delay flow is recorded separately from registry existence.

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
   Marketplace, opt into pre-releases and select **v0.2.0b3** using the version chooser
   above. Its source commit is **5da5e7a**. Marketplace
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

Keep **Include pre-releases** on (or the enabled FPA Pre-release switch On) for
future separately approved beta updates. Merely selecting/installing a pre-release
manually does not turn beta discovery on. The supported version chooser lists
pre-releases independently of that discovery setting.

With discovery off, a pre-release-only repository has no eligible normal default
version, so Marketplace falls back to main/last commit. Thus an installed
**v0.2.0b3** can incorrectly be offered **5da5e7a** as an update even though the
source is identical. Enabling beta discovery aligns available/installed versions
on the named beta and removes that source-mode mismatch; source reproduction
confirms this, with owner UI confirmation recorded separately. Do not install the
commit as a newer beta or change the GitHub release flag to work around it.

After opting in, confirm installed/latest are **v0.2.0b3** and Up-to-date. Later
approved pre-releases are offered through **Settings → Updates**; read notes,
back up and restart as required. With beta discovery on, routine main/docs commits
are not newer beta releases. If you deliberately follow main instead, new main
commits can be offered without a new release. Link-based refresh uses your GitHub
connection and can take up to 48 hours; provider requests cannot diagnose it.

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

Owner acceptance establishes native custom-repository addition, initial commit-based
installation over Dev76/restart/version/data presence, followed by successful named
pre-release selection. Registry evidence proves the default-disabled switch exists.
The same-commit update offer while discovery is off is reproduced from source.
Final owner opt-in/update-label confirmation and separate history/accounting/device
checks remain within their own acceptance scope.

# Install and maintain Fuel Prices Atlas

Home Assistant Marketplace is the FPA distribution target. Its built-in
Marketplace starts with Core 2026.11. This repository is currently private.
Marketplace cannot read private GitHub repositories, even after connecting
GitHub. The native steps below apply once the intended source is available through an
approved public repository. Controlled owner installations currently use the verified ZIP procedure below.
External trials are not currently authorised. The Python library and its maintained
client are bundled within the integration; no private library access is needed.
The supported distribution baseline is Core **2026.11.3**. Earlier Windows test
environments do not establish support for installation on earlier Core versions.

## Marketplace installation

Use the Core version listed with the release. Take a full Home Assistant backup
before installing into an existing system. Open **Settings → Marketplace**.
Use **Add from link**, enter `https://github.com/LoznOz/fuel-prices-atlas`,
and select **Integration** if prompted. This does not require default catalogue
inclusion. Alternatively open the [Fuel Prices Atlas Marketplace page](https://my.home-assistant.io/redirect/marketplace_repository/?owner=LoznOz&repository=fuel-prices-atlas&category=integration).
Connect GitHub when prompted. Open the FPA page, read the Marketplace notice and select
**Install**. Select **Add integration** when offered, or use the
[Fuel Prices Atlas setup link](https://my.home-assistant.io/redirect/config_flow_start/?domain=fuel_prices_atlas).
If an update or installation repair asks for a restart, follow it.

A separately approved initial trial may use the default branch without a GitHub
release. Marketplace then shows a commit hash; verify both that hash and the FPA
displayed version against the trial notes. Check Core 2026.11.3 or later manually:
the Marketplace metadata minimum is only enforced for repositories with releases.
Keep the supplied prior verified ZIP for rollback; release-version selection is
unavailable until releases exist. This prepared route is not yet installation acceptance.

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

## Update, restart and rollback

1. Export [portable FPA settings](SETTINGS_BACKUP.md) and make a full Home
   Assistant backup. Keep the prior version and availability records. The
   portable export omits credentials and provider journals. Keep backups
   private.
2. In **Settings → Updates**, open the FPA update and read its notes before
   installing. Restart using the Marketplace repair in **Settings → System →
   Repairs**. Released versions may be selected from the repository menu.
   Stable releases are the default. Pre-release participation requires enabling
   the repository's Pre-release entity and switch in **Devices & services →
   Marketplace**.
3. Check the FPA entry, sidebar, saved locations, favourites and original
   entity IDs after restart. Inspect the provider activity and authority state
   before re-enabling acquisition. A Marketplace update replaces the component
   folder. FPA settings, registries and accounting data are stored outside it.
4. To roll back, stop routine acquisition, select the preceding compatible
   release using **Install another version**, restart, and check the same
   state again. Keep current provider journals and API accounting. Reusing an
   older full backup can rewind identity or accounting state. If code rollback
   does not recover service or a release has an incompatible migration, stop
   acquisition and follow the release recovery plan before restoring any old
   state.

## Remove FPA

Turn off routine acquisition. Make a backup and settings export if you want to
retain the installation. Remove the FPA entries in **Devices & services**,
then select **Uninstall** from the Marketplace repository menu. Home Assistant
may offer **Delete and uninstall**, which also removes the setup and its
devices and entities. Restart when prompted. For a manually installed trial,
remove only the component folder after removing the entries and stopping
Home Assistant, then restart. Keep backup and journal records separately.

## Controlled owner ZIP installation

When the maintainer supplies an individually authorised versioned ZIP,
the SHA-256, Core version and release notes, verify its checksum. Back up the
test instance. With Home Assistant stopped, place the complete verified
fuel_prices_atlas component under the configuration's custom_components
directory. For a same-domain update, replace the entire component directory
and retain the existing entries, registries, settings and journals. Restart
and follow first setup or post-update checks above. Keep the preceding ZIP
for rollback. Install on an isolated instance first, and report redacted
results covering the installation type, Core version, restart and prior state.
Never send provider credentials, raw provider responses or private backups
with feedback. Access and live provider activation remain separately gated.

[Official Marketplace guidance](https://www.home-assistant.io/integrations/marketplace/)

## Confirm the installation

Check the displayed FPA version against the supplied release notes. Follow
**Settings → Manage sources → API credentials & provider setup** to add or manage
a connection. FuelCheck needs one connection for NSW, ACT and Tasmania; do not add
an independent Tasmania connection. FuelWatch requires no credentials. Follow
[provider onboarding](PROVIDERS.md) for the personal credentials and conditions
of other providers. No provider activation is implied by installing the software.

After authorised acquisition, confirm the chosen source shows usable saved
prices and search a supported location with a matching fuel and radius. A saved
connection alone does not prove usable prices. Check Diagnostics & support when
prices are unavailable; follow the action shown rather than repeatedly requesting
data. Preserve journals and accounting when troubleshooting or rolling back.

The [official Marketplace guide](https://www.home-assistant.io/integrations/marketplace/)
explains GitHub connection, Add from link, version selection, restart repairs,
updates and removal. Its GitHub connection reads public repositories only.
Prepared instructions have been checked against official documentation; actual
Marketplace installation acceptance remains outstanding while FPA is private.

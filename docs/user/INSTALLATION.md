# Install and update Fuel Prices Atlas

Fuel Prices Atlas (FPA) is a test release for **Home Assistant Core 2026.11.3 or
later**. The tester prerelease is **v0.2.0b7** (Dev9 tester). The integration includes its
Python library: you do not need private repository access or a separate library
installation. You need any provider access applicable to the sources you choose.

## Install from Marketplace

1. Make a full Home Assistant backup. Open the [FPA Marketplace link](https://my.home-assistant.io/redirect/marketplace_repository/?owner=LoznOz&repository=fuel-prices-atlas&category=integration)
   and add the repository. Complete your own GitHub consent if prompted. You can
   instead use **Settings → Marketplace → Add from link**, enter
   `https://github.com/LoznOz/fuel-prices-atlas` and select **Integration**.
2. Open FPA's full repository details page. Choose **⋮ → Include pre-releases**.
   If the menu says **Exclude pre-releases**, they are already included.
3. Choose **⋮ → Install another version → v0.2.0b7**, install and restart
   when prompted. Keep pre-releases included to receive test updates.
4. For a new installation, open **Settings → Devices & services → Add
   integration → Fuel Prices Atlas**, choose your coverage and follow setup.
   For an update, retain your existing FPA entries; do not add them again.
5. Open FPA and check that the displayed version is **v0.2.0b7**. If it
   does not match, or Home Assistant reports a frontend mismatch, refresh the
   page and follow the restart prompt before continuing.

## First setup

Choose Australia and the supported states or territories you need. NSW, ACT
and Tasmania use one shared FuelCheck connection; FuelWatch requires no
credentials. Follow the provider instructions and set your fuel and search
preferences. South Australia is not currently available. See [provider access
and limitations](PROVIDERS.md).

New provider connections start with routine updates **off**. Review your
provider's access conditions, account limits, any existing request history and
holds before explicitly enabling updates for that connection under **Settings →
Manage sources → Update management**. Saving credentials is not validation and
does not itself enable updates or establish that prices are available. An
acquisition or recovery action may make provider requests. Searching available
saved prices does not.

## Upgrade an existing installation

1. Back up Home Assistant, including FPA storage and Recorder/history. Record
   your provider update states, any holds, locations, favourites, monitors and
   representative entities. A [portable settings export](SETTINGS_BACKUP.md)
   is optional; it does not include credentials or request accounting and is
   not a substitute for a full backup.
2. Pause routine updates for each provider and confirm the saved OFF state. If
   work is in progress or its outcome is unclear, review it before proceeding.
   Local housekeeping is separate and may continue while updates are off.
3. Install the current tester version through the Marketplace steps above and
   restart when prompted. Keep your entries and data; do not uninstall, clear
   storage or add the integration again. Stop if you are asked to remove an
   existing setup or resolve an unexpected repository conflict.
4. Check the version, entries, entities, favourites, monitors, saved prices and
   **Settings → Diagnostics & support**. Review provider activity and holds.
   Only re-enable previously authorised updates when your provider conditions,
   accounting and holds permit them.

## Updates and recovery

Keep **Include pre-releases** selected to receive eligible test updates. A
custom repository may not display a new release immediately. If the named
version is missing, first check the full repository's pre-release setting and
your GitHub connection; do not validate provider credentials to diagnose
Marketplace discovery. The optional **Pre-release** entity may be disabled by
default. If you use it, enable the entity and turn it On.

If an update does not work, pause provider updates and preserve your current
data, journals and holds. Keep a fresh full backup and ask for help before
restoring an older one: it may omit requests charged since that backup. A code
rollback must be compatible with the current stored data and does not reset
provider allowances. Do not delete FPA entries or storage as a troubleshooting
step. See [diagnostics and support](DIAGNOSTICS_AND_SUPPORT.md).

## First-time beta checklist and reporting

Check search and manual-location fallback, favourites, settings after restart,
and the source state. Results depend on eligible saved data and do not confirm
live pump price or availability. The beta has automated and synthetic tests;
real-world performance, storage savings and every device journey remain under
evaluation.

Use [GitHub Issues](https://github.com/LoznOz/fuel-prices-atlas/issues) to
report a problem. Include the FPA and Home Assistant versions, device, steps and
what happened. Review sanitised diagnostics before attaching them. Never post
credentials, provider responses, private locations, journals or backups.

## Remove FPA

Removal is not an upgrade or recovery step. If you intend to stop using FPA,
pause provider updates and retain a private backup before removing the FPA
entries in **Devices & services** and uninstalling through Marketplace.
Review the effects on entities, dashboards, automations and Recorder history
before confirming any deletion.

# Install and maintain Fuel Prices Atlas

Use Home Assistant Core **2026.11.3 or later** and an administrator account.
The current public beta is **v0.2.0b5**. The Python library is bundled; no separate
library installation or development tools are needed.

## Marketplace installation

**[Add Fuel Prices Atlas to Marketplace](https://my.home-assistant.io/redirect/marketplace_repository/?owner=LoznOz&repository=fuel-prices-atlas&category=integration)**

1. Back up your Home Assistant instance, open the link above and add FPA. Complete
   your own GitHub consent if prompted and read the Marketplace notice.
   Alternatively open **Settings → Marketplace → Add from link**, enter
   `https://github.com/LoznOz/fuel-prices-atlas`, then choose **Add** and
   **Integration** if asked. FPA does not need to appear in catalogue search.
2. Open FPA's **full repository details page**. Choose **⋮ → Include pre-releases**
   and confirm. **Exclude pre-releases** means they are already included. If the
   Installed-list card menu lacks this option, open the full details page.
3. Choose **⋮ → Install another version → v0.2.0b5** and confirm installation.
   Selecting a beta manually does not itself enable future beta discovery;
   keep **Include pre-releases** enabled.
4. Restart Home Assistant when prompted and reload the FPA page. For a new setup,
   open **Settings → Devices & services → Add integration → Fuel Prices Atlas**,
   or use the [setup link](https://my.home-assistant.io/redirect/config_flow_start/?domain=fuel_prices_atlas).
   Existing users keep their entries and do not add FPA again.
5. Confirm FPA displays **v0.2.0b5** without a frontend mismatch warning, and
   Marketplace shows the named beta as installed and **Up-to-date**.

## Upgrade an existing installation

For v0.2.0b5, no configuration changes, entity changes or manual data migration
are required from b4 or the accepted architecture candidate. See the
[release notes](../releases/v0.2.0b5.md). If skipping b4, retain its earlier
sensor-reference transition guidance below.

Installing this beta over the preceding development installation preserves
credentials, configuration, entity IDs, favourites, monitors, recorded prices,
history and provider accounting. No data migration is required.

1. Make a **full HA backup**, including FPA storage and Recorder/history. Note
   existing sources, entities, favourites, monitors and update schedules. A portable
   FPA settings export is optional; it omits credentials and provider journals and
   cannot replace the full backup. Keep backups private.
2. Pause routine provider updates and retain the previously authorised schedules.
   No credential revalidation, new provider requests or accounting resets are
   needed for this code upgrade.
3. Follow the Marketplace steps above, keeping every existing FPA entry. Do not
   uninstall, remove entries, reset FPA, delete storage or restore old settings over
   current state. If prompted to delete an existing setup or resolve a conflicting
   repository/domain, stop and report the prompt.
4. Restart and reload FPA without adding it again. Check the version, existing
   entities, favourites, monitors, saved prices/history and provider activity/safety
   records. Check **Diagnostics & support** for unexpected errors.
5. Restore only previously authorised schedules after those checks; leave disabled
   sources off. If data or accounting appears missing, leave acquisition off and
   contact the maintainer before recovery. Credentials should remain present.

## First setup

1. Choose the country and registered provider in the FPA setup flow. Use your own
   authorised account where required; follow [provider requirements](PROVIDERS.md).
2. Save your connection and configure Fuel Search with your default fuel and radius.
   Open the **Fuel Prices Atlas** sidebar, then **Settings → Manage sources →
   Manage updates → Connection & source use** to review access and confirmations.
3. Leave **Routine updates** off until you have confirmed provider rights, limits
   and the request plan. Saving credentials, validating access and enabling updates
   are separate actions. Validation can make a provider request. See
   [configuration](CONFIGURATION.md) and [provider controls](PROVIDERS.md).
4. Once eligible prices are available, open **Find fuel**, choose a fuel and radius,
   and search near Home or another location. Optionally save a station and fuel as
   a Favourite to create a price sensor. [Find fuel and directions](FIND_FUEL.md)

## Beta updates and recovery

Keep **Include pre-releases** enabled. Future beta releases are offered through
**Settings → Updates**. Read release notes, back up and restart as required.
Routine documentation or main-branch commits are not newer beta releases when
beta discovery is enabled. Link-based refresh uses your GitHub connection and
can take up to 48 hours; provider requests cannot diagnose update discovery.

If Marketplace offers a short commit identifier instead of the named beta,
check **Include pre-releases** on the full FPA repository page first. Beta discovery
off can cause a misleading update offer even when the source is identical.
Do not install the commit as a newer beta; confirm the installed/latest beta labels.

The preceding v0.2.0b4 and earlier v0.2.0b3 remain available. See the v0.2.0b4 release notes for
combined-sensor transition and code rollback details. **Install another version** is not
a general recovery procedure. If recovery is needed, stop routine updates and
contact the maintainer for a compatible code/system recovery plan. Preserve current
provider journals, grants and accounting: restoring an older complete backup can
rewind them. Never reset accounting or restore old journals to resolve an upgrade.

## Optional Marketplace troubleshooting

The repository menu's **Include pre-releases** is the simplest beta control. The
equivalent **Pre-release** switch may be disabled by default. To enable it:

1. [Open the disabled FPA beta entity](https://my.home-assistant.io/redirect/entities/?search=switch.fuel_prices_atlas_pre_release&status=disabled&domain=marketplace),
   or open **Settings → Devices & services → Entities**, clear retained filters,
   include disabled entries and search the exact ID
   `switch.fuel_prices_atlas_pre_release`.
2. Open the row, set **Enabled**, save and follow Home Assistant's wait/restart
   notice. It will disappear from a disabled-only result once enabled.
3. Turn the enabled switch **On**. Enabling the entity alone does not include
   pre-releases; turning it on sets the same preference as the repository menu.

Marketplace's system integration can be hidden from the normal Integrations list.
Use [Open Marketplace integration](https://my.home-assistant.io/redirect/integration?domain=marketplace)
to reach its devices and configuration. This is different from adding FPA using
the repository link. Do not delete entries, edit registry/storage files or
revalidate provider credentials to resolve Marketplace display or discovery issues.

## First-time beta checklist and reporting

* Confirm the version, setup and sidebar navigation.
* Check fuel/radius selection and manual-location fallback. Empty searches are
  expected until eligible saved prices are available.
* Check favourites and settings persist after a restart.
* Use only your own permitted provider access. Victoria prices have a **24-hour
  delay** and do not confirm live pump availability. South Australia is excluded.
* Report issues through [GitHub Issues](https://github.com/LoznOz/fuel-prices-atlas/issues).
  Include FPA/Core versions, installation type, browser/device, steps and expected
  versus actual behaviour. Review support summaries and screenshots before posting.
  Exclude credentials, exact locations, account identifiers, raw provider data,
  journals and backups. No extra provider calls are needed for a report.

## Remove FPA

Use removal only when you intend to remove FPA and its setup. Pause acquisition,
retain your private backup/settings/journals, remove the FPA entries in
**Devices & services**, then use Marketplace **Uninstall** and restart when asked.
**Delete and uninstall** also removes setup/devices/entities. Removal is not part
of an upgrade.

[Official Marketplace guidance](https://www.home-assistant.io/integrations/marketplace/)


## v0.2.0b4 sensor transition

This update replaces the earlier eight temporal extrema with two combined sensors.
Earlier entities are automatically disabled and retained with their history.
Update affected dashboard/automation references to the new combined IDs; do not
rename historical series or delete entities/data. Follow the
[release notes and rollback guidance](../releases/v0.2.0b4.md).

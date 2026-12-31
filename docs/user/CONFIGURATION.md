# Configuration and preferences

<a id="provider-setup-and-management-dev75"></a>
<a id="provider-setup-and-management"></a>

## Provider setup and management

Open **Settings → Devices & services → Add integration → Fuel Prices Atlas**.
Choose Australia and the supported states or territories you need. FPA asks for
each connection once; NSW, ACT and Tasmania share a FuelCheck connection.
Follow the official provider instructions and enter any required credentials in
the masked Home Assistant fields. FuelWatch requires no credentials. Then choose
your fuel and radius preferences.

New connections start with routine updates **off**. Saving credentials does not
validate them, make a provider request or enable updates. Review source
conditions, any existing account usage, limits and holds before enabling each
provider under **Settings → Manage sources → Update management**. If you have
reinstalled FPA, provider allowances and cooldowns do not reset; leave updates
off until the applicable history and restrictions are understood. See
[provider access](PROVIDERS.md).

To change existing credentials, use **Settings → Devices & services → Fuel
Prices Atlas → provider connection → three-dot menu → Reconfigure**, or follow
the Home Assistant reauthentication prompt. Do not delete and recreate a
connection merely to renew access. An administrator is required.

Each connection has its own update controls. Keep the defaults unless you need
a supported adjustment. Where available, **Advanced** contains the station
information interval, FPA's rolling 31-day request limit and recovery options.
FuelWatch uses a fixed daily schedule. FPA's limit is a local safeguard, not a
provider account balance; increasing it does not increase a provider allowance.
The more restrictive applicable limit, spacing and holds still apply.

Supported forms estimate scheduled requests over 31 days. The estimate is not
your remaining allowance: validation, recovery and other attempts can also use
requests. The panel updates estimates when supported fields change; native Help
shows the estimate from when the form opened. No provider request is needed to
calculate it. NSW, ACT and Tasmania share one allowance; the NT estimate depends
on catalogue size and token expiry.

**Restore defaults** prepares an unsaved draft. Review and save it separately;
it does not reset accounting, increase an authorised ceiling or bypass provider
restrictions. In native options, **Prepare default values (review before saving)**
reopens the form with a draft. A connection review and a pending update draft
are also saved separately.

## Optional dedicated interface

Under **Settings → Devices & services → Fuel Prices Atlas → Fuel Search →
Configure → Dedicated FPA interface**, turn **Show the dedicated FPA interface**
off to remove its sidebar destination, or turn it on again later. This does not
pause provider updates or remove sensors, monitors, settings or history.

## Main destinations

Fuel overview links to **Find fuel**, **Locations**, **Stats** and **Settings**.
**More stations** extends the current search. **Exit** sits top-right and opens the default HA dashboard. On secondary screens, **Back** sits immediately to its left. Modal close returns to FPA with the search retained.

Use **Change search** for fuel, radius and location. **Navigation preferences**
in Settings uses the existing browser preference for Google Maps, Waze or Apple
Maps. The chooser can use a different app for one journey.

Help starts closed when entering a different screen or Settings category. Errors, delay indicators and mandatory attribution remain visible.

## Settings categories

- **Edit Locations** provides management for Saved places, Favourite stations, Area price monitors and Test locations. The Locations screen lists configured area monitors and links to their management settings; listing them does not refresh provider prices.
- **Appearance & display** saves optional search heading, station name/price/distance/border and grouped jurisdiction colours for this HA user and browser. Station distances and search radii share a single Distance setting, with theme-appropriate orange as the default. Tomorrow and delayed price labels have separate colour settings. The defaults are theme-adjusted purple and red. The Tomorrow period selector uses the same Tomorrow colour. Low-contrast selections use readable defaults. **Reset to defaults** clears saved appearance choices.
- **Navigation preferences** sets the preferred directions app.
- **Manage sources** contains status, attribution, update options, combined extrema sensors and **API request limits**. Read-only **Provider API activity** is under **Stats**, collapsed until opened (administrator only).
- **API credentials & provider setup** at the bottom of **Manage sources** opens Home Assistant's integration configuration and reauthentication for administrators.
- **Diagnostics & support** contains support snapshots and technical accounting.
- **Test locations** is available from **Locations** and **Find fuel → Change search**. Use the compact selector in Change search. Add, edit, delete or restore points under **Settings → Edit Locations → Test locations** in the current HA user’s browser. Selecting one creates a temporary search and leaves fixed Home and Saved places intact. Add and Edit use the established Home Assistant map with a movable marker and a name field. Save keeps the selected point. Cancel retains the previous point.

Use **Back** to return to Settings from a category. **Fuel price extremes** shows
exactly one Lowest and Highest eligible observation for the selected fuel and area.
**Stats → FPA storage** offers administrators an on-demand file-size
measurement; see [its scope and exclusions](DIAGNOSTICS_AND_SUPPORT.md).
A delayed winner has a clock and explicit delay text. It never becomes a
live observation. Matching cached computations are reused; native HA sensors retain
their separate temporal classes and Recorder identities.

**Backup & restore** is an administrator action in Settings. It downloads a human-readable YAML file and previews changes before applying them. See [Portable FPA settings backup](SETTINGS_BACKUP.md) for the full schema, exclusions and recovery behavior.

## MyFuel NT setup

In Home Assistant, add or configure **Northern Territory — MyFuel NT** and
enter the issued username and password in the masked fields. Saving makes no
provider request. Review the individual-use terms in **Manage sources → Manage
Updates**. After authorising the intended request scope, enable **Routine
updates** and save separately. The rolling allowance is an FPA setting. Choose
it before the first Routine updates save, which seals its upper bound. The
first scheduled token request validates access. Checks and pricing are visible
in **Manage sources** and **Stats → Provider API activity**. The NT card reports
initial download progress. Its **Advanced** section shows the effective rolling
31-day routine allowance, including any lower personal limit. Turning updates off stops
acquisition and preserves the journal and eligible cache.

## Home, Saved places and temporary origins

Home is Home Assistant Home. Edit it through HA's Home settings. On upgrade, a different legacy FPA Home is preserved once as **Previous FPA Home**, a native Saved place. Old browser Home selections can follow that preserved point, avoiding a silent search move. Choose **Home** in Locations to search from HA Home.

Locations identifies the active search origin. Open **Choose on map**, pan or zoom in the Home Assistant map, select a pin and
choose **Use this location**. The point lasts for this panel session and leaves
HA Home, Zones and saved places intact. If HA cannot load the map, use **Retry
Map** after checking the connection.

Saved places are native HA configuration subentries with stable IDs, shared across the installation. Select its single-line name in Locations to search there. Administrators can add, edit and delete them under **Settings → Edit Locations → Saved places**. Deletion requires confirmation. Use **Add place**, choose a point on the map, name it and save. Home and Zone copies are also available. A deleted active place requires an explicit replacement.
If a saved-place change cannot be confirmed, reopen Settings and refresh the
places list before trying again.

The active search, fuel, radius, order and navigation app belong to this browser, HA origin and HA user. Overview and Find fuel use the same search. On recognised insecure local HTTP, FPA uses HA Home by default and omits the device-location choice. Explicit saved or temporary choices for that origin take precedence. On supported HTTPS, FPA can reacquire a device fix and remembers only the mode. Home, saved places and the temporary map remain available if permission is denied or the device cannot supply a usable fix.

Use **Choose on map** for a one-off search, or **Favourite station** to search around a saved station without changing its saved fuel. Ordinary UI has no manual coordinate input. Add a saved place explicitly to keep its coordinates.

## Persistent monitoring

Manage shared Area price monitors under **Settings → Edit Locations**. Their
fuel and radius remain fixed until an administrator edits them. The radius must
be greater than zero and no more than 500 km. One default
Home monitor is created once. Manage the five station and fuel combinations
under **Settings → Edit Locations → Favourite stations** and read both sets of results in Stats.
When a Favourite or Area price monitor has unsaved edits, Cancel offers Save,
Discard or Continue editing. A save already in progress cannot be submitted twice.
When removing either item, wait for the result. If removal cannot be confirmed,
reopen Settings and review the saved state before trying again.

History defaults to 28 days; 90 is optional. Only meaningful observed price/class changes and genuine availability gaps are stored, capped at 4,096 points per favourite. Retention is an FPA storage choice, not a provider-mandated period. Older points expire; high-frequency series may reach the cap earlier. No interpolation or invented daily sample is written. Source stop-use hides retained history; it does not rewrite evidence/accounting. See [entity semantics](ENTITIES.md) and [provider conditions](PROVIDERS.md).

## Routine updates

Under **Settings → Manage sources**, choose a provider's **Update management** to
review and change its settings. **Updates OFF** pauses acquisition; eligible
saved prices and monitor evaluation can continue until their normal expiry.
NSW, ACT and Tasmania share one connection, control and request accounting.
If a save cannot be confirmed, reopen the control and check its saved state
before trying again.

Saving credentials, accepting source conditions, enabling updates, successful
authentication and receiving usable prices are separate events. FPA applies its
local request limit along with relevant provider limits, spacing and holds.
Local limits do not show a provider account balance. Never reset accounting or
repeatedly retry an unresolved request to force an update.

FPA may safely reuse eligible saved data or reconcile a verified interrupted
operation. A charged attempt stays recorded, and an unknown handoff or other
hold remains for review. Open **Diagnostics & support** for the reported cause
and next action before authorising recovery. See [diagnostics and support](DIAGNOSTICS_AND_SUPPORT.md).

FuelWatch starts with updates off, including on upgrade, and uses a fixed Perth
publication schedule rather than a user-set interval. Review its source
conditions under **Connection & source use**, then separately enable **Routine
price updates** when you are ready and authorised. Its current and tomorrow
prices have different effective periods; see [FuelWatch timing](PROVIDERS.md#fuelwatch-source-use-and-timing).

## Settings navigation

The compact Settings rows open dedicated category views. Administrators also
see Backup & restore. Use Settings/Back to return. Appearance & display → Section colours changes Find fuel (cyan),
Locations (purple), Stats (teal) and Settings (amber) accents and offers Reset
section colours. Insufficient-contrast selections are rejected. Preferences are
scoped to this HA user, server and browser; they contain no GPS position.
Area price monitors are managed under **Edit Locations**. Configuration for
**Fuel price extremes sensors** remains under **Manage sources**. Stats viewing
filters do not retarget native HA entities.
Combined extrema permanently bind fuel, jurisdiction and lowest/highest role.
Changing the saved selection activates distinct identities; returning restores
their retained registry IDs/history. Two combined extrema are active for the
selected fuel/area, including eligible daily and delayed observations. Earlier
temporal entries remain disabled with their original history; use the new
combined IDs for dashboards and automations. Inactive entries remain reserved rather than being reused.

## API request limits

Administrators can lower a provider's personal rolling 31-day allowance under
Manage sources. FPA's local hard ceilings are NSW/ACT/TAS shared 2,000, QLD 4,000,
and VIC 64; an existing lower authorised ceiling remains binding. These are not
verified government account quotas. Usage counts conservative reservations,
including uncertain transmissions, rather than only HTTP responses. Default
warning/critical thresholds are 80%/95%. A stable persistent notification updates
on threshold transitions and clears when resolved. Saving limits does not enable
updates, change credentials, reset accounting or change provider schedules. A
rolling local slot does not clear another hold or authorise a provider request.

Settings are stored in native HA configuration options. Portable YAML can carry
these nonsecret settings; restoration cannot raise an existing personal limit.

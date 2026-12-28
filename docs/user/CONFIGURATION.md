# Configuration and preferences

<a id="provider-setup-and-management-dev75"></a>

## Guided native setup — unreleased candidate

The candidate starts in **Settings → Devices & services → Add integration →
Fuel Prices Atlas**. Choose Australia and the states or territories you need on
one screen. FPA asks for each required provider connection once; NSW, ACT and
Tasmania share one FuelCheck connection. Official access instructions accompany
the provider's masked credential fields. FuelWatch requires no credentials.

Continue directly to shared fuel and radius preferences, then review each
connection's update controls and applicable source-use conditions. Saving access
details makes no provider request and does not prove successful authentication.
New provider connections start with updates off. Review existing request
accounting, provider limits and any holds before explicitly enabling updates.
Updates require your explicit authority and the existing provider safeguards.
Validation occurs through the same accounted acquisition used by normal updates;
there is no separate unaccounted validation download.

For a fresh setup after an approved reset, keep each provider OFF while you review
its existing account evidence. Uninstalling FPA or clearing its files does not reset
any provider allowance, cooldown or hold. Check the retained request accounting and
applicable provider conditions; NSW, ACT and Tasmania share one FuelCheck allowance.
If the applicable history or restrictions cannot be established, leave that provider
OFF until the relevant windows have elapsed and all holds and other restrictions
are resolved. Review source-use conditions, then explicitly enable and save that provider's updates only
when its accounting and restrictions allow it. This procedure does not approve a
reset, data deletion, live request or checkpoint migration.

Each connection has its own **Automatic fuel-price updates** controls. Keep the
provider defaults unless you need a supported adjustment. **Update fuel prices
every** sets the price interval where supported. Expand **Advanced** for **Update
fuel station information every**, **FPA request limit per 31 days**, or an existing
reviewed recovery hold. FuelWatch retains its fixed daily schedule and has no
interval fields. The FPA request limit is a local operational safeguard; it is not
a measured provider account balance and cannot grant additional provider access.
Pausing retains credentials, accounting and saved prices, which remain subject
to their normal eligibility and expiry rules.

For the settings present when the form opens, supported provider forms show a
conservative 31-day scheduled-request estimate, the local FPA limit and its
estimated percentage. In the FPA panel, supported provider forms recalculate the
estimate locally after an edit; native HA Help shows the estimate from when it
opened. No provider request is made to calculate an estimate.
This is not the actual remaining allowance; validation, recovery and other
attempts can also consume it. NSW, ACT and Tasmania share one allowance. The NT
upper bound assumes up to 50 outlet batches per cohort, so actual use depends on
the catalogue and token expiry. FuelWatch follows its separately described daily
schedule. Provider limits and holds continue to apply.

In the panel's provider form, **Restore defaults** changes the proposed interval
and local limit values; it does not save them or reset request accounting. Review
and save the draft to apply it. The existing authorised ceiling and provider
restrictions still apply. In native HA options, select **Prepare default values
(review before saving)** to reopen the form with a draft; review and submit it
separately to apply it. The current enabled state and request accounting remain.

**Provider status and setup progress** shows existing acquisition facts and the
number of native fuel-price sensors with usable values. Refreshing it makes no
provider request. Long initial acquisitions can continue in the background; a
saved connection is not a claim that prices are already available. You can use
native entities without opening the FPA panel. Source restrictions and expiry
still apply to saved prices.

The native desktop/independent-phone consolidation checks for this candidate
remain in progress. Published v0.2.0b5 retains the following setup procedure.

## Published v0.2.0b5 provider setup and management

Open **Settings → Manage sources → API credentials & provider setup**.
**Add a provider** selects the fuel-price country, then a registered provider and
its instructions. The country need not match your residence, HA Home or device
location. Only supported configurable providers appear; South Australia is not
offered. Australia is currently available. **Manage configured providers** opens
existing connections without repeating country selection.

The provider guide gives official access links, required native field labels,
defaults, conditions, initial acquisition behaviour and next actions. Its official
HA setup link opens the native Add integration flow. Manual fallback starts at
**Settings → Devices & services → Add integration → Fuel Prices Atlas**; repeat
this to add an additional provider. Select the country and provider coverage,
then the connection setup action. After the first connection, add FPA again if
prompted to complete Fuel Search preferences. Use the FPA sidebar to return.

Credentials remain in HA's masked native fields. For an existing connection use
**Settings → Devices & services → Fuel Prices Atlas → provider connection →
three-dot menu → Reconfigure**. Use HA's Repairs/reauthentication prompt for
invalid authentication. Do not delete/recreate a connection merely to renew access.
An administrator is required. The guide retains manual instructions where no
stable direct native frontend link is established. No alternate credential store
or undocumented frontend dialog API is introduced.

Read **Connection & source use** and accept required supplier conditions. Confirm
saves this connection's review; a pending Routine updates draft must still be
reviewed and submitted separately. Cancel does not disable other independently
authorised providers. Saving credentials, successful authentication, agreement,
acquisition authority, enabled updates and usable published prices remain distinct.
No screen navigation, Help, search or setup guide acquires provider data.

Routine settings show saved values, or connector defaults on first configuration.
Review the rolling limit before the first save, which retains the initial ceiling.
Later increases cannot replenish authority. Local request safeguards also apply
to RSS and never represent provider account quotas. FuelWatch uses fixed daily
scheduling and exposes enable, resume-after-review and rolling-limit fields;
it has no interval or personal credential fields. See [providers](PROVIDERS.md).

Overview says **Use current location**. The unresolved-issues bell appears only
for a positive count; Exit stays at the header's right edge at zero. Acknowledgement
and dismissal do not resolve a fault. Expandable headings use one expansion
indicator; navigation actions retain their right arrow.

FPA keeps Tomorrow text purple in the label and selector using one appearance
setting; selected background/border retain their normal styling. Provider controls
are labelled Update management. Price intervals show minutes, catalogue intervals
hours, and rolling request limits explicitly describe FPA local safeguards.
Saving credentials or source acknowledgement does not activate acquisition.

The Home bell opens FPA issues. Administrators can choose native notifications
and no repeat, hourly or daily reminders, or acknowledge, dismiss and defer an
individual issue. The count remains until the underlying condition resolves.
These preferences are installation-wide private settings and do not authorise
provider recovery. Station-change visibility preferences remain HA-user/browser
scoped with a default 30 days and Off.

## Optional dedicated interface — unreleased candidate

The candidate adds **Settings → Devices & services → Fuel Prices Atlas →
Fuel Search → Configure → Dedicated FPA interface**. Turn off **Show the dedicated
FPA interface** to remove its sidebar destination. Enable it in the same place
again at any time. The choice is saved in the existing Fuel Search entry and
survives restart. Existing installations keep the interface enabled by default.

This choice does not pause provider acquisition or remove native sensors,
monitoring, dashboards, automations, settings or history. It does not change
provider authorisation. Authenticated integration APIs remain available.
Published v0.2.0b5 does not yet include this option.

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
- **Manage sources** contains status, attribution, update options, combined extrema sensors and **API request limits**. Read-only **Provider API activity** is under Stats, collapsed until opened (administrator only).
- **API credentials & provider setup** at the bottom of **Manage sources** opens Home Assistant's integration configuration and reauthentication for administrators.
- **Diagnostics & support** contains support snapshots and technical accounting.
- **Test locations** is available from **Locations** and **Find fuel → Change search**. Use the compact selector in Change search. Add, edit, delete or restore points under **Settings → Edit Locations → Test locations** in the current HA user’s browser. Selecting one creates a temporary search and leaves fixed Home and Saved places intact. Add and Edit use the established Home Assistant map with a movable marker and a name field. Save keeps the selected point. Cancel retains the previous point.

Use **Back** to return to Settings from a category. **Fuel price extremes** shows
exactly one Lowest and Highest eligible observation for the selected fuel and area.
**Stats → FPA storage** offers administrators an on-demand partial file-size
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

An additive migration marker records the initial Home decision. Deleting Previous FPA Home does not recreate it on restart, and later HA Home moves do not repeat the migration. Original preference values remain unchanged for rollback.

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

FPA supports a local replay of a verified older
station-join rejection. It preserves the existing review, enablement and
rolling ceiling. No change to settings or manual resume is required for the
local replay. Check the active hold before approving further downloads.
After verified in-window publication, normal authorised acquisition can
continue when the saved prices expire. First startup after expiry can verify
the exact historical response locally and close that particular recovery
episode. The expired response stays out of results. Any new request still
requires enabled updates, provider review, spacing and available local budget.

FPA can reuse a verified QLD or VIC cache after renewing the same native
provider conditions. The original receipt stays attached to its historical
cache. Provider rights and stored data are checked independently. If a save
needs review, collect the failing operation from native diagnostics before
repeating the submission. See [diagnostics and support](DIAGNOSTICS_AND_SUPPORT.md).

Queensland can close a lone charged pre-handoff reservation on startup or a
routine cycle when updates are authorised and accounting is verifiable. This
settles the pending state without refunding the charge. The next request uses
the existing cadence, recovery budget, cooldown and local allowance. An
unresolved handed-off request remains held.

Under **Settings → Manage sources**, select a provider's **Manage updates** to
open its native HA options. OFF, validation, saved prices and provider
restrictions are separate states. NSW/ACT/TAS share one acquisition and
accounting source. If a submission cannot be confirmed, close and reopen Manage
updates to review the saved state before trying again.

A disabled or unloaded OneGov connection cannot start OAuth or acquisition,
and late work cannot replace consumer results. Pending/charged work keeps its
accounting and recovery evidence. Re-enable retains the same saved connection,
options and identities; eligible use still requires current permission, expiry,
budget and recovery checks.

**Updates OFF** pauses acquisition, while permitted cached prices and existing
status/monitor evaluation continue. Native provider-hub disable also retains the
cached data; it is not a per-jurisdiction consumer-resource switch. NSW/ACT/TAS
share one control and cannot currently be paused as three independent accounts.
Disabling the owner/search hub stops its consumers and routine owner timer without
deleting configuration. Explicit UI statistics previews remain usable with native
statistics sensors OFF. See the separate controls assessment.

FPA can reconcile a single unfinished VIC routine GET when the existing
acquisition gates permit it. The manual review control remains for genuine
holds that have been investigated. Keep VIC off during installation. For an
authorised acceptance test, follow the applicable VIC procedure and its request limit.

Saving unchanged Routine updates options keeps the existing store and
schedule. A changed VIC setting waits for the current cycle to release its store
before applying the new settings.

WA starts with updates off, including on upgrade. After separate approval
for live WA requests, use **Routine price updates** and select **Enable
authorised WA price updates**. The fixed Perth publication cadence controls
when requests are due. The rolling allowance is a local limit. An accounting
hold can be reviewed and explicitly resumed without refunding any attempts.
[WA source and cadence](PROVIDERS.md#fuelwatch-source-use-and-timing)

On **Manage sources**, open **Help** at the top right to understand status,
request timing and the available controls. **Advanced** expands technical
status for each source. **Attributions** contains source notices and links.

For WA, open **Connection & source use** from **Manage updates**, or open
**Access details and data-use review** from the FuelWatch connection's native
**Configure** menu. Read **FuelWatch conditions** and tick **I acknowledge
these conditions**. Select **Confirm** in the FPA panel or submit the native
Home Assistant form to save the acknowledgement. A confirmed receipt is private
and bound to the current Home Assistant owner and FuelWatch connection. A
different owner, changed connection or unreadable receipt requires review.
When confirmation opens from an enable request, it returns to the pending
draft. Submit **Routine updates** separately to make the activation change.
Leaving the flow discards the pending update settings.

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

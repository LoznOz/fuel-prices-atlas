# Home Assistant price sensors and entities

Use FPA entities in your Home Assistant dashboards and automations. For exact
attributes, states and identities, see the [HA Entity Reference](../HA_ENTITY_REFERENCE.md).

Manage cache-only Area Price Monitors under **Settings → Edit Locations → Area
Price Monitors**. Each monitor has a fixed search. Its results appear under
Stats and its entities are shared within Home Assistant.
For the separate administrator-initiated Stats storage measurement, see its
[scope and exclusions](DIAGNOSTICS_AND_SUPPORT.md).

## Home and named Area Price Monitors

One **Home** monitor is provisioned once, with the preferred fuel and radius at creation (normally Premium Diesel / 30 km). Its location follows Home Assistant Home. Later Find Fuel changes never retarget it. Edit its fuel/radius explicitly, add named monitors for Home or a Saved Place, or delete it. Removing it does not recreate it on restart. Up to 20 monitors are supported as a local UI/storage bound.

Each monitor has two numeric sensors: **FPA Home Premium Diesel Cheapest Price** and **FPA Home Premium Diesel Nearest Price**, for example. Initial entity IDs normally resemble `sensor.fpa_home_premium_diesel_cheapest_price`; HA's registry may add suffixes or retain user names. Internal unique IDs bind the installation resource, monitor ID and ranking. Rename/edit keeps the ID; delete removes only that monitor's entities. FPA uses the `fuel_prices_atlas` platform after a clean installation. HA creates new registry ownership. Review existing ID references and history using the installation guide.

| Property | Meaning |
| --- | --- |
| Entity type | Numeric sensor; measurement state class |
| Unit | AUD/L; suggested display precision 3 decimals; source decimal price retained |
| Availability | Unavailable if there is no eligible matching row, the location is deleted, use is blocked, or coordinator evaluation fails. Never a zero placeholder. |
| Core attributes | `status`, `matches`, `canonical_fuel`, `radius_km`, `scope` |
| Selected station | `station_name`, `station_code`, `provider`, `source_domain`, `canonical_fuel`, `distance_km` when supplied |
| Time | `acquired_utc`, unchanged `source_update_original`, `effective_from`, `effective_until` where known |
| Temporal meaning | `temporal_class`: current, daily_locked, delayed_24h or generic delayed when duration is unknown; known 24-hour delayed sensors include `price_label: 24h delayed` |
| Source conditions | Applicable required source attribution/notices |

Eligible VIC prices can be selected with explicit delayed classification. WA supplies its existing cache status entity. Future FuelWatch prices use their 6 am Perth effective boundary, and the confirmed HA owner can view eligible WA prices in Favourites, area monitors and non-persistent statistics. WA combined extrema support normal HA Recorder history; separate WA Favourite/area-monitor persistence remains gated. Expired source rows are excluded. Existing provider cache and configuration sensors retain registry identities.

The confirmed HA owner can read eligible WA favourites, area-monitor values and
on-screen statistics. Separate persisted WA area-monitor and favourite history
remain unavailable; the two combined extrema and their normal HA measurement
history are supported.

Sensors refresh from eligible saved data after publication or a relevant settings
change. Recovery and local replay preserve the original timestamps and delay
classification; they do not make an expired price current. Sensors become
unavailable when no eligible price is available.

## Optional statistics and favourites

Use **Stats → State Price Overview** to preview one fuel and area from eligible
saved observations. One combined lowest/highest comparison includes eligible current, daily and delayed observations. The winning observation retains its publication label.
Administrators configure an explicit selection and HA statistics sensors under
**Settings → Manage Sources → State Price Overview sensors**. These figures describe configured coverage.

Each of up to five station-and-fuel favourites exposes one Price sensor. Missing/expired prices are unavailable. History stays in FPA's bounded private HA Store and is graphed in FPA; large history arrays are not entity attributes or Recorder samples. Default 28 days, optional 90, at most 4,096 changes per favourite. Gaps and unavailable movement statistics are explicit.

Favourites use the provider, source domain, station and canonical fuel. Changing
a Favourite name or retention keeps its sensor ID. Removing a Favourite
removes its active history and sensor after confirmation. When FPA encounters
legacy duplicate native fuel codes for one combination, it keeps the first
saved ID and archives the other records and samples. Existing alias sensors
follow the retained Favourite while it remains active.

Example Lovelace card (replace IDs with those in your HA registry):

```yaml
type: entities
title: FPA Home prices
entities:
  - sensor.fpa_home_premium_diesel_cheapest_price
  - sensor.fpa_home_premium_diesel_nearest_price
```

For a fuller example, use the [entity verification dashboard](fpa_entity_verification.yaml).
Its IDs are synthetic examples, not a list of entities that every installation
has. In **Settings → Devices & services → Entities**, find your own Favourite,
Home monitor, enabled combined extrema and configured source-status IDs. Replace
the examples in each card and in the Markdown card's `sources` list; remove rows
for sources or sensors you do not use. Existing or renamed IDs can differ from
the suggested names. The Markdown card formats original acquisition times in
Home Assistant's configured local time, including seconds; a missing or invalid
time is shown as **Not available**. Original provider report text remains unchanged.
History and statistics graphs use HA Recorder and require its corresponding
history or long-term statistics; they are separate from FPA's own Favourite history.
Combined extrema may include eligible current, daily or delayed prices and cover
only configured sources.

The diagnostic **FPA known storage allocated** sensor reports measured
filesystem-allocated bytes for known FPA locations. It is unavailable for an
incomplete scan or when allocated sizes are unavailable, rather than reporting a
partial result as a total. Measurements run approximately every six hours and
when requested in Stats. Recorder and backups are excluded from the sensor's
scope; Recorder may graph the sensor when enabled. The scan is not a snapshot.

A normal HA automation can use a numeric-state trigger below a chosen threshold. Add a condition on `temporal_class` if delayed prices are unsuitable. Unavailable states do not become zero. FPA supplies no parallel alert engine and no sensor/dashboard read dispatches a provider request.

These are shared native HA entities and follow HA's normal entity/dashboard permissions; they are not a per-device private search. Use HA's access controls when deciding who may see configured monitor results. The authenticated FPA API separately checks source use and administrator-only configuration changes.

Combined extrema have fixed fuel, geographic scope and lowest/highest identities.
Enable the two HA sensors in Settings → Manage sources. For Australia Premium
Diesel their IDs are `sensor.fpa_au_premium_diesel_combined_lowest_price` and
`sensor.fpa_au_premium_diesel_combined_highest_price`. They reflect the eligible
saved prices used by Stats, including approved WA daily and VIC 24h delayed
observations. Winning station, source, timestamps and publication class remain
attributes. Configured coverage is incomplete; these are not whole-market claims.

Earlier current, daily and delayed extrema are retired and retained disabled.
Their entity IDs, unique IDs and Recorder history remain untouched. The combined
pair starts fresh measurement series; update automations/cards to the new IDs
without renaming an old sensor or copying its historical statistics. Returning to
a previous fuel/area restores its combined identity. Missing eligible observations
make the combined sensor unavailable; failed evaluation has a separate status.
See the [complete identity and cleanup rules](../HA_ENTITY_REFERENCE.md).

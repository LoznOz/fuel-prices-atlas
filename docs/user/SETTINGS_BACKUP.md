# Portable FPA settings backup

As a Home Assistant administrator, open **Settings → Devices & services → Fuel Prices Atlas**, choose **Configure** on the **Fuel Search** entry, then choose **Backup & Restore → Open FPA Backup & Restore**. This screen is available even if the dedicated fuel price interface is disabled and links back to the integration settings. You can also use **Settings → Backup & restore** in the dedicated interface. Select **Save FPA settings (YAML)** to save a readable `YYYYMMDD_HHMM_fpa_settings.yaml` file to your device. Treat the file as private because Saved Places include coordinates and user-defined names.

Select the file in the destination installation, then choose **Preview Restore**. Review the listed additions, replacements, conflicts, and required dependencies. Select **Apply Restore** and confirm once. Restore matches stable identifiers. Settings omitted by the merge remain in the destination. An identical repeated restore makes no new native resources. Provider timing changes require an existing configured provider entry with acquisition disabled.

The portable document has this structure. All example values are synthetic.

```yaml
format: fpa.settings
version: 1
saved_places:
  - schema_version: 1
    resource_id: aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa
    name: Example cabin
    latitude: -36.12
    longitude: 146.78
    radius_km: 15
    emit_status: false
favourites:
  - id: example-favourite
    name: Example station
    identity: [NSW, NSW, station-1, U91, u91]
    retention_days: 28
area_monitors:
  - id: example-monitor
    name: Cabin monitor
    origin: saved:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa
    fuel: u91
    radius: 15
extrema:
  fuel: u91
  jurisdiction: NSW
  sensors: true
provider_options:
  NSW:
    price_minutes: 180
    catalogue_hours: 168
owner_settings:
  default_radius_km: 15
  consumer:
    country: AU
    initial_jurisdiction: NSW
    jurisdictions: [NSW, ACT]
    fuel_type: u91
    search_radius_km: 15
  fuel_display_names:
    u91: Everyday unleaded
browser:
  navigation: waze
  appearance:
    fuel: '#447733'
  section_colours:
    stats: '#227755'
  help:
    home: false
    find: false
    locations: false
    stats: true
    settings: false
  saved_search:
    origin: saved:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa
    fuel: u91
    radius: 15
    rank: cheapest
```

Saved Places carry stable IDs, names, coordinates, radius and the location-status toggle. Favourites carry stable IDs, display names, exact station/fuel identity and the retention preference. Area Monitors carry stable IDs, display names, Home or Saved Place references, fuel and radius. Extrema carry the selected fuel, geographic scope and native-sensor toggle. `owner_settings` contains default radius, optional consumer defaults and custom fuel names. `browser` contains the directions app, appearance and section colours (including optional Tomorrow and delayed price colours), per-screen Help preferences, and the remembered search when its location is Home or a Saved Place.

The file excludes API credentials and tokens, connection and account identifiers, acquisition enablement, grants/authorisations, quota ceilings, journals, holds, request accounting, provider originals/cache, stored price history, and HA Recorder records. HA Home and device location are local to the destination. Temporary, GPS and retained-station lookup origins are excluded. Restore leaves existing history and accounting in the destination, and reuses its existing Home.

The importer rejects files over 64 KiB, duplicate keys, aliases, explicit YAML tags, invalid values, incomplete documents and unsupported versions. It checks the preview again before applying it. Home Assistant uses its existing internal settings format and a temporary private recovery record. If a native write is interrupted, the record allows startup to finish the same reviewed transaction. Conflicting changes stop recovery rather than overwriting unrelated edits. Browser preferences are stored separately for the current HA installation, signed-in user and browser. A portable export includes the preferences from the browser you use to save it. Restore applies the preferences to the browser you use to restore it. If the browser cannot verify its own writes after the native save, the panel reports the partial outcome and the same file can be previewed again.

The default download is browser-local. Saving to a file on the HA server would need a separately designed approved destination and file-management policy. A portable settings file is only configuration recovery. Use Home Assistant's backup facility for full disaster recovery, including native storage, provider journals and Recorder.


## Compatible additions

The format remains `fpa.settings`, version `1`, a human-readable `.yaml` file.
Optional `provider_options.<provider>.request_safety` contains only `version: 1`,
`limit`, `warning_percent` and `critical_percent`. Existing v1 files without it
preserve the destination's personal limits. Imports cannot raise an existing
personal limit. Browser `appearance` also accepts `station_name`, `price`,
`distance` and `border` colour values. All previous strict validation, staged
confirmation/recovery, identity preservation and credential exclusions remain.
The click-time filename is `YYYYMMDD_HHMM_fpa_settings.yaml` in HA's timezone.
The file-picker's “No file selected” refers to the restore input.

FPA’s portable YAML importer rejects exports containing the optional 0.2.0b3.dev72 Tomorrow or delayed colour keys. Use a pre-upgrade export for 0.2.0b3.dev71 recovery. A component-only rollback leaves browser preferences in place.


## Version 2 station compatibility

FPA writes version 2 when identity compatibility or
station-change preferences are present. Version 1 remains readable. Version 2 adds
`station_identity`, a checked subset of active favourite associations, and optional
`browser.station_change_days` (30 by default, 0 means Off). Treat the file as
private: the compatibility capsule can include station names, addresses and points.
It contains no provider bodies, credentials, acquisition authority or price history.

A capsule checksum establishes integrity, not authenticity. On another installation,
FPA uses matching locally verified evidence or retains the association for review.
A missing original catalogue is not guessed from a hash or station number. Existing
favourite IDs and destination history remain; ambiguous streams are never merged.
An interrupted restore retains its recovery journal and completes on restart.
Repeated identical restores do not create extra registry generations. Keep a full
HA backup for recovery of history; this YAML remains a settings transfer only.
Old software does not understand new persistent references: use a compatible
reader or the reviewed registry rollback, rather than overwriting current config.

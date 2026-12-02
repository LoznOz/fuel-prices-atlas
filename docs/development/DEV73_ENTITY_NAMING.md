# Dev73 entity naming and migration

Dev73 keeps internal unique IDs, station handles, configuration IDs and consumer
history associations. It simplifies generated user-facing entity IDs and friendly
names through Home Assistant's entity registry API. User-assigned entity IDs and
friendly-name overrides are preserved. Unrelated integrations are excluded.

## Complete generated-name mapping

| Existing generated ID or entity family | Dev73 generated ID | Preserved identity |
| --- | --- | --- |
| sensor.fpa_extrema_v2_{area}_{fuel}_current_{lowest/highest}_price | sensor.fpa_{area}_{fuel}_{lowest/highest}_price | fpa-monitor:{resource}:statistics:v2:{area}:{fuel}:current:{rank} |
| sensor.fpa_extrema_v2_{area}_{fuel}_daily_locked_{rank}_price | sensor.fpa_{area}_{fuel}_daily_{rank}_price | Existing statistics unique ID |
| sensor.fpa_extrema_v2_{area}_{fuel}_delayed_24h_{rank}_price | sensor.fpa_{area}_{fuel}_24h_delayed_{rank}_price | Existing statistics unique ID |
| sensor.fpa_extrema_v2_{area}_{fuel}_delayed_{rank}_price | sensor.fpa_{area}_{fuel}_delayed_{rank}_price | Existing statistics unique ID |
| sensor.fpa_fuelcheck_nsw_cache | sensor.fpa_nsw_status | fpa-fuelcheck-family:NSW:cache:v1 |
| sensor.fpa_fuelcheck_tas_cache | sensor.fpa_tas_status | fpa-fuelcheck-family:TAS:cache:v1 |
| sensor.fpa_{provider}_cache | sensor.fpa_{provider}_status | fpa-provider:{provider}:cache:v1 |
| sensor.fpa_nsw_provisional_review | sensor.fpa_nsw_review_status | fpa-nsw-provisional-review:profile-status:v2 |
| sensor.fpa_development_{nearest/cheapest}_{fuel}_{rank} | sensor.fpa_vic_{nearest/cheapest}_{fuel}_{rank}_price | Existing sealed-snapshot rank unique ID |
| sensor.fpa_development_current_cache | sensor.fpa_vic_saved_price_status | fpa-development-sealed-vic:current cache |
| sensor.fpa_development_snapshot_status | sensor.fpa_vic_snapshot_status | fpa-development-sealed-vic:snapshot status |
| sensor.{saved_place}_configuration | sensor.fpa_{saved_place}_settings | saved-location:{resource}:configuration |
| Favourite station price sensors | Existing generated ID, derived from the configured name and fuel | Existing favourite unique ID |
| Area monitor cheapest/nearest price sensors | Existing generated ID, derived from the configured name, fuel and rank | Existing monitor unique ID |
| Historical original-acquisition timestamp entities | Retired by the pre-existing setup path. Acquisition time remains a provider status attribute. | No new replacement timestamp entity |
| Historical pre-v2 mutable-selection extrema | Retained disabled for historical interpretation under the existing contract | No automatic relabelling of Recorder samples |

Area and fuel are canonical identifiers. Current is omitted only for the current
series. Daily and delayed distinctions remain explicit. Non-Australian area
identifiers use the same rules.

An occupied target ID leaves the existing source entity unchanged and protects
the occupying entity. A custom source ID is also retained. HA continues to bind
the same unique ID, preventing a duplicate entity. Review any retained legacy
name before manually resolving an actual installation collision.

## Migration audit and rollback

Before renaming registered entities, Dev73 atomically saves and reads back an
exact old/new mapping in the private HA Store
fuel_prices_atlas.entity_names_v1, keyed by configuration entry and unique ID.
The authenticated administrator-only entity_mapping operation exposes that
mapping locally for owner review. No provider call is involved. Keep the mapping
with the installation backup and update dashboards and automations that refer
to renamed IDs.

Rollback to NT2 retains the migrated registry IDs because the unique IDs are
unchanged. To restore the old display IDs, use HA's entity settings and the
saved inverse mapping after checking target collisions, or restore the complete
pre-installation HA backup. Do not edit Recorder data. Recorder history remains
subject to HA's entity-ID and statistics migration behaviour. The integration
does not rewrite historical samples. Verify owner dashboards and long-term
statistics during physical acceptance.

The runtime tests exercise actual HA registry renaming, idempotent replay,
custom IDs, friendly-name overrides, collision protection and the inverse
registry transition. The Core file-install rehearsal compares unchanged
configuration and location digests, stable unique IDs, and the explicit
approved provider-status ID transitions across upgrade, restart and rollback.

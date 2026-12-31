# Home Assistant Entity Reference

Dev63 review candidate, 19 November 2026, retaining Dev59+ux2 identities. This is the
as-built reference for every FPA entity family. All use platform **sensor**;
FPA exposes no binary_sensor, switch, number, select, button or tracker platform.
These entities read retained data. Viewing them does not request provider data.

The CPU correction preserves this
entity/Recorder contract. Status sensors continue to update eligibility counts
on their minute schedule and source/config signals, independently of browser
visibility. Static source validation and geography can be reused for unchanged
immutable data; expiry, permissions and actual count changes remain live. A saved
view-only statistics selection causes no unused background projection and remains
available for explicit UI previews with statistics sensors OFF.

Names and IDs below describe default generation. HA keeps existing registered
IDs, user names and customisations across upgrades; renaming a station does not
rename an existing entity ID. The verification dashboard uses representative
IDs and synthetic configuration, **not the owner's production registry**.
Map them to your own entities; see [dashboard setup](user/ENTITIES.md).

## Families and identities

Dev65 uses `fuel_prices_atlas` as the registry platform. Sensor ID formulas, measurement semantics, names and state/attribute contracts are preserved. A clean installation has a new HA entry and owner resource. Dev64 registry customisations and Recorder series are not automatically attached to Atlas. See clean installation and recovery.

| Family / class | Creation and practical use | Default name / ID pattern | Exact unique_id |
| --- | --- | --- | --- |
| Area monitor / `MonitorPrice` | Two numeric entities per fixed location, fuel and radius; dashboard price and automation threshold | FPA Home Premium Diesel Cheapest Price / `sensor.fpa_home_premium_diesel_cheapest_price`; equivalent Nearest | `fpa-monitor:{owner_resource_id}:monitors:{monitor_id}:{cheapest\|nearest}` |
| Favourite / `MonitorPrice` | One fixed station/fuel price per saved Favourite; at most five canonical combinations | FPA Mobil Ballina Premium Diesel Price / `sensor.fpa_mobil_ballina_premium_diesel_price` | `fpa-monitor:{owner_resource_id}:favourites:{favourite_id}:observed` |
| State extrema / `MonitorPrice` | Explicit Settings → Manage Sources selection enables two combined lowest/highest sensors for one chosen fuel/area | FPA NSW combined Unleaded 91 Lowest Price / `sensor.fpa_nsw_u91_combined_lowest_price` | `fpa-monitor:{owner_resource_id}:statistics:v2:{jurisdiction}:{canonical_fuel}:combined:{lowest\|highest}` |
| FuelCheck cache / `FuelCheckDomainStatus` | One NSW/ACT source-domain and one TAS source-domain status when the family runtime exists; actionable cache/connection status | FPA NSW status / `sensor.fpa_nsw_status`; TAS equivalent | `fpa-fuelcheck-family:{NSW\|TAS}:cache:v1` |
| Independent cache / `IndependentProviderStatus` | One per configured independent provider runtime option, including QLD, VIC, WA and MyFuel NT; shared schema, provider-specific evidence | FPA QLD status / `sensor.fpa_qld_status` (VIC, WA and NT equivalents) | `fpa-provider:{provider}:cache:v1` |
| Saved location / `SavedLocationConfiguration` | Only when that saved-location subentry explicitly opts into `emit_status`; confirms saved configuration, not price coverage | {saved location title} configuration / `sensor.{slug}_configuration` | `saved-location:{resource_id}:configuration` |
| Legacy NSW review / `NSWReviewStatus` | Only the explicitly configured older NSW offline-review runtime; confirms profile mode | FPA NSW provisional review / `sensor.fpa_nsw_provisional_review` | `fpa-nsw-provisional-review:profile-status:v2` |
| Sealed development price / `DevelopmentPrice` | Explicitly registered sealed-snapshot developer host only; ten inspection slots (Cheapest/Nearest ranks 1–5), not normal operational FPA entities | FPA development {cheapest\|nearest} {selected fuel} {rank} | `fpa-development-sealed-vic:{cheapest\|nearest}:{1..5}` |
| Sealed development status / `DevelopmentStatus` | Same explicit developer host; two local fixture/checkpoint health surfaces | FPA development snapshot status; FPA development current cache | `fpa-development-sealed-vic:{snapshot status\|current cache}` |

All entities set `has_entity_name=True`. There is **no device association**:
these are installation-scoped software data, not physical station devices.
Consequently HA uses the entity name directly and does not prepend another
device name. Monitor naming strips a duplicated fuel suffix from a configured
label. Translated measurement names use a dynamic station/monitor label.
Station/monitor user names remain dynamic. Extrema names contain their fixed
temporal class and selected scope/fuel; their measurement meaning never changes.
Ordinary monitor/Favourite names retain their existing naming convention.

Price entities are normal, enabled-by-default sensors. Cache/status, optional
saved-location and sealed developer entities are diagnostic-category sensors,
enabled by default when their explicit creation condition is satisfied. HA user
disablement remains respected. FPA does not create an entity for every station.

The MyFuel NT diagnostic entity is normally `sensor.fpa_nt_status`, with unique ID
`fpa-provider:NT:cache:v1`. Eligible NT current prices can feed the existing
area, favourite and extrema sensor families. Their source update time is
absent and their acquisition timestamp is the outlet batch retrieval time.
Existing sensor unique IDs and registry and Recorder data remain in place.

Dev58 original-acquisition timestamp sensors are retired in Dev59. They read
exactly the same `acquisition_finished_at` as the corresponding cache sensor's
`acquired_utc`; their only independent attribute was an explanatory sentence.
Their registry records are removed only by the exact FPA provider timestamp
unique-ID pattern and owning config entry. Underlying timestamps, evidence,
accounting and Recorder database are not deleted. The legacy Python class remains
importable for historical tests; it is not registered as an exposed entity.

Legacy Favourite aliases from Dev58 remain associated with the original primary
Favourite and preserve their historical unique IDs. They do not count as extra
Favourite combinations. The private alias archive retains actual old samples
under the existing retention limit. Their live sensors use the same price
contract; remove obsolete alias references only after reviewing dashboards.

## Primary states, HA metadata and Recorder

The diagnostic `FPA known storage allocated` sensor has a stable unique ID,
`data_size` device class, bytes unit and `measurement` state class. A complete
known-location scan supplies its value; partial coverage or unavailable allocated
sizes make it unavailable. Its attributes give measurement time, coverage,
scope and the six-hour interval. Recorder and backups are excluded from the
measured scope; Recorder may retain the sensor's own history.

Existing machine-readable attributes, including `source_update_zone` and coded
status values, retain their contracts for dashboards and automations. Where the
source time-zone status is inferred or unknown, price sensors additionally expose
`source_update_zone_description` in plain language; it does not establish what
the source timestamp represents or change the raw timestamp.

| Family | State values and transitions | Units/classes/precision | Availability and statistics |
| --- | --- | --- | --- |
| Monitor, Favourite, extrema | Positive exact decimal price; HA `unavailable` on failed coordinator, no eligible row, revoked source use, expired display deadline or explicitly unavailable fuel | `AUD/L`, `state_class: measurement`, no device class, display precision 3 | Not restored as a usable price from Recorder. Re-evaluated from retained source and saved configuration. Qualifies for numeric Recorder/short-term and long-term statistics when enabled, included by Recorder and sampled successfully. No price uses zero as a missing-data sentinel. |
| Provider cache | Complete public vocabulary: `ready`, `partial`, `stale`, `not_configured`, `disabled`, `no_data`, `error`, `blocked`, `unknown` | `device_class: enum`; no unit/state class | Available categorical diagnostic; no numeric statistics. Initial unknown until local projection completes. |
| Saved location | `saved` | No unit/device/state class | Confirms configuration only; no statistics. |
| Legacy NSW review | `enabled_offline_review`, `profile_disabled`, `unavailable` | No unit/device/state class | Older profile only; no price/stock inference or numeric statistics. |
| Sealed developer price | Decimal price or HA `unknown` when no row; coordinator failure can mark unavailable | `AUD/L`, precision 3, no device/state class | Historical replay/rank slots deliberately do not qualify as household price measurements or long-term statistics. |
| Sealed snapshot status | `historical_snapshot`, `current_as_of_delayed_snapshot`, `expired_no_results`, `snapshot_or_checkpoint_unavailable`, `integration_unloaded` | No unit/device/state class | Local fixture health only, no numeric statistics. |
| Sealed current-cache status | `fresh`, `stale`, `expired`, `future_acquisition`, `unavailable` | No unit/device/state class | Wall-clock state of the sealed source, separate from historical viewing date. |

Cache-state precedence: absent runtime → unknown; disabled review profile →
disabled; source use not cleared → blocked; demonstrated eligible prices → ready
only with proven complete coverage, otherwise partial; expired cache → stale;
missing connection → not_configured; no acquired response → no_data;
unusable/review-required failed processing → error; unknown/future acquisition →
unknown. Otherwise a retained eligible-review/acquired-cache classification is
partial when no eligible-count projection exists, preserving the Dev53 correction. A demonstrated zero eligible-count projection is no_data, never a claim of usable prices. A processing error does not hide still
eligible retained prices. Partial does not promise complete geographic coverage.
Intentionally disabling automatic updates alone does not disable eligible cache
use; `acquisition_enabled` remains a separate fact.

Price statistics measure an observed station price or a changing monitor/extrema
result. They do not measure litres bought, expenditure, household consumption or
market completeness. An extrema winner can change between samples. Recorder
configuration, purging, entity disablement and downtime govern actual recorded
history; `measurement` does not create earlier observations or guarantee a full
historical series. FPA's private Favourite history and HA Recorder are separate.

## Measurement attributes

All three `MonitorPrice` kinds share this schema. Optional keys are omitted when
the source does not supply them; `null` means no current value, never zero price.
HA also adds standard `friendly_name`, `icon`, `unit_of_measurement` and
`state_class`; those are platform metadata, not duplicated FPA attributes.

| Exact key | Type / example | Meaning and missing-value semantics |
| --- | --- | --- |
| `status` | string, `price_data_available` | Price-data status, not physical stock. Complete vocabulary: `price_data_available`, `no_eligible_price`, `fuel_reported_unavailable`, `source_use_not_cleared`, `evaluation_unavailable`. Last three apply to unavailable Favourite data. |
| `scope` | string, `Configured eligible cache only; coverage incomplete` | Explicit coverage limit; never a whole-market assertion. |
| `matches` | integer or null, `14` | Monitors: eligible matching station/fuel records in fixed radius; combined extrema: eligible records across selected coverage; earlier temporal extrema: records in that group. Null means location/evaluation unavailable, not zero matches. Not supplied for fixed Favourites. |
| `canonical_fuel` | string, `premium_diesel` | Single canonical fuel identifier; available from monitor config or fixed extrema identity even without a winning row. No redundant display-label fuel attribute. |
| `radius_km` | number or null, `30` | Fixed monitor radius in km; only Area monitors. |
| `station_name` | string, `Mobil Ballina` | Winning/fixed station display name from the retained row; omitted without row. Can differ from the Favourite's editable saved label. |
| `station_code` | string, `123` | Exact provider station identifier, not a station-name slug. |
| `provider` | string, `NSW` | Actual connector/service identity. NSW includes ACT-side geography. |
| `source_domain` | string, `NSW` | Native source namespace, not assumed geographic coverage. |
| `distance_km` | number, `2.4` | Straight-line distance from fixed monitor origin, rounded to 0.1 km for attributes. Omitted where no origin applies. Internal sorting remains full precision. Favourite entities have no browser-specific origin; UI Favourite cards calculate that client search distance separately. |
| `acquired_utc` | ISO aware timestamp string | Original response acquisition completion; does not reset on replay, restart or reading. |
| `source_update_original` | string, `26/10/2026 10:15:00` | Unmodified provider report/change text. An old change time does not alone make an unchanged effective price expired. |
| `source_update_zone` | string, `unknown` | Source interpretation description; unknown or inferred source time is not presented as provider-confirmed UTC. |
| `effective_from` | aware timestamp string | Explicit published daily period start, only where supported. Omitted otherwise. |
| `effective_until` | aware timestamp string | Explicit published daily period end, only where supported. |
| `temporal_class` | string: `current`, `daily_locked`, `delayed_24h`, `delayed` | Current provisional, published daily, or separately delayed observation. Combined extrema describe the winning observation; no winning class is asserted while unavailable. Earlier temporal extrema retain their historical fixed-class meaning. |
| `source_attribution` | string | Connector-declared source attribution where compliance metadata applies. Omitted for legacy unimplemented compliance bindings; source identity still retained. |
| `source_notices` | list of objects `{id: string, text: string}` | Exact required notices, including dynamic Queensland calendar year. Empty list means none declared, not clearance. |
| `price_label` | `24h delayed` or `Delayed` | Concise delayed-data warning; omitted for other temporal classes. |
| `jurisdiction` | string, `AU` | Fixed extrema identity only. AU means configured coverage within Australia, not all Australian stations. Remains present while unavailable. |
| `covered_jurisdictions` | list of strings, `[NSW, VIC]` | Geographies actually represented by eligible selected data. Empty means none. Extrema only. |

A winning row's provenance can remain in attributes briefly while a deadline
makes its numeric entity unavailable; it is evidence, not a usable current price.
Each new combined extrema series permanently binds canonical fuel, jurisdiction
and lowest/highest role; earlier temporal series retain their original class. For example NSW U91 Lowest and NSW Premium Diesel
Lowest have distinct unique IDs, entity IDs and Recorder statistic IDs. Returning
to NSW U91 restores its retained registry identity, including a user-renamed ID.
Settings changes activate the selected eight identities and remove prior ones
from the active state machine; their registry records and recorded history remain.
They may appear unavailable in HA while inactive. No every-fuel/state catalogue is
created. Registry records accumulate only for combinations actually selected.
User-disabled entities stay disabled. Do not delete an inactive registry record
if you want its user name/ID preserved, or assign its ID to another measurement.

Fuel Price Extremes currently supports jurisdiction boundaries only: AU, NSW, ACT,
TAS, QLD, VIC, WA, SA or NT. It does not accept an origin, location radius or
custom area polygon, and never reads the interactive search origin/radius.
Coverage and winning station may vary within that fixed scope; missing provider
coverage is disclosed and does not redefine the requested boundary. Any future
custom geographic boundary must enter the identity. Area monitors and fixed
station Favourites are separate entity families, not statewide extrema slots.

Settings → Manage Sources controls activation; viewing filters do not change
configured identities. The active combined pair can include eligible current,
daily and delayed observations, and retains the winning observation's temporal
classification. Earlier separate temporal-class sensors are retired and remain
disabled. Old evaluation results cannot be published under a new fuel/area identity.

**Dev59+ux2 compatibility correction:** Dev58 and the first Dev59 candidate used
mutable temporal/role slots. Their registry entries are retired (disabled by the
integration) and their IDs reserved. Their existing Recorder samples are kept
untouched, never copied to a new series or inferred to belong to the last saved
selection. The active combined pair has fixed fuel and area identity.
Do not rename an old slot/statistic ID onto a new fixed entity ID: HA can move
statistics when an entity ID is renamed. See the official
[long-term statistics guide](https://www.home-assistant.io/docs/configuration/long-term-statistics/).
Legacy series may already contain mixed selections; this build cannot separate
them without trustworthy historical configuration evidence. Update dashboards
and automations to the new fixed identities after reviewing the old series.

## Provider cache attributes

FuelCheck and independent providers share the following concise allowlist; keys
are emitted only when their source projection supplies the fact. A null acquired
time is unknown/no acquired response, not an epoch. Source-specific interpretation
and detailed validation/recovery evidence remain in Advanced and sanitised support.

| Exact key | Type / example | Meaning and absent/null interpretation |
| --- | --- | --- |
| `source_selector` | string, `NSW`, `TAS`, `QLD`, `VIC`, `WA` | Connector/source selection. |
| `source_domain` | string, `nsw-side-including-act`, `tas-side`, `QLD` | Service domain; never a whole-state coverage guarantee. |
| `coverage_complete` | boolean, `false` | Proven source-contract completeness. False does not mean that all retained prices are unusable. |
| `source_timezone` | string or null, `unknown` | Established source-event zone or unknown. Null means not established. Not the HA display timezone. |
| `acquired_utc` | aware timestamp string or null | Authoritative last original acquisition completion. |
| `credential_status` | string | `not_configured`, `configured_unvalidated`, `validated`, `invalid`; omitted if this source has no such fact. Validation is process/connection-specific, not acquisition permission. |
| `acquisition_enabled` | boolean | Local acquisition control, separate from cached-data usability and source authorisation. |
| `local_requests_remaining` | integer or operation map | Remaining original test-grant allowance. Omitted for sources with no original test grant. |
| `request_attempts` | integer or operation map | Attempts recorded against the original test grant. Omitted for sources with no original test grant. |
| `routine_requests_remaining_31d` | integer | Remaining routine slots within the effective local rolling 31-day ceiling. Omitted when routine accounting is unavailable. |
| `routine_requests_reserved_31d` | integer | Charged routine reservations in that same window, including applicable original charges carried into the routine journal. NSW, ACT and TAS share a single account. |
| `source_prices` | integer | Source price-record count before eligibility/product/geography interpretation. |
| `validated_provisional` | integer | Successfully interpreted provisional subset. It need not equal source_prices: rejected records, unmapped products and join/field issues are separately diagnosed. |
| `stations` | integer | Source station-reference count; not a count of stations with an eligible selected fuel. |
| `fetch_status` | string | Last source processing/acquisition outcome, retained separately from cache usability. This remains technical evidence; its complete implementation vocabulary is indexed below. |
| `compliance_status` | string, `use_not_cleared` | Present when declared use restrictions prevent display. Missing does not establish blanket legal clearance. |

Removed ordinary attributes: `acquisition_age_seconds`, `availability`,
`client_context`, `credentials_configured`, `credentials_validated`,
`legacy_acquisition_enabled`, `validation_evidence`, `source_timezone_interpretation`,
`verified_canonical_prices` and duplicated implementation/grant flags. The old
verified-canonical count was always zero for FuelCheck's provisional projection;
it did not report missing data. The old `availability: unknown` concerned stock,
not download success. Detailed source counts/rejections stay in Advanced; the
owner's private counts were not re-read or inferred from synthetic fixtures.

## Optional and historical diagnostic attributes

Saved location: `configuration_only` (boolean, always true). No coordinates or
price assertions are exposed by this entity. Updates on saved-location rename,
change, deletion or `emit_status` toggle; disabling/removing the resource removes
its entity and registry record.

Legacy NSW review: `interpretation` (string, `provisional`), `profile_version`
(string, `2`), `provider_calls` (integer, 0), `client_search_context` (string,
`request_local_only`), `verified_canonical_prices` (integer, 0). These describe the
explicit older offline profile, not normal multi-provider cache evidence.

Sealed development price attributes (optional source-row keys omitted without a
row): `station_id`, `station_name`, `provider`, `namespace` (strings),
`distance_km` (number, km), `source_changed_at` (original timestamp string),
`acquired_at` (aware acquisition string); always `development_only` (true),
`mode` (`historical` or `current`), `as_of` (aware string or null), `historical`
(boolean), `current_as_of_cache_state` and `cache_state` (fresh/stale/expired/
future_acquisition/unavailable), `temporal_class` (`delayed`), `ranking`
(`nearest`/`cheapest`), `rank` (integer 1–5), `result_status` (`delayed_price` or
`no_eligible_match`), `snapshot_manifest_sha256` (64-character SHA or null),
`coverage_complete` (false). Example rank 1 refers to a moving rank slot, not a
fixed Favourite. Historical mode does not claim a current purchasable price.

Sealed development status attributes: `development_only` (true), plus available
keys `mode`, `outcome`, `cache_state`, `current_as_of_cache_state` (string
vocabularies above), `as_of`, `acquired_at` (aware timestamp strings),
`snapshot_manifest_sha256` (64-character string), `eligible_in_radius` (integer).
Missing keys mean no such evidence was loaded. Wall-clock seconds and bulk
checkpoint/coordinate data are deliberately excluded from normal HA attributes.
These developer sources reevaluate locally each second; they never poll a source.

## Update, removal, expiry and recovery

Native price monitoring evaluates locally every minute and on provider/config
signals. Signals are coalesced; writes and evaluations share the coordinator lock.
Saved monitor/Favourite mutations validate and confirm the atomic Store write
before publication. Failed persistence is reported, never an implied successful
save. Unload stops queued work, drains evaluations and pending entity removals, and prevents listener publication. Rapid statistics OFF/ON retains or recreates an entity only after any old removal completes, preventing duplicate unique IDs and orphaned registry entries.
A restarted installation reloads version-1 monitor configuration/history and
recomputes from eligible retained data. No usable price is restored from an old
HA sensor state. Monitor/Favourite deletion removes the live entity and registry
record; historical Recorder retention remains HA's responsibility. Removing a
Favourite deletes its active FPA history by the existing user-confirmed action.

Provider cache sensors refresh on a shared local source signal or minute timer.
Their projections run off the event loop, share bounded read work and reject a
late result after removal or runtime replacement. Unload cancels their refresh
task. Timed display deadlines are checked when sensor properties are evaluated;
HA state publication follows the coordinator's minute/signal cadence. There is
no real-time stock guarantee between provider reports.

Favourite history records genuine changed acquired observations and explicit
gaps; it does not interpolate or add one sample per UI opening. Retention is 28
or 90 days and at most 4,096 changes/gaps per Favourite. Background browser history
preparation does not update native sensors or Recorder; those run without Stats.

The inherited Dev60 coordinator prepares station rows for saved Favourites and
enabled native extrema sensors. A view-only extrema selection uses an explicit
browser preview and does not cause an idle background scan. This preparation
change preserves entity identifiers, price eligibility, stored settings and
Recorder identity. Dev62 re-reviewed the coordinator against the entity schema.


## Availability and time: distinct concepts

Consumer source classifications are `reported_available`, `reported_unavailable`,
`not_provided`, `unknown`. VIC's admitted consumer `isAvailable` must be true;
false records are excluded from ordinary rankings by existing admission. QLD's
documented 9999 sentinel is excluded by existing price processing. Dev59 reads
these explicit retained reports for an affected saved Favourite and displays
**Fuel reported unavailable** while preserving its identity and recording a gap.
No numeric unavailable sentinel becomes a price. Other fuels remain independent.
FuelCheck consumer fields and WA RSS do not provide an admitted stock assertion;
normal rows use **Not provided by data source** semantically and no repetitive
per-card warning. No retailer-facing field is assumed to exist in these feeds.
Unknown does not mean unavailable. HA `unavailable` means no usable entity data.

Price last changed/reported, effective period, acquisition completion and retained
eligibility are different facts. FuelCheck's old source-local text remains raw;
the separately documented UTC inference is not provider confirmation. In
particular a price changed on 26 October can still be valid in a newly acquired
11 November response. Eligibility uses the existing provider-specific acquired
age and temporal rules, not arbitrary last-change age. VIC remains delayed.

## Dev58 → Dev59 corrections and safe cleanup

| Before | After / consequence |
| --- | --- |
| `eligible_by_review_policy`, `acquired_cache` primary state | Shared partial/ready vocabulary; review-policy data stays usable. |
| `missing` | no_data or not_configured, based on actual connection evidence. |
| Repeated fuel in monitor friendly name | One fuel label; numeric state/unique ID retained. |
| Favourite Observed Price | Price; fixed `:observed` unique ID retained to preserve entity/Recorder continuity. |
| Changing acquisition age attribute | Authoritative acquired_utc only; no redundant age churn. |
| Original acquisition timestamp entity | Equivalent timestamp remains on cache sensor; redundant registry record retired. |
| Bulk diagnostic attributes | Concise status/measurement attributes; Advanced keeps the detailed evidence. |
| Three extrema temporal groups | Four groups, including generic delayed; still opt-in and one fuel/area selection. |
| Mutable temporal/role statistics slots (Dev58 / Dev59+ux1) | Dev59+ux2 fixes fuel/scope/class/role identity. Separate new Recorder IDs; legacy histories retained without relabelling. Switching back restores the registered fixed identity. |

Do not edit `.storage` manually. After an authorised backup/installation/restart,
review Settings → Devices & services → Entities filtered to FPA. Existing
Favourite IDs may still contain `observed_price` or an old station brand. HA IDs
are persistent registry handles, not refreshed source truth. Use each entity's
settings to rename its ID if desired, then update dashboard/automation references;
retain the unique ID and entity rather than deleting/recreating it for cosmetics.
An edited Favourite label is user configuration, so it is not silently replaced by
a provider station rename. Its station_name attribute remains the current source
name. Review legacy aliases individually before hiding unused ones.

Rollback to the complete Dev58 component with the saved backup; leave provider
journals, originals and version-1 monitor storage intact. Dev58 recreates its
retired timestamp registry entries on normal setup. The Dev59 generic-delayed
extrema entities are absent in Dev58; check references to them. No stored-data
schema migration is required. Fixed-identity registry records remain reserved;
legacy mutable slots stay disabled on rollback. Do not re-enable them for
continued statistics: earlier code can mix selections again. Restore a full
pre-upgrade backup only if the exact earlier registry representation is needed.
See installation/rollback.

## Practical usage

Use [the verified dashboard YAML](user/fpa_entity_verification.yaml) after mapping
the disposable entity IDs to your installation. A price threshold condition can
use `numeric_state` below `1.80`; require the sensor to be neither unknown nor
unavailable before announcing a recommendation. A template for download age can
calculate `(now() - as_datetime(state_attr('sensor.fpa_qld_status','acquired_utc')))`
when the attribute is present, without storing a changing age on every entity.
For provider attention, trigger on `error` or `blocked`; `partial` is normal for
incomplete but usable covered data and does not mean provider failure.

Reference maintenance is mandatory in AGENTS.md. The Dev59 documentation tests
check the implemented family inventory, attribute keys and cache vocabulary;
registry/state evidence is recorded in the verification report.
Focused identity checks also use a disposable native Recorder SQLite worker:
U91 → Premium Diesel → U91 creates two statistic IDs and retains separate hourly
fixture samples. These hourly values are authored fixtures imported through the
native Recorder API, not a claim of elapsed-time aggregation or owner HAOS data.

Official naming and statistics references reviewed on 11 November 2026:
[entity naming](https://contributors.home-assistant.io/core/entities/naming/),
[sensor metadata](https://developers.home-assistant.io/docs/core/entity/sensor/),
[Recorder](https://www.home-assistant.io/integrations/recorder/).

## Dev63 review and remaining physical evidence

The native class, unique-ID, entity-ID, state-class, unit, availability and
attribute contracts above remain unchanged. The UI now selects one overall
Lowest/Highest pair from the eligible temporal groups. No combined HA entities
are introduced; current/daily/delayed series remain separate. No registry,
Recorder or provider identity is renamed, deleted or migrated.

For NSW Premium Diesel, eight configured extrema identities are expected. Classes
without an eligible row are unavailable. NSW does not supply VIC's 24-hour-delayed
observations or a daily-locked series. These are applicability explanations, not
an independently verified inventory of the owner's six unavailable entities.
The owner's current registry/state snapshot is unavailable locally. The source
inventory and disposable native tests cannot identify owner-specific orphans.

An optional combined pair or multiple fixed scopes would add new measurement
identities and Recorder load. Neither is necessary for the approved UI correction;
both remain proposal-only. Additional station-coordinate/address sensor attributes
are not added: the existing schema remains stable, while the UI gets a separate
verified coordinate projection for Favourite origins independent of fuel price.

New Favourite history gaps require explicit retained fuel-unavailable evidence.
An expired cache or refresh interruption does not prove pump unavailability.
Legacy gap records remain untouched and their missing original cause is not
invented. The history UI labels them as recorded gaps with an unestablished cause.
This changes future observation recording, not native sensor availability or
existing Recorder samples. UTC/source-machine attributes remain exact.

## VIC metadata reconciliation development

Station names and recognised brands follow the approved provider metadata
precedence while stable consumer station/fuel identities retain existing
favourite and monitoring associations. Change provenance and watermarks live
in the private coherent-cache pointer. The source sensor reports acquisition,
validation, exclusion and publication facts. The approved
[UI-05A awareness presentation](development/ARCHITECTURE.md)
is part of consolidated Dev73 UI implementation.

## Dev73 naming and mapping

Dev73 simplifies generated entity IDs and names under HA-ENTITY-01 while retaining
internal unique IDs and semantic temporal distinctions. The complete generated
mapping, custom-ID/collision handling and rollback implications are recorded in
[Dev73 entity naming](development/DEV73_ENTITY_NAMING.md). Historical examples
above describe their original build checkpoints.


## v0.2.0b4 combined extrema transition

This section supersedes the historical temporal-extrema arrangement above.
Only two combined extrema are activated. Unique IDs are
`fpa-monitor:{resource}:statistics:v2:{area}:{fuel}:combined:{lowest|highest}`;
entity IDs are `sensor.fpa_{area}_{fuel}_combined_{lowest|highest}_price`.
All earlier current/daily/delayed entries retain exact IDs and historical samples
and become disabled by integration unless already disabled by the user. They are
not repurposed. No Recorder migration, data deletion or history merge occurs.
A rollback to b3 requires owner review/re-enabling of earlier temporal entities;
it does not convert combined observations into current-only observations.

Combined `temporal_class` describes the winner, not a fixed class. When no winner
exists, `measurement_scope: combined` identifies the measurement; status is
`no_eligible_price`, `evaluation_unavailable` or `selection_inactive`. Winning
station jurisdiction is separate from configured `jurisdiction`; address/suburb,
source link, source/acquisition/effective times, display deadline and freshness
metadata are exposed when provided. No suburb or timestamp is invented.
`matches` is the eligible count at the existing evaluation; represented coverage
remains qualified/incomplete. Prices use AUD/L, measurement and precision 3.
WA daily and VIC 24h delayed prices participate with their original notices and
labels. The scope includes only the owner's normal local HA measurement history,
not a separate WA observation archive or dataset retention permission.


See the [v0.2.0b4 release notes](releases/v0.2.0b4.md) for exact new/retired
entity naming, automatic retirement, reference changes and rollback.

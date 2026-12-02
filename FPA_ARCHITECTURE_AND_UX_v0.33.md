# FPA Architecture and UX - v0.33

Decision date: 7 October 2026.

> Subsequent document control, 8 October 2026: v0.36 freezes the
> FuelCheck Provider Client Contract WIP v0.1.
> This resolves the historical pending-WIP-contract wording below. Production binding/evidence gates remain open;
> release responsibilities and actual implementation remain subject to the controlled contract and later work.

Status: **APPROVED ARCHITECTURE; IMPLEMENTATION PENDING**. This document records the approved
station-identity/client-boundary and UX/product direction. It does not claim implementation or provider release
clearance. Decisions [C-256 through C-262](ARCHITECTURE_DECISIONS.md#c-256---canonical-station-identity-separates-native-namespace-from-geography)
are the decision record. Provider authority evidence is recorded separately in
the v0.33 authority update.

## Canonical station identity

The approved conceptual identity is `NativeStationId(provider, native_namespace, raw_id)`.

- `provider` identifies the provider family.
- `native_namespace` identifies the provider's native station-ID namespace. It is **not geographic jurisdiction**.
- `raw_id` preserves the native identifier losslessly, including significant formatting such as leading zeroes.
- Geographic jurisdiction remains separate metadata; an acquisition selector remains a separate request concern.
- `(provider, code)` is insufficient; `(provider, jurisdiction, code)` is rejected as the canonical replacement.
- FPA must not silently invent a namespace from geography, a selector, or the endpoint used.
- Unresolved or ambiguous identity is quarantined rather than admitted into canonical state. Quarantine cannot
  establish absence or justify destructive reconciliation.

The structured model is approved. Exact FuelCheck namespace vocabulary remains evidence-driven. ACT remains its
own geographic jurisdiction within the FuelCheck provider family, but its native FuelCheck namespace is
**UNRESOLVED**. Verified Canberra nearby acquisition and the lack of a required nearby state selector do not resolve
that namespace. C-115's architecture-closure statement applies to provider-family routing, not all identity questions.

Current provider-plus-ID keys and persisted representations are an implementation baseline, not the approved final
identity contract. NativeStationId migration, unique-ID compatibility and persistence migration require later work.
Neither a serialized identity format nor schema-2 persistence is implemented by this decision.

## FuelCheck client boundary

Preferred production dependency direction:

`FuelCheck API -> maintained shared FuelCheck client -> one FPA FuelCheck adapter -> FPA Core/runtime/repository/search -> Home Assistant`

Client maintenance intent: **PROVISIONALLY AGREED**.

Chris has indicated willingness for the client to evolve into the shared dependency for the new integration.
Backward compatibility with the old 0.0.1 client does not need to be preserved indefinitely. The exact WIP client
contract, release/version responsibilities and compatibility policy still need to be documented. Maintenance intent
itself is not unresolved. This account is based on the user's supplied summary of Chris's two recent emails; the
original messages, their exact dates and a pinned client revision were not supplied with this documentation update.

| Maintained external client owns | FPA owns |
|---|---|
| OAuth and token handling | Canonical models and namespace resolution |
| aiohttp/session mechanics | Jurisdiction preservation and canonical product mapping |
| Endpoint serialization and native DTO parsing | Completeness, authoritative scope and provenance |
| Provider-native errors | Translation into FPA errors, freshness and fallback |
| Verified incremental mechanics, if later enabled | Geometry, search/ranking and canonical persistence |
| Provider transport behavior under the agreed contract | HA-facing behavior and shared runtime coordination |

The FPA adapter translates the native client contract into FPA semantics; the client does not define the canonical
domain. This refines C-010 and C-141 through C-144. It does not relocate provider-specific rules into generic Core or
permit entity-level provider calls. Existing in-repository FuelCheck transport/authentication is not evidence that
the external-client integration has already been completed.

## /prices/new evidence gate

Status: **MAINTAINER-REPORTED / REPEATABLE VERIFICATION PENDING**.

Chris, the client maintainer, reports that NSW and TAS have independent `/prices/new` cursors while using the same
API key. His updated `getprices.py -s <state>` work and cache work support separate state acquisition. This is
meaningful maintainer/implementation evidence, not UNKNOWN behavior. It is not yet sufficient for FPA to depend on
independent cursor semantics in production.

A reproducible regression/interaction test must cover:

1. NSW -> TAS ordering;
2. TAS -> NSW ordering;
3. interaction with full `/prices` requests;
4. separate client instances using the same API key;
5. lost response and recovery;
6. relevant provider-day rollover, documenting whether and how that boundary applies.

Initial FPA production use keeps incrementals **disabled/gated**. Existing lifecycle fixtures do not close this gate.
C-086 through C-091 retain their baseline/recovery rationale, but their provider/API-key/day wording does not prove
one shared NSW/TAS cursor. The v0.3 statement that normal same-day polling uses `/prices/new` is historical
implementation behavior, superseded as initial production direction by C-258. Increments remain upsert-only;
absence from them never establishes deletion, closure or product unavailability.

## Product/UX principles

1. Explicit user intent determines HA entities and permanent history.
2. Station discovery does not automatically create HA entities.
3. Saved Locations and Favourite Stations are durable resources.
4. Ranked-output identity survives winning-station changes.
5. Geography determines provider relevance.
6. Provider enabled, relevant, available, queried and contributed are distinct states.
7. Missing relevant provider coverage remains visible.
8. Selected fuel prices are ordinary numeric HA sensors.
9. Critical numeric/history data must not exist only in arbitrary attributes.
10. FPA semantic history is opt-in and attached to durable resources.
11. Renaming changes presentation, not identity.
12. One shared acquisition may serve many outputs.
13. Configuration remains editable through normal HA flows.

## Saved Locations

A Saved Location has an opaque stable FPA ID, a mutable nickname/alias, a fixed coordinate definition in v1, a
configurable radius, preferred canonical fuels, selectable ranked outputs and optional market-history tracking.
Provider relevance is derived dynamically from its geography, not stored as a permanently fixed source selection.

V1 coordinate inputs are:

- an HA map/location selector;
- manual latitude/longitude;
- HA Home as a one-time coordinate copy;
- optionally, an existing HA Zone as a one-time coordinate copy.

Home/Zone import does not imply a live reference. Fixed coordinates can be deliberately edited through normal
configuration flows; the resource ID is not derived from coordinates or its alias. Live person/device-tracker/mobile
positions and route corridors are future-only. The existing arbitrary-origin geometry primitive remains useful
without committing the v1 product to those future inputs.

## Favourite Stations

A Favourite Station is a durable user resource referencing canonical structured station identity. It may have an
alias and must have at least one explicitly selected monitored canonical fuel. Preferred available fuels may seed
the selection, as in v0.28; the user confirms the selection and FPA must not auto-monitor every fuel. If none of the
preferred fuels is available at creation, the user chooses a fuel rather than FPA selecting an arbitrary one.

Metadata changes and provider outages preserve the resource. A selected fuel remains selected while temporarily
unavailable. Permanent closure requires reliable evidence; missing price rows do not establish closure or remove a
favourite. This extends v0.28 without restoring the withdrawn v0.27 bookmark-only model. Numerical resource limits
remain provisional pending benchmarking.

## Ranked outputs

Ranked Search Output identity is **Saved Location ID + canonical fuel + rank**. A rank entity survives winning-station
changes, and its price history describes that rank rather than one permanently fixed station. Winner identity remains
available as context. Renaming the location or changing a station's metadata does not re-key the output.

One result by default when ranking is enabled, and one-to-three ranks in the initial UI, are acceptable **v1
presentation choices only**. Three is not an architectural, provider or permanent product limit. Discovery does not
automatically expand the entity set. Exact HA unique-ID serialization is not frozen here.

## Provider relevance

Use the established local geometry contract to determine which provider jurisdictions intersect the search area.
The search centre alone, a user's global provider selection or returned stations do not determine relevance.

Keep these facts distinguishable:

- enabled: the user has enabled the provider;
- relevant: geography makes it material to coverage;
- available: its access/readiness/operational condition permits use;
- queried: this operation attempted acquisition from it;
- contributed: an explicitly admitted live or cached result contributes usable data.

These conceptual states do not prescribe a new runtime enum. An enabled provider can be irrelevant; a relevant
provider can be unconfigured or unavailable; an attempted query need not contribute. Cached contribution retains
its source/freshness and fallback qualification. Missing relevant coverage stays visible and weakens claims rather
than erasing useful results. One acquisition may serve many locations, favourites and ranked outputs.

## HA entity model

The approved direction is:

- one numeric price sensor per selected Favourite Station fuel;
- selected numeric ranked-price sensors;
- Saved Location summary/status;
- Favourite Station status;
- provider diagnostics disabled by default;
- no entity per transient discovered station.

Pump prices use ordinary measurement semantics, not accumulated totals. A missing price must never become zero;
v0.32's acceptance of genuine finite zero is not permission to synthesize zero for missing data. HA availability and
presentation remain HA-layer responsibilities. Critical numeric/history information must not be available only in
arbitrary attributes. Exact entity classes, config-entry layout and other HA implementation details are not frozen.

Aliases remain presentation metadata under v0.26. Changes preserve resource/entity identity, history and automation
references, and FPA respects HA entity-registry name customizations. Reconfigure/Options flows must allow established
resources and selections to be edited without deleting/recreating them merely to rename or reconfigure them.

## Transient search

Transient search should be exposed through a response-returning action/service. It can inspect and rank many
stations without creating favourite resources, permanent entities or FPA semantic history for the discovered set.
Search consumes shared acquisition/cache data and reports completeness and freshness under the existing Core rules.

### Comparative lessons and configuration references

The supplied ha-fuelprices comparison informs these concise architectural lessons: an integration-owned area is
useful; acquisition can be shared; transient/action-based search is useful; global source selection can become
disconnected from geography; one entity per discovered station makes cardinality follow discovery rather than user
intent; and carrying other fuel prices mainly as attributes limits normal sensor/history use. FPA therefore
explicitly selects persistent outputs. These are design lessons, not a general evaluation of that integration.
See its [project](https://github.com/pantherale0/ha-fuelprices) and
[station-search action](https://pantherale0.github.io/ha-fuelprices/services/find_fuel_station/).

Useful HA references are
[ElevenLabs TTS](https://github.com/home-assistant/core/blob/dev/homeassistant/components/elevenlabs/config_flow.py)
for progressive dynamic choices and readable labels,
[GeoJSON Events](https://github.com/home-assistant/core/blob/dev/homeassistant/components/geo_json_events/config_flow.py)
for map/location plus radius selection, and
[HA reconfigure guidance](https://developers.home-assistant.io/docs/core/integration/config_flow/#reconfigure)
for editable established resources. These illustrate interaction patterns; FPA is not committed to copying their
implementations. The upstream dev-branch examples may evolve.

## Hybrid Recorder/FPA history

The approved architecture is hybrid:

- HA Recorder continues to record exposed entities according to the user's HA configuration.
- Optional FPA-owned semantic history preserves domain information Recorder cannot reliably retain.

FPA semantic history is **opt-in and off initially**, attached only to durable resources. This default does not
disable or override the user's Recorder configuration. History for every transient discovered station is explicitly
excluded. Permanent history means intentional resource-associated history, not a promise of indefinite retention.

Keep three concerns separate:

1. durable user configuration: resource identities, aliases, coordinates and explicit selections;
2. replaceable provider/runtime cache: acquired data and runtime/recovery state;
3. semantic historical data: opted-in observations and market snapshots with domain context.

The existing acquisition checkpoint addresses crash consistency; it is not the approved history-storage engine.
No physical history-storage engine or retention duration is approved. Design must allow later descriptive and
potential predictive work, but no predictive "best day to buy" functionality is promised or approved.

## Favourite Station history

For opted-in Favourite Stations and selected fuels, history should conceptually retain sufficient price/time and
source/availability/freshness context for trends, volatility, recent high/low, cycle analysis, and cheap/expensive
assessment relative to recent history. Later best-time/day analysis remains possible future work, not an approved
prediction feature. An outage or missing observation must not be represented as a zero-price sample.

## Saved Location market history

For opted-in Saved Locations, compact market snapshots should conceptually support:

- lowest qualifying price and winning structured station identity;
- median, and high/spread where meaningful;
- number of qualifying stations;
- completeness and contributing providers;
- source and freshness context;
- optionally, bounded top-N detail.

These are market summaries for the resource's fuel/search context, not full price histories for all discovered
stations. Winner changes are expected and must remain interpretable without changing ranked-output identity.

## Unresolved gates and implementation boundary

Open gates include exact native namespace evidence (especially ACT), lossless client DTO identity handling, the WIP
client/release/compatibility contract, repeatable cursor interaction tests, provider freshness/operational evidence,
and history engine/retention design. Maintenance intent is provisionally agreed and cursor independence is
maintainer-reported; neither should be relabelled simply unknown.

Documentation approval does **not** implement NativeStationId migration, schema-2 persistence, the external client,
ACT namespace resolution, verified cursor behavior, durable Saved Locations, HA entity/config flows or FPA semantic
history storage. See the v0.33 milestone for sequencing and implementation gaps.

All [v0.32 Core invariants](FPA_CORE_CONFORMANCE_HARDENING_v0.32.md) remain in force: explicit completeness,
scope/record consistency, jurisdiction/product-scoped price reconciliation with station retention, upsert-only
partial/geographic/incremental acquisitions, conservative quarantine/unknown-membership handling and finite prices.
No provider policy, lifecycle threshold or release gate is silently changed by these architecture decisions.

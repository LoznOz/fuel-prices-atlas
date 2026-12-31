# One place to find, compare and monitor fuel prices

Product and Architecture Overview

Dev9 tester prerelease · v0.2.0b7

Product and architecture reference for the Dev9 tester prerelease. Synthetic checks support testing; real-world storage savings and complete physical-device acceptance remain outstanding.

## 1. Introduction and design intent

Fuel Prices Atlas (FPA) brings fuel prices from multiple fuel price services, initially Australian, into a single Home Assistant integration.

FPA seeks to address the geographical limitations of individual state-based fuel price integrations and applications. For example, someone travelling interstate or living near a state border may otherwise need to use multiple integrations or applications to find and compare fuel prices.

FPA takes this capability further by allowing users to find the cheapest or nearest fuel stations around a chosen location, regardless of state or territory boundaries, by combining available fuel prices from multiple configured providers into a single set of search results.

Its broader objective is to provide a single fuel price integration that Home Assistant users across Australia can use, rather than requiring separate integrations for individual states and territories.

FPA has been designed to provide two complementary ways of accessing and using fuel price information:

- **Home Assistant sensors** — allowing users to incorporate fuel prices into their existing dashboards, monitoring, notifications and automations.
- **The dedicated FPA interface** — providing additional capabilities for interactive fuel searches, price comparisons, location selection, favourite stations, price history, statistics and navigation to fuel stations.

Users can choose either approach or use both, depending on their individual needs.

The architecture is intended to support future expansion to fuel price providers in other countries, while its current implementation focuses on Australia. International measurement independence is an existing FPA design requirement, encompassing currencies, fuel volume, price scales and distance conventions, rather than a new feature associated with adding overseas providers.

Supported HA sensors can be used without keeping the FPA interface open. Some configuration remains in the FPA interface. Full native and physical journey coverage remains to be verified.

## 2. What FPA offers today:

```mermaid
flowchart TD
  P["Configured fuel price providers<br/>NSW / ACT / TAS · QLD · VIC · WA · NT"] --> H["Your Home Assistant installation<br/>Fuel Prices Atlas"]
  H --> S["Home Assistant sensors<br/>Dashboards · monitors · automations"]
  H --> U["FPA interface<br/>Search · locations · favourites · statistics · directions"]
  S --> D["Computer · tablet · phone"]
  U --> D
```

*Figure 1 — FPA conceptual overview. South Australia has not yet been implemented because the provider’s current access arrangements direct personal users to business-use terms, including reporting and audit obligations that a developer or individual HA user cannot reasonably fulfil for other independent installations. The provider recognises personal and business users; FPA has requested appropriate personal-use terms or written variations. Implementation remains pending acceptable written authority.*

### Use your own HA dashboards

Monitor the cheapest and nearest fuel stations around Home or another configured monitoring location. Add supported favourite prices and lowest/highest price sensors to dashboards, notifications and automations.

### Explore fuel prices with FPA's UI for desktop, tablet or phone

Choose a fuel, location and search distance; compare prices and distances; save places and favourites; view supported price history and statistics; open directions to a station.

Using the dedicated FPA interface, users can search around their Home location, a saved place, their current device location or any geographical point selected interactively on the map. Fixed monitoring locations remain independent of interactive searches.

### Principal features

- **Geographical fuel price statistics:** identify the lowest and highest available prices for a selected fuel across a state or territory, or combined configured Australian coverage, with station, location, source and timing information. Use these results in FPA or supported HA sensors.
- **Data quality and integrity:** FPA checks station identities, locations, fuel classifications, price values and publication timing before making information available for comparison and monitoring.
- **Fuel availability awareness:** where providers supply explicit availability information, FPA excludes prices for fuels reported as unavailable at individual stations, helping avoid unnecessary journeys.
- **Independent provider update controls:** enable the services relevant to your needs and pause others while retaining their configuration.

### Provider compliance by design

FPA runs within your own Home Assistant installation. Its architecture deliberately accommodates individual service provider conditions of use, including personal, non-commercial use requirements. FPA records applicable user acknowledgements, tracks API and RSS requests, and implements source-specific controls and notices based on the recorded provider decisions. It does not establish that every intended use, retention right or provider condition is cleared. Operational safeguards help prevent unauthorised or excessive requests. This supports responsible use of the valuable services supplied by fuel price providers.

### Using FPA away from home

With secure remote access to Home Assistant, smartphones and tablets provide access to the same locally maintained fuel price information while travelling. Search near your current device location, Home, a saved place or a point selected on the map; compare prices around destinations and planned refuelling stops across configured regions. Obtain directions to a selected fuel station using Google Maps, Waze or Apple Maps where supported, directly from the FPA station listing with a single tap of its directions arrow. Searching from your current device location requires a secure HTTPS connection to Home Assistant and permission to access your device’s geographical location. See [Using your current location in FPA](https://github.com/LoznOz/fuel-prices-atlas/blob/main/docs/user/FIND_FUEL.md#map-selection) for further information.

#### Secure remote access

- [Home Assistant Link](https://www.home-assistant.io/link/): integrated subscription-based remote access; see the [remote access setup guide](https://support.nabucasa.com/hc/en-us/articles/26474279202973-Enabling-remote-access-to-Home-Assistant).
- [Tailscale](https://tailscale.com/): one possible secure remote-access option. Individual configurations and devices should be tested by their users.
- [HA remote access documentation](https://www.home-assistant.io/docs/configuration/remote/), [securing your installation](https://www.home-assistant.io/docs/configuration/securing/) and [HA Companion apps](https://companion.home-assistant.io/).

Native HA entities and centralised processing also provide a foundation for potential future use through Apple CarPlay, Android Auto, Apple Watch and Wear OS devices. Selected prices, alerts and refuelling assistance are possible areas to investigate using existing HA capabilities. Platform support, safe in-vehicle interaction and development effort require assessment.

## 3. How FPA works

### A. Setup and configuration

Install the offered tester version using its accompanying installation instructions, restart Home Assistant and add Fuel Prices Atlas. Configure Home, your preferred fuel and the providers you want to use. Enter credentials where required and review the applicable source conditions.

**Provider updates begin off for new connections.** Enable each provider explicitly when ready. Saving credentials alone does not validate access or start routine downloads. Prices appear after successful acquisition and validation; some providers require several requests.

Manage updates in FPA’s source settings. Pausing a provider retains its configuration; existing eligible data may remain available until it expires. Use the installation and configuration guides matching the offered version for exact steps. Keep pre-releases enabled in Marketplace to receive applicable test updates.

#### Preserve configuration

FPA’s portable settings export helps transfer supported preferences. Credentials, provider request journals and holds, source data and Recorder are not included. Use a full HA backup for broader recovery.

### B. FPA in operation

```mermaid
flowchart TD
  A["1. Obtain authorised provider data"] --> B["2. Check and combine"]
  B --> C["3. Store eligible data locally"]
  C --> D["4. Search, compare and monitor"]
  D --> E["Home Assistant sensors"]
  D --> F["FPA interface"]
```

*Figure 2 — Functional data flow. Provider downloads and local searches are separate activities.*

#### 1. Obtain fuel prices

FPA retrieves updated fuel prices from each configured provider for which the user has enabled automatic updates in FPA → Settings → Manage sources. It manages request timing and frequency according to configured intervals, provider publication schedules, conditions of use and request limits. When a temporary restriction or the local request limit prevents further requests, FPA postpones them until they can resume within those restrictions. Integrity issues may require review before updates resume.

FPA also schedules updates to fuel station information, such as names, addresses, locations and fuel types, where the provider supports separate retrieval. Station information generally changes less frequently than prices. Some services return station and price information together.

Some providers require FPA to authenticate using the user's registered credentials to obtain a temporary access token. FPA reuses a valid token and obtains a replacement when required, reducing unnecessary authentication requests and respecting request limits. It manages this process automatically.

**Acquisition efficiency:** retaining data locally makes incremental downloads of changed prices or station records possible where a provider supports them. The extent to which each connector actually uses such methods, how changes and removals are reconciled, and when full refreshes are required are being verified. Connector-specific incremental retrieval and reconciliation require confirmation.

**Provider schedules and limits:** Providers use different schedules, data and access methods. Consult the current provider settings and version-matched documentation; local safeguards are not a statement of the provider’s actual allowance.

NT illustrates why a common update timer alone is insufficient: a catalogue may require several price requests in groups of up to ten, in addition to authentication and reference requests. Each batch is validated and retained as it arrives. The complete accepted cohort becomes available to users together, rather than making a partially collected territory look complete. Progress can survive a restart; an expired partial cohort is not published as fresh. NT's explicit availability flag is considered alongside the price; zero or missing fuel prices are ineligible.

#### 2. Validate and combine provider information

Providers use different station identifiers, reference structures, fuel names and codes, numerical denominations, timestamps and publication rules. FPA translates supported data into common station and price models while retaining the provider identity and original timing. For example, an NT price supplied in cents per litre is converted to AUD/L without inventing precision. Shared fuel categories allow equivalent grades to be compared; products without an established equivalent, such as NT Low Aromatic Fuel, retain their native identity rather than being forced into an incorrect category.

| Validation area | Purpose and treatment |
| --- | --- |
| Station identity and location | Check identity and reference association and use usable geographic coordinates for distance calculation. Retain provider/source identifiers so overlapping station codes cannot silently merge different outlets. Station identity conflicts can exclude affected records or require review; do not guess a missing station association. |
| Fuel and numeric price | Interpret supported fuel codes and price units according to each connector's contract. Reject malformed, missing or otherwise ineligible values under that provider's rules. Do not manufacture a zero price when fuel is unavailable. NT uses its explicit availability flag; other providers do not necessarily supply that information. |
| Time and eligibility | Distinguish original source timestamps, acquisition time, delayed publication and effective periods. Preserve original times during restart/replay. Exclude expired and not-yet-effective observations from today's comparison. |
| Completeness and integrity | Check acquisition scope, catalogue joins, response and stored-record integrity, and required batches. Isolated invalid observations can be excluded when policy permits; a material mismatch or incomplete cohort can hold publication. A successful HTTP response does not itself establish a valid dataset. |

These controls aim to allow valid observations from different sources to be compared without presenting malformed records, wrong fuel grades, misidentified stations or expired prices as usable results. Some source interpretations remain provisional; accepted records do not establish that every outlet in a region is represented. Provider-specific rules remain authoritative, rather than applying one numerical or freshness rule to all sources.

#### 3. Store and manage data locally

FPA retains several different kinds of information. They serve different purposes and should not be confused with a single historical price database. Accepted source data supplies current comparisons; durable records support validation and request accounting; user configuration defines what to monitor; and selected historical observations support favourite graphs and native HA history.

**Table 2 — Local storage and retention**

| Data | Location and form | Retention and use |
| --- | --- | --- |
| Provider responses, reference catalogues and accepted snapshots | Private FPA stores within the HA configuration directory retain source and recovery evidence. Accepted data is projected into in-memory caches and indexes. | Source-specific eligibility: FuelCheck and QLD 6 hours; VIC and NT 30 hours from acquisition; WA effective periods with a 48-hour local acquisition horizon. Eligibility is not a physical deletion deadline. Original evidence and journal records may outlive a price's eligibility. |
| Request and recovery evidence | Private provider stores and linked event records, including JSON journals and response references. | 31-day rolling local allowance; durable history supports verified accounting and interrupted-operation recovery. The 31-day accounting window determines request usage; physical retention is a separate policy. Housekeeping can remove eligible data no longer needed while retaining accounting, identity, current and uncertain evidence. Holds can delay removal; physical long-term growth remains to be measured. |
| Configuration and credentials | Native HA config entries/subentries and private HA Store data. Browser-specific preferences remain scoped to the HA user/browser. | Retained until changed or removed through supported mechanisms. Credentials are not included in FPA portable settings exports. |
| Favourite history | Bounded private HA Store records, separate from provider raw data and HA Recorder. | Up to five station/fuel favourites; 28 days by default, 90 optional; maximum 4,096 points per favourite (up to 20,480 across five). Meaningful observed changes/gaps, not invented daily samples. WA separate favourite/area history remains restricted. |
| Native sensor history | HA Recorder where enabled and included by the user's configuration. | HA's own database and retention settings; separate from FPA's favourite history. Combined extrema may include eligible WA prices under the bounded personal-use policy. |

On startup FPA verifies retained evidence, reconstructs the applicable provider state and loads accepted data into searchable structures. Subsequent accepted updates replace the active generation and invalidate affected calculations. Searches and monitoring read these local structures rather than repeatedly decoding provider responses. A restart or replay does not reset the age or effective period of a price.

#### Storage in practice

A genuinely new, empty provider store is prepared for ordinary housekeeping before its first acquisition; existing or uncertain stores are not assumed empty. Housekeeping can remove eligible data no longer needed. Stats measures known FPA storage locations on demand, with coverage and exclusions; Recorder is separate. Partial results are not totals. Measure growth over time on an actual installation.

#### Credential security and privacy

Provider credentials are entered through native HA configuration and used by the relevant connector for authentication. They are kept with HA configuration rather than embedded in FPA source or distributed with releases. The masked fields reduce accidental display, but do not themselves encrypt stored data. FPA is not a separate credential vault. The HA installation, its administrator access, filesystem and backups must therefore be protected; this document does not claim independent encryption at rest. The dedicated interface uses authenticated HA endpoints; sensitive configuration operations require administrator permissions. FPA's ordinary support export is designed to exclude credentials, connection/account identifiers, coordinates, private paths, raw provider bodies and personal logs; review it before sharing. Native diagnostics are intended to redact sensitive values; review exports before sharing. Local price use does not mean all communications are offline: acquisition contacts the configured providers and optional navigation/device location or map facilities have their own service and privacy implications.

#### Backup and restore

FPA's portable settings backup is a human-readable YAML download to the user's device. It includes saved place names and coordinates, favourite station/fuel identities and retention preferences, area monitor settings, extrema selection, applicable provider timing/personal safety preferences, default fuel/radius, and supported browser appearance/navigation/remembered-search settings. Compatible station identity metadata may also be included. Treat the file as private because it contains places and user-defined names.

The export excludes credentials, request journals, holds, source bodies, price history and Recorder. Restoring settings does not reset provider accounting. Use a full HA backup for broader recovery.

Use HA's backup facility for full recovery of HA configuration, native storage, provider journals and Recorder, selecting the appropriate data and verifying actual backup coverage and restore capability. FPA does not independently schedule a full-data backup through its portable settings function. Full HA backups can contain sensitive credentials and location information; protect access and backup encryption/recovery material according to the HA backup configuration. See the [settings backup guide](https://github.com/LoznOz/fuel-prices-atlas/blob/main/docs/user/SETTINGS_BACKUP.md).

#### 4. Search, compare and monitor

**Search:** The user selects a fuel type, search location and search radius. FPA searches locally stored fuel price information from configured providers to identify stations with valid prices for the selected fuel within the specified radius. Distances are measured in a straight line (as the crow flies) from the selected search location, rather than by actual road distance, which is usually greater. Results can cross state borders. Use Home, a saved place, current device location or an interactive map point. The station lookup function searches the locally stored catalogue by station name or address. General address or locality search is not currently offered; station lookup searches locally saved station names and addresses.

FPA is designed to accommodate the applicable regional measurement conventions and appropriate user measurement preferences. In the Australian implementation, distances and search radii are expressed in kilometres. Fuel price and distance conventions are independent: for example, US fuel prices commonly use US dollars per US gallon and distances use miles, while UK fuel prices commonly use pence per litre and distances use miles. These examples describe the established design requirement, not currently supported overseas fuel services.

**Compare:** FPA ranks matching stations by price (Cheapest) or distance (Nearest), preserving source and publication timing. Select a station to obtain directions directly from FPA using Google Maps, Waze or Apple Maps. Tomorrow's WA prices are presented separately from today's prices.

**Lowest and highest fuel prices:** FPA identifies the lowest and highest available prices for a selected fuel across eligible configured coverage for a selected state or territory, or across combined configured Australian coverage. For example, compare Premium Diesel prices across NSW or across configured Australian fuel services. Results identify the corresponding stations, locations, source and timing. They are available in FPA and through optional HA sensors for dashboards, notifications and automations. The ability to select arbitrary combinations of providers remains to be verified.

**Monitor:** Fixed area monitors use their configured fuel, radius and location to publish cheapest and nearest prices as HA entities. Favourites identify particular station and fuel combinations; supported favourite sensors and bounded history record observed changes. HA dashboards, Recorder, notifications and automations use these entities independently of interactive searches. A search with no valid match produces an unavailable sensor state where applicable, preserving the distinction between missing and actual prices. WA supports eligible on-screen favourite and area comparisons and combined lowest/highest sensors; separate persisted WA favourite/area-monitor history remains restricted under the applicable source-use policy.

Before newly downloaded information becomes available, FPA checks station identity, geographical information, price validity, fuel classifications, station-price association, timing and consistency against provider-specific rules. This reduces the risk of misleading comparisons, incorrect station identification and invalid sensor values. Where explicit fuel availability is supplied, FPA excludes prices for fuels reported as unavailable.

FPA recalculates affected monitoring results when validated prices become available or relevant settings change. Wherever practical it shares and reuses calculations across the interface, statistics and HA sensors to reduce CPU processing. Viewing a sensor or dashboard uses locally stored information without additional provider requests. Stable monitoring identities support continuity of dashboards and automations.

#### 5. Routine operations and recovery

FPA maintains a record of requests made to each provider to manage usage requirements and configured request limits. Before sending a request, FPA counts it against the configured allowance, then records its progress and outcome, including the provider response and whether the information passes validation.

If HA restarts, connectivity is lost or another interruption occurs, FPA may be unable to establish whether a provider received or processed a request. It conservatively retains that request against the allowance and may suspend further requests to the affected connection until the situation is resolved. This preserves accounting across restarts, reduces duplicate or excessive requests and protects stored information. Other independent providers continue operating and saved prices remain usable while valid.

FPA retains uncertain requests and may pause affected updates for review. Recovery depends on the provider and available evidence; not every interruption can be resolved automatically.

### Local data management and its benefits

FPA uses locally saved fuel price information within Home Assistant when you search for fuel, change your search location or view a fuel price sensor.

Fuel price service providers impose request limits or expect responsible use of their services. FPA respects these requirements by periodically retrieving and storing fuel prices locally, rather than contacting providers every time a user searches for fuel. This helps minimise demand on the valuable services provided by our fuel price data suppliers.

Locally stored information also enables extensive geographical statistics, including lowest and highest price comparisons across configured providers, without additional provider requests. It provides a foundation for incremental acquisition where supported; the actual connector behaviour is being verified.

- Respond to searches without unnecessary provider requests and the associated delays.
- Reuse retrieved data for multiple searches, monitors, sensors and users rather than download and process the same source responses for each use.
- Retain eligible prices across HA restarts and continue using them during temporary provider interruptions, subject to original expiry and source permissions.
- Retain independently acquired provider generations for comparison without needing simultaneous fresh downloads from every service.

Of note, providers publish information at different times, in different time zones and in differing formats and levels of detail. Victoria's fuel prices are delayed by 24 hours, while WA FuelWatch publishes daily prices including tomorrow's prices when available. FPA presents today's and tomorrow's prices separately, with WA effective periods determined using Western Australian local time. FPA manages time zone differences, provider publication schedules, effective periods and the validity of station and price information. Where providers supply explicit fuel availability information, FPA incorporates it into validation and selection, excluding prices for fuels reported as unavailable.

### C. Home Assistant sensors — what FPA provides and why

FPA exposes native Home Assistant sensors so that fuel price information can be used in the user's own dashboards, notifications and automations. Each price sensor supplies a numeric fuel price with its currency and fuel volume measurement unit, together with additional information (attributes) describing the result. For the current Australian implementation this is Australian dollars per litre (AUD/L). Country-independent measurement handling is a fundamental FPA design requirement; the development candidate has passed bounded international measurement engineering verification while preserving Australian sensor contracts. This has not introduced overseas fuel services. Sensors continue to update without the dedicated FPA interface being open.

| Sensor family | What it provides | Why it is useful |
| --- | --- | --- |
| **Home and named area monitors — Cheapest and Nearest** | Two prices for a selected fuel within a fixed radius of Home or a saved place: the cheapest eligible station and the nearest eligible station. | Compare price and convenience near home, work or another regular destination. |
| **Favourite station — Price** | One price sensor for each saved station-and-fuel combination (up to five). | Track a preferred station and receive a notification when its reported price falls. |
| **Lowest and highest fuel prices** | Two optional sensors for the selected fuel and jurisdiction, or combined configured Australian coverage. Current, daily and delayed prices participate, retaining their timing labels. | Compare local prices with wider geographical results and monitor changes in the lowest and highest available prices. |
| **Provider status** | Reports the condition of locally saved provider information and associated operational facts. FuelCheck has separate NSW-side (including ACT) and TAS-side status sensors under one shared connection; QLD, VIC, WA and NT have corresponding status sensors when configured. | Understand whether saved prices are usable, when they were obtained and whether a provider needs attention. |
| **Saved-location settings (optional diagnostic)** | Confirms that a saved location has been configured, when its status option is enabled. | Provides configuration confirmation rather than a fuel price or coverage measurement. |

FPA creates a Home monitor once, using the initial fuel and radius preferences, and supports up to 20 area monitors in total. Each monitor retains its own settings independently of searches made through the FPA interface. FPA creates only the price sensors needed for configured monitoring, rather than a sensor for every station.

#### Information supplied with each sensor

Price sensor attributes can identify the station and its provider-issued identifier, selected fuel, source, straight-line distance, original acquisition time, provider update time, effective period, and applicable price-delay labels and attribution. Area monitors additionally supply their radius and matching-record count; lowest/highest sensors identify the selected coverage and, when supplied, the winning station's jurisdiction, suburb and address. Provider status sensors can supply acquisition and credential status, record counts, the last download time, automatic update state and FPA's local 31-day request allowance. Attributes vary by sensor and the information available from its provider.

Prices are normally displayed to three decimal places: for example, $1.789/L is 178.9 cents/L. Where no eligible price is available, FPA reports the sensor as unavailable rather than presenting a zero price. A provider's partial status need not indicate a fault; it can indicate usable saved information without proven complete coverage.

#### Using FPA sensors

Open **Settings → Devices & services → Fuel Prices Atlas** in Home Assistant to find the entities available in your installation. Configure area monitors and favourites under FPA → Settings → Edit Locations, and optional lowest/highest sensors under Settings → Manage sources. For example, place the Home Cheapest and Nearest sensors side by side on a dashboard, or create a notification when a favourite's price drops below a chosen threshold. Include the station name in the notification and check the publication class if delayed prices are unsuitable.

FPA recalculates sensor values from locally saved eligible prices when relevant data or settings change and on its local evaluation schedule. Reading a sensor or displaying a dashboard does not request additional provider data. Numeric price sensors can use normal HA Recorder history and statistics where enabled and permitted. FPA also maintains separate bounded favourite history. Provider-specific retention conditions apply: WA combined lowest/highest sensors and ordinary HA measurement history are supported, while separate persistent WA area-monitor and favourite-history surfaces remain restricted.

Refer to the version-matched user guide for current setup and sensor attributes. Physical acceptance and some native journeys remain open.

## 4. Software architecture

### 4.1 Architectural design and software distribution

FPA is based on two complementary components: a Home Assistant integration and a reusable Python library. Its design objective is a relatively thin HA integration that delegates fuel-price domain processing and provider communications to the library. This separation is real but not yet complete; some provider-specific orchestration, admission, identity and recovery remain in the integration.

Both components are maintained by the FPA project in separate source repositories, as part of the same project. The public integration repository is [LoznOz/fuel-prices-atlas](https://github.com/LoznOz/fuel-prices-atlas); the library source repository is separately maintained and private. The separation permits independent development and testing of provider code without requiring HA, clearer responsibility boundaries, easier extension to new providers and countries, and potential reuse by other applications. It also supports the longer-term objective of possible Home Assistant Core inclusion, without implying Core compliance or acceptance.

Both components execute locally within the user's HA process. The Python library runs locally within the Home Assistant environment, working directly with the FPA integration and sharing the same installation and system resources. Each released FPA distribution bundles a specific reviewed library revision. Installing or updating FPA through Marketplace installs the matching bundled runtime; the library is not independently downloaded or updated by the user's installation. The FPA release process verifies compatibility and bundled source provenance. Users do not need separate library installation, version management or access to its private repository.

```mermaid
flowchart LR
  subgraph CURRENT["Current tester"]
    CH["Home Assistant integration<br/>Configuration · lifecycle · UI · storage wiring<br/>NT and other host responsibilities"] <--> CL["Bundled independent library<br/>FuelCheck · QLD / VIC / WA transport<br/>Models · adapters · calculations"]
    CL <--> CP["Fuel price providers"]
    CH <--> CP
  end
  subgraph FUTURE["Intended future direction"]
    FH["Home Assistant integration<br/>Configuration · entities · lifecycle · UI"] <--> FL["Independent library<br/>Reusable protocols · models · policy · calculations"]
    FL <--> FP["Fuel price providers"]
  end
```

*Figure 3 — Software responsibilities in the tester and intended future direction. The left column shows the current split, including the direct NT path; the right column shows the intended separation. This is a responsibility diagram, not an exhaustive call graph.*

### 4.2 Current implementation and next stages of development

An earlier transport boundary improvement moved shared QLD, VIC and WA HTTP request construction into the library. FuelCheck already has reusable HTTP/OAuth client and session logic. MyFuel NT still has host-side authentication and batch orchestration in the HA integration: it obtains an access token, selects groups of up to ten outlets, constructs and schedules the price requests, stages validated results and publishes a complete accepted cohort. That direct provider-facing path illustrates a remaining architectural boundary, not a problem with the NT service itself. HA-specific task lifetime and safe publication still belong in the HA layer.

**Table 3 — Software ownership and interfaces**

| Responsibility | Current tester | Next stages of development |
| --- | --- | --- |
| Provider communication and authentication | Library FuelCheck client and shared QLD/VIC/WA transport; HA supplies runtime transport/session and owns NT protocol work. | Library owns reusable request construction, protocol and authentication mechanics; HA owns credential configuration, session/task lifetime and platform integration. |
| Scheduling and acquisition | HA runtime coordinates provider schedules, acquisition, recovery and active ownership, with shared library primitives. | Reusable provider policies and decisions in library; HA timers, lifecycle coordination and publication remain HA-owned. |
| Models and admission | Shared library types and decoders; HA snapshot modules add source-specific admission, identity and coordination. | Move justified reusable validation, normalization and eligibility rules to one authoritative implementation below HA. |
| Search and monitoring | Shared calculation and geometry helpers; HA consumer and monitoring modules assemble eligible results and project entities. | Reusable domain queries, rankings and monitor computations in library; HA manages settings, entity identities and publication. |
| Persistence and recovery | Library primitives plus integration composition of private journals, source snapshots and HA Store-backed settings/history. | Reusable transaction and recovery rules in library; HA provides storage wiring, ownership and access. Preserve existing formats unless a separately justified change is needed. |
| HA lifecycle and presentation | Native configuration, entity platform, authenticated HTTP views, permissions, Recorder integration and dedicated JavaScript panel. | Retain HA ownership. Native configuration and dedicated UI should use the same underlying settings and operations. |

### 4.3 Component interaction and data architecture

Native HA configuration flows establish provider connections and user preferences. The integration supplies the library and provider runtime with the necessary credentials, storage access and HTTP session, and manages tasks using HA lifecycle facilities. The library provides provider definitions, request construction, data models, decoders and reusable calculations. This separation allows provider-specific behaviour to be tested independently while HA retains responsibility for configuration, permissions and task lifetime.

FPA's architecture is progressively evolving towards a consistent interface between the integration and shared library. The objective is to simplify component communication, establish clear responsibilities and support future providers. Common functionality will be shared wherever practical, reducing duplication and improving maintainability and independent testing. The choice of a uniform application client will be assessed against these objectives and individual provider requirements.

When an update is due, FPA checks that the connection is enabled, the applicable conditions have been accepted, request spacing and allowance permit the operation, and the running task still belongs to the active integration. It then invokes the provider's communication mechanism. The returned information is decoded and checked against that provider's rules. Once the required data has been validated, FPA stores the accepted dataset and makes it available through the local cache. This boundary protects searches and sensors from partial or invalid updates.

The dedicated interface submits search preferences and configuration actions through authenticated HA interfaces. Native HA entities and the dedicated interface use the same underlying local information and reusable calculations. This supports consistent results, avoids repeated requests and permits different devices and dashboards to consume the same information. HA manages sensor publication and history through its own entity and Recorder facilities.

```mermaid
flowchart TD
  N["Native HA configuration, entities and Recorder"] <--> H["Integration runtime<br/>Scheduling · task ownership · consumer coordination"]
  U["Dedicated FPA interface<br/>Authenticated search and management"] <--> H
  H <--> L["Bundled Python library<br/>Provider transport · models · validation · calculations"]
  H <--> S["Private local storage<br/>Source evidence · journals · snapshots · settings"]
  H <--> X["Provider-specific host responsibilities<br/>NT authentication and batching · policy and admission"]
  L <--> P["Authorised fuel price providers"]
  X <--> P
```

*Figure 4 — Conceptual runtime interaction and storage boundaries. Conceptual interfaces and data ownership; arrows denote interaction, not a literal sequence or mandatory traversal of every block. Provider calls use the appropriate connector; private storage is not an external service.*

### 4.4 Reliability, security and resource management

**Reliability and fault isolation.** Each independent provider has its own update schedule and accounting records; NSW/ACT/TAS share one FuelCheck connection. This arrangement allows unaffected providers to continue supplying prices during an interruption elsewhere. Before requests are sent, FPA records them durably against the configured allowance and links outcomes to stored evidence. Validated datasets retain their original acquisition and effective times. Task ownership checks prevent late results from a stopped or replaced integration instance from overwriting current data. These safeguards protect request accounting, data consistency and restart continuity. Future development aims to share reusable recovery rules within the library while retaining HA-specific lifecycle control.

**Security and provider compliance.** HA authentication and administrator checks govern configuration actions. Credentials are managed through native HA configuration storage, while provider originals and journals use private local stores. Diagnostic exports are designed to redact sensitive data and should be reviewed before sharing; portable settings exports exclude credentials and acquisition authority. These boundaries reduce accidental disclosure and keep access control with HA. FPA also evaluates provider usage and retention conditions when making data available, so the same rules apply to searches, statistics and sensors. See section 3.B.3 for backup and security details.

**Resource management.** FPA retains usable data locally, builds search indexes to speed up repeated queries, shares monitoring evaluations and schedules provider updates in the background. Bounded favourite history limits growth of that particular history store. These mechanisms reduce repeated network transfers and calculations while maintaining responsive searches and stable monitoring.

Startup performance and storage efficiency require measurement on actual installations. Dev8 includes reported startup optimisations; their physical effect is not established by synthetic benchmarks alone.

### 4.5 Continuing architectural and user interface improvements

FPA's architecture continues to evolve to establish clearer software responsibilities, improve independent testing, reduce unnecessary dependencies and simplify ongoing maintenance. These improvements involve more than relocating files: they seek to improve component interaction, shared functionality and the introduction of future providers. Development changes are verified to preserve operational reliability, correct price interpretation, provider request accounting, HA entity identities and existing user data.

Alongside architecture, practical testing and user feedback guide corrections to the interface and workflow. Particular attention is given to simplifying onboarding, clarifying credentials and update controls, providing meaningful progress and recovery guidance, improving navigation and contextual help, and reducing unnecessary interaction during everyday operation. Users should ultimately be able to configure and maintain FPA through native HA facilities, the dedicated interface or both.

## 5. Design principles

| Principle | Application |
| --- | --- |
| Geographical independence | Compare eligible prices across configured regions and choose the search origin independently of a particular fuel station. |
| International measurement independence | Accommodate country-specific currency, volume, price scale, fuel classification, distance and presentation conventions. Keep shared models and calculations independent of Australian assumptions. Preserve explicit internal measurement meaning and compatible historical statistics. |
| User choice and usability | Native HA sensors and the dedicated interface complement one another. Clear setup, actionable status and contextual help support ordinary users. Every mandatory interaction must be necessary, understandable and non-duplicative; FPA should handle internal complexity rather than burden users. Fully independent native administration remains an acceptance objective. |
| Provider Compliance by Design | Record applicable acknowledgements and apply implemented request, publication and attribution controls. Provider-specific rights and conditions remain subject to the applicable decisions; reuse local data to respect supplier services. |
| Data Quality and Integrity | Validate station identity, location, fuel classification, availability, price, timing and consistency to support reliable comparisons, favourites, monitoring and sensors. |
| Security and privacy | Use HA access controls and native credential management, private local stores and sanitised diagnostics. Separate portable settings transfer from full recovery. |
| Resource efficiency | Minimise repeated downloads, parsing, scans and calculations; measure startup, CPU and memory before changing processing architecture. |
| Maintainability and extensibility | Separate HA-specific responsibilities from reusable Python domain logic and progressively improve that separation. |
| Verification | Test changes in proportion to risk, with applicable release acceptance and reproducible evidence. Preserve accepted behaviour and identify remaining limitations. Development effort must provide demonstrable benefit to the product, users, integrity, maintainability or development process; reuse applicable evidence without weakening required verification. |

## 6. Current status and next steps

The Dev9 tester prerelease builds on source-bound packaging, hosted runtime and browser checks, native Linux checks and a synthetic UI review. These do not establish every physical journey or long-term storage and responsiveness outcome.

- Use the current tester installation guide and report problems through the public issue tracker.
- Verify remaining Locations, Sources, Advanced, recovery, Help and physical-device journeys against the actual candidate.
- Measure storage growth, housekeeping and performance in normal HAOS use. Fresh stores prepare housekeeping automatically; uncertain records remain protected.
- Continue the recorded geographic-search and uncertain-request recovery work; investigate specific validation outcomes only when matching evidence is available.
- Continue the two-repository architecture and evaluate future Home Assistant Core suitability. South Australia remains unavailable pending suitable personal-use arrangements.

Detailed engineering evidence and open items belong in project records.

## 7. Document basis and review notes

This Overview retains the product intent, diagrams and two-repository architecture of Revision 9 and incorporates the owner-approved Dev8 editorial direction. Its descriptions are reconciled with the tester source; the diagrams show conceptual responsibilities rather than every call path.

The tester prerelease remains subject to its actual release and verification status. Synthetic tests do not replace physical acceptance; see the user guides for setup, source conditions and recovery.

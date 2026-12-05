# Contract decisions — prototype v0.2

## C-010 — The existing NSW/TAS client is a backend, not the FPA public contract
The adapter consumes the existing client's methods through a small structural Protocol. This lets us
reuse its proven OAuth, retries and DTO parsing without making its current API permanent.

## C-011 — SearchContext needs an escape hatch for provider-native search selectors
NSW FuelCheck exposes search groups such as E10-U91 and P95-P98 that are not physical products.
`native_product_code` is therefore allowed for provider-specific searches. Canonical products remain
the portable path.

## C-012 — Provider product groups remain non-physical
Reference data is returned losslessly. Search-group codes are flagged rather than mapped to a fake
canonical fuel.

## C-013 — Do not fabricate timezone precision
The existing NSW client parses `lastupdated` as a naive datetime. Until the authoritative timezone
semantics are confirmed and normalised, FPA does not label that value as UTC. This prototype leaves
`observed_at` unset rather than publishing a knowingly ambiguous instant.

## C-014 — `async_validate()` may use reference data for NSW/TAS
This tests credentials and response schema without requiring a nearby-price query.

## C-015 — Multi-product search is not solved generically yet
The NSW nearby endpoint accepts one fuel/search code per request. FPA does not yet hide this behind
automatic fan-out. QLD is the next provider and should determine whether fan-out belongs in common
orchestration or in provider adapters.


## C-016 — QLD proves bulk acquisition belongs behind the Provider contract
The Direct API exposes statewide site and price datasets. FPA `async_search()` remains valid:
the QLD adapter/backend obtains one coherent snapshot and filters it locally by SearchContext.

## C-017 — Do not collapse P95 and P98
A reference implementation maps QLD FuelId 5 and 8 to one "premium_unleaded" field. FPA does
not: physical product identity is retained as P95 and P98. This validates the canonical/native
separation.

## C-018 — Add distance to Station, not a geospatial subsystem
Mobile/home searches benefit from distance, but QLD does not justify a national spatial index.
A simple calculated `distance_km` on returned stations is sufficient at this stage.

## C-019 — QLD does not justify common caching yet
Bulk acquisition strongly suggests snapshot caching, but the cache lifetime, conditional refresh,
and quota behaviour are provider concerns until another provider demonstrates the same abstraction.
The QLD backend may cache its coherent snapshot internally.

## C-020 — UTC semantics can be preserved when the provider explicitly defines them
QLD historical/open-data evidence names the field `TransactionDateutc`; the Direct API reference
implementation uses the same field. A naive parser result for this specifically named field may be
normalised to aware UTC. This differs from NSW's ambiguous `lastupdated`.

## C-021 — Live QLD Direct API behaviour is not claimed as verified by this prototype
The official Queensland portal confirms a developer/data-consumer API registration path and public
historical schema. Endpoint/payload details used here are supported by an existing open-source
reference implementation, but that implementation currently marks QLD disabled/untested because it
has no subscriber token. FPA therefore treats the adapter as a contract proof pending credentialed
live verification.


## C-022 — WA validates observations, not separate "today" and "tomorrow" models
FuelWatch's legislated model allows current and next-day notified prices to coexist. The same
PriceObservation model represents both; TemporalClass and effective_from/effective_until distinguish them.

## C-023 — Do not add `async_future_prices()` to Provider
WA does not require a second mandatory method. `async_search()` may return multiple observations for
the same station/product with different effective periods. Consumers select the relevant observation.

## C-024 — Effective time is more important than retrieval time
FuelWatch says retailers notify the next day's price by 2pm, tomorrow prices are available from 2:30pm,
and the retail price is locked from 6am for 24 hours. FPA therefore models a WA retail observation's
effective window as 06:00 AWST to 06:00 AWST next day.

## C-025 — Use Australia/Perth, not a hard-coded UTC offset
WA is currently UTC+8 without DST, but zone-aware civil time is the correct semantic representation
for a rule defined as 6am local time.

## C-026 — WA station identity remains an open evidence item
The reference implementation uses exact latitude/longitude strings as a composite station key. FPA
accepts a backend-supplied station_id for now rather than declaring coordinates the permanent national
identity scheme. An authoritative FuelWatch identifier should be used if the feed exposes one.

## C-027 — RSS reuse/licensing remains separate from technical success
The public FuelWatch service clearly supports today's and tomorrow's consumer prices, but FPA still
requires authoritative confirmation of operational feed reuse/redistribution terms before release.


## C-028 — SA validates availability as a separate domain concept
The official SAFPIS API defines Price=9999 as "product currently unavailable". FPA must not expose
999.9 c/L as a price or overload a price field with availability state. SearchResult therefore gains
`availability: tuple[ProductAvailability, ...]`; the mandatory Provider method remains unchanged.

## C-029 — QLD + SA now justify a reusable bulk/reference cache primitive, but not a Provider method
Both providers expose bulk/state/region data and slow-changing reference/site data. SA explicitly asks
publishers to fetch brands/regions/fuels/sites around once per day and not prices more than once per
minute. A reusable cache/snapshot utility is now justified inside the library, while cache strategy
remains outside the mandatory Provider protocol.

## C-030 — SA production access is a compliance gate, not merely an API-key field
Official terms require registration/acceptance as a Data Publisher, a Subscriber Token, free
dissemination to retail consumers, prescribed attribution, a complaint path to the State, possible
usage reporting/audit, and no implied endorsement. The Direct API is described as server-to-server,
not for large numbers of end users to call directly.

## C-031 — Do not assume every HA user can simply register a token
The official material does not establish that an arbitrary Home Assistant household running an
open-source integration is an intended Data Publisher model, nor how usage-reporting/complaint
obligations should work in that topology. This must be clarified with CBS/SAFPIS before a production
SA adapter is shipped.

## C-032 — SA reference data reinforces dynamic product discovery
GetCountryFuelTypes returns FuelId/name pairs and should be treated as authoritative. Hard-coded
canonical mappings are conveniences only; unknown products remain lossless.

## C-033 — SA confirms explicit UTC timestamps
GetSitesPrices documents TransactionDateUtc. Naive parsed values for this field can therefore be
normalised to aware UTC without inventing semantics.


## C-034 — Victoria validates DELAYED as a first-class temporal class
The official Servo Saver Public API intentionally publishes fuel-price data about 24 hours after
retailers submit it. FPA must therefore expose these observations as DELAYED, never CURRENT, even
though they may be the newest records available from the public API.

## C-035 — Victoria fits the frozen Provider contract
The public API is a statewide JSON dataset with station metadata, fuel types and prices. Local
SearchContext filtering fits the existing bulk-provider pattern. No mandatory Provider method changes.

## C-036 — Do not manufacture exact VIC endpoint/schema details before authorisation
Service Victoria says approved consumers receive an API Consumer ID and onboarding/developer material.
The public documentation establishes the conceptual dataset but not enough verified field-level detail
to freeze a production backend. The v0.6 backend protocol is therefore deliberately abstract.

## C-037 — Victoria's policy is compatible with third-party apps but transformation needs design care
Service Victoria explicitly says authorised app developers may use and redistribute the API dataset,
including commercially, with attribution and without implying government endorsement. It also says
the API data must not be modified before publishing. FPA may calculate local distance/ranking and map
native products internally, but before release we must confirm how those derived views should be
presented alongside unmodified source values so the licence/API terms are satisfied.

## C-038 — Per-consumer credentials fit a local HA topology better than SA's publisher model
Servo Saver says anyone may apply, each authorised user receives a unique Consumer ID, the key must
not be shared, and usage/rate limits are tracked per Consumer ID. This is structurally compatible with
a Home Assistant user supplying their own credential, subject to confirmation during onboarding.

## C-039 — Consumer Servo Saver and Public API freshness are intentionally different
The Service Victoria consumer app advertises current/up-to-date prices and tomorrow's price cap, while
the Public API deliberately delays fuel-price publication about 24 hours. FPA must describe the
provider as delayed open-data access and must not imply parity with the consumer Servo Saver app.


## C-040 — FuelCheck full and incremental results reconcile differently
A full scoped snapshot may reconcile its represented scope. `/prices/new` is an increment; absence from it
is not evidence of deletion, closure or unavailability.

## C-041 — ACT is a FuelCheck jurisdiction, not a separate provider
The executable fixture uses provider `fuelcheck` with jurisdiction `ACT`.

## C-042 — QLD and SA share FPD parsing without sharing provider identity
Common transport/parsing can be reused while credentials, quota, policy, provenance and lifecycle remain jurisdiction-specific.

## C-043 — Deterministic fixtures precede production HTTP clients
This isolates canonical/reconciliation failures from network/authentication behaviour before Home Assistant design.


## C-044 — Station disappearance is evidence of staleness, not immediate closure
One authoritative refresh omitting a previously known station is insufficient to declare permanent closure.
The repository preserves the record as STALE while provider-specific reconciliation policy gathers stronger evidence.

## C-045 — Incremental absence has no station-lifecycle meaning
A station missing from FuelCheck `/prices/new` is not aged, closed or retired. Incremental feeds describe changes,
not the complete station population.

## C-046 — Reappearance is reversible
A STALE or RETIRED station that is authoritatively observed again returns to ACTIVE and resets missing-refresh
counters. FPA must not make station retirement an irreversible destructive action.

## C-047 — Retirement thresholds are provider policy, not a universal FPA constant
The fixture uses three missing authoritative refreshes only to prove the mechanism. Production thresholds must be
derived from provider semantics/evidence; the test value is not an Australian national rule.

## C-048 — Lifecycle reconciliation is scoped by provider and jurisdiction
A FuelCheck ACT refresh must not age NSW stations merely because the same upstream provider serves both jurisdictions.
Production batches therefore need explicit authoritative scope.


## C-049 — Provider temporal meaning and FPA cache freshness are orthogonal
CURRENT, DELAYED and FUTURE describe what the provider's price means. FRESH, STALE and EXPIRED describe
the age/fitness of FPA's cached observation. A freshly retrieved Victorian delayed price is therefore
FRESH + DELAYED, while an old NSW current-price observation may be STALE + CURRENT.

## C-050 — Failed refreshes do not rewrite observation time
A network failure, HTTP 429 or provider outage leaves the last valid PriceObservation unchanged. FPA records
the refresh failure separately so the UI can report both the last valid price and the latest refresh failure.

## C-051 — Expiry suppresses normal use; it does not destroy evidence
An expired cached price remains available for diagnostics/provenance but must not silently participate as
a current price in normal cheapest/nearby results.

## C-052 — Freshness thresholds are provider policy
Fixture thresholds prove the mechanism only. Production stale/expiry intervals must follow provider cadence,
documented guarantees and temporal semantics; FPA must not impose one national timeout.

## C-053 — HTTP 429 preserves cache and freshness truth
Rate limiting must never manufacture a new retrieved timestamp merely because FPA attempted a refresh.
The cached observation continues ageing until a successful provider observation replaces it.


## C-054 — "Cheapest" has a narrow deterministic meaning
FPA Core may rank eligible observations by retail pump price, with distance only as a deterministic tie-break.
This is not a claim that the result is the cheapest trip or best-value station after fuel/time/detour costs.

## C-055 — "Best value" is a separate future policy problem
Do not embed assumptions such as cents-per-litre saving versus kilometres driven into the base cheapest search.
Any future value/detour recommendation must be explicit, configurable and independently testable.

## C-056 — Search eligibility precedes price ranking
Disabled providers, out-of-radius stations, unavailable products, expired observations, wrong fuel types and
non-current temporal classes are filtered before cheapest ranking. A very low ineligible price cannot win.

## C-057 — Cross-border search is provider-agnostic
One search may aggregate eligible results from multiple enabled providers/jurisdictions. The user does not need
all Australian providers configured; only the enabled providers relevant to the search can contribute.

## C-058 — Stale and expired are deliberately different
A STALE but not EXPIRED observation may remain visible in search results provided its stale state is preserved
for presentation. EXPIRED observations are excluded from ordinary current-price ranking.

## C-059 — Delayed/future data must not masquerade as current cheapest
Victoria-like DELAYED and WA-like FUTURE observations remain queryable for their proper use cases, but the
default current-cheapest primitive excludes them rather than comparing unlike temporal meanings.


## C-060 — Search radius means straight-line geographic distance
A station is "within radius" when the calculated geographic distance from the search origin coordinates to
the station coordinates is no greater than the requested radius. The current implementation uses the
Haversine/geodesic approximation. This is straight-line distance and must never be presented as road distance.

## C-061 — Radius is a hard user constraint
FPA does not silently expand a requested radius to find a cheaper station. A very small implementation tolerance
may exist solely to prevent floating-point/coordinate jitter at the boundary. The executable contract caps that
tolerance at 0.01 km (10 metres); the default is 0.001 km (1 metre). It is not fuzzy search logic.

## C-062 — Cheapest is independent of travel economics
Within the eligible geographic candidate set, cheapest means the lowest eligible current pump price for the
selected fuel. Straight-line distance is only a deterministic tie-break when eligible pump prices are equal.

## C-063 — Road distance and best-value routing are separate capabilities
Future features may derive road distance, estimated drive time, route detour or trip economics. Those values
must be explicitly named and sourced and must not retrospectively alter the meaning of
`straight_line_distance_km` or the basic "cheapest within radius" primitive.


## C-064 — Canonical fuel vocabulary is conservative and nationally extensible
The initial vocabulary includes U91, E10, P95, P98, E85, diesel, premium diesel, B20, LPG, CNG/NGV,
LNG and hydrogen because these classes are evidenced in Australian government fuel-reporting material.
This vocabulary is not a claim that every provider/state currently offers every product.

## C-065 — Native provider identity is never discarded
Every ProviderProduct retains provider-native code and name even when mapped canonically. Canonical identity
is an interoperability/search aid; it does not replace source evidence.

## C-066 — Unknown/new fuel products must work before FPA knows what they mean nationally
A provider product with no approved mapping is preserved with canonical=None and remains available for
diagnostics/provider-native use. Adding a new upstream product must not crash parsing or require data loss.

## C-067 — Canonical mapping is explicit, not fuzzy name matching
FPA must not infer product equivalence from words such as "premium", "diesel" or similar labels. Mapping is
provider/code-specific and evidence-backed. This avoids silently equating products with materially different specs.

## C-068 — Similar fuel families remain distinct where consumers may care
E10 is not collapsed into U91; P95 and P98 remain distinct; premium diesel is not automatically collapsed
into ordinary diesel. A future UI may offer user-selected groups, but the canonical data model preserves distinctions.

## C-069 — National canonical search and provider-native search can coexist
Known mapped products can be searched consistently across providers. Unmapped provider-native products remain
addressable without pretending they have national equivalence.


## C-070 — Do not freeze Core v1 until four consolidation gaps are executable
The broader review found no contradiction requiring reversal of C-040–C-069, but identified four fundamentals
that should be proven first: explicit authoritative scope/partial success, typed provider failures, malformed-data
quarantine and privacy-safe diagnostics.

## C-071 — Home Assistant availability is an adapter concern
FPA Core reports provider outcome, observation age/freshness and data presence. The Home Assistant layer maps
those facts to HA's `available`/`unknown` semantics; Core must not depend on HA entity concepts.

## C-072 — Multi-provider operations have per-provider outcomes
A national/border search may return valid data from one configured provider while another is unavailable or
rate-limited. One provider failure must not erase valid results, and partial coverage must be diagnosable.

## C-073 — Authoritative scope becomes explicit before production reconciliation
Production snapshots must identify provider, jurisdiction and dataset/subset scope. Implicit scope inferred from
records is too dangerous for deletion/retirement semantics.

## C-074 — External library failures become typed
Authentication, rate limit, connection, timeout, malformed data, unsupported response and provider-service errors
must be distinguishable so the HA adapter can correctly choose reauthentication, retry, unavailable state or repair.

## C-075 — Privacy-safe diagnostics are designed in, not bolted on
Credentials and precise search/mobile coordinates are excluded from normal diagnostics/logging. Provider status,
failure class, quota/rate metadata and non-sensitive adapter/version information remain diagnosable.


## C-076 — Malformed upstream records are quarantined individually
A structurally invalid record must not enter canonical state, but one bad record must not discard valid sibling
records from the same successful provider response. Quarantine preserves a diagnostic-safe reason and source identity.

## C-077 — Destructive reconciliation requires both success and explicit authoritative scope
Timeouts, rate limits, authentication failures and other failed refreshes cannot retire/delete cached records.
Even a successful batch cannot drive destructive reconciliation unless its provider/jurisdiction/dataset scope is explicit.

## C-078 — Partial provider success is first-class
Multi-provider searches aggregate records from successful providers and separately report failed providers.
The consumer can therefore distinguish "no stations found" from "coverage incomplete because QLD failed".

## C-079 — Diagnostics report shape, not sensitive payload
Diagnostics may include provider, jurisdiction, dataset, failure class, retry metadata and validation counts/reasons.
They omit credentials, raw payloads and precise search/station coordinates by default.

## C-080 — Core v1 freeze criteria are now executable
The four v0.13 blockers—authoritative scope/partial success, typed failures, malformed-data quarantine and
privacy-safe diagnostics—now have executable contract tests. Subject to a final contradiction/API-surface review,
the Core contract can move to a v1 freeze rather than adding more speculative features.

## C-081 — FPA Core Contract v1.0 is frozen as the implementation baseline
Final public API/name/type review found no contradiction requiring redesign.

## C-082 — Fixture-oriented names are not production API
Production consumers use ProviderBatch, ProviderStatus, SearchResponse/SearchResult, DataFreshness and StationState.

## C-083 — FPA exceptions form a stable typed hierarchy
All public library failures derive from FPAError while retaining meaningful failure categories.

## C-084 — Search completeness is explicit
SearchResponse carries per-provider status and `complete`; empty+complete differs from empty+incomplete.

## C-085 — Core v1 freeze does not freeze product evolution
Retained stretch objectives may be layered above v1 primitives without changing their meaning.


## C-086 — FuelCheck incremental polling requires a known same-day full baseline
Because `/prices/new` is API-key/day stateful rather than a portable cursor, FPA does not begin a provider day
or an unknown restart state from incremental data alone.

## C-087 — Missed incremental coverage recovers by snapshot, not guesswork
When the configured maximum incremental gap is exceeded, FPA obtains a full snapshot before returning to increments.

## C-088 — Reference-data refresh is independent of price polling
Reference information has its own cadence so lifecycle changes are not assumed to arrive only as price events.

## C-089 — Request accounting is first-class diagnostic data
FPA records attempted calls by refresh kind, date and success/failure to validate quota consumption and efficiency.

## C-090 — Retry policy is bounded and respects provider instructions
Transient retry delay is bounded; explicit provider Retry-After takes precedence.


## C-091 — Refresh lifecycle state is persistable and versioned
Provider-day baseline, incremental/reference timestamps and failure count survive process restart through a
versioned state representation. Unknown future schema versions fail closed rather than being misinterpreted.

## C-092 — Incremental batches are strictly upsert-only
Absence from `/prices/new` is not evidence of deletion, closure or fuel unavailability. Incremental reconciliation
therefore never removes cached station or price records.

## C-093 — Successful full snapshots may reconcile absence only inside explicit scope
A missing station/fuel can remove cached state only when a successful full snapshot is authoritative for that
provider and jurisdiction. Failed snapshots never perform destructive reconciliation.

## C-094 — Repository mutations expose reconciliation counts
Upserts and removals are counted so diagnostics/tests can distinguish ordinary updates from lifecycle changes.

## C-095 — Ambiguous combined jurisdiction scope fails safe
Until scope membership is structurally represented, combined scope labels are not permitted to drive destructive
station deletion. Retaining potentially stale data is preferable to deleting valid data from another jurisdiction.


## C-096 — Authoritative jurisdiction membership is structurally represented
AuthoritativeScope now carries an explicit jurisdiction set. Display/legacy labels are not parsed to infer
destructive authority.

## C-097 — Combined snapshots reconcile only declared jurisdiction members
A provider batch explicitly scoped to NSW+TAS may reconcile both, while records outside that set remain untouched.

## C-098 — Canonical repository state is persistable and versioned
Stations and price observations can survive restart in a versioned representation independent of Home Assistant.

## C-099 — Repository persistence fails closed on corruption/schema mismatch
Malformed, truncated or unsupported persisted state is rejected rather than partially loaded.

## C-100 — Atomic replacement protects the last known-good repository
Repository writes are staged to a temporary file and atomically replace the live file only after complete encoding.
An abandoned temporary file is ignored during normal recovery.


## C-101 — Canonical acquisition state commits as one checkpoint generation
Repository, refresh lifecycle and request accounting are durably encoded together so restart cannot observe a
repository generation paired with lifecycle metadata from another generation.

## C-102 — Acquisition reconciles against candidate state before publication
Provider results are applied to candidate objects. Live in-memory state advances only after the complete candidate
generation has been durably committed.

## C-103 — Failed later steps cannot falsely publish an earlier successful acquisition
If a multi-step cycle obtains a full snapshot but a subsequent required step fails before commit, the full snapshot
is not advertised as the completed baseline.

## C-104 — Request accounting survives restart
Successful and failed acquisition attempts are persistable by timestamp and refresh kind, enabling real quota/use
analysis across Home Assistant or library restarts.

## C-105 — Local checkpointing is intentionally not a general database abstraction
The single-file atomic checkpoint solves the current crash-consistency requirement without coupling FPA Core to
Home Assistant storage or prematurely introducing a database.


## C-106 — Victoria Servo Saver is the second production-provider target
Servo Saver is materially different from FuelCheck and is therefore a useful proof that FPA Core is provider-neutral.

## C-107 — Provider publication delay is distinct from FPA retrieval freshness
A successfully retrieved record may already be deliberately delayed by its provider. FPA records that publication
model rather than implying that retrieval time makes the underlying price live/current.

## C-108 — Victoria public API data is treated as provider-delayed
Current Service Victoria public documentation states that Public API fuel-price data is released with about a
24-hour delay. FPA must expose that limitation honestly to consumers.

## C-109 — Provider compliance requirements are architecture data
Attribution, redistribution/modification constraints, authentication and quota policy are retained as provider
capabilities/policy rather than buried in adapter code.

## C-110 — Missing authorised API details form an implementation evidence gate
FPA does not invent Servo Saver endpoint paths, exact headers or payload fields. HTTP binding waits for the
authorised developer specification or equivalent authoritative evidence.


## C-111 — ACT belongs to the FuelCheck provider family
Current NSW and ACT government evidence confirms that ACT FuelCheck is an expansion of the NSW FuelCheck scheme,
not an independent ACT fuel-price platform. FPA therefore does not create a separate ACT provider adapter.

## C-112 — Provider-family jurisdiction and API-contract jurisdiction are distinct
ACT can be a confirmed FuelCheck service jurisdiction even where a particular public developer API document only
names NSW/TAS. FPA models those two facts separately rather than forcing one to imply the other.

## C-113 — ACT participation semantics differ from NSW
ACT FuelCheck participation remains voluntary/opt-in, whereas NSW retailer reporting is mandatory. Coverage
metadata must be capable of representing that distinction.

## C-114 — Exact ACT bulk-v2 acquisition remains evidence-gated
FPA will not assume `state=ACT` or another bulk query form until confirmed by authoritative Swagger/developer
documentation or a controlled call using valid FuelCheck developer credentials.

## C-115 — ACT architecture is closed even though one acquisition detail remains open
The unresolved developer-query detail does not justify a new provider abstraction. ACT remains part of FuelCheck;
only its exact acquisition binding is pending.


## C-116 — ACT geographic FuelCheck acquisition is live-verified
A controlled Canberra test on 3 October 2026 returned ACT-area U91 stations/prices through the existing FuelCheck HA integration.
## C-117 — ACT nearby acquisition is geographic, not state-selector dependent
Installed code shows nearby acquisition uses coordinates/radius/fuel type without a state selector.
## C-118 — C-114 is superseded for the nearby-search use case
Proving an explicit ACT bulk selector is not required for the verified FPA geographic-search path.
## C-119 — Nearby success does not imply an ACT bulk selector
FPA continues not to claim an undocumented `state=ACT` bulk-query contract.
## C-120 — Coverage semantics remain separate
ACT acquisition works, but voluntary participation means coverage completeness differs from mandatory NSW reporting.


## C-121 — SAFPIS is FPA's second working provider family
South Australia is implemented independently of FuelCheck, proving the provider boundary against a materially
different authentication, reference-data and price-snapshot contract.

## C-122 — SA price reporting has a statutory 30-minute outer reporting window
FPA treats SAFPIS observations as current/provider-current while preserving the observation timestamp; "real-time"
does not mean instantaneous bowser telemetry.

## C-123 — SAFPIS reference and price acquisition have different cadences
Reference datasets are slow-changing and cacheable on a day scale. Price snapshots are fast-changing and should
not be polled more frequently than the provider's documented/implemented minimum cadence.

## C-124 — Provider unavailability sentinels become availability state
SAFPIS price `9999` is not exposed as a fuel price. FPA converts it to ProductAvailability(available=False).

## C-125 — No synthetic SAFPIS incremental API
SAFPIS current evidence exposes a statewide current-price snapshot. FPA will not pretend that an incremental
FuelCheck-like contract exists; incremental requests degrade to the authoritative current snapshot.

## C-126 — Open implementation evidence does not replace publisher terms
Two independent current clients corroborate the operational SAFPIS interface, sufficient for an executable adapter
and fixture tests. Production validation still requires an authorised Data Publisher token and the applicable
official OUT guide/terms.


## C-127 — SAFPIS v1.2 is now primary-source verified
FPA has obtained the official February 2021 API (OUT) Data Publisher/Developer Guide. The SA adapter's core
authentication, region, station, price, unavailable-sentinel and unit semantics are therefore specification-backed.

## C-128 — C-126's provisional evidence qualification is superseded
Open-source implementations remain corroborative, but no longer substitute for the official API contract.
The remaining gate is current authorised-token/terms/live-payload validation because the held guide is v1.2/2021.

## C-129 — SAFPIS enforces cache-first client topology
The provider explicitly intends server-to-server retrieval and publisher-side storage, not direct API fan-out from
large numbers of end-user apps. FPA's HA/mobile/tablet/watch presentation surfaces therefore consume FPA cache/state.

## C-130 — SAFPIS cadence is an explicit provider contract
Reference and full-site datasets are refreshed no more than the documented daily cadence; price retrieval is never
scheduled more frequently than once per minute. FPA may poll less frequently.

## C-131 — Provider JSON parsing must tolerate additive/reordered fields
SAFPIS explicitly classifies added or reordered response fields as potentially non-breaking. FPA parsers are
key-based and ignore unknown fields rather than binding to object ordering or exact field sets.

## C-132 — Trading hours are provider data, not yet an `open now` guarantee
FPA captures the seven-day SAFPIS schedule, including overnight-close semantics. `Open now` ranking is deferred
until timezone and exceptional-hours behaviour are modelled safely.

## C-133 — Cheapest-open is a legitimate later ranking dimension
Because SAFPIS supplies trading hours, FPA may later distinguish absolute cheapest from cheapest known-open station.
The base definition of `cheapest` remains price-minimum within the requested search area unless the user explicitly
selects an open-now constraint.


## C-134 — Timezone is a core FPA domain property
FPA separates provider/event instant, station timezone and HA/user display timezone. Temporal decisions must not
silently substitute one for another.

## C-135 — Station temporal rules use IANA timezones
Station-local rules use IANA zones (for example Australia/Sydney and Australia/Brisbane), never hard-coded UTC
offsets. This delegates daylight-saving transitions to maintained timezone data.

## C-136 — Coordinate-derived timezone is preferred when providers omit it
A maintained geographic timezone resolver should derive station timezone from coordinates. Jurisdiction/provider
metadata may validate/fallback, but FPA core will not embed brittle state-boundary heuristics.

## C-137 — One search may contain multiple simultaneous civil times
Cross-border radius searches are first-class. Tweed Heads/Coolangatta is the canonical regression case: during NSW
DST, nearby NSW and QLD stations differ by one civil hour while being evaluated at the same absolute instant.

## C-138 — Station-local semantics are evaluated locally
Trading hours, open-now decisions and provider-local future-effective times are interpreted in the station's local
timezone. Display conversion happens only after domain decisions.

## C-139 — Naive datetimes are rejected at temporal decision boundaries
FPA does not compare provider/event timestamps whose timezone is unknown. Missing timezone semantics must be
resolved by the adapter/contract rather than guessed.

## C-140 — Cheapest-open remains deferred until timezone-safe
The existing definition of cheapest remains lowest qualifying price within the requested search area. An optional
open-now constraint may be added only after trading-hours, timezone and exceptional-hours semantics are complete.


## C-141 — Three-layer responsibility boundary
Provider adapters acquire/interpret provider-native data; FPA Core normalises/coordinates/searches it; Home
Assistant configures/presents it. Convenience alone is not sufficient reason to move responsibility across layers.

## C-142 — Provider acquisition policy is declared, common scheduling is generic
Provider-specific cadence and acquisition modes belong to the provider boundary. Core may implement shared
scheduling, retry and coalescing mechanics, but consumes a provider policy rather than hard-coding a FuelCheck-like
incremental model.

## C-143 — Cache ownership follows the reason for the cache
Provider-contract/reference/acquisition caching belongs at the provider boundary. Normalised shared runtime/search
caching belongs to the FPA data layer.

## C-144 — HA knows credential shape, not authentication mechanics
The HA configuration layer may render provider-declared fields such as client ID/secret or subscriber token.
Construction of Authorization headers, token exchange and provider-specific authentication remain below that layer.

## C-145 — No central FPA data-distribution service by default
FPA is designed as software running in each user's Home Assistant instance with user-owned provider credentials.
FPA will not become a central fuel-data publisher/distributor unless a jurisdiction makes that unavoidable and the
architecture/legal implications are explicitly reconsidered.

## C-146 — Abstraction requires evidence
Do not generalise a provider quirk into Core until at least two providers or an explicit common contract require the
abstraction. Prefer simple adapters plus a stable common domain model.

## C-147 — Duplicate/prototype provider paths must not silently become production surface
Evidence prototypes may coexist during investigation, but each jurisdiction must have one clearly designated
production adapter before release. SA's specification-backed SAFPIS path is the current candidate pending CBS advice.


## C-148 — Provider selection is incremental, not all-Australia
A valid FPA installation may configure one, two or several providers. No user is required to obtain credentials for
jurisdictions they do not need.

## C-149 — Provider configuration is independently mutable
Adding, reconfiguring or removing one provider must not require rebuilding unrelated provider configuration.

## C-150 — Providers declare credential fields; HA renders them
The provider configuration contract tells HA which fields to collect. HA does not encode provider authentication
mechanics merely to decide which form fields to show.

## C-151 — Credential shape and provider capability are separate contracts
Authentication fields must not imply data capabilities. Current/future prices, availability, history, radius search
and similar features remain capability declarations.

## C-152 — Missing unconfigured providers are coverage, not installation failure
A user with only NSW configured has a valid FPA installation. Cross-border/national searches must report available
coverage rather than treating intentionally unconfigured jurisdictions as authentication failures.

## C-153 — Provider secrets never enter diagnostics/presentation
Diagnostics and UI metadata may expose provider/field identities and configuration status but never credential values.

## C-154 — Configuration UI is progressive
Future HA Config Flow should ask for the selected provider's requirements only, then permit further providers to be
added later. Avoid a national one-shot credentials form.


## C-155 — Cheapest claims are coverage-qualified
A numerically lowest returned price is not automatically the cheapest in the requested geographic area. Strong
area-wide cheapest wording requires complete provider coverage for that search.

## C-156 — Coverage is evaluated per search
Configuration alone does not establish completeness. Every provider relevant to the requested area must successfully
contribute according to the applicable freshness/data contract for that search.

## C-157 — Coverage has complete, partial and unknown states
FPA must represent uncertainty explicitly. Inability to determine relevant provider coverage is UNKNOWN, not COMPLETE.

## C-158 — Missing jurisdiction data does not discard useful results
If one relevant provider is absent or fails, successful results from other providers may still be ranked and shown,
but the result is marked PARTIAL and its cheapest/no-result wording is qualified.

## C-159 — Provider relevance must use maintained coverage geometry
Do not infer cross-border completeness from crude state abbreviations, fixed distances or hand-coded state borders.
A maintained jurisdiction/provider coverage mechanism should determine which providers materially intersect a search.

## C-160 — No-result language follows evidence
With partial or unknown coverage FPA may say no matching station was found in available data; it must not claim no
matching station exists in the requested area.

## C-161 — Coverage and freshness remain separate dimensions
A provider can be geographically relevant/configured yet stale, failed or rate-limited. Coverage metadata must work
with, not replace, provenance/freshness semantics.


## C-162 — Provider relevance is geometric intersection
A provider is relevant to a radius search when a maintained jurisdiction it serves intersects the requested
straight-line search circle.

## C-163 — ABS ASGS State/Territory boundaries are the preferred Australian authority
Use a versioned derivative of the current ABS ASGS State and Territory digital boundaries for national jurisdiction
geometry, retaining source/edition/attribution metadata.

## C-164 — Provider relevance geometry is local/offline at runtime
FPA should not require a live ABS/geocoding request for every fuel search. Package/cache a compact maintained
derivative suitable for Home Assistant runtime use.

## C-165 — Geometry is independent of provider configuration and success
Relevance answers which providers could be required. Configuration, authentication, freshness and provider failure
remain separate coverage dimensions.

## C-166 — Search centre does not determine jurisdiction coverage
Never assume a search uses only the provider for the state containing its centre. Radius searches may intersect
multiple jurisdictions.

## C-167 — Provider relevance accepts arbitrary search origins
The geometry contract is location-agnostic and supports HA home, saved locations, mobile/vehicle positions and travel
searches using the same semantics.

## C-168 — Geometry uncertainty degrades to UNKNOWN
Missing/corrupt geometry or unresolved jurisdiction/provider mapping must not be replaced by state-name heuristics;
coverage completeness remains UNKNOWN.


## C-169 — FPA geometry is generated from the authoritative ABS source at build/release time
Home Assistant runtime must not download ABS boundary data merely to decide provider relevance. A reproducible build
step produces the packaged local derivative and records provenance.

## C-170 — 100 m topology-preserving ABS derivative is the current geometry candidate
The first real-data benchmark selected a 100 m Australian-Albers simplification as the conservative candidate. It
produced zero mismatches in the v0.17 740-query benchmark and remains small enough for local packaging. This remains
subject to expanded regression testing rather than being treated as mathematically infallible.

## C-171 — GIS libraries are development tools until runtime evidence justifies them
Shapely/GeoPandas may generate and validate FPA geometry assets. Do not add them as HA runtime dependencies until a
runtime benchmark shows a simpler reader/intersection implementation is insufficient.

## C-172 — Geometry provenance is part of the asset contract
Packaged boundary data must identify the ABS edition/source file, CRS and simplification method so future maintainers
can reproduce and audit it.


## C-173 — Runtime jurisdiction intersection remains dependency-free
Use the packaged ABS-derived geometry through the standard-library `ABSJurisdictionGeometry` engine. Shapely,
GeoPandas and PyProj remain development/build validation tools and are not HA runtime dependencies.

## C-174 — Runtime geometry is shared state
Load/index the jurisdiction geometry once per FPA runtime/data service and reuse it across searches. Do not reload the
GeoJSON per entity, station or search result.

## C-175 — Geometry runtime is narrowly scoped
The lightweight tangent-plane segment calculation exists only to decide jurisdiction/search-circle intersection. It
must not be reused as road distance, navigation distance or the canonical station-distance implementation.

## C-176 — Runtime geometry must remain reference-regression tested
Changes to the asset or pure-Python intersection engine require comparison against a GIS reference implementation and
the named Australian border/ACT/island acceptance cases before release.


## C-177 — Geometry benchmark adjudication follows FPA distance semantics
Projected GIS buffers are useful references but can differ from geodesic radius semantics on large circles. Any
reference disagreement near the threshold must be adjudicated geodesically before being classified as a runtime
engine defect.

## C-178 — Search orchestration owns the evidence chain
Provider relevance, provider contribution status, candidate eligibility, ranking and coverage-qualified wording are joined by one provider-neutral orchestration contract so UI wording cannot drift from search evidence.

## C-179 — Only successful relevant providers contribute current-search candidates
A failed or unconfigured relevant provider may degrade completeness but cannot leak candidates into a current successful-provider ranking merely because cached/caller objects exist.

## C-180 — Partial provider failure preserves successful results
Failure or absence of one relevant provider does not discard valid results from another; it changes coverage to PARTIAL and qualifies the claim.

## C-181 — UI may weaken but never strengthen Core claims
Home Assistant presentation may simplify or make wording more conservative, but must not present an area-wide cheapest/no-result assertion when Core evidence does not permit it.

## C-182 — No-result wording remains evidentially conservative
Even where provider coverage is COMPLETE, the default user-facing no-result claim is that no matching station was found in available data, not proof that no physical station exists.


## C-183 — Cached fallback is explicit provider contribution
A previous observation may participate after a provider refresh failure only through an explicit cached-fallback
contribution state. Old candidate objects must never become fallback implicitly.

## C-184 — Failed refresh plus usable cache remains PARTIAL
A cached observation may remain useful for ranking, but a failed current provider operation is still failed evidence.
Core must not restore COMPLETE coverage merely because the provider's previous data has not expired.

## C-185 — Stale data may rank but never proves COMPLETE
A non-expired STALE observation may be included when fallback is permitted, retaining its freshness/provenance.
STALE contribution cannot establish complete current search coverage.

## C-186 — Expired data never ranks
Once the applicable freshness contract classifies an observation EXPIRED, it is excluded from cheapest ranking and
cannot contribute to completeness.

## C-187 — Failed refresh cannot rejuvenate cached observations
Refresh failure must not rewrite retrieved/observed timestamps. Freshness age continues from the last valid
observation.

## C-188 — Mixed live/cached searches are valid but visibly qualified
FPA may rank live and cached observations together when useful. The winning observation retains freshness metadata,
and coverage/headline wording must reflect any failed or stale relevant-provider evidence.


## C-189 — Freshness has separate clocks
FPA separates retrieval age, provider source/event age, intentional publication delay and cache eligibility. One
clock must not be used as a proxy for another.

## C-190 — Provider cache thresholds require evidence
No national magic stale/expiry duration is permitted. Provider thresholds require documented or explicitly retained
observational evidence.

## C-191 — Rate limit is not freshness evidence
A provider's request quota, polling restriction or retry window constrains acquisition but does not by itself prove
how quickly fuel prices change or how long a cached price remains representative.

## C-192 — Victoria carries documented publication-delay metadata
The Servo Saver Public Open Data API documents an approximately 24-hour publication delay. FPA represents this
separately from retrieval/cache freshness and must not describe those API prices as live.

## C-193 — Publication delay does not define cache expiry
An intentional 24-hour publication delay is not evidence that a downloaded record should become stale or expire
after 24 hours. Cache thresholds remain independently evidence-gated.

## C-194 — Consumer-service future price semantics require API evidence
Victoria's consumer Servo Saver price-cap behaviour must not be assumed to exist in the delayed Public Open Data API.
Future-price capability remains separate until the API contract/payload supports it.

## C-195 — Architectural conclusions retain concise evidence
Where FPA records a provider-specific conclusion, the associated contract/decision documentation should state the
brief evidence that supports it and distinguish documented fact from observation or inference.

## C-196 — Provider readiness is evidence-gated
A provider is not default-ready merely because an endpoint works or an adapter can be coded.

## C-197 — Evidence provenance is retained
Official documentation, authority replies, live verification and observations remain distinct evidence kinds.

## C-198 — Unanswered provider questions do not block Core
A provider may remain PARTIAL while provider-neutral Core and adapter/interface development continues.

## C-199 — CLOSED requires every required readiness item
Partial public evidence does not close a specifically unresolved legal or operational question.

## C-200 — BLOCKED is explicit
If terms, authority advice or technical restriction prevents the intended FPA model, record BLOCKED and the reason.

## C-201 — Victoria remains PARTIAL pending authority answers
As at 5 October 2026, Victoria awaits answers on individual credentials, derived results, open-source distribution
and operational rate limits.

## C-202 — National provider readiness is visible in one matrix
FPA maintains a single readiness view across jurisdictions so provider-specific gaps cannot disappear inside separate notes.

## C-203 — User-owned credentials remain the national architectural intent
FPA is not a data distributor and does not operate shared state credentials. Each HA installation supplies credentials
for enabled providers. Where authority confirmation is pending, this remains an intended model rather than a claimed provider guarantee.

## C-204 — ACT provider routing does not erase ACT jurisdiction identity
ACT may use the NSW/FuelCheck adapter while remaining ACT in Core geometry, coverage and presentation semantics.

## C-205 — Adapter development and release clearance are separate
Provider-neutral/adaptor work may proceed for PARTIAL or AWAITING-AUTHORITY providers, but default enablement requires
the provider's release evidence gate to be satisfied.

## C-206 — Freshness gaps remain visible readiness items
A working API and known rate limit do not close provider freshness policy. Unknown stale/expiry thresholds remain explicit.

## C-207 — Authority replies update evidence, not architecture by implication
QLD, SA and VIC authority responses must be recorded against the specific gate(s) they answer; unanswered questions stay open.

## C-208 — National readiness always includes all eight jurisdictions
NSW, ACT, VIC, QLD, SA, WA, TAS and NT must remain visible even when a provider is unresolved or unavailable.

## C-209 — WA FuelWatch enters discovery as a distinct provider
WA has a statewide statutory FuelWatch service and an official RSS tools route, but FPA does not yet claim that route
as an authorised/supported third-party API contract without further official evidence.

## C-210 — WA today and tomorrow prices are separate temporal semantics
FuelWatch's notified tomorrow price and 6 am 24-hour lock are represented explicitly; future-effective prices must not
be flattened into current-price freshness.

## C-211 — NT real-time consumer availability does not imply developer API permission
MyFuel NT officially publishes real-time consumer prices, but FPA will not scrape the web application or infer a
developer contract. Machine access requires evidence.

## C-212 — Tasmania is part of the FuelCheck v2 provider family
Official API.NSW documentation explicitly supports TAS in Fuel API v2. TAS is retained as a separate jurisdiction
while sharing the FuelCheck provider route.

## C-213 — Missing provider is a visible state, not an omitted jurisdiction
If no authorised machine source can be established, FPA reports that jurisdiction as unavailable/unsupported rather
than silently excluding it from national readiness or completeness logic.

## C-214 — WA RSS implementation evidence is not authority evidence
Long-standing third-party and Home Assistant use of the FuelWatch RSS/XML endpoint establishes technical feasibility,
not an official automated-use contract. Authority confirmation remains required.

## C-215 — Historical open-data licensing does not license NT real-time access by implication
The CC Attribution licence on historical MyFuel NT datasets is retained as evidence for those datasets only. It does
not establish permission, schema or access terms for the real-time consumer service.

## C-216 — Provider enquiries ask only questions needed to close a gate
Authority correspondence should be short and specific: machine access, individual-user/open-source use, authentication,
rate limits, attribution/licensing and permitted local derivation. Avoid asking authorities to review FPA architecture.

## C-217 — Direct per-installation acquisition remains preferred
Where permitted, each HA installation should acquire provider data directly. FPA should not introduce a central
redistribution service merely to normalise provider differences.

## C-218 — User-facing names are independent of canonical identity
Saved locations, monitored stations and monitored fuel entities may have optional aliases. Provider/station/product
identity remains canonical and must never be derived from display text.

## C-219 — Renaming must not recreate entities
Changing or clearing an FPA alias must preserve stable unique IDs, Home Assistant history, statistics and automation
references.

## C-220 — Provider renames do not overwrite user aliases
Provider reference-data name changes update the default/provider name, while an explicit user alias persists until the
user changes or clears it.

## C-221 — Naming is editable after setup
Aliases belong in Reconfigure/Options as well as initial configuration; users are not required to delete/re-add a
station or fuel monitor to rename it.

## C-222 — FPA aliases coexist with Home Assistant entity customisation
FPA supplies useful defaults/integration aliases without treating mutable HA display names as identity or repeatedly
overwriting registry-level user naming choices.

## C-223 — Search, favourite and monitor are different resources
Transient search/discovery results do not create persistent entities. A favourite is a bookmark; a monitor is an
explicit persistent station/product entity.

## C-224 — Initial UX safeguards are 10 / 50 / 20
FPA initially allows 10 saved locations, 50 favourite stations and 20 monitored station/fuel entities. These are
product safeguards pending benchmarking, not provider or Home Assistant capacity claims.

## C-225 — Monitored limits count station/product pairs
Monitoring two fuels at one station consumes two monitor slots. Favouriting a station does not automatically monitor
all fuels sold there.

## C-226 — Provider acquisition cost is independent of entity count
Adapters/coordinators should coalesce and cache requests where permitted. FPA must not assume one monitored entity
means one provider request.

## C-227 — Provider constraints may be stricter than FPA UX limits
Evidence-backed quotas, rate limits or terms override generic FPA maxima. Provider-specific safe effective limits may
be lower, but must retain their evidence provenance.

## C-228 — Limit enforcement is atomic and visible
Configuration must validate before commit, report usage/limit clearly, and never silently truncate or partially create
requested monitors. Later limit changes must not change entity identity.

## C-229 — Favourite means persistently monitored station
The v0.27 bookmark-only favourite UX is withdrawn. A favourite station must have at least one selected monitored fuel.

## C-230 — Preferred fuels seed favourite configuration
When adding a favourite, FPA preselects configured preferred fuels that the station actually sells. If none match,
the user must choose; FPA does not silently select an arbitrary fuel.

## C-231 — Favourite does not mean monitor every product
Adding a station as a favourite does not create entities for every fuel sold there. The user controls the selected
fuel set.

## C-232 — Internal station/fuel separation remains
Station identity and station+fuel monitoring remain separate implementation concepts even though the UI presents a
favourite as one coherent user object.

## C-233 — v0.27 numerical limits are provisional
The prior 50-favourite / 20-monitor interpretation is not frozen for v1. Final limits require HA/provider/UX
benchmarking and should primarily use concepts users understand.

## C-234 — Every adapter must pass provider-neutral conformance
Provider-specific parsing is allowed; provider-specific Core semantics are not. Normalised output must satisfy one
shared conformance contract.

## C-235 — Capability declarations are executable assertions
An adapter must not emit temporal/data classes it has not declared. Capability metadata is tested, not descriptive.

## C-236 — Adapter/Core timestamps are timezone-aware
Naive datetimes may not cross the adapter/Core boundary. Provider-local time must be resolved before normalisation.

## C-237 — Batch station identity is referentially complete
A price observation must reference a station present in the normalised batch used for that acquisition scope.

## C-238 — Upstream acquisition shape is not standardised
Bulk, incremental, radius, station-specific and other provider request strategies may differ while producing the same
Core contract.

## C-239 — Conformance grows by invariant, not by provider
New provider discoveries should add generic invariants where appropriate rather than accumulating provider-specific
exceptions in Core.

## C-240 — Provider operational failures are typed
Auth, rate-limit, network, malformed-data, partial-data and unknown-product conditions cross the adapter boundary as
structured failures rather than provider-specific exceptions.

## C-241 — Authentication failure is not blindly retried
Invalid/expired credentials require credential recovery or reauthentication; generic retry loops must not consume
quota or hammer an endpoint.

## C-242 — Rate-limit hints survive normalisation
Provider Retry-After/equivalent information is retained for coordinator scheduling. Entity-level independent retries
are prohibited.

## C-243 — Incomplete authoritative scope cannot masquerade as a complete ranking
Partial data may be accepted only when completeness for the requested authoritative scope is established; otherwise
the affected scope is rejected/warned rather than used for misleading cheapest results.

## C-244 — Product equivalence is explicit, never guessed from labels
Unknown native fuel codes remain unknown until supported by provider reference data or reviewed mapping evidence.
Fuzzy/name similarity must not silently canonicalise fuels.

## C-245 — Failure diagnostics are credential-safe
Structured diagnostics may identify failure class/provider but must not expose secrets, bearer tokens, client
secrets or other credentials.

## C-246 — Shared provider route does not collapse jurisdiction
NSW, ACT and TAS retain distinct jurisdiction identity even when all are acquired through FuelCheck.

## C-247 — Station/provider jurisdiction determines local timestamp zone
Search origin, HA timezone and device timezone must not be used to reinterpret provider-local station timestamps.

## C-248 — FuelCheck NSW/ACT/TAS is the first concrete conformance fixture
Generic adapter invariants are now exercised against a representative provider-family normalisation layer before
additional providers are admitted.

## C-249 — Equivalent entity demand shares an acquisition key
Persistent entities with equivalent provider acquisition requirements consume one coordinator acquisition rather
than independently calling the provider.

## C-250 — Concrete fixtures cannot close unresolved evidence gates
Fixture tests may verify architecture and normalisation but cannot invent provider quota, freshness or permission
facts not established by authoritative evidence.

## C-251 - Scope metadata is validated at construction
AuthoritativeScope requires a non-empty provider identity, an existing dataset kind (prices, prices_incremental or
reference), valid jurisdiction metadata and optional frozensets of non-empty native fuel codes/jurisdictions.
Keywords are preferred. The first five fields retain positional support; malformed argument ordering fails explicitly.
The keyword-only complete flag is required and has no default. Omitting it raises TypeError at construction.
Completeness is an asserted acquisition property and must be declared explicitly; FPA never assumes completeness.
Neither dataset names nor provider identity supply a fallback value. Every caller must assert True for a genuinely
complete acquisition or False for an incremental, nearby, geographic, station-selected or otherwise partial acquisition.

## C-252 - Price absence reconciles prices, not station existence
Clarifies C-093 and C-097 and supersedes their price-snapshot station-removal interpretation. A successful complete
price snapshot may remove absent prices only for the declared provider, jurisdiction membership and native product
subset. Missing station rows do not prevent reconciliation of known in-scope prices, but never delete station metadata.
This preserves the separation in C-044-C-048: price absence does not establish closure or retirement. Existing complete
station/reference reconciliation remains unchanged; no lifecycle threshold or closure policy is introduced.

## C-253 - Geographic and partial acquisitions have no absence authority
complete=True means complete for the declared jurisdiction membership and product subset, not merely a complete HTTP
response or complete nearby result. Nearby, station-selected and otherwise partial acquisitions must use complete=False
and are upsert-only. Mixed-jurisdiction nearby results may omit the jurisdiction label without inventing a single-state
scope. Incremental acquisitions must declare complete=False; increments also remain upsert-only regardless of the flag
as a defensive reconciliation rule. A product-filtered reference response cannot remove stations.
product_subset=None means all products; an empty frozenset means none. Combined legacy jurisdiction labels are not parsed.

## C-254 - Conformance checks scope identity and finite prices
Provider, status, scope and record identities must agree. Complete scopes must cover supplied station jurisdictions;
declared product subsets must cover supplied prices/availability. The repository rejects contradictory scope metadata
before mutation. Conformance rejects NaN and positive/negative infinity while retaining finite zero/positive semantics.

## C-255 - Quarantine cannot justify absence-based removal
Clarifies C-076 and C-243: valid siblings may be retained, but a batch reporting quarantined records cannot use omissions
to remove canonical state. This is a conservative reconciliation rule, not proof of complete search coverage. Cached
prices without known station jurisdiction are also retained rather than assigning them an invented destructive scope.

## C-256 - Canonical station identity separates native namespace from geography.
Approved 7 October 2026: `NativeStationId(provider, native_namespace, raw_id)` is the canonical direction.
Native namespace is not geographic jurisdiction; jurisdiction and acquisition selector remain separate. Raw IDs
must be preserved losslessly. `(provider, code)` is insufficient and `(provider, jurisdiction, code)` is rejected.
FPA must not invent namespace: unresolved/ambiguous identity is quarantined, not admitted into canonical state.
ACT remains a distinct geographic jurisdiction; its FuelCheck native namespace and the exact FuelCheck namespace
vocabulary remain evidence-gated. Migration and persistence changes are not implemented by this decision.

## C-257 - FuelCheck production acquisition uses a maintained shared client and one FPA adapter.
The preferred boundary is FuelCheck API -> maintained shared client -> one FPA FuelCheck adapter -> Core/runtime/
repository/search -> Home Assistant. Maintenance intent is **PROVISIONALLY AGREED**: Chris is willing for the client
to evolve into the shared dependency; indefinite compatibility with 0.0.1 is not required. Exact WIP interfaces,
release/version responsibilities and compatibility policy still need documentation. The client owns OAuth/tokens,
aiohttp/session mechanics, endpoint serialization, native DTO parsing, provider-native errors and later verified
incremental mechanics. FPA owns canonical models, namespace resolution, jurisdiction preservation, product mapping,
scope/completeness, provenance, freshness/fallback, geometry, search/ranking, canonical persistence and HA behavior.
This refines C-010/C-141-C-144; external-client integration remains implementation work.

## C-258 - FuelCheck incremental acquisition remains gated despite maintainer evidence.
Status: **MAINTAINER-REPORTED / REPEATABLE VERIFICATION PENDING**. Chris reports independent NSW/TAS `/prices/new`
cursors using the same API key; his `getprices.py -s <state>` and cache work support separate state acquisition.
This meaningful maintainer/implementation evidence is neither UNKNOWN nor reproducibly VERIFIED. Tests must cover
NSW -> TAS, TAS -> NSW, full `/prices` interaction, separate clients, lost-response/recovery and relevant provider-day
rollover. Initial production incrementals remain disabled/gated, superseding v0.3's normal incremental polling as
production direction. C-086-C-091 retain baseline/recovery rationale without proving cross-state cursor interaction;
incremental absence remains non-destructive.

## C-259 - Durable user resources express explicit monitoring intent.
Saved Locations have opaque stable IDs, editable aliases, fixed v1 coordinates, configurable radii, preferred
canonical fuels, selected ranks and optional market history. Map/manual input and one-time Home/optional Zone
coordinate copies do not create live references; live trackers/mobile origins and route corridors remain future-only.
Favourite Stations reference structured station identity and require at least one explicitly selected monitored fuel,
never automatic monitoring of every fuel. Metadata changes, outages and temporary fuel unavailability preserve the
resource/selections; permanent closure requires reliable evidence. Ranked-output identity is location ID + canonical
fuel + rank and survives winner changes. One default result and one-to-three initial UI ranks are v1 presentation
choices only. Renaming preserves identity; configuration remains editable through normal HA flows.

## C-260 - HA outputs are explicitly selected and coverage-qualified.
Explicit user intent selects persistent outputs: numeric sensors per Favourite Station fuel and selected ranked
prices, Saved Location summary/status, Favourite Station status, and provider diagnostics disabled by default.
Discovery creates no automatic station entities or entity expansion; transient search uses a response-returning
action/service. Critical numeric/history data must not exist only in attributes. Pump prices use measurement, not
accumulated-total semantics; missing prices never become zero. Geography determines relevance; enabled, relevant,
available, queried and contributed remain distinct, with missing relevant coverage visible. Shared acquisition may
serve many outputs. Exact HA implementation details remain open and v0.32 Core invariants remain in force.

## C-261 - History combines HA Recorder with optional FPA semantic history.
HA Recorder follows the user's configuration. FPA semantic history is opt-in, off initially and attached only to
durable resources; histories for every transient discovered station are excluded. Favourite history supports trends,
volatility, recent extrema, cycles and relative cheapness. Location market snapshots retain lowest qualifying price,
winning identity, median, meaningful high/spread, qualifying count, completeness, contributing providers and source/
freshness context, optionally bounded top-N detail. Durable user configuration, replaceable runtime cache and semantic
history remain separate. No physical history-storage engine, retention duration or predictive "best day to buy" claim
is approved; later descriptive/predictive work remains possible. Existing checkpoints do not implement this history.

## C-262 - QLD and WA authority replies advance specific evidence gates.
The supplied QLD response of 6 October 2026 supports non-publishing/private HA use as Data Consumer, subject to normal
registration/API/terms, without guaranteeing credentials to every individual. It supports decentralized per-installation
acquisition. The supplied WA response of 5 October encourages developer RSS use with FuelWatch attribution:
**SUPPORTED - TERMS CONSTRAINED**. RSS is as-is, has no arbitrary-radius query, and no numeric polling limit was supplied;
the authority asks that it not be polled too frequently. Department terms and commercial-use restrictions remain;
commercial-use compatibility remains unresolved because the applicable Department terms restrict commercial use and
require proper assessment before public release. Local radius filtering/ranking belongs in FPA Core. These replies
supersede only the corresponding pending-answer statements, not all release gates.

Details and provenance for C-256-C-262 are recorded in [Architecture and UX v0.33](FPA_ARCHITECTURE_AND_UX_v0.33.md),
Provider Authority Updates v0.33, and
the documentation milestone. Earlier decision IDs and historical wording are retained.

## C-263 - SA Provider Client Contract WIP v0.1 is the controlled implementation baseline.
Approved 8 October 2026: the SA Provider Client Contract WIP v0.1,
including Appendix A, becomes the controlled baseline for Chris's first SA native-client implementation tranche.
The supplied contract is preserved exactly. Its draft wording is retained as source text; this decision and
v0.35 milestone record establish the controlled WIP status. This is not v1.0,
completed implementation or complete verification of the production SA binding. Subsequent contract changes require
an explicitly versioned revision; this documentation milestone implements no SA provider code.

## C-264 - Native products are product-neutral and characteristics require evidence.
The native boundary uses SaProductDTO and preserves unfamiliar products without requiring canonical mapping.
Native identity, canonical identity and characteristics remain distinct. Optional octane, cetane, blend and additive
metadata preserves source evidence without inferring chemistry, equivalence or performance. Octane is not a unit;
RON, MON and AKI remain distinct and an unknown method is not guessed. An evidenced AdBlue/DEF/AUS 32 product is a
separate auxiliary automotive fluid, not diesel, a diesel grade or an additive mixed into fuel. Its provider exposure
is not assumed. Canonical classification and mapping remain downstream of the shared client.

## C-265 - Station location and timezone are enrichable properties, not identity.
Location and timezone may be unresolved without invalidating reliable station identity. Canonical enrichment carries
provenance; address geocoding and geographic timezone resolution remain downstream of the shared native client.
Canonical station timezone uses an IANA identifier rather than a fixed offset. The client preserves provider timezone
information and source timestamp semantics, returning aware instants when established and raw evidence otherwise.
Absolute instants do not depend on resolved station timezone. Operations requiring local civil-time interpretation
remain unresolved without sufficient evidence; host timezone is not a fallback. Enrichment does not overwrite source
timestamps or rejuvenate retrieval times.

## C-266 - Native price acquisition preserves exact numeric semantics.
Prices must not pass through binary float, including before Decimal construction. Preserve exact native values and
evidenced encoding, scale, currency and quantity basis; use exact integer/decimal arithmetic without display rounding.
Missing data does not become zero. The documented unavailable sentinel remains unavailable evidence, never an ordinary
price. Malformed/non-finite numeric input is rejected rather than disguised as a priced or valid missing observation.
Current authorized responses must confirm the applicability of the recorded SA encoding.

## C-267 - Native pagination and incremental recovery state remain within acquisition.
Provider-native cursors, checkpoints and durable continuation state belong to acquisition orchestration and never
enter Core-facing canonical results. NativeBatch carries scope, exhaustion and acquisition evidence without cursor
state or canonical reconciliation authority. Exhaustion alone does not establish complete coverage or absence
authority. Initial SA client implementation does not require incremental acquisition.

## C-268 - NativeBatch makes record loss and acquisition outcomes explicit.
NativeBatch requires had_rejections, supplies rejected_count when reliable, and retains bounded warnings for rejected
records. Valid siblings may survive, but material loss weakens exhaustive claims. Missing optional product metadata
and unfamiliar products are not automatically malformed. Successful empty, partial and failed acquisitions remain
distinct; partial failures carry incomplete evidence and a structured failure, while fatal failures are not returned
as successful empty batches. Cached records retain their underlying retrieval times.

## C-269 - Client capability is distinct from runtime and account state.
Capabilities describe implemented, evidenced operations. They do not establish account authorization, enabled state,
geographic entitlement, quota availability, result completeness or production readiness. Configured, enabled,
authorized, relevant, available, queried and contributed states remain separate. Optional capabilities, including
non-fuel product exposure and incremental acquisition, are declared only when supported by evidence and implementation.

The SA contract is the authoritative interface
for C-263-C-269; these entries summarize its decisions without duplicating the contract.

## C-270 - FuelCheck Provider Client Contract WIP v0.1 is the controlled implementation baseline.
Approved 8 October 2026: the NSW / ACT / Tasmania FuelCheck Provider Client Contract WIP v0.1,
including Appendix A, becomes the controlled baseline for the first maintained-client refactor tranche.
The approved final refinement is preserved with document-control formatting and transient status text removed.
This is a controlled WIP baseline, not a production-final contract or complete production binding verification.
Future contract changes require an explicitly versioned revision. The v0.36 milestone
records provenance, validation and the implementation boundary; no client or provider code is implemented here.

## C-271 - Provider contracts combine common FPA semantics with implementation-grounded bindings.
Common identity, product, exact-value, time, scope, outcome and diagnostic semantics combine with provider-specific
evidence and bindings. Endpoint shapes need not match. FuelCheck retains richer native reference, bulk, station,
nearby and optional incremental capabilities without defining Core user semantics, geometry, ranking or coverage.
The independently usable native client does not import FPA or Home Assistant domain classes. The frozen SA contract
is unchanged; provider-specific authentication, selectors, sentinels, scales and cadence are not copied across providers.

## C-272 - FuelCheck native identity is lossless and namespace binding remains evidence-gated.
Native IDs retain type and significant formatting; station code, stationid and price stationcode are not silently
substituted or coerced. Geographic jurisdiction, request selector and native identity namespace remain separate.
Missing state never defaults to NSW. NSW/ACT namespace sharing and a separate TAS namespace remain a working
hypothesis, not a verified binding. C-256 remains in force: ambiguous or unresolved identity is withheld from canonical
admission, and nearby coordinates or acquisition routes alone cannot establish namespace. ACT remains geographically ACT.

## C-273 - FuelCheck preserves exact native prices and evidenced source-time meaning.
Native prices must not pass through binary float, including JSON decoding before Decimal construction. Exact finite
values, encoding, currency and quantity basis require evidence; missing and unavailable prices never become zero.
Source timestamps retain raw meaning and uncertainty and become aware instants only when interpretation is evidenced.
Host, HA and search-origin timezones are not fallbacks. Source, retrieval, cache-delivery and publication times remain
distinct; cache service or enrichment cannot rejuvenate data. SA-specific price sentinels and scales are not FuelCheck rules.

## C-274 - FuelCheck incrementals remain optional and acquisition-owned.
C-258 remains authoritative: /prices/new is optional and initially disabled/gated, with maintainer reports still awaiting
repeatable verification. Full/reference acquisition must work without incrementals. Explicit or implicit provider-native
cursor, checkpoint and recovery state remain inside acquisition and never enter Core-facing results or diagnostic exports.
Safe recovery summaries are projections only, not control interfaces or proof of cursor correctness. Incremental absence
remains non-destructive; no verification gate is closed by this documentation milestone.

## C-275 - Attempt evidence survives canonical publication rollback.
Provider/API attempt evidence records work actually performed and is distinct from validated acquisition/publication state.
Real attempts remain accounted for if later parsing, a required transaction step or publication fails or rolls back.
This explicitly clarifies C-089's attempted-call accounting and C-104's restart persistence, distinguishing HTTP attempts,
native acquisitions and FPA logical demand from committed success. Bounded/versioned aggregates expose epochs, resets,
persistence coverage and crash uncertainty; provider receipt or billing is not inferred from transport dispatch.
C-101's requirement to encode request accounting in the canonical checkpoint is refined only for independent attempt
evidence: canonical repository and acquisition/publication lifecycle state still commit as one coherent generation.
C-102-C-103 candidate-state publication and rollback protections remain unchanged. A failed publication cannot advance
the committed baseline, and rollback cannot erase earlier provider attempts. Existing accounting can lose candidate
attempt history on a later failure; correcting that requires separately scoped implementation and acceptance tests.
No persistence mechanism is selected here and repository atomicity is unchanged. Diagnostic observer/export failures
must not change acquisition, retries or scheduling; accounting persistence degradation is not a provider failure.

## C-276 - Provider observability has common FPA semantics with provider-specific extensions.
FuelCheck is the first provider with implementation-grounded request/accounting diagnostics for FPA. Its principles are
the direction for common provider observability, not a FuelCheck-only feature: operation/request accounting, retries/rate
limits, cache behavior, acquisition duration, source/retrieval age, scope/result/exhaustion, rejection/data quality,
typed provider failures, contribution/availability state and privacy-safe diagnostic export. Provider-specific diagnostics
extend that model. A later provider-neutral specification should cover SA, QLD, NSW/ACT/TAS, WA, VIC and future providers.
This decision does not create that specification or rewrite the frozen SA contract.

## C-277 - Diagnostic exports are bounded, allowlisted and independent of business logic.
Exports use explicit allowlists and bounded, sanitized fields. They must not expose credentials, tokens, headers, raw
provider payloads, native cursors or cursor hashes/checkpoints, precise personal coordinates, user labels or arbitrary
exception internals. Internal evidence must not be serialized wholesale. Diagnostics never drive business logic:
required typed acquisition metadata and lifecycle state remain authoritative when exports/entities/logging are disabled
or fail. Provider diagnostic entities remain disabled by default; detailed traces are developer/test-only.

## C-278 - The FuelCheck contract controls the existing HA integration change backlog.
Contract section 26 records the backlog for refactoring/migrating nsw_tas_fuel_station toward FPA: source/configuration
separation, Favourite versus Saved Location ownership, structured identity, product handling, exact prices/times,
request fan-out/cache strategy, stable selected ranked outputs, refresh policy, diagnostics and eventual HA migration.
The backlog preserves explicit user intent and requires deliberate mappings for configuration, registry identity and
history continuity. It does not authorize implementation, live deployment or changes to Chris's repositories in this
milestone. The full backlog remains in the contract rather than being duplicated here.

The FuelCheck contract is the authoritative
interface for C-270-C-278. The v0.36 milestone records document control and future-design notes.

## C-279 - The FuelCheck refactor specification controls implementation planning.
Approved 8 October 2026: the FuelCheck Maintained Client Refactor Specification WIP v0.1
is the controlled implementation plan derived from the frozen FuelCheck provider contract, intended for maintainer
review. The provider contract retains authority over native semantics, DTOs and evidence gates. FC-20 requires truthful
native attempt evidence independently of acquisition success; persistence ownership follows the approved observability
design without requiring shared-client dependencies on FPA repository/storage classes. C-275 is unchanged.
Future specification changes require an explicitly versioned revision. Control of this plan does not authorize client
implementation, live HA changes or production deployment. Provenance and review packaging are recorded in v0.37.

## C-280 - The provider observability specification controls the common model.
Approved 8 October 2026: the Provider Observability and Diagnostics Specification WIP v0.1
is the controlled provider-neutral diagnostic/accounting model, with FuelCheck as its first implementation target.
This fulfills C-276's direction and retains C-275's attempt-evidence/publication boundary and C-277's privacy and
business-logic independence. Provider-specific extensions remain bounded and evidence-based. Future provider contracts
should reference the controlled specification rather than repeat its common semantics; frozen SA and FuelCheck
interfaces are not silently revised. Subsequent specification changes require a versioned revision. No production
deployment or runtime change is authorized by this documentation control.

## C-281 - Unavailable observability measurements are not measured zero.
An unavailable or unsupported measurement MUST remain unknown/not-applicable; it MUST NOT be represented as zero.
This explicitly clarifies the common observability model in C-276-C-277 and Document B section 4. A numeric zero
represents measured zero activity within the declared measurement level, epoch and coverage, not absent instrumentation,
unsupported capability or lost history. Resets, corrupt/missing persistence and crash uncertainty remain explicit under
C-275 and the controlled observability specification. No new counter or persistence mechanism is introduced here.

The v0.37 milestone records both specification freezes, hashes, provenance,
review questions and validation. Earlier decisions remain unchanged.

## C-282 - Objectives and Product Vision controls high-level product intent.
Controlled in v0.38 on 9 October 2026: [Objectives & Product Vision v0.1](docs/development/ARCHITECTURE.md),
dated 8 October 2026, is the controlled high-level product intent document. Its Appendix A is the current dated
eight-jurisdiction provider-status summary, replacing earlier summaries as the high-level project reference.
It does not replace detailed architecture decisions, contracts or specifications; controlled decisions/contracts
remain authoritative for implementation semantics where they conflict with the summary. Updates require explicitly
versioned document control, including appendix revisions as authority/API evidence changes. Access and authority
updates advance only the evidenced gates and do not establish complete release readiness. This single control
decision implements the maintained-view intent of C-202/C-208 without duplicating C-262 or C-270-C-281.
The v0.38 milestone records provenance, hashes, validation and unchanged implementation scope.

## C-283 - SA and QLD share a common provider-family client direction.
Recorded 9 October 2026: Chris reports obtaining a QLD customer token and directly testing SA and QLD in Postman,
with the same request succeeding after changing only URL and access token. This materially strengthens the shared
provider/API-family interpretation beyond C-029/C-042's cache/parsing reuse. One shared provider-family client is
now the preferred implementation direction unless controlled verification exposes a material incompatibility.
This is maintainer-reported implementation evidence, not complete provider-specification verification. Endpoint,
schema, authentication, reference/price behavior, errors, limits/retries, cadence, missing/unavailable values,
legal/attribution requirements and jurisdiction-specific extensions still require comparison. Jurisdiction-specific
credentials, policy, provenance and lifecycle remain distinct under C-042. No common production client contract is
frozen here; the existing SA contract is unchanged and may require later controlled refactoring after verification.
The v0.39 evidence milestone records provenance, limitations and prototype boundaries.

## C-284 - Candidate B is the accepted Home Assistant ownership architecture.
Approved in v0.41 on 9 October 2026: FPA uses one config entry per provider connection, separate durable FPA
resource/preferences ownership, and a shared runtime linking connections to durable resources. Provider credentials,
authorization and disposable connection state belong to provider entries. Favourite Stations, Saved Locations,
selected products, ranked-output definitions and intended stable entity identities belong to the durable owner.
Durable FPA resources/entities intended to survive provider removal **MUST NOT be owned solely by the disposable
provider config entry**. Their identity must not derive from connection entry IDs, credentials, display names or
transient runtime objects. Provider removal makes retained resources unresolved/unavailable; re-add resolves their
associations without duplication. HA reauth is entry-scoped; provider connections require independent repair lifecycles.

This decision accepts executed synthetic evidence, not source inspection alone:
retained spike report and acceptance matrix (archived commit a9664ed45aa7b2d1b4615474446474f568bc7fd6)
at commit `a9664ed45aa7b2d1b4615474446474f568bc7fd6` on `spike/ha-ownership-candidate-b`.
Archived Linux lifecycle CI run `37872902519` recorded 12/12 tests passing
on each of HA Core 2026.9.4 and 2026.10.0, with no observed behavioral difference; the
general FPA CI run `37872902457` recorded 395 passing tests.
The evidence covers initial ownership; auth failure and cancelled reauth preserving resources; successful reauth
preserving the connection entry ID and durable registry identities; provider removal/re-add; fresh-instance restart
from serialized storage; separate and concurrent provider failures; safe flow/repair cleanup on removal during reauth;
and polling with diagnostics disabled. The registry control demonstrated **3 -> 2 -> 0** active entities: removing
the provider deleted its disposable probe, retained both durable entities, and removing their actual owner deleted them.

The proof validates HA lifecycle/ownership semantics. It does not prove real provider OAuth or credential validation,
production Config Flow UX, physical-disk failure durability, production FuelCheck behavior or any production provider
implementation. These remain implementation/test concerns, not reasons to leave ownership undecided. The restart
proof uses a fresh HA instance and JSON-serialized test storage, not a physical-disk/process-failure test. The exact
production persistence mechanism, unique-ID encoding, migration and multi-account selection remain implementation
design work; the spike's owner-entry data store is evidence, not a mandated production class layout.

The experimental branch/report/tests/workflow remain separate retained evidence and are not merged wholesale into
main. Acceptance supersedes earlier pending-ownership-spike planning only; it does not change frozen contracts or
authorize live HA changes. Milestone v0.41 records validation and the next sequence:
common observability foundation first, then FuelCheck consuming those common interfaces, then controlled live NSW
validation using the external benchmark framework.

## C-285 - Provider API access is user-owned and never centrally operated by FPA.
Fixed architectural requirement approved by the user on 12 October 2026 (Australia/Sydney).
Every FPA user obtains and manages their own provider-issued API credentials wherever credentials are required.
FPA will never operate as a central application operator, credential broker, shared API account or API proxy.
This strengthens C-203 and is consistent with C-284's independent provider config entries and shared local aggregation.
NSW/ACT reuse of one appropriate FuelCheck connection under CFG-08 occurs within that user's installation;
it does not permit credentials or an API account to be shared across FPA users.

Legitimately anonymous public APIs requiring no credentials are permitted only when anonymous access and applicable
terms are verified. Publicly viewable data or a working endpoint alone does not establish anonymous API permission.
Each provider's individual registration instructions, eligibility, permitted HA use, credential lifecycle and terms
must be verified and documented with source/date evidence before its connection is offered as available.
If a provider cannot support compliant user-owned access, its FPA adapter remains unavailable until that limitation
is resolved; FPA must not work around it with a central account, broker or proxy. Unresolved access evidence remains
an open provider gate. Offline investigation may continue under existing gates without implying release clearance.

Credentials and provider-issued authentication tokens remain local to each user's HA provider entry and its
provider-owned authentication runtime, following C-144/C-284. They must not be copied to the durable FPA resource
owner, embedded in FPA releases, or included in logs, errors, diagnostics or shared fixtures. Shared test material
uses synthetic credentials only. Protected HA backup/restore remains subject to existing security policy; no custom
credential export or central credential custody is authorized. Users manage registration, renewal, rotation and
revocation with the provider; entry-scoped validation/reauth and provider failure isolation remain unchanged.

This decision explicitly supersedes C-145's exception allowing future central operation and any qualification in
C-203 that treats user-owned access as merely an architectural intent. C-203's caution about unverified provider
eligibility remains valid: this fixed policy does not establish a provider's permission or guarantee individual access.
C-145 and C-203 remain unchanged as historical decisions.

The corresponding O-06 exception in
[Objectives & Product Vision v0.1](docs/development/ARCHITECTURE.md)
is also superseded. That frozen document remains unchanged; C-282 makes architecture decisions authoritative where
the objectives summary conflicts. Pending controlled Objectives & Product Vision v0.2 revision: remove O-06's
central-service exception and align its wording with C-285 through versioned document control. No v0.2 revision is
created by this decision. No provider's actual individual eligibility or access gate is deemed verified by this policy,
and no frozen provider contract, identity, geometry, freshness, incremental or completeness semantics are changed.

## FPA-STATION-METADATA-01 — Mutable names and brands

Owner approved 27 November 2026. Station names, brands and ownership are
provider-reported mutable metadata. Supported native IDs and identity
continuity govern reconciliation, quarantine and stable consumer association.
VIC implements the revised policy on its reviewed development branch for
consolidated Dev73. Earlier fatal treatment of name/brand disagreement is
superseded only within the documented continuity and provenance rules.
See the [permanent decision](docs/decisions/FPA_STATION_METADATA_RECONCILIATION_01.md)
and [Dev73 UI-05A](docs/development/ARCHITECTURE.md).


## FPA-BETA-01 — Combined extrema and bounded WA publication

Owner approved 3 December 2026. Two combined HA extrema use the same eligible
configured-scope observations as Stats: current, WA published daily, VIC 24h
delayed and other supported delayed observations. Classification is descriptive;
future-effective, expired and ineligible observations remain excluded. Reuse the
existing cached group extrema, with no additional dataset scans, provider calls
or polling. The separate authoritative shared library is unchanged.

WA's internal precautionary persistent-surface exclusion is lifted only for
these two locally calculated extrema and their normal HA measurement history.
The rationale is the same personal, non-commercial use of FuelWatch information
already applied to nearest/cheapest and on-screen extrema. Required attribution,
access confirmation and request safeguards remain. No blanket WA dataset archive,
private observed-price history, redistribution or other provider-policy change is
authorised. No explicit documented binding prohibition on this bounded use was
identified; the superseded text recorded a verification gap, not a quoted ban.

The owner explicitly chose new combined IDs after reviewing the Recorder scope
conflict. Earlier temporal IDs/history remain untouched and are retained disabled;
no series is relabelled, merged or deleted. Fixed combined identities include fuel,
geographic scope and extrema role. Fresh histories must not inherit the earlier
current-only IDs. No public-main merge, new beta publication, provider access or
live HAOS deployment is authorised. Immutable v0.2.0b3 remains unchanged.

## FPA-ARCH-01 — provider transport separation and permanent conformance

Owner approved D1–D4 on 5 December 2026 against v0.2.0b4 and the completed
FPA-OVERVIEW-01 / FPA-ARCH-REVIEW-01 assessments. Maintain two repositories;
extract the existing QLD/VIC/WA helpers and shared transport Client into the
HA-independent library. Keep host compliance/document/storage/lifecycle hooks
and the single authoritative accounting transaction. FuelCheck/NT transport,
storage formats, entities and behaviour remain unchanged. No new framework,
acquisition engine, migration or provider permission is authorised.

The permanent owner/responsibility matrix, justified pilot exceptions and
proportionate conformance checks are maintained in the existing
[architecture guide](docs/development/ARCHITECTURE.md#permanent-architectural-conformance--fpa-arch-01).
Material departures require explicit approval. Retained onboarding can progress
independently of later architecture slices; it is excluded from this extraction.
Offline implementation, verification, local changed-file delivery and guarded
development workflow are authorised. Main merge, release/library publication,
live provider calls and operational HAOS changes remain separately gated.


# FPA Search Coverage & Completeness Contract — v0.15

## Why this exists
"Cheapest" has already been defined as the lowest qualifying price within the requested search area. That claim is
only defensible when FPA has data from every configured/available provider materially required to cover that area.

A result can therefore be numerically correct for the data FPA received yet incomplete for the geography requested.

## Three states
### COMPLETE
Every provider determined relevant to the requested search area is configured and successfully contributed usable
search data. FPA may make the strong area claim: **Cheapest within 25 km**.

### PARTIAL
At least one relevant provider is unconfigured, unavailable, authentication-failed, rate-limited, stale beyond the
accepted contract, or otherwise failed to contribute. FPA must qualify the result, e.g. **Cheapest from available
providers within 25 km** and expose which coverage is missing.

### UNKNOWN
FPA cannot determine which providers are relevant to the requested area. It must not silently upgrade this to
complete. This protects early implementations before robust jurisdiction/provider coverage geometry exists.

## Border example
A Bangalow-area search with a sufficiently large radius may extend into Queensland. If NSW FuelCheck succeeds but
Queensland is not configured, NSW results remain useful, but FPA must not claim that the winning NSW station is the
cheapest station in the whole requested radius.

If both relevant NSW and QLD providers are configured and both succeed, the cross-provider ranking may make the
strong radius-wide claim.

## Provider failure after successful setup
Completeness is evaluated per search/refresh, not merely from configuration. A configured QLD provider that times out
or is rate-limited makes that search partial. Last-known cached data may still be shown under the separate freshness
contract, but must not be confused with a fully successful live refresh.

## Search geometry
Core does not infer state/provider coverage from crude state abbreviations or hand-written borders. Search
orchestration must determine which providers can materially cover the requested area using maintained jurisdiction
geometry/provider coverage metadata. Until that component can make the determination, coverage is UNKNOWN.

## UI contract
Ordinary users should not need to understand provider internals. Prefer concise status:
- `Coverage: Complete`
- `Coverage: Partial — Queensland unavailable`
- `Coverage: Unknown`

Diagnostics may expose provider IDs, error classes and timestamps.

## Cheapest wording
Strong wording such as **Cheapest within 25 km** requires COMPLETE coverage.

For PARTIAL/UNKNOWN coverage use qualified wording such as **Cheapest found from available data within 25 km**.
Never convert absence of a provider into evidence that no cheaper station exists there.

## No-result distinction
"No matching station found" and "no matching station exists" are not equivalent. With partial/unknown coverage FPA
may only assert the former.

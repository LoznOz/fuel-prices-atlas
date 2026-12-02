
# FPA Cached / Stale Provider Fallback Contract — v0.20

## Purpose
A provider refresh can fail while FPA still holds a previously valid observation. Throwing that observation away can
make FPA less useful; silently treating it as a successful live refresh can make FPA misleading. This contract keeps
those concerns separate.

## Contribution classes
- **LIVE** — data contributed by the successful current provider operation.
- **CACHED_FRESH** — previously retrieved data remains inside its provider/FPA fresh window.
- **CACHED_STALE** — previously retrieved data is beyond the fresh window but has not expired.
- **NONE** — no usable contribution exists.

Expired observations never rank.

## Ranking
LIVE, CACHED_FRESH and CACHED_STALE observations may rank if they independently satisfy the existing eligibility
rules (current temporal class, requested fuel, radius, availability and not expired).

The result must retain each observation's freshness so presentation can show that a winning price is cached/stale.

## Completeness
Cached fallback is useful evidence, but it does not erase a failed current refresh.

A provider contributes to COMPLETE coverage only when the current provider operation succeeded and its admitted
contribution is LIVE or CACHED_FRESH.

Therefore:
- successful NSW LIVE + failed QLD CACHED_FRESH => PARTIAL;
- successful NSW LIVE + failed QLD CACHED_STALE => PARTIAL;
- successful NSW LIVE + successful QLD LIVE => COMPLETE;
- successful provider operation serving CACHED_FRESH under an explicit provider contract may remain COMPLETE;
- CACHED_STALE never proves COMPLETE.

This is intentionally conservative. Provider-specific contracts may define a successful operation that legitimately
returns a still-fresh cache, but a network/auth/rate-limit failure cannot be relabelled as success by Core.

## Headline
If a cached fallback wins while coverage is partial, the area-wide claim remains qualified:
`Cheapest found from available data within N km`.

The UI should additionally expose freshness close to the winning value, e.g. `cached` or `stale`, and an age/update
time where useful. Do not bury stale status only in diagnostics.

## Failed refresh
A failed refresh never changes `retrieved_at`/`observed_at` on the cached observation. Otherwise stale data would be
artificially rejuvenated.

## Expiry
Once an observation reaches EXPIRED it is excluded from ranking. The provider remains relevant but non-contributing,
so coverage is PARTIAL unless another authoritative source legitimately covers the same required scope.

## Mixed-result principle
A search result is allowed to mix live and cached observations. This is preferable to discarding useful evidence,
provided provenance/freshness remains attached and the coverage claim is not strengthened.

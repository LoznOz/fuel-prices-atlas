# FPA Search Orchestration Contract — v0.19

## Purpose
Join the previously separate provider-relevance, provider-execution, ranking and coverage contracts into one truthful search result.

## Pipeline
1. Resolve which provider jurisdictions intersect the requested straight-line search circle using maintained geometry.
2. Record whether each relevant provider is configured and whether this search/refresh succeeded.
3. Rank candidates only from relevant providers that successfully contributed.
4. Preserve useful results when another relevant provider is missing or fails.
5. Derive coverage status and user-facing claim from the same evidence.

## Claim rules
- COMPLETE + results: `Cheapest within N km`.
- PARTIAL + results: `Cheapest found from available data within N km`.
- No matching result: `No matching station found in available data within N km`.

The last wording is intentionally conservative even with COMPLETE provider coverage: a provider feed is evidence about returned data, not a proof that a physical matching station cannot exist outside/provider errors or data-quality defects.

## Failed-provider isolation
A provider that failed the current search cannot contribute a candidate merely because old candidate objects are still present in a caller/cache. Cached fallback is a separate freshness policy and must be explicitly admitted under that contract.

## HA boundary
The orchestration result is domain data. The eventual HA layer may render friendlier labels and diagnostics, but must not strengthen the claim beyond the Core coverage status.

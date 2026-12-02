# FPA Provider Adapter Conformance Suite II — v0.30

## Typed failures
Provider adapters normalise operational failures into explicit classes:
- authentication;
- rate limit;
- network;
- malformed provider data;
- partial data;
- unknown product/reference data.

Authentication failure is not blindly retried. Rate limiting is retryable and may carry a provider-supplied
`retry_after_seconds`. Network retry policy remains coordinator/provider-policy controlled.

## Partial success
Partial data is not automatically treated as success. If the acquisition result is demonstrably complete for the
authoritative scope being requested, it may be accepted with a warning. Otherwise that scope is rejected rather
than silently publishing a misleading incomplete cheapest/ranking result.

## Product mapping
Native product codes are canonicalised only through explicit mappings supported by provider reference data or an
FPA-reviewed mapping. Product names are not fuzzy-matched into a canonical fuel type.

An unknown provider code is retained as an unknown native code for diagnostics/evidence. It must not silently become
U91, PDL, E10, etc. This is deliberately conservative because a wrong fuel equivalence corrupts rankings.

## Retry responsibility
Adapters classify failures and preserve provider retry hints. The coordinator owns scheduling/backoff so multiple
entities do not independently retry the same failed provider request.

## Security
Authentication errors and diagnostics must not expose client secrets, tokens or credentials. Raw provider exception
text should be sanitised before becoming user-visible diagnostics; provider adapters should expose structured
failure information instead.

## Next layer
Conformance III should exercise authoritative-scope completeness, provenance/freshness, cross-border search/timezone
behaviour and request coalescing against concrete provider fixtures, beginning with FuelCheck NSW/ACT/TAS.

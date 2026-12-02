# FPA Provider Adapter Conformance Suite — v0.29

## Purpose
Every provider adapter must emit the same truthful FPA Core model even though upstream APIs differ.

## First executable conformance gates
A normalised provider batch is rejected from conformance if it:
- changes provider identity between station/product/price records;
- emits duplicate native station IDs within the batch;
- emits invalid coordinates;
- emits negative prices or an empty unit;
- emits timezone-naive timestamps;
- emits a price whose temporal class is not declared by provider capabilities;
- emits a price for a station absent from that batch.

These checks occur after provider-specific parsing and before HA-facing behaviour relies on the batch.

## Capability honesty
Adapters must declare what they can actually provide. A provider declaring only current prices cannot quietly emit
future, delayed or historical observations. Conversely, a provider such as WA may declare future-price capability
when its evidence gate permits implementation of tomorrow-price acquisition.

## Timestamp rule
All datetimes crossing the adapter/Core boundary are timezone-aware. Provider-local timestamps must be resolved using
the station/provider jurisdiction timezone before entering Core. This is particularly important around DST borders
and for NSW/QLD searches near Tweed Heads.

## What this suite deliberately does not standardise
The suite does not require identical upstream request patterns. Bulk feeds, radius endpoints, incremental endpoints,
OAuth, static credentials and no-auth feeds may all conform. Request coalescing and provider quotas remain
provider-policy concerns.

## Next conformance increments
The next executable layers should cover:
1. typed auth/rate-limit/network/malformed-data failures;
2. product/reference-data mapping without guessed equivalence;
3. authoritative scope and partial-success semantics;
4. freshness/provenance;
5. search geometry and cross-border timezone behaviour;
6. request-accounting/coalescing expectations.

FuelCheck NSW/ACT/TAS is the first concrete adapter against which these generic gates can be exercised.

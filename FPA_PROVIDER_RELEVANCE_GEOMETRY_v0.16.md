
# FPA Provider Relevance / Coverage Geometry — v0.16

## Decision
Use maintained Australian jurisdiction boundaries to decide which provider(s) can materially intersect a location/
radius search. Do not use a station's state label, the search centre's state, crude latitude tests, or a fixed
"near-border" distance.

## Authoritative geometry source
The preferred national source is the Australian Bureau of Statistics ASGS Edition 4 (2026) State and Territory
digital boundary dataset. ABS publishes State/Territory boundaries in GeoPackage and Shapefile form using GDA2020,
and also exposes geospatial web services.

FPA should consume a compact, versioned derivative suitable for local/offline Home Assistant use rather than make an
ABS web-service request for every fuel search. The derivative must retain source edition, attribution and generation
metadata so it can be refreshed deliberately when the authoritative dataset changes.

## Why local geometry
Provider relevance is needed before contacting providers and must remain available if an external geometry service is
offline. Fuel searches should not gain another cloud dependency merely to identify Australian state boundaries.

## Search semantics
A radius is the existing FPA straight-line ("as the crow flies") search circle. A provider is relevant when the
search circle intersects a jurisdiction served by that provider.

This is independent of:
- whether that provider is configured;
- whether authentication succeeds;
- whether it returns matching stations.

Those dimensions are handled by the coverage/completeness contract.

## Multi-jurisdiction providers
One provider may cover several jurisdictions. Provider IDs are de-duplicated after geometry intersection. This is
important for the current FuelCheck evidence model covering NSW/ACT/TAS.

## Mobile and saved locations
The resolver consumes arbitrary latitude/longitude/radius input. It is not tied to the HA home coordinates, so the
same logic supports saved locations, mobile/vehicle position and travel searches.

## Islands/coasts
State/Territory geometries may be multipart. A circle can intersect a jurisdiction polygon without a matching road
fuel station existing there. Relevance therefore means "provider could be required for completeness", not "a station
must exist".

## Failure mode
If authoritative geometry is unavailable/corrupt or a jurisdiction/provider mapping is not known, callers must retain
UNKNOWN coverage rather than infer completeness.

## Implementation boundary
`provider_relevance.py` defines the provider-neutral contract and dependency-injected geometry protocol. v0.16 does
not bundle a large ABS dataset or add a GIS dependency. A later packaging step will select and validate the smallest
maintainable local geometry representation.

This deliberately follows FPA's "abstraction requires evidence" rule: geometry semantics are now fixed; storage/GIS
technology remains replaceable.

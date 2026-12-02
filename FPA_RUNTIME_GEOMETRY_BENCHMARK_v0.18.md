
# FPA Runtime Geometry Benchmark — v0.18

## Objective
Test whether the packaged ABS ASGS 2026 100 m derivative can be queried in Home Assistant without Shapely,
GeoPandas or PyProj at runtime.

## Implementation
`ABSJurisdictionGeometry` is pure Python/standard library. It loads the local GeoJSON once, builds per-jurisdiction
bounding boxes, performs point-in-polygon tests, then calculates boundary proximity in a spherical great-circle cross-track segment distance only when required. The geometry remains the v0.17 ABS-derived 100 m asset.

## Reference comparison
Development benchmark compared the pure-Python engine with Shapely intersections on the same derivative projected to
Australian Albers (EPSG:3577). Test set: **700 deterministic queries** — 400 broad Australia-wide searches plus
300 boundary-biased searches sampled around actual geometry vertices, with radii from 1 to 200 km.

Raw projected-reference disagreements: **1 / 700**. The sole case was a 200 km Gulf-region query: Australian Albers planar distance to Queensland was about 199.90 km, while an ellipsoidal GDA2020/GRS80 geodesic check to the nearest boundary point was about 201.11 km. The pure runtime engine excluded Queensland, consistent with FPA's straight-line/geodesic radius semantics. **No unresolved semantic mismatches remained after adjudication.**

Pure-Python time for all eight jurisdiction checks across the 700 queries: **13.975 s** in this development
runtime (about **19.96 ms/search**). Peak traced Python allocation while loading a second geometry
instance was about **26.5 MB**. These figures are environment-specific and are engineering evidence, not HA hardware guarantees.

## Named regressions
The runtime engine also passes Bangalow, Tweed Heads, Coolangatta, Canberra, Albury, Cameron Corner, Eucla, Darwin,
Hobart and the Mildura warning case established in v0.17.

## Decision
The result is sufficient to keep GIS libraries out of the HA runtime dependency set. Shapely/PyProj remain development
validation tools only. Load one geometry instance per FPA runtime/data service and reuse it; do not instantiate it per
entity or per station.

The spherical boundary-distance helper is deliberately limited to provider-relevance circle intersection. It is
not a general routing/distance engine and must not replace FPA's canonical station-distance calculation.

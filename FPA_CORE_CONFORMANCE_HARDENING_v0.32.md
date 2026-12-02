# FPA Core Conformance Hardening - v0.32

## Scope
Harden authoritative scope, normalized batch conformance and repository reconciliation. This change does not implement
FuelCheck acquisition or change provider authentication, endpoints, freshness, quota, legal facts or HA behavior.

## Validated scope
AuthoritativeScope validates provider identity, dataset and jurisdiction metadata at construction. The dataset vocabulary
remains prices, prices_incremental and reference. Optional product_subset/jurisdictions values must be frozensets of
non-empty strings. Native codes are not guessed or canonicalized by scope validation.

The first five fields retain positional support. Every construction must also supply the keyword-only complete flag;
it has no default, and omission raises TypeError immediately. New/fixed construction prefers keywords. The erroneous
v0.29/v0.31 constructions now specify jurisdiction and dataset correctly.

Completeness is an asserted acquisition property and must be declared explicitly; FPA never assumes completeness.
Neither dataset names nor provider identity determine it. complete=True asserts a genuinely complete acquisition across
the declared jurisdictions and products, not transport success. Incremental, geographic/nearby, station-selected and
other partial results must set complete=False. Such results may use an empty jurisdiction label and carry stations from
multiple jurisdictions. Omitting the flag is never silently converted to either True or False.
Complete scopes require a non-empty label and non-empty membership when jurisdictions is explicitly provided.
Structured jurisdiction membership takes precedence over the display label; legacy combined labels remain uninterpreted.

Existing producer declarations follow their documented acquisition operations: FuelCheck full prices and reference
snapshots assert True, while the /prices/new acquisition asserts False (C-040, C-086 and C-092; implementation v0.2/v0.3).
SAFPIS statewide prices and reference snapshots assert True, including the legacy incremental option which obtains a
full snapshot (C-125). These are scope metadata updates only; provider requests and acquisition behavior are unchanged.
Generic test scope/batch helpers require an explicit flag or an explicitly supplied scope rather than providing defaults.

## Reconciliation
- Failed batches do not mutate state.
- Contradictory scope/status/record identities and out-of-scope records fail before repository mutation.
- Complete prices reconcile only the declared provider, jurisdictions and native product subset.
- product_subset=None covers all products; an empty frozenset covers none.
- Cached station membership permits removal of absent in-scope prices even when that station has no returned row.
- A price refresh never deletes station metadata or declares closure/retirement.
- Partial/geographic responses and prices_incremental are upsert-only.
- Existing complete reference reconciliation remains available. Product-filtered references are upsert-only.
- Quarantined responses cannot establish absence; valid supplied siblings may still be upserted.
- Unknown cached station jurisdiction cannot authorize price removal.

The three older tests that deleted stations following complete price snapshots now require retention of the station
and removal only of its in-scope prices. Station lifecycle fixtures and their thresholds are unchanged.

## Conformance
Conformance checks the expected provider against scope, status, stations, products, prices and availability. Complete
scope jurisdiction membership is enforced without forcing mixed-jurisdiction partial responses into a single state.
NaN and both infinities are invalid prices. Finite zero and positive prices keep their existing semantics and have no
new minimum or upper bound.

Repository scope checks reuse the conformance metadata checks. This does not wire all temporal/capability/record
validation into every acquisition path or redesign the existing price-only provider prototypes.

## Remaining boundaries
Producers must truthfully declare complete=False for spatial/station subsets; this version does not add geometry or
station-selector scope types. Complete-reference removal retains prior cache behavior and is not a new provider closure
policy. Unknown membership stays conservative. No provider policy or evidence gap is closed by these tests.

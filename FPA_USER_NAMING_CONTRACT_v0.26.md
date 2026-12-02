# FPA User Naming / Alias Contract — v0.26

## Requirement
> Evolution note - 7 October 2026: the alias invariants below remain valid. [v0.33](FPA_ARCHITECTURE_AND_UX_v0.33.md)
> adds opaque location IDs, structured station identity and winner-independent ranked identity. Existing naming
> key helpers are the historical implementation, not a completed identity migration.

FPA supports optional user-defined display names for:
- saved locations;
- favourite/monitored stations; and
- individual monitored fuel-price entities.

Aliases are presentation/configuration metadata. They never replace provider identity, station ID, canonical fuel
identity, coordinates or Home Assistant entity unique identity.

## Behaviour
If no alias is supplied, FPA generates a useful default. A user may later add, change or clear an alias through the
integration's Reconfigure/Options flow without deleting/recreating the monitored object.

Examples:
- provider station `Metro Petroleum Ballina` -> user alias `Ballina Metro`;
- monitored `Ballina Metro Premium Diesel` -> user alias `Ballina PDL`;
- coordinates/address -> saved-location alias `Home`, `Work`, or `Gold Coast Airport`.

Whitespace-only aliases are treated as unset. Alias changes must not alter stable unique IDs, entity history,
automation references or statistics. If provider reference data later changes the official station trading name, a
user alias remains unchanged; without an alias the updated provider/default name may be displayed.

## Home Assistant ownership boundary
FPA should set sensible suggested/default names but must coexist with Home Assistant's own entity-name customisation.
FPA's stored alias is an integration-level preference used consistently in FPA configuration/results. It must not
re-key entities from display text. Where Home Assistant exposes a user-renamed entity name, FPA must avoid repeatedly
overwriting that registry-level user choice during updates.

## Scope boundary
Aliases are not provider data and are never sent back to fuel-price providers. Provider diagnostics should retain the
canonical/provider identity so troubleshooting remains unambiguous.

# FPA Favourites and Monitoring Contract — v0.28

## Correction to v0.27
> Evolution note - 7 October 2026: [v0.33](FPA_ARCHITECTURE_AND_UX_v0.33.md#favourite-stations) retains this favourite
> model and adds structured identity, outage/metadata resilience and retention of temporarily unavailable selected
> fuels. Saved Locations also gain selected ranked outputs and opt-in market history; implementation remains pending.

The v0.27 statement **"Favourite station — bookmark only"** is withdrawn.

That distinction was useful internally but counter-intuitive as a user-facing model. A user who adds a favourite
station reasonably expects FPA to keep useful price information for it.

## User-facing contract
A **Favourite station** is a persistently selected station with **at least one monitored fuel**.

Adding a favourite therefore follows this model:

1. user selects a station;
2. FPA presents fuels available at that station;
3. the user's configured preferred fuel(s), where available, are preselected;
4. the user may add/remove fuel selections;
5. at least one fuel must remain selected;
6. an optional station alias and optional monitored-entity aliases may be supplied;
7. saving creates/retains the favourite and the selected persistent monitored price entities.

FPA must not automatically monitor every fuel sold at the station.

If none of the user's preferred fuels is available, FPA asks the user to select a fuel rather than choosing one
arbitrarily.

## Internal model remains separated
Internally, station identity and station+fuel monitoring remain separate. This is necessary for:
- stable provider/station identity;
- one station monitoring several fuels;
- request coalescing;
- entity unique IDs;
- aliases;
- provider capability differences.

The internal separation must not leak into confusing UX.

## Limits
The v0.27 numerical limits are **provisional and not frozen**. In particular, the combination of 50 bookmark-only
favourites and 20 monitored fuel entities is no longer the intended UX.

Before freezing v1 limits, FPA will benchmark:
- HA entity/recorder overhead;
- provider acquisition/request behaviour;
- typical one-fuel and multi-fuel favourite use;
- configuration-flow usability.

The limit model should be expressed primarily in terms users understand (favourite stations and selected fuels),
while the implementation can still enforce an effective monitored-entity/provider budget.

## Search remains transient
Dynamic searches may inspect/rank many stations without making them favourites or creating persistent entities.

## Saved locations remain independent
Saved locations (Home, Work, etc.) remain named search origins and do not imply favourite stations.

# SUPERSEDED IN PART BY v0.28\n\nThe v0.27 bookmark-only favourite UX and associated 50/20 interpretation are withdrawn. See `FPA_FAVOURITES_MONITORING_CONTRACT_v0.28.md`. Other resource-budget principles remain historical context.\n\n# FPA Monitoring / Favourite Limits Contract — v0.27

## Concepts are deliberately separate
- **Search/discovery**: transient provider/cache results. These do **not** consume favourite or monitor slots.
- **Favourite station**: a bookmarked station. It need not create any persistent price entity.
- **Monitored fuel**: one persistent station + fuel/product price entity.
- **Saved location**: a named search origin such as Home, Work or an airport.

Favouriting a station must therefore never silently create entities for every fuel it sells.

## Initial FPA UX safeguards
The initial defaults are:
- saved locations: **10**;
- favourite stations: **50**;
- monitored station/fuel entities: **20**.

These numbers are **FPA design safeguards**, not claims about Home Assistant capacity and not provider API limits. They
remain policy constants so benchmarking and real-world experience can justify later changes without changing identity
or provider contracts.

Two fuels monitored at one station consume two monitored-fuel slots. Search/ranking may inspect hundreds or thousands
of cached/provider stations without consuming any slot.

## Provider acquisition cost remains independent
FPA must not infer API calls from entity count. An adapter may satisfy many monitored entities from one bulk/cache
refresh, while another provider may require more expensive acquisition. Coordinators should coalesce requests and
reuse provider data wherever the provider contract permits.

Provider quotas, rate limits and terms always override FPA's UX maxima. An adapter may expose a stricter safe effective
limit if required by its evidence-backed provider contract.

## UI behaviour
Configuration/Reconfigure should expose usage, for example `Monitored prices: 12 of 20`. Reaching a limit must produce
a clear validation message before committing configuration; no silent truncation or partially-created monitor set.
Users may remove an existing item and then add another.

## Future validation
Before FPA v1 freezes these defaults, benchmark Home Assistant entity/recorder overhead and exercise each provider's
acquisition model. Changing a limit later must not alter existing unique IDs or recreate entities.

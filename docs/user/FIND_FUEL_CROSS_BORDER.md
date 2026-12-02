# Find Fuel across borders

FPA compares supported sources using the shared local ranking described in
[Find Fuel](FIND_FUEL.md). Provider access and source-use conditions still apply.

FPA compares eligible prices from your authorised local caches across borders
using your selected location, radius and fuel. Cheapest keeps the overall price
ranking; Nearest keeps the overall distance ranking. Stations are not grouped
by provider. Searching does not request new government data.

When the displayed cards include more than one provider, subtle coloured borders
and a **Sources in these results** legend identify each source. Each card keeps
provenance in Details; exact source/licence notices are grouped with represented
results where placement rules permit. Colours identify providers, not better
prices, fresher data, confirmed availability or official endorsement.

A state or territory boundary does not always mean a different provider. NSW,
ACT and TAS use the FuelCheck API through OneGov, so these stations share one
source colour when shown alongside another provider. ACT's geography remains
distinct from its NSW-side source relationship; TAS remains a separate source
domain. NSW/ACT-only results therefore keep the standard card appearance.

If only one provider is displayed, there is no coloured border or legend. On
mobile, More Stations may reveal another provider and add source information and
legend. Read the source labels if colours are difficult to distinguish; if a
source colour is unavailable, its card keeps the standard border.

Keep checking each card's price status, distance, timestamps, freshness and source
notices. For delayed, historical or stale data, **Live pump price & availability
are not confirmed.** Comparison is for your personal, non-commercial use within
your own Home Assistant installation, subject to each provider's permissions.

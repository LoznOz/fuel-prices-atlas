
# FPA Timezone Contract — v0.12

## Principle
Time is modelled as three separate concepts:

1. **provider/event instant** — a timezone-aware timestamp, preferably normalised to UTC internally;
2. **station timezone** — an IANA timezone such as `Australia/Sydney` or `Australia/Brisbane`;
3. **display timezone** — the Home Assistant/user presentation timezone.

These concepts must not be collapsed.

## Station timezone
Every station used for station-local temporal decisions must have an IANA timezone. Where a provider does not
supply one, FPA should resolve it from station coordinates using a maintained geographic timezone resolver.
Jurisdiction/provider metadata may validate or provide an explicit fallback, but FPA must not derive a fixed UTC
offset from a state abbreviation.

FPA core deliberately does not embed hand-maintained state polygons or coordinate heuristics.

## Multi-timezone search
One search result may contain stations in different timezones. This is normal.

Canonical acceptance case:
- Tweed Heads NSW: `Australia/Sydney`
- Coolangatta QLD: `Australia/Brisbane`

During NSW daylight saving, one absolute instant can therefore be 10:00 in Tweed Heads and 09:00 in Coolangatta.
Ranking evaluates all stations at the same absolute instant, while trading/opening rules are evaluated against each
station's own local civil time.

## DST
IANA timezone rules, not fixed offsets, determine DST transitions. Tests cover:
- NSW/QLD border during daylight saving;
- NSW daylight-saving start and end;
- cross-midnight conversion;
- overnight trading intervals.

## Temporal fields
Provider `observed_at`, `published_at`, `effective_from`, `effective_until` and `retrieved_at` values must be
timezone-aware before temporal comparison. Naive datetimes are rejected at temporal decision boundaries.

## Trading hours
Trading hours are station-local civil times. `Open now` must not be implemented from HA display time.
A close time earlier than opening denotes a next-day close where the provider contract defines that convention.

## Future pricing
Future-effective prices (notably the planned WA model) use timezone-aware effective instants. Provider-local
published/effective civil times must be resolved through the station/provider IANA zone before comparison.

## UI
Timezone labels need not clutter ordinary results. They should be exposed where they materially affect the user's
decision, especially cross-border searches, opening hours and future-effective prices.

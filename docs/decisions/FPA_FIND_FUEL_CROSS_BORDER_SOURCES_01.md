# FPA-FIND-FUEL-CROSS-BORDER-SOURCES-01

Recorded 31 October 2026 (Australia/Sydney) from the operator's cross-border
Find Fuel request. **Approved requirement; queued for implementation after the
current admission-policy work. No runtime implementation or acceptance claimed.**

## Delivery order and boundaries

Complete the current admission-policy work before starting the application change.
Its current decision recommends retaining the existing guard and installed dev36;
this feature neither requires nor authorises a retirement-policy relaxation.
Implement later in an isolated development candidate based on the then-reviewed
application baseline. Do not install, rebuild or modify the installed
`0.2.0b3.dev36+onegov1` or its sealed delivery artifacts for this requirement.

No acquisition, admission, eligibility, ranking, accounting, credential, grant,
retention or compliance-policy change is in scope. Use synthetic fixtures only;
no new government API requests. Existing standing development/test Git authority
applies; production installation and protected-branch merges remain separate.

## Display behaviour

For each single Cheapest or Nearest search, preserve the complete global order
returned by Core. Never group, reorder, interleave or select results by provider
to create colour separation. Do not mix results from different searches, clients,
origins, canonical fuels or ranking modes to decide whether colours are needed.

Count distinct, verified acquisition-service identities among the station cards
currently rendered in that result collection. When there are two or more, apply
a subtle, visually distinct provider-colour border to each identified card and
show a compact **Sources in these results** legend immediately before the cards.
Keep each card's existing source text and attribution link. Each legend entry
contains a swatch and the full provider/service text; colour never carries the
identity alone. The legend explains that colours identify sources, not quality,
freshness, availability, admission status or government endorsement.

With zero or one displayed provider, retain the standard card border and omit
the legend. A multi-provider full result set alone must not trigger highlighting
when the first four mobile cards contain only one provider. Recompute after Show
More, search replacement, ranking change, result removal and responsive changes
that actually change the rendered collection. Offscreen cards in the same
rendered collection still count; ordinary scrolling must not toggle colours.
Do not fetch additional results merely to decide colours. Preserve existing
cache-only pagination; Show More must cause no government/API acquisition.

Update borders and legend together after a successful render. A stale asynchronous
response must not overwrite the active search. Preserve details expansion,
keyboard focus, source-link targets and existing loading/error behaviour.

## Provider identity versus geography

Use a connector-declared, stable presentation identity for the acquisition
provider/service, separate from station jurisdiction, source partition/domain,
credential entry and admission decision. Extend transient presentation metadata
only if necessary; do not rename or migrate existing runtime identifiers.
Shared rendering consumes this metadata without jurisdiction-specific branches.

| Station geography | Acquisition service for this feature | Important distinction |
|---|---|---|
| NSW | FuelCheck API / OneGov | NSW-side source domain |
| ACT | FuelCheck API / OneGov | ACT geography, NSW-side source/admission relationship |
| TAS | FuelCheck API / OneGov | TAS source/admission domain remains independent |
| QLD | Queensland Fuel Price Reporting API | Separate acquisition service |
| VIC | Servo Saver API | Separate acquisition service; retain delayed-price notices |

Consequently NSW/ACT and NSW/TAS alone have the standard appearance: crossing a
geographic boundary does not necessarily mean crossing providers. NSW/QLD has
two source colours; NSW/QLD/VIC has three. This is a presentation equivalence
only: never merge station keys, domains, credentials, grants, provenance,
accounting or attribution/licence groups. Preserve original provider labels in
diagnostics and accurate geography on cards/details where already presented.

Do not derive service identity from address text, coordinates, station code,
licence text or colour. An unresolved identity retains its existing source text
and standard border; never invent a government attribution or treat every
unknown row as a new provider. Count verified identities only. If two verified
services and an unresolved source coexist, colour the verified cards, retain the
unresolved card's standard border and explain that its source colour is unavailable.

## Responsive and accessible presentation

Assign colours by stable connector metadata, never by visible order, jurisdiction,
ranking or current provider subset. Keep the mapping across searches, Show More,
mobile/tablet/desktop and clients. Provide paired light/dark tokens that preserve
each source's recognisable hue. Support at least three sources and test six;
future additions require an explicitly assigned, distinguishable token, not a
hash collision or automatic reuse of an existing provider's colour.

Use a restrained 2px border/accent without changing card dimensions or layout.
Keep the standard card surface and price/freshness/status colours. Target at
least 3:1 contrast for source borders and swatches against adjacent surfaces and
4.5:1 for ordinary legend/source text in supported light and dark themes. Verify
actual computed theme colours, not just nominal hex values. If a custom theme
cannot meet the targets, fall back to standard borders and textual identification.
In forced-colours mode use system colours and retain all provider text.

The legend is a labelled semantic list, with decorative swatches hidden from
assistive technology. It is not a filter or additional keyboard stop. Allow long
names to wrap at 320px and at 200% zoom without horizontal scrolling or truncated
identity. Announce a changed source count politely after Show More, without
repeated announcements on scrolling, focus movement or unrelated rendering.

## Protected information

Preserve exact price arithmetic, distance, raw timestamps, source/acquisition age,
provenance and canonical fuel. Format only at the presentation boundary using
the HA user's effective locale/time zone and instance fallback. Keep all source,
licence, mandatory notice and provisional-price information and their links.
Do not consolidate licence notices merely because service colours are shared.
For delayed, historical or stale data retain: **Live pump price & availability
are not confirmed.** All comparison remains personal and non-commercial within
the user's own authorised HA installation.

## Required implementation acceptance

Use synthetic scenarios.
These are authored expected outcomes, not observed application test results.

1. Exercise single source, NSW/QLD, NSW/ACT, NSW/TAS, three and six sources,
   unresolved identity, empty results and duplicate local station codes across
   services. Assert service identity independently of jurisdiction/domain.
2. For both Cheapest and Nearest, compare before/after exact ordered station
   keys, prices, distances, raw timestamps and source/compliance payloads from
   identical fixtures. Include ties and interleaved services; match existing
   Core order exactly and retain every notice/link.
3. On mobile, first four OneGov-only cards have standard borders and no legend;
   Show More introduces QLD then VIC, with two then three matching legend entries.
   Test the reverse/reset transition and rapid search/ranking changes, stale
   responses, page failures, repeated Show More and duplicate-page protection.
4. Test 320/390/820/1440px, portrait/landscape, 200% zoom, long provider names,
   light/dark themes, custom-theme fallback and forced colours. Verify stable
   provider tokens across viewport, theme and order changes; no overflow or
   details/focus regression. Check colour-vision simulations and text-only use.
5. Use a fixed clock, fixed fonts, synthetic local responses and blocked external
   networking. Assert computed borders, contrast, legend semantics/text and card
   order; capture deterministic screenshots before/after Show More in both themes.
   Review baseline images before adoption; do not auto-approve changed goldens.
6. Run affected Find Fuel, source-notice, mobile pagination and ranking regressions.
   Prove zero provider requests, unchanged acquisition/admission/ranking code and
   hashes, and unchanged sealed dev36 delivery hashes. Record commands, failures,
   corrections and final evidence. Screenshots alone cannot establish correctness.

The user-documentation section is prepared in
[Find Fuel across borders](../user/FIND_FUEL_CROSS_BORDER.md). Publish it with the
accepted implementation; it describes the planned behaviour, not installed dev36.

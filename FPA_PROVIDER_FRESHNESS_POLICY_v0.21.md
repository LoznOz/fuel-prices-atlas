
# FPA Provider Freshness / Timeliness Policy — v0.21

## Why this exists
"Fresh" can describe different things. FPA must not collapse:
1. **retrieval age** — how long since FPA successfully obtained the observation;
2. **source/event age** — how old the provider's stated observation/event is;
3. **publication delay** — an intentional provider-side delay before data becomes public;
4. **cache eligibility** — how long FPA may continue using a previous successful observation after refresh failure.

A freshly downloaded record can therefore still describe old market information.

## Evidence rule
Provider-specific stale/expiry thresholds require evidence. Evidence may be:
- **documented** — provider/API contract or authority advice;
- **observed** — measured provider behaviour retained explicitly as observational evidence;
- **unknown** — insufficient evidence.

FPA must not invent one national stale/expiry number.

Published quota, observed enforcement, request consumption and freshness are separate concepts. A one-minute request
limit does not prove prices change every minute, and a 24-hour publication delay does not prove a cache expires after
24 hours.

## Victoria
Service Victoria's public Open Data material explicitly states that fuel price information exposed by the Public API
is published with an approximately 24-hour delay. FPA therefore records:

`publication_delay_seconds = 86400`
`publication_delay_evidence = documented`

This is **not** a cache freshness threshold.

Example: FPA retrieves a Victorian API record at 10:00 and the HTTP/API operation succeeds. At 10:01 the retrieval is
only one minute old, while the underlying public dataset is intentionally about 24 hours behind retailer submission.
The UI must not imply that "freshly retrieved" means "live pump price".

## Victoria price-cap distinction
Service Victoria's consumer Servo Saver service also publishes tomorrow's price cap before it takes effect and allows
same-day reductions under the Victorian price-cap regime. Those consumer-service semantics must not be silently
projected onto the 24-hour-delayed Public Open Data API unless the API documentation/payload confirms equivalent
fields. FPA keeps future price-cap capability separate pending API evidence.

## NSW / QLD / SA
v0.21 deliberately does not assign cache stale/expiry thresholds merely from polling limits or API cadence:
- request limits constrain acquisition behaviour;
- reference-data refresh cadence constrains reference acquisition;
- neither alone proves market-price freshness.

Provider thresholds will be added when their evidence is sufficient.

## UI
Where material, expose both:
- data retrieval/update status; and
- provider publication characteristic.

For Victoria, suitable human wording is along the lines of:
`Updated by FPA 5 min ago · Victorian public API prices are published ~24 h delayed`

Do not label the value simply "live" or "current" when the provider contract says otherwise.

# Fuel-price sources and limitations

FPA is a beta integration being prepared for public distribution. Each connection needs its own applicable access and conditions of use. Saving a connection does not confirm authentication, enable automatic updates or establish usable prices. Searches, comparisons, graphs and directions use locally retained data.

| Source | Coverage and access | Price meaning |
| --- | --- | --- |
| NSW / ACT / Tasmania FuelCheck | Shared OneGov connection and acquisition/accounting; native fields API Key and API Secret. ACT classification is part of NSW-side data. Supplied caches do not prove station completeness. | Acquisition time and source time are distinct; source-time interpretations remain provisional. Current cache eligibility uses the established 6-hour rule. |
| Queensland | Subscriber Token in the native flow; coverage is limited to accepted supplied records. | Recorded denomination/product interpretation remains provisional; 6-hour cache eligibility. |
| Victoria Servo Saver | Individual approved API Consumer ID; provider-specific personal-use conditions apply. | FPA result cards show a red-orange clock and **24h** for the 24-hour publication class. Station Details explains the delay. Monitors retain their separate classification. The 30-hour acquisition expiry and existing admission and operating rules remain. |
| Western Australia FuelWatch | Credential-free RSS connection, with updates off by default. Coverage depends on the selected feed and eligible returned records; statewide completeness is unverified. | Today's locked effective period and published tomorrow quote are separate. Tomorrow is never ranked as today's price. WA is not VIC-style delayed publication. |
| Northern Territory MyFuel NT | Individual API username and password. Confirm private-use conditions and enable Routine updates separately. Prices appear after a complete accepted acquisition cohort; physical first-use acceptance remains unverified. | Current prices and explicit availability at retrieval. Source update and effective timestamps are unavailable. Scheduled prices are disabled. |

South Australia is unavailable under the terms reviewed for FPA’s personal-use model.

In the development candidate, Manage sources summarises configured updates and
eligible saved prices. Completed NT batch details are omitted from the overview;
an initial or interrupted acquisition still shows its progress or hold. The
displayed next attempt is conditional on the recorded scheduler state, and source
permissions and holds continue to apply.

## Obtain the right access

FPA’s **API credentials & provider setup** guide uses the registered connector
and its reviewed country metadata. These are configurable implementations, not
blanket live-use or external-distribution clearance. Personal, non-commercial use
in your own authorised installation remains the product scope. Mandatory notices,
conditions, provider holds and all existing activation gates remain in force.

| Provider | Obtain access / actual required native fields |
| --- | --- |
| FuelCheck NSW / ACT / Tasmania | Register with [API.NSW](https://api.nsw.gov.au/Support), request [Fuel API](https://api.nsw.gov.au/Product/Index/22) access, wait for approval, then use your **API Key** and **API Secret**. One connection serves the listed coverage; account registration alone does not clear OneGov account use. |
| Fuel Prices Queensland | Follow the [Queensland Government data-access guidance](https://www.treasury.qld.gov.au/research-and-publications/fuel-price-data/) to the [data-consumer developer registration](https://www.fuelpricesqld.com.au/#developers). Use your issued **Subscriber Token**, not retailer reporting credentials. |
| Servo Saver / Service Victoria | Apply through the [official Public API page](https://service.vic.gov.au/find-services/transport-and-driving/servo-saver/help-centre/servo-saver-public-api), which links application, documentation and conditions. Enter the approved **API Consumer ID**. Prices have a 24-hour publication delay. |
| FuelWatch | Review the [source](https://www.fuelwatch.wa.gov.au/) and linked conditions in FPA. **No personal credentials** are required by this RSS connector. Connection save does not confirm rights, activate updates or establish prices. |
| MyFuel NT | Request individual API/data-consumer access and documentation through [NT Consumer Affairs](https://consumeraffairs.nt.gov.au/myfuel-nt). Use the issued API **Username** and **Password**. Retailer registration or a website login does not establish API access. |

Credential fields are required and have no default. Never share their values in
review feedback, diagnostics or exported support messages. Provider registration
and terms acceptance remain actions for the user; FPA does not perform them.
See [native configuration and return steps](CONFIGURATION.md#provider-setup-and-management).

### MyFuel NT

FPA retrieves the reference catalogue and outlet selections of up to ten on the
background scheduler. The defaults are a 12-hour wait between completed price
cohorts and a seven-day catalogue refresh. FPA spaces requests by at least one
minute. Token, reference and price calls all consume the chosen local allowance.
The reviewed terms specify no numerical quota, polling interval or cache
retention deadline. The local allowance and 30-hour acquisition eligibility
are FPA controls. A 214-outlet catalogue needs 22 price requests after token and
reference acquisition. Batches are validated and saved as they arrive. The first
price display requires a complete accepted cohort. The NT source card shows
how many batches have been received out of the total for the saved catalogue and
the next eligible request when available. Progress survives a restart. If a
partial cohort expires, the next attempt starts a fresh set of price batches.

Eligible current prices use exact AUD/L derived from recorded cents/L, and
availability reflects the provider’s explicit flag. A missing fuel or a zero
price is ineligible. Low Aromatic Fuel retains its native identity and has no
shared comparison mapping in this build. Search, location changes, ranking,
favourites and monitor reads use the cache. **Live pump price & availability**
are not confirmed. Keep the data within the authorised private installation
and stop use if permission ends.
[MyFuel NT](https://consumeraffairs.nt.gov.au/myfuel-nt) ·
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)

For Victoria access and registration, see the official [Servo Saver Public API
information](https://virtualassistant.service.vic.gov.au/find-services/transport-and-driving/servo-saver/help-centre/servo-saver-public-api)
or the [Service Victoria help centre](https://service.vic.gov.au/find-services/transport-and-driving/servo-saver/help-centre).

## Updates and accounting

**Settings → Manage sources** shows update status, price availability, last
download, explanations and **Manage Updates**. Administrators can open native HA
provider options. Saving credentials records the access details. Validation and
acquisition each have their own status and approval steps.

FPA applies native disabled/loaded-state guards to OneGov as well as QLD
and VIC, including late-result ownership checks. Updates OFF pauses downloads;
permitted cached results and required status/monitor evaluation can continue.
Disable/re-enable preserves the saved connection and identities. See
[configuration controls](CONFIGURATION.md) for the shared NSW/ACT/TAS scope.
For FuelCheck, FPA checks the existing acquisition authority again before a
pending update is sent. A stopped or replaced connection cannot send that update;
any already recorded request reservation remains in the account history.

NSW/ACT/TAS are one shared external source; jurisdiction cards are not three independent requests. Every attempted operation retains existing accounting. FPA local allowances are not government quota telemetry. Existing grants, consent, real server Retry-After, operation spacing and bounded 1/15/60-minute missing-price recovery are preserved. No historical VIC deadline exception is implemented.

FPA adds automatic Queensland recovery for a verified, lone charged routine
reservation that stopped before handoff. Once reconciled, the existing bounded
recovery policy selects the next operation. The original reservation remains
charged, and an unresolved handoff remains held. Queensland's existing
six-hour cache eligibility window and request policies carry forward.

The station-reference integrity control can quarantine isolated price
observations with no matching station in the exact saved catalogue. It retains
the catalogue, delay and integrity checks and holds a generation when most
observations cannot be joined. A missing join alone does not prove that the
provider catalogue changed or authorise a new reference request.


## FuelWatch source use and timing

Source: **FuelWatch, Government of Western Australia**. [FuelWatch](https://www.fuelwatch.wa.gov.au/)
· [Departmental conditions](https://www.wa.gov.au/organisation/department-of-local-government-industry-regulation-and-safety/lgirs-terms-and-conditions-of-use)
· [WA website terms](https://www.wa.gov.au/terms-of-use).
Personal-use correspondence does not establish blanket public redistribution,
extended retention or derived-history rights. Each installation must establish its
applicable source authority. Saving the private acknowledgement does not enable
Routine updates. If that existing review becomes unavailable, FPA retains the
saved WA data but does not show it in searches or station lookup until the review
is valid again. Eligible WA prices can be used in the two locally
calculated combined extrema and their normal HA measurement history, under the
same personal non-commercial use applied to on-screen comparisons. This bounded
exception does not authorise dataset archives, separate observed WA history,
external redistribution or changes to request/access safeguards. Preserve an original response copyright notice when supplied;
do not invent a substitute. FPA displays it with the source quote and panel.

The [official explanation](https://www.consumerprotection.wa.gov.au/fuelwatch-and-fuel-prices)
describes next-day publication by 2:30 pm AWST and the 6 am–6 am locked price period.
FPA uses Australia/Perth independently of HA timezone/DST. A 48-hour local
acquisition horizon never overrides the exact effective period; it is an
engineering bound, not a provider retention licence. Tomorrow quotes never rank
as today's prices. Regional presence does not prove statewide completeness.

The supported product codes are 1 U91, 2 P95, 4 diesel, 5 LPG, 6 P98, 10 E85 and
11 premium diesel. Feed completeness and full selector contract remain unverified.
The managed daily scheduler applies personal-use confirmation, local request
safeguards and separate enable/review controls. It has no credential/interval
fields. The legacy timer remains off. Current eligible favourites and area-monitor
views do not imply unrestricted storage/redistribution permission.

## Distribution is separate from provider access

The software licence does not grant API access, waive terms, authorise sharing
credentials or permit redistribution of prices. Use is personal and non-commercial
within your own authorised installation. No shared/public fuel-data service is
supported. Examples and README pictures use authored synthetic data. Source
attribution is required even where an acquisition is allowed. Unresolved rights,
account entitlement, retention or source-contract questions remain holds; source
configuration is not proof that those questions are resolved. South Australia is
unavailable pending acceptable provider authority; no SA acquisition is implemented.

Source conditions: [NSW API terms](https://api.nsw.gov.au/Home/Terms) · [Queensland data licence](https://www.fuelpricesqld.com.au/documents/LimitedUseLicence.pdf?v=3) · [Victoria API conditions](https://www.service.vic.gov.au/find-services/transport-and-driving/servo-saver/help-centre/servo-saver-public-api/terms-and-acceptable-use-policy) · [NT copyright](https://nt.gov.au/page/copyright-disclaimer-and-privacy). Specific account/API terms take precedence over generic website or open-data statements.

Victoria source notice: **© State of Victoria accessed via the Victorian Government Service Victoria Platform**. The software does not imply Victorian Government endorsement. Applicable API-specific terms and downstream obligations remain separate from the software licence.

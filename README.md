<p align="center">
  <img src="custom_components/fuel_prices_atlas/brand/icon@2x.png" width="160" height="160" alt="Fuel Prices Atlas approved FPA logo">
</p>

# Fuel Prices Atlas

Find, compare and monitor fuel prices in your own Home Assistant installation.
Search near Home, a saved place or a temporary location, compare eligible saved
prices, and keep favourite stations within easy reach.

* **Find fuel:** Cheapest and Nearest results, fuel filters, maps and directions.
* **Monitor what matters:** favourites, price history, fixed-area monitors and
  supported Home Assistant sensors for your dashboards and automations.
* **Keep control:** searches use locally retained prices; provider updates have
  separate consent, scheduling and request safeguards. New connections start
  with updates off until you review accounting and explicitly enable them.
* **Understand your data:** source attribution, freshness, delayed-price warnings
  and local diagnostics remain visible.

## A look inside

**Demonstration only:** these screenshots use authored synthetic names, prices,
distances, dates and source states. They are not live
prices, real locations or confirmed pump availability. Appearance varies with
your Home Assistant theme and device. [Screenshot provenance](docs/images/README.md)

<img src="docs/images/overview.png" width="960" alt="Fuel overview comparing seven synthetic stations with Nearest selected">

Compare eligible saved prices near your selected location.

<img src="docs/images/monitoring-phone.png" width="300" alt="Mobile Stats view with synthetic cheapest and nearest area-price monitor results">

Keep fixed-area monitoring close at hand on your phone.

<img src="docs/images/sources.png" width="960" alt="Source-management view showing synthetic FuelCheck and Victoria statuses with updates off">

See source status and manage updates separately from browsing prices.

## Coverage

Current connectors cover Australia. FuelCheck provides **New South Wales,
Australian Capital Territory and Tasmania through one shared connection and the
same credentials**. Other connections cover **Queensland**, **Victoria** (prices
published with a 24-hour delay), **Western Australia** (credential-free FuelWatch
RSS), and **Northern Territory**. Coverage depends on your authorised provider
access and eligible available data. South Australia is not available for setup.
The architecture supports future geographical expansion; no overseas connector
is currently offered. [Providers and access](docs/user/PROVIDERS.md)

## Installation

Requires **Home Assistant Core 2026.11.3 or later**. The current public beta is
**v0.2.0b5**.

[![Open Fuel Prices Atlas in Home Assistant Marketplace](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=LoznOz&repository=fuel-prices-atlas&category=integration)

1. Back up Home Assistant, then open the **Marketplace link above** and add FPA.
   Complete GitHub consent if prompted. Alternatively use **Settings → Marketplace
   → Add from link** with `https://github.com/LoznOz/fuel-prices-atlas`.
2. Open FPA's **full repository details page**, then **⋮ → Include pre-releases**
   and confirm. If the menu says **Exclude pre-releases**, they are already included.
3. Choose **⋮ → Install another version → v0.2.0b5**, install and restart when prompted.
4. For a new setup, open **Settings → Devices & services → Add integration →
   Fuel Prices Atlas**. If upgrading, keep your existing entries and data; do not
   add FPA again. Confirm Marketplace shows the named beta as **Up-to-date**.

Keep **Include pre-releases** enabled to receive future beta updates.
[Full installation, preserving upgrades and troubleshooting](docs/user/INSTALLATION.md)
includes guidance for existing users updating older sensor references.

The separate Python library is bundled with the integration. Users do not need
access to its private repository or a separate library installation. Provider
credentials, where required, belong to your own provider account. Saving them
does not validate access, enable updates or confirm prices are available.

## Using FPA and getting help

[Configuration](docs/user/CONFIGURATION.md) ·
[Find fuel and directions](docs/user/FIND_FUEL.md) ·
[Sensors and history](docs/user/ENTITIES.md) ·
[Backup and restore](docs/user/SETTINGS_BACKUP.md) ·
[Diagnostics and troubleshooting](docs/user/DIAGNOSTICS_AND_SUPPORT.md)

Use **Settings → Diagnostics & support** for a sanitised local support snapshot.
[GitHub Issues](https://github.com/LoznOz/fuel-prices-atlas/issues) is open for bug reports and feedback. No response time or formal
support service is promised. Never post credentials, provider response bodies,
private locations or backups.

## Development and licensing

The unreleased Dev6 work consolidates location management, improves update and
issue guidance, and adds an on-demand FPA storage measurement to Stats. That
measurement describes its known locations and exclusions; Home Assistant Recorder
is separate. A genuinely new, empty routine store is prepared for housekeeping
before its first acquisition; verification is underway. Existing or ambiguous
stores are not automatically migrated, and live migration and legacy deletion
require separate approval. New VIC stores can retire verified obsolete originals
after the retained journal window; uncertain evidence remains held. Verification
and physical storage savings remain outstanding.
Synthetic Linux/Home Assistant and browser checks supplement local Windows tests;
the candidate and its physical outcomes are not yet accepted. The published beta
remains v0.2.0b5. See the [changelog](CHANGELOG.md) and
[engineering record](docs/development/FPA_STARTUP_03_DEFERRED.md).

[Contributing](CONTRIBUTING.md) · [Developer setup](MAINTAINING.md) ·
[Architecture](docs/development/ARCHITECTURE.md) · [Changelog](CHANGELOG.md) ·
[MIT licence](LICENSE) · [Third-party notices](custom_components/fuel_prices_atlas/THIRD_PARTY_NOTICES.md)

FPA is for personal, non-commercial use in the individual's own Home Assistant
installation, subject to provider authorisation. The software licence grants no
right to use or redistribute provider data. FPA does not provide a public or
shared fuel-data service. **Live pump price & availability are not confirmed**
for delayed, historical or stale data. Government attribution does not imply
endorsement.


### v0.2.0b5 — provider connection maintenance

QLD/VIC/WA transport now lives in the separately maintained, reviewed Python
library, making provider connections independently testable and easier to maintain.
Home Assistant retains configuration, compliance wiring, storage and lifecycle.
The owner completed all eleven physical acceptance checks. No configuration,
entity or manual data migration is required for this update from b4.
See the [release and update notes](docs/releases/v0.2.0b5.md) and
[architectural boundary](docs/development/ARCHITECTURE.md#permanent-architectural-conformance--fpa-arch-01).
Onboarding and further architectural requirements remain separate work.

<!-- FPA-PUBLICATION-01: retained disposable protection witness, not release source. -->

<!-- Required-check witness corrected; release source remains on its separate PR. -->

<!-- New unassociated direct-update rejection witness. -->

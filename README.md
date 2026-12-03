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
  separate consent, scheduling and request safeguards.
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

Requires **Home Assistant Core 2026.11.3 or later**. The initial public beta is
**v0.2.0b3**, based on the accepted Dev76 runtime. Install through the built-in
Marketplace under **Settings → Marketplace** using **Add from link**. Default
catalogue inclusion is not required. Opt in to FPA pre-releases and confirm the
exact beta version before installation. Native owner installation acceptance is
recorded separately; independent beta testing may reveal platform/device issues.

[![Open Fuel Prices Atlas in Home Assistant Marketplace](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=LoznOz&repository=fuel-prices-atlas&category=integration)

Open **Settings → Marketplace → Add from link**, enter
`https://github.com/LoznOz/fuel-prices-atlas`, choose **Integration** if asked,
and follow the installation prompts. Connect GitHub when prompted. Install FPA,
follow any restart repair, then add **Fuel Prices Atlas** in **Settings → Devices
& services**. The link above opens Marketplace; it does not install or activate a
provider automatically. Enable FPA’s Pre-release entity and switch on its Marketplace
device page before choosing `v0.2.0b3`. If that exact version is not offered, stop
and report the screen rather than installing a moving branch commit.

**Already running Dev76?** Follow the [preserving upgrade procedure](docs/user/INSTALLATION.md#upgrade-an-existing-dev76-installation). Keep existing FPA entries and data; no new setup or migration is required.

[Full installation, first setup, updates and removal](docs/user/INSTALLATION.md)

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
[GitHub Issues](https://github.com/LoznOz/fuel-prices-atlas/issues) is available to
people with repository access while FPA is private. No response time or formal
support service is promised. Never post credentials, provider response bodies,
private locations or backups.

## Development and licensing

[Contributing](CONTRIBUTING.md) · [Developer setup](MAINTAINING.md) ·
[Architecture](docs/development/ARCHITECTURE.md) · [Changelog](CHANGELOG.md) ·
[MIT licence](LICENSE) · [Third-party notices](custom_components/fuel_prices_atlas/THIRD_PARTY_NOTICES.md)

FPA is for personal, non-commercial use in the individual's own Home Assistant
installation, subject to provider authorisation. The software licence grants no
right to use or redistribute provider data. FPA does not provide a public or
shared fuel-data service. **Live pump price & availability are not confirmed**
for delayed, historical or stale data. Government attribution does not imply
endorsement.

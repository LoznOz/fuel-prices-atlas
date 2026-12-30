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

The [product and architecture overview](docs/PRODUCT_ARCHITECTURE_OVERVIEW.md)
explains how the interface, Home Assistant sensors and provider connections fit
together.

## Coverage

FPA brings eligible prices from supported Australian sources into one view, so
searches can cross state and territory borders. FuelCheck provides **New South Wales,
Australian Capital Territory and Tasmania through one shared connection and the
same credentials**. Other connections cover **Queensland**, **Victoria** (prices
published with a 24-hour delay), **Western Australia** (credential-free FuelWatch
RSS), and **Northern Territory**. Coverage depends on your authorised provider
access and eligible available data. South Australia is not available for setup:
its provider has been asked to accommodate personal use under conditions a
personal user can meet, but has not implemented that change.
The architecture supports future geographical expansion; no overseas connector
is currently offered. [Providers and access](docs/user/PROVIDERS.md)

## Installation

Requires **Home Assistant Core 2026.11.3 or later**. The tester version is
**v0.2.0b6** (Dev8 tester prerelease).

[![Open Fuel Prices Atlas in Home Assistant Marketplace](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=LoznOz&repository=fuel-prices-atlas&category=integration)

1. Back up Home Assistant, then open the **Marketplace link above** and add FPA.
   Complete GitHub consent if prompted. Alternatively use **Settings → Marketplace
   → Add from link** with `https://github.com/LoznOz/fuel-prices-atlas`.
2. Open FPA's **full repository details page**, then **⋮ → Include pre-releases**
   and confirm. If the menu says **Exclude pre-releases**, they are already included.
3. Choose **⋮ → Install another version → v0.2.0b6**, install and restart when prompted.
4. For a new setup, open **Settings → Devices & services → Add integration →
   Fuel Prices Atlas**. If upgrading, keep your existing entries and data; do not
   add FPA again. Confirm Marketplace shows the named beta as **Up-to-date**.

Keep **Include pre-releases** enabled to receive future beta updates.
[Full installation, preserving upgrades and troubleshooting](docs/user/INSTALLATION.md)
includes guidance for existing users updating older sensor references.

The integration includes the Python library it needs. You do not need access to
a private repository or a separate library installation. Provider
credentials, where required, belong to your own provider account. Saving them
does not validate access, enable updates or confirm prices are available.

## Using FPA and getting help

[Configuration](docs/user/CONFIGURATION.md) ·
[Product & architecture overview](docs/PRODUCT_ARCHITECTURE_OVERVIEW.md) ·
[Find fuel and directions](docs/user/FIND_FUEL.md) ·
[Sensors and history](docs/user/ENTITIES.md) ·
[Backup and restore](docs/user/SETTINGS_BACKUP.md) ·
[Diagnostics and troubleshooting](docs/user/DIAGNOSTICS_AND_SUPPORT.md)

Use **Settings → Diagnostics & support** for a sanitised local support snapshot.
[GitHub Issues](https://github.com/LoznOz/fuel-prices-atlas/issues) is open for bug reports and feedback. No response time or formal
support service is promised. Never post credentials, provider response bodies,
private locations or backups.

## Development and licensing

This is a test release: behaviour and storage usage still need real-world
feedback. **Stats → FPA storage** measures known FPA locations on demand and
explains its coverage; Home Assistant Recorder is separate. Existing or
uncertain data is retained when its safe retirement cannot be established.
See the [changelog](CHANGELOG.md) for changes and known limitations.

[Contributing](CONTRIBUTING.md) · [Developer setup](MAINTAINING.md) ·
[Architecture](docs/development/ARCHITECTURE.md) · [Changelog](CHANGELOG.md) ·
[MIT licence](LICENSE) · [Third-party notices](custom_components/fuel_prices_atlas/THIRD_PARTY_NOTICES.md)

FPA is for personal, non-commercial use in the individual's own Home Assistant
installation, subject to provider authorisation. The software licence grants no
right to use or redistribute provider data. FPA does not provide a public or
shared fuel-data service. **Live pump price & availability are not confirmed**
for delayed, historical or stale data. Government attribution does not imply
endorsement.


Onboarding and further architectural requirements remain separate work.

<!-- FPA-PUBLICATION-01: retained disposable protection witness, not release source. -->

<!-- Required-check witness corrected; release source remains on its separate PR. -->

<!-- New unassociated direct-update rejection witness. -->

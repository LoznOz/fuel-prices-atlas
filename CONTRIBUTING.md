# Contributing to Fuel Prices Atlas

## Licence

Submit original contributions under the project’s [MIT licence](LICENSE).
Contributors retain copyright in their contributions. The initial trials use standard MIT contributions without a formal contributor licence agreement. You must have the right
to submit the work under MIT. Identify any reused third-party material and
preserve its source, licence and notices. The [third-party notices](custom_components/fuel_prices_atlas/THIRD_PARTY_NOTICES.md)
describe materials already included.

## Issues and changes

- Check existing issues for the same problem. Include FPA and Home Assistant
  versions, reproduction steps, and what you expected and observed.
- Keep credentials, tokens, raw provider responses, private correspondence,
  private coordinates and full backups out of issues, commits and pull
  requests. Use sanitised evidence. [Diagnostics and support](docs/user/DIAGNOSTICS_AND_SUPPORT.md)
- Keep each pull request focused. Discuss significant changes to provider
  access, persistent storage, entities or shared architecture before
  implementation. Follow the [architecture guide](docs/development/ARCHITECTURE.md)
  and update affected documentation and the [changelog](CHANGELOG.md).

## Testing and pull requests

For provider/application/HA changes, identify the architectural owner and review
the [permanent conformance requirements](docs/development/ARCHITECTURE.md#permanent-architectural-conformance--fpa-arch-01).
Keep reusable logic library-owned, HA-specific wiring integration-owned and one
authoritative implementation across a minimal explicit boundary. Record approved
exceptions; seek owner approval for material departures. Run independent import
and applicable boundary checks alongside functional tests.

Fork or clone the appropriate repository and create a focused branch. The
integration and shared library have separate source authority: shared runtime
changes belong in the library and reach the integration through reviewed,
complete provenance manifests. Integration contributors can test the bundled
library without private library access. Never copy historical prototype source
back over the maintained library.

Follow [developer setup](MAINTAINING.md#portable-contributor-setup). Run affected
component tests first, then applicable consolidation checks. UI changes exercise
the actual affected journeys in the isolated review tool; Help-only changes need
only affected Help checks. Changes to acquisition, expiry, credentials, accounting,
entity identity, storage, startup/unload or broadly shared infrastructure require
expanded failure, concurrency and recovery coverage. Preserve existing tests.

Submit a PR explaining the problem, resulting behaviour, impact, tests, remaining
risks and documentation changes. Automated verification and applicable maintainer
review must pass before official acceptance. Review test/workflow modifications
as carefully as runtime changes; missing or skipped checks are not a pass. The
maintainer controls official merges and separately approves releases. These
requirements govern official repositories; they cannot control an independent
third-party fork. Current remote enforcement limitations are tracked separately.

Use synthetic or cleared offline fixtures. Keep live provider requests and
production Home Assistant outside contribution tests. For changes that affect
acquisition, stored data or entities, exercise the relevant failure,
recovery and lifecycle paths as described in the
[engineering working agreement](docs/decisions/FPA_ENGINEERING_WORKING_AGREEMENT_2026-11-03.md#5-development-and-release-discipline).

Describe the reason for the change, user-visible effects, tests and results
in the pull request. Include any remaining verification gaps and note any
added dependency or licence notice. Provider fuel data, credentials and access
rights remain subject to the [source-specific conditions](docs/user/PROVIDERS.md).


Every pull request description must begin with a plain-English, user-facing
paragraph explaining the concrete problem, resulting behaviour and user benefit.
Technical implementation details and verification evidence follow separately.

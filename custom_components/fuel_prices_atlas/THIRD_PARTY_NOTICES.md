# Third-party notices

The [FPA MIT licence](LICENSE) covers FPA software. The materials below retain
their own licences and notices.

| Bundled material | Terms and notice |
| --- | --- |
| NSW/TAS FuelCheck client, based on `nsw-tas-fuel-api-client` 0.0.2 with FPA modifications | MIT. The original Nick Whyte copyright and permission notice is preserved in the [vendored licence](_vendor/nsw_tas_fuel/LICENSE). [Upstream release](https://pypi.org/project/nsw-tas-fuel-api-client/0.0.2/) |
| Lucide/Feather Back icon geometry in `fuelcheck_panel.js` | ISC and the inherited Feather MIT terms. [Bundled licence text](LICENSE-Lucide.txt) · [Upstream licence](https://lucide.dev/license) |
| Australian Bureau of Statistics state and territory boundaries | CC BY 4.0. The [ABS attribution](_vendor/fuelpricesau/data/ABS_ATTRIBUTION.md) identifies the source, copyright and transformations. |

The bundled `_vendor/fuelpricesau` library is FPA project code with
[recorded provenance](CORE_PROVENANCE.json). It includes the separately
licensed ABS data above. Home Assistant supplies the frontend and `mdi:`
icons at runtime.

`tzdata` is installed separately by Home Assistant and retains its
Apache-2.0 licence. `aiohttp` is a dependency of the standalone library
and is also installed separately. The reviewed aiohttp 3.14.5 distribution
declares Apache-2.0 AND MIT, including the notice for bundled llhttp.
[tzdata 2026.5](https://pypi.org/project/tzdata/2026.5/) ·
[aiohttp 3.14.5](https://pypi.org/project/aiohttp/3.14.5/)

Government fuel data and access to it are governed by the applicable
provider agreements, licences and attribution requirements.


# FPA Core v1 freeze review — v0.14

## Decision
The four blockers identified in v0.13 now have executable coverage. No blocker forced reversal of C-040–C-075.

## Executable freeze gates
- explicit authoritative provider/jurisdiction/dataset scope;
- per-provider partial-success outcomes;
- typed failure categories including rate limiting and retry metadata;
- record-level validation/quarantine;
- privacy-safe diagnostic summaries.

## Important boundary
The validator's numeric price ceiling and allowed units are defensive contract fixtures, not universal Australian
market rules. Production adapters may apply provider-specific validation and must preserve enough evidence to
diagnose upstream schema changes.

## Home Assistant alignment
Current HA quality guidance reinforces the boundary already chosen: the external library exposes typed failures,
async-friendly provider outcomes and safe diagnostic material; the HA adapter maps these to ConfigEntryAuthFailed,
ConfigEntryNotReady/UpdateFailed, reauth, coordinator availability and UI diagnostics. Location/credentials must
be redacted from diagnostics.

## Recommendation
Proceed to a final public API/name/type review. If that finds no contradiction, label the canonical external
contract FPA Core Contract v1.0 and start the real async package skeleton. Do not add routing, navigation UI,
saved-location UI or detour economics to Core v1 merely because they are retained stretch objectives.

# FPA — Universal Missing-Price Recovery: Approved Decisions

**Date:** 2 November 2026 (Australia/Sydney)  
**Status:** Approved by project owner; offline implementation authorised. Live acquisition, HAOS changes, journal resets, protected merges and public releases are not authorised.  
**Applies to:** All supported and future FPA providers, subject to documented provider-specific restrictions and capabilities.  
**Baseline:** Universal recovery offline model (`codex/fpa-universal-recovery-01`), with 142 scenarios passed. The dev44 production scheduler is still unchanged.

## Decisions

1. **Recovery schedule:** The first automatic recovery attempt becomes eligible **1 minute** after an unsuccessful initial price acquisition or publication when expected prices are missing. If unsuccessful, the next two recovery attempts become eligible after **15 minutes** and then **60 minutes**, respectively. **Maximum three recovery attempts per missing-price episode.** These are earliest *local* cooldowns, not promises of dispatch. Stricter verified provider/account restrictions, global and per-operation spacing, `Retry-After`, consent, auth/holds, budgets, scheduling windows and operator OFF take precedence. Stop futile repeated identical-body/identical-failure downloads.
2. **OneGov (NSW/ACT/TAS):** Retain the existing FPA **60-minute minimum between full-price downloads** and shared source/account and OAuth accounting. The unconfirmed registered-account full-download limit is documented as unknown, but **is not a blocker to implementing universal recovery under the conservative floor**. Do not infer an entitlement to one-minute full downloads or apply the public Try-this-API limit to this account.
3. **Legacy deadlines:** **Preserve old combined/unattributed `next_due` deadlines** (including the Victorian deadline of **3 November 2026, 8:23 pm AEDT**) without resetting events, charges or grants. Future scheduling must persist local recovery/backoff components and server-mandated `Retry-After` deadlines **separately**, using backward-compatible, trusted evidence. Known new local deadlines may be evaluated under the revised policy; unknown historical provider holds must not be silently bypassed.
4. **User experience:** Show clear recovery status, reason, and earliest eligible time, without allowing Find Fuel searches to trigger government API requests. Use this concise message when applicable:

   > **<Service provider> prices temporarily unavailable. Automatic recovery attempt scheduled in 1 minute.**

   The time is dynamic and must reflect the *actual* earliest permissible attempt; where a different minimum or hold applies, show that time and reason instead. When acquisition is OFF, blocked, or attempts are exhausted, do not promise a scheduled attempt; display the actual disabled/blocked/stopped state.

## Acceptance and scope

- Recovery is **universal**, triggered by the provider's expected price health and publication result, not by an empty search radius, station card or fuel choice. Valid empty/unsupported coverage is not treated as missing expected data.
- Use valid staged reference data and coalesce shared-source acquisition; do not silently bypass admission, timestamp, data-quality or provenance guards.
- Preserve operator control and all request evidence. Expose attempts used/remaining and honest recovery blockers.
- the maintainer may proceed with **offline runtime development and regression verification** under these decisions. Separately request authorisation for live government requests, HAOS installation/changes, protected merges or releases.

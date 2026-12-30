# Diagnostics and support

If the FPA interface reports that settings are taking too long, check Home
Assistant's integration status and reload the page. The message does not start
a provider request or automatically repeat the pending local request.

Routine startup diagnostics keep ordinary progress concise. Slow or failed
operations and holds remain visible; sampled stage information does not by
itself establish a deadlock or a particular cause.

Open **Settings → Diagnostics & support**. This reads a sanitised local snapshot;
it does not request provider prices. Health, API activity, cache quality, automatic
updates, environment and troubleshooting explain the current state. Expand
each section's details for stages, accounting, HTTP results, exclusions and recovery.
**Updates eligible from** is the earliest eligibility, not promised completion.

Copy support summary copies the sanitised snapshot. Download sanitised diagnostics
prepares JSON and text; review them before sharing. FPA does not send the reports
automatically; attach a reviewed report yourself when opening an issue. Measure cached-data performance
runs local work only. Home Assistant logs opens the instance logs. Contextual Help
explains the current screen. Repository documentation and Issues are public.
No formal support service or response time is promised.

In **Stats → FPA storage**, an administrator can select **Measure storage**.
The incremental read-only scan covers the known FPA routine, legacy, managed
legacy and validation directories under `.storage`, including nested files and
inactive providers, plus top-level `fuel_prices_atlas.*` Home Assistant stores.
The directory names are `fuel_prices_au_routine_v1`, `fuel_prices_au_private`,
`fuel_prices_au_private_managed_v1` and `fuel_prices_au_validation_v1`.
It reports categories, file counts, measurement time, logical file sizes and,
where supported, filesystem-reported allocated blocks. Sizes use decimal
kB/MB/GB with the exact byte count in parentheses. It does not read file
contents, request provider prices or remove data. A partial scan reports only
what was observed; links, inaccessible entries and scan limits cause partial
coverage. Shared hard links are excluded to avoid double counting; allocated
blocks can still be shared through deduplication or snapshots. This is a
non-atomic observation, not a savings figure or a record of removals. Unknown
locations, custom legacy directories outside these roots, integration code, shared Home Assistant configuration, browser data,
backups and the separate Home Assistant Recorder database are excluded.
Other-device mounts are not traversed; same-device bind mounts cannot be
distinguished by device number and, if present, may be included.
In legacy explicit-YAML mode the measurement can be unavailable if no routine
host is running; custom private directories are not scanned.
If a checkpoint was reviewed during this runtime, Stats also shows that
provider's last observed marker states and review time; these are historical
observations, not a live housekeeping status. Open the checkpoint review for
current state and the meaning of an existing legacy retirement marker.

If source status changes while a diagnostic report is assembled, that section
may be marked temporarily unavailable; other available evidence remains in
the report. A provider status sensor may briefly show Unknown while its source
changes; its last stable details are retained with a projection-status marker.
Try again after the update settles.

Administrators can use **Storage checkpoint review** in Diagnostics & support
to inspect a configured provider's checkpoint status. Reviewing makes no
provider request and does not change stored data. A new, empty routine provider
store is prepared automatically before its first acquisition, including WA; no
separate storage action is needed. This does not enable provider updates. If the
store or inherited accounting is existing or ambiguous, automatic preparation
does not migrate it. Activate a checkpoint for an existing store only
after separately approving that provider's live operation and verifying its
backup and recovery plan. The review must be current and cannot proceed while
the provider has a pending request, hold or active refresh. Activation enables
routine housekeeping of eligible new data; it does not authorise removal of
accumulated legacy data. A previously existing legacy retirement marker is shown separately and no longer
authorises automatic legacy deletion. Journal compaction can continue. Recurring
body housekeeping requires its separate marker and verified pre-cutover roots;
otherwise old bodies remain retained. Activation of an inactive checkpoint remains
held while the broad marker is present. FPA checks at most one due
provider on the existing one-minute timer, with at least five minutes between
maintenance starts for the same provider. Active work, pending requests and
holds can delay a turn. Failed or cancelled attempts also observe that interval;
other providers can still take their turns. A missed turn is retried after the system is available;
this schedule does not change provider updates. If the result is not confirmed,
review the current status again rather than assuming activation failed.
If the log says Queensland catalogue retirement was deferred by an identity
maintenance limit, FPA retains those catalogues while it cannot complete the
bounded check. Ordinary station lookups and saved associations are unchanged.
Preserve the existing data and include the warning in a sanitised support report
if it persists; do not remove catalogue files manually.

NT housekeeping keeps both accepted and pending price cohorts and retains
pre-cutover bodies unless separately authorised legacy retirement applies.
WA's operational cache uses two slots. A genuinely new VIC store retains its
current and pending originals and the sources needed for identity and recovery.
After the retained journal window, housekeeping can remove verified obsolete
originals and closed successful phase receipts. A missing or uncertain lifecycle
record, an unresolved failure, replay or unavailable identity snapshot holds
retirement; its journal can still compact. Such a hold can persist and storage
can grow. Existing VIC stores are not classified as fresh or automatically
migrated. Do not remove those bodies manually. Physical savings remain unverified.
After a fresh store has acquired VIC data, do not roll back to an older build
without reviewing recovery: older builds do not understand the new request
receipt layout. Keep a complete backup and preserve the accounting store.

## Prices unavailable or stale

Check [provider setup](PROVIDERS.md), source-use conditions, Routine updates and
usable saved-price state in **Settings → Manage sources**. Saving credentials is
separate from validation, acquisition authority and successful publication. Updates
OFF can still leave eligible cached prices available. A complete accepted cohort
is required for initial NT prices; its progress survives restart. Search, location
changes, history and support refreshes use local data and do not acquire prices.

HTTP handoff, response, decoding/validation, durable storage and eligible publication
are separate outcomes. HTTP success alone does not establish usable prices. Local
allowance is not provider quota. Unavailable accounting is not zero. Preserve the
last completed stage and charged evidence; do not repeatedly retry deterministic
permission, validation or integrity failures. Independently eligible sources can
remain useful while another source is held. Delayed/historical/stale data does not
confirm **Live pump price & availability**.

## Issues and notifications

For an exhausted automatic recovery allowance on NSW, Queensland or Victoria,
an administrator can open the issue and select **Review a recovery attempt**.
If a recorded response failed validation, first review the issue report and
address its identified problem. The separate confirmation records that review;
it does not assert that FPA has verified a correction. A subsequent response
must still pass all normal validation. If the report does not identify a
correction, seek assistance before authorising another attempt.
If provider access was rejected, correct or review the connection credentials
and access conditions first. Resolve any separate accounting hold through the
native provider options, then use the issue review action. The confirmation
records your review; it does not establish that the provider has accepted access.
For a non-transient provider response or a processing or publication failure, inspect the reported cause and apply the
appropriate correction before reviewing a further attempt. The review is not a
claim that the software, source response or stored data has been verified fixed.
Storage integrity and unresolved request holds require their own resolution.
Read the explanation before authorising one attempt. FPA records the instruction,
retains every earlier charge and checks the provider conditions, available local
allowance, server deadlines and cooldown again before dispatch. Confirmation means
the instruction was recorded; prices are restored only after successful publication.
The issue remains open while the attempt waits or runs. A later failed attempt
requires another explicit review and is subject to at least the existing one-hour
cooldown. Known validation, access or integrity problems require correction or
review rather than repeated downloads. WA and NT keep their own publication and
batch restrictions. No recovery action requests a provider automatically merely
by viewing diagnostics.

In the unreleased dev5 candidate, the authorisation screen acknowledges the
action while FPA checks and records it. The result distinguishes the instruction
from a later price publication. When enabled, a Home Assistant notification
reports the recorded recovery outcome; an unknown outcome is not described as
success. If the result cannot be confirmed, check the current issue before
authorising another attempt.

The native recovery result and shared request-limit notification currently show
times in the Home Assistant instance time zone using a 12-hour clock, which may
differ from your personal display preference. FPA's own interface uses your
available Home Assistant locale, time zone and 12/24-hour preference.

The Home bell appears for unresolved issues. Select it for cause, impact and next
action. Dismiss notification and Remind later change notification preferences;
they do not resolve a source fault. Published builds may also show Acknowledge,
which has the same notification effect as Dismiss. In the dev5 candidate,
administrators configure native notifications under **Diagnostics** →
**Notification preferences**, including
no repeat/hourly/daily reminders. Remind later uses the chosen interval, or one
hour when only new faults are selected. FPA schedules that reminder while the
issue remains active; it does not depend on another provider update. If Home
Assistant is unavailable at the due time, FPA rechecks the saved decision when
the issue is restored. Disabled notifications remain disabled. Ordinary scheduled waits, disabled updates,
initial catalogue discovery and routine name/brand changes are not faults.

### Prepared correction — not yet a published beta

The corrective development candidate associates processing details with the
same recorded acquisition request. If the latest request has no recorded
processing detail, its cause remains unknown; an earlier request's details are
not presented as the latest cause. This change has not yet been released.
Native diagnostics label the scope of legacy connection and original finite-grant
state separately from routine updates. An enabled routine configuration does not
by itself mean that a request is currently permitted or that prices are available.
In the corrective candidate, each support section presents its details as labelled
fields; the downloadable JSON retains the full sanitised report.

From an issue, **Download issue report** prepares a sanitised report for the
affected provider without making a provider request. Review the downloaded JSON,
then select **Open GitHub issue form**, describe what happened and attach the
report. Do not include credentials, private provider responses or backups. The
issue dialog's reporting and Help changes are also unreleased.

The next consolidation distinguishes an update still running from an interrupted
update whose outcome needs review. A pending reservation while the current owner
is working does not itself need recovery. Genuine unfinished outcomes remain
counted and require the recorded review; no allowance is refunded. Successful
completion clears the issue and its notification. FuelCheck uses one connection
notification for NSW/ACT/TAS, including cleanup of older regional notifications.

FuelWatch diagnostic status distinguishes available saved prices, an update in
progress, the normal daily-publication wait and conditions needing attention.
An exact next download is shown only when established; a recorded request deadline
is not a promise of the next daily update. Operational health does not establish
complete geographical coverage. Published v0.2.0b5 does not yet contain these
corrections; do not reinstall, resume recovery or change credentials to obtain them.

The approved development candidate can also close a newly guarded NT or shared
FuelCheck data reservation when verified evidence proves that transport never
started. Its original charge and spacing remain, and the journal records the
local closure. This does not publish prices or trigger an immediate request.
Older unmarked reservations, authentication/compound transactions, unknown
transport outcomes and unverifiable journals still require safe review. Never
remove records, reset allowances or interpret a missing handoff alone as proof.

**Stats → Provider API activity** is administrator-only and loaded on demand.
It distinguishes reservations, recorded responses and successful publications.
Totals include retained journal entries and daily rows cover 90 days. FPA local
limits are safeguards and do not establish a provider allowance or quota. The
updates state describes the setting or a known hold, not a promise of dispatch.
Refreshing this saved activity makes no provider request. Detailed accounting and
safe startup-stage facts remain in technical diagnostics/logs. Outstanding work is
not a proven deadlock; coroutine cancellation does not establish worker completion.
Keep essential storage/privacy guards enabled when investigating startup failures.

## Saved station associations

A circled N opens previous/current station metadata and detection date. Visibility
defaults to 30 days and is HA-user/browser scoped; 0 means Off. It is informational,
not proof of physical rebranding. If an association needs review, FPA retains the
favourite and history and provides one actionable notification. Administrators use
**Settings → Edit Locations → Favourite stations → Review station associations** to inspect local evidence
and explicitly confirm continuity. An ended earlier episode needs a separate
favourite for a new outlet; histories are never silently combined.

The review uses local records and clears no acquisition hold. Corrupt/unsupported
identity storage blocks mutations and preserves evidence. Eligible source data
still has independent rights/expiry checks. Follow [backup/recovery](SETTINGS_BACKUP.md)
and [code rollback](INSTALLATION.md#update-restart-and-rollback); never delete or
rewind provider journals or accounting to resolve a display problem.

## Report a problem

Check [existing GitHub Issues](https://github.com/LoznOz/fuel-prices-atlas/issues).
Include FPA/Core versions, installation type, browser/Companion version for UI
problems, reproduction steps, expected/actual outcome and a reviewed sanitised
summary. Describe the last successful stage and whether acquisition is disabled.
Do not post credentials, tokens, private locations, station/account identifiers,
provider response bodies, private correspondence or backups. Crop/redact personal
information from screenshots. Issue reporting does not authorise provider calls.
For entity attributes see the [entity reference](../HA_ENTITY_REFERENCE.md).

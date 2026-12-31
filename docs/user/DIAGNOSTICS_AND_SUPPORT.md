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

## Measure FPA storage

In **Stats → FPA storage**, an administrator can select **Measure storage**.
FPA reports the observed file counts and sizes for known FPA storage locations,
with categories, measurement time, coverage and exclusions. It reads file
metadata, not provider prices or file contents, and does not remove data.

The measurement can be partial or unavailable. A partial result is not a
total. The scan is not an instantaneous snapshot or a measure of space saved.
Unknown or custom locations, integration code, shared Home Assistant data,
backups and the separate Home Assistant Recorder database are excluded. Links,
unreadable entries and scan limits can make the result incomplete; filesystem
sharing can affect allocated-size figures.

## Storage housekeeping and review

Stats displays allocated space for known FPA locations, file counts and the
measurement time. Provider observations overlap that total; do not add them.
Partial measurements and unavailable allocated sizes are identified explicitly.
Recorder, backups and unknown locations are outside the measurement.
The diagnostic **FPA known storage allocated** sensor refreshes approximately
every six hours and also uses a measurement requested in Stats. Its value is
unavailable when coverage is partial or allocated space cannot be measured;
Home Assistant Recorder can graph complete measurements if enabled. The scan is
bounded and is not an atomic snapshot.

For a genuinely new, empty provider store, FPA prepares ordinary housekeeping
before the first acquisition. It can then remove eligible data that is no longer
needed while keeping the evidence required for current operation, accounting,
identity and recovery. Existing or uncertain stores are not assumed empty.
Holds, missing evidence or active work can delay housekeeping and allow storage
to grow. Measured real-world savings are not yet established for this beta.

Administrators can open **Storage checkpoint review** here to inspect a
provider's current status without making a provider request. A previously
reviewed marker shown in Stats is a saved observation, not live status. If a
checkpoint needs action or a warning persists, preserve the data and seek help;
do not manually remove journals or source files. Checkpoint activation and any
removal of accumulated legacy data are separate actions. Technical storage
details are in the [architecture guide](../development/ARCHITECTURE.md#routine-journal-storage-ed-32-development).

If a diagnostic section is temporarily unavailable while source state changes,
other available information remains in the report. Try again after it settles.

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
For a recorded FuelWatch network interruption, FPA retains the request charge
and waits for the applicable retry and publication rules. A request can have no
recorded response even when an earlier request received HTTP 200. A genuine
integrity or uncertain-dispatch hold still requires review.
The acquisition age shown beside the last successful acquisition refers to that
same most recent saved response. Other retained selections can be older; cache
eligibility and expiry continue to use their own recorded times.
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

The authorisation screen acknowledges the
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
which has the same notification effect as Dismiss. Administrators configure
native notifications under **Diagnostics & support** →
**Notification preferences**, including
no repeat/hourly/daily reminders. Remind later uses the chosen interval, or one
hour when only new faults are selected. FPA schedules that reminder while the
issue remains active; it does not depend on another provider update. If Home
Assistant is unavailable at the due time, FPA rechecks the saved decision when
the issue is restored. Disabled notifications remain disabled. Ordinary scheduled waits, disabled updates,
initial catalogue discovery and routine name/brand changes are not faults.

### Request and recovery details

FPA associates processing details with the
same recorded acquisition request. If the latest request has no recorded
processing detail, its cause remains unknown; an earlier request's details are
not presented as the latest cause.
Native diagnostics label the scope of legacy connection and original finite-grant
state separately from routine updates. An enabled routine configuration does not
by itself mean that a request is currently permitted or that prices are available.
Each support section presents its details as labelled fields; the downloadable
JSON retains the full sanitised report.

From an issue, **Download issue report** prepares a sanitised report for the
affected provider without making a provider request. Review the downloaded JSON,
then select **Open GitHub issue form**, describe what happened and attach the
report. Do not include credentials, private provider responses or backups. The
issue dialog's reporting and Help explain what can be shared.

FPA distinguishes an update still running from an interrupted
update whose outcome needs review. A pending reservation while the current owner
is working does not itself need recovery. Genuine unfinished outcomes remain
counted and require the recorded review; no allowance is refunded. Successful
completion clears the issue and its notification. FuelCheck uses one connection
notification for NSW/ACT/TAS, including cleanup of older regional notifications.

FuelWatch diagnostic status distinguishes available saved prices, an update in
progress, the normal daily-publication wait and conditions needing attention.
An exact next download is shown only when established; a recorded request deadline
is not a promise of the next daily update. Operational health does not establish
complete geographical coverage.

FPA can also close a guarded NT or shared
FuelCheck data reservation when verified evidence proves that transport never
started. Its original charge and spacing remain, and the journal records the
local closure. This does not publish prices or trigger an immediate request.
Older unmarked reservations, authentication/compound transactions, unknown
transport outcomes and unverifiable journals still require safe review. Never
remove records, reset allowances or interpret a missing handoff alone as proof.

**Stats → Provider API activity** is administrator-only and loaded on demand.
Diagnostics & support also links to it.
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
and [update and recovery guidance](INSTALLATION.md#updates-and-recovery); never delete or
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

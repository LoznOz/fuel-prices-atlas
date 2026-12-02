# STARTUP-03 verification tools

No installed component or library runtime changes. Use the existing compatible
Python environment; do not install dependencies for this task. Retained output
belongs in `dist/fpa-startup-03`, separate from disposable registered scratch.

## Repeatability and deterministic gates

Retain [STARTUP-02's full benchmark matrix](../fpa_startup_02/README.md).
From this worktree, with a **fresh registered** test allocation:

```text
python -B tools/fpa_startup_03/repeatability.py --scratch <registered-test-root> --library <separate-library-checkout>/src/fuelpricesau
```

Run sequentially with no simultaneous regression/benchmark jobs. Two batches of
five fresh processes each exercise 100-event file-backed replay, 64-station
variable-fuel VIC processing and 64-station queue/lock competition (two drained
rounds per mode). This small envelope checks repeatability, not statewide shape
or full component startup. STARTUP-02 retains 100/1,000/10,000-event and larger
variable-fuel/history evidence and recipes. Imports/fixture creation are outside
timed compute; allocation tracing is separate. Startup source is unchanged.

Keep exact output hashes, input/file hashes, event reads, dispatch counts,
accounting, 64-object receipt bound, fresh later replay, drained workers and
stopped observers as deterministic gates. Resource measurements are descriptive
review envelopes: record per-batch min/median/max for elapsed/CPU, peak/settled
RSS/private commit, queue/worker/lock and heartbeat p50/p95/p99/max. Compare the
same code, fixture hashes, host/interpreter and workload under matched conditions.
Investigate a regression reproduced in both batches outside the control range
and timer resolution. Re-measure noisy controls rather than adopting arbitrary
percentages. Do not turn ten small-process samples into a universal confidence
limit, HAOS target or physical-disk claim. Growing settled memory across drained
generations requires review even if one peak sample is lower. Physical I/O is
unavailable on this Windows probe; logical reads/bytes/enumerations are separate.

Native Linux/Core acceptance must add real entity registration, component/entry
startup, restart, reload/unload/cancellation, mutation, corrupt recovery and
accounting/readiness with the native private filesystem and network guards.
Fresh process is not genuinely cold storage. No production cache flushing.

## Proposed owner evidence utility — not activated

`inventory_proposed.py` is standalone standard-library code. **Review and
operational execution require separate owner review.** It was tested only on
authored disposable directories. It has no regular-file open, content hash,
configuration mutation, permission change, transport or output-file option.
It prints aggregate metadata JSON to stdout. Exit 2 means incomplete/refused,
not permission to repair a store. Counts are lower bounds when incomplete.

Fixed namespaces are the five routine provider leaves, original NSW/QLD leaves
and managed VIC leaf. NSW also owns the family account for NSW/ACT/TAS; these
are not three independently replenishable accounts. No wildcard discovery of
`.storage`, provider identities, credentials, raw documents or journal payloads.
Unknown names are never printed or descended into. Body file count/size, visible
journal-file count and shard count do **not** establish decoded observation,
accepted/pending, identity-history or accounting counts. These are explicitly
unavailable. Dynamic HA Store identity/monitor files are excluded by design.

Every ancestor is pinned: no-follow directory descriptors on POSIX, directory
LIST_DIRECTORY/READ_ATTRIBUTES handles sharing read/write but excluding delete
on Windows. A native replacement test verifies the no-delete pin; attribute-only
handles were insufficient and were corrected before this proposal's handover.
Windows may briefly prevent directory rename while pins are held; it neither
locks provider files nor takes application locks. Symlinks/reparse points,
hardlinked regular files, special files, unsafe roots and unknown directories
are refused. Entry limits and detected namespace changes produce incomplete
results. Metadata can change concurrently: this is not a consistent application
snapshot. The tool does not read payloads or authenticate their contents.

**Windows / existing SMB SOP:** do not run it against the HAOS SMB share.
UNC/network drives are refused because Windows cannot establish server-side
symlink safety from SMB metadata. Review the script on Windows and run the
synthetic tests there. Do not copy operational stores to the workstation.

If an already-authorised native terminal with an existing Python interpreter is
available, propose (only after owner review) feeding the reviewed script to that
interpreter via stdin, with `-B - --config-root /config` in the existing Core
container context. The path must be that context's actual native HA config;
do not infer it from a Windows drive mapping. No script installation, new add-on,
credentials, permission repair or restart is needed or authorised. Terminal and
container access have not been established here; exact invocation must be
reviewed against that existing arrangement. If only SMB is available, hold the
operational utility run and use existing logs/version UI; do not weaken refusal.
Review only aggregate stdout locally before sharing. Do not include paths,
provider responses, account identifiers or personal locations.

Synthetic verification:

```text
python -B tools/fpa_startup_02/run_offline.py -q tools/fpa_startup_03/test_inventory_proposed.py --basetemp <fresh-registered-leaf>
```

The POSIX descriptor branch remains unexecuted until a suitable existing or
separately approved Linux lane exists. No claim of native Linux utility
acceptance is made from Windows tests.

## Reproducing the original Windows assumption

Run on the same Windows host using separate fresh registered test leaves:

```text
python -B tools/fpa_startup_03/reproduce_inventory_pin.py --variant attributes --basetemp <fresh-leaf> --junitxml <retained-original.xml>
python -B tools/fpa_startup_03/reproduce_inventory_pin.py --variant corrected --basetemp <different-fresh-leaf> --junitxml <retained-corrected.xml>
```

The first must expose the original failure, the second must pass. The original
access mask is reconstructed only in memory; this is a causal isolation of the
unsafe assumption, not a claim to replay every intermediate utility defect.
Neither command accepts an operational config path. Preserve the permanent
adversarial test in `test_inventory_proposed.py`.

Summarise retained evidence without rerunning workloads:

```text
python -B tools/fpa_startup_03/summarize_evidence.py
```

This verifies old evidence checksums, all bundled-library hashes and deterministic
work counts, and emits every JUnit outcome plus resource envelopes. The existing
directory layout and separate library checkout are required. New source-authority
and packaging enforcement remains a proposal in the engineering review; this
summary/audit code is not an activated release gate.

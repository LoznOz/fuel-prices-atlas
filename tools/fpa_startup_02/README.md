# Repeatable offline startup and resource benchmarks

Source scope and checkpoint results: [FPA-STARTUP-02](../../docs/development/ARCHITECTURE.md).
No live/provider calls, operational stores, personal browser, new installation
ZIP or publication. Use only fresh registered synthetic test storage. Benchmarks
refuse existing fixture leaves; keep output as evidence before any housekeeping.

## Environment and source pins

Record OS/hardware, interpreter/dependency versions, exact Atlas/library commits,
fixture hashes and process resource limits with each run. The verified Windows
lane uses Python 3.14.8, pytest 9.1.1, pytest-asyncio 1.4.0, tzdata 2026.5,
Core 2026.10.4, retained dependencies and an external-network-blocking runner.
No dependency download or installation is part of a benchmark run.

Use the authoritative housekeeping registration, then pass its leaf path below.
The symbolic `<registered-test-root>` means the returned `test/<registration>`
directory, not an installed HA config. Commands run from the Atlas worktree.
Use the existing compatible interpreter explicitly when PATH has a Windows alias.

```text
python -B tools/housekeeping/workspace.py register --task FPA-STARTUP-02 --category test
python -B tools/fpa_startup_02/benchmark_diagnostics.py
python -B tools/fpa_startup_02/benchmark_replay.py --scratch <registered-test-root>/replay-benchmark-new
python -B tools/fpa_startup_02/benchmark_library.py --library <isolated-library>/src/fuelpricesau --baseline-ref 8da0ae6 --stations 2048 --fuels 4
python -B tools/fpa_startup_02/benchmark_library.py --library <isolated-library>/src/fuelpricesau --stations 2048 --fuels 4
python -B tools/fpa_startup_02/profile_identity.py --scratch <registered-test-root>/identity-profile-new --counts 512 4096
python -B tools/fpa_startup_02/benchmark_executor.py --stations 512 --rounds 3
```

Capture JSON stdout and stderr separately to retained task evidence. Run baseline
and candidate sequentially, alternating at least three fresh-process samples;
never run performance comparisons concurrently with regression or other benchmark
jobs. Keep imports/fixture creation/output serialization outside computation
timing. Run cProfile/allocation tracing separately from throughput comparisons.

`benchmark_library` generates authored variable fuel sets from the connector's
actual product map: 1..N products per station. Run 64, 512 and 2,048 stations with
1, 4 and 8 fuel ranges. These are plausible workload shapes, not measured statewide
coverage, station totals or the owner's dataset. Larger or provider-specific
distributions require documented offline fixtures, never inferred live rights.
Complete dataclass-output hashes must match the corresponding baseline.

`benchmark_replay` checks 100/1,000/10,000 complete linked events, exact state,
unchanged file hashes, event/byte reads, directory enumeration/open/close counts,
CPU/elapsed and a separate traced-allocation pass. Its directory seam is labelled;
it does not verify native POSIX/Windows private-directory policy or physical reads.

`profile_identity` runs real HA Store load/reconcile/readback/restart/rollback,
price-only generation replacement with zero writes, metadata-awareness matching
and five matched/unmatched foreign claims. It profiles 512/4,096 metadata records
and 512/2,048 valid history points, monitor initialisation/warm refresh/shutdown
and a sensor factory seam. Nested sub-operation durations overlap. Traced first
reconcile/commit and metadata-change timings include tracing overhead. The
projected-cache and cloned metadata seams are not provider admission/eligibility
acceptance; sensor setup excludes native entity platform/Recorder work.

`benchmark_executor` separately introduces executor queue and reentrant-lock
contention. Every iteration restores fresh immutable inputs, drains its worker
and stops/joins its observer. It records thread CPU, queue/run/lock waits,
heartbeat p50/p95/p99/max and process peak/settled RSS/private commit. This is
repeated restoration/generation replacement, not an actual component reload.

## Approved populated restoration comparison — December 2026

`benchmark_routine.py` reuses authored provider fixtures on actual Core 2026.12.0
and compares exact b5, PR #6 baseline and candidate source paths in fresh
processes. `--full-component` invokes actual component and configuration-entry
setup, including native sensor platforms. The explicit disk-directory and local
installation provisioning seams do not verify native private filesystem policy.
The ordinary mode retains a sensor factory seam and must not be described as
complete component setup. Genuine empty Core/frontend review boot is separate.

```text
python -X utf8 -B tools/fpa_startup_02/benchmark_routine.py --source <exact-checkout> --scratch <registered-test-root>/restore-benchmark-new --at <aware-ISO-time> --stations 256 --nt-outlets 220 --events 1000 --full-component
```

Use identical input hashes, fixed acquisition time, journal shape and interruption
state for each source. `--interrupted` adds old unresolved authentication/data
reservations; it does not fabricate new pre-transport proof or permit recovery.
Record provider restoration spans, component/entry and usable-data timing, CPU,
logical record reads, memory and heartbeat gaps with the harness limitations.
Separate count/tracing probes from throughput measurements. Never interpret warm
Windows results as guaranteed physical HAOS savings or permission to defer startup.

## Permanent correctness and lifecycle matrix

Use `run_offline.py` with pytest and fresh registered `--basetemp`, `--junitxml`,
`-p no:cacheprovider` and bytecode disabled (runner defaults). It permits local
socketpairs/loopback synthetic Core activity and denies external connects/DNS.
Set `FPA_LIBRARY_SOURCE` to the explicit isolated library `src` and `-o pythonpath=`
when testing standalone source. Leave it unset for the Atlas baseline lane.

| Scenario | Permanent tests / benchmark |
| --- | --- |
| Correlation, redaction, queue/CPU/lock, stalls, observer failure | `tools/fpa_dev73/test_startup_observer.py`, `test_diagnostics.py` |
| Initial replay, unchanged files/accounting, pending handoff, concurrent writer, mutation/cancel/restart | `test_replay.py`, `benchmark_replay.py` |
| Forged/changed objects and receipts, Decimal representation, current rights, missing originals, bounded/thread/task scopes | `tools/fpa_vic_01_investigation/test_validated_context.py`, library `tests/test_startup02_signature.py` |
| Accepted/pending VIC generations, metadata histories, partial/corrupt originals, interrupted recovery | `tools/fpa_vic_01_investigation/test_reconciliation.py`, `test_brand_conflict.py` |
| Accepted/staged NT cohorts, source replacement, unload/restart, accounting and no duplicate dispatch | `tools/fpa_dev72/test_myfuel_nt.py` |
| WA slots/originals/daily boundaries, restart, rights and interrupted persistence | `tools/fpa_dev63/test_wa_acquisition.py`, `test_fuelwatch_rss.py` |
| Monitor/identity config replacement, imports, stale publication, failed write/readback, corrupt/newer/oversized stores, history | `tools/provider_validation/test_identity_registry_runtime.py`, `tools/fpa_dev73/test_startup_observer.py`, `tools/fpa_dev63/test_settings_backup.py` |
| Sensor identities, migration, continuity and entity lifecycle | `tools/fpa_dev73/test_entity_naming.py`, NT/WA suites and identity runtime tests |
| Short/large datasets, fuel distributions, histories and competing startup | All four measured workloads above |

Run all `tests`, active NT/WA/Dev63 suites, Dev73, provider validation, VIC
investigation, visual-review backend, housekeeping, Marketplace verification
tests and startup-02 tests. Preserve all existing cases. The old
`tools/fpa_dev63/test_source_boundary.py` requires absent historical candidate
source and is the previously documented inactive byte-boundary collector; do not
silently rewrite it or present it as a passing test.

The separate historical library suite must also be attempted. STARTUP-03
supersedes the earlier blanket retired-API description: SpatialCompleteness is
a continuing source-contract conflict; legacy priced persistence has documented
exact/provisional replacements. See [reconciliation](../../docs/development/ARCHITECTURE.md).
Keep unresolved failures visible. Candidate-specific optimization-count
assertions do not apply to the baseline helper. Baseline comparison can use
`FPA_ATOM_BASELINE=8da0ae6`; label that override explicitly and record any
intentional deselection. No test weakening or old-API restoration is authorised.

## Cold/warm and platform acceptance

Fresh process/import and empty/store-populated restart are different from cold
OS storage. These commands cover the former and warm filesystem repetitions.
Do not call them cold-disk benchmarks or flush production caches. A disposable
Linux/Core lane must additionally use the unchanged native private storage and
real component/config-entry lifecycle with no directory seam. Measure first boot,
warm restart, reload/unload during active restore, cancellation, generation
replacement and competing integrations under constrained workers. Use the same
authored data shapes and kernel `/proc/self/io` read/write-byte counters where
available. OS physical I/O and unavailable values remain separately labelled.

No usable Linux environment was established on this workstation; no OS feature,
container, dependencies or permissions were changed to obtain one. Native Linux,
genuinely cold disk and physical HAOS acceptance remain not run, not passing.
The Windows Core tests are source/fixture acceptance, not HAOS equivalence.

## Proposed performance budgets — owner approval required

Keep deterministic CI gates on semantics and work counts: exact output/hash,
unchanged accounting/originals, one initial event read per retained event in the
protected consumption path, unchanged later replays, zero extra dispatch,
64-receipt bound, stopped observers/drained workers and no stale publication.
Use wall/CPU/RSS/loop latency as reported comparisons, without workstation-specific
absolute assertions. Establish a matched-hardware control envelope from at least
two independent batches of five fresh-process samples, then investigate repeatable
regressions outside that envelope and timer resolution. Current baseline groups
vary roughly 0.7–2%; this is not a validated universal noise threshold. Likewise,
investigate settled memory that grows beyond its measured repeatability envelope
across drained generations instead of stabilising. These are proposed review
budgets, not approved pass/fail limits; current three-sample data are insufficient
for confidence limits across all workloads.

Set installed startup and resource budgets only after owner-approved version,
shape and controlled resource evidence. No arbitrary HAOS seconds target or
synthetic-to-HAOS percentage claim. Packaging and installation retain their gates.

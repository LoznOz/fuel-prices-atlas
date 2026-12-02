# Development storage housekeeping

FPA-STORAGE-01 governs housekeeping for the
[integrated Atlas lifecycle](ARCHITECTURE.md#integrated-development-lifecycle).
End-of-task and end-of-cycle reviews are mandatory for Atlas development.
The owner approved standing deletion authority for the eligible scratch below.
Routine cleanup requires a dry run, its matching digest, and current consumer
clearance. The digest verifies plan integrity. No individual approval is needed
within the standing scope.

## Task and development-cycle close

1. Identify the owner, task, source checkpoint, dependencies and planned outputs
   at task start. Reuse compatible dependencies. Register fresh scratch before
   starting pytest, isolated browser QA, caches, builds or extractions.
2. Before task close, stop test, browser and build processes. Confirm no job,
   reviewer, the maintainer session or other user still needs the path. Retain test
   summaries, unique failures, required screenshots, diagnostics, source pins,
   recipes, dependency pins and package hashes in the proper evidence location.
   Store confidential records and accepted packages outside scratch.
3. Inventory each registration. Seal only synthetic and reproducible output with
   retained evidence. Review the plan and verify its exact digest.
   Hold uncertain classification, ownership, current use or recoverability.
4. At cycle close, reconcile registered scratch, worktrees, dependencies,
   packages and evidence. Confirm the verified checkpoint is recoverable and run
   the periodic review when due.

Include a housekeeping line in every completion report. State the reviewed paths
or IDs, files and logical bytes removed, measured free-space change when
applicable, and deferrals with reasons. Report zero when nothing was removed.
Volume-wide free-space changes can include unrelated disk activity.

## Permitted disposable output

On the FPA workstation use `FPA_Dev_Scratch` beside the FPA project. The tool
derives the sibling root from the checkout. A regular clone uses its own sibling
`FPA_Dev_Scratch` under a parent designated for FPA development. Each allocation
is a new, registered category and ID. A Git path or linked path is a hold.

| Category | Eligible contents |
| --- | --- |
| test | Synthetic pytest basetemp or generated fixtures after retaining results |
| browser-profile | Isolated synthetic QA profile after the browser exits |
| generated-cache | Task-local reproducible cache with no shared consumer |
| build-stage | Unsealed intermediates with a verified reconstruction recipe |
| package-extract | Disposable extraction of a retained hash-pinned input |

Existing scratch, Git worktrees, installed environments, shared caches and
dependencies, browser engines, packages, provider evidence and backups are
outside this layout. Never put accepted artifacts, personal browser data,
provider records, credentials, or unique evidence in disposable scratch.
The utility blocks Git markers, environment files, archive/checksum files,
common secret filenames, alternate NTFS streams, hard links and linked paths. The task owner must
classify the contents by provenance and purpose.

## Local utility

Run the reviewed utility from a checkout containing it. For an earlier source
checkpoint, use the verified `codex/fpa-storage-housekeeping` worktree. Run
with Python 3.14, `-B` and local Git. If Git is absent
from PATH, set the process variable `FPA_HOUSEKEEPING_GIT` to its verified
absolute executable path. No network access is needed.

```powershell
python -B tools/housekeeping/workspace.py inventory
python -B tools/housekeeping/workspace.py register --task example --category test
python -B tools/housekeeping/workspace.py seal <id> --evidence <absolute-retained-report> --confirm-synthetic-and-stopped
python -B tools/housekeeping/workspace.py dry-run <id>
python -B tools/housekeeping/workspace.py apply <id> --plan-digest <reviewed-plan-sha256> --confirm-consumers-clear
```

Pass the registered path to the tool producing scratch. The completion record
must identify what ran and what was retained, and must remain readable and
hash-identical. Repeat `--evidence` for separate records. Use a new registration
for further work after sealing. Inventory and dry-run are read-only. Dry-run
prints the exact inventory and digest. Use the digest returned by that dry run.
Confirm consumers immediately before `apply`. The flag records that the caller
checked active work, processes, scheduled tasks and other known consumers.

The tool verifies Git worktree boundaries and rejects Git markers in or above
scratch. On Windows, `apply` probes exclusive access and delete permission,
rechecks the inventory and evidence, and removes only enumerated files and
empty directories. The probes are point-in-time and complement the consumer
check. A failed removal can leave a partial result. Inspect the detailed
receipt and remaining files before considering another run. A stale lock
requires review.

Inventory and dry-run print to stdout. A completed removal retains one compact
receipt under `_control` with the digest, evidence pointers and measurements.
Its redundant registration, seal and detailed inventory are retired. Preserve
the detailed receipt on failure. At cycle close, record the compact receipts in
the existing local audit. Avoid copying whole inventories into routine reports.

Run the synthetic validation from the checkout before checkpointing a utility
change. This test suite creates its own disposable fixtures.

```powershell
python -B -m unittest discover -s tools/housekeeping -p test_workspace.py
```

## Synthetic Home Assistant regression fixtures

Register the suite's pytest basetemp before running local lifecycle regressions.
The NT and WA offline fixtures allocate fresh, private-to-the-test
configuration roots inside pytest's per-test temporary directory. They use
`synthetic_ha_config` to create and dispose of their own synthetic `.storage`
after the tests finish and storage users stop. Teardown verifies the original
directory identities, exact boundary, links and protected descendants. On
Windows it also checks exclusive access. Unexpected or inaccessible contents
remain for review. The temporary fixture is never opened from an installed or
retained Home Assistant configuration.

Generic inventory, sealing and cleanup still protect all `.storage` paths.
After fixture teardown, handle the remaining registered leaf through normal
evidence retention, dry-run digest and consumer checks. Existing held leaves
keep their original disposition. Verify the fixture boundary with
`python -B -m pytest tools/housekeeping/test_synthetic_ha.py`.

## Standing authority

the maintainer applies a validated plan at task or cycle close when it registered the
leaf before use, explicitly classified it within the five disposable categories,
and verified that it is synthetic and reproducible. The retained evidence,
current consumer, Git boundary and handle checks must pass. Review ongoing
the maintainer work, processes, jobs and reviewer references. Hold incomplete consumer
visibility, unresolved classification and failed or interrupted removals.

Standing authority excludes pre-existing paths, worktrees, historical environments,
shared dependencies, deliverables, accepted packages, unique or confidential
evidence and recovery archives. Permissions, ownership and Git history are
outside its scope. Unattended deletion needs separate approval.

## Worktree and environment retirement

- Record the exact checkout, common Git directory, branch/detached HEAD and
  commit. Inspect tracked, untracked and ignored files for dirty work or
  evidence. Establish incorporation or independent reachability from the
  approved private GitHub checkpoint. A stale remote-tracking ref is
  insufficient. Verify recovery coverage for the commit, local changes and
  unique files, and confirm no consumer or rollback obligation. Obtain separate
  exact-path approval and use ordinary `git worktree remove <exact-path>`. Never
  force removal, prune metadata, delete branches or alter history.
- For historical environments, record interpreter/ABI, dependency and wheel
  pins, .pth and launcher borrowers, original checkout, handles and consumers.
  Preserve unique evidence and verified archive coverage or a verified
  reproducible installation. Rebuild an obsolete environment only for a
  named replay or live dependency. Obtain a separate exact-path approval.
- Reuse compatible Python lanes, pinned browser engines, tools and immutable
  datasets. Isolate incompatible versions and avoid in-place changes to shared
  environments. Reference canonical inputs by path, version and hash. Keep
  copies only for build or runtime needs. Preserve ABS layouts until runtime
  and package byte parity are verified.

## Periodic review and checkpoint

The cycle owner performs a read-only review weekly during active development
and at cycle close. Compare registrations, file counts, logical bytes and
volume free space against the last baseline. Check growth in worktrees,
dependencies and deliveries with targeted inventories. Review unknown output,
scratch older than seven days, or growth of 1 GB or 50,000 files since the last
weekly baseline. These trigger investigation. Record unreadable boundaries and
defer classification where needed. Store the local measurements privately.

Track the policy, utility and synthetic checks in the [private Atlas
checkpoint workflow](../../MAINTAINING.md#authoritative-source-and-checkpoints).
Record the exact commit, reviewed destination ref, tests and authority status.
Use the approved privacy and destination guard. Keep receipts, private data,
and private recovery locations out of outgoing commits.

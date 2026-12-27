# G-01…G-06 local engineering gates

The owner adopted these controls for STARTUP-04. `gates.py` evaluates authority,
complete source hashes/imports, requirement/collection mapping, independent
outcomes, native/adversarial evidence and exact packaging approval. Investigation
can retain NO-GO records. Installation builders invoke the actual gate file by
absolute path before reading baseline ZIPs, mkdir, archive open or version writes.
No package is built by a gate test. Missing records deny packaging.

The pure evaluator is not a security boundary against someone able to rewrite
the trusted program/policy/owner register. File-backed packaging additionally
inspects actual library Git HEAD, runtime file sets, code/test/tool fingerprint,
JUnit, collected nodes and module paths/hashes. It discards self-declared
evidence booleans and requires digest-enrolled native/privacy/adversarial/metadata
receipts. Owner actions come from the reviewed decision register, not arbitrary
approval strings in an acceptance record. Native/packaging evidence is currently
absent, so the real candidate remains NO-GO even when synthetic gate tests pass.

The canonical development-control implementation is maintained in Atlas. A
byte-exact tooling copy may travel with independent library CI, with a tooling
provenance hash; this is not reverse reconciliation of functional library source
or an alternative library repository. Functional source remains library-owned.
Record both changes and verify mirror parity before synchronisation.

Use the existing interpreter and offline runner, fresh registered basetemp:

```text
python -B tools/fpa_startup_02/run_offline.py -q tools/engineering --basetemp <fresh-registered-leaf> --junitxml <retained.xml>
```

For repeatable complete local verification, use the existing interpreter:

```text
python -B tools/engineering/verify_local.py --library <separate-library-worktree> --scratch <registered-test-id>/startup04-<new-leaf> --label <new-label>
```

It collects both complete lanes, records reviewed collection/profile hashes and
executes every collected case with actual import, fixture and JUnit observations.
Collection and fixture-profile enrolments are written only after both lanes
complete successfully; a failed run retains its evidence without enrolling its
inputs. Existing standalone-library evidence references are preserved.
It installs nothing and does not create acceptance or packaging permission.
Fixture bytes are separately bound to approved profiles; changing JSON/CSV after
a run invalidates evidence just as changing code does. Local raw evidence remains
outside upload scope. The native plan is proposal-only until exact approval.

Atlas's retained top-level `src/fuelpricesau` is historical source evidence,
not the standalone library authority or current test import target. The explicit
Atlas runner and native worker select `_vendor` and override the legacy pytest
pythonpath setting. Actual import-path/hash gates reject accidental stale imports.
Do not copy that old tree back into the separately maintained library.
Registered acceptance holds (including S04-LIB-IMPORT-01) block G-06 even after
other gates become green; remove a hold only with its documented resolution and
appropriate owner authority.

The matrix retains accepted and denied synthetic facts, the historical reverse
import, wrong authority/pins, missing/changed/extra files, wrong real imports,
unapproved removal, missing nodes, stale/changed receipts, library failures and
collection errors despite Atlas passes, omissions/xfail, missing native evidence,
fake approvals and every installation-builder denial before output. Extend the
same matrix whenever a new builder/acceptance path is introduced. Private GitHub
Actions supplies native evidence after separate approval; Windows tests do not.

Independent imports are mandatory: `python -I -B tools/engineering/import_gate.py
--source <authoritative-src>`. The client package is co-distributed from the same
library repository; no Atlas namespace, ambient alias or alternative upstream
client may supply its types. G-04 verifies a fresh real import audit; G-02 binds
both complete packages. Source fingerprints are lane-scoped and exclude only
checked enrolment/approval metadata, preventing self-invalidation. Exact package
authority separately binds all component assets, allowing unchanged backend test
evidence to be reused for isolated UI work.

G-05 additionally requires independently source-bound `linux-library` acceptance;
an Atlas/Core native result cannot substitute for the standalone library lane.
The native Atlas exporter binds the native collection from its isolated run;
Contribution independently exports the complete Atlas collection. Restore the
former with the explicit `native` lane, which cannot satisfy the Atlas full-suite
collection check.
The native filesystem selection has its own complete collection/fixture receipts,
not a minimum case-count proxy. Local enrolment preserves those native pins.
Native coverage includes partial writes, pre/post-publication persistence errors,
ACLs despite private mode bits, nonblocking contention and generation replacement.
Release verification clears the optional paired-benchmark source/function
overrides; the explicit benchmark entry point retains them. Final receipts must
describe the actual candidate rather than a caller's inherited baseline setting.

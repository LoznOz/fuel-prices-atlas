# Dev73 resource efficiency evidence

Measurements use the Windows development host with synthetic data and existing
offline dependencies. They are source-level acceptance evidence. Physical HAOS
CPU, memory, storage and user-load measurements remain owner acceptance work.

## Comparable pre-identity and Dev73 consumer workload

The same authored QLD station and price wrappers were run in separate processes
against Atlas main 8cff586 and the consolidated Dev73 source. The fixture's
permission projection is injected only inside the offline measurement process.
The workload executes source parsing/admission, shared-cache preparation,
identity persistence where implemented, a complete cached search, ten repeated
searches, favourite evaluation and garbage collection. No provider requests
occur. Both generations use the same coordinates, station IDs, prices and
search context.

| Measurement | Main 2,500 | Dev73 2,500 | Main 10,000 | Dev73 10,000 |
| --- | ---: | ---: | ---: | ---: |
| Whole measured workload traced peak MiB | 54.91 | 61.31 | 87.17 | 118.43 |
| Final traced retained MiB after GC | 42.1 | 48.2 | 72.4 | 96.3 |
| Final process RSS MiB | 323.4 | 335.1 | 391.2 | 441.8 |
| Source parse/admit CPU seconds | 3.703 | 3.703 | 16.234 | 16.656 |
| Shared cache preparation CPU seconds | 1.531 | 1.484 | 1.734 | 1.656 |
| First full search CPU seconds | 1.172 | 1.203 | 1.531 | 1.531 |
| Ten repeated searches CPU seconds | 1.047 | 1.203 | 4.734 | 4.859 |
| Favourite evaluation CPU seconds | under timer resolution | 0.078 | under timer resolution | 0.359 |

The incremental retained Python allocation is about 6.1 MiB at 2,500 stations
and 23.9 MiB at 10,000. The final RSS difference is about 11.7 and 50.6 MiB
respectively. RSS includes interpreter allocation arenas, imported modules,
geometry and dependency state. It does not isolate FPA allocation or predict
the shared HA process on an owner installation.

Dev73 initial identity processing used 2.656 and 11.141 traced CPU seconds in
these workloads. Two unchanged refreshes performed no reconciliation or
persistence and were below the recorded timer precision. The existing cached
consumer preparation and ranking remain in use. Searches do not acquire data.
The separate identity benchmark also confirms zero writes for price-only
generations and read-only resolver lookup.

## Source of the reported metadata peak

The accepted identity benchmark used the real HA private atomic Store and
generated metadata. It measured the registry work separately from fixture
generation and original source parsing. Instrumentation identified Store
readback as the dominant temporary allocation. Metadata reconciliation itself
peaked around 16 MiB and serialization around 48 MiB at the expanded count.

A compact-encoding experiment reduced the expanded metadata peak to about
220 MiB and increased CPU cost. A standard-library readback experiment reduced
it further. Production Dev73 keeps HA's private atomic writer and uses a
fixed-version, bounded standard-library reader for this registry. It verifies
the HA wrapper and existing payload integrity before publication. Incompatible,
partial or corrupt input is retained for review. Registry mutation remains
serialized, readback-confirmed and cancellation guarded.

| Registry-only measurement | Accepted 2,500 | Dev73 2,500 | Accepted 10,000 | Dev73 10,000 |
| --- | ---: | ---: | ---: | ---: |
| Cold traced peak MiB | 40.14 | 13.01 | 159.81 | 51.57 |
| Metadata-update traced peak MiB | 75.77 | 21.49 | 303.29 | 85.75 |
| Retained allocation MiB | 4.11 | 3.96 | 15.55 | 15.35 |
| Metadata CPU seconds | 2.281 | 2.484 | 9.359 | 9.844 |
| Restart Store load seconds | 0.259 | 0.141 | 0.602 | 0.577 |
| Price-only generation seconds | 0.784 | 0.396 | 1.746 | 1.610 |
| Two-generation Store disk MiB | 4.85 | 4.85 | 19.43 | 19.43 |

The expanded metadata peak fell by about 72%. Sustained registry allocation
remains linear with retained station identity evidence. Current and previous
registry generations support the approved rollback contract. Removing that
history would change an approved protection. The measured CPU increase for the
metadata pass is visible above. No arbitrary pass/fail threshold is applied.

## Limits and owner acceptance

These runs include tracing overhead, warm filesystem caches and ordinary host
variation. They are single comparable runs, not a statistical latency study.
The aggregate heartbeat in the registry stress benchmark includes its
deliberately uninterrupted 100,000-lookup loop and cannot represent normal HA
event-loop latency.

The expanded workload still carries about 24 MiB additional retained Python
state and roughly 51 MiB additional process RSS in this comparison. Treat this
as an owner resource acceptance item on constrained HA hardware. The transient
peak correction does not establish physical HAOS efficiency acceptance.
Record idle/active RSS, CPU, event-loop responsiveness, restart peaks and
repeat-refresh release behaviour under the installation's actual station and
monitor load before broader release approval.

The retained local JSON reports and reconstruction scripts identify the
workload, stages, fixture assumptions and process measurements. Existing
Dev60/61 cached-preparation, unchanged-refresh and lifecycle regressions remain
part of the consolidated test gate.

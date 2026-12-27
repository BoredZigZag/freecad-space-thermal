# CI execution and public download caches

## WP-19 editable network

[Foundation run 52011757827](https://github.com/BoredZigZag/freecad-space-thermal/actions/runs/52011757827)
started jobs 3 s after creation. Its cold path was 821 s across units
(123 s), Debug (671 s), aggregation (23 s) and 4 s of gaps. Release
overlapped for 392 s. Debug spent 60 s before the driver and 78 s saving
the download cache. With the same parallelism as the prior warm run,
the drivers took 522.938 and 326.766 s. Debug radiation took 261.391 s
and 259.922 CPU seconds. Debug spatial and host warnings tracked CPU work
(233.891 and 217.125 s elapsed, 228.578 and 211.969 CPU seconds).
Release host took 175.391 s and 174.828 CPU seconds. The prior warm run
below had a different cache state. The new JSON boundary checks run in
the parallel candidate workflow to avoid adding more work to this path.

[Foundation run 52008271501](https://github.com/BoredZigZag/freecad-space-thermal/actions/runs/52008271501)
took 623 s from first job start through gate completion. Units, Debug and
aggregation took 85, 508 and 25 s with 5 s of gaps. Release (383 s) and
Embree (568 s) overlapped. With warm caches and four logical CPUs the
three-job Debug driver took 445.313 s and two-job Release took 319.579 s.
Debug radiation led at 221.641 s. The fixture experiment below ruled out
changing that workload. Debug spatial and host took 200.125 and 183.719 s
against 194.422 and 177.453 CPU seconds. Release host took 170.453 s.

The new CLI solve runs in the parallel release workflow. Repeated searches
on a strided million-link column risk copying the column for every node
page. Three alternating local Python/NumPy pairs on the same in-memory
graph measured first-link offsets and counts across all 98 pages. Searching
per page took 303, 265 and 275 ms. Indexing once, including index construction,
took 16, 15 and 14 ms. Every offset and count matched. This comparison
isolates paging work and excludes startup, solving and file I/O.

## WP-19 portable sparse review

[Foundation run 51986078409](https://github.com/BoredZigZag/freecad-space-thermal/actions/runs/51986078409)
spanned 735 s from first job start to gate completion. Units took 107 s,
Debug 607 s, the gate 17 s and intervening gaps 4 s. Embree (590 s) and
Release (382 s) overlapped. Both Windows caches were warm. Three Debug
and two Release jobs on four logical CPUs took 540.969 and 319.781 s in
the drivers. Debug radiation led at 282.765 s. Spatial and host warnings
tracked CPU work (253.187 and 212.922 s elapsed, 247.844 and 215.500 CPU
seconds). Release host led at 175.188 s. The release workflow reuses the
first build's core for the benchmark while retaining the independent rebuild.

The four facets of each plate cell share the same coordinate suffix. Three
alternating local MSVC Debug pairs (Visual Studio 2022, one process at a
time) compared constructing the suffix once per cell with once per facet.
All four sizes, three seeds and three refinements matched on every field
except time and peak memory. Million-facet build times went from 29.821,
44.744 and 31.913 s to 28.378, 28.399 and 28.108 s. A concurrent local
build affected the second pair. Smaller sizes included slowdowns, including
0.338 to 0.512 s at 50 subdivisions. The
[trial run](https://github.com/BoredZigZag/freecad-space-thermal/actions/runs/52006452942)
passed both Windows builds but correctly rejected the changed fixture digest
at timing aggregation. Restore the original fixture and keep the baseline
unchanged. These measurements cannot predict total CI time.

## Structured inputs and heat-flow review

[Foundation run 51966730282](https://github.com/BoredZigZag/freecad-space-thermal/actions/runs/51966730282)
took 641 s from first job start through the gate. The longest path ran
through Embree (613 s), scheduling gaps (3 s) and the gate (25 s).
Unit tests took 114 s. Windows Debug (403 s) and Release (362 s) overlapped
the package build. Both used warm caches with three and two jobs respectively.
Radiation led Debug at 174.781 s. Host acceptance took 136.406 s in Debug
and led Release at 159.297 s. The package and radiation workloads are
independent of these widget changes.

A hidden results table can defer building named rows until opened. Six
alternating pairs in one installed FreeCAD process updated a synthetic
256-node table through 61 samples. Median time was 32.23 ms (31.26–34.79)
when building every hidden sample and 0.84 ms (0.73–1.95) when building
the final sample on demand. All 256 final values matched in every trial.
The installed checks also compare displayed rows with native results.
This measures table updates only. The timing baseline is unchanged.

## Tree and task windows

[Foundation run 51894808456](https://github.com/BoredZigZag/freecad-space-thermal/actions/runs/51894808456)
took 800 s from the first job start through the gate. The unit job took
113 s, Windows Debug 654 s, the gate 27 s and gaps 6 s. Release (369 s)
and Embree (646 s) ran in parallel. Both Windows configurations used warm
caches on four logical CPUs, with three Debug and two Release jobs.
The drivers took 592.891 s and 306.875 s. Debug spatial discretization
led at 294.843 s. Radiation took 281.875 s. Host acceptance took 247.125 s
in Debug and led Release at 167.297 s. Compared with the preceding run,
several independent Debug stages grew together while Release stayed close.
A single pair cannot isolate a UI cost.

The workbench can avoid rebuilding hidden assignment cells on every tree
refresh. In one warm installed FreeCAD process, six alternating pairs each
refreshed a four-entity model 25 times and opened the assignments once.
Both paths displayed four rows. Populating the hidden table at each refresh
took a median 98.40 ms (93.83–111.89). Populating it on demand took 92.27 ms
(88.45–95.95). This measures repeated UI refreshes only. Keep the existing
numerical, rendering and installation checks and the timing baseline.

## Compact ribbon and lower panel

The [passing pre-change run](https://github.com/BoredZigZag/freecad-space-thermal/actions/runs/51852881393)
used warm caches. The job span was 639 s from first start through the gate.
Unit tests (115 s), Debug (498 s) and the gate (21 s) formed the critical
path with scheduling gaps. Embree (515 s) and Release (385 s) overlapped it.
Configured drivers took 439.485 s and 325.062 s. Debug radiation remained
largest at 226.421 s, followed by spatial discretization at 202.578 s.
Host acceptance took 173.329 s in Debug and led Release at 169.719 s.
The host warnings merit attention in both builds. The 60 and 61 processes
used 170.391 s and 170.625 s of CPU time respectively.

The wide plot increases pixel count. The hypothesis was that avoiding a Qt
call per pixel could offset the larger render check. Three alternating pairs
in one warm pinned Windows GUI process used the same synthetic contour and
chart, the same predicates and every pixel. Scalar scans took 1.3238, 1.2443
and 1.2107 s. RGBA buffer scans took 0.0158, 0.0119 and 0.0128 s. All six
found 36,845 blue and 41,487 teal contour pixels and 4,667 chart pixels.
The retained check uses the host's NumPy. These are local scan timings only.
The initial whole-host comparison was discarded because the source set
changed before the supervisor verified its receipt. No end-to-end speedup
is inferred. Radiation, spatial workloads, parallelism, thresholds, baseline
and both configurations are unchanged. The new UI checks share each existing
installed-host process.

## WP-19 release candidate

The passing main Foundation run took 629 seconds from first job start to gate
finish. The unit job took 106 seconds, the dependent Debug job took 495 seconds
and the gate took 23 seconds. Embree overlapped that path for 502 seconds. Debug
used three acceptance workers with a cold download cache. Radiation was the
longest Debug stage at 224.329 seconds. The preceding passing PR used a warm
cache and took 779 seconds overall, with 325.160 seconds in Debug radiation.
The different cache states and shared runner noise limit the comparison.
[Main run](https://github.com/BoredZigZag/freecad-space-thermal/actions/runs/46189986335).
[PR run](https://github.com/BoredZigZag/freecad-space-thermal/actions/runs/46188802347).

The trial removed repeated string construction and ordered-map lookups during
radiation patch assembly. Three alternating pairs used the same local MSVC
Debug build, Visual Studio generator, frozen plate sizes and seeds, and all
scaling refinements. All non-timing output except measured peak memory matched.
The million-facet build median went from 32.628 s (31.782–37.475) to 33.315 s
(32.073–33.758). One pair improved and two slowed. The change was reverted and
the passing CI baseline retained. The release workflow builds and exercises
assets in parallel with Foundation on relevant pull requests and release
branches. It adds a runner job while leaving the Foundation job dependencies
and both build configurations in place.

## WP-17 portable missions

The latest passing pre-change Foundation run took 767 seconds from first job
start to gate finish. The unit job took 83 seconds, the dependent Debug job took
653 seconds and the gate took 26 seconds. The overlapping Embree job took 633
seconds. Debug used three acceptance workers and a warm download cache.
Radiation was its longest configured stage at 308.031 seconds. The three
million-facet BVH builds accounted for 123.67 seconds of its reported build
time. The preceding passing main run measured 304.484 seconds for Debug
radiation. The subsequent main run's Release MCP acceptance failed.
[Passing candidate](https://github.com/BoredZigZag/freecad-space-thermal/actions/runs/46160611720).
[Passing main](https://github.com/BoredZigZag/freecad-space-thermal/actions/runs/46159091106).
[Subsequent main run](https://github.com/BoredZigZag/freecad-space-thermal/actions/runs/46168380200).

The experiment reused triangle areas from validation while building the diffuse
patch inventory. Three alternating local MSVC Debug pairs held the scene, seed,
compiler settings and all three scaling refinements fixed. The 99,856-facet
build median went from 2.719 s (2.643–2.759) to 2.624 s (2.611–2.687).
The million-facet median went from 32.164 s (30.105–42.993) to 31.045 s
(29.417–31.810). The raw hit rows and non-timing outputs matched. Both ranges
overlapped and one million-facet pair ran slower with area reuse. The trial was
reverted. The fixed ensemble, scaling repetitions and passing baseline are retained.

## WP-15 host startup experiment

The warm pre-change Foundation run took 770 seconds from the first job start to
the gate finish. The unit job took 112 seconds, the dependent Debug job took 631
seconds, and the aggregate took 24 seconds. Debug radiation was the longest
configured stage at 307.250 seconds. The preceding warm run recorded 211.547
seconds, the same 208 processes and nearly identical peak job memory. Debug
radiation CPU time rose from 210.313 to 304.531 seconds. The two commits changed
neither the engine nor the verification workflow. Debug host acceptance also
warned at 191.391 seconds against the retained baseline of 94.5 seconds. The
radiation workload and both verification worker budgets stay fixed.
[Pre-change warm run](https://github.com/BoredZigZag/freecad-space-thermal/actions/runs/46101138723).
[Preceding warm run](https://github.com/BoredZigZag/freecad-space-thermal/actions/runs/46099457833).

The experiment tests whether removing duplicate FreeCADCmd startup can offset
the new GUI work on the Debug path. Both Windows drivers still verify and
provision the pinned asset and exercise their own worker in the full GUI
acceptance process. The dedicated host job executes the standalone document and
geometry smoke. P0 reuses the existing Windows GUI and MCP acceptance stages.
Three alternating local Windows pairs used the same Python, pinned host and warm
unpacked asset. Provisioning plus the standalone command took a median 8.078
seconds (7.984–8.156). Provisioning alone took 5.375 seconds (5.172–5.422).
This measures duplicate startup overhead. The retained CI baseline remains
tied to its existing passing candidate.

A local Release trial completed the full GUI case list and wrote the P0 receipt,
then reached the process deadline during DLL shutdown. That trial retains a
failed supervisor verdict. The isolated Windows test macro now exits after
closing the final receipt and returning the actual test outcome.

Both Windows configurations retain all existing acceptance cases, fixed seeds,
sample counts, scaling sizes and numerical tolerances. This change does not create
a smaller qualification tier or move required acceptance to a scheduled workflow.

`tools/verify.py --preset windows-release --jobs 2` runs compilation and installation
before scheduling a bounded number of independent acceptance processes.
Debug uses three workers and Release two, following the paired comparison below. Historical stage
costs prioritize long work so expensive application tests do not form a late tail;
estimates only change order and never remove new or existing work. Each stage receives
its own temporary directory. The SUNDIALS numerical checkpoint and IDA reference
preparation serialize access to shared downloads. Numerical libraries remain
single-threaded; `--tier full` serializes acceptance. Hosted timing observations
under this schedule are not frozen-hardware performance qualification.

The full Python unit suite runs once in the Foundation workflow. Its bounded JSON
receipt records candidate, coverage-manifest and actual source hashes. Debug and
Release consume that artifact from the same run and reject missing, duplicate,
failed, stale or substituted evidence. Publication checks independently retain the
privacy, gate, validation-boundary and CI/cache adversarial regressions, followed
by the complete outgoing-history scan. Local verification runs units directly
unless an explicit matching receipt is supplied.

The driver asks CTest for its complete configured inventory. Every thermal and
radiation invocation must match an acceptance-owned executable, case argument and
fixture exactly; an additional or changed CTest invocation fails verification.
The acceptance scripts execute these cases and retain their existing metrics and
binary/source bindings. CTest itself executes the two remaining native smoke
cases. No prior pass verdict is cached.

MSVC package probes retain two MSBuild projects. A separate resumed experiment
uses four compiler processes per Embree and OCCT project, with two for the other
packages. The isolated OCCT comparison below supports retaining four, with its higher
CPU and committed-memory cost recorded.
The compiler budget is explicit and recorded with each report. The measured Ninja experiment did not establish a gain and was not
adopted; the original package configuration, full build, install and fresh
installed-consumer checks remain. Numerical prototype build directories are stable per checkout and
configuration, while each attempt keeps its own installed runtime and evidence.
Superseded PR workflows cancel automatically. Main/release runs are retained, and
lightweight workflows no longer duplicate feature-branch push and PR events.

## Publication privacy and cache contents (TST-021)

Online caches contain only `.local/public-download-cache/wheels` and `objects`.
The cache validator admits pristine public distributions whose actual bytes match
reviewed upstream SHA-256 locks; original license notices and attribution remain
unchanged. Standalone wheel filenames must also match the locked package/version.
Public source, compiler, FreeCAD and reference-runtime archives use digest-only
object names and locked sizes where declared. These are upstream distribution
copies, not locally built packages or engineering inputs.

`tools/cache_downloads.py prepare --lock ci/requirements.lock` validates every
restored file before copying archives or resolving wheels. Installation uses the
validated wheelhouse offline with hash checking. A complete hit requires no package
index requests. A miss downloads only hash-locked wheels. `seal` checks actual
outgoing files immediately before the separate cache-save action. An unexpected
file, nested directory, link/reparse point, altered object, wrong wheel pin or
hash mismatch fails closed with category-only diagnostics.

Cache keys include all distribution locks, relevant source/runtime profiles, the
publication policy and validator implementation. There are no fallback keys and
no implicit post-job pip-cache upload. Raw build trees, locally generated native
binaries, debug paths, logs, reports, correspondence and model inputs never enter
this cache. General publication scanning still rejects uninspected binary/media
uploads. Authorized originals and existing restricted evidence remain local.

Unattended regressions in `tests/test_ci_performance.py` exercise concurrency
bounds, shared-resource serialization, native-coverage substitution, stale unit
receipts, corrupted/unlisted cache content and workflow clearance bypasses.
They belong to both the unit manifest and Publication security scope. Planning,
workflow, exact-file and outgoing-history checks remain required. Cache misses,
performance measurements and candidate receipts must never be treated as a
permission to bypass these checks.

`verification.json` records wall time, worker count, relative stage starts,
local-versus-receipt unit execution and cold/warm/unknown download-cache state.
Package reports include generator, project/compiler worker counts and configure/build/install/consumer
timings. Thermal acceptance records per-case durations so the next solver-test
bottleneck can be identified without rerunning it merely to add instrumentation.
Raw compiler output and environment values remain local.

## Continue the improvement loop

WP-17 reviewed passing Foundation run 41504031306. The Debug verification job
finished after 619 seconds and Embree finished after 723 seconds, on overlapping
paths into the 165-second Foundation gate. Debug radiation was the longest
verification stage at 321.4 seconds. Spatial discretization and host acceptance
also warned against the baseline. The current verification reports record cold
download caches and the baseline records warm caches, so these are diagnostic
observations rather than equivalent measurements. Embree used two build workers
and four compiler workers on four logical CPUs.

The tested hypothesis was that small radiation source patches could reuse their
sample basis vectors within each trace row. Five alternating local MSVC Debug
pairs used the same scene sizes, seed and 65,536 rays per patch, with no build
or download inside the timing. Every raw hit row was identical. Median
wall seconds for plates were 0.453 to 0.375 (ranges 0.422–0.454 and
0.360–0.390). Spheres measured 2.172 to 2.140 (2.156–2.625 and
1.907–3.156) and cube measured 2.984 to 2.922 (2.765–4.422 and
2.250–3.781). The latter ranges overlap and establish no gain. The change
keeps the fixed ensemble, large-facet scaling cases and original baseline.

Every feature or verification PR should inspect the current timing summary and
GitHub job critical path before adding more work. Treat feedback time as an
engineering constraint throughout the project, not a one-time cleanup. The working
target is full Foundation feedback within ten minutes on a warm hosted run while
retaining all required coverage; this is an improvement target, not a product
performance qualification or a reason to relax acceptance.

1. Inspect `ci-performance.json` in the `foundation-handoff` artifact. Identify the
   longest stage and distinguish its execution time from job setup, queueing,
   cache transfer and the aggregate gate. Include runner minutes when evaluating
   extra jobs; wall-time improvements can increase compute cost.
2. State one measurable hypothesis. Prefer reducing repeated work, data movement
   and construction before adding concurrency. Preserve fixed seeds, sample
   counts, scaling repetitions, criteria, assertions and both configurations.
3. Measure equivalent workloads before/after. Record candidate/run, configuration,
   toolchain/generator, worker count, cache state and coverage. Compare cold with
   cold and warm with warm. Repeat a noisy microbenchmark or collect matched
   hosted samples when the result is borderline; use medians/ranges rather than
   selecting the fastest attempt. Do not rerun passing suites without a concrete
   measurement question.
4. Run unattended correctness and evidence-substitution checks. An improvement
   must preserve results and reduce the actual critical path, not just make one
   small test faster. Retain failed/neutral experiments and explain the decision
   to keep or revert them in sanitized PR evidence.
5. Update this evidence ledger and the plan as the bottleneck moves. Refresh
   `ci/ci-performance-baseline.json` only from an identified passing run after
   review. Never overwrite it automatically or raise a baseline to hide a
   regression. New test cases may be added; loss of a baseline case fails the
   comparison until an explicit scope decision changes the contract.

The aggregate gate runs `tools/summarize_ci_performance.py` on its current-run
passing verification and dependency reports. It verifies candidate identity, all
current cases, retention of baseline cases, dependency source identities and the
frozen radiation fixture/ensemble/scaling workload. It rejects incomplete,
substituted, nonfinite or incompatible evidence. Adding native correctness
regressions does not change the frozen statistical workload.

Timing increases over 20% and at least 60 seconds are marked `investigate` in the
scalar summary. Shared-runner timing alone does not fail physics acceptance;
coverage/workload/identity failures do fail the gate. Investigate material timing
warnings during PR work and document their disposition. Cache-state differences
are recorded so a cold/warm comparison cannot silently become a causal claim.

## Account/status follow-up timing review

The latest pre-follow-up [passing run 41371592543](https://github.com/BoredZigZag/freecad-space-thermal/actions/runs/41371592543)
tested `82f5390` with warm public-download caches and retained all 394 checks per
Windows configuration. Full Foundation feedback took 10m59s. Embree was the
critical job: 589.562s versus the retained baseline's 338.813s (+74.0%), including
563.578s of compilation and 2212.750 process-tree CPU seconds. The generator,
two project workers, four compiler workers, pinned source and four logical CPUs
are unchanged. Debug's driver was 419.219s versus 414.500s; Release was 170.422s
versus 251.766s. No other timing warning was emitted.

Hypothesis: hosted resource variation dominates this isolated Embree slowdown,
consistent with the retained slower observations above. Comparing source,
configuration, stage timings and job critical paths found no new workload or
budget change in the documentation-only candidate. This observation is not a
matched performance experiment and does not establish the cause. Retain the
warning and passing baseline; the next ordinary candidate supplies another
unattended sample. The account rename changes publication-policy version/hash,
so its cache keys become cold and total times need separate interpretation.
No coverage, numerical criteria or measured baseline is relaxed by this follow-up.

The [first account/status follow-up run 41382734838](https://github.com/BoredZigZag/freecad-space-thermal/actions/runs/41382734838)
retained the full workload but failed WP055-AUDIT-001/002 because a username-link
edit changed the hash-pinned historical WP-02 evidence. Restore that file's exact
original bytes, including its historical public URL; do not refresh its baseline
hash or weaken the audit. All other Release cases passed. Retain this failed
attempt alongside the corrected candidate; it is not eligible as a timing baseline.

## Measured experiments

| Experiment | Evidence | Outcome |
|---|---|---|
| Original sequential workflow | [Main run](https://github.com/BoredZigZag/freecad-space-thermal/actions/runs/41252470867) | Full CI 19m 44s; Debug driver 18m 17s; Release driver 8m 04s. |
| Shared units, native deduplication, bounded acceptance | [PR baseline](https://github.com/BoredZigZag/freecad-space-thermal/actions/runs/41343113138) | Cold full CI 15m 58s; Debug driver 12m 47s; Release driver 4m 19s; all checks passed. The original cold baseline remains in this ledger and Git history. This is not a controlled hardware comparison. |
| Canonical index sorting and construction-only BVH geometry | Local synthetic one-million-facet diagnostic pair | Debug construction 112.1s to 30.4s; all non-timing rows and storage accounting matched. All three independent CI scaling builds remain required. Hosted confirmation accompanies the PR. |
| Allocation-free BVH traversal stack | Local three-refinement diagnostic pairs | Trace time 1.83s to 1.13s at 99,856 facets and 1.97s to 1.35s at one million facets; all non-timing results matched. |
| Four-worker Ninja package build | Complete local pinned Embree build/install/consumer | Passed in 600s; no established gain over the hosted baseline. Incremental migration also exposed compiler-cache handling costs. Reverted the migration and retained package-phase timing instrumentation for future diagnosis. |
| Optimized BVH, timing-prioritized scheduling and continuous comparisons | [Passing warm run](https://github.com/BoredZigZag/freecad-space-thermal/actions/runs/41350452498), commit `ac3003d` | Full CI 12m 45s; Debug driver 9m 53s; Release driver 4m 14s; Debug radiation 5m 13s. All required checks passed, with 391 records per configuration. The prior run was cold, so total runtime differences include cache effects. |
| Three Debug acceptance workers | [Passing warm run](https://github.com/BoredZigZag/freecad-space-thermal/actions/runs/41355909563), commit `35cdeb5` | Full CI 11m 02s; Debug driver 407.015s versus the warm reference's 578.078s (29.6% shorter). Embree became the critical path. Aggregate job duration 2,690s. |
| Thermal residual allocation removal and four-compiler Embree | [Passing warm run](https://github.com/BoredZigZag/freecad-space-thermal/actions/runs/41356914583), commit `f44ab6b` | Full CI 8m 58s; Debug driver 351.812s; Release 254.500s. Embree build 321.860s versus 573.719s in the prior run; all package consumers passed. Aggregate job duration 2,331s, 13.3% less than the prior run. OCCT and the Debug tail now dominate. |
| Invariant ray cache, final checkpoint hashing and native compiler parallelism | [Passing warm run](https://github.com/BoredZigZag/freecad-space-thermal/actions/runs/41357834232), commit `7072a4d` | Full CI 11m 03s; Debug 413.781s; Release 203.625s; all 391 records per configuration passed. Embree's unchanged four-compiler build took 566.484s, while OCCT's unchanged two-compiler build took 228.062s. Aggregate job duration 2,420s. Retain this slower sample; resource telemetry and repetitions are needed before causal hosted-time claims. |
| Aggregate process-tree resource evidence | [Passing warm run](https://github.com/BoredZigZag/freecad-space-thermal/actions/runs/41359314196), commit `d94fd6f` | Full CI 10m 13s; Debug 373.407s; Release 163.484s; all 393 records per configuration passed. Embree build 503.953s / 1,974.453 CPU seconds / 2.207 GB peak job commit; OCCT build 317.015s / 728.422 CPU seconds / 1.516 GB peak job commit. All measured runners reported four logical CPUs. Aggregate job duration 2,390s. Initial accounting profile `windows-job-v1`; later comparisons isolate reusable MSBuild workers explicitly. |
| Bounded row cache and isolated accounting V2 | [Passing warm run](https://github.com/BoredZigZag/freecad-space-thermal/actions/runs/41362070826), commit `8ad7ee1` | Full CI 7m 51s; Debug 252.032s with three workers; Release 231.578s with two; all 393 records per configuration passed. Embree build 379.657s / 1,495.125 CPU seconds; OCCT build 308.016s / 731.828 CPU seconds / 1.515 GB peak job commit. Aggregate job duration 2,194s. Shared-runner variation remains substantial; this is the V2 reference for the next budget trial. |

The BVH change sorts indices rather than large optical facet records, detects
duplicate IDs in canonical order, and computes bounds/centroids once per facet.
Scratch geometry is released after construction. Canonical order, split/tie rules,
sample streams, strict floating point and Debug checking remain intact. Flat-scan
intersection/ignore/tie regressions and the complete existing statistical campaign
verify behavior. Traversal uses a bounded stack instead of allocating for each ray;
the median tree and two-million-facet limit keep depth below 20, with a defensive
capacity check. Never report these synthetic diagnostic timings as frozen-hardware
product performance qualification.

## Resumed experiments and next work

Optimization resumed after the passing documentation checkpoint `1156dff` in
[run 41352210980](https://github.com/BoredZigZag/freecad-space-thermal/actions/runs/41352210980):
full CI 12m 13s, Debug 578.078s and Release 206.406s, both warm with two workers.
That intermediate baseline referenced the passing run with unchanged workload
and case retention; the final refreshed baseline is recorded below. The original cold run remains recorded above.

The first resumed experiment sets Debug to three acceptance workers and leaves
Release at two. Debug passed in 407.015s versus 578.078s (29.6% shorter), retaining
all 391 records. [The complete run](https://github.com/BoredZigZag/freecad-space-thermal/actions/runs/41355909563)
passed in 11m 02s, with Embree now limiting the critical path. Stage durations
stayed comparable while long stages overlapped.
The full qualification tier remains serial. Before retaining it, compare complete
warm hosted runs, correctness, contention and runner cost against the identified
two-worker reference.

The next experiment removes unused derivative-matrix allocations from thermal
residual probes and transient line-search callbacks. A local sequential Debug
pair passed the same two-node, heater and checkpoint tests in 12.64/27.28/53.71s
versus 14.59/31.50/64.10s before (13-16% shorter). Exact residual/linearization
balance parity is checked for all three storage modes. Integration tolerances,
step/event algorithms, callback invocation order, energy checks and Debug runtime
checking remain unchanged. A separate complete heater-output pair matched every sample, event, all 26,688
step records, energy budgets and checkpoint bytes exactly, with identical solver
evaluation counters. The complete hosted run passed as recorded in the ledger.

Embree's warm build phase alone took 579.797s in the reference. Its largest
MSBuild project is capped at two compiler processes. Test a four-compiler budget
for Embree with the same full source/options/generator and installed consumer;
leave other packages at two. This avoids repeating the neutral Ninja migration.
The full hosted run passed and its substantial build-time/runner-time reduction
supports retaining four Embree compiler workers. Subsequent process-tree resource evidence records the CPU and committed-memory
cost; review it before increasing budgets further. Never infer a gain
from an incremental local rebuild.

The geometry/checkpoint/native-build candidates passed complete hosted verification
as recorded above. Local controlled pairs support their execution-time changes;
the slower aggregate sample is retained rather than discarded:

- Cache invariant triangle edge vectors and the exact scale-relative determinant
  cutoff used by intersection. Paired Debug traces at 65,536 samples shortened
  from 0.462/3.248/2.883s to 0.379/2.313/1.895s for plates/cube/spheres, with all
  non-timing hit rows identical. The cache adds 56 bytes per facet plus fixed
  container overhead, explicitly included in `storage_bytes`; the unchanged
  2,048-byte-per-facet limit and peak-working-set evidence still apply. Preserve
  near-parallel rejection and nearest/ignore/tie behavior.
- Keep each last-committed checkpoint snapshot but serialize/hash it once before
  synchronous return. Both successful and partial-failure results retain sealed,
  resumable checkpoints. The heater acceptance shortened from 27.31s to 23.58s
  after the allocation change. Resource-failure restart/tamper regressions cover
  checkpoints returned after accepted steps; existing energy/event failures remain.
- Compile native MSVC targets with two compiler processes per project alongside
  the existing two-project limit. A matched clean Debug core build shortened from
  15.15s to 9.10s. Strict floating point, assertions and Debug runtime checks remain.
  Judge the full clean hosted build, rather than incremental build time.

The retained implementation replaces the eager per-facet ray cache with bounded per-row
scratch. A row preloads geometry when the mesh fits its 512 slots; larger meshes
cache only visited facets and evict by slot. Rows own their scratch, so concurrent
rows never mutate the mesh. Native cached/uncached comparisons force eviction and
retain every integer result. At one million facets the new cache replaces
56,000,032 extra retained bytes with 32,768 bytes of fixed scratch, which remains
included in `storage_bytes`. Both-order diagnostic pairs retained exact raw rows;
construction stayed about 28-30s and peak working set fell by about 56 MB. Dense
trace timings remain close to the eager cache. Complete hosted verification passed; do not claim the small construction differences as a controlled win.

The first local OCCT budget pair passed both full builds/consumers but is
**inconclusive**: CPU/process totals differed unexpectedly and another local build
overlapped part of the experiment. Do not use that pair to justify a gain. Repeat
fresh builds with four-CPU affinity and an isolated MSBuild worker pool, in reversed
order, with no concurrent local compiler work.

The four-worker Debug/OCCT trial passed all 393 records in
[run 41363285933](https://github.com/BoredZigZag/freecad-space-thermal/actions/runs/41363285933),
commit `25c406c`: full CI 10m 28s, Debug 425.610s, Release 164.250s, aggregate
job duration 2,499s. OCCT build took 292.047s / 1,129.703 CPU seconds / 1.730 GB
peak job commit. The slower unchanged stages demonstrate runner variation;
comparing this against the earlier 7m 51s run alone cannot settle Debug's budget.

An isolated local OCCT comparison, reversed to four then two compilers with four
logical CPUs and V2 accounting, passed both fresh full builds/install/consumers.
Total elapsed time was 274.361s versus 339.676s (19.2% shorter); CPU time was
941.031s versus 702.953s and peak job commit 1.449 GB versus 0.901 GB. Retain four
for its measured elapsed-time reduction, recording the higher resource cost.
This does not establish the same percentage gain on shared hosted hardware.

### Paired Debug worker measurement

Dispatch the existing Foundation workflow with `benchmark_workers=true`; the
input defaults to false, so ordinary PR checks still execute one full driver per
configuration. For example:

```text
gh workflow run ci.yml --repo BoredZigZag/freecad-space-thermal --ref codex/accelerate-ci -f benchmark_workers=true
```

The Debug job performs one complete calibration, then an ABBA comparison of
three/four workers on that same runner. All five attempts repeat every acceptance
case, fixed seed, sample count and scaling repetition, and reuse only the approved
current-run, source-bound unit receipt. The final attempt uses the configured
budget. Candidate/source changes, missing cases, mixed CPU counts, invalid resource
records or any failed attempt fail the benchmark. Each attempt has a 20-minute
deadline and the whole job a 60-minute deadline. Raw subprocess output stays local.

The `worker-benchmark` artifact contains five bounded verification JSON reports
and `summary.json`, cleared individually immediately before upload. Summaries
compare acceptance spans after calibration, retain both samples per budget and
report medians, per-stage durations, CPU and peak committed memory. Preparation
still runs on each attempt but is excluded from the acceptance comparison.
Benchmark reports carry `run_mode=worker-benchmark`; the aggregate marks them
`baseline_eligible=false`. Never refresh an ordinary clean-run baseline from
these repeated incremental-build timings. The current inventory is 369 unit cases
plus 25 driver records (394 per configuration).

Cache link validation also checks `lstat` metadata for missing targets, rejecting
dangling symlinks and junctions before copying. The validator change deliberately
invalidates the previous cache identity: the first new run is cold; collect a
subsequent ordinary warm run before refreshing the timing baseline.

The [completed paired run](https://github.com/BoredZigZag/freecad-space-thermal/actions/runs/41367494887)
passed all five attempts at `65b164a`, each with 394 records on four logical CPUs.
The four-worker acceptance samples were 352.594/343.046s; the three-worker samples
321.609/320.641s. Medians were 347.820s versus 321.125s: four was 8.3% slower.
Mean acceptance CPU consumption was 1,147.930 versus 990.797 seconds, about 15.9%
higher with four. Return Debug to three. Radiation remained the acceptance tail;
this paired result supports the decision without treating separate runner timings
as causal evidence. All seeds, samples and scaling repetitions remained intact.

The ordinary first run after the cache fix also passed all 394 records per
configuration: [cold run 41367427888](https://github.com/BoredZigZag/freecad-space-thermal/actions/runs/41367427888),
8m 16s overall, Debug 287.484s, Release 235.016s, aggregate job duration 2,278s.
It used the previous four-worker Debug budget; retain that context.

Next work, in order:

1. Retain three Debug workers. Reopen this budget only after a workload/toolchain
   change or a new hypothesis; use the opt-in paired workflow rather than comparing
   unrelated fast/slow runners.
2. Use the final warm baseline below for ongoing comparisons. Refresh it only
   deliberately after a passing ordinary run; retain prior cold/warm and neutral
   evidence, never the fastest selected seed.
3. Investigate Embree's remaining compilation cost before further concurrency.
   A local standard-header PCH prototype initially omitted upstream `platform.h`
   initialization and was stopped without a performance claim. The corrected
   header-first prototype passed its fresh full build/install/consumer, checked
   invalid-PCH diagnostics and clean installed interfaces, but took 629.847s
   versus 619.017s for the control with four-CPU affinity; build peak job commit
   increased from 2.684 GB to 2.858 GB. Do not adopt this neutral/slower candidate.
   Both local overlays and raw logs stay local; no PCH source changes are shipped.
4. Profile per-case thermal/radiation costs as they move. Preserve exact results,
   all energy/event/restart criteria, memory limits and strict Debug checks.

Verification command stages, package phases and the aggregate `ci-performance.json`
now add CPU seconds, peak per-process and aggregate job
committed-memory bytes, and total process count. These are kernel-maintained job
counters, including already exited descendants; they are not sampled process
lists. See Microsoft's [job accounting](https://learn.microsoft.com/en-us/windows/win32/api/winnt/ns-winnt-jobobject_basic_accounting_information)
and [memory counters](https://learn.microsoft.com/en-us/windows/win32/api/winnt/ns-winnt-jobobject_extended_limit_information).
Committed memory differs from the radiation subject's peak working set; do not
present either as reference-hardware qualification or conflate them. CPU seconds
divided by phase wall time indicates average CPU parallelism, not elapsed time.

Each phase runs in a fresh Windows job, assigned before resuming the tool so its
children cannot escape accounting. Profile `windows-job-v2` also forces
`MSBUILDDISABLENODEREUSE=1`: an existing MSBuild worker can otherwise execute work
outside the new process tree or retain another stage's temporary directory.
See the [MSBuild guidance](https://github.com/dotnet/msbuild/blob/main/documentation/wiki/MSBuild-Tips-%26-Tricks.md)
and [upstream reuse issue](https://github.com/dotnet/msbuild/issues/13594).
The setting applies to explicit and inherited environments and is tested
unattended. Extra process startup is included in the measured wall time. V1 and V2
resource profiles remain distinct; do not mix their CPU totals as a causal pair.
External pre-existing system services are outside owned-tree accounting. No CPU/memory/process-count limit is added.
Closing the job terminates its remaining descendants, including timeout cleanup;
command outcomes and every installed consumer still determine acceptance.
Regression tests prove exited-child accounting, nested worker containment, owned-tree timeout cleanup, and
numeric-only allowlists. The aggregate requires all six valid phase records,
reviewed generator and bounded project/compiler counts. Missing metadata, private
identity fields, nonfinite or impossible values fail the summary. Earlier baseline
scalar totals remain compatible.
Only fixed stage/phase names, numeric totals and logical CPU counts enter these
new public fields. The small direct engine-identity probe keeps its existing
bounded evidence. Process
identities, executable/command paths, environment and raw logs remain local.

Radiation reports now retain native-case and ensemble build/trace scalar timings
to locate the next dominant cost without repeating the fixed campaign just to
add instrumentation. Required seeds, repetitions and assertions remain intact.

Raw diagnostics and usage-account metadata remain local. Only existing sanitized
scalar reports and reviewed source/documentation are published under TST-021.

## Final ordinary checkpoint

[Run 41370540527](https://github.com/BoredZigZag/freecad-space-thermal/actions/runs/41370540527),
commit `e52197d`, passed every required check with warm caches and 394 records per
configuration. Full workflow: 9m 34s; Debug: 414.500s with three workers; Release:
251.766s with two; aggregate job duration: 2,322s. This ordinary run deliberately
refreshes `ci/ci-performance-baseline.json`, retaining the frozen statistical
workload and all historical cases. It is neither a benchmark-mode incremental
sample nor the fastest selected hosted run. The original main run was 19m 44s;
the observed full-workflow reduction is about 51.5%, with shared-runner variation
and source/coverage differences documented throughout this ledger.


## WP-16 spatial profile and largest-job experiment

Inspected passing [run 41385073610](https://github.com/BoredZigZag/freecad-space-thermal/actions/runs/41385073610),
its exact `foundation-handoff/ci-performance.json`, configured stage estimates and
job critical path before adding spatial acceptance. The Embree job was the
critical path at 525 seconds; cache state is preserved per configuration in the
[scalar evidence](../plans/evidence/WP-16-ci-performance.json), rather than treating
the current cold and recorded warm driver observations as equivalent.

Hypothesis: reducing Embree compiler workers from four to three per project could
reduce oversubscription. Four fresh full build/install/installed-consumer runs
used the same locked source/options, two MSBuild projects, MSVC 19.31, Windows,
warm source downloads and cold object trees, in order 4/3/3/4. Build times were
531.125/530.156/543.218/591.391 seconds. Medians were 536.687 seconds for three
workers and 561.258 for four, with overlapping ranges. Every consumer passed.

Retain four workers: native verification overlapped locally and this machine has
12 logical CPUs versus the four-CPU hosted profile, so these observations do not
establish a hosted critical-path improvement. The neutral/inconclusive experiment
is retained with phase/CPU/committed-memory scalars; raw logs and all generated
source/build/install/consumer trees remain local. The passing baseline, numerical
criteria, fixed ensembles, scaling repetitions and required work stay unchanged.

WP-16 adds a fresh native acceptance stage to both existing configurations and
binds it into the aggregate gate and exact-file publication clearance. Mesh
mappings and boundary-owner indexes are constructed once rather than reparsed or
rescanned per element/assignment. This avoids introducing quadratic preparation
work; no verdicts or numerical results are cached. Hosted timings remain the
authoritative evidence for any later concurrency change.

## WP-16 CAD and confined-native extension

Before this extension, inspected the latest passing
[run 41473313117](https://github.com/BoredZigZag/freecad-space-thermal/actions/runs/41473313117)
at `5947327`, including its exact Foundation performance artifact, configured
stage estimates and job critical path. Embree remained the largest job, about
644 seconds; package time was 589.437s and build time 558.422s, versus the passing
baseline's 338.813s package time. The warning remains open. CPU time increased
from 1248.531s to 2196.422s with the same locked source/options, MSVC 19.44.35229,
runner image, four logical CPUs, two project workers and four compiler workers.
This is evidence to investigate, without establishing its cause or qualifying a
concurrency change. The earlier matched 4/3/3/4 experiment remains inconclusive;
the passing baseline and compiler budget stay unchanged.

The new large generated CAD case exposed repeated whole-model validation in
`Session.save`: one snapshot per projected entity. Hypothesis: validating one
snapshot and indexing its entities removes that repeated work while preserving
every entity comparison. Before the change, the large-case save was interrupted
after more than two minutes in that path; this is a censored failed experiment,
not a completed timing sample. After the change, the complete installed-host
payload, including the same fine CAD mesh, native solve, save/reopen and actual
dialog, passed in about 80 seconds locally. This comparison establishes removal
of repeated validation and functional completion, not a matched hosted speedup.
The exact hosted stage/CPU summaries remain authoritative. Raw host files,
mesher output, process logs and operational databases remain local.

Confined-native acceptance deliberately reruns every configured native test
under a fresh zero-capability AppContainer. It preserves the existing native
inventory, Debug/Release behavior, fixed ensembles and all numerical criteria.
The five-second network probe uses live positive controls, rather than waiting
for the platform's substantially longer default TCP timeout. No successful
verdict is cached. Both new and existing publication checks remain required.
The first complete Debug driver passed 411 records but exposed an avoidable
late tail: the new confined-native stage had no timing in the older baseline,
so its implicit zero estimate put it last. Unknown stages now receive the
largest estimate among active known stages, after equally expensive known work.
Obsolete estimates do not inflate this fallback. Every stage still executes
exactly once; the passing baseline and worker budgets remain unchanged.
## WP-16 CAD face contacts

The passing Foundation run 46103930121 used cold download caches. Debug and
Release drivers took 484.359 s with three acceptance workers and 266.797 s with
two. The hosted critical path went through the 128 s unit job, the 601 s Debug
job and the 25 s Foundation gate. Radiation was the longest Debug acceptance
stage at 245.109 s. Host acceptance took 194.672 s and spatial discretization
took 197.547 s. The separate Embree job took 627 s. These observations include
a different workload and cache state from the passing baseline.
[Passing Foundation run](https://github.com/BoredZigZag/freecad-space-thermal/actions/runs/46103930121)

A fixed-duration replay kept the configured worker counts and SUNDIALS
serialization. A hypothetical 20% reduction to the longest stage moved the
Debug acceptance span from 440.312 s to 438.852 s with the configured order.
Dispatch by observed stage time modeled 426.655 s, or 409.593 s with that
reduction. Release modeled 200.937 s in the configured order and 200.312 s in
observed duration order. These replays exclude preparation and contention.
Retain the configured order and passing baseline pending matched hosted trials.

The next passing run, 46159091106 on main, also used cold caches. The critical
path went through the 95 s unit job, the 633 s Debug job and the 21 s Foundation
gate. Debug and Release drivers took 570.563 s and 307.110 s. Debug radiation
took 304.484 s. All four Debug scheduling scenarios modeled 523.625 s because
the serialized SUNDIALS stages determined the tail. This second observation
does not establish a gain from changing the dispatch order.
[Passing main-branch run](https://github.com/BoredZigZag/freecad-space-thermal/actions/runs/46159091106)

The contact oracle reuses the existing pinned two-solid CAD mesh, adds one
small native solve and exercises the same dialog launch. It uses the existing
unit, host and publication stages and introduces no additional downloads or
mesher runs. Hosted stage timings include the new assertions.

## Native and interoperability closure

Passing run 46160611720 used warm download caches in both configurations.
The critical path went through the 83 s unit job, the 653 s Debug job and the
26 s Foundation gate. Debug and Release drivers took 574.109 s with three
acceptance workers and 291.781 s with two. The largest Debug acceptance stage
was radiation at 308.031 s. Planning took 0.140 s in Debug and 0.125 s in Release.
[Passing Foundation run](https://github.com/BoredZigZag/freecad-space-thermal/actions/runs/46160611720)

A fixed-duration replay tested a hypothetical 20% reduction in Debug radiation
time while preserving the existing SUNDIALS serialization. Both configured
and observed-duration dispatch modeled 525.140 s. Both moved to 524.534 s with
the hypothetical reduction. The replay excludes contention and preparation.
The configured worker counts, stage order and passing baseline are retained.

Six alternating local pairs of 4,000 validations of the same loaded registers
measured medians of 22.003 microseconds for the earlier scope check and 58.087
microseconds with the new ownership checks. Ranges were 21.179–25.210 and
56.250–62.050 microseconds. Both accepted the revised register. The new
assertions run in the existing unit and planning stages with no additional
test stages or changes to solver coverage.

## WP-18 campaign acceptance

The latest passing Foundation checkpoint inspected before implementation was
[run 41539133726](https://github.com/BoredZigZag/freecad-space-thermal/actions/runs/41539133726).
The warm Debug driver took 566.172 s with three workers, and warm Release took
290.609 s with two. The Debug job was on the dependency critical path through
the unit receipt and gate. Its longest acceptance stage was radiation at
330.157 s, compared with 333.265 s in the baseline. The Embree probe took
647.031 s within a 699 s job. The warm Debug warning remains open. The workload
now also includes spatial discretization, so the baseline and latest driver
timings are observational.

Hypothesis: reordering the same acceptance stages using current stage times
could shorten the Debug tail. Simulating greedy dispatch with the configured
three Debug workers and the observed stage durations gave 517.235 s with
baseline estimates and 494.579 s with current estimates. The two-worker Release
simulation gave 219.375 s and 219.751 s. These are idealized replays of a single
observation with no contention or startup effects. Retain the existing order
policy, worker budgets and passing baseline until a matched hosted comparison.

The campaign replay runs inside the existing thermal stage, with source and
worker hashes and a required case verdict. CI publishes its case timing and
status through the existing exact-file preflight. Campaign snapshots, imported
observations, run data and HTML reports remain local.

Local Debug runs at a prototype solver setting of 1e-6 K took 28.656 and
28.859 s. At the existing transient smoke-test solver setting of 1e-5 K,
two runs took 12.484 and 11.469 s. All runs executed the same 18 fresh solves
and passed the same independent derivative, holdout, replay, provenance and
limit assertions. Retain the smoke-test setting for this new integration
case. The earlier timings are from sequential local runs on the same
prebuilt Windows Debug executable with no rebuild or download in either
sample. The hosted case timing is collected separately.

For WP-18 completion, [Foundation run 46175351587](https://github.com/BoredZigZag/freecad-space-thermal/actions/runs/46175351587)
reported cold download caches and drivers of 589.141 s in Debug with three
workers and 312.562 s in Release with two. Unit tests took 109 s, the critical
Debug job took 652 s, and the Foundation gate took 18 s. Debug radiation was
the largest acceptance stage at 319.266 s, followed by thermal at 259.219 s
and spatial discretization at 253.172 s. Embree took 460.437 s within its
overlapping 511 s job. The Debug warning compares a cold run with the warm
baseline and includes added spatial and host work.

A fixed-duration replay tested a 20% radiation-stage reduction and ordering by
the observed stage costs, keeping all work and the same shared SUNDIALS lock.
The configured and observed-cost Debug orders both modeled 536.438 s with
either radiation duration. The corresponding Release estimates were 242.172 s
and 242.704 s at observed durations and 240.548 s and 240.125 s at the reduced
duration. The replay holds contention and preparation outside its model. It did
not establish a shorter Debug critical path, so the scheduler and passing
baseline remain in place.

The expanded thermal case retains the 18 transient solves and adds seven
small steady solves. Reporting keeps temperature vectors only for requested
nodes and queries holdout rows after candidate selection. Acceptance still
checks the same transient tolerances and each thermal stage publishes only its
bounded verdict and timing.

## WP-20 spectral beam prototype

The latest passing [Foundation run 41550990460](https://github.com/BoredZigZag/freecad-space-thermal/actions/runs/41550990460)
reported cold download caches in both configurations. Debug verification was
on the dependency critical path after the unit receipt, with a 629 s job and
a 560.953 s driver using three workers. Radiation was its longest stage at
328.609 s. The overlapping Embree job took 612 s, including a 560.422 s
package probe. Its warning against the warm 338.813 s baseline remains open.
Release used two workers and took 294.906 s in the driver. Differences in
cache state, setup and workload limit direct comparison with the baseline.

Rejecting a triangle immediately when its first barycentric coordinate is
outside [0,1] should save work in the dominant Debug radiation stage. Five
alternating local pairs per geometry used the same prebuilt MSVC 19.31 Debug
configuration, one trace process, seed 1701 and 65,536 rays per patch. Trace
timings exclude construction, build and download. Every raw hit row matched.

| Geometry | Before median and range (s) | Early rejection median and range (s) |
|---|---:|---:|
| Plates | 0.419 (0.399–0.465) | 0.415 (0.385–0.460) |
| Spheres | 2.173 (2.126–2.471) | 1.946 (1.822–2.032) |
| Cube | 2.514 (2.437–2.595) | 2.230 (2.092–2.514) |

Plates showed no clear gain and cube ranges overlapped. The sphere workload
had a lower trace time in all five pairs. Retain the early rejection and
keep the same frozen workload, stage scheduling, worker budgets and passing
baseline. The microbenchmark measures local trace time.

Beam acceptance runs in the existing radiation stage and emits a single
required case verdict and scalar duration. TST-021 covers the exact
outgoing sources and summary. Raw ray inputs and reports, native binaries,
build trees and logs stay local.

## WP-20 boiling and capillary acceptance

The preceding [passing run 41960948357](https://github.com/BoredZigZag/freecad-space-thermal/actions/runs/41960948357)
verified commit `315f485`. The exact Foundation handoff recorded warm
Debug and Release drivers at 401.078 s with three workers and 269.875 s
with two. Debug radiation was its longest stage at 214.469 s. The older
main observation used cold caches, so the stage delta cannot isolate
the BVH change.

Embree was the critical path. Its job took 602 s and finished 45 s
after Debug, followed by a 20 s gate. The 557.562 s package probe
included 529.688 s compiling with Visual Studio 2022, two build workers
and four compiler workers on four logical CPUs. Compiler-phase CPU time
was 2091.922 s, about 3.95 CPU seconds per wall second. The warm baseline
records 338.813 s for the package and lacks phase resource measurements.
The warning remains open. The existing matched three/four-worker
experiment did not establish a hosted gain.

Tested whether configuration overhead could account for the time above
the ten-minute feedback target. Subtracting the entire 19.890 s Embree
configure phase from this run's 624 s job-and-gate path still leaves
about 604 s. This is a timing bound using unchanged job durations and
dependencies. It leaves the critical-path investigation focused on
compilation. The passing baseline and worker budgets remain in place.

The flow-boiling and capillary cases use scalar references and execute in
the existing thermal stage. Local Release acceptance recorded 0.063 s and
0.094 s for the two cases, respectively, after the build. Both configurations
retain the existing numerical coverage and exact-file publication checks.

## WP-20 transient follow-up

The latest [passing PR run 41962759575](https://github.com/BoredZigZag/freecad-space-thermal/actions/runs/41962759575)
verified `8dcf990`. Its exact handoff recorded warm Debug and Release
drivers at 569.594 s with three workers and 284.141 s with two. Debug was
on the critical path through the unit receipt and aggregate gate. Its
longest stage, radiation, took 315.875 s with 313.359 CPU seconds.
The preceding warm run recorded 214.469 s and 212.531 CPU seconds for
that stage. Both ran 208 processes and preserved the frozen ray workloads.
The observed difference was mostly CPU time within the stage. Hosted
runner variation and source differences limit causal attribution.
The overlapping Embree job took 643 s, including 570.813 s of compilation.

Tested whether updating acceptance priority estimates to the latest
warm measurements could shorten the Debug tail. Replaying each warm
workload independently with the configured worker counts and SUNDIALS
serialization gave the following idealized acceptance times.

| Profile | Current order (s) | Latest estimates (s) |
|---|---:|---:|
| Debug, `315f485` | 361.891 | 356.359 |
| Debug, `8dcf990` | 520.844 | 520.844 |
| Release, `315f485` | 202.984 | 202.999 |
| Release, `8dcf990` | 213.250 | 213.156 |

The small gain on the earlier Debug observation disappeared on the
longer workload. The replay preserves every case and models neither
setup nor contention. Keep the existing order, worker counts and
passing baseline. The transient verification cases use local scalar
references within the existing thermal stage, and the procedure tests
extend existing exchange cases.

## WP-20 connected-vessel acceptance

The [passing Foundation run 41964891138](https://github.com/BoredZigZag/freecad-space-thermal/actions/runs/41964891138)
verified `e74ec3e`. The exact handoff recorded cold Debug and Release
drivers of 415.344 s and 264.468 s using the configured three and two
acceptance workers. Debug radiation took 211.062 s, its longest stage.
The run's job-and-gate path took 658 s. Embree finished 46 s after Debug
and was the critical path. Its package probe took 577.985 s, including
546.000 s of compilation and 2,150.688 build CPU seconds.

Tested whether fuller CPU utilization during Embree compilation could
reach the ten-minute feedback target at the same amount of compiler
work. With four logical CPUs, the measured work has a best-case
parallel lower bound of 537.672 s, only 8.328 s below observed wall
time. This bound holds compiler work and other phases fixed and omits
host contention. The earlier warm observation and the latest cold
run cannot isolate cache or compiler effects. Retain the worker
settings and the passing baseline while compilation remains the
largest cost.

The network oracle runs as one additional required case within thermal
acceptance. It uses analytic saturation properties and an independent
SciPy trajectory, with no extra dependency setup or artifact upload.
The comparison retains the fixed radiation workloads and existing
publication checks in both configurations.

## WP-20 inertial links, property grids and project replay

The [passing Foundation run 42546398031](https://github.com/BoredZigZag/freecad-space-thermal/actions/runs/42546398031)
verified `50d837e`. Its warm Debug and Release driver times were
409.687 s and 282.984 s with three and two acceptance workers,
respectively. Debug radiation and Release host acceptance were their
longest stages. Embree's package probe took 539.640 s, of which
514.016 s and 2,030.703 CPU seconds were compilation. It finished
24 s after Debug on the 615 s job-and-gate path.

Replayed that run's critical path with Embree compile time set to
its four-logical-CPU work bound of 507.676 s. Even that ideal
6.340 s saving leaves a 608.660 s path. An optimistic replay removing
all 18.469 s of Embree configure time yields 596.531 s. The second
replay would require preserving configure and consumer validation
through equivalent work. Neither estimate models contention, cache
variability, or queue time. Keep the existing probe and pinned
baseline. The shared-runner timing warning remains an investigation
item, and the cold and warm observations do not isolate its cause.

The three new cases share the existing thermal stage and SciPy
installation. The properties and hardware comparisons use bounded
scalar fixtures. The project check saves and reopens small temporary
packages. No reference runtime download or additional CI job is
needed. One sequential local MSVC pass took 1.714 s in Debug and
0.814 s in Release for the three cases, including worker launches and
project I/O. The Debug observation includes the first SciPy import,
so the two totals measure added case cost and do not compare
optimization levels.

## WP-20 axial-groove heat pipe

The [passing Foundation run 42549331633](https://github.com/BoredZigZag/freecad-space-thermal/actions/runs/42549331633)
verified `8b0ded9`. Cold Debug and Release drivers took 410.968 s
and 289.172 s with the configured three and two acceptance workers.
Debug radiation took 214.719 s. Release host acceptance took 143.782 s.
Embree finished 24 s after Debug on a 619 s job-and-gate path. Its
package probe took 543.563 s, including 515.875 s wall and 2,026.563
CPU seconds of compilation.

Replaying the critical path with Embree compilation at its
four-logical-CPU work bound yields 609.766 s. Eliminating all 16.250 s
of Embree configure on top of that would yield 593.516 s, but that
would require preserving configure and consumer validation. These
upper-bound savings hold other stages fixed and omit contention and
cache effects. Keep the probe, worker counts and passing timing
baseline. The earlier warm observation cannot isolate the package
timing warning seen on the shared runners.

The groove solver precomputes its cross-section table once and
reuses it for all trial powers. The two added acceptance cases use
the existing thermal stage and SciPy installation. They use bounded
scalar observations and require no dependency download or new job.
In a sequential local pass, both cases took 2.455 s in Debug and
0.735 s in Release, including worker launches. The first pass loads
SciPy. These observations estimate added acceptance cost and do
not compare compiler optimization levels.

## WP-20 ATS taper and evaporator wetting

The latest passing handoff available during this change was
[42549331633](https://github.com/BoredZigZag/freecad-space-thermal/actions/runs/42549331633),
with the cold driver and Embree timings recorded above. In the
[successor run](https://github.com/BoredZigZag/freecad-space-thermal/actions/runs/42552824774),
Debug was still executing its verification driver when Embree
finished. Replaying that ordering with the prior Embree compile
time reduced to its CPU work bound leaves the observed Debug
critical path unchanged. This rejects Embree compile tuning as
a way to shorten that observed tail. Retain the existing stage
ordering and timing baseline while the Debug stage measurements
are pending.

The wetting boundary reuses the cross-section table and locates
the admissible suction with a binary search. Each RK4 stage uses
one section lookup for all interpolated properties. The new ATS
checks extend the two existing thermal cases. A sequential local
run per configuration with three repetitions took 1.973, 1.200,
and 1.210 s in Debug and 1.526, 0.725, and 0.720 s in Release. The
first repetition includes SciPy initialization. The warm
repetitions bound the cost of the expanded checks. The workload
changed from the previous pass, and these samples do not measure
a hosted-runner speedup.

## WP-08 TD material binding

The cold [PR #41 baseline run](https://github.com/BoredZigZag/freecad-space-thermal/actions/runs/43036017267)
took 492 seconds from the first job start through the Foundation gate. Unit
tests took 88 seconds and the dependent Windows Debug job took 378 seconds,
including a 326.797-second verification driver with three workers. Embree
finished 38 seconds before Debug, so eliminating its tail in this observed job
schedule saves zero seconds. Debug radiation acceptance was the largest stage
at 167.5 seconds. The Release driver took 290.204 seconds with two workers and
host acceptance was its largest stage at 139.656 seconds. TD exchange took
7.000 seconds in Debug and 6.922 seconds in Release. The artifact flagged the
Debug spatial and Release host stages against the warm baseline. Cache state and
workload differ, so those timings do not isolate a regression in this change.

The new analytic case reuses the existing thermal stage. The transient worker
already validates and prepares its input, so a separate preparation launch
should add latency without changing its numerical result. Five alternating local
pairs used the same built MSVC worker per configuration, input and criteria,
with a warm-up and no build or download in the timing. Preparation plus solve
versus solve alone measured 901.33 ms (814.46–1010.48) versus 460.33 ms
(409.03–522.24) in Debug and 129.08 ms (123.14–165.23) versus 68.59 ms
(64.74–69.93) in Release. Every transient model hash and sample matched.
The new case uses one worker launch. The configured baseline, radiation
ensemble and scaling workload are retained.

The DWG material-node extension adds its fresh-process source checks to the
existing independent backend job. In the same baseline run that job finished
257 seconds before Debug. Shortening it alone would leave the observed gate
time unchanged. The added case reuses the backend already built by that job
and shares its fixture and library across conversion, edit and reopen. Five
alternating local pairs of fresh CLI conversions, after warm-up, used the
same Release codec and equivalent original and edited owned drawings. The
original conversion took 0.839 s (0.792–0.920) and the edited conversion took
0.824 s (0.784–0.850). Each invocation verified both storage bindings. These
samples measure conversion including process startup and exclude build, edit
and download time. The ranges overlap and establish no throughput change.

Concurrent local preset startup exposed a shared editable-install failure in
Debug. The retry began after Release had completed packaging, and both preset
packaging stages then passed. Hosted matrix jobs each have their own checkout.

The boundary mesh extension adds its source-edit and fresh-export checks to the
same independent backend job. Debug radiation and Release host acceptance remain
the largest stages in the latest passing hosted handoff. The new mesh builder
reuses each transformed vertex across the adjacent quads. In seven alternating
local pairs after warm-up, the same 1,536-quad owned brick took 21.583 ms
(20.652–24.619) when recomputing a point on every face and 7.534 ms
(7.305–7.695) when reusing the transformed points. Every vertex and face matched.
The timing excludes DWG inspection, build and process startup. It establishes
the local cost of the mesh loop. The hosted timing baseline remains in place.

The static conduction mesh adds one DWG CLI invocation on the existing
edited-and-reopened fixture and one FCST worker invocation per Windows preset.
The last passing hosted handoff, run 43050724552, measured 559.141 s for the
Debug driver. Radiation was its longest stage at 306.780 s, with spatial
discretization at 234.560 s. The independent DWG job completed in 191 s and
ran in parallel with the unit tests and Windows jobs. The hypothesis for this
slice is that sharing the DWG creation and reopen and keeping the native
physics assertion inside the existing spatial stage limits added critical-path
time. Existing solver ensembles and scheduling stay in place.

The common assembler also computes mapping provenance once per cell. Five
alternating warm pairs on the same 216-cell owned brick measured 202.33 ms
(194.09–229.04) before and 191.30 ms (184.40–259.98) after. Each pair produced
identical bytes. The ranges overlap and do not establish a runtime improvement.
The timing covers Python assembly and validation, excluding DWG inspection,
process startup and solving. The hosted timing baseline remains in place.

## WP-08 time-dependent power

The latest passing Foundation handoff, run 43050724552, put the 559.141 s
Debug driver on the critical path after unit tests. Radiation took 306.780 s
and thermal preparation took 245.340 s, with overlapping stages. The time
power checks run in that existing thermal stage and the independent DWG job.
The hypothesis is that preparing the table once and reusing it across
residual, Jacobian and energy evaluations avoids multiplying work in the
thermal stage. The verifier retains the existing cases and solver settings.

In seven alternating warm pairs, a local MSVC Release microbenchmark sampled
the same 1,440-point owned curve 200,000 times. A linear scan took 65.41 ms
(60.36–84.53) and the native binary lookup took 12.88 ms (12.11–14.61).
The accumulated results matched in each pair. These timings cover lookup
and interpolation. The local Release source-to-worker oracle with ten
invocations took 0.944 s in one smoke run, including process startup.
The hosted timing baseline remains tied to the passing run.

## WP-08 TD project inventory

Passing Foundation run 43118283732 put the 409.094 s Debug driver on the
critical path after unit tests. Its largest overlapping stages were radiation
at 211.953 s and reference comparison at 173.438 s. The independent DWG job
ran in parallel and completed in 218 s. The new CLI check shares the DWG
job's existing edited geometry and property library, with the malformed
project-record cases in the existing unit and TD drivers.

The preview previously decoded the same drawing for the report, conversion
and property catalog. The candidate shares that inventory across all three.
Five alternating warm pairs with explicit units used the same captured
drawing and Python runtime. The previous preview took 3.613 s
(3.475–3.820) and the shared decode took 2.462 s (2.231–2.536). The preview
reports matched in every pair. These timings cover preview report generation
from the in-memory DWG snapshot. They exclude backend startup, DWG decoding
into the snapshot and CI job setup. The hosted baseline remains in place.

## WP-08 case source dependencies

The cold [passing Foundation handoff](https://github.com/BoredZigZag/freecad-space-thermal/actions/runs/43122681090)
put the 564.641 s Debug driver on the critical path after the 92 s unit job.
The Debug driver used three acceptance workers and Release used two. Release
took 247.406 s. The independent DWG job finished 501 s before Debug. Debug
radiation took 307.109 s, including 123.525 s to build the three independent
million-facet fixtures. The timing report flagged Debug host acceptance and the
new spatial stage against the warm baseline. Their observed times include a
different workload and cache state.

The hypothesis was that a 20% reduction in the largest radiation build cost
would shorten the gate. Replaying the reported stage order and durations with
three workers and serializing the two shared numerical stages left the modeled
Debug acceptance span at 517.109 s after removing 24.705 s from radiation. The
thermal-reference and numerical stages still determined the tail. An idealized
longest-first dispatch of the same recorded workloads modeled 492.656 s before
the same reduction and 482.919 s afterward. These single-run simulations assume
fixed stage durations and exclude runner setup and contention.

The case dependency regression runs in the existing unit and TD drivers. The
inventory parses each captured include at most once, including duplicate roots
and cyclic references. Verification retains every existing required case.

## WP-08 TD geometry and spatial materials

The [passing Foundation handoff](https://github.com/BoredZigZag/freecad-space-thermal/actions/runs/43339181735)
used cold caches. The Debug driver took 563.187 s with three acceptance
workers and the Release driver took 280.950 s with two. The Debug job was on
the critical path after unit tests. Its largest stage was radiation at
310.140 s, overlapping spatial acceptance at 236.281 s and thermal
preparation at 254.984 s.

The three required million-facet builds accounted for approximately 124.71 s
of radiation. A fixed-duration replay with the observed dispatch order and
the existing shared-stage constraint found that a 20% reduction in those
builds would leave the 513.281 s acceptance span unchanged. The reference
comparison and numerical checkpoint determined the tail. Dispatching in
descending order of the same recorded durations modeled 489.812 s, or
481.625 s with the hypothetical reduction. The replay covers the acceptance
stages and assumes fixed durations. The existing hosted baseline remains tied
to its passing candidate.

The geometry regressions run in the existing unit and TD stages. The new
native flux and enthalpy checks share the spatial stage, and the property-law
CLI check reuses the existing synthetic DWG and backend build.

Seven alternating warm pairs each prepared and bound the same owned material
1,000 times. Re-reading the parsed property entry for every binding took
240.92 ms (215.23–284.96). Reusing the material profile took 57.98 ms
(53.16–64.97). The returned bindings matched in each pair. The benchmark
measures Python property preparation and binding, excluding DWG input, solver
work and runner setup.

## WP-08 TD geometry classes

The cold Debug and Release drivers took 484.610 s with three acceptance workers
and 298.422 s with two on the latest passing candidate. The critical path went
through the 118 s unit job, the 557 s Debug job and the Foundation gate. Debug
radiation was the largest stage at 246.484 s, with approximately 103.21 s across
three million-facet builds. Debug spatial and host acceptance triggered the
warm-baseline timing thresholds. The comparison mixes cache states.
[Foundation run 43348858606](https://github.com/BoredZigZag/freecad-space-thermal/actions/runs/43348858606)

A fixed-duration replay preserving the shared reference and checkpoint build
constraint modeled 438.141 s with the observed order. A 20% decrease in the
million-facet build times left that span unchanged. Longest-first dispatch of
the same workloads modeled 417.235 s, or 410.750 s with the hypothetical build
decrease. The replay covers acceptance stages and excludes setup and contention.

The geometry checks run in the existing unit and TD stages. Seven alternating
warm pairs each exported the same 2,304-face synthetic torus six times.
Evaluating coordinates per face took a median 106.12 ms (103.55–148.21).
Evaluating each lattice position once took 87.38 ms (77.32–139.71) with identical
ordered face coordinates. The ranges overlap and the benchmark excludes DWG
inspection, process startup and CI scheduling.

## WP-08 source inventory follow-up

Foundation run 43489369332 used cold download caches. The Debug driver took
561.312 s with three acceptance workers and Release took 295.375 s with two.
The job critical path went through unit tests, the 621 s Debug job and the
Foundation gate. Debug radiation took 305.938 s and host acceptance took
186.094 s. TD exchange took 12.625 s in Debug and 12.344 s in Release.
Host and Embree exceeded the warm-baseline warning thresholds. These timings
mix cache states and do not establish a source-induced regression.
[Passing Foundation run](https://github.com/BoredZigZag/freecad-space-thermal/actions/runs/43489369332)

A fixed-duration Debug replay tested whether cutting the three million-facet
builds by 20% could shorten the acceptance span. Keeping the shared numerical
checkpoint and thermal reference stages serialized, the 24.725 s hypothetical
reduction left the modeled span at 513.172 s. Longest-first ordering of these
same durations also modeled 513.172 s. The serialized reference comparison and
numerical checkpoint determined the tail. The replay excludes runner setup and
variable contention. The passing timing baseline stays in place.

Decoding all drawing payloads for an explicit OBJ selection would increase
the cost of newly supported large meshes. Five alternating warm pairs each
exported the same 32 linear solids from an already inspected drawing. Whole
drawing decoding took a median 5.420 s (5.200–5.798 s). Decoding selected
elements and their referenced nodes took 0.080 s (0.074–0.084 s), with identical
OBJ bytes and verdicts. This measures local Python export and excludes native
inspection, runner setup and CI scheduling. The existing unit and TD stages
exercise the selection and wire checks. The AC1027 smoke reuses the DWG job's
existing compiled backend.

## WP-08 DWG geometry and stored meshes

The passing cold-cache Debug and Release drivers took 575.891 s with three
acceptance workers and 233.359 s with two. The hosted critical path went
through the 116 s unit job, the 645 s Debug job and the Foundation gate.
Debug radiation was the longest acceptance stage at 306.406 s. The separate
Embree package job took 672 s, including 619.860 s for its package probe.
The cold hosted and warm baseline timings use different cache states.
[Passing Foundation run](https://github.com/BoredZigZag/freecad-space-thermal/actions/runs/43510244665)

A fixed-duration Debug replay tested cutting 20% from the three recorded
million-facet builds. The existing dispatch modeled 524.578 s with and without
the reduction because the serialized thermal reference and numerical checkpoint
stages determined the tail. Longest-first dispatch modeled 495.438 s, or
487.453 s with the hypothetical reduction. The model excludes setup and
contention. The workflow, baseline, repetitions and criteria are unchanged.

The implementation reuses selected-record decoding for stored mesh links.
Five alternating warm pairs exported the same 7,705 linked elements from an
already inspected drawing. Decoding the complete drawing for each pass took a
median 14.478 s (14.317–15.051 s). Decoding the selected mesh, its elements and
their nodes took 3.563 s (3.431–3.913 s). OBJ bytes and receipts matched. This
is a local Python export measurement. The added tests run in the existing
unit and TD stages without additional backend builds or corpus downloads.

## v1 and v2 release scope

The passing main-branch Foundation run used cold caches. Its critical path
went through the 99 s unit job, the 594 s Debug job and the 22 s Foundation
gate, with 725 s total elapsed. The Debug and Release drivers took 453.906 s
with three acceptance workers and 250.015 s with two. Radiation was the
longest Debug acceptance stage at 216.312 s. The existing planning stages
took 0.188 s in Debug and 0.109 s in Release. [Passing Foundation run](https://github.com/BoredZigZag/freecad-space-thermal/actions/runs/46076287752)

A fixed-duration replay tested whether a 20% reduction in Debug radiation
time would shorten the acceptance span with the same worker count and SUNDIALS
serialization. The configured order moved from 393.828 s to 392.910 s.
Ordering by observed stage time modeled 367.624 s, or 352.640 s with the
hypothetical radiation reduction. This single replay excludes setup and
contention. Both observations are recorded for a future matched hosted test.

Eight alternating local pairs of 10,000 planning scope validations on loaded
registers measured medians of 14.74 µs before and 27.70 µs after the amendment
(ranges 13.01–19.36 µs and 23.56–40.91 µs). Both accepted their respective
registers. The regression test runs in the existing unit suite. The amendment
changes product release prerequisites while retaining the configured stage
order, timing baseline, acceptance cases and criteria.

## Public workflow checks

[Foundation run 51850061806](https://github.com/BoredZigZag/freecad-space-thermal/actions/runs/51850061806)
used cold caches. From first job start through the gate, unit tests took
119 s, Windows Debug 672 s, the gate 25 s and gaps 4 s. Release (342 s)
and Embree (623 s) overlapped this 820 s path. Radiation took 319.218 s
with three Debug workers. Host acceptance took 142.703 s with two Release
workers. Workflow lint took 0.203 s in Debug and 0.140 s in Release.

The public runner checks reuse each parsed workflow within a single lint
invocation. Seven alternating local Python pairs checked the same four
workflow files before and after the change. Both versions passed. Median
lint time fell from 139.17 ms (123.92–145.76) to 46.07 ms (44.12–56.44).
This measures parsing and validation only. Hosted impact is unmeasured.
The baseline, numerical workloads and worker counts remain unchanged.

## Docked workbench editors

[Foundation run 51891603742](https://github.com/BoredZigZag/freecad-space-thermal/actions/runs/51891603742)
used warm Windows caches. Unit tests (100 s), Debug (484 s), the gate
(27 s) and gaps (4 s) took 615 s from first job start to gate completion.
Release (383 s) and Embree (581 s) ran concurrently. Debug radiation
(222.906 s) and spatial discretization (197.953 s) were outside the editor
change. Host acceptance took 172.750 s in Debug and led Release at 169.984 s.

The editor can reuse the revision snapshot for all reference lists. Six
alternating local pairs prepared 100 conductor forms' reference data each
using the same four-entity example. All revisions and both lists matched.
Median time fell from 381.95 ms (361.32–465.88) to 130.45 ms (122.05–227.24).
This isolates store reads and list preparation. It excludes Qt layout and
does not establish a hosted speedup. The installed host gains a required
editor case. Numerical workloads and the timing baseline are unchanged.

### WP-19 streaming and project capacity

[Foundation run 52039540908](https://github.com/BoredZigZag/freecad-space-thermal/actions/runs/52039540908)
used cold caches and queued for 3 s. Unit tests (106 s), Debug (673 s),
aggregation (26 s) and gaps (5 s) took 810 s. Release ran concurrently
for 441 s. With three Debug and two Release jobs on four logical CPUs
the drivers took 610.906 and 323.656 s. Debug radiation led at 314.547 s
(312.875 CPU s). The earlier fixture optimization failed the frozen
workload check and remains reverted.

Keep the new GiB boundary probes in the parallel Windows candidate
workflow so they do not extend the Debug path. Reusing a private file
and replacing its prefix avoids writing three additional GiB of padding.
The hosted gate opens a 1 GiB member and checks the aggregate limit
before decompression. A separate local full run reopened 5,368,709,120
uncompressed bytes including the manifest. The private commit check
covers the boundary generator and workers. Memory-mapped data and
fully populated model graphs have different memory costs. No numerical
criteria, repetitions, timing baselines or publication checks changed.

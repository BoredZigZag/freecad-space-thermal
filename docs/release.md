# Windows release qualification

The portable engine archive installs into a new directory and runs
`bin/fcst-worker.exe` without FreeCAD or Python. The workbench archive contains
the `FCST` module for FreeCAD 1.1.4 x64 with embedded Python 3.11. Put that
directory under the chosen FreeCAD `Mod` directory and select the installed
worker in the thermal panel. Radiation uses the lock-listed h5py Windows wheel
and FreeCAD's bundled NumPy. The source archive contains the contract, CLI and
MCP guides, tested examples, dependency locks and license notices.

The [thermal engine guide](thermal-engine.md) explains numerical controls and
interpreting results. Use the [campaign guide](campaigns.md) for case runs and
reports. The [development guide](development.md) describes local verification.

## Candidate automation

Keep build outputs and evidence in an ignored local directory. These commands
are the entry points for the unattended release automation.

```powershell
python tools/release_candidate.py build --assets .local/wp19/assets --logs .local/wp19/build
python tools/release_candidate.py smoke --assets .local/wp19/assets --logs .local/wp19/smoke --report .local/wp19/smoke.json
python tools/check_release_performance.py --build-dir .local/wp19/build/first/build --worker .local/wp19/build/first/install/bin/fcst-worker.exe --logs .local/wp19/performance --report .local/wp19/performance.json
```

The build uses a clean candidate checkout and requires two byte-identical MSVC
Release workers. The worker uses the static MSVC CRT and imports Windows system
libraries. The selected compiler version is recorded in the native archive.
Distribution of Microsoft components follows the applicable Visual Studio
terms. [Microsoft Visual C++ deployment and redistribution](https://learn.microsoft.com/cpp/windows/redistributing-visual-cpp-files).

The smoke checks loaded module origins, kernel confinement, and
independent steady and transient temperatures and energy balances on the
installed worker. The GitHub release-candidate workflow runs these checks in
parallel with Foundation on relevant pull requests and release branches.

The release environment stages the reviewed FreeCAD archive, pinned Windows
h5py wheel, locked tooling, exact candidate assets and a previously valid
installation before disconnecting the disposable Windows machine.
`tools/check_release_offline.py --help` lists those paths. This driver checks
the disconnected state before and after verification and uses the installed
candidate for FreeCAD, CLI/API/MCP, migration, uninstall and rollback. It
reopens the prior installation after restoring its exact files. Evidence
retains the previous candidate and archive digests. Supply the same prior
archive directory to the release gate with `--previous`. It verifies the
restored worker and workbench against the actual prior archives. For a
connected installation rehearsal, add `--rehearsal` to the offline driver.
This produces an explicitly ineligible receipt. The hosted smoke omits the
disconnected-machine test.

The performance driver builds the Release subject from the first worker
build. It measures the 100,000-node, 1,000,000-link sparse solve, exports
the computed temperatures and independently constructs the same banded graph
with the pinned boundary fill. It opens a portable project and times reading
and checking all nodes after load, then all links. Kernel accounting records
separate process commit peaks for the solver and application. The gate
requires the frozen hardware digest and retains Foundation's million-facet
timing, memory and error curves. Hosted timings are observations only.

## Inspect a sparse project

With the arrays dependencies installed, run
`fcst project-page .local/wp19/performance/sparse.fcst nodes --offset 0 --limit 128`.
Choose `links` for endpoints. Follow `next_offset` until null. Python clients
can open `fcst_app.sparse_review.SparseReview(path)` once and iterate
`pages("nodes", limit=128, sample=0)`. Each response contains at most 1,024
rows. Indices are zero-based. This read-only profile uses the existing bulk
HDF5 budgets and leaves the 1 MiB worker JSON limit in force.

The conduction mesh at `mesh/node-stencils-v1.h5` has one row per vertex.
The first index identifies the row's vertex. Subsequent indices are link
targets in stored order. Each node page includes the first link offset and
count. The dependent field at `results/node-temperatures-v1.h5` must match
the model's semantic hash and the mesh UUID order. Coordinates are metres
in the mesh frame. The benchmark uses synthetic positions and unit links.
The review profile does not submit arbitrary bulk meshes for solving.

`tools/check_release_gate.py --help` lists the aggregate inputs. The aggregate
checks the candidate's full Foundation evidence, exact installed Release
worker, offline observations, performance disposition and WP-20 native
evidence. Publication requires a v1 product version and a lightweight GitHub
tag at the tested commit. Publication preparation scans the actual source
archives, PE data, manifests, release notes, qualification report and outgoing
history. Raw logs, models and build directories stay local. The standalone
publication scanner continues to reject arbitrary binaries.

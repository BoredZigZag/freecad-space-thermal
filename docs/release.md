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

## JSON file limits

Each model snapshot, complete solver request and individual project artifact
can occupy **1 GiB (1,073,741,824 bytes)**. Project members including the
manifest can total **5 GiB (5,368,709,120 bytes)** before compression.
Control messages and manifests are limited to **1 MiB (1,048,576 bytes)**.
The framed worker protocol keeps its separate 64 KiB frame bound.

Use `fcst spatial-solve thermal.json --worker bin/fcst-worker.exe --output result.json`
for a prepared thermal input. Streaming readers process 64 KiB chunks and
reject excess bytes, including whitespace. Depth 64, 8,388,608 values and
1 MiB per string or numeric token bound decoding. Decoded model values,
numerical arrays and solver workspace still need memory. A file within
the byte limit may exceed these limits or the solver's own capacity.

The release workflow checks the exact JSON limits and one extra byte,
an unpadded thermal solve over 16 MiB, a 1 GiB artifact round trip and
the aggregate size boundary. It limits peak per-process private commit
for the synthetic boundary probe to 512 MiB. To also write and reopen a
full 5 GiB ZIP64 project on a machine with sufficient temporary disk, run
`python tools/release_capacity.py bin/fcst-worker.exe --full-archive`.

## Edit and solve a large steady network

The application supports linear steady conduction with up to 100,000 nodes
and 1,000,000 undirected conductors. Create a portable project from arrays
using the Python package with NumPy installed. Each node supplies x, y, z
in metres, power in W, sink conductance in W/K and reservoir temperature
in K. Each link supplies two zero-based node indices and conductance in W/K.
Use the smaller index first and sort unique pairs by source then target.
Every connected component needs a positive sink conductance to solve.

```python
from fcst_app.persistence import save_package
from fcst_app.sparse import create

nodes = [[0, 0, 0, 0, 1, 300], [1, 0, 0, 5, 0, 0]]
save_package(create(nodes, [[0, 1, 2]]), "network.fcst")
```

Open the project in the FreeCAD workbench. Double-click **Steady network**,
select a node or conductor by index, edit its value and confirm. Choose
**Solve** and reopen the editor to see individual temperatures. Saving
preserves the field. Edits invalidate the previous field, including after
undo. The CLI uses the same project, revision check and native worker.
Use new destination paths for each command.

```powershell
fcst project-edit network.fcst edited.fcst power_W 1 10 --revision 0
$info = fcst project-inspect edited.fcst | ConvertFrom-Json
fcst solve-case edited.fcst --case $info.case_id --worker bin/fcst-worker.exe --output solved.fcst
fcst project-page solved.fcst nodes --limit 2
```

The example returns 310 K and 315 K. Editable fields are `power_W`,
`sink_W_K`, `reservoir_K` and `conductance_W_K`. The first three use
node indices and the last uses the index in the sorted link list.

The mesh artifact and native input share a little-endian format. The
`FCSTNET1` header carries two uint32 counts, followed by six binary64
values per node and two uint32 endpoints plus one binary64 per link.
At full capacity this is 20,800,016 bytes. The worker returns `FCSTSOL1`
and one binary64 temperature per node. The application checks every
balance before accepting a result for the current revision. Sparse LU
fill limits still apply to graphs with different connectivity. The 5 GiB
project budget stays in force. Each distinct
edited mesh is retained for undo and counts toward that project budget.

The release check edits and solves the full graph through the CLI, reopens
the output and verifies all temperatures against the independent target
and native benchmark. The solve timing includes opening the edited file
and writing the solved project. The sanitizer runs both input formats.

## Inspect a legacy sparse review project

With the arrays dependencies installed, run
`fcst project-page .local/wp19/performance/sparse.fcst nodes --offset 0 --limit 128`.
Choose `links` for endpoints. Follow `next_offset` until null. Python clients
can open `fcst_app.sparse_review.SparseReview(path)` once and iterate
`pages("nodes", limit=128, sample=0)`. Each response contains at most 1,024
rows. Indices are zero-based. This read-only profile uses the existing bulk
HDF5 budgets.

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

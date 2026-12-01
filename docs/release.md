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
retains the previous candidate and archive digests. The hosted smoke omits
this disconnected-machine test.

Build the explicit `fcst-release-subject` Release target and run
`tools/check_release_performance.py --help` for the frozen 100,000-node,
1,000,000-link sparse backend workload. The harness measures solve time and
Windows peak process commit and checks every temperature against a manufactured
solution. Its observation is scoped to the sparse backend. The application
model and wire contracts cap input at 1 MiB, which currently prevents measuring
the target application model after load. The candidate gate records that hold
and retains Foundation's million-facet timing, memory and error curves.

`tools/check_release_gate.py --help` lists the aggregate inputs. The aggregate
checks the candidate's full Foundation evidence, exact installed Release
worker, offline observations, performance disposition and WP-20 native
evidence. Publication requires a v1 product version and a lightweight GitHub
tag at the tested commit. Publication preparation scans the actual source
archives, PE data, manifests, release notes, qualification report and outgoing
history. Raw logs, models and build directories stay local. The standalone
publication scanner continues to reject arbitrary binaries.

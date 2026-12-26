# FCST thermal workbench

WP-13 adds a Windows FreeCAD 1.1.4/cp311 workbench around the shared project,
transaction and owned-engine interfaces. The model tree, CAD selection and
result history are linked. Thermal Desktop's temperature/heat-flow review and
ESATAN's adjacent geometry and charts inform the layout; no vendor artwork,
source, engineering model or visual asset is included.

## Install and use

Install into an explicitly selected FreeCAD Mod directory:

```text
python tools/install_workbench.py --mod-directory PATH_TO_FREECAD_MOD
```

The installer writes a new `FCST` directory and refuses an existing destination.
It copies the host adapter, canonical contracts and application service without
changing the embedded Python environment. Select **FCST Thermal** after starting
the pinned host. The owned native worker is built separately by the ordinary
Windows verification driver; select that executable on the first **Solve**.

## Compact ribbon and feature tree

Use **Project** for New, Open, Save, the analytic example, spatial model
import, Undo and CAD reconciliation. Select a workflow to change the icon row.
**More** lists less frequent commands for that workflow. The **FCST Thermal**
menu provides the full named routes. Each command uses the same original
vector symbol in both places.

| Tab | Main actions | Also available under More |
| --- | --- | --- |
| Model | Primitive, Capture face, Subdivide, Regions | FEM mesh, CAD binding, submodel, node, face, facet and frame |
| Properties | Material, Optics, Edit selection, Check mappings | CAD binding and material axes |
| Analysis | Conductor, Heat load, Environment, Control | Surface normals, facet and region interfaces |
| Cases & Solve | Cases, New case, Settings, Solve | Cancel and control |
| Results | Contours, History, Heat flow, Open field | Heat flux vectors, surface normals and material axes |

The [feature tree](ui-design.md) occupies the left side. Expand a folder
and double-click a feature, or select it in the CAD view and use **Properties
→ Edit selection**. Use **Details** for identifiers, coordinate components, rotation matrices,
material ranges and case membership. Check the loads and controls for a case
and use **Add override** to set a quantity on a specific target.
**Check mappings** opens a separate assignments list.

Subdivision, meshing, assembly and settings open in movable, resizable windows.
Use **Save** or **Apply** to commit. Escape or close discards a draft and
stops any mesh generation in that editor. Switching documents hides a draft
until you return. Requesting another edit brings the current one forward.

In **Cases & Solve → Cases**, select a row to choose the active case.
Changing case clears the previous solve display. Closing the case manager
leaves an active solve running. Reopen it for progress and **Cancel solve**.
**Results → History** and **Heat flow** share a window. Closing and reopening
the window preserves the time sample and temperature unit.

In **Properties**, Material and Optics create
definitions. Select an existing definition and choose Edit to change it.
Editors expose quantities with units, entity references, enumerations and inert
structured fields. The shared contract reader validates the complete proposed
model. Invalid edits stay in the editor with a diagnostic above the buttons.
**Open analytic network** supplies an owned, geometry-free starting example.

Use **Capture selected CAD face** to freeze a selected body's BREP and create its
frame, geometry and signed surface through a shared transaction. The BREP retains
FreeCAD's native millimetres; canonical area is square metres. Imported canonical
spatial descriptors explicitly use metres and convert by 1000 at the host edge.
The frozen geometry copy is independent of later edits to the original CAD body.
The original body is hidden after capture. Canonical frame rotations and
metre-valued origins are applied when rebuilding the displayed placement.
Use **Link selected entity to CAD face** for a review attachment. Persistent
subelement references, geometric signatures and source-geometry revision hashes
are retained together. Review links do not invent a production FE assignment.
Mapping lines connect abstract nodes to their CAD faces; selecting a mapped face
selects its thermal node, and current node results color that face.

The assignment table exposes missing and invalid attachments and selects their
canonical entities. CAD, conduction elements, radiation facets and thermal nodes
retain separate identities. Surface normals, material axes and heat-flux vectors
are available with supported canonical spatial fields. Contact/conductor links
and geometry-free nodes use an explicitly abstract network layout.

## Thermal subdivision

Open **Thermal subdivision…** with a single CAD object selected, or use
**Add thermal primitive…** to start a Cartesian or curved primitive. Set the
counts along the local axes. Check the boundaries, links, physical count,
reservoir count and heat capacity in the preview. Use **Material**
to set thermal properties, initial temperature, total power or fixed ends.
Under **Spacing**, enable custom numbering to set the submodel, starting
number and axis order. Enable custom spacing on an axis and edit the interior
cut fractions between 0 and 1. Changing that axis's count resets its cuts.
Use **Links** to pick a second grid and an end, or define an incident load
by source, face, power or flux and normalized bounds. See the
[version 2 rules](manual-subdivision.md#version-2-recipes). In narrow windows
choose the page from the list above the fields.
Check the section area for a line and thickness for a surface before applying.

Select a generated object or node to edit its [subdivision](manual-subdivision.md).
Cancel discards the preview. Apply records one undoable revision. If a change
would remove an externally referenced node, resolve that assignment first.
For CAD with faces, **Automatic FEM** opens the existing Gmsh settings.
Use **Thermal regions and interfaces…** to [group faces, check solid
partitions and couple manual objects to a prepared FEM mesh](thermal-assemblies.md).

## Solving and reviewing

**Solver settings** selects `steady` or `transient`, start/end times, bounded
sampling and transient temperature tolerances. A selected canonical case supplies
its own mode and time interval. Native input validation remains decisive for
unsupported physics or incomplete material-law definitions.

Solves run in a supervised process. The Qt loop remains responsive for selection,
viewing, cancellation and edits. The immutable request and executable hash are
bound to the result. A late result from an edited revision is rejected. Failed,
cancelled, timed-out or interrupted runs cannot publish partial results.
Operational run states are retained in the local SQLite store. This explicit
native execution adapter leaves WP-06's frozen worker transport unchanged.

Select a node to inspect its complete temperature history. In **Heat flow and balance**,
choose a quantity and filter rows by name. Conductors show their endpoints
when no label was assigned. Hover over the name for the stable ID or over
a value for more digits. The summary keeps energy and power units separate.
The time slider links
node colors, heat-flow terms, boundary/storage energy and heater duty. Temperature
can be shown in kelvin or degrees Celsius; power, energy and time retain W, J and
s. Colors use one scale across the complete history. Results are queried from
the shared data service, rather than solved again by the widgets.

**Open canonical spatial field** uses the qualified foundation's linear vertex
descriptor, preserving raw temperature, global heat-flux vectors, IDs, units,
frames and sample times. FEM's mesh and result objects and native `NodeColor`
setter render contours. Bundled Coin adds vectors, normals and material axes.
The exact [reuse assessment](../ci/host-reuse.json) records source hashes,
dependencies, licenses and the pinned `NodeColor` getter limitation. The native
`NodeColorArray` and underlying fields, rather than the unavailable getter, are
used for acceptance. Original upstream notices remain in the official bundle.
One result dataset is active at a time. Opening a spatial field selects that
dataset; completing or loading a native solve selects its network result. Both
remain stored, and save/reopen preserves the active dataset and its time range.

Edits hide current contours and histories. Direct host edits, document Undo/Redo
or changed topology leave the host dirty. **Undo thermal edit** executes a shared
inverse transaction; ordinary host Undo alone cannot change canonical truth.
**Rebuild host from project** explicitly restores that truth. Face split, merge,
deletion, reordering and ambiguous signatures require explicit reassignment.
Repeated thermal Undo walks the saved edit history rather than undoing the
previous Undo operation. Its cursor is preserved in portable project saves.

**Save project** coordinates a portable `.fcst` file and companion `.FCStd` file
through the durable two-file journal. Reopening rebuilds the host projection from
validated canonical data and frozen BREP; package-supplied Python proxies never
run. Settings, review links and immutable result histories survive reopening.
An interrupted or competing save stays dirty until exact-byte reconciliation.

## Unattended acceptance and publication

```text
python tools/check_host.py --worker PATH_TO_TESTED_WORKER --report .local/host.json
python tools/verify.py --preset windows-debug
python tools/verify.py --preset windows-release
python -S tools/check_security.py
```

The same drivers run in GitHub Actions. The isolated GUI supervisor installs a
fresh workbench, verifies the official bundle and FEM source/notice hashes, uses
separate preferences, invokes real commands and widgets, checks numerical/data
assertions and captures supplementary local render evidence. Missing, duplicate,
skipped, stale or substituted host coverage fails the aggregate gate. The host
worker hash must match the thermal acceptance worker in each configuration.
No acceptance clicks are assigned to the user.

TST-021 scans exact sources, synthetic fixtures, reuse manifests, bounded
`host.json` summaries and final publication prose, plus staged bytes, outgoing
history and approved identities. CI scans reports before upload. Generated CAD,
portable projects, spatial/result containers, screenshots, raw native output,
logs, preferences and operational databases stay local. Existing engineering
originals and restricted evidence remain unchanged.

WP-16 retains production FD/FE, contact physics, mesher generation and full
spatial assignment qualification. The [experimental P0 demonstration](p0-demonstration.md)
checks two-surface radiation contours, histories, stale results, and interruption
recovery in the same pinned FreeCAD process.
WP-17/18 retain production environment and campaign workflows. These host tests
contribute to native Q1 evidence for v1. TD/ESATAN compatibility is qualified
separately for v2. See the [release checklist](../plans/FCST-Implementation-Plan.md#5-release-checklists-executed-by-the-gate-driver).

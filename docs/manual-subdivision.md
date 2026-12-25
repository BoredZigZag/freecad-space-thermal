# Manual thermal subdivision

**[WP-16.1 is complete](../plans/evidence/WP-16.1.json)** for lumped and
uniform Cartesian objects. The [workbench](freecad-workbench.md),
CLI and MCP share one service for authoring thermal networks. The
[WP-16 spatial profile](discretization.md) remains available.
[Implementation steps](../plans/FCST-Implementation-Plan.md#step-161--wp-161-manual-node-counts-for-lumped-and-cartesian-objects)
cover UX-009, PHY-009 and DAT-015.

## Available in WP-16.1

Choose **Thermal subdivision…** for a selected straight edge, rectangular
surface or box aligned with its own local axes. You can also create these
primitives without CAD. Irregular bodies and shells support one lump at
the centroid. Capture saves measurements, a placement and a shape signature.
It does not embed the source CAD or follow later CAD changes. A change
during preview requires a new capture.

Use uniform centered or edge placement with up to 256 physical nodes per
object. Project, transaction and transport limits still apply. Each recipe
uses constant material properties in SI units. Power is distributed by
volume. Optional fixed X ends add two separate reservoirs for a centered
grid. Edge placement fixes the outer node planes directly and requires at
least three X nodes and zero applied power when both ends are prescribed.
Prescribed nodes have zero dynamic capacity in the network. Use centered
placement to retain the full material capacity with fixed ends.
Other face conditions, shared nodes and curved spacing are outside this step.

### Reproducible plate example

With the project Python packages on the module path, write a version 1 recipe
for a 400 × 300 × 2 mm plate at 300 K with fixed X ends.

```python
from pathlib import Path
from fcst_app.persistence import encode
from fcst_app.subdivision import recipe

plate = recipe("plate", [0.4, 0.3, 0.002], [4, 3], ends_K=[300, 400])
Path("plate.json").write_bytes(encode(plate))
```

```text
python -m fcst_cli subdivision-preview plate.json --expected-revision 0
python -m fcst_cli subdivision-apply plate.json --expected-revision 0 --output plate.fcst
python -m fcst_cli spatial-solve plate.fcst --worker fcst-worker.exe --mode steady --output temperatures.json
```

Expect twelve physical nodes, two reservoirs and 583.2 J/K of heat capacity.
The first row reads 312.5, 337.5, 362.5 and 387.5 K. For an edit retain
the recipe's object ID, change the
counts, add `--project plate.fcst`, use revision 1 and specify a fresh output
path. Use the same recipe with MCP `subdivision_preview` and
`subdivision_apply` on an authorized project. Apply requires an idempotency
key. Save and reopen validate the recipe against its generated entities.
Changing a grid with external node assignments requires resolving those
assignments first.

For rods supply length and section area. Plates take X, Y and thickness.
Bricks take X, Y and Z. A lumped body takes volume and a lumped shell
takes area and thickness, both with empty counts. For a lumped Cartesian
primitive use one centered node on each active axis.

## Version 2 recipes

WP-16.2 adds five analytical primitives, unequal spacing, display numbers,
surface loads and object interfaces. Use **Add thermal primitive…** to create
curved objects in the workbench. Existing CAD capture still recognizes
Cartesian geometry and otherwise offers lumping. All methods use SI units.
The version 1 recipe and saved network remain readable.

| Kind | `lengths_m` | Order of counts and spacing |
|---|---|---|
| `cylinder_shell` | radius, length, thickness | azimuth, Z |
| `cylinder` | inner radius, outer radius, length | radius, azimuth, Z |
| `disk` | inner radius, outer radius, thickness | radius, azimuth |
| `cone` | base radius, slant length, thickness | azimuth, distance from apex |
| `sphere` | radius, thickness | latitude, longitude |

Use zero inner radius to fill a disk or cylinder. The cone must have positive
height. Shells use midsurface area times thickness, with no through-thickness
gradient. The sphere runs south to north. Azimuth starts on local +X and
increases toward +Y around +Z. Set `sweep_deg` in (0, 360] with a minimum
of 1e-9 degrees. Preview bounds follow the count order in metres and radians.
Positions are Cartesian in metres. The spacing tab lists cell widths by axis. Edge placement at zero radius, the apex or
either pole is rejected. Use centered placement there.

Supply `spacing` as an array with one entry per axis. Use `null` for uniform
spacing. Explicit entries run from 0 to 1 with adjacent cuts at least 1e-12
apart. Centered entries are boundaries. Open edge entries are locations.
A periodic edge list ends with an extra 1 for closure. For example,
`[0,0.1,0.5,1]` puts three edge locations at 0°, 36° and 180°.
An edge count is at least two. The 256-node limit applies to the product.
The version 2 recipe limit is 16 KiB. Transport and transaction budgets apply.

```python
from fcst_app.subdivision import recipe

tube = recipe("cylinder", [1, 3, 2], [3, 4, 1], conductivity=4,
              spacing=[[0, 0.1, 0.4, 1], None, None], ends_K=[300, 400],
              numbering={"submodel": "Tube", "start": 10, "order": [1, 0, 2]})
```

The fastest changing index is azimuth. The twelve physical nodes use Tube.10
through Tube.21. Renumbering preserves node UUIDs. The two radial reservoirs
are separate. Expected magnitude of steady heat flow is 100 × 16π / ln(3) W.
For annuli the code integrates radial resistance as ln(r₂/r₁)/(k L Δθ),
including both boundary distances. It integrates the cone's slant resistance
using its linear change of radius. Other links use the face area divided by
the local distance, with angular arc lengths at the node radius. This is a
finite-volume approximation for constant isotropic materials. Check refinement
for large angular cells and steep gradients. Prescribed ends on curved objects
are limited to annuli with positive inner radius.

### Interfaces and applied power

```python
left = recipe("plate", [1, 2, 0.1], [2, 1], spacing=[[0, 0.25, 1], None],
              incident=[{"source": "surface", "face": "surface",
                         "bounds": [[0, 1], [0, 1]], "power_W": 12}])
right = recipe("plate", [1, 2, 0.1], [2, 3], origin_m=[1, 0, 0],
               interfaces=[{"mode": "contact", "side": "min",
                            "peer": left["object_id"], "h_W_m2K": 80}])
```

Apply the left object first. Its load is split into 3 W and 9 W. The right
object declares its X minimum against the left object's X maximum. Declare
each interface once. This profile supports full opposing X faces of rods,
plates and bricks of like kind with the same rotation and matching transverse
extents. For coaxial disks or cylinders use min and max for inner and outer
radii. Match the interface radius, angular sweep, frame and thickness or
axial span. Angular overlaps wrap across the seam. For each overlapping
area A the Cartesian link uses
G = A / (d₁/k₁ + 1/h + d₂/k₂). Distances run from each node to the face.
On cylindrical interfaces replace each distance by r_face × |ln(r_node/r_face)|
to integrate the radial half resistance.
Use `"mode": "share"` and omit `h_W_m2K` to merge matching edge grids
with equal initial temperatures. Each owner contributes storage and loads
once. Neither object can have prescribed ends. Editing either grid rebuilds
the links. Incompatible sharing blocks the edit. Resolutions and IDs appear
in the preview. At most 16 declarations per recipe and 2048 contact links
per project are supported.

Each of up to 16 incident patches specifies a source (`surface`, `radiation`
or `environment`) and either total `power_W` or absorbed `flux_W_m2`. Bounds
are two normalized intervals along the face axes in count order. Use
`surface` for plates, disks and shells, `top` or `bottom` for cylinder and
brick ends along Z, or `inner` and `outer` for cylindrical walls. The preview
returns the overlapping areas, weights, target IDs and watts in `incident_map`.
The static network uses these watts once per patch, in addition to any volume
power. Assign a WP-12 patch's internal and environmental watts separately.
For WP-17, `fcst_app.subdivision_maps.map_history(view, index, rows, "solar_W")`
projects an assigned footprint's loading history onto the preview grid without
changing the worker's time intervals. Use a zero static patch for this mapping.
These transfers require explicit footprints. They do not infer visibility or
automatically run a coupled radiation solve on the manual network.

## CAD regions and mixed assemblies

[WP-16.3](thermal-assemblies.md) adds editable shell and solid coverage,
explicit links to FEM points, selection, stale-result checks and campaign
replay. Its worked example combines a battery, plate and bracket.

## Design across WP-16.1 through WP-16.3

The following describes the full target. WP-16.2 adds curved geometries,
nonuniform spacing, numbering and interface transfers. WP-16.3 adds region
partitioning and mixed manual and FEM assemblies.

Select an object and open **Subdivision**. For a new rectangular plate, choose
**Manual**, **Centered**, **X = 4** and **Y = 3**. The preview displays the
object's local axes, twelve thermal nodes, their boundaries and the links
between neighboring nodes. Reversing the counts rotates the distribution of
resolution. Moving the plate preserves its local subdivision.

| Object mode | Inputs | What Apply creates |
|---|---|---|
| Lumped | Valid body or shell with material and volume or thickness | One isothermal node representing the full assigned mass |
| Manual, default for supported new primitives | Counts per active axis, placement and spacing | Exactly the requested grid of physical nodes for valid inputs |
| Manual regions | Named face groups, partitioned solid volumes or supported primitive regions | One node per lumped region or an explicit local grid |
| Automatic FEM | Existing mesher profile and size bounds | The accepted FE connectivity and resulting vertex count |

For an irregular body offer lumping, explicit regions and applicable FEM
options. Never silently switch modes. A bare integer cannot specify where
an irregular solid should be cut or which pieces exchange heat. Let the
analyst split it into the requested number of physical regions and verify
coverage before applying. Keep existing projects in their recorded mode.

| Geometry | Local axes | Example centered counts | Physical nodes |
|---|---|---|---:|
| Rod | Length | 8 | 8 |
| Rectangle | X, Y | 4 × 3 | 12 |
| Brick | X, Y, Z | 4 × 3 × 2 | 24 |
| Cylindrical shell | Angle, axial length | 12 × 4 | 48 |
| Solid cylinder | Radius, angle, axial length | 3 × 12 × 4 | 144 |
| Disk | Radius, angle | 4 × 12 | 48 |
| Conical shell | Angle, slant length | 12 × 4 | 48 |
| Spherical shell | Latitude, longitude | 6 × 12 | 72 |

### Counts, placement and numbering

- A count is the number of physical node locations on an axis. For **Centered**
  use one node inside each control volume. A count of one spans the full
  extent. For **Edge** on an open axis use both endpoints and at least two
  nodes. Four edge nodes span three intervals. Boundaries between adjacent
  edge nodes lie at midpoints. Half-width edge volumes and quarter-area
  rectangular corners preserve total mass.
- Start with uniform spacing. For unequal spacing, accept strictly increasing
  normalized coordinates including 0 and 1. For N centered nodes supply N+1
  boundaries. For N open edge nodes supply N locations. Preview the resulting
  widths in model units. Reject inconsistent counts, zero widths and
  out-of-range values before allocating the network.
- On a complete angular sweep use N distinct locations with one wrap interval.
  A terminal 1 closes the period and never creates a duplicate node. Partial
  sweeps have distinct ends. Integrate wedges and caps up to the axis, apex
  or pole. Reject placements that would create coincident edge nodes there
  and suggest centered placement. Show any shape-specific count limits.
- Show the requested count per object, unique project nodes after explicit
  sharing, and extra boundary reservoirs separately. Let the analyst choose
  submodel, starting number and traversal order. Detect collisions before
  commit. Display numbers are independent of persistent identifiers.

For example, the existing Python `plate(4, 3)` generator uses **divisions**
and yields 20 FE vertices. The new manual plate has 12 nodes in either
valid placement. Leave the legacy `spatial-primitive` flags unchanged.

## From an edit to a solve

1. **Preview.** Use the same typed request for the GUI, CLI, Python API and
   authorized MCP calls. Include object identity, geometry revision, local
   frame, mode, axis definitions, assignments and numbering. Validate finite
   dimensions, integer counts, checked products, link and payload budgets
   before generation. Return positions, IDs, totals, unresolved assignments
   and diagnostics without mutating the project. Cancel discards the preview.
2. **Generate.** Factor the reusable Cartesian calculations in
   [td_fd.py](../python/fcst_exchange/td_fd.py) into a native service.
   Keep source decoding and saved-node matching in the adapter. Use the
   [rod and element builders](../python/fcst_app/discretization.py) as
   references. Manual and lumped objects require no Gmsh or vendor runtime.
   The owned worker consumes the generated network. Extend its input and
   assembly explicitly where mixed network and FE coupling requires it.
3. **Assign physics.** For constant properties use capacity ρ cₚ V and
   Cartesian conductance k A / d. Use shell area times thickness for volume,
   interface resistances in series and actual center-to-boundary distances.
   Integrate curved geometry with the correct area and volume measures.
   Document the valid material and geometry range for each formulation.
   Reject unsupported laws or missing physical data without approximating
   them silently.
4. **Map.** Keep CAD faces, thermal nodes, FE elements and radiation facets
   independently identified. Map by physical overlap and normalized weights.
   A total power is applied once, flux integrates over exposed area, and a
   contact transfers equal and opposite heat. Prescribed temperatures use
   explicit boundary semantics. Share nodes only by explicit agreement on
   matching interfaces. Sum their material contributions once per owner.
   Unequal grids use conservative contact weights. Never infer a perfect
   bond from coincident coordinates.
5. **Commit.** Persist a versioned recipe and its generated topology, ownership
   maps, generator version and hashes in the portable project. Check the
   expected revision and apply atomically with undo. Identical inputs
   reproduce identifiers and mappings. Preserve unaffected objects. On a
   count change recalculate unambiguous face assignments and require review
   of orphaned node edits or changed CAD signatures. Mark dependent contacts,
   radiation and environment maps, solutions and campaign reports stale
   until rebuilt. Block solving with unresolved references.
6. **Review.** Draw temperatures on each node's physical region. Show FEM
   contours at their actual field locations, distinguish auxiliary nodes,
   and link selections to temperatures, storage and heat-flow histories.
   Reopening verifies the saved recipe against the generated model and
   refuses stale results. A mesh-only legacy project retains its existing
   representation until an explicit conversion preview is accepted.

## Unattended acceptance

The [WP-16.1](../plans/evidence/WP-16.1.json),
[WP-16.2](../plans/evidence/WP-16.2.json) and
[WP-16.3](../plans/evidence/WP-16.3.json) records identify the passing
Windows Debug and Release reports. The installed workbench also runs
SUB-2-host for curved grids and SUB-3-host for mixed assemblies.
WP-19 checks the release candidate separately.

| Case | Required observation |
|---|---|
| SUB-1a | A single lump heated at constant P changes temperature by P Δt / (ρ cₚ V). A four-node rod has four storage nodes plus two explicitly prescribed end reservoirs. |
| SUB-1b | A 4 × 3 plate has 12 nodes and 17 neighbor links. A 4 × 3 × 2 brick has 24 nodes and 46 links. Compare centered and edge coordinates, total capacity, linear steady profiles and transient refinement. Preserve the legacy 20-vertex FE example. |
| SUB-1c | Create, preview, cancel, commit, change counts, undo, save, reopen and solve. Compare GUI and automation. Reject fractional, excessive and invalid edge counts before allocation. Verify stale edits and unchanged neighboring objects. |
| SUB-2a | Check the curved examples against analytic area and volume, periodic closure, axis and pole failures, and annular resistance ln(r₂/r₁)/(2πkL) under refinement. Reject duplicate cuts and conflicting numbers. |
| SUB-2b | Split a 12 W uniform face load over unequal areas in ratio 1 to 3 and recover 3 W and 9 W. Check explicit sharing, unequal-grid interface balance and integrated incident power after refinement. |
| SUB-3a | Partition an irregular solid into three disjoint volumes. Verify three nodes and total mass. Reject gaps, overlaps, ambiguous face changes and face-only volume guesses. Require explicit conductances where region geometry cannot determine them. |
| SUB-3b | Couple a lumped battery, manual plate and FEM bracket. Recover the independent series-resistance heat rate, verify no duplicate storage, inspect each result location, change plate counts, invalidate prior runs and replay the reopened campaign offline. |

WP-19 consumes candidate-bound case IDs, fixture and criteria hashes,
configuration, worker identity and bounded verdicts. Retain raw geometry,
solver inputs and diagnostic output locally under TST-021. Existing WP-16
evidence covers its original scope only.

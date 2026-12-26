# CAD regions and mixed thermal assemblies

WP-16.3 combines [manual subdivisions](manual-subdivision.md) with one
prepared conduction mesh in a native thermal solve. It also works without a
mesh. The portable project keeps the inputs, grid recipes, assignments and
edit history. Neither Gmsh nor the original CAD document is needed for replay.

## Group a shell or partition a solid

1. In FreeCAD, select one source shape for a shell. For a solid, first split
   a copy into disjoint solid pieces using CAD tools. Select the original
   followed by the pieces. Use **Thermal regions and interfaces…**. With
   no active thermal project the command opens a new one. To add regions
   to a prepared FEM project, open that project first. Use **Rebuild host
   from project** after external document edits before applying a thermal edit.
2. Choose **Capture faces** or **Check solids**. The coverage table lists
   pieces in selection or face order and measures in m² or m³. Solid coverage
   checks containment, pairwise intersection and total volume with a relative
   tolerance of 1e-8. Each face or solid must belong to exactly one group.
   A collection of faces cannot specify a solid volume.
3. Give pieces the same group name for one isothermal region. Blank counts
   create a lump at the area or volume weighted centroid. A single recognized
   planar rectangle or box accepts manual counts such as `4,3` or `2,2,2`.
   Choose **Build groups and review interfaces**. On **Grids**, select a component and
   choose **Edit grid** to set SI material properties, initial temperature,
   loads and shell thickness. Closing that editor without applying leaves
   the draft unchanged.
   Default density is 2700 kg/m³, specific heat 900 J/(kg K), conductivity
   200 W/(m K) and shell thickness 1 mm.
4. In **Assembly**, select the two endpoints, enter the total conductance
   in W/K and choose **Add link**. Select a link to update its
   endpoints or conductance, or remove it. Use **Grids** to add independent
   lumps and plates. The preview updates after changes and displays
   node counts, dynamic capacity and manual power. Every manual component
   needs a thermal path into the assembly. Apply commits all changes together.
5. Solve and select a node for its temperature history. The FEM contour uses
   only original mesh vertices. Manual regions use their own boundaries.
   Editing the grid invalidates the prior result. Undo is a new revision.

To change assignments, reopen the command and select a saved partition.
Source geometry is a frozen capture. The editor checks the source again at
commit while the selection is live. Reordering uniquely identified faces
preserves membership. Duplicate signatures, split faces and changed pieces
require explicit review. Recapture the affected partition, rebuild the
groups and update links that refer to replaced owners. No live link to the
original document is assumed after saving.

## Interface model

The version 1 assembly document contains `mesh_sha256` (the conduction
assignment hash, or null), `grids`, `partitions` and `links`. A partition
names a stored capture by digest. Its groups map an object UUID to a set of
piece signatures. The application verifies coverage and regenerates network
entities on open. CLI and authorized MCP edits can reuse existing captures.
Measuring new CAD requires the FreeCAD host.

Each link has `a`, `b` and a positive `conductance_W_K`. Use an object ID
with port `lump` for a single node, or `min` or `max` for a Cartesian X end.
A FEM endpoint supplies a list of distinct point IDs and positive weights
summing to one. Use **Weight source points** or **Weight target points** to select
mesh points by number and coordinates. Enter the weights and choose OK,
then add or update the link.
Rendering triangles play no role in these weights.

Manual end weights are the local areas divided by total area. Each pair
of ports contributes parallel conductors with conductance
wᵢ wⱼ / (Rₐ + 1/G + Rᵦ). R is the distance from the outer node plane to
the face divided by kA, zero for an edge plane, lump or FE endpoint.
This defines a distributed connection with explicit mixing. Use the
subdivision overlap contacts for geometrically matched interfaces.
The network adds no capacity to the FE points. Prescribed nodes have zero
dynamic capacity. Preview power covers grid and incident loads, with FE
boundary conditions retained in the pinned mesh input.

The document limit is 128 KiB with at most 64 grids, 1024 requested manual
nodes, 16 partitions of up to 64 pieces each, 256 links and 2048 expanded
interface conductors. Existing transport, geometry, project and journal
budgets apply. Use one conduction assignment. Automatic remeshing and a
live coupled radiation scene are outside this profile. Authored incident
maps remain attached to the grid recipes.

## Reproduce the series circuit

With the repository's Python packages and tests on the module path, write
the owned fixture in an empty folder.

```python
from pathlib import Path
from assembly_fixture import fixture
from fcst_app.persistence import encode

fem, _, assembly = fixture()
Path("bracket.json").write_bytes(encode(fem))
Path("assembly.json").write_bytes(encode(assembly))
spec = dict(seed=13, samples=0, parameters={},
            budget=dict(jobs=1, compute_s=40, per_run_s=30,
                        memory_mb=512, artifact_bytes=1048576))
Path("study.json").write_bytes(encode(spec))
```

```text
python -m fcst_cli assembly-preview assembly.json --fem bracket.json --expected-revision 0
python -m fcst_cli assembly-apply assembly.json --fem bracket.json --expected-revision 0 --output mixed.fcst
python -m fcst_cli spatial-solve mixed.fcst --worker fcst-worker.exe --output result.json
python -m fcst_cli campaign-run mixed.fcst study.json first --worker fcst-worker.exe
python -m fcst_cli campaign-run mixed.fcst study.json repeat --worker fcst-worker.exe --replay first/campaign.json
```

The battery dissipates 12 W. Series resistances of 0.25, 1, 0.5 and
0.5 K/W above a 300 K sink give 327 K at the battery, 321 and 315 K
on the plate and 306 K on the warm bracket edge. Each cold vertex removes
6 W. Dynamic capacity is 5 + 6 + 2 = 13 J/K.

For refinement change the plate counts in the same recipe and replace
`--fem bracket.json` with `--project mixed.fcst` at revision 1. Use a new
output path. The old campaign is historical. Start a fresh campaign on
the refined project, then replay it with the new manifest. Replay checks
the project, revision, model, worker, specification and exact requests.
The existing `campaign-report` command checks frozen result and input bytes.

The Python service is `fcst_app.assembly`. The MCP tools `assembly_preview`
and `assembly_apply` use the same document, project and expected revision.
Apply requires edit authorization and an idempotency key.

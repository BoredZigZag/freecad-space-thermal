# Thermal Desktop / SINDA implementation (WP-08)

WP-08 targets **v2**. Engineering source documents needed for full TD/SINDA
qualification are unavailable. The independently implemented slices remain
under regression testing, and Q1 paired compatibility evidence is required
for the v2 release.

**29 October scope correction:** product import/export must be independent of
TD, OpenTD, AutoCAD and SINDA installations. The
[independent exchange decision](decisions/0004-independent-thermal-exchange.md)
supersedes the OpenTD-first migration design. The direct SINDA subset already
works without those tools. Direct DWG node, conductor and heat-load profiles,
property readers, native constant-network import, portable storage, canonical
scalar edits and source-free constant-network DWG export are implemented.
Constant property libraries and static SINDA arrays have independent readers and
writers. Complete-model thermal compatibility remains open.
The OpenTD implementation below is retained only for optional external reference
work and cannot satisfy the product's import/export requirement.

WP-08 supplies independent format slices and optional pinned TD 6.3 reference tooling. **Q1
qualification remains open.** The user authorized pushing this tested delivery
with the dependent qualification holds retained. No licensed AutoCAD host is
available on the development machine. Owned-engine thermal/radiation/environment
comparisons and paired ESATAN qualification remain WP-11/WP-12 and WP-09 work.
Required source semantics for TD 6.3 still need qualification.

`ci/td-profiles.json` freezes the observed Thermal Desktop **6.3.022**,
SINDA/FLUINT **6.3.15**, OpenTD assembly **6.3.0.0** and its exact SHA-256.
The actual assembly targets **.NET Framework 4.6**. The owned C# sidecar builds
with the Windows x64 Framework compiler against the separately installed assembly;
it does not redistribute vendor DLLs. The unimplemented 2025 R2 and 2026 R1
profiles are optional extensions. An absent or mismatched runtime for an
explicitly selected reference profile fails before source mutation.

## Independent DWG profiles and exports

### Inspect the complete drawing and its project files

```powershell
fcst td-inspect-project source main.dwg .local/project-inventory.json --backend .local/dwg-backend/install/backend.json --work .local/project-inventory-work
```

The command captures the drawing tree and walks the DWG named-object
dictionary, including nested entries and their resolved handles. It inventories
the versioned TD records, retains opaque classes in the report, and lists
captured companions by file role. Case property overrides resolve against the
captured tree relative to the drawing. Unsafe, missing and wrong-role inputs
stay explicit. The report carries source handles as strings to preserve their
full width. The file inventory recognizes SpaceClaim (`.scdoc`), TD Designer
(`.dsco`) and CoSolver settings (`.scp`). It resolves the stored SpaceClaim
path from reviewed `TdScImporter` v6 records against the captured tree and
lists linked drawing objects. Synchronization and generator controls remain open.

The supported case-manager layout inventories the first v73 case through its
steady/transient selectors, v36 radiation tasks, property overrides, thermal
and fluid submodel source blocks, solver controls, restart path and stored
SINDA INSERT list. Radiation tasks identify named orbit links and
object references. The reader checks the full v35 orbit payload and the stored
orbit-unit selectors. It also covers the v7 symbol manager, the empty v4 logic
manager, submodel comments, analysis controls, graphics settings and empty
viewport data. Source values and expressions remain inert.

The inventory resolves direct INSERT paths, the named generated SINDA deck
when present, and the active restart SAVE file. It uses the drawing directory
by default and supports an explicit safe relative run directory. It inventories
nested INSERT edges relative to their containing files and reports cycles,
unsafe paths, malformed directives and missing members. Repeated references
remain visible and each captured file is parsed once. The SAVE payload is
retained as an opaque companion. The v12 manager with v78 cases exposes the
first case header and advertised case count. Its run directory, nested controls,
subsequent cases and CSR restart semantics still need decoding.

The report leaves model readiness held. Remaining work includes subsequent
case records and the case trailer, complete case dependency closure, active
manager and logic records, environment-to-physics mapping, and native
reconstruction and solver verification for the complete drawing. Keep the
inventory and working directory local because they can contain source names,
paths, settings and expressions.

### Preview, edit and export a drawing

`python tools/build_independent_dwg.py` builds the locked separate GPL backend
and runs the frozen unattended native checks, including the actual vendor-free CLI,
new-model generation, compressed scalar edits and fresh-process reopen. Select
its trusted installation receipt explicitly, outside imported project data.

```text
fcst td-preview source main.dwg --backend .local/dwg-backend/install/backend.json --work .local/new-preview
fcst td-export-source source main.dwg derived-source --backend .local/dwg-backend/install/backend.json --work .local/new-export-preview
fcst td-export-source source main.dwg edited-source --edits edits.json --backend .local/dwg-backend/install/backend.json --work .local/new-edit-preview
fcst td-write-model native.fcst new-td-project --backend .local/dwg-backend/install/backend.json --work .local/new-writer
```

These commands require no TD/OpenTD/AutoCAD/SINDA installation, API, license,
prior vendor conversion or service. Original files remain immutable. Exports
publish a new tree atomically after validation; existing destinations, source/work
overlap, stale sources and unrequested changes reject.

The backend supports AC1032 inspection and guarded writes. AC1027 supports
inspection, geometry export for decoded records and byte-exact source copying.
Native thermal conversion, DWG rewrite and edited drawing export require AC1032.

The binary payload readers cover **RcNode v22**, **RcConductor v22–v24** and
**RcHeatLoad v17**, including v5 and v6 expressions. Closed-network reconstruction
uses the original validated conductor v22 profile. These wire versions do not
identify TD releases.
Readers consume the entire data, separate UCS-2 text and reference streams;
unsupported versions remain opaque with an explicit diagnostic. They inventory
source expressions, tables, logic and unresolved selectors without executing or
guessing their meaning. Preview reports contain counts, handles and bounded
status codes, never source names, material values, source logic or decoded bytes.
Without explicit units or with unresolved required fields/dependencies, native
readiness remains false. Closed constant networks can now be reconstructed into
the native model. Q1 compatibility and production-solver qualification remain open.

`edits.json` is a bounded array of closed edit records. For example, using handles
from the local preview:

```json
[
  {"handle": 101, "changes": {"initial_temperature": 305}},
  {"handle": 103, "changes": {"value": 0.75}},
  {"path": "materials.tdp", "changes": [{"entry": "OWNED MATERIAL", "field": "SPECHEAT", "value": 900}]}
]
```

Node source fields `initial_temperature` and `mass_value`, conductor `value` and
heat-load `value` are supported when their constant-field guards pass. Values
are serialized source values; this interface does not imply a canonical unit or
change a material/volume/capacitance mode. Dynamic expressions, source logic,
nonconstant conductor laws, time tables and unsupported heat-load distributions
reject affected edits. Compressed zero/one doubles can expand by 64 bits; separate
text and handle streams move intact. All other object payloads, datastorage,
classes, ordered standard logical fields, companions and empty directories are
checked and retained. `td-audit-rewrite` remains a separate private preservation
audit; it does not grant full-model readiness.

The direct UTF-8 `[UNICODE]` `.tdp`/`.rco` readers retain original bytes, comments,
unknown tags and nested composite blocks. Documented optional scalar defaults are
handled explicitly. Counted one-dimensional conductivity/specific-heat and optical
property tables have bounded typed readers. Table IR requires explicit units and
interpolation/extrapolation choices; active table physics is not silently reduced
to constants. Existing table values can be edited with the same point count and
increasing axis, preserving all unselected bytes and source modes. Allowlisted constant numeric edits
preserve every unselected byte and independently reparse. Stored thermophysical
scalars use SI; scalar edits cannot switch property modes. Temperature/pressure
vectors and selected existing composite component numbers also have guarded
source edits. These readers do not yet reconstruct all
material/optical models or their complete drawing dependencies.

`td-write-model` accepts a native `.fcst` model containing only explicit submodels,
capacitive/algebraic/prescribed nodes, linear conductors and scalar loads. It
rejects unsupported entities, fields, associations and empty submodels. It
serializes new thermal objects and a new AC1032 container from owned inputs,
without borrowing an existing DWG or vendor template. A fresh native process
reopens the result; every intended class, identifier, scalar, string and connection
must match. `canonical.json` and `identity-map.json` retain canonical annotations
and deterministic source identities beside `network.dwg`. This is a tested
constant-network structural export, not a qualified full Thermal Desktop model.

Private corpus checks decoded all 918 nodes, 46 conductors and 14 heat loads in
the available drawing, and 21 thermophysical/22 optical database entries. Three
representative DWG source-field edits, including compressed expansion, reopened
without unrequested changes. All original bytes were preserved. These counts do
not establish coverage for geometry, cases, managers, dynamic laws or other
serialization/source versions.

## Native import, portable editing and export

```text
fcst td-package source main.dwg native.fcst --backend .local/dwg-backend/install/backend.json --work .local/import-job --temperature-unit K --capacity-unit J/K --conductance-unit W/K --power-unit W --time-unit s
fcst td-export-native edited.fcst derived-source --backend .local/dwg-backend/install/backend.json --work .local/export-job
```

The same five unit options can be supplied to `td-preview`. All five are required
together; no unit system or TD product release is inferred from AC1032. The
`td-independent-network/1` converter accepts the declared complete constant node,
conductor and load profiles only. It verifies every serialized field, node class,
submodel/number, connection and required common reference against that profile.
Clones, material-derived capacitance, unknown switches, active expressions/laws,
selection sets, required geometry/cases/managers, extended data and unparsed
storage prevent promotion. Unknown companions also hold native reconstruction.
Known property databases are catalogued, and material references are classified
as resolved, missing or ambiguous; resolving a name does not qualify its physics.

`native_ready=true` means a validated canonical network exists. It does not claim
an available production solver or complete TD compatibility. The source drawing
remains authoritative for thermal values. Owned canonical/identity companions
must bind the drawing hash and independently match all decoded quantities and
references before their IDs, labels and other annotations are restored.

`package_td` retains every source byte and empty directory in a portable `.fcst`
project. Vendor filenames map to safe aliases with an inert private source map.
No local source path or installed backend path is embedded. `restore_td` validates
that map, paths, roles, budgets and source revision before atomic restoration.
Changing a portable package's native scalar values can then drive
`td-export-native`; it revalidates the package, restores the original tree,
rewrites only supported fields and independently reopens every requested value
and unrequested logical field. Celsius/Fahrenheit offsets and power scaling are
explicit. Loss of precision, topology/classification/label changes, existing
targets and unresolved semantics reject before publication. Canonical companions
are regenerated after successful verification. 64-bit handles are stored as
strings in new identity receipts so JSON number precision cannot alter them.

## Independent property conversion

```text
fcst td-import-properties source materials.tdp material.fcst --kind tdp --temperature-min 150 --temperature-max 450 --name "OWNED MATERIAL"
fcst td-import-properties source optics.rco optical.fcst --kind rco
fcst td-export-property-source edited-material.fcst derived-property-source
fcst td-write-properties property-project.fcst new-property-library
fcst td-read-properties new-property-library reopened-properties.fcst
fcst td-import-properties source materials.tdp orthotropic.fcst --kind tdp --temperature-min 150 --temperature-max 450 --material-frame material-axes.json
fcst td-read-property-laws source materials.tdp property-laws --kind tdp
fcst td-write-property-laws property-laws property-laws.json new-law-source
```

Original `.tdp` and `.rco` documents can be imported directly without a prior
conversion or companion. Material validity limits must be supplied in kelvin;
they are not fabricated from constant property values. Optional explicit entry
selection preserves the entire original document, including unselected records,
in the native package. Without selection every entry must be representable.

`td-export-property-source` applies native constant-property edits to the retained
original document. It preserves comments, names, unselected entries and inactive
data, inserts documented optional scalar headers when necessary, and verifies
physical values after reparsing. Identity/mode changes reject. Canonical companions
retain explicit validity and annotations in the new export tree.

The canonical material profile covers constant isotropic and orthotropic
conductivity, density, specific heat and their supported multipliers. Orthotropic
import requires an explicit canonical frame entity in `--material-frame`; a
property database defines local axes but cannot establish their placement in a
drawing. All three scaled conductivities map to a diagonal tensor in that frame.
Source-free libraries preserve the declared frame and validity in their canonical
companion and independently check all three axes against the original-format
properties. Native source export preserves the original multipliers and refuses
frame/mode changes. General tensors with off-diagonal terms require a separate
axis mapping and reject this writer. The optical canonical profile covers constant
absorptivity, emissivity, equivalent solar/IR specular fractions and transmission.
Variable/composite and separate-band/refraction bindings into the canonical model
remain holds. Separate source-free property-library export accepts a native
property-only project, writes deterministic `.tdp`/`.rco` definitions and retains
validity/annotations in canonical companions. The reader reconstructs each source
property and compares all values/identities before accepting those companions.
Changed hashes alone cannot bless changed physical values. These are property
library operations; drawing assignments and complete thermal geometry are separate.

The separate `td-property-laws/1` interchange reads and writes the original
bracketed documents without a vendor installation, prior conversion or template.
Each entry retains its name, scalar switches, counted 1D tables and counted grid
vectors. Basic material laws cover conductivity along each property axis,
specific heat versus temperature, density/scales, effective emissivity, and
conductivity versus temperature and pressure. Grid storage varies temperature
first. The evaluator requires explicit `linear` or `previous` interpolation and
`error` or `clamp` extrapolation; these are declared owned policies, not a claim
that a vendor solver uses them. Temperatures are kelvin, pressures pascals and
thermophysical quantities SI. Angle tables use the serialized source coordinate;
the caller must establish the angle convention before physical evaluation.
Zero-valued source definitions remain representable in this interchange; they
cannot bypass the canonical material contract's strictly positive requirements.

Optical laws retain separate solar and infrared constants, reflected and
transmitted specularity, refractive-index ratios, angle tables, temperature
tables and the wavelength-dependent-radks switch. Temperature-dependent
absorptivity/emissivity takes precedence over all angle tables in that band.
Energy bounds are checked at the table knots. This two-band representation does
not claim arbitrary wavelength-spectrum or radiation-solver support.

Laminate/aggregate definitions retain ordered component references, thickness,
orientation, weights, conductivity scaling and override settings. Every component
of an active composite must resolve to a basic property in the document. Inactive
aggregate editor records on basic materials remain inert and are preserved. The interchange rejects missing,
composite-to-composite and cyclic references. It does not calculate effective
mixture properties or silently replace a composite with a constant. Unknown
fields, fusion, recession, thermoelectric and stress modes remain unsupported
by this semantic profile and retained by the byte-preserving document reader.

The new CLI commands write a new output directory and independently reparse it.
Law JSON contains engineering data and stays local; console/CI reports contain
counts and verdicts. They always report `native_ready=false` and `qualified=false`.
They are a separate format interchange, not a variable-law binding into `.fcst`
native execution. Existing `td-export-source --edits` can change a grid vector
using `{entry, field, values}`, or an existing component number using
`{entry, component, field, value}` with a zero-based component index. Counts,
references and modes remain fixed; all unselected source bytes are preserved.

## Prepare native temperature-dependent material input

`fcst td-prepare-materials ROOT materials.tdp model.json bindings.json thermal-input.json`
reads an independent TDP library and an existing canonical network. The TDP,
model, and bindings paths are relative to `ROOT`. The command writes a new
thermal-input v1 file for the native worker or, for case-free networks,
`fcst spatial-solve`. The converter reads files directly and requires no
external engine, vendor installation, or license. The
binding JSON has four required fields.

- `materials` maps exact TDP entry names to `minimum_K`, `maximum_K`, and
  `reference_K`. The reference temperature determines the nominal values shown
  on the canonical material. The worker receives the complete active tables.
- `node_storage` maps existing capacitive node UUIDs to `entry` and `mass_kg`.
  A node can supply `volume_m3` in place of `mass_kg`, using the material's
  constant density to derive mass. The map can be empty. Bound nodes derive initial capacity from mass and specific
  heat at their initial temperature. The worker integrates the resulting
  temperature-dependent heat storage during a transient solve.
- `interpolation` is `linear` or `previous`. In `previous` mode the preparation
  records every changed knot as a discontinuity.
- `extrapolation` is `error` or `clamp`. With `error`, each active table must span
  exactly the declared interval. With `clamp`, endpoints extend within the
  declared interval.

Supply `case_id` for a model with cases. The profile rejects a selected case
that overrides a bound node's initial temperature. It accepts basic
isotropic materials with constant density and constant or one-dimensional
temperature-dependent specific heat and conductivity. Composite, orthotropic,
pressure-dependent, and effective-emissivity modes remain outside this profile.
The source map binds the original TDP hash to each imported material. The
[synthetic fixture](../tests/fixtures/thermal/td-material-input.json) includes
a complete binding example. Full TD and source-version qualification remains open.

### Prepare a DWG with material-derived nodes

`fcst td-prepare-drawing ROOT network.dwg thermal-input.json` takes the same
material and interpolation policy, supplied through `--bindings` without
`node_storage`. It derives the node bindings from the DWG records. Supply the
FCST `--backend` receipt and `--work` directory, all five network unit options
used by `td-package`, plus `--mass-unit` (`kg`, `g`, or `lbm`) and
`--volume-unit` (`m3`, `cm3`, `mm3`, `in3`, or `ft3`). The bindings file and
output belong outside the captured source tree. The tree contains the drawing
and one TDP library, and the policy covers exactly the names referenced by
material-based nodes.

Static analysis of the 6.3 serialization and node export logic distinguishes
the material-use selector from the user-override flag. The mass/volume
selector identifies whether the same numeric field is a mass or a volume.
The reader applies this mapping to standalone capacitive `RcNode` v22
records with constant source inputs. The owned DWG workflow exercises both
selectors, changes a mass field, and reopens the edited drawing and unchanged
library through the conversion CLI. Other companion layouts, dynamic node
logic, overrides, and geometry-based assignments remain held. The prepared
thermal input carries both source maps and the full storage and material laws.

## Geometry and remaining format evidence

The complete RcRectangle v7/attribute-marker-54 and RcFdBrick v21 profiles now
consume all object data, Unicode text and handles, including subdivision boundaries,
attribute groups, expressions, ordered maps (including repeated keys), mesh
controls, face records, advection records, references and entity flags. The marker
is a serialization discriminator, not an inferred TD release. All 16 rectangles
and two bricks in the local example pass the complete readers. Together with
nodes/conductors/loads this covers 996 complete payloads. Unknown rectangle
attribute revisions retain a partial envelope; unsupported solids retain opaque
bytes. Neither status grants physical reconstruction.

Rectangle markers 55 and 56 and FD brick v23 support complete decoding and static
boundary export. Their additional attributes are retained. Serialized size
edits and thermal material assignment use the earlier validated rectangle and
brick layouts.

Owned `rectangle_payload`/`brick_payload` writers create those complete records
without an imported drawing or vendor template. The native factory writes their
actual class identities (`RCRECTANGLE`/`RcRectangle` and
`RCTD_FDBRICK`/`RcFdBrick`). A fresh native process verifies all fields/references.
`td-export-source --edits` can replace `serialized_parameters` with the same-size
array, changing at most two values per object. Parameter expressions must satisfy
the declared constant guard; every other bit/field and source file is checked.
Zero/one compression can expand by up to 128 bits. JSON source handles accept
safe integral numbers or decimal strings for uint64 identities; rounded numeric
aliases, booleans and duplicate identities reject. This interface edits serialized
source slots. A fresh geometry export uses the edited dimensions.

The reviewed two-expression rectangle and three-expression brick layouts allow
size edits through `serialized_parameters`. The positive X and Y sizes occupy
the first two values. A brick adds its Z size as the third value. Constant
expressions are required and other slots in these layouts are preserved.
Complete structural decoding explicitly reports
`thermal_semantics_decoded=false` and cannot promote a drawing to a native
constant network.

`fcst td-export-geometry ROOT network.dwg output.obj --backend RECEIPT --work WORK --length-unit mm`
exports geometry using the declared drawing length unit. OBJ coordinates are
in metres. Repeat
`--handle` with decimal DWG handles to select specific objects. With no handles,
the command checks all recognized geometry records, including known classes
whose layouts are still held. The OBJ object names retain source handles.
Keep derived geometry from restricted drawings local.

Pass a `TdMesher` or `TdMesherVA` v43, `TdFiniteElementMeshImporter` v39 or `TdScImporter` v6
handle to export its linked, already generated geometry. The export follows
declared drawing references and retains the linked element handles in OBJ.
Explicit generator selections allow up to 100,000 faces and all exports are
bounded to 16 MiB. The importer settings stay opaque. Project inspection
resolves declared `.scdoc` and `.dsco` paths inside the captured source tree.
The `.dsco` binding applies when the document is named by the supported
`TdScImporter` v6 layout. Native Discovery-generated DWG samples are pending.

```text
fcst td-compare-mesh-states before network.dwg after network.dwg comparison.json --before-handle 106 --after-handle 208 --backend RECEIPT --work WORK --expect changed
```

Select the same logical importer or mesher in both captures. The command
reports drawing and linked CAD hashes, node and element counts, and whether an
ordered connectivity and coordinate fingerprint changed. It allows an empty
starting mesh. Use paired initial-sync, parameter-change and reuse captures
with the same drawing units. DWG handle renumbering alone does not change the
fingerprint for distinct coordinates. The report also fingerprints named
DWG groups that contain selected nodes or elements and the source
submodel and node number assignments. Use `--expect initial` for an empty-to-meshed
transition, `--expect changed` for changed geometry between populated meshes,
or `--expect unchanged` for matching populated geometry, node assignments
and group memberships. Use `--expect retagged` for changed group memberships
on matching geometry and node assignments.
A failed expectation leaves the output path untouched. Companion changes are
reported separately.
The user conditionally accepted native TD Direct and TD Designer synchronization
and mesh regeneration because a licensed Thermal Desktop host is unavailable.
Live tests of initial synchronization, reuse, regeneration after edits and
thermal tag transfer are deferred with their paired DWG/CAD captures.

The exporter applies the drawing origin and right-handed basis, the local
translation and ordered rotations, and the stored normalized subdivision
boundaries. Static 6.3 code analysis establishes the size and transform layout.
The local rotation axes use the right-hand rule, and the translation occupies
the translation column of the local affine transform. [ObjectARX transform methods](https://help.autodesk.com/cloudhelp/2019/ENU/OARX-RefGuide/files/OREF-__MEMBERTYPE_Methods_AcGeMatrix3d.html)
The exported solid mesh covers its exterior. For disks, cylinders and spheres,
the exporter retains the literal partition boundaries and adds angular samples
at most 22.5 degrees apart. It joins the full-revolution seam and merges the
collapsed axis or pole vertices. The curved boundary is a tessellation for
display. Finite-element boundaries use the ordered source node coordinates.
Missing or unsupported node targets, nonzero node offsets, invalid element
geometry and dynamic primitive size, transform or subdivision expressions
produce diagnostics.

| TD geometry family | AC1032 coverage |
| --- | --- |
| Rectangle, disk, ellipse, cone, cylinder, sphere, ellipsoid, elliptic cone and cylinder | Static boundary export |
| Parabolic trough, paraboloid, offset paraboloid, torus | Static boundary export |
| Scarfed cone and cylinder | Static boundary export with either sign of scarf angle where the trim plane intersects every generator above the base. |
| Ogive | Static circular-profile boundary with full or partial sweep. |
| FD brick, solid cone, cylinder, sphere and ellipsoid | Static boundary export. Hollow ellipsoids support strictly nested full-sweep cavities with independent trims, plus proportional walls with matching normalized trims. |
| Polygon and FD mesh | Ordered connectivity and boundary export for reviewed `RcMeshFD` revisions, including marker 56. The historical `RcPolygon` C++ class is optional extended coverage. |
| Linear triangle, quadrilateral, tetrahedron, pyramid, wedge and brick | Ordered source nodes and static boundaries. Owned fixtures cover bounded legacy triangle, quadrilateral, tetrahedron, wedge and brick wrappers. Additional legacy serialization revisions are optional. Unmapped node selectors for required layouts remain open. |
| Quadratic triangle and quadrilateral | Four-face display tessellation through stored midside points where the edge assignment is unambiguous. The stored node order is preserved in the inventory. |
| Quadratic tetrahedron, pyramid, wedge and brick | Bounded wrapped solid layout, ordered source connectivity and a closed display boundary through stored midside points when each edge can be associated unambiguously. |
| Automatic mesh and CAD importer entities | Stored links for the reviewed profiles, including `TdMesherVA`, and saved-state mesh comparison. |

The conic and high-order boundaries are tested against analytic or synthetic
geometry. The legacy and quadratic-solid wrappers and the `TdMesherVA`
registration were reviewed against the installed reader and tested with owned
records. The user conditionally accepted layout validation based on this
evidence. The source inventory preserves the deferred original comparisons.

The catalog includes the geometry families exposed by TD's API. The class
catalog describes the product surface across releases. Serialized layout
support is tied to explicit wire versions and tested separately.
[OpenTD 2025 R2](https://developer.synopsys.com/docs/opentd-net8-reference-2025-r2/class_open_t_d_1_1_thermal_desktop.xhtml)
[OpenTD 2026 R1](https://developer.synopsys.com/docs/opentd-reference-2026-r1/net8-reference/OpenTD.ThermalDesktop.md)

The [WP-08 source inventory](../inventory/td-geometry-sources.md) records the
local drawing checks and the fixtures needed for additional geometry and
thermal coverage.

### Regenerate an FCST CAD project

```text
fcst td-sync-cad-mesh original.fcst edited-mesh.json edited.brep regenerated.fcst --mapping assignments.json
```

This command takes a fresh mesh from the pinned FreeCAD/Gmsh path and a
matching BREP. It writes a new FCST package and keeps the original package
intact. The host `fcst_host.cad_mesher.regenerate` entry point runs the pinned
mesher asynchronously and prepares the same portable output in memory.
With unchanged geometry and region names, it reapplies the accepted material
and boundary settings and reuses an identical saved mesh. A geometry or region
change requires a `region_map` covering all old and new regions one-to-one and
a `face_map` matching every previously assigned face to a distinct new face.
A total-power boundary keeps its integrated power on the regenerated facets.
The new package contains recalculated conduction inputs. Previous solver
results remain in the source package. Verification of native TD Direct and TD
Designer actions and DWG regeneration falls under the conditional acceptance
above.

### Prepare a native conduction mesh

```text
fcst td-prepare-spatial ROOT network.dwg thermal.json --backend RECEIPT --work WORK --properties materials.tdp --length-unit mm --temperature 300 --temperature-min 250 --temperature-max 450
fcst spatial-solve thermal.json --worker WORKER --mode transient --end 60 --output result.json
```

The converter uses the DWG subdivision and transform to build quad4 cells
for single-layer rectangles and interior hex8 cells for homogeneous bricks.
It reads the rectangle's top material and thickness and the brick's assigned
material. `--properties` names the TDP companion inside the captured source
tree. Material names match case-insensitively and density, specific heat and
conductivity must be present. The length unit applies to geometry and
thickness. Initial temperature and the material validity interval are in
kelvin. The output records the source revisions and maps each DWG handle to
its generated submodel.

The mesh uses FCST-generated conduction nodes with volume-weighted thermal
capacity. Bodies are independent and the default boundaries are insulated. Basic material
conductivity can be isotropic or orthotropic. Orthotropic axes follow the
transformed primitive axes. The converter binds active temperature-only
conductivity and specific-heat tables using piecewise-linear interpolation on
the declared interval. Every active table must cover that interval. The
converter also supports constant, axis-aligned laminates of basic materials and
constant basic-material aggregates with exact series or parallel weighting per
axis. The volumetric heat capacity accounts for the mass of each constituent.
Pressure-dependent tables, variable composites, active layering, advection and
dynamic geometry remain held. Curved and finite-element bodies have geometry
export support. Their native thermal reconstruction, contacts, radiation and case
settings remain open. Use repeated `--handle` arguments to select bodies when the complete
selection exceeds the 16 MiB thermal JSON input limit.
The owned DWG reader and the FCST worker require no vendor runtime or license.

Add `--source-node-ids` to require complete saved primary `RcNode` attachments
on every selected body. The importer checks the reverse association and matches
the stored position in the transformed grid. Edge nodes map to FCST conduction
vertices in `TD.DWG.FD-NODE`. Centered nodes map to their containing FCST elements
in `TD.DWG.FD-CELL` for provenance. Each entry retains the DWG handle, submodel
and source node number. Incomplete lattices, offsets, secondary node groups,
shared nodes and duplicate submodel/number pairs are held. The solver uses the
first-order mesh in both modes.

Add `--face-load LOAD_HANDLE --power-unit mW` (or `W`) to bind one selected
literal `RcHeatLoad` v17 total-power record to a single face of a selected FD
brick. The documented markers `1`, `2`, `4`, `8`, `16`, and `32` select
XMIN, XMAX, YMIN, YMAX, ZMIN, and ZMAX in local brick coordinates. The adapter
distributes power over the face triangles in proportion to their area and records
the load handle, brick handle, and marker in the `TD.DWG.FACE-LOAD` source entry.
The supported load uses one entity connection and the reviewed constant field
profile. Time tables, expressions, named domains and combined markers are held.
Other source loads and case settings remain outside this preparation path.
[OpenTD connection and marker semantics](https://developer.synopsys.com/docs/opentd-2024-r2/getting-started/creating-td-model/connections-handles-markers-domains.md)

### Prepare saved FD and FE thermal models

Pass `--formulation fd` for a saved Cartesian rectangle or FD brick. The result
contains actual source-numbered thermal nodes, axial conductances and
control-volume capacities. Centered nodes use the stored cell boundaries.
Edge nodes use midpoint control volumes truncated at the body boundaries.
Reciprocally shared primary nodes accumulate storage and parallel links when
all owning bodies are selected in the same preparation. The path accepts
constant conductivities, including independently scaled local axes, and
temperature-dependent specific heat for a single material at a node. The
optional literal face load is distributed by the selected control-volume areas.

Pass `--formulation elements` to import saved linear triangles, quadrilaterals,
tetrahedra and bricks. Ordered node handles define the cells, and shared handles
give a single thermal node across the selected elements. A node accumulates
storage from each attached material. Quadrilateral and brick mappings use
shape-function weights at the integration points. The path accepts supported
isotropic TDP laws and can retain FE importer references while using the saved
connectivity. An empty inactive aggregate card on a basic material is accepted.

Both modes require `--node-temperature-unit K`, `degC`, or `degF` when a selected
body includes a saved constant-temperature node. The caller-declared kelvin
temperature still initializes diffusive nodes. Use `spatial-solve` for either
output. The default `--formulation fe` remains the first-order mesh generated
from the geometry of a rectangle or brick.

Source comparison for the Cartesian path covered seven saved TD 6.3 rectangles
and checked 151 capacities and 240 conductances against their generated SINDA
deck. One further rectangle uses an active property expression. The saved FE
path imported 103 source quadrilaterals and 127 nodes from an original drawing
and passed a native uniform-temperature steady solve.
Analytic fixtures cover all four supported FE topologies and the FD thermal
transient. [Scope and verification evidence](../plans/evidence/WP-08.json)

Remaining independent implementation includes further surface, solid and mesh
classes, automatic mesh regeneration, complete material and optical assignments,
source geometry-to-node and face coupling, additional material-derived node
modes, and case, orbit/environment and dynamic source constructs. Unknown fields
and objects required by the 6.3 profile still prevent full native import of the
available example. Optional serialization revisions and the historical
`RcPolygon` class need their own format and fixture evidence for any future
coverage claim. A drawing that depends on an unsupported object still receives
an unsupported or partial-conversion diagnostic.
The closed-network, property, array and preservation work above does not depend
on WP-09/WP-11/WP-12. Their paired ESATAN and owned-engine comparisons remain
separate Q1 completion dependencies. No user-executed acceptance is required.

See the decision and `adapters/libredwg/README.md` for pinned provenance and
component license obligations. Raw inventories and source data remain local.

## SINDA 6.3 constant-network profile

`fcst_exchange.sinda.SindaAdapter` reads the declared
`sinda-6.3-network/1` ASCII subset. Units are supplied explicitly through
`SindaUnits(temperature, capacity, conductance, power, time)` and checked against
the frozen native dimensions. File extensions never select units or grammar.

Supported declarations:

- `HEADER REGISTER DATA`: immutable scalar registers with constants, identifiers,
  parentheses, unary signs and `+ - * /`; SINDA `D` exponents are recognized.
  Resolution is bounded and detects unresolved symbols/cycles. No source is evaluated
  through Python `eval`, Fortran, shell commands or arbitrary function calls.
- `HEADER NODE DATA, SUBMODEL`: `id, temperature, capacity`. Negative declaration
  IDs mean prescribed boundary nodes with zero capacity; positive IDs with positive
  capacity are capacitive, and positive IDs with zero capacity are algebraic.
  References use the absolute node number. Submodel names are case-insensitive.
- `HEADER CONDUCTOR DATA, SUBMODEL`: `id, from, to, conductance` for positive IDs
  and linear scalar conduction. Cross-submodel references use `SUBMODEL.number`.
  Negative radiation-conductor IDs stay explicitly unsupported.
- `HEADER SOURCE DATA, SUBMODEL`: `node, power`, including negative cooling loads.
- Single-line static node `GEN start,count,step,temperature,capacity` and conductor
  `GEN start,count,idstep,from,fromstep,to,tostep,value`. Expansion is bounded and
  inventories every generated identity. Dynamic generators and continuation logic
  are retained instead of guessed.
- `INSERT filename`, including quoted filenames with spaces/parentheses, scoped
  to the containing file's directory and inherited source section. Quoted dollar
  signs cannot hide invalid include paths. Dollar suffixes outside quotes are
  comments; fixed-form column-one `C`, `*` and `!` comments retain original bytes.

The static numeric profile also supports bounded integer powers and the explicit
intrinsics `ABS`, `SQRT`, `EXP`, `LOG`, `SIN`, `COS`, `MIN` and `MAX`. Arguments are
parsed as owned syntax trees; imported functions, function-shadowing registers,
Python numeric extensions, malformed delimiters, overflow and literal underflow
reject. Commas inside intrinsic arguments remain part of that expression.

`ARRAY DATA` supports numbered `id = values` declarations, line continuations,
static register expressions and bounded `SPACE`/`ALLSAME` allocation. Integer/real
storage kinds and submodel identity are retained. Mixed storage without a mapped
source option, ambiguous legacy syntax, dynamic allocation, malformed/duplicate
IDs and budgets fail. Unreferenced constant arrays can accompany a native network;
active consumers still need reviewed translation. Single-line literal-array
preservation edits retain identity, length and storage kind. `sinda_arrays.table_ast`
requires explicit axis/value units, input binding, interpolation, extrapolation
and discontinuities; array shape alone never selects these semantics. It produces
IR for the normal canonical type/reference validator, not an implicit source solve.

`END OF DATA`, header spelling, whitespace, comments and line endings survive
unchanged export. Repeated/ambiguous inserts, section leakage, cycles, missing
files, traversal, absolute/network/device paths, links/hard links, case aliases
and size/depth/entity budget overruns fail closed. Default limits reuse WP-07's
128 files, 1 MiB/file, 8 MiB total, 10,000 records and depth 32.
Noncomment data after `END OF DATA`, ambiguous terminators inside INSERT files
and data headers without an explicit submodel also reject native reconstruction.

Other property-array consumers, runtime controls/cases, dynamic registers, unreviewed procedures,
advanced radiation/fluid constructs and unknown syntax remain inert, with explicit
source locations and fidelity limits. This profile does not claim complete SINDA
language execution. Unsupported required semantics block native readiness and
controlled edits; complete unchanged source copies can still preserve opaque data.

The parser maps its reviewed subset into the frozen canonical model, with stable
submodel/node/conductor/load identities and dimension/temperature checks. Per-record
and per-operation reports use the shared fidelity schema. Static parsing cannot
qualify source execution, editing, the native solver or an entire compatibility profile.

### Prepare time-dependent point loads

`fcst sinda-prepare-transient ROOT network.sin request.json --temperature-unit K --capacity-unit J/K --conductance-unit W/K --power-unit W --time-unit s --end 120`
binds the documented `TVS node, time-array, power-array, factor` and
`PER node, time-array, power-array, factor, phase, period` source declarations.
The paired arrays must have real storage, equal lengths, and the same submodel.
References can be local or submodel-qualified. Factors and periods can use the
supported immutable registers. This profile supports one source declaration per
node and zero phase displacement for `PER`.

`fcst td-prepare-transient ROOT network.dwg request.json --backend RECEIPT --work WORK --temperature-unit K --capacity-unit J/K --conductance-unit W/K --power-unit W --time-unit s --end 120`
reads a closed DWG point network with literal, single-node RcHeatLoad v17 time
tables. The active time mode selects the table, the stored multiplier scales
its power, and the final time defines its cycle period. TD steady-only
selection stays out of the transient request.

Both commands accept `--samples` and write a bounded JSON request outside the
source tree. The run starts at zero and `--end` is in seconds. Pass the request
to `fcst-worker --thermal-transient` on standard input. The worker interpolates
linearly, clamps nonperiodic loads outside their tables, and clips steps at
table knots. At cycle resets it integrates the left limit and reports the
right-hand power at the reset time. Dropping the time tables prevents execution.
Source procedures, temperature-dependent sources and unsupported control or
geometry modes remain held. This covers native power-law execution for the
declared subset. SINDA timestep parity and full TD/SINDA qualification remain open.

## Source export and portable packages

`SindaAdapter.export` uses WP-07's atomic new-tree exporter through an explicitly
supplied trusted adapter. Supported `Patch` edits bind exact source byte ranges,
original hashes, record kinds and identities. GEN identity templates cannot be
changed by a value patch. The complete copied closure must reopen and validate;
all other bytes remain unchanged. Opaque content, stale sources, undeclared files,
existing destinations and unsafe edits reject publication to the new tree.

`package_sinda` persists a fully reconstructed import in manifest v2. Vendor names
map to safe hash-derived package paths; an inert evidence map retains the original
relative names and dependency graph. Exact original bytes are preserved. Packages,
source maps and fidelity inventories containing real source data remain local
until independently cleared for publication.

## New-model SINDA export

`fcst sinda-write-model native.fcst new-source` with the same explicit unit flags
as preview writes a deterministic new constant-network deck. It accepts only
submodels, nodes, linear conductors and scalar loads, assigns stable source IDs
and reopens the deck through the independent parser before an atomic commit.
Every mapped quantity/identity/reference must match within the declared numeric
precision. Unsupported fields, overlapping load aggregation and unrepresentable
precision fail before publication. Labels are escaped inert annotations; the
receipt records native-to-source identities. No original deck or vendor is needed.

## Optional external reference: OpenTD sidecar and copied DWG projects

`adapters/opentd63/Program.cs` is owned adapter source compiled against the installed
API. `Runtime.probe()` and `discover_runtime()` only read installation metadata and
hashes: they do not connect to TD, start AutoCAD, read keys or test out a license.
`probe_td.py --api-smoke` builds the sidecar and tests actual API dimensional types
and a factory-created node DTO without opening a drawing or invoking a solver.
Binary/source/compiler hashes seal cached builds; changed bytes require a new build
and a newly reviewed execution hash.

Host operations require all installed prerequisites and `HostAuthorization`, bound
to the exact sidecar, source drawing, reviewed fixture kind and controlled source-open
policy. The controlled licensed host must prevent unreviewed drawing-associated code
from acquiring authority; that security policy is a qualification prerequisite.
Source text cannot create registrations, grant authorization or supply commands.

`capture_project` freezes a bounded complete project tree, including companion
property databases and empty directories. Defaults are 2,048 files, 64 MiB/file,
256 MiB total, depth 32, a 180-second watchdog and 4 GiB process-tree memory.
Links, case aliases, modified originals and original/derived tree overlap fail.
`OpenTdAdapter` works only on new copied trees in its job's `project/` directory;
request/response/control files stay outside that source copy.

The sidecar always requests `START_NEW_TD` with a hidden window and never attaches
to a user's existing document. It sets API working units to SI and uses `GetModel`
to inventory geometry, nodes, submodels, GMM/TMM assignments, thermal/optical
properties, cases, controls, dependencies and source logic. Complete structured
IR retains non-native data. Generic DWG content without a thermal network is labeled
`geometry-only`. Only reviewed constant network fields map into native entities;
unmapped geometry/material/table/case/logic semantics remain explicit and block
native readiness. Empty SDK code-unit descriptors are not mistaken for executable
logic; nonempty source procedures stay inert.

Supported API edits use a closed field allowlist: node temperature/capacity,
linear-conductor value, scalar heat load, rectangle dimensions/thickness, constant
material properties and optical `Alph`/`Emis`. Numeric/range/identity checks happen
before copying/opening. The copied source is saved, closed, then inspected in a
separate process and fresh TD instance. Every unrequested semantic field must match;
dependency mappings bind actual copied bytes rather than merely matching filenames.
Opaque source logic/cases and unresolved dependencies hold edits. These paths
compile against the real installed API, but licensed save/reopen/run acceptance is
still unqualified without a host.

Windows Job Objects bound memory, process count and descendant lifetime; wall time,
logs and the job tree are bounded. Raw compiler/vendor logs and complete inventories
remain local. A working directory is not an OS filesystem/network sandbox: only
reviewed installed tools and controlled host policies are supported.

## Reference runs, result queries and qualification

The sidecar can construct an owned two-node reference model and steady/transient
cases, then run them through TD/SINDA on an authorized licensed host. It cannot
execute arbitrary imported cases through that reference entry point. Frozen criteria
in `ci/td-reference-criteria-v1.json` compare the external results with independent
constant-network analytic solutions, including temperature identity and time-grid
checks. Results remain `reference_external`; passing this experiment cannot close
an owned-engine gate.

`read_print` implements the declared assigned-value TPRINT/QPRINT subset: explicit
`TIMEN = number` frames, `SUBMODEL NAME = identifier` context, and `T number=value`
or `Q number=value` rows. Units, quantity, namespace prefix and interpolation policy
are explicit. Missing/duplicate/unmapped samples, partial frames, invalid units and
nonmonotonic time grids fail. Original result hashes and unit/sign/time provenance
survive conversion to WP-07's SI results/query interface. Other vendor output layouts
require separately reviewed readers and are not guessed.

`td_qualification.assess` now requires the independent product profile, complete
class/dependency coverage, offline vendor-absent import/edit/export/reopen and
new-model export evidence with exact codec/input/output hashes. A vendor call
attempt or unresolved required class blocks qualification. Owned thermal/radiation/
environment comparisons and paired ESA evidence remain required. Licensed hosts
are optional external reference infrastructure, not product prerequisites.
Missing/stale/duplicate cases, SDK shims, parser-only tests, upstream output and
external fallback labels cannot close the independent product gates.

```text
fcst td-probe
fcst sinda-preview source network.inp --temperature-unit degC --capacity-unit J/K --conductance-unit W/K --power-unit W --time-unit s
python tools/check_td.py --report .local/td.json
python tools/probe_td.py --api-smoke --report .local/td-probe.json
python tools/run_td_reference.py --report .local/td-reference.json
```

The reference driver fails with a bounded blocked report when no licensed host
exists. A runner-local private profile can specify the host, authorization decision,
reviewed sidecar hash, source-open policy hash and explicit source-output paths.
It is never uploaded or inferred from imported model content. Run the licensed
reference driver only on an isolated local system with a reviewed build.
Public workflows use synthetic inputs and cannot dispatch the licensed run.

## Unattended verification and publication privacy

Both Windows drivers run the frozen `ci/td-acceptance.json` cases and upload only
privacy-cleared `td.json` summaries. They cover real SINDA grammar, static GEN,
byte preservation, package reconstruction, CLI use, unsafe includes, static arithmetic,
source logic inertness, controlled edits, TPRINT identity/time/units, source-copy
guards, native-readiness limits and false-qualification rejection. Public tests
never claim licensed TD execution; the separate installed-API smoke is local evidence.

TST-021 scans actual adapter/C#/native bridge/configuration/patch sources, preserved
third-party notices, locked public provenance, fixtures, summaries, evidence and final
GitHub prose. Policy v5 inspects `.cs`, native `.h` and `.patch` text with unchanged sensitive
patterns, binary rejection and inspection budgets. Originals, property databases,
DWG/deck/result bytes, private profiles, compiled sidecars, vendor DLLs and raw logs
stay local. Scan staged bytes and outgoing history before upload; the scopes may
be scanned separately, and neither may be omitted. No scanner finding is suppressed
to publish a fixture or report.
Complete geometry tests use independently owned parameter/attribute/mesh records;
private originals, decoded structures, source-handle maps, generated DWG files and
raw reference/build/CLI logs stay local. Public evidence includes profile counts,
hashes and verdicts only. TST-021 executes `tests/test_td_geometry.py`, the frozen
native fresh-process workflows and exact staged/history/report/prose preflight.
The curved and finite-element geometry tests use owned wire fixtures. The
variable-material acceptance uses an owned DWG/TDP pair and checks native flux,
conservation, heat capacity and integrated enthalpy in both Windows presets.
Scan these sources, pins and bounded verdicts under TST-021 before publication.

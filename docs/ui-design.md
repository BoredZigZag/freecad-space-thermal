# FCST Thermal workbench design

**Selected layout — Compact ribbon and collapsible lower panel.** This document controls the
workbench layout and command presentation for the [analyst workflows](../spec/FreeCAD-Space-Thermal-Specification.md#8-analyst-workflow-and-results).
The [implementation plan](../plans/FCST-Implementation-Plan.md) governs delivery.
The [workbench guide](freecad-workbench.md) describes the current implementation.

## Layout decision

Use five persistent tabs in this order. Keep one row of frequent actions
under the active tab, with labeled icons and an icon-bearing **More** menu
for occasional actions. Keep the model browser and selection inspector
on the left. Give the rest of the main view to the FreeCAD viewport.
Switching tabs preserves the active document, camera, selection and case.
It never starts a solve or commits an edit.

The selected layout and the visual and interaction rules below govern new
and revised UI. Specific editor fields, commands promoted to the first row
and example data illustrate the design.
They do not change the delivery scope or establish that a feature has shipped.

```text
┌─ FCST Thermal ▾ ── Orbiter.FCStd ───────────────── Hot orbit ▾ ─ R07 ┐
│   Model     Properties     Analysis     Cases & Solve     Results   │
│   Contours      History      Heat flow      Balance        More ▾   │
├────────────────┬────────────────────────────────────────────────────┤
│ Model browser  │                                                    │
│   Radiator     │               CAD viewport                         │
│   Avionics     │               Selected radiator outlined           │
│   Solar wing   │                                                    │
├────────────────┤                                                    │
│ Probe RAD-01   │                                                    │
│ 307.8 K        │   600 s ───────●───────        270 ░▒▓ 326 K       │
├────────────────┴────────────────────────────────────────────────────┤
│ Temperature history                 Time (s)                    ⌄   │
│    Linked chart and sample cursor             Probe and case details│
├─────────────────────────────────────────────────────────────────────┤
│ Mappings valid                                FCST native · Current │
└─────────────────────────────────────────────────────────────────────┘
```

### Collapsible lower panel

Use one collapsible lower dock for tasks that benefit from extra width.
The left inspector answers “what is selected?” The lower dock shows only
the current operation. Opening the next operation replaces the previous
one after any pending edit is applied or discarded. Keep a clear route
back to the full viewport. For simple values use the inspector.
Collapse leaves a labeled header and keyboard-accessible expand control.
Preserve panel selection, sampled time, units and ongoing jobs across collapse
and restore. Keep progress and cancellation accessible while collapsed.
Scope the panel and its data to the active document. Hide both docks when
leaving the workbench. Restore only the active project's docks on return.

Use this same dock for subdivision, meshing, assembly, entity edits and
solver settings. Replace the task picker with an icon and the editor title
while editing. Keep the diagnostic and action buttons below the scrolling
fields. A second task request brings the pending edit back into view.
Save, Apply or Cancel returns to the previous review page and fold state.
Escape cancels when focus is in the editor. A CAD source without a thermal
project can own a temporary subdivision or meshing panel.

Keep the subdivision grid beside the inputs across all tabs. Automatic FEM
hands the selected shape to the mesh editor. Show material and mesh inputs
beside face conditions. Keep mesh progress and Cancel mesh available in the
folded header. Put CAD coverage and assembly links on separate tabs.
Separate editable entity properties from identifiers and references.

The following views guide migration. Never display sample commands or
synthetic values as if they were available in the installed application.

| Open | Lower dock | What stays visible in the viewport |
| --- | --- | --- |
| Model → Subdivide | Plan view, mode, X/Y node counts, physical and reservoir totals, Apply and Cancel | Selected plate, grid and node locations |
| Properties → Materials or Optics | Library rows, units, selected property and target | Selected body or signed face |
| Analysis → Heat load or Orbit | Power history or orbit diagram alongside input fields | Target footprint or orientation |
| Cases & Solve → Cases | Case list, settings and validation, then progress with Cancel | Submitted geometry with revision and run status |
| Results → History | Time series, linked cursor and case comparison | Temperature field, scale, units and time control |

Keep project-wide commands under **FCST Thermal**, including open, coordinated
save, import, export, undo and CAD reconciliation. Keep the current case and
revision visible. An exchange preview identifies unsupported content before
any transfer. Group parameter sweeps and run history with cases, and sensor
correlation and reporting with results. Preserve FreeCAD's own menus,
navigation and dock controls.

## Five workflow views

Each row describes one view of the same document. The first four commands get direct access. The last column opens from **More**. Use the icon named in parentheses wherever a primary command appears.

| Workflow | Direct commands and icon concepts | More |
| --- | --- | --- |
| Model | Primitive (outline box), Capture face (selection corners), Subdivide (grid), Regions (joined faces) | FEM mesh, Link CAD face, Local frame, Node mapping |
| Properties | Materials (book), Optics (sun), Assign (brush), Check (checklist) | Material axes, Coatings, Bulk edit, Unassigned faces |
| Analysis | Conductor (linked endpoints), Heat load (bolt), Radiation (rays), Orbit (globe) | Heater control, Contact, Surface normals, Eclipse periods |
| Cases & Solve | Cases (folders), Settings (sliders), Validate (checked list), Solve (play triangle) | Duplicate case, Parameter sweep, Run history, Diagnostics |
| Results | Contours (thermometer), History (line plot), Heat flow (opposed arrows), Balance (scales) | Flux vectors, Heater duty, Compare cases, Export report |

### Model

Draw the selected radiator with a continuous outline, a leader to its thermal ID and a marker at each actual node. In a centered 4 × 3 preview show **12 physical nodes** and a separate auxiliary reservoir count. Keep lumped, manual and automatic FEM modes in the subdivision editor. Label manual inputs as node counts. Show affected links before Apply. Cancel removes the preview and leaves the saved model unchanged.

### Properties

Keep the face selected. Replace node markers with assignment coverage. Show material, optical finish, applicable side and coverage in the inspector. **Check** lists missing and ambiguous assignments first. Selecting a row locates the corresponding geometry. Use hatching and a warning icon on a missing face so the gap remains visible in grayscale.

### Analysis

Show only the active engineering overlay by default. A selected conductor highlights both endpoints. A heat load shows the target footprint, total power in W and direction when relevant. Keep normals and local axes independently switchable. Use arrowheads for direction and distinct symbols for a prescribed load and a computed flux.

### Cases & Solve

Show the active case, solver identity, steady or transient mode and time interval. Let the case list expand on demand. Validate opens a selectable list of problems. During a run, show progress and **Cancel** in place of Solve. Keep the viewport available. Indicate cancellation in progress until the worker confirms it. Preserve the submitted revision when the live model changes.

### Results

Reserve a slim strip below the model for time, units and a labeled scale with fixed bounds across the run. Selecting a node updates the probe and any open history, heat-flow or balance view. Open charts in a resizable bottom dock on demand. After an edit, remove current contours and show **Results out of date**. Historical review explicitly identifies its case and revision.

## Visual and interaction rules

- Give every action a recognizable icon, including dropdown items, context actions and dialog buttons. Use the same icon, command name and accessible name everywhere. Use a grid for Subdivide and a triangle mesh for FEM. Distinguish optical properties from radiation exchange with a coated surface versus outgoing rays.
- Use 16 px menu icons, 20 px toolbar icons and scalable sources for high DPI. Align icons on a common grid. Use FreeCAD's system typeface and theme colors. Prefer blue line icons, a teal active indicator and a neutral frame. Keep the contour ramp exclusive to results.
- Keep a visible label on primary actions by default. For icon-only shortcuts, show the command name, shortcut if assigned and any unavailable reason on hover or keyboard focus. Show a chevron only when a menu opens.
- Keep menu order stable. Show the full named command list through the keyboard-accessible FCST Thermal menu. Context menus duplicate relevant actions. An unavailable action explains its prerequisite. Escape dismisses a menu or cancels a preview. Changing workflows alone never commits an edit or starts a solve.
- On narrow windows, collapse labels before moving trailing actions into **More**. Keep a labeled workflow selector, the selection, validity and active run controls reachable. Avoid opening a second permanent inspector.

## Automated acceptance for implementation

Exercise collapse and restore with an active selection, time sample and
running job. Switch documents and workbenches, then close the owning
document. Verify that hidden controls cannot dispatch to a different project.

1. Exercise the same radiator through all five areas in the installed workbench. Assert stable selection, camera, object identity and revision on navigation.
2. Enumerate registered actions, including submenu and context entries. Check for an icon, accessible name, keyboard route and a matching command ID across entry points.
3. Exercise dropdown access, disabled reasons, Escape, preview, Apply, Undo and reopen. Verify the physical count, separate reservoirs and assignment links against model data.
4. Exercise hot and cold cases, cancellation, failure, stale results and explicit historical review. Compare displayed probe values, units, scale bounds and budgets to the selected run.
5. Check light and dark themes, narrow and wide docks and display scaling. Detect clipped controls and inaccessible overflow items. Use synthetic reference views to supplement state and numerical checks.

Retain the same UI command identifiers across the ribbon, menu and context routes. Record which views were tested against the installed workbench. Mockups and synthetic example values do not qualify a solver or a delivered workflow.

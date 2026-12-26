# FCST Thermal workbench design

**Selected layout — Feature tree and task windows.** This document controls the
workbench layout and command presentation for the [analyst workflows](../spec/FreeCAD-Space-Thermal-Specification.md#8-analyst-workflow-and-results).
The [implementation plan](../plans/FCST-Implementation-Plan.md) governs delivery.
The [workbench guide](freecad-workbench.md) describes the current implementation.

## Layout decision

Keep one permanent FCST sidebar. Its entire content is the thermal feature
tree. Reserve the rest of the workspace for the FreeCAD viewport. Provide
five tabs with one row of frequent commands and an icon-bearing **More**
menu for occasional actions. Do not add a bottom bar, selection inspector,
persistent result strip, or case controls to the workspace. Leave FreeCAD's
own menus, document tabs and status area under host control.

```text
┌────────────────────────────────────────────────────────────────────────┐
│ Project ▾   Model   Properties   Analysis   Cases & Solve   Results    │
│ ◇ Primitive    □ Capture face    ⊞ Subdivide    ⧉ Regions    ••• More  │
├───────────────────┬────────────────────────────────────────────────────┤
│ ▸ Submodels       │                                                    │
│ ▾ Nodes           │                                                    │
│   Radiator        │                 FreeCAD viewport                   │
│   Panel           │                                                    │
│ ▸ Conductors      │                                                    │
│                   │                                                    │
└───────────────────┴────────────────────────────────────────────────────┘
```

The interaction references are the separate list and run controls in
[C&R's Case Set Manager example](https://www.crtech.com/sites/default/files/files/Install_instructions/ThermalDesktopInstall_licensed.pdf#page=6)
and the tabbed surface editor in the
[TD Direct guide](https://www.crtech.com/sites/default/files/files/Guides-Manuals/Protected/TDDirectUsersGuide.pdf#page=103).
Use original symbols and FreeCAD's native window controls.

### Task windows

Open resizable, modeless windows on request. Double-click a feature to
edit it. Put frequently used fields first, in a single readable column.
Use a separate tab for full identifiers and structured data. Keep controls
at least 30 logical pixels high and primary buttons at least 32. On a small
display scroll the form inside the window. Keep the actions in reach.
When a full tab row would clip a label, replace it with a named page picker
and preserve the selected page. Restore the tabs when space permits.

Use labeled controls for all structured inputs. Expose typed quantities,
matrix cells, reference choices and repeatable rows. Keep JSON at the file
and service boundaries. In heat-flow review, use names, units and searchable
rows. Keep solver IDs available for inspection in tooltips. Match values
by the node, conductor or residual equation ordering supplied by the result.

```text
┌─ Edit node ─────────────────────── × ┐  ┌─ Case manager ────────────── × ┐
│ [Properties]  Details               │  │ Case               Mode        │
│ Label          [Radiator         ]  │  │ Hot                Steady      │
│ Capacity       [2       ] [J/K ▾ ]  │  │ Cold               Transient   │
│ Temperature    [310     ] [K   ▾ ]  │  │                               │
│                                     │  │ Run state                     │
│                  [Save]   [Cancel]  │  │ [Run] [Settings…]     [Close] │
└─────────────────────────────────────┘  └───────────────────────────────┘
```

- Show one pending edit per document. Another edit request raises the
  existing draft. Keep read-only review available alongside it.
- Save or Apply validates before committing. Cancel, Escape or the editor's
  title-bar close discards changes. Closing the mesh editor stops its job.
- Close review windows independently. Closing the case manager leaves an
  active solve running. Reopen **Cases** or use **More → Cancel solve**.
- Hide windows with the owning document or workbench. Restore only those
  left open. Release all associated windows on document close.
- Switching workflow tabs preserves camera, selection, case and revision.

## Five workflow views

| Workflow | Frequent actions | Window organization |
| --- | --- | --- |
| Model | Primitive, Capture face, Subdivide, Regions | Subdivision beside live preview. Separate mesh, coverage and assembly pages. |
| Properties | Material, Optics, Edit selection, Check mappings | Properties and Details tabs. Open mapping rows on demand. |
| Analysis | Conductor, Heat load, Environment, Control | Entity-specific values and references. Edit values and units in Details. |
| Cases & Solve | Cases, New case, Settings, Solve | Case list, run state and actions together. Separate time and tolerance settings. |
| Results | Contours, History, Heat flow, Open field | History and balance tabs with shared sample, unit and scale. |

The following examples describe the intended graphics for each workflow.
Show only commands and values supported by the active model.

### Model

Draw the selected radiator with a continuous outline, a leader to its thermal ID and a marker at each actual node. In a centered 4 × 3 preview show **12 physical nodes** and a separate auxiliary reservoir count. Keep lumped, manual and automatic FEM modes in the subdivision editor. Label manual inputs as node counts. Show affected links before Apply. Cancel removes the preview and leaves the saved model unchanged.

### Properties

Keep the face selected. Replace node markers with assignment coverage. Show material, optical finish, applicable side and coverage in the assignments window. **Check** lists missing and ambiguous assignments first. Selecting a row locates the corresponding geometry. Use hatching and a warning icon on a missing face so the gap remains visible in grayscale.

### Analysis

Show only the active engineering overlay by default. A selected conductor highlights both endpoints. A heat load shows the target footprint, total power in W and direction when relevant. Keep normals and local axes independently switchable. Use arrowheads for direction and distinct symbols for a prescribed load and a computed flux.

### Cases & Solve

Show the active case, solver identity, steady or transient mode and time interval. Let the case list expand on demand. Validate opens a selectable list of problems. During a run, show progress and **Cancel** in place of Solve. Keep the viewport available. Indicate cancellation in progress until the worker confirms it. Preserve the submitted revision when the live model changes.

### Results

Keep time, units and a labeled scale with fixed bounds in the results window. Selecting a node updates the probe and any open history, heat-flow or balance view. After an edit, remove current contours and show **Results out of date**. Historical review explicitly identifies its case and revision.

## Visual and interaction rules

- Give every action a recognizable icon, including dropdown items, context actions and dialog buttons. Use the same icon, command name and accessible name everywhere. Use a grid for Subdivide and a triangle mesh for FEM. Distinguish optical properties from radiation exchange with a coated surface versus outgoing rays.
- Use 16 px menu icons, 20 px toolbar icons and scalable sources for high DPI. Align icons on a common grid. Use FreeCAD's system typeface and theme colors. Prefer blue line icons, a teal active indicator and a neutral frame. Keep the contour ramp exclusive to results.
- Keep a visible label on primary actions by default. For icon-only shortcuts, show the command name, shortcut if assigned and any unavailable reason on hover or keyboard focus. Show a chevron only when a menu opens.
- Keep menu order stable. Show the full named command list through the keyboard-accessible FCST Thermal menu. Context menus duplicate relevant actions. An unavailable action explains its prerequisite. Escape dismisses a menu or cancels a preview. Changing workflows alone never commits an edit or starts a solve.
- On narrow windows, collapse labels before moving trailing actions into **More**. Keep a labeled workflow selector, the selection, validity and active run controls reachable. Keep all task-specific controls in windows.

## Automated acceptance for implementation

In `HOST-TASK-WINDOWS`, check the tree-only sidebar, absence of any FCST
bottom dock, field sizing, adaptive pages, structured input, named heat-flow rows, editor rejection, review close and reopen, sample
retention and cancellation. Switch documents and workbenches, then close
the owner. Verify that hidden controls cannot affect a different project.

1. Exercise the same radiator through all five areas in the installed workbench. Assert stable selection, camera, object identity and revision on navigation.
2. Enumerate registered actions, including submenu and context entries. Check for an icon, accessible name, keyboard route and a matching command ID across entry points.
3. Exercise dropdown access, disabled reasons, Escape, preview, Apply, Undo and reopen. Verify the physical count, separate reservoirs and assignment links against model data.
4. Exercise hot and cold cases, cancellation, failure, stale results and explicit historical review. Compare displayed probe values, units, scale bounds and budgets to the selected run.
5. Check light and dark themes, narrow and wide docks and display scaling. Detect clipped controls and inaccessible overflow items. Use synthetic reference views to supplement state and numerical checks.

Retain the same UI command identifiers across the ribbon, menu and context routes. Record which views were tested against the installed workbench. Mockups and synthetic example values do not qualify a solver or a delivered workflow.

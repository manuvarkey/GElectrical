# Earthing design module

Status: **current** on the branch `claude/nice-bell-kz9rdk` (2026-12-24, backlog
E08), except [section 8](#8-open). Decisions:
[ADR 0080](../decisions/0080-earthing-design-module.md). Navigation:
[index](../README.md) · [design services](design-services.md) ·
[ADR 0047](../decisions/0047-earth-networks.md) · [project format](project-format.md) ·
[frontend](frontend.md) · [MCP](mcp.md).

## 1. Names

| Term | Meaning |
| --- | --- |
| **Layout** | One site plan with its soil and design data, calculated as one problem. Added and removed like a sheet |
| **Earth network** | As in ADR 0047: one body of electrodes at one voltage. A layout holds one or more; an earth network is in at most one layout |
| **Electrode** | Rod or pipe, plate, strip or mesh, of one earth network of the layout |
| **Outline** | Building, equipment, fence or area to check. It may be connected to an earth network |

## 2. Calculation

1. **Geometry solve**, once for each geometry. It gives the resistance matrix
   **R** and the element currents for 1 A into each network.
   - `R_kk`: resistance to remote earth of network k, with the others in place but
     without a current of their own. It goes to `r_earth` of the project.
   - `R_kj`: transfer resistance.
2. **Currents.** For any earth currents `I` the network voltages are `R·I`, and the
   element currents a weighted sum of the 1 A solutions. `I` may be phasors.
3. **Maps** of the surface potential, touch and step voltage on a grid.

The currents of a layout are typed by the user, or taken from **one** fault of
the last network analysis. The return path model gives the current from each earth
network into the soil for each line-to-earth fault (`network_currents`). This is an
extra output: no other result of the analysis depends on it.

Soil is uniform, and each earth network is at one voltage. The result says how
much the resistances change with elements twice as long; more than 3 % gives a
warning. Method and element types: ADR 0080 D5.

**Consistency limit.** The network analysis takes earth networks as independent
(ADR 0047 section 6). Its earth potential rise therefore differs from that of the
layout where networks are close together. The report says so.

## 3. Code

| Path | Contents |
| --- | --- |
| `gelectrical/vendor/earthing/` | Local copy of the owner's library with fixes to be upstreamed; its README lists each change |
| `gelectrical/design/registry.py` | Design modules: load, store and migrate their data |
| `gelectrical/design/earthing/layout.py` | Stored records, their fields and checks, geometry hash, currents |
| `gelectrical/design/earthing/geometry.py` | Shapes for drawing, extent |
| `gelectrical/design/earthing/solver.py` | Layout to library model, solve, maps, colour bands, limits, solutions in memory |
| `modern/backend/services/earthing_design.py` | Commands, queries and jobs `earthing_design.*` |
| `gelectrical/reports/earthingplan.py`, `reports/document/sections/earthingdesign.py` | Printed plan and maps; report section |
| `modern/src/earthing-design/` | Workbench: see section 5 |

## 4. Data

`proj_design_earthing.json` in the `.gepro` file
([project format](project-format.md)). Only **R**, the hash of the geometry and
soil, and the currents are stored. Element currents and maps are kept in memory
(the last four solutions) and worked out again when needed.

- An earth network in a layout is **locked**: `earthnetworks.set` refuses a new
  resistance and its deletion, for the desktop and MCP alike.
- A finished solve writes `R_kk` as one undo entry. If the layout changed
  meanwhile, nothing is written.
- A change of design data keeps the analysis results current; a new earth
  resistance does not.
- An analysis with a resistance that does not belong to the electrodes drawn now
  gives a warning in the category *Earthing Design* (`registry.analysis_messages`),
  also with the diagnostics switched off.
- Currents taken from a fault are a copy. The layout shows when the present
  analysis gives other values.

**Another design module** needs an entry in the registry, its services, a
command in the *Module* group of the ribbon, and its own workbench parts. The
project model, undo and the file format need no change.

## 5. Workbench

The *Design* ribbon tab shows the workbench; *Home* and *Analysis* return to the
single-line diagram. The document rail, bottom panel, status bar and undo are
shared. `useEarthingDesign.ts` holds the state, `useShell.ts` passes commands
to it while it is shown.

| Area | Content |
| --- | --- |
| Ribbon | Module and design data; active earth network, add one of the project, *Earth networks* dialog; electrodes; outlines; copy, paste, delete; calculate; 3D view and maps |
| Left panel | *Electrodes*: earth networks of the layout (the active one takes new electrodes) and the palette. *Layouts*: add, copy, rename, delete |
| Centre | Layout tabs; plan (`PlanView.vue`) or 3D view (`View3D.vue`); legend with the highest value and the limit |
| Inspector | *Properties* of the selection, of an electrode being placed, or of the layout. *Results*: resistances, transfer resistances, earth currents |

**Plan.** World unit 1 mm, y upwards. The grid is 0.1 m when zoomed in and
steps through 0.5, 1, 5, 10, 50 and 100 m when lines would be closer than 6 px.
Points snap to the visible grid; typed values are exact. Zoom steps have a
fixed ratio of 1.2, not the fixed 20 % of the schematic, because a site plan needs a
much wider range.

**3D view.** Electrodes below the ground, outlines on it, the elements coloured by
current, and a map as a surface above it. Items can be selected, with their
properties in the inspector, and the pointer reads the voltage of the surface and the
current of an electrode or element (`earthing_design.mesh`). Drawing and moving are on
the plan only. It is drawn on a
plain canvas with a parallel projection (`space.ts`), not with Three.js as
first planned: nothing in the scene has to be hidden pixel by pixel, there is no
new dependency, and it does not need WebGL, whose support in WebKitGTK was the main
risk.

**Maps** come from Python as Base64 `float32` with their colour bands, so the
screen and the report use the same bands. The frontend only draws them.

## 6. Touch and step voltage

- Step voltage: 1 m apart, anywhere on the map.
- Touch voltage: within 1 m of outlines connected to an earth network, and
  inside areas to check. This covers a fence or equipment on a different
  network from the one below it. Without such an outline it is shown everywhere,
  and the interface and report say so.
- Limits: IS 3043 / IEC 61936-1, IEEE 80 (50 and 70 kg, with surface layer),
  ENA TS 41-24.

## 7. Report and MCP

- Section kind `earthing_design`: design data, plan, electrodes, resistances,
  highest voltages against the limits, voltages along a line through the place of
  the highest touch voltage, and maps (optional). A project without layouts has
  no such section. Out-of-date results are left out with a notice.
- MCP tools `get_earthing_design`, `edit_earthing_design` (also in `batch`)
  and `run_earthing_design`; skill `earthing-design`.

## 8. Open

| Item | Note |
| --- | --- |
| **Coupling in the network analysis** (*proposed*) | The return path model would use **R⁻¹** for the networks of a layout in place of 1/R each. It changes results: own ADR with before and after values, and owner approval |
| Two-layer soil | In the library first |
| Voltage drop along conductors of large grids | In the library first |
| Upstream | Bring the changes of the local copy into the `earthing` library |
| Packaged application | The frozen backend runs the module; the desktop window is not tried yet |

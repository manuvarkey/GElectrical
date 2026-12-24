# Earthing design module: plan

Status: **proposed** (2026-12-24, backlog E08). Nothing here is built. The
decisions in [section 6](#6-decisions-for-the-owner) go into an ADR before
work starts. Navigation: [index](../README.md) ·
[design services](design-services.md) · [ADR 0047](../decisions/0047-earth-networks.md)
· [project format](project-format.md) · [frontend](frontend.md).

Part A is work in the owner's [`earthing`](https://github.com/manuvarkey/Earthing)
library (version 2.0.3 reviewed). Part B is work in GElectrical.

## 1. Names

*Earth network* already means "one body of electrodes at one voltage"
(ADR 0047). It keeps that meaning. The new container gets another name.

| Term | Meaning |
| --- | --- |
| **Layout** | One site plan, with its own soil and design data. It is added and removed like a sheet, and is solved as one problem. Replaces "analysis network" |
| **Earth network** | As today. A layout holds one or more; an earth network is in at most one layout, so it has one calculated resistance |
| **Electrode** | Rod or pipe, plate, strip, mesh. Belongs to one earth network of the layout |
| **Outline** | Building, equipment or fence polygon |

## 2. How the calculation works

1. **Geometry solve** (slow, once per geometry). One factorisation with one
   right-hand side per network gives the resistance matrix **R** and the
   element currents for 1 A into each network.
   - `R_kk` is the resistance to remote earth of network k, with the others
     present but carrying no net current. This value goes to `r_earth`.
   - `R_kj` is the transfer (mutual) resistance.
2. **Current step** (fast). For any set of earth currents `I`, the network
   voltages are `R·I` and the element currents are a weighted sum of the
   1 A solutions. No new solve is needed.
3. **Surface step** (seconds). Surface potential on a grid, then touch and
   step voltages.

The currents must all come from **the same fault**. Today only the worst
earth potential rise of each network is kept (`network_epr`), and those can
be from different faults. The return path solution has the voltages per
fault, so a result of the form `{fault: {network: complex I}}` is needed (B5).

**Consistency limit.** The main analysis treats earth networks as
independent (ADR 0047 section 6). Until it uses `R_kj` (B8), its earth
potential rise differs from the layout's where networks are close together.
The summary must show both and say why.

## 3. Part A: upstream work

### 3.1 Findings in 2.0.3

Checked by running the solver on 2026-12-24.

| # | Finding | Evidence | Effect on this module |
| --- | --- | --- | --- |
| F1 | Two crossing strips can get elements with the same centre. The matrix is then singular, and usually a **wrong value is returned without an error** | Two crossing 2 m strips, 100 Ω·m: about 30 to 34 Ω at most sizes, but 0.224 Ω at size 0.4 and −642 Ω at 0.22. 3×3 mesh at size 0.25, spacing 0.5 to 6 m in 0.1 m steps: 4 of 56 wrong, for example 3.72 Ω instead of about 5.66 Ω | **Blocker.** Free drawing on a 0.1 m grid will hit it |
| F2 | The distance to a plate that is not parallel to an axis is wrong (`norm(normal * d)` is not a dot product) | The same 1.2 m plate gives 20.79 Ω at 0° and 90°, 22.79 Ω at 30°. With a dot product all angles give 20.79 Ω | Blocker for rotated plates |
| F3 | An electrode shorter than the element size gives no elements, or a division by zero | 0.2 m strip at 0.25: no elements, only a NumPy warning. 0.6 m plate at 0.4: `ZeroDivisionError` | Blocker |
| F4 | `get_resistance()` is V/I for the currents given, so it includes the coupling, and is infinite for a network with 0 A. Rounded to 3 decimals | Same mesh next to a rod: 4.59, 6.21 or 2.96 Ω for rod currents 0, +1 and −1 A | Needs the R matrix |
| F5 | Matplotlib is imported with the package. It is not in `pixi.lock` and the sidecar spec excludes it | `import earthing` fails in the packaged app | Blocker. ADR 0047 section 10 says it is in the environment; that is out of date |
| F6 | Matrix rows use the source and receiver the wrong way round | Changes nothing for equal elements; residual 0.04 % on a mesh with rods | Small; fix with F2 |
| F7 | Touch and step maps exist only inside the plot calls; the functions return the maximum | API | Needed for overlays |

Timing on 4 cores: 4,400 elements 4.5 s; 8,800 elements 17 s and about
0.6 GB for the matrix alone. A 100×100 m mesh at 10 m spacing is 8,800
elements at 0.25 m.

### 3.2 Work packages

Existing calls and notebooks keep working. Results change only where F1, F2
or F6 apply; the release notes list them.

| Package | Content | Size |
| --- | --- | --- |
| **U1 Correctness** (release first) | F1: split strips where they cross or meet, so a crossing is always an element end; raise an error for overlapping collinear strips and for coincident elements. F2, F3 (at least one element per electrode), F6. New validation cases for each; full validation run | M |
| **U2 Headless import** | Load Matplotlib only in the plotting functions. `mesh_voltage` and `step_voltage` use `matplotlib.path`: replace with a NumPy point-in-polygon test. Matplotlib stays a dependency, so installs and notebooks do not change; the sidecar leaves it out | S |
| **U3 Result API** | `resistance_matrix()` unrounded; `set_currents(I)` by superposition; an `id` on each electrode; `get_mesh()` with centre, normal, size, electrode id, network and current of each element | M |
| **U4 Field API** | Potential at any list of points; `touch_voltage_map` and `step_voltage_map` returning arrays, the maximum and its place; the existing functions call these | M |
| **U5 Element size per electrode** | Optional size on each `add_*`; checks for a size smaller than the conductor width; an element count estimate before solving | S |
| **U6 Progress and cancel** | Optional callback in the matrix build and the surface calculation; vectorised build in blocks | S |
| *Later* | Two-layer soil; voltage drop along conductors of large grids; round conductors as their own electrode type (today a strip of width 2d) | L each |

Release U1 and U2 as 2.1, and U3 to U6 as 2.2. GElectrical needs 2.2 for
B2, but B1 can start at once.

**Stated limits** for the user until the *Later* items are done: uniform
soil, and every earth network at one voltage throughout.

## 4. Part B: the module in GElectrical

### 4.1 Data

One additive ZIP member per design module, for example
`proj_design_earthing.json`. It is written only when it has content, so the
file version stays `VER_2` and existing files are unchanged.

```json
{"module": "earthing", "schema": 1, "data": {"layouts": [{
  "uid": "…", "name": "Main substation",
  "soil": {"source": "project", "rho": 100},
  "design": {"element_size": 0.25, "limit": "IS3043", "fault_time_s": 0.5,
             "surface_rho": null, "surface_thickness": null},
  "networks": ["N1", "N4"],
  "electrodes": [{"uid": "…", "network": "N1", "type": "strip",
                  "points": [[0, 0], [12.5, 0]], "depth": 0.5, "width": 0.05}],
  "outlines": [{"uid": "…", "kind": "equipment", "points": [], "network": null}],
  "solution": {"geometry_hash": "…", "library": "2.2.0", "networks": ["N1", "N4"],
               "r": [[1.02, 0.31], [0.31, 8.4]]}
}]}}
```

- Lengths in metres, rounded to 1 mm; depth is positive downwards. Only the
  adapter converts to the library's coordinates.
- Only **R** and the hash are stored. Element currents and maps are kept in
  the session and worked out again when needed.
- `solution` is out of date when the hash of the geometry and soil differs.

**Future workbenches.** Each module registers in
`gelectrical/design/registry.py`: id, schema version, load, migrate, store,
validate, and what it uses from the project. `ProjectModel` and the undo
`Snapshot` get **one** generic `designs` field, shared per layout, so a new
module needs no change there. Data of an unknown module, or of a newer
schema, is kept as stored and written back.

**Power results must stay current.** Every revision now marks the analysis
results out of date, except report changes (`Session._carry_results`).
Extend this: a change only in `designs` keeps them too. Otherwise drawing an
electrode would discard the currents the module needs. A change of `r_earth`
does mark them out of date.

### 4.2 Link to the project's earth networks

- When a network is added to a layout it is **locked**: `r_earth` and basis
  are read-only and it cannot be deleted. The backend enforces this in
  `earthnetworks.set`, so it holds for MCP too; the dialog greys the fields
  and names the layout.
- The entered value stays in use until the first solve.
- When a solve finishes, `R_kk` is written with basis *Earthing design* as
  one undoable command. If the geometry changed during the job, the result
  is dropped.
- When the geometry changes later, the last value stays and is marked out of
  date, with a message before the power analysis runs.
- Removing a network from the layout unlocks it. It keeps the last value,
  with basis *Entered*.
- `r_earth` is stored as today, so the main analysis never needs the solver.

### 4.3 Interface

**Workbench.** `App.vue` and `useShell.ts` are built around the schematic. A
workbench becomes a definition: ribbon tabs, left panel, centre, inspector,
status items, shortcuts. The schematic becomes the first one, with no change
for the user. The *Design* tab opens the last design module; *Home* returns to
the schematic. The document rail, bottom panel, undo and MCP are shared.

| Area | Content |
| --- | --- |
| Left panel | Tabs *Electrodes* (rod or pipe, plate, strip, mesh; outline) and *Layouts* (add, copy, rename, delete), as *Elements* and *Sheets* today |
| Ribbon | Active earth network (list with colour, resistance and *Add from project…*); electrode tools; outline; copy to another network; design data; run; fault or current; overlay; 2D, 3D |
| Centre | 2D plan, 2D with results, 3D |
| Inspector | *Properties* and *Results* of the selection, or of the layout when nothing is selected |
| Bottom panel | *Messages*, as in the main application |

**2D view.** World unit is 1 mm as whole numbers. The existing `snapPoint`,
`exactPoint` and viewport functions of EngineeringUI then work without
rounding noise. Zoom and pan handling moves out of `SchematicView.vue` (1,174
lines) into a shared composable, so both views behave the same. The grid
steps through 0.1, 0.5, 1, 5 and 10 m so that lines stay at least 8 px
apart. Snapping follows the visible grid; exact values can always be typed.

**3D view.** Three.js, loaded on first use. Shows electrodes, elements
coloured by current, and the surface potential. WebGL in WebKitGTK (Linux) is
the main risk, so B6 starts with a trial on packaged builds.

**Overlays.** Python sends values and contour lines; the frontend only
colours them. Maps are sent as Base64 `float32`.

### 4.4 Touch and step voltage

- **Step voltage:** 1 m apart, anywhere in the area shown.
- **Touch voltage** exists only where earthed metal can be reached. So an
  outline needs an optional *Earthed to* network: touch voltage is then
  checked within 1 m of it. An outline without a network is for reference
  only. The user can also mark an area to be checked against one network.
- This also covers a fence or equipment on a **different** network from the
  one below it (transferred voltage).
- **Limits:** IS 3043:2026 Table 2 is already in the engine
  (`standards.permissible_touch_voltage`). IEEE 80 (50 and 70 kg, with surface
  layer) and ENA TS 41-24 come from the library. The map is the voltage
  without the body or footwear resistance, so comparing it directly with
  UTp is on the safe side; the report says which was used.

### 4.5 Phases

Each phase ships on its own, with tests and documentation.

| Phase | Content | Needs | Size |
| --- | --- | --- | --- |
| **B0** | ADR for the decisions in section 6; update `design-services.md` (it now assumes form-based modules, with cable sizing first) | Owner | S |
| **B1 Data and services** | Design registry, project and undo support, `.gepro` member, layout commands and queries (`earthing_design.*`), locking, carry-over of results | B0 | L |
| **B2 Solver** | Adapter to the library, solve job with progress and cancel, element count limit, writing `r_earth`; `pixi add --pypi earthing`, sidecar spec | B1, U1–U6 | M |
| **B3 Workbench and 2D editor** | Workbench definition, shared pan and zoom, palette, tools, inspector, layouts, design data | B1 | L |
| **B4 Results in 2D** | Summary, currents typed by the user, surface, touch and step maps, limits | B2, B3 | M |
| **B5 Currents from the analysis** | Earth current of every network per fault; choice of fault; worst fault for the layout; fault time | B4 | M |
| **B6 3D view** | WebKitGTK trial, then the view | B4 | M |
| **B7 Report** | Section kind `earthing_design`: soil and design data, electrode schedule, plan, resistances, touch and step maps, curve along a line. Left out when there is no layout, so existing reports do not change | B4 | M |
| **B8 Coupling in the main analysis** | Return path model uses **R⁻¹** for the networks of a layout in place of 1/R each. Changes results, so its own ADR with before and after values | B5 | L |
| **B9 MCP and manual** | Tools on the same commands, a skill, user manual | B5 | M |

First usable release: B0 to B4. B3 can run beside B2.

### 4.6 Verification

- **Library:** its validation suite, plus cases for F1 to F4.
- **Adapter:** the same IEEE 80 Annex B grids entered as a layout and
  directly in the library give equal values.
- **Matrix:** R is symmetric within the tolerance of the method; adding the
  1 A solutions equals a direct solve with the same currents.
- **Element size:** the result at half the element size is reported with the
  first; a large change gives a warning.
- **Project:** `tests/baseline/` does not change in B1 to B7. Files without
  layouts save the same as before.

## 5. Changes to the original ideas

| Idea | Change | Why |
| --- | --- | --- |
| Outlines are purely for reference | Optional *Earthed to* network | Touch voltage cannot be placed without it (4.4) |
| `earthing` classes as input data | Own stored format with an adapter | Files must not depend on library classes |
| Snapping grows with zoom | Kept, with typed values always exact | At low zoom 0.1 m could not be reached otherwise |
| Results update after the main analysis | Uses all network currents of one fault | Worst values of different faults must not be mixed |

## 6. Decisions for the owner

| # | Question | Recommendation |
| --- | --- | --- |
| D1 | Name of the container | *Layout* |
| D2 | Write `R_kk` automatically after a solve | Yes, as one undo entry |
| D3 | *Earthed to* on outlines | Yes |
| D4 | Earthing before the cable sizing pilot named in `design-services.md` | Yes |
| D5 | Uniform soil in the first release | Yes, stated in the summary and report; two-layer soil next |
| D6 | Coupling in the main analysis (B8) | Separate ADR, after B5 |
| D7 | Three.js for 3D | Yes, if the WebKitGTK trial passes |
| D8 | "Copy of earth networks" | Taken as: copy the electrodes of one network to another, and copy a whole layout. Please confirm |

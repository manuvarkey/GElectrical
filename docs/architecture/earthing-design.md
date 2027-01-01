# Earthing design module

Status: **current** (2026-12-31, backlog E08), except [section 8](#8-open). Decisions:
[ADR 0080](../decisions/0080-earthing-design-module.md) (module),
[ADR 0081](../decisions/0081-soil-coupling-of-earth-networks.md) (soil coupling),
[ADR 0082](../decisions/0082-touch-voltage-basis-of-rule-e-14.md) (rule E-14, *proposed*),
[ADR 0089](../decisions/0089-earthing-design-display.md) (display of outlines, maps and results),
[ADR 0100](../decisions/0100-earthing-library-as-a-dependency.md) (library),
[ADR 0102](../decisions/0102-earthing-soil-in-two-layers.md) (soil in two layers),
[ADR 0103](../decisions/0103-earthing-soil-measurements.md) (soil measurements),
[ADR 0104](../decisions/0104-earthing-backfill.md) (backfill),
[ADR 0105](../decisions/0105-current-density-at-the-metal-and-in-the-soil.md) (current density, *proposed*). Navigation:
[index](../README.md) · [design services](design-services.md) ·
[ADR 0047](../decisions/0047-earth-networks.md) · [project format](project-format.md) ·
[frontend](frontend.md) · [MCP](mcp.md).

## 1. Names

| Term | Meaning |
| --- | --- |
| **Layout** | One site plan with its soil and design data, calculated as one problem: a group of earths that affect each other through the soil, drawn to scale. Unrelated earths belong in separate layouts. Added and removed like a sheet |
| **Earth network** | As in ADR 0047: one body of electrodes at one voltage. A layout holds one or more; an earth network is in at most one layout |
| **Electrode** | Rod or pipe, plate, strip or mesh, of one earth network of the layout |
| **Outline** | Building, equipment, fence or area to check. It is connected to an earth network, isolated metal, or only for reference |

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

**Soil** (ADR 0102). A layout uses the project value, an own value, or two level layers. `layout.soil(project, layout)`
gives it as the `Soil` of the library, and is the only place that decides. IEEE 80 uses the upper layer; the
current density checks the part of an electrode in each layer against the limit there (`results.densities`). Line
impedances always use the project value. The number of elements is limited by the images that the library needs
for the two layers (`solver.MAX_IMAGES`).

**Soil measurements** (ADR 0103). A layout keeps the readings of a four-pin test. `measurements.evaluate(layout)` finds the two layers
that fit those that are switched on, with the curve, the differences and the messages; it is the only place that does.
The soil of the layout changes only with `earthing_design.use_measurements`.

**Backfill** (ADR 0104). `layout.backfill_of(electrode)` gives the material, resistivity and size of the backfill, for all electrode types; it is the only place that decides.
`backfill.check(layout)` stops what cannot be calculated and names the electrodes. The mesh of the library then holds the edge of the backfill, not the metal:
`results.elements` marks these pieces. The current density is judged there and at the metal.
A plate in a pit that conducts better than the soil can come out 1 to 6 % too low (the unsafe side), a trench through both layers about 10 % too low.

Each earth network is at one voltage. The result says how
much the resistances change with elements twice as long; more than 3 % gives a
warning. Method and element types: ADR 0080 D5. The element size of each electrode comes from
`layout.element_size`, not from the default of the library (ADR 0100).

The surface potential takes nearly all the time of a map. The report works it out once for its three maps (`voltagemaps.report_maps`); on the screen each map is a job of its own.

**Coupling in the network analysis** (*current*,
[ADR 0081](../decisions/0081-soil-coupling-of-earth-networks.md)). The return path model uses
**R⁻¹** for the networks of a layout, in place of 1/R for each. So the voltages of the
analysis and of the layout agree:

- `layout.soil_couplings(project)` gives the matrices, through `design/registry.py` and
  `ProjectModel.soil_couplings`; the engine's `EarthModel` holds them as `SoilCoupling`.
- It takes the last calculated matrix, also when the drawing has changed since (the
  analysis warns then), but only for networks that are still in the layout and still have the
  resistance of that calculation. A matrix that is physically impossible is left out when the
  file is read, and the layout counts as not calculated.
- The coupling is no conductor: it changes no earthing system (TN, TT, IT).
- Networks of different layouts are independent of each other.
- The *Earth networks* dialog, MCP `get_topology` (`soil_couplings`) and the report list the
  transfer resistances.

## 3. Code

| Path | Contents |
| --- | --- |
| `earthing` (PyPI, [repository](https://github.com/manuvarkey/Earthing)) | The owner's library, a dependency with a pinned version (ADR 0100). `solver.LIBRARY_VERSION` is stored with each solution |
| `gelectrical/design/registry.py` | Design modules: load, store and migrate their data |
| `gelectrical/design/earthing/layout.py` | Stored records, their fields and checks, geometry hash, currents |
| `gelectrical/design/earthing/backfill.py` | Space of the backfill, what cannot be calculated, warnings, field messages |
| `gelectrical/design/earthing/geometry.py` | Lines and plates of the electrodes (for the calculation and the drawing), surface, extent |
| `gelectrical/design/earthing/solver.py` | Layout to library model, solve, solutions in memory |
| `gelectrical/design/earthing/permissible.py` | Permissible touch and step voltage and current density |
| `gelectrical/design/earthing/voltagemaps.py` | Surface potential, touch and step voltage; isolated metal; colour bands |
| `gelectrical/design/earthing/results.py` | Voltages, currents and current densities of earth networks, electrodes and elements |
| `gelectrical/design/earthing/soilsection.py` | Section through the soil and the messages of the soil fields, for the design data and the report |
| `gelectrical/design/earthing/measurements.py` | Soil found from the readings with four pins, curve, differences, messages and the fields of the window |
| `gelectrical/design/earthing/contours.py` | Colour bands and contour lines of a map as vector shapes |
| `gelectrical/design/earthing/styles.py` | Symbol and hatching of each kind of outline, for the screen and the report |
| `modern/backend/services/earthing_design.py` | Commands, queries and jobs `earthing_design.*` |
| `gelectrical/reports/earthingplan.py`, `reports/document/sections/earthingdesign.py` | Printed plan and maps; report section |
| `modern/src/earthing-design/` | Workbench: see section 5 |

## 4. Data

`proj_design_earthing.json` in the `.gepro` file
([project format](project-format.md)). Only **R**, the hash of the geometry and
soil, the currents, the share of each electrode in the current of each network, and the resistances of electrodes with backfill alone are stored. Element currents and maps are kept in memory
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
- The readings of the soil are part of the layout and change no result. The layout also keeps the soil values that were taken from them, to
  say when the soil or the readings have changed since.
- Currents taken from a fault are a copy. The layout shows when the present
  analysis gives other values.

**Another design module** needs an entry in the registry, its services, a
command in the *Module* group of the ribbon, and its own workbench parts. The
project model, undo and the file format need no change.

## 5. Workbench

The *Design* ribbon tab shows the workbench; *Home* and *Analysis* return to the
single-line diagram, and *Report* shows the report in its place. The document rail, bottom panel, status bar and undo are
shared. `useEarthingDesign.ts` holds the state, `useShell.ts` passes commands
to it while it is shown.

| Area | Content |
| --- | --- |
| Ribbon | Switchers of the design module and the layout; new layout, design data, *Earth networks* dialog; copy, paste, delete; calculate; summary, maps, current density and voltages along a line; 3D view, soil layers, plain outlines, contour lines, grid |
| Left panel | *Elements*: earth networks of the layout (the active one takes new electrodes), electrodes, outlines. *Layouts*: add, copy, rename, delete |
| Centre | Plan (`PlanView.vue`) or 3D view (`View3D.vue` on `EuiSpaceView`); results panel (`DesignResults.vue`, sections in `results/`): warnings; table of the earth networks; voltage shown with its currents, highest value (information), colours and steps; colours and steps of the current density (3D); *Checks* (touch voltage of the outlines, step voltage, current density). The step voltage map is worked out in the background (`composables/backgroundJob.ts`): it is not the job of the document, and it is cancelled when another job starts and repeated after it. When the panel opens or closes, a view not moved since the last fit is fitted again beside it. Verdicts are `EuiVerdict` lines. The panels can be moved by their header. Voltages along a line in a dialog (`ProfileDialog.vue`, chart data in `profile.ts`) |
| Inspector | *Properties* of the selection, of an electrode being placed, or of the layout with its earth currents as fields (read-only for a fault), with the section through the soil below the soil fields (`EuiDrawing`, described by Python). *Results* of the selected electrode or outline, or of the active earth network. A map switches to it |

**Soil measurements.** *Soil measurements…* below the soil fields opens `MeasurementsDialog.vue`: the readings as a table field, beside it the chart
(`measurements.ts` for `EuiLogLogPlot`), the soil found and the messages. *Use these layers* sets the soil as one undo step.

**Plan.** World unit 1 mm, y upwards. The grid is 0.1 m when zoomed in and
steps through 0.5, 1, 5, 10, 50 and 100 m when lines would be closer than 6 px.
Points snap to the visible grid; typed values are exact. Zoom steps have a
fixed ratio of 1.2, not the fixed 20 % of the schematic, because a site plan needs a
much wider range. Distances are along the upper and the left edge. A fence is an open
line; a click on its first point closes it, and its last point is then the first one again.

**Outlines** (ADR 0089) are thin lines with a faint filling and hatching, in the colour of the earth
network the metal is connected to, else neutral; areas to check are dashed in their own colour. A
fence is a line with marks of its posts every 2.5 m when zoomed in. *Plain outlines* draws thin neutral
lines only; it has one setting for the plan alone (off) and one for colours of a result over it (on).

**Text on the drawing** is in badges (`badges.ts`, `ViewBadges.vue`) in the drawing font: the symbol
of the kind of each building, equipment and area in muted colour with its typed name, typed names of
fences and electrodes, highest value, and values of the contour lines where there is room. The earth
networks are not named: their colours say it, and an electrode has its network in its tooltip.

**Voltages along a line.** *Along a line* draws a line A–B on the plan; `ProfileDialog.vue` shows the
surface potential, touch and step voltage along it with the limits as reference lines, the places of
the electrodes and outlines (`geometry.crossings`), and *Export PDF* (`earthing_design.profile`,
`voltagemaps.profile`): points about 0.1 m apart on the line, step voltage to points 1 m away in 16
directions, touch voltage of the network with the highest voltage. A line can be kept in the layout
(`lines`, ADR 0089 D13); the left panel lists the kept lines, the plan draws them, and the report
prints a chart for each. The chart names the electrodes and fences along the top of their lines and
draws dashed ends of the shaded spans; the report charts show the same places and the limits (D15).
The dialog is modeless: the plan stays usable, and a new line drawn while it is open replaces the
one shown.

**3D view.** `EuiSpaceView` (EngineeringUI) draws the ground with its grid (step following the zoom)
and axes (ticks on the ground, numbers upright, names past the last number) and moves the camera;
`spaceDrawing.ts` gives it the layers of the layout and `space.ts` finds what is under the pointer.
Electrodes below the ground, outlines on it with the symbols of their kinds lying flat on the ground, the elements coloured by current density (*Current density* in the *Results* group,
which opens the 3D view from the plan; the lines of the electrodes and the filling of the ground are
left out then), and a map as a surface above it. Items can be selected, with their
properties in the inspector, and the pointer reads the voltage of the surface and the
current of an electrode or element (`earthing_design.mesh`). The elements are drawn as
the pieces of the electrodes they stand for (`results.elements`): rectangles of strips and plates, round
pieces of rods. Their colours are the current density, in bands from Python as for the maps. Drawing and moving are on
the plan only. It turns freely, also to a view from below: the layers are then drawn
in the other order. The surface is divided at the edges of the colour bands. It is drawn on a
plain canvas (`spaceDrawing.ts`) with a parallel projection (`space.ts`), not with Three.js as
first planned: nothing in the scene has to be hidden pixel by pixel, there is no
new dependency, and it does not need WebGL, whose support in WebKitGTK was the main
risk.

With two soil layers *Soil layers* (on by default) shows the surface where the lower layer starts, with a badge; electrodes are
darker below it (`partAtHeight` divides them there). Over the colours of the current density only its edge is drawn.

**Backfill** is a violet area (`--eui-area-3`) under the electrodes on the plan and in the 3D view (`bodyOutline`). It is left out over a map. Among the elements of the calculation the pieces of its edge
stand for it, and the pointer names them so.

**Maps** come from Python as Base64 `float32` values for the pointer and the 3D surface,
with colour bands and contour lines as SVG paths. The path of a band covers everything from
its lower edge upwards; the higher bands are drawn over it, so there are no gaps. The screen
and the report draw the same shapes, in the same colours: 12 % to 65 % of the map colour below the
limit and 30 % to 70 % of the danger colour above it (`BAND_SHARES`), so that electrodes, contour
lines and text stay readable. Over a map the electrodes have an edge of the background colour. *Voltage steps* and *Area around the layout* are design data
of the layout; neither changes the resistances.

## 6. Touch and step voltage

- Step voltage: 1 m apart, anywhere on the map.
- Touch voltage: within 1 m of outlines connected to an earth network, and
  inside areas to check. This covers a fence or equipment on a different
  network from the one below it. Without such an outline it is shown everywhere,
  and the interface and report say so.
- Isolated metal (`isolated`, the default of a fence and equipment without a
  network) is checked too, at the average surface potential along the outline
  (ADR 0080 D6). It does not change the resistances.
- The highest touch voltage of each outline is |U metal − U surface| at the points of the map within
  reach of it. The job `earthing_design.outlines` works it out without the map, from the surface
  potential at those points only, so it has the values of the map (ADR 0089 D5). The workbench runs
  it after each change; the inspector and the summary show it.
- Current density of each electrode (`results.densities`, ADR 0105), against IS 3043 clause 15.3, ENA EREC S34 or IEEE 142
  (`density_limit`, an input of its own). `permissible.density` is the only place with the limit: k/√(ρt), with k from the table `DENSITY_K`. It is judged at the metal with the resistivity of the backfill, and at the edge of the soil with that of each
  soil layer; the worst place decides. A fault that is not cleared has a limit of 40 A/m².
- A part of an electrode in a soil layer that is shorter than 1 m is judged over 1 m, together with the part next to it. This length is our choice,
  not from a standard: the sharp boundary between the layers is only in the model (`results.JUDGED_LENGTH`).
- Limits: IS 3043 / IEC 61936-1, IEEE 80 (50 and 70 kg, with surface layer),
  ENA TS 41-24.

## 7. Report and MCP

- Section kind `earthing_design`: design data (with two soil layers their values and the section through the soil), soil measurements with their chart and result, plan, electrodes, resistances, backfill, current densities,
  highest voltages against the limits, voltages along a line through the place of
  the highest touch voltage, and maps (optional). A project without layouts has
  no such section. Out-of-date results are left out with a notice.
- The plan of the report has the look of the screen (ADR 0089): muted outlines with symbols and typed
  names, a fence with its posts, a legend with the symbols, the fence and the colours of the earth
  networks; over a map thin lines without symbols or names.
- After the automatic line through the highest touch voltage, a chart for each line kept in the layout,
  with its limits and the places of the electrodes and outlines along it.
- MCP tools `get_earthing_design`, `edit_earthing_design` (also in `batch`)
  and `run_earthing_design`; skill `earthing-design`.

## 8. Open

| Item | Note |
| --- | --- |
| Rule E-14 | Uses UE only. ADR 0082 (*proposed*): nearby earths, the touch voltage of the layout, and stated measures |
| Accuracy of backfill | Known limits of the library (ADR 0104, *Accuracy*; backlog E08) |
| Voltage drop along conductors of large grids | In the library first |
| Packaged application | The frozen backend runs the module on Linux; the desktop window and Windows are not tried yet |

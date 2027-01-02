# Backend architecture

Status: **current**. Written as the Phase 1 design; section 2 (headless
engine) is implemented by M2 and sections 3–8 by milestone M4 in
`modern/backend/` (reference: [backend protocol and services](backend-protocol.md),
decisions in [ADR 0019](../decisions/0019-service-layer-implementation.md));
*Current (M4)* notes below mark where the implementation refines this design.
The legacy GTK implementation (retired in M15,
[ADR 0030](../decisions/0030-gtk-retirement.md)) is described in the
[audit](../migration/existing-application-audit.md). Navigation:
[index](../README.md) · [architecture overview](../../ARCHITECTURE.md) ·
[project format](project-format.md) · [MCP](mcp.md) · [frontend](frontend.md).

The backend is a headless Python process. It owns engineering project state,
validation, calculations, persistence, undo/redo and exports. The desktop
frontend and the MCP server are adapters over the same application services.

## 1. Layers

```mermaid
flowchart TB
    T["Transports: JSON Lines for desktop, MCP over local HTTP"] --> R[Runtime: sessions, owner thread, job runner]
    R --> S[Application services: commands, queries, transactions]
    S --> E[Engine: gelectrical package]
    S --> P[Persistence: gelectrical.persistence]
    S --> X[Exports: gelectrical.reports]
    E --> L[pandapower, NumPy, SciPy, NetworkX, Shapely]
```

Dependencies point downwards only. The engine never imports services,
transports, `modern`, GTK or MCP. Services never import a transport.

## 2. Engine package (`gelectrical/`)

The package name `gelectrical` is kept so that existing imports, packaging and
project semantics stay stable. The refactor splits responsibilities without
changing engineering behaviour ([ADR 0014](../decisions/0014-legacy-gtk-location.md)).

| Module | Content | Source before M2 |
| --- | --- | --- |
| `gelectrical/__init__.py` | Version only; no GTK import | Held `MainApp`/`MainWindow` |
| `gelectrical/core/constants.py` | Element-code groups, units, paper sizes, analysis modes, file version | `misc.py` constants |
| `gelectrical/core/fields.py` | Field dict construction, truncation/update helpers, `FieldDict`, selection-list helper | `misc.get_field_dict`, `get_fields_*`, `update_fields*`, `set_field_selection_list`, `get_fields_from_params` |
| `gelectrical/core/expressions.py` | Bounded safe evaluator for numeric entry, curve definitions and rules | Replaces `eval()` ([ADR 0011](../decisions/0011-safe-expressions.md)) |
| `gelectrical/core/ids.py` | Stable element and sheet identifiers | New ([ADR 0008](../decisions/0008-project-format-compatibility.md)) |
| `gelectrical/core/paths.py` | `abs_path`, library resolution (`open_library`) with traversal checks | `misc.py` |
| `gelectrical/elementmodel/registry.py` | Single `code → class` registry, palette groups, advanced flags | Built in `MainWindow.__init__` |
| `gelectrical/elementmodel/*.py` | Fields, ports, `get_nodes`, `equipment`, `set_text_field_value`, `calculate_parameters`, curves | Same files, minus Cairo/Pango drawing |
| `gelectrical/symbols/` | Declarative symbol definitions, label formatting, extents, Cairo renderer for PDF | `schem_model`, `text_model`, `render_*`, `misc.draw_*` |
| `gelectrical/core/equipment.py` | *Current (ADR 0087 step 4):* what an element is to a solver, as plain data classes (`LineData`, `LoadData`, `TransformerData`, ...). Each element returns them from `equipment()`. Also `Section`, the impedance matrix of the conductors L1, L2, L3, N and PE of a line or switching device, with the Carson formulas, and `SourceData` and `Load`, the sources and loads of a zone (ADR 0086) | `get_power_model` of the elements, `returnpath/sections.py` |
| `gelectrical/core/protection.py`, `curvefunctions.py` | *Current:* `ProtectionModel`, the trip or damage curve of one element: the curve from its parameters, trip times and currents. `curvefunctions.py` has the standard curves by name (IEC, IEEE, I²t, fuses) with their tolerances. The elements, the calculations and the charts use these modules, so they are in `core` (owner's structure study, F7). A package of its own between `core` and the elements is not possible: `core/fields.py` and `core/database.py` check the let-through data of stored curves with `shortcircuitdata.py` | `protection.py` |
| `gelectrical/core/shortcircuitdata.py` | *Current (ADR 0059):* the `let_through` block of the line protection curve files: chart choice by rating and voltage, log-log values, limits to the prospective values. No network | New |
| `gelectrical/model/project.py` | Project document: sheets, fields, load profiles; no views | `model/project.py` minus GTK |
| `gelectrical/model/drawing.py` | Sheet document: elements, page fields, template, title block; geometry queries without `cairo.Region` | `model/drawing.py` |
| `gelectrical/model/networkmodel.py` | *Current:* the connections of the drawing as a network graph: nodes from the ports of the elements, elements, sources (`source_windings`), and whether an element is in service | Same file |
| `gelectrical/model/coordination.py` | *Current (ADR 0075):* the curves, markers and limits of the coordination graphs, and the let-through graphs, as plain data for the view and the report | `graph.py` and the GTK views |
| `gelectrical/model/powerengine/` | *Current (ADR 0087 step 3):* the only package that imports pandapower. `translation.py`: equipment data in the words of pandapower, one function for each class. `network.py`: `PowerNetwork`, the pandapower network of one kind of analysis with the rows of each node and element, and the read-only view for the network graph and the JSON export. `diagnostics.py`: what pandapower finds wrong. `supplies.py` (ADR 0094 stage 1): the parts of the network, which source holds the voltage in each, and the load that generators share. `loadflow.py`, `timeseries.py`, `shortcircuit.py`: the runs, which return plain values by node and element. `sourcenetwork.py` (ADR 0086 stage 3): what feeds a zone, as admittance matrices between its source nodes, measured with `calc_sc` and known test lines (C144). `zoneexchange.py` (ADR 0086 stage 4): what pandapower and the zone solver tell each other in an unbalanced load flow, and the loads added at the border nodes of a zone that is solved in turns. `powerbalance.py` (ADR 0086, C124): checks after an unbalanced run that the power from the grids is that of the elements and the losses, as pandapower leaves out what it does not know, and that the voltages of each grid fit to its currents (C141). It also gives the power of the grids, as what leaves their nodes | `pandapower.py`, `generatorfaults.py` |
| `gelectrical/model/studies/` | *Current (ADR 0087 step 3):* one class for each run: `LoadFlowStudy` (with diversity), `TimeSeriesStudy` (with load profiles), `SymmetricalFaultStudy`, `EarthFaultStudy` (pandapower, then the corrections of the return path model, for L-PE and for L-N). Each takes a `PowerNetwork` and its settings, and returns the values of `studyresults.py`. `balanced.py` (ADR 0094 stage 1): the balanced run, repeated until generators share the load by rating. `unsupplied.py`: the parts without a result. `generatorfaults.py` (ADR 0094 stage 2): the current and the X2 that each generator has in the smallest and in the largest fault, and where the smallest one is not known. `choice.py` (ADR 0086): `choose_load_flow` decides between the balanced and the unbalanced run, and gives the messages of the diagnostics; the choice is kept in `StudyResults.load_flow_choice`. `unbalanced.py` (ADR 0086 stage 4): `UnbalancedLoadFlow`, used by both load flow studies: pandapower, then N and PE from the zone solver, or both in turns where pandapower's model does not hold. A network without a solution has no results; `UnsolvedZones` says why. `diversity.py` (ADR 0086, C139): `Diversity`, what the busbars take off, also through transformers. `networks.py`: `PowerNetworks`, the three networks of a project, reached as `ProjectModel.power_networks`. Loads pandapower, so it is imported on the first analysis only | `pandapower.py` |
| `gelectrical/model/studyresults.py` | *Current (ADR 0087 step 1):* plain values of the runs (`LoadFlowResult`, `TimeSeriesResult`, `SymmetricalFaultResult`, `EarthFaultResult`), and `StudyResults`, the one writer that turns them into result fields with captions, units and decimals. Tables by kind of element say what is shown. Reached as `ProjectModel.results` | `pandapower.py` |
| `gelectrical/model/topology.py` | *Current (ADR 0065 stage 1):* `NetworkTopology`, the one place for lookups in the network graph: nearest and all elements above and below, protective devices by role (the nearest, the one that clears a fault, the one with a line curve, RCDs), source and load side, busbar at a node, zones, and the parts of the network with their sources (`supply_parts`, ADR 0098), which source each place belongs to (`supply_graph`, ADR 0108) and what the protective conductor can join (`joined_nodes`). Reached as `NetworkModel.topology`; owns no connectivity, remembers its answers and is replaced when the graph is built again | `networkmodel.py` and copies in its callers |
| `gelectrical/model/circuitphases.py` | *Current (ADR 0086 stage 1):* `CircuitPhases`, the phases of every circuit worked out from *Circuit phases* of lines and switching devices, going down from the sources over closed devices. Also what does not fit: loads, devices, and circuits with different phases connected together. Reached as `NetworkModel.circuit_phases`. No phase is ever assumed: where it is not known the answer is None. `CircuitView` is the variable `c` of the rule expressions (V-05 to V-08, L-07) | |
| `gelectrical/model/twowire.py` | *Current (ADR 0086 stage 5):* `TwoWireCircuits`, the circuits behind single-phase transformers: their nodes and elements, the reason why one is not calculated, and the ratio between both sides. They are not in the networks of pandapower. `studies/twowireflow.py` and `studies/twowirefaults.py` solve them with the zone solver. Reached as `NetworkModel.two_wire` | New |
| `gelectrical/model/protectionduty.py` | *Current (ADR 0065 stage 1):* what a device does at a fault: `FaultCurrent` (current with its voltage and phase shares, carried through transformer vector groups by `through`), `refer` (the voltage ratio; since stage 5 the rules read the ratios by name from `disconnection.DeviceView`), `clearing_time`, `operating_current`, and `NodeFaults` (voltage and fault currents of a node by name, read from its results). `NodeFaults` knows the phases of the circuit and gives the largest fault that can occur on it (ADR 0086 stage 3). With stage 3 also `earth_fault_at` (an L-G fault of a circuit as a device sees it) and `curve_clearing_time` | `earthing.py`, `earthingrules.py`, `selectivity.py` |
| `gelectrical/model/analysiscontext.py` | *Current (ADR 0065 stages 2 to 4):* `AnalysisContext`, what one run worked out: return path model, earthing model, IT faults, HV fault voltages, fault zones, let-through, selectivity, disconnection, line protection. Reached as `ProjectModel.analysis` (None before the first analysis or rules check, and once the network is built again); the results, the rules check, the report and the services read the same one | Attributes of `networkmodel.py` |
| `gelectrical/model/supplysides.py` | *Current (ADR 0098 part 2):* `SupplySides`, the two sides of an element that is fed from both. Each side is a half of the element in an `AnalysisContext` of its own, from one more fault calculation when it is first asked for | New |
| `gelectrical/model/earthing.py`, `itfaults.py`, `hvfaultchecks.py`, `earthingresults.py`, `earthingrules.py` | *Current (ADR 0065 stage 2):* earthing systems, time limits and earth potentials (`EarthingModel`); IT first and second fault (`ItFaults`); voltages of HV earth faults (`HvFaultStudy`); the earthing results with their captions and tooltips; the earthing rule table. The first three return plain values, only `earthingresults.py` writes results. *Current (ADR 0087 step 2):* `EarthingModel` and `ItFaults` read the `StudyResults` of the runs and get the return path model from their caller. Without one, the earthing model gives the systems and time limits only | `earthing.py`, `earthingrules.py` |
| `gelectrical/model/zonesolver/` | *Current (ADR 0038, 0047, 0065 stage 4; named `returnpath` before ADR 0087):* how the current of an earth fault flows back through the protective conductors and the earth. `solver.py`: `ZoneModel`, the equations of one zone with L1, L2, L3, N and PE against earth, for the largest or the smallest fault current; it knows no network. With ADR 0086 stage 3 the neutral takes part where it joins two N-PE bonds, and each zone gets the impedances of its sources from `powerengine/sourcenetwork.py`. `zones.py`: `ZoneSet`, the zones of a network for one set of nodes and the earth networks they share or that are coupled through the soil (earthing layouts, ADR 0081). `loadflow.py` (ADR 0086 stage 4): `ZoneLoadFlow`, the load flow of one zone, and `LoadFlowZones`, which zones need it. `model.py`: `ReturnPathModel`, which answers six questions: the correction of the fault between phase and neutral (`neutral_corrections`), the correction of the line to earth fault (at each node; at a grid bus as the *grid fault place*, a solve of the return layer alone from the bus; and for a phase onto a return conductor open at the far end as the *open-end fault place*, a zone model with the open end as one more node, ADR 0066; a zone that cannot be solved gets no value), the earth resistance RA of the exposed parts, the path of the IT second fault, the earthing system (TN or TT) that the connections give, and the grids drawn inside a substation. The project makes one model (`ReturnPathModel.of_project`), and the load flow, the line to earth run, the earthing model, the IT faults, the HV fault checks and the rules use the same one | `returnpath.py` |
| `gelectrical/model/ruleinfo.py`, `rulescheck.py` | *Current (ADR 0061, 0065 stage 5):* each rule of the rules check is a `Rule` object: ID, caption, clause, level, element codes, condition, named inputs (the element itself, the nearest element above or below, the clearing devices, the overcurrent devices, the source or load side node, and its fault currents as `n`, with L-N in the largest fault of one phase, ADR 0091) and the check. The rules stay data, checked by the allow-list of `core/expressions.py`. `rulescheck.py` holds the electrical rules (L, T, P, V) and runs all of them; the earthing rules (E) are in `earthingrules.py`. *Current (ADR 0065 D3):* a rule whose data is missing is *Not checked*, with a "Missing data: ..." line naming what is missing and where (`ruleinfo.MissingData`); a breaker or fuse without a trip curve, a line without a load end and an input that finds no element still fail it (`ruleinfo.FailsRule`). The messages come in four groups: Failed, Warnings, Not checked, Passed | Rule tuples with positional arguments, and separate tables of IDs and warning rules |
| `gelectrical/model/faultheating.py` | *Current (ADR 0059 B2):* the time that the DC part of a fault current adds to the heating of a conductor | New |
| `gelectrical/model/faultzones.py`, `letthrough.py`, `selectivity.py`, `networkselectivity.py`, `disconnection.py`, `conductorheating.py`, `lineprotection.py`, `protectionresults.py`, `generatorload.py`, `loadvoltage.py` | *Current (ADR 0059, 0065 stage 3):* Ik max and Ik min of each device and the zone it protects (`FaultZones`); let-through values of the lines, from the nearest device with overcurrent protection, read by the rules as `p` (`LetThrough`); selectivity limit Is of two devices and the status at each fault current, worked out once in `selectivity.PairCheck` (`Pair` holds the two devices, `Method` what decides in place of the curves), and of each device with the nearest one above that has a curve (`networkselectivity.Selectivity`); the earth fault that the devices above a line or load must clear, and the disconnection time, read by the rules as `d` (`Disconnection`); the time the devices take to clear the smallest L-L and L-N fault at the end of a line and the time the conductors withstand it, for rule L-09, which also fails where the fault is not sure to trip the device (`ConductorHeating`, ADR 0091, with a reduced neutral up to the largest L-N fault, ADR 0092), both with the curve that detects the fault; the overload and the short circuit protection of a line for rule L-04, the second one from the smallest to the largest fault of each type (`LineProtection`, ADR 0093 *Built*; its fault ranges are also those of the strips in the coordination study); with the voltage ratios of the device by name (`d.to_line`, `d.from_origin`, `d.from_far_end`, `d.to_lv`, `d.to_second_fault`). They return plain values; only `protectionresults.py` writes results. `disconnection.py` uses no selectivity code `generatorload.py` (ADR 0094 stage 1): the load of a generator against its rating. `loadvoltage.py` (ADR 0096): the voltages that a load is connected to against the limits of the project. | `selectivity.py` |
| `gelectrical/model/selectivitytables.py` | *Current (ADR 0079):* selectivity tables of the makers in `database/selectivity` (`tables.json` and one CSV file for each table; `SelectivityTable`), looked up by `selectivity.py` before it uses let-through data. A device is known by the library curve file kept with its curves | — |
| `gelectrical/model/earthselectivity.py` | *Current (ADR 0076):* selectivity of two devices for earth faults, with the ground and the line curves of both, over the L-G fault currents of the zone of the lower one (`EarthSelectivity`, `earth_intervals`). Results of its own beside those of `selectivity.py` | — |
| `gelectrical/model/earthvoltages.py` | *Current (ADR 0087 step 2):* voltages of an earth fault from the corrections of the return path model and the fault currents: earth potential rise, voltages passed on through a shared earth or the soil, currents of the earth networks. Solves nothing, so the earthing model needs no solver | `zonesolver/model.py` |
| `gelectrical/model/coordinationstudy.py` | *Current (ADR 0075, 0076, 0078):* `study`, the checks between selected elements (selectivity, also for earth faults, protection, inrush and starting) with the range of fault current in which each status holds, read-out values, the verdict and its reasons in words, and the fault currents each device meets. Verdicts come from `selectivity.py`, `earthselectivity.py` and `rulescheck.py`; it writes no results. `with_curves` gives a context with edited curves and the same fault currents. `protection_path` gives the elements to study together with one element. Served by `protection.study` and `protection.path` | — |
| `gelectrical/model/resultoverlay.py` | *Current (ADR 0067, 0071):* results that can be shown on the drawing: which result codes, the limit, the state of each value with its words, and the worst rules check result of each element. Reads finished results only. `gelectrical/symbols/overlay.py` has the signs of the states, places the boxes and badges on a sheet and draws them as SVG for the report | New |
| `gelectrical/model/earthnetworkview.py` | *Current (ADR 0071 D7, 0072):* regions of the earthing systems, what connects to each earth network, with its designation (RB, RE, RA, PE), and the open ends of return conductors. Used by the earthing overlay and the report. `gelectrical/symbols/earthing.py` places the badges on a sheet and draws the overlay as SVG for the report | New |
| `gelectrical/reports/networkgraphs.py`, `networkchecks.py`, `powerdiagram.py`, `earthdiagram/`, `svgparts.py`, `graphpage.py` | *Current (ADR 0067, 0068, 0069):* graphs of the power network and the earth network from the calculated models; connection check above both; layout and drawing of the power graph; the same of the earth graph; symbols and captions of both; self-contained web page from `templates/graph/` | `pplot` page of pandapower |
| `gelectrical/analysis/` | Pipeline orchestration (diagnostics → PF → SC → results → rules) returning typed results | `ProjectModel.run_*`, `MainWindow.on_run_analysis` |
| `gelectrical/design/` | *Current (ADR 0080):* design modules. `registry.py` loads, stores and migrates their data; `earthing/` is the [earthing design module](earthing-design.md), on the package `earthing` (ADR 0100) | New |
| `gelectrical/persistence/` | `.gepro` load/save, version detection, migrations, atomic write. *Current:* `migrations.current_form` turns stored data of any version into the current form, for files and blocks; the project model takes the current form only | `MainWindow.open_project/on_save`, `get_model/set_model` |
| `gelectrical/reports/` | Report HTML/PDF from the report definition (`reports/document/`: `specification` (definition), `sections/` (one class for each kind of section, returns content blocks), `context` (what a section may read), `columns` (tables with chosen columns), `sheetsize` (frame of a sheet and place of the legend box: each drawing at full size on a page of the size of its sheet, [ADR 0073](../decisions/0073-report-drawings-at-full-size-on-their-own-paper.md)), `content` and `formatting` (blocks and the text of their values), `render`, `publish`; [ADR 0031](../decisions/0031-report-definition-and-settings-refresh.md), [ADR 0070](../decisions/0070-report-content-model-sections-and-typed-rule-results.md), [ADR 0071](../decisions/0071-report-schedules-drawings-and-shared-overlay-layout.md)) (one PDF adapter: WeasyPrint Python API, or the WeasyPrint executable on Windows, [ADR 0016](../decisions/0016-weasyprint-windows-executable.md)), drawing PDF, report graphs as plain SVG ([ADR 0028](../decisions/0028-report-graphs-plain-svg.md)) | `ProjectModel.export_*`, `view/graph.GraphImage` |
| `gelectrical/reports/coordinationgraph.py` | *Current (ADR 0078):* the figure of a coordination study for the report: `build_plot` places the curves of `coordination.py` and the checks of `coordinationstudy.py` on the axes, `draw_plot` writes the SVG. The printed form of the combined view | — |
| `gelectrical/gtk/` | Legacy GTK UI (`MainApp`, views, Glade files); retired in M15 ([ADR 0030](../decisions/0030-gtk-retirement.md), branch `archive/gtk`) | `__init__.py`, `view/`, `interface/`, GTK parts of `misc.py` |

Rules for the engine refactor (applied in M2; still the rules for engine code):

- *Current:* the packages use each other in one direction. Each may use only
  the ones named here:

  | Package | May use |
  | --- | --- |
  | `core` | no other package |
  | `elementmodel`, `design` | `core` |
  | `model` | `core`, `elementmodel`, `design` |
  | `persistence` | `core`, `elementmodel`, `design`, `model` |
  | `symbols` | `core`, `model` |
  | `analysis` | `core`, `design`, `model` |
  | `reports` | `core`, `design`, `model`, `symbols` |

  `tests/engine/test_layers.py` checks this, also for imports inside
  functions, and lists the three exceptions with their reasons. Exports are
  called in `gelectrical.reports`, not on the project.
- *Current:* an import inside a function is for the start time (pandapower,
  networkx), with a comment that says so, or for two modules of one package
  that need each other.
- Keep element classes as the single source of field definitions, field-change
  side effects and calculations. Do not re-express them in schemas, TypeScript
  or MCP descriptions; generate those views from the classes.
- Replace `program_state` with explicit arguments (project settings, load
  profiles, registry). A temporary adapter kept the legacy GTK app working
  until its retirement in M15.
- Remove GTK and Pango imports from engine modules. Cairo may remain for PDF
  output and headless text measurement.
- Make geometry independent of rendering: `get_dimensions()` must not depend on
  a prior `render_element()` call. Extents come from symbol geometry plus text
  metrics computed by `gelectrical.symbols.metrics`.
- Element calculations must be deterministic and free of I/O except reading
  bundled or user libraries through `core.paths`.

### Headless text metrics

Element extents depend on text size. Decision rule (owner, 2026-11-26),
applied with [milestone M2](../migration/implementation-plan.md) measurements:

1. Preferred: Cairo toy text API or fontTools metrics with the bundled
   schematic font (no `gi` in the sidecar); must match current extents within
   one grid unit.
2. Fallback: PangoCairo via PyGObject without GTK (closest to current output,
   adds `gi` and Pango to the sidecar), only if option 1 cannot match.

Extents affect hit areas, assembly boxes and PDF layout, **not connectivity**.
The frontend measures its own SVG text for interaction; Python extents are used
for PDF export and headless queries.

*Current (M2, [ADR 0018](../decisions/0018-headless-engine-split.md)):*
option 1 is used. `gelectrical.symbols.text.CairoTextBackend` (Cairo toy API,
point sizes at 96 dpi like Pango, lines aligned like a Pango layout) is the
engine default (the only backend since the GTK app, which installed the
PangoCairo backend, was retired in M15). Measured
on all 249 elements of the baseline projects, Cairo extents differ from
PangoCairo extents by at most 3 drawing units (one grid unit is 16;
`tests/test_symbols_extents.py`, on `archive/gtk` since M15). Glyph rendering differs (kerning, synthetic
bold), so headless drawings differ from the legacy raster by 0.12–0.61 % of
pixels at 150 dpi (all 25 drawings above the 0.1 % limit); with PangoCairo text they are pixel-identical. Headless
captures with Cairo text are checked against a separate 1 % raster limit
(owner decision 2026-11-27, ADR 0018). `osifont` is resolved through
the system font configuration (fontconfig on Linux) for both backends.

*Current (2026-12-08):* line widths are measured without hinting
(`HINT_METRICS_OFF`, `HINT_STYLE_NONE`). Hinted advances are rounded to whole
pixels at the drawing size (osifont 7 pt), which made widths about 2 % shorter
than the text the SVG views draw (for example 98.0 against 99.6 drawing units),
so assembly boxes, selection bounds and reference underlines ended short of
the text on the right. Ascent and line height stay hinted, so the vertical
label layout is unchanged.
The element box (`get_dimensions`) now keeps the offset of the union of
ports, symbol and labels (`model_x0`, `model_y0` from
`symbols.geometry.model_box`). Before, the box started at the element origin
with the union's size, so a symbol part left of the origin (loads: one unit)
pulled the right edge in by that amount. Connectivity does not use extents;
the regression baseline is unchanged (drawings within the raster limit).

## 3. Domain identity

- Each element and sheet receives a stable `uid` (UUID4 string) when created or
  loaded. Commands, events, MCP tools and the frontend address elements by
  `uid`, never by list index.
- The file format keeps positional references for compatibility (assembly
  `children_codes`), and adds `uid` as an additive key. See
  [project format](project-format.md).
- Global node numbers are analysis artefacts. Services expose nodes as stable
  sets of `(element uid, port index)` so results can be re-attached after edits.

*Current (M4):* `uid`s are attributes set by the service layer
(`modern/backend/document.py`), not part of `ElementModel.get_model()`, so
engine copies never duplicate them; `gelectrical/core/ids.py` creates and
checks them. Node keys are `N[uid:port|...]` (`drawing.connectivity`,
analysis node overlay).

## 4. Runtime and sessions (`modern/backend/runtime.py`)

Adapted from GEstimator's `Runtime`:

- One process hosts one `Runtime` with an **owner thread** and a bounded request
  queue. All reads and writes of project state run on the owner thread.
- Each open document is a `Session` (project document, undo history, revision,
  analysis results, dirty flag, file path). Sessions are independent; there is
  no shared mutable default state (fixes D4).
- The MCP adapter targets the **active session** chosen by the desktop, plus
  explicit session selection where a tool allows it.
- HTTP/MCP threads only parse and authenticate; they submit work to the owner
  queue and wait for results with bounded timeouts.

*Current (M4):* `Runtime` starts with session `main`; one job thread runs
analysis and export jobs (no worker process yet, ADR 0019 point 5).

## 5. Application services (`modern/backend/services/`)

Services expose **queries** (read-only) and **commands** (mutations).

| Service | Queries | Commands |
| --- | --- | --- |
| `ProjectService` | state, settings, sheets, recent files | new, open, save, save_as, close, set_settings |
| `CatalogService` | element types, field schemas, palette groups, symbols | — |
| `DrawingService` | sheet contents, element details, selection helpers, connectivity | insert, move, rotate, delete, set_fields, add_wire, edit_wire, assemble, ungroup, paste, link_references, renumber, sheet add/remove/reorder/update |
| `LibraryService` | database catalogues, search, item details | apply_database_item |
| `LoadProfileService` | profiles, library profiles | set_profiles (one undo entry) |
| `ProtectionService` | evaluated curves for elements, coordination dataset | set_protection_parameters |
| `AnalysisService` | job status, results, messages, overlays | start_analysis, cancel, clear_results, run_rules_check |
| `ExportService` | — (exports do not change project state) | export_report, export_drawing_pdf, export_json, export_protection_settings |
| `HistoryService` | undo/redo availability and labels | undo, redo |

### Command contract

Every command:

1. Validates inputs (types, ranges, selection lists, existence of `uid`s,
   `if_revision` when supplied) **before** any change.
2. Runs inside a `Transaction`. Nested commands join the outer transaction.
3. Applies changes through engine methods (for fields: `set_text_field_value`,
   so derived fields update exactly as today).
4. On success: records **one** undo entry with a human-readable label,
   increments the session `revision`, marks the session dirty and emits a
   `changed` event with the affected `uid`s and categories.
5. On failure: restores the pre-transaction state completely and returns a
   structured error. No partial writes.
6. Supports `preview=True`: executes, collects the result and change set, then
   rolls back without touching history, revision or dirty state.

### Transactions and undo ([ADR 0009](../decisions/0009-undo-transactions.md))

Design: snapshot-based transactions over the canonical document.

- Before the first change, the transaction captures the serialized state of the
  parts it touches (per-element `get_model()` plus `uid`, sheet fields, project
  fields, load profiles). Undo restores the captured "before" state; redo
  restores the "after" state.
- Undo granularity and labels must match the current application for each
  user action (verified by the undo tests in the
  [regression baseline](../migration/regression-baseline.md)).
- `undo.py` is the engine's undo stack, and `core/undoable.py` has `@undoable` and `group`; the
  services record its actions (see *Current (M4)* below).
- History is bounded (configurable, default 200 entries). Opening or creating a
  project clears history, as today.

*Current (M4):* whole-document snapshots with structural sharing; labels
are recorded from the engine's `@undoable` actions through a recording stack
(ADR 0019). The legacy-action-to-command table with its few differences is in
[backend protocol §5](backend-protocol.md#5-undo-labels-legacy-action--service-command).

### Revisions and change events

- `revision` is a per-session integer incremented by every committed command,
  undo and redo.
- Events: `{"event": "changed", "session": "...", "revision": 42,
  "changes": [{"kind": "element", "uids": [...]}, {"kind": "sheet", ...}],
  "source": "desktop" | "mcp"}`.
- The frontend refreshes affected data after an event. Desktop edits carry the
  revision they were based on; a stale edit is rejected and the typed value is
  kept for retry (pattern from GEstimator).

## 6. Analysis jobs

Analysis can take seconds to minutes (time series, large networks). It must not
block the owner thread or the UI.

1. `start_analysis(settings)` validates settings, captures an immutable
   **snapshot** of the project document at the current revision and returns a
   `job_id` immediately.
2. A job runner executes the existing pipeline on the snapshot:
   network model → power models → diagnostics → PF/time series → SC →
   result mapping → optional rules check → optional exports.
3. Progress events: `{"event": "progress", "job": "...", "stage": "sc_sym",
   "fraction": 0.4, "message": "..."}`.
4. Cancellation is cooperative between stages. If PoC measurements show long
   single stages, run jobs in a **worker process** (spawned once and kept warm)
   for hard cancellation and isolation from the owner thread
   ([ADR 0003](../decisions/0003-backend-transport.md) open question).
5. Results are stored per session with the source revision. If the project
   changed since, results are flagged **stale** in the UI and MCP responses.
6. Analysis does **not** insert display-node elements into the document
   (fixes D7; approved by the owner 2026-11-26, feature E09 `Changed`). Node
   markers become a results overlay keyed by node identity.

Result records are typed (`value`, `unit`, `caption`, `decimal`, optional
time-series), derived from current `res_fields` so that captions and units stay
identical.

## 7. Desktop JSON Lines protocol

Adapted from GEstimator ([ADR 0003](../decisions/0003-backend-transport.md)),
with multiplexing and unsolicited events.

- UTF-8 JSON objects, one per line, on stdin/stdout. Diagnostics go to stderr.
- Request: `{"id": "r-17", "session": "s-1", "method": "drawing.move",
  "params": {...}}`.
- Response: `{"id": "r-17", "result": {...}}` or
  `{"id": "r-17", "error": {"code": "STALE_REVISION", "message": "...",
  "field": "...", "details": {...}}}`.
- Events (no `id`): `changed`, `progress`, `job_finished`, `session_closed`,
  `mcp_status`, `log`.
- Requests may be outstanding concurrently; responses can arrive out of order.
  The Rust bridge matches responses by `id` and forwards events as Tauri events
  (GEstimator's bridge blocks on one request at a time; GElectrical must not).
- Error codes: `INVALID_REQUEST`, `VALIDATION_ERROR`, `NOT_FOUND`,
  `STALE_REVISION`, `CONFLICT`, `FILE_ERROR`, `JOB_ERROR`, `CANCELLED`,
  `BACKEND_ERROR`.
- Limits: line length, ID length and array sizes are bounded (initial values
  from GEstimator: 2,000,000 characters per line, 100 characters per ID).
- `shutdown` closes sessions and exits; the Rust side kills and reaps the child
  if it does not exit.

Method names are namespaced by service (`project.open`, `drawing.insert`,
`analysis.start`, ...). *Current (M4):* the canonical list is generated from
the service registry into [backend protocol and services](backend-protocol.md#6-methods);
`mcp_status` and `log` events are not emitted yet (M13).

## 8. Data contracts (summary)

| Contract | Shape (indicative) |
| --- | --- |
| Element type | `{code, name, group, advanced, icon, tooltip, ports, fields: FieldSchema[], symbol}` |
| FieldSchema | `{code, type, caption, unit, decimal, selection_list, selection_images, enabled, editable, floating, tooltip, alter_structure}` derived from field dicts |
| Element | `{uid, code, sheet_uid, x, y, orientation, ports, fields: {code: value}, field_state: {code: {enabled, selection_list}}, label_lines}` |
| Wire | `{uid, points: [[x, y], ...]}` |
| Result field | `{code, caption, unit, value, decimal, graph?}` |
| Message | `{severity, title, text, uids: [...], nodes: [...]}` |

Numbers cross the boundary as JSON numbers for engineering floats (values are
already floats in the engine). User-typed arithmetic is sent as strings and
evaluated by `core.expressions`.

## 9. Security and robustness

- No `eval`, `exec` or `pickle` on project, database, clipboard or MCP data
  ([ADR 0011](../decisions/0011-safe-expressions.md)). *Current since M3*
  (`core/expressions.py`, `core/database.py`, `model/clipboard.py`; report
  autoescape and URL fetcher in `reports/document/render.py`, re-exported by `reports/export.py`).
- Validate file paths; resolve library files only inside allowed roots.
- Save atomically (temporary file in the same directory, fsync, replace) and
  keep the previous file as a backup. See [project format](project-format.md).
- Reports: enable Jinja2 autoescaping and restrict WeasyPrint URL fetching to
  bundled resources.
- Long-running work never holds the owner thread.

## 10. Testing hooks

- Engine and services are importable under pytest without a display.
- `tests/` uses the real engine and sample projects; transports are tested by
  spawning `python -m modern.backend` (JSON Lines) and through the MCP SDK
  client. See the [testing guide](../testing.md).

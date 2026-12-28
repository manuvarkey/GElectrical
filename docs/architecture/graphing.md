# Graphing and curve editors

Status: **current** for the target design in §2 (ECharts in the app, plain
SVG report graphs), the M8
proof of concept in [§7](#7-m8-proof-of-concept-current) and the M11
coordination view, curve field dialog and load profile editor
([ADR 0023](../decisions/0023-properties-settings-protection.md)) and
the M12 result graphs ([ADR 0024](../decisions/0024-analysis-results-reports.md)); §1 describes the
retired GTK application. Navigation: [index](../README.md) ·
[frontend](frontend.md) · [EngineeringUI](engineering-ui.md) ·
[ADR 0006](../decisions/0006-charts.md).

## 1. Legacy implementation (GTK, retired in M15)

| Use | Implementation |
| --- | --- |
| Load profile editor | `GraphViewDialog` + `GraphView` (Matplotlib `FigureCanvas` GTK3Agg); click to add/remove points; 24 hourly values; database import |
| Inline graph previews in properties | `GraphView` in `FieldView` (setting *show graphs*) |
| Protection coordination | `ProtectionViewDialog`: log-log time-current plot with hatched device bands, damage/starting curves, disconnection-time line, node fault-current markers |
| Time-series result graphs | Results pane graphs from aggregated time-series data |
| Report graphs | `GraphImage` → SVG embedded in report HTML |

Curve data comes from Python: `GraphModel` lists, `ProtectionModel.evaluate_curves`
(NumPy arrays, Shapely polygons) and pandapower result tables.

## 2. Target

Interactive graphs move to **Apache ECharts** (Apache-2.0) wrapped by
EngineeringUI `charts/` components. Report graphs are written as plain SVG by
`gelectrical/reports/graph.py` (*current*, [ADR 0028](../decisions/0028-report-graphs-plain-svg.md);
standard library only, text as text in the report graph font). Matplotlib
was used only by the legacy GTK graph view, retired in M15.

Python remains responsible for:

- Evaluating protection, damage and starting curves (including the safe
  expression evaluator), band polygons and scaling to a voltage base.
- Validating load profile edits (value ranges, 24 points, monotonic time).
- Producing result series and statistics.

The frontend receives arrays of `[x, y]` in engineering units and renders them.

## 3. Capability check

| Requirement | ECharts approach | Verify in M8 |
| --- | --- | --- |
| Linear and log axes | `xAxis/yAxis.type = 'log'`, `logBase: 10` | Decade ticks and minor ticks |
| Log-log protection plots | Two log axes, current (A) vs time (s) | Range 0.01–3600 s, 1 A–100 kA (current `GRAPH_PROT_*` limits) |
| Multiple curves | Multiple `line` series | 20+ devices |
| Shaded tolerance bands | `custom` series drawing polygons via `api.coord` (works on log axes); hatch with `decal` patterns | Band between upper and lower curves, matching current hatching meaning |
| Operating regions/limits | `markLine`, `markArea` | Disconnection-time line, fault-current markers (max/min) |
| Legends and tooltips | Built in; formatter with engineering units | Legend toggling per device |
| Zoom and pan | `dataZoom` (inside + slider) | Log-axis zoom behaviour |
| Draggable control points | `graphic` elements with `ondrag` + `convertFromPixel` | Load profile points (snap to hour, clamp range); setting handles optional later |
| Load-profile editing | Step/line series + draggable points; table entry alternative | Keyboard editing via linked data grid |
| Engineering units and labels | Axis `formatter` using shared formatting helper (k, M prefixes) | 1 k, 10 k, 100 k labels on current axis |
| Large time series | `sampling: 'lttb'`, `large: true`, progressive rendering | 8,760 points × 10 series |
| SVG/vector export | `renderer: 'svg'` + `getDataURL({type: 'svg'})` or SSR | Compare with report needs |
| Light/dark themes | Theme objects built from EngineeringUI tokens | Token-driven, no hard-coded colours |
| Responsive resizing | `ResizeObserver` → `chart.resize()` in the wrapper | Panel resizing |

## 4. EngineeringUI chart components

| Component | Purpose | Key props / events |
| --- | --- | --- |
| `EuiChart` | Thin ECharts wrapper: init, theme, resize, dispose, SVG export | `option`, `renderer`; `ready`, `click` |
| `EuiLogLogPlot` | Time-current plot | `series: EuiCurveSeries[]`, `bands: EuiBand[]`, `markers`, `limits`, axis ranges; `select(seriesId)` |
| `EuiCurveEditor` | Editable point series (load profiles, custom curves) | `points`, `xDomain`, `yDomain`, `snap`; `change(points)` (host validates through backend) |
| `EuiSeriesChart` | Result time series and bar charts | `series`, `units` |

Types (`EuiCurveSeries`, `EuiBand`, `EuiMarker`) contain only presentation data
(id, label, points, style role). Style roles map to theme tokens
(`device`, `damage`, `starting`, `limit`, `fault-max`, `fault-min`).

## 5. Interaction flow (protection coordination)

1. User selects devices, cables, transformers, motors and nodes; opens the
   Protection view.
2. Frontend requests `protection.coordination(uids, base)`; Python returns the
   graphs (items with a `role`), the editable fields and parameters of each
   curve, and the voltages that the axis can refer to.
3. Parameter edits call `protection.set_parameters`, one command for each
   change. The view then requests its data again.
4. Export of settings to a spreadsheet stays a Python export.

*Current (2026-12-24, [ADR 0075](../decisions/0075-combined-protection-coordination-view.md)):*
the *Combined* view puts time, I²t and cut-off peak on one current axis, with the
verdicts of the engine along the current. The data goes this way:

| Step | Where |
| --- | --- |
| Curves, limits and fault currents, referred to one voltage | `model/coordination.py`, `protection.coordination` |
| Checks, where each status holds, values to read, verdicts in words | `model/coordinationstudy.py` (verdicts from `selectivity.py`, `earthselectivity.py` and the rules), `protection.study` |
| Elements to study with one element | `coordinationstudy.protection_path`, `protection.path` |
| Both on the axes of the view | `modern/src/combined.ts` to `EuiStackedLogPlot` |
| Both on the figure of the report ([ADR 0078](../decisions/0078-protection-coordination-in-the-report.md)) | `reports/coordinationgraph.py`, from `reports/document/sections/coordination.py` |

The last two place the same data in the same way; neither decides a status.

## 6. Proof of concept scope (M8)

1. Export fixtures from the engine: coordination datasets for the sample
   projects and load profiles.
2. Build `EuiLogLogPlot` and `EuiCurveEditor` stories with these fixtures in
   light/dark themes.
3. Verify every row in section 3; record screenshots and measurements.
4. Compare an ECharts SVG export with the Matplotlib report graph for one
   coordination case and decide whether report graphs can switch later.

## 7. M8 proof of concept (current)

*Branch `feat/m8-charts-poc` (2026-11-29). Evidence in the
[validation log](../migration/validation.md) M8 entry; decision in
[ADR 0006](../decisions/0006-charts.md).*

### Pieces

| Piece | Location | Notes |
| --- | --- | --- |
| Coordination data set (engine) | `gelectrical/model/coordination.py` | Headless copy of what `ProtectionViewDialog` plots for a selection: bands scaled to the highest voltage, damage/starting curves, disconnection-time line, node fault markers. Items carry a `role` and keep the legacy graph-model format and order. `tests/test_coordination_legacy.py` checks equality with the GTK dialog on six projects. M11: the coordination view uses it through `protection.coordination` ([ADR 0023](../decisions/0023-properties-settings-protection.md)). *Current:* the element voltages come from `refresh_voltages` (legacy `prepare_protection_coordination`); since analysis runs on copies, the service runs it on a copy of the committed state and caches the voltages per session while only curve fields change. *Current:* selected analysis result nodes (`N[...]` keys) add four markers each (`fault-sym-min`, `fault-sym-max`, `fault-lg-min`, `fault-lg-max`) from the current node results, after the legacy items, referred to the voltage of the curves (the title gives the current at the node); clicking a result node marker selects the node rather than starting a wire. *Current:* the view's **Curves** menu lists the curves grouped by element or node (names from the `labels` of `protection.coordination`), with a check box per element and per curve and Show all / Hide all; hidden curves leave the plot, legend and PDF export, for as long as the view is open (display only, nothing is stored). *Current (2026-12-05):* each result node starts with only its largest and smallest current shown (the maximum short circuit duty and the disconnection check; the backend marks the other two `hidden`, and they stay in the Curves menu); the menu draws tree guides from each element to its curves and keeps room for its scroll bar; the plot shows no title (the PDF export keeps it). *Current (2026-12-18, [ADR 0059](../decisions/0059-let-through-data-and-short-circuit-selectivity.md)):* a protection device with a selectivity result adds a `selectivity-limit` marker at its Is on the line protection graph (drawn with the limit style on the current axis); *Current (2026-12-18):* the view has two more graphs, *Let-through I²t* and *Cut-off peak* (`energy`, `peak` in the data set, only when a selected element has data), against prospective current: the device charts of the `let_through` blocks (`let-through` items, drawn as curves), and as level lines (`withstand`, `withstand-pe`, `pre-arcing`, `peak-threshold`, each with a short name `symbol`, drawn with the limit style on the y axis) k²S² of the line conductors (Icw² × 1 s for bus trunking), the bus trunking Ipk, the fuse pre-arcing I²t and √2 × Ii min of a breaker, with the Is markers. Each graph carries its own `axes` (label and unit of x and y). The curve field dialog of a line protection curve shows the block's data and the same two graphs for every chart that covers the rating (`let_through` of `protection.curve_field`); in the PDF report since 2026-12-24 (ADR 0078). *Current (2026-12-21, ADR 0059 addendum A1):* both let-through graphs have a `prospective` reference line (I²t = Ik² × 0.01 s; peak n × √2 × Ik with the IEC 60947-2 n factor), drawn dotted as a `starting` series; a flat energy class (MCB) or fuse system I²t limit is drawn from where it meets the prospective I²t up to the breaking capacity; a pre-arcing level derived from the cut-off chart says so in its title, and the curve field dialog lists the fuse system and where the I²t values come from |
| Coordination study (engine) | `gelectrical/model/coordinationstudy.py` | *Current (2026-12-23, [ADR 0075](../decisions/0075-combined-protection-coordination-view.md) stage 3):* checks, strips and read-out values for the combined view, through `protection.study`; `protection_path` finds the elements to study together, through `protection.path`. *Current (2026-12-24, stage 4):* the *Combined* mode of the coordination view draws them (`modern/src/combined.ts` puts both answers into the data of `EuiStackedLogPlot`; it chooses words and positions, and decides nothing). *Current (2026-12-28, [ADR 0093](../decisions/0093-cable-damage-curve-beyond-5-s.md)):* the strip of a line has the faults that can occur, from the smallest to the largest, as rule L-04 checks them. Where a generator can feed the line alone it starts at the damage curve |
| Fixture exporter | `tools/charts/export.py` | `fixtures [--check]`: four coordination cases (sheets of `sample.gepro`, `cov_radial_lv`, `cov_advanced`), 16 load profiles (projects and the first 12 library rows), six 24 h time-series results, written in the EngineeringUI presentation types to `packages/engineering-ui/stories/fixtures/charts/` (6 significant digits; `--check` uses a relative tolerance of 1e-6). `report-svg`: the report graph (`GraphImage`, plain SVG) of a case |
| Chart components | `packages/engineering-ui/src/charts/` | `EuiChart` (init, option merge keeping zoom, resize, dispose, SVG export through ECharts SSR), `EuiLogLogPlot`, `EuiStackedLogPlot` (log-log panels on one x axis with one zoom, crosshair and legend, and rows of intervals; `stackedOption.ts`; the marks of both log-log plots are in `logLogMarks.ts`), `EuiCurveEditor`, `EuiSeriesChart`; pure option builders (`logLogOption.ts`, `linearOption.ts`), point editing (`editing.ts`), zoom keys (`zoom.ts`), theme from tokens (`theme.ts`, `useChartTheme`) |
| Stories and tests | `stories/EuiLogLogPlot.stories.ts`, `EuiCurveEditor.stories.ts`, `EuiSeriesChart.stories.ts`; `tests/charts.spec.ts` | Light/dark, read-only/disabled, validation error, narrow/wide, 25 devices, 10 × 8,760 points, keyboard play functions, axe |
| Benchmark | `tools/charts_poc_bench.mjs` (+ `tools/charts_bench/`) | Production bundle in headless Chromium: render, zoom and update timings, SVG export, subpath bundle size |

Presentation types (`EuiLogLogData`, `EuiBand`, `EuiCurveSeries`,
`EuiMarker`, `EuiSeries`, `EuiPoint`) hold labels, points and roles only.
Roles: bands and curves take the palette (`--eui-chart-1…12`) in order, as the
legacy colours do; `starting` curves have a long dash and `reference` lines are thin and grey; markers use
`--eui-chart-limit`, `--eui-chart-fault-max`, `--eui-chart-fault-min`. The
curve editor only snaps, clamps and keeps profile x order; the host validates
each committed change; the M11 load profile editor sends all changes of the dialog as one `loadprofiles.set` on Apply.

### Capability check results (section 3)

| Requirement | Result |
| --- | --- |
| Linear and log axes | Verified. Log axes label decades only (`1`, `10`, `100`, `1 k` …); the 2…9 × decade **minor grid is drawn as mark lines** below the curves. *Current (2026-12-03):* log-log plots use **value axes of log10(value)** instead of ECharts log axes (points, bands, markers and the minor grid are transformed; labels, tooltips and slider labels show 10^v), because `dataZoom` windows are linear in the axis value: on a log axis a zoom jumped to the top decade and the curves left the window |
| Log-log protection plots | Verified with the legacy limits: 1 A–100 kA (ground 0.01 A–10 kA), 0.01–3600 s |
| Multiple curves | Verified: fixtures with up to 31 markers and 12 curves; 25- and 50-device stress cases (18.3 ms first render for 50) |
| Shaded tolerance bands | Verified: one `custom` series per band, polygon through `api.coord` on log axes, clipped to the grid, fill + outline + 45° `decal` hatching (the legacy `////`); works in canvas, SVG and SSR |
| Operating regions/limits | Verified: disconnection-time line and If min/max markers as `markLine`s, label on hover, tooltip |
| Legends and tooltips | Verified: scrolling legend in its own column, toggles each band/curve/marker; tooltips with engineering units. *Current (2026-12-03, ADR 0029):* the legend is drawn **inside the plot area** (top right, translucent panel, long names cut with a tooltip) and a toolbar button hides it; the tooltips are replaced by the **point picker**: a crosshair whose axis labels show the pointer position and a read-out next to the pointer with each series (curve time, band time range) at the pointer, interpolated between data points (`pick.ts`, `seriesReadout`, `logLogReadout`). *Current (2026-12-05):* the legend can be **dragged** to another place (`useLegendDrag`: the ECharts legend group is made draggable and its background panel takes the pointer, so the whole panel starts a drag; the inside zoom does not pan and a click after a drag does not toggle a series); the place is kept as percent of the chart (`legendPosition` of the option builders) through redraws, resizing and PDF export, and hiding the legend returns it to the top right. Mouse only |
| Zoom and pan | *Current (2026-12-03, ADR 0029):* no slider bars (they took space and added little); compact charts also zoom with Ctrl+wheel (the plain wheel still scrolls the pane). Verified before: drag pans, sliders on both axes, even in log space (log10 axes, see above); window limited to one decade (no labels inside a decade); keyboard `+ - 0` and arrows; toolbar buttons. *Current (2026-12-03):* the wheel works as in the drawing (`wheelNavigate`): Ctrl+wheel zooms about the pointer, the wheel scrolls vertically, Shift+wheel horizontally. Compact charts (`compact`: properties and results panes) have no toolbar, title, legend or zoom, so the wheel scrolls the pane; their "Display graph" button opens the full chart in a dialog. Profile curves (damage and starting curves) mark their points, as the legacy graph view did. *Current (2026-12-05):* box zoom (`useBoxZoom`, `zoomToBox`): Shift+drag, or a plain drag while the toolbar's box zoom tool is on, draws a rectangle and zooms each zoomable axis to it (Escape cancels). The wheel is handled in the capture phase, because zrender takes Ctrl+wheel as a trackpad pinch and stops the event; before this Ctrl+wheel did not zoom |
| Draggable control points | Verified: invisible `graphic` handles with `convertFromPixel`, snap to 1 h / 0.05, clamp to the domain, profile points never pass their neighbours; `preview` while dragging, `change` on release |
| Load-profile editing | Verified: click an empty spot to add, right-click a point to remove; keyboard (arrows select/change, Shift+arrows move in x, Insert, Delete, Home/End) with a live status line; a linked number list story. A data-grid link waits for the M11 data grid |
| Engineering units and labels | Verified: `formatEngineering` (`1 k`, `10 k`, `1.5 kA`) on axes, sliders and tooltips |
| Large time series | Verified: 10 × 8,760 points render in 34–39 ms (LTTB sampling, progressive rendering), zoom step 11–12 ms |
| SVG/vector export | Verified: `renderSvg` (ECharts SSR, no DOM) about 9 ms, 97 kB (10 kB gzip) for the sample plot; see the comparison below. *Current (2026-12-03, ADR 0029):* the graph dialog, curve and coordination views have an **Export PDF** button: the chart renders an SVG document in the light theme with title and legend, and the backend writes a vector PDF with WeasyPrint (`export.chart_pdf`, `reports.export_svg_pdf`). The app draws its charts with the SVG renderer (sharp text at fractional display scales) |
| Light/dark themes | Verified: colours read from tokens on mount and on theme change; stories pass axe in both themes |
| Responsive resizing | Verified: `ResizeObserver` in `EuiChart`; editor handles follow; narrow stories hide the legend |

### Report graphs (step 4)

The ECharts SVG export of `sample-s1/line` was compared with the Matplotlib
report graph of the same data set (`tools/charts/export.py report-svg`,
`GraphImage` as the report uses it; both rendered with `rsvg-convert`).
Content is equivalent: the same five bands, seven curves, the disconnection
line and the fault markers on the same axes. Differences: Matplotlib's
legend lists every item (over the plot); the ECharts export keeps the
interactive scrolling legend, so a static export shows only its first page;
the SVG text needs the report font available to WeasyPrint; Matplotlib
report bands are unhatched. **Decision:** report graphs stay on Matplotlib.
Switching later needs an export-specific legend layout and a font check in
the WeasyPrint pipeline (M12 may revisit). *Superseded 2026-12-01:* report
graphs moved from Matplotlib to plain SVG written by `GraphImage` itself
(ADR 0028), not to ECharts; the legend is laid out for static output and the
text uses the report's `@font-face` fonts.

### Limits found

- Log-axis ticks only at decades (handled with the minor grid and the
  one-decade zoom limit).
- The charts subpath with ECharts is 888 kB minified / 256 kB gzip
  (components alone 40 kB / 13 kB): acceptable for the desktop app, loaded
  only by hosts that import `charts`.
- Mark lines draw above series unless given `z: 0` (fixed for the grid).
- Calling `setOption` inside ECharts' `finished` event is rejected; the
  editor moves its handles after option updates and on resize instead.

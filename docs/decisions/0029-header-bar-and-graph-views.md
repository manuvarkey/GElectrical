# 0029. Header bar and graph view improvements

- Status: Accepted (owner, 2026-12-08, after review)
- Date: 2026-12-03
- Related: [UI guidelines](../ui-guidelines.md),
  [frontend](../architecture/frontend.md),
  [graphing](../architecture/graphing.md),
  [EngineeringUI](../architecture/engineering-ui.md),
  [ADR 0006](0006-charts.md), [ADR 0021](0021-desktop-vertical-slice.md)

## Context

Owner feedback on the desktop app (2026-12-03):

- The ribbon tab strip doubled as the window title bar. GEstimator has a
  separate header bar (application menu, common actions, project name, theme
  and help, window buttons) above its ribbon; GElectrical should match it.
- Graph views wasted space and were awkward to read: the legend took its own
  column (log-log) or row (series), the zoom slider bars added little, long
  graph titles (for example `Pa, Pb, Pc: …` of bus trunking results)
  overlapped the legend although the dialog title repeats them, inline graphs
  did not shrink with the side panel, text looked blurred, there was no way
  to export a graph and no way to read values between data points.

## Decision

**Header bar.** EngineeringUI gets `EuiHeaderBar` and `EuiApplicationMenu`
(MIT, adapted from GEstimator's title bar and `ApplicationMenu`, styled with
its tokens: square inset hover outlines, separators, the accent brand mark).
The app defines its content in `modern/src/header.ts`:

- application menu: New, Open, Save, Save as, Close project; Export drawing
  PDF, Export report, Print; Project settings, Program settings, MCP
  settings; Documentation, Keyboard shortcuts, About; Close window (desktop);
- common actions: New, Open, Save | Undo, Redo | Run analysis;
- project name with the unsaved mark (drags the window in the desktop
  shell), theme and shortcuts buttons, window buttons.

The ribbon stays below the header bar without the File and Edit groups and
the Help tab (now in the header bar and menu). Its Home tab holds Clipboard
and Project. Command ids are unchanged; both bars call `useShell.command`.

**Graph views** (`EuiSeriesChart`, `EuiLogLogPlot`):

- legend inside the plot area (top right, translucent panel), with a toolbar
  toggle;
- no slider bars; drag pans, Ctrl+wheel zooms about the pointer (also in the
  compact inline graphs, where the plain wheel keeps scrolling the pane);
- `showTitle` lets the host omit the drawn title when it shows the title
  already (graph dialog); the exported document keeps it;
- point picker: ECharts axis pointers label the pointer position on both
  axes, and a read-out next to the pointer lists every series at the
  pointer, interpolated between data points (step series hold their value;
  log-log curves are interpolated in log space; bands give their time range
  at the current). It replaces the ECharts tooltips, which only showed the
  nearest data point and were not redrawn while the nearest points stayed
  the same;
- PDF export: the chart renders an SVG document in the light theme with
  title and legend over the full range; the backend command
  `export.chart_pdf` (job) writes it to a vector PDF with WeasyPrint, as the
  report graphs are rendered, with the restricted URL fetcher of the report;
- the app draws its charts with the SVG renderer: text stays sharp at
  fractional display scales, and the graphs are small (24 points per series
  in time-series results; 10 × 8,760 points render with LTTB sampling).

Chart dialogs are mounted only while open, so ECharts is not loaded at
start-up.

## Consequences

- No engineering values change: interpolation and read-outs are display only
  (from the points Python supplies), like the axis labels.
- `export.chart_pdf` is a new protocol method (documented in the backend
  protocol method table); it is not an MCP tool.
- e2e helpers address header bar commands with `header()` and menu commands
  with `appMenu()`; ribbon commands are scoped to the ribbon.

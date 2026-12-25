# 0024. Analysis settings, results, messages and outputs

- Status: Accepted (owner, 2026-12-08; implemented in M12, 2026-11-30). Decision 3 (export folder in
  the analysis job) is replaced by [ADR 0083](0083-report-tab-and-separate-exports.md)
- Date: 2026-11-30
- Related: [frontend](../architecture/frontend.md),
  [backend protocol](../architecture/backend-protocol.md),
  [graphing](../architecture/graphing.md),
  [regression baseline](../migration/regression-baseline.md),
  [ADR 0019](0019-service-layer-implementation.md),
  [ADR 0021](0021-desktop-vertical-slice.md),
  [ADR 0023](0023-properties-settings-protection.md)

## Context

Milestone M12 completes analysis and output in the desktop app: feature
rows C05, C06, E01–E12, F01–F07 and B26 of the
[feature inventory](../migration/feature-inventory.md). After M9 the shell
ran the analysis with the project's simulation settings, ran the rules
check with every run, listed messages and exported the drawing, report and
network JSON one by one. Missing were the analysis settings dialog, the
export of results to a folder after a run, result graphs, the warning
colour of a selection made from a message, clearing results, printing, and
evidence that the report and the drawing equal the legacy output.

## Decision

1. **Analysis settings dialog as in the legacy app.** *Run analysis* (F5)
   opens the dialog; *Run* stores the values in the project's Simulation
   settings (one undo entry, legacy label *Update analysis settings*, none
   when nothing changed) and starts the job. The new query
   `analysis.settings` returns the values, the power flow methods, the
   legacy dialog notes (asymmetric power flow, power flow with diversity,
   time series) and the project file's folder as the default export folder.
   The notes are Python data; the dialog only shows the ones that apply.
2. **The rules check is its own command again** (legacy behaviour). M9 ran
   it with every analysis; now *Rules check* runs it on the current results
   (`analysis.rules_check`), and `analysis.start(rules_check)` stays for
   scripts and MCP.
3. **Export folder in the analysis job (F06).** `analysis.start` takes an
   `export` setting and an `export_folder`. When export is on, the folder
   must exist before the job starts, and a completed run writes the legacy
   set: `network.html`, `graph.html`, `network.json`, `report.html`,
   `report.css`, `report.pdf`, `drawing.pdf`. The legacy dialog wrote them
   from four threads; the job writes them one after the other on the job
   thread (Matplotlib and WeasyPrint are not thread-safe), with progress
   per file. A run stopped by critical diagnostics or a failing step
   exports nothing, as before. The analysis summary names the folder and
   the files written.
4. **Result graphs (C05).** Result fields keep their legacy graph options
   (`ResultField.graph_options`, the field schema form). With the program
   setting *Show graphs in field view* the inspector draws time-series
   results under their summary text with `EuiSeriesChart`, loaded on first
   use. Ranges in results (`range(0, 24)` time steps) are JSON lists now;
   before, `json_safe` turned them into text.
5. **Message selection (B26, C06).** Messages carry `node_uids`: the
   elements at their nodes, computed in Python from the node identities,
   which the legacy select callback selected
   (`ProjectModel.select_networkmodel`). Selecting a message selects its
   elements, those elements and the node markers, shows the sheet of the
   first one and draws the selection in the schematic warning colour (legacy
   `COLOR_SELECTED_WARNING`) until the next selection on the drawing.
6. **Clear results (E10 Changed).** *Clear results* calls `analysis.clear`.
   Results and node markers are not document state since E09 (approved
   overlay), so clearing them is not an undoable document change: no undo
   entry, no revision, the unsaved mark is unchanged. The legacy app
   recorded an undo entry *Clear analysis results* because node display
   elements were document elements.
7. **Print through the system PDF viewer (F02 Changed, approved
   2026-11-26).** *Print* (Ctrl+P) runs the new job `export.print_pdf`,
   which writes the drawing PDF (with current results) to
   `<temp>/gelectrical-print/<project>.pdf`; the shell opens it with the
   system viewer, which prints. The Tauri capability allows
   `opener:allow-open-path` for that folder only. In the browser (dev
   bridge) the notification shows the path.
8. **Output parity evidence.** The report exported through the services is
   compared with `report.txt` of the regression baseline (text extraction).
   The only allowed difference is the listing of Simulation settings that
   the run itself stored (the baseline capture ran the steps without the
   dialog). The sheets the drawing PDF is made from (the analysed copy) are
   rasterized like the baseline in a process that isolates its environment
   like the baseline capture, and compared with the headless raster limit
   (`HEADLESS_CAIRO_TEXT_PIXEL_FRACTION`); the PDF must have one page per
   sheet. No tolerance changed.

## Alternatives considered

- *Export files in parallel as the legacy dialog did*: Matplotlib (report
  graphs) and the report adapter share process state; sequential writing is
  simpler and the job reports progress per file.
- *Frontend-side list of the elements at a node*: would read connectivity in
  TypeScript (rule 1); Python already has the node identities.
- *Rasterizing the drawing PDF itself in tests*: needs a PDF renderer in
  the test environment (poppler or pdfium). The PDF is written by the same
  `export_drawing` call on the same project copy that the raster test draws;
  the PDF test checks the page count.
- *An undoable clear*: there is no document change to undo since results
  are an overlay (E09).

## Consequences

- New backend methods: `analysis.settings`, `export.print_pdf`; additive
  parameters `analysis.start(export_folder)` and setting `export`; additive
  DTO keys `ResultField.graph_options`, `Message.node_uids`, analysis
  summary `export`. Method table and schemas regenerated.
- No engine module changed; engineering results are unchanged.
- Text in the user's fontconfig set-up changes the drawing raster; tests
  that compare rasters must isolate the environment as the baseline
  capture does (`tests/services/render_analysis_drawings.py`).
- EngineeringUI gains the `print` and `eraser` icons.

## Verification

- `tests/services/test_analysis_reports.py`: dialog values and storage,
  export folder file set, no export after critical diagnostics, report text
  equal to the baseline on every project with `report.txt`, drawing sheets
  equal to the baseline rasters and PDF page counts on every project, print
  folder, result graph options, message node elements, clear results,
  impedances (E08).
- `tests/services/test_analysis_baseline.py` (unchanged): results and
  rules-check messages through the services equal the baseline.
- `modern/e2e/analysis.spec.ts` and the updated `workflows.spec.ts`
  (Playwright, real backend).

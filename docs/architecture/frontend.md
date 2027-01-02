# Frontend architecture

Status: **current** for the M6 foundation (npm workspaces, Vite + Vue +
strict TypeScript + Quasar), the M9 desktop vertical slice (backend
client, documents and sessions, inspector, analysis jobs, exports, Tauri
integration, Playwright workflows; [ADR 0021](../decisions/0021-desktop-vertical-slice.md))
schematic editing (M10; [ADR 0022](../decisions/0022-schematic-editing.md))
and the property, settings, database, load profile and protection editors
(M11; [ADR 0023](../decisions/0023-properties-settings-protection.md))
and the analysis outputs and result graphs (M12;
[ADR 0024](../decisions/0024-analysis-results-reports.md)); items marked
*proposed* below are not built yet. Navigation: [index](../README.md) ·
[architecture overview](../../ARCHITECTURE.md) · [EngineeringUI](engineering-ui.md)
· [UI guidelines](../ui-guidelines.md) · [backend](backend.md).

The frontend is a Vue 3 + TypeScript application built with Vite and hosted by
Tauri 2. It renders authoritative backend state, collects input and provides
visual feedback. It never calculates or validates engineering values.

## 1. Stack

| Concern | Choice | Notes |
| --- | --- | --- |
| Framework | Vue 3 (Composition API, `<script setup>`) | Small single-purpose components |
| Language | TypeScript (strict) | `any` only inside documented third-party adapters |
| Build | Vite + `@vitejs/plugin-vue` | Dev server for browser tests |
| Component toolkit | Quasar 2 via `@quasar/vite-plugin` (no Quasar CLI) | Layout, menus, dialogs, inputs, tree, splitter, notify, dark mode |
| Shared UI | `@kavilgroup/engineering-ui` workspace package | See [EngineeringUI](engineering-ui.md) |
| Tables | Tabulator (through EngineeringUI `datagrid`) | Database browser, schedules, results tables |
| Charts | Apache ECharts (through EngineeringUI `charts`) | Protection coordination, load profiles, result graphs |
| Schematic | Custom Vue SVG (ADR 0005, accepted 2026-11-29) | See [schematic editor](schematic-editor.md), [ADR 0005](../decisions/0005-schematic-library.md) |
| Native | `@tauri-apps/api`, plugins dialog, clipboard-manager, single-instance, opener | File I/O happens in Python |
| State | Composables with `reactive`/`ref`; no global store library initially | Add Pinia only with an ADR if composables become insufficient |

GEstimator uses PrimeVue; GElectrical uses Quasar as selected for this
project. Components adapted from GEstimator are ported to Quasar primitives or
to toolkit-independent EngineeringUI components ([ADR 0002](../decisions/0002-frontend-stack.md)).

Current commands (repository root): `npm ci`, `npm run dev` (shell on
`http://127.0.0.1:1420` against the real backend through the dev bridge, M9),
`npm run check` (format, boundary, licences, type check, Vitest, builds),
`npm run e2e` (Playwright workflows), `npm run storybook`, `npm run tauri:dev`.

## 2. Directory layout (`modern/src/`)

```text
modern/src/
├── main.ts                 # createApp, Quasar plugin, EngineeringUI theme, router-less shell
├── App.vue                 # shell composition only (header bar, ribbon, rail, panels, status bar)
├── views/                  # workspace views: SchematicView, DatabaseView, ProtectionView,
│                           # LoadProfileView, AnalysisView, ReportView, StartView
├── components/             # GElectrical-specific components (ribbons, dialogs, inspectors)
├── composables/            # useSession, useDocuments, useSelection, useCommands,
│                           # useAnalysisJob, useBackendEvents, useShortcuts
├── services/
│   ├── backend.ts          # typed JSON Lines client over Tauri invoke + events
│   ├── commands.ts         # command wrappers: revision, preview, error mapping
│   └── native.ts           # Tauri dialogs, clipboard, file-open queue
├── types/                  # generated DTO types + hand-written view types
└── assets/                 # app icons, symbol sprites (generated)
```

Current layout (M9–M12):

| Path | Contents |
| --- | --- |
| `services/backend.ts` | `BackendClient`: typed wrappers of the backend methods used by the shell, `BackendError` |
| `services/transport.ts` | Tauri transport (`backend_request`, `backend-event`, `backend-exited`) and the browser bridge transport (HTTP + server-sent events) |
| `services/native.ts` | Dialogs (Tauri plugin or the in-app path prompt), opener, window title, close guard, file-open queue and drag-and-drop |
| `services/types.ts` | Hand-written DTO subset (generation from the JSON Schemas still proposed) |
| `composables/useWorkspace.ts` | Documents = backend sessions, caches of state, scenes and results, unsaved guard, open/save/close, analysis settings dialog and analysis, rules check, clear, export and print jobs, message selection (warning colour) |
| `composables/useShell.ts` | View state (panels, ribbon, status bar, zoom), header bar and ribbon commands and shortcuts, window title |
| `composables/useEditor.ts` | M10: editing tool, insert preview, palette catalogue, every editing command (with `if_revision`), clipboard, sheets, references, inspector edits, view memory per sheet |
| `composables/useProperties.ts` | M11: program and project settings, multiple selection edits, database dialog, curve fields, load profiles, coordination view (each change one command; refetch per revision) |
| `composables/useReport.ts` | Report tab ([ADR 0083](../decisions/0083-report-tab-and-separate-exports.md)): the report settings being edited, stored after a pause with `report.set_definition` ([ADR 0031](../decisions/0031-report-definition-and-settings-refresh.md)), and the last preview of each document (`report.preview`, a job, [ADR 0070](../decisions/0070-report-content-model-sections-and-typed-rule-results.md)), kept while the results are out of date. `useShell` stores a pending edit before a command that uses the settings (save, undo, export, close). The project settings load the definition too and apply it with `project.set_settings` (`report`) |
| `composables/useSelectionDetail.ts`, `useDialogs.ts` | Inspector data for the selection (element, common fields of several elements of one type, or the sheet when nothing is selected); promise-based dialogs |
| `components/` | `SchematicView` (schematic editor with node overlay), `PalettePanel`, `BlocksPanel` (reusable blocks, ADR 0085, with `SaveBlockDialog` and `composables/useBlocks.ts`), `SheetList`, `InspectorPanel` (+ `FieldPreview` graphs, `ResultGraph` time-series results), `MessagesPanel`, the Report tab (`ReportPreview` in place of the drawing, `ReportSettingsPanel` beside it: `ReportForm` with `ReportFontField` and `ReportColumns`, ADR 0032), dialogs (analysis settings, unsaved, path, recent, about, settings (`SettingsDialog`, theme cards, MCP server page with `McpPanel`) and project settings (`ProjectSettingsDialog`, title-block preview, Reports page with `ReportForm`) through `FieldPagesDialog` on `EuiSettingsLayout` (page rail, search, changed filter, reset to default, extra pages of the host), database, curve field, load profiles, coordination, renumber, link references, shortcuts); chart dialogs load as async components |
| `earthing.ts`, `components/EarthingPanel.vue` | Earthing overlay (ADR 0037): colour token and hatch per system, display (colour fill or hatch, `earthingDisplay`), legend and zones card over the drawing; merged region outlines in `SchematicView.vue`; data from `drawing.earthing`, cached per document in `useWorkspace` while the overlay is on |
| `resultOverlay.ts`, `components/ResultsPanel.vue` | Results overlay (ADR 0067, 0071 D6): colours, choice of the result, legend and list of values; `SchematicView.vue` draws the boxes and badges where the backend places them; words, signs, places and values from `analysis.overlay`, loaded per document in `useWorkspace` while the overlay is on. One overlay at a time (`toggleOverlay`) |
| `components/ModePanel.vue`, `DrawingPanel.vue` | Mouse actions and keys while inserting, pasting or moving, with the insert-time properties (B03), over the drawing (ADR 0067); keys from `modeShortcuts` in `shortcuts.ts`. `DrawingPanel` is the card that this and the results panel use |
| `earthNetworks.ts`, `components/EarthNetworkDialog.vue` | Earth networks (ADR 0047) in the earthing overlay: names of the connection points; badges drawn in `SchematicView.vue` where the backend places them (ADR 0072) with the open return conductor ends; data from `earthnetworks.overlay`, loaded with `drawing.earthing` in `useWorkspace`; the zone or network shown alone is `earthingFocus` of the document, set from `EarthingPanel.vue`, which also lists each network's worst earth potential rise from the last analysis (C29). The dialog edits the network list (`earthnetworks.set`) |
| `earthing-design/` | Earthing design workbench ([ADR 0080](../decisions/0080-earthing-design-module.md), [module](earthing-design.md)): `useEarthingDesign.ts` (state and commands), `ribbon.ts` (*Design* tab), `plan.ts` and `PlanView.vue` (plan editor), `space.ts` (camera and geometry), `spaceDrawing.ts` (drawing) and `View3D.vue` (3D view), `mapPicture.ts` (colours of the voltage map and the current density), panels and dialogs. Loaded when the tab is first opened |
| `charts.ts` | Maps backend graph models (coordination graphs, curve fields, load profiles, result graphs) to the EngineeringUI chart types; no calculation |
| `combined.ts`, `components/CoordinationDialog.vue` | The combined coordination view (ADR 0075): `combined.ts` puts the graphs and the checks of `protection.study` into the data of `EuiStackedLogPlot`. It only scales currents to the chosen voltage; every verdict and its words come from the engine. The dialog holds the choices of the view; `CoordinationChecks.vue` is the list of checks with the help, `CoordinationCurves.vue` the menu of curves |
| `schematic/` | Scene types, editor tools and snapping (`tools.ts`), scene layers as SVG (`svg/SceneLayers.vue`) |
| `shortcuts.ts` | Shortcuts window content (A16) |
| `format.ts`, `links.ts`, `ribbon.ts`, `header.ts` | Display formatting of result values, web links (keep in step with the Tauri opener scope), ribbon definition, header bar definition (application menu, common actions; panel toggles joined, theme toggle apart) |
| `chartExport.ts` | PDF export of graph views (`export.chart_pdf`), provided by `App.vue` to the graph components |
| `../vite/backendBridge.ts` | Dev-server plugin relaying the protocol to `python -m modern.backend` |
| `../e2e/` | Playwright workflows against the real backend |

Rules:

- `App.vue` composes; it does not own workflows. Extract a composable or
  component before adding a concern to the shell (GEstimator lesson: its
  `App.vue` grew past 1,000 lines).
- Components under `components/` may import EngineeringUI; EngineeringUI never
  imports from `modern/`.
- Backend method names appear only in `services/` and composables, never in
  EngineeringUI.

## 3. Data ownership

| Kind | Owner | Examples |
| --- | --- | --- |
| Authoritative state | Python, cached per session and revision | Elements, fields, field state, results, messages, settings |
| View state | Vue composables (per document) | Selection, zoom/pan, active sheet, panel sizes, expanded nodes |
| Transient edit state | Component | Drag preview, rubber band, typed but uncommitted value |
| Preferences | Python program settings (persisted); `localStorage` only for cosmetic UI memory | Theme, fonts, recent files |

The cache is replaced from backend responses. Optimistic display is allowed
only for transient feedback (for example, an element following the pointer);
the committed position always comes from the backend response.

## 4. Backend client

- *Current (M9):* `client.request(method, params, session)` sends one JSON
  Lines request through the Tauri command `backend_request` (desktop) or the
  dev bridge (browser) and resolves with the result or rejects with a
  `BackendError`. Multiple requests may be in flight.
- *Current:* backend events arrive as one Tauri event `backend-event` (or the
  bridge's server-sent `backend-event`) and are dispatched by session in
  `useWorkspace`; `backend-exited` reports a crashed backend.
- *Current:* a `changed` event reloads state, results, overlays and the shown
  sheet, and drops the stored scenes of the other sheets, which load again when
  shown. Before the end of an analysis or rules check the backend sends
  `changed`, so `job_finished` only waits for this reload and then shows the
  notice.
- *Current (M10):* commands send `if_revision` from the cache and adopt the
  revision of the result. `STALE_REVISION` reloads the document and asks the
  user to retry; a rejected field value keeps the typed text with the
  backend's message.
- DTO types are generated from backend JSON Schemas (proposed tool:
  `json-schema-to-typescript`, MIT) to avoid hand-maintained duplicates.

## 5. Documents and sessions

Current (M9, ADR 0021):

- Each open project is a backend session shown in the document rail
  (GEstimator's `DocumentRail` pattern). The active document's workspace is
  mounted; others keep their backend state and remembered view state
  (active sheet, selection).
- *Open* uses the active document when it is untouched, otherwise a new
  session; a file already open is activated. Closing a document and closing
  the window pass through one unsaved-work guard (Save, Discard, Cancel).
- OS file-open requests (command line, second instance) and dropped files
  are queued by the shell and opened through the same path.
- MCP acts on the active session; MCP changes arrive as `changed` events with
  `source: "mcp"` and are highlighted (see [MCP](mcp.md)).

## 6. Workspace composition

```text
┌ Title bar (custom, Tauri decorations off) ─────────────────────────────┐
│ Ribbon: Home | Insert | Analysis | Protection | View | MCP (contextual)│
├──┬───────────────┬──────────────────────────────────────┬──────────────┤
│R │ Left panel     │ Sheet tabs                           │ Inspector    │
│a │ Palette /      │ Schematic canvas                     │ Properties | │
│i │ Navigator /    │ (overlays: results, selection,       │ Results |    │
│l │ Database       │  diagnostics markers)                │ Messages     │
│  ├───────────────┴──────────────────────────────────────┴──────────────┤
│  │ Bottom panel (collapsible): Messages, Analysis log, Rules check       │
├──┴──────────────────────────────────────────────────────────────────────┤
│ Status bar: selection, coordinates, zoom, revision/dirty, job, MCP      │
└─────────────────────────────────────────────────────────────────────────┘
```

Panels are collapsible and resizable (Quasar `QSplitter`/drawers or the
EngineeringUI workspace layout); sizes are view state.

## 7. Native integration

- File dialogs return paths; Python opens, saves and exports files.
- Clipboard: copy/paste uses a versioned JSON payload produced and validated by
  Python (no pickle). The frontend only transports the text: Tauri
  clipboard-manager plugin (text only) in the desktop app,
  `navigator.clipboard` in a browser (M10).
- Printing: export a PDF via Python and hand it to the OS viewer (approved
  2026-11-26; feature F02 `Changed`).
- Fonts: system fonts for the interface; the schematic font is bundled and
  loaded as a web font for SVG rendering and as a file for Cairo PDF output.

## 8. Testing

- Vitest for composables and components (`modern/src/**/*.spec.ts`).
- Playwright for workflows in a browser against the **real Python backend**
  through a test bridge that replaces only the Tauri transport (GEstimator
  `workspaceHarness.ts` pattern). *Current (M9):* the Vite backend bridge;
  `modern/e2e/workflows.spec.ts`, `npm run e2e`.
- Native Tauri behaviour (file association, single instance, sidecar
  lifecycle) is checked separately on packaged builds. See the
  [testing guide](../testing.md).

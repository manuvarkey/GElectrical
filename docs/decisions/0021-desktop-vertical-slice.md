# 0021. Desktop vertical slice: documents, scenes, browser bridge, native integration

- Status: Accepted (owner, 2026-12-08; implemented in M9, 2026-11-29; Linux
  verified, Windows pending)
- Date: 2026-11-29
- Related: [frontend](../architecture/frontend.md),
  [backend protocol](../architecture/backend-protocol.md),
  [packaging](../architecture/packaging.md), [ADR 0003](0003-backend-transport.md),
  [ADR 0005](0005-schematic-library.md), [ADR 0019](0019-service-layer-implementation.md),
  [ADR 0020](0020-sidecar-shell-and-lifecycle.md)

## Context

Milestone M9 connects the Vue shell (M6) to the Python backend (M4) through
the Tauri sidecar (M5): open a project, view its sheets, inspect elements,
run the analysis, see results and export. Several choices were left open:
how the window gets drawable sheets, how open projects map to backend
sessions, where recent projects are stored, how browser tests reach the real
backend, and how the shell receives files from the operating system.

## Decision

1. **Scenes from Python.** A new query `drawing.scene(sheet, results?)`
   returns the M7 scene format (`gelectrical/symbols/scene.py`) with element
   ids equal to uids. With `results`, `overlay` holds the node display
   elements of the analysed copy (ids are node keys) when results are current,
   otherwise `null`. Node markers never enter the live document (E09 Changed).
   The frontend only draws scenes; it formats result values for display
   (rounding to the field's `decimal`, the summary text of time-series
   results) and nothing else.
2. **One session per open project.** Each document in the rail is a backend
   session. The shell adopts the sessions that exist at start-up; *Open*
   uses the active document when it is untouched (no file, no changes, no
   history), otherwise a new session; a file already open is activated. The
   unsaved-work guard (Save, Discard, Cancel) runs on closing a document and
   on closing the window; closing the last document opens a new one.
   Caches (state, scenes, results) are reloaded on `changed` events.
   `job_finished` can arrive before the reply of the request that started
   the job (events and replies travel separately), so early events are kept
   and matched when the job registers.
3. **Recent projects in the backend.** `project.open` and `project.save_as`
   add the file to `recent.json` in the user data directory (10 entries;
   `recent.list`, `recent.remove`). The legacy app used the GTK recent
   manager; a new field in `settings.ini` would change the program settings
   field set, so the list has its own file.
4. **Browser bridge for development and tests.** A Vite dev-server plugin
   (`modern/vite/backendBridge.ts`) spawns `python -m modern.backend` and
   relays the JSON Lines protocol over HTTP (`POST /__backend/request`) and
   server-sent events (`GET /__backend/events`). It replaces only the Tauri
   transport, so `npm run dev` and the Playwright workflows use the real
   backend (frontend.md §8). Dev server only, bound to 127.0.0.1, same-origin
   JSON requests only; off under `tauri dev`. File dialogs become an in-app
   path prompt in the browser.
5. **Native integration in the shell.** Tauri plugins `dialog` (open, save,
   folder), `opener` (documentation and source URLs only) and
   `single-instance`. `.gepro` arguments of the first instance are queued
   (`pending_open_files`); a second launch focuses the window and emits
   `open-files`; files dropped on the window are opened the same way. Rust
   never reads project files. The window title shows the file name and an
   unsaved mark (A08). The capability allows only these permissions.
6. **The M5 proof-of-concept page stays** for the packaged-app check: it
   moves to `modern/public/sidecar-poc/` (copied into the app build), and
   `GELECTRICAL_POC_AUTORUN=1` redirects the window to it at start-up.
7. **Quasar icons without an icon font.** EngineeringUI exports an
   `iconMapFn` (`bindQuasarIcons`) with SVG paths for the Material names
   that Quasar components use internally (select arrow, tab arrows, clear),
   which otherwise showed as text.
8. **Scope kept out of M9.** Editing (M10), property editing and the
   analysis settings dialog (M11/M12; the run uses the project's simulation
   settings), result graphs (M12) and generated DTO types (hand-written
   subset in `modern/src/services/types.ts` until the DTO set settles).

## Alternatives considered

- *Frontend-side scene building from `drawing.sheet`*: would duplicate symbol
  geometry and label formatting in TypeScript (rule 1).
- *One backend process per document*: more memory and start-up time; the
  runtime already isolates sessions.
- *A Python WebSocket test server*: needs a new dependency and a second
  transport implementation; the Vite plugin reuses the dev server and serves
  the same page.
- *Recent files in `localStorage`*: lost between the browser bridge and the
  desktop app, and not available to the MCP server.

## Consequences

The browser bridge executes the backend with the developer's permissions on
any path typed into the prompt; it must never be enabled outside the dev
server. Playwright covers the shell logic and backend together, but native
dialogs, file associations, the single-instance hand-over and the window
close guard need checks on packaged builds. The DTO types can drift from the
schemas until they are generated.

## Verification

- `tests/services/test_services.py`: scene ids and codes equal `drawing.sheet`,
  overlay only with current results, no node elements in the live document,
  recent list order, persistence and corrupt-file fallback.
- `modern/e2e/workflows.spec.ts` (Playwright, real backend): open → analyse
  (baseline `pf_bal` settings) → compare every numeric result field shown in
  the inspector with `tests/baseline/<project>/pf_bal/results.json` (186
  values on the three sample projects) → export drawing PDF, report and
  network JSON → save as → save; node results, message selection, the
  unsaved guard, undo/redo, open errors, help and about.
- `modern/src/App.spec.ts` (Vitest, scripted transport): session adoption,
  selection, open into the untouched document, unsaved guard.
- Packaged Linux build: see the M9 entry of the
  [validation log](../migration/validation.md).

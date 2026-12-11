# AGENTS.md

Guidance for AI coding agents working on GElectrical: an LV/MV electrical
network analysis desktop application with pandapower as the solver backend.

**Current implementation:** Tauri 2 + Vue 3/TypeScript + Quasar desktop
application (`modern/`) on the headless Python engine (`gelectrical/`) and
backend (`modern/backend/`), with an MCP server and the EngineeringUI
library. The legacy GTK3/PyGObject application was retired in M15
(2026-12-04, [ADR 0030](docs/decisions/0030-gtk-retirement.md)); it is kept on
the `archive/gtk` branch.
**Migration history:** Phase 1 (planning) was reviewed by the owner on
2026-11-26 (decisions in
[risks and decisions](docs/migration/risks-and-decisions.md#2-owner-decisions)).
Milestones so far: the M1 regression baseline, the M1b environment, the M2
headless engine (`gelectrical/` importable without GTK), M3 safe expressions
(`core/expressions.py`; no `eval`, pickle or Mako), the M4 application services and JSON Lines backend
(`modern/backend/`, `python -m modern.backend`), the M6 frontend foundation
(`modern/` shell, `packages/engineering-ui/`) and the M5 sidecar packaging proof of concept
(`modern/sidecar/`, `modern/bundle_backend.py`, `modern/src-tauri/` shell
with a static PoC page; verified on Linux, Windows pending) and the M7
schematic editor proof of concept (`gelectrical/symbols/scene.py` vector
scenes, generated `gelectrical/symbols/svg/`, custom SVG editor on
`modern/schematic-poc.html`; ADR 0005 accepted custom SVG on 2026-11-29 and
the maxGraph prototype was removed) and the M8 charts proof of concept
(`gelectrical/model/coordination.py`, `tools/charts/export.py` fixtures,
ECharts components in `packages/engineering-ui/src/charts/`; ADR 0006
accepted ECharts on 2026-11-29) and the M9 desktop vertical slice (the Vue
shell on the real backend in the Tauri window or, through the Vite dev
bridge, in a browser: documents, open/save, read-only sheets and inspector,
analysis, exports; Playwright workflows in `modern/e2e/`; ADR 0021) and the
M10 schematic editor (palette, insert with R/C and insert-time fields, wires,
selection, move, delete, clipboard, assemblies, sheets, references, field
editing through `drawing.set_fields`; `drawing.floating_scene` preview;
ADR 0022) and the M11 property and data editors (schema-driven inspector
with graph/data/path fields and multiple selection, database dialog,
project and program settings, load profile editor, protection coordination
view and settings spreadsheet, curve files; `useProperties.ts`; ADR 0023)
and the M12 analysis and outputs (analysis settings dialog, export folder,
result graphs, message selection in the warning colour, clear results,
print through the system PDF viewer, report and drawing parity tests;
ADR 0024) and the M13 MCP server (`modern/backend/mcp/`: official SDK,
stateless local HTTP inside the backend, eighteen tools on the owner
thread, skills in `modern/backend/data/skills/`, Assistant ribbon tab, MCP
settings and AI changes panel; ADR 0025); M14 distribution is partly done
and deferred until the application has stabilised (owner, 2026-12-01;
`.github/workflows/release.yml`, `packaging/linux/`, `packaging/flathub/`,
root `snapcraft.yaml`, `modern/bundle_appimage.py`; ADR 0027); M15 retired
the GTK application (2026-12-04; headless regression baseline, legacy UI,
tests and packaging removed; ADR 0030). The packaged-app checks (A02, A03,
A06, A07) and the M14 rows stay open after M15; the user manual rewrite is
a separate pass.
Do not start a migration milestone unless the user asks for it.

## Read first

1. [ARCHITECTURE.md](ARCHITECTURE.md): current layers and structure (legacy GTK section kept as history).
2. [docs/README.md](docs/README.md): documentation index and task map.
3. [docs/development-guidelines.md](docs/development-guidelines.md) and
   [docs/testing.md](docs/testing.md).

| Task | Also read |
| --- | --- |
| Engine: elements, calculations, connectivity, pandapower | [backend](docs/architecture/backend.md), [regression baseline](docs/migration/regression-baseline.md), [audit](docs/migration/existing-application-audit.md) |
| `.gepro` load/save, stored data | [project format](docs/architecture/project-format.md) |
| Services, commands, undo, protocol | [backend protocol and services](docs/architecture/backend-protocol.md), [backend](docs/architecture/backend.md), [ADR 0019](docs/decisions/0019-service-layer-implementation.md) |
| Vue app | [frontend](docs/architecture/frontend.md), [UI guidelines](docs/ui-guidelines.md) |
| Reusable components | [EngineeringUI](docs/architecture/engineering-ui.md), [packages/engineering-ui/AGENTS.md](packages/engineering-ui/AGENTS.md) |
| Schematic editor, symbols | [schematic editor](docs/architecture/schematic-editor.md), [ADR 0005](docs/decisions/0005-schematic-library.md) |
| Charts, protection, load profiles | [graphing](docs/architecture/graphing.md) |
| MCP tools, skills, listener | [MCP](docs/architecture/mcp.md), [ADR 0025](docs/decisions/0025-mcp-server-implementation.md) |
| Packaging, release | [packaging](docs/architecture/packaging.md) |
| Migration milestone work | [implementation plan](docs/migration/implementation-plan.md), [feature inventory](docs/migration/feature-inventory.md), [risks](docs/migration/risks-and-decisions.md) |

## Mandatory rules

1. **Python owns engineering state.** Calculations, validation, connectivity,
   persistence and undo live in Python. Vue renders and collects input; Rust
   owns process lifecycle and transport. Never duplicate engineering logic in
   TypeScript, Rust or MCP tool descriptions.
2. **One writer.** Desktop and MCP use the same service commands on one owner
   thread. No second writable project copy, no MCP-only write path.
3. **Do not change engineering results while refactoring.** Compare before and
   after with the [regression baseline](docs/migration/regression-baseline.md). Intended changes need an ADR, before/after values and owner
   approval. Never widen tolerances or regenerate baselines to make a change pass.
4. **Correct analysis comes first.** This is an engineering application:
   correct, validated results matter more than passing checks, keeping old
   numbers or convenience. Never compromise the analysis method to make a
   failing check, test or rule pass: no non-physical modelling, made-up
   values, placeholder defaults or narrowed rule scope to avoid a
   failure. When a correct model changes results or fails checks, report
   it with the values; where a correct model is not possible yet, say so
   and record the gap (backlog) instead of hiding it.
5. **Keep old `.gepro` files loadable.** Element codes and field codes are
   permanent. Follow the [compatibility policy](docs/architecture/project-format.md#4-compatibility-policy-proposed).
6. **Headless engine.** New engine code must not import GTK, Tauri, MCP,
   transport or `modern` code (headless Cairo is allowed).
7. **No code execution from data.** Do not add `eval`, `exec` or `pickle` on
   project, database, clipboard or request data; evaluate expressions with
   `gelectrical/core/expressions.py` ([ADR 0011](docs/decisions/0011-safe-expressions.md)).
   `tests/engine/test_security.py` fails on any such call.
8. **EngineeringUI boundary.** `packages/engineering-ui/`
   (`@kavilgroup/engineering-ui`) is **MIT** licensed and never imports
   application code or backend method names. Only MIT-compatible code enters
   it; the rest of the repository is GPL-3.0-or-later.
9. **Mutations are undoable.** Engine models: `@undoable` generators and
   `with group(self, "...")`. Services: one transaction, one undo entry,
   one revision, one change event per command.
10. **Document decisions.** Significant architectural or behavioural decisions
    get an ADR in [docs/decisions/](docs/decisions/README.md). Mark documentation
    as *current* or *proposed*.
11. **Report honestly.** State which checks ran, their results and which were
    not run; record migration evidence in the
    [validation log](docs/migration/validation.md).

## Environment

The Python dev environment is managed by [pixi](https://pixi.sh) from
conda-forge (`pixi.toml` + committed `pixi.lock`). conda-forge ships prebuilt
Cairo, Pango (for WeasyPrint) and the scientific stack for Windows, Linux and
macOS.

```bash
pixi install          # creates .pixi/envs/default (git-ignored)
pixi run headless x.gepro   # headless open, analyse, export (no display)
pixi run backend      # headless backend: JSON Lines on stdin/stdout (M4)
pixi run -e test test # all Python tests: regression baseline, engine, services (no display)
pixi run -e test test-baseline  # regression baseline only (headless capture)
pixi run -e test test-services  # service, undo-label, baseline-through-services, protocol, MCP tests
pixi run -e bundle bundle-backend   # frozen backend sidecar -> modern/src-tauri/resources/ (M5)
pixi run sidecar-smoke [--backend <frozen exe>]   # protocol smoke test + timings (M5)
python3 modern/bundle_appimage.py   # Linux AppImage with the sidecar (after bundle-backend; M14)
pixi run python ...   # any ad-hoc script inside the env
```

- Always run Python through `pixi run`. The system Python lacks the pinned packages.
- Do **not** use pip or MSYS2 for dependencies. pandapower pins `pandas~=2.3` and
  `numpy<2.5`, and MSYS2 ships newer versions. Several transitive deps
  (cachebox, brotli, zopfli) don't build under MinGW. Add dependencies with
  `pixi add <pkg>` and commit both `pixi.toml` and `pixi.lock`.
- Exception: a **pure-Python** package missing or outdated on conda-forge may be
  added with `pixi add --pypi <pkg>` (locked in `pixi.lock`). Current use:
  pandapower 3.5.6 and WeasyPrint 70.0 (the version of the Windows
  executable) ([ADR 0015](docs/decisions/0015-python-and-pandapower-versions.md),
  [ADR 0016](docs/decisions/0016-weasyprint-windows-executable.md)).
  Compiled packages always come from conda-forge.
- The environment is Python 3.14 with pandapower 3.5.6 and WeasyPrint 70.0
  (milestone M1b). When a PyPI package's dependency is solved by conda-forge,
  mirror the package's version bounds in `[dependencies]` (see `pixi.toml`).
- The sidecar (`pixi run -e bundle bundle-backend`) freezes exactly the
  default environment; there are no separate pip requirement files.
- Node.js (24 LTS, `.nvmrc`) with npm workspaces `modern` and `packages/*`
  (M6). Run `npm ci` at the repository root; dependencies are pinned to exact
  versions (`.npmrc`), so add them with `npm install -w <workspace> <pkg>@<version>`
  and commit `package-lock.json`. Story tests need the Playwright browser once:
  `npx playwright install chromium-headless-shell`.

```bash
npm run dev              # modern/ shell in the browser on the real backend (dev bridge), http://127.0.0.1:1420
npm run storybook        # EngineeringUI Storybook, http://localhost:6006
npm run check            # format, boundary, licences, type check, Vitest, builds
npm run e2e              # Playwright workflows against the real backend (pixi on PATH)
```

- Rust (stable toolchain, `Cargo.lock` committed) builds the Tauri shell in
  `modern/src-tauri/` (M5). Linux needs the WebKitGTK 4.1 development
  packages. `npm run tauri:dev` runs the Vue app (Vite dev server, bridge
  off) in the shell against the pixi backend (`pixi` on `PATH`);
  `npm run tauri:build` (`tauri:build:windows` on Windows) builds the app and
  bundles it after `bundle-backend`. `GELECTRICAL_BACKEND=<exe>` overrides
  the backend; `GELECTRICAL_POC_AUTORUN=1` switches the window to the M5 PoC
  page, runs its steps unattended and exits
  ([ADR 0020](docs/decisions/0020-sidecar-shell-and-lifecycle.md),
  [ADR 0021](docs/decisions/0021-desktop-vertical-slice.md)).

## Verifying changes (current)

1. `pixi run -e test test`: regression baseline (M1/M2) plus engine and
   service tests; no display needed. The baseline captures every project in
   `sample_files/` and `tests/projects/` with the headless engine and
   compares with `tests/baseline/` using the documented tolerances. Any
   engine change must keep it green; intended result changes follow
   [regression baseline §6](docs/migration/regression-baseline.md#6-intentional-changes).
   Never regenerate `tests/baseline/` to make a change pass.
2. `pixi run headless path/to/file.gepro`: open, analyse and export one
   project end to end (JSON, report HTML/PDF, drawing PDF).
3. For UI changes, run the app (`npm run dev` or `npm run tauri:dev`) and
   exercise the change by hand.
4. If you change calculations, compare results before and after on
   `sample_files/` and `tests/projects/` and say what moved.
5. Frontend changes (`modern/`, `packages/engineering-ui/`): `npm run check`
   (Prettier, dependency boundary, licences, `vue-tsc`, Vitest unit and
   Storybook story tests with axe in light and dark, library and app builds),
   `npm run build-storybook` and, for the app, `npm run e2e` (Playwright
   workflows on the real backend). For visual changes run `npm run dev` or
   `npm run storybook` and check keyboard operation and both themes.
6. Backend changes (`modern/backend/`): `pixi run -e test test-services`.
   Commands go through `Session.execute` (one entry, one revision, one event);
   new or changed methods need `python -m modern.backend --write-docs` and,
   for DTO changes, `--write-schemas modern/backend/schemas` (tests check both).
   A legacy user action must keep its legacy undo label (table in
   `tests/services/test_undo_labels.py`).
   MCP tools (`modern/backend/mcp/tools.py`) only translate arguments and
   call service methods; a changed tool needs a reviewed update of
   `tests/services/mcp_tools.json` within the schema budget.
7. Sidecar and shell changes (`modern/sidecar/`, `modern/src-tauri/`,
   `modern/bundle_backend.py`, `gelectrical/reports/pdf.py`): `cargo check`
   in `modern/src-tauri/`, `pixi run -e bundle bundle-backend`, then
   `python tools/sidecar_smoke.py --backend modern/src-tauri/resources/backend/gelectrical-backend`;
   the `sidecar` workflow builds, installs and measures on Linux and Windows.
   New engine data directories go into the sidecar spec as well.
8. Documentation-only changes: check links and `git diff --check`; build Sphinx
   only if user-manual pages changed.

Test layers (current: pytest baseline, engine, service and MCP tests, Vitest,
Storybook story tests, Playwright workflows) are in
[docs/testing.md](docs/testing.md).

## Current layout

```
gelectrical/__init__.py      version only (no GTK import)
gelectrical/core/            constants, style (run-time colours/fonts), fields, paths, ids,
                             undoable/group, geometry (replaces cairo.Region), interpolation,
                             expressions (safe evaluator, ADR 0011), database (library refs)
gelectrical/elementmodel/    one module per element family; ElementModel base in element.py;
                             each class has a unique `code`; registry.py is the code -> class map
gelectrical/symbols/         symbol geometry/extents, labels (safe ${...} templates), text backends, Cairo rendering,
                             scene.py (vector scenes for SVG views, M7), svg/ (generated symbol files)
gelectrical/model/           project (headless, event notifications), drawing, networkmodel,
                             pandapower, protection, coordination (M8 data set), rulescheck,
                             graph, clipboard (JSON payload)
gelectrical/analysis/        pipeline.py: diagnostics -> power flow -> short circuit -> results; rules check
gelectrical/persistence/     gepro.py: .gepro read/write
gelectrical/reports/         report HTML/PDF (pdf.py: WeasyPrint package or executable), drawing PDF,
                             JSON exports, tables, graphs (plain SVG), spreadsheet
gelectrical/undo.py          vendored undo library (undo.Stack)
gelectrical/database/        CSV/JSON equipment libraries
gelectrical/templates/       Jinja2 HTML/CSS report templates (WeasyPrint)
gelectrical/fonts/           bundled osifont and Iosevka (registered by core/fonts.py; ADR 0026)
gelectrical/icons/           SVG element icons
source/                      .ods sources for the database CSVs + artwork
docs/                        user manual (Sphinx/MyST) + developer docs (see docs/README.md)
modern/                      Vue 3 + Quasar app shell: services/ (backend client, transports, native),
                             composables/ (workspace, shell, editor), components/ (schematic editor,
                             palette, sheets, inspector, messages, dialogs); vite/backendBridge.ts
                             (dev bridge); e2e/ (Playwright)
modern/src/schematic/        scene types, editor tools (tools.ts, M10); M7 PoC: stub command
                             recorder, svg/ editor, fixtures/ (generated), poc/ page entry
modern/sidecar/              PyInstaller entry and spec of the backend sidecar (M5)
modern/bundle_backend.py     builds the sidecar into modern/src-tauri/resources/ (M5)
modern/src-tauri/            Tauri 2 shell (M5, M9): sidecar launch/lifecycle, JSON Lines routing,
                             dialog/opener/single-instance plugins, file-open queue, bundle configs
modern/public/sidecar-poc/   M5 PoC page (GELECTRICAL_POC_AUTORUN=1 packaged-app check)
modern/backend/              headless backend (M4): runtime (owner thread, sessions, jobs),
                             session (snapshot transactions, history), document (uids,
                             snapshots), services/ (project, catalog, drawing, library,
                             loadprofiles, protection, analysis, export, history, settings),
                             protocol + __main__ (JSON Lines), schemas/ (generated JSON Schemas),
                             mcp/ (MCP listener, tools, skills, config; M13), data/skills/ (bundled skills)
packages/engineering-ui/     EngineeringUI (@kavilgroup/engineering-ui, MIT): theme, icons,
                             shell components, inspector, drawing utilities, charts (ECharts);
                             Storybook and Vitest tests
packaging/linux/             desktop file, .deb desktop template, MIME XML, AppStream metainfo, icon (M14)
packaging/flathub/           Flathub manifest (shell from source + sidecar archive), source lists, local build
snapcraft.yaml               Snap of the Tauri app (repackages the release .deb, M14)
sample_files/                sample .gepro projects (regression baseline, e2e workflows)
tools/                       headless_run.py, measure_services.py, sidecar_smoke.py,
                             schematic_poc_bench.mjs, schematic/export.py (symbols, fixtures),
                             charts/export.py (M8 chart fixtures), charts_poc_bench.mjs,
                             pixi activation scripts, npm checks
tools/baseline/              regression baseline capture (headless engine)/compare,
                             coverage project generator
tests/                       test_baseline.py (headless), engine/ (unit tests, no GTK),
                             services/ (M4 services and protocol), baseline/ (canonical
                             JSON), projects/ (.gepro), schematic/ (M7 PoC and M10 editor
                             scenarios, replayed against the legacy engine)
```

The top-level structure is in [ARCHITECTURE.md](ARCHITECTURE.md#current-repository-structure).

## Conventions (current code)

- Match the surrounding style: 4-space indents, `log = logging.getLogger(__name__)`
  per module, and log messages formatted as `'Class - method - message'`.
- Element field definitions live in each element class (`self.fields`), with
  results in `res_fields`. A new element type needs: a class with a unique `code`,
  registration in `elementmodel/registry.py` (grep an existing `code` such as
  `element_load` for other touch points), an icon, and pandapower mapping in
  `model/pandapower.py`. Symbol data stays in the class (`schem_model`,
  `text_model`, `update_symbol()`, `symbol_active()`); drawing is in `symbols/`.
- Engine modules import `gelectrical.core.*`, never `gi`; `tests/engine`
  blocks `gi`.
- `.gepro` files are zips with `document.json` plus per-drawing JSON, versioned
  by `core.constants.PROJECT_FILE_VER`; read/write through `persistence/gepro.py`.
- New engine data directories (database, templates, icons, fonts) must also
  be added to the sidecar spec `modern/sidecar/gelectrical-backend.spec`.
- Open text files with `encoding='utf-8'`. Windows users don't run with UTF-8 mode.
- Use pandapower 3.x APIs. Check `model/pandapower.py` for current usage
  before adding calls.
- Code adapted from GEstimator keeps its header plus an
  `Adapted from GEstimator <path> at <commit>` line.

## User-facing text

Rule messages, tooltips, captions, error messages and dialogs are read by
engineers who have not read the code or the clause of the standard. Each
one must be easy to understand and still technically correct.

- Say in plain words what the value is, or what was checked or is wrong,
  and where. Use short sentences and everyday words; name the standard
  quantity, not internal field names.
- A rule message must read correctly in the list it appears in (passed,
  warning, failed). A rule that only lists elements states the problem
  ("No earth fault current here: ..."), not the condition that should hold.
- Result captions use the standard symbol (Uf, U1, UE, IE); the tooltip says
  what the value is, where, and for which fault. Two values never share one
  tooltip. Follow the tooltip length rules of the existing tooltips (one
  short sentence, options on their own lines).
- No development terms (ADR, backlog or rule-table codes other than the
  rule number, milestones) and no abbreviations beyond common ones (LV, HV,
  RCD, L-G).
- Show a result wherever it applies, 0 included. Leave it out only where it
  does not apply.

## Code comments

This project comments more than the general default minimal style: the
goal is for someone reading a module for the first time to follow what's
happening without having to reverse-engineer it from the code alone.

- Write comments in plain, simple English — avoid dense, jargon-heavy
  prose. Explain it the way you'd say it out loud to a colleague, not the
  way you'd write a spec.
- Keep comments concise: 1-2 lines is normally enough for a given point.
- Beyond function/class docstrings, add short inline comments marking the
  logical steps of a non-trivial multi-step function (e.g. "Step 1: ...",
  "Step 2: ...") so its process flow can be followed without tracing the
  code line by line.
- Still explain the *why* behind non-obvious decisions (hidden constraints,
  invariants, workarounds) — simplify the wording, don't drop the
  substance.
- This is a repo-wide style. When substantially editing a module, bring its
  comments in line with this style rather than leaving old dense/cryptic
  ones sitting next to new ones.

## Git

- Default branch is `master`. Work on a feature branch and keep commits focused.
- Commit, push or open pull requests only when the user asks.
- Don't commit `.pixi/`, `node_modules/`, build outputs, generated reports or
  exported PDFs.

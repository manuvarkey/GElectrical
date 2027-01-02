# GElectrical architecture overview

This page is the top-level map. The **current implementation** is the
Tauri 2 + Vue 3 desktop application over the headless Python engine and
backend (the *current architecture* below, built in M2–M13). The legacy GTK3 application was
retired in M15 ([ADR 0030](docs/decisions/0030-gtk-retirement.md); branch
`archive/gtk`); its section is kept as history. Detailed contracts live in
[docs/architecture/](docs/architecture/); the migration plan lives in
[docs/migration/](docs/migration/README.md). Start at the
[documentation index](docs/README.md).

Status: Phase 1 (planning) complete and reviewed by the owner on 2026-11-26
([decisions](docs/migration/risks-and-decisions.md#2-owner-decisions)). Implemented
so far: regression baseline (M1, M1b), headless engine (M2: `gelectrical/` imports
without GTK), safe expressions (M3), application services and the JSON Lines
backend (M4: `modern/backend/`, see
[backend protocol and services](docs/architecture/backend-protocol.md)), the
frontend, sidecar, editors, analysis and MCP server (M5–M13) and the GTK
retirement (M15).

## Legacy implementation (GTK3, retired in M15; historical)

```mermaid
flowchart LR
    GTK[GTK MainWindow and views] <--> PM[ProjectModel]
    PM --> DM[DrawingModel per sheet]
    DM --> EL[Element classes: fields, Cairo rendering, power models]
    PM --> NM[NetworkModel: coordinate connectivity, NetworkX]
    NM --> PP[PandaPowerModel: PF, time series, SC, diagnostics]
    PM --> RC[Rules check]
    PM --> RP[Reports: Jinja2/WeasyPrint, Cairo PDF, SVG graphs]
    GTK -. program_state dict .- PM
```

Before M2 the engine and GUI were interleaved (every module imported GTK
through `gelectrical/__init__.py` and `misc.py`, element geometry came from
Cairo rendering, `ProjectModel` owned GTK views; see the
[existing application audit](docs/migration/existing-application-audit.md)).
From M2: the engine (`core`, `elementmodel`, `symbols`, `model`,
`analysis`, `persistence`, `reports`) imports no GTK; `ProjectModel` has no
views. Until M15 the GTK UI (`gelectrical/gtk/`)
subclassed it as `GtkProjectModel`, opened the dialogs and kept PangoCairo
text rendering; since M15 the engine has only the Cairo text backend.

## Current architecture

```mermaid
flowchart LR
    subgraph Desktop[Tauri 2 desktop shell]
        Vue[Vue 3 + TypeScript app<br/>modern/src] --> EUI[EngineeringUI<br/>packages/engineering-ui]
        Vue --> Bridge[Rust bridge<br/>multiplexed JSON Lines]
    end
    Bridge --> RT[Python runtime<br/>sessions, owner thread, jobs]
    MCP[MCP server<br/>official Python SDK, local HTTP] --> RT
    RT --> SVC[Application services<br/>commands, transactions, undo, revisions, events]
    SVC --> ENG[Engineering engine<br/>gelectrical package, headless]
    ENG --> PPW[pandapower / NumPy / SciPy / NetworkX / Shapely]
    SVC --> IO[Persistence: .gepro]
    SVC --> OUT[Reports and exports<br/>Jinja2, WeasyPrint, Cairo, SVG graphs]
```

| Layer | Location | Owns | Must not |
| --- | --- | --- | --- |
| Engineering engine | `gelectrical/` (headless) | Element definitions, field semantics, calculations, connectivity, pandapower models, protection curves, rules | Import GTK, Tauri, Vue, MCP or transport code |
| Persistence | `gelectrical/persistence/` | `.gepro` read/write, migrations, atomic save | Depend on services or UI |
| Reports/exports | `gelectrical/reports/` | HTML/PDF report, drawing PDF, JSON | Depend on GTK |
| Application services | `modern/backend/services/` | Sessions, validated commands, transactions, undo/redo, revisions, change events, analysis jobs | Duplicate engine logic |
| Desktop transport | `modern/backend/` + `modern/src-tauri/` | JSON Lines protocol, process lifecycle | Make domain decisions |
| MCP adapter | `modern/backend/mcp/` | Tool schemas, permissions, resources/skills | Write project state except through services |
| Frontend | `modern/src/` | Presentation, interaction, temporary edit state, visual feedback | Calculate or validate engineering values |
| EngineeringUI (MIT) | `packages/engineering-ui/` (`@kavilgroup/engineering-ui`) | Reusable themed components, charts, data grid, drawing viewport | Import GElectrical/GEstimator code or backend method names |

Key rules:

1. **Python is authoritative** for project state, validation and calculations.
2. **One writer:** desktop and MCP call the same services on one owner thread
   per process; there is no second writable project copy.
3. **Every mutation is a command** that validates, applies, records one undo
   entry, increments the revision and emits a change event.
4. **Engine is headless:** importable and testable without GTK, a display,
   Tauri or a frontend (headless Cairo is allowed). Its packages use each
   other in one direction ([backend](docs/architecture/backend.md)).
5. **Compatibility:** existing `.gepro` files, element codes, field semantics
   and engineering results are preserved; deviations need an ADR and evidence.

## Current repository structure

```text
GElectrical/
├── AGENTS.md, ARCHITECTURE.md
├── gelectrical/                 # headless engine (Python package; name kept)
│   ├── core/                    # fields, units, ids, safe expressions, constants, trip curves
│   ├── elementmodel/            # element classes (domain only) + registry
│   ├── symbols/                 # declarative symbol definitions and geometry
│   ├── model/                   # project, drawing, network, powerengine (pandapower), zonesolver, studies, results, protection, rules
│   ├── persistence/             # .gepro format and everything about old files
│   ├── reports/                 # report, drawing PDF, graphs
│   ├── analysis/                # analysis pipeline and rules check
│   ├── design/                  # design modules: registry, earthing/
│   └── database/, templates/, fonts/, icons/
├── modern/
│   ├── backend/                 # runtime, services, JSON Lines, mcp/
│   ├── src/                     # Vue application (components, composables, services)
│   ├── src-tauri/               # Rust shell and sidecar lifecycle
│   ├── sidecar/                 # PyInstaller spec of the backend sidecar
│   └── e2e/                     # Playwright tests against the real backend
├── packages/engineering-ui/     # reusable UI library (npm workspace)
├── tests/                       # pytest: engine, services, MCP, regression baseline
├── tools/                       # headless run, baseline capture, checks
├── packaging/                   # Linux desktop files, Flathub manifest
├── sample_files/
├── docs/                        # user manual (Sphinx) + developer docs
├── package.json, package-lock.json   # npm workspaces root
└── pixi.toml, pixi.lock         # Python environment
```

The structure was introduced milestone by milestone (M2–M15); see the
[implementation plan](docs/migration/implementation-plan.md). The legacy GTK
UI (`gelectrical/gtk/` from M2) was removed in M15 and is kept on the
`archive/gtk` branch. The main modules with one line each are in the
[overview of the code](docs/architecture/code-overview.md).

## Where to read next

| Topic | Document |
| --- | --- |
| Main modules, reading order, terms, diagrams of the main operations | [overview of the code](docs/architecture/code-overview.md) |
| Backend layers, protocol, commands, undo, jobs | [backend](docs/architecture/backend.md) |
| Vue application structure | [frontend](docs/architecture/frontend.md) |
| Reusable UI library | [EngineeringUI](docs/architecture/engineering-ui.md) |
| `.gepro` format and compatibility | [project format](docs/architecture/project-format.md) |
| Schematic editor and symbols | [schematic editor](docs/architecture/schematic-editor.md) |
| Charts and curve editors | [graphing](docs/architecture/graphing.md) |
| Earthing design module | [earthing design](docs/architecture/earthing-design.md) |
| Future design modules | [design services](docs/architecture/design-services.md) |
| MCP server | [MCP](docs/architecture/mcp.md) |
| Packaging and distribution | [packaging](docs/architecture/packaging.md) |
| Decisions | [ADRs](docs/decisions/README.md) |

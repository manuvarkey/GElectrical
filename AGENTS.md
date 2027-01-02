# AGENTS.md

GElectrical is an LV/MV electrical network analysis desktop application. A
Tauri 2 + Vue 3/TypeScript + Quasar app (`modern/`) runs on a headless Python
engine (`gelectrical/`, pandapower as the solver) through a JSON Lines backend
(`modern/backend/`) that also hosts an MCP server. Reusable UI lives in the
MIT-licensed EngineeringUI package (`packages/engineering-ui/`).

The GTK-to-Tauri migration finished with M15 (GTK retired, [ADR 0030](docs/decisions/0030-gtk-retirement.md);
old code on the `archive/gtk` branch). Still open: M14 distribution (deferred
by the owner until the app stabilises) and the packaged-app checks A02, A03,
A06 and A07. Do not start migration milestone work unless the user asks.

## Read first

[ARCHITECTURE.md](ARCHITECTURE.md) for layers and repository structure, and
[docs/README.md](docs/README.md) for the documentation index. Then, by task:

| Task | Read |
| --- | --- |
| Find the way in the code: main modules, terms, diagrams | [overview of the code](docs/architecture/code-overview.md) |
| Engine: elements, calculations, connectivity, pandapower | [backend](docs/architecture/backend.md), [regression baseline](docs/migration/regression-baseline.md) |
| `.gepro` load/save, stored data | [project format](docs/architecture/project-format.md) |
| Services, commands, undo, protocol | [backend protocol and services](docs/architecture/backend-protocol.md), [ADR 0019](docs/decisions/0019-service-layer-implementation.md) |
| Vue app | [frontend](docs/architecture/frontend.md), [UI guidelines](docs/ui-guidelines.md) |
| EngineeringUI | [EngineeringUI](docs/architecture/engineering-ui.md), [packages/engineering-ui/AGENTS.md](packages/engineering-ui/AGENTS.md) |
| Schematic editor, symbols | [schematic editor](docs/architecture/schematic-editor.md) |
| Charts, protection, load profiles | [graphing](docs/architecture/graphing.md) |
| Earthing design module | [earthing design](docs/architecture/earthing-design.md); the library is the package `earthing` ([ADR 0100](docs/decisions/0100-earthing-library-as-a-dependency.md)) |
| MCP tools, skills | [MCP](docs/architecture/mcp.md) |
| Packaging, release | [packaging](docs/architecture/packaging.md) |
| Coding style, tests | [development guidelines](docs/development-guidelines.md), [testing](docs/testing.md) |
| Migration history and decisions | [implementation plan](docs/migration/implementation-plan.md), [risks and decisions](docs/migration/risks-and-decisions.md), [ADRs](docs/decisions/README.md) |

## Mandatory rules

1. **Correct analysis comes first.** This is an engineering tool; a wrong
   result is worse than a failing check. Never change results while
   refactoring, never widen tolerances or regenerate `tests/baseline/` to make
   a change pass, and never use non-physical modelling, made-up values,
   placeholder defaults or narrowed rule scope to avoid a failure. An
   intended result change needs an ADR, before/after values and owner
   approval ([regression baseline §6](docs/migration/regression-baseline.md#6-intentional-changes)).
   Wording only (captions, units, tooltips, messages; no value moves) is
   taken in with `pixi run -e test baseline-accept-wording --reason "..."`
   ([§6.2](docs/migration/regression-baseline.md#62-wording-changes-current)).
   If a correct model is not possible yet, say so and record the gap in the
   backlog.
2. **Python owns engineering state.** Calculations, validation, connectivity,
   persistence and undo live in Python. Vue renders and collects input; Rust
   owns process lifecycle and transport. Never duplicate engineering logic in
   TypeScript, Rust or MCP tool descriptions, because copies drift apart.
3. **One writer.** Desktop and MCP call the same service commands on one owner
   thread, so undo, revisions and change events stay consistent. No second
   writable project copy, no MCP-only write path.
4. **The service command is the unit of undo.** One command is one
   transaction, one undo entry, one revision and one change event
   (`Session.execute`), and it gives the label of the entry. Engine methods
   only change the project; they hold no undo code
   ([ADR 0109](docs/decisions/0109-undo-by-snapshots-only.md)).
5. **Old `.gepro` files must keep loading.** Element codes and field codes are
   permanent; a changed meaning needs a new code plus a migration. Migration and
   backward compatibility code lives only in the loader
   (`gelectrical/persistence/`); elements, solvers, rules, services and UI know
   only the current form, so they stay simple. Follow the
   [compatibility policy](docs/architecture/project-format.md#4-compatibility-policy-current).
6. **Headless engine.** Engine code (`gelectrical/`) must not import GTK,
   Tauri, MCP, transport or `modern` code (headless Cairo is allowed), so it
   stays usable from the backend, CLI and tests.
7. **No code execution from data.** No `eval`, `exec` or `pickle` on project,
   database, clipboard or request data; evaluate expressions with
   `gelectrical/core/expressions.py` ([ADR 0011](docs/decisions/0011-safe-expressions.md)).
   `tests/engine/test_security.py` enforces this.
8. **EngineeringUI boundary.** `packages/engineering-ui/` is MIT licensed and
   published separately: it never imports application code or names backend
   methods, and only MIT-compatible code enters it. The rest of the
   repository is GPL-3.0-or-later.
9. **Document decisions.** Significant architectural or behavioural decisions
   get an ADR in [docs/decisions/](docs/decisions/README.md). Mark
   documentation as *current* or *proposed*. Who changes the structure updates
   the [overview of the code](docs/architecture/code-overview.md) in the same change.
10. **Report honestly.** Say which checks ran, their results and which were
    not run; when you change calculations, say which values moved. Record
    validation evidence in the [validation log](docs/migration/validation.md).
11. **Clean and simple first.** No patches or replacements of upstream code,
    no private functions of libraries, no hacks and no unusual or complex
    constructions, unless the need is critical and no clean way exists; then
    the owner approves it first, and the code says why. Before building a
    correction or feature, estimate its practical effect: a small gain does
    not justify complex code, so record a known limit in the backlog instead.
    Judge complexity by how easily a reader can follow the code, not by its
    length: clear steps in order with plain comments are fine, deep nesting
    and dense expressions are not.
    Prefer a general solution in one place to a special case: find the common
    cause, and answer each question (is it in service, which device is above,
    which value applies) in one place that all code uses. Make a special case
    only where it cannot be avoided, and say why in the code.

## Environment

- Python runs from a [pixi](https://pixi.sh) environment (conda-forge,
  Python 3.14, pandapower 3.5.6). Always run Python through `pixi run`; the
  system Python lacks the pinned packages.
- Add dependencies with `pixi add <pkg>` and commit `pixi.toml` and
  `pixi.lock`. Never use pip or MSYS2. Only pure-Python packages missing on
  conda-forge may use `pixi add --pypi` (now pandapower, WeasyPrint and earthing;
  [ADR 0015](docs/decisions/0015-python-and-pandapower-versions.md),
  [ADR 0016](docs/decisions/0016-weasyprint-windows-executable.md),
  [ADR 0100](docs/decisions/0100-earthing-library-as-a-dependency.md)); mirror
  its dependency bounds in `[dependencies]` when conda-forge solves them.
  One exception, accepted by the owner: `dss-python` (OpenDSS, compiled) in the
  `test` environment only. It checks the zone solver, and is never shipped or
  imported by the engine ([ADR 0086](docs/decisions/0086-multiphase-zone-solver.md)).
- Node.js 24 with npm workspaces; run `npm ci` at the root. Versions are
  exact: `npm install -w <workspace> <pkg>@<version>` and commit
  `package-lock.json`.
- Rust stable builds the Tauri shell in `modern/src-tauri/`.

## Run and verify

| Changed | Run |
| --- | --- |
| Engine (`gelectrical/`) | `pixi run -e test test` (regression baseline + engine + services); `pixi run headless <file.gepro>` for one project end to end |
| Calculations | the above, then compare results on `sample_files/` and `tests/projects/` before and after and report what moved |
| Backend (`modern/backend/`) | `pixi run -e test test-services`; after new or changed methods `pixi run python -m modern.backend --write-docs`, and for DTO changes `--write-schemas modern/backend/schemas` (tests check both) |
| MCP tools | as backend; tools only translate arguments and call services; a changed tool needs a reviewed update of `tests/services/mcp_tools.json` |
| Frontend (`modern/`, `packages/engineering-ui/`) | `npm run check`, `npm run build-storybook`, and for the app `npm run e2e` (needs `pixi` on PATH) |
| UI behaviour or visuals | also `npm run dev` (browser on the real backend, http://127.0.0.1:1420) or `npm run storybook`; check keyboard use and both themes |
| Sidecar, Tauri shell, `gelectrical/reports/pdf.py` | `cargo check` in `modern/src-tauri/`, `pixi run -e bundle bundle-backend`, `pixi run sidecar-smoke --backend modern/src-tauri/resources/backend/gelectrical-backend` |
| Documentation only | check links and `git diff --check`; build Sphinx only if user-manual pages changed |

## Engine conventions

- Each element family is one module in `gelectrical/elementmodel/`. A class
  has a permanent unique `code`, inputs in `self.fields` and results in
  `res_fields`. A new element type needs the class, an entry in
  `elementmodel/registry.py` (grep an existing code such as `element_load`
  for the other touch points), an icon, its data class in `core/equipment.py`
  (returned by `equipment()`) and the mapping to pandapower in
  `model/powerengine/translation.py`. Symbol data stays in the class; drawing code is in
  `gelectrical/symbols/`.
- Use pandapower 3.x APIs; only `model/powerengine/`
  may import it; check there before adding calls.
- `.gepro` files are read and written only through `persistence/gepro.py`.
- New engine data directories (database, templates, icons, fonts) must be
  added to the sidecar spec `modern/sidecar/gelectrical-backend.spec`, or
  the packaged app will not find them.
- Open text files with `encoding='utf-8'` (Windows users do not run in UTF-8
  mode).
- Otherwise match the surrounding style; details are in the
  [development guidelines](docs/development-guidelines.md).

## User-facing text

Rule messages, tooltips, captions, errors and dialogs are read by engineers
who have not read the code or the clause of the standard. Each must be easy
to understand and still technically correct.

- Say in plain words what the value is, or what was checked or is wrong, and
  where. Use short sentences; name the standard quantity, not internal field
  names.
- A rule message must read correctly in the list it appears in (passed,
  warning, failed). A rule that only lists elements states the problem ("No
  earth fault current here: ..."), not the condition that should hold.
- Result captions use the standard symbol (Uf, U1, UE, IE); the tooltip says
  what the value is, where, and for which fault. Two values never share one
  tooltip. Tooltips are one short sentence, options on their own lines.
- No development terms (ADR, backlog, rule-table codes other than the rule
  number, milestones) and no abbreviations beyond common ones (LV, HV, RCD,
  L-G).
- Show a result wherever it applies, 0 included; leave it out only where it
  does not apply.

## Code comments

This project comments more than usual, so a first-time reader can follow a
module without reverse-engineering it.

- Plain, simple English, as you would explain it to a colleague; usually 1-2
  lines per point.
- In non-trivial multi-step functions, mark the steps ("Step 1: ...").
- Explain the *why* behind non-obvious decisions (constraints, invariants,
  workarounds).
- When you substantially rewrite a function, update its comments to this
  style; do not restyle code you did not change.

## Git

- Default branch is `master`; work on a feature branch with focused commits.
- Commit, push or open pull requests only when the user asks.

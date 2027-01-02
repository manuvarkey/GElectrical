# Validation log

Append-only record of checks that were actually run. Each entry states the
date, branch/commit, what was checked, the result and what was **not** checked.
Navigation: [migration index](README.md) · [testing guide](../testing.md).

## 2026-11-26 — Phase 1 planning (branch `docs/modernisation-phase1-plan`)

- Scope: documentation only. No Python, Rust or TypeScript code changed.
- Evidence gathered by static inspection of `master` at `8b630f6`:
  module imports and GUI coupling, element registry, `.gepro` structure of all
  three sample projects (members, element codes, field sizes), use of `eval()`
  and `pickle`, rules list, database formats.
- Reference repositories inspected locally: GEstimator (`b352ad77`) and
  Open Planner Studio (`ceeeaf382`).
- **Not run:** `pixi run smoke` and any runtime import test. pixi and the
  `.pixi` environment were not available in the planning session, and the
  ignored legacy `pvenv/` contains pandapower 2.14, which does not match the
  pinned 3.x environment. Runtime claims in the audit are therefore based on
  code reading; M1 must confirm them.
- Documentation checks: a local script resolved every relative link and
  heading anchor in the new developer documents (no failures; the only
  unresolved links are pre-existing MyST label references in the user manual,
  which Sphinx resolves). `git diff --check` clean. `docs/conf.py` parses.
  **Sphinx build not run** (Sphinx not installed in the session); the new
  `exclude_patterns` entries should be confirmed on the next Read the Docs build.

## 2026-11-26 — Owner review of Phase 1 decisions

- Owner approved Q1–Q9 and Q11–Q14 as recommended; Q10: EngineeringUI MIT;
  Q15: newest Python with Numba and latest pandapower; R6: use the WeasyPrint
  Windows executable. Follow-up answers: pandapower via pixi PyPI dependency,
  upgrade as M1b after the baseline, one WeasyPrint version everywhere, npm
  name `@kavilgroup/engineering-ui`. Recorded in risks-and-decisions §2 and
  ADRs 0009, 0010, 0012–0016.
- Version facts checked on 2026-11-26 from PyPI, anaconda.org and GitHub APIs:
  pandapower 3.5.6 on PyPI (Python 3.10–3.14), 3.2.1 newest on conda-forge;
  numba 0.68.1 / llvmlite 0.50.0 (Python 3.10–3.15, conda-forge builds to 3.15);
  PyInstaller 6.22.3 conda-forge builds to Python 3.14; pygobject, pycairo,
  shapely, pydantic-core conda-forge builds to 3.15; WeasyPrint 70.0 on PyPI
  with `weasyprint-windows-onedir.zip` release asset, 69.0 on conda-forge;
  osifont README states GPL-3.0 with font exception.
- `pixi.lock` currently pins Python 3.12.16, pandapower 3.2.1, numba 0.68.1,
  WeasyPrint 69.0 (read from the lock file).
- Authorship check for MIT relicensing: all commits touching GEstimator
  `modern/src` have the owner as author (AI co-author trailers only).
- **Not run:** environment solve for Python 3.14 (pixi unavailable in session);
  this is M1b work.
- Owner accepted ADRs 0008 and 0011; accepted 0003, 0004 and 0006 in
  direction, with details finalised by M4, M7 and M8 respectively.

## 2026-11-26 — M1 regression baseline (branch `feat/m1-regression-baseline`)

- Environment: pixi `default`/`test` environments (same solve group; `test`
  adds pytest 9.2.0), Python 3.12.16, pandapower 3.2.1, NumPy 2.2.6,
  SciPy 1.13.1, pandas 2.3.3, Shapely 2.2.0, NetworkX 3.7, Numba 0.68.1,
  WeasyPrint 69.0, GTK 3.24.52; Linux x86_64 under `xvfb-run`. The default
  environment's package set is unchanged (lock diff: pytest and its
  dependencies added; pixi 0.85.0 rewrote `__unix=0=0` as `__unix=0`).
- Engine code: unchanged (`git diff -- gelectrical` empty). The harness only
  calls legacy methods; it isolates XDG directories, theme and locale, and
  restores the module-level defaults aliased by D4 before every window.
- Projects: 3 samples, 8 coverage projects and 6 edge projects (17) built by
  `tools/baseline/build_projects.py`. Drawings of the coverage projects were
  reviewed as rendered PNGs (not in the interactive GTK app).
- `xvfb-run -a pixi run -e test test`: **38 passed** (fresh capture, 3 min 42 s).
- Determinism: captures with `PYTHONHASHSEED=0` and `=1` are **byte-identical**
  (`diff -r` empty, including PNG drawings); `compare.py`: 17/17 identical.
- Comparator sensitivity: a `vm_pu` change of 5e-9 passes, 2e-8 fails
  (tolerance 1e-8).
- `pixi run -e test smoke` under `xvfb-run`: 3/3 passed.
- D8 round trip: values change on load for older files —
  `sample.gepro` 97 changed / 144 added / 69 removed fields,
  `kerala_inspectorate_sample.gepro` 4 / 26 / 2, `voltage_test.gepro`
  0 / 45 / 1. Files saved by the current code: 0 changes. Save → load
  reproduces the loaded canonical model exactly for all 17 projects.
- New defects recorded in the audit: D16 (undo of deleting element 0 moves
  it to the end), D17 (pandapower 3.2.1 failures for impedance, xward,
  trafo3w LG SC and 3-phase PF with generator), D18 (report export
  `KeyError` for static generators / missing load profiles). D7 and D8
  confirmed. Audit corrected: `element_async_motor` is not registered
  (32 registry codes); the smoke test window is shown (`show_all()`).
- Feature inventory: not changed (no row status is affected by M1 evidence).
- **Not run:** the GitHub Actions workflow `quality.yml` (no push in this
  session; first hosted run pending), Windows smoke test, macOS, Sphinx
  build (no user-manual pages changed), interactive review of the coverage
  projects in the GTK app. PNG comparison in CI will be skipped if the runner
  resolves different fonts (`osifont` is installed locally).

## 2026-11-26 — M1 first CI run (PR manuvarkey/GElectrical#27)

- Run 45856511403 at `dfe63cf`: Windows smoke **passed**; Linux smoke
  **passed**; Linux regression baseline **failed** in 11 of 17 projects, only
  in `undo.json`. Cause: undo snapshots used a bit-exact SHA-256 of the
  storage model and stored float values without tolerance; protection curve
  points differ by ~1e-14 between the runner and the capture machine. All
  other artefacts matched within the documented tolerances. Drawing PNGs
  were skipped as designed (runner resolves DejaVu fonts, baseline osifont /
  Noto Sans Mono).
- Fix (harness only): tolerance-aware undo snapshot summaries, difference
  paths without values, float-free structure descriptions in `d8.json`,
  line-number-free tracebacks in `status.json`. Re-captured: only
  `undo.json` (17), `status.json` (27) and `sample__sample/d8.json`
  changed; no numerical artefact changed. Local `xvfb-run -a pixi run -e
  test test`: 38 passed.
- Hosted re-run 45859730391 at `7c10cfb`: Linux smoke + regression baseline
  **passed** (5 min 14 s; drawing PNG comparison skipped, fonts differ),
  Windows smoke **passed** (2 min 20 s).

## 2026-11-26 — M1b Python 3.14 and pandapower 3.5.6 (branch `feat/m1b-python-pandapower-upgrade`)

Status: **difference report awaiting owner approval. Baseline not regenerated.**

- Environment change (`pixi.toml`, `pixi.lock`): Python 3.12.16 → 3.14.10,
  pandapower 3.2.1 (conda-forge) → 3.5.6 (PyPI via `[pypi-dependencies]`),
  WeasyPrint 69.0 (conda-forge) → 70.0 (PyPI, the release that ships
  `weasyprint-windows-onedir.zip`), NumPy 2.2.6 → 2.4.6, SciPy 1.13.1 →
  1.18.1. Unchanged: pandas 2.3.3, Numba 0.68.1, Shapely 2.2.0, NetworkX 3.7,
  matplotlib 3.11.2, GTK 3.24.52, PyGObject 3.58.1. Only pandapower and
  WeasyPrint come from PyPI; their dependencies (including Pango and the
  compiled Python packages) come from conda-forge, with pandapower's
  `numpy<2.5`, `pandas~=2.3` and other bounds mirrored in `pixi.toml` so the
  conda solve stays compatible. `pixi lock` solved win-64, linux-64, osx-64
  and osx-arm64 (both environments). Lock SHA-256 starts `a8c1eda3dd45d1c4`.
- Legacy pins (D11): `requirements.txt` regenerated from the dependency
  closure of the new environment (pandapower 3.5.6, WeasyPrint 70.0; pycairo
  and PyGObject stay system-provided as before); `setup.py` pins
  `pandapower==3.5.6`, `weasyprint==70.0` and `python_requires>=3.14,<3.15`.
- Numba: `pandapower.auxiliary._check_if_numba_is_installed()` is `True`,
  `net._options["numba"]` is `True` after `runpp` and `runpp_3ph`, no Numba
  fallback warning, and the JIT dispatchers `makeYbus_numba.gen_Ybus` and
  `create_jacobian_numba.create_J2` hold compiled signatures after a run.

### Compatibility fixes (no change of engineering intent)

| Change | Cause | Evidence |
| --- | --- | --- |
| `elementmodel/transformer.py`: pass `mag0_percent = field × 100` | pandapower 3.4.0 "`mag0_percent` is treated as a percent instead of ratio"; 3.2.1 used the value as the ratio Zm0/Z0. The GElectrical field is the ratio (`Zm0/Z0`, default 10) | Same pandapower net (dumped with 3.2.1) solved with 3.5.6 changed `res_bus_3ph` by up to 7e-5 pu; the only differing matrix entry was the zero-sequence magnetising shunt of the Dyn transformer (`BR_G_ASYM`/`BR_B_ASYM`). After the fix every `res_*_3ph` table and every 3-phase result field equals the baseline within tolerance |
| `elementmodel/generator.py` (`StaticGenerator`) and the diversity balancing sgen in `model/pandapower.py`: pass `type='wye'` | `create_sgen` default `type` changed from `'wye'` to `None`; 3-phase power flow ignores sgens whose type is neither wye nor delta | `cov_static_generation` 3-phase voltages moved by 5.8e-7 pu; equal to baseline after the fix |
| `model/pandapower.py`: `bus.vn_kv.at[i] = …` → `bus.at[i, 'vn_kv'] = …` (4 lines) | Chained assignment. Works on pandas 2.3 but emits `ChainedAssignmentError` (96 warnings in the M1 baseline) and stops working under pandas 3 copy-on-write. Python 3.14 no longer shows the warning | `pp_input.json` bus tables unchanged; warning gone |

### Difference report (final capture vs M1 baseline)

`baseline-capture --out <scratch>` then `compare.py`, with diff limits lifted:
6,760 differences in 17/17 projects. Every difference is in one of the rows
below. Unchanged in all 17 projects: `model.json`, `roundtrip.json`,
`topology.json`, `curves.json`, `d8.json`, `diagnostics.json`, `renumber.json`,
`undo.json`, `drawing_*.png` (compared, fonts match), balanced power flow
(all `pf_bal`, `pfdiv_bal`, `ts_bal` result tables), all `res_*_3ph` tables,
maximum short-circuit values, rules-check results (except the new
`cov_generation` 3-phase runs) and every result field other than those below.

| # | Artefacts | Old → new | Cause |
| --- | --- | --- | --- |
| 1 | Minimum short-circuit values: `ikss_ka_3ph_min`, `ikss_ka_1ph_min`, `zk_ohm_min`, `zk_ohm_1ph_min` (`results.json`, `node_results.json`, 5 lines of `report.txt` per affected project), `sc.json` (`res_bus_sc` of the `min` case: `ikss_ka`, `ip_ka`, `skss_mw`, `rk_ohm`, `xk_ohm`, `rk0_ohm`, `xk0_ohm`) | See table below; −0.1 % to −3.0 % in projects with a transformer | pandapower 3.5.6 applies the IEC 60909-0:2016 transformer correction factor K_T only in the `max` case (§6.3.3); 3.2.1 also applied it in the `min` case. Verified: with the 3.2.1 behaviour patched back into the installed pandapower (temporarily, then restored and checked byte-identical), all of these differences vanished except row 2 |
| 2 | Same fields, `edge__unusual_values` only (`lv_tol_percent = 10`) | 3-phase min −5.26 % (e.g. 4.2633 → 4.0389 kA); 1-phase min +0.02 % | pandapower now uses c_min = 0.90 for low-voltage networks with 10 % tolerance (IEC 60909-0:2016 Table 1); 3.2.1 used 0.95. The 1-phase minimum is computed by GElectrical with its own c factor, so only the K_T change applies; K_T > 1 for c_max = 1.1, so removing it lowers the impedance |
| 3 | `cov_generation` `pf_3ph`, `pfdiv_3ph`, `ts_3ph` | Previously `KeyError: 'res_gen_3ph'` (D17); now the chain completes, but power flow emits `MatrixRankWarning: Matrix is exactly singular` and every 3-phase bus, generator and grid result is `NaN` | pandapower 3.5.0 "gen for 3ph load flow" fix. The network has a generator and the grid on the same bus (pandapower diagnostic warns). New files: `pf.json`, `results.json`, `node_results.json`, `rules.json`, `sc.json` in those three modes. **Owner decision needed:** the legacy app now shows `NaN` results instead of failing |
| 4 | `pf.json` `res_bus`, `res_line`, `res_trafo`, `res_ext_grid`, `res_load`, `res_sgen` in 3-phase modes (1,599 values) | 3.2.1 left placeholder values after `runpp_3ph` (`vm_pu` 1.0, line flows 0); 3.5.6 fills them from the 3-phase solution | pandapower result extraction. Not used by GElectrical in 3-phase mode (it reads `res_*_3ph`); no result field changed |
| 5 | `pp_input.json`, `pf.json` `inputs_after_run`: `asymmetric_load`, `asymmetric_sgen` | New columns `sn_a_mva`, `sn_b_mva`, `sn_c_mva` (NaN) | pandapower 3.3.0 per-phase rating columns; not set by GElectrical, not used in calculation |
| 6 | `pf.json` `inputs_after_run/trafo/*/mag0_percent` (3-phase modes) | 10 → 1000 | Compatibility fix above (same physical value) |
| 7 | `status.json` `warnings` (111 files) | Diagnostic log lines now come from `pandapower.diagnostic.diagnostic_helpers` at WARNING level (720 lines; was 12 from `pandapower.diagnostic`); `ChainedAssignmentError` warnings gone; `cov_generation` 3-phase: `MatrixRankWarning`, extra `RuntimeWarning` | pandapower 3.3 diagnostic restructuring; chained-assignment fix above; row 3 |

Minimum short-circuit changes in `pf_bal` node results (largest change per
project and field; projects not listed have no change):

| Project | Field | Nodes | Largest: old → new (kA) | Range |
| --- | --- | --- | --- | --- |
| `cov_multisheet` | 3-phase min | 12 | 7.1518 → 6.9582 (−2.71 %) | −2.71 … −0.20 % |
| `cov_multisheet` | 1-phase min | 12 | 0.02275 → 0.02275 (−0.001 %) | ≈ 0 % |
| `cov_radial_lv` | 3-phase min | 13 | 12.7805 → 12.4117 (−2.89 %) | −2.89 … −0.09 % |
| `cov_radial_lv` | 1-phase min | 13 | 13.5024 → 13.1054 (−2.94 %) | −2.94 … −0.10 % |
| `edge__unusual_values` | 3-phase min | 5 | 0.2447 → 0.2318 (−5.26 %) | −5.26 … −5.24 % |
| `edge__unusual_values` | 1-phase min | 5 | 4.5299 → 4.5309 (+0.02 %) | 0 … +0.02 % |
| `sample__kerala_inspectorate_sample` | 3-phase min | 3 | 9.9016 → 9.6122 (−2.92 %) | −2.92 … −1.18 % |
| `sample__kerala_inspectorate_sample` | 1-phase min | 3 | 10.0807 → 9.7808 (−2.98 %) | −2.98 … −0.08 % |
| `sample__sample` | 3-phase min | 11 | 15.8733 → 15.4964 (−2.37 %) | −2.37 … −0.12 % |
| `sample__sample` | 1-phase min | 11 | 16.8138 → 16.3910 (−2.51 %) | −2.51 … −0.01 % |

The same changes appear in every analysis mode of these projects (short
circuit does not depend on the power-flow mode).

### Checks run

- `xvfb-run -a pixi run smoke`: 3/3 passed (Python 3.14, WeasyPrint 70.0 PDF
  export included).
- Full baseline capture: 17/17 projects captured; report PDF generated in
  the same projects as the baseline (D18 failures unchanged).
- `GELECTRICAL_BASELINE_CAPTURE=<final capture> pixi run -e test test`:
  21 passed, 17 failed (every project differs from the M1 baseline as listed
  above; expected until the approved re-baseline).
- Bisection used a scratch copy of the M1 environment (`pixi install --frozen`
  from the `master` lock): the same pandapower JSON net solved with 3.2.1 and
  3.5.6, and the sequence admittance matrices compared.
- `git diff --check` clean.

### Not run / open

- Windows and macOS: lock solved, but smoke test not run (Windows CI job runs
  on push). Hosted CI not run (no push).
- Interactive GTK session on Python 3.14 (`pixi run start`) not exercised by
  hand; only the windows built by the smoke test and the capture.
- Flatpak manifest (`com.kavilgroup.gelectrical.json`) still builds
  pandapower 2.14.9 and WeasyPrint 62.3 on the GNOME 46 runtime (Python 3.11),
  and Snap (core22, Python 3.10) installs `requirements.txt`, which now needs
  Python ≥ 3.11 (NumPy 2.4). With the `mag0_percent` fix a pandapower < 3.4
  build would model the zero-sequence magnetising impedance 100 times too
  large. These packages need updating before their next release (M14).
- Next step after approval: regenerate `tests/baseline/` with an
  `environment.json` that references this entry (implementation plan M1b
  step 4).

## 2026-11-26 — M1b re-baseline (branch `feat/m1b-python-pandapower-upgrade`)

- Owner approved the M1b difference report above ("Approve, re-baseline").
  The handling of `NaN` 3-phase results for `cov_generation` (row 3) was not
  decided; the baseline records the current behaviour.
- `tools/baseline/capture.py` gained `--reason`, stored as `baseline_reason`
  in `environment.json`. Command:
  `xvfb-run -a pixi run -e test baseline-capture --reason "M1b: … see docs/migration/validation.md (2026-11-26 M1b entry)"`.
- New `tests/baseline/`: 17/17 projects; 356 files modified, 15 added (the
  `cov_generation` 3-phase result files). Identical to the capture analysed
  in the difference report (`diff -rq`: only `environment.json` differs, by
  `baseline_reason`).
- `xvfb-run -a pixi run -e test test`: **38 passed** (fresh capture, 4 min 5 s).
- `xvfb-run -a pixi run smoke`: 3/3 passed (run before the re-baseline;
  engine code unchanged since).
- **Not run:** Windows/macOS smoke, hosted CI (no push).

## 2026-11-26 — M6 frontend foundation (branch `feat/m6-frontend-foundation`)

Status: **implemented with mock data; acceptance criteria met locally**
(owner review pending; hosted CI not run).

- npm workspaces at the root (`modern`, `packages/*`), Node 24.21.0, npm
  11.19.0. Exact pins (`.npmrc` `save-exact=true`): Vue 3.5.46, Quasar 2.36.0,
  `@quasar/vite-plugin` 2.0.2, Vite 8.4.0, `@vitejs/plugin-vue` 6.0.11,
  TypeScript 6.0.3, vue-tsc 3.3.14, Vitest 5.1.2 (`@vitest/browser`,
  `@vitest/browser-playwright`), Playwright 1.65.0 (root `overrides`),
  Storybook 10.6.9 (`@storybook/vue3-vite`, `addon-a11y`, `addon-vitest`,
  `addon-docs`), `@vue/test-utils` 2.6.0, happy-dom 21.0.4, Prettier 3.10.1,
  `@types/node` 24.19.4. TypeScript 7.0.2 is newer but `vue-tsc` needs the
  JavaScript compiler API ([ADR 0017](../decisions/0017-frontend-workspace-build.md)).
- `packages/engineering-ui` (`@kavilgroup/engineering-ui` 0.1.0, MIT, private):
  tokens and Quasar bridge (light/dark/system via `data-theme` and Quasar
  `Dark`), `EuiIcon` (64 glyphs including `blank`, 10 electrical), `EuiRibbon`,
  `EuiDocumentRail`, `EuiWorkspace` (keyboard splitters), `EuiStatusBar`,
  `EuiNotifications` (+ `createNotificationQueue`), `EuiDialog` (QDialog),
  `EuiNumberInput` (QInput, unit, display precision, raw editing, host
  errors), `EuiPropertyInspector` (FieldSchema shape of backend §8: `int`,
  `float`, `str`, `multiline_str`, `bool`, `graph`/`data`/`font`, `heading`,
  `selection_list`, `enabled`, `editable`, mixed values, filter).
- GEstimator code adapted at `e4e4fb295899feda5253ba216613c70c1f256d4e`
  (AppIcon, theme.css, appearance.ts, RibbonToolbar, DocumentRail,
  documents.ts helpers, statusNotice.ts, PersistentDialog, ribbon/rail rules of
  style.css), PrimeVue replaced by Quasar or plain elements; MIT header and
  provenance line in each file, rows in the package README. The adapted files
  were unmodified in the GEstimator working tree at that commit.
- `modern/`: Vite + Vue 3 + strict TypeScript + Quasar via
  `@quasar/vite-plugin`; shell (ribbon, rail, palette, schematic placeholder,
  inspector, messages, status bar, notifications, settings dialog) with mock
  data only; no backend calls.
- Tooling: Prettier (root config, workspaces only), `vue-tsc`,
  `tools/check_boundaries.mjs` (+ tests), `tools/check_licences.mjs` (+ tests),
  CI job `frontend` in `quality.yml`. ESLint (optional in the plan) not added.

### Checks run (local, Linux)

- `npm run check`: Prettier clean; boundary check passed (63 files);
  licence check passed; tool tests 5/5; `vue-tsc` clean in both workspaces;
  EngineeringUI Vitest **121 passed** (unit project 60 tests in 12 files;
  storybook project 61 stories in 10 files, Chromium headless through
  Playwright); `modern` Vitest 3 passed; library build and app build passed.
- `npm run build-storybook`: passed (61 stories, 10 docs pages).
- Accessibility: `parameters.a11y.test = "error"` fails a story on **any**
  axe violation (stricter than "no serious violations"); all 61 stories pass,
  including the Dark variants (a play function asserts the dark tokens are
  applied before axe runs). Issues found and fixed during M6: rail tiles
  (`label-content-name-mismatch`), notification `role="alert"` on `li`
  (`list`, `aria-allowed-role`). axe 4.14 on the running shell: 0 violations
  in light and dark after moving splitters into panel landmarks and adding a
  header landmark and `h1`.
- Keyboard (play functions): ribbon tabs (arrows, Home/End, automatic
  activation), ribbon toolbar (roving focus, disabled commands skipped,
  Enter), document rail (arrows, Enter, Delete, End, add tile with Space),
  workspace splitters (arrows, Shift, Home), number input (Enter commits,
  Escape reverts, expressions passed as text), inspector (Tab order, Enter,
  Escape, Space on check box, edit button), dialog (focus moves in, Enter
  applies, Escape cancels). Real keyboard in the in-app Chromium: Escape
  closes the settings dialog and focus returns to the Settings command.
- Themes: light and dark checked by hand in the shell (screenshots in the
  session) and by the Dark stories; `system` follows `prefers-color-scheme`
  (unit test with a mocked media query).
- Standalone package: `npm run build -w @kavilgroup/engineering-ui` builds
  `dist/` (ES modules per subpath, `engineering-ui.css`, declarations under
  `dist/types`); every `exports` target exists; the output imports Quasar only
  from `quasar` and only in `controls`, `dialogs`, `inspectors`.
- Licences (`npm run check:licences`, 356 installed packages): runtime
  closure (Vue, Quasar and Vue's compiler dependencies) MIT, ISC,
  BSD-2-Clause, BSD-3-Clause, Apache-2.0; development-only MPL-2.0
  (axe-core, lightningcss), BlueOak-1.0.0, 0BSD, (MIT OR CC0-1.0); no
  unknown or GPL/LGPL licences.
- Storybook MCP for Vue (optional): evaluated from the `@storybook/addon-mcp`
  10.6.9 package (MIT). It supports `vue3`; documentation tools need the
  experimental docgen server on `@storybook/vue3-vite`. Not adopted; outcome
  recorded in [EngineeringUI §7](../architecture/engineering-ui.md#7-storybook).
  The addon was not run.
- `npm audit`: 5 moderate findings, all in `js-beautify` → `editorconfig`,
  `glob`, `minimatch`, pulled in by `@vue/test-utils` 2.6.0 (development
  only). The suggested fix downgrades `@vue/test-utils` to 2.4.11; not
  applied.

### Not run / open

- Tauri dev window (plan deliverable): not created; `src-tauri` arrives with
  the M5 sidecar PoC and the M9 vertical slice. The shell runs in the browser
  only.
- Hosted CI (no push); Windows and macOS; WebKit and Firefox story runs.
- Visual regression screenshots (no tool chosen yet).
- `selection_images` in the inspector are accepted but not rendered.
- The Storybook test run needs the Playwright browser once
  (`npx playwright install chromium-headless-shell`); locally the cached
  revision for Playwright 1.65.0 was used.

## 2026-11-27 — M2 headless engine extraction (branch `feat/m2-milestone`)

Status: **implemented; acceptance met** (raster limit for headless drawings
with Cairo text set by the owner, below). Owner review pending.

- Environment: unchanged from M1b (Python 3.14.10, pandapower 3.5.6,
  WeasyPrint 70.0, GTK 3.24.52; `pixi.lock` not modified, only tasks added to
  `pixi.toml`). Linux x86_64; `osifont` installed system-wide.
- Structure ([ADR 0014](../decisions/0014-legacy-gtk-location.md),
  [ADR 0018](../decisions/0018-headless-engine-split.md)): `MainApp`/`MainWindow`,
  `view/`, `interface/` moved to `gelectrical/gtk/`; `misc.py` split into
  `core/` (constants, style, fields, paths, undoable, geometry, interpolation),
  `symbols/`, `reports/` and `gtk/widgets.py`, with `misc.py` kept as a
  GTK-only re-export; `elementmodel/registry.py` (D14); element rendering moved
  to `symbols/` behind `update_symbol()`/`symbol_active()`/`get_symbol_layers()`;
  `cairo.Region` replaced by `core/geometry.py`; headless `ProjectModel` with
  event notifications and `GtkProjectModel` (views, dialogs) in the GTK UI;
  `analysis/pipeline.py`, `persistence/gepro.py`, `reports/export.py`,
  `reports/graph.py` (Matplotlib without GUI backend); D4 and D15 fixed;
  `tools/headless_run.py` (`pixi run headless`).
- Engine code that computes results (`model/pandapower.py`, `networkmodel.py`
  logic, `protection.py`, `rulescheck.py`, element power models and field side
  effects) is unchanged apart from imports.

### Acceptance criteria

| Criterion | Result |
| --- | --- |
| `python -c "import sys; sys.modules['gi'] = None; import gelectrical.model.project, gelectrical.analysis.pipeline, gelectrical.persistence.gepro, gelectrical.reports"` | **Passes** (`tests/engine/test_headless_import.py`; a second test checks that no `gi`, `gelectrical.gtk` or `gelectrical.misc` module is loaded by the engine) |
| Headless pipeline on all baseline projects matches the baseline within tolerance | **Passes** for every JSON and text artefact of all 17 projects (model, round trip, D8, curves, topology, pandapower inputs, diagnostics, all 6 analysis modes, results, node results, rules, renumbering, undo, report text) with the documented tolerances. `capture.py --headless`, PyGObject blocked, no display. Expected difference handled without widening tolerances: one `PyGTKDeprecationWarning` (emitted by `Gtk.Label` in the GTK tab code) is absent from the headless `status.json` files |
| Drawing PDF visual diff within threshold | **Passes with the owner-approved limit for Cairo text.** Headless drawings with PangoCairo text (`GELECTRICAL_TEXT_BACKEND=pango`, no GTK): **25/25 rasters pixel-identical** (0.0000 %) to the baseline, so geometry and stroke rendering are unchanged. With the headless default (Cairo toy text API) the rasters differ by **0.12–0.61 %** of pixels (all 25 above the 0.1 % limit) because glyph rendering differs (kerning, synthetic bold). Owner decision (2026-11-27): a separate limit of **1 %** differing pixels for headless captures with Cairo text (`HEADLESS_CAIRO_TEXT_PIXEL_FRACTION`), instead of PangoCairo in the sidecar; the 0.1 % limit for legacy and PangoCairo-text captures is unchanged. `tests/test_headless_baseline.py` and `compare.py` now check Cairo-text rasters against it: `pixi run -e test test-headless` **18/18 passed**, all 25 rasters within 1 % (0.12–0.61 %) |
| Report generated | **Yes**: headless `report.html`/`report.pdf` in every project where the legacy capture produced one (D18 failures unchanged); `report.txt` identical |
| Legacy GTK app passes the smoke test and a manual check list | Smoke **3/3**. Check list scripted under `xvfb-run` against the real `MainWindow` (open, new tab, notebook switching, undo/redo of tabs, remove/reorder sheets, tab labels, palette insert with rotation, click selection, port hit test, field edit and undo, analysis, rules check into the messages view, diagnostic selection marking, save and reopen, drawing export, renumber and undo, protection coordination warning): **24/24**. Not exercised interactively by hand |

### Text metrics decision (backend.md, step 4)

Cairo toy API extents vs PangoCairo extents on all 249 elements of the 17
baseline projects: largest difference **3 drawing units** (limit one grid
unit = 16) → option 1 (no `gi` in the sidecar) satisfies the decision rule
(`tests/test_symbols_extents.py`).

During the work the legacy capture found two regressions, both fixed before
the final runs: `sample__sample/drawing_1.png` differed by 0.126 % because
symbol extents were first measured at identity scale (assembly frames and
reference lines follow text width; rendering now measures on the output
context as before), and the motor symbols inherited the label update of
`Load` (`Motor3ph`/`Motor1ph` now keep their own text). After the fixes every
legacy raster is pixel-identical.

### Checks run (local, Linux)

- `xvfb-run -a pixi run -e test test` (final code): **111 passed** in
  6 min 33 s: legacy baseline 38 (fresh GTK capture; all 25 drawing rasters
  0.000000 % different), headless baseline 18 (rasters reported, not checked:
  0.12–0.61 %), engine unit tests 55 (`tests/engine`, `gi` blocked:
  fields, registry vs the baseline's 31 registered codes, geometry vs
  `cairo.Region` on 20 000 random cases, symbols, persistence round trip on
  3 samples and 8 coverage projects, pipeline, exports, headless import;
  `tests/test_symbols_extents.py`).
- Pure geometry fuzz against `cairo.Region`: 100 000 random cases (including
  empty and negative rectangles), 0 mismatches.
- Full headless capture with PangoCairo text: rasters 25/25 at 0.0000 %; all
  other artefacts as above.
- After the owner decision: `pixi run -e test test-headless` (Cairo text,
  1 % raster limit) **18 passed**; `pixi run -e test test-engine` **55 passed**.
- `xvfb-run -a pixi run smoke`: **3/3** (after every step and on the final code).
- `pixi run headless sample_files/sample.gepro`: analysis completed (time
  series, 3-phase from the file settings), 1 diagnostic warning, rules check
  9 warnings / 12 info, `network.json`, `report.html`, `report.pdf`,
  `drawing.pdf` written; no display.
- `git diff --check` clean.

### Not run / open

- Interactive GTK session by hand (`pixi run start`); Windows/macOS; hosted CI
  (workflow extended: headless run without display, headless baseline in the
  Linux test job, engine tests and headless run on Windows).
- Sphinx build (no user-manual pages changed).
- Packaging builds (PyInstaller/Flatpak/Snap) with the new package layout:
  manifests updated (`setup.py` uses `find_packages`, Glade path), not built.
- `osifont` is still not bundled with the package (both text backends use the
  system font configuration).

## 2026-11-27 — M3 safe expressions and security hardening (branch `feat/m3-safe-expressions`)

Status: **implemented; acceptance met locally.** Owner review pending.
Branched from `feat/m2-milestone` (M2 not yet merged to `master`).

- Environment: M1b/M2 environment with Mako removed (`pixi remove mako`;
  `pixi.lock` drops `mako`, `importlib-metadata` and `zipp` only). Also removed
  from `requirements.txt`, `setup.py`, the Flatpak manifest and the install
  instructions.
- Scope: D1, D2, D3, D10 ([ADR 0011](../decisions/0011-safe-expressions.md#implementation-m3-2026-11-27)).
  New modules `core/expressions.py`, `core/database.py`, `model/clipboard.py`.
  Converted call sites: `model/protection.py` (curves, selection criteria),
  `model/rulescheck.py`, `core/fields.py` and `gtk/view/field.py` (numeric
  entry), `reports/spreadsheet.py` (formulas), `gtk/view/database.py`
  (curve file references), `symbols/formatter.py` (labels), `gtk/view/drawing.py`
  (clipboard), `reports/export.py` and `reports/tables.py` (autoescape, URL
  fetcher). Unused `pickle` imports removed from the GTK views.

### Acceptance criteria

| Criterion | Result |
| --- | --- |
| No `eval`/`exec`/`pickle.loads` on external data (static check in CI) | **Passes**: `tests/engine/test_security.py::test_no_code_execution_calls` parses every `.py` file of `gelectrical/`, `tools/`, `modern/` and the launcher; no `eval`, `exec`, `compile`, `__import__`, `pickle.load(s)`, `marshal.loads`, `yaml.load`, `pickle` or Mako import remains. One allowed entry: `__import__` in `tools/baseline/capture.py` (imports modules from its own constant list). Runs in the CI engine-test steps |
| Curve and rules baselines unchanged | **Passes**: full regression baseline green (legacy and headless captures, all 17 projects, unchanged tolerances, `tests/baseline/` not regenerated) |
| Malicious sample files rejected with a clear error | **Passes**: a copy of `sample.gepro` with `__import__('os').system(...)` injected in a protection selection criterion or a curve value fails to load with `ExpressionNotAllowed: Element element_fuse Q1, curves and parameters: Method 'system' is not allowed (expression ...)`; `os.system` is never called (test patches it). The GTK window refuses to open it with "Project could not be opened: unsupported expression - ..." (scripted check) |

### Equivalence evidence

- Curve expressions: all **439** distinct expressions stored in the bundled
  databases and the 17 baseline projects parse under the whitelist and give
  the same value as Python `eval` (or both fail), with two sets of test
  parameters (`test_stored_expressions_match_python_eval`).
- Rules: all 61 rule expressions compile under `RULES_POLICY`; rules results
  identical (baseline `rules.json`).
- Labels: Mako vs safe templates on every label of every element of the 17
  projects, after load and after analysis: **1534 labels, 0 differences**;
  default instances of every element class: 129 identical, 14 fail in both
  (`TitleBlock` without its fields). One-off script before Mako was removed.
- Database references: 453 `pcurve_l`/`pcurve_g` references in the bundled
  CSV libraries parse to the same tuple as `eval`.
- Reports: headless `report.html` of every project before and after the change
  identical apart from Matplotlib SVG timestamps and generated ids; WeasyPrint
  refused no resource.
- Cost: evaluating the `acb_lnt/sr18.json` curve set takes 0.55 ms
  (including Shapely); the full baseline took 7 min 3 s (M2: 6 min 33 s,
  different load on the machine).

### Behaviour changes (intended, no engineering result affected)

- Expressions outside the whitelist (calls of other functions or methods,
  dunder or private names, imports, lambdas, comprehensions, slices, huge
  powers) are rejected instead of executed; projects containing them do not
  open. A curve item that fails at run time (unknown field, division by zero)
  is still logged and skipped as before.
- Curve function names containing `.` (`IEC_S_INV_3.0`, `IEC_S_INV_1.3`)
  failed with `SyntaxError` under `eval` and now resolve (unused in bundled
  data and test projects).
- Numeric field entry and spreadsheet formulas accept the operators,
  constants (`pi`, `e`) and math functions of GEstimator's
  `NumericExpression` (list in ADR 0011); previously any Python expression.
  Non-finite results (`1e400`) are rejected; `pi`, `e` and the `math`
  functions were not available under `eval` before.
- Copy/paste uses a JSON payload; text copied by an older version (pickle)
  is rejected with a log warning. The floating preview is built from stored
  models; inserted elements were already copies (`get_element_copy`).
- Report: project and element text is HTML-escaped (`<`, `&` show as text);
  the drawing address keeps its line breaks.

### Checks run (local, Linux)

- `xvfb-run -a pixi run -e test test`: **229 passed** in 7 min 3 s (legacy
  baseline, headless baseline, engine tests incl. 81 expression and 37
  security tests). Only warning: informational `pixi_lock_sha256` mismatch
  (Mako removal).
- `pixi run -e test test-engine`: **173 passed** (before the final doc edits;
  code unchanged since).
- `xvfb-run -a pixi run smoke`: **3/3**.
- Scripted GTK check under `xvfb-run` with the real `MainWindow`: copy through
  `Gtk.Clipboard` (JSON payload), paste into a floating model, insert, undo,
  legacy pickle text rejected, numeric entry, malicious project not opened:
  **11/11**.
- Headless import criterion of M2 still passes; `git diff --check` clean.

### CI and sign of zero

The first hosted run of PR #31 failed 4 baseline tests (legacy and headless,
`edge__unconnected`, `edge__unusual_values`); the same 4 tests failed on the
`master` pushes 45935157857 and 45880852604 and passed on other runs. Every
difference was the sign of an exact zero in formatted text (`'1.0 < -0.0'`
vs `'1.0 < 0.0'`, report `-0.0` vs `0.0`). Owner decision (2026-11-27): the
baseline comparison writes exact-zero tokens without sign in text values and
`report.txt` (`canonical.normalize_signed_zero`,
[regression baseline §3](regression-baseline.md#3-tolerances));
`tests/engine/test_baseline_compare.py`. Tolerances and `tests/baseline/`
unchanged.

### Not run / open

- Interactive GTK session by hand; Windows/macOS.
- Packaging builds (Flatpak manifest edited, not built).
- Sphinx build (installation pages edited only to drop `mako` from the
  `pip install` list).

## 2026-11-27 — M4 application services and desktop backend (branch `feat/m4-services`)

Status: **implemented; acceptance met locally (Windows 11).** Owner review
pending. Branched from `master` at `092822d` (M3 merged). Nothing committed
at the time of this entry.

- Scope: [plan M4](implementation-plan.md#m4--application-services-and-desktop-backend);
  reference [backend protocol and services](../architecture/backend-protocol.md);
  decisions [ADR 0019](../decisions/0019-service-layer-implementation.md).
  New: `modern/backend/` (runtime with owner thread and job thread, sessions
  with snapshot history, 60 methods in 11 services, JSON Lines entry point,
  generated JSON Schemas), `gelectrical/core/ids.py`, `tools/measure_services.py`,
  `tests/services/` (73 tests), `tests/engine/test_database_items.py`.
- Engine changes (no engineering result affected): equipment-library loading
  and item conversion moved from the GTK database dialog to
  `core/database.py` (`load_database`, `validate_database_item`);
  `alter_values_dict` handling moved from the GTK field view to
  `core/fields.apply_alter_values`; `persistence.write_gepro` gained opt-in
  `atomic`, `backup` and `app` (legacy save unchanged). The GTK views call the
  moved functions.
- Environment: no dependency change (`pixi.lock` unchanged); pixi tasks
  `backend` and `test-services`; Windows CI job runs `test-services`.

### Acceptance criteria

| Criterion | Result |
| --- | --- |
| Feature-inventory engine behaviours callable through services | **Mostly**: project new/open/save/save as/settings, catalogue and field schemas, insert/paste/copy/delete/move/rotate/fields/wires/assemblies/references/renumber/sheets, library, load profiles, protection curves and parameters, analysis (all modes, diagnostics, rules check, results, cancel), exports (drawing PDF, report, pandapower JSON/HTML, element graph), undo/redo, program settings. **Not yet:** protection coordination data set with voltage scaling and the settings spreadsheet (D03–D06, M11) |
| Each legacy user action maps to one command with the same undo granularity and label (table in tests) | **Passes**: `test_undo_labels.py`, 21 legacy actions performed with the legacy `undo.Stack` and as commands on the same file: same label, one entry, same stored document, undo restores, redo re-applies. Documented differences (move in place as one entry, new rotate/edit-wire commands, no entry for no-ops, clear results not undoable) in backend-protocol §5 |
| Command atomicity: injected failures leave state unchanged | **Passes**: failure injected in the second `delete_rows` of a two-sheet delete; document, revision and history unchanged, session keeps working. Validation errors change nothing |
| Analysis via services equals the baseline | **Passes**: all 17 baseline projects through `analysis.start` (pf_bal settings + rules check); element and node results of the analysed copy compared with `tests/baseline/*/pf_bal` with the unchanged tolerances; typed results equal the copy's values; rules messages equal; projects whose baseline run stops stop the same way (critical diagnostics, line-to-ground failure) |
| `.gepro` saved by services opens in the legacy app with identical results | **Passes** for the model: a service-saved `sample.gepro` (with `uid`, `children_uids`, `app`) loads in the engine loader used by the GTK app to the same storage model as the original. The legacy GTK window itself was not opened on a service-saved file |
| Required tests: services, undo/redo sequences, atomicity, preview rollback, stale revision, multi-session isolation, protocol by spawning the backend | **Pass**: `tests/services/` (test_services, test_undo_labels, test_analysis_baseline, test_protocol, test_schemas) |

### Measurements

Snapshot transactions (`tools/measure_services.py`, median of 5, Windows 11):
5–8 ms per command, undo or redo on the sample projects; 65–66 ms on a
synthetic 2000-element project (998 KB JSON). With structural sharing, 50
commands on the synthetic project add 7.5 MB of traced memory. Analysis
jobs take up to about 8 s per baseline project; queries are answered while a
time-series analysis runs (`test_protocol.py`).

### Checks run (local, Windows 11)

- `pixi run -e test test-services`: **73 passed** in 1 min 55 s.

### Owner decisions (2026-11-27, same day)

- Move in place as one entry: approved. Clear results without an undo
  entry: approved.
- Analysis settings must also be saved: `analysis.start` now writes them to
  the Simulation settings (undo entry `Update analysis settings` when they
  change; `test_analysis_settings_are_saved_to_the_project`). After this
  change `pixi run -e test test-services`: **74 passed** in 2 min 2 s.
- `pixi run -e test test-engine` scope (`pytest tests/engine`): **228 passed**
  (security scan includes `modern/`).
- `pixi run smoke`: **3/3**.
- `pixi run -e test test-headless`: **13 passed, 5 failed**. Every difference
  is a traceback path in `*/status.json` that `tools/baseline/capture.py`
  (`stable_traceback`, unchanged by this branch) does not rewrite to `<ROOT>`
  on Windows; all engineering artefacts match. Linux CI runs this test.
- Frontend: `npm run check:boundaries`, `check:licences`, `typecheck` pass;
  `format:check` reports only CRLF line endings of the Windows checkout (clean
  with `--end-of-line crlf`); `modern/backend/` added to `.prettierignore`.
- Generated method table and JSON Schemas current (tests); doc links resolve;
  `git diff --check` clean.

### Not run / open

- Legacy regression baseline with the GTK capture (`pixi run -e test test`)
  and Linux; the CI run will cover them.
- Interactive GTK session (the moved database-dialog and field-view code was
  compiled and covered by `test_database_items.py`, not exercised by hand).
- Packaged backend (M5), Rust bridge (M5/M9), recovery checkpoints (M9), MCP (M13).
- Pre-existing: importing `gelectrical.elementmodel` before `gelectrical.model`
  is a circular import (tests import in the working order).

## 2026-11-28/29 — M5 sidecar packaging proof of concept (branch `feat/m5-sidecar-packaging`)

Status: **Linux done and measured; Windows not run.** Branched from `master`
at `2ea70e5` (M4 merged). Code written on 2026-11-28 without a pixi
environment; on 2026-11-29 pixi 0.85.0 (the CI version) was installed and
the builds, tests and measurements below were run on Linux. Owner review
pending; nothing committed at the time of this entry.

- Scope: [plan M5](implementation-plan.md#m5--sidecar-packaging-proof-of-concept-poc-2);
  [packaging §10](../architecture/packaging.md#10-m5-implementation-current);
  decisions [ADR 0020](../decisions/0020-sidecar-shell-and-lifecycle.md)
  (launch, lifecycle, PoC shell); implementation notes and measurements in
  [ADR 0010](../decisions/0010-python-environment-and-sidecar.md) and
  [ADR 0016](../decisions/0016-weasyprint-windows-executable.md).
  New: `modern/sidecar/` (entry, PyInstaller spec), `modern/bundle_backend.py`,
  `modern/src-tauri/` (Rust shell, PoC page, icons from
  `source/artwork/com.kavilgroup.gelectrical.svg`, `Cargo.lock`),
  `gelectrical/reports/pdf.py`, `tools/sidecar_smoke.py`,
  `tests/engine/test_report_pdf.py`, `.github/workflows/sidecar.yml`.
- Engine change (no engineering result affected): `export_pdf_report` renders
  the PDF through `reports/pdf.py`. Without `GELECTRICAL_WEASYPRINT` the call
  is the same as before (`HTML(string=..., base_url=folder,
  url_fetcher=report_url_fetcher([css]))` and `write_pdf(stylesheets=[css])`).
- Test change: `tests/engine/test_security.py` no longer scans the git-ignored
  build output `modern/src-tauri/resources/` and `target/` (the frozen
  sidecar contains pandapower's own sources, which call `exec`). Repository
  code is scanned as before.
- Environment: pixi feature/environment `bundle` (`pyinstaller >=6.16`,
  default solve group; locked PyInstaller 6.22.3, hooks-contrib 2026.10) and
  tasks `bundle-backend`, `sidecar-smoke`. `pixi lock` added only the
  `bundle` environment; the default and test environments are unchanged.
  npm: `@tauri-apps/cli` 2.12.4 (dev, Apache-2.0 OR MIT) added to
  `package-lock.json` by hand from an npm-9 resolution (entries, integrity
  hashes and `libc` fields only); scripts `tauri`, `tauri:dev`,
  `tauri:build`, `tauri:build:windows`. Rust: `tauri` 2.13.0 (403 crates).

### Acceptance criteria

| Criterion | Result |
| --- | --- |
| Install on Windows 10/11 and Ubuntu 22.04: open sample, full analysis, report and drawing PDF | **Linux: passes** on the development machine (glibc 2.43, not Ubuntu 22.04, not a clean machine): `.deb` built with `tauri build --bundles deb`, extracted with `dpkg-deb -x` (no root to install) and run from its `/usr/bin` + `/usr/lib/GElectrical` layout with `GELECTRICAL_POC_AUTORUN=1`: frozen sidecar resolved from the resources, `sample.gepro` opened, analysis with rules check twice, report (37 pages) and drawing PDF written, exit code 0. **Windows: not run** (the `sidecar` workflow covers it) |
| No orphan processes after close or crash | **Linux: passes.** Normal exit leaves no backend; SIGKILL of the packaged shell ends the frozen backend immediately (`PR_SET_PDEATHSIG`); `sidecar_smoke.py` killed-parent check: frozen backend exits 0.5 s after its parent dies (end of input). Windows job object: not built |
| Sizes and timings recorded | **Linux: recorded** (below and ADR 0010); Windows pending |

### Measurements (Linux, development machine, `sample.gepro`)

| Measure | Result | Target (packaging §6) |
| --- | --- | --- |
| Sidecar build (PyInstaller onedir, cached) | 59 s; import check 7 s | - |
| Sidecar folder | 527 MB on disk, 2013 files (with shared-library links); 1010 MB once dereferenced | - |
| `.deb` | 371 MiB (389,261,960 bytes); installed size 1.03 GB (Tauri copies the resource links as files: OpenBLAS alone is 8 × 41.5 MB) | compare with 128 MB Flatpak |
| Window script running | 0.69–0.92 s after shell start | < 1 s: **met** |
| Backend ready (first response) | cold (empty Matplotlib font cache, first start after install) 5.9 s; warm 1.39–1.42 s (smoke), 1.17–1.30 s from the page; development environment 2.5–3.0 s | < 3 s cold: **not met** (first start only); < 1.5 s warm: **met** |
| First analysis per process | 3.0–3.5 s (Numba JIT on every start: pandapower uses `cache=False`); second analysis 1.5–1.7 s | < 10 s cold: **met**; < 3 s warm: **borderline** |
| Report export (WeasyPrint Python package) | 3.2–3.7 s | - |
| Drawing PDF export | 0.02–0.03 s | - |

Before the `MPLCONFIGDIR` fix every start took 6.1–6.9 s to answer:
PyInstaller's Matplotlib run-time hook sets a new temporary config folder
per start, so `matplotlib.font_manager` rebuilt the font cache each time
(4.7 s, found with a diagnostic `-X importtime` build). `entry.py` now keeps
it in the user cache folder.

### Findings fixed during the Linux run

- Report graphs need Matplotlib's `svg` back end; the first spec kept only
  `Agg` and the report export failed. The spec now keeps `Agg`, `svg`, `pdf`,
  and `--check-imports` imports the `agg` and `svg` back ends.
- `--check-imports` reported the deliberate `sys.modules['gi'] = None` block
  as an import.
- `bundle_backend.py` copies the onedir with links (527 MB instead of
  1054 MB) and counts links as links.

### Checks run (local, Linux, pixi 0.85.0, Rust 1.93.1)

- `pixi run -e test test-engine`: **235 passed** (includes the 6 new PDF
  adapter tests and `test_report_escapes_project_text`, which renders a
  report through the adapter).
- `pixi run -e test test-services`: **74 passed**.
- `pixi run smoke`: **3/3**.
- `pixi run -e test test` (regression baseline, legacy GTK and headless,
  engine and services): **364 passed, 1 failed**; the failure was the
  security scan reading the built sidecar (fixed above); after the fix
  `tests/engine/test_security.py`: **37 passed**.
- `pixi run -e bundle bundle-backend`: passes (Python 3.14.10, numpy 2.4.6,
  pandapower 3.5.6, WeasyPrint 70.0 in the frozen app).
- `tools/sidecar_smoke.py` against the frozen sidecar, `--fresh-cache --runs
  3`: OK (timings above); against the development backend: OK.
- `cargo check`, `cargo build` (debug) and `tauri build --bundles deb`
  (release): clean, no warnings. Packaged autorun twice: exit code 0.
- `npx prettier@3.10.1 --check .`, `node tools/check_boundaries.mjs`,
  `node tools/check_licences.mjs`, `node --test tools/*.test.mjs`: pass.

### First CI run (PR manuvarkey/GElectrical#34, head `72cdf69`)

- `quality` workflow: all jobs pass (Linux smoke + baseline, Windows smoke
  and engine/service tests, frontend).
- `sidecar` / Ubuntu 22.04: sidecar build and smoke test pass (`--fresh-cache
  --runs 3`): ready 2.13 s on the first start (empty caches) and 1.95–2.04 s
  after, first analysis 4.8–5.2 s then 2.7 s, report 4.1–4.3 s, orphan exit
  0.5 s; sidecar 546.5 MB counted, 2015 files. The bundle step built the
  `.deb` but failed on the AppImage (`failed to run linuxdeploy`); AppImage
  is removed from the M5 targets (M14).
- `sidecar` / Windows: the PyInstaller build finished; `--check-imports`
  failed because the spec excluded `fontTools` together with WeasyPrint,
  and Matplotlib's back ends need it. Fixed (`fontTools` no longer
  excluded); the no-WeasyPrint build was checked on Linux
  (`GELECTRICAL_SIDECAR_WEASYPRINT=0`: import check passes, no WeasyPrint
  collected). PyInstaller warned that `mkl_rt.dll`/MPI DLLs referenced by
  conda's MKL BLAS variants are missing (to check in the next run).

### Second CI run (head `e54e47a`)

- `sidecar` / Ubuntu 22.04: passes (sidecar, smoke, `.deb` bundle, `apt`
  install, autorun, orphan check).
- `sidecar` / Windows (Windows Server 2025 runner): sidecar build passes
  (919.9 MB counted, 2423 files; import check 3.72 s); WeasyPrint 70.0
  executable installed from `weasyprint-windows-onedir.zip` (SHA-256
  `ab1151f2…7d53`); smoke test with the executable for the report passes
  (`--fresh-cache --runs 3`): ready 2.16 s on the first start, 1.93–1.98 s
  after; first analysis 4.5–5.1 s then 2.2–2.3 s; report 3.85–3.96 s;
  drawing 0.04–0.07 s; orphan exit 0.52 s. NSIS installer built
  (218.25 MiB). The install-and-run step failed only because the workflow
  looked for the program in `%LOCALAPPDATA%`; a silent install as
  administrator goes to Program Files (`installMode: both`). The step now
  searches the install locations.

### Not run / open

- Windows: packaged-app autorun and job object (next CI run); report parity
  with Linux (text and visual comparison); the `weasyprint-windows-onedir.zip`
  layout and the D10 review of the executable's options.
- A clean machine; AppImage (moved to M14);
  installing the `.deb` with `apt` (no root here). The `sidecar` workflow
  does all of these on GitHub runners.
- `cargo fmt`, `cargo clippy` (not installed); `npm run check` (local Node
  22.22.1 is below some pinned packages' engines; CI uses `.nvmrc`).
- Follow-ups: installed size (Tauri dereferences the onedir's links; ship
  the backend as one archive or drop unused aliases, M14); first start after
  install (5.9 s while the font cache is built; build it during installation
  or in the background); Numba JIT on every start (about 1.5 s of each first
  analysis; would need caching support in pandapower); `pyz+py` collection
  of pandapower is not needed for Numba caching since pandapower does not
  cache, but is kept until Windows is measured.

## 2026-11-29 — M7 schematic editor proof of concept (branch `feat/m7-schematic-editor-poc`)

Status: **implemented; custom SVG accepted by the owner 2026-11-29 (ADR
0005); maxGraph prototype removed afterwards** (see the follow-up below). Branched from `master` at `82150d2` (M5 merged). Nothing committed
at the time of this entry.

- Scope: [plan M7](implementation-plan.md#m7--schematic-editor-proof-of-concept-poc-5);
  implementation in [schematic editor §7](../architecture/schematic-editor.md#7-m7-proof-of-concept-historical);
  criteria table and recommendation in [ADR 0005](../decisions/0005-schematic-library.md).
- Engine change (additive, no engineering result affected): new
  `gelectrical/symbols/scene.py`; `TextBackend.layout_lines()` (Cairo
  backend: the metrics `draw_text` already uses). Generated
  `gelectrical/symbols/svg/*.svg` (31 element types).
- Frontend: `@maxgraph/core` 0.25.1 (Apache-2.0; 0.25.2 was less than two
  weeks old) added to `modern/`; new `@kavilgroup/engineering-ui/drawing`
  subpath; second Vite entry `modern/schematic-poc.html`; generated fixtures
  excluded from Prettier.
- Environment note: the machine had Node 22.22.1 only; Node 24.22.3 / npm
  11.19.1 were run through `pixi exec --spec nodejs=24` (conda-forge, no
  project change). `npm ci` then `npm install -w gelectrical-modern
  @maxgraph/core@0.25.1` (lock file: the new package only).

### Results against the M7 deliverables

| Step | Result |
| --- | --- |
| 1. Symbol converter, port metadata, validation | All 31 registered types converted; ports in the files equal the element classes (after `update_symbol()`: the fuse sets its ports there); `export.py symbols --check` passes. Every sheet of the 11 sample and coverage projects: scene SVG rasterised with rsvg-convert equals the Cairo renderer within 0.1 % of ink pixels (in practice only the last pixel row differs, page-size rounding); labels excluded (font dependent; `osifont` is not installed here, so both use a fallback font) |
| 2. Fixture rendering with border and title block | Both sheets of `sample.gepro` render in both candidates (screenshots compared by eye: same content) |
| 3. Insert, move, rotate, wire with junctions, box selection, zoom/pan in both | Done in both; maxGraph needed five adapter overrides (ADR 0005 row 4), each found by a failing scenario run |
| 4. Stub recorder, replay through the engine | 12 commands, **identical in both candidates**, with identical displayed geometry; `tests/services/test_schematic_replay.py`: service replay connectivity equals the legacy engine driven like the GTK view, and the backend geometry equals what the PoC displayed |
| 5. 1,000-element sheet, criterion 5 | Measured (below) |
| 6. ADR 0005 | Written; status Proposed until the owner approves |

### Measurements (`node tools/schematic_poc_bench.mjs`, production build, headless Chromium 158, AMD Ryzen 7 7445HS, 14 GiB, Linux)

Synthetic sheet: 1,000 elements with labels and 2,000 wire segments
(about 20,300 DOM nodes for SVG, 24,400 for maxGraph). Idle frame interval
16.7 ms in both runs.

| Measure | maxGraph | Custom SVG | Target |
| --- | --- | --- | --- |
| Pan/zoom frame, median (p95) | 717 ms (883 ms) | 33 ms (50 ms) | < 16 ms: **neither** |
| Script per view change, median | 645 ms | < 1 ms | - |
| Selection update, all 2,000 / one | 168 ms / 114 ms | 67 ms / 67 ms | < 100 ms: SVG |
| Initial load (synthetic) | 1.19 s | 0.22 s | < 1 s: SVG |
| Coordinate read-back (27 elements), commands on load | 0 mismatches, 0 | 0 mismatches, 0 | exact |
| Bundle, minified / gzip | 540 kB / 128 kB | 16 kB / 5 kB | recorded |

Earlier runs on the development server gave the same picture (SVG 33 ms,
maxGraph 733 ms). The custom-SVG 33 ms is paint cost in headless software
rendering; a headed measurement on target hardware is an M9/M10 follow-up.

### Checks run

- `pixi run -e test test-engine`: **291 passed** (includes 56 new in
  `test_symbol_scene.py`).
- `pixi run -e test test-services`: **77 passed** (3 new in
  `test_schematic_replay.py`).
- `pixi run -e test test-headless` (headless regression baseline): **18 passed**.
- `npm run check` (Node 24.22.3): **passes** — Prettier, boundaries,
  licences, tool tests, `vue-tsc`, EngineeringUI 132 tests (11 new drawing
  tests; stories with axe), app 16 tests (14 new), library and app builds.
  The app build warns about direct `eval` inside `@maxgraph/core` (recorded
  in ADR 0005).
- `node tools/schematic_poc_bench.mjs`: exit 0, scenario file matches.
- **Not run:** `pixi run smoke` and the GTK regression baseline
  (`xvfb-run` not installed; they would open windows on the desktop);
  `npm run build-storybook` (no story changes); headed or Windows
  measurements.

### Follow-up 2026-11-29: decision accepted, maxGraph removed

The owner tested both prototypes on the PoC page and approved custom SVG.
Removed: `modern/src/schematic/maxgraph/`, the path parser
`modern/src/schematic/pathData.ts` (used only by maxGraph) and its tests, the
candidate switch on the PoC page, and `@maxgraph/core` (`package-lock.json`
is back to its `master` content). `tools/schematic_poc_bench.mjs` now runs
the SVG editor only and also compares the resulting geometry with
`tests/schematic/poc_scenario.json`. The measurements above remain the
evidence for ADR 0005.

Checks after the removal: `npm run check` passes (app tests 14:
the two path-parser tests went with the parser; no `eval` warning in the app
build any more); `pixi run -e test test-services` 77 passed;
`node tools/schematic_poc_bench.mjs` exit 0, scenario file matches (12
commands, same geometry), 0 coordinate mismatches, no page errors, bundle
16 kB / 5 kB gzip. That run's pan/zoom median was 50 ms because it ran at the
same time as the service tests (load 0.23 s, selection 81 / 67 ms); the
ADR keeps the figures from the uncontended run. No Python files changed, so
the engine and headless baseline tests were not rerun.

CI on PR #35 (run 46222434655): `pixi run smoke` passed on Linux and Windows,
the headless run passed, and the Frontend job passed including
`npm run build-storybook`. The Linux regression-baseline step (legacy GTK and
headless baseline plus engine tests) had 423 passed and 1 failed; the one
failure, also on Windows, was `test_symbol_files_are_up_to_date`: the
display-text background is sized to its measured text, so it differed with
the runner fonts. `export.py symbols --check` now ignores lines that change
between two fixed text metrics, plus the view box. Verified locally: passes
under four other fixed metrics and still reports a changed symbol path;
`test-engine` 291 passed.

## 2026-11-29 — M8 charts proof of concept (branch `feat/m8-charts-poc`)

Status: **implemented; ADR 0006 accepted by the owner on 2026-11-29.** Branched from `master` at `38a774e` (M7 merged). Nothing
committed at the time of this entry.

- Scope: [plan M8](implementation-plan.md#m8--charts-proof-of-concept-poc-6);
  implementation and capability results in
  [graphing §7](../architecture/graphing.md#7-m8-proof-of-concept-current);
  decision in [ADR 0006](../decisions/0006-charts.md).
- Engine change (additive, no engineering result affected): new
  `gelectrical/model/coordination.py`, the headless coordination data set.
  No existing engine or GTK code changed.
- Frontend: `echarts` 6.1.0 (Apache-2.0; zrender 6.1.0 BSD-3-Clause, tslib
  0BSD) as an optional peer and dev dependency of EngineeringUI; new
  `@kavilgroup/engineering-ui/charts` subpath; chart tokens
  (`--eui-chart-7/8`, `-limit`, `-fault-max`, `-fault-min`, `-axis`,
  `-grid`, `-grid-minor`) in both themes; generated fixtures excluded from
  Prettier.
- Environment note: as in M7, Node 24.22.3 through
  `pixi exec --spec nodejs=24` (the machine has Node 22.22.1).

### Results against the M8 deliverables

| Step | Result |
| --- | --- |
| 1. Fixtures from the engine | `tools/charts/export.py fixtures`: four coordination cases (two `sample.gepro` sheets, `cov_radial_lv`, `cov_advanced`; line and ground graphs), 16 load profiles, six time-series results. The data set equals the legacy `ProtectionViewDialog` graph database for every sheet of six projects (`tests/test_coordination_legacy.py`, compared as JSON text because nodes without fault results give NaN markers) |
| 2. Stories in light/dark | `EuiLogLogPlot` (13 stories), `EuiCurveEditor` (11), `EuiSeriesChart` (6) on the fixtures; all pass axe |
| 3. Capability rows | All 14 verified ([graphing §7](../architecture/graphing.md#7-m8-proof-of-concept-current)); checked by hand in Storybook: hatched bands, decade labels and minor grid, log-axis wheel zoom, legend toggling, point drag with snapping, click to add, right-click to remove |
| 4. SVG vs Matplotlib report graph | Same content for `sample-s1/line`; report graphs stay on Matplotlib (static legend layout and WeasyPrint fonts needed first) |

Fixed during the hand check: legend overlapping the plot (own column now);
minor grid mark lines drawn above the curves (`z: 0`); editor clicks on the
filled area not adding points (hit test by distance now); handles rebuilt
inside ECharts' `finished` event (rejected by ECharts, now after option
updates and on resize); status text contrast in the disabled editor.

### Measurements (`node tools/charts_poc_bench.mjs`, production build, headless Chromium 158, AMD Ryzen 7 7445HS, 14 GiB, Linux; medians of 7, 900 × 560 px canvas)

| Case | Result |
| --- | --- |
| First render: coordination sample / advanced / 25 / 50 devices | 15.8 / 11.6 / 14.7 / 18.6 ms |
| First render: curve editor (24 points) / 3 × 24 h series | 4.0 / 5.0 ms |
| First render: 10 × 8,760 points (LTTB, progressive) | 33.8 ms (38.7 ms in the first run) |
| Coordination sample, SVG renderer | 10.2 ms |
| Zoom step: coordination / 50 devices / year series | 13.2 / 15.8 / 11.4 ms |
| Selection highlight update | 10.0 ms |
| SVG export (SSR): sample / advanced | 10.3 ms, 96.8 kB (9.8 kB gzip) / 8.2 ms, 94.7 kB |
| `charts` subpath minified / gzip: with ECharts; components only | 888 / 256 kB; 40 / 13 kB |

### Checks run

- `pixi run -e test test-engine`: **294 passed** (3 new in
  `test_coordination.py`, including the fixture check).
- `pixi run -e test pytest tests/test_coordination_legacy.py`: **6 passed**
  (GTK, desktop display).
- `pixi run -e test test-services`: **77 passed**.
- `pixi run python tools/charts/export.py fixtures --check`: 6 fixtures, 0
  problems.
- `npm run check` (Node 24.22.3): **passes** — Prettier, boundaries,
  licences, tool tests, `vue-tsc`, EngineeringUI 193 tests (30 chart unit
  tests and 30 chart stories new), app 14 tests, library and app builds.
- `npm run build-storybook`: passes.
- `node tools/charts_poc_bench.mjs`: exit 0.
- **Not run:** `pixi run smoke` and the regression baselines (no existing
  engine code changed; `xvfb-run` is not installed); Windows; headed
  timings on target hardware.

## 2026-11-29 — M9 desktop vertical slice (branch `feat/m9-desktop-slice`)

Status: **implemented; Linux verified (browser workflows and packaged
`.deb`); Windows packaged build verified 2026-11-30; the native-only checks
listed under "Not run" pending.**
Branched from `master` at `1cb65a7` (M8 and the ADR 0006 acceptance merged).
Nothing committed at the time of this entry.

- Scope: [plan M9](implementation-plan.md#m9--desktop-vertical-slice);
  decisions in [ADR 0021](../decisions/0021-desktop-vertical-slice.md);
  layout in [frontend §2](../architecture/frontend.md#2-directory-layout-modernsrc).
- Backend (additive, no engineering result affected): query `drawing.scene`
  (M7 scene format with uids; node overlay from the analysed copy only while
  results are current), runtime methods `recent.list` and `recent.remove`,
  `project.open`/`project.save_as` add to `recent.json`. Method table and
  schemas regenerated. No engine code changed, so `pixi run smoke` and the
  regression baselines were not rerun.
- Frontend: backend client and transports (`modern/src/services/`),
  workspace and shell composables, read-only `SchematicView`, inspector
  (properties and results), messages panel, sheet list, dialogs (unsaved,
  path, recent, about); M6 mock data and placeholder components removed.
  New dependencies (exact pins): `@tauri-apps/api` 2.13.0 (matches the
  `tauri` crate 2.13.0), `@tauri-apps/plugin-dialog` 2.8.4,
  `@tauri-apps/plugin-opener` 2.7.3, dev `@playwright/test` 1.65.0 (MIT /
  Apache-2.0). EngineeringUI: `bindQuasarIcons` (SVG icons inside Quasar
  components; the select arrow showed as the text `arrow_drop_down`).
- Shell: Rust crates `tauri-plugin-dialog`, `tauri-plugin-opener`,
  `tauri-plugin-single-instance` (2.x); window = the Vue app; capability
  limited to the backend commands, title, destroy, focus, open/save dialogs
  and two documentation URLs; M5 PoC page moved to `modern/public/sidecar-poc/`.
- D7 (analysis changes the drawing and the undo stack): resolved in the
  modern app; the run works on a copy and records an undo entry only when
  the run's settings change (M4 behaviour), node markers are an overlay.
- Environment note: Node 24.22.3 through `pixi exec --spec nodejs=24` (the
  machine has Node 22.22.1).

### Results against the M9 acceptance criteria

| Criterion | Result |
| --- | --- |
| Playwright workflows against the real backend, open → analyse → export on all sample projects | `npm run e2e`: 6 tests pass in about 35 s (Chromium, headless). Each sample (`sample`, `kerala_inspectorate_sample`, `voltage_test`) is opened through the open dialog, analysed from the ribbon with the baseline `pf_bal` settings (set through the backend: the analysis settings dialog is M12), exported (drawing PDF, report HTML + PDF, network JSON), saved as and saved (`.bak` kept). Further tests: node results and message selection, unsaved guard (cancel, discard), undo/redo from the ribbon, two documents, open error, help and about |
| Results shown equal baseline values | Every numeric result field of every element with results, read from the inspector after selecting the element on the drawing: 186 values (68 + 59 + 59) equal `tests/baseline/<project>/pf_bal/results.json` within the display rounding (`decimal` places of the field) |
| Packaged build on Windows and Linux | Linux: `pixi run -e bundle bundle-backend`, then `npm run tauri:build` (3 min 27 s, release) → `GElectrical_0.1.0_amd64.deb` 371.9 MiB (M5: 371 MiB). Windows: built and installed locally on 2026-11-30, see [Packaged Windows checks](#packaged-windows-checks-2026-11-30-master-4b8035b-windows-11) |

### Packaged Linux checks (unpacked `.deb`, desktop session, AMD Ryzen 7 7445HS)

| Check | Result |
| --- | --- |
| M5 autorun (`GELECTRICAL_POC_AUTORUN=1`): the Vue window redirects to the PoC page, which opens, analyses twice, exports and exits | Exit 0 in 11.2 s; all steps `ok` (first response 1.0 s, analysis 3.2 s / 1.6 s, report 3.1 s) |
| `.gepro` on the command line (A03), relative path | Opened in the window (`project.open` in the backend log) |
| Second launch with another file (single instance) | Second process exits 0; the running window opens the file; both files in `recent.json` |
| Shell terminated (SIGTERM) | Shell and backend gone, no orphan process |

### Packaged Windows checks (2026-11-30, `master` 4b8035b, Windows 11)

Environment: pixi 0.85.0 (as CI; pixi 0.81 re-solves `pixi.lock` because it
records virtual packages differently), Node 24.20.0, Rust 1.99.0.

| Check | Result |
| --- | --- |
| `pixi run -e bundle bundle-backend --weasyprint-dir …` | Passes; sidecar 914.3 MB counted, 2422 files (CI: 919.9 MB, 2423); import check 13.68 s. WeasyPrint 70.0 from `weasyprint-windows-onedir.zip`, SHA-256 `ab1151f2…7d53` (same as CI). PyInstaller repeats the `mkl_rt.dll`/`impi.dll` warnings already seen in CI |
| `pixi run sidecar-smoke` (frozen backend, WeasyPrint executable) | OK, 2 runs: ready 4.56 / 3.47 s, open 0.06 / 0.05 s, analysis 9.41 / 8.38 s then 4.52 / 4.67 s, report 6.86 / 8.71 s, drawing 0.18 / 0.17 s; orphan exit 0.45 s. About twice the CI runner's times |
| `npm run tauri:build:windows` | `GElectrical_0.1.0_x64-setup.exe` (NSIS) 216.57 MiB (CI: 218.25 MiB); release build 2 min 27 s |
| Install (owner, by hand) | Installed to `C:\Program Files\GElectrical` (per-machine) |
| File dialogs (open, save, save as) | Work (owner check) |
| `.gepro` passed by Windows "Open with" (command line, A03) | Opens (owner check) |
| Second instance with another file | Opens in the running window (owner check) |
| Window close guard with unsaved changes | Asks before closing (owner check) |
| `.gepro` file association | Not registered: no `bundle.fileAssociations` in the Tauri configuration; registry has no `.gepro` class. Expected: association is G04, milestone M14 |

### Other checks

| Check | Result |
| --- | --- |
| `pixi run -e test test-services` | 81 passed (77 before; new: scene ids/codes equal `drawing.sheet`, overlay only with current results, recent list order, persistence, corrupt file) |
| `npm run check` | Passes: Prettier, boundary, licences, tool tests, `vue-tsc`, EngineeringUI 195 tests (unit + every story with axe, light and dark), app 17 tests, library and app builds |
| `cargo check` (`modern/src-tauri/`) | Passes |
| Hand check in the browser (`npm run dev`) | Open through the path prompt, sheets, analysis progress in the status bar, diagnostics and rules-check messages, selection, inspector results; found and fixed: selection lost under pointer capture, `[object Object]` for curve fields and time-series results, the select arrow ligature text, a fast export finishing before its job registered (events and replies travel separately) |

### Not run or not verified

- `tauri:dev`; `npm run e2e` on Windows.
- Native-only features on a packaged build: overwrite confirmation and the
  folder dialog, drag-and-drop of files onto the window, opening the
  documentation URL through the opener (Linux and Windows); file dialogs and
  the window close guard on Linux. File dialogs, second instance and the
  close guard pass on Windows (above).
- WebKit (WebKitGTK/WKWebView) runs of the Playwright workflows (Chromium only).
- `pixi run smoke`, regression baselines (no engine change).

## 2026-11-30 — M10 schematic editing parity (branch `feat/m10-schematic-editing`)

Status: **implemented; browser workflows verified on Windows 11 (Chromium);
packaged desktop build not rebuilt.** Branched from `master` at `c4c2dd1`.
Nothing committed at the time of this entry.

- Scope: [plan M10](implementation-plan.md#m10--schematic-editing-parity),
  rows B01–B25, A14, A16; decisions in
  [ADR 0022](../decisions/0022-schematic-editing.md) (owner choices
  2026-11-30: drag moves the dragged element only, `Ctrl+Shift+N` for a new
  sheet, field editing before M11, OS clipboard plugin, B26 stays in M12);
  layout in [schematic editor §8](../architecture/schematic-editor.md#8-m10-editor-current).
- Backend (additive): query `drawing.floating_scene` (insert/paste preview
  from the engine's `ElementGroup`), `drawing.paste` `orientation`, runtime
  method `catalog.icons`; with insert-time `fields`, `drawing.insert` now
  updates the symbol before taking the attachment port (only affects inserts
  with fields, a new parameter path; legacy GTK and file loading unchanged).
  Method table and schemas regenerated. No engine module changed, so
  `pixi run smoke` and the regression baselines were not rerun.
- Frontend: editor view (`SchematicView.vue`), tools and snapping
  (`schematic/tools.ts`), editing composable (`useEditor.ts`), palette,
  sheet list with add/delete/reorder, editable inspector (element, insert
  and sheet fields), renumber, link-references and shortcuts dialogs, ribbon
  tab *Drawing*. The workspace reload keeps the shown scene until the new one
  arrives and drops out-of-order reloads. New dependency (exact pin):
  `@tauri-apps/plugin-clipboard-manager` 2.5.0 (MIT/Apache-2.0); Rust crate
  `tauri-plugin-clipboard-manager` 2.x with the `allow-read-text` and
  `allow-write-text` permissions only. EngineeringUI: six icons (wire,
  rotate, group, ungroup, keyboard, renumber).
- Environment: pixi 0.85.0, Node 24.20.0, Playwright 1.65.0 (Chromium
  headless shell), Rust 1.99.0, Windows 11.

### Results against the M10 acceptance criteria

| Criterion | Result |
| --- | --- |
| Each row Done with Playwright coverage | `modern/e2e/editing.spec.ts`, 7 workflows on the real backend: scripted sequence on `sample.gepro` (palette insert, `C`, `R`, wire from a port, ribbon wire with grid points, T-connection on a port with a junction dot, wire finished by double click, drag move, `Shift`+arrow moves, copy/`Ctrl+V` paste with `R`, rotate, delete by keyboard selection, click/Shift+click and `Ctrl+G`, undo/redo); palette search and advanced mode; busbar insert-time ports, width edit and a rejected value; text element, label update, out-of-service colour; sheets (title block edit shown in the frame, new sheet copying fields, rename, reorder, delete, first sheet protected, undo); link references across sheets and renumber; selection (drag box, legacy two-click box, Shift toggle, `Ctrl+A`, Escape, right click), zoom steps, view kept per sheet, shortcuts window; edit and refused paste of a non-GElectrical clipboard text. Status per row in the [feature inventory](feature-inventory.md): Done or Changed (B08, B10, B12, B15, B18 with the reasons); B19 In progress (project-wide title fields with A10, M11) |
| Connectivity after scripted edits equals the legacy engine | The scripted workflow records the 14 commands the shell sent; they equal `tests/schematic/m10_scenario.json`. `tests/services/test_schematic_replay.py::test_m10_editor_commands_give_legacy_connectivity` replays them through the services and through a legacy `ProjectModel` driven like `gtk/view/drawing.py` (paste and grouping added to the driver): equal node sets, 21 nodes, a T-node of three new elements, the deleted load gone. The M7 scenario still passes |
| Undo/redo labels and granularity | After every action the workflows check the last undo label and the entry count (one per command): `Insert element(s) at None`, `Add draw element at '<n>'`, `Move element(s)`, `Rotate element`, `Delete draw elements at '[12]'`, `Modify '<code>' field  of '<name>' element`, `Update page field`, `Add page at <n>`, `Reorder tab - from 1 to 0`, `Remove page at 1`, `Link reference CR1`, `Renumber Elements - All`; a rejected field value adds no entry. `tests/services/test_undo_labels.py` unchanged and passing |
| Clipboard uses the safe payload | Copy writes the `drawing.copy` JSON (`gelectrical-elements`, version 1) to the clipboard; paste sends it to `drawing.paste`/`drawing.floating_scene`, where Python validates it; a non-payload text is refused (`No valid data in clipboard`, workflow) |

### Checks run

| Check | Result |
| --- | --- |
| `pixi run --locked -e test test-services` | 90 passed (81 before; new: floating scene equals the inserted element for four code/orientation/port cases, clipboard floating scene and paste orientation, validation and busbar insert-time ports, palette icons, M10 scenario coverage and connectivity replay) |
| `npm run check` | Passes: Prettier, boundary, licences, tool tests, `vue-tsc`, EngineeringUI 195 tests (unit + every story with axe, light and dark), app 27 tests (new: tool helpers, editable inspector through `drawing.set_fields`, palette and sheet properties), library and app builds |
| `npm run build-storybook` | Passes |
| `npm run e2e` | 13 passed in 1.5 min (6 M9 workflows, 7 M10 workflows). The M9 workflow now picks sheets from the drawing's sheet tabs (the sheet list moved behind the left panel's *Sheets* tab) |
| `cargo check` (`modern/src-tauri/`) | Passes with the clipboard plugin |
| Hand check in the browser (`npm run dev`, Windows) | Palette with icons, floating model following the pointer, insert, `R` on a busbar, insert-time `#P(T)` changing the preview, sheet properties, *Drawing* ribbon in the dark theme |

### Not run or not verified

- Packaged desktop build (`tauri:build`) and the clipboard plugin in the
  Tauri window (copy/paste between the desktop app and other applications,
  including the legacy GTK app); `Ctrl+W` and `Ctrl+N` reach the window only
  in the desktop app (the browser keeps them; workflows use the ribbon).
- Linux and macOS runs of the new workflows; WebKit runs.
- Large-sheet editing performance (the M7 measurement covered display only).
- `pixi run smoke`, regression baselines (no engine change).

## 2026-11-30 — M11 properties, databases, load profiles and protection (branch `feat/m11-properties-data`)

Status: **implemented; services, Vitest, Storybook and browser workflows
verified on Linux (Chromium); packaged desktop build not rebuilt.** Branched
from `master` at `53cf519`. Nothing committed at the time of this entry.

- Scope: [plan M11](implementation-plan.md#m11--properties-databases-load-profiles-and-protection),
  rows A10–A13, C01–C04, C07–C10, D01–D07, E13, E14 (and B19's project-wide
  title fields); decisions in
  [ADR 0023](../decisions/0023-properties-settings-protection.md).
- Backend (additive): queries `drawing.selection`, `protection.coordination`,
  `protection.curve_field`, `protection.export_settings`,
  `loadprofiles.library`; command `protection.load_curve_file`; parameters
  `library.apply(uids)`, `protection.set_parameters(source)` (which now also
  applies parameter default values like the legacy field view);
  `FieldSchema.graph_options`; tooltips and messages as plain text; a
  `graph` field with a selection list (load profile) is editable while
  inactive (legacy behaviour); program settings apply the drawing, report
  and report graph fonts and report unavailable fonts. Method table and
  schemas regenerated. No engine module changed (`gelectrical/` untouched),
  so `pixi run smoke` and the regression baselines were not rerun.
- Frontend: `useProperties.ts`; inspector with graph previews
  (`FieldPreview.vue`), multiple selection and *Load from database…*;
  dialogs `FieldPagesDialog` (project settings), `SettingsDialog` (program
  settings and theme), `DatabaseDialog`, `CurveFieldDialog`,
  `LoadProfileDialog`, `CoordinationDialog` (chart dialogs as async
  components); ribbon groups *Home › Project* and *Analysis › Protection*;
  `charts.ts` presentation mapping. EngineeringUI: property inspector option
  objects, path fields, click-to-edit messages, `field-after` slot; number
  input keeps a full selection when focus shows the raw value (found by the
  workflows: Tab or select-all then typing appended to the raw text). No new
  dependencies.
- Environment: pixi 0.85.0, Node 24.21.0, Playwright 1.65.0 (Chromium
  headless shell), Linux 7.0 (Ubuntu desktop).

### Results against the M11 acceptance criteria

| Criterion | Result |
| --- | --- |
| Schema-driven inspector reproduces field behaviour for every element type (generated test across the registry) | `tests/services/test_properties.py::test_field_behaviour_matches_legacy_for_every_element_type`, one case per placeable element type (30, advanced elements included): the element placed through `drawing.insert` equals an element placed by the legacy drawing model; then each selection field is stepped through up to four alternative values with `drawing.set_fields` and with the legacy field view path (`set_text_field_value`, `apply_alter_values`); values, enabled and read-only states and selection lists from `drawing.element` equal the legacy fields after every step. Cable parameters (E13, E14) follow field changes the same way |
| Database application equals legacy field results | `tests/services/test_undo_labels.py`: `library_apply` (existing) and new `library_apply_multiple` give the same document, label and one entry as the legacy database view; workflow applies a `cable_iec.csv` item from the dialog |
| Protection coordination datasets equal baseline curves | `test_coordination_equals_engine_dataset` on `sample.gepro` and `cov_radial_lv.gepro`: graph models, roles and element order of `protection.coordination` equal `coordination.project_dataset` (which `tests/test_coordination_legacy.py` checks against the GTK dialog), tabs in legacy order. The view plots them with the M8 mapping |

Other evidence: undo labels of the properties dialog curve edit, curve file
load and load profile choice equal the legacy ones (three new label cases);
settings spreadsheet columns equal the coordination tabs; rejected curve
files (`Wrong data file selected. Data not loaded.`, unreadable JSON);
project settings validation and the title block showing project fields;
font fall-back and the test settings store leaving the style untouched.

### Checks run

| Check | Result |
| --- | --- |
| `pixi run -e test test-services` | 139 passed (90 before; new: 45 in `test_properties.py`, 3 undo label cases, 2 set-up label cases) |
| `npm run check` | Passes: Prettier, boundary, licences, tool tests, `vue-tsc`, EngineeringUI 199 tests (unit + every story with axe, light and dark; new option/path/click-to-edit story and tests, number input selection test), app 27 tests, library and app builds |
| `npm run build-storybook` | Passes |
| `npm run e2e` | 18 passed (6 M9, 7 M10, 5 new M11 workflows in `modern/e2e/properties.spec.ts`); the M10 command recorder ignores the new read query `drawing.selection` |
| Hand check in the browser (Vite dev server, Linux) | Project settings apply, load profile editor with library import, load profile choice with preview, coordination view (all elements of `sample.gepro`, parameter change), database dialog search and apply, curve field dialog, program settings pages, multiple selection edit with arithmetic entry |

### Not run or not verified

- Packaged desktop build (`tauri:build`) and the native dialogs for the
  curve file and the settings spreadsheet; opening the user library folder
  in the desktop app (the browser workflow only shows the path).
- Windows and macOS runs; WebKit runs; dark theme of the new dialogs by
  eye (stories of the changed EngineeringUI components pass axe in both
  themes).
- Selection list images (C01 stays In progress).
- `pixi run smoke`, regression baselines (no engine change).
- Owner approval of the rows marked Changed (A11, A13, C02, C04).

## 2026-11-30 — M12 analysis, results, messages, rules check and reports (branch `feat/m12-analysis-reports`)

Status: **implemented; services, Vitest, Storybook and browser workflows
verified on Linux (Chromium); packaged desktop build not rebuilt.** Branched
from `master` at `98138f5`. Committed on the branch with this entry.

- Scope: [plan M12](implementation-plan.md#m12--analysis-results-messages-rules-check-and-reports),
  rows C05, C06, E01–E12, F01–F07, B26; decisions in
  [ADR 0024](../decisions/0024-analysis-results-reports.md).
- Backend (additive): query `analysis.settings`; job `export.print_pdf`;
  `analysis.start(export_folder)` and the `export` setting (stored as
  `export_results`); a completed run with export on writes the legacy export
  folder; `ResultField.graph_options`; `Message.node_uids`; analysis summary
  `export`. `json_safe` now turns ranges into lists (time steps of
  time-series results were sent as the text `range(0, 24)`). Method table
  and schemas regenerated. No engine module changed (`gelectrical/`
  untouched), so `pixi run smoke` and the regression baselines were not
  rerun.
- Frontend: `AnalysisDialog.vue` (F5), rules check as its own command
  again (M9 ran it with every analysis), *Clear results*, *Print* (Ctrl+P),
  `ResultGraph.vue` in the inspector results, message selection with the
  elements at message nodes in the warning colour (`SchematicView`
  `highlight`). Tauri capability: `opener:allow-open-path` limited to
  `$TEMP/gelectrical-print/*`. EngineeringUI: `print` and `eraser` icons.
  No new dependencies.
- Environment: pixi 0.85.0, Node 24.21.0, Playwright 1.65.0 (Chromium
  headless shell), Linux 7.0 (Ubuntu desktop).

### Results against the M12 acceptance criteria

| Criterion | Result |
| --- | --- |
| Report PDF content parity (text extraction diff and visual review) | `test_report_text_equals_baseline`: the report exported with `export.report` after a run in the baseline file-settings mode equals `report.txt` on all 9 projects with a report. Only difference allowed: the Simulation settings listed in the report that the run itself stored (the baseline capture ran without the dialog). `report.pdf` is written each time. Visual review of the PDF: not done |
| Drawing PDF visual diff within threshold | `test_drawing_pdf_sheets_equal_baseline` on all 17 projects: the PDF has one page per sheet; for completed runs the sheets of the analysed copy that the PDF is drawn from, rasterized in a process isolated like the baseline capture, differ from `drawing_*.png` by at most `HEADLESS_CAIRO_TEXT_PIXEL_FRACTION` (unchanged). Without the isolation the user's fontconfig file changed the text raster (1.0–1.7 % on the sample projects) |
| Rules-check messages equal baseline | `test_analysis_baseline.py` (unchanged, rules check through the services) passes on every project; the workflows run *Rules check* from the ribbon and show the baseline messages |
| Export folder contents equal legacy set | `test_analysis_export_folder_holds_the_legacy_files` and the workflow `a run with export writes the analysis export folder`: `network.html`, `graph.html`, `network.json`, `report.html`, `report.css`, `report.pdf`, `drawing.pdf`; nothing exported after critical diagnostics |

Other evidence: dialog values and storage with the legacy label *Update
analysis settings*; time-series result graphs carry their graph options and
draw in the inspector; message `node_uids` equal the members of the message
nodes; clearing results changes no revision, undo entry or unsaved mark;
impedance results follow *Display short circuit impedance values* (E08);
print PDF in the print folder and the notification in the browser.

### Checks run

| Check | Result |
| --- | --- |
| `pixi run -e test test-services` | 175 passed (139 before; new: 36 in `test_analysis_reports.py`) |
| `npm run check` | Passes: Prettier, boundary, licences, tool tests, `vue-tsc`, EngineeringUI 199 tests, app 29 tests (new `charts.spec.ts`), library and app builds |
| `npm run build-storybook` | Passes |
| `npm run e2e` | 24 passed (6 M9 updated for the dialog and the rules-check command, 7 M10, 5 M11, 6 new M12 workflows in `modern/e2e/analysis.spec.ts`) |
| `cargo check` in `modern/src-tauri/` | Passes with the new capability |

### Not run or not verified

- Packaged desktop build: printing through the system viewer, the folder
  chooser of the analysis dialog and the opener scope on Windows and Linux.
- Hand check in the browser of the new dialog and result graphs by eye,
  both themes.
- Visual review of the report PDF; rasterizing the drawing PDF itself (no
  PDF renderer in the test environment).
- `pixi run smoke`, regression baselines (no engine change).
- Owner approval of E10 *Changed* (clearing results is no longer an undo
  entry).
- Known gap from M11: opening a user library folder with
  `opener:openPath` in the desktop app has no capability yet.

## 2026-11-30 — M13 MCP server (branch `feat/m13-mcp-server`)

Status: **implemented; services, MCP, Vitest, Storybook build, browser
workflows and the frozen sidecar verified on Linux; packaged desktop app not
rebuilt, Windows not run.** Branched from `master` at `ce27a9c`. Committed
on the branch with this entry.

- Scope: [plan M13](implementation-plan.md#m13--mcp-server); decisions in
  [ADR 0025](../decisions/0025-mcp-server-implementation.md);
  architecture in [MCP](../architecture/mcp.md) (now *current*).
- Dependencies: `mcp` 2.3.0 (MIT) and `uvicorn` 0.55.0 (BSD) from
  conda-forge (`pixi.toml`, `pixi.lock`); starlette 1.10.0, pydantic 2.14.4,
  anyio and httpx2 come with them. The SDK is imported only when the
  listener starts. `requirements.txt` / `setup.py` not changed: they pin the
  legacy GTK packaging, which does not include the modern backend.
- Backend (additive): `modern/backend/mcp/` (listener, 18 tools, skills,
  `mcp.json` settings), runtime methods `mcp.status`, `mcp.configure`,
  `mcp.start`, `mcp.stop`, `mcp.refresh_skills`, `mcp.open_skills_folder`;
  `changed` events carry an optional `label`; `source` passed through
  `project.new`, `project.open` and saves; `Session.document_epoch`;
  `Runtime.close` stops the listener. Skills `gelectrical-modelling` (with
  `references/elements`) and `rules-check-interpretation` in
  `modern/backend/data/skills/generic/`. Method table and `Event.json`
  regenerated. No engine module changed (`gelectrical/` untouched), so
  `pixi run smoke` and the regression baselines were not rerun.
- Frontend: Assistant ribbon tab (start/stop, MCP settings, AI changes),
  `McpDialog.vue`, `AiChangesPanel.vue` as a tab of the bottom panel,
  `useMcp.ts`, status bar item. No new npm dependencies.
- Sidecar: spec bundles the SDK, uvicorn and the skills data.
- Environment: pixi 0.85.0, Node 24.21.0, Playwright 1.65.0 (Chromium
  headless shell), Linux 7.0 (Ubuntu desktop).

### Results against the M13 acceptance criteria

| Criterion | Result |
| --- | --- |
| SDK client tests for every tool | `tests/services/test_mcp.py` (21 tests) calls all 18 tools through the official SDK client over Streamable HTTP, plus listener policies (off and read only by default, token, Host, Origin, settings locked while running, generation refuses queued calls of a stopped listener, `Runtime.close` stops it), read-only access hiding write tools, legacy `initialize` handshake, structured errors, skills as resources and user libraries |
| Atomic batch | A failing op (unknown ref, invalid value) leaves revision, document and events unchanged; `preview` reports the change set and rolls back; `batch` across `edit_drawing`, `edit_load_profiles` and `set_project_settings` is one revision and one undo entry with shared refs |
| Desktop receives events | `changed` events with `source: "mcp"` and the undo label (`AI: Edit drawing (5 operations)`); stale `if_revision` rejected after a desktop edit; MCP acts on the activated session. Workflow `modern/e2e/mcp.spec.ts`: the user enables and starts the server in the UI, a JSON-RPC `tools/call` edits the drawing, the drawing and the AI changes tab update, one undo removes the call |
| Schema budget test | `tools/list` of read-write access: 8,896 characters of compact JSON (budget 9,000); snapshot `tests/services/mcp_tools.json` |
| Assistant script builds `voltage_test` from scratch and reproduces its baseline | `test_assistant_builds_voltage_test_and_reproduces_baseline`: one `batch` (project settings, load profiles, 13 inserts and the load profile choices) in an empty project, no unconnected ports, `run_analysis` in the `pf_bal` mode with rules check; element and node results equal `tests/baseline/sample__voltage_test/pf_bal` with the documented tolerances (unchanged) and the rules-check messages equal `rules.json` |

### Checks run

| Check | Result |
| --- | --- |
| `pixi run -e test test-services` | 196 passed (175 before; new: 21 in `test_mcp.py`) |
| `npm run check` | Passes: Prettier, boundary, licences, tool tests, `vue-tsc`, EngineeringUI 199 tests, app tests (4 new in `App.spec.ts`), library and app builds |
| `npm run build-storybook` | Passes |
| `npm run e2e` | 25 passed (24 before; new `mcp.spec.ts`) |
| `pixi run -e bundle bundle-backend` | Passes; sidecar 558.3 MB counted, 2136 files; import check 2.93 s |
| `tools/sidecar_smoke.py --backend …/gelectrical-backend` | OK (ready 2.31 s / 1.17 s, orphan check passes) |
| Frozen sidecar MCP check (ad hoc script) | `mcp.configure` and `mcp.start` over JSON Lines, SDK client lists 18 tools, reads a skill and runs the analysis of `voltage_test` with rules check through MCP |

### Not run or not verified

- Packaged desktop app (`npm run tauri:build`), Windows and macOS; `cargo
  check` (no Rust change).
- Opening the user skill folder from the packaged app: the opener
  capability allows only the print folder (same gap as the M11 library
  folder).
- Hand check of the MCP dialog and AI changes panel by eye in both themes.
- Real assistant clients (Claude Desktop, Claude Code, others) against the
  listener; the tests use the official SDK client and raw JSON-RPC.
- `pixi run smoke`, regression baselines (no engine change).
- Owner review of the tool surface, skill content and the `AI: ` undo label
  prefix.

## 2026-11-30 — Owner review: fonts, link dialog drawing, selection images (branch `feat/owner-review-fonts-links-images`)

Status: **implemented; engine, regression baseline, services, smoke,
Vitest, Storybook build and browser workflows run on Linux; packaged builds
not rebuilt.** Branched from `master` at `cad970c` (after PR #42). Committed
on the branch with this entry.

- Owner decisions (2026-11-30): A09, A13, B08, B10, B12, B18, C02, C04
  approved as implemented; E10 approved (*Clear results* clears the node
  markers); A11, B15, C01 implemented as below; decisions in
  [ADR 0026](../decisions/0026-owner-review-fonts-links-images.md).
- A11 / G05: `gelectrical/fonts/` with osifont (upstream `2e9aa86`,
  GPL-3.0 with font exception) and Iosevka 32.5.0 Regular/Bold subsets (OFL
  1.1), registered per process by `gelectrical/core/fonts.py` (fontconfig,
  Windows GDI, Matplotlib) from the backend runtime and the legacy launcher;
  report stylesheet `@font-face` rules (allowed by the report URL fetcher);
  frontend `@font-face`. Defaults: report and report graph fonts Iosevka
  (were `monospace`), drawing font osifont. `settings.get` adds
  `font_families` and `bundled_fonts`; EngineeringUI inspector font fields
  (family list and size) with `font-families`.
- B15: link dialog with the drawing of the sheet in view
  (`SheetPreview.vue`); targets toggle on the drawing or in the list.
- C01: `catalog.images`; inspector selection lists show images with
  `images`.
- Packaging: sidecar spec, `pyinstaller_spec.spec` and `MANIFEST.in`
  include the fonts. Method table regenerated; no DTO schema change.

### Checks run

| Check | Result |
| --- | --- |
| `xvfb-run -a pixi run -e test test` | 541 passed, 13 skipped (engine, regression baseline unchanged, services, MCP; new `tests/engine/test_fonts.py` 4 and `tests/services/test_fonts_images.py` 3) |
| `xvfb-run -a pixi run smoke` | 3/3 projects passed |
| `npm run check` | Passes; EngineeringUI 204 tests (new font field, images, font values), app 33 tests |
| `npm run build-storybook` | Passes (new stories *FontsAndSelectionImages*, light and dark) |
| `npm run e2e` | 25 passed, 1 failed: `editing.spec.ts` *palette search, advanced mode, insert-time properties and busbar ports* fails only after `analysis.spec.ts` in the same run (busbar port spacing 96 instead of 128); the same order fails on `master` without this branch's changes, and the test passes alone (3 of 3). New workflow *font chooser … and selection list images* and the updated link workflow pass |

### Not run or not verified

- Sidecar rebuild and packaged app; font registration on Windows (GDI) and
  macOS; the frontend `@font-face` in the Tauri window.
- Investigation of the order-dependent busbar workflow failure (pre-existing).
- Visual check of the dialogs by eye in both themes.

## 2026-12-01 — M14 distribution and interface font (branch `feat/m14-distribution`)

Status: **in progress; packages built and checked on Linux (local machine),
release workflow not yet run on GitHub, Windows and macOS not built.**
Branched from `master` at `7af369b` (after PR #43). Committed on the branch with this entry.

- Interface font (owner request): program setting `interface_font` (font
  field, empty by default = system font). `settings.get` adds
  `interface_font` (`{family, size}`; an unavailable family falls back to
  the system font with a warning). EngineeringUI font fields take
  `font-defaults` (code → caption of the no-family entry); the Settings
  dialog lists *System font* first. The window applies it through the theme
  (`setFonts`, points × 4/3 to CSS pixels; EngineeringUI accepts 10–30 px).
  The legacy GTK settings dialog shows the field but ignores it.
- M14 ([ADR 0027](../decisions/0027-distribution.md), proposed): version
  2.0.0; `.gepro` file association (`application/x-gelectrical-project`)
  and `packaging/linux/` desktop, MIME and metainfo files; macOS
  `RunEvent::Opened` into the open queue; `icon.icns`; release workflow
  `.github/workflows/release.yml`; AppImage through
  `modern/bundle_appimage.py`; Snap `snapcraft.yaml` from the `.deb` (legacy
  snap moved to `packaging/legacy/`); Flatpak `packaging/flathub/`; Cargo
  features `flatpak-portal` and `custom-protocol` (dialog plugin GTK by
  default); `open_local` replaces the opener path scope; the frozen sidecar
  starts without `LD_LIBRARY_PATH`/`LD_PRELOAD`.
- AppImage cause (M5 failure): linuxdeploy deploys dependencies of every
  ELF file in the AppDir, including the sidecar; it copied host BLAS,
  LAPACK and gfortran and stopped at
  `ERROR: Could not find dependency: libcblas.so.3` (the sidecar's own
  library, found through its loader path only). A `.deb` build also leaves
  the sidecar in `target/release/backend`, which the AppImage bundler picks
  up even with a configuration without it.

### Checks run

| Check | Result |
| --- | --- |
| `xvfb-run -a pixi run -e test test` | 543 passed, 13 skipped (regression baseline unchanged; new interface font tests 2) |
| `xvfb-run -a pixi run smoke` | 3/3 projects passed |
| `npm run check` | Passes; EngineeringUI 205 tests, app 33 |
| `npm run build-storybook` | Passes |
| `cargo test --lib`, `cargo clippy --lib` (`modern/src-tauri`) | 1 passed (`open_local` accepts folders and output files, refuses `.sh`, `.exe`, no extension, missing files); no clippy warnings |
| `pixi run -e bundle bundle-backend` | 559.1 MB, 2142 files; import check 2.18 s |
| `npm run tauri:build -- --bundles deb,appimage` | `.deb` 380 MiB (Installed-Size 1.05 GB); its desktop file has `%F` and the MIME type, MIME XML and metainfo installed. AppImage failed in linuxdeploy (cause above) |
| `python3 modern/bundle_appimage.py` | AppImage 272.5 MiB; default appimagetool from Tauri's cached linuxdeploy plugin works |
| AppImage autorun (`GELECTRICAL_POC_AUTORUN=1`, `dbus-run-session`, `xvfb-run`) | `ok: true`; frozen sidecar from the mounted AppImage, backend ready 1.7 s; open, analysis, report, drawing; no orphan backend |
| `appstreamcli validate --no-net`, `desktop-file-validate`, `xmllint` | Metainfo valid (3 pedantic notes); desktop file and MIME XML valid |
| `packaging/flathub/build-local.sh` | Flatpak built (GNOME 51; shell from source offline, 1037 Cargo and 373 npm sources); bundle 128 MiB. Built before the manifest got `strip: false`/`no-debuginfo` for the sidecar module and the PoC sample; not rebuilt after |
| Sidecar in the Flatpak runtime (`flatpak-builder --run`, `tools/sidecar_smoke.py`) | `--check-imports` passes; ready 1.65 s, analysis 3.07 s then 1.49 s, report 2.74 s, drawing 0.01 s |
| Flatpak window (`flatpak-builder --run`, isolated D-Bus) | Not verified: GTK aborted loading `image-missing.svg` through the glycin loader, which needs the Flatpak portal that the test session lacks. The legacy 1.1 Flatpak is installed on this machine, so the bundle was not installed |
| `npm run e2e` | 26 passed, including the extended font workflow (interface font chosen from the list, applied to the window as `--eui-font-family`/`--eui-font-size`, back to *System font*); the order-dependent busbar failure of the previous entry did not recur |

### Not run or not verified

- The release workflow on GitHub (Snap build, Flatpak job, Windows NSIS,
  macOS); Windows and macOS packages were not built.
- Clean-machine checks of any channel, `.deb` installation, double-click
  opening from a file manager, the Flatpak window and portals, the Snap.
- The interface font by eye in the Tauri window and both themes.
- Agreed installer size and start-time targets (owner).

## 2026-12-01 — Backend start time: lazy heavy imports and warm-up (branch `claude/vibrant-gagarin-6af6b7`)

Status: **implemented; measured on Windows 11 (development backend and
frozen sidecar).** Started from `master` 53cf519 on 2026-11-30, moved onto
`master` 3b93b63 (M11–M14) on 2026-12-01. Nothing committed at the time
of this entry.

- Trigger: under `npm run tauri:dev` on Windows the backend took about 14 s
  from *Backend starting* to its first answer. `python -X importtime` on the
  real start path (`modern.backend` → `Runtime` → `registry.load_services()`)
  showed 7.5 s of imports: pandapower 4.4 s (Matplotlib `pyplot` through
  `pandapower.plotting` 1.4 s, Numba, openpyxl, SciPy), pandas 0.9 s, SciPy
  `interpolate` 0.8 s (`elementmodel.switch` → `model.protection` →
  `core.interpolation`), networkx 0.8 s (`model.networkmodel`), and through
  `gelectrical.reports` pandas (`reports.tables`) and Matplotlib
  (`reports.graph`). On `master` 3b93b63 the bundled fonts (ADR 0026) added
  Matplotlib again: `Runtime.__init__` registered the fonts with
  Matplotlib's font manager and `SettingsStore.check_fonts` read its font
  list (0.7 s warm).
- Change (no engine code path or result changed, only where the imports
  run): `gelectrical/model/__init__.py` no longer imports `model.pandapower`;
  `ProjectModel.build_power_model` imports `PandaPowerModel` when it runs;
  networkx in the `NetworkModel` graph methods; `interp1d` in
  `core.interpolation` and `GraphModel.get_value_func`; pandas in the
  `reports.tables` functions; `GraphImage` in the load-profile part of
  `reports.export`. Fonts: `register_bundled_fonts(matplotlib=False)` at
  start-up (fontconfig and GDI as before), Matplotlib registered on first
  use (`GraphImage`, `system_font_families`, `installed_font_families`, the
  warm-up), registration per renderer under a lock; `check_fonts` reads
  Matplotlib's list only when a configured family is neither generic nor
  bundled (the defaults are osifont and Iosevka). With a failed Matplotlib
  registration the old check fell back to `monospace` for a bundled family;
  the new one keeps it (Cairo has it through fontconfig/GDI). ADR 0026
  amended. The start path now loads none of pandapower, pandas, Matplotlib,
  SciPy, networkx, Numba, openpyxl or WeasyPrint (checked in `sys.modules`
  after `session.list` and `project.open`).
- Warm-up: after the first response, `serve()` calls `Runtime.warm_up()`,
  which imports `WARM_UP_MODULES` (SciPy `interpolate`, networkx, pandas,
  `gelectrical.model.pandapower`, `gelectrical.reports.graph`) and registers
  the fonts with Matplotlib on a daemon thread (a shutdown does not wait for
  it; a job needing a module meanwhile waits on the import lock).
  `GELECTRICAL_WARM_UP=0` disables it.
- `tools/sidecar_smoke.py`: also times `runtime.info`/`project.state`, the
  first sheet's `drawing.scene` and `settings.get`, reads the warm-up time
  from the log, and `--idle SECONDS` waits after the open before the first
  analysis.

### Measurements (`tools/sidecar_smoke.py`, `sample.gepro`, Windows 11, 12 threads)

Development backend (`python -m modern.backend`), `master` 3b93b63 without
and with the change (the *before* runs use the same smoke script on an
extracted copy of `master`):

| Case | Ready (first response) | Open / scene | First `settings.get` | First analysis | Second analysis |
| --- | --- | --- | --- | --- | --- |
| Before, 3 runs | 8.76 / 7.87 / 7.98 s | 0.05–0.06 / 0.01–0.02 s | 0.001 s | 8.54 / 7.87 / 7.89 s | 4.40–4.53 s |
| After, analysis at once, 3 runs | 1.18 / 0.96 / 0.95 s | 0.06–0.07 / 0.02 s | 1.05 / 0.98 / 0.94 s | 14.65 / 14.42 / 13.87 s | 4.39–4.47 s |
| After, `--idle 15`, 2 runs | 0.95 / 0.96 s | 0.06 / 0.02 s | 0.93 / 0.95 s | 8.55 / 8.16 s | 4.53–4.95 s |

Warm-up 6.9–7.5 s. The first `settings.get` (sent right after the open,
while the warm-up runs) pays for Matplotlib's font manager (`font_families`
of ADR 0026). On `master` 53cf519 (before M11–M14) with the same change:
ready 0.91–0.95 s (before 7.74–7.91 s, and 19.86 s on the first start of a
new pixi environment); with `GELECTRICAL_WARM_UP=0` the first analysis
after a 15 s idle stayed at 15.1–16.1 s, with the warm-up 8.0–8.9 s.

Frozen sidecar (`pixi run --locked -e bundle bundle-backend --weasyprint-dir …`,
926.5 MB, 2542 files, import check 9.92 s; then
`tools/sidecar_smoke.py --backend … --weasyprint …`):

| Case | Ready | Open / scene | First `settings.get` | First analysis | Second analysis | Warm-up |
| --- | --- | --- | --- | --- | --- | --- |
| Before (`master` 4b8035b build, 2026-11-30 packaged Windows checks) | 4.56 / 3.47 s | 0.06 / 0.05 s | — | 9.41 / 8.38 s | 4.52 / 4.67 s | — |
| After (`master` 53cf519 + change), analysis at once, 3 runs | 0.56 / 0.62 / 0.61 s | 0.06 / 0.02 s | — | 15.93 / 10.89 / 11.04 s | 4.28–5.10 s | 7.17 / 3.06 / 3.12 s |
| After (`master` 3b93b63 + change), analysis at once, 3 runs | 0.65 / 0.59 / 0.58 s | 0.06 / 0.02 s | 3.33 / 0.66 / 0.66 s | 9.66 / 10.06 / 9.96 s | 4.31–4.37 s | 4.14 / 3.03 / 3.04 s |
| After (`master` 3b93b63 + change), `--idle 15`, 2 runs | 0.59 / 0.58 s | 0.06 / 0.02 s | 2.62 / 0.67 s | 14.74 / 8.92 s | 4.38 / 4.83 s | 3.34 / 2.97 s |

The 2.6–3.3 s first `settings.get` is Matplotlib building its font cache
on the first start of a set (fresh `MPLCONFIGDIR` contents); later starts
take 0.66 s. The 14.74 s first analysis of the idle set is not explained
(the next start took 8.92 s); not investigated. The frozen *before* row is
the earlier build; `master` 3b93b63 was not built without the change.
Orphan check: the backend exited 0.11 s after its parent was killed.

Against [packaging §6](../architecture/packaging.md#6-startup-performance-targets-to-confirm-in-m5):
backend ready < 3 s cold and < 1.5 s warm is met on Windows (0.6 s frozen,
1.0 s development). Counting the first `settings.get`, which the window
sends at start-up, the development backend is ready for the window in
about 2 s and the frozen sidecar in about 1.3 s (warm). The first analysis
(< 10 s cold) is met once the warm-up has finished; the warm second
analysis (4.3–5.0 s against < 3 s) is unchanged and still misses.

### Checks run

| Check | Result |
| --- | --- |
| Before/after headless capture (`tools/baseline/capture.py --headless`, `master` 53cf519 extracted to a temporary folder, then the change; all `sample_files/` and `tests/projects/`) | Identical JSON apart from the checkout path in captured traceback frames (`status.json`) and `environment.json` (`pixi_lock_sha256` absent in the extracted copy). `sample__voltage_test/drawing_0.png` differs by 177 bytes, and also between two captures of the unchanged `master` code (raster noise; the baseline compares PNGs with a pixel threshold) |
| `pixi run --locked -e test pytest tests` (`master` 3b93b63 + change) | 531 passed, 14 skipped, 11 failed (on 53cf519 + change: 429 passed, the same 11 failed). The failures also occur on unchanged `master` in this environment: 10 baseline cases (`cov_advanced`, `cov_impedance`, `cov_radial_lv`, `cov_trafo3w`, `cov_xward`, GTK and headless) whose only differences are traceback frames keeping the Windows checkout path instead of `<ROOT>` (`capture.py` replaces the backslash form of `ROOT`, the frames use forward slashes), and `test_symbols_extents.py::test_cairo_extents_within_one_grid_unit_of_pango` (Windows Pango metrics). Engine, service (MCP, fonts, properties, reports) and schematic tests pass |
| `python -X importtime` start probe | Ready 0.91–0.95 s in process, open 0.05 s, no heavy module in `sys.modules` (`master` 3b93b63: 1.66 s with Matplotlib) |
| `pixi run --locked smoke` (GTK window, 53cf519 + change) | 3/3 sample projects pass (diagnostics, power flow, short circuits, rules check, JSON, report HTML/PDF, drawing PDF) |

### Not run or not verified

- `pixi run smoke` and the separate before/after capture on `master`
  3b93b63 (the full pytest run there includes the GTK and headless
  baselines); `npm run tauri:dev` and the packaged Tauri app by hand; Linux
  and macOS timings (the CI `sidecar` workflow runs the extended smoke
  script).
- Moving `font_families` out of `settings.get` (for example a separate
  query when the settings dialog opens) would take the remaining 0.7–1 s
  off the window's start; that is a protocol change to ADR 0026. Owner
  decision 2026-12-01: keep `font_families` in `settings.get`.
- The Windows path normalisation in `tools/baseline/capture.py` and the
  Pango extents test are not fixed here (pre-existing, unrelated).

## 2026-12-01 — M14 deferred; A18 notifications and A21 panel toggles (branch `claude/check-continue-plan-0c3546`)

Status: **implemented; checked on Windows 11 (Chromium workflows on the
development backend).** Started from `master` 7a48837. Nothing committed at
the time of this entry.

- Owner decision 2026-12-01: the remaining M14 packaging work (Windows NSIS
  2.0.0 build and file-association check, clean-machine checks, first
  release run, Flathub, size and start-time targets) is taken up last, after
  the application has stabilised. A local Windows sidecar build was started
  and stopped before it finished; no package was produced.
- A18 (status/info bar messages): the shell already used the EngineeringUI
  notification stack (`createNotificationQueue`, `EuiNotifications`). Added
  the legacy messages that had no equivalent: *Project opened* (with the
  path), the undo/redo step (`Undo …`/`Redo …` from the history state before
  the step) and *Analysis results cleared*. Transient notices now hide after
  10 s (legacy `MESSAGE_TIMEOUT`; was 5 s); errors still stay until
  dismissed. Not carried over (proposed as Changed): "Nothing to undo/redo"
  (the commands are disabled and shortcuts skip disabled commands), the
  zoom-limit warnings and the rules-check prerequisite warnings.
- A21 (show/hide panes): the *View → Panels* toggles existed; the left
  toggle is renamed from *Sheets* to *Elements* (the panel holds the element
  palette and the sheets) and the three toggles have tooltips.

### Checks run

| Check | Result |
| --- | --- |
| `npm run check` | Passes; EngineeringUI 205 tests, app 35 (new: panel toggles hide and show each panel with `aria-pressed`; open and undo notices) |
| `npm run e2e` | 26 passed (6.1 min); extended: *Project opened* and *Analysis results cleared* notices, the undo notice in the document workflow |

### Not run or not verified

- `npm run build-storybook` (no EngineeringUI change); backend, engine and
  baseline tests (no Python change); the Tauri window by hand and both
  themes by eye.

## 2026-12-01 — Report graphs as plain SVG; Matplotlib to the legacy feature (branch `claude/matplotlib-deps-cleanup-742f4c`)

[ADR 0028](../decisions/0028-report-graphs-plain-svg.md), approved by the
owner 2026-12-01.

- `reports.graph.GraphImage` writes SVG directly (standard library only),
  same interface; `core.fonts.system_font_families()` lists fontconfig's
  families; Matplotlib moved to the pixi `legacy` feature (`legacy` and
  `test` environments, with the `start` and `smoke` tasks) and is excluded
  from the sidecar. Lock file: same package versions, only environment
  membership changed.
- Removed `NetworkModel.export_element_graph_matplotlib` (no caller) and the
  unused `pandapower.networks` import.
- Engineering results: unchanged by construction (graphs are presentation;
  no engine code path changed).

### Measurements (Windows 11, 12 threads)

| Measurement | Before | After |
| --- | --- | --- |
| Report graph, 512×384 protection graph (3 data sets) | 1.46 s, 61.6 KB | 3.4 ms, 6.2 KB |
| Report graph, 200×200 table graph | 0.52 s, 41.7 KB | 1.6 ms, 4.2 KB |
| Report graph, 500×175 load profile (2 data sets) | 0.65 s, 47.0 KB | 1.2 ms, 3.8 KB |
| Repeated 200×200 graph, warm (6 runs) | 0.38–0.42 s | — |
| `import pandapower` (3 runs, noisy) | 4.9–6.5 s | 4.2–4.8 s with Matplotlib blocked |
| Settings font list, first call | Matplotlib font manager (310 families) | fontconfig 0.32 s (293 families), then 5 ms |

Rendering checked by eye: before/after graphs side by side through
WeasyPrint (log and linear axes, autoscaled limits, legends), the load
profile graphs of `sample.gepro`'s report and the `sample-s1` line
coordination graph (`tools/charts/export.py report-svg`). In the PDF the
graph text is real (extractable) text drawn in the report graph font
(Iosevka glyphs).

Frozen sidecar (`pixi run -e bundle bundle-backend --with-weasyprint`,
922.3 MB, 2446 files, import check 10.67 s; the earlier
`--weasyprint-dir` build was 926.5 MB, so the sizes are not directly
comparable), `tools/sidecar_smoke.py --backend … --runs 3 --idle 20`:

| Case | Ready | First `settings.get` | First analysis | Second analysis | Report export | Warm-up |
| --- | --- | --- | --- | --- | --- | --- |
| Before (previous entry, `master` 3b93b63 + lazy imports) | 0.58–0.65 s | 0.66–3.33 s | 8.92–14.74 s | 4.31–4.83 s | — | 2.97–4.14 s |
| After, 3 runs | 0.70 / 0.61 / 0.61 s | 0.012 / 0.011 / 0.015 s | 9.02 / 7.72 / 7.74 s | 4.37–4.52 s | 5.10–5.79 s | 2.52–2.58 s |

The first `settings.get` no longer builds Matplotlib's font cache
(fontconfig is already initialised by the start-up font registration;
293 families). `sample.gepro` has only three report graphs, so the report
export time mostly reflects WeasyPrint; the graph saving grows with the
number of graphs (about 0.4 s each before). Orphan check: the backend
exited 0.15 s after its parent was killed.

### Checks run

| Check | Result |
| --- | --- |
| `pytest tests/engine/test_report_graph.py` (new) and `tests/engine/test_fonts.py` | 12 passed, 1 skipped (fontconfig isolation test is Linux only) |
| `pixi run -e test test-engine` | 305 passed, 1 skipped, 1 failed: `test_symbols_extents.py::test_cairo_extents_within_one_grid_unit_of_pango` (display text, up to 40 units); fails the same way on unchanged `HEAD` 1ad83fc on Windows (pre-existing, not caused by this change) |
| `pixi run -e test test-services` | 189 passed, 12 skipped |
| `pixi run headless sample_files/sample.gepro` (default environment, no Matplotlib) | Passes; `network.json`, report HTML/PDF and drawing PDF exported |
| `pixi run -e legacy smoke` | 3/3 projects passed (GTK window, Matplotlib graph view module loads) |
| `pixi run -e bundle bundle-backend --with-weasyprint` + `sidecar-smoke` | Passes (above); `--check-imports` confirms Matplotlib is not imported |
| `pixi lock` | Same package set and versions; Matplotlib only in `legacy` and `test` |
| `pixi run -e test test` (regression baseline, GTK and headless) | 540 passed, 14 skipped, 11 failed: the same 11 known Windows failures recorded on unchanged `master` in the previous entries (10 `cov_*` baseline cases with Windows paths in traceback frames, and the Pango extents test); 540 = 531 + the 9 new graph tests |

### Not run or not verified

- Linux and macOS: fontconfig font list, the sidecar build and the CI
  workflow change (`quality.yml`: Windows smoke in the `test` environment,
  Windows headless run in the default environment) were not run.
- The legacy GTK graph view was not exercised by hand (the smoke test only
  builds the window).
- Large-report timing (many element graphs) was not measured end to end;
  the per-graph saving is from the graph micro-benchmark above.
- The frozen sidecar was built with the bundled WeasyPrint package, not the
  `--weasyprint-dir` executable that release builds use.

## 2026-12-03 — Owner corrections and GEstimator parity (branch `master`, uncommitted)

Owner corrections to the modern application and behaviour matched with
GEstimator. No engine, service or `.gepro` change; no engineering result
moved.

- Rules check: failed rules (warnings) and errors show in the warning and
  danger colours (text, category and icon), as the legacy message view.
- Link references: targets already linked (same reference code, not a
  placeholder `''`, `?`, `CR?`) start selected.
- Drawing: the view is clamped to the page like the legacy scrolled window
  (`clampToRect`): no scrolling past the page edges, top-left anchored when
  the page is smaller than the view. The grid pattern was transformed twice
  (pattern inside the viewport group with the viewport as
  `patternTransform`); it now tiles in drawing units, so grid lines are the
  snap points.
- Graph and data fields: the legacy buttons "Load data from file", "Edit
  parameters" and "Display graph" (inspector `field-actions`). Damage and
  starting curve parameters can be edited again (the single "Edit…" button
  was disabled for computed curves). "Display graph" opens a graph dialog;
  result graphs have the same button.
- Compact graphs in the properties and results panes (no toolbar, title,
  legend, sliders or zoom). Profile curves (damage, starting, coordination)
  mark their points.
- Chart zoom: ECharts `dataZoom` windows are linear in the axis value, so a
  zoom on a log axis jumped to the top decade (measured: x window
  32,969–100,000 A after one zoom step) and the curves left the plot.
  Log-log plots now use log10 value axes; wheel: Ctrl zooms about the
  pointer, wheel and Shift+wheel scroll.
- Palette tooltips: the leading `<b>Name</b>` heading of the legacy markup
  is dropped (the tooltip heading names the element) and the markup removed.
- Load profile and coordination dialogs: adjustable splitters (1/3 and 2/3
  for the left pane); the profile "Title" caption is visually hidden.
- GEstimator parity: tabs without animation (`EuiTabs`, accent underline),
  menus without transitions or ripple, client-side decorations (undecorated
  window, window buttons and title in the ribbon tab strip, which drags the
  window; Linux GTK titlebar fix for the compositor shadow and resize
  border) and the window starts hidden and shows after the first layout,
  the program settings (theme) and the palette are loaded (Rust shows it
  after 10 s if the page never does).

### Checks run

| Check | Result |
| --- | --- |
| `npm run check` | Passes (format, boundaries, licences, type check, Vitest 30 + 5 files, builds) |
| `npm run build-storybook` | Passes |
| `npm run e2e` | 26 passed (curve field test updated for the new buttons, plus damage curve parameters); one earlier run had one failure that two reruns did not reproduce |
| `cargo check` (`modern/src-tauri`) | Passes |
| Browser (dev bridge) on `sample.gepro` | Page clamping at all four edges, grid cell size, compact damage curve with points and the three buttons, graph dialog wheel zoom (even decades, curves kept), load profile splitter, palette tooltip |

### Not run or not verified

- The Tauri window itself was not started: client-side decorations, window
  buttons, drag, the GTK shadow fix and show-after-load were only compiled.
  Windows and macOS were not checked.
- Rules check colours and the link dialog preselection were checked by code
  and existing e2e workflows only, not by eye.
- Python tests (`test-services`, baseline) were not run; no Python changed.

## 2026-12-03 — Header bar and graph views (branch `claude/app-ui-graph-improvements-cc5890`)

Owner feedback; [ADR 0029](../decisions/0029-header-bar-and-graph-views.md)
(proposed). No engineering values changed.

- **Header bar** as GEstimator's title bar (`EuiHeaderBar`,
  `EuiApplicationMenu`, `modern/src/header.ts`): application menu, common
  actions, project name with unsaved mark, theme and shortcuts, window
  buttons. The ribbon moved below it without File, Edit and Help.
- **Graph views:** legend inside the plot with a toggle; no slider bars;
  Ctrl+wheel zoom also in compact graphs; the graph dialog draws no title (the
  dialog shows it); point picker (crosshair labels and a read-out
  interpolated between points, bands as time ranges); Export PDF in the graph
  dialog, curve and coordination views (`export.chart_pdf`, WeasyPrint);
  SVG renderer in the app; inline graphs shrink with the side panel.
- **Start-up:** chart dialogs are mounted only while open (ECharts no longer
  loads at start-up); the Vite dev server warms up `src/main.ts`.

### Start-up investigation

The reported log had about 70 s between the backend start and its first
response. Measured on the owner's machine: the backend answers the start-up
requests (`runtime.info` through `mcp.status`) within 1.5 s of starting
(in-process `runtime.info` 0.95 s), and the warm-up imports take 5–6 s after
the first response. A `npm run tauri:dev` run with a cleared Vite cache had
the first response about 1 s after the backend start and the warm-up done
7 s after it, so the 70 s gap (the WebView not yet requesting) was not
reproduced. The Rust shell shows the window after 10 s if the page has not,
so a slow dev page load looks like a slow interface.

### Checks run

| Check | Result |
| --- | --- |
| `npm run check` | Passes (format, boundaries, licences, type check, Vitest 31 + 5 files, builds) |
| `npm run build-storybook` | Passes |
| `npm run e2e` | 26 passed (coordination test now looks for the SVG plot) |
| `pixi run -e test test-services` | 191 passed, 12 skipped (new `export.chart_pdf` tests) |
| `python -m modern.backend --write-docs`, `--write-schemas` | Method table updated; schemas unchanged |
| Browser (dev bridge) on `sample.gepro` | Header bar and menu; coordination plot (inside legend, point picker values equal to the axis labels, Ctrl+wheel zoom, Export PDF: vector, 2,493 path operations, embedded fonts, no images); time-series Pa, Pb, Pc graph dialog without the long title; inline graph 520 px → 120 px with the panel |

### Not run or not verified

- The Tauri window with the new header bar was not opened: window drag on the
  title, window buttons and Close window were only built and type checked.
- The exported PDF was checked structurally, not viewed.
- The blur in the old canvas charts was not measured; the SVG renderer
  avoids canvas scaling.
- Regression baseline and legacy smoke test were not run (no engine
  calculation changed; `reports/export.py` gained `export_svg_pdf` only).

## 2026-12-04 — Graph fonts, report graph titles and inspector polish

Owner feedback after the header bar and graph view work:

- Graph views and their PDF export use the program setting *Graph Font*
  (`settings.get` returns `graph_font`; EngineeringUI `setFonts` takes
  `chartFamily`/`chartSize` and sets `--eui-chart-font-*`). Exported charts
  keep the light colours with that font; the PDF CSS now carries the
  bundled `@font-face` rules. Font families are written in single quotes
  because ECharts' SVG string output does not escape `"` in `style`.
- Report graphs (`reports/graph.py`): titles keep line breaks (newlines and
  a literal `\n`) and wrap to the figure width; text size is the report
  graph font size, at most one point below the report text size. ECharts
  titles keep the same line breaks and wrap to the export width.
- Inline result and field graphs are out of the layout flow, so the results
  panel shrinks after it was widened.
- Damage and starting curve points are 7 px filled circles (series chart
  points are 5 px empty circles with a 2 px stroke).
- The window text is not selectable by dragging (inputs still are).
- No tooltip while a control inside its element is edited or a dropdown in
  it is open; `data-tooltip-image` shows a large image.
- Number fields drop trailing zeroes (`formatNumber`).
- Selection images at their own size (90 x 60 px) in the list and the
  selected entry, 400 px high in the tooltip, as in the legacy field view.
- Element palette: 28 px icons, more space between icon and name and
  between entries.

No engineering result changed.

### Checks run

| Check | Result |
| --- | --- |
| `npm run check` | Passes (Vitest 31 + 5 files; tests updated for trailing zeroes and editing tooltips; new title, chart font and image tooltip tests) |
| `pixi run -e test test-services` | 191 passed, 12 skipped |
| `pytest tests/engine/test_report_graph.py tests/engine/test_fonts.py` | Passes (new title wrap and font size tests) |
| Browser (dev bridge) on `sample.gepro` | Trailing zeroes gone; laying type images 90 x 60 in list and field; large image tooltip; no tooltip with the dropdown open; result graph 536 px → 240 px with the panel; graph dialog Export PDF embeds Iosevka (the owner's graph font) |

### Not run or not verified

- `npm run build-storybook` and `npm run e2e` were not run.
- The Tauri window was not opened.
- Regression baseline and legacy smoke test were not run (no engine
  calculation changed).
- The full exported report PDF was not regenerated; a single report graph
  was rendered through WeasyPrint and viewed.

## 2026-12-04 — Panel widths, resizable dialogs, library tree

- Window view state (`settings.set_view`, `settings.get` → `view`): panel
  widths and dialog sizes in pixels, kept by the backend settings store in
  `view.json` next to `settings.ini` (the legacy app ignores it). The
  frontend saves after a 600 ms pause and before the window closes
  (`modern/src/viewState.ts`).
- Side panels default to 260 px (elements) and 380 px (inspector); saved
  widths override them.
- `EuiDialog` takes `height` and `resizable` (size grip, `resize` event
  after the drag settles and when the dialog closes). The library dialog
  (960 x 620) and the coordination view (1100 x 720) are resizable and keep
  their size.
- Library dialog: categories in a tree, collapsed unless there is one
  category or a search is active, with item counts; the list takes 60 % of
  the width; Up/Down, Right/Left, Enter and double click.
- Selection images beside their text in the field; field view, results and
  inline graphs have 16 px side padding.

### Checks run

| Check | Result |
| --- | --- |
| `npm run check` | Passes |
| `pixi run -e test test-services` | 192 passed, 12 skipped (new view state test) |
| `python -m modern.backend --write-docs` | Method table updated |
| `npm run e2e` | 25 passed, 1 failed: `editing.spec.ts` busbar width (ports 96, expected 128). The same test fails intermittently on `master` before this change (1 of 8 runs; 2 of 7 with it); it passes alone |
| Browser (dev bridge) on `sample.gepro` | Default widths; a widened left panel kept after reload; tree collapsed with counts, keyboard selection shows values; library dialog resized and saved; coordination plot fills the dialog |

### Not run or not verified

- The Tauri window was not opened (saving on window close only in the browser).
- ResizeObserver does not run while the browser pane is hidden; the size was
  saved through the close fallback there. One drag saved an intermediate
  size before the fallback existed; the final size is now also measured
  when the dialog closes.

## 2026-12-04 — Window size, drawing zoom and UI review items

- Desktop window: the saved size (view state `window_size`,
  `window_maximized`), or 90 % of the screen work area, kept inside the
  screen and centred before the window shows (`restoreWindow`,
  `onWindowResized` in `services/native.ts`; capabilities
  `allow-set-size`, `allow-center`, `allow-maximize`).
- Sheets open at 140 % from their top left corner (view state
  `drawing_zoom`, 0 fits the sheet; the e2e harness sets 0). Program
  settings now load before the first document so the view state applies
  to it.
- Ribbon captions one point smaller; caption width cap 86 px and no breaks
  inside words, so "Coordinate" and "Clear results" show whole.
- Library dialog: items indented under their category with guide lines;
  values with the element's field captions and units; search matches
  highlighted; open categories and the chosen item remembered per element
  type while the app runs.
- Selection images: caption beside the image unless it would take more
  than about four lines (then below).
- Large image tooltips go beside their element (left, then right).
- Inspector captions stop at two lines; long ones get the whole caption as
  tooltip.
- Time-series results show min, mean and max (one row per series), read
  from the summary text Python writes.
- Coordination view: Hide/Show details collapses the curve pane (kept in
  the view state).

### Checks run

| Check | Result |
| --- | --- |
| `npm run check` | Passes (new `resultSummary` tests) |
| `npm run e2e` | 26 passed (analysis test checks the min/mean/max summary; library test clicks a tree item) |
| `cargo check` (`modern/src-tauri`) | Passes |
| Browser (dev bridge) on `sample.gepro` | 140 % zoom from the top left; no clipped ribbon captions; tree guide lines, highlights, captions and units; summary grid; coordination pane toggle (plot 711 → 1066 px); image caption below the image in the 380 px panel |

### Not run or not verified

- Window size restore and saving were only type and capability checked;
  the Tauri window was not opened.
- In the browser pane's scaled viewport emulation the dialog and panel
  sizes measured larger and were saved without a user change; a Playwright
  probe at normal scale measured 960 x 620 and saved nothing.

## 2026-12-04 — Shift with the wheel scrolls the drawing horizontally

- Chromium and WebKitGTK report Shift with the wheel as `deltaX` (with
  `deltaY` 0), so `SchematicView.vue` read a zero horizontal step and the
  drawing did not move. The view now takes `deltaY || deltaX` while Shift
  is held, as `wheelNavigate` already did for charts.

| Check | Result |
| --- | --- |
| `npm run check` | Passed |
| `npx playwright test -g "zoom steps"` (new Shift+wheel steps, both delta forms), `--repeat-each 3` | Passed |
| Browser (dev bridge), synthetic Shift+wheel events | `deltaX` 100 and `deltaY` 100 each pan 100 px horizontally |

### Not run or not verified

- Full `npm run e2e`, `npm run build-storybook` and the Tauri window were
  not run; Python tests not run (no Python changed).

## 2026-12-04 — Owner approvals, A22 and the desktop interface font

- Owner approved A18 (notification stack) and A20 (no splash screen); the
  feature inventory and ADR 0027 record both. A22 is Done: the shell passes
  `--log-file` in the Tauri app log directory and the desktop log
  (`~/.local/share/com.kavilgroup.gelectrical/logs/gelectrical-backend.log`)
  holds the 2026-12-04 session of a project opened in the app.
- Owner decision: the system font is the default interface font, following
  GEstimator (`d2b57e82`). With *Interface Font* empty the window uses the
  desktop font and size: the shell reads the GTK font (`desktop_font`
  command, `desktop-font` event on change), the backend adds the Windows
  message font to `settings.get` (`desktop_font`, empty elsewhere), and the
  shell WebView falls back to the CSS `menu` font. A browser (dev bridge)
  keeps `system-ui` at 13 px. A set *Interface Font* still wins; the owner's
  own `settings.ini` sets `Iosevka 11`.

| Check | Result |
| --- | --- |
| `npm run check` (includes `modern/src/desktopFont.spec.ts`) | Passed |
| `pixi run -e test test-services` | 193 passed, 12 skipped |
| `npm run e2e` | 27 passed (also run before the font change) |
| `cargo check` in `modern/src-tauri/` | Passed |

### Not run or not verified

- The Tauri window was not opened: the GTK font path is compile-checked
  only, and the owner's GTK font and *Interface Font* are both Iosevka 11.
- The Windows metrics path (ctypes) was not run; it is the GEstimator code.
- Regression baseline and legacy smoke test not run (no engine change).

## 2026-12-04 — M15: GTK retirement (branch `feat/m15-gtk-retirement`)

Owner decisions of 2026-12-04 (ADR 0030): retire GTK now, with the
packaged-app checks (A02, A03, A06, A07) and the M14 rows moved after M15;
the headless capture becomes the only regression baseline; the user manual
is rewritten in a separate pass.

- **Proof before removal.** On `c888be5` both captures were compared with
  `tests/baseline/`: the GTK capture (`xvfb-run -a pixi run -e test pytest
  tests/test_baseline.py`) 38 passed; the headless capture (`pytest
  tests/test_headless_baseline.py`) 18 passed. No baseline file changed;
  no tolerance changed (headless drawings keep the owner's 1 % Cairo-text
  limit from M2).
- **Archive.** Local branch `archive/gtk` at `c888be5` (not pushed).
- **Removed.** `gelectrical/gtk/`, `gelectrical/misc.py`,
  `gelectrical_launcher.py`; `tools/smoke_test.py`,
  `tools/baseline/legacy.py`, `tests/test_coordination_legacy.py`,
  `tests/test_symbols_extents.py`, `tests/test_headless_baseline.py`
  (merged into `tests/test_baseline.py`), the PangoCairo diagnostic capture;
  `pyinstaller_spec.spec`, `installer.nsi`, `setup.py`, `MANIFEST.in`,
  `requirements.txt`, the root Flatpak manifest with `build_flatpak.sh` and
  `app/`, `packaging/legacy/`; `tools/pixi_activate.*`.
- **Environment.** pixi: `gtk3`, `pygobject`, `adwaita-icon-theme`, the
  `legacy` feature (Matplotlib) and the activation scripts removed;
  `librsvg` moved to the test feature (`rsvg-convert` for
  `tests/engine/test_symbol_scene.py`, otherwise 11 tests skip). `pixi.lock`
  shrank by about 3,400 lines.
- **Baseline tooling.** `capture.py` always captures headless (`--headless`
  accepted and ignored); `headless.py` owns the environment isolation;
  `tests/test_baseline.py` checks the headless capture (Cairo text, no
  `gtk` in the manifest), the round trip and the coverage checks. CI
  (`quality.yml`) runs without Xvfb or the smoke test.

| Check (after the removal) | Result |
| --- | --- |
| `pixi run -e test test` without a display (`DISPLAY` unset) | 540 passed, 12 skipped (the 12 report raster skips that were there before) |
| `pixi run headless sample_files/sample.gepro` | Passed: network JSON, report HTML/PDF, drawing PDF |
| `pixi run -e bundle bundle-backend` | Passed (541.9 MB, 1,927 files; import check 1.75 s) |
| `tools/sidecar_smoke.py --backend <frozen sidecar>` | OK, two runs, orphan check passed |
| `cargo check`, `npm run check`, `npm run e2e` | Passed; e2e 27 passed |

### Not run or not verified

- Drawing rasters: on this machine `compare.fonts_match` is false for every
  capture (GTK and headless alike, before and after the removal), so drawing
  pixels were not compared; text, model, results and topology were.
- Windows (CI `quality.yml` Windows job, sidecar workflow) and the release
  workflow were not run; hosted CI was not run.
- The Tauri window was not opened.
- `archive/gtk` is local only; pushing it is for the owner.
- User manual (Sphinx) still describes the GTK interface; rewrite is a
  separate pass. Release notes listing every Changed row are not written.

## 2026-12-04 — M14 resumed: first local Windows NSIS build (branch `claude/next-milestone-c35cf2`)

Owner decision of 2026-12-04: M14 packaging is resumed (it was deferred on
2026-12-01). Built from `f3e49e5` (M15) on Windows 11 (26200, 12 threads)
with the local toolchain (pixi `bundle` environment, Node 24.20, Cargo
1.99, Tauri CLI 2.12.4); no code changed. The WeasyPrint 70.0
`weasyprint-windows-onedir` executable was reused from an earlier local
extraction (the bundle script checks its version against the pinned
package).

| Check | Result |
| --- | --- |
| `pixi run -e bundle bundle-backend --weasyprint-dir <onedir>` | Passed: 905.0 MB, 2,319 files; import check 8.86 s. MKL accounts for the size gap to Linux (541.9 MB in the M15 entry) |
| `tools/sidecar_smoke.py --fresh-cache --runs 1 --backend <exe> --weasyprint <exe>` | OK: ready 0.65 s, open 0.07 s, scene 0.03 s, analysis 11.26 s then 4.37 s, report 5.81 s, drawing 0.18 s; warm-up 2.51 s; backend exited 0.12 s after its parent was killed |
| `npm run tauri:build:windows -- --bundles nsis` | Passed: `GElectrical_2.0.0_x64-setup.exe`, 215.20 MiB (unsigned) |
| Release-layout autorun (`target/release/gelectrical.exe`, `GELECTRICAL_POC_AUTORUN=1`) | `ok: true`, 30.8 s in all: window script 0.93 s, first response 2.57 s (sidecar `ready_ms` 2,966, the warm-up starts at once), open 0.11 s, analysis 14.11 s then 4.46 s, report HTML + PDF through the WeasyPrint executable 7.58 s, drawing PDF 0.24 s; no `gelectrical-backend` or `weasyprint` process left afterwards |

Observed, not investigated: the frozen sidecar logs `Fontconfig error:
Cannot load default config file` at start-up; the bundled fonts still
register (`{'fontconfig': True, 'gdi': True}`) and the report and drawing
exported.

### Not run or not verified

- The installer was not run. This machine has an earlier machine-wide
  *GElectrical 0.1.0* install (M5 proof of concept) in
  `C:\Program Files\GElectrical`; upgrading it needs elevation. So the
  install, `.gepro` double-click (A03), Start-menu entry, uninstall and the
  clean-machine check (G01) are still open, as are the packaged Open/Save As
  dialogs and the window close guard (A02, A06, A07).
- The autorun was the unbundled release layout (resources next to the
  executable), not an installed copy.
- First analysis 11–14 s cold and 4.4 s warm stay above the
  [packaging §6](../architecture/packaging.md#6-startup-performance-targets-to-confirm-in-m5)
  targets (< 10 s, < 3 s); installer size and start-time targets still need
  the owner's agreement.
- The release workflow, Linux, Snap, Flatpak and macOS builds were not run.

## 2026-12-04 — M14: Windows NSIS install checked by the owner (branch `claude/next-milestone-c35cf2`)

The owner installed `GElectrical_2.0.0_x64-setup.exe` from the previous
entry over the earlier *GElectrical 0.1.0* install on the same Windows 11
machine and reported every check working: installation (SmartScreen and
elevation prompts approved by the owner), the Start-menu entry, opening
`sample.gepro` by double-click in Explorer (A03), *Open* and *Save as*
through the native dialogs (A02, A06), the unsaved-change guard on closing
the window (A07) and the uninstaller.

After the uninstall (checked with PowerShell): no uninstall registry entry,
no `C:\Program Files\GElectrical`, no Start-menu shortcut and no running
process. Left behind: an empty `HKLM\Software\Classes\.gepro` key holding
only a `GElectrical project_backup` value (Tauri's NSIS file-association
backup); `HKCU\Software\Classes\Applications\gelectrical.exe` (created by
Windows for *Open with*, not by the installer); the log folder
`%LOCALAPPDATA%\com.kavilgroup.gelectrical` (kept unless *delete app data*
is ticked in the uninstaller).

### Not run or not verified

- Not a clean machine: the development toolchain, an earlier install and a
  WebView2 runtime were already present; the clean-machine check (G01)
  stays open.
- The owner's checks are recorded as reported; Claude did not observe the
  installed window, the dialogs or the installed copy's run.
- Report and drawing exports from the installed copy were not run
  unattended (the release-layout autorun of the previous entry covers the
  same binaries and resources).

## 2026-12-04 — Coordination view: curves referred to the highest voltage (branch `fix/coordination-voltage-base`)

Compared with the legacy view (`origin/archive/gtk`,
`gelectrical/gtk/view/protection.py` and `gtk/project.py`). The scaling
rule in `gelectrical/model/coordination.py` equals the legacy one
(transformers `vn_lv_kv`, other elements `res_fields['vn_kv']`, base the
highest voltage of the selection, scale 1 when unknown). The legacy view
first ran `ProjectModel.prepare_protection_coordination` (base model,
power flow model, results) so that elements carried their voltages. The
modern `protection.coordination` skipped that step, and analysis runs on
detached copies, so live elements never had `vn_kv`: with 11 kV and
0.415 kV elements selected (`sample.gepro`, `cov_multisheet`), every curve
was drawn unscaled, before and after an analysis.

- **Engine.** `coordination.refresh_voltages(project)` (the legacy steps);
  `coordination_dataset`/`project_dataset` take optional `voltages`;
  `_voltage` renamed `element_voltage`.
- **Service.** `protection.coordination` runs `refresh_voltages` on a copy
  of the committed snapshot and caches `{uid: voltage}` per session while
  the snapshots differ only in `pcurve_l`, `pcurve_g`, `dcurve` (redraw
  after a parameter change stays fast). If the network model cannot be
  built, curves are shown unscaled and a warning is logged (the legacy view
  raised).

| Check | Result |
| --- | --- |
| Service data equals the legacy flow (engine project + `refresh_voltages` + data set), all sheets | Equal on `sample.gepro` (0.415/11 kV), `cov_multisheet` (0.415/11 kV), `cov_radial_lv` (0.415 kV) |
| New `test_coordination_refers_curves_to_the_highest_voltage` | Passed: LV breaker scaled by 0.415/11, unchanged after analysis, kept after a curve change, 0.415/22 after the grid and transformer HV change to 22 kV |
| `protection.coordination` on `sample.gepro`, every element | First call 6.3 s (pandapower import), then 0.017 s (0.018 s without voltages); uncached refresh 0.87 s |
| `pixi run -e test test` (Windows) | 535 passed, 13 skipped, 5 failed: `test_project_matches_baseline` for `cov_advanced`, `cov_impedance`, `cov_radial_lv`, `cov_trafo3w`, `cov_xward`, only on traceback paths of expected-failure statuses (`normalize_message` replaces the backslash `ROOT`, while the tracebacks use forward slashes). Not caused by this change; no result values differed |
| Baseline path normalisation (`tools/baseline/capture.py`): `normalize_message` now replaces `ROOT` and the temporary folder in native and forward-slash form; on POSIX both are the same string, so Linux captures are unchanged; `tests/baseline/` not touched | `tests/test_baseline.py` on Windows: 39 passed (the five projects above now pass) |

### Not run or not verified

- `npm run check`, `npm run e2e` (no frontend change); the app was not
  opened.
- Display node fault markers: the modern live document has no display node
  elements (they exist only in analysis copies), so the coordination view
  shows no fault current markers; unchanged here.

## 2026-12-05 — Report definition, report settings and settings refresh (ADR 0031, `master` working tree)

Reporting modelled on GEstimator's report module (`modern/backend/reporting/`
at `505d7df`): new headless package `gelectrical/reports/document/`
(specification, logo, datasets, boq, render, publish), split templates
(`templates/report.html`, `templates/report/`), optional `proj_report` key,
services `report.definition`, `report.set_definition`, `report.preview`, and
the *Report settings* dialog with a live preview. Settings dialogs on the new
EngineeringUI `EuiSettingsLayout` and `EuiChoiceCards` (pattern from Open
Planner Studio's settings dialog), `defaults` in `project.settings` and
`settings.get`, reset to default in `EuiPropertyInspector`. Dropdown
transitions turned off in the Quasar bridge.

| Check | Result |
| --- | --- |
| Report text baseline (`test_report_text_equals_baseline`, all projects with `report.txt`) | Unchanged: passed with the default definition; `tests/baseline/` not touched |
| `pixi run -e test test` (Linux) | 570 passed, 12 skipped |
| New `tests/engine/test_report_definition.py`, `tests/services/test_report_settings.py` | 28 passed: validation (16 invalid cases), `.gepro` round trip and undo, files without a definition unchanged, escaping in HTML and CSS, ordering, one undo entry, results stay current across report-only edits and their undo, stale after an engineering change |
| Fully configured report (`sample.gepro`, logo, notes, sign-off, elements off) rendered to PDF with WeasyPrint and inspected | Cover with logo and reference/revision/date, contents with leaders and page numbers, running header and "Page n of N" footer, landscape bill of quantities, notes and sign-off pages |
| `npm run check` | Passed (format, boundary, licences, type check, Vitest 35 + 6 files, builds) |
| `npm run e2e` (full) | 27 passed, 1 failed: `curve field dialog` in `expectUndo`, which threw on `undo_text: null` before the command landed (a race in the helper; `expect.poll` does not retry thrown errors). Helper fixed (`undo_text ?? ""`); `properties.spec.ts` + new `report.spec.ts` then 7 passed. The full suite was not rerun after the fix |
| `npm run build-storybook` | Passed |
| Dev app (`npm run dev`, browser), light and dark | Project and program settings (rail, search, changed filter, title-block preview, theme cards), report settings (edit, reorder, add notes, preview, Apply = "Update report settings"); dropdown arrow and option transitions measured at 0 s |

### Not run or not verified

- Sidecar bundle and smoke test (`bundle-backend`, `sidecar_smoke.py`): the
  new templates are under `gelectrical/templates/` (already in the spec's
  data directories); not rebuilt.
- WeasyPrint executable route (Windows): the publish step passes the scratch
  folder to the same adapter; not run.
- Owner review of the default report's new layout (text unchanged) and of
  ADR 0031.

### Follow-up fixes (owner review, same day)

- Numeric selection lists (*Grid voltage tolerance*, *Grid Frequency*)
  showed no value or options: `EuiPropertyInspector` only mapped text and
  value/caption entries. Numbers are now shown and a choice of an int/float
  selector carries the parsed number.
- The preview overlaid the stored *Reports* fields on the draft, so section
  toggles and the graphs option had no effect until Apply. `report.preview`
  takes `include_graphs` and previews the draft's toggles.
- Without analysis results the preview shows the analysis options and a
  placeholder for the results (the exported report still leaves the section
  out without a run).
- Contents links in the preview loaded the host page in the frame; the
  preview document has `<base href="about:srcdoc">`.
- *Reset to defaults* kept the cover fields and the current toggles; it now
  restores a new project's report (cover, logo, paper, sections, graphs
  option; `default_include_graphs` in `report.definition`).

| Check | Result |
| --- | --- |
| `pixi run -e test test` | 572 passed, 12 skipped (2 new service tests) |
| `npm run check` | Passed (new numeric selection test) |
| `npm run e2e` (full) | 28 passed |
| Dev app | Grid frequency 50/60 shown and chosen with changed marker; preview toggles, graphs before analysis, placeholder, contents link, reset checked |

## 2026-12-05 — Logo field, report form in the project settings, MCP settings page, ribbon (ADR 0031 revision, `feat/report-settings` working tree)

Logo moved from the report definition to the project field
`drawing_field_logo` (Information; program *Defaults* field for new projects;
field type `image`, `gelectrical/core/logo.py`). The project settings
*Reports* page shows the report form; `project.set_settings` takes `report`
(one undo entry). Program settings get the MCP server page (`McpPanel`); the
MCP dialog is removed. Settings ribbon tab, Output group on Home, Assistant
status/skill-set/copy/reload/folder; report and MCP settings left the
application menu. Report: 20 mm margins, full-width tables, logo left.

| Check | Result |
| --- | --- |
| `pixi run -e test test` | 559 passed, 12 skipped, **17 failed**: every `test_baseline` project reports only the new Information field (`model.json` unexpected key `drawing_field_logo`; `d8.json` `added` count +1). No result, curve, topology or report-text difference. `tests/baseline/` not changed: a baseline update needs owner approval (regression baseline §6) |
| Baseline update (owner approval 2026-12-06, regression baseline §6, ADR 0031 item 8) | Captured to a scratch folder and compared: the only non-raster, non-environment differences were the Information field `drawing_field_logo` in `model.json` (17 projects) and its entry in `d8.json` `added` (count +1). Only those two files were copied into `tests/baseline/` (34 files, additions only apart from the `added` array and count lines); rasters, `environment.json`, results and `report.txt` left as they were |
| `pixi run -e test test` after the update | 576 passed, 12 skipped |
| `tests/engine/test_report_definition.py`, `tests/services/test_report_settings.py` | 34 passed (logo checks, project logo on the cover, settings + report in one undo entry) |
| `npm run check` | Passed (new image field, ribbon choice/status tests and stories; App MCP test rewritten for the settings page) |
| `npm run build-storybook` | Passed |
| `npm run e2e` (full) | 28 passed (MCP via the settings page and ribbon status; Reports page applies the report with the project settings) |
| Dev app | Ribbon tabs, MCP page, default logo into a project and onto the cover (left), Reports page apply = one "Update project settings" entry; tables measured at the full text width in the sample report preview |

Not run: sidecar bundle, WeasyPrint executable route, an exported PDF check of the 20 mm margins.

## 2026-12-06 — Ribbon MCP status, load profile button, links, About dialog, theme toggle (ADR 0031 item 16, `feat/report-settings` working tree)

Ribbon status items are tinted read-out panels with a tone dot and detail
lines (no hover, focus or press). The load profile field button opens the
load profile editor on the field's profile. Web links go through
`openWebPage`, which shows a notice on failure; the opener scope allows the
bare documentation address (the opener matches the raw URL against its
globs, so `https://gelectrical.readthedocs.io` never matched `…/*`), the
website, issues, licence and author mail. About dialog with logo,
description, links, credits, component versions (`runtime.info`
`components`) and licence. The theme toggle is apart from the panel toggles
in the title bar.

| Check | Result |
| --- | --- |
| `npm run check` | Passed (ribbon status test and story updated, App MCP test reads the detail lines) |
| `pixi run -e test test-services` | 202 passed, 12 skipped (`runtime.info` reports components) |
| `npm run e2e` (full) | 28 passed (About tabs and versions, Documentation from the Settings ribbon, MCP status text) |
| `cargo check` (`modern/src-tauri`) | Passed (capability scope change) |
| `npm run build-storybook` | Passed |
| Dev app | Assistant status panel in light and dark; theme toggle apart in the title bar; About tabs with backend component versions; *Edit load profile* on load X1 of `sample.gepro` opened the editor on its profile (not the first) |

Not run: the Documentation and About links inside the Tauri window (`npm run tauri:dev`); the scope fix follows from the opener plugin source (`tauri-plugin-opener` 2.7.3 `scope.rs`).

## 2026-12-06 — Assistant tab, ribbon widths, version 2.0.0, report table widths, curve and load profile lists (ADR 0031 items 17–18, `feat/report-settings` working tree)

Assistant tab last, with *MCP server* (start/stop, status, access toggle),
*Connection* (*Connect* dialog, MCP settings), *Skills* and *Review*. Large
ribbon buttons 68 px and small ones 112 px; captions *User manual* and
*About*. Version 2.0.0 (GitHub's last release is v1.1.2). About author:
name and Central Public Works Department. Report cells `box-sizing:
border-box`. Coordination curve choice as a Quasar select, caption hidden
visually; menus reserve their scroll bar. Load profile list in library-tree
rows; *From library…* dialog with search, `CategoryTree` (now shared with
the database dialog) and a preview.

| Check | Result |
| --- | --- |
| Report tables (WeasyPrint layout of `sample`, `kerala_inspectorate_sample`, `voltage_test`; `sample` also on A3 landscape, A5 and Letter) | Before: `element_fields` +26.7 px, `boq_lines` +44.8 px, `boq_loads` +24.8 px, `boq_nodes` +52.8 px past the right margin. After: every table exactly the text width (642.5 px on A4) |
| `pixi run -e test test` | 576 passed, 12 skipped (version 2.0.0, report CSS) |
| `npm run check` | Passed (App MCP test: button order, access toggle, Connect snippets with the token masked) |
| `npm run build-storybook` | Passed |
| `npm run e2e` | 27 passed in the full run; the coordination test failed on an assertion reading the select's text, fixed to read its value, then it and the load profile test passed |
| Dev app | Assistant tab layout; Connect dialog; button widths measured (68/112 px on Home, Settings, Assistant); curve select menu; profile list and library search, tree and preview; coordination side pane: the curve select stays at the top while the details scroll (A1-Q3 of `sample.gepro`), its right edge equal to the fields' (952 px) |

Not run: Tauri window checks of the Connect copy buttons and links.

## 2026-12-06 — Report fonts, BOQ columns, BOQ number format, inline units, grey graph grid (ADR 0032, working tree)

Revised the same day after the owner's review (columns after GEstimator,
graph font, matching font controls, no logo in the report form, inline
units approved).

| Check | Result |
| --- | --- |
| `pixi run -e test test` before the baseline update | 576 passed, 12 skipped, 18 failed: `test_report_text_equals_baseline` and `test_project_matches_baseline` on the 9 projects with a report, **only** `report.txt`. No result, model, raster or other artefact differs |
| Baseline update (owner approval 2026-12-06, regression baseline §6, ADR 0032) | Captured with `baseline-capture --out <scratch>`; only the 9 existing `tests/baseline/*/report.txt` files copied (2760 insertions, 7456 deletions); results, models, rasters and `environment.json` left as they were. Then `pixi run -e test test`: 595 passed, 12 skipped, 0 failed |
| `report.txt` before/after on `sample.gepro` | 1321 changed lines: the unit column of the element, result and analysis option tables is gone and units follow values (`630` / `A` → `630 A`); in the BOQ (74 lines) numbers have fixed decimals (length `0.3` → `0.300`, P loss `6e-05` → `0.00006`, rated power total `132.7735` → `132.77`, In `63` → `63.0`, Vn `11.0` → `11.000`) and the row of node 15 (not connected, no results) is gone. `cov_advanced`: a 0.0001 km line length prints as `0.000` (3 decimals) |
| Engine tests (`test_report_definition.py`) | Font and table validation (ordered subsets, duplicates, unknown keys), defaults not stored, only changed tables stored, text and graph fonts (program defaults, one point below the text), column order and widths, number format, unconnected node rows, inline units: pass |
| Graph parameter captions (owner report, same day) | The first parameter heading of data fields (e.g. *Thermal protection* of a breaker's line protection) lost its `<b>` and ran inline beside the graph: `lstrip('</br>')` strips characters, not a prefix. Parameters are now one `graph-params` block under the graph, lines joined with `<br>`; test `test_graph_parameters_start_with_their_heading`; checked in the PDF of `sample.gepro` (page 5). Pre-existing legacy bug; changes `report.txt` with the pending update |
| `npm run typecheck -w gelectrical-modern`, Vitest (app), Prettier (`modern/src`, `modern/e2e`), boundary check | Pass |
| `npx playwright test report.spec.ts` (font size list, Switches table off, customised Lines columns with one excluded and one moved, stored definition) | Pass |
| Report settings dialog by hand (dev bridge) | Fonts card (text and graph rows with matching family and size lists), BOQ tables with "Customize columns" and ordered column list, no logo; light theme only |
| `npm run check` | Pass (format, boundary, licences, type check, Vitest 270 library + 44 app, story tests, builds) |
| `npm run e2e` | 28 passed |
| Not run | `npm run build-storybook`, dark theme of the new controls, PDF visual review beyond page 5 of `sample.gepro` |

## 2026-12-06 — IEC 60909 voltage factors and calculation corrections C1–C4 (ADR 0033, ADR 0034, working tree)

Source: [calculations audit](../audits/2026-12-06-calculations-audit.md).
The baseline has **not** been updated; the update is pending owner approval.

| Check | Result |
| --- | --- |
| `tests/engine/test_voltage_factors.py` (`voltage_factors()` against pandapower's `_add_c_to_ppc` for 0.23–110 kV, 6 % and 10 %) | 4 passed |
| `tests/engine/test_calculation_corrections.py` (motor input power, 3-phase and 1-phase rated current, short-circuit sgen size; IEC and custom cable R at 20 °C in fault models, power flow unchanged, generic line unchanged; soil factors, 0.8 → 0.7 on load) | 9 passed |
| Baseline capture (`baseline-capture --out <scratch>`) compared with `tests/baseline/` | 4/17 identical (`cov_impedance`, `cov_trafo3w`, `cov_xward`, `edge__empty`). Balanced power flow variant: Ik3 max and ip +0 to +30 %, Ik3 min / Ik1 max / Ik1 min +0 to +34 %, motor P +24 to +38 %, voltage drop up to +7 % (relative), motor feeder loading up to +41 %; `edge__unusual_values` Ik1 min −10 % (ADR 0033); `edge__islanded` only `pp_input.json` (fault-model R) and the soil resistivity selection list. Rules check: contactor A2-K1 of `sample.gepro` now fails *Breaker short circuit current < Fault level* (Isc 5 kA, fault 4.47 → 5.42 kA); one motor each in `cov_radial_lv` and `cov_static_generation` now fails *Motor inrush current coordination* |
| `pixi run -e test test` | 572 passed, 12 skipped, 36 failed. All failures compare with the stored baseline or generated fixtures: `test_baseline.py` (13 projects), `test_analysis_baseline.py` (12), `test_report_text_equals_baseline` (9), `test_mcp.py::test_assistant_builds_voltage_test_and_reproduces_baseline` (voltage_test fault levels), `test_coordination.py::test_chart_fixtures_up_to_date` (5 coordination fixtures from the sample damage curves) |
| Not run | `npm run check`, `npm run e2e`, Storybook (the inspector shows the new motor field `vn_kv`, not checked by hand); `python -m modern.backend --write-docs` / `--write-schemas` (no method or DTO changed) |

## 2026-12-06 — Calculation corrections H1, H3, H4, H6, M1, M8, M12, M13, M14, L1, L2, L6 (ADR 0035, branch `fix/calculations-audit`)

Source: [calculations audit](../audits/2026-12-06-calculations-audit.md).
One commit per finding. The baseline has **not** been updated; the update
is pending owner approval together with ADR 0033 and ADR 0034.

| Check | Result |
| --- | --- |
| `tests/engine/test_calculation_corrections.py` (C1–C4 plus H1 grouping factors and old `'>8'` value, H3 rule arguments, H4 Icw ratings and peak withstand rule, H6 60 Hz networks, M1 steel armour k, M8 gG 500 A gates, M12 single-phase harmonic factor, M13 R at 70 °C, M14 custom armoured R0, L1 line type, L2 XLPE ground temperatures) | 27 passed |
| Baseline capture after these commits compared with the capture after ADR 0033/0034 | `sc.json` identical in all 17 projects (no fault current change). Voltage drop −1.9 to 0 % and line loss −14.3 to −1.5 % (M13). New rules: *CPE conductor sized for minimum fault current* fails where the device does not trip at Ik1 min (for example `cov_multisheet`, Ik1 min ≈ 22 A) or where no upstream device exists; *Bus trunking peak withstand current > Peak fault current* passes for `sample.gepro` W5 (66 kA ≥ 43.4 kA) and fails for `cov_radial_lv` W3 (default Ipk 2 kA, ip 30.6 kA). `cov_multisheet`: one line now fails *CPE conductor sized for fault current*; W13 now passes *Line protection by upstream breaker* (far-end node has no fault results). L6 changes the stored unit of `r_grid` in every project model |
| `pixi run -e test test` | 587 passed, 12 skipped, 39 failed. All failures compare with the stored baseline or generated fixtures: `test_baseline.py` (16 projects; `cov_impedance`, `cov_trafo3w`, `cov_xward` only through the `r_grid` unit), `test_analysis_baseline.py` (12), `test_report_text_equals_baseline` (9), `test_mcp.py::test_assistant_builds_voltage_test_and_reproduces_baseline`, `test_coordination.py::test_chart_fixtures_up_to_date` |
| Not run | `npm run check`, `npm run e2e`; the new bus trunking field `i_cw_pe` and the new rules were not checked by hand in the app |

## 2026-12-06 — Regression baseline update for ADR 0033, 0034 and 0035 (owner approval)

The owner approved the baseline update on 2026-12-06 (regression baseline §6).

| Check | Result |
| --- | --- |
| Fresh capture (`baseline-capture --out <scratch>`) copied into `tests/baseline/` | Data artefacts only (`model.json`, `pp_input.json`, `d8.json`, `curves.json`, `undo.json`, `report.txt`, power flow, short circuit and rules results). Drawing rasters and `environment.json` unchanged (font-only differences on this machine); `status.json` updated only for `cov_multisheet` (a NumPy "invalid value" warning is no longer raised) |
| `tools/baseline/compare.py <capture> tests/baseline` | 17/17 projects identical within tolerance |
| `tools/charts/export.py fixtures` then `--check` | 5 fixtures regenerated (4 coordination, result series); 6 checked, 0 problems |
| `pixi run -e test test` | 626 passed, 12 skipped |
| Not run | `npm run check`, `npm run e2e` |

## 2026-12-06 — Calculation corrections M9, M10, M11, L3, L5, L8 (ADR 0035) and the MCB limit check

Owner decisions of 2026-12-06: L5 normal conditions (200 °C); M3 and M5 not changed; M10, M11, L3, L8 done; M9 from the Havells cable catalogue 2016, Table 20.

| Check | Result |
| --- | --- |
| `tests/engine/test_calculation_corrections.py` (adds M9 library armour, L5 default Tf, M10 transformer defaults equal to the library entry, M11 Rdss = 0.15 X″d, L3 PVC > 300 mm²) | 32 passed |
| `pixi run -e test test-services` (after M10/M11, which change element defaults) | 202 passed, 12 skipped |
| Baseline capture compared with `tests/baseline/` | 16/17 identical; `sample__sample/model.json` differs only in the stored description of the protection parameter `t_r` (L8), updated. No result changes: L5, M10, M11 change defaults of new elements only, L3 is latent, no baseline project uses 3x4 2XWY (M9) |
| MCB curves at the IEC 60898-1 Table 7 limits (experiment in a scratch worktree, not committed: conventional time 1 h / 2 h, upper band 60 s / 120 s and lower band 1 s at 2.55 In) | Curves change in 7 projects with MCBs; rules check outcomes identical in all 17 projects (balanced, 3-phase, diversity and time series variants) |

## 2026-12-06 — M9 3x1.5 and 3x2.5 2XWY armour (ADR 0035); M6 deferred

Owner decisions of 2026-12-06: correct the 3x1.5 and 3x2.5 2XWY rows as well; M6 deferred until the other open findings are solved.

| Check | Result |
| --- | --- |
| `source/cable_iec.ods` exported with LibreOffice | Recalculated armour 37 and 38 mm² match `gelectrical/database/cable_iec.csv`; armour column of every row equal to the CSV |
| `tests/engine/test_calculation_corrections.py` | 32 passed |
| Baseline projects using 3x1.5 or 3x2.5 2XWY | None (no result change) |

## 2026-12-06 — M9 2- and 3-core armoured cables from the catalogue (ADR 0035); M7 deferred

Owner request of 2026-12-06: check the cable sheet against the Havells cable catalogue 2016, pages 30 and 31 (Tables 19 and 20). M7 deferred for future review with short-circuit selectivity.

| Check | Result |
| --- | --- |
| `source/cable_iec.ods`: 96 rows (2- and 3-core 2XWY, A2XWY, 2XFY, A2XFY) set to the catalogue's overall diameter, sheath and wire/strip size | 93 rows change, armour −28 to −3 % |
| LibreOffice export of the sheet | Formulas recalculate to the stored values on all 310 rows; armour column equal to `gelectrical/database/cable_iec.csv` |
| `tests/engine/test_calculation_corrections.py` | 32 passed |
| Baseline projects using the changed cables | None found in `sample_files/` and `tests/projects/` (stored cables keep their own armour value) |

## 2026-12-06 — M9 3.5- and 4-core armoured cables from the catalogue (ADR 0035)

Owner request of 2026-12-06: also apply the Havells cable catalogue 2016, pages 32 and 33 (Tables 21 and 22).

| Check | Result |
| --- | --- |
| `source/cable_iec.ods`: 89 rows (3.5- and 4-core 2XWY, A2XWY, 2XFY, A2XFY) set to the catalogue geometry | 87 rows change, armour −27 to −2 % |
| LibreOffice export of the sheet | Formulas recalculate to the stored values on all 310 rows; armour column equal to the CSV |
| Catalogue electrical data against the sheet | Capacitance and 3.5-core neutral sizes equal; reactance differs (sheet 0.08 Ω/km for all sizes, catalogue 0.098–0.071 Ω/km), not changed |
| `tests/engine/test_calculation_corrections.py` | 32 passed |

## 2026-12-06 — H7 and L7: transformer system voltage, IS 1180 library, voltage drop from the origin (ADR 0036)

Owner decision of 2026-12-06: proceed with the H7 + L7 proposal and update the IS 1180 transformers (IS 1180 (Part 1):2014 in the owner's reference folder).

| Check | Result |
| --- | --- |
| `source/transformer.ods` rebuilt with LibreOffice (UNO): IS 1180 rows from Tables 1, 3, 4, 6, levels 1–3, 11/22/33 kV, with formulas | 129 IS 1180 rows (were 26); the 14 standard-type rows equal to the previous CSV apart from the new `vn_lv_sys_kv` column |
| `tests/engine/test_calculation_corrections.py` (adds old-file system voltage, new defaults, LV buses at the system voltage, ΔV from the origin balanced and 3-phase) | 37 passed |
| `pixi run -e test test` | 617 passed, 19 failed, 12 skipped: the failures are the baseline comparisons (`test_baseline`, service analysis baseline and report text) of the 8 projects whose voltage drop changes; no other failures |
| Baseline capture compared with `tests/baseline/` | Only `delv_perc_max` (and the report text showing it) changes, in 8 projects (in `kerala_inspectorate_sample` only the sign of a zero); rules check outcomes identical in all 17 projects and 6 variants. Baseline not updated (owner approval pending) |

## 2026-12-06 — M9 1.5 and 2.5 mm² armoured cables from the catalogue (ADR 0035)

Owner request of 2026-12-06: use the Havells cable catalogue 2016, pages 34 and 35 (Tables 23 and 24) for the 1.5 and 2.5 mm² armoured cables; reactance kept (typical values).

| Check | Result |
| --- | --- |
| `source/cable_iec.ods`: 2-, 3- and 4-core 1.5 and 2.5 mm² 2XWY set to the stranded-conductor diameters of Tables 23 and 24 | 6 rows change, armour 35–42 → 31–38 mm² |
| LibreOffice export of the sheet | Formulas recalculate to the stored values on all 310 rows; armour column equal to the CSV |
| `tests/engine/test_calculation_corrections.py` | 37 passed |

## 2026-12-06 — Three-winding transformer system voltages (ADR 0036)

Owner request of 2026-12-06: give three-winding transformers the same system-voltage fields.

| Check | Result |
| --- | --- |
| `source/transformer3w.ods` and `database/transformer3w.csv`: columns `vn_mv_sys_kv`, `vn_lv_sys_kv` (equal to the rated voltages) | 2 standard-type rows |
| `tests/engine/test_calculation_corrections.py` (adds old-file system voltages and MV/LV buses at the system voltages for `cov_trafo3w`) | 39 passed |
| `pytest tests/engine tests/services -k "not baseline"` | 550 passed, 11 skipped |
| Baseline tests of `cov_trafo3w` | Service analysis baseline and report text pass. `test_baseline` fails only on the stored model: `d8.json` lists the two new fields as added on load, `model.json` and `undo.json` store them; no result differences (old file: system = rated voltages). Same kind of difference (`vn_lv_sys_kv`) in the projects with two-winding transformers. Baseline not updated (owner approval pending) |

## 2026-12-08 — Earthing systems and disconnection times, engine (ADR 0037)

Owner request of 2026-12-08: accept ADR 0037 and start the implementation. Engine part: fields, earthing resolution, disconnection limits, IT first fault, rules E-01 to E-13.

| Check | Result |
| --- | --- |
| `tests/engine/test_earthing.py` (resolution, overrides, 3-winding transformers, E-01 to E-13, Table 41.1 limits by system, U0 band and circuit type, IT first fault against hand calculations) | 39 passed |
| `pixi run -e test test` (before the baseline update) | 600 passed, 39 failed, 12 skipped: the failures are the baseline comparisons (`test_baseline`, service analysis baseline, report text, MCP voltage-test rebuild); no other failures |
| Baseline capture compared with `tests/baseline/` (`pf.json`, `sc.json`, `node_results.json`, `results.json` without the new result fields) | No numeric change in any of the 17 projects and 6 variants. Disconnection rules: same pass/fail sets in all projects (the circuits that get 0.2 s already failed at 5 s) |
| Rules check, new results | E-02 and E-03 pass on all sources; E-03 warns in `cov_generation` (G1, G2 in parallel); E-13 warns on socket-outlet loads up to 32 A without a 30 mA RCD in 6 projects (`cov_advanced` X1, X2, X7; `cov_generation` X3, X4; `cov_multisheet` X12, X22, X23; `cov_radial_lv` X5; `cov_static_generation` X2; `edge__unusual_values` X4) |
| Stored model | New fields stored (`d8.json` lists them as added on load), `r_grid` and `max_disc_time` captions changed, new result fields on elements |

| Owner decision 2026-12-08: the 230 V row of Table 41.1 ends at 253 V (230 V + 10 %), so 240/415 V networks get 0.4 s (TN) / 0.2 s (TT) | `tests/engine/test_earthing.py` 42 passed (adds 415 V TN and TT, U0 252.9 V and 277 V cases); disconnection rule outcomes unchanged in all baseline projects |
| Baseline update (owner approval 2026-12-08), `baseline-capture --reason` | Kept from the capture: `results.json`, `rules.json`, `model.json`, `undo.json`, `d8.json`, `report.txt` (313 files in 17 projects). Restored from `tests/baseline/`: drawing PNGs, `status.json` and `environment.json` (only machine and font differences, unrelated to ADR 0037); `baseline_reason` extended |

## 2026-12-08 — Earthing systems, UI pass (ADR 0037)

Owner request of 2026-12-08: start the UI pass.

| Check | Result |
| --- | --- |
| `tests/services/test_earthing_service.py` (`drawing.earthing` without analysis, follows field edits) | 2 passed |
| `tests/services/test_properties.py::test_coordination_refers_curves_to_the_highest_voltage` (curves unchanged after an analysis; limit lines 0.4 s and 5 s from `disc_time_limit`) | passed |
| `npm run check` | passed (Vitest 271 and 44 tests, story tests, builds) |
| `npm run e2e` | 28 passed; `e2e/earthing.spec.ts` (overlay, zones, origin) 1 passed |
| Browser check (`npm run dev` on `sample.gepro`): overlay on, T1 set to TT, zone and hatch follow, T1 label `TT`, inspector *TT (from T1)* and *Select origin*, undo | as expected; no console errors. Dark theme not checked by eye (theme tokens have dark values) |
| `source/cable_iec.ods`: comment on the `c_nf_per_km` header (Havells cable catalogue) | CSV export identical before and after |
| `tests/projects/cov_earthing.gepro` (built by `tools/baseline/build_earthing_project.py`) | E-01, E-03, E-04, E-05, E-08, E-10, E-11 (Id 0.226 A at B3), E-12, E-13 results as intended |
| Baseline (owner approval of the ADR 0037 baseline, 2026-12-08) | `cov_earthing` added; `report.txt` of 9 projects gets the *Earthing systems* subsection (5 or 6 lines each); no other file changes |

## 2026-12-08 — Earthing UI review and text extents

Owner review of the earthing UI pass (items 2 to 6) and the generic text width report.

| Check | Result |
| --- | --- |
| IT fields (`imd_provided`, `z_imd_ohm`, `it_c_leak_uf`) shown only while a source side is set to IT; `tests/services/test_earthing_service.py::test_imd_fields_shown_only_for_it` (set, change, undo) | passed |
| `drawing.earthing` regions (zone split at busbar overrides, `region` per element); `test_earthing_regions_split_at_overrides` on `cov_earthing` (TN-C from T1 and TN-C-S from B2 in one zone) | passed |
| Earthing toggle on the Analysis ribbon; merged rounded region outlines; colour fill default, hatch switch in the legend | browser check on `cov_earthing.gepro`; `e2e/earthing.spec.ts` covers regions, fill/hatch switch and the Analysis toggle |
| Text widths: Cairo widths measured without hinting (osifont 7 pt `Q1 MCB 63A TPN Rg=10Ω`: 98.0 hinted, 99.64 unhinted, browser 99.59); line height unchanged | element boxes of `sample.gepro` checked against label widths (osifont and Iosevka): no label past its box (loads were 3.3 units short before the box offset fix) |
| Element box offset (`model_x0`, `model_y0`) | browser: selection outlines enclose all labels of `sample.gepro` |
| Baseline (`baseline-capture`, owner approval of the ADR 0037 baseline) | `model.json` of 16 projects (`status_enable` of the three IT fields) and `report.txt` of 10 projects (hidden IT fields left out of the component tables); drawings, `status.json` and `environment.json` restored, `baseline_reason` extended |
| `pixi run -e test test` | 692 passed, 13 skipped |
| `npm run check` | passed |

## 2026-12-08 — Earthing review: circuit type, TN-C-S sources, legend, settings dialog

Owner decisions of 2026-12-08: circuit type override on protective devices, TN-C-S at a source on grids only.

| Check | Result |
| --- | --- |
| `circuit_type` moved from lines to circuit breakers and fuses; `tests/engine/test_earthing.py::test_distribution_circuit_and_manual_circuit_type` (one override on Q1 covers W1 and W2 in series; X1 below Q2 keeps its own class) | passed |
| Source `earthing_system`: TN-C-S on grids only; project default without TN-C-S | engine and service tests passed |
| Legend zone rows: badge column and wrapping text column (long override rows) | browser check on `cov_earthing.gepro` |
| Project settings, Rules Check page: dialog card scrolled because visually hidden labels had no positioned ancestor in the settings body (`EuiSettingsLayout`: `position: relative`) | browser: card scroll height equals its height |
| Baseline (`baseline-capture`, owner approval of the ADR 0037 baseline) | `model.json` (18), `report.txt` (10), `undo.json` (13), `d8.json` (15): the moved `circuit_type` field, the source selection lists and component table row numbers; results unchanged; drawings, `status.json` and `environment.json` restored |
| `pixi run -e test test` | 692 passed, 13 skipped |
| `npm run check` | passed |

## 2026-12-08 — Earthing settings page; ADR 0037 §11 under review

Owner decisions of 2026-12-08: the earthing settings move to a new project settings page *Earthing*; values stored on *Rules Check* by earlier files are dropped. ADR 0037 §11 (earth electrode resistance in the fault loop) marked for review; nothing implemented.

| Check | Result |
| --- | --- |
| Tests, baseline capture, `npm run check`, e2e | **not run** (owner asked not to run tests in this step). Expected: the baseline `model.json`/`report.txt` of projects that store project fields may need a re-capture for the page move; results should not change |
| `python -m modern.backend --write-docs` | regenerated (`project.settings` summary) |

## 2026-12-08 — Earthing settings read in place; settings page order in the desktop app

Owner decisions of 2026-12-08: engine code reads fields at their current place; compatibility with older files only at load time (project and element fields laid over the current defaults). `earthing_settings` (merge of *Rules Check* and *Earthing*) removed: `EarthingModel` takes the full project fields, `earthing_rules_check` takes UL from the model, the rules check gets *Rules Check* only. Default-value fallbacks for fields every element class of the rule has removed (`earthing.py`, report earthing table, `drawing.earthing`). Tauri shell: `serde_json` `preserve_order`, so JSON objects keep the backend key order (the settings pages showed alphabetically, *Earthing* first).

| Check | Result |
| --- | --- |
| `pixi run -e test test` | 673 passed, 14 skipped, 18 failed: all regression baseline projects, from the page move of the previous entry (stored baseline has the earthing fields under *Rules Check*) |
| Baseline capture at `HEAD` and with this change (all 18 projects) | byte-identical: no result change |
| `cargo check` (`modern/src-tauri/`) | passed |
| Baseline re-capture, `npm run check`, e2e, packaged app page order | **not run** (re-capture deferred by the owner until the open fixes are in) |

## 2026-12-08 — Neutral current (ADR 0040) and LV earth-fault return path (ADR 0038 step 1)

Owner decisions of 2026-12-08: neutral currents combine root-sum-square;
general radial return-path model at LV (no TN/TT shortcut); meshed paths
and parallel sources fall back (metallic on every path: electrodes
neglected; otherwise nearest RA in series) with a warning. Work on
`feat/earthing-systems`.

| Check | Result |
| --- | --- |
| `pixi run -e test test` | 686 passed, 13 skipped, 30 failed: the 18 regression baseline projects (stored baseline still has the earthing fields under *Rules Check*, previous entries) and 12 service tests that compare with the same baseline (`test_analysis_baseline` for `cov_earthing`, `cov_multisheet`; `test_analysis_reports` report text for 10 projects: new grid field *Source electrode resistance RB* in the element tables) |
| New tests | `tests/engine/test_neutral_current.py`, `tests/engine/test_returnpath.py`, `tests/services/test_neutral_current_flow.py`, `tests/services/test_return_path_flow.py`: 24 passed |
| Baseline capture before the change, after ADR 0040, after ADR 0038 (all 18 projects, scratch folders) | ADR 0040: new line results `i_ka_max`, `i_n_ka_max` (time series also the graphs `i_ka`, `i_n_ka`) in the `*_3ph` modes; new rule *Neutral current < Neutral conductor rating* passes in 10 projects, no failures; no other change. ADR 0038: new fields (`soil_resistivity` on *Earthing*, grid `r_b`) in `model.json`, `report.txt`, `undo.json`, `d8.json`; L-G currents change only in `cov_earthing` and `cov_multisheet` (below) |
| `python -m modern.backend --write-docs`, `--write-schemas` | no change |
| `npm run check`, e2e, desktop app check of the *Earthing* page | **not run** (no frontend file changed; the page is schema-driven, `project.settings` lists the new field) |
| Baseline update | **not done**: pending owner approval, together with B01 |

L-G currents (kA, max / min) that change, all modes:

| Project | Nodes | Before | After | Why |
| --- | --- | --- | --- | --- |
| `cov_earthing` | IT zone B3 (`r_grid` 10 Ω at the source busbar) and the busbars below | 0.025 / 0.023 | 26.9 / 21.5 | Cables with PEN (default CPE *Neutral*) are a metallic return to the source; RA no longer in series |
| `cov_earthing` | IT zone, far end of W4 | 0.025 / 0.022 | 1.34 / 0.78 | Same |
| `cov_earthing` | TT zone B4 (`r_grid` 50 Ω at the source busbar) and below | 0.005 / 0.0046 | 26.9 / 21.5 | Same: the TT zone cables have a PEN in the test project (cable data decide, ADR 0038 §1; E-16 will flag such data) |
| `cov_earthing` | TT zone, far ends of W5, W6 | 0.005 / 0.0045 | 0.56 / 0.33 | Same |
| `cov_multisheet` | Sheet 1 board and the busbars below | 0.025 / 0.023 | 8.18 / 7.08 | PE return in parallel with the electrode |
| `cov_multisheet` | Sheet 2/3 boards and far ends | 0.0025–0.025 | 1.2–2.9 | Same |

Rules that change: `cov_earthing` W4–W6, X3–X5 and `cov_multisheet` W1,
W2, W12, W13, W21, X1, X12, X22, X23 now pass the disconnection and CPE
rules that failed with RA in series. The IT zone L-G current is not a
first-fault current in either version (ADR 0039 covers the second fault).

## 2026-12-08 — `cov_earthing`: TT zone cables without a protective conductor

Owner decision of 2026-12-08: the TT zone of the coverage project gets cables
with CPE *None* (W5, W6), so the zone matches its label under ADR 0038 (the
default CPE *Neutral* made it a metallic return to the source).
`tools/baseline/build_earthing_project.py` changed; `cov_earthing.gepro`
regenerated (a rebuild with the unchanged script first gave the same results
as the committed file).

| Check | Result |
| --- | --- |
| Capture of the rebuilt project against the ADR 0038 capture | L-G at the far ends of W5 and W6 (X4, X5): 0.564 / 0.328 kA → 0.005 / 0.0045 kA (max / min), the same as before ADR 0038 (RB 50 Ω in series; no electrode at the loads). W5, W6, X4, X5 fail the disconnection and minimum CPE rules again, as before ADR 0038. TT busbar B4 and the nodes before the cables keep 26.9 / 21.5 kA (fault at the source busbar) |
| `tests/services/test_earthing_service.py` | 4 passed |
| Baseline update | **not done** (pending owner approval with B01) |

## 2026-12-09 — Earth fault return path: one nodal network per LV zone (ADR 0038)

Owner decision of 2026-12-09: replace the per-path ladder and its meshed
fallback (with the rules check warning) by one two-layer nodal network per LV
zone. Also in this pass (2026-12-08/09): concise tooltips with option lines
(UI guidelines), earth resistivity on all lines.

| Check | Result |
| --- | --- |
| `tests/engine/test_returnpath.py` | 20 passed: closed form and limits, TT, two-electrode chain against a hand solution (unchanged expectations from the ladder), parallel routes and parallel sources against equivalent radial zones, meshed network now below 3·RA |
| Baseline capture against the previous capture (after the earth resistivity change) | identical in 17 projects; `cov_multisheet` one node (sheet 2 entry, (0, 8)/(2, 0)): L-G 2.8764 → 2.8768 kA max, 1.8037 → 1.8042 kA min, because the electrodes of the neighbouring branches now take part. No rule change |
| `pixi run -e test test` | 692 passed, 13 skipped, 30 failed: the same comparisons with the stored baseline as in the 2026-12-08 entry (18 baseline projects, 12 service tests) |
| Baseline update | **not done** (pending owner approval with B01) |

## 2026-12-09 — Q01 traceable data tables

Cable data moved from `line.py` to `gelectrical/database/standards/`
(`current_capacity.json`, `derating.json`, `conductors.json`, each with its
standard, table and column), read by `gelectrical/core/standards.py`.
Published values: IS 732:2019 (adopting IEC 60364-5-52 and -5-54), IS 3043:2018,
cross-checked with IEC 60364-5-52:2001 Table C.52-1.
`tools/standards/transcribe_is732.py` transcribes Tables 21–24 and 29–32 to
`tests/engine/data/is732_current_capacity.json`.

| Check | Result |
| --- | --- |
| Table attributes of the four line classes against `HEAD` (separate worktree, `repr`) | 43 attributes identical |
| Baseline capture against the previous capture | identical in all 18 projects |
| `tests/engine/test_standards.py` | 90 passed, 25 strict xfail. Formulae A1, A2, C, D1, E reproduce all 620 published cells (with 47.5 mm² for 50 mm²) except one (Table 21 copper A1 240 mm²: 320 against 321 A). Grouping and temperature factors equal Tables 33–39; k factors within 1 of Tables 3, 58–62; IS 3043 Table 11A k1 within 1 |
| Findings (strict xfail, backlog) | C14: B1 and B2 formulae exceed the tables above about 120 mm², up to +11.2 % (aluminium XLPE three loaded, 300 mm²); C15: 50 mm² used instead of 47.5 mm²; C01: D2 = 1.1·D1 is −5 % to +11 % against the published D2 column |
| `pixi run -e test test` | 782 passed, 13 skipped, 25 xfailed, 30 failed (the stored-baseline comparisons of the earlier entries) |

## 2026-12-09 — Q02 standards conformance suite

| Check | Result |
| --- | --- |
| `tests/services/test_iec60909_4.py`: IEC TR 60909-4:2000 clause 3 (LV system Un = 400 V, figure 6, table 3 data) built through the backend services | Table 4a reproduced: Ik″ 34.62 / 34.12 / 6.94 kA (published 34.62 / 34.12 / 6.95), ip 70.86 / 69.07 / 10.36 kA (70.85 / 69.10 / 10.38), Ik1 35.71 / 34.98 / 4.83 kA (35.64 / 34.98 / 4.83); largest difference 0.18 % (Ik1 at F1) |
| `test_standards.py` gG fuse-links (IEC 60269-1:1998 Tables 2, 3, 6) | The generic gG model of every rating 16–1250 A lies on the conventional currents and times, the gates and the 0.01 s I²t limits |
| Library gG curves against the gates (3 % digitising tolerance) | 16 of 39 curves outside, recorded in the test (backlog C16): Schneider gG DIN-NH upper curves above Imax(5 s), up to 16 % (125 A, 200 A); L&T gG-HF 16 A and 63 A |
| k factors, B.52 spot values | in the Q01 entry |
| `tests/engine/test_standards.py` | 111 passed, 25 strict xfail |

## 2026-12-09 — E05 IT second fault (ADR 0039)

| Check | Result |
| --- | --- |
| Measured before the change (`cov_earthing`, IT zone of T2) | L-G minimum 21.45 kA at B3, 0.783 kA at X3: TN-like (IT transformer modelled as Dyn; metallic return of W4, RB not in the loop); used by the disconnection rules |
| `tests/services/test_it_second_fault.py` against hand calculations | 5 passed: interconnected without neutral (I_2nd = c_min·U/(2·Zs), equal to √3/2 of the L-G minimum), with a distributed neutral (1/√3 of that), two groups with separate electrodes (RA 20 Ω in the loop; E-18 fails with a 16 A MCB, passes with a 30 mA RCBO), neutral earthing reactor not in the loop |
| Baseline capture against the capture of `HEAD` (separate worktree) | results identical in 17 projects; every project gains the stored field `neutral_distributed` (model, undo and D8 records). `cov_earthing`: new node results at B3/Q4/W4 nodes (I_2nd 18.58 kA, interconnected) and X3 (0.678 kA); W4 and X3 move from the automatic disconnection rules to E-17 (pass); the report lists *Neutral distributed (IT)* for T2 and the new node results |
| `pixi run -e test test` | 814 passed, 13 skipped, 25 xfailed, 30 failed (the stored-baseline comparisons of the earlier entries) |
| Baseline update | **not done** (pending owner approval with B01) |
| Not run | `npm run check`, `npm run e2e` (no frontend change; the inspector shows the field through `status_enable`) |

## 2026-12-09 — E03 MV return path and earth potential rise (ADR 0038 step 2)

Touch voltage data: IS 3043:2026 Table 2 with a 10 s point derived from
IS/IEC 60479-1 Table 1 and Figure 20 (supplied by the owner, 2026-12-09).

| Check | Result |
| --- | --- |
| `tests/engine/test_standards.py` (touch voltage) | 3 passed: table and interpolation; 75 V at 10 s from Z_T (50 %) and c2 = 50 mA; the body currents behind Table 2 fall with the duration within the c2 limits |
| `tests/engine/test_returnpath.py` | 31 passed: MV zones use the model; earth current of one section against I_E/I = (Z_ss − Z_cs)/(Z_ss + R); earth return only; custom armour, trefoil and flat sections reproduce the loop; screened cable R0 = R1 + R_screen and X0 = 3·X_m − 2·X1 against hand values; single point and cross-bonded give an earth return |
| `tests/services/test_mv_earth_potential.py` (11 kV, 2 km 240 mm² Cu trefoil, RE 1 Ω, RB 0.5 Ω) | 4 passed. Both ends bonding: I_k1 8.89 kA at B2, I_E 1.79 kA (20 %), EPR 1793 V, received at B1 897 V. Single point: I_k1 2.80 kA, all through earth, EPR 2804 V. E-14 and E-15 (5 s, U_Tp 76 V) fail; E-15 halves Uf with a second LV electrode |
| Baseline capture against the capture after E05 | L-G currents and rules identical in all 18 projects. New node results `epr_v`, `i_e_ka`, `epr_received_v` at the earthed nodes of `cov_earthing` (TT source electrode: received 250 V) and `cov_multisheet`; projects with *Line (Custom Geometry)* store the new screen fields |
| `pixi run -e test test` | 832 passed, 13 skipped, 25 xfailed, 30 failed (the stored-baseline comparisons of the earlier entries) |
| Baseline update | **not done** (pending owner approval with B01) |
| Not run | `npm run check`, `npm run e2e` (no frontend change; new line types and fields are schema driven) |

## 2026-12-10 — Earthing code structure S01–S06 (ADR 0042)

| Check | Result |
| --- | --- |
| Refactor of 2026-12-09 (rules split, `NetworkModel` queries, comments) | baseline capture byte-identical to the capture of the previous commit (separate worktree), all 18 projects |
| S01–S05 (expression rules, zones from the graph, one short-circuit step, grid anchors, `fault_protection_model`) | baseline capture byte-identical, all 18 projects |
| S06 RA from metallic groups (ADR 0042) | analysis results, reports and rules identical; only the per-node RA of `topology.json` moved in `cov_earthing` (2 nodes, 50 → 0 Ω) and `cov_multisheet` (11 nodes 10/100 → 9.09 Ω, 3 switched-off nodes 10 → 0 Ω); values in the ADR |
| `tests/engine/test_returnpath.py` | 32 passed (new: RA follows the metallic return) |
| `pixi run -e test test` | 833 passed, 13 skipped, 25 xfailed, 30 failed (the same stored-baseline comparisons as before the work) |
| Baseline update | **not done** (pending owner approval with B01) |
| Not run | `npm run check`, `npm run e2e` (no frontend change) |

## 2026-12-10 — B01 baseline update and branch close checks

Owner approval of the baseline update for ADRs 0037 to 0042 (2026-12-10).

| Check | Result |
| --- | --- |
| Fresh capture (`baseline-capture --out <scratch>`) against `tests/baseline/` | Same file set. Differences: `results.json` and `rules.json` (earthing rules, per-circuit time limits, neutral current, L-G with the return path), `node_results.json` (EPR, IT second fault, return path basis), `sc.json` and `pp_input.json` of `cov_earthing` (custom geometry Z0, ADR 0038), `topology.json` RA of `cov_earthing` and `cov_multisheet` (ADR 0042), `model.json`, `undo.json`, `d8.json` and `report.txt` (settings page move, new fields). Environment: machine, fonts and lock hash only |
| Baseline update | data files copied from the capture; drawing PNGs, `status.json` and `environment.json` restored from `tests/baseline/`; `baseline_reason` extended |
| `pixi run -e test test` | 863 passed, 13 skipped, 25 xfailed, 0 failed |
| `npm run check` | passed (format, boundary, licences, type check, Vitest 271 tests, story tests 44, builds) |
| `npm run e2e` | 29 passed |
| Settings page order in the shell | `cargo test --lib`: new `backend_messages_keep_key_order` passes (`serde_json` `preserve_order` keeps the backend page order through the shell's `Value` round trip) |
| Not run | `npm run build-storybook` (no frontend change); visual check of the dialog in the Tauri window |

## 2026-12-10 — Labels inside element boxes (desktop and browser)

| Check | Result |
| --- | --- |
| Cause | the backend measures label widths with the font's own advances (46.97 units for "IS1180, EEL2"); at the small on-screen size Chromium drew 49.83 units, and WebKitGTK also ran past the box |
| Fix | scene label lines carry their measured `width`; SVG views draw them with `textLength` and `lengthAdjust="spacing"` |
| `modern/e2e/labels.spec.ts` | passes (no label outside its box on `sample.gepro`, `cov_earthing`); fails with 19 overflows without the fix |
| Desktop app (WebKitGTK, `npm run tauri:dev`) | owner checked 2026-12-10: labels fit |
| `npm run check`, `npm run e2e` | passed; 31 e2e tests passed |

## 2026-12-10 — E06 Earthing inputs and nodes without an earth return path (ADR 0043)

| Check | Result |
| --- | --- |
| "Before" capture (clean `master` worktree) against `tests/baseline/` | identical (environment only) |
| Capture after the change against `tests/baseline/` | numeric changes only at nodes without an earth return path: `cov_radial_lv` (1 node), `sample` (2), `kerala_inspectorate_sample` (1), `cov_earthing` (X4, X5; EPR received at B4 250 V → 0); values in the ADR implementation notes. Rules: new E-20 passes, no-return warnings, disconnection failures for W2/X2 in `cov_radial_lv`. Stored fields (`model.json`, `d8.json`, `report.txt`) follow the new field codes. Drawing PNGs: sub-pixel text differences only (not checked by the compare) |
| `tests/engine/test_earthing_inputs.py` | 32 passed (fields, migration rows, no-return cases, E-19 to E-21) |
| `pixi run -e test test` | 853 passed, 13 skipped, 25 xfailed, 42 failed: all stored-baseline comparisons (`test_baseline`, report text, service analysis, MCP voltage test rules) and the chart fixtures of `sample` and `cov_radial_lv` |
| Baseline and chart fixture update | **not done** (pending owner approval) |
| Not run | `npm run check`, `npm run e2e` (no frontend code change; inspector is schema driven) |

### Revision after the owner review (2026-12-10)

Changes: transformer RE also at the HV node, unbonded neutrals (TT, IT
*Separate*), no earth-fault current from isolated neutrals, RA as the
Thevenin impedance of the return layer, E-21 on IEC cables, E-14 matched on
sources; UI: trefoil and flat cable images, tooltip closes when the pointer
moves onto it, *Earthing* group on busbars, MV and LV earthing groups on
three-winding transformers, headings without a visible field hidden in the
inspector, rules messages in red (failed), amber
(warnings) and green (passed).

| Check | Result |
| --- | --- |
| Capture against the last approved baseline | changes as listed in ADR 0043 implementation notes (before/after table, RA, rules) |
| `pixi run -e test test` | 860 passed, 13 skipped, 25 xfailed, 42 failed: all stored-baseline comparisons (17 `test_baseline`, 13 service analysis, 10 report text, MCP voltage test) and the chart fixture of `cov_radial_lv` |
| `npm run check` | passed |
| Dev app (`npm run dev`, `cov_earthing`) | rules messages: failed red, warnings amber, passed green, same layout |
| Baseline and chart fixture update | **not done** (pending owner approval) |
| Not run | `npm run e2e`, `npm run build-storybook`; tooltip and inspector groups not checked by hand in the app |

## 2026-12-11 — Transformer protection and X0 of core returns (ADR 0044)

| Check | Result |
| --- | --- |
| Capture against the E06 capture | short-circuit currents unchanged; `pf_3ph` voltage drop and unbalance in the 6th decimal (`sample`); new node result `lg_hv_factor`; transformer protection rule outcomes unchanged; damage curves changed |
| `tests/engine/test_transformer_protection.py` | 13 passed (C57.109 categories and curves, Dyn factor, HV side markers, X0 of reduced cores) |
| `pixi run -e test test` | 873 passed, 13 skipped, 25 xfailed, 42 failed: the same stored-baseline comparisons as for E06 and the chart fixtures `coordination-sample-s1.json`, `coordination-radial-lv.json` |
| Baseline and chart fixture update | **not done** (pending owner approval) |

## 2026-12-11 — Cable ratings from IS 732 tables, methods F and G (ADR 0041, C05)

| Check | Result |
| --- | --- |
| Capture against the ADR 0044 capture | ratings change for exactly the four cables of ADR 0041 (`sample` W2, W4 192 → 197 A; `kerala_inspectorate_sample` W2 271 → 282 A, W3 209 → 214 A) with their loading; no rule outcome changes; new rule *Current rating given by IS 732 for the size and method* passes for every IEC cable |
| `tests/engine/test_standards.py` | element rating equals the transcribed cell for every material, insulation, loaded conductors, method (A1 to G), arrangement and size; 50 mm² test now a normal test |
| `pixi run -e test test` | 883 passed, 13 skipped, 24 xfailed, 42 failed: the same stored-baseline comparisons and two chart fixtures as before |
| Baseline and chart fixture update | **not done** (pending owner approval) |
| Not run | `npm run e2e`; the F and G laying types and images not checked by hand in the app |

## 2026-12-11 — Shared substation earth and stress voltages (ADR 0045, E07, C18)

| Check | Result |
| --- | --- |
| Capture against the ADR 0041 capture (same tree, changes stashed) | 17 of 18 projects identical; `cov_multisheet`: new E-22 pass on T1 and new node result `uf_v` (0 V, since its transformer HV node has EPR 0 with the grid drawn there, backlog C20; `uf_v` is now written only above 0) |
| `tests/services/test_mv_earth_potential.py` | coupled EPR, earth current into RE and board voltage equal the closed form RE ∥ (Z_ss + RA); E-15 1675.2 V (before 896.7 V with the 0.5 factor); E-22 for TN-a, TT-a, TN-b |
| `tests/engine/test_standards.py` | Table 44.A2 values and the 5 s boundary |
| `pixi run -e test test` | 885 passed, 13 skipped, 24 xfailed, 42 failed: the same stored-baseline comparisons and two chart fixtures as before |
| Baseline and chart fixture update | **not done** (pending owner approval) |
| Not run | `npm run check`, `npm run e2e` (no frontend change); Table 44.A1/44.A2 transcription not checked against the standard text |

### Presentation revision (2026-12-11, owner review)

| Check | Result |
| --- | --- |
| Capture against the ADR 0041 capture | no value moves; captions UE, IE, UE (other faults, max), Uf; UE/IE rows dropped where 0 (metallic return); `lg_hv_factor` leaves the node results (6 projects) and appears on transformers; transformer results Uf, UTp, U1, U2, U1/U2 permissible (`cov_multisheet`); report text follows |
| `tests/services/test_mv_earth_potential.py` | 6 passed (adds the transformer results and the LV board rows) |
| `pixi run -e test test-services` | 208 passed, 13 skipped, 24 failed: the same stored-baseline comparisons |
| `pixi run -e test python -m pytest tests/engine` | passed except the two chart fixtures pending approval |
| `--write-docs`, `--write-schemas` | `ResultField.json` gains `tooltip` |
| `npm run check` | passed |
| Not run | `npm run e2e`; tooltips on result rows not checked by hand in the app |

### Second review (2026-12-11, owner): applicable values, plain text, coordination

| Check | Result |
| --- | --- |
| Coordination HV side markers | `protection._result_nodes` read the HV share from the live project, which is never analysed, so the HV side markers were missing after the share left the node results; now read from the analysed copy. New `test_coordination_hv_side_marker` (sample.gepro, ratio 1/√3) fails without the fix and passes with it |
| Capture against the presentation capture | no value moves; added rows only: UE, IE (and UE (other faults, max)) shown with 0 at earthed nodes in 14 + 3 node results, Uf 0 at 16 + 3 LV nodes (`cov_earthing`, `cov_multisheet`, `cov_radial_lv`); captions of E-15, E-22 and the no-return warning reworded, which reorders the rules lists |
| `pixi run -e test test` | 887 passed, 13 skipped, 24 xfailed, 42 failed: stored-baseline comparisons (`test_baseline`, `test_service_analysis_matches_baseline`, `test_report_text_equals_baseline`, the MCP voltage test baseline) and the chart fixtures, all pending the owner's baseline approval |
| Not run | `npm run e2e` (no frontend change in this pass); result tooltips not checked by hand in the app |

## 2026-12-11 — TT boards fed from TN, one-end return conductors, E-15 per TN board (ADR 0046)

| Check | Result |
| --- | --- |
| Capture against the ADR 0045 commit (7d239c3, separate checkout) | no value moves; return conductor selection list has four entries in every project; `cov_multisheet`: E-15 pass entries and UTp 478 V on its two TN boards outside the substation, transformer UTp unchanged (478 V) |
| First capture | transformer UTp in `cov_multisheet` moved 478 V → 76 V: with Uf 0 from every fault the smallest-margin choice took an unrelated long fault. Fixed (faults that raise nothing are left out; fallback to the source's own HV fault), re-captured as above |
| `tests/services/test_tn_tt_board.py` | 8 passed: node results unchanged by a one-end connection; source end fault 1.04 kA (min) equal to the closed form; line check passes (source end) and fails (load end, not connected); E-22 on B4 U2 = 2033 V fails; TN-C-S neutral at the split B6; armour at both ends U2 = 257 V passes; no E-15 without TN boards outside the substation; E-15 on B5 and on T1 |
| `tests/engine/test_earthing_inputs.py` | 47 passed (adds return bonding, metallic loop, per-fault transfer, worst fault pairing) |
| `tests/services/test_mv_earth_potential.py` | passed; `test_stress_voltage_rule` used a dict as a folder name, refused on Windows (failed before this change too); now one folder per run |
| `pixi run -e test test` | 903 passed, 14 skipped, 24 xfailed, 42 failed: the stored-baseline comparisons and chart fixture already pending since ADR 0045 (run before the zero-voltage fix; the earthing modules were rerun after it) |
| Baseline update | **not done** (pending owner approval, together with ADR 0045) |
| Not run | `npm run check`, `npm run e2e` (no frontend change; the new select values and result rows not checked by hand in the app) |

## 2026-12-11 — Baseline update for feat/earthing-inputs and ADR 0046 (owner approval)

Owner approved the stored baseline update on 2026-12-11 for ADRs 0041,
0043, 0044, 0045 and 0046 (the result changes recorded in their entries
above). Done as for B01 (2026-12-10): the data files re-captured, the
stored drawings, `status.json` and `environment.json` kept, and
`baseline_reason` extended.

| Check | Result |
| --- | --- |
| Fresh capture against the stored baseline | 17 of 18 projects differ (`edge__empty` identical): model, undo, D8, curves, topology, rules, results and report files; 425 data files replaced, no file added or removed |
| Drawings | not replaced: raster differences of 0.8–1.8 % are notes only on this machine (fonts differ from the baseline environment), as in the B01 update |
| Chart fixtures (`tools/charts/export.py fixtures`) | `coordination-radial-lv.json` and `coordination-sample-s1.json` regenerated (ADR 0044 damage curves and HV share); the other four unchanged |
| `pixi run -e test test` | 946 passed, 14 skipped, 24 xfailed, 0 failed |
| `npm run check` | passed: Prettier, boundaries, licences, tool tests, `vue-tsc`, Vitest (EngineeringUI 35 files / 272 tests including the Storybook story tests; app 6 files / 44 tests), library and app builds |
| Not run | `npm run e2e`, `npm run build-storybook`; drawing rasters not re-captured on the baseline font environment |

## 2026-12-11 — Earth networks, phase 1 (ADR 0047)

Internal model only: earth networks built from the existing inputs, the
return path solver, RA and the IT second fault read them; `earth_entries`,
`substation_earth_links` and `AttachedEarth` retired. No input, file or
intended result change.

| Check | Result |
| --- | --- |
| `pixi run -e test test-baseline` | 41 passed: stored baseline identical on every project |
| `tests/engine/test_earth_networks.py` (new) | 10 passed: networks from the inputs, three-winding windings apart, zones joined by a shared RE (not by an ideal RE or TN *Separate*), elements off the in-service graph, entries counted once per network, per-node and network forms equal, two boards sharing one electrode |
| `tests/engine/test_earthing_inputs.py` | `earth_entries` test rewritten against the earth model; passed |
| `pixi run -e test python -m pytest tests --ignore=tests/test_baseline.py` | 915 passed, 14 skipped, 24 xfailed |
| Not run | `npm run check`, `npm run e2e` (no frontend, backend method or schema change) |

### Owner review (2026-12-11): TN *Separate*, parallel elements, elements out of service

ADR 0047 section 8 corrected (owner approval): the transformer tank and
the LV protective conductors are separate points, so *Separate* in TN
keeps the LV protective conductors on RB. Earth zones are read from the
element list instead of the network graph (a second transformer or line
between the same two nodes was lost; a changeover switch now joins the
terminal of its position, as in pandapower). Elements out of service drop
all their earthing (owner decision, option B), E-19 included.

| Check | Result |
| --- | --- |
| Constructed network, two parallel TN transformers, *Separate*, RB 5 Ω each (against commit 16c0c14) | LV source earth 5 → 2.5 Ω, RA at the LV board 5 → 2.5 Ω, dz0 at a board behind an earth-return cable 45 → 37.5 Ω. With *Linked* (RE 2 Ω each) the solve does not move; the earth resistance reported at the LV node 2 → 1 Ω |
| First full run (`pixi run -e test test`) | 955 passed, 3 failed: `cov_advanced` L-G current 0 at two nodes behind changeover switch K8 (three nodes): the element-list zones took two-node elements only. Fixed (`_element_links`), test added |
| `cov_advanced` baseline, service analysis and report text | 3 passed after the fix |
| `tests/engine` | 677 passed, 1 skipped, 24 xfailed (13 tests in `test_earth_networks.py`) |
| Not run | `npm run check`, `npm run e2e` (no frontend change) |

### Full suite after the changeover fix (2026-12-13)

| Check | Result |
| --- | --- |
| `pixi run -e test test` on `master` (9625348) | 960 passed, 13 skipped, 24 xfailed (7 min 8 s). Baseline identical; drawing rasters reported, not checked, as usual for the headless capture |

## 2026-12-13 — Open switching devices keep the PE (ADR 0048, backlog C24)

Branch `feat/c24-open-devices-pe`. Return path code cleanup (one input
form for `solve_zone`, `ZoneSolution`, `return_impedances` on the shared
layer build, `NetworkModel.element_links`, visible basis for an unsolved
zone), open switching devices as return-only links, IT second fault on
the earth network model. Intended result change in `cov_multisheet`
only; owner approved the values on 2026-12-13.

| Check | Result |
| --- | --- |
| `tests/engine/test_open_devices.py` (new) | 8 passed: open device as a bond between zones, unselected way of a changeover, line out of service joins nothing, RA equal with the device open or closed, supplied side keeps the electrode beyond the open device (loop equal to the closed case, different without the electrode), de-energised board receives the HV fault voltage (equal to the closed case), BOND joins return layers only, IT second fault counts a shared electrode once |
| `tests/engine` | 680 passed before the new file; return path, earth network and earthing input tests moved to the new API with unchanged expected values |
| Baseline capture, every project, against the stored baseline | Identical except `cov_multisheet`: RA at the Q14 outgoing terminal none → 9.188 Ω and at the W14 end none → 9.212 Ω; Uf 0 V shown at both (new rows); rule results identical. Earth-fault currents and one EPR differ in the 15th digit, within tolerance |
| First capture, rejected | Solving every zone with an attached electrode added basis rows (correction 0) in `cov_advanced` and basis and Uf 0 V rows in `cov_earthing` (grid ideal neutral on the substation earth node, C20); the no-electrode shortcut now gives way only to electrodes beyond an open device |
| `pixi run -e test python -m pytest tests/engine tests/services` | 927 passed, 13 skipped, 24 xfailed; 2 failed: `cov_multisheet` service analysis and report text against the stored baseline (the intended change above) |
| `pixi run -e test test` (before the last test fix) | 966 passed, 4 failed: the three `cov_multisheet` baseline checks and the new transferred-voltage test, whose network had the grid's solid neutral on the fault node (rebuilt with an HV cable, now passes) |
| Not run | `npm run check`, `npm run e2e` (no frontend, backend method or schema change) |

### Baseline update (owner approval 2026-12-13)

| Check | Result |
| --- | --- |
| `baseline-capture --reason "ADR 0048" tests/projects/cov_multisheet.gepro` | `node_results.json`, `results.json` (six modes), `topology.json` and `report.txt` kept; `model.json`, `curves.json`, `pf.json`, `sc.json` (last-digit noise only), drawings and `environment.json` restored; `baseline_reason` extended |
| Baseline, service analysis and report text checks | 90 passed, 13 skipped |
| `pixi run -e test test` | 970 passed, 13 skipped, 24 xfailed |
| Not run | `npm run check`, `npm run e2e` (no frontend, backend method or schema change) |

## 2026-12-14 — Line earth resistivity on every line but bus trunking (ADR 0038 amendment)

Owner decision 2026-12-14. The *Earth resistivity* field shows and applies
on every line except bus trunking; before it applied to underground lines
only, which silently replaced the value that *Line (Custom Geometry)*
files of version 1.1 store (and that version used) with the project value
on overhead geometries.

| Check | Result |
| --- | --- |
| `tests/engine/test_returnpath.py` resistivity tests rewritten (shown on every line but bus trunking; own value applies on a cable not in the ground; overhead custom line keeps its own value) | passed; `tests/engine` 688 passed, 24 xfailed |
| `baseline-capture --out` (all 18 projects) against the stored baseline | No calculated value moved (the overhead custom lines of `sample` and `cov_radial_lv` store 100 Ω·m, the project value). Differences: `soil_resistivity.status_enable` in `model.json` (14 projects) and the new *Earth resistivity* row on each line in `report.txt` (33 rows "0 Ohm.m", 3 rows "100 Ohm.m") |
| Baseline update | `model.json` patched (the listed `status_enable` flags only) and `report.txt` taken from the capture, keeping `-0.0 MW` in `edge__unusual_values` (sign noise); every project matches the capture; `baseline_reason` extended |
| `pixi run -e test test` | 970 passed, 13 skipped, 24 xfailed |
| Not run | Sphinx build of `docs/features.md` (Sphinx is in no pixi environment; one sentence changed); `npm run check`, `npm run e2e` (no frontend change; the inspector shows the field from its `status_enable` flag) |

## 2026-12-14 — Earth networks, phase 2a: project list and file version 2 (ADR 0047)

Branch `claude/lucid-brahmagupta-zumzlm`. Earth networks become a project
list (`proj_earth_networks`); source windings and busbars connect to them
by uid; file version 2 with `migrate_v1_to_v2`; backend
`earthnetworks.get` / `earthnetworks.set`. No intended result change.

| Check | Result |
| --- | --- |
| `baseline-capture --out` (all 18 projects) against the stored baseline | No calculated value moved: `pf`, `sc`, `results.json`, `node_results.json`, `topology.json`, `curves.json` identical on every project. Differences: `model.json` (removed `neutral_body`, `re_earth`, `re_ohm`, `rb_earth`, `rb_ohm`, `earth_electrode`, `r_electrode`; new `neutral_network`, `pe_network`, `body_network`, `earth_network`; new `earth_networks` list), `d8.json` (added-field counts), `undo.json` (difference counts and paths), `report.txt` (earthing field rows). Drawing rasters reported, not checked, as usual |
| Earthing engine tests (`test_earthing*`, `test_earth_networks`, `test_open_devices`, `test_returnpath`) | 148 passed; expected values unchanged (inputs given through the version 1 mapping) |
| Earthing service tests (IT second fault, return path flow, MV earth potential, TN-TT board, earthing service) | 26 passed; expected values unchanged |
| `pytest tests/engine tests/services tests/schematic` | 920 passed, 13 skipped, 24 xfailed; 11 failed: the report text of 10 projects against the stored baseline (earthing field rows, above) and the saved file version (test updated to version 2, passes) |
| Not run | Baseline update (owner approval pending), `npm run check`, `npm run e2e` (no frontend change yet), schema regeneration (no DTO change) |

### Baseline update (owner approval 2026-12-14)

| Check | Result |
| --- | --- |
| `baseline-capture --out` (all 18 projects) after the report caption fix | Same artefacts differ as above; report rows read e.g. "Neutral earth: RE G4 (ideal)", busbar "Earth electrode: None" |
| Baseline update | `model.json`, `report.txt`, `undo.json`, `d8.json` taken from the capture for every project; all other files kept; `baseline_reason` extended |
| `compare.py` capture against the updated baseline | 18/18 projects identical within tolerance (drawing rasters not checked) |
| `tests/test_baseline.py`, `tests/services/test_analysis_reports.py` (against the capture) | 68 passed, 13 skipped |

## 2026-12-14 — Earth networks, phase 2b: presets, clipboard, warnings, MCP (ADR 0047)

Branch `claude/lucid-brahmagupta-zumzlm`. Earthing system presets (one
undo entry with the field change), networks with the resistance not given
(left out of the analysis, warning), network records in clipboard text,
two new rules check warnings, undo fix of `earthnetworks.set`, MCP
`get_topology` networks and batch tool `edit_earth_networks`. No intended
result change on stored projects.

| Check | Result |
| --- | --- |
| `pytest tests` (baseline, engine, services, schematic) | 992 passed, 13 skipped, 24 xfailed; 4 failed in `test_properties.py` (service field change against the engine element: the service now applies the earthing preset). Test updated to apply the same preset on the engine side; rerun with the services touched: 104 passed |
| Regression baseline (`tests/test_baseline.py`, within the run above) | Passed: no stored artefact moved |
| New tests | Engine: presets per system, *Default*, grids, TT busbar `RA <ref>` without resistance (saved as null), a network without resistance left out (E-08 "RA given" fails, warning listed), earthed neutral without network. Services: list edit and undo, removed network clears and undo restores connections, presets with undo and label, value given with the system wins, new project default, paste into another project keeps the copied resistance. MCP: batch with `$ref`, change, delete, errors. Security: invalid network data in clipboard text refused |
| `tests/services/mcp_tools.json` | Reviewed: `get_topology` and `batch` descriptions, `edit_earth_networks` in the batch tool list; tools/list 8962 characters (budget 9000) |
| `--write-docs`, `--write-schemas` | No change |
| Not run | `npm run check`, `npm run e2e` (no frontend change), `headless` on sample files (no result change expected; the baseline covers the stored projects) |

### Owner review of phase 2b (2026-12-14)

No "not given" resistance (added electrodes are 10 Ohm); a selected
earthing system changes that element only; the grid neutral is on an earth
network (`Electrode`/`rb_ohm` migrated); the earth network editor; cable
return conductor list order.

| Check | Result |
| --- | --- |
| `baseline-capture --out` (all 18 projects) against the stored baseline | No calculated value moved: `pf`, `sc`, `results.json`, `node_results.json`, `topology.json`, `curves.json`, `rules.json` identical on every project. Differences: `model.json` (grid `rb_ohm` removed, `neutral_network` added; grid networks `RB <ref>` in the network list, which renumbers the later uids), `d8.json`, `undo.json` (field paths), `report.txt` (a "Neutral earth: RB G1 (ideal)" row per grid, 10 projects). Drawing rasters reported, not checked, as usual |
| `pytest tests/engine` | 706 passed, 24 xfailed |
| Services and MCP tests touched (`test_earth_networks_service`, `test_mcp`, `test_properties`, `test_services`, earthing service tests) | All passed |
| `npm run format:check`, `typecheck`, `build`; modern unit tests | Passed (44 tests) |
| `e2e/earthing.spec.ts` (local config using the installed Chromium) | 2 passed, including the new earth network editor test |
| Not run | EngineeringUI browser tests (their Chromium build is not installed here; EngineeringUI unchanged); the full `pytest tests` after these changes; baseline update (owner approval pending) |

## 2026-12-14 — Earth networks, phase 2c: overlay (ADR 0047)

- Service: `tests/services/test_earth_networks_service.py` 8 passed (new
  `test_overlay_marks_connections_and_open_return_ends`).
- Frontend: format check, typecheck and build pass; modern unit tests 44
  passed. EngineeringUI browser tests not run (the browser build they need
  is not installed here). `e2e/earthing.spec.ts` 3 passed, including the new
  overlay test; screenshots checked (badges, colours, panel).
- Full `pytest tests`: 970 passed, 27 failed, 13 skipped, 24 xfailed. All
  27 failures are stored-baseline comparisons (`test_baseline.py`, 17;
  report text, 10). They come from the grid neutral earth change of the
  owner review of phase 2b, not from 2c: `rb_ohm` replaced by
  `neutral_network` (model.json, d8.json, undo.json), the project's
  `earth_networks` key, and a "Neutral earth" report row per grid. No
  calculated value moved (power flow, short circuit, results, node results,
  rules identical). Baseline update awaits owner approval.

### Two earth terminals per winding; one earthing overlay (owner, 2026-12-14)

- `pe_network` removed from transformer and generator windings; the
  protective conductors follow the system (`pe_network_of`: TN, neutral's
  network; otherwise the body network). The earth network overlay merged
  into the earthing overlay (a zone or network shown alone).
- Engine tests: 708 passed, 24 xfailed. Service tests (report baseline
  comparisons deselected): 240 passed, 13 skipped.
- Frontend: format check, typecheck, build pass; modern unit tests 44
  passed; `e2e/earthing.spec.ts` 3 passed; screenshots checked.
- Baseline capture compared with the capture before this change: no
  result file differs (power flow, short circuit, results, node results,
  rules for all 18 projects). Stored files differ: model.json and d8.json
  (the field and its selection list gone), undo.json, and report.txt (the
  "Protective conductor earth" row gone, 6 projects). These add to the
  stored-baseline update that awaits owner approval.

### Baseline update (owner approval 2026-12-14)

Stored files only (model.json, report.txt, undo.json, d8.json of every
project), from a capture with the current engine: the grid's neutral
earth network (owner review of phase 2b) and the removed protective
conductor earth field (above). No calculated value moved. After the
update: `tests/test_baseline.py` and the report text tests 68 passed, 13
skipped; `compare.py` 18/18 projects identical within tolerance.

### Earthing overlay review (owner, 2026-12-14)

Rows no longer select; all earth network badges shown with the zones
(point and network name), filtered by a zone shown alone; fixed panel
width. Frontend: format check, typecheck, build pass; modern unit tests 44
passed; `e2e/earthing.spec.ts` 3 passed (checks the panel width does not
change); screenshots checked. No engine change.

### Earth network badges (owner, 2026-12-14)

Badges use the standard designations RB/RE/RA (from the backend:
neutral, body, busbar by zone voltage) in the drawing font at the element text size (Drawing Font setting),
styled as a filled designation block and an outlined network name.
`tests/services/test_earth_networks_service.py` 8 passed (designations,
font size, an LV TT busbar gets RA). Frontend: format check, typecheck
pass; modern unit tests 44 passed; `e2e/earthing.spec.ts` 3 passed;
screenshot checked. No engine change; no result moved.

### Bus trunking earth return (ADR 0047 2d, 2026-12-14)

Engine tests for the split section, the return conductor choice, the
earth return zero sequence, one-end metallic loop and resistivity
changes (`tests/engine/test_returnpath.py`). Full suite: 1001 passed,
13 skipped, 24 xfailed, 4 failed: the stored model and report of the two
projects with bus trunking (`sample__sample`, `cov_radial_lv`), which
now hold the new fields *Width W*, *Height H* (0 mm) and *Return
conductor*. Baseline capture: results identical within tolerance on all
18 projects. Constructed before/after values in ADR 0047 section 2d.
Baseline update for the stored model and report approved by the owner
(2026-12-14): `model.json`, `undo.json`, `d8.json` and `report.txt` of
`sample__sample` and `cov_radial_lv` replaced from a fresh capture; no
result file changed. After the update: compare 18/18 identical within
tolerance; `tests/test_baseline.py` and the report tests 68 passed,
13 skipped.

### Coverage project `cov_earth_topology` (backlog Q06, 2026-12-14)

New project built through the services
(`tools/baseline/build_earth_topology_project.py`): T1 and T2 between the
same two nodes, W1 and W2 between the same two nodes (checked on the
network model), generator G5 out of service with RE and RB electrodes, a
normally open switch S1 to board B4 (RA 20 Ω), changeover K1 in position 2
(second supply G4/T6) to board B7 (RA 10 Ω). Diagnostics clean; the
analysis completes in all six capture modes; drawing checked. First
capture added to `tests/baseline/cov_earth_topology`; no existing
baseline file changed. Baseline tests for the project set, element codes,
analysis modes and the new project: 5 passed.

## 2026-12-14 — Earth networks, phase 3a and C20 (ADR 0047)

Worked-out TN/TT system and rule E-23 (declared and worked-out system
differ), and rule E-24 (supply grid drawn at a transformer HV terminal,
C20). Both are warnings; no calculated value moves.

- Unit tests (`tests/engine/test_earthing.py`): E-23 TN and TT mismatch,
  silent when the declared system matches, not above LV, independent of
  the source neutral's earth resistance (RB 0 and 100 Ω); E-24 for a grid
  at the HV terminal and through a generic line, silent for an overhead
  line with earth return, an isolated grid neutral and an LV/LV
  transformer. 10 passed.
- Full suite with E-23 only: 1019 passed, 14 skipped, 24 xfailed.
- E-23 over all sample and test projects: fires on none.
- Line path for C20 checked on constructed projects (values in ADR 0047,
  Phase 3 implementation): EPR at the transformer 0 V with the grid at the
  terminal, 562 V through an earth-return overhead line, 161 V through a
  screened cable.
- Baseline capture: 14/19 projects identical; the other 5
  (`cov_earth_topology`, `cov_earthing`, `cov_multisheet`,
  `cov_radial_lv`, `edge__unusual_values`) differ only by the added E-24
  warning in `rules.json`. Baseline update approved by the owner
  (2026-12-15): only the `rules.json` files of those 5 projects replaced
  from a fresh capture (603 lines added, none removed). After the update:
  compare 19/19 identical within tolerance; `tests/test_baseline.py` and
  the services baseline tests 66 passed.

## 2026-12-15 — Earth networks, phase 3b: inside the substation (ADR 0047)

E-15 decides "inside the substation" from the earth networks: exposed
parts on the substation earth RE, or joined to it or to the transformer
node by switching devices only.

- E-15 values (`tn_board_checks`) on all sample and test projects before
  and after: identical.
- Constructed case (values in ADR 0047, 3b): a board fed by a cable with
  its exposed parts on RE loses its E-15 entry (Uf 1853 V before); E-14
  at the transformer (1853 V) covers it. With its own electrode,
  unchanged.
- New service test `test_no_e15_on_a_tn_board_on_the_substation_earth`
  fails on the old code and passes; `tests/services/test_tn_tt_board.py`
  9 passed.

## 2026-12-15 — Earth networks, phase 3c: earth links (ADR 0047)

Earth links between networks: project list, additive file key
`proj_earth_links`, return path branches, service, MCP and dialog. No
value moves until a link is entered.

- Engine tests: 5 new in `tests/engine/test_returnpath.py` (link in
  parallel with an electrode, to an ideal network with reactance, from a
  board electrode to the source neutral earth, project links reaching the
  earth model and RA, invalid stored links dropped); engine suite 732
  passed, 24 xfailed.
- Service tests: links set with the networks, kept when networks are sent
  alone, saved and loaded, removed with their network and restored by
  undo; validation (same network, unknown network, no impedance,
  negative). MCP: links added with new networks by ref, changed and
  deleted. `tests/services/mcp_tools.json` updated for the `batch`
  description only (reviewed).
- Frontend: typecheck, app unit tests (44) and build pass; e2e
  `earthing.spec.ts` (3) passed with the preinstalled Chromium (the
  pinned Playwright browser is not installed here). The EngineeringUI
  browser tests could not start for the same reason (package unchanged).
- Constructed before/after values in ADR 0047, 3c.
- Full Python suite after 3c: 1031 passed, 14 skipped, 24 xfailed. Full
  e2e suite: 30 passed, 3 failed, none in the changed views: the label box
  check on `sample.gepro` and `cov_earthing.gepro` (likely the
  preinstalled Chromium's text measurement; a run of the earlier code was
  not possible here) and the help link (the documentation host is not
  reachable from this environment).

## 2026-12-15 — Report text of the line earth resistivity (backlog C26)

The report prints the earth resistivity a line uses: its own value, or
the project value marked "(project value)" where the input is 0
(`ElementModel.report_fields`, overridden by `Line`). Input fields and
calculations unchanged.

- Unit test `test_report_prints_the_earth_resistivity_used` passed.
- Baseline capture: only `report.txt` differs, on 11 projects, in 50 rows,
  each `0 Ohm.m` → `100 Ohm.m (project value)`; every other stored file
  identical. Baseline update awaits owner approval.

## 2026-12-15 — Return conductor of the generic line (backlog C28, ADR 0047 2e)

The generic line gets the return conductor distance and choice; with a
distance above 0 and R0n above R its return path is the split of Z1 and
Z0n with earth coupling, or an earth return from Z0g.

- New tests: 6 in `tests/engine/test_returnpath.py` (split, hidden choice,
  not connected, one end, ground sharing, other line types unchanged) and
  `test_e24_silent_with_a_generic_line_with_return_conductor_data`; passed.
- Full suite `pixi run -e test test`: 1016 passed, 14 skipped, 24 xfailed,
  22 failed, all in `tests/test_baseline.py` (the pending C26 and C28
  stored-file changes below). `test-services`: 245 passed, 11 failed, all
  `test_report_text_equals_baseline` (same cause).
- Baseline capture/compare: 8/19 identical. No result value differs. The
  differences: C26 report rows (11 projects, 50 rows); in `cov_radial_lv`
  the generic line's two new fields in `model.json`, the `alter_structure`
  flag on R and R0n, `undo.json` difference counts +4, `d8.json` +2 added
  entries, report row *Return conductor distance 0 mm*. Baseline update
  awaits owner approval.
- Constructed case (ADR 0047 2e table): distance 0 unchanged (3.64 kA,
  EPR 0 V, E-24 warning); 30 mm connected 6.17 kA, IE 0.33 kA, EPR 325 V;
  not connected 0.60 kA, EPR 602 V; E-24 silent in both.

## 2026-12-16 — Parallel elements in the network graph (backlog C23)

`NetworkModel.graph` is a multigraph with one edge per element (ADR 0047
section C23).

- pandapower check: two lines (and two transformers) between the same
  buses against one with `parallel=2`: bus voltages, unbalanced load flow
  voltages, 3-phase and 1-phase short-circuit currents identical.
- New tests (4) in `tests/engine/test_earthing.py`; each fails on the old
  graph and passes now. `test_parallel_transformers_both_count` now
  expects both transformers on the graph.
- Full suite: 1021 passed, 14 skipped, 24 xfailed; 22 failed in
  `tests/test_baseline.py` and 11 `test_report_text_equals_baseline`, all
  the pending C26/C28 stored-file changes.
- Baseline capture against the C28 capture: 18/19 identical; only
  `cov_earth_topology` `topology.json` differs (+2 edges, both parallel
  elements in the upstream and downstream searches). `rules.json` and all
  results identical. Baseline update awaits owner approval.

## 2026-12-16 — Generic line return conductor revised (backlog C28, ADR 0047 2e)

Owner review: Z0g (the zero sequence with the return conductor alone) is
the return conductor's loop, Z0n stays for the load flow. With the
conductor not connected at both ends the earth return Z1 + 3·Z_cs(D) is
worked out (as bus trunking) and shown read only; the earth fault power
model gets Z0g or that earth return. Library `line.csv`:
`return_distance_mm` for the 54 armoured MV cables (armour mean radius
from the catalogue geometry in `source/line.ods`).

- Tests in `tests/engine/test_returnpath.py` rewritten for Z0g (8 generic
  line tests, incl. the earth return, its resistivity dependence, Z0n on
  the load flow) and the E-24 test; passed.
- Constructed case with the library 3x240 A2XFY 11 kV, 2 km: D = 0
  6.35 kA, EPR 0 V, E-24 warning; armour connected 6.52 kA, IE 0.33 kA,
  EPR 326 V; not connected 0.60 kA, EPR 603 V; E-24 silent in both.

## 2026-12-16 — Baseline update: C26, C28, C23 (owner approved)

Stored-file changes only; no result value moves. Replaced only the files
`tools/baseline/compare.py` flagged, from a capture of the current code:

- C26: `report.txt` of 11 projects, 50 rows `0 Ohm.m` → `100 Ohm.m (project
  value)`.
- C28: `cov_radial_lv` `model.json`, `d8.json`, `undo.json` and
  `report.txt` (row *Return conductor distance D 0 mm*): the generic
  line's new fields.
- C23: `cov_earth_topology` `topology.json` (two parallel edges, both
  parallel elements in the searches).
- Removed `tests/projects/cov_earth_topology.gepro.bak`, committed by
  mistake with Q06.

After the update: compare 19/19 identical; `tests/test_baseline.py` and
`tests/services/test_analysis_reports.py` 71 passed, 14 skipped.

## 2026-12-16 — Network searches with parallel elements: run time (C23 follow-up)

Stabilisation review of the earthing module. The C23 searches walked
edge paths, whose number doubles at each pair of parallel elements in
series. Constructed chain of parallel cable pairs: 14 pairs, one
upstream search 1.6 s (old simple graph: 1 ms). The searches now walk
node paths and look at every element between two nodes: 1 ms at 14
pairs; `test_parallel_pairs_in_series_do_not_multiply_the_paths` (20
pairs, both cables of each pair found) runs in milliseconds.

- Analysis run time, this code against 29290e2 (before C23): sample
  2.78 / 3.24 s, kerala 1.14 / 1.31 s, cov_earth_topology 1.56 /
  1.65 s, cov_earthing 1.57 / 1.58 s, cov_radial_lv 1.43 / 1.41 s,
  many_sheets 1.27 / 1.26 s; earthing rules at most 0.04 s.
- Baseline capture and compare: 19/19 identical; `pixi run -e test test`
  1045 passed, 14 skipped, 24 xfailed.

## 2026-12-16 — Earthing module stabilisation review

- Return path solver checked against an independent two-layer solve
  (scratch scripts, not in the repository). One source per zone: exact.
  Several sources: the correction is worked out with ideal sources, error
  0.00-0.8 % on realistic cases, 2.7 % on an extreme one (backlog C31).
  Lines with *parallel* > 1 divide the shared earth path by the number
  of circuits: under 1 % on short LV feeders, up to 14 % on the loop and
  13 % on the EPR for 2 km MV circuits (backlog C30). No result changed.
- Frontend: `npm run check` passed (EngineeringUI browser tests need the
  pinned Chromium headless shell, run against a local link to the
  installed one: 272 passed); `npm run build` and `npm run
  build-storybook` passed. `npm run e2e` with this container's Chromium:
  30 passed, 3 failed. *Help and about* needs gelectrical.readthedocs.io,
  blocked by this container's network. `labels.spec.ts` (two tests) finds
  labels up to 0.65 drawing units past their boxes; no schematic, scene or
  font code changed since b860cd4, when it passed with the pinned
  Chromium, so this is the browser build here (not proven on the pinned
  one in this container).
- Earth networks dialog and the generic line inspector (return
  conductor fields) checked in the light and dark themes.

## 2026-12-16 — networkx in the earthing code (refactor, no result change)

`returnpath.py`, `earthnetworks.py` and rule E-15's substation search use
`networkx.utils.UnionFind`, connected components and multi-source
shortest paths in place of their own union-find, search and link-closure
loops (50 lines fewer). The nodal equations keep a fixed order.

- Baseline capture and compare (worktree at 46edeb6): 19/19 identical.
- `pytest tests` at 46edeb6: 1045 passed, 14 skipped, 24 xfailed.

## 2026-12-16 — Parallel circuits share the earth path (C30, ADR 0049)

- New tests: mutual impedance at the geometric mean distance; two
  circuits against the four conductors joined in parallel (exact);
  coupled sections of the IEC cable, the custom cable and the generic
  line keep the metallic loop and gain (n-1)/n*Z_m; earth return lines
  gain 3*(n-1)*Z_m in Z0 and (n-1)/n*Z_m*L in the loop; field shown only
  for parallel circuits; rule E-25. `pytest tests/engine`: 757 passed.
- Constructed cases (ADR 0049 Results): screened 11 kV cable 2 x 2 km,
  Ik1 max 6.9836 -> 6.9823 kA, EPR 152.8 -> 151.6 V; LV 3 x 0.3 km with a
  1 Ohm electrode, EPR 150.5 -> 147.3 V; overhead 2 x 5 km earth return,
  Ik1 max 1.6472 -> 1.4353 kA, min 1.1153 -> 0.9920 kA, EPR 1647 ->
  1435 V.
- Stored projects: spacing 0 everywhere, no value moves. With 0.1 m
  entered on their parallel lines (sample W2-W4, kerala W2,
  edge/unusual_values W2) still no value moves: those zones have no
  electrode, so no current returns through the earth.
- Baseline compare: 15 projects differ in stored fields only
  (`circuit_spacing_m` in model, d8 and undo files), report rows
  (*Spacing between parallel circuits 0 m* on parallel lines) and the
  E-25 warning (sample W2-W4, kerala W2, edge/unusual_values W2); no
  result value differs.
- Inspector field and tooltip checked in the light and dark themes.

## 2026-12-16 — Baseline update: C30 (owner approved)

Stored-file changes only; no result value moves. Replaced the 66 files
`tools/baseline/compare.py` flagged in 15 projects (model, d8, undo,
report and rules files), from a capture of 24c1ed4. After the update:
compare 19/19 identical; `tests/test_baseline.py`,
`tests/services/test_analysis_baseline.py` and
`tests/services/test_analysis_reports.py` 94 passed, 14 skipped.

## 2026-12-16 — R06: new cable defaults and project earthing data (owner approved)

[ADR 0050](../decisions/0050-new-cable-defaults-and-project-earthing-data.md).
New IEC cables are armoured XLPE, method D2, armour (steel wire 77 mm²)
as protective conductor; checked on a new element: ground temperature and
soil resistivity enabled, armour fields enabled, rating 107 A at 25 mm².
Nine projects corrected through the services (values in the ADR).

- `pytest tests/engine`: 757 passed, 24 xfailed.
- Full suite before the baseline update: 1027 passed, 29 failed (25
  baseline and report comparisons of the nine projects, chart fixtures,
  the MCP rebuild of voltage_test against the old baseline, the session
  test and the TN/TT board test), 14 skipped, 24 xfailed. The last two
  fixed in the tests (stored uids; builder cables keep PVC and A1); the
  affected service tests then 33 passed.
- Before/after values: ADR 0050 Results. No disconnection-time result
  changed. E-14 and E-15 now fail in the two samples and `cov_advanced`
  W2 fails the protective conductor heating check; the owner kept both.
- Baseline: 182 files in the nine projects replaced from a capture of
  aae8280; compare 19/19 identical. Chart fixtures regenerated (three
  coordination fixtures, one value each).
- After the update: full suite (`pixi run -e test test`) 1056 passed,
  14 skipped, 24 xfailed. The existing IEC TR 60909-4 test
  (`tests/services/test_iec60909_4.py`) checked against the owner's copy
  of Table 4a: all nine expected values agree.

## 2026-12-16 — Validation cases from published examples (V1, V2)

Built through the services like `tests/services/test_iec60909_4.py`;
expected values read from the owner's copies of the standards. Built
projects only: no baseline file changes.

- V1, IEC TR 60909-4 clause 4 (33/6 kV, two 15 MVA transformers, motors
  M1 5 MW and M2 3 x 1 MW), `tests/services/test_iec60909_4_mv_motors.py`:
  I"k without motors 14.78 kA, passes (0.2 %). With motors 19.12 kA
  against 19.55 kA: the motors enter as current sources of k*In without
  the voltage factor c (backlog C34); strict xfail. pandapower's motor
  element gives 19.554 kA and ip 48.91 kA (standard 49.02 kA, which adds
  the partial peak currents).
- V2, IEC 60909-3 Annex B.2 (132 kV, stations A, B, C, 40 and 100 km
  lines), `tests/services/test_iec60909_3_annex_b.py`: I"k1 in station B
  15.80 kA, passes (0.2 %). Station B's EPR (0.972 kV) not reproducible:
  tower earth chain and earth wire data (backlog C33).
- Not used: IEC TR 60909-4 clause 6 test network (power station units;
  not relevant for distribution, owner); IEEE Std 80 Annex B (grid
  design; with E08).
- `pytest` of the two new files: 2 passed, 1 xfailed.

## 2026-12-16 — Motors as impedances in the short circuit (C34, ADR 0051)

Three-phase motors enter the short circuit as pandapower's motor element
(IEC 60909-0 3.8 impedance, with the voltage factor c) in place of a
current source of k*In. Baseline not yet updated: waits for owner approval.

- V1 (`tests/services/test_iec60909_4_mv_motors.py`): I"k with motors
  19.554 kA against 19.55 kA, and ip 48.91 kA against 49.02 kA (0.2 %);
  3 passed, xfail removed.
- Capture against `tests/baseline`: only the four projects with motors
  differ. Ik3 max falls and Ik1 max rises by under 0.6 %: sample
  4.7190 -> 4.6985 kA and 20.0230 -> 20.0923 kA (EPR 2989.95 -> 2990.19 V),
  cov_advanced 9.0684 -> 9.0477 and 20.8677 -> 20.9060 kA, cov_radial_lv
  1.7124 -> 1.7038 and 11.6746 -> 11.7344 kA, cov_static_generation
  7.5920 -> 7.5812 and 27.8241 -> 27.8528 kA. No rules check result
  changed. Chart fixtures: fault current markers of four coordination
  fixtures move by the same amounts.
- Full suite (`pixi run -e test test`): 1047 passed, 13 failed, 14
  skipped, 24 xfailed. The failures are the baseline, report and chart
  fixture comparisons of the four projects, and the engine test of the
  old motor model (updated to the new model; its file then 39 passed).

## 2026-12-16 — Worst earth potential rise per earth network (C29)

`earthnetworks.overlay` returns the highest UE of each earth network from
the last completed analysis, marked stale after an edit; the earthing
panel shows it under the network's row. Display only: no result changes.

- sample: RE T1 2990 V (the UE of the transformer's node), RB G1 1495 V
  (the grid's neutral earth, kept on a copy of its network in the
  analysis, C20).
- `tests/services/test_earth_networks_service.py`: 11 passed (new test of
  the values, the grid copy and the stale flag). Earth, schema, protocol
  and MCP tests: 234 passed.
- `npm run check`: passed. e2e `earthing.spec.ts`: 4 passed (new test of
  the row text before and after an edit). Panel checked in the light and
  dark themes (screenshots).

## 2026-12-16 — Baseline update for C34 (owner approval)

- 61 files of sample, cov_advanced, cov_radial_lv and
  cov_static_generation replaced from the C34 capture; compare 19/19
  identical. Values as in the C34 entry above and ADR 0051 Results.
- Chart fixtures regenerated: four coordination fixtures, fault current
  markers only.
- Full suite (`pixi run -e test test`): 1061 passed, 14 skipped,
  24 xfailed.

## 2026-12-16 — RCD at the source end for TT boards fed from TN (C22, ADR 0052)

- (a) checked on the ADR 0046 test case with each return conductor
  option: only *Connected at both ends* joins B4 to the TN protective
  conductor, and E-23 already lists it. No new rule.
- (b) new warning E-26. `tests/services/test_tn_tt_board.py`: 12 passed
  (three new tests: warning with an MCB at Q1 for the three options that
  keep B4 TT, pass with a 300 mA RCBO, not listed where E-23 applies).
- Capture against `tests/baseline`: 19/19 identical (no project has a TT
  board fed from TN).
- Full suite (`pixi run -e test test`): 1064 passed, 14 skipped,
  24 xfailed.

## 2026-12-17 — Earthing coverage review and `cov_earth_cases` (Q06, E03)

- Review: rules and earthing inputs listed per project from the stored
  rules results and the loaded projects; findings in regression baseline
  §7.3.
- New project `tests/projects/cov_earth_cases.gepro`, built by
  `tools/baseline/build_earth_cases_project.py`: E-23 (both kinds), E-26
  (pass and warning), E-22 failing on TT boards, E-15 on the second
  substation and an earth link, now in the baseline. Values checked against
  the targeted tests: the TT boards with one-end armour get the far node
  current of the earth path (24 A without the link, 44 A with the two
  electrodes linked); armour at both ends makes B8 TN (E-23) and E-22
  passes there, as in `test_tn_tt_board.py`.
- Baseline: new project captured twice, identical; 17 files added under
  `tests/baseline/cov_earth_cases`. No existing file changes.
- Full suite (`pixi run -e test test`): 1071 passed, 15 skipped,
  24 xfailed.

## 2026-12-17 — Failing earthing rules project `cov_earth_faults` (Q06)

- New project `tests/projects/cov_earth_faults.gepro`, built by
  `tools/baseline/build_earth_faults_project.py`, one supply per case. The
  rules check lists, as intended: E-06 failed (Q1), E-01 failed (B3), E-08
  failed (Q5, 200 Ohm x 0.3 A = 60 V) and not verifiable (Q8), E-12
  warning (T7), E-18 failed (W5, X5) and not verifiable (W6, X6), E-11
  not verifiable (B7, B8, B9: no capacitance or IMD) and failed (B10,
  50 uF leakage), E-17 failed (W7, X7: 2.5 sq.mm, 300 m, 32 A MCB), E-02
  failed (G21, G22), E-20 failed (T12), neutral on no network (G23).
  Side effects of the TN-C case: E-04 (4 sq.mm PEN) and E-05 (four-pole
  RCBO) fail on the same circuit.
- Baseline: captured twice, identical; files added under
  `tests/baseline/cov_earth_faults`. No existing file changes.
- Full suite (`pixi run -e test test`): 1078 passed, 16 skipped,
  24 xfailed.

## 2026-12-17 — Neutral joined by three-pole devices, E-27 (C25 option A, ADR 0053)

- New warning rule E-27 on changeovers and open switching devices between
  two parts each fed by a TN source with an earthed neutral, in TN-S or
  TN-C-S: passes with SPN, DP, TPN or FP poles, warns otherwise. New
  changeover switches default to TPN (stored files keep their value).
- Engine tests (`tests/engine/test_earthing.py`): changeover TPN, FP and
  default pass, TP warns; open coupler TPN passes, TP warns; no check with
  a TT generator, an isolated generator neutral, or in TN-C.
- Baseline compare: no calculated value moves. `cov_earth_topology`
  rules.json (6 analysis modes) gains one warning, E-27 on K1 and S1
  (three-pole, between T5 and T6 / T3, all TN-S with their own N-PE bond).
  `model.json` of `cov_advanced` and `cov_earth_topology` stores the new
  pole list of the changeover. Baseline updated with owner approval
  (2026-12-17): only those 8 files (model.json of both projects, the 6
  rules.json of `cov_earth_topology`); the affected baseline tests then
  pass (6 passed).
- Full suite (`pixi run -e test test`): 1085 passed, 16 skipped,
  24 xfailed, 3 failed: the baseline tests of `cov_advanced` and
  `cov_earth_topology` (engine and service), with the differences above
  only.

## 2026-12-17 — MV cable return conductor data (E04) and earthing wrap-up

- IS 7098-2 three-core cables (A2XFY 11/22/33 kV): no change. The steel
  armour stays the return conductor (owner: copper tape screens of Indian
  standard cables are negligible). The Havells industrial cable catalogue
  2018 (Tables 31 to 38, 6.35/11 to 19/33 kV) gives the screen only as "helically wrapped
  copper tape, overlap as per IS 7098-2", with no size or resistance.
- Single-core screened cables in `line.csv` (16 pandapower types,
  NA2XS2Y RM/25 6/10 and 12/20 kV, N2XS(FL)2Y RM/35 64/110 kV): R0g was
  R1, an ideal return. Now R0g = R1 + Rs (three screens in parallel),
  Rs per IEC 60228 class 2 copper at 20 °C: 25 sq.mm 0.727, 35 sq.mm
  0.524 Ohm/km. Example NA2XS2Y 1x240 RM/25 12/20 kV, fault loop per km:
  R 0.122 -> 0.364 Ohm at 20 °C, 0.190 -> 0.568 Ohm at the final
  temperature; X 0.187 Ohm unchanged. D stays 0 (no published screen
  diameter). No baseline project uses these cables: no baseline value
  moves.
- E-16 is covered by E-23; no new rule.
- New tests in `tests/engine/test_returnpath.py` (library return
  conductor of both cable groups): 2 passed.
- Full suite (`pixi run -e test test`): 1090 passed, 16 skipped,
  24 xfailed.
- `source/line.ods` is not updated: it no longer has the R0n/R0g and D
  columns of `line.csv` (as since C28), so `line.csv` is the source for
  these columns.

## 2026-12-18 — Result tooltips, changeover arrangements (ADR 0055), analysis notes (C36–C38)

- Result tooltips: before, 245 of the 268 result fields (element and code)
  of `sample.gepro` and `tests/projects/` had no tooltip, and the two return
  conductor fault currents (max, min) shared one. `ProjectModel.update_results`
  now fills them from `elementmodel/tooltips.RESULT_TOOLTIPS`; none is
  missing or shared after a balanced, unbalanced or time series run
  (`tests/engine/test_result_tooltips.py`, 8 passed). Tooltips only: no
  value moves.
- Changeover: the two-supply arrangement already exists as `model` =
  *Model 2* (`cov_earth_topology` K1). Tooltips added for `model` and
  `position`; no code, value or result change. Making `model` an
  insert-time field changes `status_floating` in `model.json` of
  `cov_advanced` and `cov_earth_topology`, so it waits for owner approval
  of that baseline update (ADR 0055). A caption *Arrangement* was also
  dropped: it changes the report text baseline of the same projects.
  `tests/engine/test_changeover.py`: 6 passed.
- Analysis notes checked against pandapower 3.5.6 on a three-bus network
  (unbalanced against balanced run): generator gives NaN voltages and zero
  grid power; Ward is left out; impedance (`KeyError: 'gf0_pu'`), XWard
  (`FloatingPointError`) and 3-winding transformer (`NotImplementedError`)
  stop the run; shunt is included (results not read). OLTC is added only to
  the balanced single run. Notes reworded, also as Simulation page
  tooltips; backlog C36–C38.
- `npm run check`: passed. `npx playwright test e2e/analysis.spec.ts`:
  7 passed.
- Owner follow-up (same day): changeover caption *Arrangement* and
  insert-time field, Simulation captions corrected, line Q and unbalanced
  P units corrected. The baseline is not updated: the differences are
  recorded as pending in regression baseline §6.1. Not run after this
  change: the full suite and a baseline capture.
## 2026-12-18 — Line data: temperature of R, IS cable armour return, defaults (ADR 0056)

- Check of a hand-entered 11 kV cable against the library cable
  3x185 A2XFY, 11 kV (in ground) found the faults listed in ADR 0056
  (armour return counted once, armour k = 62, 90 °C R used as 20 °C,
  library items without temperatures and materials, type 6 overhead
  capacitance, generic line placeholders).
- Constructed case (2 km, 11 kV grid 250/150 MVA, R/X 0.1, Z0 = Z1,
  pandapower `calc_sc`, armour return only), kA, before → after:
  library cable 3ph max 8.02 → 8.48, 3ph min 5.10 → 5.16, L-G max
  5.01 → 3.03, L-G min 3.10 → 1.50; custom geometry cable with the same
  data (unchanged) 8.59 / 5.24 / 3.10 / 1.52. Library R0g 1.1415 → 3.5861
  Ohm/km (2.797 at 20 °C), armour rating 10.72 → 8.05 kA. Type 6
  capacitance (screen 28.9 mm, XLPE) 42.8 → 230 nF/km.
- `line.csv`: only R0n, R0g and the armour rating of the 54 A2XFY rows
  change, plus seven new columns on every row; `source/line.ods` R0 and
  armour formulas updated to match.
- New tests `tests/engine/test_line_data.py` (16 passed): conversion to
  20 °C, defaults equal the library item, migration of old lines and of
  old library A2XFY lines, library armour return against the armour
  rating, library and custom geometry cables agree, type 6 capacitance
  and armour rating.
- Tests that relied on the old generic line defaults now give their data
  explicitly (R at 20 °C, no return distance; IEC 60909-4 and IEC
  60909-3 test lines also Tf 160 °C, the earlier default): no expected
  value changed. 200 passed in the affected files.
- Full suite before the baseline update (`pytest tests`): 1085 passed,
  17 skipped, 24 xfailed, 20 failed; after the test fixes the remaining
  failures are the baseline of `cov_radial_lv` (engine and service
  report), `cov_earth_cases`, `sample` and `kerala_inspectorate_sample`.
  No calculated value moves: `model.json` (custom line insulation list
  without *Air*; the `cov_radial_lv` generic line stores
  `r_temp_degree` 20), `report.txt`, `d8.json` and `undo.json` of
  `cov_radial_lv` (the new field).
- Baseline updated 2026-12-18 (owner approved), after rebasing on the
  changeover commit, with the pending update of regression baseline §6.1
  (changeover *Arrangement*, Simulation captions, line Q in MVAr and
  unbalanced P in MW). Captured all 21 projects and compared every
  difference, not only the first 30 the compare tool prints: each is one of
  those changes or the line data fields above; no engineering value moves.
  96 files changed. Last-digit float noise of the Windows capture (within
  1e-9) and a sign of zero (`1.0 < -0.0`, `-0.0 MVAr`) were not taken in;
  `environment.json` (Linux) left as it was. Backlog items found in the
  same review: C40-C46.
## 2026-12-18 — Let-through data and short-circuit selectivity (ADR 0059, branch `claude/laughing-newton-zqud0r`)

- New `model/shortcircuitdata.py` (let-through block in the curve files,
  chart choice, log-log interpolation) and `model/selectivity.py` (Is,
  method and result per device; let-through values for the line, CPE and
  bus trunking rules). Old rule *Breaker coordination with upstream*
  replaced by *Selectivity with upstream device* and *Partial selectivity
  with upstream device* (warning).
- `tests/engine/test_selectivity.py`: 43 passed (hand-worked pairs per
  method, rules, let-through tests, Is marker, library files).
- Baseline capture of all 21 projects (headless, Linux) compared with
  `tests/baseline/` by rule element sets and result fields. No existing
  result value moves (only a sign of zero in `edge__unconnected`, within
  tolerance). Rule changes, all analysis cases alike:

  | Project | Old rule failed | Old rule passed | Selectivity failed | Selectivity passed | Partial (warning) | No result |
  | --- | --- | --- | --- | --- | --- | --- |
  | sample | A1-Q1, A1-Q2, A1-Q3, A1-Q4, A2-K1, A2-Q1 | Q1 | A2-Q1 (Is 0.40 kA) | A1-Q1 (Is 25.68 kA, total), A1-Q2..Q4 | A1-Q2, A1-Q3, A1-Q4 (Is 4.03 kA, Ik 18.94 kA) | Q1 (no upstream), A2-K1 (no curve) |
  | cov_multisheet | Q1, Q2, Q11, Q12, Q13, Q22, Q23 | Q0 | Q11, Q12, Q13, Q22, Q23 | Q1, Q2 (total, Is 8.35 kA) | — | Q0 |
  | cov_earth_cases | Q2, Q4, Q6, Q8 | Q1, Q3, Q5, Q7, Q9 | Q2, Q4, Q6, Q8 | — | — | Q1, Q3, Q5, Q7, Q9 |
  | cov_earth_faults | Q3, Q5, Q6, Q8, Q9, Q11, Q13 | 10 devices | Q3, Q6, Q9, Q11, Q13 | — | — | Q5, Q8 (no curve), 10 without upstream |
  | cov_earth_topology | Q5, Q8 | Q3, Q4, Q7 | Q5, Q8 | — | — | Q3, Q4, Q7 |
  | cov_earthing | Q2, Q6 | Q1, Q3, Q4, Q5, Q7, Q8 | Q2 | — | — | Q6 and the rest |
  | cov_advanced | K9 | Q1..Q5, Q7, Q8 | — | — | — | all (K9 no curve, others no upstream) |
  | cov_generation, cov_radial_lv, cov_static_generation, edge__unusual_values | — | all | — | — | — | all (no upstream device or no curve) |

  "No result" devices are not listed by the new rules. Every "not
  selective" pair overlaps at 0.1 s or more by the curves (Is 0.04-0.40 kA).
  cov_earthing Q6 has no upstream device with a curve.
- New result rows `sel_is_ka`, `sel_method`, `sel_result` on the devices
  with a result; `report.txt` of cov_earth_cases, cov_earth_faults,
  cov_earth_topology, cov_earthing, cov_multisheet and sample gains the
  selectivity table and these rows. Drawings: not compared (headless
  capture), as before.
- No library curve file carries maker let-through data, so the let-through
  tests of the line, CPE and bus trunking rules change no baseline result.
  The generic MCB energy-class files hold placeholder values (`null`).
- Baseline not updated: pending owner approval (regression baseline §6.1).
- Full suite (`pytest tests`): 1158 passed, 16 skipped, 24 xfailed,
  34 failed. All 34 are the baseline comparisons of the 11 projects above
  (engine values and wording, service analysis, service report text).
- `npm run check`: format, boundaries, licences, typecheck, the app's
  unit tests (149 passed, new Is marker test included) and the build
  passed. The EngineeringUI browser tests did not start: the installed
  Playwright expects another Chromium build in this environment (not
  caused by this change). Not run: `npm run build-storybook`, `npm run e2e`,
  sidecar build, Windows capture.

## 2026-12-18 — Let-through views and library data (ADR 0059, follow-up)

- UI: the coordination view has *Let-through I²t* and *Cut-off peak*
  graphs; the curve field dialog of a line protection curve shows the
  short-circuit data and the same graphs. Engine: `coordination.let_through_items`
  and `let_through_view`; service: `protection.curve_field` returns
  `let_through`.
- Library data: Schneider NSX TM-D, NSXm TM-D and Micrologic curve files
  (catalogue pages H-21 and H-22, read from the vector charts:
  `tools/standards/let_through_schneider.py`); L&T and Schneider gG fuses
  16-1250 A, the IEC 60269-1 Table 6 minimum pre-arcing I²t, checked
  against the copy of the standard (`tools/standards/let_through_gg_fuses.py`;
  Schneider gG rows now use `fuse_schneider/params_gG.json`). No usable
  data in the L&T DSINE MCCB and L&T fuse catalogues; the EN 60898-1
  energy class limits are not in the IS/IEC 60898-1:2002 copy and the web
  sources are not reachable from this environment, so those files stay
  placeholders.
- Stored projects keep the curve data stored when a device was picked, so
  the library data moves no baseline value. Full suite (`pixi run -e test
  test`): 1170 passed, 16 skipped, 24 xfailed, 34 failed: the same 34
  baseline comparisons as the entry above, nothing new.
- `npm run check`: format, boundaries, licences, tools, typecheck passed;
  the EngineeringUI browser tests did not start (Playwright expects
  another Chromium build here, as before), so the app's unit tests
  (46 passed) and the build (passed) were run on their own.
  `npm run build-storybook` passed.
- `npm run e2e` (local Chromium): 32 passed, 3 failed. *help and about*
  needs gelectrical.readthedocs.io (blocked here); the two *labels stay
  inside their element boxes* cases fail by 0.56-0.82 drawing units with
  this Chromium build, and fail the same way on the previous commit, so
  not caused by this change. The new *let-through data* test passed.
- Baseline still not updated: pending owner approval.

## 2026-12-18 — L&T and Legrand let-through data, generic aM fuses (ADR 0059, follow-up)

- References added by the owner (L&T: HRC fuses, MCB, DSINE, C-Power
  catalogues; Legrand: DX3, DPX3, DMX3 catalogues and DPX3 datasheets;
  IEC 60269-2) were searched for let-through, I²t, cut-off and Icw data.
- Library data added:
  - L&T Type HF (2-63 A) and HN (63-800 A) fuses: cut-off peak lines read
    from the vector charts of catalogue pages 10 and 11, each line from
    the prospective peak line to the chart edge, read against every drawn
    grid line (the HN grid is up to about 5 % off a true log scale between
    decades). Checks: every line ends at the chart edge (79.2-80.6 kA,
    99.9-100.1 kA); the start points lie on the prospective peak line
    (peak / current 2.2-2.5); the lines rise with the rating; e.g. HN
    630 A at 100 kA: 57.2 kA, HN 100 A: 14.2 kA. HN rows now use
    `fuse_lnt/params_HN.json` (both ranges have a 63 A fuse).
  - L&T C-Power and Legrand DMX3 ACB curve files: Icw 50 kA, 1 s (from
    the technical data tables; lowest version the rows can be).
- Generic aM fuses: maximum operating I²t of IEC 60269-2 Table C (read
  from the 1996 corrigendum) from code. Found while doing it: the generic
  aM curve always uses K = 18 (Un in kV compared with 400 V); left as it
  is, backlog C55.
  - Legrand DPX3 250, 630 and 1600 electronic (MP-Sg rows): I²t and
    cut-off peak from the technical sheets' raster charts (300 dpi
    renders, curves traced column by column, mapped piecewise between the
    drawn grid lines). Checks: each curve is continuous between columns
    (DPX3 1600 I²t chart: largest step 15 px, at gaps left by label
    arrows); curves of a frame
    rise with the rating at every current (e.g. DPX3 1600 at 50 kA:
    59.9, 71.8, 77.3 kA peak; 12.5, 15.5, 20.2 MA²s); the curves end at
    the chart edge (68.8-99.9 kA); the DPX3 1600 1600 A peak curve, cut by
    a label arrow near 34 kA, was traced from both sides (left up to
    30 kA, right from 36 kA); the curve read at 34 kA (55.0 kA) is within
    2 % of the line joining the two traces (55.8 kA). DPX3 1600 Icw (10/15/20 kA, 0.5 s) from sheet
    F01964 page 2.
- Not added: the sources listed as having no data in ADR 0059.
- No sample or test project has a generic aM fuse or a library fuse or
  ACB picked after this change (projects keep their stored curve data),
  so no baseline value moves from this follow-up.

## 2026-12-19 — ACB Icw per version, generic aM curve K (ADR 0059, follow-up)

- L&T C-Power: the technical data sheet (catalogue page 6, read at
  250 dpi) gives Icw (0.5 s and 1 s) equal to Icu at 380/415/500 V in
  every column (400-6300 A, versions E, S1, C, D, H, H1, H2). The library
  rows' Icu (50/60/75/95 kA) therefore sets their Icw; rows now point at
  per-Icw copies of `dn1.json` and `sr18.json`. Legrand DMX3 6300 rows
  (Icu 100 kA) now get Icw 100 kA. Before: 50 kA for every row.
  `tests/engine/test_selectivity.py` checks six rows.
- Generic aM curve (backlog C55, owner approved): the 0.01 s point now
  takes K by rated voltage. 100 A fuse, 0.01 s current before/after:
  400 V 4.24/4.24 kA, 415 V 4.24/4.90 kA, 690 V 4.24/5.92 kA. Test:
  `test_generic_am_fuse_curve_takes_k_by_rated_voltage` (fails on the
  old code at 415 and 690 V). No sample or test project has a generic aM
  fuse or picks a library ACB after this change, so no baseline value
  moves.

## 2026-12-21 — Prospective limits, Ik max/min, fuse I²t, MCB class 3 (ADR 0059 addendum)

- Owner decisions of 2026-12-21, items 1 to 7 (ADR 0059 addendum A1 to
  A9, backlog C56 to C62), on `claude/laughing-newton-zqud0r`. Tests:
  `tests/engine/test_selectivity.py` (n factor, prospective limits,
  Annex C derivation checked by hand at a 2 ms point, 48,620 A²s, Table H
  values, fuse under fuse, MCB class rows by Icn, Ik max/min per
  earthing case, a 0 L-G fault kept, disconnection rules) and
  `tests/engine/test_coordination.py` (on `sample.gepro`: the L-L
  minimum is √3/2 of the three phase minimum at every node; every device
  has 0 ≤ Ik min ≤ Ik max; one prospective line per let-through graph).
- Before/after on `sample_files/` and `tests/projects/` (selectivity
  results Is, method, result; line let-through values; every rule's
  failed elements), run with the analysis pipeline on HEAD and on the
  change: no value moved and no rule result changed in
  `sample.gepro`, `cov_advanced`, `cov_earth_cases`, `cov_earth_faults`,
  `cov_earth_topology`, `cov_earthing`, `cov_generation`,
  `cov_multisheet`, `cov_radial_lv`, `cov_static_generation`. New
  results only: *Ik max* and *Ik min* on protection devices, *Isc (L-L,
  min)* at nodes, prospective lines on the let-through graphs, new
  columns of the report's selectivity table. (`cov_impedance`,
  `cov_trafo3w`, `cov_xward` did not run in that script, before or
  after; the regression baseline covers them.)
- Found and fixed while comparing: a 0 L-G fault (no return path) must
  stay in Ik min; an element whose own node has no fault result gets no
  value (as before); the ADR 0046 return-conductor fault replaces the
  node's L-G fault inside Ik min; a device with no downstream side takes
  the zones on all its terminals.
- The L-L minimum fault run goes first in the short-circuit study, so
  the stored three phase results (`res_bus_sc`, with `ip_ka`) are
  unchanged.
- Regression baseline (before the update): the
  comparisons for `cov_advanced`, `cov_radial_lv`, `edge__many_sheets`,
  `edge__missing_loadprofile`, `edge__unconnected`,
  `edge__unusual_values`, `sample__kerala_inspectorate_sample` and
  `sample__voltage_test` (engine, service and MCP) report only the new
  keys `ikss_ka_2ph_min`, `ik_max_ka` and `ik_min_ka`, and the report
  text only adds the *Isc (L-L, min)* row (later rows renumbered). The
  rule-list length differences in `cov_advanced`, `cov_radial_lv` and
  `edge__unusual_values` were already failing before this change.
- Baseline update approved by the owner on 2026-12-21 and applied, with
  the pending update of 2026-12-18 (regression baseline §6.1). Fresh
  capture of all 21 projects; only differing leaves taken in (new keys,
  changed rule lists, report text), values within tolerance and
  `status.json` kept. Every rule's element list checked against the old
  baseline: only the selectivity rules changed (2463 entries). 253 files
  in 18 projects. Full suite after the update: 1268 passed, 16 skipped, 24 xfailed, 0 failed.

## 2026-12-21 — Grid node earthing, rule IDs and groups, earth fault result placement, bus trunking R temperature, element defaults (ADR 0060 to 0063, branch `claude/great-clarke-m466fp`)

- Before the change, the clean `master` (9b973e7) in a separate worktree:
  1268 passed, 16 skipped, 24 xfailed.
- After: `pixi run -e test test`: 1219 passed, 68 failed, 16 skipped,
  24 xfailed. Every failure is a comparison with stored data that this
  change is meant to move, not taken in (owner approval pending,
  backlog C67): `test_baseline.py` values (21) and wording (16),
  `test_analysis_baseline.py` (16), `test_analysis_reports.py` report
  text (13), `test_mcp.py::test_assistant_builds_voltage_test_and_reproduces_baseline`
  (1) and `test_coordination.py::test_chart_fixtures_up_to_date` (1, the
  *If min* marker of sample sheet 1, 5.24 → 4.74 kA). New tests:
  `tests/engine/test_rule_ids.py`, bus trunking and migration tests in
  `test_line_data.py`, the grid bus test in `test_mv_earth_potential.py`;
  all pass.
- Fresh capture of the 21 baseline projects compared with
  `tests/baseline` by value (rule results compared per rule and element,
  with the old and new captions matched):
  - Grid bus earth fault (ADR 0060), at grid buses only; Ik1 at every
    other node unchanged:
    sample G1 bus Ik1 max 15.75 → 9.56 kA, Ik1 min 5.24 → 4.74 kA,
    IE 0 → 9.56 kA, UE 0 → 4781 V;
    kerala_inspectorate_sample grid bus 18.37 → 10.62 kA (min 18.37 →
    9.99 kA), UE 0 → 5312 V;
    cov_earth_cases B1 26.24 → 11.85 kA (min 5.25 → 4.85 kA), UE 0 →
    5927 V. Grid buses with an ideal neutral earth (cov_earth_faults,
    cov_earth_topology, cov_earthing, cov_multisheet, cov_radial_lv)
    keep Ik1 and now show UE 0 and the basis *Grid neutral earth*.
  - E-14: new entries on busbars at HV earths (cov_earth_cases B1, B2,
    B6 fail with their electrode holders; kerala B1 fails) and on
    transformers at grid buses with an ideal earth (pass). No E-14 entry
    changed from failed to passed although the limit doubled (UTp →
    2·UTp).
  - E-15 and E-22 (ADR 0062): checked on busbars, no longer listed on
    transformers for E-22. New findings in cov_earth_cases: B8 (TT board
    tied back to the TN earth) fails E-15, Uf 1300 V against UTp 76 V;
    B9 fails E-22, U2 1553 V against 1440 V. Other new board entries pass.
  - E-28 lists busbars only: line and load entries gone in
    cov_earth_faults (W4, X4), cov_earthing (W5, W6, X4, X5),
    cov_radial_lv (W2, X2).
  - Result fields moved as ADR 0062 says (UE, IE, r and UE permissible on
    HV buses; U1 on substation busbars; U2, Uf, UTp on the other LV
    busbars; none of U1, U2, U1/U2 permissible on transformers).
  - Bus trunking (ADR 0063): stored trunking (sample W5) loads with
    20 °C and keeps its values; no value moved.
  - Rule messages: ID prefix, `Standard:` line, CPE and E-14/E-15
    captions; project settings gain the five rule group switches.
- Frontend: `npm ci`; `npm run check`: format, boundaries, licences,
  tools, typecheck and the app unit tests (47) pass; the EngineeringUI
  browser tests did not start (this machine has Chromium build 1243, the
  pinned Playwright wants 1254; 149 non-browser tests passed);
  `npm run build` and `npm run build-storybook` pass. `npm run e2e`
  with the installed Chromium (temporary config, not committed): 30
  passed, 5 failed: two compare the UI with the old baseline (the
  transformer's *U1/U2 permissible* moved to busbars), one needs
  gelectrical.readthedocs.io (blocked here), two label-fit checks on
  transformer, line and breaker labels that this change does not touch
  (likely the older Chromium build; not checked on `master` here).
- Not run: Sphinx build (`docs/features.md` changed; no Sphinx in the
  pixi environments), the packaged-app checks.

## 2026-12-21 — Owner decisions on ADR 0060 to 0063 and baseline update (branch `claude/great-clarke-m466fp`)

Owner answers to the open points of the entry above, applied:

- E-14: UE permissible = UTp (not 2 × UTp), no touch voltage measures
  assumed; caption, tooltip and ADR 0062 updated. The E-14 limit is
  therefore as before; the earlier statement "limit doubled" no longer
  applies.
- Transformer: U1 and *U1/U2 permissible* shown on the transformer too,
  the worst of its substation and at least the Table 44.A1 value
  (`earthingrules.source_u1_checks`); its copy of Uf and UTp and its E-15
  entry removed (each board shows its own). HV share of an LV fault kept.
- U1 floor inside the substation (Table 44.A1) and the LV busbar
  placement kept as built.
- Stored library bus trunking (designation and R, X values still as the
  bundled library gives them) migrated to *Temperature of R values*
  40 °C and the item's material (`migrate_element_defaults`); an edited
  trunking keeps 20 °C. sample W5: at its end Ik3 max 18.94 → 18.97 kA,
  ip 38.99 → 39.26 kA, Ik1 max 17.07 → 17.15 kA, Ik1 min 13.64 →
  13.75 kA, Ik2 min 12.90 → 12.92 kA; boards behind it Ik3 max 5.40 →
  5.41 kA, Ik1 max 0.8535 → 0.8542 kA. No rule result changed.
- Static generator k = 1.2 and the clauses of ADR 0061 confirmed.

Rule changes against the old baseline beyond those of the entry above:
E-15 and E-22 entries on transformers gone (cov_earth_cases T1, T2;
cov_multisheet T1; cov_radial_lv T1; kerala and sample T1), each board
keeping its own.

Baseline update (approved by the owner 2026-12-21): fresh Linux capture of
the 21 projects; only leaves differing beyond the tolerance taken in
(334 files less the drawings: results, node results, rules, model, d8,
undo, pp_input, sc, report text); values within tolerance, `status.json`
and the PNG drawings (fonts differ on this machine) kept their stored
form. Chart fixtures regenerated with `tools/charts/export.py fixtures`
(`coordination-sample-s1.json`, `coordination-sample-s2.json`).

Checks after the update:

- `pixi run -e test test`: 1289 passed, 16 skipped, 24 xfailed, 0
  failed. `tests/services/test_mcp.py` rerun after the skill text change:
  23 passed.
- `npm run e2e` with the installed Chromium (temporary config): 32
  passed, 3 failed: the two label-fit checks of the entry above (labels
  this change does not touch) and the help link (gelectrical.readthedocs.io
  blocked here). The two result workflows that failed before now pass.
- Frontend checks as in the entry above (no frontend change since).

## 2026-12-21 — Fault durations with each limit, grid earth fault clearing time, disconnection time, U1 on the LV node (ADR 0064, branch `claude/great-clarke-m466fp`)

Owner request and approval of the baseline update for the added and
moved results (2026-12-21).

- Grid *Earth fault clearing time* (`fault_clear_time`): 3 s on new
  grids, 0 (not given) on stored grids by migration. All 30 grids of the
  baseline projects load with 0, so their fault durations are unchanged.
- Fault duration order (`EarthingModel.fault_duration`): device drawn
  upstream, then the grid's clearing time in the fault node's zone, then
  the maximum disconnection time. Checked by
  `test_grid_clearing_time_sets_the_hv_fault_duration`: 0 → 5 s, 0.5 s →
  0.5 s and UTp(0.5 s); in the MV test project a new grid gives 3 s
  (UTp 77 V against 76 V at 5 s).
- tF and its basis next to UE permissible, UTp and U1/U2 permissible
  (`ue_limit_t_s`/`_basis`, `u_tp_t_s`/`_basis`, `u12_limit_t_s`/`_basis`).
  Example, sample.gepro: T1 HV node *Earth fault at T1, 2.99 kA, cleared
  by Q1* (0.01 s); grid bus G1 *Earth fault at G1, …: no protective
  device upstream, maximum disconnection time* (5 s).
- U1 and U1/U2 permissible on every LV node inside the substation, with or
  without a busbar; none on the transformer. sample.gepro: T1's LV node
  (no busbar drawn) now shows them; before, only T1 did.
- Disconnection time (`disc_time`, `disc_time_from`) on lines and loads.
  Checked against rules P-01/P-02 in sample.gepro (W1 to W5, X1, X2, M1)
  and cov_earth_cases.gepro (W1 to W9, X1 to X5): every element fails
  exactly where the time exceeds the limit or none can be given, and
  passes otherwise. Test `test_disconnection_time_of_lines_and_loads`.
- Result categories reviewed over every result code the 18 projects that
  run in a plain analysis produce (cov_impedance, cov_trafo3w and
  cov_xward stop in that run on the previous commit too): disconnection
  results to *Protection and selectivity*, return-conductor and IT
  second-fault currents to *Short circuit*, *Ratings and limits* renamed
  *Ratings* (k²S² values only). Caption *Disconnection time basis* is
  now *Disconnection time limit basis*.

Capture of the 21 baseline projects against the stored baseline (pf_bal
and pf_3ph, numeric tolerance 1e-6): no value moved and no rule status
changed. Only result keys were added (tF, basis, disconnection time; U1
on LV nodes) or removed (`u1_v`, `u12_limit_v` on the transformers, in 17
project runs). Baseline merged as before (only leaves beyond the
tolerance; PNG drawings kept); `model.json`, `d8.json` and `undo.json`
gain the grid field. Chart fixtures regenerated: unchanged.

Found, not changed (backlog C69): rules P-01, P-02 and E-17 scale the
device trip current with vn_node/vn_device, the opposite of the CPE rules
and the clearing times. The two disagree where the nearest upstream
device is at another voltage than the circuit.

Checks after the update: `pixi run -e test test`: 1292 passed, 16
skipped, 24 xfailed, 0 failed. Backend docs and schemas regenerated:
unchanged. No frontend code changed; the frontend checks were not rerun.

## 2026-12-21 — Result column widths, E-22 for substation nodes without a busbar (C70), trip current across a transformer (C69) (branch `claude/great-clarke-m466fp`)

- Inspector results: fixed table layout, caption column 42%, captions and
  values wrap. Checked in the browser on the real backend (sample.gepro,
  line W1, both themes): captions 159 px against values 220 px with the
  longest basis text. `vue-tsc`, prettier and the app unit tests (47)
  pass.
- C70: E-22 on the transformer for substation LV nodes without a busbar,
  when no busbar of that substation shows a U1 as bad or worse. Tests:
  `test_substation_without_lv_busbar_reports_e22_on_the_transformer`,
  `test_substation_with_lv_busbar_reports_e22_on_the_busbar_only`.
- C69 (ADR 0064 addendum A1): P-01, P-02, E-17 and the E-18 operating
  current refer Ia with vn_device/vn_node. Test
  `test_disconnection_across_transformer.py` (cov_multisheet X1).

Capture of the 21 projects against the baseline (all runs): only rule
changes, no value moved. cov_earth_topology T6 and sample T1: new E-22
*Passed*. cov_multisheet X1: P-02 *Passed* → *Failed* (Q0 needs 630 A at
11 kV within 0.4 s; Ik min 6.026 kA at 0.415 kV gives it about 227 A;
disconnection time 48 s). Baseline updated (owner approved 2026-12-21):
the `rules.json` files of these three projects.

Checks: `pixi run -e test test`: 1295 passed, 16 skipped, 24 xfailed, 0
failed.

## 2026-12-21 — Network lookups and device clearing times in one place (ADR 0065 stage 1, branch `claude/adr-0065-stage-1`)

`NetworkTopology` (`model/topology.py`) and `model/protectionduty.py` replace
the search methods of `NetworkModel` and the copies in selectivity, the
earthing model and the rules. No result was meant to change, and the baseline
is untouched.

- Capture of the 21 projects before and after, all runs (power flow balanced
  and three phase, with and without diversity, time series): all 817 files
  byte-identical, including the lookups of every element (`topology.json`).
- New tests, `tests/engine/test_network_lookup.py`: parallel devices, a closed
  bypass, two sources, a ring, clearing times with parallel devices and at
  another voltage (these ten passed on the old code first), and the
  lifetime of remembered answers.
- `pixi run -e test test` before the change: 1295 passed, 16 skipped, 24
  xfailed, 0 failed. After: 1305 passed, 16 skipped, 24 xfailed, 0 failed;
  the three lifetime tests were added after that run and pass on their own.
- No frontend, protocol or file format change; the frontend checks and the
  sidecar bundle were not run.

## 2026-12-22 — A contactor without a curve does not clear faults (ADR 0065 D1, branch `claude/adr-0065-stage-1`)

The rules, the disconnection time, the let-through values and the HV fault
duration now look above a contactor without a tripping curve for the device
that clears the fault. Before, they stopped at the contactor and failed. A
breaker or fuse without a curve is still found and still fails.

Capture of the 21 projects before and after, all runs. Three projects move:

| Project, element | Before | After |
| --- | --- | --- |
| `cov_advanced` M9, P-02 and V-03 | Failed | Passed |
| `cov_advanced` M9, disconnection time | none ("no tripping curve for K9") | 0.01 s, cleared by Q8 (limit 5 s) |
| `sample` element 1,4 (motor behind A2-K1), disconnection time | none ("no tripping curve for A2-K1") | 1.221 s, cleared by A2-Q1 (limit 0.4 s; P-02 stays Failed) |
| `cov_radial_lv` elements 0,14 and 0,15 (behind K4), text only | "no tripping curve for K4" | "No protective device upstream" (rules stay Failed) |

No other rule verdict or value moves. Baseline updated (owner approved
2026-12-22): only the moved values in `results.json`, `rules.json` and
`report.txt` of these three projects.

Checks: `tests/engine` 960 passed, 24 xfailed; `tests/services` 271 passed,
16 skipped, 6 failed; `tests/test_*.py` 73 passed, 3 failed. The nine were the
baseline and report comparisons of these three projects; they pass after the
baseline update.
Frontend checks and the sidecar bundle were not run.

## 2026-12-22 — Share of a fault seen through a transformer (ADR 0065 D2, backlog C21, branch `claude/adr-0065-stage-1`)

A device on the HV side of a transformer sees 1/√3 of an L-G fault behind a
Dyn transformer and 2/√3 of an L-L fault, and no earth fault current. The
rules, the disconnection time, selectivity and the HV fault duration now use
these shares; before, the disconnection and protective conductor checks took
the whole referred current.

Capture before and after, all runs. Two circuits move, each fed through a
Dyn transformer from an 11 kV device:

| Project, element | Before | After |
| --- | --- | --- |
| `sample` W5, disconnection time | 1.775 s (L-L 12.925 kA, 488 A at Q1) | 41.47 s (L-G 13.753 kA, 300 A at Q1); limit 5 s |
| `sample` W5, P-01, L-05, L-06 | Passed | **Failed** |
| `cov_multisheet` X1, disconnection time | 48.14 s (L-L 6.026 kA, 227 A at Q0) | 135.1 s (L-G 7.082 kA, 154 A at Q0); limit 0.4 s, P-02 stays Failed |

The new times were checked by hand from the node results, the voltage ratio,
1/√3 and the device curves. The text *Disconnection time from* names the
deciding fault and what the device sees of it, where a transformer lies
between. Baseline updated (owner approved 2026-12-22): only the moved values
of these two projects.

Checks (whole suite): 1315 passed, 16 skipped, 24 xfailed, 7 failed. The seven
were the baseline and report comparisons of `sample` and `cov_multisheet`,
which pass after the baseline update.
Frontend checks and the sidecar bundle were not run.

## 2026-12-22 — Program errors in rules are reported; rated current in L-04 (ADR 0065, backlog C72, branch `claude/adr-0065-stage-1`)

- A program error while a rule runs is logged and the element is listed under
  *Failed* as "Not checked because of a program error". Missing data still
  fails the rule. No such error occurs in the baseline projects.
- L-04 refers the rated current of the upstream device to the voltage of the
  line (C72). No verdict moves in the baseline projects: the one line fed
  through a transformer from its device and affected, `sample` W5, already
  failed on the curve check.

Checks: whole suite with the untouched baseline: 1330 passed, 16 skipped, 24
xfailed, 0 failed. Frontend checks and the sidecar bundle were not run.

## 2026-12-22 — HV fault voltages, IT faults and the analysis context (ADR 0065 stage 2, branch `claude/adr-0065-stage-2-3b460b`)

The HV earth fault checks (`hvfaultchecks.py`), the IT faults (`itfaults.py`)
and the earthing results (`earthingresults.py`) have their own modules, and
one `AnalysisContext` holds the values of a run. No result was meant to
change, and the baseline is untouched.

- Capture of the 21 projects before and after, all runs (power flow balanced
  and three phase, with and without diversity, time series), on Windows: all
  817 files byte-identical.
- After each step from the first move on, a second snapshot of what the
  capture does not hold (earth potentials of the overlay, HV share of L-G
  faults, order of the result fields, rule messages): byte-identical.
  `cov_impedance`, `cov_trafo3w`, `cov_xward`, `edge/empty` and
  `edge/islanded` stop before it, on the old code too.
- Old and new HV fault checks compared with random node voltages, fault times
  and hidden busbars, 60 rounds on each of 12 projects, when `HvFaultStudy`
  was added: equal.
- New tests: `tests/engine/test_hv_fault_voltages.py` (the voltages shown are
  the ones checked; passed on the old code first) and
  `tests/engine/test_analysis_context.py` (no import circle, lifetime of the
  context, `NodeFaults`).
- Whole suite with the untouched baseline, run in five parts: 1340 passed, 17
  skipped, 24 xfailed, 0 failed.
- No frontend, protocol or file format change; the frontend checks and the
  sidecar bundle were not run.

## 2026-12-22 — Fault zones, let-through, selectivity and disconnection (ADR 0065 stage 3, branch `claude/adr-0065-stage-3-a68a79`)

`ProtectionData` is split into `FaultZones`, `LetThrough`, `Selectivity` and
`Disconnection`, held by `AnalysisContext`; `protectionresults.py` writes
their results. No result was meant to change, and the baseline is untouched.

- New tests, passed on the old code first: `tests/engine/test_protection_parts.py`
  (13: the device each part uses, borders of the Ik min zones, fault onto a
  conductor joined at one end, texts of the disconnection time, trip check,
  grid frequency in selectivity, order of the result fields).
- Capture of the 21 projects before and after, all runs, on Windows: all 817
  files byte-identical.
- After each step, a second snapshot of what the capture does not hold,
  byte-identical each time: Ik max, Ik min, lowest faults of each node,
  selectivity, let-through, disconnection faults and times, the values the
  rules read as `p` and `d`, all result fields in order with their captions
  and tooltips, rule messages, and the selectivity table of the report. At 50
  and 60 Hz; `cov_impedance`, `cov_trafo3w`, `cov_xward`, `edge/empty` and
  `edge/islanded` stop before the results, on the old code too.
- The same questions with random values (fault currents, voltages, missing
  curves and results, let-through data, faults onto return conductors), 20
  rounds on each of the 21 networks: identical. A change of one part in 10⁹ in
  one fault current, made on purpose in a copy, was found by the snapshot.
- `tests/engine/test_analysis_context.py`: the new modules are in the import
  circle test, and disconnection does not reach the selectivity code.
- Whole suite with the untouched baseline, run in four parts: 1354 passed, 17
  skipped, 24 xfailed, 0 failed.
- No frontend, protocol or file format change; the frontend checks and the
  sidecar bundle were not run.

## 2026-12-22 — Return path model as objects (ADR 0065 stage 4, branch `claude/adr-0065-stage-4-57af70`)

`returnpath.py` is split into the package `returnpath/`. `ReturnPathModel`
builds the zones once, `ZoneModel` holds one zone for one case, and the short
circuit run, the earthing model, the IT faults and the rules use the same
model. No result was meant to change, and the baseline is untouched.

- New tests, passed on the old code first:
  `tests/engine/test_returnpath_model.py` (52: zones, joined layers, lines in
  parallel, and the five questions on one network).
- The move into the package changed no code: all 65 definitions are the same as
  before it.
- Capture of the 21 projects before and after, all runs, on Windows: all 817
  files byte-identical, after each step and at the end.
- After each step, a second snapshot of the direct answers of the return path
  model at full precision, byte-identical each time: corrections, earth
  resistance RA, IT second fault, worked out systems and grids inside
  substations. At 50 and 60 Hz, with switches open and closed, and with
  different default earthing systems. For `cov_impedance`, `cov_trafo3w`,
  `cov_xward`, `edge/empty` and `edge/islanded` the whole run stops before the
  results, on the old code too.
- To test the snapshot itself, the order of the equations was reversed on
  purpose in a copy. 1030 of its 5156 lines changed.
- `tests/engine/test_analysis_context.py`: the modules of the package import
  each other in one direction only, nothing imports in a circle, and one return
  path model serves the whole run.
- The packaged backend was built on Windows and passed the smoke test (start,
  analysis, report, drawing), so it finds the modules of the package. The
  sidecar spec needed no change.
- Whole suite with the untouched baseline, run in three parts: 1410 passed, 17
  skipped, 24 xfailed, 0 failed.
- No frontend, protocol or file format change; the frontend checks were not
  run.

## 2026-12-23 — Places of an earth fault and grid earthing (ADR 0066, backlog C63, C80, C81, branch `claude/adr-0066-fault-places`)

Grid bus and open end of a return conductor as fault places of the return
path model, the grid neutral on its named network (no copy), no value where
a zone cannot be solved, the transformer *LV return earth* field and E-19 as
a warning. Results change; the baseline update awaits owner approval.

- Tests written on the old code first, expected values from hand
  calculations: `tests/services/test_fault_places.py` (grid bus with and
  without an outgoing screen, bus electrode on its own and on the grid
  network, TT and Default grids, isolated neutral, open end at the grid bus,
  unsolved return path), `tests/engine/test_returnpath_model.py`
  (`return_layer_fault`), `tests/engine/test_earth_networks.py` (*LV return
  earth*), `tests/engine/test_earthing_inputs.py` (E-19). The open end at
  the grid bus failed on the old code as expected and passes now.
- `test_armour_at_source_end_clears_a_fault_onto_it` (closed form of ADR
  0046, rel 1e-9) passes with the open-end place.
- Capture of the 21 projects before and after each step on Linux, at 50 and
  60 Hz and with eight random switch states. Moved values and verdicts are
  listed in ADR 0066, [Measured changes](../decisions/0066-fault-places-and-grid-earthing.md#measured-changes).
  Decision 1, the open-end place and decision 3 move nothing beyond the last
  digit (rel 4e-16). Apart from E-19 at T1 and T2 of `cov_earth_topology`
  (Failed to Warning), no rule verdict moves.
- Whole Python suite in three parts: engine and schematic 1066 passed, 24
  xfailed; services 259 passed, 16 skipped, 29 failed; baseline 57 passed, 19
  failed. All 48 failures are baseline comparisons (analysis, report text,
  wording, MCP reproduction) that differ only by the intended changes: the
  values above, *Grid substation earth*, the limit basis texts, *UE received*
  0 V at grid buses, the E-19 caption and level, and the new *LV return earth:
  Automatic* row in the transformer inputs of the reports. They stay failing
  until the owner approves the baseline update.
- `npm run check` passed (mark type `return` in the earthing overlay).
  `npm run build-storybook` and `npm run e2e` were not run; EngineeringUI is
  unchanged.

Baseline update (approved by the owner 2026-12-23): fresh Linux capture of
the 21 projects. Four report texts with no moved number went through
`baseline-accept-wording` (logged in `tests/baseline/wording-log.md`). For the
rest only leaves differing beyond the tolerance, or with changed structure,
were taken in (228 files: results, node results, rules, model, d8, undo,
report text); values within tolerance, `status.json` and the PNG drawings
kept their stored form. Chart fixtures checked with
`tools/charts/export.py fixtures --check`: 6 checked, 0 problems.

Checks after the update, in three parts: engine and schematic 1066 passed,
24 xfailed; services 288 passed, 16 skipped; baseline 76 passed. 0 failed.

## 2026-12-23 — Rules with named inputs (ADR 0065 stage 5, branch `claude/adr-0065-stage-5-rules`)

Every rule is a `Rule` object with an ID, caption, clause, level, element
codes, condition, named inputs and check; the voltage ratios are read by name
from the device view. No result was meant to change, and the baseline is
untouched.

- New tests: `tests/engine/test_rules.py` (the `Rule` class, how inputs are
  read and combined, missing values, inputs that find nothing, no voltage
  ratio in any rule, the device voltage ratios and their missing data).
  Tests that read the old tuples by position now read the named inputs.
- After each of the 8 commits, the rules check of the 21 projects was
  compared with `master`: Passed, Failed and Warnings, full message text and
  elements, at 50 and 60 Hz, balanced and three phase power flow with the
  stored switch states and three phase with 8 random ones (420 runs; where the analysis stops,
  the rules check runs without results, as in the application). No
  difference after any commit. Two captures of `master` were identical, so
  the comparison is repeatable.
- A script mapped every converted rule back to the positional form and
  compared it with the tuple text of `master`. Only the intended differences
  remained (L-02 reads 100 directly; E-14, E-15 and E-22 read the voltage and
  its limit by name).
- Before each commit: engine tests, services tests and `test_baseline.py`
  (byte-identical baseline). Last run: engine 1081 passed, 24 xfailed;
  services and baseline 356 passed, 16 skipped; 0 failed.
- No frontend, protocol or file format change.

## 2026-12-23 — Not checked for missing data (ADR 0065 D3, branch `claude/adr-0065-stage-5-rules`)

A rule whose data is missing is listed under a fourth group, *Not checked*,
with the missing data named, instead of *Failed*. Owner decisions of
2026-12-23: a breaker or fuse without a trip curve and a rule input that
finds no element still fail the rule; a check that passed only because data
was missing is Not checked; the group has the neutral `info` tone. A line
without a load end and a field the element type does not have keep their old
verdicts ([ADR 0065 D3 as built](../decisions/0065-network-lookup-and-calculation-structure.md#d3-as-built)).

- Tests written on the old code first (`tests/engine/test_not_checked.py`,
  strict xfail, 9 xfailed), then made to pass. Added since: the disconnection
  reasons (Ik min, short circuit results at the load end), a line without a
  load end, and a field the element type does not have. Older tests now
  expect three groups and Not checked where data is missing
  (`test_rules.py`, `test_rule_errors.py`, `test_fault_places.py`); a
  service test checks the four severities.
- Rules check of the 21 projects captured on `master` and on the branch (420
  runs: 50 and 60 Hz, balanced and three phase with the stored switch
  states, three phase with 8 random ones). 395 element verdicts moved, all
  from Failed to Not checked; none moved in any other way
  ([list, element by element](d3-moved-verdicts.md)).
- Final runs: `tests/engine` 1096 passed, 24 xfailed; `tests/services` 287
  passed, 16 skipped, 2 failed; `tests/test_baseline.py` with
  `test_baseline_wording.py` 72 passed, 4 failed. All 6 failures are the
  intended D3 change in `rules.json` of `cov_advanced` (P-02 X10, balanced
  runs) and `cov_multisheet` (P-01 W13): the new Not checked group. No other
  result moved. The owner approved the baseline update on 2026-12-23; see
  below.
- Frontend: `npm run check`, `npm run build-storybook` and `npm run e2e` (35
  passed). Only a comment of the messages panel changed; the protocol, the
  schemas, the method docs and the MCP tools did not change
  (`--write-docs` and `--write-schemas` left the files as they were).
- Not run: the desktop app by hand; the sidecar build (no change there).

### Baseline update (owner approved 2026-12-23)

- Captured `cov_advanced` and `cov_multisheet` with
  `tools/baseline/capture.py` and copied only the `rules.json` files that
  differed: `cov_advanced` `pf_bal`, `pfdiv_bal`, `ts_bal` (P-02 X10 Failed to
  Not checked) and `cov_multisheet` `pf`, `pfdiv`, `ts`, balanced and three
  phase (P-01 W13 Failed to Not checked). No other file was taken over.
- After the update: `tests/test_baseline.py`, `test_baseline_wording.py` and
  `tests/services/test_analysis_baseline.py` 101 passed, 0 failed.

## 2026-12-23 — Review after ADR 0065; C74 and C75 (branch `claude/refactoring-next-steps-9f0590`)

The code of ADR 0065 was read against its findings and `AGENTS.md`
([result](../decisions/0065-network-lookup-and-calculation-structure.md#review-after-the-stages)),
and two backlog items were fixed.

- C75: rule E-19 and the HV fault checks read the earth networks of the return
  path model, with the project's default earthing system. Before, a source on
  *Default* was always read as TN-S there. With default TT or IT, a transformer
  on *Default* with separate RB and RE now gets the E-19 warning, as one set to
  TT or IT already did.
- C74: the let-through graph and the curve dialog derive the pre-arcing I²t of
  a fuse at the grid frequency. In the test (100 A fuse, 60 Hz) 42 479 A²s
  became 35 399 A²s, the value the selectivity check uses.
- Tests written on the old code first: the two E-19 cases and the 60 Hz case
  failed there as described. A service test checks that the curve dialog gets
  the frequency of the project.
- Element results, node results and rules check of the 21 projects before and
  after, balanced power flow, at 50 and 60 Hz, with the stored default
  earthing system, TT and IT (126 runs): no difference. In 30 of these the
  analysis stops, as before (`cov_impedance`, `cov_trafo3w`, `cov_xward`,
  `empty`, `islanded`).
- Runs: `tests/engine` 1100 passed, 1 skipped (Linux only), 24 xfailed;
  `tests/services` 290 passed, 16 skipped; `test_baseline.py` and the other
  tests 76 passed. 0 failed; the baseline is untouched.

### Wording of P-03 and earthing of new sources (C84, C85)

- P-03 now reads *Device breaking capacity > Maximum fault current*; the
  tooltip of *Disconnection time* says lowest fault current. Taken in with
  `baseline-accept-wording`: 54 `rules.json` files, one caption line in each.
- New sources (C85): 9 service tests written on the old code first, all failed
  there. They check that each selected earth network is in its list, that no
  unused network is made, the neutral earthing with default TN-S, TT and IT,
  and one undo entry for an insert.
- A new three-winding transformer has one common RE for both secondary
  windings (owner, 2026-12-23); two tests, failing on the old code first.
- Baseline update approved by the owner: the P-03 caption in the *Passed* list
  of `rules.json` (48 files), which the wording tool does not take in. Before it,
  the 18 baseline comparisons that failed differed in this caption only.
- Final runs: `tests/engine` 1102 passed, 1 skipped (Linux only), 24 xfailed;
  `tests/services` 299 passed, 16 skipped; `test_baseline.py` and the other
  tests 76 passed. 0 failed.
- No protocol, file format or frontend code change. Not run: frontend checks,
  sidecar build, the desktop app by hand.

## 2026-12-23 — Network graphs, results overlay, click to drop, neutral as PEN (branch `claude/network-export-ui-improvements-29b8be`)

[ADR 0067](../decisions/0067-network-graphs-results-overlay-and-drawing-modes.md),
backlog C79.

- Results: no result, node value or rule of an existing project moved. The new
  input *CPE Conductor* of the generic line and bus trunking changes the
  structure of `sample__sample` and `cov_radial_lv`
  ([baseline update](regression-baseline.md#61-pending-baseline-update-current),
  approved and applied later the same day, see below).
- `tests/engine` 1110 passed, 1 skipped, 24 xfailed. The other tests 74
  passed, 2 failed (`test_baseline.py`: the two projects above).
  `tests/services`: 2 failed, the report text of the same two projects (the
  row *CPE Conductor*); all others passed or were skipped (`test_mcp.py` after
  the export description was shortened to stay in its size budget).
- `npm run check` and `npm run build-storybook` passed.
- e2e on Windows: all workflows pass except three that fail in the same way on
  `master`: the two label width tests of `labels.spec.ts` and the font reset in
  `properties.spec.ts`. New: `results-overlay.spec.ts`; the move test checks
  that releasing the button does not drop the element.
- Seen in the browser: overlay and mode panel, light and dark theme; both
  graphs of four projects.
- The analysis of `cov_trafo3w` and `cov_impedance` still stops in the line to
  earth fault run of pandapower, as recorded in the baseline.

Two faults found on the way, both also on `master`, fixed here:

- `python -m modern.backend` without `--no-log-file` stopped at the start on an
  import order (`dto.py`). A protocol test starts it that way now.
- Another sheet chosen while an edit was still loading could leave the drawing
  on *Loading…* (`useWorkspace.ts`). The cross reference e2e test failed on it
  4 of 4 times on `master` and passes 4 of 4 times now.

Not run: sidecar build, `cargo check`, the desktop app by hand.

### Neutral and earth return data of the line library (ADR 0067 D6)

- `line.csv`: zero sequence values of 3 NAYY cables, 4 overhead lines of 0.4 kV
  (now 8 items, 3 wire and 4 wire) and 24 of 10 to 110 kV. R, X, C and Imax are
  unchanged, and so are the other 74 items.
- Stored R compared with the wires of a single conductor (EN 50182), X and C
  with the spacing they need: single conductors up to 110 kV, bundles in X at
  220 and 380 kV (backlog C86).
- Fault loops of the LV items read through `Line` agree with the table in the
  ADR and with a separate calculation, for both CPE choices and for the return
  conductor connected and not connected.
- New rule E-30 (PEN without resistance), with a test. No sample or test project
  uses these library items.
- `tests/engine`: 1110 passed, 1 skipped, 24 xfailed, plus the E-30 test.

## 2026-12-23 — Earth graph with return bars, connection check, dead sections (branch `claude/network-export-ui-improvements-29b8be`)

[ADR 0068](../decisions/0068-earth-graph-with-return-bars-and-dead-sections.md).

- A section behind an open switch, on a 0.4 kV network: the analysis stopped on
  *Different voltage levels connected* before, and runs now
  (`tests/engine/test_pipeline.py`; the test fails without the change).
- An owner project with an open breaker: run as it is, without its second
  supply, and with other breakers open. All ran, with the rules check. Nodes
  without a supply have no fault current, and RA at each node counts the
  electrodes across the open breaker.
- Earth graph and connection check made for 16 sample and test projects and
  looked at for the owner project, `cov_earth_topology` (loops, open devices) and
  `cov_trafo3w`.
- `tests/engine`: 1112 passed, 1 skipped, 24 xfailed. `tests/services`: all
  passed or skipped except the report text of `cov_radial_lv` and
  `sample__sample`. Baseline: 74 passed, the same two projects differ, by the
  input *CPE Conductor* of ADR 0067 only.
- `npm run check` and `npm run build-storybook` passed. e2e: all passed except the
  three tests that also fail on `master` (two label width tests, the font reset).

Not run: sidecar build, `cargo check`, the desktop app by hand.

### Baseline update for the input *CPE Conductor* (ADR 0067 D1)

Approved by the owner on 2026-12-23. `sample__sample` and `cov_radial_lv` were
captured again on Windows and only the entries of the new input taken in: the
field `cpe` and `alter_structure` of R0n in `model.json`, the field counts in
`d8.json` and `undo.json`, and the row *CPE Conductor* with the later row
numbers in `report.txt`. `results.json`, `node_results.json`, `rules.json` and
every other file are unchanged. Afterwards `test_baseline.py`,
`test_baseline_wording.py` and the report texts of both projects pass.

### Graphs after the review of 2026-12-23 (ADR 0068 D1)

- Impedances shown on the earth graph compared with the sections of the return
  path model for the owner project and four test projects: conductor values of
  cables were right; lines that are one loop (no return conductor, not connected
  at both ends, no data) had it on the return side and now have it on the phase side.
- Both graphs made for the owner project, `sample.gepro` and the test projects, and
  looked at for the owner project, `cov_trafo3w`, `cov_earth_faults`,
  `cov_earth_topology` and `cov_earth_cases`. `cov_xward` stops in the load flow
  with the settings used here (balanced, one step), so its graphs were not made.
- New tests: one earth symbol per earth network, every point joined to it, arrows
  at both ends, no caption on another, loop line at the free end of its symbol.
- Passed: `test_result_overlay.py` (21), protocol, schema and MCP tests (32), export tests
  of `test_analysis_reports.py` (12), engine pipeline, import and security tests
  (49), e2e of the results overlay and the analysis (9). Not run again: the
  other engine and service tests and the baseline, as only the two graph pages changed.

### Network graph pages from templates (ADR 0069), 2026-12-23

- Both graph pages of 11 test projects and `sample.gepro`, and three made-up earth
  diagrams, compared before and after: drawings, legends, connection checks and
  tables are the same, and 48 screenshots in Chromium are equal to the pixel.
  Tooltips have more rows (up to 201 per page) and no changed value. Not
  compared: `cov_xward`, which stops in the load flow with these settings.
- `tests/engine`: 1113 passed, 24 xfailed. `tests/services`: 325 passed, 16
  skipped. Baseline and baseline wording: 76 passed; no value moves.
- `npm run check`: every part passed. The EngineeringUI tests (278) ran with the
  installed Chromium in place of the pinned headless shell, and the build was run
  on its own after them.
- e2e, also with the installed Chromium: `analysis.spec.ts` (7) and the new
  `network-graphs.spec.ts` (1) passed.

Not run: the other e2e tests, `npm run build-storybook`, sidecar build, `cargo
check`, the desktop app by hand.

## 2026-12-23 — Analysis dialog warnings, test review (branch `claude/sweet-shannon-ye5eie`)

- Analysis dialog: each warning of the chosen method is a box with an icon, a
  title and a list. Wording comes from Python unchanged. Looked at in light and
  dark. No engine code changed; no value moves.
- Tests removed because another test covers the same behaviour, or because they
  only repeated a constant or tested a stub: 19 Python tests (fields, registry,
  fonts, symbols, headless import, report PDF, pipeline, rule names, capture,
  settings store, M7 proof-of-concept replay) and 11 Vitest tests (M7 stub
  backend, synthetic sheet, icon paths, 25 device chart).
- `test_report_text_equals_baseline` and `test_drawing_pdf_sheets_equal_baseline`
  run on 3 projects each instead of every project. `tests/test_baseline.py` still
  compares the report and drawings of every project. `tests/baseline/`,
  tolerances and the calculation, standards and security tests are not touched.
- `pytest tests`: before 1514 passed, 16 skipped, 24 xfailed (12 min 47 s); after
  1481 passed, 2 skipped, 24 xfailed (9 min 22 s).
- `npm run check` passed and e2e `analysis.spec.ts` (7) passed, with the installed
  Chromium in place of the pinned headless shell.

Not run: the other e2e tests, `npm run build-storybook`, sidecar build, `cargo check`.

### Schematic proof of concept (M7) removed, 2026-12-23

- Removed: the page `schematic-poc.html`, its editor `SvgSchematic.vue`, the stub
  backend, synthetic sheet, key bindings, fixtures and recorded scenario,
  `tools/schematic_poc_bench.mjs`, and the `fixture` and `catalog` commands of
  `tools/schematic/export.py`. The app build no longer contains the page. The
  last commit with them is `5ed7096`.
- Kept, used by the app: `SceneLayers.vue`, the scene types and `elementName` (now
  in `tools.ts`).
- `npm run check` passed; `test_symbol_scene.py`, `test_symbols.py` and
  `test_schematic_replay.py`: 78 passed.
- e2e with the installed Chromium: 37 passed, 2 failed. The two are
  `labels.spec.ts` (labels up to 0.65 drawing units outside their box, limit
  0.5); they fail in the same way without this change.

Not run: the other Python tests (no engine code changed), sidecar build, `cargo check`.

### Report definition from newer versions (ADR 0070 stage 1), 2026-12-23

- Branch `claude/determined-sagan-estw4i`. `reports/document/reading.py` reads a
  stored report definition part by part and keeps what it does not know. The
  report lists the elements with a network model of its own and no longer
  rebuilds that of the analysed project.
- Run with the system Python 3.13 on the report definition modules alone
  (`specification.py`, `columns.py`, `reading.py`), by a script that is not in the
  repository: definitions without unknown parts are read and stored as before;
  unknown keys, sections, tables, columns and signature keys stay after an edit
  and after a reset to defaults; 30 000 randomly damaged definitions raise no
  error other than the one for an unreadable definition, and each one that is
  read gives a valid definition that is the same after it is stored and read
  again. It found one defect (a section id that is not text), corrected.
- `compileall` of the changed Python folders passed.

**Not run:** `pixi run -e test test` (regression baseline, engine and service
tests), as pixi and the engine packages were not available in the session.
The changed element list and the two services were therefore not run at all.
Also not run: `npm run check` (one comment changed in `types.ts`), e2e, sidecar.
New tests follow in stage 6 of the ADR.

### Report content model, rule results, new sections (ADR 0070 stages 2 to 6), 2026-12-23

- Branch `claude/determined-sagan-estw4i`, Linux, pixi environment from the lock
  file (Python 3.14, pandapower 3.5.6).
- **Stage 1 was faulty.** The regression baseline, run after its commit, showed that
  the report had lost the results of all network nodes (13 projects). Corrected
  in stage 2, with a test (`test_node_results_are_in_the_report`).
- After stage 2 the report text of all 13 projects was the same as the baseline,
  apart from line breaks between the cells of two tables.
- After stage 5 a script compared every line below its own heading with the
  baseline after the intended rewrites (Yes/No, missing values, exponents,
  voltages): no difference in any of the 13 projects. **No value moved.**
- `pytest tests` in three parts: 1147 passed (engine and tools), 308 passed and 3
  failed (services), 54 passed and 13 failed (baseline). **All 16 failures are
  `report.txt`**: new order of elements and the rewrites above. No other baseline
  file differs. `tests/baseline/` is not updated; it awaits owner approval.
- e2e with the installed Chromium: 37 passed, 2 failed (`labels.spec.ts`, as
  recorded in the entry above on the M7 removal).
- PDF of `sample.gepro` (41 pages) and `cov_multisheet` rendered; cover, contents,
  summary, bill of quantities, results and rules check pages looked at.

- `npm run check` step by step: format, boundaries, licences, tool tests, type
  check, builds and 190 Vitest tests passed. The Storybook browser tests of
  EngineeringUI could not start (pinned browser not installed).

Not run: sidecar build and smoke test, `cargo check`, `npm run build-storybook`
(no EngineeringUI change), Windows.

### Report review corrections (ADR 0070), 2026-12-23

- Summary: highest loading of transformers and of lines in separate rows. The
  program version is 2.0.0 in the report and in the PDF of the drawings (it was
  1, from an old constant). Column widths of the earthing systems, selectivity
  and rules check tables. Time series ranges without exponents, also in the
  graph titles.
- Report made with graphs on for `sample.gepro` and `cov_multisheet` (time
  series) and `cov_earth_faults` (power flow); some graph pages looked at. A new
  test counts the graphs of the results section against the results.
- `pytest tests`: 1149 passed (engine and tools), 308 passed and 3 failed
  (services), 54 passed and 13 failed (baseline). The 16 failures are
  `report.txt`, as in the entry above; no value moved.

Not run: frontend checks and e2e (no frontend change), sidecar, Windows.

### Baseline update of the report text (ADR 0070), 2026-12-23

- Approved by the owner. `report.txt` of 13 projects taken from a capture of
  commit `b0d03ec`; no other baseline file changed.
- `tests/test_baseline.py`: 67 passed. `test_report_text_equals_baseline`: its
  helper now writes the changed settings as the report prints them (Yes and No);
  all of these tests pass.

### Report schedules, drawings and shared overlay layout (ADR 0071), 2026-12-23

- Branch `claude/determined-sagan-estw4i`, Linux, pixi environment from the lock file.
- **No value moved.** All JSON files of the baseline were compared with a new
  capture. Only `rules.json` (captions of L-03, V-01, P-01, P-02 in 90 files; the
  same without them), `model.json` and `d8.json` (page *Reports*) differ. In
  `report.txt` a script compared the table of every element and of its results:
  511 tables, no difference.
- `pytest tests` in parts: engine, tools and schematic 1144 passed, 15 skipped,
  24 xfailed, 2 failed; services 289 passed, 2 skipped, 22 failed; baseline 31
  passed, 36 failed. Four failures (`test_selectivity.py`, `test_tn_tt_board.py`)
  were old captions in the tests; corrected, both files pass. The other 56 are
  the baseline changes above. Checked in a separate copy with them applied: all
  pass, after two corrections. The capture tool now gives the report the power
  flow method, as the app does (one more row in the summary), and
  `test_report_text_equals_baseline` runs the rules check like the capture.
- `tests/baseline/` itself is not updated; it awaits owner approval.
- New `tests/engine/test_report_sections.py`: bill of quantities, schedules,
  earthing, drawings, overlays and graphs against the results they show.
- Reports of `sample.gepro` (power flow; unbalanced time series, with graphs),
  `cov_multisheet` and `cov_earth_topology` made; pages of every new section looked at.
- Frontend: format, boundaries, licences, tool tests, type check, build and 42
  Vitest tests of the app passed. e2e with the installed
  Chromium: 37 passed, 2 failed (`labels.spec.ts`, as in the entries above).

Not run: EngineeringUI Vitest and `npm run build-storybook` (no EngineeringUI
change), `cargo check`, sidecar build and smoke test, Windows.

### Baseline update and bill of quantities column widths (ADR 0071), 2026-12-23

- Baseline update approved by the owner: `rules.json` (90 files), `model.json`
  (21), `d8.json` (21) and `report.txt` (13), taken from a capture. `model.json`
  loses only the page *Reports*.
- Bill of quantities: common columns have the same width in every table, and the
  device rows no longer wrap. Pages of `sample.gepro` looked at.
- `pytest tests` in parts, with a new capture: 1526 passed, 17 skipped, 24 xfailed,
  none failed.

Not run: frontend checks and e2e (no frontend change since the entry above),
`cargo check`, sidecar, Windows.

### Engine layers, one source of limits and the packaged graph script, 2026-12-23

- The package left out `templates/graph/graph.js`. With the file taken out of a
  built package, both graph exports fail (`TemplateNotFound`); with it both work.
  `tests/engine/test_layers.py` now checks that every data file type is packaged,
  and `tools/sidecar_smoke.py` exports both graphs.
- `reports/` and `symbols/` are no longer called from `ProjectModel`; the signs of
  the overlay states moved to `symbols/overlay.py`; report schedules and graphs
  read the loading, loss and voltage drop limits from the overlay quantities.
- `pytest tests` in parts, with a new capture: 1529 passed, 17 skipped, 24 xfailed,
  none failed. `tests/baseline/` not changed; no value moved.
- Package built on Linux. The normal build failed at its import check (system GLib
  packed, C88 in the backlog). Built with `LD_LIBRARY_PATH` set to the `lib` folder
  of the bundle environment: import check and `sidecar-smoke` passed.

Not run: frontend checks and e2e (no frontend change), `cargo check`, Windows.

### One scale of the report drawings and the earthing drawing (ADR 0072), 2026-12-23

- Reports of `sample`, `cov_multisheet` and `cov_earthing` made: every drawing of a
  report has the same scale; the earthing pages of `sample` and `cov_earthing` looked at.
- `pytest tests` in parts, with a new capture: 1515 passed, 17 skipped, 24 xfailed,
  16 failed. All 16 are the report text against the baseline (13 projects, 3 of them
  also through the services): only the new titles and legends *Earthing - ...*. No
  calculated value moved. `tests/baseline/` is not updated; it awaits owner approval.
- Frontend: format, boundaries, licences, tool tests, type check, build and 42
  Vitest tests of the app passed. e2e with the installed Chromium: 37 passed, 2
  failed (`labels.spec.ts`, as in the entries above).

Not run: EngineeringUI browser tests (their Chromium is not installed here; no
change in that package), `build-storybook`, `cargo check`, sidecar, Windows.

### Baseline update for the earthing drawing (ADR 0072), 2026-12-23

- Approved by the owner: `report.txt` of 13 projects, taken from the capture of the
  entry above. Only lines added (titles and legends of the earthing drawings).
- The 16 tests that failed above were run again with it, with the other baseline
  and wording tests: all passed.

### Report drawings at full size on the paper of their sheet (ADR 0073), 2026-12-24

- A test render with scratch templates first (owner's request), then the reports of
  `sample`, `cov_earth_faults`, `cov_multisheet` and `cov_earthing` made with the
  change. Each drawing is on a page of the size of its sheet (A3 and A4 portrait in
  `sample`), at full size; contents page numbers and PDF bookmarks point to the
  drawings; no blank pages. The legend box is where the title block was, and on
  `cov_earth_faults` (a load in the title block area, no free place of 180 x 36 mm)
  on the next page. Drawings with parts outside the frame are reduced alone, 89 to
  99 % in the test projects, and their title says so.
- The preview of `cov_earth_faults` looked at in a browser: drawings keep their
  proportions, the legend follows the drawing.
- `pytest tests`: 1533 passed, 2 skipped, 24 xfailed, 16 failed. All 16 are the
  report text against the baseline (13 projects, 3 of them also through the
  services): the numbered titles, the drawing number and revision, the legend and
  the limit on lines of their own, the notices of reduced drawings. No calculated
  value moved. The "not checked" drawing PNG warnings are the same on `master`.
  `baseline-accept-wording` takes none of it, as the titles add numbers;
  `tests/baseline/` is not updated and awaits owner approval.
- After the last change, `test-fast` (all but the baseline comparisons): 1478 passed,
  24 xfailed, none failed.
- Owner review of the first build: the border lines and the border of the legend
  box looked heavy. Now only the corners of the drawing area are marked (19 mm) and
  the box has no border. The option *Paper of the drawings: report paper* added
  (D6): `sample` and `cov_earth_faults` rendered both ways and looked at; on A4 the
  drawings of `sample` are at 68 %, A3 and A4 sheets alike, with the legend of the
  A4 sheet below its drawing; `cov_earth_faults` at 61 to 62 % (reduced further, as
  parts lie outside the frame). `test-fast` after this: 1479 passed, 24 xfailed, none
  failed. A new capture of `sample` and `cov_earth_faults` gives the same report text
  as the capture above.
- Second owner review (report paper): one scale for all made drawings that fit
  smaller and pushed the legend box of the A4 sheet out of its drawing area. Now
  only drawings too large for the report paper are reduced, each on its own, the
  title gives no scale, and the box stays within the drawing area when it can.
  `sample` and `cov_earth_faults` rendered again on the report paper and looked at;
  `test-fast`: 1479 passed, 24 xfailed, none failed.

Not run: frontend checks and e2e (no frontend change), `cargo check`, sidecar, Windows.

### Baseline update for the full size report drawings (ADR 0073), 2026-12-24

- Approved by the owner: `report.txt` of 13 projects, from a new capture of the final
  code, the same text as the capture reviewed above. Only the text of the drawing
  sections changed (numbered titles, drawing number and revision, legend and limit on
  lines of their own, notices of reduced drawings); no calculated value moved.
- `tests/test_baseline.py` and the report text tests of the services run again with
  it: 83 passed, 2 skipped.

## 2026-12-23 — Plan of the combined coordination view (ADR 0074 to 0076, proposed)

Documentation only, on `claude/wizardly-franklin-phk4xt`. Measured with scratch
scripts in the `test` environment; no code changed:

- Is marker: after an analysis of `sample.gepro`, five devices of the analysed
  copy have `sel_is_ka`, none of the live project, and `protection.coordination`
  gives no `selectivity-limit` item. The same for all other projects opened (C89).
- Prospective peak line at 11 kV for LV faults: 25 kA gives 49.9 kA, the engine
  function 74.2 kA; 50 kA gives 100.4 kA and 148.5 kA (C90).
- 17 device pairs with a selectivity result, none with let-through data.
- gG curves rebuilt from four points: table in ADR 0074.
- Relative links of the changed documents and `git diff --check`: no fault.

Not run: test suites, frontend checks and Sphinx (no code or manual page changed).

## 2026-12-23 — Coordination view defects C89 and C90 (ADR 0075 stage 1)

On `claude/wizardly-franklin-phk4xt`. Display only: no result, rule or file of
`tests/baseline/` changes.

- Is marker: `protection.coordination` takes the results of the current analysis.
  `sample.gepro` now has the marker of all five devices with an Is; none without
  an analysis or after an edit. New test.
- Prospective peak line: one line for each voltage on the peak graph, with n at
  the current at the device. 25 kA at 415 V drawn at 11 kV is 74.2 kA (was
  49.9 kA). New test. Chart fixture `coordination-sample-s1.json` regenerated:
  only this line moves.
- Two tests that expected no change of the view after an analysis now leave the
  Is markers out of the comparison.
- `tests/engine` 1156 passed, 24 xfailed; `tests/services` 312 passed, 2 skipped;
  `tests/test_baseline*.py` 75 passed.
- `npm run check` passed (EngineeringUI 276, app 43 tests); `npm run
  build-storybook` passed. e2e: 37 passed, 2 failed (`labels.spec.ts`, as in the
  entries above). Browser: the installed Chromium headless shell 1243, not the
  1254 that the pinned Playwright asks for.

Not run: a look at the view by eye in both themes, `cargo check`, sidecar, Windows.

## 2026-12-23 — Generic gG fuse curves (ADR 0074, stage 2 of ADR 0075)

On `claude/wizardly-franklin-phk4xt`. `tests/baseline/` is not updated: the owner
updates it after the report work is merged.

- `tests/engine` with the new `test_fuse_curves.py`: 1184 passed, 24 xfailed, and one
  failure, the chart fixtures, since regenerated (`coordination-advanced.json`,
  `coordination-radial-lv.json`: the fuse curve only).
- `tests/services`: 312 passed, 2 skipped.
- `tests/test_baseline*.py`: 73 passed, **2 failed as expected** (`cov_advanced`,
  `cov_radial_lv`). A capture of both against the baseline: `results.json` and
  `rules.json` equal; the stored fuse curve differs in `curves.json`, `model.json`
  and `d8.json`.
- `test_generic_gg_fuse_follows_gates` now looks for the gates in the curve; it
  expected a list of the four gates alone.
- Before/after values: ADR 0074. `npm run check` passed.

Not run: e2e (no application code changed since the entry above), `cargo check`,
sidecar, Windows.

## 2026-12-23 — Coordination study in the engine (ADR 0075 stage 3)

On `claude/wizardly-franklin-phk4xt`. No result changes; `tests/baseline/` is not
updated (see the entry above).

- `tests/engine`: 1200 passed, 24 xfailed. `tests/services`: 325 passed, 2 skipped.
- `tests/test_baseline*.py`: 73 passed, 2 failed (`cov_advanced`, `cov_radial_lv`),
  the same as in the entry above: only the stored fuse curve differs, no
  difference in `results.json` or `rules.json`.
- New tests: the strips against `selectivity_limit` for generic MCB, MCCB and gG
  pairs; `protection.study` against the stored results and the rules check on
  ten projects; an edited rating against a new analysis; the curve fields change
  no fault current.
- `cov_impedance`, `cov_trafo3w` and `cov_xward` are left out of the project test:
  their short circuit runs stop with an error, also at the commit before this one.
- Found: backlog C95 (rule L-04 above the end of the damage curve) and C96 (Is
  passes over a narrow overlap).

Not run: `npm run check`, Storybook and e2e (no frontend code changed), `cargo
check`, sidecar, Windows. No project has a pair with let-through data (C93), so
the energy and peak methods are tested on built networks only.

## 2026-12-24 — Rule L-04 beyond the end of the damage curve (ADR 0077, backlog C95)

On `claude/wizardly-franklin-phk4xt`. `tests/baseline/` is not updated.

- 19 L-04 verdicts in `cov_earth_cases`, `cov_earth_faults`, `cov_earth_topology` and
  `cov_earthing` go from *Passed* to *Not checked* (table in the ADR). No calculated
  value moves; no other rule changes.
- `tests/engine`: 1201 passed, 24 xfailed.
- `tests/services`: 321 passed, 2 skipped, **4 failed as expected**
  (`test_analysis_baseline.py`, the four projects above).
- `tests/test_baseline*.py`: 69 passed, **6 failed as expected**: the same four, and
  `cov_advanced` and `cov_radial_lv` (ADR 0074).

Not run: frontend checks and e2e (no frontend code changed), `cargo check`, sidecar,
Windows.

## 2026-12-24 — Merge of master and baseline update (ADR 0074, ADR 0077)

On `claude/wizardly-franklin-phk4xt`, after the merge of master (`af8d393`). Master
took ADR 0072, 0073 and backlog C88 for the report work, so the ADRs of this branch
are now 0074 to 0077 and its backlog items C89 to C96. The commit messages before
the merge have the old numbers (ADR 0072 to 0075, C88 to C95).

Baseline, approved by the owner:

- `rules.json` and `report.txt` of `cov_earth_cases`, `cov_earth_faults`,
  `cov_earth_topology`, `cov_earthing`: only L-04 changes, 19 lines from Passed to
  Not checked.
- `curves.json`, `model.json`, `d8.json` of `cov_advanced`, `cov_radial_lv`: the curve
  of one generic gG fuse each.
- Only the differences between a capture of master and one of this branch, both made
  in the same container, were taken over. `results.json` is not touched.

Checks:

- `tests/engine`: 1210 passed, 24 xfailed. `tests/services`: 325 passed, 2 skipped.
- `tests/test_baseline*.py`: 72 passed, **3 failed**: `cov_advanced`,
  `cov_earth_topology`, `cov_earthing`, only in the text *Reduced to N %* of the report
  drawings (1 % apart, or 98 to 99 % against no reduction). Plain master fails the same
  way in this container: the size of the drawing depends on the installed fonts. The
  baseline keeps the values of master.
- `npm run check` passed (EngineeringUI 276, app 43 tests).

Not run: Storybook build, e2e, `cargo check`, sidecar, Windows.

## 2026-12-24 — Combined coordination view (ADR 0075 stage 4, backlog C92)

On `claude/wizardly-franklin-phk4xt`. The view, `EuiStackedLogPlot`, the protection
path and the choice of voltage. No calculation changed; no result or rule moved.

- `tests/engine`: 1210 passed, 24 xfailed; the four tests added after that run passed
  with the coordination, selectivity and security tests (185 passed).
- `tests/services`: 325 passed, 2 skipped, 2 failed in the full run. Both failures were
  a mistake in the helper of the two new tests. After the correction their file and
  `test_properties.py` passed (75).
- `tests/test_baseline*.py`: 72 passed, 3 failed: `cov_advanced`, `cov_earth_topology`,
  `cov_earthing`, only in the text *Reduced to N %* (fonts of this container, as in the
  entry above).
- `npm run check` passed (EngineeringUI 294, app 52 tests). `npm run build-storybook`
  passed.
- `npm run e2e`: 38 passed, 2 failed: `labels.spec.ts` for `sample.gepro` and
  `cov_earthing.gepro`, which failed in this container before this work too.
- Looked at in the browser: the view in the light theme with the sample project; the
  dark theme only in the Storybook story.
- Time to get the curves again after a changed rating in `sample.gepro` (all elements
  selected): 0.45 s before, about 0.01 s now, because the voltages are kept when only
  curves or ratings change. The checks take 0.3 to 0.5 s.

Not run: `cargo check`, sidecar, Windows.

## 2026-12-24 — Combined coordination view after review (ADR 0075 D11)

On `claude/wizardly-franklin-phk4xt`. Display only: no result, rule or curve moved. The
study answers with two more facts, the graph that decides each part of a range and the
range of the limits of a line.

Defects corrected:

- Box zoom panned a zoomed graph in Edge and in the WebView2 of the Windows app, where
  the chart library listens to pointer events. The new e2e test runs as Edge; it fails
  without the correction.
- A mouse click on a legend entry did nothing, because the legend was redrawn at the end
  of each press. The read-out now leaves out what the legend hides.
- The combined view had no points on damage, starting and let-through curves.

Checks:

- `tests/engine`: 1215 passed, 24 xfailed. `tests/services`: 327 passed, 2 skipped.
- `tests/test_baseline*.py`: 72 passed, 3 failed: `cov_advanced`, `cov_earth_topology`,
  `cov_earthing`, only in the text *Reduced to N %* (fonts of this container).
- `npm run check` passed (EngineeringUI 301, app 54 tests); `npm run build-storybook`
  passed.
- `npm run e2e`: 39 passed, 2 failed (`labels.spec.ts`, which failed here before too).
- Chart fixtures written anew: only the role of the prospective lines changed.
- Looked at in the browser in the light theme; the dark theme only in the story.

Not run: `cargo check`, sidecar, the packaged Windows app.

## 2026-12-24 — Combined coordination view, corrections (ADR 0075 D11)

On `claude/wizardly-franklin-phk4xt`. Display only: no result, rule or curve moved.

- After a selection was cleared, some curves stayed pale: their light background edge was
  drawn over them, because an update of the chart puts returning series last. Each curve now
  has a drawing order of its own. The new e2e check fails without the correction.
- The names of limits are badges on the left axis. The reason of a verdict is in the tooltip
  of its check.

Checks: `npm run check` passed (EngineeringUI 302, app 54 tests); `npm run build-storybook`
passed; `npm run e2e`: 39 passed, 2 failed (`labels.spec.ts`, which failed here before too).
Python tests not run, as no Python changed.

## 2026-12-24 — Earth fault selectivity (ADR 0076, backlog C94)

On `claude/wizardly-franklin-phk4xt`. New results `sel_lg_result` and `sel_lg_open` on
protection devices. No present value, rule or curve moved. **The baseline is not updated: it
waits for the owner's approval.**

New results (`sample_files/` and `tests/projects/`; no other project has a pair with a ground
release or an RCD):

| Project | Device below | Selectivity L-G | Both may trip |
| --- | --- | --- | --- |
| `cov_earth_cases` | Q2 below Q1 | Total | |
| | Q4 below Q3 | Not selective | 39.4 to 43.8 A |
| | Q6 below Q5 | Not proven | 1.05 to 1.8 kA |
| `cov_earth_faults` | Q5 below Q4 | Total | |
| | Q6 below Q5 | Not selective | 1.08 to 1.2 A |
| `cov_earthing` | Q2 below Q1 | Partial | 0.315 to 3.47 kA |
| | Q6 below Q5 | Not selective | at 10 kA (Isc of Q6) |

Hand-worked pairs in `tests/engine/test_earth_selectivity.py`: ground release above a fuse
(limit 3218 A), above a ground release, above a breaker without one, *Selective* and
*Instantaneous* RCD above an RCD, across a Dyn transformer, and the peak method.

Checks:

- `tests/engine`: 1226 passed, 24 xfailed.
- `tests/services`: 324 passed, 2 skipped, 3 failed (baseline of the three projects above).
- `tests/test_baseline*.py`: 70 passed, 5 failed. `cov_earth_cases`, `cov_earth_faults` and
  `cov_earthing` have the new results, as additions only. `cov_advanced`, `cov_earth_topology`
  (and `cov_earthing`) differ in the text *Reduced to N %* (fonts of this container).
- `npm run check` passed (EngineeringUI 302, app 57 tests). `npm run e2e`: 40 passed, 2 failed
  (`labels.spec.ts`, which failed here before too).
- Looked at in the browser in the light theme.

Not run: `cargo check`, sidecar, the packaged Windows app.

## 2026-12-24 — Baseline update for earth fault selectivity (ADR 0076)

Approved by the owner on 2026-12-24. `results.json` (6 runs each) and `report.txt` of
`cov_earth_cases`, `cov_earth_faults` and `cov_earthing`: the new results of the 7 devices in
the entry above. Only lines added, none changed or removed. The rows were taken into the
stored files one by one, so that the fonts of this container do not enter the baseline.

- `tests/engine`: 1226 passed, 24 xfailed. `tests/services`: 327 passed, 2 skipped.
- `tests/test_baseline*.py`: 72 passed, 3 failed: `cov_advanced`, `cov_earth_topology`,
  `cov_earthing`, only in the text *Reduced to N %* (fonts of this container).

## 2026-12-24 — Protection coordination in the PDF report (ADR 0078, backlog C51)

New report section. No result, rule or curve moves: only `report.txt` differs from the
baseline, all other data files are equal within its tolerances. The PNG drawings were not
compared (other fonts in this container).

- `tests/engine`: 1245 passed, 24 xfailed. `tests/engine/test_report_coordination.py` checks
  that each check of the study is in one table with the same verdict and values.
- `tests/services`: 325 passed, 2 skipped, 2 failed (report text of `sample__sample` and
  `cov_multisheet`, see below).
- `tests/test_baseline*.py`: 67 passed, 8 failed, all in `report.txt`: `sample__sample`,
  `cov_multisheet`, `cov_radial_lv`, `cov_earth_cases`, `cov_earth_faults`,
  `cov_earth_topology`, `cov_earthing`, `cov_advanced`. A separate capture shows two added
  blocks in each (table of contents and the section) and no removed line, apart from the
  text *Reduced to N %* (C97). **The baseline is not updated**; it waits for approval.
- `npm run check` passed (EngineeringUI 302, app 57 tests). `npm run e2e`: 40 passed, 2 failed
  (`labels.spec.ts`, which failed here before too).
- `bundle-backend` and `sidecar-smoke` passed on Linux.
- Pages of `sample`, `cov_multisheet`, `cov_earth_faults` and `cov_earthing` looked at.

After these runs the figures were put in order from the supply down, and the note got the
names of devices with an unchecked line. `tests/engine`, `test_analysis_reports.py` and the
capture of the 8 projects were run again with this; the other checks were not.

Not run: `cargo check` (no change in the shell), the packaged Windows app.

## 2026-12-24 — Review of the coordination work (ADR 0075 to 0078)

Review for modularity, maintainability and documentation. No result, rule or verdict changes.

Defects corrected:

- Report: an Ik min of 0 A (earth fault with no way back) was printed as an empty cell. It is
  0.00 now (Q7 of `cov_earth_faults`).
- Report: the shared curve of equal devices was pale above the Ik max of the first of them, now
  above the largest. No project of the baseline shows a difference.
- View: the limits of one element shared a key, so the PE limit of a cable and the Ipk of bus
  trunking were not in the *Curves* list and were switched with another limit.

Structure:

- Words that view and report share come from the engine only (`group_label`, `symbol`). The PE
  limit has a role of its own; both had looked for it in the title.
- `build_plot` (report) and `combinedData` (view) are in steps. The list of checks and the
  menu of curves are components of their own, out of `CoordinationDialog.vue`.
- One place each for the present analysis in `protection.py`, the panel of a method, the time
  margins, and a network with replaced elements (`NetworkModel.with_elements`).

Checks:

- Report figures, tables and the study of 8 projects compared with the version before: equal,
  apart from the Ik min above. The chart fixtures differ only in ids.
- `tests/engine`: 1242 passed, 24 xfailed. `tests/services`: 325 passed, 2 skipped, 2 failed.
  `tests/test_baseline*.py`: 67 passed, 8 failed. All failures are the report text of the 8
  projects in the entry above, which waits for approval.
- `npm run check` (EngineeringUI 302, app 58 tests) and the Storybook build passed.
  `npm run e2e`: 40 passed, 2 failed (`labels.spec.ts`, as before). The key of a limit was
  changed after this; `npm run check` and the coordination tests of the e2e suite ran again.
- The dialog looked at in the light theme.

Not run: the sidecar bundle again (no new module or data file), `cargo check`, the packaged
Windows app.

## 2026-12-24 — Baseline update for the coordination section of the report (ADR 0078)

Approved by the owner on 2026-12-24. Only `report.txt` of 8 projects:

- `sample__sample`, `cov_multisheet`, `cov_radial_lv`, `cov_earth_cases`, `cov_earth_faults`,
  `cov_earth_topology`, `cov_earthing`, `cov_advanced`: the section *Protection coordination*
  and its entries in the table of contents. Only lines added.
- The text *Reduced to N %* in three of them, as in CI (C97): `cov_advanced` 4 lines more,
  `cov_earth_topology` 5 in place of 3, `cov_earthing` 2 changed.

Each changed line was checked to be one of these two kinds before the files were taken in.

- `tests/test_baseline*.py`: 75 passed.
- `test_analysis_reports.py` and `test_analysis_baseline.py`: 41 passed, 2 skipped.
- Not run again, as only baseline files and documents changed: the other suites.

### Earthing design module (ADR 0080), 2026-12-24

Branch `claude/nice-bell-kz9rdk`, started from `af8d393c`.

- **Library** (`gelectrical/vendor/earthing/`): validation suite 217 passed, 14
  informational. Changes and their evidence are listed in its README.
- **Engine tests:** 1188 passed, 24 xfailed. **Services and MCP:** 328 passed, 2 skipped.
  **Frontend:** `npm run check` and the Storybook build pass.
- **Baseline:** 64 passed, 3 failed (`cov_advanced`, `cov_earth_topology`,
  `cov_earthing`). The only differences are the notices "Reduced to ... %" of
  report drawings, by 1 % or added. The same three fail in this container on the
  commit before the module (text widths of its fonts). No calculated value moved;
  `tests/baseline/` is not changed.
- **Current of each earth network:** new output of the return path model. A test
  checks that the currents of a fault add up to 0, and that the largest one is the earth
  current IE that the model already gave.
- **Sample site** (mesh 20 x 12 m with four rods, plate and strip 10 m away, 100 Ohm.m,
  600 A and 30 A): 2.708 and 13.690 Ohm, transfer 0.834 Ohm, highest touch voltage 889 V.
  The same values in the source tree and in the frozen backend, on the screen and in the
  report. Report section, plan and 3D view looked at.
- **Browser workflows** (Chromium): both new ones pass. Of the other 39, `labels.spec.ts`
  fails for its two projects here, with the same labels and sizes on `af8d393c` (fonts
  of the container).
- **Frozen backend** (Linux): builds; solve, map and report run in it. The smoke test
  passes only after replacing GLib in the bundle: PyInstaller took the older GLib of this
  machine instead of the pinned one, and Pango then did not load. This does not come from the
  module, but can happen on any build machine with its own GLib.

- **With `master` merged in** (`4eb861bc`, protection coordination): baseline 67 passed, so
  the three failures above are gone with the updated baseline; engine 1266 passed, 24
  xfailed; services and MCP 344 passed, 2 skipped; `npm run check` and the Storybook build
  pass; browser workflows 42 passed, the same 2 of `labels.spec.ts` failed. The frozen
  backend was not built again.

- **3D view, picking and values at the pointer** (after the merge): unit tests of the
  picking, and the browser workflow now turns, moves, zooms and fits the view, reads the
  current of a rod and the voltage of the surface, and selects a rod. Service test: an
  electrode alone on its earth network leads all of its current.

- **Follow-up:** the analysis warns when a resistance does not belong to the electrodes
  drawn now (service test). The sidecar spec takes shared libraries from the pixi
  environment where it has them, so a new build on the same machine passes the import
  check and the smoke test with no manual step. 3D view looked at in the dark theme; found
  and fixed there: the elements did not come back after a new calculation of an
  unchanged layout (browser test).
  All suites again: engine 1266 passed, 24 xfailed; baseline 75 passed; services and MCP
  345 passed, 2 skipped; `npm run check` passes; browser workflows 43 passed, the same 2 of
  `labels.spec.ts` failed.

- **Owner's review: views, results and report** (after the merge). Calculated values of
  the layouts and of the network analysis did not move; the highest voltages of the owner's test
  project are the same before and after (2344, 4561 and 854 V).
  - Contours: the area of each band agrees with a count of the map points above its value,
    each line runs between the points around it, and the bands of the touch voltage have an
    edge at the limit (service tests).
  - Currents: those of the electrodes add up to the current of their network, also after saving
    and opening. Negative currents keep their sign.
  - Browser workflow: closed fence, results panel, results of an outline, an electrode and a
    network, steps, contour lines, 3D view from below, and the question whether to run the
    analysis, after which the fault gives its new currents.
  - Plan and 3D view looked at in both themes and the report as PDF, with the owner's project.
- All suites: engine 1266 passed, 24 xfailed; baseline 75 passed; services and MCP
  349 passed, 2 skipped; `npm run check` parts and the Storybook build pass; browser workflows 43
  passed, the same 2 of `labels.spec.ts` failed (fonts of the container). The frozen
  backend builds, passes the smoke test and draws the three maps of the test project.

- **Soil coupling in the network analysis (ADR 0081, accepted by the owner and built):**
  results change for projects with an earthing layout of two or more networks.
  - Closed formulas (`tests/engine/test_soil_coupling.py`): fault between two networks
    `R11 + R22 − 2·R12`; two bonded networks `(R11·R22 − R12²)/(R11 + R22 − 2·R12)`;
    transferred voltage `R12·I` on a network without current; three networks with a conductor
    against the loop equations; `R12` = 0 equals independent networks; the earthing systems
    and RA do not change.
  - Voltages of the analysis equal **R**·I of the layout for the HV faults of
    `cov_earth_cases` with couplings between all its networks.
  - LV neutral on its own earth near RE: U2 falls for enclosures on RE and rises for the others.
  - Owner's test project, fault at Q1, T1: 740.9 A to 943.1 A, UE of *RE T1* 3187 V to 3093 V (layout
    2430 V to 3093 V), clearing time 0.183 s to 0.053 s. 22 of 10 572 values moved (16 numbers,
    6 texts), all for this fault. Table in ADR 0081.
  - No value moved in `sample_files/sample.gepro`, `cov_earth_cases` and `cov_earthing`
    (coupling on and off), and `tests/baseline/` is unchanged.
  - Found and fixed: the report took the layouts as they were when the analysis ran, so earth
    currents chosen afterwards were missing. It also says now when the analysis has other
    currents than the layout.
  - All suites: engine 1279 passed, 24 xfailed; baseline 75 passed; services and MCP 350 passed, 2
    skipped;
    `npm run check` parts pass; browser workflows 43 passed, the same 2 of
    `labels.spec.ts` failed (fonts of the container). Dialog *Earth networks* looked at in both themes,
    report as PDF.
- **Soil coupling simplified, element size** (same day):
  - The voltages of coupled networks are now R·I of the currents already in the results, not an extra
    output of the model. The same 22 values as before move on the owner's test project, with
    the same numbers.
  - Element size: short electrodes get at least about 10 elements (table in ADR 0080 D5;
    `tests/engine/test_earthing_element_size.py`). On the owner's test project *RE T1* goes from
    4.3007 to 4.2961 Ω (-0.1 %) and *RB G1* from 4.5466 to 4.5466 Ω at the next calculation.
    A layout that was calculated before counts as out of date once.
  - Touch voltage of IEEE 80 Annex B Example 1 against an independent solution: 921.3 V and
    921.5 V; the published value is 984.3 V (reason in `gelectrical/vendor/earthing/README.md`).
  - All suites: engine 1288 passed, 24 xfailed; baseline 75 passed, unchanged; services and
    MCP 350 passed, 2 skipped; browser tests of the earthing pages 7 passed. The other browser
    tests were not repeated, as no frontend code changed.
- **Fault duration of a layout from the network analysis** (owner, same day; ADR 0080 D6):
  - The touch voltage limit of the layout equals *UE permissible* of the analysis for each HV
    fault with one in `cov_earth_cases` (service test). Owner's test project: fault at G1, W1 5 s and
    76 V, before 199 V; fault at Q1, T1 0.053 s and 478 V, before 199 V. No value of the network
    analysis moved.
  - Published library 2.0.3 against the line sources of the local copy: table in
    `gelectrical/vendor/earthing/README.md`.
  - All suites: engine 1288 passed, 24 xfailed; baseline 75 passed, unchanged; services and MCP
    352 passed, 2 skipped; app Vitest 83 passed; browser tests of the earthing design 3 passed. The other
    browser tests were not repeated.
- **Isolated metal in a layout** (owner, 2026-12-25; ADR 0080 D6): a fence or equipment without an earth network is
  checked at the average surface potential along it.
  - Against models with each post as an electrode: touch voltage -4 % to +14 % in nine cases, table in
    ADR 0080 D6. One of them is a service test.
  - Owner's test project, fault at Q1, T1: fence 1608 V, highest touch voltage 1249 V, not checked before. The
    highest value of the map, the resistances and the network analysis did not move.
  - Engine 1288 passed, 24 xfailed; baseline 75 passed, unchanged; services and MCP 354 passed, 2 skipped;
    app Vitest 83 passed; browser tests 43 passed, 2 failed (`labels.spec.ts`, fonts of the container, as before).
    Report section and plan looked at in the owner's test project.
- **Elements of the 3D view in their real shape** (owner, 2026-12-25): conductors from end to end and discs, before a
  dot for each element. Drawing only, no result moved. The pieces of a rod add up to its length and the discs of a plate
  to its area (service test). Engine 1288 passed, 24 xfailed; baseline 75 passed, unchanged; services and
  MCP 354 passed, 2 skipped; app Vitest 85 passed; browser tests of the earthing design 3 passed, the others not
  repeated. Looked at in the owner's test project in both themes.
- **Current density of the electrodes** (owner, 2026-12-25; ADR 0080 D7): a new result, no existing one moved.
  - Checked against current / surface worked out by hand for a rod, plate, round conductor and mesh, and the
    elements add up to their electrode (service tests).
  - Owner's test project: fault at Q1, W1 (5 s): two rods with 395 and 387 A/m², limit 339 A/m². Fault at Q1, T1 (0.053 s):
    the same currents, limit 3286 A/m².
  - Engine 1288 passed, 24 xfailed; baseline 75 passed, unchanged; services and MCP 357 passed, 2 skipped.
  - App Vitest 85 passed; browser tests 43 passed, 2 failed (`labels.spec.ts`, fonts of the container, as before).
    Report section and 3D view looked at in the owner's test project.

- **Review before the merge** (2026-12-25): `solver.py` divided into the solution, limits, voltage maps and results;
  drawing of the 3D view in its own file. No result moved.
  - Owner's test project: 46 replies of the services (layout, elements and the three maps, for three faults and
    three limits, and the list of faults) are identical before and after. The 3D view draws the same picture from above
    and from the side (same checksum).
  - Engine 1288 passed, 24 xfailed; baseline 75 passed, unchanged; services and MCP 357 passed, 2 skipped; `npm run check`
    (EngineeringUI 305 and app 85 tests) and `npm run build-storybook` passed. Browser tests: 43 passed, 2 failed
    (`labels.spec.ts`, fonts of the container, as before).
  - Frozen backend built again: smoke test passed, and the module gives the same resistances and touch voltage
    in it as from source (fault at G1, W1: 5476.87 V).

Not run: `cargo check` (no Rust change, and the GTK and WebKit libraries are missing in the container), Windows,
WebKitGTK, the packaged desktop window.

## 2026-12-24 — Report tab and separate exports (ADR 0083)

The report has its own ribbon tab with the preview and the settings; each output has its own
export; the analysis run writes no files. No calculation, rule or report content is changed.

- `npm run check` in parts: format, boundaries, licences, tool tests, type check and builds
  passed. App: 63 tests passed (5 new for the tab). EngineeringUI: 304 passed, with the story
  tests in the Chromium of the machine. The Storybook build passed.
- The tab was looked at in a browser in both themes, against a scripted stand-in for the backend:
  layout, export menu, banner and the update after an edit only.
- The table of methods in the protocol document was compared with the service sources by a script.

- `tests/engine`: 1242 passed, 24 xfailed. `tests/services`: 329 passed, 2 skipped (fonts differ
  from the baseline environment). `tests/test_baseline*.py`: 75 passed, baseline files unchanged.
- `npm run e2e` with the Chromium of the machine: 41 passed, 2 failed (`labels.spec.ts`, as in the
  entries above).

Not run: `cargo check` (no change in the shell), the sidecar bundle and the packaged app.

Later the same day, after the owner's review: buttons in place of the export menu, *Export
report* first and in the accent colour, no *Run* group on the tab. Format, type check, app (63)
and EngineeringUI (304) tests, builds and Storybook build passed; the five e2e files that use
the tab: 18 passed. The tab was looked at with the real backend in both themes. No Python file
changed, so the Python suites were not run again.

**Rebased onto `master` with the earthing design module** (`0b3d4c90`, 2026-12-25; the ADR was 0079
before): opening the Report tab leaves the Design workbench, as Home and Analysis do.

- Engine 1288 passed, 24 xfailed; baseline and earthing validation 292 passed, baseline files
  unchanged; services and MCP 359 passed, 2 skipped.
- Format, boundaries, licences, tool tests, type check and builds passed; app 90 and EngineeringUI
  307 tests passed; the Storybook build passed.
- Browser tests: 44 passed, 2 failed (`labels.spec.ts`). The same two fail on `master` in this
  container with the same labels and sizes. New step: Design to Report and back.
- Not run: `cargo check`, the sidecar bundle and the packaged app.

## 2026-12-25 — Generator earth faults and DG set library (ADR 0084)

New generator inputs X0 (default 0.05 pu), R0, RN and XN, used in the L-G fault, and a library of
54 DG sets and 73 alternators. Checked after the rebase on master `a722873c`.

**Baseline**, approved by the owner on 2026-12-25: 87 files of `cov_earth_faults`,
`cov_earth_topology`, `cov_earthing` and `cov_generation` (regression baseline §6.1; values in the
ADR). Master and this change were captured in the same container, and only the differences
between the two were taken into the stored files, so that its fonts do not enter the baseline.
The moved values and rules are those of the ADR; no other project differs.

- `tests/test_baseline*.py`: 75 passed.
- `tests/engine`: 1405 passed, 15 skipped (`rsvg-convert` not installed), 24 xfailed.
- `tests/services`: 371 passed, 2 skipped. `tests/earthing_validation`: 217 passed.
- `npm run check`: all parts pass.
- `npm run e2e`: 44 passed, 2 failed (`labels.spec.ts`, width of breaker, line and transformer
  labels). The same two failed before the rebase without this change: fonts of this container.
- In the application: a library item was searched, previewed and applied to a generator.
- Library: the values were read from the data sheets by script. X pu·V²/kVA agrees between the 400 and
  415 V columns of each sheet. The X0 of six alternators is corrected (ADR 0084 D7).

Not run: `npm run build-storybook`, `cargo check` and the sidecar (nothing there changed).

## 2026-12-25 — Load profiles from Indian sources

57 rows added at the end of `gelectrical/database/load_profiles.csv`; no row changed or removed.
Approved by the owner.

- *ECBC 2017*, 53 rows: weekday columns of Tables 9-12 to 9-36, read by script from the text of
  the PDF of the code. The first line of Table 9-34 is broken in that text and was read from the
  page. Left out: the equipment schedule of the 24-hour office (Table 9-14), which is 0 from
  04:00 to 07:00 and looks like a mistake in the code.
- *Measured (IIIT Delhi)*, 4 rows: hourly means of the I-BLEND data set (CC0, one minute values,
  2013 to 2017) over term working days with at least 45 minutes of data in each hour, divided by
  the highest hour of the mean day. Hostel: boys and girls, mains and backup supply added, mean
  of the two shapes (494 and 475 days). Academic 667, dining 580, library 524 days.

Open in the older rows: no source was found for *Warehouse - Building - Equipment*, *External -
Night - Light* and *External - Solar - Generation*. Two more points were settled in the next entry.

- `tests/engine`: 1242 passed, 24 xfailed. `tests/services`: 327 passed, 2 skipped.
  `tests/test_baseline*.py`: 75 passed. Chart fixtures: 0 problems.
- Not run: frontend checks (no frontend change), the load profile dialog in the running app.

## 2026-12-25 — Load profile library: hotel HVAC corrected, refrigeration rows removed

Approved by the owner. Projects keep the profiles stored in them; only new selections change.

- *Large Hotel - Building - HVAC*: 0 from 00:00 to 07:00 and 1 after that, now 1 for all 24
  hours. The old values were the kitchen exhaust schedule; the HVAC operation schedule of the
  large hotel in `openstudio-standards` 0.8.2 is always on.
- Removed: the 10 freezer and display case rows (schools, supermarket, restaurants, hospital,
  large hotel). No source was found, and a fall to 0.2 at night is doubtful for refrigeration.

- `tests/engine`: 1420 passed, 24 xfailed. `tests/services`: 371 passed, 2 skipped.
  `tests/test_baseline*.py`: 75 passed. `tests/earthing_validation`: 217 passed. Chart fixtures: 0
  problems. All run after the rebase onto `42911e3`.
- Not run: frontend checks (no frontend change), the load profile dialog in the running app.

## 2026-12-25 — Load profile library: sourced solar and warehouse equipment curves

Approved by the owner. Projects keep the profiles stored in them; only new selections change.

- *External - Solar - Generation* (no source; peak 0.80, 5.3 kWh/kWp a day) is replaced by
  *External - Solar - Average day* (0.52, 3.7) and *External - Solar - Clear day* (0.68, 5.0).
  - Data: NASA POWER hourly GHI, DNI, DHI, temperature and wind, 2014 to 2023, for Delhi,
    Jaipur, Ahmedabad, Mumbai, Hyderabad, Bengaluru, Chennai and Kolkata; mean of the cities.
  - Model (pvlib 0.16.2): south, tilt equal to the latitude, Hay-Davies sky, albedo 0.2,
    PVWatts with 14 % losses, 96 % inverter, -0.4 %/K, open rack; no inverter clipping. UTC hours
    are changed to Indian time. Clear day: mean of the 10 % of days with the most energy.
  - Yearly yield 1187 (Kolkata) to 1482 kWh/kWp (Jaipur). Check with the ISHRAE weather file of
    Delhi in the same model: similar shape, 1469 against 1303 kWh/kWp, so the new curves may be
    a little low. Not compared with a measured plant.
- *Warehouse - Building - Equipment*: 0.1 at night and 0.4 to 0.9 in the day, no source. Now the
  weekday schedule of the US DOE reference warehouse in `openstudio-standards` 0.8.2: 1.0 from
  08:00 to 17:00, else 0.25.
- Still without a source: *External - Night - Light*.

- `tests/engine`: 1420 passed, 24 xfailed. `tests/services`: 371 passed, 2 skipped.
  `tests/test_baseline*.py`: 75 passed. `tests/earthing_validation`: 217 passed. Chart fixtures: 0
  problems.
- Not run: frontend checks (no frontend change), the load profile dialog in the running app.

## 2026-12-24 — Reusable blocks and paste repairs (ADR 0085, branch `claude/fervent-volta-3oar1i`)

Base `8ab7bca`. Linux container with other fonts than the baseline machine.

- `tests/engine`: 1221 passed, 24 xfailed. `tests/services`: 377 passed, 2 skipped
  (49 of them the new `test_blocks.py`).
- Every one of the 73 bundled blocks (`BLOCKS=all`) was placed in a new project,
  supplied, loaded and run (load flow, symmetrical and earth fault). All runs
  finished, every way was supplied, and each breaker's breaking capacity is above the
  fault current behind it. One test limit was corrected (a load behind 100 m of the 32 A
  feeder has 0.54 kA; the test had asked for 1 kA).
- Rules check of samples of the blocks with a 7 kA supply: remaining messages are
  listed in ADR 0085 D9.
- `tests/test_baseline.py`: 64 passed, 3 failed: `cov_advanced`,
  `cov_earth_topology`, `cov_earthing`, only in the text *Reduced to N %* (fonts, as in
  the entry before). No value moved. `tests/baseline/` was not changed.
- Frontend: format, boundaries, licences, type check, application unit tests (61), build and
  Storybook build passed. The Storybook browser tests of EngineeringUI did not run:
  the pinned Playwright needs a browser that this container does not have. The
  package is unchanged.
- End-to-end (Chromium of the container): 41 passed, with the new `blocks.spec.ts`; 2 failed
  in `labels.spec.ts`, with the same values on the base commit (fonts).
- **Not checked:** the packaged application, the values of the bundled blocks by the
  owner, and the baseline after the merge.

## 2026-12-24 — Variants of reusable blocks (ADR 0085 D10, same branch)

- The content of all 73 bundled files is equal to the commit before, apart from the
  new entries `family` and `options`; they are now 10 items.
- `tests/services/test_blocks.py`: 51 passed. Protocol, schema, service and security tests: 81 passed.
- Frontend: format, type check, application unit tests (67) and build passed;
  `blocks.spec.ts` end to end passed.
- **Not run again:** engine tests, baseline and the other end-to-end files (engine and
  analysis code did not change).

## 2026-12-24 — Reusable blocks: label spacing, two 3 phase DBs, simpler code (ADR 0085 D8 to D11, same branch)

- Bundled library: 61 files, 10 items. The vertical DBs were removed, the ways of a
  board are 80 pt apart (64 pt before), and the bus coupler is wider. In every block a new
  test checks that no device or wire reaches into another device with its label; it
  fails on the 4 way SPN board of the commit before.
- Every one of the 61 blocks (`BLOCKS=all`) was supplied, loaded and run (load flow,
  symmetrical and earth fault): all passed.
- `tests/engine`: 1221 passed, 24 xfailed. `tests/services` without `test_blocks.py`: 328
  passed, 2 skipped. The other tests of `test_blocks.py` passed.
- Frontend: format, type check, application unit tests (65) and build passed.
  `blocks.spec.ts` end to end passed; the panel was looked at in the light and dark theme.
- **Not run again:** baseline and the other end-to-end files (calculation and drawing
  code did not change). Label widths were measured with the fonts of this container.

## 2026-12-24 — Reusable blocks: R10 ratings (ADR 0085 D9, same branch)

- Bundled library: 90 files, still 10 items. The ratings have every R10 step in their
  ranges, with the exceptions in D9. Of the existing blocks only the three capacitor
  banks changed: the contactor has the next R10 rating (25 kVAr: 40 A, before 35 A).
- `tests/services/test_blocks.py` with all 90 blocks (`BLOCKS=all`): 198 passed, among
  them the load flow and fault runs, the breaking capacity and the label checks.
- **Not run again:** the other suites (only library files, their build script and
  documents changed).

## 2026-12-25 — Reusable blocks on the present `master` (ADR 0085, same branch)

The branch was rebased onto `42911e3` (earthing design, Report tab, generator earth faults). The
ADR of the blocks has the number 0085 now, as 0078 was taken.

- The generator blocks have the new inputs of ADR 0084 (X0 0.05 pu, R0 0). No other block changed.
- `tests/test_baseline*.py`: 75 passed. `tests/baseline/` is that of `master`.
- `tests/engine`: 1415 passed, 24 xfailed. `tests/services` without `test_blocks.py`: 372 passed,
  2 skipped. `test_blocks.py` with all 90 blocks (`BLOCKS=all`): 198 passed.
- Frontend: format, boundaries, licences, type check, unit tests (app 98) and build passed. The
  Storybook browser tests did not run (no matching browser in this container).
- End-to-end: 45 passed, 2 failed (`labels.spec.ts`, as before: fonts of the container).
- **Not run:** the sidecar bundle and the packaged application.

### Rebased again before the merge, onto `9100879` (library data), 2026-12-26

- The block files built from the new library are the same: the corrected motors are below 1 kW.
- `tests/test_baseline*.py`: 75 passed. `tests/engine`: 1415 passed, 24 xfailed. `tests/services`:
  510 passed, 2 skipped (first and last block of each kind). Type check, app unit tests (98) and
  `blocks.spec.ts` passed. The other end-to-end files were not run again.
- After the merge `test_bundled_files_are_those_of_the_script` failed on Windows in CI: the frame of a
  board is 972 pt wide there and 966 pt in the file, as the fonts differ. The test leaves the size of
  the frame out now. It was tried with 7 % narrower and 8 % wider text; the old test fails with the
  latter. The library and the program did not change.

## 2026-12-26 — Equipment library: sources, new equipment, user items (ADR 0088)

- **Results of stored projects**: none moved. `tests/test_baseline*.py`: 75 passed, baseline files unchanged. Inputs for
  harmonic currents and a rule for them were built and removed again before this run (owner: no new fields).
- **Library values**: the power factor of the 156 former motor rows changed, so an IS 12615 motor loaded again draws its
  standard full-load current. The former Dyn transformer rows and a new transformer have 330° in place of 30°; checked
  in pandapower: 30° makes the LV side lag by 30° (Dyn1), 330° makes it lead by 30° (Dyn11).
- Two equal 1 MVA transformers in parallel with 500 kVA: both 25 % loaded with 330° on both, about 2000 % with 30° on one
  and 330° on the other.
- On master `2d7a5b8b`, with the bundled blocks built again: `tests/engine`, schematic and earthing validation 1732 passed,
  24 xfailed; services and MCP 373 passed, 2 skipped; all blocks (`BLOCKS=all`) 198 passed.
- App, on 2026-12-25 before the last rebase: type check, Vitest 85 passed; browser tests 43 passed, 2 failed
  (`labels.spec.ts`, fonts of the container, as before).

Not run: Storybook, the sidecar bundle (`gelectrical/database` is bundled as a folder), Windows, the packaged app.

## 2026-12-26 — Earthing design: display of outlines, maps and results (ADR 0089, branch `earthing-display-and-outline-results`)

- **Results**: no calculated value moved. The touch voltage of an outline without the map
  (`earthing_design.outlines`) equals that of the touch voltage map: same places, values within 1e-9, for earthed,
  isolated and transferred metal and an area, with currents with and without an angle
  (`test_touch_voltage_of_outlines_without_the_map`). On the site of the service tests the job took about half the
  time of the touch voltage map (0.09 s against 0.17 s, including the job round trip).
- **Colours**: highest band above the limit #ce6060 in place of #b91c1c (light theme), the same in the report. Checked
  by eye in both themes in the browser and in a rendered report plan: contour lines, electrodes and the fence stay
  visible on every band.
- `pixi run -e test test`: 2316 passed, 3 failed, 2 skipped, 24 xfailed. The 3 failures (`test_baseline.py`:
  `cov_advanced`, `cov_earth_topology`, `cov_earthing`) are only the "Reduced to N %" line of schematic sheets in
  `report.txt`; they fail the same way on `master` `9c1e3af2` without this change. Baseline files unchanged.
- Earthing library validation: 231 cases, 217 passed, 14 informational.
- App: `npm run check` (format, boundaries, licences, type check, Vitest 307 + 98 passed, build); `npm run
  build-storybook`; `npm run e2e -- earthing-design` 3 passed. Not run: the other browser tests.

Not run: Sphinx (not installed in the pixi environments; `docs/features.md` changed), the sidecar bundle, Windows, the
packaged app.

### Second review, same branch (ADR 0089 D1, D2, D6 to D12), 2026-12-26

- **Results**: no calculated value moved. New `earthing_design.profile`: on the grid points of a line the surface
  potential equals that of the map within 1e-4, the step voltage (exact points 1 m away in 16 directions) agrees with
  the step map within 5 % or 0.5 V (`test_voltages_along_a_line`).
- New layout value `density_steps` (default 8); files without it load with the default.
- `pixi run -e test test`: 2317 passed, 3 failed (the same `test_baseline.py` "Reduced to N %" lines as above, also on
  `master`), 2 skipped, 24 xfailed. Baseline files unchanged.
- App: `npm run check` (Vitest 309 + 98 passed), `npm run build-storybook`, all browser tests 47 passed. Checked by eye
  in the browser: plan with symbols and hatching, 3D view with symbols on the ground and with the current density
  (no ground filling, no electrode lines), results panel sections, read-only earth current fields, voltages along a
  line. Rendered report plan checked.

Not run: Sphinx (not installed), the sidecar bundle, Windows, the packaged app.

### Third review, same branch (ADR 0089 D8, D11, D13, D14), 2026-12-26

- **Results**: no calculated value moved. New: places of electrodes and outlines along a line
  (`geometry.crossings`), lines kept in the layout (`lines`, loaded as empty from older files), a chart for each kept
  line in the report. Tests: `test_voltages_along_a_line` (edges of the mesh along the line), `test_saved_lines`
  (add, change, move, save and open, delete, undo), `test_report_section` (chart and places of a kept line).
- 3D view moved to EngineeringUI `EuiSpaceView` (camera tests moved to `packages/engineering-ui/tests/space.spec.ts`);
  `EuiSeriesChart` has marks, spans, reference series and `symbols`, and registers the ECharts mark area.
- `pixi run -e test test`: 2318 passed, 3 failed (the same `test_baseline.py` "Reduced to N %" lines, also on
  `master`), 2 skipped, 24 xfailed. Baseline files unchanged.
- App: `npm run check` (Vitest 322 + 94 passed), `npm run build-storybook`, all browser tests 47 passed. Checked by eye
  in the browser: 3D axes (name past the last number, ticks on the ground), results panel order, dialog of a kept line
  with marks and shaded spans.

Not run: Sphinx (not installed), the sidecar bundle, Windows, the packaged app.

### Fourth review, same branch (ADR 0089 D15), 2026-12-26

- **Results**: no calculated value moved. The charts along a line name the electrodes and fences on their lines and
  draw dashed ends of the shaded spans; the report charts show the same places and the limits (`GraphImage.add_places`,
  `test_places_along_x_with_labels_that_fit`). The line of the report and of the dialog carry the reason for a missing
  limit (IS 3043 has no step voltage limit). `EuiDialog` has a `modeless` option (dialog test), used by the voltages
  along a line and the graph dialog.
- `pixi run -e test test`: 2319 passed, 3 failed (the same `test_baseline.py` "Reduced to N %" lines, also on
  `master`), 2 skipped, 24 xfailed. Baseline files unchanged.
- App: `npm run check` (Vitest 324 + 94 passed), `npm run build-storybook`, all browser tests 47 passed (the
  earthing test three times in a row, with a new line drawn while the dialog is open). Checked by eye: dialog moved
  away from the plan, labels of the marks, rendered report charts.
- Corrections after review: a resized dialog keeps its size when moved (dialog test and browser test), and the report
  charts along a line have their legend under the chart (`test_legend_below_the_plot`; rendered and checked by eye).
  Then: `npm run check` (Vitest 325 + 94 passed), `npm run build-storybook`, the earthing browser tests 12 of 12 (4
  repeats), engine and service tests 2031 passed, `test_baseline.py` 64 passed and the same 3 failures as `master`.

Not run: Sphinx (not installed), the sidecar bundle, Windows, the packaged app.

## 2026-12-24 — Selectivity tables of the makers (ADR 0079, backlog C52)

On `claude/great-keller-gnxuj0`. Is of Legrand DPX3 160 and 250 over DX3 6000 A / 10 kA is taken
from the maker's table, for devices applied from the library from now on.

- Tables: extracted from the text of F01591EN/02 pages 41 and 43 and compared with the images of the
  pages. The 54 rows of these tables, and of the tables of older devices beside them, are equal in
  F01298EN/03. One cell is taken from the newer guide EXB15015.
- Values that move: 335 of the 374 pairs with a cell, at 10 kA (242 partial to total, 93 partial with a
  higher Is); 39 stay not selective. Without the table no pair gets an Is above its cell.
- `tests/engine`: 1280 passed, 24 xfailed. `tests/services`: 328 passed, 2 skipped.
  `tests/test_baseline*.py`: 75 passed, no baseline file changed. After these runs only the order of
  two imports changed; the selectivity, coordination and earth fault tests ran again.

Not run: the frontend checks and e2e (no frontend change), the sidecar bundle (the new files are in
`gelectrical/database`, which its specification includes), `cargo check`.

**Rebased onto `master`** (`d18ab4b`, 2026-12-26). Changed with it: a curve file of the user library (ADR 0088)
does not name a device, as it may have the name of a bundled file (new test). The bundled blocks are unchanged.
`tests/engine`: 1556 passed, 24 xfailed. `tests/services`: 515 passed, 2 skipped. `tests/test_baseline*.py`: 75 passed,
no baseline file changed. Not run: as above.

## 2026-12-26 — Read-out of the charts, structure of the selectivity check

On `claude/great-keller-gnxuj0`, after review by the owner.

- Read-out of the charts (`ChartReadout.vue`, all charts of EngineeringUI): long text wraps in its box, and
  the name of a line stays. New stories *Long Readout*, light and dark, with a check that nothing is
  outside the box. Also checked by eye in both themes and in the narrow story.
- Structure of the selectivity check (ADR 0079, *Structure of the check*). Compared before and after: the results,
  strips and earth fault strips of library pairs (with and without a transformer between, all methods), and the
  results and coordination studies of the test and sample projects that the script could analyse; five could not be
  analysed by it, before or after. No verdict, method, note or Is changed. Ends of strips moved by 2.4e-10 of
  their value at most.
- `tests/engine`: 1556 passed, 24 xfailed. `tests/services`: 515 passed, 2 skipped. `tests/test_baseline*.py`:
  75 passed, no baseline file changed.
- The steps of `npm run check` and `npm run build-storybook` passed. The browser tests used the installed Chromium,
  as the version that Playwright expects was not there.
- `npm run e2e`: 44 passed, 3 failed. Both tests of `labels.spec.ts` fail in the same way without these changes. The
  test of `earthing-design.spec.ts` that draws a layout fails now and then after an undo: 6 of 6 repeats passed
  with these changes, 5 of 6 without them.

Not run: the sidecar bundle, `cargo check`, Sphinx.

## 2026-12-26 — Library names and order, ECSBC 2024 load profiles (ADR 0090)

- **Results**: no calculated value moved. Compared by script with the files before the change: every row of the 12
  equipment files has the same values, only item name, category, order and source text changed. Load profiles: the 53
  rows of ECBC 2017 are replaced by 152 of ECSBC 2024 (the 53 are equal in value), 13 NREL and 6 solar rows are new.
- ECSBC rows were transcribed from the digital text of Tables 12.12 to 12.35. New NREL rows are equal to the published
  DOE schedules (openstudio-standards 0.8.7, January weekday). The solar program gives the stored India rows within 0.01.
- `tests/engine`: 1537 passed, 24 xfailed and 6 failures (5 old item names in tests, 1 outdated chart fixture),
  corrected and run again: all passed. `tests/services`: 514 passed, 2 skipped. `tests/test_*.py`: 75 passed, baseline
  files unchanged. `pixi run build-blocks`: bundled blocks unchanged.
- App: `npm run check` (Vitest 325 + 94 passed), `npm run build-storybook`, browser tests 45 passed, 2 failed
  (`labels.spec.ts`, label widths; the same two fail without this change: fonts of this container). *Load from
  database* checked by eye in both themes: captions wrap between words.

Not run: Sphinx, the sidecar bundle, Windows, the packaged app.

### Supermarket and warehouse lighting, same branch

The rows *Supermarket - Building - Light* and *Warehouse - Building - Light* take the published DOE weekday values
(owner). Before and after values are in ADR 0090. Saved projects hold their own copy of a profile and do not change.

### Basis of load profiles and the US building stock, same branch (ADR 0090 D5, D6)

- **Results**: no calculated value moved. The 268 existing profiles keep their values and sources (compared by
  script); 75 names got *(running hours)* or *(of peak)*. 11 profiles are new.
- `tools/library/stock_profiles.py` read 32 state files of the 2025 releases. Checks on the data: the home model has
  no summer time in Arizona and the commercial model has (cooking and lighting hours in winter and summer compared), so
  only the commercial hours are shifted there. Load factors of the four states differ by up to 0.13 (EV charging);
  hot-dry and hot-humid cooling of homes differ by at most 0.05 in one hour, so they are one row.
- Power of a load = rated power x DF x profile in a time series: `test_load_profile_basis.py`.
- `tests/engine`: 1545 passed, 24 xfailed. `tests/services`: 514 passed, 2 skipped. `tests/test_*.py`: 75 passed,
  baseline files unchanged. `npm run check`: all parts pass. Browser tests of properties, reports and workflows pass.
  Library dialog checked by eye in both themes.

Not run: the other browser tests, Storybook, Sphinx, the sidecar bundle, Windows, the packaged app.

**Rebased onto `master`** (`a213252`, 2026-12-26). The selectivity tables of the makers find a device by its curve file, so
the new names do not touch them; one new test of `master` used an old fuse name. `tests/engine`: 1584 passed, 24 xfailed,
with this test corrected and run again. `tests/services`: 515 passed, 2 skipped. `tests/test_*.py`: 75 passed, baseline
files unchanged. `npm run check`: all parts pass. Bundled blocks unchanged. Browser tests not run again.

## 2026-12-26: ADR 0087, layers of the analysis (branch `claude/adr-0087-analysis-layers`)

Refactoring only: no result may move. How each step was checked:

- **Reference.** Before the first change, all 21 projects of `sample_files` and `tests/projects` were
  run with the old code (`cf96e0e`) in six modes: power flow, power flow with diversity and time
  series, each balanced and unbalanced. Kept for each: every table of the three pandapower networks
  before and after the runs, all node and element result fields with their order, the messages, the
  earthing and IT values, and the two network graph pages. Two runs of the old code are identical.
- **Comparison.** After every step the same is made again and compared **exactly**: 6504 tables and
  all values, bit for bit, with no tolerance. The files are not in the repository.
- **Tests.** The whole suite (`tests/`: engine, services, regression baseline, earthing validation),
  each test file in a process of its own, four at a time.

### Before the first change

2388 passed, 24 expected failures, 2 skipped. `tests/engine/test_registry.py` fails when it is run
alone (circular import of `elementmodel`), and passes with other tests before it.

### Step 1: results as plain data

Whole suite: 2391 passed, 24 expected failures, 2 skipped. Baseline files unchanged. Comparison with the
old code: no difference.

### Step 2: earthing, IT faults and analysis context read results

Whole suite: 2391 passed, 24 expected failures, 2 skipped. Baseline files unchanged. Comparison with the
old code: no difference.

### Step 3: engine, studies and zone solver

`model/pandapower.py` and `model/generatorfaults.py` are replaced by `model/powerengine/` and
`model/studies/`, and `model/returnpath/` is now `model/zonesolver/`.

Twenty-four `status.json` files of the regression baseline expect a run to fail, and record the functions
that the error passed through. Three of these functions have moved. The baseline files are not changed:
`tools/baseline/compare.py` has a table that names the new place of each old line, and compares it
exactly.

Whole suite: 2391 passed, 24 expected failures, 2 skipped. Comparison with the old code: no difference,
after the load flow and fault studies and again after the time series.

### Step 4: equipment data in place of `get_power_model`

A script outside the repository compared the pandapower networks of all 21 test and sample projects,
table by table, with those of the old code: load flow, line fault and earth fault network, balanced
and unbalanced, with the result tables and the result fields. 6504 tables, no difference. The
comparison is exact, with no tolerance.

No project has the older *Asynchronous Motor*. So what each element gives to pandapower was also compared
for 150 random sets of inputs of every element type and the three networks: no difference.

Whole suite: 2391 passed, 24 expected failures, 2 skipped. Baseline files unchanged.

### Step 5: import rules

Five rules in `tests/engine/test_layers.py`. Six forbidden imports were added one at a time, and each made one
rule fail.

Whole suite: 2396 passed (five new), 24 expected failures, 2 skipped. Baseline files unchanged. Comparison
of the networks and results with the old code: no difference. `pixi run headless` on the sample project works.

Run time of all 21 projects together, build to results, old and new code measured side by side:

| Run | Old | New |
| --- | --- | --- |
| Load flow, balanced | 23.2 s | 16.9 s |
| Load flow, unbalanced | 22.9 s | 17.6 s |
| Time series, balanced | 36.1 s | 33.3 s |
| Time series, unbalanced | 40.0 s | 35.1 s |

Not run: frontend checks (no change there), the packaged application and its sidecar build.

## 2026-12-27: ADR 0086 stage 1, circuits with one or two phases (branch `claude/adr-0086-stage-1-circuit-phases`)

### Results of existing projects

The 21 projects of the regression baseline were captured with the old and the new code and compared file by
file: 704 files are byte for byte the same, among them all results, node results, pandapower tables, curves
and drawings. The files that differ, and why, are in
[regression baseline §6.1](regression-baseline.md#61-pending-baseline-update-current). The owner approved
the update on 2026-12-27, and it is applied: 112 files. The only numbers that differ in them are counts of
fields (`added` in `d8.json`, `differences_vs_initial` in `undo.json`).

### Hand calculations

`tests/engine/test_circuit_phases.py`, 415 V stiff supply, line with R + jX = 2 + j0.2 Ohm for a phase and
3 + j0.3 Ohm for the neutral, load of 2 kVA with power factor 0.9. The hand value solves S = U·I* over the
loop of the two conductors.

| Case | Checked against the hand value |
| --- | --- |
| Load on A, B or C to neutral | Loading, I, IN = I, losses of both conductors, voltage drop against 415/√3 V |
| Load between A-B, B-C or C-A | Loading, I, losses, voltage and its angle, voltage drop against 415 V; no neutral current |
| Static generator between B and C | I and voltage rise |
| Diversity 0.5 on a load between A and B | I and voltage drop of the feeder at half the load |

The tolerances are the decimals that the results are shown with. The same file covers the topology (inherit,
changeover in both positions, open devices, parallel ways, transformer), the choice of the load flow and its
messages, the results that are left out, the rules, hidden Ik3 and Ik2, and old files.

New test project `tests/circuit_phases/circuit_phases.gepro` (`tools/baseline/build_circuit_phases_project.py`):
circuits on A, B, C and A-B, a changeover between A and C, and a board on C. It is outside `tests/projects/`, as
it has no approved baseline yet.

### Found on the way

- pandapower 3.5.6 stops with an error in the unbalanced load flow if nothing but closed switches lies between
  the loads and the grid. Before, this was met only with the project setting *unbalanced*. Now such a network is solved
  with an unloaded line added for the run, which changes no result.
- A command sent directly after undo was refused, as the app did not know the new revision yet (this is the
  e2e test of the earthing design that failed now and then). Corrected in the app. A unit test fails without the
  correction and passes with it.

### Checks

| Check | Result |
| --- | --- |
| Engine and service tests, each file in a process of its own | All pass but 12, which compare with the baseline: the new field and the rules V-05 and V-08 |
| `tests/test_baseline.py` | 19 projects differ as listed, one of them also in wording |
| `npm run check`, `npm run build-storybook` | Pass |
| `npm run e2e` | 45 of 47 pass. The two tests of `labels.spec.ts` fail with the same values on master: browser and fonts of the machine used |
| All 90 bundled blocks (`BLOCKS=all`), placed, supplied, loaded and analysed | Pass |
| `pixi run headless` on the new test project | Completes |

The e2e tests ran with an older Chromium than the one pinned.

Not run: the packaged application, its sidecar build and `sidecar-smoke`.

## 2026-12-27: ADR 0086 stage 2, zone solver with all conductors (branch `claude/adr-0086-stage-2-zone-solver`)

The solver in `model/zonesolver/` has the conductors L1, L2, L3, N and PE and replaces the return path solver
([ADR 0086](../decisions/0086-multiphase-zone-solver.md), *As built: stage 2*). **No result moves**, and `tests/baseline/` is
unchanged.

### Results before and after

All 21 sample and test projects, saved at full precision before the first change: element and node results,
corrections, touch voltages, earth potentials, IT faults and rule messages.

| | Value |
| --- | --- |
| Numbers compared | 17751 |
| Identical to the last digit | 17170 |
| Largest difference | 1.2e-12 (relative 2e-15) |
| Differences above 1e-9 | 0 |
| Return path questions, all projects together | 28 to 31 ms before, 41 to 44 ms after. An analysis of one project takes about 1 s |
| Zone of 400 nodes | 94 ms before, 96 ms after |

### Checks of the solver

| Check | Result |
| --- | --- |
| Hand calculations (`test_zone_solver.py`): L-PE and L-N loops, second N-PE bond, neutral voltage, broken neutral, phase to phase load, PEN, two sources in parallel | 21 pass |
| Conductors of each line type, poles of the devices, changeover with three and four poles (`test_zone_conductors.py`) | 37 pass |
| The same zones against OpenDSS (`test_zone_solver_opendss.py`) | 33 pass. Load flow within 1.6e-6 V and 2.7e-5 A, fault currents within 3.1e-6 of the value |

### Checks

| Check | Result |
| --- | --- |
| Engine tests | 1735 pass, 24 expected failures (before: 1643 and 24) |
| Service tests | 515 pass, 2 skipped (as before) |
| Baseline and other tests | 292 pass (as before) |
| Quality workflow on GitHub, run 52067690841: Linux, Windows, frontend, e2e | All four jobs pass. Windows: 1734 engine tests pass, 1 skipped, 24 expected failures; 515 service tests pass, 2 skipped |

`dss-python` installs and runs on Linux and Windows. On Windows, pytest prints "Windows fatal exception: code 0xe0465043"
several times when the package is loaded. The code is an exception of Free Pascal, the language of OpenDSS, which the
library handles itself. The tests go on and pass.

Not run: the sidecar build and `sidecar-smoke`.

## 2026-12-27: ADR 0086 stage 3, neutral, source impedances and L-N fault (branch `claude/adr-0086-stage-3-faults`)

Results move ([ADR 0086](../decisions/0086-multiphase-zone-solver.md), *As built: stage 3*, with all values before and after).
The owner approved them on 2026-12-27. The baseline is updated after the checks below (regression-baseline.md section 6.1).

### Results before and after

All 21 sample and test projects at full precision (`tools/baseline/full_precision.py`), balanced and unbalanced, after each commit.

| Commit | Existing results that move |
| --- | --- |
| Neutral in the L-PE fault | None |
| Own impedances of each source | None |
| IT second fault without earth (C115) | `cov_earth_faults`: one second fault current removed, E-18 *Not checked* for W6 and X6 |
| Busbar field, L-N as a new result | None |
| L-N in the rules | Ik max of 4 devices, Ik min of 7 devices, and the text *Disconnection time from* of these circuits |
| Lines without the distance D between two sources | None |

No rule changes from passed to failed or from failed to passed. Everything else is within 1e-9 relative or 1e-11 Ohm.

### Checks

| Check | Result |
| --- | --- |
| Engine tests, with L-N and L-PE by hand, `tests/neutral_faults` and OpenDSS | All pass, 24 expected failures |
| Baseline tests (`tests/test_baseline.py`) | 20 projects differ, for the new field, the new results and the moved values above. Accepted afterwards |
| Service tests | 496 pass, 2 skipped. 20 compare with the same baseline and differ for the same reasons: 16 `test_analysis_baseline.py`, 3 `test_analysis_reports.py`, 1 `test_mcp.py` |
| Frontend: `npm run check`, `npm run build-storybook` | Pass (327 and 95 tests) |
| End to end (`npm run e2e`) | 46 pass. Two of `labels.spec.ts` fail because of the fonts of the container, as before |

Not run: the sidecar build and `sidecar-smoke`, and the checks on Windows.

## 2026-12-27: faults with the curve that detects them, C116 and C117 (branch `claude/protection-gaps-c116-c118`)

[ADR 0091](../decisions/0091-each-fault-with-the-curve-that-detects-it.md), parts 1 and 2. Accepted by the owner on 2026-12-27.

### Results before and after

All 21 sample and test projects, `tests/circuit_phases` and `tests/neutral_faults` at full precision
(`tools/baseline/full_precision.py`), balanced and unbalanced, after each commit: no value and no verdict moves (1e-9 relative).
The cases where a verdict changes are worked out by hand in the ADR and were run on the code before and after.

### Checks

| Check | Result |
| --- | --- |
| Engine tests | 1863 pass, 24 expected failures |
| Service tests and `test_baseline_wording.py` | 524 pass, 2 skipped |
| Baseline tests (`tests/test_baseline.py`) | 67 pass. No file of the baseline changes |
| HV line currents and L-N fault behind a Dyn transformer in TN, TT and IT | Agree with symmetrical components, IEC 60909-0 by hand and OpenDSS (values in the ADR) |
| `npm run check`, `npm run build-storybook` | Pass (327 and 95 tests), with the Chromium of the container |
| End to end (`npm run e2e`) | 46 pass. Two of `labels.spec.ts` fail because of the fonts of the container, as before |

Not run: the sidecar build and `sidecar-smoke`, checks on Windows, the Sphinx build.

## 2026-12-27: faults between live conductors, and small faults, C118 and C119 (branch `claude/protection-gaps-c116-c118`)

[ADR 0091](../decisions/0091-each-fault-with-the-curve-that-detects-it.md), parts 3 and 4. The owner
approved the values on 2026-12-27, and the baseline was updated after the checks below. The first run on Windows then
showed that rounding decided the text of *Disconnection time from* where L-N and L-G are equal. The two are now compared with
a tolerance of 1e-9, and 24 stored texts went back to *Ik min*. No value or verdict moved.

### Results before and after

The 23 projects of the section above, at full precision, balanced and unbalanced:

| Commit | What moves |
| --- | --- |
| C118 | Ik min of 3 devices (-17.8 % to -41.8 %), one disconnection time (0.01 s to 0.001 s), 30 texts *Disconnection time from*. New rule L-09: 66 lines pass, 2 fail, 2 are not checked. No verdict of an existing rule |
| C119 | Nothing |

### Checks

| Check | Result |
| --- | --- |
| Engine tests | 1877 pass, 24 expected failures |
| Service tests and `test_baseline_wording.py` | 510 pass, 2 skipped. 14 compare with the baseline and differ: 11 `test_analysis_baseline.py`, 3 `test_analysis_reports.py` |
| Baseline tests (`tests/test_baseline.py`) | 52 pass, 15 projects differ. Read: only the moved values and texts above, the new rule L-09, and in four projects only its number in the list of standards of the report |
| `npm run check`, `npm run build-storybook` | Pass (327 and 95 tests), with the Chromium of the container |
| End to end (`npm run e2e`) | 46 pass. Two of `labels.spec.ts` fail because of the fonts of the container, as before |

Not run: the sidecar build and `sidecar-smoke`, checks on Windows, the Sphinx build. The clauses 434.5.2, 435.1 and 431.2 of
IEC 60364-4-43 were not compared with the text of the standard.

**Correction after review.** L-09 ended in a program error for a line without a short-time current rating. It is now *Not checked* and names
the rating. All 23 projects at full precision: no value and no verdict moves. Engine tests 1883 pass, 24 expected failures. Service
and baseline tests: the same results as above. Frontend checks were not run again, as nothing there changed.

## 2026-12-27: line checks, C120, C121 and C122 (branch `claude/line-checks-c120-c122`)

[ADR 0092](../decisions/0092-line-checks-rccb-neutral-and-missing-rating.md). The owner approved the
verdicts on 2026-12-27. After the checks below the new caption of L-09 was taken in with `baseline-accept-wording`. No value or
verdict in the baseline moves.

### Results before and after

The same 23 projects, at full precision, balanced and unbalanced, against `fafa711`:

| Commit | What moves |
| --- | --- |
| C120 | L-04 of `neutral_faults` W5: failed to not checked |
| C121 | L-09 of `neutral_faults` W4: passed to not checked. The caption of L-09 |
| C122 | Nothing |

### Checks

| Check | Result |
| --- | --- |
| Engine tests | 1910 pass, 24 expected failures |
| Service tests and `test_baseline_wording.py` | 510 pass, 2 skipped, 14 fail: the same tests as in the section above, which compare with the baseline |
| Baseline tests (`tests/test_baseline.py`) | 52 pass, 15 projects differ: the same as in the section above |
| `npm run check`, `npm run build-storybook` | Pass (327 and 95 tests), with the Chromium of the container |
| End to end (`npm run e2e`) | 46 pass. Two of `labels.spec.ts` fail because of the fonts of the container, as before. Run before the check of L-05 was written in a simpler form |

Not run: the sidecar build and `sidecar-smoke`, checks on Windows, the Sphinx build. Clause 431.2 of IEC 60364-4-43 was not compared with
the text of the standard.

**After taking in `master` (`71a52591`, baseline of C116 to C119).** Engine tests 1911 pass, 24 expected failures. Service tests and
`test_baseline_wording.py`: 512 pass, 2 skipped, 12 fail. Baseline tests: 49 pass, 18 fail. All 30 failures come from the new caption
of L-09: with the old caption, in a copy, the baseline tests and both service files that compare with the baseline all pass. The two verdicts that
move are in `neutral_faults`, which has no baseline. At full precision only the texts of the rounding fix of `master` move.
Frontend checks were not run again, as `master` changed nothing there.

## 2026-12-27: N and PE in the unbalanced load flow, ADR 0086 stage 4 (branch `claude/adr-0086-stage-4-load-flow`)

[ADR 0086](../decisions/0086-multiphase-zone-solver.md), *As built: stage 4*, has the answers to the open questions, every moved value and
the reasons. The owner approved the values on 2026-12-27, and the
baseline was updated after the checks below. The project became a regression project, `tests/projects/cov_neutral_currents.gepro`.

### Results before and after

All 21 sample and test projects, `tests/circuit_phases` and `tests/neutral_faults`, against `8fa7738c`: at full precision with all
rules (balanced and unbalanced), and the raw values of the load flow, the load flow with diversity and the time series (balanced and unbalanced).

| Part | What moves |
| --- | --- |
| Balanced runs | Nothing |
| Unbalanced, motors and three phase loads without a neutral in delta | `sample`: loading up to 0.017 % (of the rating), voltage drop up to 0.0035 %. `cov_static_generation`: loading 0.0033 %, voltage drop 0.0001 % |
| `cov_radial_lv`, unbalanced | Has results now, had no convergence. 19 verdicts from not checked to passed, 3 of L-07 from not applying to passed |
| IN | Not shown any more for lines without a neutral, above 1 kV or without supply (0 or not a number before) |
| New results | I PE, U N-PE, U PE |

### Checks of the values

| Check | Result |
| --- | --- |
| All LV zones solved in turns, against pandapower alone, where its model holds | Voltage within 2e-7 pu, loading within 1.4e-4 % |
| `tests/projects/cov_neutral_currents`, three networks with a second bond, two transformers and a transformer between two solved zones, against OpenDSS | Phase voltages within 0.02 V, U N-PE and U PE within 5 mV |
| `tests/projects/cov_neutral_currents` without its second bond at B2, zone of B2 solved by pandapower and in turns | Same voltages within 1e-6 pu, also at the motor M5, which no neutral reaches, and the same voltage drop for V-01 (1.38 %, passed) |
| N and PE current behind a second bond, voltage drop of the neutral, by hand | Within 3 % (the hand calculation leaves out the coupling and the earth) |
| Largest power of a feeder in closed form | Exact voltage up to 99.9 % of it, no solution at 100.1 % |
| 24 hours with random loads, against single runs | Within 0.4 mV and 0.4 mA |

### Checks

| Check | Result |
| --- | --- |
| Engine tests | 1932 pass, 24 expected failures, 1 fails: `test_chart_fixtures_up_to_date`. Two points of `result-series.json` move by the last digit (motor of `sample`) |
| Service tests | 515 pass, 2 skipped, 1 fails: the report text of `sample` in `test_analysis_reports.py`, which compares with the baseline |
| Baseline tests (`tests/test_baseline.py`) | 48 pass, 19 projects differ. The kinds of difference were read: the new results, IN, the values of the motors in `sample`, `cov_static_generation` and `cov_radial_lv`, their connection in the stored tables, and the length of the stored error text of runs that failed before too |
| After the update of the baseline and the chart fixture | All pass: engine 1936 (24 expected failures), baseline 70, services 518 (2 skipped), others 225 |
| `npm run check`, `npm run build-storybook` | Pass (327 and 95 tests), with the Chromium of the container |
| End to end (`npm run e2e`) | 46 pass. Two of `labels.spec.ts` fail because of the fonts of the container, as before |
| Sidecar build and `sidecar-smoke` (Linux) | Pass |
| Sphinx build | Builds, with one error in a table of `features.md` that was there before (backlog C127) |

`test_change_during_the_calculation` no longer depends on timing: the calculation is held until the edit is made.

Not run: checks on Windows, `cargo check` (nothing changed there), the app in a browser by hand.

## 2026-12-27: power of every element in the unbalanced load flow, and L-09 up to 1.45 Iz, C124, C123 and L-09 (branch `claude/c124-async-motor-and-l09`)

Linux, pandapower 3.5.6. Compared with `master` at `11c7b8f`.

### Results before and after

`tools/baseline/full_precision.py`: 24 projects, balanced and unbalanced apart, load flow, load flow with diversity and time series.

| Part | Balanced | Unbalanced |
| --- | --- | --- |
| C124, asynchronous motor and the check of the power | Nothing moves | Nothing moves. No project has this motor, and the app cannot load a file with it |
| C123, power of the grid | Nothing moves | The power of the grid in `cov_static_generation`, `edge__many_sheets` and `edge__missing_loadprofile`. Values in [ADR 0086](../decisions/0086-multiphase-zone-solver.md), *As built: power of the grid* |
| L-09 | Nothing moves | Nothing moves |

No verdict of a rule moves. `cov_advanced`, `cov_impedance`, `cov_trafo3w` and `cov_xward` have no unbalanced result, before and after.

### Checks

| Check | Result |
| --- | --- |
| Engine tests | 2014 pass, 24 expected failures |
| Service tests | 518 pass, 2 skipped |
| Schematic, earthing validation, circuit phases, neutral faults | 217 pass |
| Baseline tests | 71 pass, **7 projects differ**. Three have the powers of the grid above. In `cov_advanced`, `cov_impedance`, `cov_trafo3w` and `cov_xward` only the stored error text of the failed unbalanced run differs, by one line that names a new function. The baseline is not updated: the owner approves the values first |
| Asynchronous motor against OpenDSS | Agrees (`tests/engine/test_power_balance.py`) |
| Time for one unbalanced run of `sample` | 54 ms, before 45 ms (each hour of a time series) |
| Sphinx build | Builds, with the error of backlog C127 |

Not run: `npm` checks and end to end tests (no text or fixture there changes), sidecar build, `cargo check`, checks on Windows, the app by hand.

## 2026-12-28: tripping at the smallest short circuit, conventional times of lines and breakers (branch `claude/c124-async-motor-and-l09`)

Linux, pandapower 3.5.6. Compared with `7d5ba7e`, the state of the entry above. [ADR 0091](../decisions/0091-each-fault-with-the-curve-that-detects-it.md), parts 5 and 6.

### Results before and after

`tools/baseline/full_precision.py`: 24 projects, balanced and unbalanced apart, load flow, load flow with diversity and time series. One comparison for each step.

| Step | Balanced | Unbalanced |
| --- | --- | --- |
| Damage curve of lines: conventional time at 1.45 Iz | Nothing moves | Nothing moves |
| L-09: the smallest fault has to trip the device surely | Nothing moves | Nothing moves |
| Trip curves of generic breakers: conventional time at I2 | Nothing moves | Nothing moves |

The curves themselves move: the upper curve of all 102 generic breakers, and the damage curve of lines above 63 A.

### Checks

| Check | Result |
| --- | --- |
| Engine tests | 2153 pass, 24 expected failures, 1 fails: `test_chart_fixtures_up_to_date`, as four coordination fixtures hold the curves from before |
| Service tests | 517 pass, 2 skipped, 1 fails: the report text of `sample`, which has the note on Ward equivalents |
| Schematic, earthing validation, circuit phases, neutral faults, baseline wording | 225 pass |
| Baseline tests | 46 pass, 24 fail in 21 projects. The kinds of difference were read: curves of breakers and lines (`curves.json`, `model.json`), the number of stored curve values that change on loading or by an edit (`d8.json`, `undo.json`), the note on Ward equivalents (`report.txt`, 3 projects), and the powers of the grid and error texts of the entry above. The baseline is not updated: the owner approves first |
| Curves of 48 generic devices at 4000 currents each | No upper curve is slower than before, lower curves are the same. Two motor breakers could not be read (backlog C131) |
| Sphinx build | Builds, with the error of backlog C127 |

Not run: `npm` checks and end to end tests (no text or fixture there changes), sidecar build, `cargo check`, checks on Windows, the app by hand.

## 2026-12-28: damage curve of lines as before (branch `claude/c124-async-motor-and-l09`)

The new start of the damage curve of lines in the entry above is withdrawn ([ADR 0091](../decisions/0091-each-fault-with-the-curve-that-detects-it.md) part 6, backlog C132).
The whole branch was compared with `master` at `11c7b8f` again, in the same way and on the same machine.

| | Balanced | Unbalanced |
| --- | --- | --- |
| Values | Nothing moves | The power of the grid in `cov_static_generation`, `edge__many_sheets` and `edge__missing_loadprofile` (C123) |
| Verdicts of rules | Nothing moves | Nothing moves |

The damage curves of all 158 elements that have one in these projects are the same as on `master`, to the last digit. The upper curves of the generic breakers move, as above.

| Check | Result |
| --- | --- |
| Engine tests | 2128 pass, 24 expected failures, 1 fails: `test_chart_fixtures_up_to_date` (trip curves) |
| Service tests | 517 pass, 2 skipped, 1 fails: the report text of `sample` (note on Ward equivalents) |
| Schematic, earthing validation, circuit phases, neutral faults, baseline wording | 225 pass |
| Baseline tests | 50 pass, 20 fail in 18 projects: trip curves, number of stored curve values, note on Ward equivalents, power of the grid (C123) and longer error texts (C124). No damage curve differs. The baseline is not updated |

Not run: `npm` checks and end to end tests, sidecar build, `cargo check`, Sphinx build, checks on Windows, the app by hand.

### Baseline update and cable curve study, 2026-12-28

The owner approved the values, the trip curves and the decision of [ADR 0093](../decisions/0093-cable-damage-curve-beyond-5-s.md). After the update of
`tests/baseline/` and of four chart fixtures:

| Check | Result |
| --- | --- |
| Engine / baseline / services / others | 2129 pass, 24 expected failures / 70 pass / 518 pass, 2 skipped / 225 pass |
| 24 projects at full precision against `master` | Only the power of the grid in three projects, unbalanced. All 2120 verdicts are the same |
| `tools/cable_damage_study.py check` | Pass |

## 2026-12-28: ADR 0086 stage 5, single-phase transformer (branch `claude/adr-0086-stage-5-single-phase-transformer`)

[ADR 0086](../decisions/0086-multiphase-zone-solver.md), *As built: stage 5*. **No result moves**, and `tests/baseline/` is not changed. Compared with
`master` at `1df5f66` on Linux, at full precision: `sample_files`, `tests/projects`, `tests/circuit_phases` and `tests/neutral_faults`, balanced
and unbalanced, as power flow, power flow with diversity and time series, with the values and verdicts of the rules. The three pairs of files are the same, byte for byte.

| Check | Result |
| --- | --- |
| Engine tests | 2178 pass, 16 skipped, 24 expected failures |
| Service tests | 519 pass, 2 skipped |
| Baseline tests | 70 pass, baseline not updated |
| Schematic, earthing validation, circuit phases, neutral faults, baseline wording | 225 pass |
| `test_two_wire_circuits.py` | 44 cases by hand; load flow and faults between the poles also in OpenDSS, for primaries on A, C, B-C and C-A |
| `test_two_wire_project.py` | 12 cases by hand: faults, first and second fault in IT, rules, network graphs |
| `npm run check`, `npm run build-storybook` | Pass |
| End to end tests | 48 pass, 2 fail: `labels.spec.ts` for `sample.gepro` and `cov_earthing.gepro` (labels up to 0.8 px too wide). They fail in the same way on `master` on this machine |
| Sidecar build and smoke test | Pass. The new library file and icon are in it |
| The element in the app, both themes | Properties, library dialog, results and coordination view looked at |

The browser of the npm and end to end tests was Chromium build 1243, not the 1254 of the pinned Playwright. Two errors were found by these checks and corrected: the study of
the coordination view lost T-02 and T-03 of ordinary transformers, as the new variants have the same number, and rules behind a transformer with impossible
data gave a program error in place of *Not checked*.

Not run: `cargo check` (the GTK libraries are missing on this machine; no Rust file changes), Sphinx build, checks on Windows.
First and second fault in IT were not compared with OpenDSS.

### Review and new regression project, 2026-12-28

The owner accepted the choices of stage 5 and the test project, now `tests/projects/cov_two_wire.gepro` with its files in `tests/baseline/`. No other baseline file changes.
Checked again in the review: 24 projects at full precision against `master`, balanced and unbalanced, no value and no verdict moves. By separate hand calculation:
between the poles of TM 0.992 kA (0.993) and of TC 1.33 kA (1.324), first fault 0.72 mA (0.72).

### Correction of the coordination view (2026-12-28)

Found in review: behind a single-phase transformer the strips of the checks did not lie on the curves (ADR 0086, *As built: stage 5*).

- **Same place on the axis:** tested for TM (230/230 V, phase to neutral) and TC (400/230 V, between phases), at 0.415 kV and 0.23 kV, in the engine, in
  the answers of the backend, in the figure of the report and in `combined.spec.ts`. The four charts were also looked at in the app. This showed a second error, a base voltage taken
  from the transformer itself, which was corrected and is in the tests.
- **Existing projects:** checks, graphs at every base voltage and report figures are the same as before the correction for all projects that have a complete
  analysis. Baseline and chart fixtures are not changed.
- **Runs:** engine 2186 pass (17 skipped, 24 expected failures), services 525 pass (2 skipped), baseline 73 pass, other Python tests 225 pass, `npm run check` and
  `npm run build-storybook` pass, end to end 48 pass and the 2 of `labels.spec.ts` fail as before. The sidecar was not built again.

## 2026-12-28: L-04 checks overload and short circuit apart (branch `claude/l04-overload-and-short-circuit`)

Linux, pandapower 3.5.6. Compared with `master` at `1df5f665`. [ADR 0093](../decisions/0093-cable-damage-curve-beyond-5-s.md), *Built*. The owner approved the choices and the two verdicts on the same day.

### Results before and after

`tools/baseline/full_precision.py`: 24 projects, balanced and unbalanced. No value moves. Verdicts that move, the same in both modes:

| Line | Before | After | Why |
| --- | --- | --- | --- |
| `cov_radial_lv` W3 | Failed | Not checked | Failed only at 316 A, and the smallest fault is 6.61 kA. The let-through energy at the largest fault is not known |
| `cov_multisheet` W13 | Passed | Not checked | The smallest fault is not known, as there are no short circuit results at the load end |

The reasons of L-04 are new for the other failed and unchecked lines.

### Checks

| Check | Result |
| --- | --- |
| Engine tests | 2148 pass, 16 skipped, 24 expected failures |
| Service tests, schematic, earthing validation, circuit phases, neutral faults, baseline wording | 724 pass, 2 skipped, 19 fail: 15 projects against the baseline, three report texts, and the assistant test that compares with the baseline. The baseline and report tests and the assistant test pass on `master` on the same machine |
| Baseline tests | 46 pass, 24 fail in 15 projects. Only `rules.json` and `report.txt` differ. The baseline is not updated: the owner approves first |
| Chart fixtures | Up to date, nothing changed |
| `npm run check` | Passes in parts. The browser version that the story tests expect was not there, so they ran with the installed one |
| Storybook build | Pass |
| End to end tests | 46 pass, 2 fail: `labels.spec.ts` (width of texts). They fail in the same way on `master` on this machine |

Not run: Sphinx build, sidecar build, `cargo check`, checks on Windows, the app by hand in both themes.

### L-04: generators and adjustable breakers, 2026-12-28

Two changes by the owner after the review: all currents from 1.45 Iz up where a generator can feed the line alone, and the selected setting in place of the rated current.

| Check | Result |
| --- | --- |
| 24 projects at full precision against `master`, balanced and unbalanced | Only the two verdicts above move. A generator can feed 14 of the lines alone, and none of them moves |
| Engine tests | 2209 pass, 16 skipped, 24 expected failures |
| Setting against I2 | In proportion for all 55 curve files of the library with a setting |
| Type check, unit tests and build of the app | Pass |

### L-04 behind a single-phase transformer, 2026-12-28

`master` at `d7f2c1e6` (ADR 0086 stage 5) merged. L-04 now has the faults of two wires.

| Check | Result |
| --- | --- |
| 25 projects at full precision against `master` at `d7f2c1e6`, balanced and unbalanced, with `cov_two_wire` | 38163 values and verdicts. Only `cov_radial_lv` W3 (failed to not checked) and `cov_multisheet` W13 (passed to not checked) move |
| By hand, line protected from the primary, 380/110 V between phases and 220/110 V to neutral in a 400 V network | In, I2 and the trip time at 300 A have the rated ratio once |
| Strips of W2, W4, W6 and W7 of `cov_two_wire` at 0.415 kV and 0.23 kV, also with the devices above the transformers | On the drawn trip and damage curves. Same faults and same result as the rule |
| Engine tests | 2305 pass, 17 skipped, 24 expected failures |
| Services, schematic, circuit phases, neutral faults, earthing validation, baseline wording | 730 pass, 2 skipped, 20 fail: comparisons with the baseline, not updated yet |
| Baseline | 47 pass, 26 fail in 16 projects. Only `rules.json` and `report.txt` differ. All 105 `rules.json` are the same outside L-04 |
| Report besides the texts of L-04 | Column for the reason in the rule tables, 6 counts of verdicts, and 39 values of *Ik min* of lines in the coordination study, empty before |
| Parts of `npm run check`, `npm run build-storybook` | Pass |
| End to end | 48 pass, 2 fail (`labels.spec.ts`, as on `master` on this machine) |

Not run: checks on Windows, sidecar build, a look at the strips in the app.

### Review and baseline update, 2026-12-28

Checked again in the review against `master` at `d7f2c1e6`: 25 projects at full precision, balanced and unbalanced. No value moves, and only the two verdicts that the owner approved. On all
lines a scan with 3000 currents for each type of fault finds no worse point than the rule. After the update of `tests/baseline/` (`rules.json` for L-04 only, `report.txt`) all
Python tests pass.

## 2026-12-28: corrections C112, C113, C131 and C127 (branch `claude/corrections-c112-c113-c127-c131`)

Linux, pandapower 3.5.6. Each correction apart was compared with `master` at `22b1c03c` at full precision: 25 projects (`sample_files`, `tests/projects`, `tests/circuit_phases`,
`tests/neutral_faults`), balanced and unbalanced, as power flow, power flow with diversity and time series, with the raw results of the load flow and 13728 verdicts.

### C112, diversity of loads between the phases

[ADR 0086](../decisions/0086-multiphase-zone-solver.md), *As built: diversity of loads between the phases*, has the values. **No value and no verdict of a project moves**, as no project
has an asymmetric load in delta.

| Check | Result |
| --- | --- |
| Each kind of load at a busbar with the factors 0.4 and 0, solved by pandapower alone and in turns, by hand | Currents within 1e-5, voltages within 1e-6 pu. The four cases with an asymmetric load in delta fail with the old code |
| Two busbars in series, loads in delta, in star and between C and A, against OpenDSS | Voltages within 1 mV, currents within 2 mA. Fails with the old code |
| Single-phase transformer on A, C, B-C and C-A below a busbar with the factor 0.5, by hand | Agrees, also with the old code |
| Loads between the phases in the 24 hours of a time series, by hand | Agrees, also with the old code |

### C113, V-08 for a line of one phase and neutral

No verdict moves, as no project has a custom geometry line of this type.

| Check | Result |
| --- | --- |
| All types and laying methods of the four line elements | A decision for each in `test_circuit_phases.py`. The test fails for a new method or a new line element without one |
| Line of the type *1 phase with neutral* in `tests/circuit_phases` | V-08 warns on a circuit with three phases, and passes on phase B. A line of three phases with neutral gets no result of V-08 |

### C131, shortest time of the lower trip curve

The lower curve of generic motor breakers (MPCB) and of the overload relays of contactors ends at 1 ms. Before, it followed the formula of the heating down to 1e-10 s, and no time
could be read from a curve that went below 0.1 ms.

| Check | Result |
| --- | --- |
| 25 projects at full precision | No value and no verdict moves |
| Curves of all 288 devices, lines, transformers and motors in them | One moves: A2-Q1 of `sample` (MPCB 20 A, 10 kA), lower curve above 6.4 kA, from between 0.98 and 0.41 ms to 1 ms |
| 41 kinds of generic breakers and relays, rated currents from 0.16 A to 6300 A, breaking capacities from 1 kA to 150 kA | Before, 1114 of 2976 curves of MPCB and overload relays could not be read. Now all can. All others are above 1 ms as before |
| MPCB and overload relays from 1 A to 63 A, 10, 16 and 50 kA, above a line that fits them, faults of 1, 5 and 9 kA (324 cases) | L-05 and L-06 move from failed to passed in 168 cases, L-09 in 156. No verdict moves the other way. L-04 does not move: since ADR 0093 it reads the points of the upper curve |
| Selectivity limit of an MPCB of 10 A, 16 kA above a generic MCB C6 | From 10.5 A to 1432 A, partial before and after |
| Lower curve of the four trip classes by hand, from 2 to 1600 times In | Within 1 % |

### C127, table of the analysis options in the user manual

The table is shown again. Sphinx has no other error or warning in a table: all 8 tables of *Features* and the one of *Getting started* are in the output. The nine warnings
that remain are links from `docs/audits/` to decisions and two pages there without an entry in the contents, as before.

### Checks of all four together

| Check | Result |
| --- | --- |
| 25 projects at full precision, all corrections together | Every value and verdict is the same as on `master` |
| Engine tests | 2415 pass, 24 expected failures, 1 fails: `test_chart_fixtures_up_to_date`, as `coordination-sample-s2.json` has the curve of A2-Q1 from before |
| Baseline tests | 72 pass, 1 fails: `sample`. It has the curve of A2-Q1, the stored text of the lower curve of four breakers (shortest time 1 ms in place of 10 µs) and the number of stored curve values that change on loading. The baseline and the chart fixture are not updated: the owner approves first |
| Services, schematic, earthing validation, circuit phases, neutral faults, baseline wording | 750 pass, 2 skipped |
| Sphinx build | Pass |

Not run: `npm` checks and end to end tests (nothing of the frontend changes), sidecar build, `cargo check`, checks on Windows, the app by hand.

### C141, grids with Z0 other than Z1 in the unbalanced load flow

| Check | Result |
| --- | --- |
| Cause: pandapower alone against an own solution of a grid, a line and a load, for X0/X1 of 1 and 3, R0/X0 of 0.1 and 1, R1/X1 of 0.1 and 0.5 | Voltages the same within 0.01 mV. The power of the grid agrees only if Z0 = Z1. The power into the line agrees always |
| Voltage and power of the grid for each phase against OpenDSS: X0/X1 of 0.3, 1, 3 and 10, R0/X0 of 0, 0.1 and 1, R1/X1 of 0.5, and two different grids at one node, with loads at the grid and behind a line, by pandapower alone and in turns | Within 1 mV and 1 VA |
| Time series, X0/X1 = 3, by hand for each of the 24 hours, by pandapower alone and in turns | Within 1 VA |
| False alarms: 11 projects, each with 36 grids (10, 100 and 1000 MVA, X0/X1 of 0.3, 1, 3 and 10, R0/X0 of 0, 0.1 and 1) | None in 396 runs. On `master`, 24 of 36 stop in `voltage_test` and 19 of 36 in `cov_static_generation` |
| Each kind of element alone at a grid of 10 MVA, with 6 kinds of grid | No false alarm |
| Asynchronous motor and static generator without a connection, at the grid and away from it | The run stops with their name. The powers alone show it too |
| Loads and generators with unbalanced currents that pandapower is made to drop | At the grid the voltage check stops the run, away from it the comparison of the powers |
| `voltage_test` with X0/X1 = 3 | 14.8, 5.7 and 5.7 kW |
| 25 projects at full precision, against `master` | 435237 values and all verdicts. Only 4573 powers of grids differ, by rounding: 5e-15 MVA at most |

Test parts repeated with this correction: engine 2521 pass, 24 expected failures; services and the others 750 pass, 2 skipped; baseline 72 pass. The two
failures of C131 above are the only ones (`test_chart_fixtures_up_to_date` and `sample`).

## 2026-12-29: corrections C138 and C139, title of V-08 (branch `claude/corrections-c112-c113-c127-c131`)

Each correction apart was compared with `master` at `22b1c03c` as on 2026-12-28: 25 projects at full precision. The owner has approved C112, C113, C127, C131 (1 ms) and C141 as built.

### C138, demand factor of the loads and loads out of service

One project moves, `edge__unusual_values`, in the power flow with diversity. The balanced and the unbalanced run move by the same amount. No verdict moves.

| Quantity | Before | Now |
| --- | --- | --- |
| Voltage at B1 | 1.000726 pu | 0.999899 pu |
| Voltage at node 4 | 0.968861 pu | 0.968005 pu |
| Power of the transformer, primary | 22.00 kW - 29.70 kvar | 61.98 kW + 0.33 kvar |
| Loading of the transformer | 1.478 % | 2.479 % |
| Current of the transformer, 415 V side | 42.81 A | 44.50 A |
| Current of the line | 86.155 A | 86.231 A |
| Largest voltage drop | 3.1865 % | 3.1893 % |

| Check | Result |
| --- | --- |
| Demand factors of the load and the busbar, load out of service, nested busbars, `cov_radial_lv` with 0.5 and 0.8, by hand | Agree, balanced and unbalanced. They fail with the old code |
| Loads behind a single-phase transformer with a demand factor, by hand | Agrees, also with the old code: nothing is counted twice |

### C139, busbar on the primary side of a transformer

No value moves by more than rounding, and no verdict. [ADR 0086](../decisions/0086-multiphase-zone-solver.md), *As built: diversity above transformers*,
has values before and after. New tests in `tests/engine/test_transformers_opendss.py`.

| Check | Result |
| --- | --- |
| Loads on A, on three unequal phases, between A and B, and in delta behind a Dyn transformer (330° and 30°), busbar with 0.6 and 0, against OpenDSS | Phase currents within 2 mA (of up to 10 A) |
| Two Dyn transformers in a row (330° + 330°, 330° + 30°), a busbar with 0.7 at 11 kV and one with 0.5 at 3.3 kV, a second load at 3.3 kV, against OpenDSS | Phase currents within 2 mA |
| Factor 0 above Dyn, Yzn and YNyn transformers with six phase shifts | No current is left but that of the losses |
| Step-up transformer, transformer in a zone solved in turns, parallel transformers, single-phase transformer behind a Dyn transformer | Agree with the equal network without them |
| Parallel transformers with a different phase shift | The run stops and names the busbar |

### C142 and C143, shunts and capacitors

C143 (shunts between the phases in every unbalanced run) was built and taken back: its effect is small (owner). Shunts are calculated as on `master`. For C142 the message says now
what to do.

| Check | Result |
| --- | --- |
| Capacitor at the node of the grid beside a load on phase B | Stops as on `master`, and the message names the capacitor |
| The same capacitor out of service, at the grid or behind the line | The same voltages as without it. On `master` the run stops if it is at the grid |
| The same behind a cable of 1 microohm to 10 milliohm, capacitors from 1 to 200 kvar, grids of 2, 10 and 500 MVA (75 cases) | All have a result |

### Title of V-08

It is now "A single-phase cable or overhead line, or a device with one or two poles, needs its circuit phases set". Only the wording moves, no verdict.

### Checks of all together, 2026-12-29

| Check | Result |
| --- | --- |
| 25 projects at full precision against `master` at `22b1c03c`, 435237 values and 13728 of them of the rules | No verdict moves. Values move in `edge__unusual_values` only (C138). All others agree within 1e-14. The errors of runs without a solution are the same |
| Fresh capture against the baseline before its update | Only the approved changes: `edge__unusual_values` with diversity (C138), the curve of A2-Q1 and the stored curve text of A1-Q1 to A1-Q4 in `sample` (C131), title of V-08 in four projects |
| Engine tests | 2657 pass, 24 expected failures |
| Baseline tests | 73 pass |
| Services, schematic, earthing validation, circuit phases, neutral faults, baseline wording | 750 pass, 2 skipped |
| Sphinx build | Pass |

The owner approved the changes on 2026-12-29. The baseline and the chart fixture `coordination-sample-s2.json` are updated, and the tests above ran with them. Not run: `npm` checks and end to end tests, sidecar build, `cargo check`, checks on Windows, the app by hand.

## 2026-12-29: calculation code easier to read (branch `claude/cleanup-readable-calculation-code`)

No result, verdict or stored value moves. Two errors in the messages of the network diagnostics are corrected, each in its own commit with a test
(`tests/engine/test_diagnostics.py`):

| Message | Before | Now |
| --- | --- | --- |
| Nominal voltages of transformer ports do not match | pandapower gives the rows of the transformers, and they were read as buses. The message named other elements ("W3, X1" for T6 in `cov_earth_topology`), or left the transformer out of the selection | Names and selects the transformer |
| Parallel switches, with two groups or more | The selection was a list of lists, and the messages could not be sent to the app (`TypeError`) | One list. The text is the same |

| Check | Result |
| --- | --- |
| 25 projects at full precision against `master` at `f54ba927`: power flow, with diversity and time series, each balanced and unbalanced (150 runs), after each group of commits | None of 3308419 values differs, to the last digit. Fields in order, verdicts, messages and the coordination study are in it |
| The diagnostics before (with the two corrections) and after the clean-up, 333 made-up results of pandapower, as the projects cause 7 kinds of message only | 3400 messages the same |
| Engine tests, chart fixtures included and not updated | 2660 pass, 24 expected failures |
| Baseline tests, baseline not updated, and baseline wording | 81 pass. The pixels of `sample` drawings are not checked there, as before |
| Services, schematic, earthing validation, circuit phases, neutral faults | 742 pass, 2 skipped |

Not run: `npm` checks and end to end tests (no frontend file is touched), sidecar build, `cargo check`, Sphinx build, checks on Windows, the app by hand.

### C144, source admittances with public functions, study only

Nothing of it is in the code. A script put both ways side by side.

| Check | Result |
| --- | --- |
| Two sources: grid of 5 and 500 MVA, a generator with its own X0, an impedance in the neutral point, a transformer without supply on the HV side; 3 and 5 transformers; maximum and minimum case | The admittance matrices agree within 3e-15 |
| Dyn, YNyn and Yzn with grids of 0.5 and 50000 MVA | Within 2e-11 |
| `cov_neutral_currents` and `neutral_faults`, the projects that use it | No earth fault result moves by more than rounding |
| Time for one case | 0.2 s (6 runs) instead of 0.07 s with 2 sources, 0.3 s (12 runs) with 3, 0.8 s (30 runs) with 5 |

## 2026-12-29: networks supplied only by generators, ADR 0094 stage 1, and C145 (branch `claude/adr-0094-stage-1-generator-load-flow`)

The largest generator of a part without a grid holds the voltage, and all share the load by rating. New rules V-09 and V-10, one message for each part without a source, and the
messages of the diagnostics in plain words (C145, a commit of its own).

### Against hand calculations (`tests/engine/test_generator_supply.py`, 38 tests)

| Case | Result |
| --- | --- |
| One set; two sets on one busbar; 1 and 0.5 MVA, and two equal sets, 50 m apart; 1 and 0.5 MVA 500 m apart | Voltages within 1e-8 pu, powers within 2e-8 MVA, P and Q of the shares within 1e-8 MVA |
| Two islands beside a part with a grid; a set out of service; a changeover switch to the set; solar beside sets, with less and more power than the load | As by hand. The part with a grid is the same as alone |
| Solar only, unbalanced run with a set | No values, and a message |
| Diversity, time series, OLTC behind one and two sets | As by hand. For the OLTC the test sets a value that the program does not give to pandapower yet (backlog C146) |
| Runs needed | 1 on one busbar, 4 at 50 m, 12 at 500 m |

### 25 projects, power flow, with diversity and time series, balanced and unbalanced (150 runs), against `61486ebd`

Every value of the other projects is the same to the last digit. Only these move:

| Project | Run | Before | After |
| --- | --- | --- | --- |
| `cov_earthing` | Balanced | L-02 of W7 and V-01 of X6 failed on missing values | Passed. G4 and G5 0.0004 MW + 0.0003 MVAr each, W7 loaded 5.8 %, voltage drop at X6 0.078 % |
| `cov_earth_faults` | Balanced | L-02 of W8 and W10, V-01 of X8 and X10 failed on missing values | Passed. G21 and G22 0.002 MW + 0.0015 MVAr each, G23 0.004 + 0.003, W8 and W10 loaded 29.1 %, voltage drop at X8 and X10 0.393 % |
| `cov_earthing`, `cov_earth_faults`, `cov_generation` | Unbalanced | L-02 and V-01 failed, L-03 passed, all on missing values | Not checked, with the reason. L-07 is new there, *Not checked* too |
| `neutral_faults` | Both (it is calculated balanced) | No rule | V-09 of G5 fails: 1.2073 MVA, Sn 1 MVA. V-10 warns: it takes 0.9042 MVAr |
| `cov_earthing`, `cov_earth_faults`, `cov_generation` | Balanced | No rule | V-09 and V-10 passed |
| 13 projects | All | | Texts of the diagnostics |

### Tests

| Check | Result |
| --- | --- |
| Engine tests | 2702 pass, 24 expected failures. `test_registry.py` runs only together with another file, as before (circular import) |
| Services, earthing validation | All pass but 4, which compare with the baseline: `cov_earthing`, `cov_earth_faults`, `cov_generation` and the report text of `sample` |
| Baseline and baseline wording | 64 pass, 17 fail: the moves of the table above, the texts of the diagnostics, and the note on unbalanced runs in the report |
| Sphinx build | Pass |

The owner approved the moved results on 2026-12-30, and the baseline is updated: 93 files, only with the moves above. The chart fixtures do not change. Not run then: `npm` checks and end to end tests (no frontend file, schema or method changes), sidecar build,
`cargo check`, comparison with OpenDSS (the hand calculation is independent and exact), checks on Windows, the app by hand.

## 2026-12-30: source admittances with public functions (C144, branch `claude/c144-public-pandapower-functions`)

`powerengine/sourcenetwork.py` now uses `calc_sc` and the functions that create elements, and no private function of pandapower. Method in
[ADR 0086](../decisions/0086-multiphase-zone-solver.md), addendum. It needs one run for each matrix pair, not the 3 to 15 of the study above.
"Before" is `master` at `61486ebd`.

| Check | Result |
| --- | --- |
| Matrices before and after, difference relative to the largest element. One to five sources, equal and of 0.05 to 50 MVA, grids of 0.5 to 50000 MVA; Dyn, Yyn, Yzn, YNyn; three-winding transformers; generators with their own X0; impedances in the neutral point; a tap and a line on the HV side; tolerance 6 and 10 %; two sources without a connection; one source node; maximum and minimum case | Within 1e-13. Y1 and Y0 of a transformer without supply on the HV side within 1e-15 |
| Elements that are 0 (no zero sequence path between two nodes, or a YNd winding, which the app does not offer) | Exactly 0 or far below 1e-10 before, rounding below 1e-9 1/Ohm now |
| Earth fault study before and after for 162 made-up networks with two sources: TN-S, TT and IT, vector groups, neutral solid, isolated or with an impedance | All currents and texts the same, largest relative difference 1.4e-11 |
| 25 projects at full precision, balanced and unbalanced (38163 values) | Only `cov_neutral_currents` and `neutral_faults` use it. Largest relative difference 8.5e-13, apart from values that are 0 and hold rounding of about 1e-16 |
| Verdicts, reasons (4637 rule results), rule messages and diagnostics of these 50 runs | The same |
| Baseline, not updated, and baseline wording | 81 pass. The pixels of some drawings are not checked there, as before |
| Engine | 2686 pass, 24 expected failures |
| Services | 525 pass, 2 skipped |
| Earthing validation, circuit phases, neutral faults (`tests/schematic` holds no tests) | 217 pass |

| Time, best of 5 | Before | After |
| --- | --- | --- |
| Source impedances of one case, 2 sources | 0.06 s | 0.09 s |
| 3, 4 and 5 sources | 0.06, 0.07, 0.08 s | 0.12, 0.17, 0.23 s |
| `cov_neutral_currents`: earth fault study, and all analyses | 0.16 s, 1.72 s | 0.23 s, 1.76 s |
| `neutral_faults`: the same | 0.17 s, 1.25 s | 0.23 s, 1.31 s |

Other private functions of pandapower: none in `gelectrical/` and `modern/`. One test uses one, `tests/engine/test_voltage_factors.py`
(`_add_c_to_ppc`).

A transformer without supply on the HV side makes SciPy warn of an ill-conditioned matrix. Any other earth fault run of such a network
gives the same warning.

Not run: `npm` checks and end to end tests (no frontend file is touched), sidecar build, `cargo check`, Sphinx build, checks on Windows and
macOS, the app by hand.

## 2026-12-30: transformer taps in the load flow, C146 and ADR 0095 (branch `claude/c146-transformer-taps`)

pandapower 3 ignored every tap position, as the program did not give `tap_changer_type`. Now it does. An on-load tap changer (OLTC) controls the side that the transformer supplies.

### Against hand calculations and OpenDSS (`tests/engine/test_transformer_taps.py`)

| Case | Result |
| --- | --- |
| Tap +4 and -2 of 2.5 % on HV and on LV, without load and with 0.32 MW + 0.24 MVAr, balanced and unbalanced | Within 1e-6 pu |
| The same taps in OpenDSS: equal loads, unequal loads from phase to neutral, loads between the phases | Within 2e-5 pu in each phase. The balanced run too, with equal loads |
| With diversity, time series, balanced and unbalanced | The same voltage and voltage drop as the single run |
| OLTC on HV and LV, grid at 0.95 and 1.05 pu, nominal voltage 0.4 and 0.415 kV | 1 pu within 0.75 steps |
| OLTC with the grid at 0.8 and 1.2 pu | Stops at the limit |
| Two transformers in parallel: equal, other step, tap side, size, start position | 1 pu within 0.75 steps. With an unequal start the positions stay unequal, so the currents do too |
| Grid on the secondary side, through a breaker and a cable, one and two transformers | The primary side is held. Before the change of the controlled side, the tap ran to its limit |
| Grid at 0.85 to 1.15 pu, step 2.5 %, tap -6 to 2 | Always settles. With the band of pandapower, 3 of 93 cases did not |
| Zone solver in turns with pandapower, and a circuit behind a single-phase transformer, with tap 4 (by script) | The same voltages as without the zone solver to 1e-6 pu. The circuit follows the tap |
| Short circuit, L-L-L and L-G, maximum and minimum, tap 0 and 4 on HV and LV (by script) | The same to the last digit |

### 25 projects, power flow, with diversity and time series, balanced and unbalanced (150 runs), against `f3c1faeb`

Every result, verdict and message of 24 projects is the same to the last digit. Only `edge/unusual_values` moves (tap 4 of 2.5 % on HV), and no verdict of a rule there:

| Value | Runs | Before | After |
| --- | --- | --- | --- |
| Voltage at the LV busbar | Power flow, balanced and unbalanced | 0.9998 pu, -30.11° | 0.9089 pu, -30.13° |
| | With diversity | 0.9999 pu, -30.07° | 0.9090 pu, -30.08° |
| Voltage at the end of the cable | Power flow | 0.9679 pu, -30.32° | 0.8736 pu, -30.38° |
| | With diversity | 0.9680 pu | 0.8736 pu |
| Voltage drop there | All | 3.19 % | 3.53 % |
| Loading of the cable | All | 118.1 % | 130.9 % |
| Losses of the cable | All | 1.98 kW, 3.19 % | 2.43 kW, 3.89 % |
| Loading of the transformer | Power flow, time series | 3.7 % | 3.5 % |
| | With diversity | 2.5 % | 2.3 % |
| Losses of the transformer (iron losses, at a lower voltage per turn) | Power flow, time series | 30.01 kW | 24.80 kW |
| | With diversity | 30.00 kW | 24.79 kW |
| Power of the grid | Power flow, time series | 92.0 kW | 87.2 kW |
| | With diversity | 62.0 kW | 57.2 kW |

The table `trafo` of every project with a two-winding transformer has the new column `tap_changer_type` in `pp_input.json` and `pf.json`.

### Tests

| Check | Result |
| --- | --- |
| Engine tests | All pass, 24 expected failures |
| Services, earthing validation | 740 pass, 2 skipped, 2 fail: the results and the report text of `edge/unusual_values` against the baseline |
| Baseline and baseline wording | 70 pass, 11 fail: the new column in 11 projects, and the values of `edge/unusual_values` |
| `npm run check` | All pass but one test group of EngineeringUI, whose browser version is not installed here. The build was run by itself and passes |
| End to end tests | 48 pass, 2 fail: labels wider than their boxes in `labels.spec.ts`. The same 2 fail on `f3c1faeb` |

The baseline is not updated: the owner approves the moved results first. Not run: Storybook, sidecar build, `cargo check`, checks on Windows, the app by hand.

## 2026-12-30: parts of the network without a supply, C147 (branch `claude/c147-parts-without-supply`)

A part that no grid or generator in service feeds has no load flow result. L-02, L-03, L-07, T-01 and V-01 are *Not checked* there with the reason, and its nodes and elements show a note instead of nan and 0. The class
`UnsuppliedParts` of ADR 0094 finds these parts too. The nodes behind an open switch after a single-phase transformer are treated in the same way (`twowireflow.py`).

### 25 projects, power flow, with diversity and time series, balanced and unbalanced (150 runs), against `c39926da`

All results, texts, rule verdicts, overlays, captions of the network graph and messages compared at full precision. Each step of the analysis is run
also after an error in another one. The app stops for `edge/islanded` before the load flow, as its diagnostics report an error, so its verdicts are not seen there and not in the baseline. 129 runs are identical. In the other 21 no number changes: nan and 0 in the parts without a supply are gone, and a note is there.
These verdicts move:

| Project | Element | Rule | Before | After | Runs |
| --- | --- | --- | --- | --- | --- |
| `cov_multisheet` | W13, W14 | L-02 | Failed | Not checked | All |
| | W13, W14 | L-03 | Passed | Not checked | All |
| | W13, W14 | L-07 | Not in the list | Not checked | Unbalanced |
| | X13, X14 | V-01 | Failed | Not checked | All |
| `cov_advanced` | X10 | V-01 | Failed | Not checked | Balanced. The unbalanced load flow has no solution, before and after |
| `edge/islanded` | W2 | L-02 | Failed | Not checked | All |
| | W2 | L-03 | Passed | Not checked | All |
| | W2 | L-07 | Not in the list | Not checked | Unbalanced |
| | X2, X3 | V-01 | Failed | Not checked | All |
| `edge/unconnected` | X2 | V-01 | Failed | Not checked | All |

L-07 now applies to a part without a result only in an unbalanced run. Before, it was also listed for a part with inverters only in a balanced run. No test project has such a line.

### Lines out of service or connected at one end

| Case | Result |
| --- | --- |
| Line connected at one end to a part with a supply | It has a voltage and no load. Its values are results, and the rules are checked |
| Line out of service, both ends with a supply | 0 is a result, and the rules pass |
| Line out of service that leads to a part without a supply | No result, *Not checked*. pandapower gives nan |

### Short circuit rules in such a part (not changed)

The fault currents are nan. The verdicts are not uniform: L-06 fails, L-05 fails or passes (W13 of `cov_multisheet` passes), L-04, L-09 and P-01 are *Not checked* below a breaker or fuse, and L-04, P-01 and P-02 fail without one.

### Tests

| Check | Result |
| --- | --- |
| Engine tests | 2769 pass, 24 expected failures. One test expected the old 0 above an open switch; it is changed, and passes in a second run of its file. `test_unsupplied_parts.py` is new, 68 tests |
| Services, earthing validation | 738 pass, 2 skipped. 4 fail, which compare with the baseline: `cov_advanced`, `cov_multisheet`, `edge/unconnected` and the report text of `cov_multisheet` |
| Baseline and baseline wording | 78 pass, 3 fail: the same three projects |
| End to end tests | 48 pass, with the Chromium of the machine in place of the pinned one. The 2 tests of label widths (`labels.spec.ts`) fail, and fail in the same way without this change |
| `npm run check` | Format, boundaries, licences, types, tests and build pass. The browser tests of EngineeringUI did not start, as their browser is not installed |

The baseline and the fixtures are not updated: the owner approves the moves first. Not run: Storybook build, Sphinx build, sidecar build, `cargo check`, checks on Windows, the app by hand.

## 2026-12-30: short circuit rules in parts of the network without a supply, C150 (branch `claude/c150-short-circuit-rules-without-supply`)

There is no fault current in a part that no grid or generator in service feeds. The rules that need one are *Not checked* there, with the reason "fault current, as there is no supply from a grid or generator in the present switch position". `check_rules` decides this in one place:
the rule table marks these rules (`Rule.fault_currents`), and the note of C147 (`load_flow_note`) marks the elements. A rule that finds no breaker above such an element is *Not checked* too, as the program finds the device above from the direction of supply. `LineProtection` leaves out only the short circuit part of L-04.

### What the rules did in such a part

25 projects, with each source taken out and each switch opened in turn (up to 16 for each project, 120 variants, balanced power flow), and small networks for the other cases. The run gives nan, or None after it is read.

| Rule | Reads | Before | Now |
| --- | --- | --- | --- |
| L-04 | Trip curve and fault currents, and the overload values | Failed without a breaker above, else *Not checked* | *Not checked*. With a breaker above the overload part is checked and can fail |
| L-05 | Largest earth fault current at the origin | Failed. Passed for a line out of service with a supply at its origin | *Not checked* |
| L-06, L-08 | Smallest earth fault current, peak current | Failed | *Not checked* |
| L-09 | Clearing time of the smallest fault | Not in the list without a breaker above, else *Not checked* | *Not checked* |
| P-01, P-02 | Smallest earth fault current | Failed without a breaker above, else *Not checked* | *Not checked* |
| P-03 | Largest fault current on the load side | *Not checked*, failed where the load side was not known | *Not checked* |
| T-02, V-02 | Largest fault current | Failed without a breaker above, else *Not checked* | *Not checked* |
| E-17 | Second earth fault current (IT) | Failed | *Not checked* |
| T-03, V-03, E-18 | Only the device above, no fault current | Failed without a breaker above | *Not checked* without a breaker above, else as before |
| P-04, P-05 | Selectivity result | Not in the list. An open breaker with a supply on one side is checked with the current there | As before |
| E-11 | First earth fault current of an IT system, from Un and the capacitance of the network | Checked | As before |
| E-14, E-15, E-22 | Voltages of an HV earth fault | Checked. The voltage comes over the protective conductor, also behind an open switch | As before |
| Coordination study | The verdicts of L-04, L-08, L-09, T-02, T-03, V-02 and V-03 | As the rules. Selectivity: "No fault current here" | As the rules |

In the variants no verdict and no reason of an element with a supply moves. A fault current of 0 with a supply (neutral isolated) still fails P-01 and P-02, one that is too small still fails L-09, P-01 and P-02, and a breaker above that is missing still fails (tests).

### 25 projects, power flow, with diversity and time series, balanced and unbalanced (150 runs), against `e2f5241`

All results, verdicts, reasons, messages and coordination studies compared at full precision. No calculated value moves. All moves:

| Project | Element | Rule | Before | After | Runs |
| --- | --- | --- | --- | --- | --- |
| `cov_multisheet` | W14 | L-04, L-05, L-06, P-01 | Failed | Not checked | All |
| | W14 | L-09 | Not in the list | Not checked | All |
| | W13 | L-05 | Passed | Not checked | All |
| | W13 | L-06 | Failed | Not checked | All |
| | W13 | L-04, L-09, P-01, coordination study | Not checked | Not checked, only the reason moves | All |
| | X13, X14 | P-02 | Failed | Not checked | All |
| `cov_advanced` | X10 | P-02 | Not checked | Not checked, only the reason moves | Balanced |
| `edge/unconnected` | X2 | P-02 | Failed | Not checked | All |
| `edge/islanded` | W2 | L-04, L-05, L-06, P-01 | Failed | Not checked | All |
| | W2 | L-09 | Not in the list | Not checked | All |
| | X2, X3 | P-02 | Failed | Not checked | All |

The app stops for `edge/islanded` before the load flow, so its verdicts are not seen there. W13 is a line out of service. Its origin has a supply, so the fault current there was a real one, but the line itself has none.

### Parts that only solar inverters feed (not changed)

The short circuit run gives nan there too, as it does not count the current of inverters. L-05 and L-06 fail. L-04, P-01, P-02, T-02 and V-02 fail if no breaker lies between the inverter and the element, else most are *Not checked*. These failures are not right (backlog C151). No test project has such a part.

### Tests

| Check | Result |
| --- | --- |
| Engine tests | 2913 pass, 24 expected failures. `test_no_fault_current_without_supply.py` is new, 23 tests |
| Services, earthing validation | 738 pass, 2 skipped. 4 fail, which compare with the baseline: `cov_advanced`, `cov_multisheet`, `edge/unconnected` and the report text of `cov_multisheet` |
| Baseline and baseline wording | 76 pass, 5 fail: the same three projects, and the wording of `cov_advanced` and `edge/unconnected` |
| End to end tests | 48 pass, with the Chromium of the machine in place of the pinned one. The 2 tests of label widths (`labels.spec.ts`) fail, and fail in the same way without this change |
| `npm run check` | Format, boundaries, licences, types, tests of the app and build pass. The browser tests of EngineeringUI did not start, as their browser is not installed |

The owner approved the moves on 2026-12-30, and the baseline is updated. Not run then: Storybook build, Sphinx build, sidecar build, `cargo check`, checks on Windows, the app by hand.

## 2026-12-30: regression project for networks supplied only by generators (branch `claude/regression-project-generators`)

New project `cov_generator_supply`, built by `tools/baseline/build_generator_supply_project.py`. No engine code and no file of another project changes.

### Hand calculation

`tests/engine/test_generator_supply_project.py` calculates the balanced load flow again, circuit by circuit (S = P + jQ, drop = Z·I), with the data of the drawing and
the data sheets and nothing of the engine. The results are rounded to 0.1 kW and 0.0001 pu, and agree to that.

| Value | By hand | Project |
| --- | --- | --- |
| G1, 1 MVA | 547.1 kW, 341.5 kvar | 547.1 kW, 341.4 kvar |
| G2, 0.5 MVA (half of G1) | 273.6 kW, 170.7 kvar | 273.6 kW, 170.7 kvar |
| Voltage at B1, at B2 | 0.9944, 0.9782 pu | 0.9944, 0.9782 pu |
| Loading of W1 | 55.0 % | 55.0 % |
| Voltage at B11 with the tap at 0, at +1 | 1.0166, 1.0034 pu | 1.0034 pu |
| G11 | 861.6 kW, 604.2 kvar | 861.6 kW, 604.2 kvar |
| Loading of T11, of W13 | 65.8 %, 85.7 % | 65.8 %, 85.7 % |
| G42, voltage at B41 | 28.5 kW, 22.7 kvar, 0.9970 pu | 28.5 kW, 22.7 kvar, 0.9970 pu |
| G51, 35 kVA | 40.2 kVA, V-09 fails | 40.2 kVA, V-09 fails |
| G53 | −32.9 kW, 13.1 kvar, V-10 warns | −32.9 kW, 13.1 kvar, V-10 warns |

V-09 fails and V-10 warns for no other set. The part with solar only has no load flow result, and a note says why. The fault currents are not calculated by hand.

### Verdicts of the balanced run

185 passed, 34 failed, 25 not checked, 13 warnings.

| Rule | Elements | Judgement |
| --- | --- | --- |
| P-01, P-02 fail, L-05 and L-06 not checked | W3, W4, W5, W13, X3, X4, X13 | Wrong, C154. In a trial with the line curve P-01 and P-02 pass, and only L-05 of W5 fails |
| P-01, L-06 fail | W1, W43 | Wrong, C155 (C83) |
| P-03 fails | Q1, Q2, Q41, Q42, Q46, Q53, Q55 | Wrong, C155 |
| P-04 fails | Q1, Q2, Q41, Q42, Q44, Q45, Q53, Q54, Q55 | Compared with the breaker of a parallel source, of the inverter (C155) or of the grid that is switched off (C156). Not known what is left without these |
| P-04 fails | Q3, Q4 | On the safe side. Q2 can trip at once from 10.2 kA, and the rule takes the whole fault current of 25.2 kA for it. Q2 carries only the part of G2: by hand about 8 kA for a three-phase fault and 11 kA for an earth fault (C155) |
| P-04 fails | Q52 | Right: Q52 and Q51 both have 63 A |
| L-05, L-06 fail | W21 | Wrong, C151: only an inverter feeds this part, and its fault current is not calculated |
| T-02 fails | T11 | Right: an earth fault at 415 V shows as 58 % at 11 kV, so the relay does not see the smallest ones |
| V-09 fails, V-10 warns | G51, G53 | Right, on purpose |

### Tests

| Check | Result |
| --- | --- |
| Baseline | 76 pass. The new project is stable, and the 23 others do not move |
| Engine tests | 2899 pass, 29 expected failures. 5 of these are new and show C153 to C157. `test_generator_supply_project.py` is new, 11 tests, 7 s |
| Services | 527 pass, 2 skipped |
| Time of the baseline tests | 230 s with 23 projects, 256 s with the new one, each with other work on the 4 cores. The capture of the new project alone takes 31 s |

- The report of the project cannot be exported (C157), so its baseline has no `report.txt`. In a trial with a profile chosen for the inverters it is written.
- The drawings were looked at. They are captured with the fonts of this container, which are not those of the baseline, so the comparison of drawings was skipped for all projects. With the fonts of the baseline
  `drawing_*.png` of the new project may differ, as may those of `cov_two_wire` and `cov_neutral_currents`.
- pixi was not in the container and was installed from its official release, with the locked environment.
- Not run: frontend checks, end to end tests, Storybook and Sphinx build, sidecar build, `cargo check`, Windows, the app by hand.
- C153 is older than ADR 0094: `edge/islanded` stops for the same reason. In a trial without its busbars, its diagnostics report no critical error.

## 2026-12-30: voltage limits at loads, C149, and final tap position, C148 (branch `claude/c149-c148-voltage-limits-tap-position`)

Rule V-11 warns when the voltage at a load is outside two project settings, 90 and 110 % of the nominal voltage. The results of an on-load tap changer show the tap position it ends at
([ADR 0096](../decisions/0096-voltage-limits-at-loads-and-final-tap-position.md)).

### 25 projects, power flow, with diversity and time series, balanced and unbalanced (150 runs), against `e2f52412`

All results, texts, rule verdicts with their reasons and messages compared at full precision. Nothing that was there before moves. New are only the two settings and the verdicts of V-11: 492 passed, 102 *Not checked*
and 6 warnings. It is *Not checked* for the same loads as V-01, with the same reason.

| Project | Load | Voltage | Limit | Runs | Right? |
| --- | --- | --- | --- | --- | --- |
| `edge/unusual_values` | X3 | 87.36 % | 90 % | All 6 | Yes. The tap 4 x 2.5 % on HV gives 90.9 % at the transformer, and the cable takes the rest |

No test project has an on-load tap changer, so *Tap position* and its messages are checked by tests only. `cov_impedance`, `cov_trafo3w` and `cov_xward`, and `cov_advanced` unbalanced, stop with an error in this
comparison before and after; they were compared once more with the short circuit off, and nothing moves. `cov_advanced` unbalanced has no load flow solution, before and after.

### How often the tap changer needs more than 30 steps

105 runs of a transformer with a wide spread of set positions and voltages. With limits of 8, 9 or 10 steps: 0 of 63. With 17 steps of 1 %: 1 of 21. With 16 steps of 0.625 %: 3 of 21. None that
starts at position 0. Two tap changers in series: 0 of 56. So the engine only replaces the message of pandapower with one in plain words.

### Tests

| Check | Result |
| --- | --- |
| Engine tests | 2987 pass, 24 expected failures |
| Services, earthing validation | 721 pass, 2 skipped, 21 fail, which all compare with the baseline |
| Baseline and baseline wording | 58 pass, 23 fail, one for each project. With V-11 and the two settings taken out, all files but `report.txt` agree with the baseline. The differences of `report.txt` in 15 projects are only V-11, the two settings and the counts |
| End to end tests | 48 pass. The 2 tests of label widths (`labels.spec.ts`) fail, as recorded for C147 |
| `npm run check` | All pass. The browser tests of EngineeringUI and the end to end tests ran with the Chromium of the machine in place of the pinned one |
| Storybook build | Passes |

The owner approved the new rule on 2026-12-30, and the baseline is updated. Not run then: Sphinx build, sidecar build, `cargo check`, checks on Windows, the app by hand.

## 2026-12-30: parts without a supply: unknown nominal voltage, solar inverters only, device above (C153, C151, C152, branch `claude/c151-c153-parts-without-supply`)

Based on `92355e99`. Three changes, each in a commit of its own. The owner approved the moves on 2026-12-30, and the baseline is updated.

- **C153.** A part without any voltage gets no nominal voltage. Before, a node there without a busbar showed 0.415 kV, which was made up, and one with a busbar stopped the whole project. The bus in pandapower has 0 kV, which is in no result, report, label or voltage check (`PowerNetwork.unknown_voltages`). The diagnostics leave only these nodes out of the invalid values. pandapower still writes a line about the 0 kV to the log.
  The overload part of L-04, and V-03, are still checked there: without a transformer between them, the breaker and the element have one voltage, so their currents compare without knowing it (`DeviceView.to_line`).
- **C151.** `StudyResults.missing_fault_current` gives the reason why an element has no fault current: no supply, or only solar inverters. The rules of C150 are *Not checked* for both.
- **C152.** A rule that finds no device above an element without a supply is *Not checked*, also V-04, E-10 and E-13. E-15 and E-22 stay checked where an HV earth fault with a supply belongs to the board (`HvFaultStudy.fault_with_supply`): it is at a transformer of the same LV zone, or it raises the voltage over the protective conductor. A calculated 0 V stays a result there.

### 25 projects, power flow, with diversity and time series, balanced and unbalanced (150 runs), against `92355e99`

All results, notes, verdicts, reasons, messages, labels, graphs and coordination studies compared at full precision. 132 runs are the same. **No value and no verdict of an element with a supply moves.** All moves, each in all six runs:

| Project | Element | What | Before | After |
| --- | --- | --- | --- | --- |
| `edge/islanded` | Project | Calculation | Stops: invalid nominal voltage, and different nominal voltages at the ends | Runs. One message: no grid or generator supplies B2, W2, X2, X3 |
| | G1, B1, W1, X1 | All results and verdicts | None, as the app stopped | Results, checked by hand below |
| | B2, W2 and their nodes | Vn | None, as the app stopped (0 or 0.415 kV if the steps are run one by one) | Not shown |
| | X2, X3 | V-04 | None (passed if run one by one) | Not checked |
| `edge/unconnected` | Node of X2 | Vn | 0.415 kV | Not shown, also in the network graph |
| | X2 | Basis of the disconnection time (the limit stays 5 s) | No earthing system, TN times, final circuit | Nominal voltage unknown: maximum disconnection time |
| | X2 | V-04 | Passed | Not checked |
| `cov_multisheet` | X13, X14 | V-04 | Passed | Not checked |

### `edge/islanded` by hand (balanced)

Grid 10 / 5 MVA at 0.415 kV, W1 20 m with 0.886 + j0.1 Ω/km, X1 5 kVA with PF 0.8.

| Value | By hand | Program |
| --- | --- | --- |
| Loading of W1: 6.956 A of 73 A | 9.53 % | 9.5 % |
| Voltage drop to X1 | 0.0446 % | 0.0447 % |
| Losses of W1: 2.57 W of 4 kW | 0.064 % | 0.06 % |
| Ik3 max / min at B1, Sk / (√3 Un) | 13.912 / 6.956 kA | 13.912 / 6.956 kA |
| Ik2 min at B1 | 6.024 kA | 6.024 kA |
| Ik3 max / min at X1 | 9.69 / 5.46 kA | 9.676 / 5.457 kA |
| Ik1 max / min at X1 | 6.57 / 3.86 kA | 6.558 / 3.855 kA |

The difference of 0.2 % at most is the temperature factor (0.004 per K by hand). L-04, L-05, L-06, P-01 and P-02 fail for W1 and X1, as there is no breaker in the project. L-01 to L-03, V-01, V-04, E-02, E-03 and E-20 pass, and E-21 warns (PEN conductor in TN-S).

### Variants: each source taken out, each closed switch opened, each changeover moved (182, at most 24 switches for each project, balanced power flow)

No element with a supply moves. In the parts without one: V-04 passed to not checked (119), E-10 warning to not checked (23), E-13 warning to not checked (2), E-15 passed to not checked (1: `cov_neutral_currents` B24 without G4), E-22 passed to not checked (2: B23 and B24 there). Boards behind an open LV switch with a supply on the HV side keep their verdicts, for example A1-B1 of the sample: Uf = 2990 V, failed.
None of these projects has a part with inverters only, so C151 moves nothing there.

### `cov_generator_supply`, in a trial merge with `03e906f` (six runs)

This project came to the base branch after this work started, and has a part that only a solar inverter feeds (Q21, W21, X21). Only that part moves:

| Element | What | Before | After |
| --- | --- | --- | --- |
| W21 | L-05, L-06 | Failed | Not checked, the fault current of a solar inverter is not calculated |
| W21, X21, Q21 | L-04, L-09, P-01, P-02, P-03 | Not checked | Not checked, only the reason moves |
| Q21, W21 and their nodes | Vn | 0.415 kV, made up | Not shown |
| W21, X21 | Basis of the disconnection time | No earthing system, TN times, final circuit | Nominal voltage unknown: maximum disconnection time |

Its test `test_busbar_in_a_part_with_solar_only` (C153) passes now. As a strict expected failure it is reported as failed until the mark is taken away in the merge. The variants of this project were not compared.

### All rules in a part without a supply

| Rule | Reads | Verdict now |
| --- | --- | --- |
| L-02, L-03, L-07, T-01, V-01 | Load flow | Not checked (C147) |
| L-05, L-06, L-08, L-09, T-02, P-01, P-02, P-03, V-02, E-17 | Fault current | Not checked (C150), with a reason of its own where only inverters feed the part (C151). P-03 of an open breaker with a supply on its load side is checked |
| L-04 | Device above, overload values, fault current | Not checked. With a known breaker above, the overload part can fail |
| T-03, V-03, E-18 | Device above, starting or inrush current | Not checked. Checked if a breaker above is known |
| V-04 | Poles of the device above | Not checked (C152). Checked if a breaker above is known |
| E-10 | RCD above | Not checked (C152) |
| E-13 | RCD and rated current of the breaker above | Not checked (C152). Not in the list if no breaker above is known |
| E-15, E-22 | Voltages of an HV earth fault | Checked if an HV earth fault with a supply belongs to the board, else not checked (C152) |
| E-14 | Rise of the earth potential at an HV node | Not in the list, as there is no fault current |
| E-28 | Earth fault current of 0 | Not in the list, as the current is not known |
| P-04, P-05 | Selectivity | Not in the list. An open breaker with a supply on one side is checked with the current there |
| V-05 to V-08 | Phases of the circuits | Do not apply without a supply |
| V-09, V-10 | Load of a generator | Do not apply, as there is no generator in service |
| L-01 | Entered current rating | Checked |
| E-01 to E-06, E-08, E-12, E-19, E-20, E-23 to E-25, E-27, E-29, E-30 | Entered data and drawn connections | Checked. E-27 is about open switches |
| E-11 | Un, network capacitance, RA (IT) | Checked, no supply needed |
| E-21 | Conductor and earthing system | Not checked where the system is not known for want of a supply (`edge/islanded` W2), else checked. Changed in the merge, with the approval of the owner |
| E-26 | Incoming line of a TT board fed from TN | Not in the list, as the incoming line is not known |

If no part of a project has a supply, the app stops with the message as before.

### Tests

| Check | Result |
| --- | --- |
| Engine tests | 2931 pass, 24 expected failures, 17 skipped (symbol drawings, as `rsvg-convert` is not installed here). New: `test_parts_without_voltage.py`, `test_rules_above_without_supply.py`, and cases with inverters in `test_no_fault_current_without_supply.py` |
| Services, earthing validation | 738 pass, 2 skipped. 4 fail, which compare with the baseline: `cov_multisheet` (also its report text), `edge/islanded`, `edge/unconnected` |
| Baseline and baseline wording | 78 pass, 3 fail: the same three projects |
| `npm run check` | Format, boundaries, licences, tools, types, app tests (100) and build pass. The step for the EngineeringUI tests fails, as the pinned browser is not installed. With the Chromium of the machine they pass (327) |
| End to end tests | 48 pass, with the Chromium of the machine. The 2 tests of label widths (`labels.spec.ts`) fail, as recorded for C150 above; no drawing code changed |

Not run: Storybook build, Sphinx build, sidecar build, `cargo check`, checks on Windows, the app by hand.

## 2026-12-30: corrections found with the generator project, C154 and C156 to C158 (branch `claude/c154-c158-generic-corrections`)

One general rule for each, in place of special cases. All values, verdicts, reasons and messages at full precision, 26 projects, six runs each, against `03e906f9`.
The owner approved the new values on 2026-12-30, and the baseline is updated.

### Moves

| Item | Project | Move | Judgement |
| --- | --- | --- | --- |
| C157, load profile | `cov_generation`, `cov_static_generation`, `cov_generator_supply`, `edge__missing_loadprofile` | The report is written. No value or verdict moves | Right. The report names the profile that the time series used |
| C154, release switched off | `cov_generator_supply` | L-05 of W1, W3, W4, W5, W13 and L-06 of W3, W4, W5, W13: *Not checked* to passed | Right. The short-time release of Q3 trips from 2.4 kA, and the fault is 5.1 kA. For W5 in L-05 the let-through energy of 2.03e6 A²s is below the 33.9e6 A²s of the protective conductor |
| C154 | `cov_generator_supply` | P-01 of W3, W4, W5, W13 and P-02 of X3, X4, X13: failed to passed. Disconnection time: none to 0.14 s, and 0.2 s for W5 | Right, as above |
| C154 | `cov_generator_supply` | No earth fault selectivity of Q1 to Q8, Q12, Q13, and no empty earth fault curve of Q1 to Q5, Q12, Q13 | Right. There is no earth fault release that is on |
| C156, changeover switch | `cov_advanced`, balanced | X10, on the way that is not selected: *no protective device* in place of Q4, time limit 0.4 to 5 s | Right. It has no supply |
| C156 | `cov_advanced`, balanced with diversity | G1 0.0283 + j0.0037 to 0.0293 + j0.0044 MVA | Right. Diversity took 20 % off a load of 6 kVA without a supply: 1.0 kW and 0.6 kvar by hand |
| C156 | `cov_earth_topology` | At T5 and T6 the limit of UE 478 to 76.1 V, as no device clears the fault there: 0.001 to 5 s. Ik min of Q7 0.498 to 1.301 kA | Right. Q7 does not feed T5 and T6 with the switch in position 2 |
| C156 | `cov_earth_topology` | W8: P-01 and L-06 failed to passed, L-09 *Not checked* to passed, disconnection time none to 0.01 s. W9: L-04 *Not checked* to failed, L-05, L-06 and P-01 passed to failed, L-09 passed to no result. Q8: P-04 failed to no result | Right. W9 is fed by T6 without a breaker, and W8 ends behind Q7 |
| C156 | `cov_generator_supply` | Q41: P-03 failed to passed, P-04 failed to no result | Right. Q41 has a supply on one side only |
| C156 | `circuit_phases` | W5 and X5 *cleared by Q6* to *cleared by Q5*. The reason of L-04 of W5 names Q5 only | Right. Q6 is on the way that is not selected |
| C158, cable without armour | None | Stored cables stay as they are | A new library cable of 4 x 2.5 mm² copper has R0 = 4 R1, by hand R1 + 3 RPE with an equal core |

### Tests

| Check | Result |
| --- | --- |
| Engine tests | 2950 pass, 26 expected failures. The marks of C154, C156 and C157 are gone |
| Services | 530 pass, 2 skipped, 3 fail: the comparison of `cov_advanced`, `cov_earth_topology`, `cov_generator_supply` with the baseline |
| Baseline | 69 pass, 7 fail: the values of the six projects above that are in the baseline, and the wording of `cov_earth_topology` |
| `pixi run headless sample_files/sample.gepro` | Runs to the end |
| Frontend checks | Format, boundaries, licences, types and build pass. App 100 tests, EngineeringUI 327 tests, the latter with the Chromium of the container (1243, the project asks for 1254) and Node 22 in place of 24 |
| End to end tests, same Chromium | 48 pass, 2 fail (`labels.spec.ts`, labels wider than their boxes). The same two fail with the same labels on `03e906f9`, probably from the fonts of the container |

- Not run: Storybook and Sphinx build, sidecar build, `cargo check`, Windows, the app by hand. The comparison of drawings with the baseline was skipped, as the fonts of this container differ. Against `03e906f9` in the same container, no drawing moves.
- In the merge with C152: E-13 was *Not checked* in two variants (`cov_earth_topology` X4 without G4, `circuit_phases` X5 with Q5 open), as a breaker on the way that is not selected gave the rated current. With C156 no breaker is known there, and E-13 is not in the list, as in all parts without a supply. The tests are changed.
- Trials without a change of the code: an earth fault cleared by the earliest release that is on (C163), and *In service* for all elements (C160).

## 2026-12-30: one answer for C160, C161, C164 and C163 (branch `claude/c160-c164-one-answer`)

All values, verdicts, reasons and messages at full precision, 26 projects, six runs each, before and after each item. The owner approved the moves on 2026-12-30, and the baseline is updated.
27 of the 156 runs stop before and after in the same way, as in the baseline (`cov_xward`, `cov_trafo3w`, `cov_impedance`, `edge__empty`, and `cov_advanced` unbalanced).

### Moves

| Item | Project | Move | Judgement |
| --- | --- | --- | --- |
| C160, out of service | `cov_generation` | The network checks of the report list *Out of service: X4.*, and the graph shows it. No value, verdict or reason moves | Right. *In service* of X4 is off |
| C161, laying method | None | Stored cables stay as they are | See the table of ratings below |
| C164, changeover switch | `cov_earth_topology` (node 12), `circuit_phases` (node 10) | The node at the common terminal of the changeover switch now shows U1 = 239.6 V, limit 1439.6 V. No verdict moves | Right. The switch is in the substation. By hand U0 = 415/√3 = 239.6 V and the limit U0 + 1200 V. The HV side gives no voltage to add |
| C163, first release | `cov_earth_cases` X3, `cov_earth_faults` W1 and X1, `cov_earthing` W2 and X1, `cov_generator_supply` W9 and X9 | Disconnection time 0.04 to 0.01 s. No verdict moves | Right. All have an RCBO C16 or C20 and a fault above 10 In, for example 523 A above 160 A ([ADR 0097](../decisions/0097-first-release-clears-an-earth-fault.md)) |

No verdict moves in any project, so none goes from failed or *Not checked* to passed.

### C160 by a small network

A load behind an impedance or inductance that is out of service has no supply: no phases, no device above, no load flow result, and the rules say so. A load out of service is checked at its place as before (V-01, V-11, P-02).

### C161: laying methods of the library

A cable keeps its method if the library names it, else it gets the first one. So the method that the user chose stays wherever it suits the cable. If it does not suit, its rating would be wrong, and the new method is in the properties.
Before, every cable of the library kept the method that was there, D2 for a new cable.

| Category | Before | Now | Other methods that are kept | Example, three loaded | Rating before | Rating now |
| --- | --- | --- | --- | --- | --- | --- |
| Cu PVC - In conduit | D2 | B1 | A1 | 2.5 mm² | 24 A | 21 A |
| Cu XLPE - Unarmoured, Wire armoured, Strip armoured | D2 | D2 | D1, C, E, B2, A2 | 70 mm² | 188 A | 188 A |
| Al XLPE - Unarmoured, Wire armoured, Strip armoured | D2 | D2 | D1, C, E, B2, A2 | 70 mm² | 144 A | 144 A |
| Cu XLPE - Single core | D2 | F, trefoil | G | 400 mm² | None | 823 A |
| Al XLPE - Single core | D2 | F, trefoil | G | 400 mm² | None | 663 A |

- F: trefoil has a lower rating than flat for all sizes, so it is the default. Copper 400, 500, 630 mm²: 823, 946, 1088 A in trefoil and 868, 998, 1151 A flat. Aluminium: 663, 770, 899 A and 694, 806, 942 A. With the factor of 0.98 of one flat circuit on a tray, 851 A is still above 823 A.
- B1 has a rating for all sizes from 1.5 to 25 mm², with two and three loaded conductors. F has one for all single-core cables.
- D2 has none for five small aluminium sizes (unarmoured 4, 6, 10 mm², wire armoured 6, 10 mm²). These name D1 first and not D2 (C167, added in the merge): 4 mm², three loaded, 28 A.
- Other library items: the ACSR conductor keeps the type of the line (C168). The fuses, breakers, motors and transformers set all fields that their values depend on, apart from the vector group of three transformer types, which is known (C162).

### C164: E-15 and E-22 by hand

Grid 11 kV (500 MVA, R/X = 0.1, neutral earth 1 Ω), transformer with RE = 2 Ω, a board behind a changeover switch, and a cable to a second board. `tests/engine/test_board_behind_a_changeover_switch.py`.

- Z1 = Z2 = Z0 = 1.1 × 11²/500 = 0.266 Ω. The two earths beside each other have 2 × 1/3 = 0.667 Ω. Ik1 = √3 × 1.1 × 11000/|3 Z1 + 3 × 0.667| = 9.41 kA, and UE = 9.41 kA × 0.667 Ω = 6276 V.

| LV neutral | Value of the board | Before | Now | Behind a breaker |
| --- | --- | --- | --- | --- |
| On RE | U1 = U0 = 240 V, limit 1440 V | E-22 passed (as U2), and E-15 failed with 6276 V | E-22 passed, no E-15 | The same as now |
| On its own earth | U1 = UE + U0 = 6516 V, limit 1440 V | E-22 passed with 240 V | E-22 failed | The same as now |

The second line was on the wrong side. E-19 uses the same nodes, so it now also counts the electrodes on both sides of a closed changeover switch. An impedance or inductance ends the substation now, as a line does.

### Tests

| Check | Result |
| --- | --- |
| Engine tests | 3125 pass, 25 expected failures. `test_registry.py` cannot run as the only file (circular import, the same on `25a870f`), so it ran together with another one |
| Services | 535 pass, 2 skipped, 5 fail: the comparison of `cov_earth_cases`, `cov_earth_faults`, `cov_earth_topology`, `cov_earthing`, `cov_generator_supply` with the baseline, with the moves above only |
| Baseline | 71 pass, 5 fail: the same five projects, with the moves above only. Wording passes |
| `pixi run headless sample_files/sample.gepro` | Runs to the end |
| Frontend checks | Format, boundaries, licences, types and build pass. App 100 tests, EngineeringUI 327 tests, the latter with the Chromium of the container and Node 22 in place of 24. One of the EngineeringUI unit tests failed once while other suites filled the computer, and not in seven repeats. No frontend code is changed |
| End to end tests, same Chromium | 48 pass, 2 fail: labels wider than their boxes in `labels.spec.ts` (`sample.gepro`, `cov_earthing`). The entry above has the same two, probably from the fonts of the container |

- Not run: Storybook and Sphinx build, sidecar build, `cargo check`, Windows, the app by hand. The baseline does not hold the network checks of the report, so the move of C160 is seen only in the comparison above.

### Added in the merge: C170, time above the end of a trip curve

The curve of an MCB ends at its breaking capacity. Above it, the longest time to clear was read as 0.001 s, the shortest time of the curve, in place of 0.01 s.

| What | Before | After | Judgement |
| --- | --- | --- | --- |
| L-05 of 25 lines in 11 projects | Passed | Failed | Right. Each is behind an MCB of 10 kA with a larger fault, where P-03 fails, and the short time is not proven |
| `cov_advanced`, disconnection time of one element | 0.001 s | 0.01 s | Right, the end of the upper curve |

Nothing else moves, in 26 projects.

## 2026-12-30: Smallest fault current of generators, and X2 (ADR 0094 stage 2)

Branch `claude/generator-stage-2`, on `5eea6ce`. The owner approved the moves on 2026-12-30, and the baseline is updated.

### Moves

All results, verdicts, reasons and messages of 26 projects in six runs each (156), before and after, at full precision.

- **20 projects are identical**, among them all without a generator in service, and `cov_earth_topology`.
- **No verdict goes to passed, and none to failed.** 57 go from passed to *Not checked*. The six runs agree.

| Project | From passed to *Not checked* | Judgement |
| --- | --- | --- |
| `cov_generator_supply` | L-06, L-09, P-01: W3 to W9, W13, W44, W45, W52, W54. P-02: X3, X4, X6 to X9, X13, X44, X45, X52, X54 (47) | Right. Only sets feed them, and no lowest current is entered. With 1.4 x In, 9 of them fail (below) |
| `cov_earth_faults` | L-06, L-09: W8, W10. P-01: W8. P-02: X8 (6) | The same, G21 to G23 |
| `cov_earthing` | L-06, L-09, P-01: W7. P-02: X6 (4) | The same, G4 and G5 |

The disconnection time of these lines and loads is *Not known* with the reason, and their nodes have the note *Isc (min) too high, missing data*.

| Project | Smallest fault at the board (kA) | Before | After | Judgement |
| --- | --- | --- | --- | --- |
| `cov_generation` | B1: three phase, L-G, L-L | 14.61, 14.93, 12.66 | 13.91, 13.91, 12.05 | A set beside a grid without its lowest current does not count. Circuits: up to 1.7 % less. No verdict moves |
| `neutral_faults` | B6: three phase, L-G, L-L | 31.36, 36.01, 27.16 | 20.24, 21.43, 17.53 | The same. *Ik min* of Q11 from 0.328 to 0.327 kA |

No largest fault moves. X2 is 0 in all these files, as they are older than the field.

### What each rule does with the smallest fault

| Rule | With the lowest current | Without it, only sets feed the fault | With a grid in service |
| --- | --- | --- | --- |
| L-06, L-09, P-01, P-02 | Calculated with it | Passed becomes *Not checked*, failed stays | Calculated. A set without the value counts as 0 |
| E-14, E-15, E-17, E-22 | The time comes from it | The same | As before |
| L-04 | One set as the only possible source: from the calculated smallest fault. Else from 1.45 Iz | From 1.45 Iz | From 1.45 Iz if a set can feed the line alone, as before |
| E-18 | Does not read a fault current (RA x Ia) | No change | No change |

`cov_generator_supply` with values entered in memory for all sets (the file is not changed):

| Lowest current | X2 | From *Not checked* to passed | From *Not checked* to failed |
| --- | --- | --- | --- |
| 1.4 x In | 0.17 | 38 | 9: L-06 W5, L-09 W52, P-01 W5, W44, W45, W52, P-02 X44, X45, X52 |
| 2.45 x In | 0.1645 | 45 | 2: P-01 W52, P-02 X52 |
| 3 x In | 0.17 | 45 | 2: P-01 W52, P-02 X52 |

These values are for the test only, not data of these sets.

### Hand calculations

`tests/engine/test_generator_faults.py`, `tests/services/test_generator_smallest_faults.py`: three phase, L-L, L-N and L-G at the terminals and at the end of a cable, a small and a large set of the library, two sets, an isolated neutral, the second fault of an IT system,
a set beside a grid with and without its lowest current, and the maker's factors as an upper limit. They agree within the tolerance written in each test.

### Library

All 79 sheets were read again. X2 and the sustained current are added; the values that were there are the same. `tests/engine/test_generator_library.py` compares them with `source/`.

### Tests

| Check | Result |
| --- | --- |
| Engine | 3132 pass, 25 expected failures, 3 fail. Two of the three compared the smallest fault beside a grid with a set at its first current, and one read a disconnection time that is no longer known. The tests now take the current of the study, and enter a lowest current. Both files pass (49 pass, 1 expected failure) |
| Services | 550 pass, 2 skipped, 4 fail: `cov_earth_faults`, `cov_earthing`, `cov_generation`, `cov_generator_supply` against the baseline, with the moves above |
| Baseline | 79 pass, 5 fail: these four and `cov_earth_topology`, there only by the three new fields (report, stored fields, counts). Wording passes |
| `npm run check`, Storybook build | Pass: EngineeringUI 327 tests, app 100, with the Chromium of the container and Node 22 in place of 24. No frontend code is changed |
| End to end tests, same Chromium | 48 pass, 2 fail: the same labels in `labels.spec.ts` as in the entry above |

- Not run: Sphinx build, sidecar build, `cargo check`, Windows, the app by hand. The engine suite was not repeated as a whole after the last change of two test files.

## 2026-12-30: elements with a supply on both sides (ADR 0098 parts 1 and 2; C165, C155, C83; branch `claude/supply-on-both-sides`)

Three commits: one list of the parts of the network (C165), inverters do not decide what is above (part 1), and the fault current of each side (part 2). What was built is in [ADR 0098](../decisions/0098-supply-configurations.md#as-built).

All results, verdicts, reasons and messages of 26 projects in the six kinds of load flow (156 runs, 27 of them end with the same error as before) were compared at full precision before and after each commit.

| Commit | Moves |
| --- | --- |
| C165 | None |
| Part 1 | Only `cov_generator_supply`, the same in all six runs |
| Part 2 | Only `cov_generator_supply`, the same in all six runs |

No network with one supply moves. The lines and transformers in the rings of `neutral_faults` and `cov_neutral_currents` (W1, W10, T1 to T3, T5) are checked from each side now and keep their verdicts: there is no breaker above them.

### Moves in `cov_generator_supply` (approved by the owner 2026-12-30)

| Rule or result | Elements | Before | After | Judgement |
| --- | --- | --- | --- | --- |
| P-03 | Q42, Q53 | Failed | Passed, G46 / G55 named | Right: 25 kA against 1.08 and 1.23 kA. An inverter adds about its rated current |
| P-03 | Q46, Q55 | Failed | Passed, G46 / G55 named | Right: 10 kA against 1.05 and 1.23 kA |
| P-03 | Q1, Q2 | Failed, no load side | Passed | Right: 42 kA against 18.54 and 17.91 kA. Also above the whole earth fault of 25.67 kA |
| P-04 | Q42, Q53, Q1, Q2 | Failed | No result | Right: no device lies above, and two incoming breakers are no pair |
| P-04, P-05 | Q44, Q45, Q54 | Failed, against the breaker of the inverter | Passed, warning *Partial* | Right: compared with Q42 (100 A) and Q53 (125 A). They hold up to 0.64 kA and 1.0 kA, their magnetic release, and the largest fault is 1.05 and 1.23 kA |
| L-04 | W43 | Not checked | Passed | Right: In 100 A up to Iz 144 A. At 209 A (1.45 Iz) Q42 trips in 380 s, the cable withstands 1000 s. At 0.72 kA 15.6 s against 84 s, from 1.15 kA on 0.01 s against 33 s |
| L-04 | W1 | Not checked | Passed | Right: Iz 1630 A, In 1600 A and 800 A. Q1 trips at 2.39 kA in 314 s against 3500 s, at 25.7 kA in 0.5 s against 30 s. Q2 is faster everywhere |
| L-06 | W43, W1 | Failed | Not checked, *Ik lowest* of the set is missing | Right: no value is wrong, one is missing |
| P-01 | W1 | Failed, no load end | Not checked, same reason | Right |
| L-09 | W43, W1 | Not checked | Not checked, reason *Ik lowest* | Right |
| L-04 | W21, fed by an inverter only | Not checked | Not checked, other reason | Right |
| V-04 | X21, fed by an inverter only | Passed | Not checked | Right: which device is above is not known |
| *Ik max* | Q1, Q2 | 25.67, 25.20 kA | 18.54, 17.91 kA | Right: the current through the device |
| P-03 | Q44, Q45, Q54 | Passed | Passed, G46 / G55 named | Right |
| Text and time basis of the disconnection | W1, W21, W43, X21 | | | *No protective device upstream* at W21 and X21 could say that there is no supply |

### Hand calculations

`tests/engine/test_supply_on_both_sides.py`, with impedances and sequence networks written out: two sources on one board, two equal transformers in parallel, a line fed from both ends, a ring on one source, a grid with solar on a board behind it, a bus coupler, and a circuit directly below two incoming breakers.
The three phase currents agree to 1e-5 (1e-4 with a line, the rounding of the temperature factor). The largest earth fault of a side is never below the exact value. The formula was also compared with 300,000 random pairs of sources: the exact value reaches 99.5 % of it at most, and up to 8.2 times the value with the device open.

### Time

| Project | Elements concerned | Analysis and rules before | After |
| --- | --- | --- | --- |
| `cov_generator_supply` | 3 | 2.2 s | 4.5 s |
| `neutral_faults` | 4 | 1.5 s | 4.6 s |
| `cov_neutral_currents` | 3 | 2.3 s | 4.0 s |
| Others | 0 | | No change |

### Tests

* `pixi run -e test test`, in five parallel parts. Without `tests/test_baseline.py`: 3929 passed, 24 expected failures, 2 skipped, 1 failed (`test_analysis_baseline.py`, `cov_generator_supply`, the moves above).
* `tests/test_baseline.py`: 70 passed, 6 failed. The owner approved the moves on 2026-12-30, and `tests/baseline/` was updated with them. The number in the matrix warning is left out of the stored text, as it is rounding noise:

| Project | What moves in the baseline | Judgement |
| --- | --- | --- |
| `cov_generator_supply` (values and wording) | The moves above | Above |
| `cov_generation`, `cov_static_generation` | `topology.json` only: the inverters are no sources any more, but lie below the grid. No result or verdict | Part 1 |
| `cov_earth_topology` | `topology.json` only: the changeover switch K1 has its load side at the common terminal. Before, the sides were exchanged. No result or verdict | Right |
| `cov_neutral_currents` | `topology.json`: the 0.415 kV side of T2 and T3 (in a ring) is a source side too. `status.json`: a numpy/scipy warning about an ill-conditioned matrix, twice. No result or verdict | See below |

The warning comes from the fault calculation with T2 or T3 cut open: the free 11 kV end at the delta winding has no path for a zero sequence current. Only this node is concerned, and its largest earth fault is taken from the formula of ADR 0098. The currents at the other nodes agree to 1e-15 with those of the calculation with W10 open, which is the same network there and gives no warning.

* `npm run check`: format, boundaries, licences, tools, type check and the application tests pass. The browser tests of EngineeringUI (327) and the build pass when run on their own, with the Chromium of the container, as the pinned version is not installed.
* `npm run e2e`: 48 passed, 2 failed (`labels.spec.ts`, two label widths). They fail with the same values without this change.
* Not run: `npm run build-storybook`, the sidecar bundle and the packaged application (no frontend or packaging file changed), a build of the user manual.

## 2026-12-30: results that could be wrong (ADR 0099; C169, C40, C101, C96, C36 to C38, C99, C125, C86, C108, C162; branch `claude/results-that-can-be-wrong`)

What was built is in [ADR 0099](../decisions/0099-results-that-could-be-wrong.md). The owner approved the moves on 2026-12-31, and `tests/baseline/` was updated with them. The failures under *Tests* are from before this update.

All results, verdicts, reasons and messages of 26 projects in the six kinds of load flow (156 runs) were compared at full precision before and after each item.

### Moves

| Item | Project | Before | After | Judgement |
| --- | --- | --- | --- | --- |
| C169 | None | | | No project has an earth fault release or RCD above two circuits of an IT system |
| C40 | `cov_earth_cases`, smallest faults behind W1 and W8 (XLPE, 70/200 to 90/250 °C) | B2: 4.338, 3.756, 3.545 kA (3ph, L-L, L-G). B6: 3.957, 3.427, 2.918 kA | 4.320, 3.741, 3.431 kA. 3.928, 3.401, 2.789 kA | Right: hotter cable, smaller fault. At most 4.4 % |
| C40 | `cov_earth_cases`, L-G at B1 | 4.778 kA | 4.788 kA | Right, by hand below |
| C40 | `cov_earth_cases`, X2 *Disconnection time* | 66.55 s | 66.66 s | Right. The verdict stays |
| C40 | `cov_earth_cases`, Q4 *Both may trip L-G* | 39.4 to 43.8 A | 39.3 to 43.8 A | Right: starts at the smallest fault |
| C40 | `cov_earth_cases`, voltage drop at B2, B6 | 0.0125, 0.0154 % | 0.0128, 0.0157 % | Right |
| C101 | None | | | No project has an isolated neutral beside an earthed source |
| C96 | `cov_generator_supply`, Is of Q3 and Q4 | 10.20 kA | 2.59 kA | Right, by hand below. *Not selective* and P-04 failed stay |
| C96 | 11 projects, Is of other devices | | | At most 1.1e-5 of the value: the limit is found more exactly |
| C36 | `cov_advanced`, three unbalanced runs | Error of the program | Results of the balanced run, message names X5 | The 63 verdicts are those of the balanced run |
| C36 | `cov_impedance`, `cov_trafo3w`, `cov_xward`, all six runs | Error of the program | The analysis stops with a message that names Z1 and L2, T1, X1 | Right |
| C37 | `cov_generator_supply`, both time series | | Message: the tap changer of T11 is not simulated | Right |
| C86, C108, C162 | None | | | Projects do not read the library again |

No verdict and no reason moves in a run that had results before, so none moves to *passed*.

### Projects that stopped with an error of the program

| Project | Runs | Error before | Now |
| --- | --- | --- | --- |
| `cov_advanced` | 3 unbalanced | `LoadflowNotConverged` | Results, with a message |
| `cov_impedance` | 6 | `KeyError: 'gf0_pu'` | Message. Results without the line to ground short circuit |
| `cov_trafo3w` | 6 | `AttributeError`, `NotImplementedError` | The same |
| `cov_xward` | 6 | `FloatingPointError` | The same |

`edge/empty` still stops with its message, as it has no source.

### Hand calculations

- **C169:** `test_second_fault_below_one_device.py`, 14 cases. 10 of them fail with the code before: an RCD above two circuits passed.
- **C40:** `test_line_data.py` (the temperatures, the migration, values that stay) and `test_returnpath.py` (resistance of the screen at 90 °C).
- **C40, L-G at B1.** The fault current goes to earth through RB (0.5 Ω) and, beside it, through the screen of W1 and the earths behind it, about 1.68 + j1.33 Ω before and 1.78 + j1.33 Ω after.
  With the source (j1.21 Ω) the total is 1.328 Ω before and 1.325 Ω after, so 4.78 and 4.79 kA. The hotter screen takes less of the current, and with it goes a part of the reactance.
- **C101:** `test_isolated_neutral_beside_an_earthed_source.py`, 14 cases with sequence networks. 12 fail with the code before. Two equal transformers, one earthed: 38.05 kA, before 49.42 kA.
- **C96:** C40 breaker below a gG 125 A fuse, 9 kA: the curves cross at 397.3 A. Is is 397.3 A, before 2144.7 A.
  Q3 (630 A) needs up to 30 s until about 2.65 kA. The incoming breakers (800 A) can trip in 0.35 s from 2.592 kA on, so Is is 2.592 kA. The steps of 5 % passed over this range.
- **C36 to C38, C99, C125:** `test_calculations_without_a_result.py`: each message with its elements, and the results with the line to ground short circuit switched off.
- **C86, C108, C162:** `test_library_data.py`: no item of 110 kV or more, the number of items left, and a saved project with each kind of removed item keeps all its values.

### Library items taken out

| Table | Items |
| --- | --- |
| `transformer.csv` (8) | 25, 40 and 63 MVA 110/10 kV and 110/20 kV; 100 MVA 220/110 kV; 160 MVA 380/110 kV |
| `transformer3w.csv` (2, all) | 63/25/38 MVA 110/10/10 kV and 110/20/10 kV |
| `line.csv`, cables (4) | N2XS(FL)2Y 64/110 kV, 120, 185, 240 and 300 mm² |
| `line.csv`, overhead 110 kV (10) | 48, 70, 94, 122, 149, 184, 243, 305, 490 and 679 mm² |
| `line.csv`, overhead 220 and 380 kV (4) | 490 and 679 mm² each |

The highest voltage left is 33 kV; there were no items between 33 and 110 kV. The files `source/*.ods` were not changed, so some of these rows are still there.

### Tests

* `tests/engine`, in four parallel parts: 3224 passed, 24 expected failures, 2 failed. Both named library items of 110 kV; they were corrected and pass.
* `tests/services`, in two parts: 541 passed, 2 skipped, 13 failed: `test_analysis_baseline.py` (10) and `test_analysis_reports.py` (3), all compared with the stored baseline.
* `tests/test_*.py` (baseline): 67 passed, 17 failed. Each failure was read. They are the moves above, and in the report of at least 9 projects the general notes that the messages replace (wording only).
* `npm run check`: its parts pass (format, boundaries, licences, tools, types, 99 application tests, build). The 327 browser tests of EngineeringUI pass with the Chromium of the container, as the pinned version is not installed.
* `npm run build-storybook` passes. `npm run e2e`: 50 passed.
* Not run: the sidecar bundle, the packaged application and a build of the user manual.

## 2026-12-31: the `earthing` library as a dependency (ADR 0100, branch `claude/earthing-library-3`)

`earthing` 3.0.0 from PyPI replaces the copy in `gelectrical/vendor/`. No sample or test project has an earthing layout, so no stored result can move by it.
The values below are from 32 designs written for this comparison, run with the code before and after: resistance matrix, shares and current densities of the electrodes, the three maps, touch voltage of the outlines, and voltages along a line.

**The library alone:** all values agree to 2.3e-12 of the largest value, and the number of elements is the same in each design.

### Moves by the shortest piece (100 Ohm.m, top 0.5 m deep)

*Settled* is an independent calculation with charge on rings around the pipe, without end faces; the end faces take off another 0.2 to 2.4 %. It agrees with Smythe's formula for a cylinder as long as wide.

| Pipe | Before | Now | Settled | Highest density for 100 A, before and now |
| --- | --- | --- | --- | --- |
| 2 m, 500 mm | 18.066 Ohm (+3.4 %) | 17.540 Ohm (+0.4 %) | 17.464 | 99 and 52 A/m² |
| 1 m, 200 mm | 36.103 (-0.5 %) | 36.522 (+0.6 %) | 36.301 | 376 and 259 |
| 0.5 m, 100 mm | 69.385 (-0.4 %) | 70.098 (+0.7 %) | 69.641 | 1455 and 1013 |
| 0.5 m, 200 mm | 51.305 (-1.2 %) | 52.416 (+1.0 %) | 51.917 | 1144 and 415 |
| 0.3 m, 100 mm | 91.189 (+0.2 %) | 91.294 (+0.3 %) | 91.033 | 3413 and 1519 |
| 1 m, 1000 mm | 15.831 (-10.6 %) | 17.959 (+1.4 %) | 17.715 | 205 and 32 |
| 3 m, 100 mm, 0.04 m entered | 21.896 (-0.2 %) | 21.941 (0.0 %) | 21.941 | 497 and 283 |

| Strip at 0.5 m | Before | Now | Settled (plate of small discs) |
| --- | --- | --- | --- |
| 1 m, 500 mm | 37.220 (+0.6 %) | 36.606 (-1.1 %) | 37.013 |
| 0.5 m, 500 mm | 47.396 (-6.9 %) | 50.790 (-0.2 %) | 50.896 |

The highest touch voltage of these pipes moves by -3 % to +16 %, the highest step voltage by -23 % to -1 %.
In three pipes and one strip the resistance before was slightly nearer, as two errors cancelled. The highest density was wrong in all of them, because the elements had only 40 to 70 % of the surface.

### Moves by the voltage of isolated metal

| Design | Metal, before / now / settled | Highest touch voltage |
| --- | --- | --- |
| Mesh and rod, fence | 241.07 / 241.27 / 241.27 V | 87.39, now 87.19 V |
| Mesh and rod, equipment | 194.25 / 194.04 / 194.04 V | 39.24, now 39.45 V |
| The same with phase angles, fence | 216.18 / 216.35 / 216.35 V | 208.42, now 208.36 V |
| The same with phase angles, equipment | 212.35 / 212.97 / 212.97 V | 95.13, now 93.81 V |
| Mesh 30 m x 30 m with rods, fence | 1155.92 / 1156.20 / 1156.20 V | 258.70, now 258.98 V |
| Three networks, fence | 134.05 / 134.17 / 134.17 V | 56.40, now 56.28 V |
| Three networks, equipment | 118.85 / 118.81 / 118.81 V | 24.70, now 24.74 V |

### Checks of the library

- Its own test file, from the source package: 112 passed.
- The 217 cases of `tests/earthing_validation/` with 3.0.0, before they were deleted: 216 passed with its defaults. The other one, touch voltage at the mesh centre of IEEE 80 example 3, is 10.4 % low with lines (limit 10 %).
  The copy gives the same with lines (465.24 V, 3.0.0 465.26 V, published 519.4 V). With discs, as before, all numerical cases pass.

### Application

- Sidecar built on Linux: 545 MB, no file of Matplotlib, `--check-imports` passes. A layout was calculated and a touch voltage map drawn in the frozen backend. `sidecar-smoke`: ready 0.44 and 0.46 s, OK.
- Backend start in the development environment: 0.33 s before and after. `import pandapower`: 1.0 s, now 1.2 to 1.3 s, as it loads Matplotlib.

### Tests

- `tests/engine`, in two parts: 3236 passed, 24 expected failures. `tests/test_*.py` (baseline): 84 passed, no stored result moves.
- `tests/services`, in two parts: 551 passed, 2 skipped, 4 failed: `test_analysis_baseline.py` for `cov_impedance`, `cov_trafo3w` and `cov_xward`, and `test_analysis_reports.py` for `cov_impedance`.
  The same four fail without this change: they expect an analysis that stops with an error, and it finishes since ADR 0099.
- `modern/e2e/earthing-design.spec.ts`: 4 passed, with the Chromium of the container. `pixi run headless sample_files/sample.gepro` passes.
- Not run: `npm run check`, the other browser tests, Storybook and `cargo check` (no change there), Windows and macOS, the packaged desktop application.

## 2026-12-31 — Code simplified, step 3 of the current order (branch `claude/simplify-step-3`)

*Current.* No result, verdict, reason, message or stored value moves. `tests/baseline/` is not touched.

### How it was compared

All 25 projects of `sample_files/` and `tests/` ran before and after in all six runs (balanced or unbalanced; power flow, with diversity, time series).
The 546 files hold every value at full precision: element and node results, corrections of the earth fault runs, verdicts with reasons and messages, curves and
coordination graphs, the reports, the saved project and the renumbered references. **All are identical, also in the last digit.** One difference is wanted:
the lists of element codes of the rules no longer name `element_async_motor`, which no project can contain.

Beside this, old and new code were compared directly:

| Part | Cases | Difference |
| --- | --- | --- |
| *Line (IEC Cable)* and *Line (Custom Geometry)*: 144,000 changes of inputs in sequence, with the values of all fields, which of them are in use, and the unrounded short circuit values | 144,000 | None |
| New element of each of the 32 types: fields with all their attributes, symbol, text, ports, nodes | 32 | None |
| Let-through view of the library devices | 2448 | None |
| Protection curves of the library, trip times and currents | 7485 | None |

The comparison found two mistakes of this work before they were committed: an assembly got a node of the network, and *Return conductor* of a line could not be edited.

### Size

Engine code (`gelectrical/` and `modern/backend/`, without the earthing library copy): lines without comments and blank lines 42,254 before and 40,320 after; without docstrings 34,941 and 33,107;
all lines 56,170 and 53,914.

### Tests

- All pytest suites in four parallel parts: 3842 passed, 24 expected failures, 2 skipped, 5 failed. The five are in `test_returnpath.py`: its stand-in for an
  element lacked the new method `is_in_service`. Corrected; the 64 tests of the file pass.
- `npm run check`: its parts pass (format, boundaries, licences, tools, types, 99 application tests, build), and the 327 browser tests of EngineeringUI with the
  Chromium of the container, as the pinned version is not installed. No file of the frontend changed.
- `npm run e2e`: 48 passed, 2 failed (`labels.spec.ts`, label widths). The commit before this work fails the same two with the same values on this machine.
- Every module of the engine and the backend can be imported. The sidecar specification collects them by itself and names no removed module.
- Each commit of the second half was also compared alone on four projects (84 files each): no difference. The full comparison ran on the first half and on the end state.
- Not run: the sidecar bundle, the packaged application, a build of the user manual.

## 2026-12-31 — Earthing library 3.1.0 and soil in two layers (branch `claude/earthing-two-layers`)

*Current.* [ADR 0102](../decisions/0102-earthing-soil-in-two-layers.md). No result of an existing project moves. `tests/baseline/` is not touched.

### Before and after

| Compared | Result |
| --- | --- |
| Library 3.0.0 and 3.1.0, 12 layouts with uniform soil: resistances, currents, densities, limits, maps, voltages along a line | 1212 arrays, all identical bit by bit |
| The same 12 layouts before and after all changes | 1212 arrays, all identical bit by bit |
| Baseline capture of the 24 projects of `sample_files/` and `tests/projects/` | 1034 of 1035 files identical byte by byte. The other one records the checksum of `pixi.lock` |
| Report of a layout with uniform soil | Identical except the time of creation |

No project in the repository contains an earthing layout, so the layouts were built by a script. The comparison needs the same number of threads: another number moves last digits, with the old code as well.

### Two layers against an independent calculation

A rod is calculated without images and without the library: the layers are matched for each wave number, the result is integrated numerically, and the rod is solved with rings of its own.

| Rod | Upper / lower layer, depth | GElectrical | Independent |
| --- | --- | ---: | ---: |
| 3 m | 100 / 20 Ω·m, 1.5 m | 9.790 Ω | 9.779 Ω |
| 3 m | 100 / 1000 Ω·m, 1.5 m | 73.79 Ω | 73.84 Ω |
| 6 m | 103 / 462 Ω·m, 3.14 m | 33.512 Ω | 33.512 Ω |
| 3 m, upper layer only | 100 / 20 Ω·m, 5 m | 30.28 Ω | 30.25 Ω |
| Top at 3 m, lower layer only | 50 / 500 Ω·m, 2 m | 144.94 Ω | 144.66 Ω |

All cases agree within 0.2 %; the surface potential 1, 5 and 30 m from a source in either layer within 0.3 %. The formula of Chow, Elsherbiny and Salama (1996)
for a rod in two layers agrees within 10 %, which is the accuracy of the formula in these cases.

- Grid of 20 m x 20 m with four rods of 6 m: 2.123 Ω in uniform soil of 103 Ω·m, 5.301 Ω with 103 / 462 Ω·m and 3.14 m, as in the approved design (2.12 and 5.30 Ω).
- Equal layers give the uniform result within 0.1 %.
- Upper layer 900 m deep: 2.141 Ω. The rest above 2.123 Ω is ρ ln(1/(1−K)) / (2πh), as expected for a distant boundary.
- Upper layer 0.1 m thin: 9.28 Ω, against 9.52 Ω in uniform soil of 462 Ω·m.
- Not found: a published example of a whole grid in two layers with all its inputs. The grid is therefore checked only by the limits above and by the rods.

### Tests

- Python: engine 3243 passed, 18 skipped, 24 expected failures; services 559 passed, 2 skipped; baseline and the other project suites 84 passed.
- `npm run check` in its parts: format, boundaries, licences, tools, types and build pass; 337 tests of EngineeringUI and 100 of the application pass. Storybook builds.
- Browser tests: 49 passed, 2 failed (`labels.spec.ts`, label widths). The commit before this work fails the same two with the same values on this machine.
- `bundle-backend` and `sidecar-smoke` pass on Linux. The sidecar contains no file of Matplotlib.
- Looked at in the browser in both themes: soil fields, section, 3D view and current density. The new browser test chooses the soil and enters the values with the keyboard.
- Not run: Windows, macOS, `cargo check` (no change there), the packaged desktop window.

## 2026-12-31 — Soil measurements and table field (branch `claude/earthing-measurements`)

*Current.* [ADR 0103](../decisions/0103-earthing-soil-measurements.md). No result of an existing project moves: the readings are new data, and only
*Use these layers* changes the soil of a layout. `tests/baseline/` is not touched.

### Fit against an independent calculation

Readings come from an own series of images (Tagg), without the library.

| Check | Result |
| --- | --- |
| Curve of the library against the own series, four soils, both signs of the contrast | Within 0.0084 % |
| Fit of exact readings, 1 to 32 m: 100/450/3 m, 400/80/3 m, 50/1000/2 m, 1000/200/5 m | Each value within 0.5 % |
| The same with noise of up to 3 % (100/450/3 m and 400/80/3 m) | Each value within 25 % |
| Example of the approved design (16.4, 9.2, 5.95, 4.35, 3.1, 1.94 Ω at 1 to 32 m) | 103.1 / 461.7 Ω·m, 3.14 m, largest difference 1.9 %, as in the design |

### Published examples

| Readings | Source of the result | Published | GElectrical |
| --- | --- | --- | --- |
| Field readings of Dawalibi and Blattner (1984) | Pereira, Alves, Marinho, Revista de Engenharia e Tecnologia 10 (2018) no. 1 | 371.83 / 145.04 Ω·m, 2.70 m; with their second method 347.12 / 143.74 Ω·m, 2.88 m | 372.4 / 145.5 Ω·m, 2.70 m; largest difference 5.6 % |
| Case II of He et al. (2013) | the same | 100.01 / 300.01 Ω·m, 5.0 m | 100.0 / 300.0 Ω·m, 5.00 m |
| Calculated readings with noise of 3 to 5 % | Barić, Boras, Glavaš, Technical Gazette 19 (2012) no. 2 | true soil 100 / 200 Ω·m, 10 m | 100.3 / 202.5 Ω·m, 9.94 m; largest difference 5.3 % |

### Where the result is not unique

- Soil of 100 / 1000 Ω·m, 10 m, measured up to 16 m only: a lower layer of 500 Ω·m fits within 2.3 %, one of 10,000 Ω·m within 1.8 %. The curve still rises at the largest spacing.
- Soil of 100 / 1000 Ω·m, 1 m, measured from 4 m on: depths of 0.25 to 2 m fit within 0.5 %. Only depth divided by the resistivity of the upper layer is known.
- 160 random soils with noise: see D6 of the ADR.

### Tests

- Python: engine 3277 passed, 24 expected failures; services 564 passed, 2 skipped; baseline and the other project suites 84 passed.
- The parts of `npm run check`: format, boundaries, licences, tools, types and build pass; 194 unit tests and 174 story tests of EngineeringUI and 102 of the application pass. Storybook builds.
  In one of nine unit test runs, on a machine under full load, one test of `EuiPropertyInspector.spec.ts` failed. Its name was not recorded, and it did not happen again.
- Browser tests: 50 passed, 2 failed (`labels.spec.ts`, label widths), the same two as before this work. The new one enters readings with the keyboard, pastes rows with decimal commas,
  takes back a wrong value, switches all readings, uses the layers and undoes it.
- The browser tests ran with the Chromium of the container, as the pinned version is not installed.
- `bundle-backend` and `sidecar-smoke` pass on Linux. The sidecar contains no file of Matplotlib.
- Looked at in the browser in both themes, also narrow: window, design data, table field, and the section of the report in light.
- Not run: Windows, macOS, `cargo check` (no change there), the packaged desktop window, a screen reader (names, errors and states are checked by the tests only), pasting from a real spreadsheet program.

## 2026-12-31 — Library 3.2.0, current density by soil layer, and review points (branch `claude/earthing-measurements`)

*Current.* [ADR 0100](../decisions/0100-earthing-library-as-a-dependency.md), [ADR 0102](../decisions/0102-earthing-soil-in-two-layers.md),
[ADR 0103](../decisions/0103-earthing-soil-measurements.md). `tests/baseline/` is not touched. Compared at full precision: 19 layouts made by a script, 361 arrays.

- **Library 3.2.0 against 3.1.0**: 14 layouts without plates are bit-identical. Five with plates differ by rounding only (resistance up to 6e-16 relative, others up to 6e-15).
- **Current density**: uniform soil is bit-identical. With two layers each part of an electrode is checked against the limit of its own layer. This moves the result of layouts with two layers,
  which were not released yet; a solution stored before counts as out of date.
- **Other points**: nothing moved. The sign of the difference of a reading is turned: + is above the curve.

Current density in percent of the limit (rod of 20 mm, top at 0.5 m, IS 3043, 1 s):

| Upper / lower layer, depth | Rod, current | Before, whole rod | Now, worst part | Other part |
| --- | --- | ---: | ---: | ---: |
| 450 / 100 Ω·m, 3.0 m | 3 m, 100 A | 149 % | 216 %, lower | 87 % |
| 450 / 100 Ω·m, 3.0 m | 2.8 m, 100 A | 159 % | 285 %, lower | 106 % |
| 1000 / 100 Ω·m, 3.14 m | 3 m, 50 A | 111 % | 184 %, lower | 46 % |
| 103 / 462 Ω·m, 3.14 m | 6 m, 100 A | 75 % | 62 %, upper | 31 % |

A calculation without images agrees within 3 % for these parts. Smaller elements change a part of 0.36 m by 1.7 %, of 3 cm by 4 % and of 3 mm by about 7 %.
Known limit: the end face of a rod is left out, so a part shorter than about the diameter gets a value that is too high.

### Tests

- Python: engine 3289 passed, 24 expected failures; services 564 passed, 2 skipped; baseline and the other project suites 84 passed.
- The parts of `npm run check` pass: format, boundaries, licences, tools, types, build; 196 unit tests and 174 story tests of EngineeringUI, 102 of the application. Storybook builds.
- Browser tests, with the Chromium of the container: 51 passed, 2 failed (`labels.spec.ts`, label widths), the same two as before this work. The new one checks the named worst outline,
  the neutral highest value, the step voltage and the plan beside the results panel.
- `bundle-backend` and `sidecar-smoke` pass on Linux. The sidecar contains no file of Matplotlib.
- Looked at in the browser: plan, 3D view and Design data in light; window and table field in both themes.
- Not run: Windows, macOS, `cargo check` (no change there), the packaged desktop window, a screen reader, pasting from a real spreadsheet program.

### Table scrolling and step voltage in the background

No Python code changed, so no calculated value moves and the Python suites were not run again.

| Layout | Calculate | Touch voltage of the outlines | Step voltage map |
| --- | ---: | ---: | ---: |
| Mesh 20 m x 20 m, 4 rods, uniform soil | 0.15 s | 0.09 s | 0.55 s |
| The same, two layers | 0.28 s | 0.69 s | 3.6 s |
| Mesh 60 m x 60 m, 8 rods, uniform soil | 0.73 s | 0.16 s | 1.3 s |
| The same, two layers | 2.7 s | 0.97 s | 7.2 s |

- Single runs on 4 cores. Nearly all the time is the surface potential: 444 elements, 32,761 points and up to 35 images make about 500 million distances. The voltage differences take 0.005 s.
- Highest step voltage with other spacings of the points, two layers: 20 m site 244.8 V at 0.2 m, 246.6 V at 0.25 m, 257.0 V at 0.5 m; 60 m site 88.4 V at 0.5 m (used there), 84.9 V at 0.25 m.
- Tests: 197 unit tests and 175 story tests of EngineeringUI, 102 of the application; format, boundaries, licences, types, build and Storybook pass. Browser tests: 51 passed, the same 2 of `labels.spec.ts` failed.
- The image test of `EuiPropertyInspector.spec.ts` that failed at times waited a fixed 20 ms for a file. It now waits until the file is read.

### Soil measurements: closer rows, chart follows the window

Layout only; no Python changed, so the Python suites were not run again and no
result moves.

- Rows of the table are 32 px apart (39 px before). At 1440 x 900 the window
  shows 15 of 16 readings in full (10 before).
- The chart takes the height left beside the table: 637 px (320 px before).
  Dragging the window from 841 to 751 px makes the chart 547 px, and larger
  again with the window.
- Shared dialog: a size the user drags is now kept when the content changes;
  before, the next redraw put the old size back.
- EngineeringUI: unit 198 and stories 175 pass; app unit 102 pass; formatting,
  boundaries, types, both builds pass. Browser tests: 52 pass, 2 fail
  (`labels.spec.ts`, label widths; the same two as before this work).

## Instantaneous trip of the electronic Legrand DPX3 breakers (2026-12-31)

*Current.* Library correction ([ADR 0059](../decisions/0059-let-through-data-and-short-circuit-selectivity.md)), and backlog C177 closed as no error.
Sources: Legrand technical sheets F01959EN/03 (DPX3 630) and F01964EN/02 (DPX3 1600).

| Breaker | Ii before | Ii now |
| --- | ---: | ---: |
| DPX3 630, 250 A | 4 kA | 5 kA |
| DPX3 1600, 500 and 630 A | 5 kA | 15 kA |
| DPX3 1600, 800 to 1250 A | 20 kA | 15 kA |
| DPX3 630, 320 to 630 A | 5 kA | 5 kA |
| DPX3 1600, 1600 A | 20 kA | 20 kA |
| DPX3 250 (not confirmed, C180) | 4 kA | 4 kA |

What follows with a short-time delay of 0.5 s, I²t off (Is above a C16 miniature circuit breaker; longest time to clear the current):

| Breaker | Is before | Is now | Time before | Time now |
| --- | ---: | ---: | --- | --- |
| 250 A, DPX3 630 | 3.2 kA | 4 kA | 0.01 s at 5 kA | 0.6 s at 5 kA |
| 500 and 630 A, DPX3 1600 | 4 kA | 10 kA (Icw) | 0.01 s at 8 to 15 kA | 0.6 s at 8 to 15 kA |
| 800 A, DPX3 1600 | 10 kA (Icw) | 10 kA (Icw) | 0.6 s at 20 kA | 0.01 s at 20 kA |
| 1000 and 1250 A, DPX3 1600 | 15 kA (Icw) | 12 kA | 0.6 s at 20 kA | 0.01 s at 20 kA |

Cable check (rule L-04), same delay:

| Breaker, cable withstand for 1 s | Fault | Before | Now |
| --- | ---: | --- | --- |
| 630 A DPX3 1600, 11.28 kA | 5, 8, 10 kA | passed | passed |
| 630 A DPX3 1600, 11.28 kA | 15 kA | passed (wrong) | failed: 0.6 s, the cable withstands 0.566 s |
| 1000 A DPX3 1600, 14.1 kA | 15 kA | passed | passed |
| 1000 A DPX3 1600, 14.1 kA | 20 kA | failed: 0.6 s, the cable withstands 0.497 s | passed |

Existing projects keep their copy of the curve until the device is chosen from the library again.
No project in `sample_files/` or `tests/projects/` has a Legrand breaker. `tests/baseline/` is unchanged.

Tests: engine 3269 passed, 24 expected failures; services 559 passed, 2 skipped; baseline and the other project suites 84 passed.
All results of the projects in `sample_files/` and `tests/projects/` are identical at full precision before and after.
Not run: frontend, sidecar and desktop checks (no change there).

## Delay setting 0 of the electronic Legrand DPX3 breakers, and a message on opening (2026-12-31)

*Current.* [ADR 0059](../decisions/0059-let-through-data-and-short-circuit-selectivity.md), backlog C181.
Sources: Legrand technical sheets F01362EN/07 (DPX3 250), F01959EN/04 (DPX3 630) and F01964EN/02 (DPX3 1600).

With short-time delay 0, between Isd and the instantaneous trip current, the longest time is 0.084 s (0.07 s + 20 %). Before it was 0.01 s.
The shortest time stays at 0.001 s, as no sheet states one. Other settings of the delay and all other library devices are unchanged.

Is does not change. Compared for the 15 electronic DPX3 breakers with delays 0, 0.1, 0.3 and 0.5 s and I²t off and on, above a C16 miniature circuit breaker
and above a Schneider NSX100 TM-D: Is, its method and the lower curve are the same as before in all 120 cases. Some values with delay 0, Ir = In, Isd = 6 Ir, above the C16:

| Breaker | Is before and now |
| --- | ---: |
| DPX3 250, 100 A | 0.54 kA |
| DPX3 250, 250 A | 1.35 kA |
| DPX3 630, 400 A | 2.16 kA |
| DPX3 1600, 630 A | 3.4 kA |
| DPX3 1600, 1000 A | 5.4 kA |
| DPX3 1600, 1600 A | 8.64 kA |

A first version of this change had a shortest time of 0.056 s, which raised these values to 3.2 to 16 kA. It was corrected on the same day before it was merged.

Cable check (rule L-04), delay 0: **no verdict moves**, as the rule takes the let-through chart of the maker below 0.1 s.
The chart holds only for a trip without delay, so a cable can still pass wrongly (backlog C182).
Example with a DPX3 250 of 100 A, Ir 40 A, and a 6 mm² copper cable (0.69 kA for 1 s): at 3 kA the breaker takes up to 0.084 s and the cable withstands 0.053 s, but the rule passes.

Message on opening: the 15 electronic DPX3 rows with the curves from before both corrections are all named.
The 24 projects of `sample_files/` and `tests/projects/` give no message; 23 of their protection devices come from the library. The comparison takes less than 0.01 s for each of them.

Tests:

- Engine 3282 passed, 24 expected failures; services 560 passed, 2 skipped; baseline and the other project suites 84 passed.
- All results of the projects in `sample_files/` and `tests/projects/` are identical at full precision before and after. `tests/baseline/` is unchanged.
- The Python suites and the comparison were run again after the correction of the shortest time, with these results. The checks below were run before it; it changed no interface.
- The parts of `npm run check` pass, with 337 tests of EngineeringUI and 101 of the application. Storybook builds.
- Browser tests: 49 passed, 2 failed (`labels.spec.ts`, label widths), the same two as in the entry on earthing soil in two layers above.
- The message was looked at in the browser in both themes. It stays until the user closes it.
- Not run: sidecar and desktop checks.

## Let-through data only within half a cycle, and the DC part of the fault current (2026-12-31)

*Current. The owner accepted the rule and the moved values on 2026-12-31.*
[ADR 0059](../decisions/0059-let-through-data-and-short-circuit-selectivity.md) addendum B, backlog C182.

Projects in `sample_files/` and `tests/projects/`, compared at full precision. Only `cov_generator_supply` moves, in the same way with a balanced and an unbalanced power flow:

| Part | Before | Now |
| --- | --- | --- |
| Half a cycle | L-05 of W5 passed | failed: its breaker takes 0.055 s by the curve stored in the project |
| Half a cycle | W3, W4 and W5 have let-through results (`i2t_lt_3ph`, `i2t_lt_1ph`, `k2s2_ph`, `k2s2_pe`) | none |
| Half a cycle | Q5: Is 10.437 kA, from the peak | 10.200 kA (−2.27 %), from the curves |
| Half a cycle | Q1 above Q3, Q4 and Q5 in the coordination study of the report: total selectivity, Is 30.57, 30.57 and 36.00 kA | partial selectivity, Is 20.40 kA for each (Ik max 25.20 kA). The rule on selectivity does not move. Found on 2027-01-01 |
| DC part | | nothing moves |
| Limit in the selectivity check | | nothing moves |
| Schneider curve | | nothing moves by itself. With the breakers chosen from the library again, W5 passes L-05 |

Library devices as Q1 above one line: 412 breakers and fuses for low voltage, at the default delay and at the shortest one, 3 to 30 kA, κ of 1.2 and 1.6,
a copper cable of 1 and 2.5 times the smallest short-time rating for its current. 7756 lines with four rules each (L-04, L-05, L-06, L-09).
Verdicts that move, one part after the other:

| Part | Moves | Devices |
| --- | --- | --- |
| Half a cycle | 48 passed → failed or not checked, 60 not checked → failed | Schneider NSX Micrologic (48); L&T DSINE and Legrand DPX3 thermal-magnetic (60, 0.02 s and no chart, so no let-through energy is asked for) |
| DC part | 137 passed → failed | L&T DSINE and Legrand DPX3 thermal-magnetic (0.02 s, 123); Schneider NSX Micrologic (14) |
| Limit in the selectivity check | none | |
| Schneider curve | 78 failed or not checked → passed | Schneider NSX Micrologic |
| All | 199 moves on 156 lines: 123 passed → failed, 60 not checked → failed, 16 failed → passed | 27 devices |

Selectivity of 4622 pairs of library devices (upper breaker from 100 A): the half cycle takes the peak method from the 221 pairs with an NSX Micrologic below,
and the Schneider curve gives it back or makes them selective by the curves. Both together: 180 pairs move, all with an NSX Micrologic below. 61 of them go from partial to total, none from total to partial.
Is of 27 pairs gets smaller, by up to 24 %. The limit for an instantaneous trip moves no pair.

Limit of the let-through energy with the DC part (`prospective_i2t`), after the parts above: no project and no selectivity pair moves.
In the library count, now with κ of 1.2 and 1.9, 4 of 31024 verdicts move: L-09 fails for the 20 A miniature circuit breakers of L&T and Legrand (B and C curve) at 1.8 kA,
which let through up to 0.028 s × I², and the cable withstands 0.0255 s.

Not built: the same DC part for a breaker at 0.01 s without let-through data (backlog C189). A trial moves 844 of the 31024 verdicts (154 devices, mostly miniature circuit breakers)
and rules L-04, L-05 and L-09 in most test projects.

Only two added points on a sloping trip curve in place of 11: no verdict of the library count and no project moves.
On all 406 library breakers, for κ from 1.5 to 1.95, the largest error is 0.

W5 in `cov_generator_supply`: 25.2 kA to earth at its origin, κ 1.61. The breaker takes 0.055 s, the DC part adds 0.020 s, and the protective conductor withstands 0.0533 s. It fails without the DC part too.

Tests:

- Engine 3344 passed, 24 expected failures. New: `tests/engine/test_fault_heating.py`; the time of the DC part is compared with the integral of the DC part.
- `cov_generator_supply` fails in the baseline and the services suite with the values above.
- The note below the selectivity table of the report has a new sentence (the I²t given there is without the DC part). For this the wording check of 8 projects fails, and 2 report tests of the services. No value moves with it.
- All other tests pass: services 562 passed, 2 skipped; baseline and the other project suites 75 passed. `tests/baseline/` is not changed.
- `npm run check` passes (373 and 103 tests).
- Not run: Storybook build, browser tests, sidecar and desktop checks.

After the merge with the unit symbols and backfill (2027-01-01): engine 3430 passed, 24 expected failures; services 565 passed, 2 skipped; baseline and the other project suites 75 passed.
The same 12 tests as above fail until the stored baseline is updated. In a copy with the update, all tests of the baseline, the service analysis and the reports pass (122, 2 skipped).
No value or verdict moves by the merge, only unit texts. `npm run check` passes (373 and 106 tests).

## Units with their symbols (2026-12-31, branch `claude/unit-symbols`)

*Current.* Backlog C186. Wording only: no calculated value, stored value or verdict moves.

| Before | Now | Where |
| --- | --- | --- |
| Ohm, Ohm/km, Ohm.m | Ω, Ω/km, Ω·m | Fields, results, reports, label of the extended Ward element |
| degC | °C | Fields, tooltips |
| deg, degree, pu < deg | °, pu < ° | Fields, results, axis of the voltage angle, earthing layouts |
| uF, uS/km | µF, µS/km | Fields, results, report |
| sq.mm. | mm² | Fields, title of rule E-04, tooltip |
| Time (Hr) | Time (h) | Axis of load profiles and time series |
| I2t IN A2S | I²t IN A²s | Axis label of the let-through chart |

These stay: names of library items (*185sq.mm, 3C, ...*), as projects refer to them by name; field codes and keys of the library and
standards files (`r_ohm_per_km`, `beta_degC`); the `<` in values such as *1.04 < -29.96*, which is a result text; a log line with degC, as the
log goes to the error output, which is not always UTF-8 on Windows; *CURRENT IN AMPERES* and *TIME IN SECONDS*, which are words;
labels for screen readers (*in ohm*); comments in the code. Project files hold no units.

Proof: all 24 baseline projects were captured with the code before and after. 744 of 1035 files are identical. The other files differ in 10812 texts, each
exactly the old text with the unit replaced, and in the drawing of `cov_xward` (its label). Every number is identical, without a tolerance.
The owner approved the update of `tests/baseline/`, applied on 2027-01-01 ([regression baseline 6.1](regression-baseline.md#61-pending-baseline-update-current)): the wording tool took 226
files; 3959 texts in 106 files are in strict places and were replaced by a script. The diff of `tests/baseline/` holds unit texts only, no number. A second capture of
both versions on one other machine gave the same result.

Tests:

- Engine: 3310 passed, 24 expected failures. Services: 541 passed, 24 failed, 2 skipped. The 24 compare with the baseline texts and pass with the updated copy.
- Baseline: 47 of 76 fail until the update, for these texts only.
- The parts of `npm run check` pass. The browser tests of EngineeringUI need the installed Chromium instead of the pinned one here.
- Browser tests: 52 passed, 2 failed (`labels.spec.ts`, label widths), the same two as before.
- Sidecar build and smoke test pass.
- Looked at: PDF report of `cov_earthing`, drawing of `cov_xward`, Excel tables of a line and a Ward element (read back), properties and results panel in both themes.
  The three fonts that are delivered have all the symbols.
- Not run: desktop checks, Windows. Storybook was not built, as EngineeringUI did not change.

## Earthing design: backfill around electrodes (2026-12-31)

*Current.* [ADR 0104](../decisions/0104-earthing-backfill.md), backlog 3b and E08. Library `earthing` 3.2.0.

### Nothing moves without backfill

Six layouts (a grid, and all electrode types in two earth networks; uniform soil, and a lower layer that conducts better or worse) before and after:
resistances, hashes, current densities, maps, voltages along a line, shapes and the section, 8303 values, all identical at full precision. New are only the keys `backfill`, `metal` and `alone`.
`tests/baseline/` is unchanged.

### Against own calculations

The own values come from finite volume calculations that do not use the library. They have the true shape of the backfill.

Rod of 3 m x 20 mm, 0.5 m deep, hole of 150 mm (Ω). Eq. (58) of IEEE 80 is for a rod from the ground surface:

| Backfill (Ω·m) | Soil (Ω·m) | Own | Library | Eq. (58) |
| ---: | --- | ---: | ---: | ---: |
| none | 100 | 30.30 | 30.63 | 32.31 |
| 2.5 | 100 | 19.87 | 20.01 | 21.89 |
| 90 | 100 | 29.27 | 29.75 | 31.24 |
| 300 | 100 | 50.36 | 52.30 | 53.69 |
| 2.5 | 100 to 1.5 m, 400 below | 42.75 | 43.10 | |
| 90 | 100 to 1.5 m, 400 below | 55.33 | 56.25 | |
| 2.5 | 100 to 1.5 m, 20 below | 5.536 | 5.589 | |
| 90 | 100 to 1.5 m, 20 below | 15.44 | 16.03 | |
| 300 | 100 to 1.5 m, 20 below | 34.93 | 38.96 | |

Strip of 50 mm in a trench of 300 mm x 200 mm, 0.5 m deep, soil 100 Ω·m: change of resistance times length by the backfill (Ω·m):

| Backfill (Ω·m) | Own | Library |
| ---: | ---: | ---: |
| 2.5 | −37.24 | −37.29 |
| 90 | −3.67 | −3.82 |
| 300 | 71.8 | 76.5 |

A trench of 1000 mm x 100 mm with 2.5 Ω·m: −47.9 own, −41.3 library, so the resistance is too high. A trench that reaches both soil layers (contrast up to 10): mostly up to 6 %, at worst
about 10 % too low, and at most 41 % too high, with the boundary 1 cm below the conductor.

Plate of 0.6 m x 0.6 m, 1.5 m deep, pit of 0.9 m x 0.9 m x 0.3 m (Ω):

| Backfill (Ω·m) | Soil (Ω·m) | Own | Library | Difference |
| ---: | --- | ---: | ---: | ---: |
| none | 100 | 38.4 | 39.0 | +1.6 % |
| 2.5 | 100 | 20.91 | 20.92 | 0 % |
| 20 | 100 | 24.73 | 24.16 | −2.3 % |
| 90 | 100 | 36.80 | 37.11 | +0.8 % |
| 300 | 100 | 68.0 | 76.0 | +11.8 % |
| 2.5 | 100 to 1.5 m, 400 below | 39.17 | 39.52 | +0.9 % |
| 2.5 | 100 to 1.5 m, 20 below | 6.912 | 6.786 | −1.8 % |
| 2.5, pit 1.5 x 1 x 0.2 m | 100 | 18.25 | 17.73 | −2.8 % |

This fits the 1 to 6 % that the author of the library states. Too low is the unsafe side (ADR 0104, *Accuracy*).

Limiting cases in `tests/engine/test_earthing_backfill.py`: backfill like the soil gives the plain result within 3 %; a rod in a perfect conductor is a rod of the size of the hole within 0.01 %; a pit of a perfect conductor lies between the
spheres inside and around it.

### Elements and time

A plate in a pit has 360 elements and takes 0.1 s (0.2 s in two layers); a mesh of 40 m x 40 m has 1440 elements and takes 0.6 s (1.6 s), and the two values of the line *This mesh alone* 0.8 s (2.5 s) more.

### Tests

- `pixi run -e test test`: 4042 passed, 2 skipped, 24 expected failures (engine 3390, services 568, baseline and the other project suites 84). A small change of the cache of `solver.py` came
  after the engine part of this run; the earthing tests of the engine (261) and all service tests were run again after it and pass.
- `npm run check` passes, with 373 tests of EngineeringUI and 106 of the application. Storybook builds.
- Browser tests: 53 passed, 2 failed (`labels.spec.ts`, label widths), the same two as before. A new one enters backfill with the keyboard and follows it through the plan, results and 3D view.
- The sidecar was built on Linux and its smoke test passes.
- Inputs, results, 3D view, section and report were looked at in the browser, the workbench in both themes.
- Not run: the desktop window and Windows.

After the merge with the unit symbols (2027-01-01): the 8303 values without backfill are the same, only the unit text Ohm is now Ω. The earthing, report and return path tests of the engine (544), the service tests of the earthing
design, MCP, properties and reports (163 passed, 2 skipped), the baseline and its wording tests (84), `npm run check` and the browser tests of earthing (13) pass. The other suites were not run again.

## 2027-01-01 — Library 3.3.0: faster maps in soil with two layers (branch `claude/earthing-330`)

*Current.* [ADR 0100](../decisions/0100-earthing-library-as-a-dependency.md), backlog C185. `tests/baseline/` is not touched. In `pixi.lock` only `earthing` moves; its requirements and licence (GPL v3) are the same.

35 layouts made by a script, 1111 arrays at full precision, 3.2.0 against 3.3.0: rod, strip, plate, grid with rods, and two earth networks, with and without backfill, in uniform soil of 103 Ω·m and in two layers of
450 / 100, 103 / 462 and 1000 / 20 Ω·m. The last soil has five layouts only, because of the size limit and the time. Largest change:

| Quantity | Uniform soil | Two layers |
| --- | ---: | ---: |
| Resistance, resistance of one electrode alone | 0 | 0.0018 % |
| Voltage of an earth network (GPR) | 0 | 0.0019 % |
| Current density, highest and average of an electrode | 0 | 0.004 % |
| Highest surface potential | 2e-14 % | 0.0055 % |
| Highest touch voltage | 0 | 0.0025 % |
| Highest step voltage | 1e-13 % | 0.0071 % |
| Any point of a map or line, of the highest value | 4e-13 % | 0.0086 % |

Relative to its own value a point changes more where the voltage is near 0, for example 3.9 mV to 2.5 mV in a map with 439 V. The change of the resistance with elements twice as long moves by at most 0.0006 percentage points.

Time of a map (4 cores), 3.2.0 and 3.3.0, and of the three maps of the report:

| Layout | Surface or touch voltage | Step voltage | Maps of the report |
| --- | ---: | ---: | ---: |
| Grid 20 m x 20 m with 4 rods, uniform soil | 0.30 s, 0.30 s | 0.37 s, 0.35 s | 0.7 s, 0.4 s |
| The same, 450 / 100 Ω·m | 1.4 s, 0.4 s | 1.6 s, 0.5 s | 3.1 s, 0.5 s |
| Grid 60 m x 60 m, 3120 elements, uniform soil | 1.8 s, 1.8 s | 1.9 s, 1.9 s | 3.7 s, 2.0 s |
| The same, 450 / 100 Ω·m | 9.0 s, 2.7 s | 9.5 s, 2.8 s | 18.7 s, 2.9 s |
| Grid 20 m x 20 m with 4 rods, 1000 / 20 Ω·m | 12 s, 0.7 s | not measured | not measured |

The times are of the functions that the jobs of the application call, not of the desktop window. Small layouts in two layers are solved in about the same time as before (up to 0.25 s more or less).
The report now uses one surface potential for its three maps: the maps are equal to those with one potential each within 2e-14 V. The warning for a trench through both soil layers was compared with the new text in the user
guide of the library: it says the same and is not changed.

### Tests

- Python: engine 3432 passed, 24 expected failures; services, baseline and the other project suites 652 passed, 2 skipped. A new test compares the maps of the report with those of the screen.
- The parts of `npm run check` pass: format, boundaries, licences, tools, types, build; 373 tests of EngineeringUI and 106 of the application. The story tests first failed because the container has another
  Chromium build than Playwright expects; they were run again with the Chromium of the container.
- Browser tests of earthing: 13 passed, also with the Chromium of the container.
- `bundle-backend` and the smoke test of the sidecar pass on Linux. It contains no file of Matplotlib.
- Not run: the other browser tests, Storybook build, the desktop window, Windows, macOS.

## Prospective peak in the report and the graph (2027-01-01)

*Current.* The owner approved the moved baseline values on 2027-01-01. Backlog C190,
[ADR 0059 A1](../decisions/0059-let-through-data-and-short-circuit-selectivity.md).

- The factor n of IEC 60947-2 Table 2 is the peak divided by the rms current. The code had √2 a second time.
- The column *Prospective peak* of the selectivity table uses the peak factor κ of the fault, like the checks, and n × Ik only where κ is not known.
- Where κ is not known, the checks limit the cut-off peak with the largest peak there can be (κ = 2) in place of n, as n is a value for tests and the real peak can be higher.

Column *Prospective peak* (kA), 49 rows in 9 projects. 45 rows use κ. The 4 rows of `cov_two_wire` use n, as there is no three phase fault there:

| Project | Before → now |
| --- | --- |
| `cov_earth_cases` | 15.67 → 9.40 (3 rows), 8.91 → 6.18 |
| `cov_earth_faults` | 8.96 → 6.22 (5) |
| `cov_earth_topology` | 5.32 → 3.82 |
| `cov_earthing` | 15.81 → 9.49 |
| `cov_generator_supply` | 74.83 → 57.31 (3), 22.48 → 15.56 (3), 10.86 → 8.52, 35.15 → 31.49, 44.92 → 40.23, 2.09 → 2.29 (3), 1.14 → 1.33, 2.45 → 2.77 (2) |
| `cov_multisheet` | 19.47 → 19.72 (2), 7.09 → 4.96 (3), 8.65 → 6.12 (2) |
| `cov_neutral_currents` | 7.49 → 5.27 (2), 10.96 → 7.55, 9.16 → 7.02, 3.32 → 3.47, 2.86 → 2.53 (2) |
| `cov_two_wire` | 1.98 → 1.40 (3), 2.64 → 1.87 |
| `sample__sample` | 53.65 → 39.25 (4), 11.47 → 7.88 |

The note below the table says how the peak is found. The line of the cut-off peak graph is n × Ik and 29.3 % lower. Nothing else moves: no other file of the capture
of the 24 projects, no verdict, and none of the 4622 selectivity pairs of library devices.

Tests: engine 3431 passed, 24 expected failures; services 566 passed, 2 skipped, 2 failed; baseline and the other project suites 75 passed, 9 failed. The 11 failures are the report texts
of the 9 projects above. `npm run check` passes (373 and 106 tests). Not run: Storybook build, browser tests, sidecar and desktop checks.

## 2027-01-01 — Current density at the metal and at the edge of the soil (branch `claude/earthing-330`)

*Current, accepted by the owner on 2027-01-01.* [ADR 0105](../decisions/0105-current-density-at-the-metal-and-in-the-soil.md). `tests/baseline/` is not touched. No resistance, voltage or current changes, and stored solutions stay valid.
27 cases before (`1f7914a`) and after. Rods are 3 m x 20 mm with the top at 0.5 m if nothing else is given, backfill in a hole of 150 mm, IS 3043, soil 100 Ω·m, fault of 1 s. Values in A/m²; *split* is the former warning by Figure 26 of IEEE 80.

| Case | Before | After, worst place | Verdict |
| --- | --- | --- | --- |
| Rod, 100 A and 150 A; grid 20 m, 5 kA | 531, 796 and 250 of 757 | The same | Same |
| Rod 6 m, 103 / 462 Ω·m at 3.14 m, 100 A | 464 of 746, upper | The same | Same |
| Rod, 1000 / 100 at 3.14 m, 30 A | 837 of 757, lower | 344 of 426, over 1 m | **Failed to passed**: 0.36 m is judged over 1 m |
| The same, 50 A | 1394 of 757, lower | 573 of 426, over 1 m | Failed as before, 135 % in place of 184 % |
| Rod, 1000 / 100 at 3.45 m, 30 A | 2593 of 757, lower | 242 of 265, over 1 m | **Failed to passed**: 0.05 m is judged over 1 m |
| Rod 0.8 m, 100 / 400 at 0.8 m, 30 A | 1133 of 757, upper | 597 of 520, whole electrode | Failed as before |
| Plate, 1000 / 100 at 1.5 m, 300 A | 759 of 757, lower | 417 of 498, whole electrode | **Failed to passed**: the plate is 0.6 m high |
| Rod, bentonite, 850 A | 601 of 757, edge | 4509 of 4788, metal | Same |
| Rod, bentonite, 1000 A | 707 of 757, edge | 5305 of 4788, metal | **Passed to failed**: the metal counts now |
| Rod, bentonite, soil 400 Ω·m, 500 A | 354 of 378, edge | 354 of 379, edge | Same |
| Plate, bentonite, 1.5 kA | 556 of 757, edge | The same | Same |
| Rod, bentonite, 1000 / 100 at 3.14 m, 200 A | 790 of 757, lower | 318 of 426, edge over 1 m | **Failed to passed**: judged over 1 m |
| Rod, own backfill 300 Ω·m, 100 A | 71 of 757, edge | 531 of 437, metal | **Passed to failed**: the metal counts now |
| Rod, concrete, 25 A and 100 A | 18 and 71 of 757, edge; *split* (12.0 A) | 133 and 531 of 798, metal | **Warning gone**: Figure 26 is no longer used |
| Rod, concrete, 200 A | 141 of 757, edge; *split* (12.0 A) | 1061 of 798, metal | Passed with warning to **failed** |
| Rod, concrete, soil 1000 Ω·m, 100 A | 71 of 239, edge; concrete not checked | 531 of 798, metal | Same, concrete is checked now |
| Grid in concrete, 5 kA | 29 of 757, edge; *split* (160 A) | 250 of 798, metal | **Warning gone** |
| Rod, TS 41-24 limits, 142.5 A | 756 of 760 | The same | Same, limit of EREC S34 |
| Rod, TS 41-24 limits, concrete, 200 A | 141 of 760, edge; *split* (12.0 A) | 1061 of 801, metal | Passed with warning to **failed** |
| Rod, not cleared, 5 A | 27, no limit | 27 of 40 | No verdict to **passed** |
| Rod, not cleared, 10 A, IS 3043 and TS 41-24 | 53, no limit | 53 of 40 | No verdict to **failed** |
| Grid, not cleared, 1 kA | 50, no limit | 50 of 40 | No verdict to **failed** |
| Rod, bentonite, not cleared, 10 A | 7, no limit | 53 of 40, metal | No verdict to **failed** |

### Tests

- Python, full suites: engine 3432 passed, 24 expected failures; services, baseline and the other project suites 651 passed, 2 skipped, 1 failed. The failure was a test of the MCP tools that still expected the former fields and the
  message of Figure 26. It is corrected, and the 339 engine tests of earthing and the 69 of the earthing service and the MCP tools pass. After the full run only a tooltip and a comment of the engine changed.
- `npm run check` passes (373 and 106 tests), with the Chromium of the container for the story tests. After it one tooltip changed; type check, application tests and format pass again.
- Browser tests of earthing: 13 passed. The inspector and the results panel were looked at in the light theme.
- `bundle-backend` and the smoke test of the sidecar pass on Linux (before the two tooltips).
- Not run: the other browser tests, Storybook build, the dark theme, the printed layout of the report table, the desktop window, Windows, macOS.

## 2027-01-01 — Limit of the elements in two soil layers: measurements (backlog C192)

*Proposed.* `MAX_IMAGES` is not changed yet. Mesh of 80 m x 80 m with library 3.3.0 on 4 cores, one run each. The calculation includes the check with elements twice as long; the map is that of the step voltage with 60,025 points.

| Images of all elements | Ratio of the resistivities | Images | Elements | Calculation | Map | Peak memory |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 0.5 million (now) | 10 | 150 | 3312 | 4.4 s | 15.5 s | 0.23 GB |
| 0.5 million (now) | 100 | 1454 | 336 | 0.8 s | 2.1 s | 0.05 GB |
| 1.0 million | 10 | 150 | 6648 | 13.5 s | 16.2 s | 0.76 GB |
| 1.0 million | 100 | 1454 | 680 | 1.8 s | 3.8 s | 0.06 GB |
| 0.8 million (limit of 12,000 elements) | 4.5 | 70 | 11809 | 37.1 s | 27.8 s | 2.27 GB |
| 1.5 million | 10 | 150 | 9960 | 28.7 s | 23.8 s | 1.63 GB |
| 1.5 million | 30 | 438 | 3384 | 6.4 s | 16.2 s | 0.23 GB |
| 1.5 million | 100 | 1454 | 1025 | 2.7 s | 5.7 s | 0.06 GB |
| 1.5 million | 1000 | 14470 | 96 | 1.5 s | 1.9 s | 0.09 GB |

The time now follows the number of elements, not that of the images. At 1.5 million no case takes longer than the largest layout that is possible today (ratio 4.5). An office computer with half this speed would need about one
minute for the calculation at a ratio of 10. Not measured: another computer, and maps with more than 60,025 points (up to 250,000 are possible on very large sites).

## 2027-01-01 — Standard of the current density as an input (branch `claude/earthing-330`)

*Current, accepted by the owner on 2027-01-01.* [ADR 0105](../decisions/0105-current-density-at-the-metal-and-in-the-soil.md) D7. `tests/baseline/` is not touched.

- The 27 cases of the entry for ADR 0105 above were run again. With IS 3043, and ENA EREC S34 for the three cases with the limits of ENA TS 41-24 as the loader sets it for older files, all values, limits and verdicts are the same as there.
- With IEEE 142 all 22 cases with a cleared fault pass, also the 7 that fail by IS 3043 or ENA EREC S34. Limits for 1 s: 3630 A/m² in soil of 100 Ω·m (IS 3043: 757), 22,958 A/m² at metal in bentonite (4788),
  1345 A/m² at metal in concrete of 90 Ω·m (798).
- The 5 cases with a fault that is not cleared do not depend on the standard.
- New tests compare the table of k with the formulas of the library (IS 3043, ENA EREC S34), with equation (4.2) of IEEE 142, and with the lowest value of its Table 4-7; and older files with and without the field.

### Tests

- Python, full suites: engine 3433 passed, 24 expected failures; services, baseline and the other project suites 654 passed, 2 skipped.
- Browser tests of earthing: 13 passed, with the Chromium of the container. `bundle-backend` and the smoke test of the sidecar pass on Linux.
- Not run: `npm run check`, as no file of the frontend changed since the entry above; the other browser tests, Storybook build, the desktop window, Windows, macOS. The new input was not looked at in the window.

## 2027-01-01 — Higher limit of the elements in two soil layers, and the note on 40 A/m² (branch `claude/earthing-330`)

`MAX_IMAGES` is 1,500,000 in place of 500,000 (owner, backlog C192). Results of layouts that could be calculated before do not change. Three more measurements, same mesh, map and computer as in the entry on the measurements above:

| Ratio of the resistivities | Images | Elements | Calculation | Map | Peak memory |
| --- | ---: | ---: | ---: | ---: | ---: |
| 8, the longest case at the new limit | 122 | 11809 | 39.2 s | 28.2 s | 2.27 GB |
| 1 (uniform), possible before | 2 | 11809 | 29.2 s | 21.0 s | 2.27 GB |
| 4.5, at the former limit | 70 | 7069 | 13.8 s | 16.5 s | 0.85 GB |

**Correction** of that entry: the case with 11,809 elements at a ratio of 4.5 was not possible with the former limit, which allowed 7,142, and the longest case at the new limit is the one at a ratio of 8, not that at 10.
The longest calculation is 34 % longer than that of uniform soil before. On a computer with half this speed it would take about 80 s, not one minute (estimate).

The note for a fault that is not cleared now says that soil that conducts badly can dry out below 40 A/m². No value moves. The tooltip of the colours in the 3D view already says that they are those of the edge of the backfill.

### Tests

- Python, full suites on the final code: engine 3433 passed, 24 expected failures; services, baseline and the other project suites 654 passed, 2 skipped.
- Browser tests of earthing: 13 passed, with the Chromium of the container.
- Not run: the sidecar again (only a number and a text changed in the engine), `npm run check` (no change of the frontend), the other browser tests, Storybook build, the desktop window, Windows, macOS.

## 2027-01-01 — Findings F1 to F5 of the evaluation of the code structure (branch `claude/structure-steps-1-2`)

*Current.* [Evaluation](../audits/2027-01-01-code-structure.md), [ADR 0106](../decisions/0106-rated-current-of-a-circuit-with-an-rccb.md), [ADR 0107](../decisions/0107-devices-without-a-usable-trip-curve.md). In `tests/baseline/` only the two references of F5 are updated, approved by the owner on 2027-01-01.

Results and rule verdicts of all 26 sample and test projects were compared before and after all five corrections:

| Project | Change |
| --- | --- |
| `tests/neutral_faults`, W5 and X5 | Rated current of the circuit 40 to 16 A, limit 0.4 s as before. Rule E-13 now applies to X5 and passes (F1) |
| All others | None |

- **F1**, rated current of a circuit with an RCCB: the cases are in the table of ADR 0106, for example MCB 16 A with RCCB 40 A, fixed equipment: 5 s before, 0.4 s after.
- **F2**, devices without a usable trip curve: see below.
- Library: 434 breakers and fuses and 184 curve files have 578 curves. They were worked out 23,404 times: 495 curves with all combinations of their settings, 83 with each setting in turn and 150 random combinations. No curve has an error.
- **F3**, undo of a settings change: an edit after the undo of 60 Hz gives the value for 50 Hz. X0e of a generic line: 2.1466 Ω/km before the correction, 1.8227 Ω/km after it.
- **F4**, a change of the frequency now changes the stored impedances of library cables too. Values typed by the user stay. The analysis used the right values before.
- **F5**, *New elements only* no longer gives a reference twice, and a cross-reference typed as RC7 no longer counts as CR7.

### F2: each trip curve removed and spoiled in turn

In the same projects 139 times the curves of a breaker or fuse were removed, and 152 times one curve was given an error. Rule P-06 lists the device in every case. The verdicts change in the same way for both. These are the ones that get better:

| Rule | Changes (removed) | Why it is right |
| --- | --- | --- |
| P-02, loads X2 and X3 in two test projects | 2 failed to passed | The device above clears the earth fault in 0.04 s and 0.064 s, limit 0.2 s. The device that was passed over does not do so |
| V-03, motors M1 and M5 | 2 failed to passed | The rule asks that the device above does not trip when the motor starts. The larger device does not |
| P-04 | 5 failed to passed | Selectivity is now with the next device above that has a curve, and it is larger (ADR 0107, limits) |
| P-05 | 7 warning to passed | The same. In the sample project without the curve of A1-Q1, the limit Is of A1-Q2 is 25 kA with Q1, and was 4.03 kA with A1-Q1 |
| E-22, transformers in `cov_two_wire` | 3 from not listed to passed | The fault is not cleared, so the stricter limit holds: 240 V against 490 V. The check is listed at a transformer only where it is closer to the limit than at the busbars |

P-04 and P-05 of the device itself, and of the one below where no other device is above, are no longer listed. L-04 goes from passed to *Not checked* in 3 cases (line W31: the device above needs the smallest L-N fault for this check, and that one is not known there). P-05 is new as a warning in 2 cases. All other changes are from passed or not checked to failed.

### Tests

- Python, full suites on the final code: engine 3503 passed, 24 expected failures (one of them, a test of the replaced rule in `test_protection_parts.py`, was corrected after the run and then run again); services, baseline and the other project suites 660 passed, 2 skipped.
- Each new test was seen failing on the code before its correction, except those that hold behaviour that must not change.
- Not run: `npm run check`, browser tests and Storybook build (no file of the frontend and no data type of the protocol changed, only one description), the sidecar build and its smoke test, `cargo check`, the desktop window.

## 2027-01-01 — Findings F8, F10, F12, F13 and F17 of the evaluation of the code structure (branch `claude/structure-step-3`)

*Current.* [Evaluation](../audits/2027-01-01-code-structure.md). No calculated value, rule verdict or saved file changes. In `tests/baseline/` only two texts change, both approved by the owner: the caption "% Loading (max) (max)" is now "% Loading (max)" (145 places in 25 files, taken in with `baseline-accept-wording`), and the axis title "PF ()" is now "PF" (see below).

- **F8**, statistics of a time series as numbers: the results and the report HTML of four projects (sample, voltage_test, cov_advanced and cov_earthing) are the same before and after, apart from the new numbers. Saved projects hold no results, so old files need nothing.
- **F10**, one function builds a network; **F13**, the earthing presets are chosen in the engine; **F17**, small repetitions: the results and rule verdicts of all sample and test projects, load flow balanced and unbalanced, have 0 differences at full precision against `master`.
- **F12**, one search of the library for the app and the assistant. The app now finds words in any order too. Found: 16a 19, 6a 15, mcb 16a 9, l&t mcb 27 breakers; 630kva 11kv 10 transformers.
- **F17**, the nine build scripts of test projects write the same project as before, apart from ids and dates.

Three corrections of the display go with it:

- A number or unit of a result no longer breaks inside. Checked with a time series in the app in both themes, at the panel widths 160, 380 and 560. In a narrow panel min, mean and max stand below each other.
- "% Loading (max)": no other caption, tooltip or message of the baseline projects has a doubled word.
- The axis title of a graph without a unit has no empty brackets: "PF", not "PF ()", in the app and in the report. This is a one-time update of the baseline approved by the owner (512 places in 39 files, [section 6.1](regression-baseline.md#61-pending-baseline-update-current)).

### Tests

- Python, full suites: engine 3504 passed, 24 expected failures; services 584 passed, 2 skipped; baseline 84 passed. One baseline test failed first, as the new caption of `edge__unusual_values` was not taken in yet; it was run again after that.
- `npm run check` (373 tests of EngineeringUI, 107 of the app) and the Storybook build pass.
- Browser tests: 53 passed, 2 failed, both "labels stay inside their element boxes". They fail on `master` in the same container too; the cause was not looked for. The container has an older Chromium than the one Playwright asks for.
- The new tests of F8, F12, F13 and the three corrections were seen failing on the code before.
- Not run: the sidecar build and its smoke test, `cargo check`, the desktop window, Windows and macOS.

## 2027-01-02 — Three corrections of the code study (branch `claude/study-corrections`)

*Current. The moved values were approved by the owner on 2027-01-02 and `tests/baseline/` is updated, 15 files ([regression baseline 6.1](regression-baseline.md#61-pending-baseline-update-current)).*

### Earthing system behind an open device

[ADR 0108](../decisions/0108-earthing-system-of-the-supply-in-service.md). Results, rule verdicts and report texts of the 26 sample and test projects were compared at full precision before and after: load flow, load flow with diversity and time series, each balanced and unbalanced.

| Project | Change |
| --- | --- |
| `cov_earth_topology` | T5, T6 and 10 elements behind them: TN-S from T3 to TN-S from T5 and T6. L-G fault current share on HV side of T5 and T6: not shown before, 0.5773502691896257 after. Report: one row for each supplied part, and the electrode of B7 is RA instead of E |
| `cov_generator_supply` | G42 and 12 elements behind it: TN-S from G41 to TN-S from G42. Report: one row for each generator |
| All others | None |

No current, voltage, time or rule verdict moves. Where the sources have different systems the verdicts do move: the example in the ADR (a TN-S and a TT source with an open coupler) gives X2 TT with 0.2 s instead of TN-S with 0.4 s, and E-02 passes.

The update was made with `baseline-capture` on the same container before and after the corrections. Only the values that differ between these two captures went into the stored files, so that last digits that differ between computers stay as they were. The stored files before and after the update differ only in the values above.

### Display and curve settings

- **Result nodes after a second analysis**: in the app, a sheet that was seen before showed 0 of 8 result nodes after an analysis, an edit and a second analysis. It shows all 8 now, and the state is loaded once instead of twice.
- **Curve settings**: the same settings of a curve give the same result in any order. A setting that the chosen curve type does not have is now always refused with a message; before, it was accepted in one of the two orders. The curve dialog hides such settings as soon as the type is chosen, and does not send them; a typed value is kept for when the type is chosen again. Sending the stored type again no longer sets its settings back to their defaults (a stored Tr of 10 s became 16 s).
- **Small corrections**: no result moves. The stored curve of an overload relay without instantaneous protection has one more empty entry (`model.json` of `sample__sample`).

### Tests

- Python, full suites: engine 3512 passed, 24 expected failures. Services 584 passed, 2 skipped, 2 failed; baseline and the other project suites 81 passed, 3 failed. These runs were before the update of the baseline, and the five failures are the differences above: `cov_earth_topology` and `cov_generator_supply` in both suites, `sample__sample` in the baseline.
- `npm run check` (373 tests of EngineeringUI, 108 of the app) and the Storybook build pass.
- Browser tests: 54 passed, 2 failed, both "labels stay inside their element boxes", as before in this container with its older Chromium.
- New tests were seen failing on the code before: 5 of 8 for the earthing system (the other 3 hold behaviour that must not change), the sheet test of the app and the browser test for the result nodes, and one of the two orders of the curve settings.
- Not run: the sidecar build and its smoke test, `cargo check`, the desktop window, Windows and macOS.
- Curve dialog, added after these runs: the service tests of the protocol and the protection, `npm run check`, and the 11 browser tests of the property dialogs pass. The new browser test was seen failing with the old dialog.

### Sources out of service (C197)

[ADR 0108](../decisions/0108-earthing-system-of-the-supply-in-service.md) section 4. The same 26 projects, runs and comparison. The moved values were approved by the owner on 2027-01-02 and `tests/baseline/` is updated in the same way, 13 files. Only `cov_earth_topology` moves, where the generator G5 is out of service on the board of T3:

- T3: L-G fault current share on HV side, not shown before, 0.5773502691896257 after.
- E-02: G5 is no longer listed, it passed before. No other verdict moves, and no current, voltage or time.
- Report: T3 alone in the row of the sources, and the electrode of B4 is RA instead of E.

Tests on the code with all corrections of this entry:

- Python: engine 3520 passed, 24 expected failures; services 588 passed, 2 skipped, 1 failed; baseline and the other project suites 83 passed, 1 failed. Both failures are `cov_earth_topology` with the values above, before the update of the baseline; they pass after it.
- `npm run check` (373 and 108 tests) and the Storybook build pass. Browser tests: 55 passed, 2 failed, the same two label tests as above.
- Not run: the sidecar build and its smoke test, `cargo check`, the desktop window, Windows and macOS.

## 2027-01-02 — Findings F6 and F7 of the evaluation of the code structure (branch `claude/structure-step-4`)

*Current.* [Evaluation](../audits/2027-01-01-code-structure.md). A refactoring: no calculated value, rule verdict, saved file or message of the app changes, and `tests/baseline/` is unchanged. All comparisons are with `master` at 8d2cf22e.

- **F6**: `persistence.migrations.current_form` is the one place with the versions and the order of the steps. Files (`load_stored`) and blocks use it, and `ProjectModel.set_model` takes the current form only. The mapping of file version 1, its constants, the texts 0.8 and `>8` of an IEC cable and the system voltages of older transformers moved to `persistence`.
- **F7**: the trip curves and the makers' short-circuit data moved from `model` to `core`. The layer test covers all packages of the engine, with three exceptions. It was seen failing with a wrong import at the top of a module and with one inside a function.

### Loading

The complete loaded model (fields, networks, settings, load profiles, sheets), the file written from it, and the answer or error of the app were compared for 1492 files, with 270 readings of blocks: 3254 results. The files are the sample and test projects, the blocks, the files made in tests, all project files in the history of the repository, and copies of the projects made as each file version, with old values and with damaged parts.

- No loaded model, saved file or message of the app differs.
- For 9 files with damaged parts the internal Python error is another one (`AttributeError` in place of `TypeError`). The app shows the same message for them as before, and only the log has the internal one.

### Results

Results and rule verdicts of 26 projects (`sample_files`, `tests/projects`, `circuit_phases`, `neutral_faults`) at full precision, balanced and unbalanced: 41748 values, all identical.

### Start time

From the start of the backend to the answer to `session.list`, 20 starts each in turn: median 0.417 s before, 0.412 s after.

### Tests

- Baseline and its wording tests: 84 passed.
- Sidecar: the build and its smoke test pass (Linux). The spec needs no change, as it collects all modules of the engine.
- Engine: 3519 passed, 24 expected failures (the same number as before), 3 failed. The three were one test file that still looked for the short-circuit data in `model`; it was corrected and passes. The full suite was not repeated, as only that file changed.
- Services: 589 passed, 2 skipped, as before.
- Browser tests: 55 passed, 2 failed, both "labels stay inside their element boxes", as before in this container with its older Chromium.
- The generated protocol documents and schemas are unchanged.
- Not run: `npm run check` and the Storybook build (no frontend file and no DTO changed), `cargo check`, the desktop window, Windows and macOS.

## 2027-01-02 — Findings F16, F11 and F14 of the evaluation of the code structure (branch `claude/structure-step-5`)

*Current.* [Evaluation](../audits/2027-01-01-code-structure.md). A refactoring: no result, rule verdict or message of a rule changes. All comparisons are with `master` at 09e588f8.

- **F16**: `tests/services/test_undo_of_every_part.py` changes each stored part of a project, undoes and redoes it twice, and compares the complete project. It found no fault. It was seen failing with each of seven parts taken out of the copy, the comparison or the restoring of the snapshot (21 cases). The repeated list of parts stays, as the test guards it.
- **F11**: `Line` is the base of all lines, and `GenericLine` is the generic line with the code `element_line`.
- **F14**: the line types and the protective conductors of a cable have names in place of positions in a list. The stored texts are the same.
- **Load profiles**: loading gives an element that names no profile of its project the first one, which was used for it before. Deleting a profile in use does the same in its own undo step. Before, the elements kept the name of the deleted profile.
- **`export_results`**: the unused setting is removed, and loading drops it. A command that names it is refused as before, now as an unknown field. The settings in the user folder never had it.

### Element types

All 32 element types and 4806 combinations of choices of the lines (fields, order, captions, values, data for the analysis) are identical.

### Loading

The loaded model, the file written from it and the answer of the app were compared for 632 files and 90 blocks: the sample and test projects, files made in tests, and copies of the projects made as each file version, with old values and with damaged parts. The only differences:

- `export_results` is not in the model and the written file any more (501 files).
- `load_profile` was 0, the name of a profile that is not there, or a damaged value, and is the first profile of the project now.

The 131 files that cannot be opened are refused by both, with the same error and message. The 90 blocks are identical. The history of the repository was available for its last 50 commits only; it holds no other version of a project file.

### Results

26 projects (`sample_files`, `tests/projects`, `circuit_phases`, `neutral_faults`), balanced and unbalanced, compared at full precision: 41748 results and rule verdicts, and 292043 values of the time series, all identical. The time series of the empty project stops with the same error in both.

### Baseline

Parts F16, F11 and F14 pass the unchanged baseline (84 passed). For the two changes of stored data `model.json` of 24 projects is updated, approved by the owner on 2027-01-02: 24 entries `export_results` removed and 9 load profiles set ([regression baseline](regression-baseline.md) section 6.1). A comparison of the old and new files that allows only these 33 entries passes.

### Tests

- Engine: 3525 passed, 24 expected failures (the same number as before).
- Services: 612 passed, 2 skipped.
- Baseline and its wording tests, before the second part of the update: 60 passed, 24 failed, no result or verdict among the differences. Two more kinds of files follow from the same two changes. The owner approved their update on 2027-01-02 as well; a comparison of old and new files finds only these entries, and all comparisons pass with them:
  - `d8.json` of 24 projects lists what loading changes in a file. `export_results` is now in the list of removed entries, and the 9 load profiles are in the list of changed values.
  - `undo.json` of `edge__missing_loadprofile`: 18 counts of differences are 1 or 2 lower, as the unknown profile is not there any more.
- Browser tests: 55 passed, 2 failed, both "labels stay inside their element boxes", as before in this container with its older Chromium.
- The generated protocol document is updated (one description); the schemas are unchanged.
- Not run: `npm run check` and the Storybook build (no frontend file and no DTO changed), the sidecar build, `cargo check`, the desktop window, Windows and macOS.

## 2027-01-02 — Undo by snapshots only (branch `claude/structure-step-6`)

*Current.* [ADR 0109](../decisions/0109-undo-by-snapshots-only.md). A refactoring: no result and no rule verdict changes. All comparisons are with `master` at 2f8b64f5.

- **Commands**: 227 cases over all 36 commands that change a project (typical calls, variants of the label, preview, errors, AI calls). Stored document, change events, answers, undo and redo are identical in all of them, and the label in 204. The other 23 are AI calls with one operation, whose label names the change now, for example `AI: Rotate element` in place of `AI: Edit drawing (1 operations)`.
- **Results**: 26 projects, balanced and unbalanced, compared at full precision: the loaded models, 23694 result fields and the rule verdicts are identical. Eight of the 52 runs (`cov_impedance`, `cov_trafo3w`, `cov_xward` and the empty project) stop with the same error in both.
- **Speed**, median of 9, two runs each, in ms before / after. `sample.gepro`: field edit 5.0 / 5.1, delete of all 20 elements 2.2 / 2.2, paste of them 43 / 44. `cov_generator_supply`: 11.8 / 12.0, 8.6 / 8.5 for its 29 elements, 74 / 75. The differences are within the scatter of the runs.
- **Tests**: engine 3523 passed, 24 expected failures; services 645 passed, 2 skipped. Browser tests: 55 passed, 2 failed, both "labels stay inside their element boxes", as before in this container with its older Chromium.
- **Generated documents**: one description in the method table changed, the schemas did not.
- **Baseline**: the capture has no undo actions any more. `undo.json` of 24 projects is deleted, and 144 undo entries are removed from `renumber.json`, approved by the owner on 2027-01-02. The rest of these files is the same, and no stored value changes. 84 passed.
- Not run before the next part: `npm run check`, as no frontend file had changed.

### Plain wording of the undo labels

Approved by the owner on 2027-01-02; the texts are in [backend protocol §5](../architecture/backend-protocol.md#5-undo-labels-legacy-action--service-command). The same 227 cases were compared with `master` again: only labels differ. Stored documents, change events, undo and redo are identical.

- Services: 644 passed, 2 skipped, and one test that still expected the old count was corrected and passed: a delete on two sheets counts all elements now. Before, its label named the first sheet only.
- Baseline: 84 passed. No stored file holds a label.
- Browser tests: 55 passed, 2 failed, both "labels stay inside their element boxes", as above.
- `npm run check` passed (373 and 108 tests, and the builds). Its component tests and the browser tests ran on the browser of this container, which is older than the pinned one.
- The engine suite was not repeated, as no engine code changed. Not run: the Storybook build, `cargo check`, the packaged app, Windows and macOS.

## 2027-01-02 — Overview of the code for readers (branch `claude/structure-overview`)

*Current.* Backlog C199. Documentation and one test; no program code changes, so no result can move.

- **Document**: [overview of the code](../architecture/code-overview.md) with ten diagrams. It starts from the code study of 2027-01-01 (branch `claude/architecture-study`); every statement taken over was compared with the code of today.
- **Test**: `tests/engine/test_code_overview.py` checks that the names in the overview exist. Six names were changed for a trial (a file, a function, two methods in class diagrams, a participant and a call in a sequence diagram), and the test listed all six.
- **Diagrams**: all ten render with Mermaid 13 in Chromium. The pictures were looked at: no text lies over other text.
- **Links**: 1530 relative links in the documents before, 1544 after. The same 22 do not resolve before and after: 19 are references inside the user manual that only Sphinx knows, and 3 point to an old heading of the [schematic editor](../architecture/schematic-editor.md).
- **Corrected in other documents**: the planned directory list of the app that was never built ([frontend §2](../architecture/frontend.md#2-directory-layout-modernsrc)), the table of the migrations and the next file version ([project format](../architecture/project-format.md)), one label and the state of the MCP events ([backend protocol](../architecture/backend-protocol.md), [backend](../architecture/backend.md)).
- **Tests**: `test_code_overview.py` and `test_layers.py` passed. Not run, as no program code changed: the full engine, service and baseline suites, `npm run check`, browser tests and the sidecar build.

## 2027-01-02 — A circuit behind a transformer, and L-04 behind a three-winding transformer (branch `claude/circuit-behind-transformer`)

*Current.* Backlog C193, [ADR 0106 D5](../decisions/0106-rated-current-of-a-circuit-with-an-rccb.md). All comparisons are with `master` at 769aa564. The owner approved the changed values on 2027-01-02, and 14 files of `tests/baseline` are updated ([section 6.1](regression-baseline.md#61-pending-baseline-update-current)): only these values and texts change in them.

- **C193**: the search for the breaker or fuse of a circuit stops at the transformer. Without a device of its own the circuit gets the distribution time.
- **L-04 and the motor rules**: a current at a device in front of a three-winding transformer was not converted to the voltage of the circuit behind it. In a test network of 33/0.415 kV the factor was 1 and is 79.5 now. L-04 could pass wrongly. No sample or test project has a breaker or fuse in front of a three-winding transformer.
- **Results**: 26 projects, balanced and unbalanced, 17263 results and rule verdicts compared at full precision. `cov_multisheet` X1: limit 0.4 to 5 s, and its text. `sample.gepro` W5: text only. No rule verdict changes.
- **Engine**: 3542 passed, 24 expected failures.
- **Baseline**, before the update: 74 passed, 2 failed: `cov_multisheet` and `sample__sample`, with the changes above only, in six `results.json` and `report.txt` of each.
- **Services**, before the update: 641 passed, 2 skipped, 4 failed: the analysis and the report text of the same two projects against the baseline.
- **Browser tests**, on the Chromium of this container, older than the pinned one: 51 passed, 6 failed in the full run. Two are "labels stay inside their element boxes", as before in this container. The other four (three in `earthing-design.spec.ts`, one in `editing.spec.ts`) passed when they were run again alone. Two of them had run into the time limit of 180 s. The cause was not looked into, and the full run was not repeated.
- Not run: the rest of `npm run check` (only the format check, which passed), as no frontend file changed, the Storybook build, `cargo check`, the packaged app, Windows and macOS.

# 6. Review of the migration

*Current (2027-01-02, commit `3ffb97e` of `master`).* Part of the [code study](README.md). A report for the owner. It decides nothing and changes nothing.

How to read it: what is stated here was checked in the code, by a run, or in the results on GitHub. Where a statement only repeats a document, it says *(from the documents)*. "Old program" is v1.1.2 and the last GTK version on the branch `archive/gtk`.

## 1. Verdict

- **Complete?** Yes for the functions. I found no function of the old program that is missing without a decision. Opening a file by dropping it on the window is written but was never checked in the packaged application. The user manual still describes the old window.
- **Can the results be trusted?** For radial LV and MV networks with one or more sources: yes, more than those of the old program, which had proven errors. Many calculations have an independent check. Some parts have none (section 3.3), and some known limits are on the unsafe side (section 9).
- **Code in good order?** Yes. The layers are held by tests, and both faults of the first study are corrected. Two structure findings are open by decision (F9, F15).
- **Biggest gap found:** a project with a three-winding transformer, an impedance, an inductance or an XWard equivalent gets no rules check at all. The old program had the same gap.
- **Before a release:** the manual, the release notes, the checks on clean machines, a first run of the release workflow, and a decision on the unsafe limits. I found no fault that gives a wrong calculated result or loses data.

## 2. Completeness against the old program

Checked by comparing the actions, dialogs, element codes, fields and settings of v1.1.2 with the commands and services of today. I did not operate every function by hand.

| Area | State today | Remark |
| --- | --- | --- |
| Files: new, open, recent, save, save as, unsaved changes | There | Saving is safer: a temporary file is read back, the old file is kept as `.bak` |
| Open by file manager or command line | There | Drag and drop: in the code ([`native.ts:179`](../../modern/src/services/native.ts#L179)), never checked in the packaged application |
| Several windows | Replaced | Several projects in one window ([ADR 0021](../decisions/0021-desktop-vertical-slice.md)) |
| Elements | There, all 32 old types | One type is new (single-phase transformer). An unfinished motor type was already switched off in v1.1 |
| Drawing: insert, wire, move, rotate, copy, assemblies, sheets, references, renumbering, undo | There | New: reusable blocks. Undo now covers every part of a project |
| Properties, equipment library, user library, load profiles | There | New: many more library items |
| Analysis: three power flow methods, short circuits, diagnostics | There | New: the analysis runs on a copy, can be cancelled, and the drawing stays usable |
| Results on the drawing | Replaced | An overlay in place of elements that were added to the drawing ([ADR 0067](../decisions/0067-network-graphs-results-overlay-and-drawing-modes.md)) |
| Rules check | There | 62 rules in place of 15 |
| Protection coordination and curve editor | There | New: checks of the selected devices in the same view |
| Report, drawing PDF, bill of quantities, pandapower file | There | The settings `Reports.export_*` are replaced by the definition of the report ([ADR 0031](../decisions/0031-report-definition-and-settings-refresh.md)) and separate exports ([ADR 0083](../decisions/0083-report-tab-and-separate-exports.md)) |
| Printing | Replaced | Through the PDF viewer of the system ([ADR 0024](../decisions/0024-analysis-results-reports.md)) |
| Splash screen | Left out on purpose | [ADR 0027](../decisions/0027-distribution.md) |
| Help | There | It opens the online manual, which describes the old window |
| Import of a spreadsheet | Not a loss | The dialog was in the old code, but nothing opened it |
| Installers: Windows, Flatpak, Snap | In work | Built or prepared, not published (section 8) |

New without a counterpart in the old program: earthing systems and earth networks, zone solver, design of earth electrodes, selectivity, let-through checks, MCP server for AI assistants.

**Missing plainly:** nothing of the old program, apart from a manual that fits.

## 3. Results

### 3.1 What I compared

The sample projects as v1.1.2 delivered them, calculated with the last GTK version and with the version of today. Examples:

| Project, place | Value | Old | Today |
| --- | --- | --- | --- |
| Kerala sample, B4 | Largest three-phase fault | 6.52 kA | 6.90 kA |
| Kerala sample, B4 | Largest line to ground fault | 1.139 kA | 1.389 kA (+22 %) |
| Kerala sample, B4 | Smallest three-phase fault | | +9.3 % |
| `sample.gepro`, A1-B1 | Voltage drop | 1.09 % | 0.13 % |
| `sample.gepro`, W2 | Loading | 1.9 % | 2.4 % |

So a user who opens an old project **sees other numbers**. That is intended, but the release notes must say it. Some inputs change on opening too, for example the resistance of cables (0.32 to 0.314 Ω/km) and the material of a bus trunking from the library.

### 3.2 Why they differ

The grouping follows the decisions *(from the documents)*. I did not work out which decision moves which single number of the table.

| Group | What changed | Decisions |
| --- | --- | --- |
| Errors of the old program | Critical and other errors of the calculation audit | [0034](../decisions/0034-calculation-corrections-c1-c4.md), [0035](../decisions/0035-calculation-corrections-high-medium-low.md), [0099](../decisions/0099-results-that-could-be-wrong.md) |
| Short circuit method | Voltage factors, motors as impedances, generators | [0033](../decisions/0033-iec60909-voltage-factors.md), [0051](../decisions/0051-motors-as-impedances-in-the-short-circuit.md), [0084](../decisions/0084-generator-earth-faults-and-neutral-impedance.md), [0094](../decisions/0094-networks-supplied-only-by-generators.md) |
| Voltage | 433 V transformers on a 415 V system, voltage drop from the transformer, taps | [0036](../decisions/0036-transformer-system-voltage-and-voltage-drop.md), [0095](../decisions/0095-transformer-taps-in-the-load-flow.md), [0096](../decisions/0096-voltage-limits-at-loads-and-final-tap-position.md) |
| Line data | Ratings from the published tables, temperature, return through armour | [0041](../decisions/0041-cable-current-ratings-from-published-tables.md), [0056](../decisions/0056-line-data-temperature-armour-return-and-defaults.md), [0063](../decisions/0063-bus-trunking-r-temperature-and-element-defaults.md) |
| Earth faults | The real way back of the current, earth networks, neutral and PE as conductors | [0038](../decisions/0038-earth-fault-return-path-and-epr.md), [0047](../decisions/0047-earth-networks.md), [0086](../decisions/0086-multiphase-zone-solver.md), [0108](../decisions/0108-earthing-system-of-the-supply-in-service.md) |
| Protection | Each fault with the curve that detects it, selectivity, rated current of a circuit | [0059](../decisions/0059-let-through-data-and-short-circuit-selectivity.md), [0091](../decisions/0091-each-fault-with-the-curve-that-detects-it.md), [0106](../decisions/0106-rated-current-of-a-circuit-with-an-rccb.md), [0107](../decisions/0107-devices-without-a-usable-trip-curve.md) |

### 3.3 How the results are checked

| Check | Covers | Independent of this program? |
| --- | --- | --- |
| Regression baseline, 24 projects | Every result, report and drawing stays as approved | No. It finds changes, not errors |
| OpenDSS, 8 test files | Return path and neutral, transformers, taps, single-phase circuits, power balance | Yes |
| IEC TR 60909-4 (LV network, MV network with motors), IEC 60909-3 Annex B | Three-phase and line to earth short circuit | Yes, published examples |
| IS 732, IS 3043, IEC 60269-1 tables | Cable ratings, correction factors, fuse gates | Yes, published tables |
| IEEE 80 Annex B, formulas for rods and strips | Resistance and touch voltage of electrodes | Yes |
| Maker tables (Legrand, 374 pairs) | Selectivity by curves | Yes, for one maker *(number from the documents)* |
| Hand calculations in the tests | Loops, IT faults, voltages at loads, generators | Partly: same authors |

**No independent check found for:**

- the time series as a whole (each step is the checked load flow, but the chain of profiles and statistics is tested only against itself);
- selectivity worked out from let-through energy and peak (backlog C54), and for all makers but Legrand;
- the voltages on LV boards during an HV earth fault (rules E-14, E-15, E-22): the tests compare shown and judged values, and some cases by hand;
- the earth potential rise of a station with overhead lines; the test of IEC 60909-3 leaves it out and says so;
- the library data as a whole (C191; example there: a breaker with 10 kA in the library and 6 kA in the maker's sheet).

## 4. Findings F1 to F17 of the structure audit

Each was looked up in the code. The list is in the [audit](../audits/2027-01-01-code-structure.md).

| Finding | State | Evidence |
| --- | --- | --- |
| F1 rated current from an RCCB | Done | `circuit_class` asks `circuit_devices`, which passes over an RCCB |
| F2 faulty part of a trip curve | Done | `evaluate_curves` gives no curve if any part has an error |
| F3, F4 old settings in elements | Done | `restore` calls `refresh_element_settings`; every line recalculates |
| F5 double references | Done | `removeprefix` in both places |
| F6 loader in one place | Done | `current_form` in `persistence/migrations.py` |
| F7 directions of the packages | Done | `test_layers.py`, with three named exceptions for drawings |
| F8 statistics as numbers | Done | Report and app read `statistics` |
| F9 combined view worked out twice | **Open by decision** | `coordinationgraph.py` and `combined.ts` |
| F10 steps to build a network | Done | `NetworkModel.of_project` in all places |
| F11 `GenericLine` | Done | `line.py:591` |
| F12 one library search | Done | MCP calls `library.catalogue` |
| F13 earthing preset | Done | `apply_new_earthing_presets` in the engine |
| F14 names for laying types | Done | `line.py:85` |
| F15 one function for all curves | **Open by decision** | `core/protection.py:476`, 315 lines |
| F16 list of the project parts | Done as decided | The list stays; `test_undo_of_every_part.py` guards it |
| F17 small repetitions | Done for the points I looked up | The unused class is gone; the text comparisons without a comma are gone |

## 5. The 11 rules of `AGENTS.md`

| Rule | Verdict | Evidence |
| --- | --- | --- |
| 1 Correct analysis first | Kept | The number tolerances of the baseline are those of its first version (history of `tools/baseline/compare.py`). One limit for comparing pictures was added. Approval of changed values is *(from the documents)* |
| 2 Python owns engineering state | Kept with one exception | F9: axis, factors and shifted curves of the combined view are in TypeScript too. No verdict or limit is. Small: two element codes in `useShell.ts` |
| 3 One writer | Kept | All writes go through `Session.execute`, called from four places; MCP uses the same dispatcher |
| 4 Command is the unit of undo | Kept | No undo code in the engine. One test for each stored part |
| 5 Old files keep loading | Kept | Section 7. Outside the loader I found one default for old data, in the earthing design ([`layout.py:540`](../../gelectrical/design/earthing/layout.py#L540)); the rest are notes |
| 6 Headless engine | Kept | No import of GTK, Tauri, MCP or `modern`; `test_layers.py`, `test_headless_import.py` |
| 7 No code from data | Kept | No `eval`, `exec` or `pickle`; `test_security.py` reads every Python file |
| 8 EngineeringUI boundary | Kept | `check_boundaries.mjs` passes for 142 files |
| 9 Document decisions | Kept with exceptions | 108 decisions. Some statements are out of date (section 9.4) |
| 10 Report honestly | Cannot be proven from code | The validation log lists in each entry what was not run |
| 11 Clean and simple | Kept with exceptions | F9 and F15. No replacement of library code and no call of a private pandapower function found |

pandapower is corrected from outside in several places, for example generators that are replaced by grids in a copy, or the power of the grid that is worked out again. Each place says why. This is the price of a solver without neutral and PE, and the main thing to check when pandapower gets a new version.

## 6. Simplicity

### 6.1 Numbers

Lines of code, without tests:

| Part | v1.1.2 | `cbe9646` | Today |
| --- | --- | --- | --- |
| Engine (old: with the GTK window) | 17,928, and 2,861 of window files | 48,010 | 47,635 |
| Backend with MCP | – | 7,760 | 7,691 |
| App (TypeScript, Vue) | – | 27,002 | 27,069 |
| Rust | – | 910 | 910 |
| EngineeringUI | – | 12,753 | 12,753 |
| Python test functions | 0 | 1,623 | 1,659 |
| App and package tests (TypeScript) | 0 | 331 | 334 |

Engine today by package: `model` 21,639, `reports` 8,147, `elementmodel` 7,017, `core` 4,777, `design` 3,225, `symbols` 1,301, `persistence` 1,265.

| Functions (engine and backend) | v1.1.2 | `cbe9646` | Today |
| --- | --- | --- | --- |
| Number, median length | 747, 9 lines | 2,965, 7 lines | 2,931, 7 lines |
| Longer than 100 lines | 22 | 7 | 7 |
| Longest | 722 (time series) | about 400 | 315 (curves, F15) |

The program is about five times as large as the old one, tests not counted. It does much more, but the size itself is a cost for one owner.

### 6.2 The longest and most complex functions, read

| Function | Lines | Easy to follow? |
| --- | --- | --- |
| `get_protection_model`, `core/protection.py` | 315 | Each of its four branches yes, the whole no: the same tables are repeated. F15 |
| `LTCableIEC.__init__`, `elementmodel/line.py` | 288 | Yes. A list of fields and choices |
| `plan_svg`, `reports/earthingplan.py` | 192 | Yes, with numbered steps, but dense. Drawing only |
| `render_svg`, `reports/graph.py` | 146 | Yes. Drawing only |
| `coordination_dataset`, `model/coordination.py` | 123 | Medium. Four steps, but many parameters that depend on each other |
| `Switch.set_text_field_value`, `elementmodel/switch.py` | 119 | **Hard.** Some forty assignments of the state of fields, the same pattern again and again, from the old program. The place where I would expect the next mistake |
| `setup_global_nodes`, `model/networkmodel.py` | about 90 | Medium. Old code, seven tables filled in one pass. Correct in all projects, but it is the base of everything |
| `_validate`, `validate_let_through`, `validate_database_item` | 60 to 80 | Yes. Long lists of simple checks |
| `first`, `model/itfaults.py`; `nearest_below`, `model/topology.py` | 40 to 60 | Yes. Steps with reasons |

Large modules: `line.py` has 2,098 lines and holds four line types; it can be read one class at a time. In the app, `SchematicView.vue` (1,174), `useEarthingDesign.ts` (1,031) and `PlanView.vue` (992) are the largest. I did not read these three in full.

### 6.3 Duplicates, special cases, unused code

- Duplicates: F9 and the tables of F15. I found no others that matter.
- Special cases that remain have a reason in the code: isolated neutrals, generators, single-phase transformers, contactors without a relay, three-winding transformers.
- Without a caller in the product: `ElementModel.get_text_field` ([`element.py:122`](../../gelectrical/elementmodel/element.py#L122)), and `split_message`, which only tests use. No effect.

## 7. Old files

- I loaded all 33 sample files of the releases v1-RC.1 to v1.1.2. Each loads with the same number of elements, and the analysis and, where the analysis completes, the rules check run.
- The sample of v1-beta.1 and v1-beta.2 (2022) does not load. It did not load in the last GTK version either.
- **Thin spot:** the sample files in the repository were saved again in the new format. Files of the old format in the tests are all made by scripts, so no test loads a file that an old release wrote. *Suggestion:* add the samples of v1.1.2 as load tests.
- A file saved today cannot be opened by v1.x, which refuses another file version. The release notes should say so.

## 8. Tests

**Well covered:** calculations, rules, earthing, undo, protocol, MCP (also through a real client), reports, and the main ways through the app in a browser with the real backend.

**State at this commit:** on GitHub all of these passed for `3ffb97e` (2027-01-02): baseline, engine and service tests on Linux; engine and service tests on Windows; frontend tests; browser tests; build, installation and start of the packaged application on Ubuntu 22.04 and on Windows.

My own run of the engine and service tests at this commit, on Linux: 4,187 passed, 24 expected failures, 2 skipped, none failed. The expected failures compare an approximate formula for cable ratings with the printed table; the program uses the table ([ADR 0041](../decisions/0041-cable-current-ratings-from-published-tables.md)). I did not run the baseline myself.

**Thin:**

- Files written by old releases (section 7).
- The Rust bridge: 2 unit tests, and no workflow runs them or the Rust checks named in `docs/testing.md`. The start of the packaged application covers the normal way.
- Browser tests run only in Chromium. The packaged application uses WebKit on Linux and macOS.
- One browser test failed once on GitHub today (commit `6b884e7`, connection reset in the time series test) and passed on other runs. It looks like a disturbance of the test set-up; I did not find the cause.

**Runs only on GitHub:** the regular test on Windows and the installation of the packages.

**Never run:** the release workflow (0 runs), so also Snap, and macOS in any form. AppImage and Flatpak were built by hand once; the Flatpak window was not seen to work *(from the documents)*. No package was tried on a clean machine. File dialogs, unsaved changes and opening by double-click were checked by the owner on Windows *(from the documents)*, not on Linux.

## 9. Open work

### 9.1 Before a release

| Item | Practical effect |
| --- | --- |
| User manual (R01) | The help opens a manual whose pictures and text show the old window |
| Release notes (R02) | Users see other results for old projects. Name the reasons, the changed inputs, and that v1.x cannot open new files |
| Sign-off of the migration (R02) | Formal end; needs the owner |
| First run of the release workflow | It was never run. Do it with a test tag, so that errors do not meet users |
| Clean machines, drag and drop, Linux dialogs (R03) | A missing system library shows only there |
| Signing for Windows (R04) | Without it Windows warns at each installation. The owner decides if that is acceptable |
| Show or correct the limits on the unsafe side | See the next table. A user must at least be able to read them |
| Rules check with three-winding transformers and impedances | Today none of the 62 rules is checked in such a project. Correct it, or say it in the manual |
| Sheet numbers after a deletion | Wrong sheet numbers on printed drawings. Small correction |
| Load tests with real old files | Protects the files of the present users |

Known limits that are **not on the safe side** *(effect from the backlog)*:

| Limit | Effect |
| --- | --- |
| C189 breaker without let-through data | The heating of a cable can be up to three times too low in the check of a short circuit below half a cycle |
| C43 steel armour without reactance | Earth fault current somewhat high, so a disconnection can pass wrongly |
| C71 selectivity across a Dyn transformer | A fault between two phases is not checked; a pair can be shown as selective and is not |
| C183 Legrand DPX3 in position *High* | Cable check with 0.01 s in place of about 0.06 s |
| C187 DC peak of a fault | The upper breaker can trip although the curves show selectivity |
| Circuit behind a small transformer without a device of its own (D5 of ADR 0106) | It gets the limit of 5 s |
| C191 library data not verified | Breaking capacity of single items can be too high |

### 9.2 After a release

| Item | Practical effect |
| --- | --- |
| C07, C17 zero sequence data of three-winding transformers | Earth faults below them |
| C198 several fields in one command | An AI assistant can get another cable size than it asked for, without a message |
| C174 earth faults of devices fed from both sides | Rules can fail without need |
| C04, C19 capacitances and isolated networks | More exact first fault current of IT systems |
| C99, C100, C126, C135 | Cases that are not calculated today; a message says so |
| F15 curve tables | Less risk of a typing error when a curve type is added |
| Rust checks and WebKit in the tests | Errors of the Linux window are found before the user does |

### 9.3 Optional

New studies and rules (C13, C128, C133, Q03), more library data (C102 to C104, C109), design modules of the roadmap, F9, stores (Flathub, Snap), macOS.

### 9.4 Entries that seem out of date

- [Backlog](../backlog.md): the header says 2026-12-31, but entries of 2027-01-02 are in it.
- Q06 asks for test projects with a source out of service, an open switch and a changeover in position 2. `cov_earth_topology` has these. Only the let-through data across a transformer seems open.
- R03 asks if "Windows pending" is still open: no, the package is installed and started on Windows by the workflow `sidecar`.
- C07 does not say that the whole rules check is missing.
- `AGENTS.md` lists A02, A06 and A07 as open. The [feature inventory](../migration/feature-inventory.md) has them as checked on Windows on 2026-12-04. Only A03 (drag and drop) is open there.
- [Roadmap](../roadmap.md): *Protection coordination assistance* is listed as future work; a large part is built.

## 10. What I did not check

- No function was operated by hand in the packaged application, and no package was installed by me.
- Single library values against data sheets, and the text of standards.
- Whether the approvals named in the decisions were given.
- Speed with large projects, and the three largest modules of the app in full.
- `npm run check`, the browser tests and `cargo check` were not run by me; I rely on the GitHub results for the same commit.

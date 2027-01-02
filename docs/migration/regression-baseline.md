# Regression baseline

Status: sections 1–6 define the baseline; section 7 is **current** (implemented
in milestone M1 on 2026-11-26 with Python 3.12.16 and pandapower 3.2.1;
re-baselined in M1b on 2026-11-26 with Python 3.14.10, pandapower 3.5.6 and
WeasyPrint 70.0 after owner approval of the
[difference report](validation.md)).
Navigation: [migration index](README.md) · [testing guide](../testing.md) ·
[implementation plan](implementation-plan.md#m1--regression-baseline-and-test-scaffold).

The baseline is the numerical and functional oracle for the migration. It is
captured from the **current GTK-coupled code** so that every later refactor is
compared against the behaviour users have today.

## 1. Inputs

| Set | Location | Purpose |
| --- | --- | --- |
| Sample projects | `sample_files/**/*.gepro` (3 files) | Real user-style projects |
| Coverage projects | `tests/projects/*.gepro` (to create) | Every registered element code, every analysis mode, earthing types, cross-sheet references, assemblies, out-of-service elements, multiple load profiles, advanced elements |
| Edge projects | `tests/projects/edge/*.gepro` (to create) | Empty project, unconnected ports, islanded network, missing load profile, unusual field values, many sheets |
| Malicious projects | `tests/projects/malicious/*.gepro` (M3) | Must be rejected safely after M3; excluded from the legacy capture |

Coverage gaps in the current samples (to close with coverage projects):
generators, static generators (1ph/3ph), motors (1ph/3ph, generator-based),
3-winding transformers, impedance/inductance, shunts, ward/xward, changeover
switch, contactor, asymmetric loads, 3-phase (asymmetric) power flow,
time-series power flow, power flow with diversity, TT/IT earthing.

## 2. Captured artefacts per project

Stored as canonical, sorted JSON under `tests/baseline/<project>/`.

| Artefact | Content | Comparison |
| --- | --- | --- |
| `model.json` | Canonical project model after load: sheets, page fields, elements (code, position, orientation, ports, all field values, derived field state: selection lists, enabled flags) | Exact (floats via tolerance table) |
| `roundtrip.json` | Model after save → load | Must equal `model.json` exactly |
| `topology.json` | Node sets as sorted lists of `(page, index, port)` plus reference joins; graph edges; upstream/downstream maps for each element | Exact set equality (node numbering normalized) |
| `pp_<mode>.json` | pandapower input tables for power flow, line-fault and ground-fault nets (bus, line, trafo, trafo3w, switch, ext_grid, gen, sgen, load, shunt, impedance, ward, ...), columns sorted | Numeric tolerance |
| `diagnostics.json` | Diagnostic message structures | Exact text, sorted |
| `pf.json` | `res_bus`, `res_line`, `res_trafo`, ... for each power flow method enabled | Tolerance |
| `timeseries.json` | Aggregated time-series outputs used by results and graphs | Tolerance |
| `sc_sym.json`, `sc_lg.json` | Short-circuit results (max/min) per bus/branch | Tolerance |
| `results.json` | Every element's `res_fields` after `update_results` (values, units, captions) | Tolerance for values; exact for captions/units (wording, section 6.2) |
| `node_results.json` | Node display results | Tolerance |
| `rules.json` | Rules-check pass/fail sets per rule caption and element | Exact |
| `curves.json` | Evaluated protection (line/ground) and damage curves per element, polygon vertices | Tolerance |
| `renumber.json` | Element references after each renumber mode | Exact |
| `report.txt` | Text extracted from the report PDF (dates removed) | Exact after normalization |
| `drawing_*.png` | Each sheet of the drawing PDF rasterized at fixed DPI | Pixel diff threshold |
| `environment.json` | Python, pandapower, NumPy, SciPy, pandas, Shapely, NetworkX versions, pixi lock hash, platform | Informational; mismatch reported |

## 3. Tolerances

Values are compared as `|a - b| <= abs_tol + rel_tol * |b|`.

| Quantity | abs_tol | rel_tol | Rationale |
| --- | --- | --- | --- |
| Element field values from element calculations (impedances, ratings, derating) | 1e-12 | 1e-9 | Deterministic float arithmetic |
| pandapower input parameters | 1e-12 | 1e-9 | Copied from fields |
| Bus voltage magnitude (p.u.) | 1e-8 | 0 | Newton-Raphson convergence tolerance (pandapower default 1e-8 MVA mismatch) |
| Voltage angle (degrees) | 1e-6 | 0 | Solver tolerance |
| Branch currents (kA), powers (MW/Mvar) | 1e-9 | 1e-6 | Solver tolerance relative to magnitude |
| Loading, losses, voltage drop (%) | 1e-6 | 1e-6 | Derived from the above |
| Short-circuit currents (kA), impedances (Ω) | 1e-9 | 1e-7 | Direct linear algebra |
| Curve points (A, s) | 1e-12 | 1e-9 | NumPy evaluation |
| Polygon vertices | 1e-9 | 1e-9 | Shapely operations |
| Drawing raster | — | ≤ 0.1 % differing pixels at 150 DPI after anti-aliasing tolerance | Font hinting differences |
| Drawing raster, headless engine with Cairo toy text (M2) | — | ≤ 1 % differing pixels at 150 DPI after anti-aliasing tolerance | Glyph rendering differs from PangoCairo (kerning, synthetic bold); geometry is identical. Owner decision 2026-11-27 ([ADR 0018](../decisions/0018-headless-engine-split.md)); applies only to headless captures with `text_backend` `cairo` |

Sign of zero (M3, owner decision 2026-11-27): text values (formatted result
strings such as `'1.0 < -0.0'`) and `report.txt` are compared after writing
exact-zero tokens `-0`/`-0.0` as `0`/`0.0`
(`canonical.normalize_signed_zero`). Numbers already compare equal
(`-0.0 == 0.0`); the sign of an exact zero in formatted text differed between
CI runners for `edge__unconnected` and `edge__unusual_values`. No tolerance
changes and no other value is affected.

Tolerances apply to repeat runs in the same environment. When dependency
versions change (for example a pandapower update), differences larger than the
tolerances are investigated, explained in the validation log and the baseline
is regenerated only with an explicit note of what moved and why. A baseline is
**never** regenerated to make a refactor pass.

## 4. Normalization rules

- Sort dict keys and set members; convert NumPy types to Python numbers.
- Replace global node numbers by canonical node keys (sorted port tuples).
- Remove timestamps, file paths, program versions and creation dates.
- Represent `NaN`/`inf` explicitly (`"NaN"`, `"Infinity"`).
- Record pandapower warnings separately; they are not failures.

## 5. Use during migration

| Milestone | Check |
| --- | --- |
| M1 | Capture twice on the current environment (Python 3.12, pandapower 3.2.1); must be identical within tolerance |
| M1b | Compare after the Python 3.14 / latest pandapower upgrade; explain every difference; re-baseline after owner approval |
| M2 | Headless engine output equals baseline (legacy GTK app also still equal) |
| M3 | Curves, rules and results unchanged with the safe evaluator |
| M4 | Service-driven load/analyse/save equals baseline; service-saved files load in legacy app with equal results |
| M9–M12 | Values displayed in the UI equal baseline (Playwright reads displayed values for selected elements) |
| M13 | MCP-built network reproduces baseline results |

## 6. Intentional changes

The baseline holds two kinds of data, and each kind has its own route
([ADR 0057](../decisions/0057-baseline-wording-split.md)):

- **Values and structure**: every number, every pandapower table, topology,
  rule pass/fail sets, element references, field values, selection lists
  and the set of keys and elements. This section's route below.
- **Wording**: what the user reads but no calculation uses: captions, units
  of display, tooltips and rule messages, plus report text
  whose numbers stay the same and in the same order. Section 6.2.

An intentional change of engineering behaviour (for example fixing D8 or
changing display-node handling) requires:

1. An ADR describing the change and the engineering justification.
2. A before/after table of affected values on the sample and coverage projects.
3. Owner approval.
4. A baseline update in the same pull request, referencing the ADR.

### 6.1 Pending baseline update (current)

The project `cov_generator_supply` moves again with C155 ([backlog](../backlog.md)).

Applied on 2027-01-02, approved by the owner on the same day, 14 files ([validation log](validation.md)): a circuit behind a transformer does not take the rated current of the device in front of it ([ADR 0106](../decisions/0106-rated-current-of-a-circuit-with-an-rccb.md) D5, C193). No rule verdict changes:

| File | Change |
| --- | --- |
| The six `results.json` and `report.txt` of `cov_multisheet` | X1: limit of the disconnection time 0.4 to 5 s, and its text |
| The six `results.json` and `report.txt` of `sample__sample` | W5: text only, "In 80 A" is left out. The limit stays 5 s |

Before that: applied on 2027-01-02, approved by the owner on the same day: the engine has no undo any more ([ADR 0109](../decisions/0109-undo-by-snapshots-only.md)). No result and no verdict changes:

| Change | Projects |
| --- | --- |
| `undo.json` is removed. Labels, undo and redo of the service commands are tested in `tests/services/test_undo_labels.py` and `test_undo_of_every_part.py` | All 24 |
| `renumber.json`: the entries `undo_text` and `undo_restores` are removed (144); the references stay | All 24 |

Before that: applied on 2027-01-02, approved by the owner on the same day as a one-time update, `model.json` and `d8.json` of 24 projects and `undo.json` of one ([validation log](validation.md)). No result and no verdict changes:

| Change | Projects |
| --- | --- |
| The entry of the unused setting `export_results` is removed (24 entries) | All 24 |
| `load_profile` of 9 elements is the first profile of the project, `load_prof_1`, as loading sets it now. Before: 0, or a profile that the project does not have | `cov_generation` (2), `cov_generator_supply` (3), `cov_static_generation` (2), `edge__missing_loadprofile` (2) |
| `d8.json`, the record of what loading changes in a file, lists these 33 entries | All 24 |
| `undo.json`: 18 counts of differences are 1 or 2 lower, as the unknown profile is not there any more | `edge__missing_loadprofile` |

Before that: applied on 2027-01-02, approved by the owner on the same day, 13 files ([validation log](validation.md)): a source out of service no longer counts beside one in service ([ADR 0108](../decisions/0108-earthing-system-of-the-supply-in-service.md) section 4, C197). No current, voltage or time moves, and no other verdict:

| File | Change |
| --- | --- |
| `results.json` of the six runs of `cov_earth_topology` | T3 gets the *L-G fault current share on HV side* 0.577 |
| `rules.json` of the six runs of `cov_earth_topology` | Generator G5, out of service, is no longer listed at E-02 (passed before) |
| `report.txt` of `cov_earth_topology` | The same, T3 alone in the row of the sources, and the electrode of B4 is RA instead of E |

Before that: applied on 2027-01-02, approved by the owner on the same day, 15 files ([validation log](validation.md)). No current, voltage, time or verdict moves:

| File | Change |
| --- | --- |
| `results.json` of the six runs and `report.txt` of `cov_earth_topology` and `cov_generator_supply` | The earthing system of a place is that of the source that supplies it ([ADR 0108](../decisions/0108-earthing-system-of-the-supply-in-service.md)). It stays TN-S, but another source is named for 25 elements. T5 and T6 get the *L-G fault current share on HV side* 0.577. The values are in the ADR |
| `model.json` of `sample__sample` | The empty entry `t_i_m` in the stored curve of an overload relay without instantaneous protection, as the lower time was missing in the list of hidden settings |

Before that: applied on 2027-01-01, approved by the owner on the same day as a one-time update: the axis title of a graph without a unit, *PF ()* to *PF*, in `graph_options` of 39 `results.json`, 512 places ([validation log](validation.md)). This section, as the wording tool does not take axis titles. With *PF ()* replaced by *PF*, the files before are the same as the files after, byte for byte. No value and no verdict moves.

Before that, also applied on 2027-01-01 and approved by the owner on the same day: F5 of the [evaluation of the code structure](../audits/2027-01-01-code-structure.md), on the branch `claude/structure-steps-1-2`. Two references in `renumber.json`, mode
*Selected elements only*. No calculated value and no verdict moves.

| Project | Element | Reference before | After | Why |
| --- | --- | --- | --- | --- |
| `sample__sample` | busbar 0,5 (A1-B1), selected | A1-B1 | A1-B2 | The number of a selected element is not free, as for all others there (Q1 to Q2, A1-Q3 to A1-Q5). A1-B1 was not recognised as used |
| `cov_multisheet` | line 0,5 (W1), selected, in the assembly A? | A?-W13 | A?-W1 | No reference starts with A?-W yet. W12 of another assembly was counted as A?-W12 |

Applied on 2027-01-01: prospective peak in the selectivity table of the report with the peak factor of the fault ([ADR 0059](../decisions/0059-let-through-data-and-short-circuit-selectivity.md)
addendum A1, C190), approved by the owner on 2027-01-01. Only `report.txt` of 9 projects changed: 49 values of this column and the note below the table. No result and
no verdict moved. The values before and after are in the [validation log](validation.md).

Before that, also on 2027-01-01: let-through data only within half a cycle, and the DC part of the fault current ([ADR 0059](../decisions/0059-let-through-data-and-short-circuit-selectivity.md)
addendum B, C182), accepted by the owner on 2026-12-31, and for the selectivity of Q1 on 2027-01-01. The values before and after are in the [validation log](validation.md):

| File | Change |
| --- | --- |
| `rules.json`, `results.json`, `report.txt` of `cov_generator_supply` | L-05 of W5 from passed to failed. No let-through results of W3, W4 and W5. Is of Q5 from 10.437 to 10.200 kA. In the coordination study Q1 above Q3, Q4 and Q5 goes from total to partial selectivity, Is 20.40 kA |
| `report.txt` of the projects with a selectivity table | The note says that the I²t there is without the DC part. Wording only (section 6.2) |

Before that:

Units with their symbols (C186, [validation log](validation.md)) were approved by the owner and applied on 2027-01-01. Only texts changed, no value and no verdict:

| File | Change | Route |
| --- | --- | --- |
| `model.json`, `results.json`, `node_results.json`, `rules.json`, `report.txt`, 226 files | Units, E-04 where it failed, report text | Section 6.2 |
| `model.json`, `results.json`, `node_results.json` with load profiles or time series | Axis texts in `graph_options`: *Time (Hr)* to *Time (h)*, *V angle (degree)* to *V angle (°)* | This section, as the wording tool does not take them |
| `rules.json` of `cov_earthing` | Title of E-04 in the *Passed* list: mm² | This section, as above |

Before that, stage 2 of [ADR 0094](../decisions/0094-networks-supplied-only-by-generators.md), was approved by the owner and applied on
2026-12-30 ([validation log](validation.md)):

| File | Change |
| --- | --- |
| `rules.json`, `results.json`, `node_results.json`, `report.txt` of `cov_earth_faults`, `cov_earthing`, `cov_generator_supply` | 57 verdicts from passed to *Not checked*, and no disconnection time, where only sets without their lowest current feed the fault |
| `sc.json`, `node_results.json`, `results.json`, `report.txt` of `cov_generation` | Smaller smallest faults: such a set beside a grid does not count |
| `model.json`, `d8.json`, `undo.json`, `report.txt` of the five projects with a set | The new fields X2, Ik sustained and Ik lowest |

The one before, C160, C163, C164 and C170, was approved by the owner and applied on 2026-12-30
([validation log](validation.md), [ADR 0097](../decisions/0097-first-release-clears-an-earth-fault.md)):

| File | Change |
| --- | --- |
| `results.json`, `report.txt` of `cov_earth_cases`, `cov_earth_faults`, `cov_earthing`, `cov_generator_supply` | Seven disconnection times 0.04 to 0.01 s: the first release clears the fault (C163) |
| `node_results.json` of `cov_earth_topology` | U1 and its limit at the node of the changeover switch (C164) |
| `rules.json`, `report.txt` of ten projects, `results.json` of `cov_advanced` | L-05 fails behind an MCB with a fault above its breaking capacity, and one disconnection time 0.001 to 0.01 s (C170) |

Before that, C154, C156 and C157 (releases switched off, changeover switches, load profiles), was approved by the owner and applied on
2026-12-30. The values and verdicts before and after are in the [validation log](validation.md). C158 moves nothing:

| File | Change |
| --- | --- |
| `report.txt`, `status.json` of `cov_generation`, `cov_static_generation`, `cov_generator_supply`, `edge__missing_loadprofile` | The report is written now (C157). No value moves |
| `results.json`, `rules.json`, `curves.json` of `cov_generator_supply` | An earth fault release that is off is not there (C154). 16 verdicts go to passed |
| `topology.json`, `results.json`, `rules.json`, `node_results.json`, `pf.json`, `report.txt` of `cov_advanced`, `cov_earth_topology`; `topology.json` of `cov_generator_supply` | The way of a changeover switch that is not selected does not count (C156). Verdicts of W8, W9, Q8 and Q41 move |

Before that, C151 to C153 (parts without a supply) and E-21 there, was approved by the owner and applied on 2026-12-30. No value and no verdict of an
element with a supply moves, [validation log](validation.md):

| File | Change |
| --- | --- |
| All of `edge__islanded` | Calculated for the first time |
| `edge__unconnected` | No made-up nominal voltage of 0.415 kV. V-04 of X2 is *Not checked* |
| `cov_multisheet` | V-04 of X13 and X14 is *Not checked* |
| `cov_generator_supply` | In the part with solar only: L-05 and L-06 of W21 are *Not checked*, no made-up nominal voltage |

Before that, rule V-11 (C149, [ADR 0096](../decisions/0096-voltage-limits-at-loads-and-final-tap-position.md)), was approved by the owner and applied on 2026-12-30:

| File | Change |
| --- | --- |
| `rules.json`, `report.txt` | New rule V-11 for each load. A warning for X3 of `edge__unusual_values` (87.36 %), else passed or *Not checked* |
| Balanced `results.json` of `cov_generator_supply` | New result *Tap position* of T11: 1 (limits -12 to 4), as in the hand calculation |
| `model.json`, `d8.json`, `report.txt` of all projects | New project settings *Lowest voltage at loads* and *Highest voltage at loads* |

No value or verdict that was there before moves.

Before that, C150 (rules that need a fault current are *Not checked* without a supply), was approved by the owner and applied on 2026-12-30. No
calculated value moves. The verdicts before and after are in the [validation log](validation.md):

| File | Change |
| --- | --- |
| `rules.json`, `report.txt` of `cov_multisheet`, `cov_advanced`, `edge__unconnected` | Verdicts or reasons of W13, W14, X13 and X14, of X10, and of X2 |
| `status.json` of `cov_multisheet` | A warning of a calculation with a missing fault current does not occur any more |

The ones before, [ADR 0095](../decisions/0095-transformer-taps-in-the-load-flow.md) (transformer taps, C146) and C147 (parts of the network that nothing
feeds), were approved by the owner and applied on 2026-12-30. The values before and after are in the [validation log](validation.md):

| File | Change |
| --- | --- |
| `pf.json`, `results.json`, `node_results.json`, `report.txt` of `edge__unusual_values` | Tap 4 x 2.5 % on HV has an effect: the LV side goes from 0.9998 to 0.9089 pu. No verdict moves |
| `pp_input.json`, `pf.json` of the 11 projects with a two-winding transformer | New column `tap_changer_type`. No value moves in the other 10 |
| `results.json`, `node_results.json`, `rules.json`, `report.txt` of `cov_multisheet`, `cov_advanced`, `edge__unconnected` | A note instead of nan and 0 in parts without a supply. L-02, L-03 and V-01 of 6 elements are *Not checked* there; L-07 is new there in the unbalanced runs. No calculated value moves |

Before that, [ADR 0094](../decisions/0094-networks-supplied-only-by-generators.md) stage 1 (networks supplied only by generators) and the texts of
C145, was approved by the owner and applied on 2026-12-30. No value of a project with a grid only moves. The values before and after are in the
[validation log](validation.md):

| File | Change |
| --- | --- |
| Balanced runs of `cov_earthing`, `cov_earth_faults` | The parts with generators only have load flow results. Rules L-02 and V-01 of 6 elements go from failed to passed. In `pp_input.json` the largest generator is the reference |
| Unbalanced runs of these two and `cov_generation` | Parts with a generator have no result, and a note says why. Rules that failed or passed on missing values are *Not checked* |
| `rules.json`, `report.txt` of these three | New rules V-09 and V-10 |
| `diagnostics.json` of 13 projects | Texts, and one message for each part without a source |
| `report.txt` of `sample__sample`, `sample__voltage_test`, `cov_two_wire`, `cov_neutral_currents` | Note on generators in an unbalanced run |

Before that, corrections C138 ([ADR 0086](../decisions/0086-multiphase-zone-solver.md)) and C131 and the title of rule V-08, was approved by the
owner and applied on 2026-12-29. No verdict moves. The values before and after are in the [validation log](validation.md):

| File | Change |
| --- | --- |
| `pf.json`, `results.json`, `node_results.json` of `edge__unusual_values`, both runs with diversity | Diversity counts what the loads draw, with their demand factor (C138). For example the loading of the transformer from 1.478 to 2.479 % |
| `model.json`, `curves.json`, `d8.json` of `sample__sample` | Lower trip curve of A2-Q1 is at least 1 ms (C131). The text of the curves of A1-Q1 to A1-Q4 has the same limit, and none of their points moves |
| `rules.json`, `report.txt` of `sample__sample`, `sample__voltage_test`, `cov_two_wire`, `cov_neutral_currents` | Title of V-08 |

The one before, [ADR 0093](../decisions/0093-cable-damage-curve-beyond-5-s.md) (rule L-04 in two parts), was approved by the owner and applied on
2026-12-28. No value moves:

| File | Change |
| --- | --- |
| `rules.json` of 96 runs, L-04 only | The reason is given. Two verdicts move: `cov_radial_lv` W3 from failed to *Not checked*, `cov_multisheet` W13 from passed to *Not checked* |
| `report.txt` of 14 projects | The same, the counts of verdicts, and 39 values of *Ik min* of lines in the coordination study that were empty |

The one before, [ADR 0086](../decisions/0086-multiphase-zone-solver.md) stage 5, was approved by the owner and applied on 2026-12-28. It adds the project
`cov_two_wire` (single-phase transformers) and changes no file of another project.

Before that, [ADR 0086](../decisions/0086-multiphase-zone-solver.md) (C123, power of the grid) and
[ADR 0091](../decisions/0091-each-fault-with-the-curve-that-detects-it.md) parts 5 and 6 (trip curves of generic breakers), was approved by the owner and applied on
2026-12-28. No verdict moves, and no damage curve of a line:

| File | Change |
| --- | --- |
| `results.json` of `cov_static_generation`, `edge__many_sheets`, `edge__missing_loadprofile`, unbalanced | Power of the grid includes the loads and generators at its own node: 23.6 to 4.6 kW, 8.0 to 9.6 kW, 4.0 to 5.6 kW |
| `curves.json`, `model.json`, `d8.json`, `undo.json` of 13 projects | Upper trip curve of generic breakers starts with the conventional time |
| `status.json` of `cov_advanced`, `cov_impedance`, `cov_trafo3w`, `cov_xward`, unbalanced | Place of the error in the code. These runs failed before too |
| `report.txt` | Note that Ward equivalents stop the calculation |

The one before, [ADR 0086](../decisions/0086-multiphase-zone-solver.md) stage 4 (N and PE in the unbalanced load
flow), was approved by the owner and applied on 2026-12-27. Only unbalanced runs change. No rule goes from passed to failed or back:

| File | Change |
| --- | --- |
| `pf.json`, `results.json`, `node_results.json` of `sample__sample`, `cov_static_generation`, `cov_multisheet`, `edge__unconnected` | Three phase loads and motors without a neutral are connected in delta. In the first two, values move by up to 0.017 % of loading |
| Unbalanced runs of `cov_radial_lv` | They find a solution now, so all their files are new. 19 checks go from *Not checked* to passed |
| `results.json`, `node_results.json` of the projects with an unbalanced run | New results *I PE*, *U N-PE* and *U PE*. IN only for a line with a neutral or PEN |
| `status.json` of `cov_advanced`, `cov_impedance`, `cov_trafo3w`, `cov_xward` | Place of the error in the code. These runs failed before too |
| `cov_neutral_currents` | New project |

Before that, [ADR 0091](../decisions/0091-each-fault-with-the-curve-that-detects-it.md) (rules for faults between
live conductors), was approved by the owner and applied on 2026-12-27. No verdict of an existing rule moves:

| File | Change |
| --- | --- |
| `results.json` of `cov_earth_faults` | Ik min of Q15 from 0.733 to 0.524 kA, as it includes the fault between phase and neutral |
| `results.json` of `cov_advanced` | Disconnection time of M9 from 0.01 to 0.001 s in the balanced runs, as only the earth fault counts |
| `results.json` of 5 projects | Text *Disconnection time from* names the earth fault |
| `rules.json` of 10 projects | New rule L-09. W5 of `sample__sample` and W7 of `cov_earth_faults` fail it, W8 of `cov_earth_topology` and W13 of `cov_multisheet` are not checked |
| `report.txt` of 13 projects | The same results and rules |

Before that, [ADR 0086](../decisions/0086-multiphase-zone-solver.md) stage 3 (neutral, source impedances,
L-N fault), was approved by the owner and applied on 2026-12-27. The values before and after are in the ADR
(*As built: stage 3*). No other stored value moves:

| File | Change |
| --- | --- |
| `results.json` of `cov_earth_faults` | Ik max of Q16 from 26.50 to 26.89 kA and of Q17 from 12.29 to 15.31 kA |
| `results.json`, `node_results.json` of `cov_earth_faults` | IT second fault current removed where the exposed parts have no earth; *Exposed parts* reads *Not connected to earth* (C115) |
| `rules.json` of `cov_earth_faults` | E-18 of W6 and X6 also in *Not checked* |
| `results.json`, `node_results.json` of 16 projects | New results `ikss_ka_ln_max`, `ikss_ka_ln_min` and, without neutral data, `ln_fault_path` |
| `model.json`, `d8.json`, `undo.json` of 20 projects | New busbar field `n_pe_joined` (*No*) and the counts of fields |
| `report.txt` of 13 projects | The same results and field, and the numbers of the rows below them |

The one before, ADR 0086 stage 1 (circuit phases), was
approved by the owner and applied on 2026-12-27. No calculated value moves: every other file, with all results,
node results, pandapower tables, curves and drawings, is the same.

| File | Change |
| --- | --- |
| `model.json` of 19 projects | New field *Circuit phases* (*Inherit*) of 169 lines and switching devices; more options of *Phase* at 12 elements; caption *Rated voltage (line-neutral)* of one motor is now *Rated voltage* |
| `d8.json`, `undo.json` of the same 19 | The new field in the lists and counts of fields |
| `rules.json`, 42 files of 8 projects | New rule V-05 in *Passed*; new warning V-08 at devices with one or two poles without *Circuit phases*. No entry of another rule changes |
| `report.txt` of 13 projects | The new field and the numbers of the rows below it; V-05 and V-08; the message that single phase loads are divided over three phases in a balanced run |

The one before, [ADR 0084](../decisions/0084-generator-earth-faults-and-neutral-impedance.md)
(generators in the L-G fault), was approved by the owner and applied on 2026-12-25. The values before
and after are in the ADR. No load flow, three phase or L-L value moves:

| File | Change |
| --- | --- |
| `node_results.json`, `results.json`, `sc.json` of `cov_earth_faults`, `cov_earthing`, `cov_generation` | L-G results at the nodes fed by generators, and Ik max, Ik min and disconnection times that use them. In `sc.json` the generators are rows of `res_ext_grid_sc`, no longer of `res_gen_sc` |
| `rules.json` of the same three | L-04, L-06, P-01 and P-02 of the lines and loads named in the ADR |
| `report.txt` of `cov_earth_faults`, `cov_earth_topology`, `cov_earthing` | The same results, and the new generator fields |
| `model.json`, `d8.json`, `undo.json` of these four projects | New generator fields `x0_pu`, `r0_ohm`, `rn_ohm`, `xn_ohm`; *Impedance* in `neutral_earthing` |

The one before, approved by the owner and applied on
2026-12-24 (validation log, same date), changes report text only. No value moves:

| File | Change |
| --- | --- |
| `report.txt` of `sample__sample`, `cov_multisheet`, `cov_radial_lv`, `cov_earth_cases`, `cov_earth_faults`, `cov_earth_topology`, `cov_earthing`, `cov_advanced` | New section *Protection coordination* ([ADR 0078](../decisions/0078-protection-coordination-in-the-report.md)) |
| `report.txt` of `cov_advanced`, `cov_earth_topology`, `cov_earthing` | Lines *Reduced to N %* as CI gives them (backlog C97) |

The one before, approved by the owner and applied on
2026-12-24 (validation log, same date), only adds results. No present value moves:

| File | Change |
| --- | --- |
| `results.json`, `report.txt` of `cov_earth_cases`, `cov_earth_faults`, `cov_earthing` | New results `sel_lg_result` and `sel_lg_open` of 7 devices ([ADR 0076](../decisions/0076-selectivity-for-earth-faults.md)) |

The one before, approved by the owner and applied on
2026-12-24 (validation log, same date), holds two changes. No calculated value moves:

| File | Change |
| --- | --- |
| `rules.json`, `report.txt` of `cov_earth_cases`, `cov_earth_faults`, `cov_earth_topology`, `cov_earthing` | Rule L-04 of 19 lines from Passed to Not checked ([ADR 0077](../decisions/0077-line-rule-beyond-the-damage-curve.md)) |
| `curves.json`, `model.json`, `d8.json` of `cov_advanced`, `cov_radial_lv` | Curve of one generic gG fuse each ([ADR 0074](../decisions/0074-generic-gg-fuse-curves-by-monotone-interpolation.md)) |

Before that, [ADR 0071](../decisions/0071-report-schedules-drawings-and-shared-overlay-layout.md),
was approved by the owner and applied on 2026-12-23. No value moves. `rules.json` of 16 projects, `model.json` and `d8.json` of 21,
`report.txt` of 13:

| File | Before | After |
| --- | --- | --- |
| `rules.json`, V-01 | Voltage drop  < X % | Voltage drop % < 5 % (the project setting) |
| `rules.json`, L-03 | Line loss % < X % | Line loss % < 3 % (the project setting) |
| `rules.json`, P-01, P-02 | Automatic disconnection time of line (load) < X s | Automatic disconnection of line (load) within the permitted time |
| `model.json` | Field page *Reports* | Removed |
| `d8.json` | | `/proj_fields/Reports` listed as removed |
| `report.txt` | Elements, bill of quantities, load profiles, results | Sections of ADR 0071; the 511 element and result tables are the same |

The one before, ADR 0070, was approved by the owner and
applied on 2026-12-23: `report.txt` of 13 projects only, elements
sorted by number (B2 before B10), Yes/No for True/False, "–" for missing values, no
exponents, voltages as `1.04 pu ∠ -29.96°`, and line breaks between the cells of the
earthing and selectivity tables. No value moves.

Before that, ADR 0067 D1, was approved by the owner and
applied on 2026-12-23: the new input
`cpe` (*CPE Conductor*) of the generic line and bus trunking. Two projects,
`sample__sample` and `cov_radial_lv`, structure only: the field in
`model.json`, `alter_structure` of `r0n_ohm_per_km`, the field counts in
`d8.json` and `undo.json`, and the row *CPE Conductor* in `report.txt`. No
result, node value or rule moves.

Before that, the caption of rule P-03 in the *Passed* list
of `rules.json` (48 files of 9 projects), from *Breaker short circuit current <
Fault level* to *Device breaking capacity > Maximum fault current* (backlog C84),
was approved by the owner and applied on 2026-12-23. No value, verdict or element
list changed. In the other lists the wording tool had taken the caption in.

Before that, ADR 0065 D3 (*Not checked* for missing
data), approved by the owner on 2026-12-23, was applied on 2026-12-23
(validation log, same date): `rules.json` only, `cov_advanced` P-02 X10
(balanced runs) and `cov_multisheet` P-01 W13 moved from Failed to the new
*Not checked* group. No value and no other file changed.

Before that, ADR 0066 (places of an earth fault, grid
earthing, transformer *LV return earth*, E-19 as a warning), approved by the
owner on 2026-12-23, was applied on 2026-12-23 (validation log, same date):

- `results.json`, `node_results.json`: `cov_earth_cases` grid bus B1 Ik1,
  IE, UE and reduction factor, and the voltages its fault passes to B2, B4,
  B5, B6, B8, B9 (UE received, U2, Uf) with their limit basis; limit basis
  texts naming a grid bus fault (`cov_earth_faults`, `cov_earthing`); *UE
  received* 0 V at grid buses; the *L-G return path* label *Grid substation
  earth*.
- `rules.json`: E-19 caption; E-19 at T1, T2 of `cov_earth_topology`
  Failed to Warning; no element list changed.
- `model.json`, `d8.json`, `undo.json`: the transformer field
  `return_network` (*LV return earth*, *Automatic*).
- `report.txt`: the same results, label and field; four report texts
  whose numbers did not move went through `baseline-accept-wording`.

Only leaves that differ beyond the tolerance were taken from the Linux
capture; values within tolerance, `status.json` and the drawings (other
fonts here) kept their stored form. List new approved value changes here
until the next baseline update.

### 6.2 Wording changes (current)

A change that only alters wording needs no ADR, no before/after table and
no separate approval; it is reviewed with the code change like any other
text. The baseline tests keep the two kinds apart:

| Test | Fails on | Route |
| --- | --- | --- |
| `test_project_matches_baseline` | values and structure | section 6 |
| `test_project_wording_matches_baseline` | wording only | this section |

To take wording changes into the baseline, in the same commit as the code
change:

```powershell
pixi run -e test baseline-accept-wording --reason "Simulation captions"
```

The tool (`tools/baseline/accept_wording.py`) captures the projects (or uses
`--capture DIR`), copies only the wording leaves into `tests/baseline/`, and
appends the reason and the changed files to `tests/baseline/wording-log.md`.
`--dry-run` lists the files first. Every number and structure keeps its
stored value, so a capture whose values also changed still fails
`test_project_matches_baseline` afterwards.

What counts as wording (`WORDING_KEYS`, `DISPLAY_KEYS`,
`ARTEFACT_WORDING_KEYS` in `tools/baseline/canonical.py`):

| Where | Keys |
| --- | --- |
| Any JSON artefact | `caption`, `tooltip`, `unit` (including one added or removed) |
| Any JSON artefact | `status_floating` (the field is shown while an element is inserted; no calculation reads it) |
| `rules.json` | `message` (the elements that fail are stored apart from the message and stay strict) |
| `report.txt` | the whole text, when its numbers are the same and in the same order |

Not wording, even if it looks like text: field values (a selection such as
the earthing system), selection lists, element and rule sets, and the order
of list entries. Drawings stay under their pixel limit; a caption that is
drawn on a sheet changes pixels and is not accepted by the tool. Widening
the wording keys is a change of this section and needs an ADR.

A unit is wording because results are compared by value: a display unit
that changes while the value stays the same is a label fix (for example
line *Q* in MVAr, not "MW"). A unit change that comes with a scaled value
fails the values test.

## 7. Implementation (current, M1)

| Item | Location |
| --- | --- |
| Capture harness | `tools/baseline/capture.py` (one subprocess per project), `tools/baseline/headless.py` (drives the headless `ProjectModel`, PyGObject blocked, M2). The GTK capture (`tools/baseline/legacy.py`, which drove `MainWindow`) was retired in M15 (ADR 0030; branch `archive/gtk`) |
| Canonical form and tolerances | `tools/baseline/canonical.py` (section 3 table as constants) |
| Comparison | `tools/baseline/compare.py` (CLI and test helper) |
| Coverage project generators | `tools/baseline/build_*_project.py`, through the services. The script of the first projects needed the GTK application; it is in the git history up to commit `6915f5f` (`tools/baseline/build_projects.py`) |
| Coverage and edge projects | `tests/projects/*.gepro`, `tests/projects/edge/*.gepro` |
| Baseline | `tests/baseline/<project>/`, `tests/baseline/environment.json` |
| Test | `tests/test_baseline.py` (headless capture; until M15 also a GTK capture, and the headless one was `tests/test_headless_baseline.py`) |
| CI | `.github/workflows/quality.yml` |

Commands:

```bash
pixi run -e test test-baseline                       # capture afresh and compare
pixi run -e test baseline-capture --out /tmp/cap
pixi run -e test python tools/baseline/compare.py /tmp/cap tests/baseline
```

The headless comparison uses the same tolerances. Two differences are
expected and handled without widening any tolerance: GTK-only warnings
(`PyGTKDeprecationWarning`) are not expected in its `status.json`, and drawing
rasters are checked against the separate 1 % limit for Cairo toy text
(section 3, [ADR 0018](../decisions/0018-headless-engine-split.md)). Until
M15 a capture with `GELECTRICAL_TEXT_BACKEND=pango` (PangoCairo text) checked
the rasters with the normal 0.1 % limit and the legacy GTK capture always
used 0.1 %; both were retired with the GTK application (ADR 0030). Before
the removal both captures passed against `tests/baseline/` on the same
commit (validation log, M15 entry).

`baseline-capture` without `--out` overwrites `tests/baseline/`. Do this only
for an approved re-baseline (section 6), never to make a change pass, and pass
`--reason "<validation-log reference>"`: it is stored as `baseline_reason` in
`environment.json`.

### 7.1 What a capture does

For each project, in fresh `MainWindow` instances with isolated XDG
directories, `GTK_THEME=Adwaita:light` and `LC_ALL=C.UTF-8`:

1. Open; write `model.json`, `curves.json` and `d8.json` (file values compared
   with values after load). Save with `MainWindow.on_save`, reopen in a new
   window and write `roundtrip.json` (`{"equal_to_model": true}` when the
   canonical model is unchanged, otherwise the full model).
2. Run six analysis modes, each in a new window: `pf_bal`, `pf_3ph`
   (*Power flow*), `pfdiv_bal`, `pfdiv_3ph` (*Power flow with diversity*),
   `ts_bal`, `ts_3ph` (*Time series*), each followed by symmetric and
   line-to-ground short circuit, `update_results` and the rules check. The
   chain stops at the first exception, as the GUI worker does; the exception is
   recorded in `<mode>/status.json` together with pandapower warnings.
   `topology.json`, `pp_input.json` and `diagnostics.json` come from `pf_bal`.
3. In the mode that matches the project's saved settings: export the report
   (`report.txt`) and rasterize every sheet (`drawing_<n>.png`).
4. `renumber.json`: each renumber mode, each from a fresh project.

### 7.2 Deviations from sections 2 and 4

- `pp_<mode>.json` is one `pp_input.json` with `powerflow`, `linefault` and
  `groundfault` nets. Bus references are canonical node keys; each row carries
  the source element (`__element`).
- `timeseries.json` is not separate: time-series aggregates are the
  `res_fields` in `ts_*/results.json` and `ts_*/node_results.json`.
- `sc.json` holds the pandapower `res_*_sc` tables left by the legacy calls
  (the `min` case, which runs last); the `max` values are in the result
  fields.
- `report.txt` is extracted from the generated `report.html` (the WeasyPrint
  input), not from the PDF: the environment has no PDF text extractor. The PDF
  is still generated (`status.json` → `report_pdf`).
- Drawings are rendered with the same `DrawingModel.export_drawing` code onto
  a Cairo image surface at 150 DPI. PNG comparison is skipped (with a warning)
  when the resolved fonts in `environment.json` differ from the baseline.
- `status.json` tracebacks list `file:function` frames without line numbers.
  This keeps them independent of last-bit float results and of
  unrelated code moves (the first CI run showed ~1e-14 differences in curve
  points between machines, inside tolerance everywhere else).
  A function that moves to another file is entered in `MOVED_FRAMES` of
  `tools/baseline/compare.py` with its new place, which is compared exactly (ADR 0087).
- Node keys are `N[...]` (sorted local node ids, e.g. `(0, 3):1`); virtual
  source/sink nodes are `T[<element>]`.
- The legacy analysis runs on the model as loaded, without drawing the sheets
  first. Ports that are only updated when an element is drawn (for example
  bus bar port counts) therefore come from the file.

### 7.3 Coverage

All 32 registered element codes appear in at least one project
(`element_display_node` through analysis). `element_async_motor`
(`generator.Motor`) is defined but not registered, so it cannot be loaded and
is not covered. Projects: 3 samples, 15 coverage projects (`cov_*`), 6 edge
projects (`edge/*`). `cov_earthing` (ADR 0037), `cov_earth_topology`
(backlog Q06, ADR 0047), `cov_earth_cases` (Q06, E03) and
`cov_earth_faults` (Q06) are built through the services by
`tools/baseline/build_earthing_project.py`,
`tools/baseline/build_earth_topology_project.py`,
`tools/baseline/build_earth_cases_project.py` and
`tools/baseline/build_earth_faults_project.py`. `cov_earth_topology`
covers two transformers and two cables between the same two nodes, a
generator out of service with its own earthing inputs, a normally open
switch to a board with an electrode, and a changeover in position 2 with a
board with an electrode beyond it.

`cov_generator_supply` ([ADR 0094](../decisions/0094-networks-supplied-only-by-generators.md)), built by
`tools/baseline/build_generator_supply_project.py`, covers networks without a grid: two sets of 1 and 0.5 MVA that share the load, a set with
an on-load tap changer, solar only (no results), a changeover switch on the set with solar at the load, a set with too much load (V-09)
and one that gets power back (V-10).

Analysis outcomes recorded in the baseline (legacy behaviour, not harness
errors):

| Project | Outcome |
| --- | --- |
| `cov_impedance` | Line-to-ground SC fails: `KeyError: 'gf0_pu'` (zero-sequence impedance columns expected by pandapower; still fails with 3.5.6) |
| `cov_xward` | Line-to-ground SC fails: `FloatingPointError` in `makeYbus` (zero sequence) |
| `cov_trafo3w` | Line-to-ground SC fails: `AttributeError` (no vector group for `trafo3w`); 3-phase PF not implemented for `trafo3w` in pandapower |
| `cov_generation` | 3-phase PF with a synchronous generator on the grid bus: pandapower 3.2.1 raised `KeyError: 'res_gen_3ph'`; since M1b (3.5.6) it completes with a singular matrix and `NaN` 3-phase results (recorded as is; handling not yet decided) |
| `cov_advanced` | 3-phase PF does not converge (`cov_radial_lv` did not either before ADR 0086 stage 4) |
| `edge/empty` | Diagnostics return critical errors; analysis stops. `edge/islanded` stopped too until C153 |
| `cov_generation`, `cov_static_generation`, `cov_generator_supply`, `edge/missing_loadprofile` | Until 2026-12-30 the report export failed (`KeyError`) because a load profile value is not a key of the project load profiles (static generators had `0`). Corrected with C157: the report names the first profile of the project, which the time series uses. Since 2027-01-02 loading sets this profile |

Every analysis mode completes in at least one project.

#### Earthing coverage review (Q06, 2026-12-17) — current

Each project's earthing scope:

| Project | Earthing cases |
| --- | --- |
| `sample`, `kerala_inspectorate_sample` | 11 kV grid with RB, overhead line, Dyn transformer TN-S *Linked* with RE, armoured cables, parallel cables with spacing; E-14, E-15 |
| `voltage_test` | LV only, armour as the protective conductor |
| `cov_earthing` | TN-C with a TN-C-S override (E-01, E-04, E-05), IT with IMD and leakage capacitance (E-11, E-12, E-17), TT with and without RCD (E-08, E-10), two TN-S generators in parallel (E-03) |
| `cov_earth_topology` | parallel transformers and cables between the same nodes, generator out of service with earthing inputs, open switch and changeover to boards with electrodes; both are three-pole between TN-S sources with their own N-PE bond (E-27 warning; the four-pole pass is in the engine tests) |
| `cov_earth_cases` | MV chain of two substations joined by cable screens (E03); TT boards fed from TN with the armour at the source end, load end and both ends (E-22 on boards, E-23, E-26 pass and warning); a TN board reaching the source only through the ground (E-23); an earth link between two networks |
| `cov_earth_faults` | the failing and not-verifiable earthing rules, one supply each: RCD in TN-C (E-06), TN-C-S below TN-S (E-01), TT RA x IΔn above UL and RA unknown (E-08), IT without IMD (E-12) with exposed parts in groups, with and without RA (E-18, E-11 not verifiable), IT with large leakage (E-11) and a final circuit too long for the second fault (E-17), TN-S and TT generators on one busbar (E-02), TN-S transformer with an isolated neutral (E-20), generator neutral on no earth network |
| `cov_multisheet`, `cov_radial_lv` | E-15 on TN boards outside the substation, PEN overhead line (E-21) |
| other `cov_*`, `edge/*` | earthing defaults only (Default system, solid neutral) |

Every earthing rule is now listed by at least one project, failing (or
warning) as well as passing where it can do both. Earthing inputs that no
project uses (targeted tests cover some of them):

- A grid with a declared system other than *Default* or
  an isolated neutral; generators set to IT or with an isolated neutral; transformer neutral impedance (RN, XN); three-winding
  transformer earthing beyond defaults; *Not connected* return conductor
  on a line in a project (tests only).

### 7.4 Known gaps

Not covered by the M1 baseline: the protection coordination dialog and
settings spreadsheet export, database application to elements, clipboard
copy/paste, printing, pandapower JSON and network graph exports, link
references dialog, 60 Hz projects, OLTC tap control (`oltc=True`), page
add/remove/reorder undo, and the legacy UI itself. The Windows CI job runs
the engine and service tests, not the baseline.

# Code structure: evaluation (2027-01-01)

*Current* for the state of `master` at 56d1db5. The evaluation itself changed no code, test or stored result. What has been done since is marked in section 1 and in the findings.

**Result in short.** The layers are sound and most questions have one answer in one place. One finding gives a wrong result with ordinary input (F1), one with a faulty curve file (F2). Two leave an old input value on the screen (F3, F4), and one gives two elements the same reference (F5). The other findings are about maintenance; none of them needs a rewrite.

## 1. The structure as it is

```mermaid
flowchart TD
  UI["Vue app<br>modern/src"] --> EUI["EngineeringUI<br>packages/engineering-ui"]
  UI --> RS["Rust bridge<br>modern/src-tauri"] --> BE["Backend runtime, session, document<br>modern/backend"]
  MCP["MCP tools<br>modern/backend/mcp"] --> BE
  BE --> SV["Services<br>modern/backend/services"]
  SV --> REP["reports, symbols"]
  SV --> AN["analysis"]
  SV --> PER["persistence"]
  AN --> MOD
  REP --> MOD["model: project, network, topology,<br>earthing, protection, rules"]
  MOD --> STU["model/studies"]
  STU --> PE["model/powerengine<br>(pandapower)"]
  STU --> ZS["model/zonesolver"]
  MOD <-->|"F7"| EL["elementmodel"]
  MOD <-->|"F6"| PER
  MOD <-->|"F7"| DES["design"]
  PE --> CORE["core"]
  ZS --> CORE
  EL --> CORE
  DES --> CORE
  CORE -.->|"F7, inside functions"| MOD
```

Double arrows go in both directions. The diagram leaves out arrows that only skip a layer.

| Part | Job | May use | Uses in fact, beyond that |
| --- | --- | --- | --- |
| `core` | Constants, fields, expressions, equipment data | nothing of the engine | `model.shortcircuitdata`, in two functions |
| `elementmodel` | Inputs, symbols and equipment data of each element | `core` | `model.protection`; `symbols` (three known cases in `test_layers.py`) |
| `model/powerengine` | The only user of pandapower for calculation | `core`, network data of `model` | – |
| `model/zonesolver` | Fault loops and load flow with all conductors | `core`, network data of `model` | – |
| `model/studies` | One study per result | both solvers | – |
| `model` (rest) | Project, network, topology, earthing, selectivity, rules | `core`, `elementmodel`, `studies` | `persistence`, `design` |
| `design` | Earthing design | `core`, network codes of `model` | `symbols` |
| `persistence` | `.gepro` files, blocks, migrations | the engine below reports | – |
| `symbols`, `reports` | Drawings and documents | the engine | – |
| `modern/backend` | Commands, transactions, jobs, MCP | the engine | – |
| `modern/src`, Rust | Display and input; process and transport | the protocol | – |

There is no import cycle when modules are loaded. The cycles are between packages.

*F1 to F8, F10 to F14, F16 and F17 are done, and the engine has no undo code any more (question 4), all on 2027-01-01 and 2027-01-02 ([validation log](../migration/validation.md)). F9 and F15 stay open by decision (section 5). The diagram, the table above and the text below describe the state before. The code of today is in the [overview of the code](../architecture/code-overview.md).*

## 2. The mandatory rules

| Rule | Result |
| --- | --- |
| 1 Correct analysis | Exceptions: F1, F2 |
| 2 Python owns the engineering state | Met. TypeScript and Rust hold no engineering decision. Within Python, two decisions are in a service instead of the engine (F13) |
| 3 One writer | Met. MCP writes through the service commands. It reads the equipment library on its own path (F12) |
| 4 Undoable changes | Met for the user: one command, one undo entry. Undo restores a snapshot; the undo code of the `@undoable` functions does not run in the app (question 4). Exception in the restored state: F3 |
| 5 Old files, compatibility only in the loader | Files load. Exceptions in place: F6 |
| 6 Headless engine | Met |
| 7 No code from data | Met, and tested |
| 8 EngineeringUI boundary | Met: no application import, no backend method name, MIT header in every file |
| 9 Decisions documented | Met where read |
| 10 Honest reports | Not a matter of code; not evaluated |
| 11 Clean and simple | Mostly met. Exceptions: F8 to F17 |

## 3. Findings, ordered by value

"Results" says whether the correction can move a calculated value or a rule verdict.

| No. | What | Where | Why it matters | Proposed solution | Effort | Risk | Results |
| --- | --- | --- | --- | --- | --- | --- | --- |
| F1 | **Done** ([ADR 0106](../decisions/0106-rated-current-of-a-circuit-with-an-rccb.md)). The rated current of a circuit is taken from an RCCB, which gives no overcurrent protection | `gelectrical/model/earthing.py:57`, `:264-267` | Wrong disconnection limit (5 s for 0.4 s), and rule E-13 is skipped | Ask `devices_above(..., OVERCURRENT)`, as the other checks do; the same rule downwards | small | medium | **yes** |
| F2 | **Done** ([ADR 0107](../decisions/0107-devices-without-a-usable-trip-curve.md), in another way than proposed here). A part of a trip curve that cannot be evaluated is left out, and the rest is used | `gelectrical/model/protection.py:293-295` | A faulty curve file moves the selectivity limit; only the log says so | Refuse the file; in a stored project treat the curve as missing | small | low | only for faulty curves |
| F3 | **Done.** Undo of a settings change does not reach the elements | `modern/backend/document.py:296-301` | The next edit calculates with the undone frequency | Call `refresh_element_settings` in `restore` | small | low | no |
| F4 | **Done.** A library cable keeps its old impedances after a change of the grid frequency | `gelectrical/elementmodel/line.py:654` | Inspector, MCP and saved file show an old value; the analysis is right | Every line recalculates in `Line.project_settings_changed` | small | low | no |
| F5 | **Done,** also in `get_reference_code`. Renumbering can give a reference twice | `gelectrical/model/project.py:654` | Two devices with one name in messages and reports | `removeprefix` in place of `lstrip` | small | low | no, names only |
| F6 | **Done.** Parts of the loader are outside `persistence` | `project.py:779-824`, `line.py:1068-1075`, `earthnetworks.py:418-473` (all in `gelectrical/`) | The order of the migrations is in the project model, and part of it again in `persistence/blocks.py:186` | One function in `persistence` that returns current data | medium | medium | no |
| F7 | **Done.** Packages depend on each other in both directions | `elementmodel/switch.py:30-31`, `line.py:31`, `load.py:29`, `transformer.py:30`; `core/fields.py:477`, `core/database.py:260`; `model/project.py:41-42` | Imports inside functions hide it; no test stops new ones | Move the curve modules below the elements, then test the directions | medium | low | no |
| F8 | **Done.** Statistics of a time series are written as text and read back from it in two places | written `model/studyresults.py:561`; read `reports/document/formatting.py:37`, `modern/src/format.ts:36` | A change of the wording breaks the report and the app | Send minimum, mean and maximum as numbers beside the text | small | low | no |
| F9 | The combined protection view is worked out twice | `gelectrical/reports/coordinationgraph.py:131-290`, `modern/src/combined.ts:147-302` | Accepted in ADR 0078, held together by a comment ("keep the two alike") | One Python function for axis range, factors and shifts; each side only draws | medium | low | no |
| F10 | **Done.** The steps to build a network are written out in six places | `model/project.py:426-431`, `persistence/migrations.py:539-541`, `reports/document/context.py:116-125`, `services/earthnetworks.py`, `services/drawing.py` (twice) | The caller must know the order | One constructor function of `NetworkModel` | small | low | no |
| F11 | **Done.** `Line` is the base class and also the generic line | `elementmodel/line.py:197`, `243`, `324`, `605`, `613`, `627`, `658` | Seven tests for "am I the generic line?" | A class `GenericLine(Line)` with the same element code | medium | medium | no |
| F12 | **Done.** MCP searches the equipment library itself | `modern/backend/mcp/tools.py:440-465` against `services/library.py:38-56` | Two searches that can differ | Let the service accept an element code or a uid | small | low | no |
| F13 | **Done.** The service decides when an earthing preset applies | `modern/backend/services/drawing.py:370-374`, `486-490` | The CLI or another caller gets another behaviour | One engine function for "earthing system was set" | small | low | no |
| F14 | **Done.** Positions in a list are used as names of a laying type | `elementmodel/line.py:1188-1193`, `1577-1589`, `1621-1663`, `1683` | The reader must count entries; a new entry in the list shifts the meaning | Named constants | small | low | no |
| F15 | All curve types are built in one function of about 400 lines with copied tables | `model/protection.py:452-860` | A tolerance changed in one branch is easily missed in another (585/746, 592/850) | Shared parameter groups; one function per type | medium | medium | no |
| F16 | **Done:** the test; the list stays as it is (see below). The list of the parts of a project is repeated | `model/project.py` (load, save, clear), `backend/document.py` (snapshot, compare, restore) | A new part must be added in about eight places; a forgotten one is lost by undo | First a test that changes each part and undoes it; then decide | small | low | no |
| F17 | **Done.** Small repetitions in the services and tools | see below | Little each | Do together with other work | small | low | no |

### F1: the RCCB gives the rated current

`circuit_class` takes the nearest breaker or fuse by element code. An RCCB is a breaker by code, but it does not limit the current. Everywhere else the topology passes over it (`OVERCURRENT` role). A 16 A MCB followed by an RCCB, TN-S, 231 V:

| Circuit | In used | Result now | Expected |
| --- | --- | --- | --- |
| Fixed equipment, MCB 16 A alone | 16 A | 0.4 s | 0.4 s |
| Fixed equipment, MCB 16 A, RCCB 40 A | 40 A | **5 s** | 0.4 s |
| Socket outlets, MCB 32 A, RCCB 80 A | 80 A | **5 s** | 0.4 s |
| Cable between MCB 16 A and RCCB 40 A | 16 A | **5 s**, "distribution circuit" | 0.4 s, if the RCCB does not end the circuit (question 1) |
| Socket outlets, MCB 16 A, RCCB 40 A 300 mA: rule E-13 (30 mA RCD) | 40 A | **rule not applied** | warning |
| The same with an RCCB of 25 A | 25 A | warning | warning |
| RCCB 40 A 300 mA first, then MCB 16 A | 16 A | warning | warning |

The errors are on the unsafe side. An RCD often clears the fault well within both limits, so the verdict on the time changes mainly for the cable before the RCCB. The E-13 warning is lost in any case. The test projects `cov_earthing` and `cov_earth_faults` contain RCCBs of 40 A, so their stored results may move. The correction needs an ADR, values before and after, and the approval of the owner.

### F2: part of a trip curve left out

`validate_protection_data_struct` (`gelectrical/core/fields.py:460`) checks the outer form only. Example: curve file for Q1 of `sample.gepro` with half of its points replaced by `1/0`. It is accepted without a message. In the full analysis the selectivity limit of A1-Q1 goes from 25.68 kA to 100 kA, and rule T-03 for T1 goes from passed to error. No case was found in which a failed rule passes, but nothing in the code prevents one. An unknown function name is refused already, so the message exists.

### F3 and F4: old settings in the elements

One cable of `sample.gepro`, X0n in Ω/km:

| Step | Shown | Right |
| --- | --- | --- |
| 50 Hz to 60 Hz (F4) | 0.371 | 0.381 |
| 50 Hz to 60 Hz, undo, then edit the length (F3) | 0.381 | 0.371 |

The analysis works on a rebuilt copy and uses the right value in both cases. Report and rules read that copy.

### F5: references

`int(ref.lstrip(start))` removes *characters*, not the prefix: `'A1-Q1'.lstrip('A1-Q')` is empty. With A1-Q1 kept and three new breakers, *New elements only* gives A1-Q1, **A1-Q1**, A1-Q2, A1-Q3.

### F6: compatibility code

- `ProjectModel.set_model` holds the version checks and the order of the seven migration steps. `persistence` should return the current form, and the model only take it in.
- `LTCableIEC.set_text_field_value` turns the old values 0.8 and `>8` into new ones, for every edit and not only on loading.
- `earthnetworks.v1_networks` is the mapping of file version 1. Only `persistence/migrations.py:231` and `:256` call it. With it go the constants marked for old files, such as `NEUTRAL_ELECTRODE` (`core/constants.py:152`).

Backlog C46 (clipboard elements skip the migrations) becomes simple with one such function. *Later: it does not. The clipboard text has no file version, and the model reads it, which knows no old data. Dropped by the owner, 2027-01-02.*

### F7: directions

`model/protection.py` and `curvefunctions.py` use only `core`, and `shortcircuitdata.py` uses nothing of the engine. They can move below the elements without a change inside. `tests/engine/test_layers.py` can then also check `core`, `elementmodel` and `persistence`. `model/project.py` is the top of the engine and uses `design` and `persistence` for that reason; after F6 the second one goes.

### F16: the list of the parts stays

*Current, 2027-01-02.* `tests/services/test_undo_of_every_part.py` changes each part that the project stores, undoes and redoes it, and compares the complete project. It takes the parts from `get_model`, so a new part without a case makes it fail. It found no fault. The repeated list stays: each part is copied, compared and put back in its own way, so one common list would need a function for each of these steps and would be harder to read. Only `Snapshot.storage`, which nothing used, is removed.

### F17: small repetitions

- Services: `_state` and `_check_path` are private but used in other modules (`services/export.py:24`, `services/protection.py:443`, `499`); they belong in `common.py`. `_key_to_uid` (`services/analysis.py:89`) and the loop at `:374` do the same. The "changed" event is written out four times outside `session.py`.
- `model/zonesolver/loadflow.py:65-80` uses five private methods of the zone equations. Make them public in the package.
- `tools/baseline/`: about 20 lines are the same in nine scripts (`build_two_wire_project.py:61`). One helper.
- `core/equipment.py:376` `ZoneLoad` is not used anywhere. ADR 0087 names it; remove it or say what it waits for.
- `in ('Magnetic')` without a comma looks for a part of the text, not for an entry (`model/protection.py:527`, `elementmodel/switch.py:747`). Right today, by luck.

## 4. Leave as it is

- **Solvers and studies** (ADR 0087): clear data between the layers, and tests that hold them.
- **One answer in one place**: in service (`NetworkModel`), above and below (`topology.py`, with named roles; F1 is the exception), release switched off (`Switch.release`).
- **Long but easy to follow**: `selectivity.py`, `lineprotection.py`, `disconnection.py`, `earthing.py`, `topology.py`. Steps in order, one job each, comments that say why.
- **Rules as a table** with comments. `missing_reason` (`rulescheck.py:350`) finds the name of a missing value from the text of the expression. This is unusual, but it is in one place and its worst effect is a general message.
- **Special cases with a reason in the code**: isolated neutrals, generators replaced by grids, single-phase transformers, contactors without a relay.
- **Simple checks repeated in dialogs**, such as `EarthNetworkDialog.vue`: Python checks again, and the user gets a quick answer.
- **Proof-of-concept page** (`poc_*` in `lib.rs`, `modern/public/sidecar-poc/`): looks dead, but the packaged-app check in CI uses it.
- **Similar short blocks** in `ward.py`, `shunt.py`, `load.py`: a common base would be harder to read.

## 5. Proposed order of work

Each step can be reviewed and merged alone. Steps 1 to 5 move no result.

1. **Small corrections**: F3, F4, F5, each with a test. *Done 2027-01-01.*
2. **One place for shared steps**: F8, F10, F12, F13 and F17. *Done 2027-01-01.*
3. **Loader**: F6, checked by loading every sample and test project before and after. *Done 2027-01-02.*
4. **Directions**: F7, with the extended layer test. *Done 2027-01-02.*
5. **Test for F16**, then F14 and F11. *Done 2027-01-02.*
6. **Faulty curves**: F2. *Done 2027-01-01.*
7. **Rated current of a circuit**: F1, with ADR. *Done 2027-01-01, before the others.*

F9 and F15: only when the combined view or a curve type is changed anyway.

## 6. Questions for the owner

1. F1: does an RCCB below a cable end the final circuit? Proposed: no, as it gives no overcurrent protection. *Owner, 2027-01-01: no.*
2. F1: a circuit type set by hand on an RCCB counts today. Shall it still count? Proposed: yes. *Owner, 2027-01-01: yes.*
3. F2: shall a project that already holds a faulty curve open with the curve marked as missing? Proposed: yes, with a message. *Owner, 2027-01-01: the curve is missing, without a message. A rule lists the device.*
4. Rule 4 asks for `@undoable` in the engine, but the app undoes by snapshots, so that undo code runs in tests only. Keep both, or make the snapshot the one way? *Owner, 2027-01-02: the snapshot only. Done ([ADR 0109](../decisions/0109-undo-by-snapshots-only.md)).*

## 7. How it was checked

**Used**, all outside the repository: CodeGraph 1.6.7 (no network, telemetry off; 606 files, 16,116 symbols, 50,703 links); own scripts on Python `ast` for imports, private names, similar functions and unused names; jscpd 4.0.5 for copied code (31 places, 0.53 % of the lines). The code of every finding was read. F1 to F5 were run on a copy of the repository with the pinned environment.

**False or misleading hits**

- CodeGraph reports three import cycles. They come from package `__init__` files and imports inside functions.
- Depth counts treat each `elif` as one level deeper (`core/expressions.py`, `symbols/scene.py`).
- "Similar functions" are mostly a function and its own inner function.
- "Unused" names: the `eval_*` methods in `core/expressions.py` and the `handle_*` methods in `tools/baseline/capture.py` are called by name. Only `ZoneLoad` is unused in the product code.

**Not checked**

- Test suites, `npm run check` and `cargo check` were not run, as no code changed.
- Not read in full: most Vue components, the report sections, the Rust files, the second half of `mcp/tools.py`, the inner part of `design/earthing/` and of the zone solver. They were searched for the points above only.
- F1 was run on small networks, not on the test projects; which stored values move is not known.
- No backlog entry was added, so that the numbers do not collide with other work. F1 to F5 are done and need none.

# 0087. Layers of the analysis: elements, engines, studies and results

- Status: **Accepted in direction** (owner, 2026-12-26). Built (2026-12-26), see [As built](#as-built). Moves no result
- Date: 2026-12-26
- Related: [ADR 0086](0086-multiphase-zone-solver.md) (needs this structure),
  [ADR 0065](0065-network-lookup-and-calculation-structure.md) (network lookup and calculation structure),
  [backend architecture](../architecture/backend.md)

## Context

ADR 0086 adds a load flow in which two solvers work in turns. The present code has no good place for it.

**In order today**

- Only `model/pandapower.py` and `model/generatorfaults.py` import pandapower to calculate.
- `returnpath/solver.py` knows neither elements nor pandapower. It works on plain sections.
- Rules and reports read the run through `AnalysisContext` (ADR 0065).

**Not in order**

- `model/pandapower.py` (2047 lines) builds the network, runs the studies, starts the return path
  model, corrects its own results and writes them with captions. `run_powerflow_timeseries` alone has
  about 750 lines.
- `earthing.py`, `itfaults.py` and `analysiscontext.py` take the whole power model object, and read
  attributes such as `lg_corrections` and `lg_min_impedances` from it.
- `reports/networkgraphs.py` reads pandapower tables.
- `elementmodel/line.py` imports the return path package inside eight functions.
- The elements speak pandapower's language, although they do not import it (next section).
- The balanced and unbalanced runs, and the single run and time series, repeat the same steps.

### Elements and pandapower

All element classes and their fields were checked on 2026-12-26.

**The fields are sound.** Most are nameplate or data sheet values, or quantities of IEC 60909: Sn, Un,
usc, R/X, Isc/In, R1, X1, Z0. Several codes are pandapower's parameter names (`vk_percent`, `rx_max`),
but a code is only a storage name. No field has to be renamed, removed or converted.

**The interface is not.** `get_power_model` (21 definitions in 11 files) returns the name of a
pandapower table and the arguments of its create function. So the elements hold conventions of
pandapower that are no property of the equipment:

| In the element today | Why it is there |
| --- | --- |
| `mag0_percent` times 100 | pandapower 3.4 and later reads a percentage |
| `'type': 'wye'` of a static generator | pandapower 3.5 changed the default |
| Older motor type as a generator with negative power | pandapower's `sgen` of type *motor* |
| *Inductive* as `'underexcited'`, line type as `'ol'` or `'cs'`, `tap_neutral` 0 | pandapower's own words |
| The power of a one phase load or generator split into p_a, p_b, p_c | Columns of `asymmetric_load` |
| A different answer for each analysis mode | There is one pandapower network for each mode |
| 10000 Ω/km for a line without neutral or PE | pandapower needs a value for Z0 |

**Lines go the wrong way round.** A cable knows its conductors: cross-section, material and
temperature of phase, neutral and PE. It turns them into Z0n and Z0g for pandapower, and the return
path model works the PE out of Z0g again. The zone solver would have to do the same for the neutral.

**A phase shift that can contradict the vector group.** *Shift Degree* and *Vector Group* of a
transformer are separate inputs, and nothing checks that they agree. This is backlog C111, not
part of this ADR.

## Decision

### D1. Layers

| Layer | Place | Job | Must not know |
| --- | --- | --- | --- |
| Element model | `elementmodel/` | Inputs and physical data. Describes itself as equipment data (D3) | Solvers, studies |
| Equipment data | `core/equipment.py` | Plain data classes of equipment and conductors, and the Carson formulas (from `returnpath/sections.py`) | Elements, network, solvers |
| pandapower engine | `model/powerengine/` | Turns equipment data into a pandapower network, runs it, returns plain values | Zones, neutral, captions, rules |
| Zone solver | `model/zonesolver/solver.py` | Conductors, sources and loads in; voltages and currents out (from `returnpath/solver.py`) | Elements, network, pandapower, standards |
| Zone builder | `model/zonesolver/zones.py` | Turns the network and the earth networks into zones (from `returnpath/zones.py`) | pandapower |
| Studies | `model/studies/` | One class for each run. The only place where both solvers meet | Rules, reports |
| Results | `model/studyresults.py` | Plain values of nodes, branches and faults. One writer turns them into result fields with captions | How they were calculated |
| Other analysis | `earthing.py`, `itfaults.py`, protection, rules, reports | Read results only | Both solvers |

Names can change when built. The direction of the imports cannot.

### D2. Studies

| Study | Steps |
| --- | --- |
| `LoadFlowStudy` | pandapower; in an unbalanced run with the zone solver as in ADR 0086 D4 |
| `TimeSeriesStudy` | `LoadFlowStudy` for each hour, then the largest and smallest values |
| `SymmetricalFaultStudy` | pandapower |
| `EarthFaultStudy` | pandapower, then the correction of the zone solver |

Each study takes the network and its settings, and returns results. Diversity and load profiles are
inputs of a load flow (the loads of one case), not separate code paths.

### D3. Elements describe equipment, not solver input

Each element returns equipment data in place of `get_power_model`: small frozen data classes with physical
quantities. Both solvers read the same objects.

| Data class | Main content | Used by |
| --- | --- | --- |
| `LineData` | Conductors with resistance at 20 °C and at working temperature, reactances, coupling, Z1, Z0n and Z0g, length, circuits, Iz | Both |
| `LoadData` | Power of each phase, connection (star, delta), neutral or not | Both |
| `SwitchData` | Closed or open, poles, switches the neutral or not | Both |
| `TransformerData` | Rating, voltages, impedances, vector group, taps, neutral impedance | Both |
| `MotorData`, `GeneratorData`, `GridData` | Rating and impedances | pandapower, or as a source of a zone |
| `ShuntData`, `ImpedanceData`, `WardData` | As entered | pandapower |

- **One translation table** in `model/powerengine/` turns each data class into pandapower's arguments.
  Every row of the table above (*In the element today*) moves there. It replaces the chain of cases in
  `build_power_model`, and pandapower's changes between versions touch this one file.
- **No analysis mode in the element.** The data holds the values for each temperature, and the engine
  takes the one that its run needs.
- **Conductors come first.** A cable gives its conductors, and works out Z1 and Z0 from the same
  values. A generic line, whose data sheet gives Z0, works its conductors out of Z0, as today. A
  conductor that does not exist is `None`, not 10000 Ω/km.
- **Rounding stays as it is.** Z1 and Z0 are given to pandapower with their present decimals, so that no
  result moves.
- **Result fields** keep their codes (`p_mw`, `ikss_ka_3ph_max`), as rules, reports and saved views use them.

### D4. Backward compatibility only in the loader

Old files are brought to the present form in `persistence/`, before the elements are made. Elements,
equipment data, solvers, studies and rules know only the present form. They have no version checks, no
stand-ins for old fields and no second names. This is rule 5 of `AGENTS.md`.

ADR 0087 changes no stored data, so it needs no migration. The same holds for code: when a class or
function moves, its callers are changed in the same step, and no old name is kept.

### D5. What passes between the two solvers

pandapower and the zone solver never call each other. A study passes two small data objects:

- `SourceData`: voltage, Z1 and Z0 of a source of a zone
- `ZoneLoad`: power of each phase that a zone takes from a source

*Note, 2027-01-01:* `ZoneLoad` was added with ADR 0086 stage 2 but never used, and is removed. The loads of a zone are `Load`
in `core/equipment.py`: one between two conductors at a node, with its power at a given voltage.

### D6. No common base class for the two solvers

They do different jobs: one takes sequence data of a whole network, the other conductors of a zone. A
shared interface would hide that and serve no caller. The studies share an interface (run, results).

### D7. The direction is tested

`tests/engine/test_layers.py` gets the table of D1 as import rules, with known exceptions listed, as
it does for the view layers today:

- only `model/powerengine/` imports pandapower
- `elementmodel/` imports neither the engine, the zone solver nor the studies
- `zonesolver/solver.py` imports neither elements nor the network
- only `model/studies/` imports both
- rules, earthing and protection import neither

Two report functions show pandapower's own network by design: the network graphs and the JSON export.
They use a read-only view from the engine.

## Alternatives considered

- **Add ADR 0086 to the present classes.** Rejected. `run_powerflow` and the time series would each
  get the exchange with the zone solver, in code that already does five jobs.
- **Rewrite the engine in one step.** Rejected. Errors could not be traced to a step.
- **Keep `get_power_model` and add a conductor description beside it.** The first version of this ADR.
  Rejected: lines, loads and switches would each describe themselves twice, and the two could differ.
- **Rename the fields to neutral names.** Rejected. It would need a migration of every file, library and
  rule, and changes nothing for the solvers.
- **Leave the translation in the elements, in a separate method for each solver.** Rejected. Every
  element would know both solvers.
- **Plugin structure for engines.** Rejected. There is one main engine, and no plan for another.

## Consequences

- The studies can be tested without a project, and the zone solver without a network.
- A new element type gives equipment data. Its mapping to pandapower is one entry in the engine.
- Open branches that change `model/pandapower.py` or `returnpath/` will conflict. They are merged first.
- `docs/architecture/backend.md` is updated in each step.

## Steps

One commit or pull request each. The regression baseline must match exactly after every step.

1. Results: the return values of the runs become plain data. One writer adds captions and tooltips.
2. `earthing.py`, `itfaults.py` and `analysiscontext.py` read results in place of the power model.
3. Split `model/pandapower.py` into engine and studies, one study at a time. The time series last.
4. Equipment data in place of `get_power_model`, one element family at a time: switches, loads and
   motors, sources, transformers, the rest, and lines last. The conductor data moves out of `returnpath`
   with the lines, so that elements no longer import a solver.
5. Import rules in `test_layers.py`.

## Verification

- Full engine and service tests after every step. Baseline files unchanged.
- Step 4: the pandapower networks of all test and sample projects are compared table by table with
  those from before, for the three networks (load flow, line fault, earth fault). They must be equal.
  This finds a wrong value also where no result shows it.
- Run time of the test projects before and after, single run and time series.
- `test_layers.py` fails if a forbidden import is added.

## As built

All five steps are built, and no result moved. The direction of the imports is that of D1. These points
differ from the text above, or were left open by it:

- **More modules than named.** `model/zonesolver/model.py` holds `ReturnPathModel`, which answers the
  questions of the other modules. `model/earthvoltages.py` works out the earth potentials from finished
  corrections. `model/studies/networks.py` holds the three pandapower networks of a project
  (`ProjectModel.power_networks`).
- **The return path model is handed over.** The project makes one `ReturnPathModel` and gives it to
  `EarthFaultStudy`, the earthing model and the IT faults. They ask it questions, such as RA or the path
  of a second fault, but do not import the solver. So no study imports the zone solver yet, and
  `test_layers.py` allows it to the project only. ADR 0086 changes that.
- **The time series uses pandapower's own loop**, not one `LoadFlowStudy` for each hour. That loop reuses the
  parts of the network that do not change, and the baseline records it. The exchange of ADR 0086 D4
  needs a loop of its own, or a run function passed to pandapower's.
- **Equipment data holds what is used today.** Values that only ADR 0086 needs are left out, as nothing would
  test them: the conductors of a line as a list, the neutral conductor, and the poles of a switch.
  A line gives the return path model its phase and protective conductor as a `Section`, from
  `return_path_section`. `SourceData` and `ZoneLoad` (D5) come with ADR 0086 too. *All of these were added with
  ADR 0086 stage 2 (2026-12-27).*
- **Loads with one power and with a power for each phase have separate classes**: `LoadData` and
  `PhaseLoadData`, and the same for static generators. pandapower works out P and Q of a balanced
  load from S and the power factor. Splitting it into phases first could change the last digit.
- **10000 Ω/km stays in the calculation of the line**, not in the translation. The fields R0n and R0g show it
  and the baseline records it. The cable adds it as a conductor resistance (R0n = R + 3 x 10000) and the
  custom line uses it as Z0n, so one rule in the translation would move values.
- **The baseline names three functions that moved.** Twenty-four `status.json` files of runs that are expected to
  fail record the functions the error passed through. The files are not changed.
  `tools/baseline/compare.py` holds the new place of each (`MOVED_FRAMES`), and compares it exactly.
- **The report reads the version number of pandapower** (`reports/document/context.py`) if the package
  has no metadata. It is the one listed exception.

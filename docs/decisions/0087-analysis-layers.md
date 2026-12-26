# 0087. Layers of the analysis: elements, engines, studies and results

- Status: **Proposed** (2026-12-26). Not built. Moves no result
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
- The balanced and unbalanced runs, and the single run and time series, repeat the same steps.

## Decision

### D1. Layers

| Layer | Place | Job | Must not know |
| --- | --- | --- | --- |
| Element model | `elementmodel/` | Inputs and physical data. Describes itself for pandapower (`get_power_model`, as today) and as conductors | Solvers, studies |
| Conductor data | `core/conductors.py` | Plain data of a line section, and the Carson formulas (from `returnpath/sections.py`) | Elements, network |
| pandapower engine | `model/powerengine/` | Builds the pandapower network, runs it, returns plain values | Zones, neutral, captions, rules |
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

### D3. What passes between the two solvers

pandapower and the zone solver never call each other. A study passes two small data objects:

- `SourceData`: voltage, Z1 and Z0 of a source of a zone
- `ZoneLoad`: power of each phase that a zone takes from a source

### D4. No common base class for the two solvers

They do different jobs: one takes sequence data of a whole network, the other conductors of a zone. A
shared interface would hide that and serve no caller. The studies share an interface (run, results).

### D5. The direction is tested

`tests/engine/test_layers.py` gets the table of D1 as import rules, with known exceptions listed, as
it does for the view layers today:

- only `model/powerengine/` imports pandapower
- `zonesolver/solver.py` imports neither elements nor the network
- only `model/studies/` imports both
- rules, earthing and protection import neither

Two report functions show pandapower's own network by design: the network graphs and the JSON export.
They use a read-only view from the engine.

## Alternatives considered

- **Add ADR 0086 to the present classes.** Rejected. `run_powerflow` and the time series would each
  get the exchange with the zone solver, in code that already does five jobs.
- **Rewrite the engine in one step.** Rejected. Errors could not be traced to a step.
- **One general description of an element for both solvers.** Rejected for now. `get_power_model` works
  and changing it touches every element. The conductor description is added beside it.
- **Plugin structure for engines.** Rejected. There is one main engine, and no plan for another.

## Consequences

- The studies can be tested without a project, and the zone solver without a network.
- `returnpath` keeps its public names during the move, so other code changes only once.
- Open branches that change `model/pandapower.py` or `returnpath/` will conflict. They are merged first.
- `docs/architecture/backend.md` is updated in each step.

## Steps

One commit or pull request each. The regression baseline must match exactly after every step.

1. Results: the return values of the runs become plain data. One writer adds captions and tooltips.
2. `earthing.py`, `itfaults.py` and `analysiscontext.py` read results in place of the power model.
3. Split `model/pandapower.py` into engine and studies, one study at a time. The time series last.
4. Move the conductor data out of `returnpath`, so that elements no longer import a solver.
5. Import rules in `test_layers.py`.

## Verification

- Full engine and service tests after every step. Baseline files unchanged.
- Run time of the test projects before and after, single run and time series.
- `test_layers.py` fails if a forbidden import is added.

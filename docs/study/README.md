# Code study

*Current (2027-01-02, commit `3ffb97e` of `master`).* A map of the code for a reader who wants to understand it, and a review of the migration from the old GTK program. It describes the code as it is. It decides nothing. The first study was of 2027-01-01, commit `cbe9646`.

Documents 1 to 5 have the same four parts: class diagrams, the main sequence, a table of the data flow with units, and an audit. The audit says what became of each observation of the first study.

| Document | Slice | Entry point |
| --- | --- | --- |
| [1. Model and analysis](1-model-and-analysis.md) | Elements, network, pandapower, results | `run_analysis` |
| [2. Zone solver and earthing](2-zone-solver-and-earthing.md) | Return path, earthing systems, electrode design | `EarthFaultStudy.run` |
| [3. Protection and rules](3-protection-and-rules.md) | Trip curves, selectivity, rules | `run_rules_check` |
| [4. Backend, MCP and persistence](4-backend-mcp-persistence.md) | Commands, undo, jobs, `.gepro` | `drawing.set_fields`, `analysis.start` |
| [5. App](5-app.md) | Vue, Rust, EngineeringUI | *Analyse* in the window |
| [6. Migration review](6-migration-review.md) | The whole migration: completeness, results, rules, tests, open work | For the owner; can be read alone |

Read 1 first, then 4. Together they show the whole way of an analysis. Then take 2, 3 or 5 as needed.

**Most important observations:** both faults of the first study are corrected (earthing system behind an open coupler, missing result nodes). Two things are new:

- A project with a three-winding transformer, an impedance, an inductance or an XWard equivalent gets no rules check at all ([slice 1, part 4](1-model-and-analysis.md#4-audit)).
- After a sheet is deleted, sheet numbers and cross references can be wrong in the printed drawing ([slice 4, part 4](4-backend-mcp-persistence.md#4-audit)).

## The layers

```mermaid
flowchart TB
    subgraph W["Window"]
        V["Vue app<br/>modern/src"]
        U["EngineeringUI<br/>packages/engineering-ui"]
    end
    R["Rust bridge<br/>modern/src-tauri"]
    AI["MCP client"]
    subgraph PY["Python process"]
        B["Backend: services, sessions, MCP<br/>modern/backend"]
        E["Engine: model, rules, reports<br/>gelectrical"]
    end
    PP["pandapower"]
    EA["library earthing"]
    F[(".gepro file")]
    V --> U
    V -->|"Tauri commands"| R
    R -->|"JSON Lines"| B
    AI -->|"HTTP"| B
    B --> E
    E --> PP
    E --> EA
    E --> F
```

OpenDSS is not a part of the application. Eight test files in `tests/engine/` use it to check results.

## Main modules

| Module | What it does |
| --- | --- |
| [`gelectrical/elementmodel/registry.py`](../../gelectrical/elementmodel/registry.py) | Lists all element types; each family is one module beside it |
| [`gelectrical/core/equipment.py`](../../gelectrical/core/equipment.py) | Says what an element is to a solver, as plain data classes |
| [`gelectrical/model/project.py`](../../gelectrical/model/project.py) | Holds the project and starts each step of an analysis |
| [`gelectrical/model/networkmodel.py`](../../gelectrical/model/networkmodel.py) | Turns the sheets into nodes and a graph |
| [`gelectrical/model/topology.py`](../../gelectrical/model/topology.py) | Answers what lies above, below and beside an element |
| `gelectrical/model/powerengine/` | The only package that uses pandapower |
| `gelectrical/model/studies/` | Load flow and short circuit studies, each with one result class |
| `gelectrical/model/zonesolver/` | Solves a zone with L1, L2, L3, N and PE |
| [`gelectrical/model/studyresults.py`](../../gelectrical/model/studyresults.py) | Makes result fields out of the numbers of the studies |
| [`gelectrical/model/analysiscontext.py`](../../gelectrical/model/analysiscontext.py) | Holds one analysis with all parts that the checks use |
| [`gelectrical/model/earthing.py`](../../gelectrical/model/earthing.py) | Earthing system, time limits and earth potentials |
| [`gelectrical/core/protection.py`](../../gelectrical/core/protection.py) | The trip curve of a device |
| [`gelectrical/model/protectionduty.py`](../../gelectrical/model/protectionduty.py) | What a device sees of a fault, and how long it takes to clear it |
| [`gelectrical/model/rulescheck.py`](../../gelectrical/model/rulescheck.py) | The electrical rules and the code that checks all rules |
| `gelectrical/design/earthing/` | Design of earth electrodes, with the library `earthing` |
| `gelectrical/persistence/` | Reads, migrates and writes `.gepro` files |
| `gelectrical/reports/` | The report and its drawings |
| [`modern/backend/runtime.py`](../../modern/backend/runtime.py) | Owner thread, job thread and events |
| [`modern/backend/session.py`](../../modern/backend/session.py) | One open project: commands, undo, revision |
| `modern/backend/services/` | The methods that the app and MCP can call |
| `modern/backend/mcp/` | The MCP server and its tools |
| [`modern/src-tauri/src/sidecar.rs`](../../modern/src-tauri/src/sidecar.rs) | Starts the Python process and passes messages |
| [`modern/src/composables/useWorkspace.ts`](../../modern/src/composables/useWorkspace.ts) | Open documents in the app, and how they follow the backend |
| [`modern/src/composables/useEditor.ts`](../../modern/src/composables/useEditor.ts) | Sends each edit as a command |

## Reading order of the source

1. [`gelectrical/analysis/pipeline.py`](../../gelectrical/analysis/pipeline.py): the whole analysis on one page.
2. [`gelectrical/model/project.py`](../../gelectrical/model/project.py): from `setup_base_model` to `update_results`.
3. [`gelectrical/elementmodel/element.py`](../../gelectrical/elementmodel/element.py), then [`gelectrical/elementmodel/load.py`](../../gelectrical/elementmodel/load.py) as a small example.
4. [`gelectrical/core/equipment.py`](../../gelectrical/core/equipment.py): units of the solver data.
5. [`gelectrical/model/networkmodel.py`](../../gelectrical/model/networkmodel.py) and [`gelectrical/model/topology.py`](../../gelectrical/model/topology.py).
6. [`gelectrical/model/powerengine/network.py`](../../gelectrical/model/powerengine/network.py) and [`gelectrical/model/powerengine/translation.py`](../../gelectrical/model/powerengine/translation.py).
7. [`gelectrical/model/studies/faults.py`](../../gelectrical/model/studies/faults.py): both short circuit studies.
8. [`gelectrical/model/zonesolver/model.py`](../../gelectrical/model/zonesolver/model.py), then [`gelectrical/model/zonesolver/solver.py`](../../gelectrical/model/zonesolver/solver.py).
9. [`gelectrical/model/analysiscontext.py`](../../gelectrical/model/analysiscontext.py): short, and shows all parts of the checks.
10. [`gelectrical/model/protectionduty.py`](../../gelectrical/model/protectionduty.py), then [`gelectrical/model/disconnection.py`](../../gelectrical/model/disconnection.py).
11. [`gelectrical/model/ruleinfo.py`](../../gelectrical/model/ruleinfo.py), then [`gelectrical/model/rulescheck.py`](../../gelectrical/model/rulescheck.py).
12. [`modern/backend/runtime.py`](../../modern/backend/runtime.py) and [`modern/backend/session.py`](../../modern/backend/session.py).
13. [`modern/backend/services/drawing.py`](../../modern/backend/services/drawing.py) and [`modern/backend/services/analysis.py`](../../modern/backend/services/analysis.py).
14. [`modern/src/composables/useWorkspace.ts`](../../modern/src/composables/useWorkspace.ts) and [`modern/src/composables/useEditor.ts`](../../modern/src/composables/useEditor.ts).

## Glossary

| Term | Meaning |
| --- | --- |
| node, `gnode` | A point of the network where ports meet, numbered over all sheets |
| `ekey` | Key of an element in an analysis: (page, number on the page). It changes when elements are added or removed |
| `uid` | Permanent name of an element or sheet, used by the backend and the app |
| role | Which device above an element is asked for: nearest, clearing, overcurrent, second earth fault or RCD |
| zone | Nodes joined without passing a transformer. In `earthing.py` each zone belongs to one supply; in `topology.py` it can hold open switches; in the zone solver it holds closed ones, and open ones only as bonds of the protective conductor |
| zone of a device | In `faultzones.py`: the nodes that a protection device protects |
| island | In the zone solver: points that are joined by conductors or sources |
| anchor | A source that sets the earthing system of its zone |
| earth network | One body of electrodes with one voltage and one resistance (RE, RB, RA) |
| correction, `dz` | What the real return path adds to the fault loop of pandapower, in ohm |
| study | One calculation, for example a load flow. Also: the coordination study, the checks of selected devices |
| case | `max` or `min` for the largest or smallest fault, `load` for a load flow |
| let-through | Energy (I²t, in A²s) and peak current that a device lets pass |
| side | One of the two directions from which an element can be fed |
| session | One open project in the backend |
| command | A change as one transaction: one undo step, one revision, one event |
| snapshot | Frozen copy of the project; unchanged parts are shared between snapshots |
| revision | Number of the state of a project. Results of an older revision are *stale* |
| scene | Drawing of a sheet as data, made in Python and shown by Vue |

## Other documents that matter

- [Architecture](../../ARCHITECTURE.md), [backend](../architecture/backend.md), [protocol](../architecture/backend-protocol.md), [frontend](../architecture/frontend.md), [project format](../architecture/project-format.md)
- [Code structure audit](../audits/2027-01-01-code-structure.md) with the findings F1 to F17, and the [backlog](../backlog.md) with known limits
- Decisions: [0009 undo](../decisions/0009-undo-transactions.md), [0011 safe expressions](../decisions/0011-safe-expressions.md), [0037 earthing systems](../decisions/0037-earthing-systems-and-disconnection-times.md), [0047 earth networks](../decisions/0047-earth-networks.md), [0048 open devices keep the protective conductor](../decisions/0048-open-switching-devices-keep-the-pe.md), [0065 network lookup](../decisions/0065-network-lookup-and-calculation-structure.md), [0086 zone solver](../decisions/0086-multiphase-zone-solver.md), [0098 supply configurations](../decisions/0098-supply-configurations.md), [0100 earthing library](../decisions/0100-earthing-library-as-a-dependency.md), [0106 rated current of a circuit](../decisions/0106-rated-current-of-a-circuit-with-an-rccb.md), [0107 devices without a curve](../decisions/0107-devices-without-a-usable-trip-curve.md), [0108 earthing system of the supply](../decisions/0108-earthing-system-of-the-supply-in-service.md), [0109 undo by snapshots](../decisions/0109-undo-by-snapshots-only.md)

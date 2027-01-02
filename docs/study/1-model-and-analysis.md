# 1. Model and analysis

*Current (2027-01-02, commit `3ffb97e` of `master`).* Part of the [code study](README.md).

**Slice:** the schematic model, the network model, the pandapower network, the studies and the result fields.
**Entry point:** `run_analysis` in [`pipeline.py:110`](../../gelectrical/analysis/pipeline.py#L110).
**Object we follow:** the element on the sheet, over `NetworkModel` and the pandapower net, to its result fields.

The pipeline works on a project in memory. In the app this is a copy, made by the backend ([slice 4](4-backend-mcp-persistence.md)).

## 1. Class structure

### 1a. Schematic and network

```mermaid
classDiagram
    direction TB
    class ProjectModel {
        +drawing_models
        +fields
        +earth_networks
        +networkmodel
        +setup_base_model()
        +build_power_model()
        +update_results()
    }
    class ElementModel {
        +fields
        +res_fields
        +equipment()
        +get_nodes()
    }
    class Equipment {
        <<frozen dataclass>>
    }
    class LineData {
        +r_ohm_per_km
        +length_km
        +max_i_ka
    }
    class NetworkModel {
        +base_elements
        +global_nodes
        +node_mapping
        +graph
        +element_nodes(ekey)
        +split_element(ekey)
    }
    class NetworkTopology {
        +devices_above(ekey, role)
        +sides(ekey)
        +zones()
        +supply_parts()
        +supply_graph(source_nodes)
    }
    class SupplyPart {
        +nodes
        +grids
        +generators
    }
    ProjectModel o-- ElementModel : sheets
    ProjectModel *-- NetworkModel
    NetworkModel o-- ElementModel : by ekey
    ElementModel ..> Equipment : makes
    Equipment <|-- LineData
    NetworkModel *-- NetworkTopology
    NetworkTopology ..> SupplyPart : gives
```

- An `ekey` is the pair (page, number on the page). A `gnode` is the number of a node over all sheets. Both are made in `setup_base_elements` and `setup_global_nodes` ([`networkmodel.py:103`](../../gelectrical/model/networkmodel.py#L103)).
- There is one data class for each kind of equipment: `BusbarData`, `LineData`, `TransformerData`, `LoadData`, `GridData` and so on ([`equipment.py:46`](../../gelectrical/core/equipment.py#L46)). They know no pandapower.
- `NetworkTopology` answers every question of the kind "what is above, below, beside" ([`topology.py:129`](../../gelectrical/model/topology.py#L129)). Its answers are kept with the decorator `remembered` ([`topology.py:114`](../../gelectrical/model/topology.py#L114)).

### 1b. Solver and studies

```mermaid
classDiagram
    direction TB
    class PowerNetworks {
        +load_flow
        +line_fault
        +earth_fault
    }
    class PowerNetwork {
        +net
        +buses
        +rows
        +elements
        +node_voltages
        +parts
    }
    class LoadFlowStudy {
        +three_phase
        +diversity
        +run()
    }
    class BalancedLoadFlow {
        +run()
        +unsolved()
    }
    class UnbalancedLoadFlow {
        +run()
        +unsolved()
    }
    class SymmetricalFaultStudy {
        +settings
        +run()
    }
    class EarthFaultStudy {
        +return_path
        +run()
    }
    PowerNetworks *-- "3" PowerNetwork
    LoadFlowStudy o-- PowerNetwork
    LoadFlowStudy ..> BalancedLoadFlow
    LoadFlowStudy ..> UnbalancedLoadFlow
    SymmetricalFaultStudy o-- PowerNetwork
    EarthFaultStudy o-- PowerNetwork
```

- Only `gelectrical/model/powerengine/` imports pandapower. `translate` turns the equipment data into pandapower rows ([`translation.py:35`](../../gelectrical/model/powerengine/translation.py#L35)).
- There are three networks, because a fault needs other line data than a load flow (temperature, zero sequence, loads).

### 1c. Results

```mermaid
classDiagram
    direction TB
    class StudyResults {
        +node_results
        +element_results
        +add_load_flow()
        +add_earth_faults()
        +copy_to_elements()
    }
    class LoadFlowResult {
        +three_phase
        +nodes
        +elements
        +unsolved
    }
    class TimeSeriesResult
    class SymmetricalFaultResult {
        +nodes
    }
    class EarthFaultResult {
        +nodes
        +corrections
        +return_path
        +line_fault_ka
    }
    class EarthFault {
        +ik1_max
        +ik1_min
        +basis
    }
    class AnalysisContext {
        +results
        +earthing
        +fault_zones
        +rule_results
        +write_protection_results()
    }
    LoadFlowResult <|-- TimeSeriesResult
    StudyResults ..> LoadFlowResult : reads
    StudyResults ..> SymmetricalFaultResult : reads
    StudyResults o-- EarthFaultResult
    EarthFaultResult *-- EarthFault
    AnalysisContext o-- StudyResults
```

`AnalysisContext` ([`analysiscontext.py:74`](../../gelectrical/model/analysiscontext.py#L74)) holds one analysis with all parts that the earthing, protection and rules code works out from it. Slices 2 and 3 show these parts.

## 2. Execution flow

```mermaid
sequenceDiagram
    autonumber
    participant P as pipeline
    participant M as ProjectModel
    participant N as NetworkModel
    participant W as PowerNetwork
    participant S as studies
    participant X as pandapower
    P->>M: setup_base_model()
    M->>N: of_project(), nodes, graph
    P->>M: build_power_model()
    M->>W: three networks
    W->>X: create tables (Python to pandapower)
    P->>M: run_diagnostics()
    alt critical errors
        M-->>P: constants.ERROR
        P->>P: raise AnalysisError<br/>#8203;
    else no critical error
        P->>M: run_powerflow(method)
        M->>S: LoadFlowStudy.run()
        alt balanced
            S->>X: runpp
        else unbalanced
            S->>X: runpp_3ph, in turns with the zone solver
        end
        X-->>S: pu, degree, MW, Mvar
        S-->>M: LoadFlowResult
        P->>M: run_sym_sccalc()
        M->>S: SymmetricalFaultStudy.run()
        S->>X: calc_sc 3ph, 2ph
        X-->>S: kA, ohm
        P->>M: run_linetoground_sccalc()
        M->>S: EarthFaultStudy.run()
        S->>X: calc_sc 1ph
        X-->>S: Z1, Z0 in ohm
        S-->>M: EarthFaultResult
        P->>M: update_results()
        M-->>P: results in element.res_fields
    end
```

A `NoResult` from a study also stops the run as an `AnalysisError`, with the reason in the diagnostics ([`pipeline.py:186`](../../gelectrical/analysis/pipeline.py#L186)).

## 3. Data flow

| Step | File and function | Input, units | What happens | Output, units |
| --- | --- | --- | --- | --- |
| 1 | `setup_base_model` [`project.py:332`](../../gelectrical/model/project.py#L332) | Sheets with elements; port positions in drawing units | Gives each element its ekey, joins ports at the same place to gnodes, builds the graphs | `NetworkModel` |
| 2 | `equipment` of each element, for example [`switch.py:119`](../../gelectrical/elementmodel/switch.py#L119) | Field values as the user enters them: kV, kVA, A, ohm per km, sq.mm | Changes to the units of the data classes: kVA to MVA, kW to MW, A to kA | `LineData` (ohm/km, nF/km, kA, km), `GridData` (kV, MVA), ... |
| 3 | `translate` [`translation.py:35`](../../gelectrical/model/powerengine/translation.py#L35), `PowerNetwork` [`network.py:59`](../../gelectrical/model/powerengine/network.py#L59) | Equipment data | Makes the pandapower tables; `_set_voltages` gives each bus its nominal voltage from the sources | pandapower `net` (kV, MVA, MW, kA, ohm/km) |
| 4 | `run_diagnostics` [`project.py:364`](../../gelectrical/model/project.py#L364) | `net` of the load flow | Checks; an error stops the run | Messages and a code |
| 5 | `choose_load_flow` [`choice.py:69`](../../gelectrical/model/studies/choice.py#L69) | Project setting, network | Decides balanced or unbalanced and keeps the reason | `LoadFlowChoice` |
| 6 | `run_balanced` [`loadflow.py:271`](../../gelectrical/model/powerengine/loadflow.py#L271), `run_unbalanced` [`loadflow.py:286`](../../gelectrical/model/powerengine/loadflow.py#L286) | `net` | pandapower `runpp` or `runpp_3ph` | Voltages in per unit, powers in MW and Mvar, currents in kA |
| 7 | `LoadFlowStudy.run` [`loadflow.py:74`](../../gelectrical/model/studies/loadflow.py#L74) | Voltages in per unit | Adds the circuits behind single-phase transformers and the voltage drop from the source of the voltage zone | `LoadFlowResult` (pu, %, MW, kA) |
| 8 | `run_short_circuit` [`shortcircuit.py:89`](../../gelectrical/model/powerengine/shortcircuit.py#L89) | `net`, fault type, `max` or `min` | pandapower `calc_sc` (IEC 60909); generators are replaced in a copy of the net | `BusFault`: kA, Z1 and Z0 in ohm |
| 9 | `EarthFaultStudy.run` [`faults.py:138`](../../gelectrical/model/studies/faults.py#L138) | Z1, Z0 in ohm | Adds the return path correction to Z0: Ik1 = 3·c·Un / (√3·\|2·Z1 + Z0 + ΔZ0\|) ([slice 2](2-zone-solver-and-earthing.md)) | `EarthFault`: kA |
| 10 | `add_load_flow`, `add_earth_faults`, ... [`studyresults.py:667`](../../gelectrical/model/studyresults.py#L667) | Result tuples | Makes result fields with caption, unit and decimals | `node_results` by gnode, `element_results` by ekey: `vn_kv`, `ikss_ka_3ph_max`, `loading_percent_max`, `delv_perc_max` |
| 11 | `update_results` [`project.py:483`](../../gelectrical/model/project.py#L483) | `StudyResults` | Writes node results, copies them to the elements, then adds the earthing and protection results and the tooltips | `element.res_fields` |

OpenDSS is not in this flow. Eight test files in `tests/engine/` use it to check the zone solver, the transformers, the voltages at loads, single-phase circuits and the power balance, for example [`tests/engine/test_zone_solver_opendss.py`](../../tests/engine/test_zone_solver_opendss.py). It is installed in the `test` environment only.

## 4. Audit

Each observation of the first study (2027-01-01, commit `cbe9646`) is marked: **corrected**, **left on purpose** or **still open**. New ones are marked **new**.

- **No rules check in a project with a three-winding transformer (new; large effect where it applies, proven).** pandapower gets no zero sequence data for three-winding transformers, impedances, inductances and XWard equivalents. So `EarthFaultStudy.run` stops before the first fault, also if such an element is out of service or feeds another part of the network: [`faults.py:141`](../../gelectrical/model/studies/faults.py#L141), [`shortcircuit.py:45`](../../gelectrical/model/powerengine/shortcircuit.py#L45). The message advises to switch off the line to ground short circuit. But the rules check needs this calculation: [`pipeline.py:100`](../../gelectrical/analysis/pipeline.py#L100).
  *Example,* run through the backend with `tests/projects/cov_trafo3w.gepro`, `cov_xward.gepro` and `cov_impedance.gepro`:

  | Line to ground short circuit | Analysis | Rules check |
  | --- | --- | --- |
  | On | Stops with a message that names the element | Refused: *The last analysis did not complete* |
  | Off | Complete, without earth faults | Refused: *Rules check needs power flow and both short circuit calculations* |

  *Effect:* not one of the 62 rules can be checked in such a project, not even the voltage drop or the breaking capacity in a part that has nothing to do with the element. No value is wrong, and the old program did not do it either. The [backlog](../backlog.md) (C07) says only that earth faults below such a transformer are not modelled.
  *Suggestion:* first let the rules run without the earth faults, and give *Not checked* for those that need them. The zero sequence data is a second step.
- **Error hidden without a trace: corrected.** `_return_conductor_faults` has no broad `except` any more. An error stops the analysis and is seen.
- **One result dictionary with two owners: still open, small.** `copy_to_elements` gives the element the same dictionary that `StudyResults` holds: [`studyresults.py:901`](../../gelectrical/model/studyresults.py#L901). The earthing and protection steps add their results through the element, so `element_results` is complete only after `update_results`. No wrong value found. A sentence in the docstring would be enough.
- **A comment that is no longer true (new, small).** [`constants.py:151`](../../gelectrical/core/constants.py#L151) says that generators offer no neutral impedance. Since [ADR 0084](../decisions/0084-generator-earth-faults-and-neutral-impedance.md) they do. The short list is used by three-winding and single-phase transformers. Effect: only on a reader.
- **No state leak into the drawing: confirmed.** The analysis writes only `res_fields`, and in the app it runs on a copy. The changes of `net.shunt` and of the generators in `run_unbalanced` are made for the run, and the shunts are put back in a `finally` block ([`loadflow.py:192`](../../gelectrical/model/powerengine/loadflow.py#L192)). Generators and isolated neutrals are replaced in a deep copy ([`shortcircuit.py:152`](../../gelectrical/model/powerengine/shortcircuit.py#L152)).
- **Boundaries: confirmed.** Only `powerengine` calculates with pandapower. The report imports it to print its version. `tests/engine/test_layers.py` holds this.
- F11 and F14 of the [code structure audit](../audits/2027-01-01-code-structure.md), named here before, are **corrected**: `GenericLine` is a class of its own ([`line.py:591`](../../gelectrical/elementmodel/line.py#L591)), and laying types and line types have names ([`line.py:85`](../../gelectrical/elementmodel/line.py#L85)).

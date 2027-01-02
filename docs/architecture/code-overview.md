# Overview of the code

Status: **current**. Navigation: [index](../README.md) ·
[architecture](../../ARCHITECTURE.md) · [backend](backend.md) ·
[frontend](frontend.md).

This page helps a reader to find the way in the code: what the main modules
are, in which order to read them, what the terms mean, and how the main
operations run. It is written for an electrical engineer; no knowledge of the
code is needed. A diagram shows only what is needed to find the way, not
every attribute. The details are in the documents that each section links to.

A name in code type is a file, class, function or method of the code.
`tests/engine/test_code_overview.py` checks that these names, and those in the
diagrams, exist. If you change the structure, update this page in the same
change.

Contents: [1 Layers](#1-layers) · [2 Main modules](#2-main-modules) ·
[3 Reading order](#3-reading-order) · [4 Terms](#4-terms) ·
[5 Diagrams](#5-diagrams) · [6 Units](#6-units-on-the-way-through-the-code)

## 1. Layers

Three programs work together: the window (Vue), a small bridge (Rust) and the
Python process, which holds the project and does all calculations. Which
layer owns what is in
[ARCHITECTURE.md](../../ARCHITECTURE.md#current-architecture).

Calls go in one direction: window, bridge, backend, engine, pandapower. The
engine does not know the backend, and the backend does not know the window;
it only sends events. Inside the engine, `gelectrical/core` is at the bottom
and `gelectrical/reports` at the top. The table of what each package may use is in
[backend §2](backend.md#2-engine-package-gelectrical), and
`tests/engine/test_layers.py` checks it.

## 2. Main modules

Only the modules to know first. [Backend §2](backend.md#2-engine-package-gelectrical)
describes the modules of the engine in detail, and
[frontend §2](frontend.md#2-directory-layout-modernsrc) those of the app.

**Engine**

| Module | What it does |
| --- | --- |
| `gelectrical/core/equipment.py` | What an element is to a solver, as plain data with units |
| `gelectrical/core/protection.py` | The trip curve or damage curve of one element |
| `gelectrical/elementmodel/` | One module for each family of elements; `gelectrical/elementmodel/registry.py` lists all types |
| `gelectrical/model/project.py` | The project, and the start of each step of an analysis |
| `gelectrical/model/networkmodel.py` | The network that the drawing describes: nodes and connections |
| `gelectrical/model/topology.py` | What lies above, below and beside an element, and what feeds it |
| `gelectrical/model/powerengine/` | The only package that uses pandapower |
| `gelectrical/model/studies/` | The load flow and short circuit calculations, one class for each |
| `gelectrical/model/zonesolver/` | Solver for the conductors L1, L2, L3, N and PE with the earth |
| `gelectrical/model/studyresults.py` | Result fields with caption, unit and decimals |
| `gelectrical/model/analysiscontext.py` | Everything that one analysis has worked out, for the checks |
| `gelectrical/model/earthing.py` | Earthing systems, time limits, earth potentials |
| `gelectrical/model/protectionduty.py` | What a device sees of a fault, and how long it takes to clear it |
| `gelectrical/model/selectivity.py` | Selectivity of two devices |
| `gelectrical/model/rulescheck.py` | The electrical rules, and the code that checks all rules |
| `gelectrical/analysis/pipeline.py` | The order of the steps of an analysis |
| `gelectrical/design/earthing/` | [Design of earth electrodes](earthing-design.md) |
| `gelectrical/persistence/` | Reads, converts and writes .gepro files |
| `gelectrical/symbols/` | Symbols and the drawing of a sheet |
| `gelectrical/reports/` | The report, the printed drawing and the graphs |

**Backend and app**

| Module | What it does |
| --- | --- |
| `modern/backend/runtime.py` | Receives requests, runs them one after the other, and runs jobs |
| `modern/backend/session.py` | One open project: commands, undo, revision |
| `modern/backend/document.py` | Snapshots of the project: take, compare, restore |
| `modern/backend/services/` | The methods that the app and AI assistants can call |
| `modern/backend/mcp/` | The server for AI assistants |
| `modern/src-tauri/src/sidecar.rs` | Starts the Python process and passes the messages |
| `modern/src/services/backend.ts` | One function for each backend method that the app uses |
| `modern/src/composables/useWorkspace.ts` | The open projects in the app, and how they follow the backend |
| `modern/src/composables/useEditor.ts` | Sends each edit as a command |
| `packages/engineering-ui/` | [Reusable components](engineering-ui.md): tables, charts, drawing view |

## 3. Reading order

1. `gelectrical/analysis/pipeline.py`: a whole analysis on one page.
2. `gelectrical/model/project.py`: from `setup_base_model` to `update_results`.
3. `gelectrical/elementmodel/element.py`, then `gelectrical/elementmodel/load.py` as a small example.
4. `gelectrical/core/equipment.py`, then `gelectrical/model/networkmodel.py` and `gelectrical/model/topology.py`.
5. `gelectrical/model/powerengine/network.py` and `gelectrical/model/studies/faults.py`.
6. `gelectrical/model/zonesolver/model.py`, then `gelectrical/model/zonesolver/solver.py`.
7. `gelectrical/model/analysiscontext.py`: short, and shows all parts of the checks.
8. `gelectrical/model/protectionduty.py`, then `gelectrical/model/disconnection.py`.
9. `gelectrical/model/ruleinfo.py`, then `gelectrical/model/rulescheck.py`.
10. `modern/backend/session.py`, then `modern/backend/services/drawing.py` and `modern/backend/services/analysis.py`.
11. `modern/src/composables/useWorkspace.ts` and `modern/src/composables/useEditor.ts`.

For calculations, steps 1 to 9 are enough. For the app, read 1, 2, 10 and 11.

## 4. Terms

| Term | Meaning |
| --- | --- |
| field | One input or result of an element, with caption, unit and value |
| node, gnode | A point where the terminals of elements meet, numbered over all sheets |
| ekey | Key of an element in one analysis: (sheet, number on the sheet). It changes when elements are added or removed |
| uid | Permanent name of an element, sheet or earth network |
| zone | Part of the network without a transformer in between. The topology can also count places behind open switches to it. The zone solver joins zones that share an earth network or a protective conductor |
| role | Which device above an element is asked for: the nearest, the one that clears a fault, the one with overcurrent protection, the one for the second earth fault, or the RCD |
| zone of a device | The part of the network that a protective device protects |
| side | One of the two directions from which an element can be fed |
| earth network | One body of electrodes with one voltage and one resistance to earth, in Ω (RB, RE or RA) |
| return path | The way of an earth fault current back to the source: PE, PEN, neutral and earth |
| correction, ΔZ0 | What the real return path adds to the zero-sequence impedance of pandapower, in Ω |
| study | One calculation, for example a load flow. The *coordination study* compares selected devices |
| case | The largest (max) or the smallest (min) fault current of IEC 60909 |
| let-through | Energy I²t (A²s) and peak current that a device lets pass |
| two-wire circuit | A circuit behind a single-phase transformer. pandapower does not know it, so the zone solver calculates it |
| session | One open project in the backend |
| command | One change of the project: one undo step, one revision, one event |
| snapshot | Frozen copy of the project. Parts that did not change are shared with the one before |
| revision | Number that goes up with every change. Results of an older revision are *stale* |
| job | Long work, such as an analysis, beside the normal requests |
| scene | The drawing of a sheet as data, made in Python and shown by the app |

## 5. Diagrams

In the class diagrams a hollow arrow means *is a kind of*, a filled diamond
*consists of*, and a dashed arrow *uses*. In the sequence diagrams time runs
downwards.

### 5.1 Project and elements

```mermaid
classDiagram
    direction TB
    class ProjectModel {
        +drawing_models
        +earth_networks
        +networkmodel
        +results
    }
    class DrawingModel {
        +fields
        +elements
    }
    class ElementModel {
        +fields
        +res_fields
        +ports
        +equipment()
    }
    class NetworkModel {
        +base_elements
        +element_nodes()
        +topology
    }
    class NetworkTopology {
        +devices_above()
        +supply_parts()
    }
    class Line {
        +calculate_parameters()
    }
    class GenericLine
    class Switch {
        +release()
    }
    class ProtectionDevice {
        +line_protection_model
        +ground_protection_model
    }
    class CircuitBreaker
    ProjectModel *-- "1..*" DrawingModel : sheets
    ProjectModel *-- NetworkModel : made by an analysis
    DrawingModel *-- "0..*" ElementModel
    NetworkModel *-- NetworkTopology
    NetworkModel ..> ElementModel : connects
    ElementModel <|-- Line
    Line <|-- GenericLine
    ElementModel <|-- Switch
    Switch <|-- ProtectionDevice
    ProtectionDevice <|-- CircuitBreaker
```

- An element holds its inputs (`fields`) and, after an analysis, its results
  (`res_fields`). `equipment()` gives its data to the solvers, for example
  `LineData` or `TransformerData`.
- Loads, transformers, sources and busbars are made in the same way as the
  line and the switch here. `CircuitBreaker` and `Fuse` are protective devices.
- Two terminals at the same place on a sheet, or joined by a wire, are one
  node. The elements and ports are described in the
  [schematic editor](schematic-editor.md).

### 5.2 Load and save a project

```mermaid
sequenceDiagram
    participant S as services/project.py
    participant D as document.py
    participant G as gepro.py
    participant M as migrations.py
    participant P as ProjectModel
    Note over S,P: Open
    S->>G: read_gepro(path)
    G-->>S: data as it is in the file
    S->>G: load_stored(project, document, pages)
    G->>M: current_form(document, pages)
    M-->>G: data in the form of today
    G->>P: set_model()
    S->>D: apply_file_uids(project, pages)
    Note over S,P: Save
    S->>D: storage_model(project)
    D->>P: get_model()
    P-->>D: data to store
    D-->>S: settings and sheets
    S->>G: write_gepro(path, settings, pages)
```

- Only `gelectrical/persistence/migrations.py` knows older forms of the data.
  Everything else knows the form of today.
- Saving writes a new file, reads it back, keeps the old file as a backup and
  then puts the new one in its place.
- The data and the rules for old files: [project format](project-format.md).

### 5.3 A command, with undo and events

Example: the user changes the rated current of a breaker.

```mermaid
sequenceDiagram
    participant A as useEditor.ts
    participant R as Runtime
    participant S as Session
    participant V as services/drawing.py
    participant D as document.py
    participant H as History
    A->>R: drawing.set_fields
    R->>S: execute(func, label)
    S->>V: set_fields()
    Note over V: check the value,<br/>change the element
    S->>D: capture(project)
    D-->>S: snapshot after the change
    S->>D: diff(before, after)
    D-->>S: what changed
    S->>H: push(HistoryEntry)
    S-->>A: event changed, with the new revision
    R-->>A: answer
    Note over A: the app loads<br/>the drawing again
    Note over A,H: Undo
    A->>R: history.undo
    R->>S: undo()
    S->>D: restore(project, before)
    S-->>A: event changed, with the new revision
```

- If a command fails, `Session` restores the snapshot from before it, so a
  command changes the project completely or not at all.
- The engine holds no undo code. Every entry of `History` is a pair of snapshots.
- The app sends the revision that it knows. A change that is based on an older
  one is refused.
- The contract is in [backend protocol and services](backend-protocol.md).

### 5.4 An analysis, from the button to the results

```mermaid
sequenceDiagram
    actor U as User
    participant W as useWorkspace.ts
    participant S as services/analysis.py
    participant J as Job
    participant L as pipeline.py
    participant P as ProjectModel
    U->>W: Analyse, then Run
    W->>S: analysis.start
    S->>J: start_job()
    S-->>W: number of the job
    Note over J: new_project_from(snapshot)
    J->>L: run_analysis(project, settings)
    L->>P: setup_base_model()
    L->>P: build_power_model()
    L->>P: run_diagnostics()
    L->>P: run_powerflow()
    L->>P: run_sym_sccalc()
    L->>P: run_linetoground_sccalc()
    L->>P: update_results()
    P-->>J: results in the elements
    J-->>W: events progress, changed, job_finished
    W->>S: analysis.results
    S-->>W: result fields of each element and node
    W-->>U: tables, drawing and messages
```

- The analysis works on a copy of the project, so the user can go on editing.
  If the project changes meanwhile, the results are marked *stale*.
- The settings decide which steps run. With load profiles
  `run_powerflow_timeseries` runs in place of `run_powerflow`.
- Results are not saved in the project file.

### 5.5 Load flow and short circuit

```mermaid
classDiagram
    direction LR
    class ProjectModel {
        +power_networks
        +results
    }
    class PowerNetworks {
        +load_flow
        +line_fault
        +earth_fault
    }
    class PowerNetwork {
        +net
        +buses
    }
    class LoadFlowStudy {
        +run()
    }
    class BalancedLoadFlow {
        +run()
    }
    class UnbalancedLoadFlow {
        +run()
    }
    class SymmetricalFaultStudy {
        +run()
    }
    class EarthFaultStudy {
        +run()
    }
    class ReturnPathModel {
        +load_flow_zones()
        +corrections()
    }
    class ZoneModel {
        +solve()
    }
    class StudyResults {
        +node_results
        +element_results
    }
    ProjectModel *-- PowerNetworks
    ProjectModel *-- StudyResults
    PowerNetworks *-- "3" PowerNetwork
    ProjectModel ..> LoadFlowStudy
    ProjectModel ..> SymmetricalFaultStudy
    ProjectModel ..> EarthFaultStudy
    LoadFlowStudy ..> BalancedLoadFlow
    LoadFlowStudy ..> UnbalancedLoadFlow
    UnbalancedLoadFlow ..> ReturnPathModel : N and PE
    EarthFaultStudy ..> ReturnPathModel : return path
    ReturnPathModel ..> ZoneModel : for each zone
```

There are two solvers, and each study takes what it needs from them:

| Study | pandapower | Zone solver |
| --- | --- | --- |
| Load flow, balanced | Voltages and currents | Two-wire circuits |
| Load flow, unbalanced | Voltages and currents of the phases | Currents and voltages of N and PE; whole LV zones where these act back on the phases |
| Three-phase and two-phase faults (IEC 60909) | All | - |
| Line-to-earth and line-to-neutral faults | Z1 and Z0 up to the fault | The correction ΔZ0 of the return path; two-wire circuits |

- `PowerNetwork` holds the pandapower network. There are three, as the
  elements have other data in each kind of calculation.
  `translate` turns the data of an element into a row of pandapower.
- `choose_load_flow` decides if a load flow is balanced or unbalanced.
- `StudyResults` takes the numbers of every study and makes result fields.
- Modules and decisions: [backend §2](backend.md#2-engine-package-gelectrical),
  [ADR 0086](../decisions/0086-multiphase-zone-solver.md),
  [ADR 0087](../decisions/0087-analysis-layers.md).

### 5.6 Earth faults and earthing networks

```mermaid
sequenceDiagram
    participant E as EarthFaultStudy
    participant C as powerengine/
    participant R as ReturnPathModel
    participant Z as ZoneModel
    participant A as AnalysisContext
    participant M as EarthingModel
    E->>C: run_short_circuit(), largest and smallest
    C-->>E: Z1 and Z0 of each node in Ω
    opt a zone with several sources
        E->>C: source_network()
        C-->>E: impedances of the sources in Ω
    end
    E->>R: corrections()
    Note over R: build_earth_model()
    R->>Z: solve(), for 1 A into each node
    Z-->>R: voltages in V per A
    R-->>E: ΔZ0 in Ω
    Note over E: corrected_earth_fault()
    E-->>A: Ik1 in kA and the corrections, in StudyResults
    A->>M: apply_earth_faults()
    Note over M: earth_potentials(),<br/>network_currents()
    A->>M: disconnection_limit()
    M-->>A: earthing system and time limit in s
```

- The fault current is
  Ik1 = 3 · c · Un / (√3 · |2 · Z1 + Z0 + ΔZ0|), with c, the voltage factor of
  IEC 60909.
- `EarthModel` is the list of what is connected to which earth network:
  electrodes, neutral points, exposed conductive parts, and links between earth networks.
- `EarthingModel` gives each node its earthing system (TN, TT or IT). The
  system follows from the supply that is in service.
- The voltages are for 1 A. Times the fault current they give the earth
  potential rise UE and the currents of the earth networks.
- The [earthing design module](earthing-design.md) works out the resistance of
  an earth network from its electrodes. It gives this resistance, and the
  coupling through the soil, to the network analysis.

### 5.7 Protection and coordination

```mermaid
classDiagram
    direction LR
    class AnalysisContext {
        +write_protection_results()
    }
    class SupplySides {
        +of()
    }
    class FaultZones {
        +ik_max()
        +ik_min()
    }
    class Disconnection {
        +time()
        +trip_values()
    }
    class LetThrough {
        +energy()
    }
    class LineProtection {
        +check()
    }
    class Selectivity {
        +result()
    }
    class EarthSelectivity {
        +result()
    }
    class PairCheck {
        +result()
        +intervals()
    }
    class FaultCurrent {
        +i_ka
        +seen_by()
        +curve_of()
    }
    class ProtectionModel {
        +get_time()
        +get_current()
    }
    AnalysisContext *-- SupplySides
    AnalysisContext *-- FaultZones
    AnalysisContext *-- Disconnection
    AnalysisContext *-- LetThrough
    AnalysisContext *-- LineProtection
    AnalysisContext *-- Selectivity
    AnalysisContext *-- EarthSelectivity
    Selectivity ..> PairCheck : two devices
    PairCheck ..> ProtectionModel
    Disconnection ..> FaultCurrent : at the device
    FaultCurrent ..> ProtectionModel : trip curve
```

- Each part answers one question, for example `Disconnection`: how long until
  the devices above clear the fault?
- `FaultCurrent` refers a fault current to the voltage of the device, also
  through the vector group of a transformer.
- An element that is fed from both sides has an `AnalysisContext` of its own
  for each side, with fault currents from one more calculation.
- The [coordination view](graphing.md) gets its curves from
  `coordination_dataset`, and its checks from `study` in
  `gelectrical/model/coordinationstudy.py`. The checks use the classes above,
  so the view, the results and the rules agree.

### 5.8 Rules check

```mermaid
sequenceDiagram
    participant P as ProjectModel
    participant K as rulescheck.py
    participant C as RuleChecker
    participant R as Rule
    participant A as AnalysisContext
    P->>K: electrical_rules_check(context, settings)
    Note over K: enabled_rules()
    loop each element
        K->>C: results(ekey, rules)
        loop each rule for this type of element
            C->>R: when: does the rule apply here?
            C->>A: inputs: values of the element, node and devices
            A-->>C: values, or what is missing
            C->>R: check: is the condition met?
        end
        C-->>K: RuleResult of each rule
    end
    Note over K: get_message_data_struct()
    K-->>P: messages, in groups
```

- A `Rule` is data: number, caption, clause of the standard and short
  expressions. The electrical rules are in `gelectrical/model/rulescheck.py`,
  the earthing rules in `gelectrical/model/earthingrules.py`.
- An outcome is passed, failed, warning or not checked. If data is missing
  (`MissingData`) a rule is *not checked*; it never passes.
- Example, disconnection of a line: the rule passes if the current Ia that trips
  the device within the time limit is below the fault current If at the device.

### 5.9 App and backend

```mermaid
classDiagram
    direction LR
    class createWorkspace {
        +runAnalysis()
        +onEvent()
        +refresh()
    }
    class createEditor {
        +setFields()
        +addWire()
    }
    class BackendClient {
        +request()
        +onEvent()
    }
    class Sidecar {
        +ensure_started()
        +request()
    }
    class Runtime {
        +submit()
        +start_job()
        +emit()
    }
    class Session {
        +project
        +execute()
        +undo()
        +analysis
    }
    createEditor ..> createWorkspace
    createWorkspace ..> BackendClient
    BackendClient ..> Sidecar : Tauri command
    Sidecar ..> Runtime : JSON Lines
    Runtime *-- "0..*" Session
```

- `createWorkspace` holds the open projects and `createEditor` the editing.
  Both are functions, not classes; `useShell` brings them together for the
  window.
- `Session` keeps the results of the last analysis in `AnalysisState`.
- The app calculates no engineering values. After each change that the backend
  reports, it loads the drawing and the results again.
- In the browser (development and tests) a small server takes the place of
  `Sidecar`; the rest is the same.
- `Runtime` runs all requests one after the other on one thread, and an
  analysis on a second one.
- More: [frontend](frontend.md), [backend protocol](backend-protocol.md),
  [packaging](packaging.md).

### 5.10 AI assistants (MCP)

```mermaid
sequenceDiagram
    actor C as AI assistant
    participant M as McpServer
    participant T as tools.py
    participant O as Owner
    participant R as Runtime
    participant S as Session
    C->>M: edit_drawing(), over local HTTP
    M->>R: run_on_owner()
    R->>T: edit_drawing()
    T->>S: execute(), one command for all operations
    T->>O: call(method)
    O->>R: dispatch(method)
    R->>S: execute(), joins the command above
    S-->>R: event changed, with the source mcp
    T-->>M: result and new revision
    M-->>C: answer
```

- The tools call the same methods on the same thread as the app, so an edit by
  an assistant is one undo step, and the user sees it at once.
- `run_analysis` starts the same job as the button, and waits for it.
- Tools, rights and settings: [MCP](mcp.md).

## 6. Units on the way through the code

The user enters and reads the usual units. Between the modules the units
below are used. Each change of unit is made in one place.

**Load flow and short circuit**

| Where | What | Units |
| --- | --- | --- |
| `fields` of the elements | Inputs of the user | kV, A, kA, kVA, MVA, kW, mm², km, Ω/km |
| `equipment()` | Data for the solvers | kV, kA, MVA, MW, Mvar, km, Ω/km, nF/km |
| `PowerNetwork` | Rows of pandapower | the same |
| `LoadFlowResult` | Voltages, power flows, voltage drop | per unit, MW, Mvar, kA, % |
| `SymmetricalFaultResult` | Ik3, Ik2, peak current, Z1 | kA, Ω |
| `EarthFaultResult` | Ik1, Z1 and Z0, corrections | kA, Ω |
| `res_fields` of the elements | Results to read | with the unit in each field |

**Return path and earthing**

| Where | What | Units |
| --- | --- | --- |
| `EarthModel` | Resistance of the earth networks, soil | Ω, Ω·m |
| `ZoneModel` | Impedances in; voltages for 1 A out | Ω, V per A |
| `earth_potentials` | Earth potential rise, current to earth | V, kA |
| `network_currents` | Current of each earth network | A |
| `EarthingModel` | Time limit for disconnection | s |

**Protection**

| Where | What | Units |
| --- | --- | --- |
| Parameters of a trip curve | Settings of the device | multiples of In, A, kA, s |
| `ProtectionModel` | Points of the curve | A, s |
| `FaultCurrent` | Fault current at its node; `seen_by` gives it at the device | kA; A |
| `Duty` | Clearing time, and the device that decides it | s |
| `LetThrough` | Energy I²t | A²s |
| `PairCheck` | Limit of selectivity Is; shown in kA | A |

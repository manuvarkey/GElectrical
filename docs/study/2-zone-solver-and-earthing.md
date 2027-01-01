# 2. Zone solver and earthing systems

*Current (2027-01-01, commit `cbe9646`).* Part of the [code study](README.md).

**Slice:** how an earth fault current flows back, which earthing system applies at each node, and the design of earth electrodes.
**Entry point:** `EarthFaultStudy.run` in [`faults.py:138`](../../gelectrical/model/studies/faults.py#L138). The second entry point is the calculation of an electrode layout, `solve` in [`solver.py:259`](../../gelectrical/design/earthing/solver.py#L259).
**Object we follow:** the zone, with its conductors and earth networks.

**One result is wrong in a special case.** See the first point of [part 4](#4-audit).

A *zone* is a group of nodes that are connected without passing a transformer. pandapower knows the phases and a zero-sequence impedance. It does not know where the neutral, the protective conductor and the earth electrodes really are. The zone solver works with L1, L2, L3, N and PE as single conductors and gives a correction for Z0.

## 1. Class structure

### 1a. Zone solver

```mermaid
classDiagram
    direction TB
    class ReturnPathModel {
        +corrections(node_vn_kv)
        +neutral_corrections()
        +open_end_corrections()
        +electrode_resistances()
        +it_second_fault()
        +load_flow_zones()
    }
    class ZoneSet {
        +zones
        +model(index, case)
        +uncertain_nodes()
    }
    class Zone {
        +nodes
        +sources
        +bonds
    }
    class ZoneModel {
        +solve()
        +faults()
        +no_return_nodes()
    }
    class ZoneEarth {
        +networks
        +neutral
        +body
    }
    class ZoneSolution {
        +dz
        +voltages
        +transfer
    }
    class Section {
        +kind
        +neutral
        +metallic
    }
    class LoadFlowZones {
        +solved()
        +groups
    }
    class ZoneLoadFlow {
        +solve()
    }
    ReturnPathModel *-- ZoneSet
    ReturnPathModel ..> LoadFlowZones : makes
    ZoneSet *-- Zone
    ZoneSet ..> ZoneModel : makes
    ZoneModel o-- Section
    ZoneModel o-- ZoneEarth
    ZoneModel ..> ZoneSolution : gives
    LoadFlowZones ..> ZoneLoadFlow
    ZoneLoadFlow o-- ZoneModel
```

`ZoneModel` knows no network and no elements, only points, sections and sources ([`solver.py:223`](../../gelectrical/model/zonesolver/solver.py#L223)). `ReturnPathModel` is the one class that the rest of the engine asks ([`model.py:56`](../../gelectrical/model/zonesolver/model.py#L56)).

### 1b. Earthing of the network

```mermaid
classDiagram
    direction TB
    class EarthingModel {
        +zones
        +node_system
        +earth_potentials
        +resolve()
        +disconnection_limit(ekey, vn_kv)
        +apply_earth_faults(faults)
    }
    class Anchor {
        <<namedtuple>>
    }
    class ReturnPathModel {
        +earth_model
    }
    class EarthModel {
        +networks
        +connections
        +links
        +couplings
    }
    class EarthNetwork {
        +r_earth
        +ideal
    }
    class EarthConnection {
        +node
        +network
    }
    class EarthLink {
        +a
        +b
    }
    class SoilCoupling {
        +networks
        +r
    }
    class HvFaultStudy {
        +ue_by_element()
        +uf_by_element()
    }
    class ItFaults {
        +first()
        +second_at()
    }
    EarthingModel *-- Anchor : sources
    EarthingModel o-- ReturnPathModel
    ReturnPathModel *-- EarthModel
    EarthModel *-- EarthNetwork
    EarthModel *-- EarthConnection
    EarthModel *-- EarthLink
    EarthModel *-- SoilCoupling
    HvFaultStudy o-- EarthingModel
    ItFaults o-- EarthingModel
```

### 1c. Electrode design

```mermaid
classDiagram
    direction TB
    class registry {
        <<module>>
        +MODULES
        +soil_couplings(project)
        +analysis_messages(project)
    }
    class layout {
        <<module>>
        +geometry_hash()
        +is_current()
        +soil_couplings(project)
    }
    class solver {
        <<module>>
        +build()
        +solve()
        +remembered()
    }
    class SolvedLayout {
        +record()
        +electrode_shares()
    }
    class results {
        <<module>>
        +network_voltages()
        +densities()
    }
    class voltagemaps {
        <<module>>
        +voltage_map()
        +profile()
    }
    class permissible {
        <<module>>
        +voltages()
        +density()
    }
    registry ..> layout
    solver ..> layout
    solver ..> SolvedLayout : makes
    voltagemaps ..> SolvedLayout
    results ..> layout
    results ..> permissible
```

The library `earthing` is imported in `solver.py`. It makes the elements and solves them for 1 A in each network ([ADR 0100](../decisions/0100-earthing-library-as-a-dependency.md)).

## 2. Execution flow

### 2a. Earth fault study

```mermaid
sequenceDiagram
    autonumber
    participant S as EarthFaultStudy
    participant X as pandapower
    participant R as ReturnPathModel
    participant Z as ZoneSet
    participant M as ZoneModel
    participant E as EarthingModel
    S->>X: calc_sc 1ph, max and min
    X-->>S: Z1, Z0 per node (ohm)
    S->>R: source_networks_needed()
    S->>R: use_source_networks()
    S->>R: corrections(node_vn_kv)
    R->>Z: model(index, case)
    Z->>M: sections, sources, earths
    alt zone without a source
        R->>R: simple correction 3 RA<br/>#8203;
    else isolated neutrals only, or no return
        R->>R: no_return, current 0<br/>#8203;
    else zone with a return path
        R->>M: solve()
        M-->>R: dz (ohm), voltages for 1 A
    end
    R-->>S: dZ0 max and min, basis
    S->>S: corrected_earth_fault() in kA<br/>#8203;
    S-->>E: EarthFaultResult
    E->>E: apply_earth_faults() in V and A<br/>#8203;
```

Step 15 runs later, in `update_results`, when the `AnalysisContext` is made ([`analysiscontext.py:113`](../../gelectrical/model/analysiscontext.py#L113)). If a zone cannot be solved, its nodes get no current and the reason. No estimate is put in its place ([`model.py:623`](../../gelectrical/model/zonesolver/model.py#L623)).

### 2b. Calculation of an electrode layout

```mermaid
sequenceDiagram
    autonumber
    participant B as service solve
    participant S as solver.solve
    participant L as library earthing
    participant P as ProjectModel
    B->>S: layout in a job
    S->>S: _check_soil, _check_size<br/>#8203;
    S->>L: Network, add_rod, add_strip
    S->>L: generate_model, solve_model
    L-->>S: resistance matrix (ohm)
    S->>L: again, elements twice as large
    L-->>S: matrix for the accuracy check
    S-->>B: SolvedLayout
    B->>P: modify_design(record)
    Note over P: the next analysis<br/>reads soil_couplings
```

## 3. Data flow

| Step | File and function | Input, units | What happens | Output, units |
| --- | --- | --- | --- | --- |
| 1 | `build_earth_model` [`earthnetworks.py:615`](../../gelectrical/model/earthnetworks.py#L615) | Network fields of busbars, sources and windings; project list of earth networks (ohm) | Collects what connects where: electrodes, neutrals, bodies, links, soil couplings | `EarthModel` |
| 2 | `line_section` [`zones.py:52`](../../gelectrical/model/zonesolver/zones.py#L52) | Line data (ohm/km, km), soil resistivity (ohm m), frequency | Carson formulas; the impedance of the whole length | `Section`: matrix in ohm |
| 3 | `ZoneSet.model` [`zones.py:343`](../../gelectrical/model/zonesolver/zones.py#L343) | Zone, sections, sources, case `max`, `min` or `load` | Joins the sections and earths of one zone, and attaches zones that share an earth network | `ZoneModel` (ohm) |
| 4 | `ZoneModel.solve` [`solver.py:624`](../../gelectrical/model/zonesolver/solver.py#L624) | Equations | Solves the nodal equations for 1 A into each node; subtracts what pandapower already counts | `ZoneSolution`: `dz` in ohm, voltages in V per A |
| 5 | `_zone_corrections` [`model.py:636`](../../gelectrical/model/zonesolver/model.py#L636) | `dz` | ΔZ0 = 3·dz; marks nodes without a return path or without data | `{'max', 'min', 'basis', 'split', 'networks'}` |
| 6 | `corrected_earth_fault` [`faults.py:115`](../../gelectrical/model/studies/faults.py#L115) | Z1, Z0, ΔZ0 in ohm; Un in kV | Ik1 from the corrected loop | kA |
| 7 | `earth_potentials`, `network_currents` [`earthvoltages.py:76`](../../gelectrical/model/earthvoltages.py#L76) | V per A, and Ik1 in kA | **kA to A (times 1000)**; voltage of the earth | `epr_v` in V, `i_e_ka` in kA, network currents in A |
| 8 | `resolve` [`earthing.py:144`](../../gelectrical/model/earthing.py#L144) | System of each source, overrides of busbars | One system for each zone, changed below a busbar that sets its own | `node_system` |
| 9 | `write_node_results`, `write_element_results` [`earthingresults.py:115`](../../gelectrical/model/earthingresults.py#L115) | Values of 7 and 8 | Result fields | `earthing_system`, `epr_v`, `disc_time_limit` (s) |
| 10 | `solve` [`solver.py:259`](../../gelectrical/design/earthing/solver.py#L259) | Electrodes in m, soil in ohm m | Library; stored for 1 A, so that no new solve is needed for another current | Resistance matrix in ohm |
| 11 | `soil_couplings` [`layout.py:816`](../../gelectrical/design/earthing/layout.py#L816) | Stored matrix | Gives the mutual resistances to the network analysis | ohm |
| 12 | `network_voltages` [`results.py:36`](../../gelectrical/design/earthing/results.py#L36), `densities` [`results.py:63`](../../gelectrical/design/earthing/results.py#L63) | Network currents in A | V = R·I, shares of the electrodes | V, A/m² |

In the unbalanced load flow the units change at the border between pandapower and the zone solver: MW, Mvar and per unit on one side, VA, V and A on the other ([`zoneexchange.py:170`](../../gelectrical/model/powerengine/zoneexchange.py#L170)).

## 4. Audit

Known and not repeated here: F7 (the design package and the model package import each other) of the [code structure audit](../audits/2027-01-01-code-structure.md), and the earth model limits in the [backlog](../backlog.md).

- **Wrong earthing system behind an open coupler (wrong result, proven).** `resolve` takes the zones from the graph that also holds open switches and sources out of service ([`earthing.py:156`](../../gelectrical/model/earthing.py#L156), `in_service=False` in [`topology.py:561`](../../gelectrical/model/topology.py#L561)), and then the system of the *first* source for the whole zone ([`earthing.py:160`](../../gelectrical/model/earthing.py#L160)).
  *Example:* T1 (TN-S) feeds board B1 and T2 (TT) feeds board B2. A breaker QC between the boards is open. Load X2 is on B2, 240 V, 16 A, socket outlets.

  | Result at X2 | Without QC | With QC, open |
  | --- | --- | --- |
  | Earthing system | TT (from T2) | TN-S (from T1) |
  | Limit of the disconnection time | 0.2 s | 0.4 s |
  | E-10 (TT: load protected by an RCD) | Warning | Not in the list at all |
  | E-02 (sources of a zone have the same system) | Passed | Failed for T1 and T2 |

  *Effect:* the time limit is twice as long as allowed, and the RCD check is missing. The failed rule E-02 does tell the user that something is wrong, but names the sources and not these results. It needs two sources with different systems and an open device between them. With the same system on both sides nothing changes. That zones also pass open devices is wanted for the protective conductor ([ADR 0048](../decisions/0048-open-switching-devices-keep-the-pe.md)). For the system of a part that is supplied, I found no decision that asks for it.
- **The same question, two graphs.** Supplies are worked out on the graph in service (`supply_parts`, [`topology.py:572`](../../gelectrical/model/topology.py#L572)), the earthing system on the graph with open switches. This is the cause of the point above. `AGENTS.md` rule 11 asks for one place for "is it in service".
- **Shortcut beside the full solution.** A zone without electrodes and with one ideally earthed source gets the correction 0 without a solve. It is deliberate and explained in the code ([`model.py:636`](../../gelectrical/model/zonesolver/model.py#L636), step 4; ADR 0066 section 4; backlog C77).
- **State: nothing found.** The models are built new for each run. `solver.py` keeps up to four solved layouts in memory, behind a lock and found by the geometry hash ([`solver.py:290`](../../gelectrical/design/earthing/solver.py#L290)), so a changed layout cannot read an old one.

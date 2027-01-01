# 0065. Structure of network lookups, earthing, protection checks, the return path model and migrations

- Status: Plan and D1 to D5 agreed by the owner (2026-12-21; D4: no change).
  All stages are implemented ([stage 1](#stage-1-as-built), 1b,
  [stage 2](#stage-2-as-built), [stage 3](#stage-3-as-built),
  [stage 4](#stage-4-as-built), [stage 5](#stage-5-as-built)), and so are D1,
  D2 and D3. What waits for a later need is listed in the
  [consolidated plan](#consolidated-plan). D5 is carried out by
  [ADR 0066](0066-fault-places-and-grid-earthing.md) (built 2026-12-23, baseline update approved 2026-12-23): grid bus and
  open end as fault places, no value where a zone cannot be solved, and the
  zone-without-electrodes shortcut kept with its reason.
- Date: 2026-12-21
- Related: [ADR 0011](0011-safe-expressions.md),
  [ADR 0038](0038-earth-fault-return-path-and-epr.md),
  [ADR 0047](0047-earth-networks.md),
  [ADR 0059](0059-let-through-data-and-short-circuit-selectivity.md),
  [ADR 0061](0061-rule-ids-and-groups.md),
  [ADR 0064](0064-fault-durations-grid-clearing-time-and-disconnection-time.md),
  [backlog](../backlog.md) C21, C46, C63, C66, C69

Reviewed at `master` commit `12a5979`, which contains `fd646c3` and the
later commits of `claude/great-clarke-m466fp`.

## Context

The owner asked whether architecture or OOP changes can simplify how the
rules check, selectivity, earthing and results code finds network objects
and their data. The scope was then extended to modularity, migrations, the
return path model and special cases in the calculations.

### Findings

**F1. The same question is answered in several places.**

| Question | Where it is answered now |
| --- | --- |
| Source side and load side of an element | `NetworkModel.get_upstream_node_of_element`, `get_downstream_node_of_element`, `get_check_nodes`; `ProtectionData._sides`; inline in `PandaPowerModel.return_conductor_faults` and `modern/backend/services/earthnetworks.py` |
| Protective devices above an element | `get_upstream_element` with one of two code lists, called from the rules engine, `earthing.py`, `earthingrules.py` and `selectivity.py`; `ProtectionData._upstream_devices`; `EarthingModel.upstream_rcds` |
| Busbar at a node | `busbars_by_node()` in 10 places; 5 of them rebuild the same `busbar_at` dictionary |
| How long a device takes to clear a fault | `EarthingModel.fault_duration` and `ProtectionData.disconnection_time` have almost the same loop and messages; the CPE rules do it again as expressions |
| Current referred to the device voltage | 10 rule expressions, `device_scale` (3 callers), the ratio in `_selectivity`, the scale in `coordination.py` |

The last row has already cost a wrong result: C69 was one voltage ratio
written upside down in some of these copies.

**F2. "The device above" has two meanings.** The rules take the nearest
breaker, fuse or contactor, even without a trip curve. Selectivity and the
zones of Ik min go on to the next device with a line curve. They differ for
7 circuits in the projects measured. Two of them matter:

| Circuit | Rules use | Curve above | P-02 now | With the breaker above |
| --- | --- | --- | --- | --- |
| `sample` M1 | contactor A2-K1, no curve | A2-Q1 | Failed ("no tripping curve") | Failed: 1.22 s, limit 0.4 s |
| `cov_advanced` M9 | contactor K9, no curve | Q8 | Failed ("no tripping curve") | **Passed**: 0.01 s, limit 5 s |

Two more have no curve anywhere above and are right to fail. For the other
three the nearest device is an RCCB: right for earth faults, passed over
for selectivity.

**F3. Rule arguments are positions, and errors are hidden.** A rule reads
`arg1[0]`, `arg2[1]/arg3[1]`; the meaning is only in the order of a tuple.
The caption is the rule's identity in three tables. `eval_` turns every
exception into `None`, so missing data and a programming error both show as
*Failed*.

**F4. Results travel through changeable attributes.** `earthing` and
`protection_data` are set on `NetworkModel` after the analysis and read back
with `getattr(network, 'earthing', None)`. Step order in
`ProjectModel.update_results` matters but nothing enforces it.
`earthing.py` and `earthingrules.py` import each other.

**F5. The return path model is rebuilt for each question.** Five entry
functions each take `(network, f_hz, rho_ohm_m, default_system)`;
`zone_earth_of` takes 8 arguments, `_attached_layers` 9. The section kind
is tested in 12 functions. The rule for which
return nodes are joined is written three times (`_earth_floating_parts`,
`no_return_nodes`, `return_impedances`).

**F6. Migration works, but the chain is spread out.** The page and element
loop is written 5 times in `migrations.py`. The order of steps and the
version tests are in `ProjectModel.set_model`. Clipboard text skips
migration (C46, C66); the owner leaves this as it is (D4).

**F7. Large functions.** `run_powerflow_timeseries` is 746 lines,
`run_powerflow` 400, `LTCableIEC.calculate_parameters` 329. The diversity
calculation is written once for balanced and once for three phase power
flow, each below a commented-out earlier method.

**F8. The earthing, fault voltage and selectivity modules mix several jobs.**

| Module | Lines | State |
| --- | --- | --- |
| `earthing.py` | 881 | One class, `EarthingModel`, resolves earthing systems, sets time limits, works out fault durations, IT first and second faults and earth potentials, and writes results. It is filled in three stages; an attribute read too early is empty, not an error |
| `earthingrules.py` | 1227 | HV fault voltages (UE, Uf, U1, U2) and the rule table in one file. The "keep the smallest margin" test is written 8 times in 5 functions, the IT factor √3 on U0 in two, the higher of the two EPR values in three. `tn_board_checks` is called only by tests |
| `selectivity.py` | 821 | The comparison of two devices is clean and needs no network. `ProtectionData` mixes network search, selectivity, let-through, Ik min zones, disconnection time and results, with one cache keyed by strings and tuples |
| `shortcircuitdata.py` | 551 | Good: one job, no network |
| `earthnetworks.py` | 660 | Good. Its version 1 mapping also serves new elements |
| `core/standards.py` | 185 | Good: tables and lookups only |
| `coordination.py` | 546 | Graph data only; no change needed for this ADR |
| `protection.py` | 1077 | Trip curves; only its function list was reviewed |

One difference was found on the way: selectivity derives a fuse's
pre-arcing I²t at the grid frequency, the let-through graph and the curve
dialog always at 50 Hz. At 60 Hz the graph would show 20 % more than the
check uses. No fuse file supplied with the application needs a derived
value, so only a user's own data is affected.

### Measurements

Scratch scripts wrapped the engine; no repository code was changed. Single
power flow, then the rules check. 16 of 21 projects ran. `cov_impedance`,
`cov_trafo3w` and `cov_xward` stop in the short circuit or power flow, and
`empty` and `islanded` stop at the diagnostics.

| Measurement | Result |
| --- | --- |
| `get_upstream_element` | 1386 calls for 407 different questions |
| `busbars_by_node` | 524 calls for 16 different answers (one per project) |
| `board_checks` | 3 times per run, same answer |
| Every lookup remembered (prototype) | Element results and rule messages identical on all 16 projects |
| Update and rules check, `cov_earth_faults` (65 elements) | 382 ms, 128 ms with lookups remembered |
| Whole analysis, same project | 2.4 s, mostly pandapower: **speed is not the reason for this change** |
| Zones of the return path | Built 2 to 7 times per run, 1 or 2 different (9 projects) |
| Return path parts shared between questions (prototype) | Element and node results and messages identical on those 9 projects |
| Sides of an element, `_sides` against the `NetworkModel` pair | Same for every element |
| P-01 and P-02 against the shown disconnection time | Same verdict for every line and load with a time |

Meshed networks are the exception for speed. `all_simple_paths` lists every
route, which doubles with each rung of a ladder network: 131 072 routes and
2.0 s for one question at 36 nodes. The nodes on those routes can be found
exactly from the biconnected parts of the graph in 0.2 ms. Both methods gave
the same nodes in every case tried (all 16 projects and the ladders).

**Test gap:** no project measured has a circuit with two protective devices
feeding it in parallel. The baseline would not notice a change there.

## Decision

### Consolidated plan

All ten ideas below were weighed again as one design. Five stages are
proposed now. The rest waits until a feature needs it, because without that
feature it costs more in review and risk than it gives back.

```mermaid
flowchart TD
    N["NetworkModel: elements, node mapping, graphs"] --> T["NetworkTopology (P1)"]
    T --> D["FaultCurrent, clearing time (P2)"]
    T --> R["ReturnPathModel (P3)"]
    D --> E["Earthing, IT faults (P8)"]
    R --> E
    E --> H["HvFaultStudy (P9)"]
    D --> S["Fault zones, let-through, selectivity (P10)"]
    E --> S
    H --> C["Rules and results: read only"]
    S --> C
```

Each part reads only from the parts above it. One `AnalysisContext` (P6)
holds them for a run. Rules and results never work out a value themselves.

| Stage | Content | From | Ends with | Risk |
| --- | --- | --- | --- | --- |
| 1. Foundation | Tests for the gaps; `NetworkTopology`; `FaultCurrent` and one clearing time function | P1, P2 | One definition of "device above", source and load side, and voltage ratio | Low to medium |
| 1b. Hidden rule errors (F3) and C72 | A program error in a rule is reported, not read as a result; rated current in L-04 referred to the line voltage | P5, D2 | *Done 2026-12-22* (moved ahead of stage 2 by the owner) | Low |
| 2. Fault voltage and earthing | HV fault checks out of the rules file, `HvFaultStudy`; IT faults and result writing out of `EarthingModel`; `AnalysisContext` | P9, P6, P8 | *Done 2026-12-22.* No import cycle; the value shown is the value checked | Low to medium |
| 3. Protection | `ProtectionData` split into fault zones, let-through and selectivity | P10 | *Done 2026-12-22.* Disconnection rules free of selectivity code | Low |
| 4. Return path | `ReturnPathModel` and `ZoneModel`, one join rule | P3, steps 1, 2 and 4, and `ZoneModel` of step 3 | *Done 2026-12-22.* One build per run and node set; short signatures | Medium |
| 5. Rules | `Rule` class with named inputs; then D3 | P5 | *Done 2026-12-23* ([as built](#stage-5-as-built); D3 [as built](#d3-as-built), baseline updated, owner approved 2026-12-23). A rule can tell missing data from a failed check | Medium |

Stage 1 comes first. Stages 2 to 5 need only stage 1 and can be done in
any order. Stage 5 was added when the owner agreed D3. No stage is meant to
change a result; D1, D2, D3 and D5 are separate commits after the stage they
need (D1 and D2 after stage 1, D5 after stage 4, D3 after stage 5).

| Waits | Until |
| --- | --- |
| Section classes of the return path (P3) | A new kind of section is added: separate neutral (C25 option B) or tower-earthed wire (C33) |
| Selectivity method classes (P10) | Maker selectivity tables are added; two methods do not need classes |
| Migration registry (P4) | The next file format change. Paste no longer needs it (D4), so today it only tidies working code |
| Path search for meshes (P7) | Meshed networks matter to users |
| Further split of `EarthingModel` (P8), the generic diversity function and `Winding` | The code is changed for another reason |

The sections P1 to P10 give the detail of each idea in full, including the
parts that wait. Changes that do move results are listed apart in
[Decisions for the owner](#decisions-for-the-owner).

### Stage 1 as built

*Current, 2026-12-21.* `model/topology.py` and `model/protectionduty.py`.
The names differ from the sketches in P1 and P2 where the code asked for it:

- `nearest_above`, `nearest_below`, `all_above`, `nodes_above`,
  `nodes_between`, `sides`, `check_nodes`, `devices_above(ekey, role)`,
  `busbar_at`, `zone_graph` and `zones` replace the search methods of
  `NetworkModel`, which are removed. `fed_loads` is `nearest_below` with the
  load codes. The node elements shown on a page stay with `NetworkModel`.
- `devices_above` remembers the search but reads curves and types each
  time, as these are inputs and not part of the graph.
- `NetworkModel.topology` gives a new object once the elements or the graph
  are built again, so answers cannot outlive them.
- `refer(current, from_kv, to_kv)` is the one voltage ratio. The rule
  expressions call it by name, in place of the planned `p.<name>`: with
  several devices above, a value of the element could not say which device
  is meant.
- `FaultCurrent` holds one current and its voltage. The three phase
  currents and `through(transformer)` come with D2, as nothing would use
  them before.
- `NodeFaults` came with stage 2, which rewrote the code that reads it.

### Stage 2 as built

*Current, 2026-12-22.* No result changed.

| Module | Content |
| --- | --- |
| `model/hvfaultchecks.py` | `HvFaultStudy`, `FedWinding`, `Check` with `margin`, `worst` |
| `model/itfaults.py` | `ItFaults`: first and second fault of the IT parts |
| `model/earthingresults.py` | All earthing result fields, captions and tooltips |
| `model/analysiscontext.py` | `AnalysisContext`: the parts of one run |
| `model/earthing.py` | `EarthingModel`: earthing systems, time limits, fault durations, earth potentials |
| `model/earthingrules.py` | The earthing rule table and the values its expressions read |

Where it differs from the sketches in P2, P6, P8 and P9:

- `AnalysisContext` holds `earthing`, `it_faults`, `hv_faults` and
  `protection`, made in this order. The topology stays with the network. The
  return path model joined it with stage 4.
- `ProjectModel.analysis` is the context of the current network, and None
  once the network is built again. `NetworkModel` has no analysis values any
  more.
- `HvFaultStudy(earthing)` takes the node voltage from the earthing model.
  U1 and U2 of a board come with `boards`. `table_u1` has the U1 of Table
  44.A1 only: its U2 was worked out but never shown or checked, so it is
  removed. The results and rules E-14, E-15 and E-22 read `ue_by_element`,
  `uf_by_element` and `stress_by_element`.
- The fault time at an HV node without a busbar is still taken from one
  transformer in `fault_times` and from each transformer in `table_u1`. To
  merge them needs a decision (see the risk under P9).
- `NodeFaults` is in `protectionduty.py`. Selectivity, the IT second fault and
  the node voltage of the earthing model read it. The rule expressions still
  use result codes, until stage 5.
- `earthing_rules_check` moved to `rulescheck.py`, as it ran the rule engine
  from the rule table. `tests/engine/test_analysis_context.py` checks that the
  modules do not import each other in a circle, and
  `tests/engine/test_hv_fault_voltages.py` that the voltages shown are the
  ones checked.

### Stage 3 as built

*Current, 2026-12-22.* No result changed. `ProtectionData` is gone.

| Module | Content | Constructor |
| --- | --- | --- |
| `model/faultzones.py` | `FaultZones`: Ik max, Ik min, zones | network, node results, earthing model |
| `model/letthrough.py` | `LetThrough`: let-through of the lines, read by the rules as `p` | network, node results |
| `model/selectivity.py` | `selectivity_limit` for two devices; `Selectivity`: the pairs of a network | network, node results, grid frequency |
| `model/disconnection.py` | `Disconnection`: faults to clear, disconnection time, trip check, read by the rules as `d` | network, fault zones, earthing model, IT faults |
| `model/protectionresults.py` | All their result fields, captions and tooltips | |

`AnalysisContext` makes them in this order after the earthing parts and holds
them as `fault_zones`, `let_through`, `selectivity` and `disconnection`.

**Where the disconnection checks belong.** `disconnection_faults`,
`disconnection_time` and `trip_check` have a class of their own,
`Disconnection`. The other places were weighed and rejected:

- *In `FaultZones`.* It knows fault currents only. The disconnection checks
  also need the time limit, the device curves, the transformers on the way
  and the IT second fault. Selectivity would then depend on a class that
  holds a rule.
- *In `EarthingModel`.* It is made first, and the zones of Ik min need its
  result. The two would need each other. Its `fault_duration` asks another
  question: how long one given fault lasts.
- *In `protectionduty.py`.* It knows devices and faults, not the network.
- *In the rules file.* The time shown would then come from other code than
  the time checked.

The device view `d` moved with them. Its L-G share is also used by the line
protection and transformer rules, but it is what one device sees of a fault
of the circuit, the same question.

Where it differs from the sketch in P10:

- No selectivity method classes. They wait for maker selectivity tables. The
  Icw limit stays a cap after the method.
- Let-through keeps the nearest device that clears a fault (`CLEARING`),
  selectivity the nearest with a curve (`LINE_CURVE`) (F2). A test holds
  both.
- What two parts share has one place: the L-G fault seen at a device
  (`earth_fault_at`) and the clearing time of a curve
  (`curve_clearing_time`) in `protectionduty.py`, the 0.1 s limit between
  curves and let-through data in `shortcircuitdata.py`.
- The grid frequency of the let-through graph and the curve dialog is not
  part of this stage, as it changes what is shown at 60 Hz (backlog C74).

`tests/engine/test_analysis_context.py` checks that the new modules import
nothing in a circle, and that disconnection, fault zones and let-through do
not reach the selectivity code, directly or through another module.

### Stage 4 as built

*Current, 2026-12-22.* No result changed. `model/returnpath.py` is now the
package `model/returnpath/`. Each module uses only the ones above it in this
table:

| Module | Content |
| --- | --- |
| `sections.py` | `Section`: one line or switching device. The Carson formulas |
| `solver.py` | `ZoneEarth`, `ZoneModel` and the nodal equations of one zone. Knows no network |
| `zones.py` | `Zone`, `ZoneSet`: the zones of a network, their groups and what the solver needs for each |
| `model.py` | `ReturnPathModel`: the five questions. Voltages of an earth fault from its results |

- `ReturnPathModel(network, f_hz, rho_ohm_m, default_system)` answers
  `corrections()`, `electrode_resistances()`, `it_second_fault()`,
  `worked_out_systems()` and `grids_inside_substations()`. It builds the earth
  model once.
- `ZoneSet` is not in the sketch of P3. It holds the zones and groups for one
  set of nodes. `corrections()` uses the nodes with a voltage and the other
  questions use all nodes. The model keeps one `ZoneSet` for each different set,
  so each is built once and the two never share one. In `sample` they differ by
  one node, which only a reference symbol is connected to.
- `ZoneModel` is one zone for one case ('max' or 'min'). It joins the layers and
  finds the return parts when it is made. `solve()`, `no_return_nodes()` and
  `return_impedances()` read them. The rule for which return nodes are joined was
  written three times and is now written once.
- The nodes that the solver ties to earth, only so that the equations can be
  solved, are added for `solve()` alone. They must not count as an earth for the
  other two questions.
- Questions about the same nodes and the same case share the zone models. Only
  the IT second fault makes zone models of its own, because it takes the sources
  as solidly earthed.

**How it is shared.** The line to earth run makes the model
(`PandaPowerModel.return_path`). `EarthingModel` takes it over if it was made
for the same network with the same frequency, resistivity and default system.
Otherwise it makes its own, for example in the services that need earthing
systems without an analysis. The IT faults, the HV fault checks, the earthing
rules and the overlay read `earthing.return_path`, and
`AnalysisContext.return_path` is the same object.

A consequence: the elements are read once, at the line to earth run. Before,
some rules read them again during the rules check. This makes no difference in
the application, which analyses a copy of the project that nobody edits.

The functions `lg_corrections`, `electrode_resistances`, `it_second_fault`,
`worked_out_systems`, `grids_inside_substations`, `solve_zone`,
`no_return_nodes` and `return_impedances` are removed. Only tests and the
baseline capture still called them, and these now use the classes.

Not changed: the Carson formulas, `ZoneEarth`, `EarthModel`, the nodal
equations and their order, and the time limits of HV earth faults. The section
classes wait for a new kind of section.

### Stage 5 as built

*Current, 2026-12-23.* No result changed. Every rule is a `Rule` object
(`model/ruleinfo.py`) in one of two tables: `rulescheck.ELECTRICAL_RULES`
(groups L, T, P, V) and `earthingrules.RULES` (group E). `rulescheck.RULES`
maps each caption to its rule. The separate tables of IDs and clauses
(`RULE_INFO`) and of warning rules (`WARNING_RULES`) are gone.

```python
Rule('P-01', DISC_LINE, 'IEC 60364-4-41 411.3.2, Table 41.1', LINE_ELEMENT_CODES,
     when='not g.second_fault',
     inputs={'device': Each(CLEARING_DEVICE, {'trip_a': 'd.trip_a', 'fault_a': 'd.fault_a'})},
     check='device.trip_a < device.fault_a')
```

| Field | Content |
| --- | --- |
| `id`, `caption`, `clause` | The ID (its letter is the group), the check in words, the clause of the standard. The caption is only text |
| `codes`, `when` | The element codes, and a condition on the element |
| `inputs` | `{name: Each(kind, values, codes)}`. Kind: `SELF`, `UPSTREAM`, `DOWNSTREAM` (nearest element with one of `codes`), `CLEARING_DEVICE`, `UPSTREAM_NODE`, `DOWNSTREAM_NODE`. Values: one expression, read under the name of the input, or `{name: expression}`, read as `<input>.<name>` |
| `check` | Expression over the inputs that holds when the element passes; it must hold for every combination of their elements |
| `level` | `FAIL` or `WARNING` |
| `if_none_found` | An input that finds no element fails the rule, or (V-04) passes it. *Not checked* where a device above is not known without a supply (2026-12-30, C150, C152) |
| `fault_currents` | The check needs a fault current: *Not checked* where no grid or generator supplies the element (2026-12-30, backlog C150), also where only solar inverters do, with a reason of its own (C151) |

How a rule is run did not change. As with the tuples, an input whose values
cannot all be read is None as a whole, so a check that uses any part of it
fails; a single value that cannot be read is None. An input that finds no
element decides the rule at once, and the inputs after it are not read. The
expressions are checked by the allow-list of `core/expressions.py`
(ADR 0011), and *missing data means Failed* was kept in this stage. D3 changed that the same
day: such an input is now missing, and a check that reads it is *Not checked*
([D3 as built](#d3-as-built)).

**Voltage ratios.** No rule works out a voltage ratio any more, and `refer` is
no longer a function of the rule expressions. The clearing device input reads
the factor from `d` (`disconnection.DeviceView`):

| Value | Factor | Rules |
| --- | --- | --- |
| `d.to_line` | device voltage to the voltage of the nodes on the source side of the line or motor | L-04, V-02, V-03 |
| `d.from_origin`, `d.from_far_end` | voltage of the source side (or load side) nodes of the line to the device voltage | L-05, L-06 |
| `d.to_lv` | device voltage to the rated LV voltage of the transformer, at which its damage curve is given | T-02, T-03 |
| `d.to_second_fault` | device voltage to the voltage of the IT second fault | E-17 |

Each factor is `refer(1, from_kv, to_kv)`, so with the same order of
multiplication every value is the same to the last bit. A missing result or a
zero voltage raises `ExpressionError`, which is missing data, as before. If the
nodes on one side of a line have different voltages, the factor is also
missing data. Before, each node was checked with its own voltage. A line joins
nodes of one voltage, so this cannot happen in a valid network; it did not
happen in any run of the 21 projects. The voltage of the IT second fault now has
one source, `ItFaults.second_vn_kv`, read by both `g.second_fault_vn_kv` and
`d.to_second_fault`.

**Steps.** One commit for the class and an adapter (`from_tuple`) that turned
the tuples into `Rule` objects, one per group (P, L, T, V, E), one for the
voltage ratios, and one to remove the adapter. After each, the rules check of
the 21 projects was compared with that of `master` (Passed, Failed and
Warnings, message text and elements) at 50 and 60 Hz, balanced and three
phase with the stored switch states and three phase with 8 random ones: 420
runs, no difference. A script also mapped every converted rule back to `arg1[0]` ... and
compared it with the tuple text of `master`. The only differences were those
intended: L-02 reads its limit 100 directly, and E-14, E-15 and E-22 read the
voltage and its limit by name.

### Program errors in rules

*Current, 2026-12-23.* Missing data reaches the rule engine as an
`ExpressionError`. Until D3 it failed the rule; since D3 it gives *Not
checked* ([D3 as built](#d3-as-built)). Any other
exception is a fault in the program. It is logged with its traceback, and the
element is listed under *Failed* as "Not checked because of a program
error: ...". Before, it was read as missing data: a failed rule, or, in the
condition that selects the elements, a rule missing from the results.
`tests/engine/test_rule_errors.py` also checks that every `g`, `p` and `d`
name used in a rule exists.

### P1. One lookup object: `NetworkTopology`

A read-only object, built with the graph and owned by `NetworkModel`. It
answers each question once and remembers the answer.

```python
topology.sides(ekey)             # Sides(source, load): gnodes
topology.busbar_at(gnode)        # ekey or None
topology.devices_above(ekey, role)
topology.fed_loads(ekey)
topology.zone_of(gnode)
```

`role` names what F2 leaves unsaid: `NEAREST` (as the rules now),
`LINE_CURVE` (as selectivity now), `RCD`. Each caller keeps its present
role, so nothing moves, but the difference becomes visible.

**Connectivity is shared, not duplicated.** `NetworkModel` stays the only
owner of the elements, node mapping and graphs. The proposed objects hold a
reference to the topology and keep only node numbers, element keys and
their own results.

| Data | Owner | Other objects |
| --- | --- | --- |
| Elements, element to node mapping, both graphs | `NetworkModel` | Read by reference |
| Answers: sides, devices above, busbars, zones | `NetworkTopology`, remembered | Read by reference |
| Zones cut at transformers, or also at devices with a curve | `NetworkTopology`, one stored result per kind of cut | Read by reference; today each caller copies the graph and cuts it |
| Return conductor layers of a zone | `ZoneModel` | Its own data: protective conductors run through open switches, so these are other connections than the phase graph. Built from the shared mapping |
| Earth networks and links | `EarthModel` | Read by reference |
| pandapower tables | `PandaPowerModel` | A separate copy in the solver's format, as today |

Remembered answers are derived data. They are dropped with the topology
when the graph is built again, and are never saved or edited.

- **Gain:** one definition per question; removes `_sides`,
  `_upstream_devices`, `get_check_nodes` and five `busbar_at` copies.
- **Risk:** an answer outliving a change. `element_in_service` reads the
  fields live while the graph is fixed when built. The object must live
  exactly as long as its graph and return tuples or read-only mappings.
- **Steps:**
  1. Add tests that fix today's answers for parallel devices, a closed
     bypass, two sources and a mesh (the test gap above).
  2. Add the class; let the old `NetworkModel` methods call it.
  3. Move callers one module at a time: selectivity, earthing, rules.
  4. Remove the old methods with no callers left.

### P2. Fault current with its voltage, and one device duty module

```python
@dataclass(frozen=True)
class FaultCurrent:
    i_abc_ka: tuple               # phase currents at the fault voltage
    vn_kv: float
    kind: str                     # '3ph', 'LL' or 'LG'
    def through(self, transformer): ...  # FaultCurrent on its HV side
    largest, residual             # kA

clearing_time(devices, fault)      # Duty(time, device, reason)
operating_current(device, t, fault)
```

`NodeFaults` gives typed read access to one node (`ik3_max`, `ik1_min`,
`kappa`, ...) in place of result code strings. It reads the existing
result dictionaries, so the stored and shown results stay as they are.

- **Gain:** the voltage ratio is written once, so an error like C69 cannot
  sit in one copy only. `fault_duration` and `disconnection_time` keep
  their own choice of current and share the rest. The Dyn share of an L-G
  fault (C21) gets one place to be added later.
- **Risk:** the two loops use different fallback times (1e6 s, or no
  value) and texts; both must be kept. Multiplying in another order can
  change the last digit.
- **Steps:** add the module with tests at equal and unequal voltages; move
  the two clearing time loops; then `_operating_current` and
  `_selectivity`; then the 10 rule expressions with a voltage ratio read
  a named value (`p.<name>`) in place of it.

### P3. Return path model as objects

This is where OOP helps most. The physics is already generic: one nodal
solve per zone. What is not object-like is how the data reaches it.

```mermaid
flowchart LR
    M["ReturnPathModel<br/>network, f, rho, default system"] --> Z["ZoneModel<br/>one zone, one case"]
    Z --> S["Section classes"]
    Z --> E["ZoneEarth"]
    Z --> N["NodalEquations"]
```

*Stage 4 has built items 1 and 2 ([as built](#stage-4-as-built)). Item 3 waits.*

1. **`ReturnPathModel`** holds the four inputs and builds the earth model,
   zones and groups once. The five entry functions become its methods:
   `corrections()`, `electrode_resistances()`, `it_second_fault()`,
   `worked_out_systems()`, `grids_inside_substations()`. The 8 and 9
   argument helpers lose the arguments the object already holds.
2. **`ZoneModel`** is one zone for one case ('max', 'min'). It joins the
   layers once and answers `solve()`, `return_impedances()` and
   `no_return_nodes()` from them. The join rule is then written once.
3. **Section classes** replace the kind tests:

   | Class | `join(layers)` | `stamp(equations)` | Metallic return |
   | --- | --- | --- | --- |
   | `CoupledSection` | nothing | 2×2 matrix | yes |
   | `LoopSection` (PHASE) | return ends | loop Z | yes |
   | `EarthReturnSection` | nothing | loop Z | no |
   | `ClosedSwitch` | both layers | nothing | yes |
   | `OpenSwitch` | return ends | nothing | yes |

   A new kind, for example a separate neutral layer (C25 option B) or a
   tower-earthed wire (C33), would be one class instead of edits in up to 12
   functions.

The Carson formulas, `ZoneEarth`, `EarthModel` and the solver stay as they
are in this stage. They are already small and well bounded. Lines keep describing their
own section (`return_path_section`), which is OOP used well today.

- **Gain:** shorter signatures, one join rule, one build per run, and
  zones testable without a project. The time saved is only a few ms.
- **Risk:** medium, as this is safety-relevant code. The order of the
  equations is fixed on purpose and must be kept, or the last digits move.
  `corrections()` builds zones from nodes with a voltage, the other
  questions from all nodes; `sample` has two different sets, so they must
  not share one.
- **Steps:**
  1. Split the file into a package: `sections.py`, `solver.py`, `zones.py`,
     `model.py`, with the old names imported in `__init__.py`.
  2. Add `ReturnPathModel`; the old functions create one and call it.
  3. Add `ZoneModel`, then the section classes, in separate commits.
  4. Share one instance between the short circuit, `EarthingModel` and the
     rules (with P6), then remove the wrappers.

### P4. Migrations in one place

`persistence/migrations/` with one registry and one walk over the elements.

```python
Step(id='line-data', adr='0056', scope=ELEMENT,
     applies=lambda version: True, run=migrate_line)
```

Scopes: `ELEMENT` (one stored element), `DOCUMENT` (needs the network
list), `LOADED` (needs the network nodes, today `finish_v0_to_v1`).
`set_model` makes two calls: `migrate_stored(document, pages)` before
loading and `finish_loaded(project, version)` after it.

`earthnetworks.v1_networks` stays where it is: new elements used it too, so
it is not only migration code.

- **Gain:** order and versions readable in one table; five copies of the
  loop become one; a new step is one function and one row.
- **Risk:** low. Order matters and must be fixed by a test. No old step may
  be dropped: every released file must keep loading.
- **Steps:** add the walk and registry around the present functions; move
  the calls out of `set_model`; compare the loaded model of every sample,
  test and older-version file before and after.

### P5. Rules with named inputs

```python
Rule(id='P-01', group='P', level=FAIL, caption=DISC_LINE, clause=...,
     codes=LINE_ELEMENT_CODES, when='not g.second_fault',
     for_each={'device': devices_above(NEAREST)},
     check='device.trip_current(limit) < fault.at(device).largest')
```

The expression engine stays ([ADR 0011](0011-safe-expressions.md)): rules
remain data, checked by the same allow-list. A rule with two devices is
still checked for each. ID, clause and level move into the rule, so the
caption is only text.

- **Gain:** a rule can be read against its clause; voltage ratios leave the
  expressions; one table instead of three.
- **Risk:** medium: 50 rule entries are rewritten. *Missing data means Failed*
  must be kept until D3 is decided.
- **Steps:** add `Rule` and an adapter for the present tuples; convert one
  group per commit (P and L first); after each, compare the pass and fail
  sets of both forms on every project; remove the adapter.
  *Done 2026-12-23*, see [Stage 5 as built](#stage-5-as-built).

### P6. Analysis context and module borders

An `AnalysisContext` holds the topology, node faults, return path model,
earthing and protection data of one run. It is passed to the checks in
place of the attributes on `NetworkModel` (F4).

| Module | Content |
| --- | --- |
| `model/topology.py` | P1 |
| `model/protectionduty.py` | P2, with `device_model`, `device_scale`, `is_rcd` |
| `model/returnpath/` | P3 |
| `model/hvfaultchecks.py` | P9 |
| `model/earthing.py`, `model/itfaults.py`, `model/earthingresults.py` | P8 |
| `model/selectivity.py`, `model/faultzones.py`, `model/letthrough.py` | P10 |
| `model/earthingrules.py`, `rulescheck.py` | Rule tables and engine only |

- **Gain:** ends the import cycle; the order of the steps is visible in the
  constructor; `board_checks` runs once instead of three times.
- **Risk:** low; mostly moved code. The rules check can run alone after an
  analysis, so the session must keep the context with its results.
- **Steps:** move the HV fault checks out first (this alone ends the
  cycle); add the context; remove the attributes last.

### P7. Path search for meshed networks

Replace `all_simple_paths` by the biconnected parts of the graph where only
the *nodes* on the routes are needed (`get_upstream_nodes`,
`get_nodes_between_gnodes`).

- **Gain:** these two questions stay fast in a meshed network.
- **Risk:** the *nearest device* search depends on single routes and has no
  simple exact replacement. It keeps the present search, so a large mesh
  stays slow there until that is solved separately.
- **Steps:** after P1, replace the two methods; test against the old search
  on random graphs.

### P8. Earthing model split by job

| Part | Takes over |
| --- | --- |
| `EarthingSystems` | `resolve`, overrides, zones, `system_label`; fixed once built |
| `DisconnectionLimits` | `circuit_class`, `disconnection_limit` |
| `ItFaults` | First and second fault, with their inputs |
| `EarthPotentials` | EPR, voltages passed on, HV share; built from a short circuit run |
| `clearing_time` of P2 | The device loop of `fault_duration`; the grid clearing time stays in earthing |
| `earthingresults.py` | All result fields, captions and tooltips |

Each part gets its inputs in the constructor, so it cannot be read before
it is ready. The calculations return plain values; only the last part knows
result codes.

- **Gain:** each calculation can be tested without a full analysis; the
  three filling stages become visible; wording changes touch one file.
- **Risk:** low to medium. Some results go to elements and node results in
  a fixed order, which must stay.
- **Steps:** move the result writing out; then IT faults; then earth
  potentials; `EarthingModel` stays as a thin front until the callers have
  moved (rules, reports, overlay).

### P9. HV fault voltages: `HvFaultStudy`

```python
class Check:                       # value, limit, t_f, basis (as now)
    margin                         # limit - value
def worst(checks): ...             # smallest margin, first one on a tie

study = HvFaultStudy(earthing, node_voltage)
study.fault_times                  # {fault node: (tF, basis)}
study.hv_earths                    # UE against UE permissible
study.boards                       # Uf, U1 and U2 at the LV nodes
study.table_stress                 # Table 44.A1 values
```

A small `FedWinding` object (node, HV node, suffix, system) answers what is
now asked again in each function: `u_system`, `u0_limit`, `neutral_on_re`,
`substation_nodes`. Each value is worked out once, on first use. The rules
E-14, E-15 and E-22 and the results read the same object.

- **Gain:** the value shown and the value checked cannot differ; one margin
  rule instead of eight copies. These rules were revised by three recent
  ADRs (0058, 0062, 0064), so they are likely to change again.
- **Risk:** low to medium. On equal margins the first entry wins today, and
  this must stay; one comparison (busbar against node, C70) also has a
  small tolerance. The fault time at an HV node without a busbar is taken
  from one transformer in `_hv_fault_times` and from each transformer in
  `_table_stress`; these may differ where several transformers share the
  node, so they must not be merged without a decision.
- **Steps:** move the functions to `hvfaultchecks.py` unchanged (first part
  of P6); add `margin` and `worst`; add the object and let the old functions
  read it; remove `tn_board_checks` after moving its tests to
  `board_checks`.

### P10. Selectivity and let-through

```python
class SelectivityMethod:
    name
    def applies(self, down, up, ratio, i_curve): ...
    def holds(self, current): ...

METHODS = (EnergyMethod, PeakMethod)   # the first that applies is used
```

`selectivity_limit` keeps its steps. The Icw limit stays a cap after the
method, as it is not an alternative to it. `ProtectionData` is split into
`FaultZones` (Ik max, Ik min, zones), `LetThrough` (lines) and
`Selectivity` (pairs), with the results written in one place. Network
searches come from P1 and clearing times from P2.

- **Gain:** a new method, for example a maker's selectivity table, is one
  class and one row. The zones serve the disconnection rules without
  carrying selectivity code.
- **Risk:** low. The device comparison is already tested by itself. The
  let-through uses the nearest device and selectivity the nearest with a
  curve; both must be kept (F2).
- **Steps:** after P1 and P2: split `ProtectionData`; then the method
  classes; then the result writing. Pass the grid frequency to the graph
  and the curve dialog as a separate fix with its own test.

`shortcircuitdata.py` has three I²t sources tested by name in a few
methods. Classes for them would add more code than they remove, so it
stays as it is.

## Special cases against generic methods

| Special case | Proposal |
| --- | --- |
| Balanced and three phase diversity written twice | **Make generic**: one function gives the reduction per phase; balanced uses the sum. Remove the commented-out method. No result change |
| Three-node elements, winding suffixes `_mv`/`_lv` tested in several modules | **Make generic**: a `Winding` (node, element, suffix) from `source_windings()` with `.field(code)`. No result change |
| `LV_LIMIT_KV` and transformer codes defined twice | **Make generic**: one constant each |
| Zone with no electrodes returns before the solve | **Remove** (D5), if the solve gives the same values within rounding; else keep and say why |
| No return path, isolated neutral, zone without a source | **Unavoidable**: there is no closed loop to solve. The cable capacitance that carries the small real current is not in the model |
| IT first fault | **Unavoidable** for now: its current flows through capacitance to earth, which the return path model does not hold. RA already comes from the model |
| IT second fault with solidly earthed sources | **Keep**: it already uses the generic solver with other inputs |
| Estimate 3·RA where the solve fails | **Remove** (D5): show no value and the reason. It occurs in no baseline project |
| Fault at the grid bus (ADR 0060) | **Remove** (D5a, C63) |
| Fault onto a return conductor open at the far end (ADR 0046) | **Remove** (D5b) |
| U1 floor from Table 44.A1 | **Unavoidable**: it follows the standard's table |

The long power flow functions (F7) can be split the same way, but they are
stable and not part of the lookups. Do that when they next need a change.

## Decisions for the owner

Each of these moves results or verdicts. Agreed means the change is wanted;
the values it moves are still shown for approval before the baseline
changes. None is part of P1 to P10; each is a change of its own.

| | Question | Recommendation |
| --- | --- | --- |
| D1 | Should a contactor without a curve be passed over when the rules look for the clearing device? | **Agreed 2026-12-21.** It does not clear faults. *Implemented and baseline updated 2026-12-22, owner approved.* Only a contactor without a curve is passed over (`devices_above(ekey, CLEARING)`); a breaker or fuse without a curve still fails, as its curve is missing data. Moves P-02 and V-03 of `cov_advanced` M9 to Passed; no other verdict moves |
| D2 | Apply the HV share of an LV earth fault where the clearing device is on the HV side? | **Agreed 2026-12-21**, with C21. See [D2](#d2-hv-share-of-an-lv-earth-fault). *Implemented 2026-12-22 ([as built](#d2-as-built)), baseline updated, owner approved.* Circuits moved: `sample` W5 and `cov_multisheet` X1 |
| D3 | Show *Not checked* with a reason when data is missing, instead of *Failed*? | **Agreed 2026-12-21**, after P5. *Implemented 2026-12-23* ([as built](#d3-as-built)), baseline updated, owner approved 2026-12-23 |
| D4 | Run migrations on elements pasted from an older GElectrical version (C46, C66)? | **Decided 2026-12-21: no**, not important; left as it is |
| D5a | Fault at the grid bus by the return path model (C63)? | **Agreed 2026-12-21**, after stage 4. See [D5](#d5-one-return-path-model-for-every-earth-fault) |
| D5b | Fault onto a return conductor open at one end by the return path model? | **Agreed 2026-12-21**, after stage 4 |

### D2. HV share of an LV earth fault

The share is the one already shown on the transformer as *L-G fault
current share on HV side* (`lg_hv_factor`: 1/√3 for Dyn and Yzn, 2/3 for
Yyn, 1 for YNyn). No second value is made. The coordination chart, the
transformer protection rule and selectivity use the same share today, by
three routes; `FaultCurrent.through(transformer)` becomes the only one.

The result field itself cannot be the source, for these reasons:

1. **It is missing in some networks.** It is set only where one two-winding
   transformer feeds the zone. The share must come from the transformers
   on the way from the fault to the device.
2. **Two stages do not multiply** (C21). Two Dyn stages give 2/3, not
   1/√3 × 1/√3 = 1/3. The phase currents must be carried through each
   vector group.
3. **It holds for L-G faults only.** Ik min is the lower of the L-L and L-G
   fault. Each must be referred to the device first and compared then.
4. **The device curve matters.** The clearing time uses the earth fault
   curve of a device if it has one. Behind a Dyn, Yzn or Yyn transformer
   the HV side carries no residual current, so an HV earth fault curve does
   not see the fault: the line curve must be used.

**Class structure.** Each object does only the part it knows:

| Object | Its part |
| --- | --- |
| `NetworkTopology` | `transformers_between(node, device)`: which transformers lie on the way |
| `FaultCurrent` | The three phase currents and their voltage. `through(transformer)` returns a new `FaultCurrent` on the HV side; `largest` and `residual` read it |
| Transformer element | `hv_phase_currents(i_abc)`: carries phase currents through its own vector group |
| Protection device element | `clearing_time(fault)`: its earth fault curve with `residual` where there is one, else its line curve with `largest` |
| `protectionduty` | Joins them, and takes the slowest of the devices that must trip |

```python
fault = node_faults(gnode).lg_min
for transformer in topology.transformers_between(gnode, device_key):
    fault = fault.through(transformer)
duty = device.clearing_time(fault)
```

The vector group is one 3×3 matrix per type, in place of the table
`EARTH_FAULT_HV_FACTOR`. Largest HV phase current as a share of the
referred LV fault current, worked out from the matrices:

| Vector group | L-G | L-L | Three phase | Residual on HV for L-G |
| --- | --- | --- | --- | --- |
| Dyn, Yzn | 1/√3 | 2/√3 | 1 | none |
| Yyn | 2/3 | 1 | 1 | none |
| YNyn | 1 | 1 | 1 | full |
| Dyn and Dyn in series | 2/3 | 1 | 1 | none |

The L-G column equals the present table, and the last row gives the 2/3
of C21 without a special case. The L-L share of 2/√3 through one Dyn is
not used today (it is taken as 1), so L-L values move too.

`through` and the phase currents are added with D2, which also switches
the rules to them. As today, the whole fault current is taken to
flow through each device above; the split between parallel transformers is
not modelled. Three-winding transformers have no share today and keep 1
until they get a matrix of their own.

#### D2 as built

*Current, 2026-12-22.* The names follow the code of stage 1:

- `FaultCurrent` holds the fault current, its voltage and the share in each
  phase (`phases`). `through(transformer)` carries it through the vector
  group; `share`, `has_residual` and `curve_of(device)` read it.
- `constants.VECTOR_GROUP_CURRENTS` holds the matrices and
  `Transformer.hv_phase_currents` applies them. `earth_fault_factor`, shown
  as *L-G fault current share on HV side*, now comes from them.
- `NetworkTopology.transformers_between(gnode, device)` gives every way to
  the device; `carried_to` takes the one with the smallest current.
- The rules read `d`, what one device sees of the element's faults
  (`d.trip_a`, `d.fault_a`, `d.lg_share`, `d.lg_model`).
- Used by rules L-04, L-05, L-06, P-01, P-02, E-17 and E-18, the motor and
  transformer protection rules, selectivity, the disconnection time and the
  HV fault duration.
- An IT second fault flows between two phases, or by one phase and the
  neutral where that is distributed, and is carried as such.

Left open, in the backlog: the coordination chart marker through two
stages (C21), selectivity for an L-L fault through Dyn (C71), and the earth fault curve
used for an L-L Ik min in the same circuit (C73). The rated current in L-04
across a transformer (C72) was fixed on the same day.

### D3 as built

*Current, 2026-12-23.* A rule that cannot be checked for want of data is
listed under a fourth group, *Not checked*, with a line that says what is
missing and where:

```text
P-01 Automatic disconnection time of line < X s
Standard: IEC 60364-4-41 411.3.2, Table 41.1
Missing data: short circuit results at the load end of W13
Elements: W13
```

**Where missing data used to fail a rule**, and what it gives now:

| Before D3 | Now |
| --- | --- |
| A value of an input cannot be read (`ExpressionError`) or is None: a result not there, an empty field | *Not checked*. The reason names the field or result by its caption, and whose it is ("Isc", "Poles of Q1", "analysis results at the source end") |
| `trip_check` gave `(None, None)`: no short circuit results, no fault at the device, no time limit | *Not checked* ("short circuit results", "short circuit results at the load end of W2", "Ik min of Q2", "disconnection time limit") |
| Ik min not known because an earth fault could not be solved (ADR 0066 §3) | *Not checked* ("earth fault current, which could not be worked out here") |
| A voltage for a ratio missing or 0 | *Not checked* ("analysis results of Q1": the analysis writes Vn) |
| A breaker or fuse without a trip curve, or with a curve without points | *Failed*, as before (owner, 2026-12-23; D1). Since 2027-01-01 the next device above with a curve is used, and the rule fails only without one ([ADR 0107](0107-devices-without-a-usable-trip-curve.md)) |
| A rule input that finds no element (no device above, no node) | *Failed*, as before (owner, 2026-12-23); V-04 still passes (`if_none_found='pass'`). Since 2026-12-30 *Not checked* where the device above is not known because no grid or generator supplies the element (backlog C150), also for V-04 (C152) |
| A line whose nodes are all on its source side, so it has no load end | *Failed*, as before. Since 2026-12-30 such a line is checked from each end ([ADR 0098](0098-supply-configurations.md#as-built)), and `NoLoadEnd` is taken out |
| A field the element type does not have (a plain switch has no *Poles*) | As before: the value is None and the check runs on it. The user cannot enter it, so it is not missing data. Keeps E-27 at `cov_earth_topology` S1 a warning |
| A check that passed only because a value was missing (V-04 with no poles given) | *Not checked* (owner, 2026-12-23) |
| A program error | Unchanged: *Failed*, "Not checked because of a program error: ...", logged |

**How a rule is decided.** The condition (`when`) still treats missing data
as "the rule does not apply". A missing input is left out of the check's
names (`UndefinedName`, a subclass of `ExpressionError` that carries the
name). A check that reads it gives *Not checked*; a check that does not read
it is decided as usual. If one combination of inputs fails and another is
not checked, the rule fails. `disconnection.DeviceView` and
`Disconnection.trip_values` raise `ruleinfo.MissingData(reason)` for
missing data and `ruleinfo.FailsRule` (`NoCurve`, `NoLoadEnd`) where the
rule fails.

**Display.** `rules_check` returns `(passed, failed, not_checked)`, with
`not_checked` as `{caption: {element: reason}}`. `get_message_data_struct`
lists the groups in the order Failed, Warnings, Not checked, Passed; one
message per rule and reason. The backend gives the group the `info`
severity (`dto.RULE_SEVERITIES`), already part of the protocol, so the
schemas, method docs and MCP tools did not change; the messages panel shows
it in the neutral tone. The report has no rules check section, so it did not
change either.

**Moved verdicts.** Over 420 runs of the 21 projects (50 and 60 Hz, stored
and random switch states), 395 element verdicts moved, all from *Failed* to
*Not checked*; no other verdict moved
([list](../migration/d3-moved-verdicts.md)). Most are runs where an analysis
gave no results for part of the network (three phase power flow that stops,
islanded parts, open switches). In the regression baseline, two moved:
`cov_advanced` P-02 X10 (balanced: no short circuit result at X10) and
`cov_multisheet` P-01 W13 (no short circuit result at its load end). The
owner approved the baseline update on 2026-12-23.

### D5. One return path model for every earth fault

Each earth fault is described by its *place*: the phase side and the
return side where it occurs. The same zone solve then serves all of them.

| Fault | Return side of the fault |
| --- | --- |
| At a node (as now) | Return layer of the node |
| At a grid bus | Frame of the utility substation, a point on the grid's neutral earth. It is joined to the outgoing protective conductors where the system is TN, and not where it is TT or IT |
| Onto a conductor open at one end | The open end, a point of its own at the end of the conductor |

[ADR 0046](0046-tn-to-tt-boards-and-one-end-return-conductors.md) rejected
the third row because it touched every part of the solver. With `ZoneModel`
the open end is one more point in the list, so that reason falls away.

Values expected to move: UE down and Ik1 up at grid buses with bonded
screens or protective conductors; the fault onto a one-end conductor up
where the far end has a second feed. A single radial feed must give the same
values as the closed form of today, which is the test for this change. It
gets its own ADR with before and after values, as it replaces decisions of
ADR 0046 and ADR 0060.

## Alternatives considered

- **Links between element objects** (`element.upstream`). Rejected: elements
  are the stored and undoable drawing; links would go stale on each edit and
  would have to stay out of files and undo.
- **pandapower tables or its topology module as the lookup.** Rejected:
  they do not hold open devices' protective conductors, contactors or earth
  networks.
- **A graph database or query language.** Rejected: networks are small and
  the questions are few.
- **Rules as Python functions or one class per rule.** Rejected: a rule as
  data can be listed, validated and switched by group. Python functions
  stay behind the named values.
- **Element subclasses for every role** in place of the code lists.
  Rejected: the lists are clear and stable; the gain is small.
- **Only add a cache to the present methods.** It saves the time but leaves
  F1 to F4, which are the real cost.
- **One large rewrite.** Rejected: a moved result could not be traced.

## Review after the stages

*Current, 2026-12-23.* The code was read against the findings F1 to F8 and
`AGENTS.md`.

| Finding | State |
| --- | --- |
| F1 same question in several places | Done: `NetworkTopology`, `refer`, `clearing_time`. The earth networks were still built a second time, by rule E-19 and the HV fault checks, and without the project's default system (C75); they now read the one of the return path model |
| F2 two meanings of "the device above" | Done: named roles in `devices_above` |
| F3 rule arguments by position, hidden errors | Done: `Rule`, *Not checked*, program errors reported |
| F4 results through changeable attributes, import circle | Done: `AnalysisContext`; no import circle between the modules of `model/` |
| F5 return path rebuilt for each question | Done: one `ReturnPathModel` for a run |
| F6 migration chain | Waits for the next file format change |
| F7 large functions | Open: `run_powerflow_timeseries` 745 lines, `run_powerflow` 397, `build_power_model` 242. `rules_check` (193 lines) holds the steps of the rule engine as inner functions |
| F8 modules with several jobs | Done: the modules made from `earthing.py` and `selectivity.py` have 511 lines at most. The rule table `earthingrules.py` has 661 |

C74 and C75 had one cause: a default value of an argument (`frequency_hz=50`,
`default_system='TN-S'`) hid that a caller did not pass the project setting. These
arguments no longer have a default in the functions that read device data
(`device_sc_data`, `LetThrough`, `Selectivity`, the coordination graphs) or build
the earth networks (`build_earth_model`, `analysis_earth_model`).
`NetworkModel.earth_model` is removed.

## Consequences

- About eight new or split modules in the stages, and fewer places to edit per rule or element.
- During the change old and new forms exist side by side; each proposal
  ends by removing the old form.
- The backend protocol, MCP tools, file format and frontend do not change.
- `docs/architecture/backend.md` is updated with each step.

## Verification

For every step of every stage:

1. `pixi run -e test test` passes with `tests/baseline/` untouched.
2. A baseline capture before and after is byte-identical, as in the earlier
   refactors (S01 to S05). A last-digit difference is explained, not accepted
   by default.
3. The tests for the gaps named above are added first, on the old code.

Not verified in this draft: time series and three phase runs of the
prototypes, the three projects that stop in the calculation, and the effect
of D1 and D2 beyond the circuits named. P8 to P10 come from reading the
code; they were not prototyped.

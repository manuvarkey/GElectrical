# 3. Protection, selectivity and rules check

*Current (2027-01-02, commit `3ffb97e` of `master`).* Part of the [code study](README.md).

**Slice:** trip curves, which device clears which fault, disconnection, line protection, selectivity and the rules.
**Entry point:** `run_rules_check` in [`pipeline.py:200`](../../gelectrical/analysis/pipeline.py#L200). The second user of the same code is the coordination study, `study` in [`coordinationstudy.py:90`](../../gelectrical/model/coordinationstudy.py#L90).
**Object we follow:** the trip curve of a breaker, from the library item to the verdict of a rule.

## 1. Class structure

### 1a. Device and trip curve

```mermaid
classDiagram
    direction TB
    class ElementModel {
        +fields
        +res_fields
    }
    class Switch {
        +curve_missing
        +release(code, title)
    }
    class ProtectionDevice {
        +line_protection_model
        +ground_protection_model
        +calculate_parameters()
    }
    class CircuitBreaker
    class Fuse
    class Contactor
    class ProtectionModel {
        +data_struct
        +evaluate_curves(fields)
        +get_time(current)
        +get_current(time)
        +has_curve
    }
    class Releases {
        +get_time()
        +clearing_time()
        +sure_trip_current()
    }
    class FaultCurrent {
        +i_ka
        +vn_kv
        +curve_of(device)
        +seen_by(device)
    }
    class Duty {
        +outcome
        +key
        +ref
        +t_s
        +fault
    }
    ElementModel <|-- Switch
    Switch <|-- ProtectionDevice
    Switch <|-- Contactor
    ProtectionDevice <|-- CircuitBreaker
    ProtectionDevice <|-- Fuse
    Switch *-- "0..2" ProtectionModel
    Releases o-- ProtectionModel
    FaultCurrent ..> Releases : picks
    Duty o-- FaultCurrent
```

### 1b. Answers about the network

```mermaid
classDiagram
    direction LR
    class AnalysisContext {
        +rule_results
    }
    class FaultZones {
        +ik_max(ekey)
        +ik_min(ekey)
        +zone_nodes(ekey)
    }
    class Disconnection {
        +time(ekey)
        +trip_values(ekey, device_key)
    }
    class LetThrough {
        +energy()
        +heating()
    }
    class LineProtection {
        +check()
        +ranges()
    }
    class ConductorHeating {
        +times()
    }
    class Selectivity {
        +result(ekey)
        +cases(ekey)
    }
    class EarthSelectivity {
        +result()
    }
    class PairCheck {
        +result()
        +intervals()
    }
    class SupplySides {
        +of(ekey)
    }
    AnalysisContext *-- FaultZones
    AnalysisContext *-- Disconnection
    AnalysisContext *-- LetThrough
    AnalysisContext *-- LineProtection
    AnalysisContext *-- ConductorHeating
    AnalysisContext *-- Selectivity
    AnalysisContext *-- EarthSelectivity
    AnalysisContext *-- SupplySides
    Selectivity ..> PairCheck
```

- Which device is asked is decided by a *role* in `devices_above`: nearest, clearing, overcurrent, second earth fault or RCD ([`topology.py:430`](../../gelectrical/model/topology.py#L430)).
- A device without a usable trip curve is passed over, and the next one above counts. If no device on the way has a curve, the nearest breaker or fuse is returned, and the checks fail for the missing curve ([ADR 0107](../decisions/0107-devices-without-a-usable-trip-curve.md)).
- `circuit_devices` gives the devices of one circuit. It passes over an RCCB, and stops upwards at a transformer ([ADR 0106](../decisions/0106-rated-current-of-a-circuit-with-an-rccb.md)).
- An element that is fed from both sides has two `SupplySide` entries. For each, the element is cut open and the faults are worked out again ([`supplysides.py:47`](../../gelectrical/model/supplysides.py#L47)).

### 1c. Rules

```mermaid
classDiagram
    direction LR
    class Rule {
        +id
        +codes
        +when
        +inputs
        +check
        +level
    }
    class Each {
        +over
        +values
    }
    class RuleResult {
        +rule
        +ekey
        +status
        +reason
    }
    class RuleChecker {
        +results(ekey, rules)
    }
    class RuleData {
        +view(ekey)
        +zone_conflict
    }
    class EarthingView
    class DeviceView {
        +curve()
        +earth_fault()
    }
    class OvercurrentView
    class LetThroughView {
        +pe_withstands()
    }
    class FailsRule {
        <<error>>
    }
    class MissingData {
        <<error>>
    }
    Rule *-- Each
    RuleChecker ..> Rule : checks
    RuleChecker ..> RuleResult : makes
    RuleChecker *-- RuleData
    RuleData ..> EarthingView
    RuleChecker ..> DeviceView
    RuleChecker ..> LetThroughView
    DeviceView <|-- OvercurrentView
    RuleChecker ..> FailsRule : failed
    RuleChecker ..> MissingData : not checked
```

A rule is data: text expressions with the names `e` (element), `n` (node), `d` (device above), `g` (earthing), `p` (let-through), `c` (circuit), `l` (load flow), `ss` and `sr` (settings). The electrical rules are in [`rulescheck.py:433`](../../gelectrical/model/rulescheck.py#L433), the earthing rules in [`earthingrules.py:263`](../../gelectrical/model/earthingrules.py#L263)'s module.

## 2. Execution flow

```mermaid
sequenceDiagram
    autonumber
    participant P as ProjectModel
    participant R as rulescheck
    participant C as RuleChecker
    participant V as DeviceView
    participant D as Disconnection
    participant M as ProtectionModel
    P->>R: electrical_rules_check(analysis)
    R->>R: enabled_rules(settings)<br/>#8203;
    loop each element and rule
        R->>C: results(ekey, rules)
        alt fed from both sides
            C->>C: _worst_side(), one context per side<br/>#8203;
        else one side
            C->>C: _outcome()<br/>#8203;
        end
        C->>V: evaluate d.trip_a, d.fault_a
        V->>D: trip_values(ekey, device)
        D->>M: current for the time limit
        M-->>D: Ia in A
        D-->>V: Ia, If in A
        V-->>C: two numbers
        C->>C: evaluate the check<br/>#8203;
        C-->>R: RuleResult
    end
    R-->>P: messages by group
```

Steps 6 to 12 happen inside `_outcome`. The example is rule P-01, *Automatic disconnection of line within the permitted time* ([`rulescheck.py:576`](../../gelectrical/model/rulescheck.py#L576)). The rule passes if Ia < If.

The results were worked out before: `update_results` calls `write_protection_results` in the analysis ([slice 1](1-model-and-analysis.md)). The rules read them from the element, or ask the same `AnalysisContext`.

This slice calls no outside solver, with one exception: for an element that is fed from both sides, `SupplySides` starts a new fault calculation with pandapower ([`project.py:63`](../../gelectrical/model/project.py#L63)).

## 3. Data flow: one trip curve

| Step | File and function | Input, units | What happens | Output, units |
| --- | --- | --- | --- | --- |
| 1 | `apply` [`library.py:75`](../../modern/backend/services/library.py#L75) | Row of the library: In in A, Isc in kA, curve data | Checks the values, sets the fields | `fields` of the breaker |
| 2 | `release` [`switch.py:124`](../../gelectrical/elementmodel/switch.py#L124) | Field `pcurve_l` or `pcurve_g`: parameters in multiples of In (`xIn`), times in s | Makes the curve again; a release that is off or has an error counts as not there | `ProtectionModel` or None |
| 3 | `evaluate_curves` [`protection.py:245`](../../gelectrical/core/protection.py#L245) | Expressions over `f` (fields) and `d` (parameters) | Safe expressions; an error in any part gives no curve at all; **multiples of In to A**, **kA to A** (`1000*f.Isc`); lower and upper curve | Points (A, s), also on a log scale |
| 4 | `node_faults` [`protectionduty.py:321`](../../gelectrical/model/protectionduty.py#L321) | Result fields of the nodes | Reads the currents of each fault type | `NodeFaults` in kA |
| 5 | `seen_by` [`protectionduty.py:215`](../../gelectrical/model/protectionduty.py#L215) | Fault in kA at the voltage of its node | **kA to A**, refers the current to the voltage of the device and takes the share that it sees through a transformer | A at the device |
| 6 | `clearing_time` [`protectionduty.py:458`](../../gelectrical/model/protectionduty.py#L458) | Devices and the faults they see | The longest time of the upper curves counts | `Duty`: s and the device that decides |
| 7 | `trip_values` [`disconnection.py:221`](../../gelectrical/model/disconnection.py#L221) | Time limit in s from `EarthingModel` | Current at which the device trips in the limit | Ia and If in A |
| 8 | `PairCheck.result` [`selectivity.py:403`](../../gelectrical/model/selectivity.py#L403) | Two devices, largest fault in A, tables of the maker | Compares curves, energy (A²s) and peak; finds the limit Is | `SelectivityResult`; Is in A |
| 9 | `write_element_results` [`protectionresults.py:98`](../../gelectrical/model/protectionresults.py#L98) | Results of 6 and 8 | **A to kA** for the display | `sel_is_ka`, `sel_result`, `disc_time`, `ik_max_ka` |
| 10 | `RuleChecker.results` [`rulescheck.py:764`](../../gelectrical/model/rulescheck.py#L764) | Rule expressions and the views | Evaluates *when*, the inputs and *check* | `RuleResult`: passed, failed, warning, not checked, program error |
| 11 | `get_message_data_struct` [`rulescheck.py:55`](../../gelectrical/model/rulescheck.py#L55) | `RuleResult` | Groups the results into messages with the elements | Messages for the panel and the report |

The coordination study takes steps 4 to 8 with the same classes, and the verdicts from `check_rules` ([`rulescheck.py:720`](../../gelectrical/model/rulescheck.py#L720)). After an edit of a curve, `with_curves` replaces only the changed devices in a copy of the context. The fault currents stay, as a curve does not change them ([`coordinationstudy.py:172`](../../gelectrical/model/coordinationstudy.py#L172)).

## 4. Audit

Each observation of the first study (2027-01-01, commit `cbe9646`) is marked: **corrected**, **left on purpose** or **still open**. New ones are marked **new**.

- **The system behind an open coupler: corrected,** see [slice 2, part 4](2-zone-solver-and-earthing.md#4-audit). The rules P-01, P-02 and the E rules read the corrected system.
- **Typing error in a table of defaults: corrected.** The table of the breaker with a motor trip class now hides *Ti (min)* too: [`protection.py:807`](../../gelectrical/core/protection.py#L807). The cause remains: the same tables are written out for each type of release in one function (F15, next point).
- **One long function makes all generic curves (F15): still open, by decision.** `get_protection_model` has 315 lines: [`protection.py:476`](../../gelectrical/core/protection.py#L476). It is a chain of four types with one table of parameters each. Each branch is easy to read, but a tolerance is written in several places; the typing error above came from that. To be done when a curve type is changed anyway.
- **A device is found again by its reference text: corrected.** `Duty` holds the key of the deciding device, and `time` uses it ([`protectionduty.py:452`](../../gelectrical/model/protectionduty.py#L452)).
- **Functions used only by tests: corrected but for one.** `selectivity_limit` and `status_intervals` are gone. `split_message` ([`ruleinfo.py:326`](../../gelectrical/model/ruleinfo.py#L326)) still has no caller in the product. No effect on results; it can move to the tests.
- **One circular pair: left on purpose.** `SupplySides` imports `AnalysisContext` inside a method, and the context holds `SupplySides` ([`supplysides.py:78`](../../gelectrical/model/supplysides.py#L78)). Each side is an analysis of its own, and the line says so.
- **The combined view is worked out twice (F9): left on purpose** ([ADR 0078](../decisions/0078-protection-coordination-in-the-report.md)). Axis, factors and shifted curves are in [`coordinationgraph.py:131`](../../gelectrical/reports/coordinationgraph.py#L131) for the report and in [`combined.ts:182`](../../modern/src/combined.ts#L182) for the app. Verdicts, currents and shares come from Python in both. Only a comment keeps the two alike, so a change of one can make screen and report differ.

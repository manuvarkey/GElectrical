# 0096. Voltage limits at loads, and the tap position that an on-load tap changer ends at

- Status: Accepted (owner, 2026-12-30). The update of the regression baseline is not approved yet
- Date: 2026-12-30
- Related: backlog C148, C149, C11; [ADR 0036](0036-transformer-system-voltage-and-voltage-drop.md), [ADR 0061](0061-rule-ids-and-groups.md),
  [ADR 0095](0095-transformer-taps-in-the-load-flow.md)

## Context

V-01 checks the voltage drop from the secondary of the transformer. With a wrong tap, or a low voltage of the grid, the voltage at a load can be 0.87 pu and V-01 passes.

## Decision: voltage limits (C149)

- Two project settings on the page *Rules Check*: `min_load_voltage` and `max_load_voltage`, 90 and 110 % of the nominal voltage. An older file has neither and gets these values.
- Rule **V-11**, *Voltage at the load is from X % to Y % of the nominal voltage*, for the same loads as V-01, level warning. V-01 does not change.

| Subject | Choice |
| --- | --- |
| Reference | Nominal voltage of the node, as `vm_pu` in the results |
| Time series | The lowest and the highest hour. The message names the hour |
| Unbalanced run, circuit with one or two phases | The one voltage of the circuit, as for the voltage drop |
| Unbalanced run, three phase circuit | The phases that the load uses: to neutral, or between two phases for a load in delta or on A-B, B-C or C-A |
| Behind a single-phase transformer | The voltage between the two poles |
| Load out of service | Checked, as V-01 does |
| No load flow result | *Not checked*, with the reason of V-01 |
| Decimals | The value is compared as it is shown, in % with two decimals. So a message never says that 90 is below 90 |

**V-01 and V-11 choose phases differently in one case.** On a three phase circuit V-01 takes the phase with the largest drop for every load there. V-11 takes only the phases of the load: a load on A has no low voltage because B is low.

**Standards.** IEC 60038 gives a range of ±10 % at the supply terminals, not at the loads. The rule therefore names no clause. National supply rules can be stricter, so the user sets the values.

**Voltages in a time series.** The plain result now keeps the voltages of each hour, which it had left out. They are not shown and not saved.

## Alternatives considered

- *Work the voltage out from the voltage drop.* The drop counts from a source whose voltage is not in the results of a time series.
- *A hidden result with the voltage at each node.* It would be in every export, only for one rule.
- *Two rules, for low and high.* One rule can say both in one message.

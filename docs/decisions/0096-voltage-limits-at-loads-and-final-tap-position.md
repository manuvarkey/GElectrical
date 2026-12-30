# 0096. Voltage limits at loads, and the tap position that an on-load tap changer ends at

- Status: Accepted (owner, 2026-12-30). The update of the regression baseline is not approved yet
- Date: 2026-12-30
- Related: backlog C148, C149, C11; [ADR 0036](0036-transformer-system-voltage-and-voltage-drop.md), [ADR 0061](0061-rule-ids-and-groups.md),
  [ADR 0095](0095-transformer-taps-in-the-load-flow.md)

## Context

V-01 checks the voltage drop from the secondary of the transformer. With a wrong tap, or a low voltage of the grid, the voltage at a load can be 0.87 pu and V-01 passes.

An on-load tap changer (OLTC) moves its tap in a balanced load flow. The results did not show where it ends, and nothing said that it stopped at a limit. A set position outside the limits could stop the
run with a message of pandapower in development terms.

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

## Decision: final tap position (C148)

| Case | What the user sees |
| --- | --- |
| Balanced power flow, also with diversity | Result *Tap position* of the transformer, for example *-3 (limits -8 to 8)* |
| The tap is at a limit and the voltage is still outside its band | A warning of the load flow with the tap position, the side and its voltage. It is in the diagnostics and in the report |
| Unbalanced power flow, time series, steps of 0, a grid directly at the controlled side | No result, as the tap stays at the set position |
| Set position outside its limits, or the minimum above the maximum | A warning in the diagnostics that names the transformer, with or without an OLTC |
| The tap changer finds no position | The run stops with a message in plain words that names the transformer |

**How likely is a stop?** pandapower stops after 30 steps. In 105 runs with set positions at both ends and in the middle of the range, and grid voltages of 0.85 to 1.15 pu:

| Range | Steps | Stopped |
| --- | --- | --- |
| ±8, ±9, ±10 | 1.25, 1.67, 1 % | 0 of 63 |
| ±17 | 1 % | 1 of 21 |
| ±16 | 0.625 % | 3 of 21 |

It never stopped from position 0, nor in 56 runs with two OLTC in series. So too many steps are rare. The likely cause is a set position beyond the limits, from which the tap cannot move back. The diagnostics
name it before the run. The message for the stop costs a few lines and covers both, so more steps are not built.

**Not built:** an input for the set point of the voltage, which is always the nominal one. It is a possible later item in the backlog (C148).

## Alternatives considered

- *Work the voltage out from the voltage drop.* The drop counts from a source whose voltage is not in the results of a time series.
- *A hidden result with the voltage at each node.* It would be in every export, only for one rule.
- *Two rules, for low and high.* One rule can say both in one message.
- *A rule for a tap at its limit.* The load flow says already how it was run, and where it has no result.
- *A wrong set position stops the analysis.* A transformer without an OLTC calculates correctly with it, and an OLTC can move back into its limits.

## Consequences

- **Test projects.** No value, verdict or message moves. New are V-11 for each load and one warning, X3 of `edge/unusual_values` with 87.36 %. It is right: the tap 4 x 2.5 % on HV gives 0.909 pu at the
  transformer. No test project has an OLTC, so *Tap position* appears in none. See the [validation log](../migration/validation.md).
- **Projects of users** can get the new warning.
- **Known limits.** In a balanced run a single phase load has the voltage of the balanced network, which is too high for it. A message about these loads is there already.

## Verification

`tests/engine/test_load_voltage.py` (hand calculations) and `tests/engine/test_transformer_taps.py`.

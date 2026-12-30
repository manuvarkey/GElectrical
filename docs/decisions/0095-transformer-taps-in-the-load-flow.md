# 0095. Transformer taps and on-load tap changers in the load flow

- Status: Accepted (owner, 2026-12-30)
- Date: 2026-12-30
- Related: backlog C146, C37, C106, C148, C149; [ADR 0036](0036-transformer-system-voltage-and-voltage-drop.md), [ADR 0087](0087-analysis-layers.md),
  [ADR 0094](0094-networks-supplied-only-by-generators.md)

## Context

The tap position had no effect in any load flow. pandapower 3 uses it only if the transformer table also has `tap_changer_type`, and ignores it without a message otherwise. The program never gave it.
pandapower 2 used every tap position that was a number.

| Date | Version of pandapower | Taps |
| --- | --- | --- |
| 2023-03 | 2.x | Tap position added to the transformer. It works |
| 2024-07 | 2.14.9 | Works |
| 2026-11-06 | 3.2.1, with the pixi environment | No effect |
| 2026-11-26 | 3.5.6 | No effect. The regression baseline was captured with it, so it holds the wrong values |

This follows from the code of these versions, which was read and not run.

## Decision

`powerengine/translation.py` gives `tap_changer_type` *Ratio*: a tap changes the voltage ratio and not the phase angle.

| Tap side | Position n, step s | No-load voltage of the LV side |
| --- | --- | --- |
| HV | More turns on the HV winding | 1/(1 + n s) |
| LV | More turns on the LV winding | 1 + n s |

### On-load tap changer

pandapower's `DiscreteTapControl` moves one step at a time until the voltage is in a band around the nominal one, or the tap is at a limit. As the voltage now follows the tap, two things had to change:

- **Controlled side.** It was always the secondary. With the grid on that side the tap ran to its limit, and the other side went to 0.83 or 1.09 pu. Now it is the side that the transformer supplies:
  the secondary, unless fewer transformers lie between it and a source than on the primary side.
- **Band.** It was half a step plus 0.1 %. At a low position a step changes the voltage by more than its own percentage, for example 2.8 % for 2.5 %. The tap then went to and fro, and the run stopped with an
  error: in 3 of 93 cases with grid voltages of 0.85 to 1.15 pu. The band is now ±0.75 steps, with none in 186 cases for each of three types.

An OLTC works in the balanced power flow, also with diversity. In the unbalanced one and in a time series the taps stay at the set position (C37). *Since [ADR 0099](0099-results-that-could-be-wrong.md) a message names these transformers.* One case was
different: a balanced time series with a single-phase transformer in the network moved the taps. It did not matter as long as they had no effect. It is taken out, so the notes are true for all runs.

## Alternatives considered

- *Controlled side always the secondary, as before.* Wrong for a step-up transformer.
- *A larger tolerance of pandapower's own band.* The same effect, but it has to depend on the step.
- *OLTC in the unbalanced run and the time series.* A separate decision (C37).

## Consequences

- Of 25 projects only `edge/unusual_values` moves, the only one with a tap position other than 0. See the [validation log](../migration/validation.md). No verdict of a rule moves.
- **Projects of users** with a position other than 0 or an OLTC get other voltages, currents, loadings and losses than with the versions since 2026-11-06.
- **Short circuit** does not change. IEC 60909-0 takes the transformer at its main tap position with the correction factor K_T, and pandapower leaves the position out there.
- **Voltage drop** counts from the secondary of the transformer in % of the nominal voltage (ADR 0036). A tap is not part of the drop itself. A lower voltage raises the current of the loads, whose power is
  constant, and so the drop.
- **Known limits.** The tap position that an OLTC ends at is not in the results, and its set point is always the nominal voltage (C148). No rule says that a voltage is too low or too high (C149). The final position and the rule are built since then ([ADR 0096](0096-voltage-limits-at-loads-and-final-tap-position.md)).
  A generator beside a grid holds its own voltage. If that is not the nominal one, an OLTC at the same busbar runs to its limit.

## Verification

`tests/engine/test_transformer_taps.py`: hand calculations for both sides, positive and negative, with and without load, balanced and unbalanced; OpenDSS; OLTC at its limits, in parallel and
with the grid on the secondary side. Two tests notice when pandapower ignores a value: each value of a transformer has to change the result, and pandapower has to know the name of each value that it is given.

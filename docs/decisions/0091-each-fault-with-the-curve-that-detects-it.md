# 0091. Each type of fault is checked with the curve that detects it

- Status: Part 1 (C116) built, no result of an existing project moves, awaiting owner approval
- Date: 2026-12-27
- Related: [ADR 0086](0086-multiphase-zone-solver.md) (stage 3, L-N fault),
  [ADR 0059](0059-let-through-data-and-short-circuit-selectivity.md) addendum A2 (Ik min),
  [ADR 0064](0064-fault-durations-grid-clearing-time-and-disconnection-time.md) (disconnection time),
  [ADR 0065](0065-network-lookup-and-calculation-structure.md) D2 (faults through a transformer); backlog C73, C116, C117, C118

## Context

A protective device sees a fault in two ways. Its line curve reacts to the current in a phase. Its earth fault curve
(ground release or residual current part) reacts only to current that does not come back through the device. A fault to earth
(L-PE) can trip both. A fault between live conductors (L-L or L-N) trips the line curve only.

Three places did not keep these faults apart. Each could make the protection look better than it is. The owner decided on
2026-12-27 to correct them before stage 4 of ADR 0086.

## Part 1: fault between phases on the circuit of the device (C116, with C73)

### What was wrong

P-01, P-02 and the disconnection time took the smaller of L-L and L-PE and treated it as an earth fault. This was so on every
circuit, not only between two phases:

| Circuit | Error |
| --- | --- |
| L-L is the smaller fault, or the only one that counts (IT, feeder with three wires, MV with a high impedance neutral) | An earth fault curve was used for the fault between phases. An RCCB "cleared" it |
| L-PE is the smaller fault (TT, long TN circuits) | Only L-PE was checked. An RCD or ground release clears it at once. That the same device or the one above may not clear L-L was not seen |

The first row on three phase circuits is backlog C73, which was set to low priority on 2026-12-23. It is the same line of
code, so it is corrected here.

### Decision

- The lowest fault of each type in the circuit is kept apart. L-PE uses the earth fault curve where the device has one, L-L and
  L-N use the line curve.
- An RCCB is not asked to clear L-L or L-N. The device with overcurrent protection above it must clear them. Without one the
  rule fails.
- The result is that of the worst fault. *Disconnection time from* names the fault if it is not the smallest one.
- The IT second fault does not change. Each of the two circuits then carries the current of one phase, which an earth fault curve
  detects.
- *Ik min* does not change. It is still the smallest of the faults.

The time limit of L-L stays as it was, that of IEC 60364-4-41. Part 3 asks whether this is right.

### Values before and after

All 21 sample and test projects, `tests/circuit_phases` and `tests/neutral_faults`, balanced and unbalanced, at full precision:
**no value and no verdict moves.** None of them has a device with an earth fault curve above a circuit where L-L decides.

Where it does show, by hand (`tests/engine/test_neutral_fault_rules.py`), limit 0.4 s:

| Case | Before | After |
| --- | --- | --- |
| RCBO C16, 30 mA. L-PE 50 A, L-L 100 A, two or three phases | Passed (residual current part) | Failed. 100 A is below 10 x 16 A, so only the thermal release trips |
| The same with L-L 200 A | Passed | Passed |
| RCCB with a C100 breaker above, L-L 500 A, TT or IT | Passed (RCCB) | Failed. The breaker needs 1000 A |
| The same with a C16 breaker above | Passed | Passed |
| RCCB with nothing above | Passed | Failed. No overcurrent protection |

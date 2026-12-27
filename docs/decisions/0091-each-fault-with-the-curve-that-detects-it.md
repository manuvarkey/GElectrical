# 0091. Each type of fault is checked with the curve that detects it

- Status: Parts 1 (C116) and 2 (C117) built, no result of an existing project moves, awaiting owner approval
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

## Part 2: fault of one LV phase as the device on the HV side sees it (C117)

### What was wrong

T-02, and the part of L-04 and V-02 for a device on the other side of a transformer, checked the three phase fault and the
L-PE fault. Behind a Dyn transformer the HV device sees only 1/sqrt(3) of the current of one LV phase, so this is often the
harder case. In TT and IT the L-PE current is very small or 0, while L-N carries as much current as L-PE in a TN system. In
IT the case was not checked at all. In TT the rules failed whatever the device was (see below).

### Decision

- The larger of L-PE and L-N is checked. Both flow in one LV phase, so the HV lines carry the same share of them: 1/sqrt(3) for
  Dyn and Yzn, 2/3 for Yyn, 1 for YNyn.
- L-N counts where it has a value: up to 1 kV with a neutral, in IT only with *Neutral distributed*.
- Where the neutral is not known, T-02 is *Not checked*, unless another fault fails it. L-04 and V-02 did this already.
- The coordination view uses the same current. Its second bar and curve are named *L-G, L-N*.
- Selectivity uses L-N already since stage 3 of ADR 0086. P-01 and P-02 of a circuit of phase and neutral carry L-N through
  the transformer too.

### Values before and after

All 23 projects as in part 1: **no value and no verdict moves.** T-02 fails before and after at every
transformer in them. In the report, the second bar of the protection
coordination reads *L-G, L-N*, not *L-G*.

By hand (`tests/engine/test_single_phase_faults_beyond_a_transformer.py`): 1 MVA, 3 phase fault 26.5 kA, L-N 26.9 kA. The HV
device protects the transformer, line or motor with a margin of 20 % if it sees the whole current:

| System, vector group | L-PE | T-02 before | T-02 after | L-04 and V-02 before | after |
| --- | --- | --- | --- | --- | --- |
| TN, Dyn | 26.9 kA | Failed | Failed | Failed | Failed |
| TT, Dyn | 20 A | Failed, for a wrong reason | Failed | Failed, for a wrong reason | Failed |
| IT with neutral, Dyn | 0 | Passed | Failed | Passed | Failed |
| IT without neutral, Dyn | 0 | Passed | Passed | Passed | Passed |
| TT, YNyn | 20 A | Failed, wrongly | Passed | Passed | Passed |

TT before: a fault current below the start of the damage curve fails the check, though it does no damage. With L-N as the
larger current this no longer decides in TT. It can still do so elsewhere, and is recorded as backlog C119.

### Comparison

| Checked | With | Difference |
| --- | --- | --- |
| Currents in the HV lines for L-PE, L-N and L-L, four vector groups | Symmetrical components by hand | below 1e-12 |
| L-N at the LV terminals of a Dyn transformer in TN, TT and IT, largest and smallest | IEC 60909-0 by hand | below 0.2 % |
| Same, with the currents in the HV lines | OpenDSS | below 0.1 % (fault), 0.01 % (HV lines) |

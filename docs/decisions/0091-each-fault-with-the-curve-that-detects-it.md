# 0091. Each type of fault is checked with the curve that detects it

- Status: Parts 1 (C116) and 2 (C117) built, no result of an existing project moves, awaiting owner approval. Part 3 (C118) proposed, not built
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

## Part 3: fault between phase and neutral on three phase circuits (C118), *proposed*

Not built. It changes D3 of [ADR 0086](0086-multiphase-zone-solver.md) and needs the owner's decision.

### When the L-N fault counts, and with which time

- **IEC 60364-4-41, 411.3.2** sets the times of Table 41.1 for a fault between a line conductor and an exposed conductive part or
  protective conductor. L-N and L-L are not such faults, so 0.4 s, 0.2 s or 5 s do not apply to them.
- **IEC 60364-4-43, 434.5.2** covers a short circuit between live conductors: it must be cleared before the conductors reach
  their limiting temperature, t = (k S / I)², a formula for up to 5 s. The smallest current, at the far end, has the longest time.
- **IEC 60364-4-43, 431.2** asks for overcurrent detection in the neutral if it is smaller than the phase conductors, unless the
  device of the phases protects it against short circuits. The L-N fault with the size of the neutral shows this.

The clauses are given from knowledge of the 2008 edition. The text was not at hand, and the numbers of the 2023 edition can
differ. To be checked against the standard before it is built.

### Options

| | Option A | Option B (recommended) |
| --- | --- | --- |
| P-01, P-02 | L-N also on three phase circuits, with the time of Table 41.1 | L-PE only, on all circuits |
| L-N and L-L | In P-01 and P-02 | New line rule: *Smallest short circuit is cleared before the conductors overheat* |
| Time limit | 0.2 s to 5 s | (k S / I)², at most 5 s. S of the neutral for L-N, of the phase for L-L |
| Clause | None asks for it. Stricter than the standard | 434.5.2, 431.2 |

Option B also takes L-N and L-L out of P-01 and P-02 of circuits with one and two phases (stage 3, and part 1 here).

In both options:

- *Ik min* includes L-N wherever the circuit has a neutral, as it is used to set devices.
- A neutral conductor in the cable counts, with or without a neutral load, as the fault can occur in the cable. For a motor on a
  cable without a connected neutral, the neutral of the cable is set to 0. With option B such circuits hardly ever fail, as the limit
  follows the conductor.
- Where the neutral of a three phase line is not known, only the new rule is *Not checked* for this line. P-01, P-02 and Ik min go on
  with the other faults. A circuit of phase and neutral stays *Not checked*, as today.
- Generic lines and bus trunking give no size of the neutral. It can be taken from its resistance in their data (Z0n and Z1).

### Effect on the existing projects

Worked out with a script on all 23 projects (94 LV lines, 83 with a value for L-N); four of them give no results. Nothing is built.

| | Option A | Option B |
| --- | --- | --- |
| P-01, P-02 | No verdict moves | No verdict moves |
| New rule, lines with a device above | - | All pass but two: `sample` W5 (L-N cleared in 21.6 s, limit 3.9 s, seen through a Dyn transformer) and `cov_earth_faults` W7 (L-L 57 A cleared in 250 s, limit 5 s). Both fail L-04 already |
| New rule, lines without a device above | - | Fail, as they do in P-01 and L-04 |
| Ik min | Three devices | The same |

| Ik min that moves | Before | After |
| --- | --- | --- |
| `cov_earth_faults` Q15 | 0.733 kA | 0.524 kA (-28.5 %) |
| `circuit_phases` Q1 | 0.952 kA | 0.782 kA (-17.9 %) |
| `neutral_faults` Q9 | 1.343 kA | 0.782 kA (-41.8 %) |

Texts and times of *Disconnection time from* also move on the circuits of one phase with option B. They are listed when it is built.

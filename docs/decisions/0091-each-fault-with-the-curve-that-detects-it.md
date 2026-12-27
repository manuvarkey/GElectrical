# 0091. Each type of fault is checked with the curve that detects it

- Status: Parts 1 (C116, with C73) and 2 (C117) accepted as built (owner, 2026-12-27). Part 3 (C118) accepted as option B with a changed time limit (owner,
  2026-12-27) and built. Its values and verdicts were approved by the owner (2026-12-27).
  Part 4 (C119) accepted as built (owner, 2026-12-27), no result of an existing project moves.
  Correction of part 3 (owner, 2026-12-27): no exemption for faults up to 1.45 Iz, see *Part 5*. The time limit there is to be confirmed by the owner
- Date: 2026-12-27
- Related: [ADR 0086](0086-multiphase-zone-solver.md) (stage 3, L-N fault),
  [ADR 0059](0059-let-through-data-and-short-circuit-selectivity.md) addendum A2 (Ik min),
  [ADR 0064](0064-fault-durations-grid-clearing-time-and-disconnection-time.md) (disconnection time),
  [ADR 0065](0065-network-lookup-and-calculation-structure.md) D2 (faults through a transformer); backlog C73, C116, C117, C118, C119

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

Part 3 takes L-L and L-N out of P-01 and P-02 again. The curves and devices for them, as decided here, are now used by rule L-09.

### Values before and after

All 21 sample and test projects, `tests/circuit_phases` and `tests/neutral_faults`, balanced and unbalanced, at full precision:
**no value and no verdict moves.** None of them has a device with an earth fault curve above a circuit where L-L decides.

Where it does show, by hand, limit 0.4 s (before part 3):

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
larger current this no longer decides in TT. Part 4 corrects it.

### Comparison

| Checked | With | Difference |
| --- | --- | --- |
| Currents in the HV lines for L-PE, L-N and L-L, four vector groups | Symmetrical components by hand | below 1e-12 |
| L-N at the LV terminals of a Dyn transformer in TN, TT and IT, largest and smallest | IEC 60909-0 by hand | below 0.2 % |
| Same, with the currents in the HV lines | OpenDSS | below 0.1 % (fault), 0.01 % (HV lines) |

## Part 3: faults between live conductors and the heating of the conductors (C118)

### What was wrong

On a three phase circuit with a neutral, P-01, P-02 and Ik min did not use the fault between phase and neutral. With a reduced
neutral it can be the smallest fault, and the neutral withstands less than the phases. L-L, and L-N on circuits of one phase, were
compared with the times of Table 41.1, which are for faults to earth.

### Clauses

| Clause | Used for |
| --- | --- |
| IEC 60364-4-41, 411.3.2 | The times of Table 41.1 hold for a fault between a line conductor and an exposed conductive part or protective conductor. L-L and L-N are not such faults |
| IEC 60364-4-43, 434.5.2 | A short circuit is cleared before the conductors reach their limiting temperature, t = (k S / I)². 5 s is how far the formula holds, not a longest clearing time. Below 0.1 s, and for current-limiting devices, the let-through energy must be below k²S² |
| IEC 60364-4-43, 435.1 | Coordination for overload (I2 up to 1.45 Iz) does **not** replace the check for short circuit. The thermal withstand, and tripping at the smallest fault current, still have to be verified. Breakers that do not limit the current, and parallel conductors, cannot be let off because In is not above Iz |
| IEC 60364-4-43, 431.2 | A neutral smaller than the phase conductors needs overcurrent detection. Harmonics are an exception, also for a neutral as large as the phases. L-07 and L-09 together do not replace the detection. In IT with a distributed neutral (431.2.2) the neutral of every circuit needs detection, with exceptions |

**Checked by the owner (2026-12-27)** against the standard: 434.5.2 is confirmed. 435.1 was read wrongly here at first, see *Part 5*. The table has the
corrected reading. **Still open** with the owner: which edition to follow, and the wording of 431.2.1 and 431.2.2. The clause 431.2.3 that rule L-07 names
fits the edition of 2008 and not that of 2023. No citation is changed until this is decided. A rule for the detection in the neutral is backlog C128.

### Decision

The owner chose option B on 2026-12-27, and that 5 s is no limit. (Option A was L-N in P-01 and P-02 with the times of Table 41.1.)

- **P-01, P-02 and *Disconnection time*** use the fault to earth only, on all circuits. L-L and L-N leave them, also what part 1 and
  stage 3 of ADR 0086 added. Where the devices are not meant to clear an earth fault (IT without its own second fault rule, 3-wire feeder,
  MV with a high impedance neutral) they no longer apply. They checked L-L there.
- **New rule L-09**: *Smallest short circuit (L-L, L-N) at the far end is cleared before the conductors overheat.* The devices are those with
  overcurrent protection (an RCCB is passed over), through transformers too, with the line curve.
- **Ik min** includes L-N wherever the circuit has a neutral.
- **Neutral not known**: only L-09 is *Not checked*, unless L-L fails it. On a circuit of phase and neutral Ik min has no value then, as before.

How long the conductors withstand the fault:

| Fault current I | Time |
| --- | --- |
| (k S / I)² up to 5 s | This formula |
| Smaller currents | Damage curve of the line, as L-04 uses it. It runs to 1.45 Iz at 3600 s |
| Above Iz, up to 1.45 Iz | 3600 s, whatever the rated current of the device is (*Part 5*) |
| Up to Iz | No limit: the conductors carry it |

For L-N, k S and Iz are those of the neutral if it is smaller. The curve of the neutral is that of a phase conductor, moved to
currents smaller by the ratio of the cross-sections. The app rates the neutral in the same way (ADR 0040). This is on the safe side: Iz falls
less than the cross-section does. Generic lines and bus trunking give no size of the neutral. It follows from Rn = (R0n - R)/3, with the
neutral of the material of the phases. A device faster than 0.1 s with let-through data is compared by its I²t, as in L-04.

Many lines of the library have no short-time current rating (k S). L-09 is then *Not checked* and names it, unless the fault does not
have to be cleared (the last row). A fault above Iz that is never cleared fails.

### L-04 and L-09

| | L-04 | L-09 |
| --- | --- | --- |
| Fault | All currents up to the largest at the origin | The smallest at the far end |
| Conductor | Phase | Phase, and neutral for L-N |
| Rated current of the device | Must not be above Iz | Does not count |
| Fails alone | Overload protection missing, or energy too high at the origin | Neutral too small |

With a full neutral, a line that passes L-04 with its curves passes L-09 too. Both can fail with a device that is too large. They are both kept,
as L-04 does not say whether a real fault stays on. A line without overcurrent protection above fails L-04, and L-09 does not repeat it.

L-09 checks the smallest fault only. The largest L-N fault at the origin of a line with a reduced neutral is not checked by any rule
(backlog C121).

### Values before and after

All 23 projects, balanced and unbalanced, at full precision. **No verdict of an existing rule moves.** L-09 is new:

| L-09 | Lines (one load flow mode) |
| --- | --- |
| Passed | 66 |
| Failed | `sample` W5: L-N seen through a Dyn transformer, cleared in 21.6 s, withstood for 3.95 s. `cov_earth_faults` W7: L-L 57 A, cleared in 250 s, withstood for 91 s (breaker of 32 A, line of 18 A). Both fail L-04 too |
| Not checked | `cov_earth_topology` W8 (direction of supply not clear), `cov_multisheet` W13 (no short circuit results at the load end) |

| Value that moves | Before | After | Why |
| --- | --- | --- | --- |
| Ik min, `cov_earth_faults` Q15 | 0.733 kA | 0.524 kA (-28.6 %) | L-N is smaller than L-L and L-G |
| Ik min, `circuit_phases` Q1 | 0.952 kA | 0.782 kA (-17.8 %) | The same |
| Ik min, `neutral_faults` Q9 | 1.343 kA | 0.782 kA (-41.8 %) | The same |
| *Disconnection time*, `cov_advanced` M9 | 0.01 s | 0.001 s | L-G 11.1 kA in place of L-L 9.6 kA |
| *Disconnection time from*, 30 lines and loads in 7 projects | *Ik min* or *L-N fault* | *L-G fault* with its current, or *Ik min* where L-G is the smallest | Only L-G counts. The time shown does not move, except for M9 |

By hand (`tests/engine/test_neutral_fault_rules.py`):

| Case | L-09 |
| --- | --- |
| C16, L-N 100 A, cleared in 7.1 s. Phase conductors withstand 300 A for 1 s, full neutral | Passed |
| The same with half a neutral: withstood for (150/100)² = 2.25 s | Failed |
| C16, line of 20 A, 2 kA for 1 s: 60 A, cleared after more than 5 s | Passed (damage curve) |
| Line of 20 A, 22 A between phase and neutral, C16 | Failed (never cleared). Passed before *Part 5* |
| Line of 20 A, 26 A, C32 | Failed (never cleared, no overload protection) |
| RCBO C16 30 mA, L-L 100 A, line withstands 4 s | Failed. P-01 passes, as the residual current part clears L-G |
| RCCB with a C100 breaker above, 500 A, line withstands 4 s | Failed. Passed with C16 |

## Part 4: fault current below the start of the damage curve (C119)

### What was wrong

T-02, L-04 and V-02 compare the curves up to the largest fault current. Where this current is below the start of the damage curve
there is nothing to compare, and the rules failed. The owner decided on 2026-12-27 to correct it.

### Decision

Such a fault passes where it is known to do no damage:

| Rule | Passes | Still fails |
| --- | --- | --- |
| L-04 | Below the start of the curve, 1.45 Iz, as the rule also asks for a device rated not above Iz | Device rated above Iz |
| T-02 | Up to the rated current of the transformer | Between the rated current and the start of the curve (2 times). Such a current overheats the transformer in time, and the curve does not show it |
| V-02, device on the other side of a transformer | Fault of one phase below the start of the curve, as it does not flow through the motor | - |
| V-02, all faults together | - | Largest fault below the locked rotor current. The curve is for that current only. A supply too weak for it does not show that the motor is protected |

The two cases that still fail stay on the safe side. They hardly occur.

### Verdicts before and after

All 23 projects, balanced and unbalanced: **no value and no verdict moves**, so none moves from failed to passed. By hand
(`tests/engine/test_single_phase_faults_beyond_a_transformer.py`), run on the code before and after:

| Case | Before | After |
| --- | --- | --- |
| T-02, Dyn, L-G 20 A, no value for L-N, HV device protects against the three phase fault | Failed | Passed |
| L-04, the same | Failed | Passed |
| V-02, the same | Failed | Passed |
| T-02, L-G at 0.95 times the rated current | Failed | Passed |
| T-02, L-G at 1.5 times the rated current | Failed | Failed |
| L-04, line of 20 A, largest fault 25 A, C16 | Failed | Passed |
| The same with C32 | Failed | Failed |
| V-02, motor on that line | Failed | Failed |

## Part 5: short circuit between Iz and 1.45 Iz (correction of part 3)

### What was wrong

Up to 1.45 Iz, L-09 passed every fault if the rated current of the device was not above Iz. The reason given was 435.1. The owner checked the clause
on 2026-12-27: overload coordination does not replace the check for short circuit. A C16 breaker above a line of 20 A does not trip at
22 A. A fault of this size stays on for good and overheats the line, and the rule passed.

### Decision

- The exemption is removed (approved by the owner, 2026-12-27). A fault above Iz that never trips the device fails.
- A fault up to Iz has no time limit, as before.
- Between Iz and 1.45 Iz the limit is **3600 s**. This is the built version and the recommendation. The owner has not confirmed it yet.
- With a reduced neutral, L-09 checks all L-N faults on the line. The current just above the rating of the neutral is now one of them, as the time limit
  begins there.

### Time limit between Iz and 1.45 Iz

The damage curve starts at 1.45 Iz with 3600 s and gives no value below it. t = (k S / I)² does not hold there, as heat leaves the conductor. The options:

| | Limit | Basis | For and against |
| --- | --- | --- | --- |
| **A (built)** | 3600 s | A smaller current heats the conductor less. What it withstands at 1.45 Iz for 3600 s, it withstands at any smaller current for at least as long | No new value. On the safe side. Fails a device that takes between 1 h and 2 h, see B |
| B | Conventional time of the device | 433.1 accepts a current of up to 1.45 Iz until the device operates within its conventional time: 1 h up to 63 A, 2 h above (IEC 60898-1), up to 4 h for large fuses (IEC 60269-1) | Agrees with 433.1. But the time then depends on the device and not on the conductor, and it is a rule for overload. It is the same reasoning as the exemption |
| C | Heating with the time constant of the cable | Physics: the temperature rises from that at Iz towards a higher one | Exact. Needs the time constant for each cable and way of laying, which the app does not have |

A and B differ only for a device rated above 63 A that takes longer than 1 h for a current of 1.45 In or less than 1.45 Iz. No existing project has such
a case. The damage curve itself (1.45 Iz, 3600 s) is not changed. It is an assumption of the app from before this ADR, and L-04 uses it too.

The limit steps at Iz, from none to 3600 s. The app has no data for what lies between.

A line without a short-time current rating fails if the fault is never cleared, and is *Not checked* if it is, as for larger currents.

### Values before and after

All 24 projects of the comparison, balanced and unbalanced, load flow, with diversity and time series, at full precision: **no value and no verdict moves.**
None of them has a fault between live conductors of less than 1.45 Iz.

By hand (`tests/engine/test_neutral_fault_rules.py`), smallest L-N fault at the far end of a line with Iz = 20 A:

| Fault | Device | Before | After |
| --- | --- | --- | --- |
| 18 A | C16 or C32 | Passed | Passed (up to Iz) |
| 22 A | C16 | Passed | Failed. The curve starts at 1.45 x 16 = 23.2 A |
| 26 A | C16 | Passed | Passed, cleared in about 490 s |
| 28 A | C20 | Passed | Failed. The curve starts at 29 A |
| 26 A | C32 | Failed | Failed |
| 22 A, line without a short-time rating | C16 | Passed | Failed |
| 26 A, line without a short-time rating | C16 | Passed | Not checked |
| 18 A at the far end, larger ones nearer to the source, Iz = 40 A, half a neutral | C16 / C10 | Passed | Failed / passed |

### Open: the same argument elsewhere

These are not changed. The owner decides (backlog C130).

1. **L-04, part 4 above.** Where the largest fault at the origin is not above 1.45 Iz, L-04 passes because the device is rated not above Iz. This is the argument
   that is wrong for L-09. Such a fault may never be cleared. L-09 now fails the line if the smallest fault is above Iz and is never cleared. If the
   smallest fault is not above Iz, no rule reports it.
2. **L-04 in general** compares the curves from 1.45 Iz up. It says nothing on a fault between Iz and 1.45 Iz. For overload that is right (433.1).
3. **Full neutral, and L-L.** L-09 checks the smallest fault only. If that one is not above Iz it passes, though a fault nearer to the source is
   larger, and just above Iz the device may never clear it. Only a very long line for its rating has this.

Recommendation: leave L-04 as the rule for overload and for the largest fault. Let L-09 also check the current just above Iz on every line whose smallest fault is
below Iz, as it does now for a reduced neutral. That closes 1 and 3. No existing project would move.

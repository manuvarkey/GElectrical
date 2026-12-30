# 0097. An earth fault is cleared by the first release of a device to trip

- Status: Accepted (owner, 2026-12-30), built, with the new values approved
- Date: 2026-12-30
- Related: backlog C163, C154, C169, C170; [ADR 0076](0076-selectivity-for-earth-faults.md), [ADR 0091](0091-each-fault-with-the-curve-that-detects-it.md),
  [ADR 0059](0059-let-through-data-and-short-circuit-selectivity.md)

## Context

A breaker can have two releases that act on an earth fault: the line curve (overload and short circuit) and the earth fault release, or the residual current part of an RCBO.
The program answered in two ways which of them clears the fault:

| Check | Release used before |
| --- | --- |
| P-01, P-02, disconnection time, E-17, E-18 | Only the earth fault release, if there is one |
| L-05, L-06, let-through energy for the protective conductor | The same |
| Time of an HV earth fault (E-14, E-15, E-22) | The same |
| L-04, earth fault selectivity | The first of the two |

An RCBO C16 clears an earth fault of 523 A in 0.01 s by its instantaneous trip. The program showed 0.04 s, the time of its residual current part.

## Decision

**The first release to trip clears the fault, in all checks.** `FaultCurrent.curve_of` gives the releases that act on a fault, and `Releases` (`protectionduty.py`) answers for them like one trip curve.

| Question | Answer |
| --- | --- |
| Longest time to clear a fault | The slowest time of each release, then the smaller one |
| Shortest time, for the device above in a selectivity check | The fastest time of all releases, as before |
| Current that trips the device within a time limit | The current from which each release is sure to trip in that time, then the smaller one |
| Current from which a device is sure to trip (I2, L-09) | The smaller one of the releases |
| Several devices that must all trip | The first release of each device, then the slowest device |

**Which releases act on a fault**

- A release that is switched off is not there (C154).
- An RCCB has no line curve, so its residual current part decides alone.
- An earth fault release sees the sum of the phase currents. For L-L and L-N this is 0, so the line curve decides alone. Behind a Dyn, Yzn or Yyn transformer it is 0 on the primary side as well.
- Behind a YNyn transformer the fault flows in one phase on the primary side. The sum is then the current of this phase, so both releases see the same current, and one factor (`lg_share`) holds for both.

**Let-through energy.** The maker's data is for a trip of the line curve. It is used for the protective conductor only if the line curve clears the fault in less than 0.1 s.
Before, a fast earth fault release was enough. For 100 A, a C16 and a residual current part of 0.04 s, L-05 then counted 100 A²s (a trip in 0.01 s) in place of 400 A²s. Now L-05 takes the time of the first release there.

**L-04 does not change.** It used the first release before. For the second earth fault of an IT system it still uses the line curve only, because both faults can be below the device, and their currents then add up to 0.
E-17 counts the earth fault release there, as before. *Since [ADR 0099](0099-results-that-could-be-wrong.md) only if the device feeds one circuit.*

## Consequences

Seven disconnection times move from 0.04 s to 0.01 s, the same in all six runs. No verdict, reason or message moves.

| Project | Element | Device | Fault | Before | After | Limit |
| --- | --- | --- | --- | --- | --- | --- |
| `cov_earth_cases` | X3 | Q6, RCBO C16 | 1054 A | 0.04 s | 0.01 s | 0.2 s |
| `cov_earth_faults` | W1, X1 | Q1, RCBO C16 | 523 A | 0.04 s | 0.01 s | 0.4 s |
| `cov_earthing` | W2, X1 | Q2, RCBO C16 | 283 A | 0.04 s | 0.01 s | 0.4 s |
| `cov_generator_supply` | W9, X9 | Q9, RCBO C20 | 652 A | 0.04 s | 0.01 s | 0.4 s |

**By hand.** A C curve trips at once from 10 In: 160 A for C16 and 200 A for C20. All faults are above this, and the curve ends at 0.01 s there. The residual current part of 30 mA takes 0.04 s from 0.25 A on (IEC 61009-1 Table 2). The smaller one is 0.01 s.
W3 of `cov_earth_cases` has 39 A, below 160 A, and keeps 0.04 s.

The new times are shorter, so a check can move from failed to passed where an earth fault release has a delay and the line curve is fast. This is right, as the device has tripped by then. No project has such a case.

## Alternatives considered

- **Keep the earth fault release alone.** On the safe side for the times, but the checks contradict each other, and a delayed earth fault release fails a circuit that the short-circuit release clears at once.
- **One combined curve for each device.** It would have to be drawn from two curves with their crossings. The two curves answer each question directly, so this is not needed.

## Known limits

- C169, corrected with [ADR 0099](0099-results-that-could-be-wrong.md): E-17 and E-18 counted the earth fault release or RCD also where both faults of an IT system are below the device.
- C170, corrected 2026-12-30: above the last current of a trip curve the program read the shortest time of the curve as the longest one. It now takes the time at the end of the upper curve. The generic curves end at the breaking capacity, and P-03 fails above it.

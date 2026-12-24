# 0075. Rule L-04 is not checked beyond the end of the damage curve without let-through data

- Status: Accepted (owner, 2026-12-24); built 2026-12-24. `tests/baseline/` is not
  updated yet: it waits for the owner's report work, with ADR 0072
- Date: 2026-12-24
- Related: backlog C94; [ADR 0059](0059-let-through-data-and-short-circuit-selectivity.md),
  [ADR 0065](0065-network-lookup-and-calculation-structure.md) D3,
  [ADR 0073](0073-combined-protection-coordination-view.md)

## Context

L-04 checks that the device above a line protects its phase conductors. For
short circuits it compares the trip curve with the damage curve of the line. The
damage curve of a cable ends at 0.01 s. At a larger fault current there is
nothing to compare, and the rule passes.

For a fault cleared in under 0.1 s, IEC 60364-4-43 434.5.2 asks for the
let-through energy (I²t) of the device to be no more than k²S² of the conductor.
L-04 does this only when the device has let-through data.

Example: a 2.5 mm² cable withstands 127,449 A²s, and its damage curve ends at
3.57 kA. Below a 16 A MCB without data it passes at 25 kA, where the fault
carries 6,250,000 A²s in 0.01 s. A current-limiting MCB may well protect the
cable, but nothing in the project shows it.

## Decision

L-04 is **Not checked** when all of these hold:

1. The other parts of the rule pass. A line that fails its curves or its current
   rating still fails.
2. The largest fault at the start of the line carries more energy in 0.01 s than
   the phase conductors withstand: Ik² × 0.01 s > k²S² (Icw² × 1 s for bus
   trunking).
3. There is no let-through energy to use for the line.

The largest fault is the calculated one of the analysis at the source end of the
line, the larger of the three-phase and L-G fault, as in the curve comparison of
the rule. Neither the breaking capacity of the device nor the end of its trip
curve is used in its place.

The message names what is missing:

| Case | Missing data |
| --- | --- |
| One device without data | let-through energy (I²t) of Q1 for the largest fault |
| Devices in parallel (the data cannot be divided between them) | let-through energy (I²t) for the largest fault, as Q1, Q2 feed the line in parallel |
| Device on the other side of a transformer (its data is not used there) | let-through energy (I²t) for the largest fault, as Q1 is on the other side of a transformer |

Implementation: a value `p.lt_known` in `letthrough.py`, read last in the check
of L-04. It raises `MissingData`, which `check_rules` lists with its reason.

## Before and after

All 15 sample and coverage projects, with their stored settings and with all
short circuit runs on. `cov_impedance`, `cov_trafo3w` and `cov_xward` have no
short circuit results with all runs on. 19 verdicts change, all from *Passed* to
*Not checked*, all of L-04, and the same in both runs. No calculated value moves.

| Project | Line | Device | Ik max (kA) | Damage curve ends (kA) |
| --- | --- | --- | --- | --- |
| cov_earth_cases | W5 | Q7 | 26.2 | 11.5 |
| cov_earth_cases | W9 | Q9 | 25.8 | 11.5 |
| cov_earth_faults | W1 | Q1 | 26.9 | 4.6 |
| cov_earth_faults | W2 | Q2 | 26.9 | 11.5 |
| cov_earth_faults | W3 | Q4 | 26.9 | 11.5 |
| cov_earth_faults | W4 | Q7 | 26.9 | 11.5 |
| cov_earth_faults | W5 | Q10 | 26.5 | 11.5 |
| cov_earth_faults | W6 | Q12 | 26.5 | 11.5 |
| cov_earth_faults | W8 | Q15 | 24.6 | 4.6 |
| cov_earth_faults | W9 | Q16 | 26.5 | 4.6 |
| cov_earth_faults | W10 | Q17 | 12.3 | 4.6 |
| cov_earth_topology | W3 | Q3 | 13.1 | 2.9 |
| cov_earth_topology | W8 | Q7 | 26.9 | 11.5 |
| cov_earth_topology | W9 | Q7 | 26.9 | 11.5 |
| cov_earth_topology | W10 | Q8 | 4.3 | 2.9 |
| cov_earthing | W2 | Q2 | 6.6 | 2.9 |
| cov_earthing | W5 | Q6 | 26.9 | 2.9 |
| cov_earthing | W6 | Q7 | 26.9 | 2.9 |
| cov_earthing | W7 | Q8 | 24.6 | 4.6 |

The three sample projects do not change. The baseline of the four projects above
needs an update (`rules.json`).

## Alternatives considered

- **Fail the rule**, reading the fault as carrying its full energy for 0.01 s.
  On the safe side, but it would fail lines that a current-limiting device does
  protect.
- **Warning.** It says that something is wrong. Here a value is missing, which
  is what *Not checked* is for (ADR 0065 D3).
- **Assume a limiting class for a generic MCB.** A made-up value; the class is an
  input of the device.
- **Leave it.** *Passed* then says more than was checked.

## Consequences

- Users see *Not checked* on small cables near a strong source until the device
  has let-through data. That is common, and it is the gap the rule has today.
- L-05 (protective conductor) has the same missing data, but takes the clearing
  time from the trip curve and so can *fail* a line there: 11 of the 19 lines
  above fail L-05. The two rules differ; L-05 is on the safe side and is not
  changed here.
- T-02 and V-02 also stop at the end of the damage curve. They are not changed:
  the curve of a transformer ends at its own largest through fault, and that of
  a motor at its starting current.

## Verification

Run on 2026-12-24, on the code of ADR 0073 stage 3:

- `tests/engine`: 1201 passed, 24 xfailed, with new tests for the limit at
  3.57 kA, a line that still fails, and a line with data.
- `tests/services`: 321 passed, 2 skipped, 4 failed; `tests/test_baseline*.py`: 69
  passed, 6 failed. The failures are the baselines of the four projects above,
  and the two that wait for [ADR 0072](0072-generic-gg-fuse-curves-by-monotone-interpolation.md).

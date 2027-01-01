# 0107. Trip curves that cannot be worked out

- Status: Accepted by the owner, 2027-01-01 (decision D1). D2 to D4 follow from it
- Date: 2027-01-01
- Related: [evaluation of the code structure](../audits/2027-01-01-code-structure.md) F2, [ADR 0011](0011-safe-expressions.md), [ADR 0059](0059-let-through-data-and-short-circuit-selectivity.md),
  [ADR 0065](0065-solver-independent-analysis-data-model.md) D3

## Context

The points of a trip curve are numbers or expressions. A part that could not be evaluated was left out, and the rest was used as the curve. Only the log said so. The rest is a wrong curve: with half of the points of
Q1 of `sample.gepro` replaced by `1/0`, the selectivity limit of A1-Q1 went from 25.68 kA to 100 kA.

## Decision

**D1. There is a whole curve or none.** A new curve with an error is refused where it comes in: from a curve file, from the library, and by a change of its settings. A project that holds such a curve opens with a message that names the
devices. The curve counts as missing, and checks that need it are *Not checked*. The stored data is kept, so that nothing is lost when the project is saved.

**D2. A device with one faulty curve has no curves.** The first release to trip clears a fault. If the curve of one release is not known, it is not known which one that is.

**D3. The device is still there.** No search goes past it to the next device, and its zone still ends at it. A device *without* a curve is treated as before: the checks of its circuit fail (owner, 2026-12-23), and the selectivity
is worked out with the next device above that has a curve (backlog C195).

**D4. Fault duration for the voltages of earth faults (UE, Uf, U1, U2).** The limit is that of a fault that is never cleared. A voltage below it passes, as it does so for every duration. A voltage above it is *Not checked*.

An expression that is not allowed (ADR 0011) is still an error of its own: the project does not open, and a file with one is refused.

The code that decides is in `ProtectionModel.evaluate_curves`, `Switch.curve_faults` and the group around `curve_unknown` in `model/protectionduty.py`. It is no compatibility code: the current format allows such data.

## Values before and after

`sample.gepro`, one point of the upper curve replaced by `1/0`:

| Faulty curve | Value or rule | Before | After |
| --- | --- | --- | --- |
| A1-Q2 | L-04, L-05, L-06, L-09 of W2 | worked out with the rest of the curve | Not checked |
| A1-Q1 | P-04 and P-05 of A1-Q1 to A1-Q4 | worked out with the rest of the curve | Not checked, no value of Is |
| Q1 | E-14 of T1 | Failed | Not checked |

No value and no verdict of the 26 sample and test projects moves, as none has a faulty curve. Each of their curves was then spoiled, one at a time (152 cases): the only change of a verdict is to *Not checked*, except that E-22 is then also
listed as passed for a transformer, as D4 allows (one project).

All 578 curves of the supplied library can be worked out. No library data was changed.

## Known limits

- A faulty curve that comes in with a copy from another project, or an error that a change of another field causes (such as *In*), is not refused. The curve counts as missing (backlog C194).
- The earth fault selectivity has no value where a curve is faulty. No rule reads it.

## Alternatives considered

- Treat the device as one without a curve, by the decision of 2026-12-23: the checks would fail for a reason that the circuit does not have, and the selectivity search would go past the device. In the sample project P-05 of three devices
  then went from warning to passed.

## Verification

`tests/engine/test_faulty_trip_curves.py` and `tests/services/test_faulty_trip_curves.py`. See the [validation log](../migration/validation.md), 2027-01-01.

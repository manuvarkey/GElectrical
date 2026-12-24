# 0074. Generic gG fuse curves by monotone interpolation between the gates

- Status: Accepted (owner, 2026-12-23); built 2026-12-23. The values in
  *Before and after* wait for approval; `tests/baseline/` is not updated yet
  ([regression baseline §6](../migration/regression-baseline.md#6-intentional-changes))
- Date: 2026-12-23
- Related: backlog C91, C16; [ADR 0059](0059-let-through-data-and-short-circuit-selectivity.md),
  [ADR 0075](0075-combined-protection-coordination-view.md)

## Context

A generic gG fuse has four points on each curve: the conventional current, the
IEC 60269-1 gates (5 s or 10 s, and 0.1 s) and the pre-arcing I²t at 0.01 s.
They are joined by straight lines in log-log coordinates. Real fuse curves bend,
most of all near the conventional current, so the straight lines are wrong there.

Measured on 2026-12-23: manufacturer gG curves of the library (about 50 points
each) were cut down to the same four points, rebuilt, and compared with the
original. 46 curve sides were used; 50 were left out because the curve does not
reach 0.01 s or two of the four points fall together. Values are the error of
the current at a given time: average of the RMS errors, and the mean error.

| Region | Straight lines | PCHIP, log t from log I | PCHIP, log I from log t |
| --- | --- | --- | --- |
| Upper curve, above 5 s | 12.0 % (+10.8) | 8.1 % (+7.2) | **5.4 %** (+4.5) |
| Lower curve, above 10 s | 9.6 % (+8.6) | 6.3 % (+5.6) | **4.0 %** (+3.2) |
| Upper curve, 0.1 to 5 s | 3.2 % (+0.2) | 3.0 % (-2.6) | **2.8 %** (-2.4) |
| Lower curve, 0.1 to 10 s | 4.0 % (+0.7) | 3.4 % (-3.0) | **3.2 %** (-2.7) |
| Upper curve, below 0.1 s | 2.2 % (+2.0) | 1.3 % (+0.8) | 1.3 % (+1.1) |
| Lower curve, below 0.1 s | 2.2 % (+2.0) | 1.3 % (+0.7) | 1.4 % (+1.1) |

## Decision

1. The upper and lower curve of a generic gG fuse go through the same four
   points as today, joined by a piecewise cubic Hermite polynomial (PCHIP).
   PCHIP keeps the curve falling and does not overshoot.
2. The polynomial gives **log10 I from log10 t**, not the reverse. It is more
   accurate, and it can also follow a vertical part of a curve.
3. The curve is written as more `point` entries, made in `Fuse` from the element
   fields. `ProtectionModel`, the curve format, `.gepro` files and the frontend
   do not change. The gate points stay in the list exactly.
4. Not changed: library fuses (their files have enough points), generic aM fuses
   (their gates have real vertical steps), and the pre-arcing I²t of ADR 0059.

## Alternatives considered

- PCHIP of log t from log I: less accurate above 5 s, and not defined where two
  points have the same current.
- Quadratic or ordinary cubic spline: can overshoot and give a curve that rises.
- PCHIP for library curves: no gain with 50 points, and it moves more results.
- Display only: rejected. The graph would then show another curve than the
  checks use.

## Consequences

- **Results change** for every project with a generic gG fuse. Against today,
  the current at a given time changes by up to about -12 % (lower curve) and
  -9 % (upper curve). Near the conventional current, the time at a given current
  can fall to 0.28 of today's value.
- The change is not always on the safe side. A lower curve further to the left
  makes an upstream fuse trip earlier, which is the safe side for selectivity.
  From 0.1 s to 5 s the upper curve is on average 2.4 % too low in current, so
  clearing is shown slightly too fast. Straight lines are +0.2 % there.
- Of the baseline projects, `cov_advanced` (Q2, 32 A) and `cov_radial_lv`
  (Q2, 63 A) have a generic gG fuse.
- `scipy.interpolate` takes about 0.8 s to import and stays off the start path.
  The polynomial is small and is written with NumPy, and tested against SciPy.

## Before and after

Baseline projects, all runs: `cov_advanced` (Q2, 32 A) and `cov_radial_lv`
(Q2, 63 A). No result and no rule verdict changes. Only the stored curve of the
fuse changes, from 4 to 113 points for each side: `curves.json`, `model.json`,
and `d8.json`, which lists the curve fields as changed when the file is loaded.

Trip times of generic gG fuses (s), straight lines and smooth curve:

| Fuse | Current | Longest clearing time | Shortest melting time |
| --- | --- | --- | --- |
| 32 A | 2 × In | 919, now 728 | 44.2, now 30.9 |
| 32 A | 5 × In | 3.71, now 3.56 | 0.285, now 0.238 |
| 100 A | 2 × In | 2042, now 1613 | 183, now 107 |
| 100 A | 5 × In | 11.6, now 10.4 | 0.895, now 0.710 |
| 250 A | 2 × In | 3224, now 2402 | 254, now 115 |
| 250 A | 5 × In | 22.5, now 18.2 | 1.50, now 1.19 |

Current that clears within a time, as the disconnection rules read it: at 5 s no
change (it is a gate), at 0.4 s 2 % to 3 % lower (100 A: 1048 A, now 1018 A).

Selectivity with a fault of 6 kA, 197 pairs of a generic gG fuse above a smaller
gG fuse or a C curve MCB: two verdicts change, both from *Partial* to
*Not selective* (MCB 16 A under 50 A, MCB 40 A under 125 A).

## Verification

- For all ratings: the curve passes through the gates, falls everywhere, the
  upper curve stays to the right of the lower one, and it equals
  `scipy.interpolate.PchipInterpolator`.
- The comparison in *Context* kept as a test on the library curves
  (`tests/engine/test_fuse_curves.py`).
- Before/after table of the results and rules of the two projects above.
- `pixi run -e test test`.

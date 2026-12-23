# 0074. Selectivity for earth faults with ground releases

- Status: Proposed (direction agreed by the owner 2026-12-23; not built)
- Date: 2026-12-23
- Related: backlog C93, C73;
  [ADR 0059](0059-let-through-data-and-short-circuit-selectivity.md),
  [ADR 0044](0044-transformer-protection-and-core-return-x0.md),
  [ADR 0073](0073-combined-protection-coordination-view.md)

## Context

The selectivity check compares line protection curves only. For an L-G fault it
uses the L-G current, but not the ground releases. So it misses this case: an
upstream breaker with a ground release trips before a downstream fuse or breaker
without one has cleared the fault. Example: a ground release set to 0.4 s above a
large fuse, which needs seconds for a small earth fault current.

Between two ground releases, time-current grading is normally enough. A large L-G
fault also acts on the line releases, and the present check covers that with the
larger of the three phase and L-G currents.

## Decision

### D1. The check

For each device and the nearest one above it, over the L-G fault currents of the
zone of the lower device, from the smallest to the largest:

- the lower device clears the fault with the release that acts first: the shorter
  of the clearing (upper curve) times of its ground and line releases,
- the upper device can start to trip with the release that acts first: the
  shorter of the tripping (lower curve) times of its ground and line releases,
- the pair is selective where the first time is below the second.

Where line releases decide the result below 0.1 s, the methods of ADR 0059 apply.

### D2. Limits of the check

- A ground release sees the residual current. Behind a transformer that does not
  pass it (Dyn), only the line releases of the upper device are compared, with
  the HV share of ADR 0044.
- No check where L-G faults are not counted (`FaultZones`: IT, 3-wire feeders,
  high impedance MV neutral), or where the L-G fault is not known. The result
  is then empty, with the reason in the view.
- Residual current of healthy circuits (leakage, cable capacitance) is left out.

### D3. Residual current devices

RCDs have no check of their own (owner, 2026-12-23). The residual current curve
of an RCCB or RCBO is its ground release, so two RCDs in series are compared by
D1 like any other pair. The delay of a *Selective* type is in its curve.

### D4. Results, not a rule at first

The check adds results of its own beside the line results of ADR 0059, which do
not change. It becomes a rule only after the owner has reviewed it on real
projects. The rule is a separate decision.

## Alternatives considered

- Compare ground curves with ground curves only: misses the main case, where the
  lower device has no ground release.
- Fold it into the present result: changes the meaning of *Is* and existing
  verdicts.
- A separate check of the ratio of the rated residual currents of two RCDs:
  rejected by the owner; the curves are compared.
- I²t and peak panels for ground releases: they have no such data and do not act
  in that time range.

## Consequences

- New results on protection devices, so the baseline changes in structure and
  needs approval. No present value moves.
- `cov_earth_cases` has one upstream device with a ground curve (Q3 above Q4).
  More cases are needed.

- The check covers the L-G fault currents of the zone. Leakage or a high
  resistance fault below the smallest of them is not covered, so two RCDs can
  be shown as selective although both could trip on such a small current.

## Verification

- Hand-worked pairs: ground above fuse, ground above ground, ground above a
  breaker without a ground release, *Selective* and *Instantaneous* RCD above an
  RCD, and across a Dyn transformer.
- Line selectivity results unchanged in the regression baseline.

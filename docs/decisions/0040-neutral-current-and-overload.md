# 0040. Neutral conductor current and overload check

- Status: Accepted (owner, 2026-12-08). Implemented 2026-12-08 (see
  [Implementation](#implementation)).
- Date: 2026-12-08
- Related: [calculations audit](../audits/2026-12-06-calculations-audit.md)
  (gap 8, M4), [ADR 0038](0038-earth-fault-return-path-and-epr.md)

## Context

Audit gap 8 says the 3-phase power flow is 3-wire, with no neutral current,
no neutral-to-earth voltage and no neutral overload check (IEC 60364-4-43
§431.2.3). This is partly wrong:

- Lines carry the neutral size (`neutral_xsec`, times the phase area) and
  the neutral-return zero-sequence impedance `r0n` (R_ph + 3·R_n), passed to
  pandapower as `r0_ohm_per_km`.
- The asymmetric power flow (`runpp_3ph`) uses it, so unbalance affects
  phase voltages and currents through the neutral return.
- Cable sizing derates for 3rd harmonics (`perc_3rd_harm`).

What is missing:

1. The neutral current is not shown, although pandapower calculates it
   (`res_line_3ph.i_n_ka`, `i_n_from_ka`).
2. No rule checks the neutral current against the neutral rating.
3. pandapower's sequence model ties the neutral to earth at every bus, so
   the neutral-to-earth voltage cannot be calculated.

## Decision

### Owner decision (2026-12-08)

The neutral overload rule fails (not a warning).

The power-flow and 3rd-harmonic neutral currents combine as a
root-sum-square, not an arithmetic sum: they have different frequencies
(owner, 2026-12-08, during implementation).

### 1. Neutral current result

Read `i_n_ka` (and the from/to values) of the asymmetric power flow into
the line results, for power flow, power flow with diversity and time series
(maximum over the time steps). The balanced power flow has no neutral
current; the result is not added there.

### 2. Neutral overload rule

- Neutral current I_N = √(I_N,pf² + I_N,h3²): the power-flow neutral current
  and the 3rd-harmonic neutral current of the line (`perc_3rd_harm`: 3 × the
  3rd-harmonic phase current, as in the cable sizing), root-sum-square.
- Neutral rating = the current rating of the neutral conductor, from the
  phase rating and `neutral_xsec`, consistent with the existing sizing code.
- Rule: I_N ≤ neutral rating, lines with a neutral (`neutral_xsec` > 0 or
  CPE *Neutral*), asymmetric power flow only. Fail.

### 3. Not done

- Neutral-to-earth voltage (needs a 4-wire solver): recorded as a known
  limit.
- Neutral zero-sequence reactance equal to the phase reactance (audit M4):
  unchanged here.

## Alternatives considered

- **4-wire power flow** for the neutral-to-earth voltage: a large change
  outside pandapower's sequence model; not now.

## Consequences

- No existing result changes: new results and a new rule in asymmetric
  runs only. New rules results in projects with asymmetric power flow are
  approved as new baseline entries.
- Audit gap 8 is corrected by this ADR: the neutral is modelled; the gap is
  the result, the rule and the neutral-to-earth voltage.

## Verification

- Unit test: an unbalanced load set with a reduced neutral, neutral current
  against a hand calculation, rule pass and fail.
- Regression baseline: new results and rules entries listed and approved.

## Implementation

*Current* (2026-12-08).

- `model/pandapower.py`: line results `i_ka_max` (largest phase current) and
  `i_n_ka_max` (neutral current, pandapower `i_n_ka`, the larger of the two
  ends) of the asymmetric power flow, with and without diversity; time series
  log `i_a_ka`..`i_n_ka` and give graphs `i_ka`, `i_n_ka` with their maxima.
  Both are totals over the parallel circuits. The separate from/to neutral
  currents are not shown.
- `LTCableIEC.neutral_rating_ka` (instance attribute, not a stored field):
  phase table rating × `neutral_xsec` × `df`, per circuit; 0 without a
  neutral.
- Rule *Neutral current < Neutral conductor rating* in `model/rulescheck.py`:
  `element_line_cable` with `neutral_xsec` > 0 or CPE *Neutral*, only when
  `i_n_ka_max` exists (asymmetric power flow). The rating is multiplied by
  `parallel`.
- Time series: the rule combines the maxima of I_N,pf and of the phase
  current over the time steps, which may come from different steps; the
  result is on the safe side.
- Other line classes have no neutral data and are not checked.
- Tests: `tests/engine/test_neutral_current.py` (rating, rule pass/fail,
  skip conditions), `tests/services/test_neutral_current_flow.py` (single
  phase load: I_N = I_a, power flow and time series, rule fail and pass).
- Regression baseline: new results in the `*_3ph` modes and new rules
  entries only (validation log, 2026-12-08).

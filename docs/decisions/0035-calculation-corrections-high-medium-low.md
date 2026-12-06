# 0035. Calculation corrections H1, H3, H4, H6, M1, M8, M12, M13, M14, L1, L2, L6

- Status: Accepted (owner, 2026-12-06). The owner asked for the fixes and
  approved the regression baseline update (together with ADR 0033 and
  ADR 0034) on 2026-12-06.
- Date: 2026-12-06
- Related: [calculations audit](../audits/2026-12-06-calculations-audit.md),
  [ADR 0034](0034-calculation-corrections-c1-c4.md),
  [regression baseline §6](../migration/regression-baseline.md#6-intentional-changes)

## Context

After C1–C4 (ADR 0034) the owner asked for the other audit findings to be
fixed. This ADR covers the findings whose correct value follows directly
from the cited standard or from the code. The findings that need table data
not in the repository, or an owner decision, are listed under *Not done*.

## Decision

One commit per finding on branch `fix/calculations-audit`, each with a test
in `tests/engine/test_calculation_corrections.py`.

| Finding | Change | Standard |
| --- | --- | --- |
| H1 | Method C grouping factors: bunched → Table B.52.17 row 1 (group sizes to 20), single layer on wall/floor → row 2, under a wooden ceiling → row 3. A stored `'>8'` of a bunched method C cable loads as `'9'` | IEC 60364-5-52 Table B.52.17 |
| H3 | *Line protection by upstream breaker* and *CPE conductor sized for fault current* use the fault current at the origin (upstream node). New rule *CPE conductor sized for minimum fault current*: Ik1 min at the far end | IEC 60364-4-43 §434, IEC 60364-5-54 §543.1.2 |
| H4 | Bus trunking 1 s ratings from Icw (were Ipk); new field `i_cw_pe` (protective circuit Icw, 0 = same as Icw). New rule *Bus trunking peak withstand current > Peak fault current* (Ipk ≥ ip at the origin) | IEC 61439-1 §5.3, IEC 61439-6 |
| H6 | The pandapower networks keep the project grid frequency when rebuilt | — |
| M1 | Armour k factor with 60/80 °C initial and 200 °C final temperature (PVC/XLPE): steel k = 51 / 46 | IEC 60364-5-54 Table A.54.4 |
| M8 | gG 500 A gates at 0.1 s: 6000 / 10600 A (were the 400 A values) | IEC 60269-1 |
| M12 | No third-harmonic factor or neutral-based rating for single-phase cables | IEC 60364-5-52 Annex E |
| M13 | Resistance at temperature `ρ20 (B + T)/(B + 20)` (was `ρ20 (1 + (T − 20)/B)`) | IEC 60949 / IEC 60287 α20 |
| M14 | Custom UG armoured cable: `R0 = R_ph + 3 R_armour` (was `4 R_ph + 9 R_armour`) | — |
| L1 | pandapower line type from the `type` field (informational) | — |
| L2 | Ground temperature list follows the insulation (XLPE to 80 °C) | IEC 60364-5-52 Table B.52.15 |
| L6 | Earthing resistance field unit Ω | — |

Old files stay loadable: new fields (`i_cw_pe`) get their defaults, and
stored selection values that left a list are mapped (H1).

## Consequences

Before/after on the regression baseline projects: capture of 2026-12-06
after these commits compared with the capture after ADR 0033/0034
(balanced power flow variant). Fault currents and cable ratings do not
change in any project.

| Quantity | Change | Cause |
| --- | --- | --- |
| Voltage drop (`delv_perc_max`, relative) | −1.9 to 0 % | M13 (lower R at 70/90 °C) |
| Line loss % | −14.3 to −1.5 % (largest on short, lightly loaded lines with rounded values) | M13 |
| Ik, ip, cable ratings | unchanged | — |

Rules check outcomes:

- New rule *CPE conductor sized for minimum fault current* (H3) on every
  line: it passes where the upstream device clears Ik1 min quickly. It fails
  where the device does not trip at Ik1 min (for example the lines of
  `cov_multisheet` with Ik1 min ≈ 22 A, which the disconnection-time rule
  also flags) and on lines without an upstream protective device (same
  behaviour as the existing CPE rule).
- New rule *Bus trunking peak withstand current > Peak fault current* (H4):
  passes for `sample.gepro` W5 (Ipk 66 kA, ip 43.4 kA); fails for
  `cov_radial_lv` W3, which has the default Ipk 2 kA at ip 30.6 kA.
- `cov_multisheet`: *CPE conductor sized for fault current* now fails for
  one line (Ik1 max at the origin instead of the far end), and *Line
  protection by upstream breaker* now passes for W13, whose far-end node has
  no fault results (NaN) while its origin has (H3).

## Not done

| Finding | Reason |
| --- | --- |
| H2 (D2 = 1.1 × D1) | Needs the D2 columns of IEC 60364-5-52 Tables B.52.2–B.52.5, which are not in the repository; values from memory are not good enough for a rating table |
| H7 with L7 (IS 1180 433 V transformers, voltage drop from the origin) | Changes the library and the voltage-drop definition; needs an owner decision |
| M2 (adiabatic curve to 10 s) | The adiabatic equation ignores heat loss, so beyond 5 s it is conservative; no unsafe result. Left as is |
| M3 (motors as current sources) | Moving to `pp.create_motor` changes the short-circuit model of every motor; separate change |
| M4 (X0 = 4 X1 for neutral/core CPE) | Needs a referenced source or geometry model |
| M5, M6, M7 (making capacity, disconnection time classes, MCB conventional time) | New rules or settings; behaviour decisions |
| M9 (3x4 2XWY armour 213 mm²) | Needs the manufacturer's value |
| M10, M11 (transformer and generator defaults) | Affect only new elements; to be done with the library review |
| L3 (PVC > 300 mm²), L4 (UG armoured capacitance), L8 (TD label) | Latent or cosmetic |
| L5 (bare OH conductor Tf 250 °C) | Table A.54.5 gives 500/300 °C (visible, restricted areas), 200 °C (normal) or 150 °C (fire risk); the right column depends on the installation, so it needs a decision |

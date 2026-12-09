# 0035. Calculation corrections H1, H3, H4, H6, M1, M8–M14, L1–L3, L5, L6, L8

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
| M9 | Library: armour of all 2-, 3-, 3.5- and 4-core armoured cables (2XWY, A2XWY, 2XFY, A2XFY, 4–300 mm²) from the catalogue geometry: overall diameter, outer sheath and wire or strip size in `source/cable_iec.ods` (sheet formula π·(D − 2 t − d)·d·k, D − 2 t − d the diameter through the wire or strip centres, k = 0.785 for round wire and 1 for strip). The sheet's diameters were 1–4 mm larger (3x4 2XWY: 66 mm, armour 213 → 38 mm²; 2x10 and 3x10: 20/21 → 17 mm); armour areas change by −28 to −2 % (4x70 2XWY: wire 2.0 → 1.6 mm, 157 → 115 mm²). 1.5 and 2.5 mm² 2XWY (2-, 3- and 4-core) from Tables 23 and 24 (copper control cables, stranded conductor): overall diameter 13–15 mm, armour 31–38 mm² (3x1.5 and 3x2.5 had 52 and 60 mm in the sheet, armour 166 and 194 mm²). Not changed: reactance (0.08 Ω/km for all XLPE sizes; the catalogue gives 0.098 to 0.071 Ω/km; typical values, owner, 2026-12-06), unarmoured cables, sizes above 300 mm² (IEC 60364-5-52 gives no multi-core ratings above 300 mm²; 400–630 mm² exist only for single-core cables in methods F and G, audit gap 2), aluminium 4 mm² armoured cables (obsolete, owner, 2026-12-06) | Havells cable catalogue 2016, Tables 19–24 |
| M10 | New 2-winding transformers default to the library entry 1000 kVA, IS 1180 level 1 (uk 5.44 %, ukr 0.8 %, Pfe 1 kW, I0 2.4 %) | IS 1180 (library) |
| M11 | New generators default to Rdss = 0.15 X″d (0.0031 Ω for 1 MVA, 415 V, 0.12 pu) | IEC 60909-0 §6.6.1 |
| L3 | PVC final temperature 140 °C above 300 mm² (latent: library stops at 300 mm²) | IEC 60364-4-43 Table 43A |
| L5 | Custom (bare overhead) lines default to Tf = 200 °C, normal conditions (owner decision); existing lines keep their stored Tf | IEC 60364-5-54 Table A.54.5 |
| L8 | Tr described as TMS for IEC curves and time dial TD (applied as TD/7) for IEEE and US curves | IEEE C37.112 |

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
| H7 with L7 (IS 1180 433 V transformers, voltage drop from the origin) | Done in [ADR 0036](0036-transformer-system-voltage-and-voltage-drop.md) (owner, 2026-12-06) |
| M2 (adiabatic curve to 10 s) | The adiabatic equation ignores heat loss, so beyond 5 s it is conservative; no unsafe result. Left as is |
| M3 (motors as current sources) | Not changed (owner, 2026-12-06): the motor model only affects the short-circuit contribution (κ = 1 instead of about 1.3 for ip); the effect is small |
| M4 (X0 = 4 X1 for neutral/core CPE) | Open: reference data (IEC 60909-2) now in the owner's reference folder; decision pending |
| M5 (making capacity) | Not required (owner, 2026-12-06): cases where ip exceeds Icm are rare in distribution networks |
| M6 (disconnection times by earthing system and circuit type) | Deferred (owner, 2026-12-06): needs planning and UI changes (earthing system per busbar and source, circuit type per line, time table in the settings); to be reviewed after the other open findings are solved. Proposed in [ADR 0037](0037-earthing-systems-and-disconnection-times.md) |
| M7 (MCB conventional time and 2.55 In band; selectivity) | Deferred for future review (owner, 2026-12-06): to be studied together with selectivity, especially in the short-circuit region (selectivity limit current Is, total and partial selectivity, manufacturer tables, IEC 60947-2 Annex A, IEC 60898-1 Annex D), which may need architectural changes. Also to review: MCCB/ACB thermal trip at 1.30 Ir within 1 h / 2 h and magnetic pickup tolerance ±20 % (IEC 60947-2) |
| L4 (UG armoured capacitance) | Open; matters only for MV charging current |

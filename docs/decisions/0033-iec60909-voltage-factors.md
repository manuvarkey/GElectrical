# 0033. IEC 60909 voltage factors follow pandapower

- Status: Accepted (owner, 2026-12-06)
- Date: 2026-12-06
- Related: [calculations audit H5](../audits/2026-12-06-calculations-audit.md),
  [regression baseline §6](../migration/regression-baseline.md#6-intentional-changes)

## Context

The three-phase short circuit is calculated by pandapower
(`shortcircuit.calc_sc`). The line-to-ground short circuit is recalculated
in `PandaPowerModel.run_linetoground_sccalc` from pandapower's sequence
impedances, so the earthing resistance of a node (`r_grid`) can be added.
That recalculation had its own voltage factors:

| Bus | Tolerance | pandapower (three-phase) | Line-to-ground before |
| --- | --- | --- | --- |
| Un < 1 kV | 6 % | c_max 1.05, c_min 0.95 | 1.05, 0.95 |
| Un < 1 kV | 10 % | 1.10, 0.90 | 1.10, **1.00** |
| Un = 1 kV | any | 1.10, 1.00 | 1.05 / 1.10, 0.95 / 1.00 (treated as LV) |
| Un > 1 kV | any | 1.10, 1.00 | 1.10, 1.00 |

The LV factors in IEC 60909 have changed between editions: IEC 909:1988
chose by nominal voltage (230/400 V: 1.00 / 0.95; other LV voltages:
1.05 / 1.00), and the later editions choose by tolerance. pandapower
implements IEC 60909-0:2016 and is validated against it.

## Decision

Use pandapower's voltage factors everywhere (owner, 2026-12-06).
`gelectrical/model/pandapower.py: voltage_factors(vn_kv, lv_tol_percent)`
returns the same values and uses the same LV limit (Un < 1 kV) as
`pandapower.build_bus._add_c_to_ppc`. The line-to-ground recalculation
uses it. `tests/engine/test_voltage_factors.py` compares the function with
pandapower's own table, so a change in pandapower shows up as a failing test.

## Consequences

- LV networks with 10 % tolerance: the minimum line-to-ground current falls
  by 10 % (c_min 1.00 → 0.90). The disconnection-time and CPE rules become
  stricter there.
- 1 kV buses use the MV factors, as in pandapower.
- LV networks with 6 % tolerance (the default) are unchanged. In the
  regression baseline only `tests/projects/edge/unusual_values.gepro` uses
  10 %: its Ik1 min falls by exactly 10 % at the LV nodes (for example
  4.531 → 4.078 kA). The baseline was updated with owner approval on
  2026-12-06, together with ADR 0034 and ADR 0035.
- Projects that must follow IS 13234:1992 / IEC 909:1988 factors are not
  supported. A project setting for c_max / c_min can be added later if needed.

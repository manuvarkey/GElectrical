# 0036. Transformer system voltage, IS 1180 library and voltage drop from the origin

- Status: Accepted (owner, 2026-12-06). The owner approved the proposal of the
  calculations audit (H7 with L7) and asked for the IS 1180 library update.
- Date: 2026-12-06
- Related: [calculations audit](../audits/2026-12-06-calculations-audit.md)
  (H7, L7), [ADR 0035](0035-calculation-corrections-high-medium-low.md),
  [regression baseline §6](../migration/regression-baseline.md#6-intentional-changes)

## Context

IS 1180 (Part 1):2014 distribution transformers have a rated no-load LV
voltage of 433 V on a 415 V system. Bus voltages were taken from the first
source winding of each voltage zone, so a 433 V transformer made the LV
network 433 V nominal: IEC 60909 then used c·433 V (fault currents 4.3 %
high) and the voltage drop was measured against 433 V. The library worked
around this by re-referring uk to 415 V (uk × (433/415)²) and losing the
no-load voltage boost (audit H7).

The voltage drop was the deviation from nominal, `100 − 100·vm_pu`, not the
drop from the origin of the installation (audit L7). With a 433 V secondary
on a 415 V bus this would read −4.3 % at the transformer.

## Decision

1. **System voltage** (`elementmodel/transformer.py`): new field
   `vn_lv_sys_kv` (*Un system (LV)*) on the two-winding transformer. Bus
   voltage discovery (`PandaPowerModel.build_power_model`, `set_voltage`)
   gives the LV zone this voltage; pandapower still receives the rated
   `vn_lv_kv`, and treats the difference as an off-nominal ratio (pandapower
   `bus.vn_kv` against `trafo.vn_lv_kv`). Short circuit: the transformer
   impedance is on its rated voltage, c·Un uses the system voltage of the
   bus. Files without the field load with `vn_lv_sys_kv = vn_lv_kv` (no
   change). New transformers default to 0.433 kV rated, 0.415 kV system.
   Three-winding transformers get the same for both secondaries:
   `vn_mv_sys_kv` and `vn_lv_sys_kv` (*Un system (MV)*, *Un system (LV)*),
   defaults and old files equal to the rated voltages; the library
   `transformer3w.csv` has the two columns, equal to the rated voltages
   (owner, 2026-12-06). The HV side has no separate system voltage on either
   type: it is fed at the system voltage.
2. **IS 1180 library** (`source/transformer.ods`, `database/transformer.csv`):
   all ratings of IS 1180 (Part 1):2014 Tables 1, 3, 4 and 6, energy
   efficiency levels 1, 2 and 3, for 11, 22 and 33 kV (22 kV: total losses
   + 5 %, 33 kV: + 7.5 %, clauses 6.8.1 and 7.8.1); 129 entries (were 26:
   11 kV, levels 1 and 2, 100–2500 kVA). Rated LV 0.433 kV, system 0.415 kV,
   uk as in the standard (4.5 / 5 / 6.25 %, no re-referral). Load loss
   Pk = (P100 − P50)/0.75 and no-load loss P0 = P100 − Pk from the maximum
   total losses at 50 % and 100 % load; ukr = Pk/Sn (two decimals). I0 from
   the sheet's typical magnetising-current table, limited to the maximum of
   IS 1180 (3 % up to 200 kVA, 2 % above; 3 % below 100 kVA where the table
   has no value). The old sheet looked I0 up one row off from 200 to 630 kVA
   (630 kVA had 2.5 %). Zero sequence as before (uk0 = uk, ukr0 = ukr, Dyn).
3. **Voltage drop from the origin** (`model/pandapower.py`): the origin of a
   voltage zone is the bus of a grid, generator or transformer secondary in
   the zone (transformer HV buses when there is none, for step-up
   arrangements). ΔV = (V_origin − V_node)/Un in %, with the highest origin
   voltage when a zone has several sources; per phase for the 3-phase power
   flow, and per time step for time series. A zone without an origin keeps
   1 pu as reference. This is the IS 732 Annex Y / IEC 60364-5-52 §525
   definition. The voltage-drop rule and its limit setting are unchanged.

Tests: `tests/engine/test_calculation_corrections.py` (H7, L7).

## Consequences

Before/after on the regression baseline projects (capture of 2026-12-06
against `tests/baseline/`, all six analysis variants):

| Quantity | Change |
| --- | --- |
| Voltage drop `delv_perc_max` | 8 of 17 projects change. Lower by the drop ahead of the origin (transformer and source impedance): `sample.gepro` −0.83 points balanced (−1.11 points on the worst phase, 3-phase), `cov_radial_lv` −0.61, `cov_multisheet` −0.29 to −0.34, `sample__voltage_test` −0.17, `cov_static_generation` −0.04, `edge__missing_loadprofile` −0.03. Origin buses now show 0. `edge__unusual_values`: −0.02 to +0.07 points; −0.07 % (a rise at the source bus) becomes 0. `kerala_inspectorate_sample`: −0.00 becomes 0.00 (sign only) |
| Fault currents, loading, losses, cable ratings | unchanged (old files keep `vn_lv_sys_kv = vn_lv_kv`) |
| Rules check outcomes | unchanged in all projects and variants |

For a new IS 1180 transformer the LV origin runs at about 1.043 pu at no load
(433 V on 415 V), and fault currents use c·415 V with the transformer
impedance on 433 V: 1 MVA level 1 behind 500 MVA gives Ik3 max 29.22 kA,
against 29.39 kA with the old re-referred library data (audit H7, models A
and B). Entering 0.433 kV without the system voltage would have made the LV
buses 433 V and overstated the fault currents by 4.3 %.

Users who keep a project on the old re-referred library values (415 V rated,
uk 4.9 / 5.44 / 6.8 %) keep their results; selecting a library entry again
gives the 433 V data. The voltage-drop limit setting is unchanged; for
installations fed from a private transformer IS 732 Annex Y allows 6 %
(lighting) and 8 % (other uses).

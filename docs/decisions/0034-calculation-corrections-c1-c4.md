# 0034. Calculation corrections C1–C4 of the 2026-12-06 audit

- Status: Accepted (owner, 2026-12-06). The owner asked for the fixes and
  approved the regression baseline update on 2026-12-06.
- Date: 2026-12-06
- Related: [calculations audit](../audits/2026-12-06-calculations-audit.md)
  (C1–C4), [ADR 0033](0033-iec60909-voltage-factors.md),
  [regression baseline §6](../migration/regression-baseline.md#6-intentional-changes)

## Context

The audit found four critical calculation errors:

- **C1.** Motor electrical input was `P_mech · η` instead of `P_mech / η`.
- **C2.** Motor rated current (damage curve) was `P_mech / (√3 · 415 V)`,
  ignoring η, cos φ and the motor voltage, also for 1-phase motors.
- **C3.** Cable resistance computed from the conductor material was stored at
  the operating temperature (70/90 °C) and used for short circuit. IEC
  60909-0 eq. (14) requires 20 °C for Ik max and `1 + 0.004 (θe − 20)` on the
  20 °C value for Ik min, which pandapower applies itself. So Ik max was too
  low and Ik min was corrected twice.
- **C4.** IEC 60364-5-52 Table B.52.16: factor 0.15 instead of 1.5 at
  1 K·m/W (direct buried), and the 0.7 K·m/W row was labelled 0.8.

## Decision

1. **Motors** (`elementmodel/load.py`): `motor_input_kw = P_mech / η`;
   `sn_kva = P_in / cos φ`; the short-circuit sgen uses `P_in`. A new field
   `vn_kv` (*Rated voltage*, 0.415 kV line-line for `element_async_motor_3ph`,
   0.24 kV line-neutral for `element_async_motor_1ph`) gives the rated current
   `I_n = S / (√3 · U)` or `S / U`. A non-positive efficiency is treated as
   100 %. Old files without `vn_kv` get the default.
2. **Cable resistance** (`elementmodel/line.py`): `LTCableIEC` and
   `LTCableCustom` compute their resistances twice, at the operating
   temperature (fields, power flow, unchanged) and at 20 °C (all conductors:
   phase, neutral, core or external CPE, armour). `Line.get_power_model` uses
   the 20 °C values for the line-fault and ground-fault models through
   `sc_resistances()`. Entered line parameters (`Line`, library lines, bus
   trunking) are taken as 20 °C values, as before. pandapower's line
   temperature option was not used because `runpp_3ph` does not support it.
3. **Soil thermal resistivity**: list `[0.5, 0.7, 1, 1.5, 2, 2.5, 3]` K·m/W,
   direct-buried factors `[1.88, 1.62, 1.5, 1.28, 1.12, 1, 0.9]`. A stored
   value 0.8 loads as 0.7 (same factor as before).

Tests: `tests/engine/test_calculation_corrections.py`.

## Consequences

Before/after on the regression baseline projects (balanced power flow
variant; capture of 2026-12-06 against `tests/baseline/`):

| Quantity | Change |
| --- | --- |
| Ik3 max, ip | +0 to +30 % (largest on XLPE cable-fed nodes: R(90 °C)/R(20 °C) = 1.30) |
| Ik3 min, Ik1 max, Ik1 min | +0 to +34 % (double temperature correction removed) |
| Motor active power | +24 to +38 % |
| Voltage drop, line/transformer loading, line loss | up to +7 % (voltage drop), +41 % (loading of motor feeders) |
| Cable current ratings | unchanged (no baseline project uses 1 K·m/W) |
| `edge__unusual_values` Ik1 min | −10 % (ADR 0033, c_min 0.90 at 10 % tolerance) |

Rules check outcomes that change:

- `sample.gepro`: *Breaker short circuit current < Fault level* now fails
  for contactor A2-K1 (Isc 5 kA; fault level 4.47 → 5.42 kA).
- `cov_radial_lv`, `cov_static_generation`: *Motor inrush current
  coordination with upstream breaker* now fails for one motor each (the
  motor's starting current is now based on its real rated current).

Users will see higher fault levels and motor loads on re-analysis of
existing projects; this is the intended correction.

The resistance at operating temperature used `ρ20 (1 + (T − 20)/B)`, with
B the inferred-zero temperature (234.5 °C for Cu); the correct coefficient
is 1/(B + 20). This was fixed separately (audit M13,
[ADR 0035](0035-calculation-corrections-high-medium-low.md)).

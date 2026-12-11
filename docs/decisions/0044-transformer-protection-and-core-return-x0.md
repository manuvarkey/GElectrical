# 0044. Transformer through-fault curves, HV side earth-fault share and X0 of core returns

- Status: Accepted (owner, 2026-12-11: backlog C10 and C02 approved);
  implemented 2026-12-11 on `feat/earthing-inputs`; baseline updated 2026-12-11 (owner approval).
- Date: 2026-12-11
- Related: [backlog](../backlog.md) C02, C10,
  [calculations audit](../audits/2026-12-06-calculations-audit.md) (M4,
  gap 6), [ADR 0038](0038-earth-fault-return-path-and-epr.md),
  [ADR 0043](0043-earthing-inputs-and-earth-return-path.md),
  [regression baseline §6](../migration/regression-baseline.md#6-intentional-changes)

## Context

- The transformer damage curve was two points: 2·In for 3600 s and
  In/uk for an editable withstand time (2 s). It did not follow a
  standard.
- An LV line-to-earth fault reaches the HV side of a Dyn transformer as two
  line currents of 1/√3 of the LV current referred by the voltage ratio:
  the delta winding passes no zero sequence current. The coordination view
  and the *Transformer protection by upstream breaker* rule referred every
  LV fault by the voltage ratio only, so they assumed the HV device sees
  more current than it does for an earth fault (optimistic).
- The IEC LV cable took X0 = 4·X1 for a return in the neutral or an extra
  core, without a reference (audit M4).

## Decision

### 1. Through-fault damage curve (IEEE C57.109)

The transformer *Damage curve* upper line is the C57.109 through-fault
curve in LV amperes:

- The choices are parameters of the damage curve, set in the curve
  editor like the parameters of protection device curves:
  **Through-fault category** (*Auto*: from the rating, I up to 500 kVA, II
  to 5000 kVA, III to 30000 kVA, IV above) and **Frequent through
  faults**. One curve is prepared per category and fault frequency, and
  the curve's selection expressions pick the one in use.
- Thermal part: 2·In 1800 s, 3·In 300 s, 4.75·In 60 s, 6.3·In 30 s,
  11.3·In 10 s, 25·In 2 s, up to the largest through-fault current 1/Z
  (Z = uk). Category I continues with I²t = 1250 to 1/Z.
- *Frequent through faults* (default on, the more onerous curve) adds the
  mechanical part of categories II to IV: from 0.7/Z (II) or 0.5/Z (III,
  IV) the curve drops to I²t = 2·(1/Z)², 2 s at 1/Z. *Infrequent* keeps the
  thermal part.
- Not included: the system impedance that C57.109 adds to Z for categories
  III and IV.

The inrush points (lower curve) are unchanged.

### 2. HV side share of an LV earth fault

`constants.EARTH_FAULT_HV_FACTOR` gives the largest HV line current of an
LV line-to-earth fault as a share of the LV current referred by the
voltage ratio: Dyn and Yzn 1/√3, Yyn (unearthed HV star) 2/3, YNyn 1.

- The *Transformer protection by upstream breaker* rule checks both
  faults: the three-phase fault up to the maximum three-phase current with
  the voltage ratio, and the line-to-earth fault up to the maximum L-G
  current with the HV device curve shifted by 1/share.
- Nodes fed by one two-winding transformer get the node result
  *L-G fault current share on HV side* (`lg_hv_factor`). In the
  coordination view, referred to a higher voltage, such a node adds the
  markers *Isc L-G min/max on HV side* at the share of its L-G currents.
  Only the first transformer level is covered: a second transformer
  changes the current pattern again.

### 3. X0 of a return in one core of the cable (C02)

For an unarmoured 4-core cable with equal cores on a square, the mean
distance from the phases to the return core equals the mean distance
between the phases, and the phase-return loop is 2·Z1, so X0 = 4·X1
(averaged over the phases; owner derivation, 2026-12-11). R0 = R1 + 3·Rn
as before. A smaller return core has a smaller geometric mean radius,
which adds

X0 = 4·X1 + 3·(ωμ0/4π)·ln(Ap/An), about 0.065 Ω/km at 50 Hz for a half
size core.

It applies to the neutral return (`x0n`), CPE *Neutral* and CPE *As an
additional core*. Armour or earth in parallel with the core is the return
path model's (ADR 0038, 0043).

## Consequences

- Transformer damage curves change in every project; the protection rule
  checks the earth fault separately (results in the implementation notes).
- Cables with a reduced neutral or CPE core get a slightly higher X0, so a
  slightly lower L-G current.
- Chart fixtures and the regression baseline change; they are updated only
  with owner approval.

## Implementation notes (2026-12-11)

- Damage curve parameters `category` (*Auto*, I–IV) and `frequent`; the
  parameters `i_e` and `t_sc` are dropped (stored values are ignored on
  load). No new element fields. Node result
  `lg_hv_factor`. Coordination roles `fault-lg-hv-min`, `fault-lg-hv-max`.
- Code: `elementmodel/transformer.py` (`through_fault_curve`,
  `damage_category`, `Transformer.earth_fault_factor`),
  `core/constants.py` (`EARTH_FAULT_HV_FACTOR`), `model/rulescheck.py`,
  `model/earthing.py` (`add_hv_side_factors`), `model/coordination.py`,
  `elementmodel/line.py` (`x_0_core`). Tests:
  `tests/engine/test_transformer_protection.py`.

**Before and after** (18 baseline projects against the E06 capture):

- Short-circuit currents (symmetrical and L-G): unchanged in every
  project; no baseline project has a reduced neutral or CPE core on an L-G
  path that moves within the tolerances.
- Asymmetric power flow (`pf_3ph`, `pfdiv_3ph`, `ts_3ph`): voltage drop
  and unbalance change in the 6th decimal (for example 0.0734993 →
  0.0734997 %) in `sample`, through the X0 of reduced neutrals.
- *Transformer protection by upstream breaker*: same pass and fail sets in
  every project with the new damage curves and the separate earth-fault
  check.
- New node result `lg_hv_factor` (0.577 for the Dyn transformers) in the
  zones fed by one two-winding transformer.
- Damage curve points change in every project with a transformer (chart
  fixtures `coordination-sample-s1.json`, `coordination-radial-lv.json`).

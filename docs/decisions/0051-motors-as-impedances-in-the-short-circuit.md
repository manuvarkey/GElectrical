# 0051. Motors as impedances in the short circuit

- Status: Accepted (owner, 2026-12-16); implemented 2026-12-16, baseline
  updated 2026-12-16 with the values in [Results](#results) (owner approval).
- Date: 2026-12-16
- Related: backlog C34,
  [validation log](../migration/validation.md) (V1),
  [regression baseline §6](../migration/regression-baseline.md#6-intentional-changes)

## Context

The three-phase motor (`element_async_motor_3ph`) entered pandapower's
short-circuit models as a static generator of type *motor*. pandapower
treats such a generator as a current source of k·In (k = ILR/IrM). IEC
60909-0 3.8 takes an asynchronous motor as the impedance

Z_M = 1/(ILR/IrM) · UrM²/SrM, SrM = PrM/(ηr·cos φr), R_M/X_M given,

behind the equivalent voltage c·Un/√3, so its current carries the voltage
factor c and depends on the impedance between the motor and the fault.

Validation case V1 (IEC TR 60909-4 clause 4, 33/6 kV with a 5 MW and three
1 MW motors) showed the gap: I"k at the 6 kV busbar 19.12 kA instead of
19.55 kA, ip 43.25 kA instead of 49.02 kA. Without the motors the model
gives the published 14.78 kA.

## Decision

1. In the short-circuit models the three-phase motor is pandapower's
   *motor* element: rated mechanical power, efficiency and cos φ (also as
   the rated values, so SrM is as before), lrc_pu = k, R/X and the motor's
   rated voltage. The power flow model is unchanged.
2. The single-phase motor keeps no short-circuit contribution (IEC 60909-0
   leaves out single-phase motors).
3. The unregistered legacy element `element_async_motor` is not changed.

## Results

V1 now gives I"k 19.554 kA with motors (19.55 kA published) and ip
48.91 kA (49.02 kA published; the standard adds the partial peak
currents, pandapower works out the peak for the whole network).

Stored projects (balanced case, largest change of each quantity; every
other project unchanged):

| Project | Ik3 max | ip | Ik1 max |
| --- | --- | --- | --- |
| sample | 4.7190 -> 4.6985 kA (-0.44 %) | 6.8434 -> 6.8141 kA (-0.43 %) | 20.0230 -> 20.0923 kA (+0.35 %) |
| cov_advanced | 9.0684 -> 9.0477 kA (-0.23 %) | 13.1960 -> 13.1654 kA (-0.23 %) | 20.8677 -> 20.9060 kA (+0.18 %) |
| cov_radial_lv | 1.7124 -> 1.7038 kA (-0.50 %) | 2.5000 -> 2.4878 kA (-0.49 %) | 11.6746 -> 11.7344 kA (+0.51 %) |
| cov_static_generation | 7.5920 -> 7.5812 kA (-0.14 %) | 10.9603 -> 10.9449 kA (-0.14 %) | 27.8241 -> 27.8528 kA (+0.10 %) |

Three-phase currents rise slightly near the source and fall slightly
where the motor's own feeder lies between the motor and the fault: a
current source pushed its k·In through any feeder impedance, an impedance
does not. Single line-to-earth currents rise slightly, since the motor now
also takes part through the negative-sequence system. No rule result
changes.

## Consequences

- Motor contributions follow IEC 60909-0, including their peak current.
- A test (`tests/services/test_iec60909_4_mv_motors.py`) keeps the model
  on the published values.

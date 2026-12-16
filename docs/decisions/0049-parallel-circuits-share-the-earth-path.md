# 0049. Parallel circuits share the earth path

- Status: Accepted (owner, 2026-12-16: spacing as a line input, 0 = not
  given with a warning). Implemented 2026-12-16 (backlog C30). Baseline
  updated with the owner's approval of the values in [Results](#results),
  2026-12-16.
- Date: 2026-12-16
- Related: [ADR 0038](0038-earth-fault-return-path-and-epr.md),
  [ADR 0047](0047-earth-networks.md) section 2e,
  [regression baseline §6](../migration/regression-baseline.md#6-intentional-changes)

## Context

A line with *# Parallel Lines* n > 1 is n identical circuits between the
same two nodes. pandapower divides each impedance of the line by n, and
the return path model did the same for its sections (phase conductor,
return conductor and their earth terms). That is right for the metallic
loop, but the circuits share one earth path: the earth resistance Re and
the earth-return reactance are not divided by n. Dividing them made the
earth look n times better than it is.

The stabilisation review (2026-12-16) checked this against an exact
solve of the coupled conductors: short LV feeders change by less than
1 %, but 2 km MV circuits had their fault loop up to 14 % too low (fault
current too high, the unsafe direction for the disconnection checks) and
their earth potential rise (EPR) 9-13 % off.

## Decision

1. **Coupling between circuits.** With Carson's earth terms (IEC 60909-3),
   two conductors at distance d with earth return have the mutual
   impedance Z_m = Re + j*omega*mu_0/(2*pi)*ln(De/d), Re = pi^2*f*1e-4
   Ohm/km, De = 658*sqrt(rho/f) m. Between two circuits, the phase and the
   return conductor of one circuit are at about the same distance from
   those of the other, so one Z_m serves all four mutual terms. With equal
   currents in the n circuits, the n circuits together are

   Z_eq = Z_circuit/n + (n-1)/n * Z_m(d)

   added to all three terms Z_cc, Z_cs, Z_ss of the section. d is the
   geometric mean distance between the circuits; for n circuits side by
   side in a row at spacing s it is s for two, 2^(1/3)*s for three, and
   so on (`returnpath.parallel_mutual_per_km`, `with_parallel_mutual`).
   For two circuits the result equals joining the four conductors in
   parallel exactly (test).
2. **The metallic loop does not change.** The four Z_m terms cancel in
   Z_cc - 2*Z_cs + Z_ss, so the model stays consistent with pandapower's
   loop and only the share of the earth path changes.
3. **Earth return lines.** A line whose fault current returns through earth
   (no return conductor, or one not connected at both ends) has its loop
   from pandapower's Z0, which pandapower divides by n. Its Z0 per circuit
   gets 3*(n-1)*Z_m, so that the n circuits give Z0/n + 3*(n-1)/n*Z_m, the
   zero sequence of n coupled circuits (`Line.earth_fault_z0`).
4. **Input.** The base class `Line` has *Spacing between parallel
   circuits* (`circuit_spacing_m`, m), shown when *# Parallel Lines* > 1,
   on the generic line, the IEC cable and the custom geometry line (bus
   trunking has no parallel runs). The spacing is not estimated: overhead
   circuits can be metres apart, cables a diameter apart (owner,
   2026-12-16). 0 means *not given*: the coupling is left out, as before,
   and the new warning rule E-25 lists the line when it has an earth path.
   A generic line without return conductor data (D = 0) has no earth
   path, so it needs no spacing.
5. The resistance-temperature factor of the minimum case is applied by
   pandapower to the whole R0 of an earth return line, the earth terms
   included. This is not new (the earth-return R0 of a single circuit has
   it too) and errs towards the lower current; it is left as it is.

The spacing changes the result much less than the coupling itself:
between 0.03 m and 1 m the loop of the 2 km cases moves by 0.8-5 % and the
EPR by 3-4 %, while leaving the coupling out costs 1.3-17 %.

## Results

Old projects load with spacing 0: no calculated value moves. E-25 lists
their parallel lines with an earth path, and reports and stored models
gain the new field.

Constructed cases (scripts not in the repository), before
(spacing not given) and after (spacing given):

| Case | Spacing | Ik1 max at the far end | Ik1 min | EPR |
| --- | --- | --- | --- | --- |
| 11 kV, 2 x 2 km single core screened cable, trefoil, screens connected | 0.3 m | 6.9836 -> 6.9823 kA | 3.1139 -> 3.1130 kA | 152.8 -> 151.6 V |
| 0.415 kV, 3 x 0.3 km 95 sq.mm cable with 50 sq.mm PE core, 1 Ohm electrode at the far board | 0.3 m | 3.9077 -> 3.9073 kA | 2.4727 -> 2.4713 kA | 150.5 -> 147.3 V |
| 11 kV, 2 x 5 km overhead line with earth return | 3 m | 1.6472 -> 1.4353 kA | 1.1153 -> 0.9920 kA | 1647 -> 1435 V |

Lines with a connected return conductor change little; earth return
lines in parallel change most, as the earth path carries the whole fault
current.

## Consequences

- Parallel circuits with an earth path need their spacing for a correct
  earth-fault result; E-25 says where it is missing.
- New field code `circuit_spacing_m` on every line type (permanent).
- Zones with several sources keep the approximation of backlog C31.

# 0038. Earth-fault return path and earth potential rise (LV and MV)

- Status: Accepted (owner, 2026-12-08). Not implemented.
- Date: 2026-12-08
- Related: [ADR 0037](0037-earthing-systems-and-disconnection-times.md)
  (§11, superseded by this ADR), [ADR 0039](0039-it-second-fault.md) (builds
  on this model), [ADR 0040](0040-neutral-current-and-overload.md),
  [calculations audit](../audits/2026-12-06-calculations-audit.md) (gap 1),
  [regression baseline §6](../migration/regression-baseline.md#6-intentional-changes)

## Context

A busbar `r_grid` (earth electrode resistance RA) adds `3·RA` in series to
the zero-sequence resistance of every node whose path to its source reaches
that busbar before a transformer (`NetworkModel.gnode_res_mapping`, parallel
combination of several busbars; L-G post-processing in
`model/pandapower.py`, `rk0 + 3·r_grid`).

This is right only where the fault current has no metallic return to the
source:

- **LV TN** (PME included): the fault current returns through PE/PEN.
  Electrodes are in parallel with that path and carry almost none of it.
  Adding RA in series understates the minimum earth-fault current by a
  large factor (RA = 10 Ω against a 0.2 Ω loop: about 50 times), so
  disconnection checks fail wrongly.
- **MV cable networks**: screens and armour bonded at both ends link the
  substation earth grids and carry most of the return current. The
  division between screen and earth sets the earth potential rise (EPR) at
  each substation, which nothing calculates today.
- **LV TT and MV overhead lines without an earth wire**: the return is
  through earth only, and RA (with the source electrode RB) is in series.
  Only here is the current approach right, and RB is missing.

The cable models already hold most of the data. The IEC cable class models
the CPE core, armour, an external CPE conductor, and armour in parallel
with an external CPE. *Line (Custom Geometry)* has an underground 3-core
cable with armour and a soil resistivity field (currently armour *or* earth
return, not both). The line library has 6/10, 12/20 kV and 11/22/33 kV
cables, whose stored zero-sequence values do not represent the screen (for
example `NA2XS2Y 1x95 RM/25`: r0g = r1, x0g = 3·x1).

## Decision

### Owner decisions (2026-12-08)

| # | Question | Decision |
| --- | --- | --- |
| 1 | LV special case (TN: ignore RA; TT: RA + RB in series) | Not needed: one return-path model for LV and MV gives both cases |
| 2 | EPR and touch voltage limits | IEC 61936-1 curves (permissible touch voltage against fault duration) |
| 3 | MV screen and armour data | Havells cable catalogue |

### 1. Principle

The **cable data** decides the physics: whether a metallic return (PE, PEN,
screen, armour, external CPE) reaches the source, and its impedance. The
**earthing system label** (ADR 0037) decides only which rules apply. RA is
never added in series where a metallic return exists; it enters in parallel
with it through the return-path model below.

### 2. Return-path impedance

For one section from a source substation S to a fault point F, with phase
current I, metallic return current I_s and earth current I − I_s, and
R = RE + RB (electrode at F and at S):

    Z_ss·I_s − Z_cs·I = R·(I − I_s)
    I_s / I = (Z_cs + R) / (Z_ss + R)
    Z_ret   = Z_cc − (Z_cs + R)² / (Z_ss + R) + R

Z_cc is the conductor loop with earth return, Z_ss the metallic return loop
with earth return and Z_cs their mutual impedance, all with Carson earth
terms (IEC 60909-3; earth return depth δ from the soil resistivity).
Limits:

- R → 0: Z_cc − Z_cs²/Z_ss (metallic return and earth fully in parallel).
- R ≫ Z_ss (LV TN, PE loop of milliohms): ≈ Z_cc − 2·Z_cs + Z_ss, the
  metallic loop alone; RA changes the current by a few percent or less.
- No metallic return (LV TT, overhead line without earth wire; Z_ss → ∞):
  Z_cc + R, RA + RB in series.

### 3. Ladder network

Where several earth grids lie on the path (MV substations linked by
screens, PME supplies with electrodes at several boards), the sections form
a ladder. Nodes are the earth grids, with RE to earth and RB at the source.
Branches are the metallic return sections, with the voltage the phase
current induces in them (Z_cs·I). Sections without a metallic return break
the chain. For a fault at bus F, one linear solve (numpy, complex) gives:

1. **Z₀,eff** at F. pandapower receives the line Z₀ with R = 0
   (Z_cc − Z_cs²/Z_ss); the correction ΔZ₀ = Z₀,eff − Z₀(R = 0) replaces
   the `3·r_grid` term of the L-G post-processing. Z₁, Z₂ and the
   zero-sequence of the source (transformer neutral earthing, grid) stay
   with pandapower.
2. **I_k1** = 3·c·U/√3 / (Z₁ + Z₂ + Z₀,eff), for the maximum and minimum
   cases as now.
3. **Current split**, by substituting I_k1 back: metallic return current
   per section, earth current I_E per earth grid, and EPR = I_E·RE at every
   grid, including grids that receive potential through the screens.

Radial paths are solved directly. Meshed zones and parallel sources use
the network graph of the zone; the implementation documents how it reduces
them (see Consequences).

### 4. Data

New fields only; existing field codes keep their meaning.

- **Line (Custom Geometry)**:
  - Underground 3-core cable: the return path becomes armour (or screen) in
    parallel with earth, replacing the either/or choice.
  - New underground single-core formations, trefoil and flat, with a screen
    on each core (screen material, cross-section and mean diameter; axial
    spacing).
  - New *bonding* field: both ends, single point, cross-bonded. Only
    both-ends bonding makes the screen a return path.
- **Line library (`line.csv`)**: new columns for screen material, screen
  cross-section, screen mean diameter, armour material and armour
  cross-section of the MV cables, from the Havells catalogue (recorded in
  the `.ods` source, like `cable_iec.csv`). Z_cs and Z_ss are calculated from
  these; the stored r0g/x0g stay for cables without the new data.
- **IEC cable class (LV)**: Z_cs and Z_ss of the existing return paths (CPE
  core, armour, external CPE, armour with external CPE) with earth terms.
  Core spacing may be approximated: R dominates at LV.
- **Earth resistances**: substation and board electrodes RE are the busbar
  `r_grid`. The source electrode RB is the `r_grid` of the source busbar, or
  a new `r_b` field on the grid element (utility source).
- **Soil resistivity**: a project default on the *Earthing* settings page
  for the earth terms of all lines; *Line (Custom Geometry)* keeps its own
  value.

### 5. Results and rules

- Node results: earth current I_E and EPR for a fault at that node, and the
  highest EPR received from faults elsewhere.
- **E-14** (MV earth grids): EPR or touch voltage against the permissible
  touch voltage U_Tp for the fault duration, IEC 61936-1 curves. The fault
  duration is the clearing time from the protection results; without one,
  `max_disc_time`. The curve values are transcribed from the standard into
  `core/constants.py`, citing the edition. Fail.
- **E-15** (LV TN neutral bonded to an MV earth grid): fault voltage passed
  to the LV installation within the IEC 60364-4-44 §442 limits for the
  fault duration. Fail.
- **E-16** (consistency): the earthing system label against the cable
  data, for example a TN zone whose cables have no metallic return (CPE
  *None*), or a TT zone with a PE back to the source. Warning.

## Alternatives considered

- **LV shortcut** (TN: ignore RA; TT: RA + RB in series, from the label).
  Within a few percent of the general model for simple cases, but driven
  by the label instead of the data, and approximate for PME with several
  electrodes and for TT inside TN. Kept only as a possible interim step if
  the LV fix is needed before the ladder.
- **Reduction factor only** (IEC 60909-3, entered per cable). Enough for
  the EPR of one substation, but not for screen-linked chains. Using the
  R = 0 cable Z₀ alone overestimates I_k1, which is unsafe for
  disconnection checks; the ladder solves current and split together.
- **Full earthing-system analysis** (soil models, grid geometry, step
  voltage mapping): specialist tools; out of scope.

## Consequences

- Engineering results change: L-G minimum currents and disconnection
  checks where `r_grid` is set on TN busbars (a large increase towards the
  PE loop value), MV L-G currents in projects with MV cables, and new EPR
  results. Before/after values on `sample_files/` and `tests/projects/` and
  owner approval per step (regression baseline §6).
- TT results include RB once set; without RB they match today's RA-only
  series value.
- Meshed MV zones and parallel sources need a documented reduction. A
  zone the model cannot reduce keeps the pandapower result and gets a
  warning.
- Overhead lines with an earth wire, and tower footings, are not modelled
  (owner: distribution lines typically have none).
- Neutral-to-earth voltage is not part of this model (ADR 0040).

## Implementation order

1. LV: Z_cs and Z_ss of the IEC cable return paths, RB on sources, the
   return-path solve replacing `3·r_grid` (the LV shortcut is allowed as an
   interim step).
2. MV: custom geometry return paths and formations, bonding, the ladder,
   EPR results, E-14 and E-15.
3. Library: Havells screen and armour columns for the MV cables.
4. E-16.

## Verification

- Unit tests against hand calculations: one section in the three limits,
  a two-substation ladder, TT with RA and RB, TN with RA in parallel.
- Coverage project with an MV cable chain, an overhead section and LV
  TN/TT boards, added to the baseline as new data.
- Regression baseline: changed L-G currents and rules results listed per
  project and approved before the baseline is updated.

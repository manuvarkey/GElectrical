# 0038. Earth-fault return path and earth potential rise (LV and MV)

- Status: Accepted (owner, 2026-12-08). Implementation step 1 (LV)
  implemented 2026-12-08, step 2 (MV) 2026-12-09 (see
  [Implementation](#implementation)); steps 3-4 not implemented.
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
`model/pandapower.py`, `rk0 + 3·r_grid`). (Replaced by the RA of
[ADR 0042](0042-earth-electrode-resistance-ra.md) on 2026-12-10.)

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
  *Update 2026-12-17:* not a separate rule; E-23 (ADR 0047 phase 3a)
  covers both cases from the earth connections (backlog E04).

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
   *Done 2026-12-17 (backlog E04):* armour return for the IS 7098-2
   cables (screens negligible, owner), screen resistance for the
   single-core screened cables.
4. E-16. *Covered by E-23 (2026-12-17).*

## Verification

- Unit tests against hand calculations: one section in the three limits,
  a two-substation ladder, TT with RA and RB, TN with RA in parallel.
- Coverage project with an MV cable chain, an overhead section and LV
  TN/TT boards, added to the baseline as new data.
- Regression baseline: changed L-G currents and rules results listed per
  project and approved before the baseline is updated.

## Implementation

*Current* (2026-12-09). Step 1 (LV), with the general model (no TN/TT
shortcut; owner, 2026-12-08), solved as one nodal network per LV zone
(owner, 2026-12-09; replaces the per-path ladder and its meshed fallback
of 2026-12-08).

- `gelectrical/model/returnpath.py`: Carson terms (R_e = ωμ₀/8,
  δ = 658.5·√(ρ/f)), `solve_zone` and `lg_corrections`.
- Zone: the LV nodes joined by lines and switching devices, bounded by
  transformers. Two-layer nodal network (phase and return layer, voltages
  against remote earth): a line with a metallic return couples both layers
  with its 2×2 impedance matrix [[Z_cc, Z_cs], [Z_cs, Z_ss]]; a line
  without a metallic return is a phase branch of its loop with earth return
  (its current returns through earth); switching devices join both layers;
  electrodes RE are shunts from the return layer to earth; each source
  joins its phase and return nodes (ideal source, source impedance stays
  with pandapower) and is earthed through RB. This is §3 for any topology:
  meshed networks and parallel sources need no reduction, and electrodes on
  all branches of the zone take part.
- Reference loop: pandapower keeps the stored line Z₀ (`r0g`, `x0g`). The
  reference network is the same zone without electrodes, each line one
  branch of its fault loop Z_m = (2·Z₁ + Z₀)/3 (metallic loop alone for
  lines with a metallic return, earth return without electrode resistance
  for lines without one). The correction is ΔZ₀ = 3·(Z_loop of the actual
  network − Z_loop of the reference network), both seen from the fault node
  with the sources shorted. One factorisation per zone and case serves all
  fault nodes. Without electrodes the correction is zero and results are
  unchanged.
- *IEC cable* (`LTCableIEC.return_path_section`): Z_ss from the stored
  metallic loop (2·Z₁ + Z₀)/3, Z_ss = Z_m − Z_cc + 2·Z_cs, so the model
  reproduces the stored loop without electrodes; Z_cs and Z_cc from Carson
  terms with the phase conductor GMR and an approximate phase-to-return
  distance (cores: r_ph + r_return + 2 mm; armour: 4-core bundle radius
  2.42·(r_ph + 1 mm) + 2 mm; external CPE beside the cable). Maximum case
  at 20 °C, minimum at the end temperature (factor 1 + 0.004·(T − 20), as
  pandapower). CPE *None*: no metallic return. Parallel circuits divide the
  section impedances (mutual coupling between them neglected; added in
  [ADR 0049](0049-parallel-circuits-share-the-earth-path.md) from a spacing input).
- Other lines until steps 2-3: *Line (Custom Geometry)* earth-return
  geometries and *Ground return* have no metallic return; its neutral and
  armour returns, library lines and bus trunking are a metallic return
  without conductor data: a phase branch of their fault loop with the
  return nodes of both ends joined.
- Sources: transformer LV terminals and earthed grids and generators
  (in service); static generators are not earth-fault sources. Electrodes
  are the busbar `r_grid`; the source electrode RB is the `r_grid` of the
  source busbar in parallel with the grid field `r_b` (0 = solidly
  earthed). A part of the return layer with no electrode (behind a line
  without metallic return) is earthed without resistance at its node
  nearest to a source (replaced by [ADR 0043](0043-earthing-inputs-and-earth-return-path.md)
  decision 6: no earth-fault current for a fault in such a part). A zone without a source, or one that cannot be
  solved, keeps 3·RA of the nearest electrode (logged).
- MV nodes (above 1 kV) keep 3·RA of the nearest electrode until step 2.
- New fields: grid `r_b` (*Source electrode resistance RB*), project
  setting *Earthing* → *Earth resistivity* (`soil_resistivity`, 100 Ω·m).
  Node result *L-G return path* where an electrode is on the path.
- Earth resistivity of lines (owner, 2026-12-08): every line class has
  `soil_resistivity` (*Earth resistivity*, default 0), shown only for
  underground lines (IEC cable methods D1/D2, type *Under Ground*,
  underground *Line (Custom Geometry)*; never bus trunking). When shown and
  not 0 it overrides the project value (`Line.soil_resistivity`). *Line
  (Custom Geometry)* used its own field before (default 100); overhead
  geometries now use the project value, and the element recalculates when
  the project settings change (`ProjectModel.refresh_element_settings`).
- Amended 2026-12-14 (owner): the field is shown and used on every line
  except bus trunking (`Line.has_own_earth_resistivity`). The earth return
  follows the soil along the route, overhead or underground alike, so the
  underground-only rule had no physical basis. It also broke files from
  version 1.1: *Line (Custom Geometry)* stored its own value (default 100)
  and used it for every geometry, while the rule above silently replaced it
  with the project value on overhead geometries. Those files now compute
  with their stored value again, as in version 1.1. No calculated value of
  the baseline projects moved (their overhead custom lines store 100, the
  project value); the field now shows in `model.json` and the report.
- Not in step 1: EPR and earth-current results, E-14 to E-16.
- Tests: `tests/engine/test_returnpath.py` (closed form of §2 and its three
  limits, TT with RA + RB, a two-electrode chain against a hand solution,
  parallel routes and parallel sources against equivalent radial zones,
  cable sections, MV unchanged),
  `tests/services/test_return_path_flow.py` (TN with RA within 1 % of no
  RA, TT and grid supply with RA + RB in series, through the full
  analysis).
- Result changes (validation log, 2026-12-08 and 2026-12-09): L-G
  currents at LV nodes with an electrode in the zone, in `cov_earthing`
  and `cov_multisheet` only.

### Step 2 (MV), 2026-12-09

*Current.*

- **Zones of all voltages:** `lg_corrections` solves every zone (nodes
  joined by lines and switching devices, bounded by transformers) with the
  two-layer nodal network of step 1; MV nodes no longer get 3·RA of the
  nearest electrode. A zone without a source, or one that cannot be solved,
  keeps 3·RA (logged). The source sits at its node (ideal source): a fault
  at the source busbar returns without earth current there.
- **Current split:** `solve_zone(..., split=True)` also returns the
  return-layer voltages of every electrode (and every source earthed
  through RB) for a unit fault current; `earth_potentials` scales them with
  the maximum L-G current: node results *EPR (L-G fault here)* (`epr_v`),
  *Earth current (L-G fault here)* (`i_e_ka`) and *EPR (L-G faults
  elsewhere, max)* (`epr_received_v`) at earthed nodes, IT zones excluded
  (no earth-fault current at the first fault).
- ***Line (Custom Geometry)*:**
  - *UG cable, 3 phase multicore with armour*: the armour return couples
    with earth (Carson terms, phase to armour distance the armour radius
    D2/2); *Ground return* stays an earth return.
  - New line types *UG cable, 1 core with screen, Trefoil* and *Flat*
    (appended to the list, stored values unchanged): axial spacing D, screen
    material, cross-section (`screen_cross_section`) and mean diameter
    (`screen_dia`), *Screen bonding* (`bonding`: both ends, single point,
    cross-bonded). X1 from the geometric mean distance (D, or 2^(1/3)·D
    flat); C from the core and screen radii with εr 2.5 (XLPE); screen
    circulating currents are not in R1. Both ends: the metallic loop of the
    faulted core and the three screens in parallel,
    Z_m = R_ph + R_screen/3 + jX(GMD core to screens), Z0 = 3·Z_m − 2·Z1,
    coupled with earth; CPE rating 3·k·S of the screens. Single point and
    cross-bonded: earth return (Z0 as *Ground return*), no CPE rating.
  - Coupled sections use `section_from_loop`, so they reproduce the stored
    loop without electrodes, as the IEC cable. Overhead neutral returns stay
    a metallic return without earth coupling.
- **Permissible touch voltage:** `gelectrical/database/standards/touch_voltage.json`,
  read by `core/standards.permissible_touch_voltage`: IS 3043:2026 Table 2
  (U_Tp without additional resistance, calculated per IS/IEC 61936-1 from
  IS/IEC 60479-1) at 0.1, 0.2, 0.5, 1 and 3 s, and 75 V at 10 s derived with
  the same inputs (IS/IEC 60479-1 Table 1 at 50 %, curve c2 of Figure 20
  at 50 mA, body factor 0.75, heart-current factor 1.0; owner, 2026-12-09).
  Log-log interpolation; the 0.1 s value below 0.1 s (conservative), the
  10 s value above 10 s. `tests/engine/test_standards.py` checks the 10 s
  point and the body currents behind Table 2 against IS/IEC 60479-1.
  The figure curves of IEC 61936-1 and IS 732 Fig. 28 are not transcribed.
- **E-14** (fail): MV busbars with `r_grid`: the larger of the own and the
  received EPR against U_Tp for the fault duration. EPR is the upper bound
  of the touch voltage (no touch voltage model). Fault duration: the
  longest upper-curve time of the nearest protective devices upstream of
  the busbar at the busbar's maximum L-G current; without a device the
  maximum disconnection time of the rules check; a current below the curves
  gives the long-duration limit.
- **E-15** (fail): transformers supplying a TN system whose HV terminal has
  an EPR result: Uf = RE·IE (the E-14 voltage of the HV node), or 0.5·RE·IE
  where the LV zone has electrodes besides the source (IS 732:2019 4.5.2.2.1,
  PEN earthed at several points), against the same U_Tp curve (IS 732
  Fig. 28 is taken from IEC 61936-1). HV and LV earthing are taken as
  interconnected (IS 732 4.5.2.2: the general method); the stress voltages
  U1, U2 of Table 5 are not checked.
- **Tests:** `tests/engine/test_returnpath.py` (split of one section
  against the closed form of §2, earth return only, earth potentials,
  custom underground sections reproduce the loop, screened cable Z1 and Z0
  against hand values, bonding), `tests/services/test_mv_earth_potential.py`
  (MV screened cable chain through the full analysis: I_E and EPR against
  the closed form, single-point bonding, E-14 and E-15 values).
- **Not in step 2:** the coverage project with an MV cable chain (new
  baseline data; with B01), library MV cables (step 3), E-16 (step 4).
- **Result changes** (validation log, 2026-12-09): new EPR results at the
  earthed nodes of `cov_earthing` and `cov_multisheet`; L-G currents and
  rules unchanged in all baseline projects (none has an MV electrode).

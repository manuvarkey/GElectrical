# 0056. Line data: temperature of R, armour return of the IS cables, defaults

- Status: Accepted (2026-12-18, owner: "proceed", with sane defaults
  instead of a warning for an unfilled generic line)
- Date: 2026-12-18
- Related: [ADR 0034](0034-calculation-corrections-c1-c4.md) (conductor
  resistance at 20 degC in the short circuit),
  [ADR 0038](0038-earth-fault-return-path-and-epr.md),
  [ADR 0047](0047-earth-networks.md) section 2e and *Library*, backlog E04

## Context

A check of a hand-entered 11 kV cable against the library cable
"3x185 A2XFY, 11kV" (IS 7098-2, aluminium, XLPE, steel strip armour) found
these faults in the line data:

1. **Armour return counted once, not three times.** The library R0g of the
   54 A2XFY rows (11, 22, 33 kV) was R1 + 1.1·R_armour
   (`source/line.ods`: `J + 1.1*138*(1+0.003*20)/(3.14*E*D)`). With the
   whole earth fault current in the armour, Z0 = Z1 + 3·Z_armour, which
   ADR 0047 and the custom geometry cable (`r_0 = r_ph + 3*r_ar`) already
   use. The fault loop resistance was about half its value, and the earth
   fault current about 1.6 to 1.8 times too high on long cables. That is
   not on the safe side for protection sensitivity, touch voltage or EPR.
2. **Armour rating with k = 62.** The 1 s rating of the armour used k = 62.
   Steel armour of an XLPE cable (80 to 200 degC, IEC 60364-5-54 Table
   A.54.4) has k = 46.55 (the code's own `conductor_k_value`), so the
   rating was 33 % high.
3. **R at 90 degC used as a 20 degC value.** The library gives R at 90 degC
   (AC), as catalogues do. The generic line took entered values as 20 degC
   values in the short circuit (IEC 60909-0 eq. 14), so the maximum
   three-phase current was about 5 % low on long cables. In the minimum
   case the temperature was applied twice.
4. **Library items left other fields at the element defaults.** Applying a
   library item set only its columns. An aluminium XLPE cable kept Copper,
   PVC, 70/160 degC and C0 = 0. The end temperature 160 degC changes the
   minimum short circuit.
5. **Custom geometry multicore cable: overhead capacitance.** Type 6
   (*UG cable - 3 phase multicore with armour*) used the overhead line
   formula 2πε0/ln(d1/r), without the insulation and the core screen. This
   gives 43 nF/km where the cable has about 230 to 260 nF/km. Its armour
   rating always used the PVC temperatures.
6. **Generic line placeholders.** A new generic line had R = X = R0 = X0 =
   0.1 Ohm/km, Iz 0.1 kA and 1 s ratings of 10 kA. Left as they were, they
   give R0g below R (a negative return conductor) and an earth fault
   current above the three-phase current.

## Decision

1. **Temperature of the R values (generic line).** The generic line gets
   the field `r_temp_degree` (*Temperature of R values*, degC). Load flow
   uses R, R0n and R0g as entered. The short circuit (`sc_resistances`) and
   every earth fault quantity built on it divide them by
   (B + T)/(B + 20), with B of the conductor material (IEC 60949,
   `conductors.json`). The return conductor part of R0g is converted with
   the phase conductor's B; the library values are made so that this gives
   the armour at 20 degC exactly. Other line types have no field and
   are unchanged.
2. **Library `line.csv`.**
   - A2XFY rows: R0n = R0g = R1 + 3·1.1·R_armour(20 degC)·(228 + 90)/(228 + 20).
     R_armour = 138/(π·D·t) Ohm/km (steel, 138 Ohm·mm²/km, strip
     thickness t at the mean diameter D, as before). The last factor makes
     the stored value a 90 degC value like R1, so that point 1 gives the
     armour at 20 degC. Armour rating 46.55·π·D·t. Both formulas are
     updated in `source/line.ods`.
   - New columns, so that an item sets them: `conductor_material`,
     `insulation_material`, `r_temp_degree`, `working_temp_degree`,
     `endtemp_degree`, `c0n_nf_per_km`, `c0g_nf_per_km`. A2XFY: Aluminium,
     XLPE/EPR, 90, 90, 250, C0 = C (each core is screened). NA2XS2Y and
     N2XS(FL)2Y (pandapower types, R at 20 degC): aluminium or copper,
     XLPE/EPR, 20, 90, 250, C0 = C. NAYY: Aluminium, PVC, 20, 70, 160,
     C0 = 0 (no core screens; the IT first fault then uses C). Overhead
     lines: Aluminium, Air, 20, 70, 200 (bare conductor, IEC 60364-5-54
     Table A.54.5), C0 = 0. These columns are in the CSV only; the `.ods`
     has no columns for them.
3. **Defaults of a new generic line** are the library cable 3x185 A2XFY,
   11 kV, in ground: Al, XLPE/EPR, R 0.211 at 90 degC, X 0.1, C = C0 = 260
   nF/km, R0n = R0g 3.5861, X0 0.3, 90/250 degC, Iz 0.275 kA, 17.39 kA and
   8.05 kA for 1 s, D 34.42 mm (armour connected at both ends). The element
   tooltip says so. No warning rule is added (owner).
4. **Stored files: migration, no new file version.** File versions step
   from release to release (owner, 2026-12-18): version 2 is the format of
   the next release, so this change joins its migration chain. Old files
   must load; their results stay the same where they were right and are
   corrected where they were wrong (owner). `migrations.migrate_line_data`
   runs on every file, from the stored values rather than the version
   (development builds saved version 2 files before and after it):
   - A generic line that lacks a field of point 1 or 3 gets the value it
     meant before (`LINE_V0_VALUES`): `r_temp_degree` 20 (its R values were
     used as 20 degC values), `return_distance_mm` 0 (no return distance
     known) and the earlier defaults. Its results do not change.
   - A generic line that still holds an A2XFY library cable exactly as the
     library gave it (designation, R1, R0n, R0g and armour rating all equal
     to the old library values, `A2XFY_CORRECTIONS`) gets the corrected
     R0n, R0g and armour rating, `r_temp_degree` 90, 90/250 degC, Al,
     XLPE/EPR and C0 = C. Its earth fault results change from wrong to
     right. A line whose values were edited keeps them.
   No element class handles old values itself.
5. **Custom geometry type 6.**
   - Capacitance per core between the conductor and its screen:
     εr·2πε0/ln(r_screen/r_conductor), with the *Screen mean diameter*
     field (now shown for type 6) and εr of the insulation from
     `conductors.json` (IEC 60287-1-1 Table 3: XLPE 2.5, PVC 8.0); 0 when
     the screen is not outside the conductor. This is the formula of types
     7 and 8.
   - The *Insulation* field is shown for type 6 (PVC or XLPE/EPR) and gives
     the armour temperatures of the armour rating. New custom lines are
     XLPE/EPR; stored lines keep their value (PVC in all files so far, so
     their rating does not change).

## Before and after

Constructed case: 2 km of the cable on an 11 kV grid, 250 MVA (max) and
150 MVA (min), R/X 0.1, Z0 = Z1, fault at the cable end. Pandapower
`calc_sc` with the line values the app sends, armour return only (the
return path model adds the earth in parallel, which lowers the loop a
little).

| Cable | 3ph max | 3ph min | L-G max | L-G min (kA) |
| --- | --- | --- | --- | --- |
| Library 3x185 A2XFY, before | 8.02 | 5.10 | 5.01 | 3.10 |
| Library 3x185 A2XFY, after | 8.48 | 5.16 | 3.03 | 1.50 |
| Custom geometry, same cable (unchanged) | 8.59 | 5.24 | 3.10 | 1.52 |
| New generic line, after (= library) | 8.48 | 5.16 | 3.03 | 1.50 |

Per km: library R0g 1.1415 → 3.5861 Ohm/km (2.797 at 20 degC); armour
rating 10.72 → 8.05 kA. The library cable and the custom geometry cable
now agree within 3 % (the remaining difference is X0 = 3·X of the library
against 0.13 Ohm/km from the geometry).

Custom geometry type 6, same cable, screen mean diameter 28.9 mm:
C 42.8 → 230 nF/km (XLPE). The armour rating of a new XLPE cable is
8.05 kA (PVC temperatures: 8.85 kA).

Old files with such a library line change in the same way when they are
opened (the migration of decision 4).

No baseline project uses an A2XFY cable or a type 6 custom line. The
generic line of `cov_radial_lv` stores no `r_temp_degree`; the migration
gives it 20, and its results do not move. Its stored model gains the field.

## Limits

- Steel armour is 1.1 × its DC resistance, as before. Under fault current
  steel strip armour has a higher AC resistance and an internal reactance,
  so the armour return stays somewhat optimistic.
- The type 6 capacitance uses the bare conductor diameter. IEC 60287-1-1
  uses the diameter over the conductor screen, so C comes out about 10 %
  low; entering that diameter gives the IEC value.
- Library X0 stays 3·X1 (a rule of thumb).
- The pandapower MV and HV rows still have no 1 s ratings and no D.
- Element text pasted from the clipboard of an older version is not
  migrated: a pasted generic line without `r_temp_degree` takes the new
  default (90 degC).

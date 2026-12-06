# Audit of calculations and technical data (2026-12-06)

Status: *current* (findings as of commit `805afb5`). No code was changed.

## 1. Scope and method

Reviewed against the standards cited in the code and the usual LV design
references:

| Area | Files | Reference standards |
| --- | --- | --- |
| Cable impedance, ampacity, derating, k factors | `elementmodel/line.py`, `database/cable_iec.csv` | IEC 60364-5-52:2009 (Annex B, C, E), IEC 60364-4-43, IEC 60364-5-54, IEC 60949, IEC 60228, IEC 60909-0/-2/-3 |
| Short circuit | `model/pandapower.py`, pandapower 3.5.6 | IEC 60909-0:2016 |
| Transformers, grid, generators, motors, loads | `elementmodel/transformer.py`, `grid.py`, `generator.py`, `load.py`, `database/*.csv` | IEC 60076-1/-5, IS 1180-1:2014, IEC 60909-0, IEC 60034-30-1 |
| Protective devices | `elementmodel/switch.py`, `model/protection.py`, `database/` | IEC 60898-1, IEC 60269-1/-2, IEC 60947-2/-4-1, IEC 61008/61009, IEC 60255-151, IEEE C37.112 |
| Compliance checks | `model/rulescheck.py`, `core/fields.py` | IEC 60364-4-41, -4-43, -5-52 §525/Annex G, -5-54 |

Method: static code and data review, plus three numerical checks run with
the project's pandapower 3.5.6 (scripts in the session scratchpad, results
quoted below). The regression baseline was **not** run, since nothing was
changed.

Most fixes below **change engineering results**. Under AGENTS.md rule 3
each needs an ADR, before/after values on `sample_files/` and
`tests/projects/`, and owner approval before it is merged.

## 2. Summary

| # | Severity | Finding | Direction of error |
| --- | --- | --- | --- |
| C1 | Fixed (ADR 0034) | Motor electrical input multiplies by efficiency instead of dividing | Load current and voltage drop too low by 30–55 % |
| C2 | Fixed (ADR 0034) | Motor rated current (damage curve) ignores η, cos φ and voltage; hard-coded 415 V, 3-phase formula also used for 1-phase motors | Motor protection checks wrong |
| C3 | Fixed (ADR 0034) | Short circuit uses cable R at operating temperature (70/90 °C) instead of 20 °C for Ik max, and pandapower then applies the end-temperature factor on top for Ik min | Ik max too low by about 10–18 % (non-conservative for breaking capacity); Ik min too low by about 16–21 % |
| C4 | Fixed (ADR 0034) | Soil thermal resistivity factor 0.15 instead of 1.5 (1 K·m/W, direct buried) | Ampacity cut to 10 % of correct value |
| H1 | Fixed (ADR 0035) | Method C grouping factors shifted by one row | "Single layer under ceiling" uses tray factors (non-conservative); "Bunched" uses single-layer factors (non-conservative) |
| H2 | High | Method D2 ampacity = 1.1 × D1 | Up to about 12 % too high for 1.5–4 mm² |
| H3 | Fixed (ADR 0035) | Rules check verifies cable thermal protection at the line's far-end fault level | Non-conservative: the largest let-through is for a fault at the line's origin |
| H4 | Fixed (ADR 0035) | Bus trunking "Isc (1 s)" is set to the peak rating Ipk; Ipk itself is never checked against the system peak current ip | CPE adiabatic check non-conservative; electrodynamic withstand not verified |
| H5 | Resolved | `c_min` for LV with 10 % tolerance: 1.00 in the L-G calculation (1988 value), 0.90 in pandapower's 3-phase calculation (2016) | The two fault types are inconsistent by 11 %; the code mixes editions |
| H6 | Fixed (ADR 0035) | Power networks are rebuilt without `f_hz` | 60 Hz projects use 50 Hz for κ and for capacitive susceptance |
| H7 | High | IS 1180 transformer data is re-referred to a 415 V base (uk × (433/415)²), which keeps the fault level but loses the 433 V no-load voltage | Voltage drop about 4.6 % pessimistic; fault currents correct to within 1 % |
| M1–M14 | Medium | See §3.3. Fixed (ADR 0035): M1, M8–M14. Not changed (owner): M2, M3, M5 | |
| L1–L8 | Low | See §3.4. Fixed (ADR 0035): L1, L2, L3, L5, L6, L8 | |

## 3. Findings

### 3.1 Critical

*C1–C4 fixed on 2026-12-06 in the working tree ([ADR 0034](../decisions/0034-calculation-corrections-c1-c4.md)). The regression baseline was updated with owner approval on 2026-12-06.*

**C1. Motor input power uses efficiency the wrong way.**
`gelectrical/elementmodel/load.py:328`, `:362`, `:435`.
`sn_kva = p_kw · η / cos φ`. The field is labelled *Mechanical rated power*,
so the electrical input is `P_in = P_mech / η` and
`S = P_mech / (η · cos φ)`. For the 0.37 kW IE1 motor in `motor.csv`
(η = 66.1 %, cos φ = 0.75) the app gives 0.33 kVA, the correct value is
0.75 kVA (−56 %). At η = 85 % the error is −28 %. This feeds power flow
(cable loading, voltage drop, transformer loading) and the short-circuit
sgen size (`sn_mva` at `:365` uses the same `p_mw`).
*Fix:* `p_in = p_kw / (η/100)`; `sn = p_in / cos φ`. The older generator
module class `Motor` (`generator.py:282`) has no efficiency at all.

**C2. Motor rated current in the damage curve.**
`load.py:332`, `:439`: `I_n = P_mech / (√3 · 415)`. The rated current is
`P_mech / (√3 · U · η · cos φ)` for 3-phase and `P_mech / (U · η · cos φ)` for
1-phase. With η·cos φ ≈ 0.7 the curve sits at about 70 % of the true current;
for 1-phase motors at 230 V the current is about 2.5 times too low. The
voltage should come from the connected bus, not a constant. "Motor
protection by upstream breaker" and "Motor inrush coordination" are
therefore evaluated against the wrong curve.

**C3. Temperature of cable resistance in short-circuit calculations.**
`line.py:713` stores `r_ohm_per_km` at the maximum operating temperature
(70 °C PVC, 90 °C XLPE), and `endtemp_degree` (160/250 °C) is passed to
pandapower. IEC 60909-0 §6.3 / Eq. (14) requires R at 20 °C for Ik max and
`R_L = [1 + 0.004 (θe − 20)] R_L20` for Ik min. pandapower applies the
end-temperature factor itself (`build_branch._end_temperature_correction_factor`),
so the min case is corrected twice. Numerical check: 1 MVA 11/0.415 kV,
uk 4.9 %, 500 MVA source, Cu XLPE 95 mm²:

| Length | Ik max IEC (R20) | Ik max app | Ik min IEC | Ik min app |
| --- | --- | --- | --- | --- |
| 50 m | 15.07 kA | 13.41 kA (−11 %) | 9.23 kA | 7.74 kA (−16 %) |
| 200 m | 5.33 kA | 4.38 kA (−18 %) | 2.82 kA | 2.23 kA (−21 %) |

Ik max errors are non-conservative for breaker breaking capacity (`Isc`
rule) and cable/CPE withstand. *Fix:* keep `r_ohm_per_km` at 20 °C (as
pandapower expects), set `temperature_degree_celsius` and `alpha`
(0.00393 Cu, 0.00403 Al) and run power flow with
`consider_line_temperature=True` so voltage drop still uses the operating
temperature. Applies to `LTCableIEC` and `LTCableCustom`; `line.csv`
values already look like 20 °C values.

**C4. Soil thermal resistivity correction factor typo.**
`line.py:460`: `[1.88, 1.62, 0.15, 1.28, 1.12, 1, 0.9]`. IEC 60364-5-52
Table B.52.16 (direct buried) gives 1.5 at 1 K·m/W. In addition, the
second value 1.62 belongs to 0.7 K·m/W, but the selection list at
`line.py:366` says 0.8. *Fix:* `[1.88, 1.62, 1.5, 1.28, 1.12, 1, 0.9]` and
list `[0.5, 0.7, 1, 1.5, 2, 2.5, 3]`; the duct factors
`[1.28, 1.20, 1.18, 1.1, 1.05, 1, 0.96]` are correct but have the same 0.7
label problem. Saved projects that stored 0.8 need a mapping on load.

### 3.2 High

*H1, H3, H4 and H6 fixed on 2026-12-06 on branch `fix/calculations-audit` ([ADR 0035](../decisions/0035-calculation-corrections-high-medium-low.md)). H7 fixed with L7 ([ADR 0036](../decisions/0036-transformer-system-voltage-and-voltage-drop.md)). H2 is open; ADR 0035 says why.*

**H1. Method C grouping factors are misaligned.** `line.py:437–439`.
The arrangements are `['Bunched', 'Single layer on wall, floor', 'Single
layer fixed directly under a wooden ceiling']` but map to
`df_c_1` (single layer on wall), `df_c_2` (under ceiling) and `df_c_3`
(perforated tray) from Table B.52.17. Bunched should use row 1
(`df_ab_1`: 1, 0.80, 0.70 …, with the 12/16/20 group sizes), and the other two
should use `df_c_1` and `df_c_2`. The ceiling case is currently
non-conservative (0.88 instead of 0.81 for two circuits).
All other factor tables checked (B.52.14, .15, .17 rows A/B, .18, .19,
.20) match the standard.

**H2. Method D2 is approximated as 1.1 × D1.** `line.py:381, 390, 399, 408`.
IEC 60364-5-52:2009 tabulates D2 separately (Tables B.52.2–B.52.5; Annex C
gives coefficients only up to D1). The ratio is not constant: for Cu PVC 2
loaded conductors, D2/D1 is 1.00 at 1.5 mm², 0.97 at 2.5 mm² and about
1.1 at 25 mm² and above. *Fix:* tabulate D2 from B.52.2–B.52.5 directly
(and ideally all methods, using Annex C only for interpolation).

**H3. Cable thermal protection is checked at the far-end fault level.**
`rulescheck.py:112–116` uses `downstream_node` Ik max as `i_max`, and the CPE
rule (`:121`) does the same. IEC 60364-4-43 §434 requires withstand for a
fault at any point. The largest current, and usually the largest I²t, is
at the origin of the cable (upstream node). For the CPE adiabatic check,
IEC 60364-5-54 §543.1.2 also requires a check at minimum fault current, where
the clearing time is longest (especially with fuses). *Fix:* use the
upstream node for Ik max and check both ends (max and min).

**H4. Bus trunking short-circuit ratings.** `line.py:1316–1331`.
IEC 61439-1 §5.3 and IEC 61439-6 define two separate withstand ratings
for a busbar trunking system:

| Rating | What it limits | Value type | Compare with |
| --- | --- | --- | --- |
| Icw, rated short-time withstand current | Thermal damage | rms, for a stated time (usually 1 s); I²t = Icw²·t | Let-through I²t of the protective device |
| Ipk, rated peak withstand current | Electrodynamic (mechanical) damage | Instantaneous peak; Ipk ≥ n·Icw, IEC 61439-1 Table 7 (n = 1.7 for 5–10 kA, 2.0 for 10–20 kA, 2.1 for 20–50 kA) | System peak current ip = κ·√2·Ik″, or the device's cut-off current when it is current-limiting |

Ipk is a damage limit, but it is a mechanical limit on a peak value. It
cannot stand in for a 1 s rms rating. The Legrand data follows the
standard ratio (160 A: Icw 9 kA, Ipk 15 kA, n = 1.67; 250 A: 15/30 kA, n = 2.0).

What the code does:
- `phase_sc_current_rating` and `cpe_sc_current_rating` (labelled
  *Isc (1 s)*) are set to `i_pk` (`:1316–1317`). The only consumer is the
  rule "CPE conductor sized for fault current" (`rulescheck.py:125`).
  It compares let-through energy against Ipk²·1 s instead of Icw²·1 s,
  which is optimistic by (Ipk/Icw)² ≈ 2.8–4.4.
- The damage curve uses `i_cw` correctly (`:1326–1331`). `i_pk` is computed
  at `:1327` but never used, and no rule compares Ipk with ip. The node
  results already contain ip (`ipss_ka_3ph_max`), so the check is cheap to add.
- The PE path gets the phase rating. IEC 61439-6 has the manufacturer
  declare the protective circuit's short-time rating separately, and it is
  often lower than the phase rating.

*Fix:* set the 1 s ratings from `i_cw`, and add an optional `i_cw_pe` field
(default `i_cw`) for the CPE rule. Add a rule "ip at the trunking origin
≤ Ipk", or ≤ the declared conditional rating Icc when a current-limiting
device protects the trunking (IEC 61439-6). Keeping the damage curve
vertical at Icw below 1 s is conservative (it ignores the thermal margin
below 1 s) and is acceptable.

**H5. LV `c_min`.** `pandapower.py:1696–1701`.

*Resolved 2026-12-06 ([ADR 0033](../decisions/0033-iec60909-voltage-factors.md)): the owner chose
pandapower's factors (IEC 60909-0:2016). The line-to-ground calculation now
uses `voltage_factors()`, which matches pandapower.*
The LV voltage factor has changed between editions of IEC 60909:

| Edition | Basis of the LV row | c_max | c_min |
| --- | --- | --- | --- |
| IEC 909:1988 Table I (owner's copy; IS 13234:1992 is based on this edition) | By voltage: 230/400 V; other LV voltages (for example 415 V) | 1.00; 1.05 | 0.95; 1.00 |
| IEC 60909-0:2001 Table 1 (from memory, not checked) | By tolerance: +6 %; +10 % | 1.05; 1.10 | 0.95; 0.95 |
| IEC 60909-0:2016 Table 1 (as implemented by pandapower; text not checked) | By tolerance: +6 %; +10 % | 1.05; 1.10 | 0.95; 0.90 |

The code mixes these editions:
- The L-G recalculation selects by tolerance (2001/2016 style) but returns
  c_min = 1.00 for 10 %, which matches the 1988 "other voltages" value.
  It returns 0.95 for 6 %.
- pandapower's 3-phase calculation (`build_bus._add_c_to_ppc`) follows
  2016: 0.95 for 6 % and 0.90 for 10 %.
- No combination reproduces the 1988 table, where the choice depends on
  the nominal voltage. Under 1988, a 415 V system is an "other voltage", so
  c_max = 1.05 and c_min = 1.00 regardless of tolerance.

At the default 6 %, both calculations use 1.05 / 0.95. For a 415 V system
that is the current-edition value, and it is more conservative for Ik min
than the 1988 value of 1.00. At 10 %, the 3-phase and L-G minimums differ by
11 %.

With the default 6 % (the IS 12360 tolerance is ±6 %), all three agree at
0.95. *Fix:* follow one edition, the current IEC 60909-0:2016, and state it in
the report. Compute c_max and c_min once and use them in both the L-G
formula and the 3-phase result. Optionally, expose c_max and c_min as
project settings (default from the edition) for projects that must follow
IS 13234:1992 or a utility's practice. pandapower accepts only
6 or 10 for `lv_tol_percent`, so a custom c_min needs a small wrapper or a
scaling of the 3-phase min result.

*How a low supply voltage enters the fault current used for tripping.*
IEC 60909 does not use the actual operating voltage, tap positions or
load flow. The fault is fed by an equivalent source c·Un/√3 at the fault
location, and c_min covers the low end of the supply voltage. The other
minimum conditions are: minimum source (`s_sc_min_mva`, used), motors
neglected (done by pandapower), and conductors at the end-of-fault
temperature (done twice, see C3). The disconnection rules use
min(Ik3 min, Ik1 min) at the far-end node, which matches the
CLC/TR 50480 method for IEC 60364-4-41 §411.4.4 (Zs·Ia ≤ U0 with c_min).
The fault resistance (`r_fault_ohm`, default 0) is applied to both max and
min. A non-zero arc resistance should apply to the min case only.

**H6. Network frequency is lost.** `pandapower.py:91, 95, 99` call
`pp.create_empty_network()` without `f_hz`, although `__init__` receives
it. On 60 Hz projects the peak factor κ (method C uses f_c/f) and line
capacitive susceptance use 50 Hz. Line reactances are entered in Ω, so
they are not affected. *Fix:* `pp.create_empty_network(f_hz=self.f_hz)`.

**H7. IS 1180 transformer data: 433 V rating on a 415 V system.**
`database/transformer.csv`. *Corrected after review: the first version
of this report called the uk values the +9 % tolerance value. That was wrong.*

IS 1180-1 transformers have a rated LV voltage of 433 V (no load). The
system nominal voltage is 415 V (IS 12360). The library stores
`vn_lv_kv = 0.415` and uk = 4.9 / 5.44 / 6.8 %. Those are the IS 1180
values 4.5 / 5 / 6.25 % multiplied by (433/415)² = 1.0886. So the data
has been re-referred to a 415 V base. The ohmic impedance seen from the LV
side, uk·U²/S, is the same as the nameplate value. `vkr` was left on the
433 V base: it reproduces the IS 1180 losses, for example 100 kVA Level 1
gives 520 W at 50 % and 1800 W at 100 % load. So R and X are not on the same base.

*Correct procedure* (IEC 60076-1 §3.7.1, IEC 60909-0 §6.3.3):
1. Enter the transformer with its nameplate rated voltages,
   `vn_hv_kv = 11`, `vn_lv_kv = 0.433`. Enter uk and ukr as given on the
   nameplate or in IS 1180. These percentages are on the transformer's own
   rated voltage and power.
2. Keep the buses at the system nominal voltage, `vn_kv = 0.415`.
   pandapower treats the difference as an off-nominal ratio. In power flow
   this gives the 433 V no-load voltage and the correct loaded voltage.
3. In short circuit, IEC 60909 computes Z_T = (ukr/100)·U_rT²/S_rT with the
   rated voltage of the transformer side (433 V). It applies K_T, and uses
   c·Un with the system Un (415 V) at the fault location. pandapower
   does this when the transformer has its rated voltages and the bus has the
   system voltage.
4. Do not re-refer uk to 415 V. If you must re-refer (for example in a tool
   without off-nominal ratios), scale **both** uk and ukr by
   (U_rT/Un)², and accept that the no-load voltage boost is lost.

Numerical check: 1 MVA, Level 1, Pfe 1 kW, 500 MVA source, 0.8 MW + 0.6 Mvar load:

| Model | No-load V | Full-load V | Ik3 max | Ik3 min | Ik1 max | Ik1 min |
| --- | --- | --- | --- | --- | --- | --- |
| A. 11/0.433 kV, uk 4.5 % (correct) | 433 V | 418 V | 29.22 kA | 22.08 kA | 29.69 kA | 23.51 kA |
| B. 11/0.415 kV, uk 4.9 % (library now) | 415 V | 399 V | 29.39 kA | 22.41 kA | 29.83 kA | 23.75 kA |
| C. 11/0.415 kV, uk 4.5 % (not re-referred) | 415 V | 400 V | 31.81 kA | 24.04 kA | 32.33 kA | 25.59 kA |

So the library (B) gets fault currents within about 1.5 % of the correct
model. The real error is the voltage, which is about 19 V (4.6 %) low,
against a 5 % voltage-drop limit. Model C, the obvious alternative, would
overstate the fault level by 9 %.

Switching to model A needs L7 fixed at the same time. With a 433 V
secondary, `delv_perc_max` measured against 415 V nominal shows a negative
"drop" near the transformer. The voltage-drop rule would then credit the
boost, whereas IEC 60364-5-52 §525 measures from the origin of the
installation. Old projects keep their stored values (library values are
copied into the element on selection), so changing the library affects only new
insertions.

Also, `shift_degree = 30` for *Dyn* is Dyn1. Dyn11 is 330° (−30°) in pandapower's
convention. Only phase angles are affected.

### 3.3 Medium

*M1 and M8–M14 fixed ([ADR 0035](../decisions/0035-calculation-corrections-high-medium-low.md)). M2 is conservative and left as is; M3 and M5 are not changed (owner, 2026-12-06); M4 is open; M6 is deferred until the other open findings are solved, because it needs planning and UI changes; M7 is deferred for future review together with short-circuit selectivity (owner, 2026-12-06; ADR 0035, *Not done*).*

- **M1. Armour k factor.** `line.py:894, 906`: armour uses initial
  temperature = conductor operating temperature and final = insulation
  limit (160/250 °C). IEC 60364-5-54 Table A.54.4 (metal covering, e.g.
  armour) uses 60/80 °C initial and 200 °C final: k(steel) = 51 (PVC), 46
  (XLPE). The code gives about 42 (PVC, conservative) and 52 (XLPE,
  non-conservative by 12 %).
- **M2. Adiabatic curve beyond 5 s.** `line.py:235`: the damage curve
  extends k²S² to 10 s. IEC 60364-4-43 §434.5.2 limits the adiabatic
  equation to 5 s.
- **M3. Motors as current sources.** Motors are pandapower `sgen` with
  `type='motor'`. pandapower treats these as current sources, so `rx` is
  ignored and the peak contribution uses κ = 1. IEC 60909-0 §6.8 models
  asynchronous motors as impedances with κ_M ≈ 1.3 for LV groups (R/X =
  0.42). Check: a 0.625 MVA motor group adds 6.1 kA to Ik″ (correct) but
  only 8.6 kA to ip instead of about 11.2 kA. *Fix:* use `pp.create_motor`
  (impedance model, `lrc_pu`, `rx`). Ik min correctly excludes motors.
- **M4. Neutral and PE zero-sequence reactance.** `line.py:719, 735, 746`:
  `X0 = 4·X1` (neutral or additional core) is an unreferenced assumption.
  For multicore cables, X0 is typically 2.5–4 × X1 depending on
  construction. Expose it, or derive it from geometry as in
  IEC 60909-2 (and cite the source).
- **M5. Breaker making capacity not checked.** Only `Isc ≥ Ik″` is
  verified (`rulescheck.py:151`). Add `Icm ≥ ip` (IEC 60947-2 §4.3.5.1),
  plus an option to check Ics instead of Icu.
- **M6. Single disconnection time.** `core/fields.py:370` has one
  `max_disc_time` (default 5 s). IEC 60364-4-41 Table 41.1 requires
  0.4 s (TN, 230 V) for final circuits ≤ 63 A with sockets / ≤ 32 A fixed,
  and 5 s for distribution circuits. TT values are shorter (0.2 s).
  Classify circuits or make the limit a per-element field.
- **M7. MCB conventional time.** `switch.py:710`: `T_conv = 1e5 s` for both
  curves. IEC 60898-1 Table 7: 1.45 In must trip within 1 h (In ≤ 63 A) or
  2 h. The upper curve at 1e5 s makes the overload part of
  "Line protection" more lenient than the standard. The lower band
  (`kl = 4`) gives 0.73 s at 2.55 In, while the standard minimum is 1 s.
- **M8. gG gate data, 500 A.** `switch.py:450`: `[1780, 3800, 4500, 8060]`
  copies the 400 A values at 0.1 s. IEC 60269-1 gives 6000 / 10600 A.
  Gates for 2–10 A are not in IEC 60269-1; state their source. All other
  gates, conventional currents and times, and pre-arcing I²t values check out.
- **M9. Database outlier.** `database/cable_iec.csv:138`: *3x4 2XWY*
  armour area 213 mm² (3x6 is 51 mm², 3x95 is 147 mm²). This is probably a typo,
  and it overstates the armour CPE rating and understates loop impedance.
- **M10. Transformer element defaults.** `transformer.py:57, 66`: the 1 MVA
  default has Pfe = 30 kW (typical 1–1.7 kW) and ukr = 0.5 % (typical
  about 1 %). Pfe = 30 kW gives a large no-load loss and loading error when the
  user does not pick a library item. The 3-winding default has the same Pfe.
- **M11. Generator Rdss default 0.** `generator.py:56`. IEC 60909-0 §6.6.1
  uses fictitious R_Gf = 0.15 X″d for LV generators and 0.05/0.07 X″d
  for HV. R = 0 gives κ = 2. This is conservative, but the default should follow
  the standard.
- **M12. Harmonic derating on single-phase circuits.** `line.py:821–870`
  applies the Annex E 3rd-harmonic factors also to `type_of_cable = '1ph'`.
  Annex E covers only 4/5-core cables with balanced 3-phase loads. In
  1-phase circuits the neutral carries phase current anyway.

- **M13. Temperature coefficient.** `line.py` (`impedances`): resistance at
  temperature T is `ρ20 (1 + (T − 20)/B)`. With B the inferred-zero
  temperature (234.5 °C Cu, 228 °C Al), the correct factor is
  `(B + T)/(B + 20)`, i.e. α20 = 1/(B + 20) = 0.00393 for Cu. The power-flow
  resistance is about 1.4 % high at 70 °C and 2.3 % at 90 °C (conservative).
  Found while fixing C3.
- **M14. Custom UG armoured cable zero sequence.** `line.py`
  (`LTCableCustom`, laying type 6): `r_ar` already includes `r_ph + 3·R_armour`,
  and then `r_0 = r_ph + 3·r_ar` = 4 R_ph + 9 R_armour. It should be
  `r_ph + 3·R_armour`. The ground-fault current through the armour is
  underestimated. Found while fixing C3.

### 3.4 Low

*L1, L2, L3, L5 (normal conditions, 200 °C; owner decision), L6 and L8 fixed ([ADR 0035](../decisions/0035-calculation-corrections-high-medium-low.md)). L7 fixed with H7 ([ADR 0036](../decisions/0036-transformer-system-voltage-and-voltage-drop.md)). L4 is open.*

- **L1.** `line.py:166`: `line_type` reads `r_ohm_per_km` instead of
  `type`, so every line is passed as `'cs'`. This is informational in
  pandapower today.
- **L2.** `line.py:566`: the ground temperature selection list stays on the
  PVC range (to 60 °C) when the insulation is XLPE (table goes to 80 °C).
- **L3.** PVC final temperature for cross sections over 300 mm² should be 140 °C
  (IEC 60364-4-43 Table 43A). It is latent now because the list stops at 300 mm².
- **L4.** `LTCableCustom` type 6 (UG armoured cable) uses the overhead
  line capacitance formula (εr = 1, no screen). This understates C by
  roughly 3–10 times. It matters only for MV charging current.
- **L5.** `LTCableCustom` uses Tf = 250 °C for bare OH conductors.
  IEC 60364-5-54 Table A.54.5 uses 200 °C for bare Cu/Al conductors (150 °C
  where fire risk exists).
- **L6.** `busbar.py:58`: `r_grid` (earthing resistance) has no unit (Ω).
- **L7.** `delv_perc_max` is the deviation from nominal voltage
  (`100 − vm_pu·100`), not the drop from the origin of the installation as in
  IEC 60364-5-52 §525. With a 1.05 pu source or tap changes this can be
  negative. Document it, or compute it against the origin bus.
- **L8.** IEEE curves apply `TD/7` (`protection.py:322–326`). This is the
  legacy electromechanical-dial convention. Label the field as TD (not TMS)
  so users enter matching values.

### 3.5 Verified correct

- IEC 60949 adiabatic k: Cu PVC 115, Cu XLPE 143, Al PVC 76, steel K = 78
  (formula at `line.py:221`).
- Ambient and ground temperature factors B.52.14 and B.52.15, grouping factors
  B.52.17 (rows A/B), B.52.18, B.52.19 and B.52.20 (all tray and ladder rows).
- Annex C ampacity coefficients for A1–E, spot-checked against Table B.52.2.
- Annex E harmonic thresholds (15 / 33 / 45 %) and the neutral-based sizing.
- External CPE initial temperature from ambient (Table A.54.2) and core CPE
  from the operating temperature (Table A.54.3).
- IEC 60909-2/-3 earth-return terms: δ = 1.851/√(ωμ0/ρ), R′ = ωμ0/8,
  overhead line X1/X0 and GMD formulas.
- L-G fault: |2Z1 + Z0| with 3R_E and the fault resistance. This matches pandapower
  exactly (checked numerically with and without R_f).
- Transformer correction factor K_T and the generator K_G are applied by pandapower.
- IEC 60255-151 and IEEE C37.112 curve constants. IEC 60898 B/C/D magnetic
  bands. IEC 61008 type S timing.
- IS 1180 Level 1/2 losses are consistent with the total-loss limits at 50 %
  and 100 % load.

## 4. Gaps (not modelled)

1. **Earthing systems.** There is no explicit TN-S / TN-C-S / TT / IT choice.
   TT needs R_A·I_Δn ≤ 50 V and RCD disconnection (§411.5). IT needs a
   first-fault and second-fault analysis. `r_grid` is only a proxy.
2. **Cable methods F and G** (single-core in free air, trefoil and flat)
   and sizes 400–630 mm² are missing. These are common for LV feeders over 300 A.
3. **AC resistance** (skin and proximity effect, IEC 60287-1-1) is not
   included. It is about 2–8 % for 185–300 mm².
4. **Thermal equivalent current I_th** (IEC 60909-0 §10) and the DC
   component are not computed. They are needed for equipment Icw and busbar checks.
5. **Busbar ratings** (`In`, `Isc`) and bus trunking ampacity are not checked by
   any rule. There is no In ≥ I_B check and no busbar loading check.
6. **Transformer protection**: there is no Dyn ground-fault shift (0.577 factor
   seen on HV for LV L-G faults), and no IEEE C57.109 through-fault categories.
7. **Three-winding transformers** have no zero-sequence data (vk0,
   vector group). They cannot take part in L-G calculations.
8. **Neutral conductor**: the 3-phase power flow is 3-wire. There is no neutral
   current or neutral-earth voltage, and no neutral overload check (§431.2.3).
9. **Energy-based selectivity**: coordination is time-current only. Current-limiting
   breakers and fuses need let-through I²t / Ip tables (IEC 60947-2
   Annex A). The CPE check below 10 ms should use let-through I²t
   (§434.5.2 note).
10. **Arc flash** (IEEE 1584-2018), **motor starting voltage dip**,
    **capacitor/harmonic studies** and **cable voltage drop for motor
    starting** are not available.
11. **Voltage drop limits** are a single value. Annex G distinguishes lighting
    (3 % / 6 %) from other uses (5 % / 8 %), and public from private supply.
12. **Nominal voltage**: the bus default is 0.415 kV (`pandapower.py:110`).
    IEC 60038 is 400/230 V. This is fine for IS 12360 projects, but it should be a
    project setting because c·Un scales the fault current.

## 5. Suggested improvements

1. **Fix the critical and high findings first** (C1–C4, H1–H7). Do it as one
   ADR "Calculation corrections 2026-12" with before/after tables from
   the regression baseline, and approve the baseline changes per item.
2. **Make the data traceable.** Move the derating and ampacity tables out of
   `line.py` into versioned data files (`database/iec60364_5_52/*.json`),
   each with a table number and edition. Add unit tests that compare
   selected cells to the published table values. C4, H1, M8 and M9 would all
   have been caught by such tests.
3. **Add a standards conformance test suite** (`tests/engine/test_standards.py`):
   - IEC TR 60909-4 worked examples (LV network, Ik″, ip, Ik1) against
     pandapower through the GElectrical model;
   - IEC 60364-5-52 Table B.52.x spot values for every method;
   - k-factor tables A.54.2–A.54.5;
   - IEC 60269-1 gates for each gG rating.
4. **Use the standard SC temperature handling**: R20 in the model,
   operating temperature only for power flow (`consider_line_temperature`).
5. **Model motors with `pp.create_motor`** (impedance model, IEC 60909 §6.8)
   and use the motor's own voltage for its rated current.
6. **Extend the rules check**: I_B ≤ I_n ≤ I_z, Icm ≥ ip, busbar loading
   and Icw ≥ I_th, both-end adiabatic checks, per-circuit disconnection times
   by earthing system, and RCD rules for TT.
7. **Report the assumptions** (c factors, temperatures, X0/X1 assumptions,
   derating factors used) in the report appendix, so a checker can
   reproduce results by hand.
8. **Validate defaults**: realistic transformer defaults, generator R per
   IEC 60909, and warnings when a user value lies outside the standard ranges
   (for example uk below the IEC 60076-5 minimum).

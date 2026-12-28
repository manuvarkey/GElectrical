# Pending work backlog

Navigation: [documentation index](README.md) · [roadmap](roadmap.md)
· [decisions](decisions/README.md) · [calculations audit](audits/2026-12-06-calculations-audit.md)

*Current* as of 2026-12-23. This page lists pending work, each item sized for a
separate implementation pass (its own branch, and an ADR where noted). An
item here does not authorize implementation: start one when the owner asks
for it. Engineering result changes follow
[regression baseline §6](migration/regression-baseline.md#6-intentional-changes)
(before/after values, owner approval).

Update this page when an item starts, finishes or changes scope; record the
evidence in the [validation log](migration/validation.md).

## Suggested order

Done and merged to `master`: S01–S06, B01, E01–E07 (E07 except its *Also open* items), Q01, Q02,
C01, C02, C05, C10, C14, C15, C18, C20, C22–C24, C25 (option A), C26, C28–C30, C34.

The earthing module is wrapped up (2026-12-17): ADR 0047 phases 1–3 done,
phase 4 dropped; every earthing rule E-01 to E-27 is in the baseline
(regression baseline §7.3). Earthing items still open, none started:

| Item | What | Priority |
| --- | --- | --- |
| E07 *Also open* | Separate body earth RE of a generator; RE of a three-winding transformer at its HV node (with C07) | Normal |
| E08 | Earthing calculation module: two-layer soil, upstreaming | Built; follow-up open |
| C07 | Three-winding transformer zero sequence | Normal |
| C17 | Neutral impedance of three-winding transformers (generators: ADR 0084) | Normal |
| C19 | Earth faults in isolated and impedance-earthed systems (C0 in pandapower) | Normal, ADR needed |
| C21 | HV share of an LV earth fault through two transformer stages: chart marker only | Low |
| C71 | Selectivity for an L-L fault across a Dyn transformer | Low |
| C73 | Earth fault curve used for an L-L Ik min in the same circuit | Low |
| C25 option B | Separate neutral as a layer of the return path model ([ADR 0086](decisions/0086-multiphase-zone-solver.md) stage 3) | **Built 2026-12-27**, values approved by the owner |
| C31 | Own loop impedance per source in multi-source zones ([ADR 0086](decisions/0086-multiphase-zone-solver.md) D3, stage 3) | **Built 2026-12-27**, values approved by the owner |
| C33 | Overhead earth wire earthed at every tower | Low |

1. C07 three-winding transformer zero sequence (also E07 *Also open*).
2. C19 isolated and impedance-earthed systems.
3. E08 follow-up: two-layer soil.
4. C03 Selectivity.
5. R01–R04 Manual, release notes and distribution, once the application has
   stabilised (owner, 2026-12-01).

## S. Earthing code structure (owner, 2026-12-10)

Follow-up of the 2026-12-09 refactor (earthing rules split into
`model/earthingrules.py`, generic graph queries in `NetworkModel`,
`zonesolver` `solve_zone` in steps, comment style in `AGENTS.md`). Owner
approved all items on 2026-12-10, including S06, which changes results.
In priority order:

### S01 Earthing rules as expression rules

- **Status:** done 2026-12-10 on `feat/earthing-systems`; baseline capture
  byte-identical before and after.
- **Scope:** an `EarthingView` per element in the rule expression context
  (`g`), registered in `RULES_POLICY`, with values computed by the check
  functions in `earthingrules.py`; rules E-01 to E-18 as entries of the rule
  table; a `WARNING_RULES` caption set for the warning level; the
  disconnection rules skip IT second-fault circuits in their match
  expression (removes `_discard` and the separate merge).
- **Results:** unchanged (before/after capture).

### S02 Return path zones from `NetworkModel`

- **Status:** done 2026-12-10 on `feat/earthing-systems`; baseline capture
  byte-identical before and after.
- **Scope:** `zonesolver.earth_zones` built on `NetworkModel.zones` and the
  graph edges instead of its own pass over the elements. The graph keeps one
  edge per node pair, as for every other topology query; parallel circuits
  use the `parallel` field.
- **Results:** unchanged on the test projects (none has two elements on one
  node pair).

### S03 One step for the short-circuit earthing results

- **Status:** done 2026-12-10 on `feat/earthing-systems`; baseline capture
  byte-identical before and after.
- **Scope:** replace the `ProjectModel.run_*` → `PandaPowerModel.run_*` →
  `zonesolver` → `EarthingModel` round trip of the earth potential rise and
  the IT second fault with one `EarthingModel` method that reads the L-G
  results of the power model and writes the node results.
- **Results:** unchanged.

### S04 Grid and generator anchors at their own node

- **Status:** done 2026-12-10 on `feat/earthing-systems`; baseline capture
  byte-identical before and after.
- **Scope:** `EarthingModel.anchors` uses the grid or generator node
  instead of the graph terminal node, as transformers and `zonesolver` do.
- **Results:** unchanged (an IT zone without busbars stays not verifiable).

### S05 Fault protection model of a device

- **Status:** done 2026-12-10 on `feat/earthing-systems`; baseline capture
  byte-identical before and after.
- **Scope:** one element attribute (earth-fault curve, else the line curve)
  used by the disconnection and CPE rule expressions and by
  `earthing.device_model`, instead of repeating the choice in each
  expression.
- **Results:** unchanged.

### S06 One definition of the electrode resistance RA

- **Status:** done 2026-12-10 on `feat/earthing-systems`
  ([ADR 0042](decisions/0042-earth-electrode-resistance-ra.md)); only the
  per-node RA of `topology.json` moved on the test projects (baseline update
  with B01).
- **Scope:** `NetworkModel.gnode_res_mapping` (nearest busbar electrode by
  path search) and `NetworkModel.node_electrodes` (electrode at the node)
  give different RA. Settle one definition for E-08, the IT first fault and
  the simple 3*RA correction.
- **ADR:** required (result change), with before/after values.
- **Results:** change; owner approved 2026-12-10.

## B. Current branch

### B01 Close `feat/earthing-systems`

- **Status:** done 2026-12-10 (baseline re-captured with owner approval,
  Python tests, `npm run check`, e2e, page order test); merged to `master`
  (PR #46).
- **Scope:** re-capture the regression baseline for the *Earthing* settings
  page move (deferred by the owner until the open fixes are in); restore
  drawings, `status.json` and `environment.json` after the capture as in the
  earlier ADR 0037 baseline update; run `npm run check` and `npm run e2e`
  (not run on this branch); check the project settings page order in the
  desktop app (`serde_json` `preserve_order`); merge to `master`.
- **Source:** [validation log](migration/validation.md), 2026-12-08 entries.
- **Owner:** approval of the baseline changes.

## E. Earthing follow-up (ADRs accepted 2026-12-08)

### E01 Neutral current and overload rule

- **Status:** implemented 2026-12-08 on `feat/earthing-systems`; baseline
  updated 2026-12-10 (B01).
- **ADR:** [0040](decisions/0040-neutral-current-and-overload.md).
- **Scope:** read `res_line_3ph.i_n_ka` (and from/to values) into the line
  results of the asymmetric power flow, with diversity and time series
  (maximum); rule I_N (power flow plus 3rd-harmonic current) ≤ neutral
  rating, fail.
- **Results:** new results and rules entries only.
- **Size:** small.

### E02 Earth-fault return path, LV

- **Status:** implemented 2026-12-08 on `feat/earthing-systems` (radial
  return-path model, no TN/TT shortcut); baseline updated 2026-12-10 (B01).
- **ADR:** [0038](decisions/0038-earth-fault-return-path-and-epr.md),
  implementation step 1.
- **Scope:** Z_cs and Z_ss with earth terms for the IEC cable return paths
  (CPE core, armour, external CPE, armour with external CPE); RB on sources
  (`r_b` on the grid element, source busbar `r_grid`); return-path solve
  replacing `3·r_grid` in the L-G post-processing; project soil resistivity on
  the *Earthing* page. The TN/TT shortcut is allowed as an interim step.
- **Results:** L-G minimum currents and disconnection checks where `r_grid`
  is set on TN busbars.
- **Related:** C02 (X0 = 4·X1) affects the PE loop values.
- **Size:** medium.

### E03 Earth-fault return path, MV ladder and EPR

- **Status:** implemented 2026-12-09 on `feat/earthing-systems` (MV zones in
  the nodal network, screened single core formations, EPR, E-14, E-15 with
  IS 3043:2026 Table 2); baseline updated 2026-12-10 (B01). Coverage
  project with an MV chain added 2026-12-17 (`cov_earth_cases`, Q06).
- **ADR:** 0038, implementation step 2.
- **Scope:** *Line (Custom Geometry)*: underground 3-core with armour in
  parallel with earth, single-core trefoil and flat formations with screens,
  bonding field; ladder network of earth grids (ΔZ₀ at each MV bus, fault
  current and split in one solve); EPR results; E-14 (IEC 61936-1 touch
  voltage curves, values transcribed citing the edition) and E-15
  (IEC 60364-4-44 §442), fail; reduction of meshed zones documented, with a
  warning where it is not possible.
- **Results:** MV L-G currents, new EPR results.
- **Size:** large.

### E04 MV cable screen data

- **Status:** done 2026-12-17. (1) IS 7098-2 three-core cables (A2XFY,
  11/22/33 kV): the steel armour stays the return conductor (owner: the
  copper tape screens of Indian standard cables are negligible); the
  Havells catalogue 2018 publishes no screen data either. Their R0g and D
  are from C28 (ADR 0047 section 2e). (2) Single-core cables with a copper
  wire screen (pandapower types NA2XS2Y RM/25 and N2XS(FL)2Y RM/35): R0g
  was R1 (an ideal return); now R0g = R1 + Rs, the three screens in
  parallel, Rs per IEC 60228 class 2 copper (25 sq.mm 0.727, 35 sq.mm
  0.524 Ohm/km at 20 °C) (owner, 2026-12-17). D stays 0 (no published
  screen diameter): a metallic return without earth coupling. (3) E-16 is
  not a separate rule: E-23 (ADR 0047 phase 3a) works out the system from
  the cable data and lists both cases of ADR 0038 section 5.
- **ADR:** 0038, implementation step 3.
- **Scope:** screen material, cross-section and mean diameter, armour
  material and cross-section for the MV cables of `line.csv`, from the
  Havells catalogue, recorded in the `.ods` source; Z_cs and Z_ss from these
  data; E-16 consistency rule (earthing system label against the cable
  data), warning.
- **Size:** data task plus small code change.

### E06 Earthing inputs and nodes without an earth return path

- **Status:** done 2026-12-10 on `feat/earthing-inputs`; baseline updated
  2026-12-11 (owner approval); merged to `master`.
- **ADR:** [0043](decisions/0043-earthing-inputs-and-earth-return-path.md).
- **Scope:** RE, RB, RA names; busbar *No local electrode* / *Local
  electrode*; grid neutral earthing (*Isolated*, *Solid*, *Electrode*);
  transformer and generator neutral earthing, *Linked* / *Separate*, RE
  and RB; one *Return conductor* field for cables (drop *Cross-bonded*);
  CPE *Neutral (PEN)* / *None* on OH lines with a neutral, as COUPLED; no
  earth-fault current where the return reaches no earth; rules E-19,
  E-20, E-21; file version 1 with `migrate_v0_to_v1`.
- **Results:** change (nodes behind earth-return lines without an
  electrode, cross-bonded cables, OH lines with a PEN); before/after
  values and owner approval of the baseline update.
- **Size:** large.

### E07 Stress voltages with separate earths (IEC 60364-4-44 §442)

- **Status:** done 2026-12-11 on `feat/earthing-inputs` (rule E-22,
  U1 and U2 for TN, TT, IT, arrangements a and b); ADR accepted
  2026-12-14, baseline updated 2026-12-11; merged to `master`. The two
  *Also open* items stay open.
- **ADR:** [0045](decisions/0045-shared-substation-earth-and-stress-voltages.md); follows [ADR 0043](decisions/0043-earthing-inputs-and-earth-return-path.md).
- **Scope:** where a transformer's neutral and body are *Separate*, check
  the power-frequency stress voltages of an HV earth fault on the LV
  equipment in the substation, U1 = RE·IE + U0 and U2 = U0 (and the IT
  values with √3·U0), against Table 44.A2, fail. Today only E-15 (*Linked*,
  fault voltage) is checked.
- **Also open:** the body earth RE of a generator with a *Separate*
  neutral is not modelled (one return node per node), and the RE of a
  three-winding transformer is not placed at its HV node (with C07).
- **Results:** new rules entries.
- **Size:** small to medium.

### E08 Earthing calculation module (built)

- **Done (2026-12-24, [ADR 0080](decisions/0080-earthing-design-module.md)):**
  layouts with electrodes and outlines, resistance matrix, currents of a fault,
  touch and step voltages, 3D view, report section, MCP tools. See
  [earthing design module](architecture/earthing-design.md).
- **Done (2026-12-24, [ADR 0081](decisions/0081-soil-coupling-of-earth-networks.md)):**
  coupling through the soil between the earth networks of a layout, in the network analysis.
- **Done (2026-12-25, ADR 0080 D6 and D7):** fault duration from the analysis, isolated metal,
  current density of the electrodes against IS 3043 or ENA EREC S34.
- **Open, decision written:** [ADR 0082](decisions/0082-touch-voltage-basis-of-rule-e-14.md) (*proposed*),
  touch voltage basis of rule E-14.
- **Open:** two-layer soil, voltage drop along conductors, upstreaming the
  changes of the local copy of the library, a regression project with a layout, the DC offset
  with the IEEE 80 limits, a try in the packaged desktop application.

### E05 IT second fault

- **Status:** implemented 2026-12-09 on `feat/earthing-systems`; baseline
  updated 2026-12-10 (B01).
- **ADR:** [0039](decisions/0039-it-second-fault.md); after E02.
- **Scope:** *Neutral distributed* on IT sources; Zs from the return-path
  model with the IT source neutral solidly earthed; I_2nd = U/(2·Zs) or
  U₀/(2·Z′s); disconnection checks in IT zones use I_2nd; E-17 and E-18, fail.
  First measure what pandapower returns for L-G faults in IT zones today.
- **Results:** IT zones only (`cov_earthing`).
- **Size:** medium.

## C. Calculations

Open findings from [ADR 0035](decisions/0035-calculation-corrections-high-medium-low.md)
*Not done* and gaps from [audit §4](audits/2026-12-06-calculations-audit.md#4-gaps-not-modelled).
Each changes engineering results or adds a model, so each needs an ADR.

| ID | Item | Source | Notes |
| --- | --- | --- | --- |
| C01 | Derating for laying method D2 (1.1 × D1 today) | H2 | **Done 2026-12-11** ([ADR 0041](decisions/0041-cable-current-ratings-from-published-tables.md)): D2 from the table cells; baseline updated 2026-12-11 |
| C02 | X0 of the neutral and core CPE return: X0 = 4·X1 is exact (averaged) for an unarmoured 4-core cable with equal cores and the whole return in the neutral (GMD phase–neutral = GMD phase–phase; Z_loop = 2·Z1 gives Z0 = 4·Z1); R0 = R1 + 3·Rn as now. Missing: the GMR term for a reduced neutral or CPE core, X0 ≈ 4·X1 + (3ωμ0/4π)·ln(Ap/An) (+0.065 Ω/km at 50 Hz for a half-size neutral). Armour or earth in parallel is handled by the return path model (ADR 0038, 0043) | M4 | **Done 2026-12-11** ([ADR 0044](decisions/0044-transformer-protection-and-core-return-x0.md)); baseline updated 2026-12-11 |
| C03 | MCB conventional times and 2.55·In band; MCCB/ACB 1.30·Ir and ±20 % magnetic tolerance; selectivity in the short-circuit region (Is, total and partial, manufacturer tables, IEC 60947-2 Annex A, IEC 60898-1 Annex D); energy-based selectivity (let-through I²t, Ip) | M7, gap 9 | Selectivity and let-through part implemented 2026-12-18 on `claude/laughing-newton-zqud0r` ([ADR 0059](decisions/0059-let-through-data-and-short-circuit-selectivity.md), accepted; baseline updated 2026-12-21): `let_through` block in the curve files, Is from curves, energy, peak or Icw, rules *Selectivity with upstream device* and *Partial selectivity with upstream device*, let-through tests in the line, CPE and bus trunking rules. Open: C48 to C54; the conventional times at 1.45 In and 1.30 Ir are built (2026-12-28, [ADR 0091](decisions/0091-each-fault-with-the-curve-that-detects-it.md) part 6), the other MCB and MCCB curve tolerances of this item are unchanged |
| C04 | Capacitance of underground armoured cables | L4 | MV charging current only. Custom geometry multicore cable (type 6) and library C0 done 2026-12-18 ([ADR 0056](decisions/0056-line-data-temperature-armour-return-and-defaults.md)); IEC cables (`element_line_cable`) open: C and C0 are 0 (library C mostly empty), so their charging current and the IT capacitive current rely on the leakage capacitance input |
| C05 | Cable methods F and G (single-core in air, trefoil and flat) and sizes 400–630 mm² | Gap 2 | **Done 2026-12-11** ([ADR 0041](decisions/0041-cable-current-ratings-from-published-tables.md)): methods F and G (Table 40 grouping for F), sizes to 630 mm²; baseline updated 2026-12-11 |
| C06 | AC resistance (skin and proximity, IEC 60287-1-1) | Gap 3 | Not required (owner, 2026-12-11): IEC 60909 uses DC resistance; the rating tables already include AC effects |
| C07 | Three-winding transformer zero-sequence data (vk0, vector group) | Gap 7 | Needed for L-G below three-winding transformers and for E03 there |
| C08 | Thermal equivalent current I_th and DC component (IEC 60909-0 §10) | Gap 4 | Low priority (owner, 2026-12-11); needed by Q03 (Icw ≥ I_th) and M5 (Icm ≥ ip) |
| C09 | Busbar and bus trunking ratings checked (In, Isc, loading) | Gap 5 | With Q03 |
| C10 | Transformer protection: (a) Dyn earth-fault shift: for an LV L-G fault the HV line current is 1/√3 of that of a three-phase fault of the same LV current; not implemented (the coordination view and the *Transformer protection by upstream breaker* rule scale by the voltage ratio only); (b) through-fault damage curves (IEEE C57.109 categories I–IV) generated from the rating and impedance | Gap 6 | **Done 2026-12-11** ([ADR 0044](decisions/0044-transformer-protection-and-core-return-x0.md)): (a) and (b); baseline updated 2026-12-11 |
| C11 | Voltage drop limits by use (IEC 60364-5-52 Annex G: lighting / other, public / private supply) | Gap 11 | Settings and rule change |
| C12 | Bus default nominal voltage 0.415 kV | Gap 12 | Check against IS 1180 / IEC 60038 defaults |
| C13 | Arc flash (IEEE 1584-2018), motor starting voltage dip, capacitor and harmonic studies | Gap 10 | New analysis modules; separate ADRs |
| C14 | Current ratings B1, B2 above about 120 mm²: the Table 44 formulae exceed IS 732:2019 Tables 21–24 by up to 11 % (unsafe); the tables were revised, the coefficients (same as IEC 60364-5-52:2001) not | Q01 finding 1 (`test_standards.py`, strict xfail) | **Done 2026-12-11** ([ADR 0041](decisions/0041-cable-current-ratings-from-published-tables.md)): ratings from the table cells; baseline updated 2026-12-11 |
| C15 | 50 mm² in the current rating formula: IS 732:2019 Annex U uses 47.5 mm² for extruded insulation | Q01 finding 2 (strict xfail) | **Done 2026-12-11** ([ADR 0041](decisions/0041-cable-current-ratings-from-published-tables.md)); baseline updated 2026-12-11 |
| C16 | Library gG fuse curves outside the IEC 60269-1 gates by more than 3 %: Schneider gG DIN-NH upper curves above Imax(5 s) at most ratings up to 16 % (125 A, 200 A), some lower curves below Imin(0.1 s); L&T gG-HF 16 A (Imax 0.1 s) and 63 A (Imin 10 s) | Q02 (`test_library_gg_fuse_curves_against_gates`, recorded list) | Library data: check the manufacturer curves (upper band may be total clearing time) |
| C17 | Neutral impedance (RN, XN) for generators and three-winding transformers: offered on two-winding transformers only, as pandapower has no neutral impedance for the other sources | E06 ([ADR 0043](decisions/0043-earthing-inputs-and-earth-return-path.md)) | Needs a pandapower model (for example an earthing transformer or zero-sequence impedance at the node). Generators: **built 2026-12-24** ([ADR 0084](decisions/0084-generator-earth-faults-and-neutral-impedance.md)); three-winding transformers open |
| C18 | E-15 fault voltage from the coupled zones: with *Linked* earthing one electrode RE is both the HV earth (MV zone) and the LV neutral earth (LV zone), but the two zones are solved apart. The LV PEN and its electrodes in parallel with RE (lower EPR) and the PEN voltage at each LV node are not computed; E-15 uses Uf = EPR or 0.5·EPR (IEC 60364-4-44 §442). Couple the zones at RE and take Uf from the model | E06 review (owner, 2026-12-11) | **Done 2026-12-11** ([ADR 0045](decisions/0045-shared-substation-earth-and-stress-voltages.md)): zones joined at RE, Uf from the model (no 0.5 factor), node result `uf_v`; baseline updated 2026-12-11 |
| C19 | Earth faults in isolated (and impedance earthed) systems from pandapower: pandapower's L-G short circuit already includes the zero-sequence line capacitance (C0); with a source that has no zero-sequence path it returns the capacitive current 3ωC0·U0 (checked 2026-12-11). Model isolated neutrals as such in pandapower (very large XN, isolated grid X0), give every line type C0 (C04), IMD and neutral impedance as the neutral impedance, leakage capacitance (`it_c_leak_uf`, equipment capacitance such as EMC filters; owner approved 2026-12-11) as a zero-sequence shunt at the source bus; report the capacitive L-G current instead of 0; IT first fault Id from pandapower's Z1, Z0 with RA in the loop (replaces the summed capacitance) | E06 review (owner, 2026-12-11) | ADR needed; changes IT and isolated MV results |
| C20 | Grid neutral earth at the HV node of a transformer: a grid drawn at the node earths it ideally (*Solid*) or through RB, so an HV earth fault there returns through the grid without earth current; EPR 0, and E-14, E-15, E-22 pass trivially. The utility neutral is earthed at its own source: model the grid neutral earth as remote for faults in its zone (an HV fault at the substation then returns through RE and the earth) | ADR 0045 review | **Done 2026-12-14** ([ADR 0047](decisions/0047-earth-networks.md) phase 3): no remote neutral model (owner); the supply cable or overhead line drawn between the grid and the transformer models it, and rule E-24 warns where the grid reaches the HV terminal without one. No calculated value moves |
| C21 | HV share of an LV earth fault through two transformer stages: the coordination marker and the transformer protection rule use the share of the transformer feeding the node only. Through a second Dyn stage the line-to-line current on the higher side reaches 2/√3 of its referred value (33/11/0.415 kV Dyn-Dyn: 2/3 of the referred LV current, not 1/√3) | ADR 0045 review | Moves the HV side markers where the selection spans two transformer stages; check whether the transformer protection rule can match a device beyond a second transformer. **Partly fixed 2026-12-22** ([ADR 0065 D2](decisions/0065-network-lookup-and-calculation-structure.md#d2-as-built)): rules, selectivity and clearing times carry the phase currents through each stage; the coordination chart marker is still open |
| C22 | TT board fed from TN, checks left out by ADR 0046, reduced to what the data can show (owner, 2026-12-16): (a) the protective conductor of the incoming cable is not joined to the TT enclosure (an armour or core connected at the load end joins the TN PE to the TT board); (b) the stretch from the TN board to the TT board's RCD has an RCD at the cable's source end (or is class II, which the data does not show: the message says so). Electrode separation and simultaneous reach are dropped | [ADR 0046](decisions/0046-tn-to-tt-boards-and-one-end-return-conductors.md) | Done 2026-12-16 ([ADR 0052](decisions/0052-rcd-at-the-source-end-for-tt-boards-fed-from-tn.md)): (a) already listed by E-23; (b) warning E-26 |
| C23 | Parallel elements in topology queries: the network graph keeps one edge per node pair, so a second transformer, line or switch between the same two nodes is not on it. The earth model reads the element list since ADR 0047 phase 1; other graph queries (upstream and downstream element searches for protection and rules, zones of `NetworkModel.zones`, a switched-out parallel line removing the node pair) still see one element. Check each and move to a multigraph or element-based queries | [ADR 0047](decisions/0047-earth-networks.md) phase 1 review | May change protection checks where elements are drawn in parallel. After ADR 0047 phase 3 (owner, 2026-12-14). **Done 2026-12-16** (owner: multigraph): one edge per element, see ADR 0047 section C23; on the baseline only `cov_earth_topology` `topology.json` changes (no result moves), baseline updated 2026-12-16 (owner approved) |
| C24 | Open switching devices cut the protective conductor in the earth model: an open switch, breaker, fuse or contactor, and the unselected way of a changeover switch, are left out of the earth zones in both the phase and the return layer. Physically only the phases (and the neutral of a four-pole device) open; the PE runs through and a PEN is never switched (IEC 60364). Effects: electrodes and protective conductors beyond an open device are missing from the supplied side (RA, earth potential rise, earth-fault current), and a de-energised board still on the PE gets no transferred voltage and no E-15 or stress-voltage check. Same in the graph-based code before ADR 0047. The neutral of three-pole changeovers is C25 | ADR 0047 phase 1 review (owner, 2026-12-11) | **Done 2026-12-13** on `feat/c24-open-devices-pe`, merged to `master` ([ADR 0048](decisions/0048-open-switching-devices-keep-the-pe.md)): open devices join the return layers only; zones joined by them are solved with each other's return layer attached; IT second fault on the earth network model. Baseline updated 2026-12-13 (owner approval) |
| C25 | Neutral of changeovers and four-pole devices: a three-pole changeover or open coupler joins the neutrals of both sources (a parallel return through the neutral conductor and the other source's N-PE bond). Option A done 2026-12-17: warning rule E-27 and four-pole changeovers by default ([ADR 0053](decisions/0053-neutral-of-changeovers-and-four-pole-devices.md)). Left open (option B): the separate neutral of TN-S / TN-C-S as a third layer of the return path model, built only where a device joins two bonds; B1 a plain series neutral Zn = (Z0n - Z1)/3, no line model change; B2 full coupled sections with the neutral for every line type (about twice the work). TN-C needs nothing: the PEN is the return layer already | ADR 0048 (owner, 2026-12-13: kept out of C24); ADR 0053 | Low priority (owner, 2026-12-17). Changes results only where a three-pole device joins two bonds, which E-27 now flags |
| C26 | Report text of the line *Earth resistivity*: the input 0 means "use the project value" (`Line.soil_resistivity`), but the report prints "0 Ohm.m" (33 rows on the baseline projects since 2026-12-14). Print the value used, or state that the project value applies | Review 2026-12-14 | Report text only; no calculated value moves. Owner, 2026-12-14: print the value used and mark it as the project value when the input is 0. **Done 2026-12-15** (`Line.report_fields`): 50 report rows on 11 baseline projects read "100 Ohm.m (project value)" in place of "0 Ohm.m"; baseline updated 2026-12-16 (owner approved) |
| C27 | Earthing system presets left out of phase 2b (ADR 0047 section 4a): selecting TT on a busbar does not set the return conductor of the incoming line (*Connected at source end only*), because which end of a line is upstream needs the analysis; TN-S presets do not set return conductors or PEN on lines. A system given as an insert field (`drawing.insert` fields, MCP `insert`) applies no preset | ADR 0047 phase 2b | **Dropped 2026-12-16** (owner): not required; the rules check (phase 3 mismatch warning) is sufficient |
| C28 | Return conductor choice on every line type (owner, 2026-12-14). Bus trunking and the generic line count as connected at both ends and offer no choice; IEC cables and armoured or screened custom lines do. *Connected at both ends* needs no new model, but *Not connected* or one end only needs the earth-return loop of the line, which takes the phase conductor size and its distance to the enclosure or sheath: bus trunking has neither | ADR 0047 phase 2c review | Bus trunking: done (ADR 0047 section 2d, outside width and height; library dimensions from the maker's catalogue, none published for SCP Al 5000 A and SCP Cu 6300 A). Generic line: owner decision 2026-12-14 (ADR 0047 open question 6): the section 2d split with phase z = Z1, return z = (Z0n − Z1)/3; new input, distance from the phases to the return conductor (mm, default 0 keeps PHASE); not connected or one end only: EARTH from Z0g; choice shown only when the distance > 0 and Re(Z0n − Z1) > 0; parallel lines divide. Revised 2026-12-16 (owner): Z0g is the loop with the return conductor alone, Z0n load flow only; the earth return Z1 + 3·Z_cs(D) is worked out; library D for the armoured MV cables. Done 2026-12-16 (ADR 0047 section 2e). Baseline updated 2026-12-16 (owner approved) |
| C29 | Earth network overlay without the worst earth potential rise (EPR) per network that ADR 0047 section 7 asks for: the overlay is worked out from the inputs only, and EPR needs an analysis | ADR 0047 phase 2c | Done 2026-12-16: from the last analysis, marked stale after an edit (ADR 0047 2c) |
| C30 | Parallel circuits on the return path: a line with *parallel* > 1 divides its whole section (phase, return conductor and earth terms) by the number of circuits, so the shared earth path is counted as n earth paths in parallel (ADR 0038, `section_from_loop`, `Line.return_path_section`). Constructed checks (stabilisation review, 2026-12-16): short LV feeders change by less than 1 %; 2 km MV, 3 circuits: fault loop 1.7 % low, EPR at the load end 13 % high; 2 km, 2 circuits with a high-resistance return: loop 14 % low (fault current too high), EPR 9 % high. Correct model: add the coupling between circuits, (n-1)/n of the earth coupling at the circuit spacing; the spacing is not an input | Stabilisation review (2026-12-16) | Done 2026-12-16 ([ADR 0049](decisions/0049-parallel-circuits-share-the-earth-path.md)): spacing input on every line type, 0 = not given with rule E-25; baseline updated (owner approval) |
| C31 | Zones with several sources: the return path correction is worked out with the sources taken as ideal and added to pandapower's loop, which is exact with one source in the zone but not where the fault current divides between sources. Constructed checks (stabilisation review, 2026-12-16): two equal transformers 0.00 %; unequal ones 0.02 %; very unequal ones with a high-resistance PE and low RA 0.8 %; an extreme case (PE 10 Ohm/km, RA 0.5 Ohm) 2.7 %, all with the loop too low (current too high) | Stabilisation review (2026-12-16) | Low priority: give each source its own loop impedance in both solves; changes results of multi-source zones with electrodes. **Built 2026-12-27** with [ADR 0086](decisions/0086-multiphase-zone-solver.md) stage 3: each source has its own impedances, and a common grid counts once |
| C33 | Overhead lines with an earth wire earthed at every tower: the chain of tower earths (IEC 60909-3 6.1.4, Annex B) carries most of the earth current near a station, so a station's EPR is lower than with the line earthed at its ends only. Validation V2 (IEC 60909-3 Annex B.2, station B, UEB = 0.972 kV) cannot be reproduced: (1) busbars with an electrode every span can stand for the towers, but the line A-B alone needs 100 spans; (2) the coupled section of the generic and overhead lines ties the phase conductor's earth-loop term to the return conductor distance (Z_cc = Z1 + Z_cs), so the line data of the standard (Z'(0)L with the earth wire, Z'W, r = 0.6) cannot be entered exactly: with Z'W and Z'WL matched, Z(0) comes out about 0.17 + j0.88 instead of 0.272 + j1.48 Ohm/km. Needs an earth wire input (Z'W, distance to the phases, tower resistance, span) with the chain impedance worked out per IEC 60909-3, and the phase group's own earth term | Validation V2 (2026-12-16) | Owner asked whether busbars with earth can stand for the towers (2026-12-16). Low priority (owner, 2026-12-16): not a concern in distribution networks |
| C34 | Motors in the short circuit: `element_async_motor_3ph` enters pandapower as a static generator of type motor, a current source of k*In. IEC 60909-0 3.8 takes a motor as the impedance Z_M = 1/(ILR/IrM)*UrM^2/SrM behind c*Un/sqrt(3), so its current is c times higher (10 % at MV, 5-10 % at LV) and its peak current and decay follow R_M/X_M. Validation V1 (IEC TR 60909-4 clause 4): I"k with motors 19.12 kA instead of 19.55 kA, ip 43.25 instead of 49.02 kA; pandapower's motor element gives 19.55 and 48.91 kA. Moves results of every project with motors (sample, cov_advanced, cov_radial_lv, cov_static_generation): ADR, before/after values and owner approval | Validation V1 (2026-12-16) | Done 2026-12-16 ([ADR 0051](decisions/0051-motors-as-impedances-in-the-short-circuit.md)); baseline updated 2026-12-16 (owner approval) |
| C35 | Power-station units (generator with its own unit transformer): the correction factor K_S (K_SO without on-load tap changer) of IEC 60909-0 6.7 is not applied; generator and transformer are corrected separately (K_G, K_T). Found with the IEC TR 60909-4 clause 6 test network | Validation survey (2026-12-16) | Low priority (owner, 2026-12-16): not a concern in distribution networks |
| C36 | Unbalanced power flow with elements pandapower 3.5.6 does not support, today only a note in the analysis dialog and on the Simulation page (checked 2026-12-18 on a three-bus test network against the balanced run): a **generator** (`gen`) runs without error but gives NaN voltages and zero grid power, so the results are silently invalid (`cov_generation`, [regression baseline §7](migration/regression-baseline.md)); a **Ward** equivalent is silently left out (grid power as without it); an **impedance or inductance** (`KeyError: 'gf0_pu'`), an **XWard** (`FloatingPointError`) and a **3-winding transformer** (`NotImplementedError`) stop the run with an error the user cannot act on. **Shunts** are now included by pandapower, but their results are not read (`res_shunt_3ph`). To automate: a diagnostics error before an unbalanced run that names each such element (and drops the note), and the shunt results | Analysis notes review (2026-12-18) | Generator and Ward give wrong results without any message: suggested high priority. The diagnostics check adds no model, so no result moves; reading `res_shunt_3ph` adds results only. Since [ADR 0086](decisions/0086-multiphase-zone-solver.md) stage 1 the program uses the balanced run, with a message, where a circuit has one or two phases. Open for projects without such a circuit. Checked again 2026-12-27 with C124: a Ward equivalent is not left out silently any more. In service it stops the unbalanced run with a message that names it, out of service with an internal error. The note in the analysis dialog and on the Simulation page still says that it is left out. This is a change of wording, which the reports of the baseline contain |
| C37 | OLTC not simulated in the unbalanced power flow and in the time series: only the balanced single run adds pandapower's `DiscreteTapControl` for transformers with *OLTC provided*; elsewhere taps stay at *Current tap position*. Today a note in the analysis dialog. To automate: add the controller to the unbalanced and time series runs where pandapower supports it, or list the OLTC transformers in the diagnostics of those runs | Analysis notes review (2026-12-18) | Adding the controller changes results of projects with an OLTC: ADR, before/after values and owner approval |
| C38 | Power flow with diversity assumes a radial network: the factors are applied along all simple paths between a busbar and each downstream load (`NetworkModel.get_nodes_between_gnodes`), so a ring or sources in parallel give a reduction that is not reliable. Today a note in the analysis dialog. To automate: a diagnostics warning listing the loads with more than one path to their busbar when this method is chosen | Analysis notes review (2026-12-18) | Warning only: no result change |
| C39 | Line data check of an 11 kV cable (2026-12-18): (1) library A2XFY R0g counted the armour once (R1 + 1.1·R_armour), so the earth fault loop was about half and L-G currents up to 1.8 times high; (2) library armour rating with k = 62 (33 % high); (3) generic line R at 90 °C taken as 20 °C in the short circuit; (4) library items left Copper, PVC, 70/160 °C and C0 = 0; (5) custom geometry type 6 capacitance from the overhead formula (6 times low) and PVC armour temperatures always; (6) generic line placeholders (R0g below R) | Review 2026-12-18 | **Done 2026-12-18** ([ADR 0056](decisions/0056-line-data-temperature-armour-return-and-defaults.md), owner: sane defaults instead of a warning): field *Temperature of R values*, corrected library with new columns, new generic line = library 3x185 A2XFY 11 kV, type 6 capacitance per core, `migrate_line_data` for stored lines |
| C40 | Custom geometry cables (types 6, 7, 8: multicore with armour, single-core screened trefoil and flat) start with Ti 70 °C and Tf 200 °C, the values of bare overhead conductors. An XLPE cable is 90 / 250 °C (PVC 70 / 160 °C): load flow R is about 6 % low and the minimum short circuit R rises 1.72 instead of 1.92 times, so minimum earth fault currents are up to about 10 % high (not on the safe side). `cov_earth_cases` stores two type 7 cables with 70 / 200 °C | Review 2026-12-18 ([ADR 0056](decisions/0056-line-data-temperature-armour-return-and-defaults.md)) | Take Ti and Tf from the insulation for the cable types (shown for type 6; XLPE for types 7 and 8); migration for stored cable lines with the bare conductor values; changes results |
| C41 | Bus trunking: (a) R and X of the catalogue are used as 20 °C values in the short circuit; check whether `line_busbar.csv` (Legrand catalogue) holds R at 20 °C or at thermal equilibrium, and give the temperature as for the generic line if needed (3ph maximum current low otherwise); (b) library items do not set Ti or Tf (155 °C default); (c) placeholder defaults of a new element (R = X = Rn = Xn = Rpe = 0.1 Ohm/km, Xp-pe 0.5, Icw 1 kA, Ipk 2 kA, Iz 0.1 kA): give the data of a library item, as for the generic line | Review 2026-12-18 | **(a) and (c) done 2026-12-21** ([ADR 0063](decisions/0063-bus-trunking-r-temperature-and-element-defaults.md)): `line_busbar.csv` gives R at 40 °C and the conductor material, bus trunking converts R to 20 °C; a new element starts with 630A-SCP-AL data, 50 × 100 mm. Stored library trunking: R taken as the stored 40 °C catalogue values (owner 2026-12-21, migration). (b) open |
| C42 | Library pandapower rows of `line.csv` (NAYY, NA2XS2Y, N2XS(FL)2Y): no 1 s ratings (empty, load as 0, so the damage curve has no adiabatic part and the short-circuit withstand check has nothing to compare) and no return distance D (screens as a metallic return without earth coupling) | Review 2026-12-18 | Ratings from k·S (IEC 60949 / IS 732 k values); D needs published screen diameters |
| C43 | Steel armour as 1.1 × its DC resistance with no internal reactance (library A2XFY rows, custom geometry type 6, IEC cables with armour): under fault current steel strip or wire armour has a higher AC resistance and an internal reactance (IEC 60909-2, ERA reports on armoured cables), so the armour return loop is somewhat low and earth fault currents somewhat high | Review 2026-12-18 | Needs published armour impedance data or the ERA method; changes results |
| C44 | Capacitance of the screened custom geometry cables (types 6, 7, 8) uses the bare conductor diameter; IEC 60287-1-1 uses the diameter over the conductor screen, so C is about 10 % low (charging current, IT and isolated earth fault currents) | Review 2026-12-18 | Tooltip or a separate input for the diameter over the conductor screen |
| C45 | Library A2XFY X0 = 3·X1 (0.3 Ohm/km), a rule of thumb; the geometry of the armour return gives about 0.13 Ohm/km (custom geometry type 6). Small effect, R0 dominates | Review 2026-12-18 | Work X0 out from the catalogue geometry in `source/line.ods` |
| C46 | Element text pasted from the clipboard of an earlier version is not migrated (`migrate_line_data` runs on project files only): a pasted generic line without *Temperature of R values* takes the new default 90 °C | [ADR 0056](decisions/0056-line-data-temperature-armour-return-and-defaults.md) | Run the element migrations on decoded clipboard elements |
| C47 | HV earth fault voltages (Uf, U1, U2) are shown on only some LV busbars, depending on the earthing arrangement, and users are confused by the missing fields. Two cases are not checked: a TT busbar that inherits TT and has its own electrode (no U2, no E-22), and a TT busbar whose enclosures are tied back to the TN earth (Uf not checked by E-15). Proposed: one calculation on every LV busbar fed from a transformer with an HV earth fault result, with Uf and the stress voltage from the neutral and enclosure voltages | Owner, 2026-12-18 | **Implemented 2026-12-21** ([ADR 0062](decisions/0062-earth-fault-result-placement-and-categories.md), amending ADR 0058): one board calculation, U1 on substation busbars and the transformer, U2/Uf on the others; baseline updated 2026-12-21 (owner approved) |
| C48 | EN 60898-1 energy class limits (classes 1 to 3, B and C curves, up to 16 A and 16 to 32 A, at 3, 4.5, 6 and 10 kA) in `gelectrical/database/mcb_generic/mcb_{b,c}_class{1,2,3}.json`: the files hold placeholders (`null`), to be entered from the owner's copy of the standard; then add their rows to `cb.csv`. Check whether class 1 states any limit (if not, its files keep no points). Not in the references in hand (2026-12-18): the L&T MCB catalogue quotes only C curve, 16-32 A, 10 kA (class 2 370 kA²s, class 3 110 kA²s); L&T and Legrand DX3 MCBs are class 3, so their library files can take the class 3 limits once entered | ADR 0059 §6 | Superseded by C62 (2026-12-21): class 3 values entered from the BEAMA guide (from EN 60898), as flat limits per Icn row (`i2t_max_by_icn`); class 1 states no limit and keeps no data; class 2 stays a placeholder |
| C49 | Maker let-through data (I²t, cut-off peak, fuse pre-arcing I²t, Icw) for the L&T, Legrand and Schneider series of the library, as `let_through` blocks in their curve files, with the catalogue reference in `source` | ADR 0059 | **Partly done 2026-12-18**: Schneider NSX/NSXm TM-D and Micrologic (catalogue charts); L&T and Schneider gG fuses 16-1250 A (IEC 60269-1 minimum pre-arcing I²t); L&T HF and HN fuse cut-off lines; L&T C-Power and Legrand DMX3 Icw (per version, from the row Icu); Legrand DPX3 250/630/1600 electronic I²t, cut-off peak and DPX3 1600 Icw (raster datasheet charts). Open: Legrand DPX3 thermal-magnetic, L&T DSINE, L&T and Legrand MCBs (no charts in the catalogues in hand); Schneider ACBs and MCBs; the Schneider NSX frame is not named by the library rows (NSX250 curve used where two frames fit) |
| C50 | Upstream breaker with a short-time delay and no Icw: the design asks for the curve method with a warning (never total on the delay alone). Not implemented: a short-time delay cannot yet be told from the curve alone (generic *Microprocessor* settings could, library ACB files cannot) | ADR 0059 consequences | Needs a way to mark the delay in the data |
| C51 | Let-through I²t and cut-off peak graphs in the coordination view and report (the design's method charts) | ADR 0059 §3 | **Coordination view and curve field dialog done 2026-12-18**. PDF report **done 2026-12-24** ([ADR 0078](decisions/0078-protection-coordination-in-the-report.md)), baseline updated |
| C52 | Maker selectivity tables (one CSV per table, keyed by curve file and rating; Is in kA or T) looked up in front of `selectivity_limit` | ADR 0059 alternatives, [ADR 0079](decisions/0079-maker-selectivity-tables.md) | **Built 2026-12-24** on `claude/great-keller-gnxuj0`, with the tables of Legrand DPX3 160 and DPX3 250 over DX3 6000 A / 10 kA. No baseline change. Open: owner review of the values (of 2018) and of the 39 pairs that stay *Not selective*; tables of Schneider and L&T, and of Legrand DMX3 (see the ADR) |
| C53 | Let-through tests use the curves alone for a line fed by devices in parallel or through a transformer from its device; selectivity uses one transformer's HV share (as C21) | ADR 0059 §4 | Low |
| C54 | Validation of computed Is against published maker selectivity tables for a few same-maker pairs (Is must not be above the table) | ADR 0059 verification | **Partly done 2026-12-24** with C52: the curve method against the 374 Legrand pairs, none above the table. Open: the energy and peak methods, after C49 |
| C55 | Generic aM fuse curve: the 0.01 s point takes K = 18 in K × In² at every voltage, because Un (kV) is compared with 400 (V); IEC 60269-2 Table C (1996 corrigendum) gives 18 up to 400 V, 24 up to 500 V, 35 up to 690 V, so at 415 V the upper curve's 0.01 s current is √(18/24) = 0.87 of the standard's | Review 2026-12-18 (ADR 0059 follow-up) | **Done 2026-12-19** (owner approved): the curve uses `switch.am_operating_i2t`; ADR 0059 gives before/after values |
| C56 | Prospective (non-limiting) reference: peak n·√2·Ik (IEC 60947-2 Table 2) and I²t = Ik² × 0.01 s as a reference line on the let-through graphs and in the selectivity table; every let-through value in the checks clamped to min(chart, prospective), the peak with κ of the node | ADR 0059 addendum A1 (owner 2026-12-21) | Implemented 2026-12-21 on `claude/laughing-newton-zqud0r`, baseline updated (owner approved 2026-12-21). Open: n below 4.5 kA from IEC 60947-1 Table 16 (secondary source), and the I²t clamp in the conductor tests (A8) |
| C57 | Ik max (terminals) and Ik min (end of zone, lowest fault valid for the earthing) on each protection device; selectivity uses Ik max, the disconnection rules Ik min; new node result *Isc (L-L, min)* | ADR 0059 addendum A2 (owner 2026-12-21) | Implemented 2026-12-21 on `claude/laughing-newton-zqud0r`, baseline updated (owner approved 2026-12-21). Open: impedance-earthed MV taken as high impedance; zone ends at transformers (A8) |
| C58 | Fuse under fuse: selective when the downstream operating I²t is below the upstream pre-arcing I²t | ADR 0059 addendum A3 (owner 2026-12-21) | Implemented 2026-12-21 on `claude/laughing-newton-zqud0r`, baseline updated (owner approved 2026-12-21) |
| C59 | Fuse minimum pre-arcing and maximum operating I²t as generic chart values (`i2t_prearc`, `i2t_operating`), constant over the current-limiting range; L&T HN (system A) and HF (system F) from IS 13703 (Part 2/Sec 2):1993 = IEC 60269-2-1 Section I Table H, gG only | ADR 0059 addendum A4 (owner 2026-12-21, revised the same day: generic fields, no system file) | Implemented 2026-12-21 on `claude/laughing-newton-zqud0r`, baseline updated (owner approved 2026-12-21). Open: aM has no values (not in the standard); Table E (lower pre-arcing I²t for a breaker under a gG fuse, 16 to 200 A) not used, so those results can be optimistic; Schneider NH gG rows keep Table 6 only |
| C60 | Pre-arcing I²t derived at run time from a fuse cut-off chart (IEC 60269-1 Annex C sine rise, 1-5 ms), never written to files, results marked as derived | ADR 0059 addendum A5 (owner 2026-12-21) | Implemented 2026-12-21 on `claude/laughing-newton-zqud0r`, baseline updated (owner approved 2026-12-21) |
| C61 | No estimated operating I²t: a fuse with neither an I²t chart nor `i2t_operating` falls back to the curves | ADR 0059 addendum A6 (owner 2026-12-21) | Implemented 2026-12-21 on `claude/laughing-newton-zqud0r`, baseline updated (owner approved 2026-12-21) (checked by test) |
| C62 | MCB energy class 3 limits (EN 60898-1 via the BEAMA guide 3.4.9/3.4.10), the flat value of the breaker's own Icn row up to Icn (chart key `i2t_max_by_icn`); class 1 no data; class 2 placeholder | ADR 0059 addendum A7 (owner 2026-12-21) | Implemented 2026-12-21 on `claude/laughing-newton-zqud0r`, baseline updated (owner approved 2026-12-21). Class 2 values still to be entered |
| C63 | Grid bus earth fault (ADR 0060) returns through the grid's own neutral earth only: cable screens or PE bonded at both ends to a downstream substation earth would carry part of the current, lowering UE at the grid bus and raising Ik1 there | [ADR 0060](decisions/0060-grid-node-earthing.md) | Use the zone return path model at the grid bus with the grid earth as source earth; changes results. **Built 2026-12-23** on `claude/adr-0066-fault-places` ([ADR 0066](decisions/0066-fault-places-and-grid-earthing.md) §2a, grid fault place); `cov_earth_cases` B1 Ik1 max 11.85 to 12.73 kA, UE 5927 to 5283 V; baseline update approved and applied 2026-12-23 |
| C64 | Reports list element results without the category headings of the inspector (Load flow, Short circuit, Earth fault and potentials, Protection and selectivity, Ratings) | [ADR 0062](decisions/0062-earth-fault-result-placement-and-categories.md) | Report layout; wording change only |
| C65 | Custom geometry line: default Iz 0.1 kA for the 50 mm² aluminium overhead default; no published rating in the repository to replace it | [ADR 0063](decisions/0063-bus-trunking-r-temperature-and-element-defaults.md) | Needs a source (IS 398 or maker data) |
| C66 | Element text pasted from the clipboard of an earlier version is not run through `migrate_element_defaults` (as C46 for lines): a pasted bus trunking without *Temperature of R values* takes 40 °C | [ADR 0063](decisions/0063-bus-trunking-r-temperature-and-element-defaults.md) | Run the element migrations on decoded clipboard elements, with C46 |
| C67 | Regression baseline, report text and the chart fixture `coordination-sample-s1.json` for ADR 0060 to 0063 (grid bus Ik1/UE, result placement, rule IDs and captions) | Owner, 2026-12-21 | **Done 2026-12-21** (owner approved): baseline, report text and chart fixtures updated on `claude/great-clarke-m466fp`; values in the validation log |

| C68 | IT second-fault circuits (rules E-17, E-18) show no disconnection time: E-17 uses the second fault current, E-18 RA × Ia | [ADR 0064](decisions/0064-fault-durations-grid-clearing-time-and-disconnection-time.md) §6 | Add the time at the second fault current for E-17 |
| C69 | P-01, P-02 and E-17 refer a device's trip current to the fault node with vn_node/vn_device, while the CPE rules and the clearing times convert the fault current to the device with I_device = I_node·vn_node/vn_device. They disagree where the nearest upstream device is at another voltage than the circuit (through a transformer) | [ADR 0064](decisions/0064-fault-durations-grid-clearing-time-and-disconnection-time.md) consequences | **Fixed 2026-12-21** (owner approved, [ADR 0064 addendum A1](decisions/0064-fault-durations-grid-clearing-time-and-disconnection-time.md)); cov_multisheet X1 P-02 Passed → Failed, baseline updated. Investigation: the disconnection rules are inverted. A device at vn_device sees I_node·vn_node/vn_device (power balance), so it trips in time when Ia·vn_device/vn_node < I_node; the rules test Ia·vn_node/vn_device < I_node, lenient by (vn_device/vn_node)² (≈ 700 for 11/0.415 kV). The E-18 operating current (`_operating_current`) is inverted the same way. Affected in the test projects: cov_multisheet X1 (0.415 kV load with only the 11 kV breaker Q0 upstream): Ik min 6.026 kA, Q0 trips in 0.4 s at 630 A (11 kV side); P-02 passes now, fails when corrected, in agreement with its disconnection time of 48 s. sample W5 (5 s limit) passes either way. The HV share of an LV earth fault (Dyn: 1/√3) is not applied either (with C21). |
| C70 | Rules E-15 and E-22 list busbars only: a substation LV node with no busbar shows U1 but has no E-22 message | [ADR 0064](decisions/0064-fault-durations-grid-clearing-time-and-disconnection-time.md) §5 | **Implemented 2026-12-21** on `claude/great-clarke-m466fp`: E-22 on the transformer for such nodes (worst node), unless a busbar of the substation shows a U1 as bad or worse. New E-22 *Passed* on sample T1 and cov_earth_topology T6; baseline updated (owner approved 2026-12-21) |
| C71 | Selectivity across a Dyn transformer checks the three phase and L-G faults only. For an L-L fault the HV device sees 2/√3 of the referred current, so a pair shown as selective may not be | [ADR 0065](decisions/0065-network-lookup-and-calculation-structure.md#d2-as-built) | Low (owner, 2026-12-23): the checks concentrate on three phase and L-G faults. Needs the maximum L-L fault as a result |
| C72 | Rule L-04 compares the current rating of the line with the rated current of the upstream device without referring it to the voltage of the line. For a device on the HV side of a transformer this part of the check passes too easily (`sample` W5: 1000 A line against an 80 A fuse at 11 kV, which is 2120 A at 0.415 kV; W5 fails L-04 anyway on the curve check) | [ADR 0065](decisions/0065-network-lookup-and-calculation-structure.md#d2-as-built) | **Fixed 2026-12-22**: the rated current is referred to the voltage of the line; no test project moved |
| C73 | The disconnection rules use the earth fault curve of a device also where Ik min is an L-L fault, which an earth fault release does not see. Beyond a transformer this is handled; in the same circuit it is not | [ADR 0065](decisions/0065-network-lookup-and-calculation-structure.md#d2-as-built) | **Built 2026-12-27** with C116, [ADR 0091](decisions/0091-each-fault-with-the-curve-that-detects-it.md) part 1. No result of a test project moves. Approved by the owner 2026-12-27 |
| C74 | A fuse with a cut-off chart and no pre-arcing I²t gets one derived from the chart (C60). Selectivity derives it at the grid frequency, the let-through graph and the curve dialog always at 50 Hz (`coordination.py` and its callers pass no frequency). At 60 Hz they show 20 % more than the check uses. No fuse file supplied with the application needs a derived value, so only a user's own data is affected | [ADR 0065](decisions/0065-network-lookup-and-calculation-structure.md#stage-3-as-built) | **Fixed 2026-12-23**: the graph and the curve dialog use the grid frequency of the project. Shown values change at 60 Hz only, for a fuse with a derived value; no check changes |
| C75 | Rule E-19 (one electrode entry at a node) always reads a source on *Default* as TN-S, also where the project default is TT or IT (`earthnetworks.electrode_entries` builds an earth model without the default system). With project default TT, a transformer on *Default* with an RB and an RE of its own counts one entry at its LV node, and the same transformer set to TT counts two. The other earthing rules use the project default | [ADR 0065](decisions/0065-network-lookup-and-calculation-structure.md#stage-4-as-built) | **Fixed 2026-12-23**: E-19 and the HV fault checks read the earth model of `ReturnPathModel`. A source on *Default* now gives the same result as one set to the project default |
| C76 | Grid bus also fed by a transformer or generator: the node stays a normal node (owner, option A), so the grid's share returns through metal to its neutral, Ik1 is the metallic value and UE about 0 there. Correct model: the grid fault place with the grid's share through Z0 and Z_RE and each other source through its own neutral, which needs a loop for each source (C31) | [ADR 0066](decisions/0066-fault-places-and-grid-earthing.md) §2a | Low: customer sources connect behind the utility incomer, at another node. With C31. Since [ADR 0086](decisions/0086-multiphase-zone-solver.md) stage 3 the solver has a loop for each source. This case is still open |
| C77 | Zone without electrodes: the shortcut gives no correction, while the solve sees the earth coupling that pandapower's one-layer loop leaves out. Equal within 5e-16 Ohm in the test projects, not in general: two unlike parallel return routes dZ = -0.0016 + j0.0055 Ohm; two ideal sources joined by a cable -0.0019 + j0.0040 Ohm | [ADR 0066](decisions/0066-fault-places-and-grid-earthing.md) §4 | Low; removing the shortcut moves results of such zones. Since [ADR 0086](decisions/0086-multiphase-zone-solver.md) stage 3 a zone with several sources is always solved. Open for zones with one source |
| C78 | *LV return earth* (`return_network`) on two-winding transformers only; three-winding transformers and generators keep the automatic rule (TN: neutral network, otherwise body network) | [ADR 0066](decisions/0066-fault-places-and-grid-earthing.md) §5 | Low; add the field per winding where needed |
| C79 | Neutral as CPE (PEN) for TN-C on bus trunking: only Rpe and Xp-pe are used, though the library carries r_n and x_n; add a CPE choice of PE or Neutral (PEN). The *PEN* of the generic line is a symbol only: the calculation and E-21 ignore it. IEC LT cables and overhead lines already support PEN | [ADR 0066](decisions/0066-fault-places-and-grid-earthing.md) §8, [ADR 0067](decisions/0067-network-graphs-results-overlay-and-drawing-modes.md) D1 | **Built 2026-12-23**: *CPE Conductor* on both types; no result of an existing file changes; baseline update (new input) waits for approval. The least section of a PEN (E-04) is not checked for them, as the section of the neutral is not known |
| C80 | Grid earthing without special handling: the return layer at the grid bus always joins the grid neutral earth (no TN-only condition), and the grid neutral is on the named network itself (no copy; its connections still count in the grid's own zone only, owner 2026-12-23); faults at the grid bus as a fault place, faults onto a return conductor open at the far end as a fault place, no value where a zone cannot be solved | Owner, 2026-12-23; [ADR 0066](decisions/0066-fault-places-and-grid-earthing.md) §1 to §3 | **Built 2026-12-23** on `claude/adr-0066-fault-places`, baseline update approved and applied 2026-12-23; changes results (C63) |
| C81 | Transformer *LV return earth* (`return_network`, default *Automatic*) and rule E-19 as a warning, counting electrode entries per group of nodes joined without impedance, entries on one network as one | Owner, 2026-12-23; [ADR 0066](decisions/0066-fault-places-and-grid-earthing.md) §5, §7 | **Built 2026-12-23** on `claude/adr-0066-fault-places`, approved 2026-12-23; E-19 at T1, T2 of `cov_earth_topology` Failed to Warning |
| C82 | *Not checked* for missing data in the rules check (ADR 0065 D3): a fourth group with the missing data named; a device without a trip curve, a rule input that finds no element and a line without a load end still fail | Owner, 2026-12-21 and 2026-12-23; [ADR 0065](decisions/0065-network-lookup-and-calculation-structure.md#d3-as-built) | **Built 2026-12-23** on `claude/adr-0065-stage-5-rules`; 395 verdicts Failed to Not checked over 420 runs ([list](migration/d3-moved-verdicts.md)); baseline updated (`cov_advanced`, `cov_multisheet`), owner approved 2026-12-23 |
| C83 | A line whose nodes are all on its source side (for example fed from both ends, or in a mesh) has no load end, so the disconnection rules find no fault for it and fail it (`cov_earth_topology` W8). The line may be well protected; the rule cannot tell | [ADR 0065](decisions/0065-network-lookup-and-calculation-structure.md#d3-as-built) | Low; needs the fault at both ends of such a line, or the path search of P7. Owner to decide whether it should be Not checked meanwhile |
| C84 | Wording: the caption of P-03 (*Breaker short circuit current < Fault level*) said the opposite of the check, which passes when the breaking capacity is above the fault current. The tooltip of *Disconnection time* said earth fault, though Ik min can be an L-L fault | Review of 2026-12-23, [ADR 0065](decisions/0065-network-lookup-and-calculation-structure.md#review-after-the-stages) | **Fixed 2026-12-23**: P-03 reads *Device breaking capacity > Maximum fault current*. Wording only, no value moved |
| C85 | New grids, transformers and generators: the earth network fields showed no selection, because their lists did not hold the networks just made for the element (also after a paste); the neutral stayed *Solid* with IT as the project default; a new three-winding transformer left two unused earth networks in the project list and had one RE for each winding | Owner, 2026-12-23; [ADR 0047](decisions/0047-earth-networks.md#4a-presets-from-the-declared-system) | **Fixed 2026-12-23**; a new three-winding transformer has one common RE. Affects newly placed elements only; unused networks in existing files stay until the user removes them |
| C86 | Overhead lines of 220 and 380 kV in `line.csv` (4 items): X is that of twin (220 kV) and quad (380 kV) bundles, but R and Imax are those of one conductor, so R is 2 or 4 times too high and Imax as many times too low for such a line. R0g = R and X0g = 3·X, with no earth return. The lines up to 110 kV were corrected | Review 2026-12-23; [ADR 0067](decisions/0067-network-graphs-results-overlay-and-drawing-modes.md) D6 | Decide single or bundled, then R, X, C, Imax and the Carson earth return with the real phase and bundle spacing |
| C87 | Voltage unbalance of a time series with unbalanced power flow: not calculated, so the results overlay and the report schedule *Nodes and busbars* leave it out ([ADR 0071](decisions/0071-report-schedules-drawings-and-shared-overlay-layout.md)) | Report work, 2026-12-23 | New result; needs an ADR and a baseline update |
| C88 | Linux package build takes GLib from the operating system where it is installed, and Pango and GIO from the pixi environment. With an older system GLib, WeasyPrint does not load and the package makes no PDF. `bundle_backend.py` stops at its import check, so such a package is not released unnoticed | Found 2026-12-23 ([validation log](migration/validation.md)) | With `LD_LIBRARY_PATH` set to the `lib` folder of the bundle environment the build is correct. Set this in `modern/bundle_backend.py` for Linux and check it in the *sidecar* workflow |
| C89 | The Is marker is never drawn in the coordination view: it reads the results of the live project, but the analysis writes them to its own copy (`sample.gepro`: five results, no marker) | Review 2026-12-23; [ADR 0075](decisions/0075-combined-protection-coordination-view.md) stage 1 | **Fixed 2026-12-23**. Display only |
| C90 | The prospective peak line of the cut-off peak graph takes the factor n at the current referred to the graph voltage, so it is too low for an LV device drawn at the HV voltage (25 kA at 415 V drawn at 11 kV: 49.9 kA in place of 74.2 kA) | Review 2026-12-23; [ADR 0075](decisions/0075-combined-protection-coordination-view.md) stage 1 | **Fixed 2026-12-23**: one line for each voltage on the graph. Display only; the checks use the node values |
| C91 | Generic gG fuse curves by PCHIP between the gates | [ADR 0074](decisions/0074-generic-gg-fuse-curves-by-monotone-interpolation.md) | **Built 2026-12-23** on `claude/wizardly-franklin-phk4xt`. Before/after values in the ADR; baseline updated 2026-12-24 |
| C92 | Combined coordination view (stages 3 and 4): status intervals, checks and fault ranges in the engine, `protection.study`, stacked plot, protection path | [ADR 0075](decisions/0075-combined-protection-coordination-view.md) | **Built 2026-12-24** on `claude/wizardly-franklin-phk4xt` (stage 3 on 2026-12-23). No result change. Stage 5 is C94, stage 6 is C51 |
| C93 | Test project with let-through data on both sides of a transformer (HT fuse to LV feeder). No pair of the present projects has such data | [ADR 0075](decisions/0075-combined-protection-coordination-view.md) consequences | With C92; see Q06 |
| C94 | Earth fault selectivity: an upstream ground release that trips before a downstream device without one is not checked | [ADR 0076](decisions/0076-selectivity-for-earth-faults.md) | **Built 2026-12-24** on `claude/wizardly-franklin-phk4xt`: results `sel_lg_result` and `sel_lg_open`, checks in the *Ground* mode of the combined view. Baseline approved and applied 2026-12-24. Open: a rule only after review by the owner |
| C95 | Rule L-04 passes any fault current above the end of the line damage curve when the device has no let-through data. Both curves stop at 0.01 s, so nothing is compared there: a 2.5 mm² cable (k²S² 127,449 A²s) below a 16 A MCB passes at 25 kA, where one half-wave alone carries up to 6.25 × 10⁶ A²s | Found 2026-12-23 with [ADR 0075](decisions/0075-combined-protection-coordination-view.md) stage 3 | **Fixed** 2026-12-24 ([ADR 0077](decisions/0077-line-rule-beyond-the-damage-curve.md)): *Not checked* there; 19 verdicts in four coverage projects. Baseline updated. The strips already show *Not proven* |
| C96 | The search for Is goes up in steps of 5 % and can pass over a narrower overlap of the curves. Generic C curve MCB 40 A below a gG fuse 125 A (fault 9 kA): *Not selective* is right, but Is is given as 2145 A, and the overlap starts at 397 A | Found 2026-12-23 with ADR 0075 stage 3 | **Open**: use the points of the curves as `split_range` does. Can lower Is of some pairs; before/after values and approval |
| C97 | The Linux job of CI fails since ADR 0073 (`af8d393`): the lines *Reduced to N %* in `report.txt` of `cov_advanced`, `cov_earth_topology` and `cov_earthing` differ from the baseline by 1 to 3 %. CI and the cloud container give the same values, so the baseline was captured with other fonts | CI run of 2026-12-24 | **Fixed 2026-12-24**: the lines are now those of CI (owner approved). They depend on the fonts of the machine: a capture on another one can differ again |
| C98 | Generators as the only source (DG set as backup): the load flow has no reference source, and the diagnostics stop the run. A generator should be the reference where no grid feeds its part of the network, and a synchronised group should share the load by rating | Issue #19, [ADR 0084](decisions/0084-generator-earth-faults-and-neutral-impedance.md) | **Open**, next step |
| C99 | Unbalanced load flow with generators: model each as a grid with its own X2 and X0, with the angle adjusted to its power. Check that pandapower's source powers are right where X0 differs from X2 | [ADR 0084](decisions/0084-generator-earth-faults-and-neutral-impedance.md), C36 | **Open**, after C98 |
| C100 | Sustained fault current of a generator for the minimum case: X''d holds for the first cycles only, so slow trips may be judged too well | [ADR 0084](decisions/0084-generator-earth-faults-and-neutral-impedance.md) | **Open** |
| C101 | A transformer with an *Isolated* neutral beside an earthed source still counts its zero sequence impedance in pandapower, so the L-G current may be too high | Found by reading the code with [ADR 0084](decisions/0084-generator-earth-faults-and-neutral-impedance.md), not tested | **Open** |
| C102 | DG set library, sets without a published alternator sheet: Kirloskar with a *Kirloskar Green* alternator (KG models), 1010 kVA (LSA 49.3 L11) and 125 kVA with UCI274V, and any 11 kV set; Cummins 40 and 58.5 kVA (S2L1D), 62.5 kVA (UCI224V), 140 to 250 kVA (S3L1D), 750 kVA (HCI634W), 910 and 1010 kVA (HCI634Y, HC6Y), 1250 kVA (HCK6Z), 2250 kVA prime at 415 V (PI734H), 3.3 and 6.6 kV. Stamford alternators without a sheet for winding 311 (S2L1D, S3L1D, UCI274D). Ask Stamford to confirm X'd and X''d of S1L2-N, and the corrected X0 of S5L1D-E4, S6L1D-E4 and HCI544C to F | [ADR 0084](decisions/0084-generator-earth-faults-and-neutral-impedance.md) D7 | **Open**, needs data sheets from the makers |
| C103 | Library equipment without verified data: soft starters, solar inverters, ABB and Siemens breaker curves, aR/gR fuses, K-1 LV/LV transformers, 33/11 kV transformers of 16 and 20 MVA, three-phase medical isolating transformers | [ADR 0088](decisions/0088-equipment-library-sources-and-user-items.md) | **Open**: Needs catalogue tables of the makers |
| C104 | AAAC conductors: the custom line has no aluminium alloy, so the resistance at temperature and the short-circuit withstand would be those of aluminium | [ADR 0088](decisions/0088-equipment-library-sources-and-user-items.md) | **Open**: Needs material data with a source, then the table of IS 398 (Part 4) |
| C105 | No single-phase transformer element. Medical isolating transformers are entered as a bank of three | [ADR 0088](decisions/0088-equipment-library-sources-and-user-items.md) | **Open**: planned in [ADR 0086](decisions/0086-multiphase-zone-solver.md) D6 (stage 5) |
| C106 | The transformer element takes tap limits -2 to +4 by default. IS 1180 has +5 to -10 %, which the library rows give | [ADR 0088](decisions/0088-equipment-library-sources-and-user-items.md) | **Open**: Decide the default |
| C107 | Library rows with vector group Dyn, and the default of the element, give a phase shift of 30°. pandapower counts the shift clockwise, so 30° is Dyn1 and Dyn11 is 330° (checked by calculation 2026-12-26). Matters for angles, and where paths with different transformers meet | [ADR 0088](decisions/0088-equipment-library-sources-and-user-items.md) | **Built 2026-12-26**: 330° for the Dyn rows and new transformers. Open: no check warns when transformers with different phase shifts run in parallel, for example a stored one of 30° beside a new one |
| C108 | pandapower standard types of 110 kV and above are YNd5 and Yy0. The element does not offer these vector groups, and the rows leave the field empty | [ADR 0088](decisions/0088-equipment-library-sources-and-user-items.md) | **Open**: Needs the zero sequence data of these groups |
| C109 | Library rows with *edition not recorded* or *origin not recorded* in the source column (part of the breakers, fuses, bus trunking, ACSR current ratings, load profiles) | [ADR 0088](decisions/0088-equipment-library-sources-and-user-items.md) | **Open**: Compare with the catalogues |
| C110 | K-factor of a transformer against the harmonic currents of its loads is not checked. It needs inputs on loads and transformers | [ADR 0088](decisions/0088-equipment-library-sources-and-user-items.md) | **Not wanted now** (owner, 2026-12-26: no new fields) |
| C111 | *Shift Degree*, *Vector Group* and the HV and LV symbols of a transformer are separate inputs, and nothing checks that they agree. Proposed: a warning in the diagnostics when the shift does not fit the vector group, no change of stored values. Can be built with the open check of C107 | [ADR 0087](decisions/0087-analysis-layers.md) | **Open** |
| C112 | Unbalanced power flow with diversity: the power that a busbar takes off for a three phase asymmetric load in *delta* is given back between phase and neutral, not between the phases. The phase currents above the busbar are then not quite right. Correcting it moves results | Found with [ADR 0086](decisions/0086-multiphase-zone-solver.md) stage 1 | **Open**: needs the owner's decision, as results move |
| C113 | V-08 does not see the laying method *1 phase with neutral* of a custom geometry line | [ADR 0086](decisions/0086-multiphase-zone-solver.md) stage 1 | **Open** |
| C114 | Largest fault on a circuit of phase and neutral: the L-N fault is not calculated, and close to a Dyn transformer it is larger than Ik3 (estimate: up to about 1.11 times). In TN the L-PE value largely covers it. In TT and IT, P-03, selectivity and let-through can use a value that is too low | [ADR 0086](decisions/0086-multiphase-zone-solver.md), *As built: stage 1*, point 4 | **Built 2026-12-27** with stage 3: these checks use the L-N fault. Values approved by the owner (2026-12-27) |
| C115 | IT system, second fault at a board whose exposed parts have no protective conductor to the source and no electrode: a second fault current is shown as if the parts had an ideal connection to earth (example: 1.82 kA). Only the warning E-18 says that RA is not given. The value should be *Not checked* or missing. Correcting it moves results | Found with [ADR 0086](decisions/0086-multiphase-zone-solver.md) stage 2 | **Built 2026-12-27** with stage 3: no value, E-18 is *Not checked*. Values approved by the owner (2026-12-27) |
| C116 | Disconnection of a circuit between two phases (P-01, P-02): the smaller of L-L and L-PE is treated as an earth fault, so the ground curve of a device may be used for a fault between the phases, which it does not see. The disconnection time can then be too short | Found with [ADR 0086](decisions/0086-multiphase-zone-solver.md) stage 3 | **Built 2026-12-27**, [ADR 0091](decisions/0091-each-fault-with-the-curve-that-detects-it.md) part 1, on three phase circuits too (C73). No result of a test project moves. Approved by the owner 2026-12-27 |
| C117 | Transformer protection seen from the HV side (T-02, and the single phase part of L-04 and V-02): a fault of one phase on the LV side uses the L-PE current only. In TT and IT this is very small, while the L-N fault is not checked there | Found with [ADR 0086](decisions/0086-multiphase-zone-solver.md) stage 3 | **Built 2026-12-27**, [ADR 0091](decisions/0091-each-fault-with-the-curve-that-detects-it.md) part 2. No result of a test project moves. Approved by the owner 2026-12-27 |
| C118 | Three phase circuit with a neutral: P-01, P-02 and Ik min do not use the fault between phase and neutral. With a reduced neutral it can be the smallest fault at the far end, and may not be cleared in time. The L-N result shows its current only | Review of [ADR 0086](decisions/0086-multiphase-zone-solver.md) stage 3 | **Built 2026-12-27**, [ADR 0091](decisions/0091-each-fault-with-the-curve-that-detects-it.md) part 3: P-01 and P-02 for faults to earth only, new rule L-09 for L-L and L-N, Ik min with L-N. Ik min of three devices moves, no verdict of an existing rule. Values approved by the owner (2026-12-27). Corrected 2026-12-27 after the owner checked the clauses (part 5): L-09 no longer lets faults of up to 1.45 Iz pass because the rated current of the device is not above Iz. Since 2026-12-28 the smallest fault has to be large enough to trip the device surely |
| C119 | T-02, L-04 and V-02 fail where the largest fault current is above 0 but below the start of the damage curve (`ProtectionModel.contains` compares an empty part of the curve and gives *no*). Such a current does no damage, so the rule should pass. Example: T-02 in TT with a fault to earth of 20 A. The error is on the safe side | Found with [ADR 0091](decisions/0091-each-fault-with-the-curve-that-detects-it.md) part 2 | **Built 2026-12-27**, [ADR 0091](decisions/0091-each-fault-with-the-curve-that-detects-it.md) part 4 (owner decided to correct it). No verdict of a test project moves. Two cases still fail, on the safe side: T-02 between 1 and 2 times the rated current, and V-02 with the largest fault below the locked rotor current. L-09 checks that a fault below the start of the damage curve of a line trips the device (part 5, 2026-12-28) |
| C120 | L-04 fails for every line below an RCCB, also where the breaker or fuse above the RCCB protects it. The rule takes the nearest device that clears a fault, and an RCCB has no line curve. The same holds for the curve checks of T-02, T-03, V-02 and V-03. The error is on the safe side. L-09 passes over the RCCB | Found with [ADR 0091](decisions/0091-each-fault-with-the-curve-that-detects-it.md) part 3 | **Built 2026-12-27**, [ADR 0092](decisions/0092-line-checks-rccb-neutral-and-missing-rating.md) part 1. One verdict of a test project moves, from failed to not checked. Approved by the owner (2026-12-27) |
| C121 | Neutral smaller than the phase conductors: no rule checks the largest L-N fault at the origin of the line against k S of the neutral. L-04 checks the phase conductors only, L-09 the smallest fault only. The neutral can overheat without a message | Found with [ADR 0091](decisions/0091-each-fault-with-the-curve-that-detects-it.md) part 3 | **Built 2026-12-27**, [ADR 0092](decisions/0092-line-checks-rccb-neutral-and-missing-rating.md) part 2, as an extension of L-09. One verdict of a test project moves, from passed to not checked. Approved by the owner (2026-12-27) |
| C122 | L-04 fails for a line without a short-time current rating (field *Isc phase (1s)* 0, as in the NAYY cables of the line library), as its damage curve cannot be drawn. The message does not say that the rating is missing, so it reads as a wrong protective device. L-09 is *Not checked* there and names the rating. The error is on the safe side | Review of [ADR 0091](decisions/0091-each-fault-with-the-curve-that-detects-it.md) part 3 | **Built 2026-12-27**, [ADR 0092](decisions/0092-line-checks-rccb-neutral-and-missing-rating.md) part 3, for L-05 and L-06 too. No verdict of a test project moves. Approved by the owner (2026-12-27) |
| C123 | Unbalanced power flow: the power of a grid lacks the loads that are connected at the node of the grid itself. pandapower leaves them out of `res_ext_grid_3ph` (checked with a small network: 20 kW at the grid and 20 kW behind a line give 20.4 kW). Loads behind a line or transformer are right. Zones that are solved in turns are right too | Found with [ADR 0086](decisions/0086-multiphase-zone-solver.md) stage 4 | **Built 2026-12-27**, [ADR 0086](decisions/0086-multiphase-zone-solver.md), *As built: power of the grid*. Also corrected: two grids at one node each showed the power of both. The power of the grid moves in three test projects, no verdict. Values to be approved by the owner |
| C124 | Unbalanced power flow: the element *Asynchronous Motor* (`element_async_motor`) takes no current. pandapower leaves out a static generator of the type *motor*, without a message. The voltage drop and loading above it are too low. The balanced run has it, and the two motor elements of the load group are right | Found with [ADR 0086](decisions/0086-multiphase-zone-solver.md) stage 4 | **Built 2026-12-27**, [ADR 0086](decisions/0086-multiphase-zone-solver.md), *As built: correction of the asynchronous motor*: connected in delta. Each unbalanced run now checks that the power from the grids is that of the elements and the losses. No project can contain this element, as it is not registered, so no result moves |
| C125 | `cov_advanced` finds no solution in the unbalanced power flow, also with 100 iterations, while the balanced one does. `cov_generation` gives values that are not a number there (generators, C99) | Found with [ADR 0086](decisions/0086-multiphase-zone-solver.md) stage 4 | **Open** |
| C126 | Load flow with an interrupted neutral: which voltages do the loads get. It needs loads as impedances, as constant power has no usable solution. Today such a network is not calculated, and the message names the loads | Found with [ADR 0086](decisions/0086-multiphase-zone-solver.md) stage 4 | **Open** |
| C127 | User manual, *Features*: the table of the analysis options is not shown. The row *Unbalanced (three-phase) power flow* has one entry too many, so Sphinx leaves the table out with an error | Found with the Sphinx build of [ADR 0086](decisions/0086-multiphase-zone-solver.md) stage 4 | **Open** |
| C128 | No rule checks whether the neutral has overcurrent detection where it needs it (IEC 60364-4-43 431.2): a neutral smaller than the phase conductors, harmonics also with a full neutral, and the neutral of every circuit in IT with a distributed neutral (431.2.2), with exceptions. L-07 and L-09 together do not replace it. Input needed on the device: whether it detects overcurrent in the neutral, and at which setting (for example none, half or full). *Poles* (TPN, FP) says only that the neutral is switched | Owner's check of the clauses of [ADR 0091](decisions/0091-each-fault-with-the-curve-that-detects-it.md), 2026-12-27 | **Open**: The owner first decides which edition to follow (2008 or 2023) and checks the wording of 431.2.1 and 431.2.2. The clause named by L-07 (431.2.3) fits 2008 only and is decided with it |
| C129 | Parallel cables are taken to share the current equally: rating, short-time rating and damage curve are those of one cable times their number (L-02, L-04 to L-09). This holds only for cables of the same type, size and length that are laid alike. A fault in one of them does not divide equally, and overload coordination does not cover it (435.1). Nothing in the program says so | Owner's check of the clauses of [ADR 0091](decisions/0091-each-fault-with-the-curve-that-detects-it.md), 2026-12-27 | **Open** |
| C130 | Faults just above the current rating Iz of a line that no rule reports: L-04 passes where the largest fault is not above 1.45 Iz, by the argument that was wrong for L-09. L-09 passes where the smallest fault is not above Iz, though one nearer to the source may never be cleared. Proposed: L-09 also checks the current just above Iz on these lines, L-04 stays. No existing project moves | [ADR 0091](decisions/0091-each-fault-with-the-curve-that-detects-it.md), part 5 | **Built 2026-12-28**, decided by the owner in another way: L-09 fails where the smallest fault is below the current that is sure to trip the device. All nearer faults are larger, so both gaps are closed. No verdict moves |
| C131 | No trip time can be read from a curve whose lower side falls below 0.1 ms (`ProtectionModel.get_time` takes the logarithm of a negative number). This happens for a generic motor breaker (MPCB) with a small rated current and a high breaking capacity, for example 10 A and 16 kA. L-04 and L-09 then fail, on the safe side | Found with [ADR 0091](decisions/0091-each-fault-with-the-curve-that-detects-it.md) part 6. It was so before | **Open** |

## Q. Quality foundations

From [audit §5](audits/2026-12-06-calculations-audit.md#5-suggested-improvements).

| ID | Item | Notes |
| --- | --- | --- |
| Q01 | Traceable data tables: derating and ampacity tables out of `line.py` into versioned data files with table number and edition; unit tests comparing cells with the published values | Done 2026-12-09 (`gelectrical/database/standards/`, `core/standards.py`, `tests/engine/test_standards.py`); no result change; findings C14, C15 |
| Q02 | Standards conformance suite (`tests/engine/test_standards.py`): IEC TR 60909-4 worked examples, IEC 60364-5-52 B.52 spot values, k-factor tables A.54.2–A.54.5, IEC 60269-1 gG gates | Done 2026-12-09 (`tests/engine/test_standards.py`, `tests/services/test_iec60909_4.py`); finding C16 |
| Q03 | Rules: I_B ≤ I_n ≤ I_z, busbar loading, Icw ≥ I_th, adiabatic checks at both cable ends | New rules results; after C08, C09 |
| Q04 | Report appendix of assumptions (c factors, temperatures, X0/X1, derating factors) | Earthing assumptions already in the report |
| Q05 | Default validation: warnings for values outside standard ranges (for example uk below the IEC 60076-5 minimum, generator R per IEC 60909) | |
| Q06 | Review of the test projects (`sample_files/`, `tests/projects/`, `tests/projects/edge/`) behind the regression baseline: list what each project covers and what no project does. Known gaps from the ADR 0047 review: two transformers or lines between the same two nodes, a source out of service with earthing inputs, an open switch or changeover with an electrode or board beyond it (C24), a changeover in position 2. Add coverage projects where a case is missing, so the targeted engine tests become baseline checks | Earthing review done 2026-12-17 ([regression baseline §7.3](migration/regression-baseline.md#73-coverage)): `cov_earth_cases` added (MV chain, TT boards fed from TN, E-23, E-26, earth link) and `cov_earth_faults` (every earthing rule that no project failed or listed); the earthing inputs still unused are listed there. Review of the non-earthing cases open |

## R. Release and migration close-out

| ID | Item | Source | Notes |
| --- | --- | --- | --- |
| R01 | User manual rewrite for the new UI | [Plan M15](migration/implementation-plan.md) | Sphinx pages in `docs/` |
| R02 | Release notes listing every *Changed* row of the feature inventory; owner's final sign-off of M15 | Plan M15 | |
| R03 | Packaged-app checks: A03 drag-and-drop opening and clean-machine check; confirm whether "Windows pending" in ADRs 0020 and 0021 is still open (owner checked the installed Windows build 2026-12-04) | [Feature inventory](migration/feature-inventory.md) | |
| R04 | Distribution (M14): G01 code signing of the Windows installer; G02 Flathub submission and approval of the binary sidecar; G03 Snap store upload; G06 clean-machine checks of the `.deb` and AppImage; ADR 0027 approvals (version number, Flatpak backend source and permissions) | [ADR 0027](decisions/0027-distribution.md), feature inventory G rows | Deferred until the application has stabilised (owner, 2026-12-01) |
| R05 | [Roadmap](roadmap.md) milestone table: update statuses (M1–M15 implemented) | | Done 2026-12-14 |
| R06 | Review of the sample and test projects (`sample_files/`, `tests/projects/`) once the analysis has stabilised: check that each project's earthing inputs (substation earth RE, neutral earthing, electrodes, return conductors, CPE) describe a real installation, since migrated files take RE *Ideal*, *Linked* and PEN cables by default; correct the data and rebaseline with owner approval | Owner, 2026-12-10 (E06) | **Done 2026-12-16** ([ADR 0050](decisions/0050-new-cable-defaults-and-project-earthing-data.md)): new cables armoured XLPE in the ground; sample and test projects corrected; baseline updated 2026-12-16 |

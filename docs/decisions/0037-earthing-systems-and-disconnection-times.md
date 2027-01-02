# 0037. Earthing systems, disconnection times by circuit and IT first fault

- Status: Accepted (owner, 2026-12-08). Scope agreed with the owner on
  2026-12-07 and 2026-12-08 (decisions below). Table 41.1 defaults accepted
  as drafted. §11 (earth electrode resistance in the fault loop) is
  superseded by [ADR 0038](0038-earth-fault-return-path-and-epr.md)
  (owner, 2026-12-08).
- Date: 2026-12-08
- Related: [calculations audit](../audits/2026-12-06-calculations-audit.md)
  (M6, gap 1, improvement 6),
  [ADR 0035](0035-calculation-corrections-high-medium-low.md) (M6 deferred),
  [ADR 0033](0033-iec60909-voltage-factors.md),
  [regression baseline §6](../migration/regression-baseline.md#6-intentional-changes),
  [project format §4](../architecture/project-format.md#4-compatibility-policy-current)

## Context

GElectrical has no explicit earthing system. The only earthing datum is the
busbar field `r_grid` (*Earthing resistance*). `NetworkModel.build_graph`
resolves it per node as the parallel resistance of the nearest upstream
busbars that set it, stopping at transformers, and the line-to-ground short
circuit adds `3·r_grid` to R0 (`model/pandapower.py`). TT and IT systems are
approximated only through this resistance (audit gap 1).

The rules check uses one disconnection time for every circuit,
`max_disc_time` (5 s) in the *Rules Check* project settings (audit M6).
IEC 60364-4-41:2005+A1:2017 Table 41.1 requires shorter times for final
circuits, which depend on the earthing system and on the nominal voltage to
earth U0. TT systems need the RCD condition R_A·I_Δn ≤ 50 V, TN-C systems
forbid RCDs and PEN switching, and IT systems need a first-fault touch
voltage check and an insulation monitoring device. None of these are
checked. RCCB/RCBO earth-fault curves already exist
(`ground_protection_model`), but no rule uses them for TT.

ADR 0035 deferred M6 because it needs planning and UI changes: an earthing
system per busbar and source, a circuit type per line and a time table in
the settings.

## Decision

### Owner decisions

| # | Question | Decision (owner) |
| --- | --- | --- |
| 1 | Where the earthing system is set | On the sources, with a busbar override (2026-12-07) |
| 2 | Old projects | No separate mode: all projects use the Table 41.1 limits and all earthing rules. New rules results in existing projects are approved as new baseline entries. `max_disc_time` stays for circuits above 1 kV (2026-12-08; replaces a *Custom disconnection time* mode agreed on 2026-12-07) |
| 3 | IT depth | First fault only in this pass. The second fault needs a separate calculation module and a later ADR (2026-12-07) |
| 4 | Circuit type | Automatic classification per IEC 60364-4-41 411.3.2.2 (section 3 below), with a manual override (2026-12-07) |
| 5 | Cable capacitance data | No new values in `cable_iec.csv` unless traceable; the existing values come from the Havells cable catalogue, recorded in `source/cable_iec.ods`. Additional capacitance through `it_c_leak_uf` (2026-12-08) |

### 1. Data model

New fields. Element and field codes are permanent; old files without a
field load with its default (project format §4).

| Element | Field | Label | Values, default |
| --- | --- | --- | --- |
| `element_transformer` (LV side), `element_transformer3w` (both secondaries: `earthing_system_mv`, `earthing_system_lv`), `element_generator`, `element_grid` | `earthing_system` | Earthing system | Default, TN-S, TN-C, TN-C-S (grids only), TT, IT; *Default* uses the project setting |
| Same sources | `imd_provided` | IMD provided | bool, False; active only when the resolved system is IT |
| Same sources | `z_imd_ohm` | IMD internal impedance | Ω, blank = infinite; active only for IT |
| Same sources | `it_c_leak_uf` | Additional leakage capacitance to earth | µF, 0; active only for IT |
| `element_busbar` | `earthing_system` | Earthing system | Inherit, TN-C-S, TT; *Inherit* |
| `element_circuitbreaker`, `element_fuse` (on `LINE_ELEMENT_CODES` until the 2026-12-08 review; stored line values are ignored) | `circuit_type` | Circuit type | Auto, Final (socket outlets), Final (fixed equipment), Distribution; *Auto* |
| `LOAD_ELEMENT_CODES` | `supply_type` | Supply type | Socket outlets, Fixed equipment; Socket outlets, motors (`element_async_motor_3ph`, `element_async_motor_1ph`) Fixed equipment |

Project settings:

| Page | Field | Label | Values, default |
| --- | --- | --- | --- |
| Earthing (Rules Check before the 2026-12-08 review) | `default_earthing_system` | Default earthing system | TN-S, TN-C, TT, IT; TN-S |
| Rules Check | `max_disc_time` (existing) | Maximum disconnection time, circuits above 1 kV | value unchanged (5 s default); now used only for circuits with U > 1 kV AC, where Table 41.1 does not apply |
| Earthing | `disc_time_table` | Disconnection times (Table 41.1) | editable table, section 3 |
| Earthing | `tt_use_tn_times` | TT: use TN times where Table 41.1 note applies | bool, False |
| Earthing | `touch_voltage_limit` | Conventional touch voltage limit U_L | V, 50; selection 50, 25 |

Existing fields with a changed label or tooltip only (codes and values
unchanged): busbar `r_grid` becomes *Earth electrode resistance R_A*;
transformer `xn_ohm` and line `c0g_nf_per_km` get the tooltips in section 7.

### 2. Earthing system resolution

Python resolves the earthing system of every node in `NetworkModel`, next to
`gnode_res_mapping`, with the same upstream walk that stops at transformers:

1. A source sets the system of its zone (`earthing_system`, or the project
   default). A transformer starts a new zone on its secondary.
2. A busbar with an override (TN-C-S or TT) sets the system for the nodes
   downstream of it, up to the next override or transformer.
3. The result is stored per node and per element (`earthing_system_res`,
   with the element that defined it) and does not need an analysis run, so
   the UI can show it while editing.

Zones are the connected parts of the network with one resolved system. Each
zone keeps its sources, its overriding busbar (if any), R_A, and for IT the
first-fault data of section 4.

### 3. Disconnection time limit per circuit

Each line and load gets a computed result `disc_time_limit` and its basis
(text). U0 = bus `vn_kv`/√3. Circuits with a nominal voltage above 1 kV AC
are outside IEC 60364-4-41 and use `max_disc_time`. All other circuits use
the classification and table below.

Circuit classification (IEC 60364-4-41 411.3.2.2 to 411.3.2.4; final
circuit per IEC 60050-826):

- **Final circuit**: the circuit supplies current-using equipment or socket
  outlets directly, with no protective device downstream. Otherwise it is a
  **distribution circuit**.
- The rated current of the circuit is In of its protective device, not the
  load current.
- An RCCB gives no overcurrent protection, so it does not start or end a
  circuit ([ADR 0106](0106-rated-current-of-a-circuit-with-an-rccb.md)).
- A device in front of a transformer is not one of the circuit behind it. Without
  a device of its own that circuit has no known rated current and uses the
  distribution time (ADR 0106 D5).
- Table 41.1 applies to final circuits with In ≤ 63 A when any downstream
  load has `supply_type = Socket outlets`, and with In ≤ 32 A when all
  downstream loads are fixed equipment. Other final circuits use the
  distribution time.
- `circuit_type` other than *Auto* on the protective device of the circuit
  overrides the classification for every line and load it protects.

`disc_time_table` default (IEC 60364-4-41 Table 41.1, AC values; owner to
confirm against the edition in the reference folder before implementation):

| U0 | TN | TT |
| --- | --- | --- |
| 50 V < U0 ≤ 120 V | 0.8 s | 0.3 s |
| 120 V < U0 ≤ 230 V (applied up to 253 V, §9) | 0.4 s | 0.2 s |
| 230 V < U0 ≤ 400 V (applied from 253 V) | 0.2 s | 0.07 s |
| U0 > 400 V | 0.1 s | 0.04 s |
| Distribution circuits and final circuits outside 411.3.2.2 | 5 s | 1 s |

With `tt_use_tn_times`, TT circuits use the TN column (Table 41.1 note:
disconnection by an overcurrent device and protective equipotential bonding
of all extraneous-conductive-parts). The inspector shows the basis, for
example "0.4 s: Table 41.1, TN, U0 230 V, final circuit, socket outlets,
In 32 A". The coordination chart draws the limit of the selected element in
place of the single `max_disc_time` line.

### 4. IT first-fault current

New headless function (engine, no pandapower) per IT zone, IEC 60364-4-41
411.6.2:

```
C_total = Σ C_line · length · parallel  +  it_c_leak_uf
Z_e     = Z_IMD ‖ Z_n ‖ 1 / (j · 3ω · C_total)
I_d     = U0 / |Z_e + R_A|
check     R_A · I_d ≤ U_L
```

- C_line is line `c0g_nf_per_km` where entered, otherwise `c_nf_per_km`.
  The operating capacitance C1 is at least the capacitance to earth C0
  (equal for screened cables, C1 = C0 + 3·C_m for unscreened multicore
  cables), so the fallback overestimates I_d. That errs on the safe side for
  the touch voltage check. The result lists which value each line used.
- Z_IMD = `z_imd_ohm` (blank: infinite). Z_n = j·`xn_ohm` of the zone's
  transformer (0 or not a transformer: infinite).
- R_A = resolved `r_grid` of each busbar in the zone; the check runs per
  busbar.
- Per IT busbar results: `it_c_total_uf`, `it_id_a`, `it_u_touch_v`.
- No capacitance and no impedance to earth (C_total = 0, Z_IMD and Z_n
  infinite): the result is *Not verifiable*, never a pass.
- The pandapower short-circuit model and the existing `r_grid` handling are
  unchanged.

### 5. Rules

Results are Fail or Warning as listed. All rules run for every project
(owner decision 2). E-07 and E-09 use `disc_time_limit` (section 3).

| Rule | Zones | Check | Result |
| --- | --- | --- | --- |
| E-01 Illegal transition | all | TN-C-S override below a TN-S, TT or IT source; TT override below IT; TN-C downstream of TN-S | Fail |
| E-02 Conflicting sources | all | Sources with different earthing systems feed one connected zone | Fail |
| E-03 Parallel TN-S sources | TN-S | More than one source in parallel feeds the zone: a single central earthing point is needed | Warning |
| E-04 PEN size | TN-C | PEN (line with `cpe = Neutral`) cross-section `neutral_xsec`·S below 10 mm² Cu or 16 mm² Al (IEC 60364-5-54 543.4.1) | Fail |
| E-05 PEN switching | TN-C | A switching or protective device opens the PEN (poles SPN, DP, TPN, FP) | Fail |
| E-06 RCD in TN-C | TN-C | RCD (RCCB, RCBO or earth-fault protection) in a TN-C part (411.4.5) | Fail |
| E-07 Automatic disconnection, TN | TN-S, TN-C, TN-C-S | Upstream line or ground protection clears I_k1,min within the limit (existing rules *Automatic disconnection time of line/load < X s*, with the per-circuit limit) | Fail |
| E-08 TT touch voltage | TT | R_A · I_Δn > U_L for the upstream RCD (411.5.3) | Fail |
| E-09 Automatic disconnection, TT | TT | RCD or overcurrent device clears within the limit (411.5.3, 411.5.4) | Fail |
| E-10 TT without RCD | TT | No upstream RCD, overcurrent disconnection in time (otherwise E-09 fails) | Warning |
| E-11 IT first fault | IT | R_A · I_d > U_L (411.6.2), section 4 | Fail, or Not verifiable |
| E-12 IT insulation monitoring | IT | `imd_provided` is False (411.6.3.1) | Warning |
| E-13 Additional protection | all | Final circuit with socket outlets, In ≤ 32 A, without an RCD with I_Δn ≤ 30 mA (411.3.3) | Warning |

The CPE adiabatic rules (*CPE conductor sized for fault current* and *for
minimum fault current*) stay as they are. The IT second fault (411.6.4) is
out of scope.

### 6. User interface

The resolution of section 2 runs on topology only. Python returns it with
the diagnostics on each change; Vue only renders it.

- **Schematic labels**: sources always show their system under the
  reference (for example `TN-S`). A busbar shows a label only when it
  overrides, for example `TT  Rg=10Ω`. Labels mark where a system is chosen;
  they are not repeated on every element.
- **Earthing overlay** (View ribbon toggle): busbars, lines and wires tinted
  by resolved system, with a legend. Colours come from theme tokens and are
  checked in light and dark; each system also has a line pattern and a text
  label in the legend, so the overlay does not rely on colour alone.
- **Transition markers** at zone boundaries: sources, TN-C-S split points,
  TT islands, transformers.
- **Inspector**: read-only *Earthing system* on every busbar, line and load
  with its origin, for example "TT (from busbar B3)"; selecting the origin
  selects that element. Lines and loads show `disc_time_limit` with its
  basis.
- **Earthing zones panel**: one row per zone with system, sources, R_A, IMD,
  C_total, I_d and rule violations. Selecting a row selects the zone's
  elements.
- **Settings**: the *Earthing* page shows the default system, the editable
  Table 41.1 times, `tt_use_tn_times` and `touch_voltage_limit`; *Rules
  Check* keeps `max_disc_time` (circuits above 1 kV).

### 7. Tooltips

- `it_c_leak_uf`: "**Additional leakage capacitance to earth (µF, all three
  phases together).** Capacitance to earth of the IT system that the cable
  data does not include, for example EMC/RFI filters of variable-speed
  drives, UPS and electronic equipment; motor windings and other equipment;
  cables with no capacitance in their data (such as PVC wires in conduit).
  GElectrical adds this value to the capacitance of all lines in the IT zone
  and uses the total for the first-fault current I_d in the check
  R_A·I_d ≤ U_L (IEC 60364-4-41 411.6.2). Take values from manufacturer data
  or measurement. 0 means no additional capacitance."
- `z_imd_ohm`: "Internal AC impedance of the insulation monitoring device,
  from the manufacturer data sheet. Fault current also flows through it
  during a first fault. Leave blank if no IMD is fitted or the value is
  unknown (treated as infinite)."
- `imd_provided`: "An insulation monitoring device supervises this IT system
  (IEC 60364-4-41 411.6.3.1). If not, the rules check gives a warning."
- `xn_ohm` (added sentence): "In an IT system this is the intentional neutral
  earthing impedance used for the first-fault current."
- `c0g_nf_per_km` (added sentence): "If 0, the IT first-fault check uses C
  (operating capacitance) instead. This overestimates the earth fault
  current, which errs on the safe side."
- `r_grid`: "Resistance of the earth electrode and protective conductor to
  the exposed-conductive-parts (R_A). Used for TT and IT checks and for the
  line-to-ground fault current where the fault current returns through
  earth. 0 means not given."
- `earthing_system` (source): "Earthing system of the installation supplied
  by this source (IEC 60364-1 312.2). *Default* uses the project setting."
- `earthing_system` (busbar): "*Inherit* takes the system from upstream.
  *TN-C-S* marks the point where the PEN splits into N and PE. *TT* marks an
  installation part with its own earth electrode."
- `circuit_type` (protective device): "Circuit type of the circuit this
  device protects. *Auto* classifies it by IEC 60364-4-41 411.3.2.2: final
  if it supplies loads directly, using In of this device and the supply type
  of the loads."
- `supply_type`: "*Socket outlets* (stricter, 63 A limit) or *Fixed
  equipment* (32 A limit) for the disconnection time of the final circuit."

### 8. Reports, MCP and data

- Report: an earthing zone table (system, sources, R_A, IMD, C_total, I_d)
  and a `disc_time_limit` column in the circuit tables; the assumptions
  appendix lists the capacitance fallback and that equipment leakage is only
  included through `it_c_leak_uf`. Drawing PDF: optional overlay legend.
- MCP: update the `earthing-systems` skill. No new tools; the fields go
  through `drawing.set_fields`.
- `source/cable_iec.ods`: add a source note for `c_nf_per_km` (Havells cable
  catalogue). The 14 rows of *PVC Insulated Copper Condutor, Single Core
  Cable in Conduit* (2x1.5 to 2x25 Y, 4x1.5 to 4x25 Y) stay without
  capacitance: their capacitance to earth depends on the conduit and the
  installation, and no traceable source is available.

### 9. Implementation notes (engine, 2026-12-08)

Engine code: `gelectrical/model/earthing.py` (`EarthingModel`) and
`gelectrical/model/earthingrules.py` (rules E-01 to E-18 as expression
rules of `rulescheck`, reading per-element values through `EarthingView`
as `g`; split out on 2026-12-09, with the generic graph queries `zones`, `zone_graph`,
`busbars_by_node`, `node_electrodes`, `get_upstream_elements` and
`get_check_nodes` moved to `NetworkModel`), fields in `core/fields.py` and the element classes,
results added by `earthingresults.py` (since
[ADR 0065](0065-network-lookup-and-calculation-structure.md) stage 2) after
`PandaPowerModel.update_results`, rules merged in
`rulescheck.electrical_rules_check`. Tests: `tests/engine/test_earthing.py`.
Details fixed during implementation:

- **Table 41.1 settings** are ten float fields of the *Earthing* page (on
  *Rules Check* until the 2026-12-08 review)
  (`disc_time_tn_120`, `_230`, `_400`, `_above`, `_dist`, and the same for
  `tt`) under the heading *Disconnection Times (IEC 60364-4-41 Table 41.1)*,
  not one table field; the settings dialog may lay them out as a grid.
- **U0 bands** use the nominal U0 = Un/√3. The 120 V < U0 ≤ 230 V row ends
  at **253 V** (230 V + 10 %, the IEC 60038 supply tolerance; owner,
  2026-12-08). This aligns 240/415 V networks (India, UK; U0 240 V) with the
  230 V nominal row of IEC 60364-4-41 and IS 732: 0.4 s (TN) and 0.2 s (TT)
  for final circuits, not 0.2 s and 0.07 s. 277/480 V (U0 277 V) stays in the
  400 V row. The 120 V and 400 V row limits get a 1 % tolerance, because U0
  of 120/208 V and 400/690 V lies up to 0.4 % above them.
- **`z_imd_ohm`** 0 means no IMD impedance (infinite); a float field cannot
  be blank. The IT fields are always shown; their tooltips say they apply
  only to IT.
- **E-06** checks RCCB and RCBO devices only. The earth-fault (G) function of
  MCCB/ACB releases sums the phase (and PEN) currents and is not an RCD in
  the sense of 411.4.5.
- **Not verifiable** results are warnings with their own captions: E-08 when
  R_A is 0, E-11 when there is no capacitance, IMD or neutral impedance, or
  R_A is 0.
- **Rules check messages** get a third group *Electrical Rules Check -
  Warnings* (E-03, E-10, E-12, E-13 and the not-verifiable results).
- **Results** on every element: `earthing_system` (for example *TT (from
  B3)*); lines and loads `disc_time_limit` and `disc_time_basis`; IT
  busbars `it_c_total_uf`, `it_id_a`, `it_u_touch_v`.
- **Load circuits**: a load takes the circuit type of the nearest upstream
  line when that line is not *Auto*. In is the smallest rating among the
  nearest upstream circuit breakers and fuses.

### 10. Implementation notes (UI pass, 2026-12-08)

- **Backend query** `drawing.earthing`: resolved system, origin, label and
  region per element (wires included, for the overlay), regions (zone,
  origin, override and parent system, sources, IMD, additional capacitance,
  members) and busbar overrides with their E-01
  validity, from the topology only (`NetworkModel` built without node
  elements; no analysis, nothing changes). Test:
  `tests/services/test_earthing_service.py`.
- **Schematic labels**: a source shows its system under its other labels
  only when it is set explicitly (not *Default*): the element does not know
  the project default, and *Default* would say nothing. The resolved system
  of every element is in the overlay and the inspector. Three-winding
  transformers show `MV …, LV …`. Busbars show an override before `Rg=`.
- **Overlay** (View and Analysis ribbons, *Overlays* > *Earthing*): one
  merged region per zone and per busbar override, drawn behind the symbols.
  The rounded, padded boxes of the region's elements and wires are filled in
  one group (overlaps do not darken) and the outline is the ring between the
  padded boxes and slightly larger ones (an SVG mask), so no polygon union is
  computed. Display *Colour fill* (transparent fill, default) or *Hatch*
  (one hatch per system: diagonal, horizontal, cross, dots, vertical),
  switched in the legend; colours `--eui-chart-1` to `-5` (TN-S, TN-C,
  TN-C-S, TT, IT). The data follows each revision while the overlay is on.
- **Legend and zones panel**: one card over the drawing
  (`EarthingPanel.vue`) with the display switch, the legend (count per
  system on the sheet), the default system, the zones and the overrides
  that are not allowed. A zone row is a *region*: an earthing zone (ends at
  transformers) split at its busbar overrides, so a TN-C zone with a TT
  busbar override shows *TN-C from T1* and *TT from B3 (override below
  TN-C)*. Rows show sources, element count, *Sources differ* and *No IMD*;
  selecting a row selects its elements (a zone row also its sources).
  Transition markers were not added: the region outlines and the labels
  show the transitions. (Revised 2026-12-08 after owner review: regions,
  merged outlines, colour fill, Analysis toggle.)
- **Circuit type on protective devices** (owner, 2026-12-08): the override
  moved from lines to circuit breakers and fuses. On lines, cables in series
  could disagree and each had to be set; the disconnection time belongs to
  the device, and one field covers every line and load under it. The
  automatic rule is unchanged. The line field code stays reserved; stored
  line values are ignored (unreleased).
- **TN-C-S at a source** (owner, 2026-12-08): offered on grids only, meaning
  a utility PEN supply (for example PME) split at the origin. On a
  transformer or generator of the installation it did not say where the PEN
  splits and behaved like TN-S; there it is TN-C at the source and TN-C-S on
  the busbar of the split. The project default no longer offers TN-C-S.
- **Earthing settings page** (owner, 2026-12-08): the default earthing
  system, UL, `tt_use_tn_times` and the Table 41.1 times move from *Rules
  Check* to a new project settings page *Earthing* (after *Simulation*):
  they are design inputs, not pass/fail limits. *Rules Check* keeps
  `line_max_loss`, `max_voltage_drop` and `max_disc_time`. Field codes are
  unchanged. Values stored on *Rules Check* by files of this branch are
  dropped on load (unreleased) and the new defaults apply.
  `EarthingModel` takes the full project fields and reads each page
  itself. Compatibility with older files is handled only at load time
  (project and element fields are laid over the current defaults, unknown
  codes dropped); engine code reads fields at their current place without
  fallbacks.
- **IT fields**: `imd_provided`, `z_imd_ohm` and `it_c_leak_uf` are shown
  only while a side of the source is set to *IT* (like the cable fields that
  follow the protective conductor choice). §2 said "resolved system"; the
  element does not know the project default, so a source left at *Default*
  in a project whose default is IT is set to *IT* to give its IMD data.
- **Inspector**: *Earthing system: TT (from T1)* with *Select origin*
  while the overlay is on.
- **Coordination view**: after an analysis, one limit line per distinct
  `disc_time_limit` of the selected lines and loads (*Disc. time limit W2,
  X1 = 0.4 s*); without results the single `max_disc_time` line as before.
- **Report**: *Earthing systems* subsection of the analysis section (zones,
  sources, IMD, additional capacitance) with the assumptions note.
- **MCP**: the rules and fields are described in the `rules-check-interpretation`
  and `gelectrical-modelling` skills; no separate `earthing-systems` skill and
  no new tools.
- **Data**: `source/cable_iec.ods` has a comment on the `c_nf_per_km`
  header (Havells cable catalogue; PVC wires in conduit without values); the
  exported CSV is unchanged.
- **Coverage project** `tests/projects/cov_earthing.gepro`, built through the
  services by `tools/baseline/build_earthing_project.py`: TN-C with a TN-C-S
  override, IT with IMD and leakage capacitance, TT with and without RCD,
  two TN-S generators in parallel.

### 11. Earth electrode resistance in the fault loop (superseded)

*Superseded by [ADR 0038](0038-earth-fault-return-path-and-epr.md)
(owner, 2026-12-08): one return-path model for LV and MV replaces the
TN/TT special case proposed below. Kept as the record of the finding.*

Current behaviour (legacy, unchanged by this ADR): a busbar `r_grid` (RA)
adds 3·RA to the zero-sequence resistance of every node whose path to its
source reaches that busbar before a transformer (`NetworkModel`
`gnode_res_mapping`, parallel combination of several busbars;
`PandaPowerModel.run_linetoground_sccalc`). The minimum line-to-ground
current feeds the disconnection rules. (RA is defined by
[ADR 0042](0042-earth-electrode-resistance-ra.md) since 2026-12-10;
`gnode_res_mapping` is removed.)

Finding (2026-12-08): in TN systems, PME supplies included, the fault
current returns through the PE/PEN conductor; earth electrodes are in
parallel with that metallic path and carry almost none of it. Adding RA
understates the minimum earth-fault current in TN zones (pessimistic
disconnection checks).

Proposal for review:

- Add RA to the fault loop only for nodes whose resolved earthing system is
  TT; ignore it in TN zones (RA stays an input of E-08 and E-11).
- TT loop: RA + RB; the source electrode RB is not modelled. Either add RA
  only (as now) and record RB as a gap, or add an RB field on sources.
- Possible later rule: PME (grid TN-C-S) open-PEN restrictions for some
  locations (for example BS 7671 for EV charging points).
- Engineering results change in projects with `r_grid` on TN busbars:
  needs before/after values on `sample_files/` and `tests/projects/` and
  owner approval (regression baseline §6).

## Alternatives considered

- **Busbar only with a project default**: simpler, but a source's earthing
  is a property of the source; multi-source projects would need an override
  on each source busbar. Rejected (owner decision 1).
- **Custom disconnection time mode for old projects** (single
  `max_disc_time` for all circuits, agreed on 2026-12-07): would keep old
  disconnection results, but keeps a second code path and settings page for
  results that do not meet IEC 60364-4-41. Custom needs are covered by the
  editable Table 41.1 grid. Dropped (owner, 2026-12-08).
- **Earthing rules only for some projects**: would keep the baseline
  unchanged, but hides TT, TN-C and IT errors. Rejected (owner,
  2026-12-08).
- **IT second fault now**: needs a fault between two phases through two
  exposed parts, which pandapower does not provide. Deferred to a separate
  module (owner decision 3).
- **Fill missing capacitance with typical values**: not traceable. Rejected
  (owner decision 5).
- **Circuit type by load current or protection rating alone**: neither
  matches 411.3.2.2, which needs topology, protective device In and the
  socket/fixed distinction.

## Consequences

- Short-circuit, power flow and cable results do not change.
- Old projects load with `default_earthing_system = TN-S`, all overrides
  *Inherit* and all circuit types *Auto*. Their LV circuits move from the
  single 5 s limit to Table 41.1: 230 V final circuits get 0.4 s, so some
  E-07 checks that passed now fail. MV circuits keep `max_disc_time`. The
  new rules can also add results: with defaults, E-13 warns where a final circuit of In ≤ 32 A has no 30 mA RCD
  (every load other than motors defaults to socket outlets), and E-03 warns
  where TN-S transformers run in parallel. TN-C, TT and IT rules apply only
  where a project sets those systems. The regression baseline compares
  rules results, so the implementation reports the changed and new results
  per project, and the owner approves them as new baseline entries
  (regression baseline §6). Numeric results do not change.
- Equipment leakage capacitance is the user's responsibility through
  `it_c_leak_uf`; the report states this.
- The IT second fault and the neutral current check (audit gap 8) are
  decided in [ADR 0039](0039-it-second-fault.md) and
  [ADR 0040](0040-neutral-current-and-overload.md) (owner, 2026-12-08).

## Verification

- Unit tests (`tests/engine/test_earthing.py`): system resolution through
  transformers and overrides, zone building, circuit classification, Table
  41.1 lookup by U0 band, IT I_d against hand calculations (capacitance
  only, with IMD, with `xn_ohm`, *Not verifiable*), each rule pass and fail.
- New coverage project `tests/projects/cov_earthing.gepro` with TN-S, TN-C,
  TN-C-S, TT (with and without RCD) and IT zones, added to the baseline as
  new data.
- Regression baseline: existing projects keep all numeric results; changed
  E-07 results and new rules results are listed per project and approved by
  the owner before the baseline is updated.
- Services: `pixi run -e test test-services`, `--write-docs` and
  `--write-schemas` for changed DTOs; `tests/services/mcp_tools.json`
  unchanged.
- Frontend: `npm run check`, `npm run e2e`, overlay and inspector checked by
  hand in light and dark, keyboard operation.

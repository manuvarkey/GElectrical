---
name: rules-check-interpretation
description: Meaning and typical remedies of diagnostics and electrical rules check messages (get_messages).
---

# Interpreting messages

`get_messages` returns `diagnostics` (category `Electrical Model`, from
pandapower diagnostics) and `rules` (categories `Electrical Rules Check -
Failed`, `Electrical Rules Check - Warnings` and `Electrical Rules Check -
Passed`). Each message lists the element
`uids` (and node keys) it refers to. Results must be current (`stale` false).
The rules check needs power flow and both short circuit calculations
(`run_analysis` with `powerflow`, `sc_sym`, `sc_gf`, then `run_rules_check`
or `rules_check: true`). Limits come from the project settings pages
`Rules Check` (`line_max_loss` %, `max_voltage_drop` %, `min_load_voltage` and `max_load_voltage` in % of the nominal
voltage, `max_disc_time` s for
circuits above 1 kV) and `Earthing` (`default_earthing_system`,
`touch_voltage_limit` V, `tt_use_tn_times`, the Table 41.1 disconnection
times `disc_time_tn_*`/`disc_time_tt_*`).

Report findings to the user with the element references; propose changes
and make them only when asked. State the limits and assumptions you used.

## Diagnostics

| Message | Meaning | Typical remedy |
| --- | --- | --- |
| No grid or generator in service supplies this part of the network | One message for each such part, with its elements. An inverter (static generator) cannot hold the voltage alone. An error only if no part has a source. The part has no load flow results (`load_flow_note` says why), and L-02, L-03, L-07, T-01, V-01 and V-11 are *Not checked* there. The rules that need a fault current or the breaker above (L-04, L-05, L-06, L-08, L-09, T-02, T-03, P-01, P-02, P-03, V-02, V-03, V-04, E-10, E-13, E-17, E-18) are *Not checked* there too, and E-15 and E-22 unless a high voltage side with a supply belongs to the board (the protective conductor brings the voltage also behind an open switch): tell the user that this part is not checked in the present switch position. The same goes for a part with inverters only, where the reason is that their fault current is not calculated. Other rules are still checked there | Add or connect a source, close switches |
| An unbalanced load flow is not possible with a generator in service (category `Load Flow`) | The part of the network with the generator has no load flow results, and its rules are *Not checked* | Use the balanced load flow for it |
| *Not checked*, missing data: lowest current of a generator during a short circuit (L-06, L-09, P-01, P-02, E-14, E-15, E-17, E-22) | Only generators feed the fault, and `ik_lowest` is 0. The shown smallest fault is too high (`smallest_fault_missing` at the node). A rule that failed already stays failed | Ask the user for the lowest point of the short circuit curve in the alternator's data sheet and for the excitation support; enter it as `ik_lowest`. Never estimate it |
| *Not checked*, missing data: part of the fault current that flows from each side, or through each of several devices | The line is fed from both ends, or two incoming breakers feed the circuit together. How the smallest fault divides between them is not calculated. A rule that failed stays failed | Open one of the supplies in the drawing, run the analysis again, and repeat it for the other one |
| The load flow was run balanced instead of unbalanced (category `Load Flow`) | The named elements, or circuits with wrong phases, do not allow an unbalanced load flow. The values are those of a balanced load, and circuits with one or two phases have no loading, losses or voltage drop | Correct the phases, or take the loads per phase into account by hand |
| The on-load tap changers of these transformers are not simulated (category `Load Flow`) | In an unbalanced load flow and in a time series the taps stay at `tap_pos` | Use the balanced load flow to find the tap position |
| The diversity factors of these busbars are not used (category `Load Flow`) | A load below is also supplied another way (ring, sources in parallel). The currents are without the reduction, on the safe side | Open the ring at the usual place |
| The line to ground short circuit cannot be calculated with these elements (category `Analysis stopped`) | Impedances, XWard equivalents and three-winding transformers have no zero sequence impedance here, and a two-winding transformer needs its `vector_group` | Enter the vector group, or switch off the line to ground short circuit to get the other results. Earth faults are then not checked: say so |
| The load flow found no solution (category `Analysis stopped`) | Usually too much load for the lines and transformers, or a wrong length or impedance | Check these values |
| The current tap position of the transformer is outside its limits / The minimum tap position is above the maximum | `tap_pos`, `tap_min` and `tap_max` do not fit together. An on-load tap changer may then find no position, and the analysis stops with *The load flow found no tap position* | Correct these values |
| The on-load tap changer of ... is at its limit (category `Load Flow`) | The tap cannot bring the voltage nearer to the nominal one. `tap_result` of the transformer gives the final position and its limits (balanced power flow only) | More tap positions, correct `vm_pu` of the grid or the rated voltages, or less load |
| The nominal voltages at the two ends are different | A line or switch joins networks of different nominal voltage | Insert a transformer or correct `vn_kv` |
| A rated voltage of the transformer does not fit to the network connected to it | Transformer `vn_hv_kv`/`vn_lv_kv` differ from the connected networks | Correct the transformer or source voltages |
| R or X is almost zero or very high / The impedance of the transformer is almost zero or very high | Below 0.001 Ohm or above 100 Ohm: a very short line, or a wrong unit | Check `length_km` and impedances, or vk, rated power and voltages of the transformer |
| The nominal voltage here is not known / A value is missing or not possible | Nothing gives this node a voltage, or a field value is missing or non-physical | Inspect the listed elements |
| Several grids, or a grid and a generator, are connected to the same node | Each of them holds the voltage | Same set voltages, or separate them or use a changeover switch |
| These switches are connected in parallel | Switches in parallel between the same nodes | Remove the redundant switch, if it is not intended |
| A load (generator) has a negative power | It feeds (draws) power | Correct the sign, or use the other kind of element |
| The load flow found no solution, but finds one with ... | It converges only with this change: smaller loads, line impedances or capacitances, all switches closed, ... | Check load sizes, line data, source capacity and switch states |
| The earth resistance of ... is out of date / has not been calculated from its electrodes (category `Earthing Design`) | The analysis used a resistance that does not belong to the electrodes of the earthing layout | `run_earthing_design` for the layout, then `run_analysis` again |

## Rules check (failed means a violation)

Each rule message starts with its ID, then the caption; the standard clause, when there is one, follows on a line `Standard: ...`, then `Elements: ...`. IDs are grouped: L lines, T transformers, P protection and selectivity, V voltage and loads, E earthing. A group can be switched off on the `Rules Check` settings page (`check_lines`, `check_transformers`, `check_protection`, `check_voltage_loads`, `check_earthing`); its rules are then not run.

| ID | Rule | Checks | Typical remedies |
| --- | --- | --- | --- |
| L-01 | Current rating given by IS 732 for the size and method | IEC cable size and installation method with a published rating (IS 732:2019 Tables 21 to 32) | Another size or method; sizes above 300 mm² need method F or G |
| L-02 | Line loading % < 100% | Maximum line loading | Larger cable, parallel runs, less load |
| L-03 | Line loss % < limit (the value of the project setting) | Line losses against `line_max_loss` | Larger cable, shorter route |
| L-04 | Line protection by upstream breaker | Two parts for the overcurrent device above (an RCCB is passed over, as in T-02, T-03, V-02 and V-03). The reason starts with the part that fails. *Overload* (433.1): `In`, or the setting Ir of an adjustable breaker, ≤ Iz and I2, the current that is sure to trip the device, ≤ 1.45 Iz. *Short circuit* (434.5.2): trip curve below the cable damage curve, only from the smallest to the largest fault on the line, faults to earth included. If a generator can feed the line alone (also one out of service or behind an open breaker), from 1.45 Iz up, unless it is the only possible source and has `ik_lowest`. A device with let-through data that clears the largest fault in under 0.1 s: the curve check down to 0.1 s, then its let-through I²t (`i2t_lt_3ph`, `i2t_lt_1ph`) ≤ `k2s2_ph` (k²S², or Icw² × 1 s for bus trunking). *Not checked* names the missing data and says that the overload part holds. A magnetic-only device fails the overload part, also if another device protects against overload | Overload: lower `In` or Ir, larger cable. Short circuit: larger cable, different curve, lower instantaneous or earth fault setting, current-limiting device |
| P-01, P-02 | Automatic disconnection of line / load within the permitted time | Upstream device trips within the element's `disc_time_limit` result at the smallest earth fault current (L-G). Faults between live conductors (L-L, L-N) are checked by L-09. Not applied where the devices are not meant to clear an earth fault (IT first fault, MV with a high impedance neutral). The limit follows IEC 60364-4-41 Table 41.1 by earthing system, U0 (230 V row up to 253 V, so 240/415 V gets 0.4 s TN / 0.2 s TT) and circuit type (final: supplies loads directly, In ≤ 63 A with socket outlets or ≤ 32 A fixed equipment; otherwise distribution: 5 s TN / 1 s TT); `disc_time_basis` states the basis. `disc_time` is the device's clearing time at that current (of its overcurrent and earth fault release, the one that trips first) and `disc_time_from` names the current and the device. A device on the other side of a transformer sees the current times vn_node/vn_device | Lower `In`, RCD or earth fault protection, larger conductors (lower loop impedance) |
| L-05, L-06 | Protective conductor withstands the maximum earth fault at the line origin (let-through I²t) / the minimum earth fault at the far end (longest clearing time) | Protective conductor withstands the earth fault for the trip time: maximum earth fault current at the line origin, minimum at the far end (longest trip time). At the maximum, a device with let-through data that clears in under 0.1 s is tested by its let-through I²t ≤ `k2s2_pe` | Larger CPE, faster protection |
| L-07 | Neutral current < Neutral conductor rating | IEC cables with a neutral (`neutral_xsec` > 0 or PEN), unbalanced power flow only (run by itself when a circuit has one or two phases; *Not checked* on a circuit of one phase where it cannot run): √(IN² + (3·h·I)²) ≤ neutral rating, with IN the power-flow neutral current (`i_n_ka_max`), I the largest phase current (`i_ka_max`) and h the 3rd-harmonic content (`perc_3rd_harm`), in a time series both of the same hour; the rating is the phase table rating × `neutral_xsec` × derating | Full-size neutral, balance the single-phase loads, larger cable |
| L-08 | Bus trunking peak withstand current > Peak fault current | Trunking `Ipk` ≥ peak short-circuit current `ip` at its origin, or the cut-off peak `ip_cut_ka` of a current-limiting upstream device with let-through data | Trunking with higher `Ipk`, current-limiting protection (check the conditional rating) |
| L-09 | Short circuits (L-L, L-N) are cleared before the line conductors overheat | The overcurrent device above (an RCCB is passed over) clears the smallest L-L and L-N at the far end of the line within the time the conductors withstand it: t = (k·S/I)² up to 5 s, the damage curve of the line for longer times. L-N is compared with the size of the neutral if that is smaller, and then also up to the largest L-N fault at the origin, by the let-through I²t where the device clears in under 0.1 s and has this data. A current within the rating of the conductors passes. *Not checked* where the neutral is not known. L-04 checks the phase conductors for all faults from 1.45 Iz up. Below that only L-09 checks that a short circuit is cleared | Lower `In`, larger cable, larger neutral |
| T-01 | Transformer loading % < 100% | Transformer loading | Larger transformer, less load |
| T-02 | Transformer protection by upstream breaker | Upstream device protects the transformer damage curve. Always *Not checked* for a single-phase transformer, as T-03: it has no curves | Adjust device settings |
| T-03 | Transformer inrush current coordination with upstream breaker | Device does not trip on inrush | Raise instantaneous setting, change curve |
| V-02, V-03 | Motor protection by upstream breaker / Motor inrush current coordination | Motor damage and starting curves against the device | Motor protection device, curve selection |
| P-03 | Device breaking capacity > Maximum fault current | Device breaking capacity `Isc` (kA) > maximum fault current downstream. Fed from both sides (two sources, transformers in parallel, a ring): > the larger of the two currents that flow through it (`ik_max_ka`). *Found* names solar inverters whose fault current is not included; add about their rated current by hand if the margin is small | Device with higher `Isc` |
| P-04 | Selectivity with upstream device | Fails when the trip curves of a device and the nearest device above it overlap at 0.1 s or more (results `sel_is_ka`, `sel_method`, `sel_result`). Two incoming breakers of one board are not compared | Upstream device with higher rating, setting or delay |
| P-05 | Partial selectivity with upstream device (warning) | Selectivity limit Is below the largest fault after the device: from the maker's selectivity table of the pair (`sel_method` names it; library devices only, upstream pickup settings at their largest), else from the curves, or above the upstream instantaneous trip from let-through energy (upstream fuse), cut-off peak (upstream breaker) or Icw, where the curve files have that data | Devices with maker let-through data, a current-limiting downstream device, an upstream device with higher instantaneous setting or a short-time delay |
| V-01 | Voltage drop % < limit (the value of the project setting) | Voltage drop at the load node, measured from the origin of its voltage level (transformer LV terminals, grid or generator bus), against `max_voltage_drop` | Larger cables, shorter routes, split the load |
| V-04 | Three phase load connected to three phase line | Upstream device poles of a 3-phase load or motor | Use TP/TPN/FP devices |
| V-05 | Phase of the load is set and is part of its circuit | Single-phase loads, motors and static generators, and 3-phase ones on a circuit with one or two phases. Fails for `phase` *As circuit* on a three-phase circuit (no phase is assumed), and for a phase the circuit does not have | Set `phase`, or `circuit_phases` at the start of the circuit |
| V-06 | Phases of the device or line are part of the circuit above | `circuit_phases` against the circuit above: a circuit only loses phases on its way down | Correct `circuit_phases` |
| V-07 | Circuits connected together have the same phases | Closed devices or lines that join circuits with different phases (a short circuit between phases) | Correct `circuit_phases`, or open the tie |
| V-08 | A single-phase cable or overhead line, or a device with one or two poles, needs its circuit phases set | Warning: 1ph cable, custom geometry line of the type *1 phase with neutral*, or SP/SPN/DP device on a circuit with all three phases. The balanced load flow divides the load over three phases there | Set `circuit_phases` |
| V-09 | Generator is not overloaded (S up to Sn, P up to Sn x PF) | Load of each `element_generator` in service from the balanced load flow; the largest hour of a time series. Without a grid, all generators of a part share the load by `sn_mva`, and `p_mw` has no effect. *Not checked* in an unbalanced run | A larger set, or less load |
| V-10 | Generator feeds both active and reactive power into the network | Warning: active power flows back into the set (more solar power than load), or it takes reactive power (leading power factor). In parallel with a grid the reactive power follows from `vm_pu` | Limit the solar power, switch capacitors off, or correct `vm_pu` |
| V-11 | Voltage at the load is from X % to Y % of the nominal voltage (the values of the project settings) | Warning: the voltage at the load is below `min_load_voltage` or above `max_load_voltage` (90 and 110 % unless changed; national supply rules can be stricter). The reason gives the voltage, and in a time series the hour. In an unbalanced run only the phases that the load uses count. Can fail where V-01 passes, as V-01 counts only the drop behind the transformer | Low: correct `tap_pos` of the transformer or `vm_pu` of the grid, larger cables. High: the same, or less solar power |

## Earthing rules (ADR 0037)

Each element result `earthing_system` gives the resolved system and where it
comes from, for example `TT (from B3)`. Sources (grid, generator, transformer
windings) set the system of their zone (`earthing_system`, *Default* = project
setting); a busbar `earthing_system` of `TN-C-S` or `TT` overrides it
downstream.

| ID | Rule | Level | Checks | Typical remedies |
| --- | --- | --- | --- | --- |
| E-01 | Earthing system override allowed below the upstream system | Failed | `TN-C-S` only below TN-C, `TT` not below IT | Correct the busbar override or the source system |
| E-02 | Sources of a zone have the same earthing system | Failed | All sources feeding one zone | Make the source systems equal |
| E-03 | TN-S zone fed by a single source at a time | Warning | Parallel TN-S sources (several N-PE bonds) | Single central earthing point, or a change-over switch |
| E-04 | TN-C: PEN conductor at least 10 sq.mm Cu / 16 sq.mm Al | Failed | Lines with `cpe` = Neutral (PEN) | Larger neutral, TN-C-S split upstream |
| E-05 | TN-C: no switching device opens the PEN conductor | Failed | Poles SPN, DP, TPN, FP in TN-C | TP devices |
| E-06 | TN-C: no RCD in a TN-C system | Failed | RCCB/RCBO in TN-C | Split to TN-C-S upstream of the RCD |
| E-08 | TT: RA x IΔn ≤ UL for the RCD | Failed | RA (impedance from the exposed parts to earth through return conductors and electrodes) times the RCD `I0` | Lower RA, more sensitive RCD; a warning lists RCDs whose exposed parts reach no earth |
| E-10 | TT: load protected by an RCD | Warning | RCD upstream of TT loads | Add an RCD |
| E-11 | IT: RA x Id ≤ UL for the first fault | Failed | Id from the capacitance to earth of the lines plus `it_c_leak_uf`, the IMD impedance `z_imd_ohm` and the neutral impedance (`rn_ohm`, `xn_ohm`); results `it_id_a`, `it_u_touch_v` on busbars. A warning says *not verifiable* without capacitance or RA | Lower RA, give the capacitance data |
| E-12 | IT: insulation monitoring device provided | Warning | `imd_provided` on an IT source | Provide an IMD |
| E-13 | Socket outlet circuit up to 32 A protected by a 30 mA RCD | Warning | Loads with `supply_type` Socket outlets, In ≤ 32 A | 30 mA RCD upstream, or `supply_type` Fixed equipment where true |
| E-14 | Earth potential rise UE of the HV earth within UE permissible (UTp), with no touch voltage measures; if not, provide measures and verify the touch voltages | Failed | UE (`epr_v`) of each HV earth against *UE permissible* (`ue_limit_v` = UTp for the clearing time, no touch voltage measures assumed); shown on HV busbars, grid and substation HV buses included, with the fault duration `ue_limit_t_s` and `ue_limit_basis` (the fault and the device that clears it; with no device drawn, the grid's `fault_clear_time`, else `max_disc_time`). A grid bus returns its own faults through the grid's neutral earth | Lower the earth resistance, faster HV protection, or provide and verify touch voltage measures (EN 50522 Annex C) |
| E-19 | One earth electrode entry per node | Failed | A busbar electrode and a source RE/RB (or two sources) at one node; a transformer RE also counts at its HV node | Enter the combined, measured resistance in one place |
| E-20 | Neutral earthing matches the earthing system | Failed | IT needs *Isolated* or *Impedance*; TN and TT an earthed neutral, on the source or on another source running in parallel with it | Correct `neutral_earthing` or the earthing system |
| E-21 | Line with a PEN conductor feeds a TN-C or TN-C-S system | Warning | IEC cables with `cpe` *Neutral* and custom overhead lines with `cpe` *Neutral (PEN)* | Give the line a separate CPE (or *None (earth return)*), or set the system at its end |
| E-22 | Voltage across LV equipment insulation (U1, U2) from a high voltage earth fault within the permissible limit | Failed | U1 on the LV nodes inside the substation (the transformer's LV node, nodes behind switching devices only, busbars on RE; a node with no busbar is reported on the transformer when no busbar of its substation shows a U1 as bad) and U2 on the other LV busbars fed from a transformer with an HV earth fault result: the voltage between the neutral and the enclosures, plus U0 (√3·U0 in IT). Inside the substation the Table 44.A1 value for the winding's arrangement applies when it is higher. Limit U0 + 1200 V up to 5 s, U0 + 250 V above (result *U1/U2 permissible*, with `u12_limit_t_s` and `u12_limit_basis`) | Lower RE, faster HV protection, change the neutral and body arrangement, or feed the TT board through its own transformer |
| E-15 | Voltage on LV equipment enclosures (Uf) from a high voltage earth fault within the permissible touch voltage | Failed | Uf at each LV busbar outside the substation fed from a transformer with an HV earth fault result, whatever its earthing system; each board has its own entry, the transformer none, from the coupled return path model, for each HV fault against the touch voltage for its clearing time | Lower RE, faster HV protection, more LV electrodes along the PE, or a separate neutral earth RB |
| E-28 | No earth fault current here: the earthing conductors reach no earth electrode or earthed source | Warning | Busbars at nodes whose return conductors reach no electrode and no source; their L-G current is 0 | Enter an electrode beyond the earth-return line, or a return conductor |
| E-29 | Earthed neutral not connected to an earth electrode: choose its neutral earth | Warning | Grids, transformer and generator windings with an earthed `neutral_earthing` and an empty `neutral_network` | Set `neutral_network` (often the winding's `body_network`), or *Isolated* for IT |
| E-30 | PEN has no resistance: R0n must be higher than R | Warning | Generic lines (`element_line`) with `cpe` *Neutral (PEN)* and `r0n_ohm_per_km` not above `r_ohm_per_km`; the fault current shown is too high | Enter R0n and X0n with return through the neutral (about 4·R and 4·X for a neutral the same size as the phases) |

E-17 and E-18 check the second fault of an IT system. An earth fault release or RCD
counts only if its device feeds one circuit, as two faults below one device add up to 0
in it. Else the overcurrent release has to trip. Equipment leakage capacitance (filters,
drives) counts only through `it_c_leak_uf`.

Short circuit uses IEC 60909 in pandapower; maximum and minimum cases depend
on the grid `s_sc_max_mva`/`s_sc_min_mva` and the project LV tolerance
`lv_tol_percent`. Mention these when explaining fault currents.

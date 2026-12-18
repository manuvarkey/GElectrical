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
`Rules Check` (`line_max_loss` %, `max_voltage_drop` %, `max_disc_time` s for
circuits above 1 kV) and `Earthing` (`default_earthing_system`,
`touch_voltage_limit` V, `tt_use_tn_times`, the Table 41.1 disconnection
times `disc_time_tn_*`/`disc_time_tt_*`).

Report findings to the user with the element references; propose changes
and make them only when asked. State the limits and assumptions you used.

## Diagnostics

| Message | Meaning | Typical remedy |
| --- | --- | --- |
| No power source found in the model | No grid, generator or static generator connected | Add or connect a source |
| Disconnected Nodes / Disconnected element | Parts of the network are not fed | Check `get_topology`, close switches, add wires |
| Different voltage levels connected | Elements of different nominal voltage share a node | Insert a transformer or correct `vn_kv` |
| Nominal voltages of transformer ports dont match | Transformer `vn_hv_kv`/`vn_lv_kv` differ from the connected networks | Correct the transformer or source voltages |
| Line impedance values close to zero | Very short or zero-impedance line | Check `length_km` and impedances |
| Invalid values found in model | Missing or non-physical field values | Inspect the listed elements |
| Multiple voltage sources connected to bus | Two sources on one node | Separate them or use a changeover switch |
| Parallel connected switches | Switches in parallel between the same nodes | Remove the redundant switch |
| Overload detected / Optimistic power flow / Line capacitance too high / Switch configuration issue | Power flow converges only with a modified model | Check load sizes, source capacity and switch states |

## Rules check (failed means a violation)

| Rule | Checks | Typical remedies |
| --- | --- | --- |
| Current rating given by IS 732 for the size and method | IEC cable size and installation method with a published rating (IS 732:2019 Tables 21 to 32) | Another size or method; sizes above 300 mm² need method F or G |
| Line loading % < 100% | Maximum line loading | Larger cable, parallel runs, less load |
| Line loss % < X % | Line losses against `line_max_loss` | Larger cable, shorter route |
| Line protection by upstream breaker | Upstream device curve protects the cable damage curve up to the maximum fault current at the line origin, and device `In` ≤ cable rating. A current-limiting device with let-through data that clears that fault in under 0.1 s: the curve check down to 0.1 s, then its let-through I²t (`i2t_lt_3ph`, `i2t_lt_1ph`) ≤ `k2s2_ph` (k²S², or Icw² × 1 s for bus trunking) | Lower `In`, larger cable, different curve, current-limiting device |
| Automatic disconnection time of line / load < X s | Upstream device trips within the element's `disc_time_limit` result at minimum fault current. The limit follows IEC 60364-4-41 Table 41.1 by earthing system, U0 (230 V row up to 253 V, so 240/415 V gets 0.4 s TN / 0.2 s TT) and circuit type (final: supplies loads directly, In ≤ 63 A with socket outlets or ≤ 32 A fixed equipment; otherwise distribution: 5 s TN / 1 s TT); `disc_time_basis` states the basis | Lower `In`, RCD or earth fault protection, larger conductors (lower loop impedance) |
| CPE conductor sized for fault current / for minimum fault current | Protective conductor withstands the earth fault for the trip time: maximum earth fault current at the line origin, minimum at the far end (longest trip time). At the maximum, a device with let-through data that clears in under 0.1 s is tested by its let-through I²t ≤ `k2s2_pe` | Larger CPE, faster protection |
| Neutral current < Neutral conductor rating | IEC cables with a neutral (`neutral_xsec` > 0 or PEN), asymmetric power flow only: √(IN² + (3·h·I)²) ≤ neutral rating, with IN the power-flow neutral current (`i_n_ka_max`), I the largest phase current (`i_ka_max`) and h the 3rd-harmonic content (`perc_3rd_harm`); the rating is the phase table rating × `neutral_xsec` × derating | Full-size neutral, balance the single-phase loads, larger cable |
| Bus trunking peak withstand current > Peak fault current | Trunking `Ipk` ≥ peak short-circuit current `ip` at its origin, or the cut-off peak `ip_cut_ka` of a current-limiting upstream device with let-through data | Trunking with higher `Ipk`, current-limiting protection (check the conditional rating) |
| Transformer loading % < 100% | Transformer loading | Larger transformer, less load |
| Transformer protection by upstream breaker | Upstream device protects the transformer damage curve | Adjust device settings |
| Transformer inrush current coordination with upstream breaker | Device does not trip on inrush | Raise instantaneous setting, change curve |
| Motor protection by upstream breaker / Motor inrush current coordination | Motor damage and starting curves against the device | Motor protection device, curve selection |
| Breaker short circuit current < Fault level | Device breaking capacity `Isc` (kA) ≥ maximum fault current downstream | Device with higher `Isc` |
| Selectivity with upstream device | Fails when the trip curves of a device and the nearest device above it overlap at 0.1 s or more (results `sel_is_ka`, `sel_method`, `sel_result`) | Upstream device with higher rating, setting or delay |
| Partial selectivity with upstream device (warning) | Selectivity limit Is below the largest fault after the device: from the curves, or above the upstream instantaneous trip from let-through energy (upstream fuse), cut-off peak (upstream breaker) or Icw, where the curve files have that data | Devices with maker let-through data, a current-limiting downstream device, an upstream device with higher instantaneous setting or a short-time delay |
| Voltage drop < X % | Voltage drop at the load node, measured from the origin of its voltage level (transformer LV terminals, grid or generator bus), against `max_voltage_drop` | Larger cables, shorter routes, split the load |
| Three phase load connected to three phase line | Upstream device poles of a 3-phase load or motor | Use TP/TPN/FP devices |

## Earthing rules (ADR 0037)

Each element result `earthing_system` gives the resolved system and where it
comes from, for example `TT (from B3)`. Sources (grid, generator, transformer
windings) set the system of their zone (`earthing_system`, *Default* = project
setting); a busbar `earthing_system` of `TN-C-S` or `TT` overrides it
downstream.

| Rule | Level | Checks | Typical remedies |
| --- | --- | --- | --- |
| Earthing system override allowed below the upstream system (E-01) | Failed | `TN-C-S` only below TN-C, `TT` not below IT | Correct the busbar override or the source system |
| Sources of a zone have the same earthing system (E-02) | Failed | All sources feeding one zone | Make the source systems equal |
| TN-S zone fed by a single source at a time (E-03) | Warning | Parallel TN-S sources (several N-PE bonds) | Single central earthing point, or a change-over switch |
| TN-C: PEN conductor at least 10 sq.mm Cu / 16 sq.mm Al (E-04) | Failed | Lines with `cpe` = Neutral (PEN) | Larger neutral, TN-C-S split upstream |
| TN-C: no switching device opens the PEN conductor (E-05) | Failed | Poles SPN, DP, TPN, FP in TN-C | TP devices |
| TN-C: no RCD in a TN-C system (E-06) | Failed | RCCB/RCBO in TN-C | Split to TN-C-S upstream of the RCD |
| TT: RA x IΔn ≤ UL for the RCD (E-08) | Failed | RA (impedance from the exposed parts to earth through return conductors and electrodes) times the RCD `I0` | Lower RA, more sensitive RCD; a warning lists RCDs whose exposed parts reach no earth |
| TT: load protected by an RCD (E-10) | Warning | RCD upstream of TT loads | Add an RCD |
| IT: RA x Id ≤ UL for the first fault (E-11) | Failed | Id from the capacitance to earth of the lines plus `it_c_leak_uf`, the IMD impedance `z_imd_ohm` and the neutral impedance (`rn_ohm`, `xn_ohm`); results `it_id_a`, `it_u_touch_v` on busbars. A warning says *not verifiable* without capacitance or RA | Lower RA, give the capacitance data |
| IT: insulation monitoring device provided (E-12) | Warning | `imd_provided` on an IT source | Provide an IMD |
| Socket outlet circuit up to 32 A protected by a 30 mA RCD (E-13) | Warning | Loads with `supply_type` Socket outlets, In ≤ 32 A | 30 mA RCD upstream, or `supply_type` Fixed equipment where true |
| One earth electrode entry per node (E-19) | Failed | A busbar electrode and a source RE/RB (or two sources) at one node; a transformer RE also counts at its HV node | Enter the combined, measured resistance in one place |
| Neutral earthing matches the earthing system (E-20) | Failed | IT needs *Isolated* or *Impedance*; TN and TT an earthed neutral | Correct `neutral_earthing` or the earthing system |
| Line with a PEN conductor feeds a TN-C or TN-C-S system (E-21) | Warning | IEC cables with `cpe` *Neutral* and custom overhead lines with `cpe` *Neutral (PEN)* | Give the line a separate CPE (or *None (earth return)*), or set the system at its end |
| Voltage across LV equipment insulation (U1, U2) from a high voltage earth fault within the permissible limit (E-22) | Failed | U1 (substation LV equipment) and U2 (installation equipment) from the EPR of the transformer HV node: U1 rises with a separate neutral earth (neutral not on the RE network), U2 with a linked one (neutral on RE) in TT and IT; limit U0 + 1200 V up to 5 s, U0 + 250 V above. A TT busbar fed from a linked TN system is checked too: its neutral rises with RE while its enclosures stay on its own electrode | Lower RE, faster HV protection, change the neutral and body arrangement, or feed the TT board through its own transformer |
| TN: voltage on LV equipment enclosures (Uf) from a high voltage earth fault within the permissible touch voltage (E-15) | Failed | Uf at each TN busbar outside the substation (and the worst on the transformer), from the coupled return path model, for each HV fault against the touch voltage for its clearing time; no entry when no TN board lies outside the substation | Lower RE, faster HV protection, more LV electrodes along the PE, or a separate neutral earth RB |
| No earth fault current here: the earthing conductors reach no earth electrode or earthed source | Warning | Nodes whose return conductors reach no electrode and no source; their L-G current is 0 | Enter an electrode beyond the earth-return line, or a return conductor |
| Earthed neutral not connected to an earth electrode: choose its neutral earth | Warning | Grids, transformer and generator windings with an earthed `neutral_earthing` and an empty `neutral_network` | Set `neutral_network` (often the winding's `body_network`), or *Isolated* for IT |

The IT second fault is not checked. Equipment leakage capacitance (filters,
drives) counts only through `it_c_leak_uf`.

Short circuit uses IEC 60909 in pandapower; maximum and minimum cases depend
on the grid `s_sc_max_mva`/`s_sc_min_mva` and the project LV tolerance
`lv_tol_percent`. Mention these when explaining fault currents.

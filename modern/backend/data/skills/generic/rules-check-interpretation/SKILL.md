---
name: rules-check-interpretation
description: Meaning and typical remedies of diagnostics and electrical rules check messages (get_messages).
---

# Interpreting messages

`get_messages` returns `diagnostics` (category `Electrical Model`, from
pandapower diagnostics) and `rules` (categories `Electrical Rules Check -
Failed` and `Electrical Rules Check - Passed`). Each message lists the element
`uids` (and node keys) it refers to. Results must be current (`stale` false).
The rules check needs power flow and both short circuit calculations
(`run_analysis` with `powerflow`, `sc_sym`, `sc_gf`, then `run_rules_check`
or `rules_check: true`). Limits come from the project settings page
`Rules Check` (`line_max_loss` %, `max_disc_time` s, `max_voltage_drop` %).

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
| Line loading % < 100% | Maximum line loading | Larger cable, parallel runs, less load |
| Line loss % < X % | Line losses against `line_max_loss` | Larger cable, shorter route |
| Line protection by upstream breaker | Upstream device curve protects the cable damage curve up to the maximum fault current at the line origin, and device `In` ≤ cable rating | Lower `In`, larger cable, different curve |
| Automatic disconnection time of line / load < X s | Upstream device trips within `max_disc_time` at minimum fault current | Lower `In`, RCD or earth fault protection, larger conductors (lower loop impedance) |
| CPE conductor sized for fault current / for minimum fault current | Protective conductor withstands the earth fault for the trip time: maximum earth fault current at the line origin, minimum at the far end (longest trip time) | Larger CPE, faster protection |
| Bus trunking peak withstand current > Peak fault current | Trunking `Ipk` ≥ peak short-circuit current `ip` at its origin | Trunking with higher `Ipk`, current-limiting protection (check the conditional rating) |
| Transformer loading % < 100% | Transformer loading | Larger transformer, less load |
| Transformer protection by upstream breaker | Upstream device protects the transformer damage curve | Adjust device settings |
| Transformer inrush current coordination with upstream breaker | Device does not trip on inrush | Raise instantaneous setting, change curve |
| Motor protection by upstream breaker / Motor inrush current coordination | Motor damage and starting curves against the device | Motor protection device, curve selection |
| Breaker short circuit current < Fault level | Device breaking capacity `Isc` (kA) ≥ maximum fault current downstream | Device with higher `Isc` |
| Breaker coordination with upstream | Selectivity between a device and its upstream device | Upstream device with higher rating or delay |
| Voltage drop < X % | Voltage drop at the load node, measured from the origin of its voltage level (transformer LV terminals, grid or generator bus), against `max_voltage_drop` | Larger cables, shorter routes, split the load |
| Three phase load connected to three phase line | Upstream device poles of a 3-phase load or motor | Use TP/TPN/FP devices |

Short circuit uses IEC 60909 in pandapower; maximum and minimum cases depend
on the grid `s_sc_max_mva`/`s_sc_min_mva` and the project LV tolerance
`lv_tol_percent`. Mention these when explaining fault currents.

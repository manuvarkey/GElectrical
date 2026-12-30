---
description: Element codes by group with their ports and main fields.
---

# Element codes

Ports are listed for the vertical orientation in drawing units (relative to
the element origin). `describe_elements` is authoritative.

| Code | Name | Ports | Main fields |
| --- | --- | --- | --- |
| `element_grid` | External Grid | 1 (bottom) | `vn_kv`, `vm_pu`, `s_sc_max_mva`, `s_sc_min_mva`, `rx_max`, `rx_min` |
| `element_generator` | Generator | 1 | `vn_kv`, `p_mw`, `sn_mva`, `cos_phi`, `xdss_pu`, `x0_pu` (earth faults; use the data sheet value), `x2_pu`, `ik_sustained`, `ik_lowest` (fault currents as multiples of the rated current; 0 = not known), `neutral_earthing`, `rn_ohm`, `xn_ohm` |
| `element_staticgenerator` | Static Generator 3ph | 1 | `p_mw`, `q_mvar`, `k` |
| `element_single_phase_staticgenerator` | Static Generator 1ph | 1 | `p_kw`, `q_kvar`, `phase` (as `element_single_phase_load`) |
| `element_transformer` | Transformer | 2 (HV top, LV bottom) | `sn_mva`, `vn_hv_kv`, `vn_lv_kv`, `vk_percent`, `vkr_percent` |
| `element_transformer3w` | 3W Transformer | 3 | `sn_*_mva`, `vn_*_kv`, `vk_*_percent` |
| `element_transformer_1ph` | 1ph Transformer | 2 (primary top, secondary bottom) | `sn_kva`, `phase` (conductors of the primary, as `element_single_phase_load`), `vn_hv_kv`, `vn_lv_kv` (between the two poles), `vk_percent`, `p_load_w`, `p_iron_w`, `i0_percent`, `earthing_system`, `neutral_earthing` |
| `element_circuitbreaker` | Circuit Breaker | 2 | `type`, `subtype`, `poles`, `In`, `Isc`, `closed` |
| `element_fuse` | Fuse | 2 | `type`, `subtype`, `poles`, `In`, `Isc` |
| `element_switch` | Switch | 2 | `closed` |
| `element_contactor` | Contactor | 2 | `poles`, `In`, `closed` |
| `element_co_switch` | Changeover switch | 3 (port 0 common; `model` *Model 1*: common at the top, two ways below; *Model 2*: two supplies at the top, common below) | `model`, `position`, `poles` |
| `element_busbar` | Bus Bar | `n_top` + `n_btm` | `In`, `Isc`, `n_top`, `n_btm`, `width`, `DF` |
| `element_line_cable` | LV Cable (IEC) | 2 | `designation`, `length_km`, `parallel`, `conductor_material`, `insulation_material`, `conductor_cross_section` |
| `element_line` | Line | 2 | `designation`, `length_km`, `r_ohm_per_km`, `x_ohm_per_km` |
| `element_line_custom` | Line (Custom Geometry) | 2 | geometry and material fields |
| `element_line_bus` | Bus Trunking | 2 | `length_km`, `r_ohm_per_km`, `x_ohm_per_km`, `max_i_ka` |
| `element_impedance` / `element_inductance` | Impedance / Inductance | 2 | `rft_pu`, `xft_pu`, `sn_kva` |
| `element_load` | Load 3ph | 1 (top) | `sn_kva`, `cos_phi`, `scaling`, `load_profile` |
| `element_asymmetric_load` | Load 3ph Asymmetric | 1 | `p_a_kw` ... `q_c_kvar` |
| `element_single_phase_load` | Load 1ph | 1 | `sn_kva`, `cos_phi`, `phase` (*As circuit*, `A`, `B`, `C`, `A-B`, `B-C`, `C-A`) |
| `element_async_motor_3ph` / `element_async_motor_1ph` | Motor | 1 | `p_kw`, `efficiency`, `cos_phi`, `k`; 1ph also `phase` |
| `element_shunt_cap`, `element_shunt` | Shunts | 1 | `q_kvar`, `p_kw`, `vn_kv` |
| `element_ward`, `element_xward` | Ward equivalents | 1 | `ps_mw`, `qs_mvar`, `pz_mw`, `qz_mvar` |
| `element_reference`, `element_reference_box` | Cross Reference | 2 | `title`, `sub_title` (link with `link_references`) |
| `element_display_text` | Text | none electrical | `text` |

#!/usr/bin/env python
# -*- coding: utf-8 -*-
#
#  Copyright 2020 Manu Varkey <manuvarkey@gmail.com>
#  
#  This program is free software; you can redistribute it and/or modify
#  it under the terms of the GNU General Public License as published by
#  the Free Software Foundation; either version 2 of the License, or
#  (at your option) any later version.
#  
#  This program is distributed in the hope that it will be useful,
#  but WITHOUT ANY WARRANTY; without even the implied warranty of
#  MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#  GNU General Public License for more details.
#  
#  You should have received a copy of the GNU General Public License
#  along with this program; if not, write to the Free Software
#  Foundation, Inc., 51 Franklin Street, Fifth Floor, Boston,
#  MA 02110-1301, USA.
#  
#  

def print_model_field_dict(program_state):
    print("tooltips = {")
    for code, model in program_state['element_models'].items():
        print("'{}': {}".format(code, "{"))
        for fcode in model(project_settings=program_state['project_settings']).fields:
            print("'{}': '',".format(fcode))
        print('},')
    print('}')

# Earth resistivity of a line (overrides the project value when set)
LINE_SOIL_RESISTIVITY = """Earth resistivity along the route of this line, for its earth return.
0: project value"""

LINE_CIRCUIT_SPACING = """Distance between neighbouring parallel circuits laid side by side, for their coupling through the earth they share.
0: not given (the coupling is left out)"""


# Neutral earthing of a source winding (suffix '', '_mv' or '_lv')
def source_neutral_tooltips(suffix='', impedance=False):
    neutral = """<i>Isolated</i>: IT
<i>Solid</i>: directly earthed"""
    if impedance:
        neutral += """
<i>Impedance</i>: through RN and XN"""
    return {
        'neutral_earthing' + suffix: neutral,
        'neutral_network' + suffix: 'Earth network the neutral is connected to.',
        'body_network' + suffix: 'Substation earth RE: earth network of the transformer tank and HV exposed parts, or of the generator frame.',
    }

tooltips = {
'element_switch': {
'ref': '',
'name': '',
'closed': '',
},
'element_fuse': {
'circuit_type': """Circuit type for the disconnection time (IEC 60364-4-41 Table 41.1).
<i>Auto</i>: final or distribution circuit from the downstream loads""",
'ref': '',
'name': '',
'closed': '',
'custom': 'Whether custom protection model is to be used ?',
'type': '',
'subtype': '',
'prot_curve_type': '',
'prot_0_curve_type': '',
'poles': '',
'Un': 'Rated voltage of fuse unit (L-L)',
'In': 'Rated current of fuse unit',
'Isc': 'Rated short circuit breaking capacity of fuse unit',
'pcurve_l': '',
'I0': '',
'pcurve_g': '',
'sdfu': 'Whether the fuse unit includes a switch disconnector ?',
},
'element_circuitbreaker': {
'circuit_type': """Circuit type for the disconnection time (IEC 60364-4-41 Table 41.1).
<i>Auto</i>: final or distribution circuit from the downstream loads""",
'ref': '',
'name': '',
'closed': '',
'custom': 'Whether custom protection model is to be used ?',
'type': '',
'subtype': '',
'prot_curve_type': '',
'prot_0_curve_type': '',
'poles': '',
'Un': 'Rated voltage of circuit breaker unit (L-L)',
'In': 'Rated current of circuit breaker unit',
'Isc': 'Rated short circuit breaking capacity of fuse unit',
'pcurve_g': '',
'pcurve_l': '',
'I0': 'Ground fault rated current of circuit breaker unit',
'pcurve_g': '',
'drawout': 'Whether the circuit breaker is of draw out type ?',
},
'element_contactor': {
'ref': '',
'name': '',
'type': '',
'poles': '',
'Un': 'Rated voltage (L-L)',
'In': 'Rated current',
'closed': '',
'custom': 'Whether custom protection model is to be used ?',
'trip_unit':  'Whether overload relay is provided/ enabled ?',
'prot_curve_type': 'Trip curve used for overload protection',
'Isc': 'Rated short circuit breaking capacity of contactor',
},
'element_co_switch': {
'ref': '',
'name': '',
'type': '',
'poles': 'Poles switched. TPN and FP also switch the neutral, needed where both sources earth their own neutral',
'Un': 'Rated voltage (L-L)',
'In': 'Rated current',
'model': '',
'position': '',
},
'element_busbar': {
'ref': '',
'In': 'Rated current of busbar',
'Isc': 'Rated short circuit current of busbar (1s)',
'n_top': 'Number of connection points at top',
'n_btm': 'Number of connection points at bottom',
'width': 'Width of each bay',
'DF': 'Diversity factor of the bus, for <b>Power flow with diversity</b> only.',
'earth_network': """Earth network of the exposed parts at this busbar (RA on LV busbars, RE above 1 kV).
<i>None</i>: earthed only through the protective conductors""",
'earthing_system': """Earthing system at this busbar.
<i>Inherit</i>: from upstream
<i>TN-C-S</i>: PEN split point
<i>TT</i>: own earth electrode RA""",
},
'element_grid': {
'ref': '',
'name': '',
'vm_pu': 'Per unit voltage set point of external grid',
'va_degree': 'Voltage angle set point of external grid',
'vn_kv': 'Rated voltage (L-L)',
's_sc_max_mva': 'Maximum short circuit power provision',
's_sc_min_mva': 'Minimum short circuit power provision',
'rx_max': 'Maximum R/X ratio of short-circuit impedance',
'rx_min': 'Minimum R/X ratio of short-circuit impedance',
'r0x0_max': 'Maximum R0/X0 ratio to calculate zero sequence internal impedance',
'r0x0_min': 'Minimum R0/X0 ratio to calculate zero sequence internal impedance',
'x0x_max': 'Maximum X0/X-ratio to calculate zero sequence internal impedance',
'x0x_min': 'Minimum X0/X-ratio to calculate zero sequence internal impedance',
'in_service': '',
'neutral_earthing': """<i>Isolated</i>: IT
<i>Solid</i>: earthed through its neutral earth network""",
'neutral_network': """Earth network the grid neutral is on (RB).
An ideal one (0 Ohm) for a neutral earthed at many points.""",
'earthing_system': """Earthing system of the supplied installation.
<i>Default</i>: project setting
<i>TN-C-S</i>: utility PEN (for example PME) split at the origin""",
'imd_provided': """IT system supervised by an insulation monitoring device (IEC 60364-4-41 411.6.3.1).""",
'z_imd_ohm': """IMD internal AC impedance (data sheet), IT only.
0: none or not known""",
'it_c_leak_uf': """Extra capacitance to earth not in the cable data (filters, equipment), all phases together. IT only.""",
'neutral_distributed': """Neutral conductor distributed with the IT system: second fault checked with U0 instead of U. IT only.""",
},
'element_reference': {
'ref': 'This value is used to link references',
'sheet': 'Sheet to which reference is linking',
'title': '',
'sub_title': '',
},
'element_reference_box': {
'ref': 'This value is used to link references',
'sheet': 'Sheet to which reference is linking',
'title': '',
'sub_title': '',
'width': '',
},
'element_transformer': {
'ref': '',
'name': '',
'sn_mva': 'Rated apparent power of the transformer',
'vn_hv_kv': 'Rated voltage at high voltage bus (L-L)',
'vn_lv_kv': 'Rated (no-load) voltage of the low voltage winding (L-L), for example 0.433 kV for IS 1180 transformers',
'vn_lv_sys_kv': 'Nominal system voltage of the LV network (L-L), for example 0.415 kV.',
'vkr_percent': 'Real component of short circuit voltage',
'vk_percent': 'Short circuit voltage',
'vkr0_percent': 'Real part of zero sequence relative short-circuit voltage',
'vk0_percent': 'Zero sequence relative short-circuit voltage',
'mag0_percent': 'z_mag0 / z0 ratio between magnetizing and short circuit impedance (zero sequence)',
'mag0_rx': 'Zero sequence magnetizing r/x ratio',
'si0_hv_partial': 'Zero sequence short circuit impedance distribution in high voltage side',
'shift_degree': 'Transformer phase shift angle',
'vector_group': 'Vector Group of transformer (required for determining zero sequence model of transformer)',
'pfe_kw': 'Iron losses',
'i0_percent': 'Open loop losses in percent of rated current',
'sym_hv': '',
'sym_lv': '',
'tap_side': '',
'tap_min': '',
'tap_max': '',
'tap_pos': '',
'tap_step_percent': '',
'oltc': '',
'rn_ohm': 'Resistance of the neutral earthing impedance.',
'xn_ohm': 'Reactance of the neutral earthing impedance.',
**source_neutral_tooltips(impedance=True),
'dcurve': '',
'earthing_system': """Earthing system of the supplied installation.
<i>Default</i>: project setting
<i>TN-C</i>: PEN split downstream (set <i>TN-C-S</i> on that busbar)""",
'imd_provided': """IT system supervised by an insulation monitoring device (IEC 60364-4-41 411.6.3.1).""",
'z_imd_ohm': """IMD internal AC impedance (data sheet), IT only.
0: none or not known""",
'it_c_leak_uf': """Extra capacitance to earth not in the cable data (filters, equipment), all phases together. IT only.""",
'neutral_distributed': """Neutral conductor distributed with the IT system: second fault checked with U0 instead of U. IT only.""",
},
'element_transformer3w': {
'ref': '',
'name': '',
'sn_hv_mva': 'Rated apparent power on high voltage side',
'sn_mv_mva': 'Rated apparent power on medium voltage side',
'sn_lv_mva': 'Rated apparent power on low voltage side',
'vn_hv_kv': 'Rated voltage at high voltage bus (L-L)',
'vn_mv_kv': 'Rated (no-load) voltage of the medium voltage winding (L-L)',
'vn_lv_kv': 'Rated (no-load) voltage of the low voltage winding (L-L)',
'vn_mv_sys_kv': 'Nominal system voltage of the MV network (L-L).',
'vn_lv_sys_kv': 'Nominal system voltage of the LV network (L-L).',
'vk_hv_percent': 'Short circuit voltage from high to medium voltage',
'vk_mv_percent': 'Short circuit voltage from medium to low voltage',
'vk_lv_percent': 'Short circuit voltage from high to low voltage',
'vkr_hv_percent': 'Real part of short circuit voltage from high to medium voltage',
'vkr_mv_percent': 'Real part of short circuit voltage from medium to low voltage',
'vkr_lv_percent': 'Real part of short circuit voltage from high to low voltage',
'pfe_kw': 'Iron losses',
'i0_percent': 'Open loop losses',
'shift_mv_degree': 'Transformer phase shift angle at the MV side',
'shift_lv_degree': 'Transformer phase shift angle at the LV side',
'sym_hv': '',
'sym_mv': '',
'sym_lv': '',
'earthing_system_mv': """Earthing system supplied by the MV winding.
<i>Default</i>: project setting""",
'earthing_system_lv': """Earthing system supplied by the LV winding.
<i>Default</i>: project setting""",
**source_neutral_tooltips('_mv'),
**source_neutral_tooltips('_lv'),
'imd_provided': """IT windings supervised by an insulation monitoring device (IEC 60364-4-41 411.6.3.1).""",
'z_imd_ohm': """IMD internal AC impedance (data sheet), IT only.
0: none or not known""",
'it_c_leak_uf': """Extra capacitance to earth not in the cable data (filters, equipment), all phases together. IT only.""",
'neutral_distributed': """Neutral conductor distributed with the IT system: second fault checked with U0 instead of U. IT only.""",
},
'element_load': {
'ref': '',
'name': '',
'sn_kva': '',
'cos_phi': 'Power factor of load',
'scaling': 'Scaling factor for active and reactive power',
'mode': 'Whether load is inductive or capacitive ?',
'in_service': '',
'load_profile': 'Daily load profiles are used in <b>Time series</b> power analysis to model variation of load/ power generation over the day.',
'supply_type': """Supply type of the final circuit, for the disconnection time.
<i>Socket outlets</i>: Table 41.1 time up to 63 A; 30 mA RCD up to 32 A
<i>Fixed equipment</i>: Table 41.1 time up to 32 A""",
},
'element_asymmetric_load': {
'ref': '',
'name': '',
'sn_kva': '',
'p_a_kw': 'The active power for Phase A load',
'p_b_kw': 'The active power for Phase B load',
'p_c_kw': 'The active power for Phase C load',
'q_a_kvar': 'The reactive power for Phase A load',
'q_b_kvar': 'The reactive power for Phase B load',
'q_c_kvar': 'The reactive power for Phase C load',
'scaling': 'Scaling factor for active and reactive power',
'type': 'Type variable to classify three ph load: delta/wye',
'in_service': '',
'load_profile': 'Daily load profiles are used in <b>Time series</b> power analysis to model variation of load/ power generation over the day.',
'supply_type': """Supply type of the final circuit, for the disconnection time.
<i>Socket outlets</i>: Table 41.1 time up to 63 A; 30 mA RCD up to 32 A
<i>Fixed equipment</i>: Table 41.1 time up to 32 A""",
},
'element_single_phase_load': {
'ref': '',
'name': '',
'sn_kva': '',
'cos_phi': 'Power factor of load',
'scaling': 'Scaling factor for active and reactive power',
'phase': '',
'mode': 'Whether load is inductive or capacitive ?',
'in_service': '',
'load_profile': 'Daily load profiles are used in <b>Time series</b> power analysis to model variation of load/ power generation over the day.',
'supply_type': """Supply type of the final circuit, for the disconnection time.
<i>Socket outlets</i>: Table 41.1 time up to 63 A; 30 mA RCD up to 32 A
<i>Fixed equipment</i>: Table 41.1 time up to 32 A""",
},
'element_line': {
'circuit_spacing_m': LINE_CIRCUIT_SPACING,
'soil_resistivity': LINE_SOIL_RESISTIVITY,
'ref': '',
'name': '',
'length_km': '',
'conductor_material': '',
'insulation_material': '',
'r_ohm_per_km': 'Resistance of the line',
'x_ohm_per_km': 'Inductance of the line',
'c_nf_per_km': 'Capacitance of the line',
'g_us_per_km': 'Dielectric conductance of the line',
'r0n_ohm_per_km': 'Zero sequence resistance with return through the neutral (load flow)',
'x0n_ohm_per_km': 'Zero sequence reactance with return through the neutral (load flow)',
'c0n_nf_per_km': 'Zero sequence capacitance of the line for neutral',
'r0g_ohm_per_km': 'Zero sequence resistance with return through the armour, screens or PE alone (no earth path)',
'x0g_ohm_per_km': 'Zero sequence reactance with return through the armour, screens or PE alone (no earth path)',
'c0g_nf_per_km': 'Zero sequence capacitance (earth return). 0: C used for the IT first fault.',
'working_temp_degree': 'Line working temperature',
'endtemp_degree': 'Short-Circuit end temperature of the line',
'max_i_ka': 'Current carrying capacity of the cable in the reference installation method',
'phase_sc_current_rating': 'Short-Circuit current rating of phase conductor (1s)',
'cpe_sc_current_rating': 'Short-Circuit current rating of phase ciruit protective earthing conductor (1s)',
'df': 'Derating factor',
'designation': '',
'type': '',
'parallel': '',
'dcurve': '',
'in_service': '',
'return_distance_mm': 'Distance D from the phase conductors to the return conductor (armour, screens or PE), for the earth path in parallel with it. 0: not known, no earth path',
'return_conductor': """Return conductor, with R0g and X0g as its loop. Shown once D is known and R0g is above R.
<i>Connected at both ends</i>: shares the earth fault current with the ground
<i>Not connected</i>: earth return only, worked out from D
<i>Connected at source end only</i>: earth return for faults at the nodes; a fault onto it returns through it
<i>Connected at load end only</i>: earth return, on the earth of the receiving board""",
'r0e_ohm_per_km': 'Zero sequence resistance with earth return, worked out from D and the earth resistivity',
'x0e_ohm_per_km': 'Zero sequence reactance with earth return, worked out from D and the earth resistivity',
},
'element_line_cable': {
'circuit_spacing_m': LINE_CIRCUIT_SPACING,
'soil_resistivity': LINE_SOIL_RESISTIVITY,
'ref': '',
'name': '',
'length_km': '',
'conductor_material': '',
'insulation_material': '',
'r_ohm_per_km': 'Resistance of the line',
'x_ohm_per_km': 'Inductance of the line',
'c_nf_per_km': 'Capacitance of the line',
'g_us_per_km': 'Dielectric conductance of the line',
'r0n_ohm_per_km': 'Zero sequence resistance of the line for neutral',
'x0n_ohm_per_km': 'Zero sequence inductance of the line for neutral',
'c0n_nf_per_km': 'Zero sequence capacitance of the line for neutral',
'r0g_ohm_per_km': 'Zero sequence resistance of the line for protective earth return',
'x0g_ohm_per_km': 'Zero sequence inductance of the line for protective earth return',
'c0g_nf_per_km': 'Zero sequence capacitance (earth return). 0: C used for the IT first fault.',
'working_temp_degree': 'Line working temperature',
'endtemp_degree': 'Short-Circuit end temperature of the line',
'max_i_ka': 'Current carrying capacity of the cable in the reference installation method',
'phase_sc_current_rating': 'Short-Circuit current rating of phase conductor (1s)',
'cpe_sc_current_rating': 'Short-Circuit current rating of phase ciruit protective earthing conductor (1s)',
'dfs': """Derating factors of the current rating.
Ca: ambient temperature
Cg: grouping
Ci: thermal insulation or soil
Ch: harmonics""",
'df': 'Derating factor',
'designation': '',
'type': '',
'parallel': '',
'dcurve': '',
'in_service': '',
'conductor_cross_section': '',
'neutral_xsec': '',
'type_of_cable': '',
'cpe': """Protective conductor run with each cable.
<i>None</i>: no conductor, earth return""",
'return_conductor': """<i>Connected at both ends</i>: carries the earth fault current back
<i>Not connected</i>: earth return only
<i>Connected at source end only</i>: on the supply side earth; a fault onto it is cleared
through it (TT board fed from TN: insulate it from the TT enclosure)
<i>Connected at load end only</i>: on the earth of the receiving board; a fault onto it
returns through that board's electrode""",
'armour_material': '',
'armour_cross_section': '',
'cpe_material': '',
'cpe_insulation': '',
'cpe_cross_section': '',
'laying_type': '',
'laying_type_sub': '',
'no_in_group': '',
'no_of_layers': '',
'ambient_temp': '',
'ground_temp': '',
'soil_thermal_resistivity': '',
'user_df': 'Additional derating factor',
'armour_sc_current_rating': 'Short-Circuit current rating of armour',
'ext_cpe_sc_current_rating': 'Short-Circuit current rating of external ciruit protective earthing conductor',
},
'element_line_custom': {
'circuit_spacing_m': LINE_CIRCUIT_SPACING,
'soil_resistivity': LINE_SOIL_RESISTIVITY,
'ref': '',
'name': '',
'length_km': '',
'conductor_material': '',
'insulation_material': '',
'r_ohm_per_km': 'Resistance of the line',
'x_ohm_per_km': 'Inductance of the line',
'c_nf_per_km': 'Capacitance of the line',
'g_us_per_km': 'Dielectric conductance of the line',
'r0n_ohm_per_km': 'Zero sequence resistance of the line for neutral',
'x0n_ohm_per_km': 'Zero sequence inductance of the line for neutral',
'c0n_nf_per_km': 'Zero sequence capacitance of the line for neutral',
'r0g_ohm_per_km': 'Zero sequence resistance of the line for protective earth return',
'x0g_ohm_per_km': 'Zero sequence inductance of the line for protective earth return',
'c0g_nf_per_km': 'Zero sequence capacitance (earth return). 0: C used for the IT first fault.',
'working_temp_degree': 'Line working temperature',
'endtemp_degree': 'Short-Circuit end temperature of the line',
'max_i_ka': 'Current carrying capacity of the cable in the reference installation method',
'phase_sc_current_rating': 'Short-Circuit current rating of phase conductor (1s)',
'cpe_sc_current_rating': 'Short-Circuit current rating of phase ciruit protective earthing conductor (1s)',
'df': 'Derating factor',
'designation': '',
'type': '',
'parallel': '',
'dcurve': '',
'in_service': '',
'laying_type': '',
'conductor_cross_section': '',
'dims_d': '',
'dims_dia': '',
'dims_d1': '',
'dims_d2': '',
'dims_d3': '',
'cpe': """<i>Neutral (PEN)</i>: neutral is a PEN and carries the earth fault current back
<i>None (earth return)</i>: earth return only""",
'return_conductor': """Armour or screens.
<i>Connected at both ends</i>: carry the earth fault current back (also cross-bonded)
<i>Not connected</i>: earth return only
<i>Connected at source end only</i>, <i>load end only</i>: single point bonded; carry
only the current of a fault onto themselves, back to the connected end""",
'armour_material': '',
'armour_cross_section': '',
'screen_material': '',
'screen_cross_section': 'Screen cross-section of one core',
'screen_dia': 'Mean diameter of the metallic screen',
'user_df': 'Additional derating factor',
},
'element_line_bus': {
'soil_resistivity': LINE_SOIL_RESISTIVITY,
'ref': '',
'name': '',
'length_km': '',
'conductor_material': '',
'insulation_material': '',
'r_ohm_per_km': 'Resistance of the line',
'x_ohm_per_km': 'Inductance of the line',
'c_nf_per_km': 'Capacitance of the line',
'g_us_per_km': 'Dielectric conductance of the line',
'r0n_ohm_per_km': 'Zero sequence resistance of the line for neutral',
'x0n_ohm_per_km': 'Zero sequence inductance of the line for neutral',
'c0n_nf_per_km': 'Zero sequence capacitance of the line for neutral',
'r0g_ohm_per_km': 'Zero sequence resistance of the line for protective earth return',
'x0g_ohm_per_km': 'Zero sequence inductance of the line for protective earth return',
'c0g_nf_per_km': 'Zero sequence capacitance (earth return). 0: C used for the IT first fault.',
'working_temp_degree': 'Line working temperature',
'endtemp_degree': 'Short-Circuit end temperature of the line',
'max_i_ka': 'Current carrying capacity of the cable in the reference installation method',
'phase_sc_current_rating': 'Short-Circuit current rating of phase conductor (1s)',
'cpe_sc_current_rating': 'Short-Circuit current rating of phase ciruit protective earthing conductor (1s)',
'df': 'Derating factor',
'designation': '',
'type': '',
'parallel': '',
'dcurve': '',
'in_service': '',
'r_n_ohm_per_km': 'Resistance of neutral conductor',
'x_n_ohm_per_km': 'Inductance of neutral conductor',
'r_pe_ohm_per_km': 'Resistance of the protective conductor (PE): enclosure, PE bar, or both in parallel',
'x_p_pe_ohm_per_km': 'Reactance of the fault loop from a phase to the protective conductor (PE)',
'width_mm': 'Outside width of the bus trunking. With the height, it gives the coupling with a current in the ground. 0: not known',
'height_mm': 'Outside height of the bus trunking. With the width, it gives the coupling with a current in the ground. 0: not known',
'return_conductor': """Protective conductor (PE). Shown once the width and height are known.
<i>Connected at both ends</i>: carries the earth fault current back, shared with the ground
<i>Not connected</i>: earth return only
<i>Connected at source end only</i>: on the supply side earth
<i>Connected at load end only</i>: on the earth of the receiving board""",
'i_cw': 'Rated short-time withstand current (1s)',
'i_pk': 'Rated peak withstand current',
'i_cw_pe': 'Rated short-time withstand current (1s) of the protective circuit. 0: same as Icw.',
},
'element_impedance': {
'ref': '',
'name': '',
'rft_pu': 'Resistance of the impedance',
'xft_pu': 'Reactance of the impedance',
'rft0_pu': 'Zero sequence resistance of the impedance',
'xft0_pu': 'Zero sequence reactance of the impedance',
'sn_kva': 'Rated apparent power for the impedance',
'in_service': '',
},
'element_inductance': {
'ref': '',
'name': '',
'rft_pu': 'Resistance of the impedance',
'xft_pu': 'Reactance of the impedance',
'rft0_pu': 'Zero sequence resistance of the impedance',
'xft0_pu': 'Zero sequence reactance of the impedance',
'sn_kva': 'Rated apparent power for the impedance',
'in_service': '',
},
'element_shunt_cap': {
'ref': '',
'name': '',
'p_kw': 'Shunt active power',
'q_kvar': 'Shunt reactive power',
'vn_kv': 'Rated voltage of the shunt element (L-L)',
'in_service': '',
},
'element_generator': {
'ref': '',
'name': '',
'vm_pu': 'Voltage set point of the generator',
'vn_kv': 'Rated voltage of the generator (L-L)',
'p_mw': 'Real power of the generator',
'sn_mva': 'Nominal power of the generator',
'cos_phi': 'Rated generator cosine phi',
'xdss_pu': 'Subtransient generator reactance in per unit',
'rdss_ohm': 'Subtransient generator resistence in ohm',
'in_service': '',
'earthing_system': """Earthing system of the supplied installation.
<i>Default</i>: project setting
<i>TN-C</i>: PEN split downstream (set <i>TN-C-S</i> on that busbar)""",
'imd_provided': """IT system supervised by an insulation monitoring device (IEC 60364-4-41 411.6.3.1).""",
'z_imd_ohm': """IMD internal AC impedance (data sheet), IT only.
0: none or not known""",
'it_c_leak_uf': """Extra capacitance to earth not in the cable data (filters, equipment), all phases together. IT only.""",
'neutral_distributed': """Neutral conductor distributed with the IT system: second fault checked with U0 instead of U. IT only.""",
**source_neutral_tooltips(),
},
'element_async_motor_3ph': {
'ref': '',
'name': '',
'sn_kva': '',
'cos_phi': 'Power factor of load',
'scaling': 'Scaling factor for active and reactive power',
'mode': 'Whether load is inductive or capacitive ?',
'in_service': '',
'load_profile': 'Daily load profiles are used in <b>Time series</b> power analysis to model variation of load/ power generation over the day.',
'p_kw': 'Mechanical (shaft) rated power',
'efficiency': 'Efficiency at the operating point. Electrical input power = mechanical power / efficiency.',
'vn_kv': 'Rated line-to-line voltage of the motor. Used for the rated current of the damage curve.',
'k': 'Starting current as a multiple of rated current',
'rx': 'R/X ratio of the motor for short-circuit calculation',
'dcurve': '',
'supply_type': """Supply type of the final circuit, for the disconnection time.
<i>Socket outlets</i>: Table 41.1 time up to 63 A; 30 mA RCD up to 32 A
<i>Fixed equipment</i>: Table 41.1 time up to 32 A""",
},
'element_async_motor_1ph': {
'ref': '',
'name': '',
'sn_kva': '',
'cos_phi': 'Power factor of load',
'scaling': 'Scaling factor for active and reactive power',
'phase': '',
'in_service': '',
'load_profile': 'Daily load profiles are used in <b>Time series</b> power analysis to model variation of load/ power generation over the day.',
'p_kw': 'Mechanical (shaft) rated power',
'efficiency': 'Efficiency at the operating point. Electrical input power = mechanical power / efficiency.',
'vn_kv': 'Rated line-to-neutral voltage of the motor. Used for the rated current of the damage curve.',
'k': 'Starting current as a multiple of rated current',
'dcurve': '',
'supply_type': """Supply type of the final circuit, for the disconnection time.
<i>Socket outlets</i>: Table 41.1 time up to 63 A; 30 mA RCD up to 32 A
<i>Fixed equipment</i>: Table 41.1 time up to 32 A""",
},
'element_staticgenerator': {
'ref': '',
'name': '',
'p_mw': 'Active power of the static generator',
'q_mvar': 'Reactive power of the static generator',
'k': 'Ratio of nominal current to short circuit current',
'in_service': '',
'load_profile': 'Daily load profiles are used in <b>Time series</b> power analysis to model variation of load/ power generation over the day.',
},
'element_single_phase_staticgenerator': {
'ref': '',
'name': '',
'p_kw': 'Active power of the static generator',
'q_kvar': 'Reactive power of the static generator',
'k': 'Ratio of nominal current to short circuit current',
'phase': '',
'in_service': '',
'load_profile': 'Daily load profiles are used in <b>Time series</b> power analysis to model variation of load/ power generation over the day.',
},
'element_ward': {
'ref': '',
'name': '',
'ps_mw': 'Active power of the PQ load',
'qs_mvar': 'Reactive power of the PQ load',
'pz_mw': 'Active power of the impedance load in MW at 1 pu voltage',
'qz_mvar': 'Reactive power of the impedance load in MVar at 1 pu voltage',
'in_service': '',
},
'element_xward': {
'ref': '',
'name': '',
'ps_mw': 'Active power of the PQ load',
'qs_mvar': 'Reactive power of the PQ load',
'pz_mw': 'Active power of the impedance load in MW at 1 pu voltage',
'qz_mvar': 'Reactive power of the impedance load in MVar at 1 pu voltage',
'r_ohm': 'Internal resistance of the voltage source',
'x_ohm': 'Internal reactance of the voltage source',
'vm_pu': 'Voltage magnitude at the additional PV-node',
'in_service': '',
},
'element_shunt': {
'ref': '',
'name': '',
'p_kw': 'Shunt active power',
'q_kvar': 'Shunt reactive power',
'vn_kv': 'Rated voltage of the shunt element (L-L)',
'in_service': '',
},
}


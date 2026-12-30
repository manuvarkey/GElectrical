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

CIRCUIT_PHASES_TOOLTIP = """Phases of the circuit that starts here. Everything behind takes them.
Inherit: the phases of the circuit above.
ABC: three phase.
A, B or C: one phase and neutral.
A-B, B-C or C-A: two phases without neutral."""

tooltips = {
'element_switch': {
'ref': '',
'name': '',
'closed': '',
'circuit_phases': CIRCUIT_PHASES_TOOLTIP,
},
'element_fuse': {
'circuit_type': """Circuit type for the disconnection time (IEC 60364-4-41 Table 41.1).
<i>Auto</i>: final or distribution circuit from the downstream loads""",
'ref': '',
'name': '',
'closed': '',
'circuit_phases': CIRCUIT_PHASES_TOOLTIP,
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
'circuit_phases': CIRCUIT_PHASES_TOOLTIP,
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
'circuit_phases': CIRCUIT_PHASES_TOOLTIP,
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
'model': """Which side the common terminal is on.
<i>Model 1</i>: one supply above, switched to one of two outgoing circuits below
<i>Model 2</i>: two supplies above, either one switched to the outgoing circuit below""",
'position': """Way that is closed; the other way is open.
<i>1</i>: left way
<i>2</i>: right way""",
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
'n_pe_joined': """The neutral bar and the PE bar of this busbar are connected to each other here.
Not needed where a source is earthed or where a PEN ends: N and PE are joined there anyway.
No effect above 1 kV.""",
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
'fault_clear_time': """Time the utility's backup protection takes to clear an HV earth fault, used where no protective device is drawn upstream.
0: not given, the maximum disconnection time of the rules check applies.""",
'in_service': '',
'neutral_earthing': """<i>Isolated</i>: IT
<i>Solid</i>: earthed through its neutral earth network""",
'neutral_network': """Earth network of the grid neutral and of the exposed parts at the grid node (RB).
An ideal one (0 Ohm) for a neutral earthed at many points.""",
'earthing_system': """Declared earthing system of the supplied installation, for disconnection times. The fault currents follow from the return conductors of the lines.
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
'tap_side': """Winding that has the taps.
<i>hv</i>: a positive tap position lowers the voltage of the LV side
<i>lv</i>: a positive tap position raises the voltage of the LV side""",
'tap_min': 'Lowest tap position of the transformer. An on-load tap changer does not go below it',
'tap_max': 'Highest tap position of the transformer. An on-load tap changer does not go above it',
'tap_pos': """Tap position in the power flow. An on-load tap changer starts from it.
0: rated voltage ratio""",
'tap_step_percent': 'Change of the voltage of the winding with the taps for one position, in % of its rated voltage',
'oltc': """On-load tap changer: holds the voltage of the side that the transformer supplies near its nominal value.
Balanced power flow only. In an unbalanced power flow and in a time series the tap stays at the set position""",
'rn_ohm': 'Resistance of the neutral earthing impedance.',
'xn_ohm': 'Reactance of the neutral earthing impedance.',
**source_neutral_tooltips(impedance=True),
'return_network': """Earth network the LV protective conductors are connected to at the transformer.
<i>Automatic</i>: the neutral earth in TN, otherwise the substation earth RE""",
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
'element_transformer_1ph': {
'ref': '',
'name': '',
'phase': """Conductors of the circuit above that the primary is connected to.
<i>As circuit</i>: those of a circuit with one or two phases
<i>A, B or C</i>: phase and neutral
<i>A-B, B-C or C-A</i>: two phases""",
'sn_kva': 'Rated apparent power',
'vn_hv_kv': 'Rated voltage of the primary winding: phase to neutral or phase to phase, as it is connected.',
'vn_lv_kv': 'Rated (no-load) voltage between the two poles of the secondary. It is also the nominal voltage of the circuit behind.',
'vk_percent': 'Short circuit voltage. Fault currents are worked out from it without a correction factor for the tolerance of the transformer.',
'p_load_w': 'Load loss (copper loss) at rated current.',
'p_iron_w': 'Iron loss (no-load loss) at rated voltage.',
'i0_percent': 'No-load current in percent of the rated current',
'earthing_system': """Earthing system of the circuit behind the transformer.
<i>Default</i>: project setting
<i>IT</i>: no pole earthed, as in medical locations""",
'neutral_earthing': """<i>Isolated</i>: no pole is earthed (IT)
<i>Solid</i>: one pole is earthed and is the neutral""",
'neutral_network': 'Earth network the earthed pole is connected to.',
'body_network': 'Earth network of the enclosure of the transformer.',
'return_network': """Earth network the protective conductors behind the transformer are connected to.
<i>Automatic</i>: that of the earthed pole in TN, otherwise that of the enclosure""",
'imd_provided': """IT system supervised by an insulation monitoring device (IEC 60364-4-41 411.6.3.1).""",
'z_imd_ohm': """IMD internal AC impedance (data sheet), IT only.
0: none or not known""",
'it_c_leak_uf': """Capacitance to earth of each pole that is not in the cable data (transformer, filters, equipment). IT only.""",
},
'element_load': {
'ref': '',
'name': '',
'sn_kva': '',
'cos_phi': 'Power factor of load',
'scaling': 'Scaling factor for active and reactive power',
'mode': 'Whether load is inductive or capacitive ?',
'in_service': '',
'load_profile': """Load over the day, for <b>Time series</b> power analysis: rated power x DF x profile in each hour.
<i>Most profiles</i>: enter the connected load, DF 1
<i>Profiles marked "of peak"</i>: DF = maximum demand / connected load""",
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
'load_profile': """Load over the day, for <b>Time series</b> power analysis: rated power x DF x profile in each hour.
<i>Most profiles</i>: enter the connected load, DF 1
<i>Profiles marked "of peak"</i>: DF = maximum demand / connected load""",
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
'phase': """Phase that the element is connected to.
As circuit: the phases of its circuit, set with Circuit phases on a device or cable above.
A, B or C: between this phase and neutral.
A-B, B-C or C-A: between two phases.""",
'mode': 'Whether load is inductive or capacitive ?',
'in_service': '',
'load_profile': """Load over the day, for <b>Time series</b> power analysis: rated power x DF x profile in each hour.
<i>Most profiles</i>: enter the connected load, DF 1
<i>Profiles marked "of peak"</i>: DF = maximum demand / connected load""",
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
'circuit_phases': CIRCUIT_PHASES_TOOLTIP,
'conductor_material': '',
'insulation_material': '',
'r_ohm_per_km': 'Resistance of the line',
'x_ohm_per_km': 'Inductance of the line',
'c_nf_per_km': 'Capacitance of the line',
'g_us_per_km': 'Dielectric conductance of the line',
'r0n_ohm_per_km': 'Zero sequence resistance with return through the neutral, for unbalanced load flow, and for earth faults with a PEN. Same size neutral: 4 x R',
'x0n_ohm_per_km': 'Zero sequence reactance with return through the neutral, for unbalanced load flow, and for earth faults with a PEN',
'c0n_nf_per_km': 'Zero sequence capacitance of the line for neutral',
'r0g_ohm_per_km': 'Zero sequence resistance with return through the armour, screens or PE alone (no earth path)',
'x0g_ohm_per_km': 'Zero sequence reactance with return through the armour, screens or PE alone (no earth path)',
'c0g_nf_per_km': 'Zero sequence capacitance (earth return). 0: C used for the IT first fault.',
'r_temp_degree': 'Conductor temperature at which R, R0n and R0g are given (catalogues often give 90 degC). The short-circuit calculation converts them to 20 degC.',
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
'cpe': """Conductor that carries the earth fault current back.
<i>Separate</i>: PE, armour or screens, with R0g and X0g
<i>Neutral (PEN)</i>: the neutral, with R0n and X0n (TN-C)""",
'return_distance_mm': 'Distance D from the phase conductors to the return conductor (armour, screens, PE or PEN), for the earth path in parallel with it. 0: not known, no earth path',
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
'circuit_phases': CIRCUIT_PHASES_TOOLTIP,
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
'circuit_phases': CIRCUIT_PHASES_TOOLTIP,
'conductor_material': '',
'insulation_material': 'Insulation of the cores, for the capacitance and the armour short-circuit rating',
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
'screen_dia': 'Mean diameter of the metallic screen over the insulation of one core',
'user_df': 'Additional derating factor',
},
'element_line_bus': {
'soil_resistivity': LINE_SOIL_RESISTIVITY,
'ref': '',
'name': '',
'length_km': '',
'circuit_phases': CIRCUIT_PHASES_TOOLTIP,
'conductor_material': 'Material of the conductors. It sets how R changes with temperature.',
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
'r_temp_degree': 'Conductor temperature at which R, Rn and Rpe are given (the library data is at 40 degC). The short-circuit calculation converts them to 20 degC.',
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
'cpe': """Conductor that carries the earth fault current back.
<i>Separate</i>: enclosure or PE bar, with Rpe and Xp-pe
<i>Neutral (PEN)</i>: the neutral, with Rn and Xn (TN-C)""",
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
'vm_pu': 'Voltage that the generator holds. Where several generators supply a network without a grid, that of the largest one counts.',
'vn_kv': 'Rated voltage of the generator (L-L)',
'p_mw': 'Active power given in parallel with a grid. No effect without a grid: the generators then supply the load, each by its rated power.',
'sn_mva': 'Nominal power of the generator',
'cos_phi': 'Rated generator cosine phi',
'xdss_pu': 'Subtransient generator reactance in per unit',
'rdss_ohm': 'Subtransient generator resistence in ohm',
'x0_pu': 'Zero sequence reactance, on the rated power and voltage. Enter the data sheet value: the default is only typical.',
'r0_ohm': 'Zero sequence resistance of the generator winding.',
'x2_pu': 'Negative sequence reactance, on the rated power and voltage. 0: not known, the subtransient reactance is used.',
'ik_sustained': """Current that the excitation keeps up in a three phase short circuit at the terminals, as a multiple of the rated current.
Data sheet: sustained short circuit. It is valid only with excitation support (permanent magnet generator or auxiliary winding).
0: not known""",
'ik_lowest': """Lowest current at any time of a three phase short circuit at the terminals, as a multiple of the rated current.
Data sheet: lowest point of the short circuit curve, before the excitation supports the current. The smallest fault currents are calculated with it.
0: not known. Without a grid, checks of the smallest fault current are then not made""",
'rn_ohm': 'Resistance of the neutral earthing impedance.',
'xn_ohm': 'Reactance of the neutral earthing impedance.',
'in_service': '',
'earthing_system': """Earthing system of the supplied installation.
<i>Default</i>: project setting
<i>TN-C</i>: PEN split downstream (set <i>TN-C-S</i> on that busbar)""",
'imd_provided': """IT system supervised by an insulation monitoring device (IEC 60364-4-41 411.6.3.1).""",
'z_imd_ohm': """IMD internal AC impedance (data sheet), IT only.
0: none or not known""",
'it_c_leak_uf': """Extra capacitance to earth not in the cable data (filters, equipment), all phases together. IT only.""",
'neutral_distributed': """Neutral conductor distributed with the IT system: second fault checked with U0 instead of U. IT only.""",
**source_neutral_tooltips(impedance=True),
},
'element_async_motor_3ph': {
'ref': '',
'name': '',
'sn_kva': '',
'cos_phi': 'Power factor of load',
'scaling': 'Scaling factor for active and reactive power',
'mode': 'Whether load is inductive or capacitive ?',
'in_service': '',
'load_profile': 'Share of the rated power in each hour of the day, for <b>Time series</b> power analysis.',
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
'phase': """Phase that the element is connected to.
As circuit: the phases of its circuit, set with Circuit phases on a device or cable above.
A, B or C: between this phase and neutral.
A-B, B-C or C-A: between two phases.""",
'in_service': '',
'load_profile': 'Share of the rated power in each hour of the day, for <b>Time series</b> power analysis.',
'p_kw': 'Mechanical (shaft) rated power',
'efficiency': 'Efficiency at the operating point. Electrical input power = mechanical power / efficiency.',
'vn_kv': 'Rated voltage of the motor between its two terminals: line to neutral, or line to line between two phases. Used for the rated current of the damage curve.',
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
'k': 'Short-circuit current the generator feeds, as a multiple of its rated current.',
'in_service': '',
'load_profile': 'Share of the rated power in each hour of the day, for <b>Time series</b> power analysis.',
},
'element_single_phase_staticgenerator': {
'ref': '',
'name': '',
'p_kw': 'Active power of the static generator',
'q_kvar': 'Reactive power of the static generator',
'k': 'Short-circuit current the generator feeds, as a multiple of its rated current.',
'phase': """Phase that the element is connected to.
As circuit: the phases of its circuit, set with Circuit phases on a device or cable above.
A, B or C: between this phase and neutral.
A-B, B-C or C-A: between two phases.""",
'in_service': '',
'load_profile': 'Share of the rated power in each hour of the day, for <b>Time series</b> power analysis.',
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



# Result tooltips
#
# Tooltips of the analysis results (``res_fields``), keyed by result field
# code. The power flow and short-circuit code builds results without a
# tooltip; ``assign_result_tooltips`` fills them in after each analysis, so
# every result row in the inspector explains itself. A result that already
# has a tooltip (the earthing results) keeps it.
#
# An entry is ``(single run, time series)``: the time series text is used
# when the results come from a time series power flow (then the plain code is
# a graph over the time steps and ``*_max`` its extreme value). ``None`` for
# the time series text: the single run text applies to both. ``{el}`` is
# replaced by what the result belongs to ("the cable", "this busbar") and
# ``{flow}`` by the direction of the power ("drawn by the load").

# What a result belongs to, by element code (node results: "this node")
_RESULT_OWNER = {
    'element_busbar': 'this busbar',
    'element_display_node': 'this node',
    'element_line': 'the line',
    'element_line_cable': 'the cable',
    'element_line_custom': 'the cable',
    'element_line_bus': 'the busway',
    'element_transformer': 'the transformer',
    'element_transformer3w': 'the transformer',
    'element_transformer_1ph': 'the transformer',
    'element_load': 'the load',
    'element_asymmetric_load': 'the load',
    'element_single_phase_load': 'the load',
    'element_async_motor_3ph': 'the motor',
    'element_async_motor_1ph': 'the motor',
    'element_grid': 'the grid',
    'element_generator': 'the generator',
    'element_staticgenerator': 'the generator',
    'element_single_phase_staticgenerator': 'the generator',
    'element_shunt': 'the shunt',
    'element_shunt_cap': 'the capacitor bank',
    'element_ward': 'the equivalent load',
    'element_xward': 'the equivalent load',
    'element_impedance': 'the impedance',
    'element_inductance': 'the reactor',
}

# Direction of the power of the one-port elements, in pandapower's sign
# convention: loads and shunts consume, grids and generators supply
_RESULT_FLOW = {
    'element_grid': 'supplied by the grid to the network',
    'element_generator': 'delivered by the generator',
    'element_staticgenerator': 'delivered by the generator',
    'element_single_phase_staticgenerator': 'delivered by the generator',
}
_RESULT_FLOW_DEFAULT = 'drawn by {el}'

# Branch elements: where the power and losses are measured
_FROM_END = 'at its first terminal (upper or left end of the symbol)'

RESULT_TOOLTIPS = {
    # Node voltages (busbars, result nodes)
    'vn_kv': ('Nominal line to line voltage at {el}.', None),
    'vm_pu': ('Voltage at {el} as a fraction of the nominal voltage, with its phase angle.',
              'Voltage at {el} as a fraction of the nominal voltage, at each time step.'),
    'vm_a_pu': ('Voltage of phase a at {el} as a fraction of the nominal voltage, with its phase angle.', None),
    'vm_b_pu': ('Voltage of phase b at {el} as a fraction of the nominal voltage, with its phase angle.', None),
    'vm_c_pu': ('Voltage of phase c at {el} as a fraction of the nominal voltage, with its phase angle.', None),
    'vm_ab_pu': ('Voltage between phases A and B at {el} as a fraction of the nominal line to line voltage, '
                 'with its phase angle.', None),
    'vm_bc_pu': ('Voltage between phases B and C at {el} as a fraction of the nominal line to line voltage, '
                 'with its phase angle.', None),
    'vm_ca_pu': ('Voltage between phases C and A at {el} as a fraction of the nominal line to line voltage, '
                 'with its phase angle.', None),
    'circuit_phases': ('Phases of the circuit at {el}. One letter is a phase and neutral, two letters are two phases.',
                       None),
    'va_degree': ('Phase angle of the voltage at {el}.', 'Phase angle of the voltage at {el}, at each time step.'),
    'delv_perc': ('Voltage drop at {el} from the source of its voltage level, in % of the nominal voltage.',
                  'Voltage drop at {el} from the source of its voltage level, in % of the nominal voltage, '
                  'at each time step (largest phase in an unbalanced run).'),
    'delv_perc_max': ('Voltage drop at {el} from the source of its voltage level, in % of the nominal voltage '
                      '(largest phase in an unbalanced run).',
                      'Highest voltage drop at {el} from the source of its voltage level over the time series, '
                      'in % of the nominal voltage.'),
    'delv_perc_a': ('Voltage drop of phase a at {el} from the source of its voltage level, in % of the nominal voltage.',
                    'Voltage drop of phase a at {el} from the source of its voltage level, in % of the nominal '
                    'voltage, at each time step.'),
    'delv_perc_b': ('Voltage drop of phase b at {el} from the source of its voltage level, in % of the nominal voltage.',
                    'Voltage drop of phase b at {el} from the source of its voltage level, in % of the nominal '
                    'voltage, at each time step.'),
    'delv_perc_c': ('Voltage drop of phase c at {el} from the source of its voltage level, in % of the nominal voltage.',
                    'Voltage drop of phase c at {el} from the source of its voltage level, in % of the nominal '
                    'voltage, at each time step.'),
    'delv_perc_a,delv_perc_b,delv_perc_c': (
        'Voltage drop of each phase at {el} from the source of its voltage level, in % of the nominal voltage.',
        'Voltage drop of each phase at {el} from the source of its voltage level, in % of the nominal voltage, '
        'at each time step.'),
    'unbalance_perc': ('Voltage unbalance at {el}: negative-sequence voltage in % of the positive-sequence voltage.',
                       None),

    # Short circuit at a node (IEC 60909)
    'ikss_ka_3ph_max': ('Initial symmetrical short-circuit current I"k for a three-phase fault at {el}, '
                        'maximum case (IEC 60909).', None),
    'ikss_ka_3ph_min': ('Initial symmetrical short-circuit current I"k for a three-phase fault at {el}, '
                        'minimum case (IEC 60909).', None),
    'ipss_ka_3ph_max': ('Peak short-circuit current ip for a three-phase fault at {el}, maximum case (IEC 60909).',
                        None),
    'ikss_ka_2ph_min': ('Initial short-circuit current I"k2 for a line to line fault at {el}, minimum case '
                        '(IEC 60909).', None),
    'ikss_ka_1ph_max': ('Initial short-circuit current I"k1 for a line to earth fault at {el}, maximum case, '
                        'through the earth return path.', None),
    'ikss_ka_1ph_min': ('Initial short-circuit current I"k1 for a line to earth fault at {el}, minimum case, '
                        'through the earth return path.', None),
    'ikss_ka_ln_max': ('Initial short-circuit current I"k1 for a fault between phase and neutral at {el}, maximum case '
                       '(IEC 60909).', None),
    'ikss_ka_ln_min': ('Initial short-circuit current I"k1 for a fault between phase and neutral at {el}, minimum case '
                       '(IEC 60909).', None),
    'ln_fault_path': ('Why there is no fault current between phase and neutral at {el}.', None),
    'ikss_ka_2nd_min': ('Fault current for a second earth fault on another phase in this IT system, at {el}, '
                        'minimum case.', None),
    'zk_ohm_max': ('Positive-sequence impedance of the network seen from {el} (equal to the negative-sequence '
                   'one), for the maximum three-phase fault.', None),
    'zk_ohm_min': ('Positive-sequence impedance of the network seen from {el} (equal to the negative-sequence '
                   'one), for the minimum three-phase fault.', None),
    'zk_ohm_1ph_max': ('Positive-sequence impedance of the network seen from {el} (equal to the negative-sequence '
                       'one), for the maximum line to earth fault.', None),
    'zk_ohm_1ph_min': ('Positive-sequence impedance of the network seen from {el} (equal to the negative-sequence '
                       'one), for the minimum line to earth fault.', None),
    'zk0_ohm_1ph_max': ('Zero-sequence impedance of the network seen from {el} for the maximum line to earth fault, '
                        'before the earth electrodes and return conductors are added.', None),
    'zk0_ohm_1ph_min': ('Zero-sequence impedance of the network seen from {el} for the minimum line to earth fault, '
                        'before the earth electrodes and return conductors are added.', None),
    'smallest_fault_missing': ('Data without which the smallest short circuit currents at {el} are not known. '
                               'The values shown (min) are too high.', None),
    'lg_return_path': ('How the return path of a line to earth fault at {el} was found.', None),

    # Earthing (all elements)
    'earthing_system': ('Earthing system at {el}, and the element that sets it.', None),
    'disc_time_limit': ('Longest permitted time to disconnect an earth fault on {el} (IEC 60364-4-41 Table 41.1).',
                        None),
    'disc_time_basis': ('Why this disconnection time limit applies: earthing system, circuit type and rated current.',
                        None),
    'it_exposed_parts': ('Whether the exposed parts of this IT system share one earth (interconnected), '
                         'are earthed in groups, or have no connection to earth.', None),
    'it_c_total_uf': ('Total capacitance to earth of this IT system: its lines and the leakage of its sources.', None),
    'it_id_a': ('Fault current Id of a first earth fault in this IT system, at {el}.', None),
    'it_u_touch_v': ('Touch voltage RA x Id on the exposed parts at {el}, for a first earth fault in this IT system.',
                     None),

    # Power of the one-port elements (loads, sources, shunts)
    'p_mw': ('Active power {flow}.', 'Active power {flow}, at each time step.'),
    'q_mvar': ('Reactive power {flow}.', 'Reactive power {flow}, at each time step.'),
    'p_mw,q_mvar': ('Active and reactive power {flow}.', 'Active and reactive power {flow}, at each time step.'),
    'p_mw_max': ('Highest active power {flow}.', 'Highest active power {flow} over the time series.'),
    'p_a_mw': ('Active power of phase a {flow}.', 'Active power of phase a {flow}, at each time step.'),
    'p_b_mw': ('Active power of phase b {flow}.', 'Active power of phase b {flow}, at each time step.'),
    'p_c_mw': ('Active power of phase c {flow}.', 'Active power of phase c {flow}, at each time step.'),
    'p_a_mw,p_b_mw,p_c_mw': ('Active power of each phase {flow}.',
                             'Active power of each phase {flow}, at each time step.'),
    'pf': ('Power factor P/S of {el}.', 'Power factor P/S of {el}, at each time step.'),
    'pf_max': ('Lowest power factor P/S of {el}.', 'Lowest power factor P/S of {el} over the time series.'),

    # Lines and transformers: power, loading and losses
    'p_from_mw': ('Active power entering {el} ' + _FROM_END + '.',
                  'Active power entering {el} ' + _FROM_END + ', at each time step.'),
    'q_from_mvar': ('Reactive power entering {el} ' + _FROM_END + '.', None),
    'p_a_from_mw': ('Active power of phase a entering {el} ' + _FROM_END + '.', None),
    'p_b_from_mw': ('Active power of phase b entering {el} ' + _FROM_END + '.', None),
    'p_c_from_mw': ('Active power of phase c entering {el} ' + _FROM_END + '.', None),
    'p_a_from_mw,p_b_from_mw,p_c_from_mw': ('Active power of each phase entering {el} ' + _FROM_END + '.',
                                            'Active power of each phase entering {el} ' + _FROM_END +
                                            ', at each time step.'),
    'p_hv_mw': ('Active power entering {el} at its HV winding.',
                'Active power entering {el} at its HV winding, at each time step.'),
    'q_hv_mvar': ('Reactive power entering {el} at its HV winding.', None),
    'p_hv_mw,q_hv_mvar': ('Active and reactive power entering {el} at its HV winding.',
                          'Active and reactive power entering {el} at its HV winding, at each time step.'),
    'p_hv_mw_max': ('Highest active power entering {el} at its HV winding.',
                    'Highest active power entering {el} at its HV winding over the time series.'),
    'p_mv_mw': ('Active power entering {el} at its MV winding.', None),
    'q_mv_mvar': ('Reactive power entering {el} at its MV winding.', None),
    'p_mv_mw,q_mv_mvar': ('Active and reactive power entering {el} at its MV winding.',
                          'Active and reactive power entering {el} at its MV winding, at each time step.'),
    'p_lv_mw': ('Active power entering {el} at its LV winding.', None),
    'q_lv_mvar': ('Reactive power entering {el} at its LV winding.', None),
    'p_lv_mw,q_lv_mvar': ('Active and reactive power entering {el} at its LV winding.',
                          'Active and reactive power entering {el} at its LV winding, at each time step.'),
    'p_a_hv_mw,p_b_hv_mw,p_c_hv_mw': ('Active power of each phase entering {el} at its HV winding.',
                                      'Active power of each phase entering {el} at its HV winding, '
                                      'at each time step.'),
    'pf_hv': ('Power factor P/S of {el} at its HV winding.',
              'Power factor P/S of {el} at its HV winding, at each time step.'),
    'pf_hv_max': ('Lowest power factor P/S of {el} at its HV winding.',
                  'Lowest power factor P/S of {el} at its HV winding over the time series.'),
    'loading_percent': ('Loading of {el}: its current in % of its rated current.',
                        'Loading of {el}: its current in % of its rated current, at each time step.'),
    'loading_percent_max': ('Loading of {el}: its current in % of its rated current.',
                            'Highest loading of {el} over the time series: its current in % of its rated current.'),
    'pl_mw': ('Active power lost in {el}.', 'Active power lost in {el}, at each time step.'),
    'tap_result': ('Tap position that the on-load tap changer of {el} ends at, and its limits.', None),
    'pl_mw_max': ('Active power lost in {el}.', 'Highest active power lost in {el} over the time series.'),
    'pl_perc': ('Active power lost in {el}, in % of the active power entering it ' + _FROM_END + '.',
                'Active power lost in {el}, in % of the active power entering it ' + _FROM_END +
                ', at each time step.'),
    'pl_perc_max': ('Active power lost in {el}, in % of the active power entering it ' + _FROM_END + '.',
                    'Highest active power lost in {el} over the time series, in % of the active power entering it ' +
                    _FROM_END + '.'),
    'delv_max': ('Voltage difference between the two ends of {el}, in % of the nominal voltage.', None),
    'i_ka': ('Current of the most loaded phase of {el}, all parallel circuits together.',
             'Current of the most loaded phase of {el}, all parallel circuits together, at each time step.'),
    'i_ka_max': ('Current of the most loaded phase of {el}, all parallel circuits together.',
                 'Highest current of the most loaded phase of {el} over the time series, all parallel circuits '
                 'together.'),
    'i_n_ka': ('Current in the neutral or PEN of {el}, all parallel circuits together.',
               'Current in the neutral or PEN of {el}, all parallel circuits together, at each time step.'),
    'i_n_ka_max': ('Current in the neutral or PEN of {el}, all parallel circuits together.',
                   'Highest current in the neutral or PEN of {el} over the time series, all parallel circuits '
                   'together.'),
    'i_pe_ka': ('Load current in the protective conductor of {el}, without a fault.',
                'Load current in the protective conductor of {el}, without a fault, at each time step.'),
    'i_pe_ka_max': ('Load current in the protective conductor of {el}, without a fault.',
                    'Highest load current in the protective conductor of {el} over the time series, without a fault.'),
    'u_n_pe_v': ('Voltage between neutral and protective conductor at {el}, without a fault.',
                 'Voltage between neutral and protective conductor at {el}, without a fault, at each time step.'),
    'u_n_pe_v_max': ('Voltage between neutral and protective conductor at {el}, without a fault.',
                     'Highest voltage between neutral and protective conductor at {el} over the time series, without a '
                     'fault.'),
    'u_pe_v': ('Voltage of the protective conductor to remote earth at {el}, without a fault.',
               'Voltage of the protective conductor to remote earth at {el}, without a fault, at each time step.'),
    'u_pe_v_max': ('Voltage of the protective conductor to remote earth at {el}, without a fault.',
                   'Highest voltage of the protective conductor to remote earth at {el} over the time series, without a '
                   'fault.'),
    'load_flow_note': ('Why load flow results of {el} are missing.', None),
}

_LINE_CODES = ('element_line', 'element_line_cable', 'element_line_custom', 'element_line_bus')

# Results that read differently on some elements
RESULT_TOOLTIPS_BY_ELEMENT = {
    # Protective devices and switches take the voltage of the node they sit at
    'vn_kv': {code: ('Nominal line to line voltage where {el} is connected.', None)
              for code in ('element_switch', 'element_circuitbreaker', 'element_fuse', 'element_contactor',
                           'element_co_switch', 'element_line', 'element_line_cable', 'element_line_custom',
                           'element_line_bus', 'element_async_motor_3ph', 'element_async_motor_1ph')},
    # Lines: the rating pandapower loads them against is Iz x DF x parallel circuits
    'loading_percent': {code: ('Loading of {el}: its current in % of Iz x DF of all its parallel circuits.',
                               'Loading of {el}: its current in % of Iz x DF of all its parallel circuits, '
                               'at each time step.')
                        for code in _LINE_CODES},
    'loading_percent_max': {code: ('Loading of {el}: its current in % of Iz x DF of all its parallel circuits.',
                                   'Highest loading of {el} over the time series: its current in % of Iz x DF '
                                   'of all its parallel circuits.')
                            for code in _LINE_CODES},
    # An unbalanced time series stores the power of a line under the
    # transformer code p_hv_mw (pandapower.run_powerflow_timeseries)
    'p_hv_mw': {code: ('Active power entering {el} ' + _FROM_END + '.',
                       'Active power entering {el} ' + _FROM_END + ', at each time step.')
                for code in _LINE_CODES},
    'p_hv_mw_max': {code: ('Highest active power entering {el} ' + _FROM_END + '.',
                           'Highest active power entering {el} ' + _FROM_END + ' over the time series.')
                    for code in _LINE_CODES},
    'pf': {code: ('Power factor P/S of {el} ' + _FROM_END + '.',
                  'Power factor P/S of {el} ' + _FROM_END + ', at each time step.')
           for code in _LINE_CODES} | {
        # Transformers: from the power at the HV winding
        'element_transformer': ('Power factor P/S of {el} at its HV winding.', None),
        'element_transformer_1ph': ('Power factor P/S of {el} at its primary.', None)},
    'pf_max': {code: ('Lowest power factor P/S of {el} ' + _FROM_END + '.',
                      'Lowest power factor P/S of {el} ' + _FROM_END + ' over the time series.')
               for code in _LINE_CODES},
    # A generator's own voltage set point result
    'vm_pu': {'element_generator': ('Voltage at the terminals of the generator, as a fraction of the nominal voltage.',
                                    'Voltage at the terminals of the generator, as a fraction of the nominal '
                                    'voltage, at each time step.')},
}

_RESULT_OWNER_DEVICE = 'the device'


def result_tooltip(element_code, field_code, time_series=False):
    """Tooltip of the result ``field_code`` of an element with code
    ``element_code`` (None: a node result), or '' when there is none.
    ``time_series``: the results come from a time series power flow."""
    entry = RESULT_TOOLTIPS_BY_ELEMENT.get(field_code, {}).get(element_code) or RESULT_TOOLTIPS.get(field_code)
    if entry is None:
        return ''
    single, series = entry
    text = series if (time_series and series) else single
    owner = _RESULT_OWNER.get(element_code, 'this node' if element_code is None else _RESULT_OWNER_DEVICE)
    flow = _RESULT_FLOW.get(element_code, _RESULT_FLOW_DEFAULT).format(el=owner)
    return text.format(el=owner, flow=flow)


def assign_result_tooltips(res_fields, element_code=None):
    """Fill in the tooltip of each result in ``res_fields`` that has none.

    A time series run leaves graph results; their presence marks the
    results as a time series, where ``*_max`` is the extreme over time."""
    if not res_fields:
        return
    time_series = any(isinstance(field, dict) and field.get('type') == 'graph' for field in res_fields.values())
    for code, field in res_fields.items():
        if isinstance(field, dict) and not field.get('tooltip'):
            tooltip = result_tooltip(element_code, code, time_series)
            if tooltip:
                field['tooltip'] = tooltip

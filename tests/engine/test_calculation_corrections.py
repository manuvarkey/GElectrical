"""Calculation corrections of the 2026-12-06 audit, C1-C4 (ADR 0034)"""

import math

import pytest

from gelectrical.core import constants, fields
from gelectrical.model import project  # noqa: F401  (import order: model before elementmodel)
from gelectrical.elementmodel import registry
from gelectrical.model.powerengine.translation import translate
from gelectrical.persistence import migrations

from .helpers import pandapower_values


def new(code):
    return registry.ELEMENT_MODELS[code](project_settings=fields.new_project_settings())


def set_values(element, **values):
    for code, value in values.items():
        element.set_text_field_value(code, value)


def loaded_as_stored(model):
    """The element of a project file that holds ``model``"""
    document = {'_file_version': constants.PROJECT_FILE_VER}
    _document, pages = migrations.current_form(document, {'proj_drawing_page_0.json': ['DrawingModel', {'elements': [model]}]})
    element = new(model['code'])
    element.set_model(pages['proj_drawing_page_0.json'][1]['elements'][0])
    return element


# C1, C2: motors

def test_motor_3ph_input_power_and_rated_current():
    motor = new('element_async_motor_3ph')
    set_values(motor, p_kw=0.37, efficiency=66.1, cos_phi=0.75, vn_kv=0.415)
    p_in = 0.37/0.661
    assert motor.fields['sn_kva']['value'] == pytest.approx(p_in/0.75)
    i_n = p_in*1000/0.75/(math.sqrt(3)*415)
    assert _first_point_current(motor) == pytest.approx(i_n)


def test_motor_3ph_short_circuit_model_uses_input_power():
    motor = new('element_async_motor_3ph')
    set_values(motor, p_kw=10, efficiency=80, cos_phi=0.8)
    (data,) = motor.equipment()
    table, model = translate(data, constants.POWER_MODEL_LINEFAULT)
    # IEC 60909-0 3.8 impedance model (C34, ADR 0051): pandapower takes the
    # rated apparent power as P_mech/(efficiency*cos_phi), from the input power
    assert table == 'motor'
    assert model['pn_mech_mw'] == pytest.approx(0.010)
    assert (model['efficiency_n_percent'], model['cos_phi_n']) == (80, 0.8)
    s_rated = model['pn_mech_mw']/(model['efficiency_n_percent']/100*model['cos_phi_n'])
    assert s_rated == pytest.approx(0.0125/0.8)


def test_motor_1ph_rated_current_line_neutral():
    motor = new('element_async_motor_1ph')
    set_values(motor, p_kw=1, efficiency=80, cos_phi=0.8, vn_kv=0.24)
    assert _first_point_current(motor) == pytest.approx(1000/0.8/0.8/240)


def _first_point_current(motor):
    curve_l = motor.damage_model.data_struct['data']['curve_l']
    kind, current, time = curve_l[0]
    assert (kind, time) == ('point', 3600)
    return current


# C3: cable resistance at 20 degC for short circuit

@pytest.mark.parametrize('material, insulation, t_op', [('Copper', 'PVC', 70),
                                                        ('Aluminium', 'XLPE/EPR', 90)])
def test_cable_short_circuit_resistance_at_20_degc(material, insulation, t_op):
    cable = new('element_line_cable')
    set_values(cable, conductor_material=material, insulation_material=insulation,
               conductor_cross_section=95)
    rho20 = cable.conductor_delta20_dict[material]
    r20 = round(rho20*1e6/95, 3)
    by_mode = {mode: pandapower_values(cable, mode)
               for mode in (constants.POWER_MODEL_POWERFLOW, constants.POWER_MODEL_LINEFAULT,
                            constants.POWER_MODEL_GROUNDFAULT)}
    assert by_mode[constants.POWER_MODEL_LINEFAULT]['r_ohm_per_km'] == pytest.approx(r20)
    assert by_mode[constants.POWER_MODEL_GROUNDFAULT]['r_ohm_per_km'] == pytest.approx(r20)
    # Power flow keeps the operating temperature value of the field
    assert by_mode[constants.POWER_MODEL_POWERFLOW]['r_ohm_per_km'] == cable.fields['r_ohm_per_km']['value']
    assert by_mode[constants.POWER_MODEL_POWERFLOW]['r_ohm_per_km'] > r20
    # Neutral return: R0 = R_ph + 3 R_n, both at 20 degC
    assert by_mode[constants.POWER_MODEL_LINEFAULT]['r0_ohm_per_km'] == pytest.approx(round(4*rho20*1e6/95, 3))


def test_custom_line_short_circuit_resistance_at_20_degc():
    line = new('element_line_custom')
    model = pandapower_values(line, constants.POWER_MODEL_LINEFAULT)
    rho20 = line.conductor_delta20_dict[line.fields['conductor_material']['value']]
    assert model['r_ohm_per_km'] == pytest.approx(round(rho20*1e6/line.fields['conductor_cross_section']['value'], 3))
    assert pandapower_values(line, constants.POWER_MODEL_POWERFLOW)['r_ohm_per_km'] > model['r_ohm_per_km']


def test_generic_line_values_unchanged_for_short_circuit():
    # R values given at 20 degC are used as entered (ADR 0056: other
    # temperatures are converted, tests/engine/test_line_data.py)
    line = new('element_line')
    line.set_text_field_value('r_temp_degree', 20)
    for mode in (constants.POWER_MODEL_LINEFAULT, constants.POWER_MODEL_GROUNDFAULT):
        model = pandapower_values(line, mode)
        assert model['r_ohm_per_km'] == line.fields['r_ohm_per_km']['value']


# C4: soil thermal resistivity (IEC 60364-5-52 Table B.52.16)

def test_soil_thermal_resistivity_factors():
    cable = new('element_line_cable')
    assert cable.soil_thermal_resistivities == [0.5, 0.7, 1, 1.5, 2, 2.5, 3]
    assert cable.soil_resistivity_direct_df == [1.88, 1.62, 1.5, 1.28, 1.12, 1, 0.9]
    assert cable.soil_resistivity_duct_df == [1.28, 1.2, 1.18, 1.1, 1.05, 1, 0.96]
    set_values(cable, laying_type=cable.laying_types[6], soil_thermal_resistivity=1)
    assert 'Ci=1.5' in cable.fields['dfs']['value']


def test_soil_thermal_resistivity_old_value_loads():
    cable = new('element_line_cable')
    set_values(cable, laying_type=cable.laying_types[6])
    model = cable.get_model()
    model['fields']['soil_thermal_resistivity']['value'] = 0.8
    loaded = loaded_as_stored(model)
    assert loaded.fields['soil_thermal_resistivity']['value'] == 0.7
    assert 'Ci=1.62' in loaded.fields['dfs']['value']


# H1: method C grouping factors (IEC 60364-5-52 Table B.52.17 rows 1-3)

@pytest.mark.parametrize('sub, n, cg', [(0, '2', 0.8), (0, '20', 0.38),
                                         (1, '2', 0.85), (2, '2', 0.81)])
def test_method_c_grouping_factors(sub, n, cg):
    cable = new('element_line_cable')
    set_values(cable, laying_type=cable.laying_types[4])
    set_values(cable, laying_type_sub=cable.laying_arrangements_dict[cable.laying_types[4]][sub])
    set_values(cable, no_in_group=n)
    assert 'Cg={},'.format(cg) in cable.fields['dfs']['value']


def test_method_c_bunched_old_group_value_loads():
    cable = new('element_line_cable')
    model = cable.get_model()
    model['fields']['laying_type']['value'] = cable.laying_types[4]
    model['fields']['laying_type_sub']['value'] = 'Bunched'
    model['fields']['no_in_group']['value'] = '>8'
    loaded = loaded_as_stored(model)
    assert loaded.fields['no_in_group']['value'] == '9'
    assert 'Cg=0.5,' in loaded.fields['dfs']['value']
    # A single layer still has this entry
    model['fields']['laying_type_sub']['value'] = cable.laying_arrangements_dict[cable.laying_types[4]][1]
    assert loaded_as_stored(model).fields['no_in_group']['value'] == '>8'


# H4: bus trunking short-circuit ratings (IEC 61439-6)

def test_bus_trunking_thermal_ratings_from_icw():
    bus = new('element_line_bus')
    set_values(bus, i_cw=15, i_pk=30)
    assert bus.fields['phase_sc_current_rating']['value'] == 15
    assert bus.fields['cpe_sc_current_rating']['value'] == 15
    set_values(bus, i_cw_pe=9)
    assert bus.fields['cpe_sc_current_rating']['value'] == 9


@pytest.mark.parametrize('ip_ka, passed', [(29.9, True), (30.1, False)])
def test_bus_trunking_peak_withstand_rule(ip_ka, passed):
    from gelectrical.model import rulescheck
    from gelectrical.model.analysiscontext import AnalysisContext

    bus = new('element_line_bus')
    set_values(bus, i_cw=15, i_pk=30)
    bus.res_fields = {}
    node = type('Node', (), {})()
    node.fields = {}
    node.res_fields = {'ipss_ka_3ph_max': {'value': ip_ka}}

    class Network:
        base_elements = {('0', 'b'): bus}

        def get_upstream_node_of_element(self, eid):
            return {'n': node}

    caption = 'Bus trunking peak withstand current > Peak fault current'
    rules = {caption: rulescheck.electrical_rules[caption]}
    passes, fails, _not_checked = rulescheck.rules_check(AnalysisContext(Network()), {}, {}, rules)
    assert (caption in passes) is passed
    assert (caption in fails) is not passed


# H3: line thermal protection at the origin, CPE at maximum and minimum fault current

def test_line_rules_use_origin_and_far_end_fault_currents():
    from gelectrical.model import rulescheck

    rules = rulescheck.electrical_rules
    protection = rules['Line protection by upstream breaker']
    # Both ends of the line, see test_line_protection.py
    assert protection.inputs['device'].values == {'line_protected': 'd.line_protected'}
    cpe_max = rules[rulescheck.CPE_MAX]
    assert cpe_max.inputs['fault'].over == 'upstream_node'
    assert cpe_max.inputs['fault'].values['ik1_max_a'] == 'e.r.ikss_ka_1ph_max*1000'
    cpe_min = rules[rulescheck.CPE_MIN]
    # Same clearing time check; at the maximum fault a limiting device with
    # let-through data is tested by its I2t instead (ADR 0059)
    assert cpe_max.check.startswith(cpe_min.check.replace('ik1_min_a', 'ik1_max_a').replace('from_far_end', 'from_origin')
                                    + ' if p.lt_i2t_pe is None')
    assert cpe_min.inputs['fault'].over == 'downstream_node'
    assert cpe_min.inputs['fault'].values['ik1_min_a'] == 'e.r.ikss_ka_1ph_min*1000'


# H6: grid frequency reaches the pandapower networks

def test_power_models_use_project_frequency():
    import os
    from gelectrical import persistence, undo
    from gelectrical.model.project import ProjectModel

    root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    project = ProjectModel(stack=undo.Stack())
    persistence.load_project(project, os.path.join(root, 'sample_files', 'sample.gepro'))
    project.get_project_fields(page='Simulation')['grid_frequency']['value'] = 60
    project.setup_base_model()
    project.build_power_model()
    networks = project.power_networks
    assert networks.load_flow.net.f_hz == networks.line_fault.net.f_hz == networks.earth_fault.net.f_hz == 60


# M13: resistance at temperature, R_T = R_20 (B + T) / (B + 20)

def test_cable_resistance_at_operating_temperature():
    cable = new('element_line_cable')
    set_values(cable, conductor_material='Copper', insulation_material='PVC',
               conductor_cross_section=95)
    rho20 = cable.conductor_delta20_dict['Copper']
    expected = round(rho20*(234.5 + 70)/(234.5 + 20)*1e6/95, 3)
    assert cable.fields['r_ohm_per_km']['value'] == pytest.approx(expected)


# M14: custom UG armoured cable, R0 = R_ph + 3 R_armour

def test_custom_armoured_cable_zero_sequence_resistance():
    line = new('element_line_custom')
    set_values(line, laying_type=line.laying_types[6])
    set_values(line, return_conductor='Connected at both ends', armour_material='Steel', armour_cross_section=100,
               conductor_material='Copper', conductor_cross_section=50)
    r_ph = line.fields['r_ohm_per_km']['value']
    rho20_steel = line.conductor_delta20_dict['Steel']
    model = pandapower_values(line, constants.POWER_MODEL_GROUNDFAULT)
    r_ar20 = 1.1*rho20_steel*1e6/100
    r_ph20 = line.conductor_delta20_dict['Copper']*1e6/50
    assert model['r0_ohm_per_km'] == pytest.approx(round(r_ph20 + 3*r_ar20, 3), abs=1e-3)
    assert line.fields['r0g_ohm_per_km']['value'] > r_ph


# M8: gG 500 A gates at 0.1 s (IEC 60269-1)

def test_gg_fuse_500a_gates():
    fuse = new('element_fuse')
    set_values(fuse, In=500)
    assert (fuse.fields['type']['value'], fuse.fields['subtype']['value']) == ('LV fuses', 'gG')
    data = fuse.line_protection_model.data_struct['data']
    assert ('point', 10600, 0.1) in [tuple(p) for p in data['curve_u']]
    assert ('point', 6000, 0.1) in [tuple(p) for p in data['curve_l']]


# L1: pandapower line type from the line's type field

def test_line_type_passed_to_pandapower():
    line = new('element_line')
    set_values(line, type='Over Head')
    assert pandapower_values(line)['type'] == 'ol'
    set_values(line, type='Under Ground')
    assert pandapower_values(line)['type'] == 'cs'


# M1: armour k factor (IEC 60364-5-54 Table A.54.4: steel 51 PVC, 46 XLPE)

@pytest.mark.parametrize('insulation, k', [('PVC', 51), ('XLPE/EPR', 46)])
def test_steel_armour_k_factor(insulation, k):
    cable = new('element_line_cable')
    set_values(cable, insulation_material=insulation, cpe=cable.cpe_list[3],
               armour_material='Steel', armour_cross_section=100)
    # Table values are rounded: computed 51.1 and 46.5
    assert cable.fields['cpe_sc_current_rating']['value'] == pytest.approx(k*100/1000, rel=0.015)


# M12: no Annex E harmonic factor on single-phase cables

def test_single_phase_cable_no_harmonic_factor():
    cable = new('element_line_cable')
    set_values(cable, type_of_cable='1ph', perc_3rd_harm=40)
    assert 'Ch=1' in cable.fields['dfs']['value']
    single = cable.fields['max_i_ka']['value']
    set_values(cable, perc_3rd_harm=0)
    assert cable.fields['max_i_ka']['value'] == single
    set_values(cable, type_of_cable='3ph', perc_3rd_harm=40)
    assert 'Ch=0.86' in cable.fields['dfs']['value']


# L2: ground temperature list follows the insulation

def test_ground_temperature_list_for_xlpe():
    cable = new('element_line_cable')
    set_values(cable, insulation_material='XLPE/EPR')
    assert cable.fields['ground_temp']['selection_list'][-1] == 80
    set_values(cable, laying_type=cable.laying_types[6], ground_temp=70)
    assert 'Ca=0.53,' in cable.fields['dfs']['value']


# M9: armour cross sections of armoured cables (Havells catalogue 2016, Tables 19 to 24)

def test_cable_library_armour_3x4_2xwy():
    import csv
    from gelectrical.core.paths import abs_path

    with open(abs_path('database', 'cable_iec.csv'), encoding='utf-8') as f:
        rows = {r['designation']: r for r in csv.DictReader(f, delimiter=';')}
    assert float(rows['3x4 2XWY']['armour_cross_section']) == 38
    # 1.5 and 2.5 mm2: Tables 23 and 24 (control cables, stranded conductor)
    for name, area in (('2x1.5 2XWY', 31), ('3x1.5 2XWY', 31), ('4x1.5 2XWY', 35),
                       ('2x2.5 2XWY', 31), ('3x2.5 2XWY', 35), ('4x2.5 2XWY', 38)):
        assert float(rows[name]['armour_cross_section']) == area, name
    # 2-, 3-, 3.5- and 4-core armoured cables follow Tables 19 to 22 (Cu and Al)
    for name, area in (('2x10 2XWY', 45), ('2x10 A2XWY', 45), ('3x10 2XWY', 45),
                       ('3x16 2XWY', 55), ('3x300 2XWY', 301), ('3x150 2XFY', 85),
                       ('2x25 A2XFY', 36), ('3.5x240 2XWY', 290), ('4x70 2XWY', 115),
                       ('4x240 A2XWY', 313), ('4x150 2XFY', 97)):
        assert float(rows[name]['armour_cross_section']) == area, name
    # Armour does not shrink with the conductor size (1 mm2 allowed: 2x10 and
    # 2x16 have the same diameter in Table 19 and 2x16 has a thicker sheath)
    for cores, kind in ((c, k) for c in ('2', '3', '3.5', '4') for k in ('2XWY', '2XFY')):
        family = sorted((float(r['conductor_cross_section']), float(r['armour_cross_section']))
                        for d, r in rows.items() if d.startswith(cores + 'x') and d.endswith(' ' + kind))
        areas = [a for _, a in family]
        assert all(b >= a - 1 for a, b in zip(areas, areas[1:])), (cores, kind)


# L5: bare overhead conductors, final temperature 200 degC (normal conditions)

def test_custom_line_default_final_temperature():
    line = new('element_line_custom')
    assert line.fields['endtemp_degree']['value'] == 200


# M10, M11: defaults of new transformers and generators

def test_transformer_defaults_follow_library():
    import csv
    from gelectrical.core.paths import abs_path

    trafo = new('element_transformer')
    with open(abs_path('database', 'transformer.csv'), encoding='utf-8') as f:
        row = next(r for r in csv.DictReader(f, delimiter=';')
                   if r['item_category'] == 'Oil 11kV/433V - IS 1180 (2014), EEL1' and float(r['sn_mva']) == 1)
    for code in ('sn_mva', 'vn_hv_kv', 'vn_lv_kv', 'vk_percent', 'vkr_percent', 'pfe_kw', 'i0_percent',
                 'vk0_percent', 'vkr0_percent'):
        assert trafo.fields[code]['value'] == float(row[code]), code


def test_generator_default_resistance():
    gen = new('element_generator')
    f = {k: gen.fields[k]['value'] for k in ('xdss_pu', 'vn_kv', 'sn_mva', 'rdss_ohm')}
    xdss_ohm = f['xdss_pu']*f['vn_kv']**2/f['sn_mva']
    assert f['rdss_ohm'] == pytest.approx(0.15*xdss_ohm, rel=0.01)


# L3: PVC final temperature above 300 mm2 (IEC 60364-4-43 Table 43A)

def test_pvc_final_temperature_above_300():
    cable = new('element_line_cable')
    assert cable.insulation_final_temp('PVC', 300) == 160
    assert cable.insulation_final_temp('PVC', 400) == 140
    assert cable.insulation_final_temp('XLPE/EPR', 400) == 250


# H7, L7: transformer rated voltage (433 V) apart from the system voltage (415 V);
# voltage drop from the origin of each voltage zone (IS 732 Annex Y)

def _sample_project(trafo_lv=None, three_phase=False):
    import os
    from gelectrical import persistence, undo
    from gelectrical.model.project import ProjectModel

    root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    project = ProjectModel(stack=undo.Stack())
    persistence.load_project(project, os.path.join(root, 'sample_files', 'sample.gepro'))
    project.setup_base_model()
    trafo = next(e for e in project.networkmodel.base_elements.values() if e.code == 'element_transformer')
    if trafo_lv is not None:
        trafo.fields['vn_lv_kv']['value'] = trafo_lv
    project.get_project_fields(page='Simulation')['power_flow_3ph']['value'] = three_phase
    project.build_power_model()
    project.run_powerflow('nr')
    return project, trafo


def test_transformer_system_voltage_of_old_files():
    project, trafo = _sample_project()
    assert trafo.fields['vn_lv_sys_kv']['value'] == trafo.fields['vn_lv_kv']['value'] == 0.415


def test_new_transformer_rated_and_system_voltage():
    trafo = new('element_transformer')
    assert trafo.fields['vn_lv_kv']['value'] == 0.433
    assert trafo.fields['vn_lv_sys_kv']['value'] == 0.415


def test_lv_buses_take_system_voltage():
    project, trafo = _sample_project(trafo_lv=0.433)
    net = project.power_networks.load_flow.net
    assert net.trafo.at[0, 'vn_lv_kv'] == 0.433
    lv_bus = net.trafo.at[0, 'lv_bus']
    assert net.bus.at[lv_bus, 'vn_kv'] == 0.415
    # Off-nominal ratio: the LV origin runs above 1 pu (433/415 = 1.043 at no load)
    assert 1.0 < net.res_bus.at[lv_bus, 'vm_pu'] < 433/415


def test_voltage_drop_from_zone_origin():
    project, trafo = _sample_project(trafo_lv=0.433)
    model = project.power_networks.load_flow
    net = model.net
    lv_bus = net.trafo.at[0, 'lv_bus']
    hv_bus = net.trafo.at[0, 'hv_bus']
    origins = {model.buses[node]: [model.buses[origin] for origin in nodes] for node, nodes in model.voltage_origins.items()}
    checked = 0
    for bus, node in model.nodes.items():
        if 'delv_perc_max' not in project.results.node_results.get(node, {}):
            continue
        origin = origins[bus]
        assert origin == ([lv_bus] if net.bus.at[bus, 'vn_kv'] == 0.415 else origins[hv_bus])
        expected = (net.res_bus.vm_pu[origin].max() - net.res_bus.at[bus, 'vm_pu'])*100
        assert project.results.node_results[node]['delv_perc_max']['value'] == pytest.approx(expected, abs=1e-9)
        checked += 1
    assert checked > 5
    assert project.results.node_results[model.nodes[lv_bus]]['delv_perc_max']['value'] == pytest.approx(0)


def test_voltage_drop_from_zone_origin_three_phase():
    project, trafo = _sample_project(trafo_lv=0.433, three_phase=True)
    model = project.power_networks.load_flow
    res = model.net.res_bus_3ph
    origins = {model.buses[node]: [model.buses[origin] for origin in nodes] for node, nodes in model.voltage_origins.items()}
    checked = 0
    for bus, node in model.nodes.items():
        result = project.results.node_results.get(node, {})
        if 'delv_perc_a' not in result:
            continue
        drops = [(res[col][origins[bus]].max() - res.at[bus, col])*100 for col in ('vm_a_pu', 'vm_b_pu', 'vm_c_pu')]
        assert [result['delv_perc_' + ph]['value'] for ph in 'abc'] == pytest.approx(drops, abs=1e-9)
        assert result['delv_perc_max']['value'] == pytest.approx(max(drops), abs=1e-9)
        checked += 1
    assert checked > 5


def _trafo3w_project(**rated):
    import os
    from gelectrical import persistence, undo
    from gelectrical.model.project import ProjectModel

    root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    project = ProjectModel(stack=undo.Stack())
    persistence.load_project(project, os.path.join(root, 'tests', 'projects', 'cov_trafo3w.gepro'))
    project.setup_base_model()
    trafo = next(e for e in project.networkmodel.base_elements.values() if e.code == 'element_transformer3w')
    for code, value in rated.items():
        trafo.fields[code]['value'] = value
    project.build_power_model()
    return project, trafo


def test_transformer3w_system_voltages_of_old_files():
    project, trafo = _trafo3w_project()
    for side in ('mv', 'lv'):
        assert trafo.fields['vn_%s_sys_kv' % side]['value'] == trafo.fields['vn_%s_kv' % side]['value']


def test_transformer3w_buses_take_system_voltages():
    project, trafo = _trafo3w_project()
    mv_sys, lv_sys = trafo.fields['vn_mv_sys_kv']['value'], trafo.fields['vn_lv_sys_kv']['value']
    project, trafo = _trafo3w_project(vn_mv_kv=mv_sys*1.05, vn_lv_kv=lv_sys*1.05)
    net = project.power_networks.load_flow.net
    assert net.trafo3w.at[0, 'vn_mv_kv'] == pytest.approx(mv_sys*1.05)
    assert net.trafo3w.at[0, 'vn_lv_kv'] == pytest.approx(lv_sys*1.05)
    assert net.bus.at[net.trafo3w.at[0, 'mv_bus'], 'vn_kv'] == pytest.approx(mv_sys)
    assert net.bus.at[net.trafo3w.at[0, 'lv_bus'], 'vn_kv'] == pytest.approx(lv_sys)

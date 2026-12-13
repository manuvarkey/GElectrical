"""Earthing inputs and nodes without an earth return path (ADR 0043)"""

import math
import os

import pytest

from gelectrical import persistence, undo
from gelectrical.core import constants, fields
from gelectrical.model import project  # noqa: F401  (import order: model before elementmodel)
from gelectrical.model import earthingrules as er
from gelectrical.model import returnpath
from gelectrical.model.returnpath import BOND, COUPLED, EARTH, ZERO, Section, no_return_nodes, solve_zone, zone_earth
from gelectrical.persistence import migrations

from .test_earthing import Net, new, radial, rules

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

Z_CC = complex(0.06, 0.04)
Z_SS = complex(0.04, 0.03)
Z_CS = complex(0.0015, 0.025)


def coupled():
    return Section(COUPLED, Z_CC, Z_SS, Z_CS)


def earth():
    return Section(EARTH, Z_CC)


# Field visibility (decisions 2 to 5)

def test_busbar_electrode_resistance_shown_for_a_local_electrode_only():
    busbar = new('element_busbar')
    assert busbar.fields['earth_electrode']['value'] == constants.ELECTRODE_NONE
    assert not busbar.fields['r_electrode']['status_enable']
    busbar.set_text_field_value('earth_electrode', constants.ELECTRODE_LOCAL)
    assert busbar.fields['r_electrode']['status_enable']


def test_source_neutral_fields_follow_the_selections():
    trafo = new('element_transformer')
    f = trafo.fields
    assert f['neutral_earthing']['value'] == constants.NEUTRAL_SOLID
    assert not f['xn_ohm']['status_enable'] and not f['rb_earth']['status_enable']
    trafo.set_text_field_value('neutral_earthing', constants.NEUTRAL_IMPEDANCE)
    assert f['rn_ohm']['status_enable'] and f['xn_ohm']['status_enable']
    trafo.set_text_field_value('neutral_body', constants.NEUTRAL_BODY_SEPARATE)
    assert f['rb_earth']['status_enable'] and not f['rb_ohm']['status_enable']
    trafo.set_text_field_value('rb_earth', constants.EARTH_ELECTRODE)
    assert f['rb_ohm']['status_enable']
    # An isolated neutral has no RB
    trafo.set_text_field_value('neutral_earthing', constants.NEUTRAL_ISOLATED)
    assert not f['neutral_body']['status_enable'] and not f['rb_ohm']['status_enable']
    grid = new('element_grid')
    assert not grid.fields['rb_ohm']['status_enable']
    grid.set_text_field_value('neutral_earthing', constants.NEUTRAL_ELECTRODE)
    assert grid.fields['rb_ohm']['status_enable']
    assert 'Impedance' not in new('element_generator').fields['neutral_earthing']['selection_list']


def test_electrode_resistance_must_be_positive():
    validate = new('element_busbar').fields['r_electrode']['validation_func']
    assert validate('2*5') == 10
    with pytest.raises(ValueError):
        validate(0)


def test_source_earth_resistance():
    trafo = new('element_transformer')
    assert fields.source_earth_resistance(trafo.fields) == 0  # Linked, RE ideal
    trafo.set_text_field_value('re_earth', constants.EARTH_ELECTRODE)
    trafo.set_text_field_value('re_ohm', 2)
    assert fields.source_earth_resistance(trafo.fields) == 2
    trafo.set_text_field_value('neutral_body', constants.NEUTRAL_BODY_SEPARATE)
    assert fields.source_earth_resistance(trafo.fields) == 0  # RB ideal
    trafo.set_text_field_value('rb_earth', constants.EARTH_ELECTRODE)
    trafo.set_text_field_value('rb_ohm', 5)
    assert fields.source_earth_resistance(trafo.fields) == 5
    # Isolated: the neutral has no earth; RE stays the substation earth
    trafo.set_text_field_value('neutral_earthing', constants.NEUTRAL_ISOLATED)
    assert fields.source_earth_resistance(trafo.fields) is None
    assert fields.substation_earth_resistance(trafo.fields) == 2


def test_neutral_impedance_goes_to_pandapower_only_when_selected():
    trafo = new('element_transformer', xn_ohm=20, rn_ohm=5)
    model = trafo.get_power_model('t')[0][2]
    assert model['xn_ohm'] == 0 and 'rn_ohm' not in model
    trafo.set_text_field_value('neutral_earthing', constants.NEUTRAL_IMPEDANCE)
    model = trafo.get_power_model('t')[0][2]
    assert model['xn_ohm'] == 20 and model['rn_ohm'] == 5


def test_line_return_conductors():
    cable = new('element_line_cable')
    assert cable.fields['return_conductor']['status_enable']
    assert cable.return_path_section(50, 100).kind == COUPLED
    r0_connected = cable.fields['r0g_ohm_per_km']['value']
    cable.set_text_field_value('return_conductor', constants.RETURN_NOT_CONNECTED)
    assert cable.return_path_section(50, 100).kind == EARTH
    # Earth return zero sequence, as for a cable without CPE
    no_cpe = new('element_line_cable', cpe='None')
    assert cable.fields['r0g_ohm_per_km']['value'] == pytest.approx(no_cpe.fields['r0g_ohm_per_km']['value'])
    assert cable.fields['r0g_ohm_per_km']['value'] != pytest.approx(r0_connected)
    assert not no_cpe.fields['return_conductor']['status_enable']


def test_overhead_line_with_pen_is_coupled():
    line = new('element_line_custom')
    line.set_text_field_value('laying_type', line.laying_types[3])
    assert line.fields['cpe']['status_enable'] and not line.fields['return_conductor']['status_enable']
    assert line.has_pen()
    section = line.return_path_section(50, 100)
    assert section.kind == COUPLED
    # Without electrodes the model gives pandapower's loop back
    assert section.z_loop == pytest.approx(line.loop_impedance('max'))
    line.set_text_field_value('cpe', constants.OH_CPE_NONE)
    assert not line.has_pen()
    assert line.return_path_section(50, 100).kind == EARTH


# No earth return path (decision 6)

def test_tt_without_electrode_has_no_return_and_with_ra_has():
    branches = [(0, 1, earth())]
    assert no_return_nodes([0, 1], branches, zone_earth([0, 1], {}, {0: 0})) == {1}
    assert no_return_nodes([0, 1], branches, zone_earth([0, 1], {1: 20}, {0: 0})) == set()


def test_connected_return_never_has_no_return():
    branches = [(0, 1, coupled()), (1, 2, Section(ZERO))]
    assert no_return_nodes([0, 1, 2], branches, zone_earth([0, 1, 2], {}, {0: 0})) == set()


def test_electrode_beyond_a_switch():
    # 0 -earth line- 1 -switch- 2 (electrode): 1 and 2 share the electrode
    branches = [(0, 1, earth()), (1, 2, Section(ZERO))]
    assert no_return_nodes([0, 1, 2], branches, zone_earth([0, 1, 2], {2: 10}, {0: 0})) == set()
    assert no_return_nodes([0, 1, 2], branches, zone_earth([0, 1, 2], {}, {0: 0})) == {1, 2}


def test_electrode_beyond_an_open_switch():
    # ADR 0048: the PE runs through an open switch, so board 1 still
    # reaches the electrode of board 2
    branches = [(0, 1, earth()), (1, 2, Section(BOND))]
    assert no_return_nodes([0, 1, 2], branches, zone_earth([0, 1, 2], {2: 10}, {0: 0})) == set()


def test_tie_of_a_part_without_return_carries_no_current_for_faults_elsewhere():
    # 0 (source) -coupled- 1 (electrode) -earth- 2 -coupled- 3: part {2, 3}
    # has no earth return path. Faults at 0 and 1 see no change from it.
    full = solve_zone([0, 1, 2, 3], [(0, 1, coupled()), (1, 2, earth()), (2, 3, coupled())],
                      zone_earth([0, 1, 2, 3], {1: 5}, {0: 0})).dz
    alone = solve_zone([0, 1], [(0, 1, coupled())], zone_earth([0, 1], {1: 5}, {0: 0})).dz
    assert full[0] == pytest.approx(alone[0], abs=1e-12)
    assert full[1] == pytest.approx(alone[1], abs=1e-12)


def _load(name):
    model = project.ProjectModel(stack=undo.Stack())
    persistence.load_project(model, os.path.join(ROOT, name))
    return model


def _run(model):
    from gelectrical.analysis import pipeline
    pipeline.run_analysis(model)
    return model


def _node(model, ref):
    network = model.networkmodel
    ekey = next(k for k, e in network.base_elements.items() if e.fields.get('ref', {}).get('value') == ref)
    return model.powermodel.node_results[network.gnode_element_mapping_inverted[ekey][-1]]


def test_tt_loads_without_electrode_get_no_earth_fault_current():
    # cov_earthing: X4 and X5 behind cables without CPE, no RA
    model = _run(_load('tests/projects/cov_earthing.gepro'))
    for ref in ('X4', 'X5'):
        result = _node(model, ref)
        assert result['ikss_ka_1ph_max']['value'] == 0
        assert result['ikss_ka_1ph_min']['value'] == 0
        assert result['lg_return_path']['value'] == returnpath.BASIS_NO_RETURN
    # The busbar feeding them still has its return through the source
    assert _node(model, 'B4')['ikss_ka_1ph_max']['value'] > 1
    # Not reported as an earth current or EPR
    for node in model.networkmodel.global_nodes:
        result = model.powermodel.node_results.get(node, {})
        if result.get('lg_return_path', {}).get('value') == returnpath.BASIS_NO_RETURN:
            assert 'epr_v' not in result and 'i_e_ka' not in result


def test_nodes_without_supply_keep_nan():
    # cov_advanced has a node without supply: pandapower gives NaN
    model = _run(_load('tests/projects/cov_advanced.gepro'))
    nan_nodes = [result for result in model.powermodel.node_results.values()
                 if math.isnan(result.get('ikss_ka_1ph_max', {}).get('value', 0))]
    assert nan_nodes
    assert all('lg_return_path' not in result for result in nan_nodes)


# Migration from file version 0 (section 7)

def _page(*elements):
    return {'proj_drawing_page_0.json': ['DrawingModel', {'fields': {}, 'elements': list(elements)}]}


def _element(code, **values):
    return {'code': code, 'fields': {k: {'value': v, 'type': 'str'} for k, v in values.items()}}


def _migrated(element, system='TN-S'):
    document = {'proj_fields': {'Earthing': {'default_earthing_system': {'value': system}}}}
    pages = migrations.migrate_v0_to_v1(document, _page(element))
    return pages['proj_drawing_page_0.json'][1]['elements'][0]['fields']


def _v(fields_, code):
    return fields_[code]['value']


def test_migration_busbar_and_grid():
    f = _migrated(_element('element_busbar', r_grid=0))
    assert _v(f, 'earth_electrode') == constants.ELECTRODE_NONE and 'r_grid' not in f
    f = _migrated(_element('element_busbar', r_grid=4))
    assert _v(f, 'earth_electrode') == constants.ELECTRODE_LOCAL and _v(f, 'r_electrode') == 4
    assert _v(_migrated(_element('element_grid', r_b=0)), 'neutral_earthing') == constants.NEUTRAL_SOLID
    assert (_v(_migrated(_element('element_grid', r_b=0, earthing_system='IT')), 'neutral_earthing')
            == constants.NEUTRAL_ISOLATED)
    f = _migrated(_element('element_grid', r_b=3))
    assert _v(f, 'neutral_earthing') == constants.NEUTRAL_ELECTRODE and _v(f, 'rb_ohm') == 3


def test_migration_sources():
    trafo = _migrated(_element('element_transformer', xn_ohm=0))
    assert _v(trafo, 'neutral_earthing') == constants.NEUTRAL_SOLID
    trafo = _migrated(_element('element_transformer', xn_ohm=0, earthing_system='Default'), system='IT')
    assert _v(trafo, 'neutral_earthing') == constants.NEUTRAL_ISOLATED
    trafo = _migrated(_element('element_transformer', xn_ohm=50, earthing_system='IT'))
    assert _v(trafo, 'neutral_earthing') == constants.NEUTRAL_IMPEDANCE
    assert (_v(_migrated(_element('element_generator', earthing_system='IT')), 'neutral_earthing')
            == constants.NEUTRAL_ISOLATED)
    t3 = _migrated(_element('element_transformer3w', earthing_system_mv='TN-S', earthing_system_lv='IT'))
    assert _v(t3, 'neutral_earthing_mv') == constants.NEUTRAL_SOLID
    assert _v(t3, 'neutral_earthing_lv') == constants.NEUTRAL_ISOLATED


@pytest.mark.parametrize('laying, old, cpe, connected', [
    ('OH Line - \n3 phase with neutral\nHorizontal arrangement', {'cpe': 'Neutral'}, constants.OH_CPE_PEN, None),
    ('OH Line - \n1 phase with neutral', {'cpe': 'Ground return'}, constants.OH_CPE_NONE, None),
    ('UG cable - \n3 phase multicore with armour', {'cpe': 'Armour'}, None, constants.RETURN_CONNECTED),
    ('UG cable - \n3 phase multicore with armour', {'cpe': 'Ground return'}, None, constants.RETURN_NOT_CONNECTED),
    ('UG cable - \n1 core with screen\nTrefoil', {'bonding': 'Both ends'}, None, constants.RETURN_CONNECTED),
    ('UG cable - \n1 core with screen\nFlat', {'bonding': 'Cross-bonded'}, None, constants.RETURN_CONNECTED),
    ('UG cable - \n1 core with screen\nFlat', {'bonding': 'Single point'}, None, constants.RETURN_NOT_CONNECTED),
])
def test_migration_custom_lines(laying, old, cpe, connected):
    f = _migrated(_element('element_line_custom', laying_type=laying, **old))
    assert 'bonding' not in f
    if cpe:
        assert _v(f, 'cpe') == cpe
    if connected:
        assert _v(f, 'return_conductor') == connected


def test_migration_iec_cable():
    f = _migrated(_element('element_line_cable', cpe='Cable armour'))
    assert _v(f, 'return_conductor') == constants.RETURN_CONNECTED


def test_migration_moves_source_busbar_electrodes():
    # cov_earthing: B3 (r_grid 10) at the IT transformer T2, B4 (50) at the TT
    # transformer T3
    model = _load('tests/projects/cov_earthing.gepro')
    elements = {e.fields['ref']['value']: e for page in model.drawing_models for e in page.elements
                if 'ref' in e.fields}
    for bus, trafo, value, neutral in (('B3', 'T2', 10, constants.NEUTRAL_ISOLATED),
                                       ('B4', 'T3', 50, constants.NEUTRAL_SOLID)):
        assert elements[bus].fields['earth_electrode']['value'] == constants.ELECTRODE_NONE
        f = elements[trafo].fields
        assert f['neutral_earthing']['value'] == neutral
        assert f['neutral_body']['value'] == constants.NEUTRAL_BODY_LINKED
        assert f['re_earth']['value'] == constants.EARTH_ELECTRODE
        assert f['re_ohm']['value'] == value
        assert f['re_ohm']['status_enable']


# Rules E-19, E-20, E-21

def test_e19_one_electrode_entry_per_node():
    net, k = radial(trafo_system='TN-S')
    trafo = net.model.base_elements[k['T1']]
    trafo.set_text_field_value('re_earth', constants.EARTH_ELECTRODE)
    assert k['T1'] in rules(net, net.build())[er.E19]['pass']
    result = rules(net, net.build(r_grid={2: 10}))[er.E19]  # busbar B1 electrode at the same node
    assert k['T1'] in result['fail'] and k['B1'] in result['fail']


@pytest.mark.parametrize('system, neutral, ok', [('IT', 'Isolated', True), ('IT', 'Impedance', True),
                                                 ('IT', 'Solid', False), ('TT', 'Isolated', False),
                                                 ('TN-S', 'Solid', True), ('TN-C', 'Impedance', True)])
def test_e20_neutral_earthing_matches_the_system(system, neutral, ok):
    net, k = radial(trafo_system=system)
    net.model.base_elements[k['T1']].set_text_field_value('neutral_earthing', neutral)
    result = rules(net, net.build())[er.E20]
    assert k['T1'] in result['pass' if ok else 'fail']


def test_e21_pen_line_feeds_tn_c():
    net = Net()
    net.add(new('element_grid', ref='G1'), 1)
    t1 = net.add(new('element_transformer', ref='T1', earthing_system='TN-C'), 1, 2)
    net.add(new('element_busbar', ref='B1'), 2)
    line = new('element_line_custom', ref='W1')
    line.set_text_field_value('laying_type', line.laying_types[3])
    w1 = net.add(line, 2, 3)
    net.add(new('element_load', ref='X1'), 3)
    assert w1 in rules(net, net.build())[er.E21]['pass']
    net.model.base_elements[t1].set_text_field_value('earthing_system', 'TT')
    result = rules(net, net.build())
    assert w1 in result[er.E21]['fail']
    assert result[er.E21]['level'] == er.WARNING


# Substation earth, unbonded and isolated neutrals

def test_transformer_earth_networks_from_the_inputs():
    """ADR 0047 phase 1: the earth networks built from RE, RB, Linked /
    Separate and the earthing system"""
    from gelectrical.model.earthnetworks import BODY, NEUTRAL
    net, k = radial(trafo_system='TN-S')
    t1 = k['T1']
    trafo = net.model.base_elements[t1]
    trafo.set_text_field_value('re_earth', constants.EARTH_ELECTRODE)
    trafo.set_text_field_value('re_ohm', 2)
    net.build()

    def points(node):
        model = net.model.earth_model()
        return {(c.kind, c.network, model.resistance(c.network)) for c in model.at_node(node) if c.ekey == t1}

    re, rb = f'RE:{t1}', f'RB:{t1}'
    # The HV earth is on RE
    assert points(1) == {(BODY, re, 2)}
    # Linked: neutral and exposed parts share RE
    assert points(2) == {(NEUTRAL, re, 2), (BODY, re, 2)}
    # Separate in TN: the PE starts at the neutral on RB; RE stays on the HV side
    trafo.set_text_field_value('neutral_body', constants.NEUTRAL_BODY_SEPARATE)
    trafo.set_text_field_value('rb_earth', constants.EARTH_ELECTRODE)
    trafo.set_text_field_value('rb_ohm', 5)
    assert points(2) == {(NEUTRAL, rb, 5), (BODY, rb, 5)}
    # Separate in TT: RB earths the neutral only, the substation bodies are on RE
    trafo.set_text_field_value('earthing_system', 'TT')
    assert points(2) == {(NEUTRAL, rb, 5), (BODY, re, 2)}
    assert net.model.earth_model().entries()[2] == [(t1, 5), (t1, 2)]
    # Isolated: no neutral earth, the bodies are on RE
    trafo.set_text_field_value('neutral_earthing', constants.NEUTRAL_ISOLATED)
    assert points(2) == {(BODY, re, 2)}


def test_e19_counts_the_substation_earth_at_the_hv_node():
    net, k = radial(trafo_system='TN-S')
    trafo = net.model.base_elements[k['T1']]
    trafo.set_text_field_value('re_earth', constants.EARTH_ELECTRODE)
    b0 = net.add(new('element_busbar', ref='B0'), 1)
    result = rules(net, net.build(r_grid={1: 1}))[er.E19]
    assert b0 in result['fail'] and k['T1'] in result['fail']


def test_unbonded_neutral_loop_goes_through_rb_and_ra():
    # TT source 0 with RB 3; board 1 behind an earth-return line with RA 20
    branches = [(0, 1, earth())]
    dz = solve_zone([0, 1], branches, zone_earth([0, 1], {1: 20}, {0: 3}, {0})).dz
    assert dz[1] == pytest.approx(3 + 20)
    # A board at the source node with its own RA 5: loop RB + RA
    dz = solve_zone([0, 1], branches, zone_earth([0, 1], {0: 5, 1: 20}, {0: 3}, {0})).dz
    assert dz[0] == pytest.approx(3 + 5)
    # Bonded (TN): a fault at the source node is metallic
    assert solve_zone([0, 1], branches, zone_earth([0, 1], {1: 20}, {0: 3})).dz[0] == pytest.approx(0)


def test_zone_fed_by_isolated_neutrals_has_no_earth_fault_current():
    net, k = radial(trafo_system='IT')
    net.model.base_elements[k['T1']].set_text_field_value('neutral_earthing', constants.NEUTRAL_ISOLATED)
    net.build()
    result = returnpath.lg_corrections(net.model, {1: 11, 2: 0.4, 3: 0.4, 4: 0.4}, 50, 100)
    for node in (2, 3, 4):
        assert result[node]['no_return'] and result[node]['basis'] == returnpath.BASIS_ISOLATED
    assert not result[1]['no_return']  # the HV side has an earthed source


def test_e21_iec_cable_with_pen():
    net, k = radial(trafo_system='TN-S')
    cable = net.model.base_elements[k['W1']]
    assert cable.has_pen()  # CPE Neutral is a PEN
    assert k['W1'] in rules(net, net.build())[er.E21]['fail']
    cable.set_text_field_value('cpe', cable.cpe_list[2])  # PE as an additional core
    assert not cable.has_pen()
    result = rules(net, net.build()).get(er.E21, {'fail': set(), 'pass': set()})
    assert k['W1'] not in result['fail'] | result['pass']


# Return conductor connected at one end only (ADR 0046)

@pytest.mark.parametrize('value, bonding', [(constants.RETURN_CONNECTED, 'both'), (constants.RETURN_NOT_CONNECTED, None),
                                            (constants.RETURN_SOURCE_END, 'source'),
                                            (constants.RETURN_LOAD_END, 'load')])
def test_cable_return_bonding(value, bonding):
    """A CPE connected at one end floats at the other: an earth return for
    faults at the nodes, but its metallic loop is kept for a fault onto it"""
    connected = new('element_line_cable', cpe='Cable armour', armour_material='Steel', armour_cross_section=44)
    cable = new('element_line_cable', cpe='Cable armour', armour_material='Steel', armour_cross_section=44,
                return_conductor=value)
    assert cable.return_bonding() == bonding
    assert cable.earth_return() == (bonding != 'both')
    assert cable.return_path_section(50, 100).kind == (COUPLED if bonding == 'both' else EARTH)
    if bonding in ('source', 'load'):
        not_connected = new('element_line_cable', cpe='Cable armour', armour_material='Steel',
                            armour_cross_section=44, return_conductor=constants.RETURN_NOT_CONNECTED)
        # Faults at the nodes: the same zero sequence as not connected
        assert cable.fields['r0g_ohm_per_km']['value'] == pytest.approx(not_connected.fields['r0g_ohm_per_km']['value'])
    if bonding is not None:
        for case in ('max', 'min'):
            assert cable.metallic_loop_impedance(case) == pytest.approx(connected.loop_impedance(case), rel=1e-3)
    assert new('element_line_cable', cpe='None', return_conductor=value).return_bonding() is None


@pytest.mark.parametrize('laying', [6, 7, 8])
def test_custom_line_return_bonding(laying):
    """Armour (6) and screens (7, 8) connected at one end: earth return for
    the nodes, the metallic loop of the connected conductor for a fault onto
    it, and the screens keep their short-circuit rating"""
    def custom(**values):
        line = new('element_line_custom')
        line.set_text_field_value('laying_type', line.laying_types[laying])
        for key, value in dict(conductor_material='Copper', conductor_cross_section=240, dims_dia=18.4,
                               dims_d=0.045, screen_dia=42, length_km=2, **values).items():
            line.set_text_field_value(key, value)
        return line
    connected = custom()
    one_end = custom(return_conductor=constants.RETURN_SOURCE_END)
    assert one_end.return_bonding() == 'source'
    assert one_end.return_path_section(50, 100).kind == EARTH
    assert custom(return_conductor=constants.RETURN_LOAD_END).return_bonding() == 'load'
    for case in ('max', 'min'):
        assert one_end.metallic_loop_impedance(case) == pytest.approx(connected.loop_impedance(case), rel=1e-2)
    assert one_end.fields['cpe_sc_current_rating']['value'] == pytest.approx(
        connected.fields['cpe_sc_current_rating']['value'])


def test_transferred_voltages_per_fault():
    """Per fault the voltages are kept apart; the plain form is the highest"""
    corrections = {'F1': {'transfer': {'A': 0.5, 'B': 0.25}}, 'F2': {'transfer': {'A': 0.1}},
                   'F3': {'transfer': {'A': 1.0}, 'no_return': True}}
    fault_ka = {'F1': 2.0, 'F2': 30.0, 'F3': 5.0}
    assert returnpath.transferred_voltages(corrections, fault_ka, per_fault=True) == {
        'A': {'F1': 1000.0, 'F2': 3000.0}, 'B': {'F1': 500.0}}
    assert returnpath.transferred_voltages(corrections, fault_ka) == {'A': 3000.0, 'B': 500.0}


def test_worst_fault_pairs_each_voltage_with_its_own_time():
    """A short fault may have a higher voltage: the check with the smallest
    margin is kept, not the highest voltage"""
    from gelectrical.core import standards
    voltages = {'fast': 400.0, 'slow': 150.0}
    times = {'fast': 0.1, 'slow': 5.0}
    voltage, limit, t_f = er._worst_fault(voltages, times, 5.0, standards.permissible_touch_voltage)
    assert (voltage, t_f) == (150.0, 5.0)
    assert limit == pytest.approx(standards.permissible_touch_voltage(5.0))


def test_worst_fault_ignores_faults_that_raise_nothing():
    """With no voltage from any fault the limit is that of the preferred
    fault (the source's own HV node), not of the longest unrelated fault"""
    from gelectrical.core import standards
    times = {'own': 0.2, 'other': 5.0}
    voltage, limit, t_f = er._worst_fault({'own': 0.0, 'other': 0.0}, times, 5.0,
                                          standards.permissible_touch_voltage, preferred='own')
    assert (voltage, t_f) == (0.0, 0.2)
    assert limit == pytest.approx(standards.permissible_touch_voltage(0.2))
    # The offset (U0 of the stress voltage) is added to the voltages
    voltage, _limit, t_f = er._worst_fault({'own': 0.0, 'other': 100.0}, times, 5.0,
                                           standards.permissible_touch_voltage, offset=240.0, preferred='own')
    assert (voltage, t_f) == (340.0, 5.0)

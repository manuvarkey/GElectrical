"""Earthing inputs and nodes without an earth return path (ADR 0043), with
the earth networks of file version 2 (ADR 0047)"""

import copy
import math
import os

import pytest

from gelectrical import persistence, undo
from gelectrical.core import constants
from gelectrical.model import project  # noqa: F401  (import order: model before elementmodel)
from gelectrical.model import earthingrules as er
from gelectrical.model import hvfaultchecks as hv
from gelectrical.model import earthvoltages, zonesolver
from gelectrical.core.equipment import BOND, COUPLED, EARTH, ZERO, Section
from gelectrical.model.zonesolver import ZoneModel
from gelectrical.persistence import migrations

from gelectrical.model import earthnetworks

from .helpers import pandapower_values
from .test_earthing import Net, new, radial, rules, set_v1
from .zone_cases import zone_earth

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

Z_CC = complex(0.06, 0.04)
Z_SS = complex(0.04, 0.03)
Z_CS = complex(0.0015, 0.025)


def coupled():
    return Section(COUPLED, Z_CC, Z_SS, Z_CS)


def earth():
    return Section(EARTH, Z_CC)


# Field visibility (decisions 2 to 5)

def test_busbar_has_no_electrode_by_default():
    busbar = new('element_busbar')
    assert busbar.fields['earth_network']['value'] == constants.EARTH_NETWORK_NONE
    assert constants.EARTH_NETWORK_NONE in busbar.fields['earth_network']['selection_list']


def test_source_neutral_fields_follow_the_selections():
    trafo = new('element_transformer')
    f = trafo.fields
    assert f['neutral_earthing']['value'] == constants.NEUTRAL_SOLID
    assert not f['xn_ohm']['status_enable'] and f['neutral_network']['status_enable']
    trafo.set_text_field_value('neutral_earthing', constants.NEUTRAL_IMPEDANCE)
    assert f['rn_ohm']['status_enable'] and f['xn_ohm']['status_enable']
    # An isolated neutral has no earth network
    trafo.set_text_field_value('neutral_earthing', constants.NEUTRAL_ISOLATED)
    assert not f['neutral_network']['status_enable'] and f['body_network']['status_enable']
    # Two earth terminals: neutral and body; no protective conductor field
    assert 'pe_network' not in f
    # A grid's neutral is on an earth network too
    grid = new('element_grid')
    assert grid.fields['neutral_network']['status_enable'] and 'rb_ohm' not in grid.fields
    assert grid.fields['neutral_earthing']['selection_list'] == [constants.NEUTRAL_ISOLATED, constants.NEUTRAL_SOLID]
    grid.set_text_field_value('neutral_earthing', constants.NEUTRAL_ISOLATED)
    assert not grid.fields['neutral_network']['status_enable']
    # A generator has RN and XN, as a transformer (ADR 0084)
    generator = new('element_generator')
    assert not generator.fields['rn_ohm']['status_enable'] and not generator.fields['xn_ohm']['status_enable']
    generator.set_text_field_value('neutral_earthing', constants.NEUTRAL_IMPEDANCE)
    assert generator.fields['rn_ohm']['status_enable'] and generator.fields['xn_ohm']['status_enable']
    assert generator.neutral_impedance() == 0
    generator.set_text_field_value('rn_ohm', 15.9)
    assert generator.neutral_impedance() == 15.9
    generator.set_text_field_value('neutral_earthing', constants.NEUTRAL_SOLID)
    assert generator.neutral_impedance() == 0


def test_new_grid_gets_an_ideal_neutral_earth():
    networks = {}
    grid = new('element_grid', ref='G1')
    earthnetworks.assign_networks(networks, grid)
    uid = grid.fields['neutral_network']['value']
    assert networks[uid] == earthnetworks.network_record('RB G1', 0)


def _v1(values, code='element_transformer', system='TN-S'):
    """Networks of version 1 inputs: ``({field: uid}, {uid: (name, R)})``"""
    networks = {}
    result = migrations.v1_networks(code, values, 'T1', system,
                                       lambda name, r: earthnetworks.add_network(networks, name, r))
    return result, {uid: (n['name'], n['r_earth']) for uid, n in networks.items()}


def test_version_1_inputs_to_networks():
    # Linked, RE ideal (the defaults): neutral and body on one ideal RE
    f, n = _v1({})
    assert f['neutral_network'] == f['body_network'] and n == {f['body_network']: ('RE T1', 0)}
    assert 'pe_network' not in f
    # Linked, RE 2
    f, n = _v1({'re_earth': migrations.EARTH_ELECTRODE, 're_ohm': 2})
    assert n[f['neutral_network']] == ('RE T1', 2) and f['body_network'] == f['neutral_network']
    # Separate: the neutral on RB; RE holds the body
    values = {'re_earth': migrations.EARTH_ELECTRODE, 're_ohm': 2, 'neutral_body': migrations.NEUTRAL_BODY_SEPARATE,
              'rb_earth': migrations.EARTH_ELECTRODE, 'rb_ohm': 5}
    f, n = _v1(values)
    assert n[f['neutral_network']] == ('RB T1', 5)
    assert n[f['body_network']] == ('RE T1', 2)
    # Isolated: no RB; the neutral field holds RE
    f, n = _v1(dict(values, neutral_earthing=constants.NEUTRAL_ISOLATED))
    assert len(n) == 1 and f['neutral_network'] == f['body_network']
    # Three-winding transformer: one RE per winding; busbar electrode
    f, n = _v1({'re_earth_lv': migrations.EARTH_ELECTRODE, 're_ohm_lv': 3}, 'element_transformer3w')
    assert n[f['body_network_mv']] == ('RE T1 MV', 0) and n[f['body_network_lv']] == ('RE T1 LV', 3)
    f, n = _v1({'earth_electrode': migrations.ELECTRODE_LOCAL, 'r_electrode': 10}, 'element_busbar')
    assert n[f['earth_network']] == ('RA T1', 10)
    assert _v1({'earth_electrode': migrations.ELECTRODE_NONE, 'r_electrode': 10}, 'element_busbar') == ({}, {})


def test_new_elements_get_their_own_networks_and_pasted_ones_none():
    networks = {}
    trafo = new('element_transformer', ref='T1')
    earthnetworks.assign_networks(networks, trafo)
    re_uid = trafo.fields['body_network']['value']
    assert networks[re_uid]['name'] == 'RE T1' and networks[re_uid]['r_earth'] == 0
    assert trafo.fields['neutral_network']['value'] == re_uid
    # A pasted copy has no earth connection, and nothing is added (ADR 0085)
    copy_ = new('element_transformer', ref='T2')
    for code in earthnetworks.network_field_codes(copy_):
        copy_.fields[code]['value'] = trafo.fields[code]['value']
    copy_.pasted = True
    earthnetworks.assign_networks(networks, copy_)
    assert {copy_.fields[code]['value'] for code in earthnetworks.network_field_codes(copy_)} == {''}
    assert list(networks) == [re_uid]
    # An element inserted with a network chosen keeps it
    inserted = new('element_transformer', ref='T3')
    inserted.fields['body_network']['value'] = re_uid
    earthnetworks.assign_networks(networks, inserted)
    assert inserted.fields['body_network']['value'] == re_uid


def test_neutral_impedance_goes_to_pandapower_only_when_selected():
    trafo = new('element_transformer', xn_ohm=20, rn_ohm=5)
    model = pandapower_values(trafo)
    assert model['xn_ohm'] == 0 and 'rn_ohm' not in model
    trafo.set_text_field_value('neutral_earthing', constants.NEUTRAL_IMPEDANCE)
    model = pandapower_values(trafo)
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
    assert ZoneModel([0, 1], branches, zone_earth([0, 1], {}, {0: 0})).no_return_nodes() == {1}
    assert ZoneModel([0, 1], branches, zone_earth([0, 1], {1: 20}, {0: 0})).no_return_nodes() == set()


def test_connected_return_never_has_no_return():
    branches = [(0, 1, coupled()), (1, 2, Section(ZERO))]
    assert ZoneModel([0, 1, 2], branches, zone_earth([0, 1, 2], {}, {0: 0})).no_return_nodes() == set()


def test_electrode_beyond_a_switch():
    # 0 -earth line- 1 -switch- 2 (electrode): 1 and 2 share the electrode
    branches = [(0, 1, earth()), (1, 2, Section(ZERO))]
    assert ZoneModel([0, 1, 2], branches, zone_earth([0, 1, 2], {2: 10}, {0: 0})).no_return_nodes() == set()
    assert ZoneModel([0, 1, 2], branches, zone_earth([0, 1, 2], {}, {0: 0})).no_return_nodes() == {1, 2}


def test_electrode_beyond_an_open_switch():
    # ADR 0048: the PE runs through an open switch, so board 1 still
    # reaches the electrode of board 2
    branches = [(0, 1, earth()), (1, 2, Section(BOND))]
    assert ZoneModel([0, 1, 2], branches, zone_earth([0, 1, 2], {2: 10}, {0: 0})).no_return_nodes() == set()


def test_tie_of_a_part_without_return_carries_no_current_for_faults_elsewhere():
    # 0 (source) -coupled- 1 (electrode) -earth- 2 -coupled- 3: part {2, 3}
    # has no earth return path. Faults at 0 and 1 see no change from it.
    full = ZoneModel([0, 1, 2, 3], [(0, 1, coupled()), (1, 2, earth()), (2, 3, coupled())],
                     zone_earth([0, 1, 2, 3], {1: 5}, {0: 0})).solve().dz
    alone = ZoneModel([0, 1], [(0, 1, coupled())], zone_earth([0, 1], {1: 5}, {0: 0})).solve().dz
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
    return model.results.node_results[network.gnode_element_mapping_inverted[ekey][-1]]


def test_tt_loads_without_electrode_get_no_earth_fault_current():
    # cov_earthing: X4 and X5 behind cables without CPE, no RA
    model = _run(_load('tests/projects/cov_earthing.gepro'))
    for ref in ('X4', 'X5'):
        result = _node(model, ref)
        assert result['ikss_ka_1ph_max']['value'] == 0
        assert result['ikss_ka_1ph_min']['value'] == 0
        assert result['lg_return_path']['value'] == earthvoltages.BASIS_NO_RETURN
    # The busbar feeding them still has its return through the source
    assert _node(model, 'B4')['ikss_ka_1ph_max']['value'] > 1
    # Not reported as an earth current or EPR
    for node in model.networkmodel.global_nodes:
        result = model.results.node_results.get(node, {})
        if result.get('lg_return_path', {}).get('value') == earthvoltages.BASIS_NO_RETURN:
            assert 'epr_v' not in result and 'i_e_ka' not in result


def test_nodes_without_supply_keep_nan():
    # cov_advanced has a node without supply: pandapower gives NaN
    model = _run(_load('tests/projects/cov_advanced.gepro'))
    nan_nodes = [result for result in model.results.node_results.values()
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


def test_migration_to_version_2():
    document = {'proj_fields': {'Earthing': {'default_earthing_system': {'value': 'TN-S'}}}}
    trafo = _element('element_transformer', ref='T1', neutral_body=migrations.NEUTRAL_BODY_SEPARATE,
                     re_earth=migrations.EARTH_ELECTRODE, re_ohm=2, rb_earth=migrations.EARTH_ELECTRODE, rb_ohm=5)
    busbar = _element('element_busbar', ref='B1', earth_electrode=migrations.ELECTRODE_LOCAL, r_electrode=10)
    grid = _element('element_grid', ref='G1', neutral_earthing=migrations.NEUTRAL_ELECTRODE, rb_ohm=3)
    solid = _element('element_grid', ref='G2', neutral_earthing=constants.NEUTRAL_SOLID, rb_ohm=1)
    networks, pages = migrations.migrate_v1_to_v2(document, _page(trafo, busbar, grid, solid))
    t, b, g, s = (e['fields'] for e in pages['proj_drawing_page_0.json'][1]['elements'])
    assert [(n['name'], n['r_earth']) for n in networks.values()] == [
        ('RE T1', 2), ('RB T1', 5), ('RA B1', 10), ('RB G1', 3), ('RB G2', 0)]
    assert list(networks) == ['N1', 'N2', 'N3', 'N4', 'N5']
    assert (_v(t, 'neutral_network'), _v(t, 'body_network')) == ('N2', 'N1') and 'pe_network' not in t
    assert _v(b, 'earth_network') == 'N3'
    assert not {'neutral_body', 're_earth', 're_ohm', 'rb_earth', 'rb_ohm'} & set(t)
    assert not {'earth_electrode', 'r_electrode'} & set(b)
    # Grid *Electrode* with RB: *Solid* on a network of RB; *Solid*: ideal
    assert _v(g, 'neutral_earthing') == constants.NEUTRAL_SOLID and _v(g, 'neutral_network') == 'N4'
    assert _v(s, 'neutral_network') == 'N5' and 'rb_ohm' not in g and 'rb_ohm' not in s


def test_version_2_grids_saved_before_the_grid_network():
    grid = _element('element_grid', ref='G1', neutral_earthing=migrations.NEUTRAL_ELECTRODE, rb_ohm=3)
    networks = {'N1': earthnetworks.network_record('RE T1', 1)}
    pages = migrations.migrate_v2_grids({}, _page(grid), networks)
    g = pages['proj_drawing_page_0.json'][1]['elements'][0]['fields']
    assert _v(g, 'neutral_network') == 'N2' and networks['N2'] == earthnetworks.network_record('RB G1', 3)
    # Current files are left alone
    assert migrations.migrate_v2_grids({}, pages, networks) == pages and len(networks) == 2


def _v(fields_, code):
    return fields_[code]['value']


def test_migration_busbar_and_grid():
    f = _migrated(_element('element_busbar', r_grid=0))
    assert _v(f, 'earth_electrode') == migrations.ELECTRODE_NONE and 'r_grid' not in f
    f = _migrated(_element('element_busbar', r_grid=4))
    assert _v(f, 'earth_electrode') == migrations.ELECTRODE_LOCAL and _v(f, 'r_electrode') == 4
    assert _v(_migrated(_element('element_grid', r_b=0)), 'neutral_earthing') == constants.NEUTRAL_SOLID
    assert (_v(_migrated(_element('element_grid', r_b=0, earthing_system='IT')), 'neutral_earthing')
            == constants.NEUTRAL_ISOLATED)
    f = _migrated(_element('element_grid', r_b=3))
    assert _v(f, 'neutral_earthing') == migrations.NEUTRAL_ELECTRODE and _v(f, 'rb_ohm') == 3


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
        assert elements[bus].fields['earth_network']['value'] == constants.EARTH_NETWORK_NONE
        f = elements[trafo].fields
        assert f['neutral_earthing']['value'] == neutral
        re_uid = f['body_network']['value']
        assert f['neutral_network']['value'] == re_uid   # Linked
        assert model.earth_networks[re_uid] == earthnetworks.network_record('RE ' + trafo, value)
    # The busbar networks left the list
    assert not any(n['name'].startswith('RA B') for n in model.earth_networks.values())


def test_version_0_file_gets_the_current_form():
    """B1 is at the grid G1 and B2 in a part without a source. So the electrode of B1 goes to the
    grid, in parallel with its own, and the one of B2 stays. The stored data is not changed."""
    stored = persistence.read_gepro(os.path.join(ROOT, 'tests/projects/edge/islanded.gepro'))
    assert stored[0]['_file_version'] == migrations.PROJECT_FILE_VER_0
    for element in stored[1]['proj_drawing_page_0.json'][1]['elements']:
        if element['code'] == 'element_busbar':
            element['fields']['r_grid'] = {'value': 4, 'type': 'float'}
        elif element['code'] == 'element_grid':
            element['fields']['r_b'] = {'value': 12, 'type': 'float'}
    before = copy.deepcopy(stored)
    document, pages = migrations.current_form(*stored)
    assert stored == before
    assert document['_file_version'] == constants.PROJECT_FILE_VER
    networks = {record['uid']: (record['name'], record['r_earth']) for record in document['proj_earth_networks']}
    assert list(networks.values()) == [('RB G1', pytest.approx(3)), ('RA B2', 4)]
    elements = {_v(e['fields'], 'ref'): e['fields'] for e in pages['proj_drawing_page_0.json'][1]['elements']
                if 'ref' in e['fields']}
    assert networks[_v(elements['G1'], 'neutral_network')][0] == 'RB G1'
    assert _v(elements['B1'], 'earth_network') == constants.EARTH_NETWORK_NONE
    assert networks[_v(elements['B2'], 'earth_network')][0] == 'RA B2'
    # The current form stays as it is
    assert migrations.current_form(document, pages) == (document, pages)


def test_system_voltage_of_a_transformer_stored_without_it():
    trafo = _element('element_transformer', vn_lv_kv=0.433)
    given = _element('element_transformer3w', vn_mv_kv=11, vn_lv_kv=0.433, vn_lv_sys_kv=0.415)
    _document, pages = migrations.current_form({'_file_version': constants.PROJECT_FILE_VER}, _page(trafo, given))
    two, three = (e['fields'] for e in pages['proj_drawing_page_0.json'][1]['elements'])
    assert _v(two, 'vn_lv_sys_kv') == 0.433
    assert (_v(three, 'vn_mv_sys_kv'), _v(three, 'vn_lv_sys_kv')) == (11, 0.415)


# Rules E-19, E-20, E-21

def test_e19_one_electrode_entry_per_node():
    net, k = radial(trafo_system='TN-S')
    trafo = net.model.base_elements[k['T1']]
    set_v1(net, trafo, re_earth=migrations.EARTH_ELECTRODE)
    assert k['T1'] in rules(net, net.build())[er.E19]['pass']
    result = rules(net, net.build(r_grid={2: 10}))[er.E19]  # busbar B1 electrode at the same node
    assert k['T1'] in result['fail'] and k['B1'] in result['fail']


def test_e19_is_a_warning():
    assert er.earthing_rules[er.E19].level == er.WARNING


def test_e19_counts_one_network_once():
    """Two entries at one node on the same earth network are one body of
    earth: no warning (ADR 0066 decision 7)"""
    net, k = radial(trafo_system='TN-S')
    trafo = net.model.base_elements[k['T1']]
    set_v1(net, trafo, re_earth=migrations.EARTH_ELECTRODE)
    earthing = net.build(r_grid={2: 10})
    net.model.base_elements[k['B1']].fields['earth_network']['value'] = trafo.fields['body_network']['value']
    result = rules(net, earthing)[er.E19]
    assert k['T1'] in result['pass'] and k['B1'] in result['pass']


def test_e19_flags_nodes_joined_by_a_switching_device():
    """An electrode at node 3, joined to the transformer node 2 by the
    breaker Q1 (no impedance), on another network: a warning for both"""
    net, k = radial(trafo_system='TN-S')
    trafo = net.model.base_elements[k['T1']]
    set_v1(net, trafo, re_earth=migrations.EARTH_ELECTRODE)
    b2 = net.add(new('element_busbar', ref='B2'), 3)
    result = rules(net, net.build(r_grid={3: 10}))[er.E19]
    assert k['T1'] in result['fail'] and b2 in result['fail']


@pytest.mark.parametrize('system', ['TT', 'IT', 'TN-S'])
def test_e19_reads_default_as_the_project_default_system(system):
    """A source on *Default* gives the same result as one set to the default
    system of the project (backlog C75). T1 has separate earths: RB for the
    neutral and RE. In TT and IT the LV protective conductors are on RE, so
    two networks meet at the LV node; in TN they start at the neutral on RB."""
    def result(own, **settings):
        net, k = radial(trafo_system=own)
        trafo = net.model.base_elements[k['T1']]
        set_v1(net, trafo, re_earth=migrations.EARTH_ELECTRODE, neutral_body=migrations.NEUTRAL_BODY_SEPARATE,
               rb_earth=migrations.EARTH_ELECTRODE, rb_ohm=5)
        e19 = rules(net, net.build(**settings))[er.E19]
        return {name: ekeys for name, ekeys in e19.items() if name != 'level'}, k['T1']

    default, t1 = result('Default', default_earthing_system=system)
    assert default == result(system)[0]
    assert t1 in default['pass' if system == 'TN-S' else 'fail']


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


def test_e30_lists_a_pen_without_resistance():
    """A generic line with a PEN needs R0n above R: R0n = R + 3*R_PEN"""
    net, k = radial(trafo_system='TN-C')
    line = new('element_line', ref='W9', cpe=constants.LINE_CPE_PEN, r_ohm_per_km=0.2, r0n_ohm_per_km=0.2)
    w9 = net.add(line, 2, 3)
    result = rules(net, net.build())[er.E30]
    assert result['fail'] == {w9} and result['level'] == er.WARNING
    line.set_text_field_value('r0n_ohm_per_km', 0.8)
    assert er.E30 not in rules(net, net.build())
    # Not a PEN: R0n does not carry the earth fault current
    line.set_text_field_value('r0n_ohm_per_km', 0.2)
    line.set_text_field_value('cpe', constants.LINE_CPE_SEPARATE)
    assert er.E30 not in rules(net, net.build())


# Substation earth, unbonded and isolated neutrals

def test_transformer_earth_networks_from_the_inputs():
    """ADR 0047: the earth networks of the version 1 inputs RE, RB, Linked /
    Separate and the earthing system"""
    from gelectrical.model.earthnetworks import BODY, NEUTRAL, build_earth_model
    net, k = radial(trafo_system='TN-S')
    t1 = k['T1']
    trafo = net.model.base_elements[t1]
    set_v1(net, trafo, re_earth=migrations.EARTH_ELECTRODE, re_ohm=2)
    net.build()

    def points(node):
        model = build_earth_model(net.model, 'TN-S')
        return {(c.kind, c.network, model.resistance(c.network)) for c in model.at_node(node) if c.ekey == t1}

    re = trafo.fields['body_network']['value']
    # The HV earth is on RE
    assert points(1) == {(BODY, re, 2)}
    # Linked: neutral and exposed parts share RE
    assert points(2) == {(NEUTRAL, re, 2), (BODY, re, 2)}
    # Separate in TN: the PE starts at the neutral on RB; RE stays on the HV side
    set_v1(net, trafo, neutral_body=migrations.NEUTRAL_BODY_SEPARATE, rb_earth=migrations.EARTH_ELECTRODE, rb_ohm=5)
    re, rb = trafo.fields['body_network']['value'], trafo.fields['neutral_network']['value']
    assert points(1) == {(BODY, re, 2)}
    assert points(2) == {(NEUTRAL, rb, 5), (BODY, rb, 5)}
    # Separate in TT: RB earths the neutral only, the substation bodies are on RE
    trafo.set_text_field_value('earthing_system', 'TT')
    set_v1(net, trafo)
    re, rb = trafo.fields['body_network']['value'], trafo.fields['neutral_network']['value']
    assert points(2) == {(NEUTRAL, rb, 5), (BODY, re, 2)}
    assert build_earth_model(net.model, 'TN-S').entries()[2] == [(t1, 5), (t1, 2)]
    # Isolated: no neutral earth, the bodies are on RE
    trafo.set_text_field_value('neutral_earthing', constants.NEUTRAL_ISOLATED)
    assert points(2) == {(BODY, re, 2)}


def test_e19_counts_the_substation_earth_at_the_hv_node():
    net, k = radial(trafo_system='TN-S')
    trafo = net.model.base_elements[k['T1']]
    set_v1(net, trafo, re_earth=migrations.EARTH_ELECTRODE)
    b0 = net.add(new('element_busbar', ref='B0'), 1)
    result = rules(net, net.build(r_grid={1: 1}))[er.E19]
    assert b0 in result['fail'] and k['T1'] in result['fail']


def test_unbonded_neutral_loop_goes_through_rb_and_ra():
    # TT source 0 with RB 3; board 1 behind an earth-return line with RA 20
    branches = [(0, 1, earth())]
    dz = ZoneModel([0, 1], branches, zone_earth([0, 1], {1: 20}, {0: 3}, {0})).solve().dz
    assert dz[1] == pytest.approx(3 + 20)
    # A board at the source node with its own RA 5: loop RB + RA
    dz = ZoneModel([0, 1], branches, zone_earth([0, 1], {0: 5, 1: 20}, {0: 3}, {0})).solve().dz
    assert dz[0] == pytest.approx(3 + 5)
    # Bonded (TN): a fault at the source node is metallic
    assert ZoneModel([0, 1], branches, zone_earth([0, 1], {1: 20}, {0: 3})).solve().dz[0] == pytest.approx(0)


def test_zone_fed_by_isolated_neutrals_has_no_earth_fault_current():
    net, k = radial(trafo_system='IT')
    net.model.base_elements[k['T1']].set_text_field_value('neutral_earthing', constants.NEUTRAL_ISOLATED)
    net.build()
    result = zonesolver.ReturnPathModel(net.model, 50, 100).corrections({1: 11, 2: 0.4, 3: 0.4, 4: 0.4})
    for node in (2, 3, 4):
        assert result[node]['no_return'] and result[node]['basis'] == earthvoltages.BASIS_ISOLATED
    assert not result[1]['no_return']  # the HV side has an earthed source


def test_e21_iec_cable_with_pen():
    net, k = radial(trafo_system='TN-S')
    cable = net.model.base_elements[k['W1']]
    assert not cable.has_pen()  # a new cable has its own PE core (R06)
    cable.set_text_field_value('cpe', 'Neutral')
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
    """The voltages of each fault are kept apart"""
    corrections = {'F1': {'transfer': {'A': -0.5, 'B': -0.25}}, 'F2': {'transfer': {'A': -0.1}},
                   'F3': {'transfer': {'A': -1.0}, 'no_return': True}}
    fault_ka = {'F1': 2.0, 'F2': 30.0, 'F3': 5.0}
    assert earthvoltages.transferred_voltages(corrections, fault_ka) == {
        'A': {'F1': 1000.0, 'F2': 3000.0}, 'B': {'F1': 500.0}}


def test_worst_fault_pairs_each_voltage_with_its_own_time():
    """A short fault may have a higher voltage: the check with the smallest
    margin is kept, not the highest voltage"""
    from gelectrical.core import standards
    voltages = {'fast': 400.0, 'slow': 150.0}
    times = {'fast': (0.1, 'fast fault'), 'slow': (5.0, 'slow fault')}
    voltage, limit, t_f, basis = hv._worst_fault(voltages, times, (5.0, 'default'),
                                                 standards.permissible_touch_voltage)
    assert (voltage, t_f, basis) == (150.0, 5.0, 'slow fault')
    assert limit == pytest.approx(standards.permissible_touch_voltage(5.0))


def test_worst_fault_ignores_faults_that_raise_nothing():
    """With no voltage from any fault the limit is that of the preferred
    fault (the source's own HV node), not of the longest unrelated fault"""
    from gelectrical.core import standards
    times = {'own': (0.2, 'own fault'), 'other': (5.0, 'other fault')}
    voltage, limit, t_f, basis = hv._worst_fault({'own': 0.0, 'other': 0.0}, times, (5.0, 'default'),
                                                 standards.permissible_touch_voltage, preferred='own')
    assert (voltage, t_f, basis) == (0.0, 0.2, 'own fault')
    assert limit == pytest.approx(standards.permissible_touch_voltage(0.2))
    # The offset (U0 of the stress voltage) is added to the voltages
    voltage, _limit, t_f, _basis = hv._worst_fault({'own': 0.0, 'other': 100.0}, times, (5.0, 'default'),
                                                   standards.permissible_touch_voltage, offset=240.0,
                                                   preferred='own')
    assert (voltage, t_f) == (340.0, 5.0)


# Presets of the declared earthing system (ADR 0047 section 4a)

def _placed(code, **values):
    networks = {}
    element = new(code, ref='T1', **values)
    earthnetworks.assign_networks(networks, element)
    return networks, element


WINDING_EARTHS = ('neutral_network_mv', 'body_network_mv', 'neutral_network_lv', 'body_network_lv')


def test_a_new_three_winding_transformer_has_one_common_earth():
    """Tank and both secondary neutrals stand on one substation earth"""
    networks, trafo = _placed('element_transformer3w')
    assert [record['name'] for record in networks.values()] == ['RE T1']
    assert {trafo.fields[code]['value'] for code in WINDING_EARTHS} == set(networks)


def test_a_winding_with_a_chosen_earth_keeps_it():
    networks = {}
    own = earthnetworks.add_network(networks, 'RE MV yard', 3)
    trafo = new('element_transformer3w', ref='T1')
    trafo.fields['neutral_network_mv']['value'] = trafo.fields['body_network_mv']['value'] = own
    earthnetworks.assign_networks(networks, trafo)
    assert trafo.fields['body_network_mv']['value'] == own
    assert networks[trafo.fields['body_network_lv']['value']]['name'] == 'RE T1'


def test_protective_conductors_follow_the_earthing_system():
    """A winding has no PE field (owner, 2026-12-14): in TN the PE is on
    the neutral's network, otherwise on the body network"""
    networks, trafo = _placed('element_transformer')
    re_uid = trafo.fields['body_network']['value']
    rb = earthnetworks.add_network(networks, 'RB T1', 3)
    trafo.fields['neutral_network']['value'] = rb
    for system, expected in (('TN-S', rb), ('TN-C', rb), ('TT', re_uid), ('IT', re_uid)):
        trafo.fields['earthing_system']['value'] = system
        assert earthnetworks.pe_network_of(trafo, '', networks, 'TN-S') == expected
    trafo.fields['earthing_system']['value'] = 'TN-S'
    trafo.fields['neutral_earthing']['value'] = constants.NEUTRAL_ISOLATED
    assert earthnetworks.pe_network_of(trafo, '', networks, 'TN-S') == re_uid


def test_tn_preset_puts_a_neutral_without_network_on_the_body():
    networks, trafo = _placed('element_transformer')
    re_uid = trafo.fields['body_network']['value']
    rb = earthnetworks.add_network(networks, 'RB T1', 3)
    trafo.fields['neutral_network']['value'] = rb
    # A neutral on a network keeps it; TT keeps the networks (TT-a or TT-b)
    assert earthnetworks.preset_values(networks, trafo, '', 'TN-C') == {}
    assert earthnetworks.preset_values(networks, trafo, '', 'TT') == {}
    trafo.fields['neutral_network']['value'] = constants.EARTH_NETWORK_NONE
    assert earthnetworks.preset_values(networks, trafo, '', 'TN-S') == {'neutral_network': re_uid}


@pytest.mark.parametrize('system, before, after', [
    ('IT', constants.NEUTRAL_SOLID, constants.NEUTRAL_ISOLATED),
    ('IT', constants.NEUTRAL_IMPEDANCE, None),
    ('TT', constants.NEUTRAL_ISOLATED, constants.NEUTRAL_SOLID),
    ('TN-S', constants.NEUTRAL_ISOLATED, constants.NEUTRAL_SOLID),
    ('TN-S', constants.NEUTRAL_IMPEDANCE, None)])
def test_presets_set_the_neutral_earthing(system, before, after):
    networks, trafo = _placed('element_transformer', neutral_earthing=before)
    values = earthnetworks.preset_values(networks, trafo, '', system)
    assert values.get('neutral_earthing') == after


def test_default_preset_uses_the_project_default():
    networks, trafo = _placed('element_transformer')
    assert earthnetworks.preset_values(networks, trafo, '', 'Default', 'IT') == {
        'neutral_earthing': constants.NEUTRAL_ISOLATED}


def test_grid_presets_change_only_the_neutral():
    networks = {}
    grid = new('element_grid', ref='G1')
    assert earthnetworks.preset_values(networks, grid, '', 'IT') == {'neutral_earthing': constants.NEUTRAL_ISOLATED}
    assert earthnetworks.preset_values(networks, grid, '', 'TN-S') == {} and networks == {}


def test_tt_busbar_preset_adds_an_electrode_of_the_default_resistance():
    networks = {}
    busbar = new('element_busbar', ref='B4')
    values = earthnetworks.preset_values(networks, busbar, '', 'TT')
    uid = values['earth_network']
    assert networks[uid] == earthnetworks.network_record('RA B4', constants.EARTH_ELECTRODE_DEFAULT_OHM) \
        and constants.EARTH_ELECTRODE_DEFAULT_OHM == 10
    busbar.fields['earth_network']['value'] = uid
    assert earthnetworks.preset_values(networks, busbar, '', 'TT') == {}
    assert earthnetworks.preset_values({}, new('element_busbar'), '', 'TN-C-S') == {}
    assert earthnetworks.network_choices(networks)[uid][0] == 'RA B4 (10 Ω)'


def test_earthed_neutral_without_network_is_listed():
    net, k = radial()
    trafo = net.model.base_elements[k['T1']]
    trafo.fields['neutral_network']['value'] = ''
    result = rules(net, net.build())
    assert result[er.NO_NETWORK]['fail'] == {k['T1']}
    trafo.set_text_field_value('neutral_earthing', constants.NEUTRAL_ISOLATED)
    assert er.NO_NETWORK not in rules(net, net.build())


def test_new_network_names_are_unique():
    """Elements not yet numbered share a reference ('B?'): the networks made
    for them get numbered names"""
    from gelectrical.model import earthnetworks
    networks = {}
    first = earthnetworks.add_network(networks, 'RA B?', 10)
    second = earthnetworks.add_network(networks, 'RA B?', 10)
    third = earthnetworks.add_network(networks, 'RA B?', 10)
    assert [networks[uid]['name'] for uid in (first, second, third)] == ['RA B?', 'RA B? 2', 'RA B? 3']


def test_a_placed_element_and_a_changed_earthing_system_get_their_preset():
    """The project decides when a preset applies, without the services"""
    model = project.ProjectModel(stack=undo.Stack())
    t3 = new('element_transformer3w', ref='T3')
    model.assign_element_networks(t3)
    neutral_mv, neutral_lv = 'neutral_earthing_mv', 'neutral_earthing_lv'

    def set_neutrals(value):
        for code in (neutral_mv, neutral_lv):
            t3.fields[code]['value'] = value

    # Placed: each winding, but not a field that the user has set
    set_neutrals(constants.NEUTRAL_ISOLATED)
    model.apply_new_earthing_presets(t3, keep={neutral_lv})
    assert t3.fields[neutral_mv]['value'] == constants.NEUTRAL_SOLID
    assert t3.fields[neutral_lv]['value'] == constants.NEUTRAL_ISOLATED
    # Changed: only the winding with a new system
    set_neutrals(constants.NEUTRAL_SOLID)
    before = earthnetworks.earthing_systems(t3)
    t3.fields['earthing_system_lv']['value'] = 'IT'
    model.apply_new_earthing_presets(t3, before)
    assert t3.fields[neutral_mv]['value'] == constants.NEUTRAL_SOLID
    assert t3.fields[neutral_lv]['value'] == constants.NEUTRAL_ISOLATED
    # Nothing new: a choice of the user stays
    set_neutrals(constants.NEUTRAL_SOLID)
    model.apply_new_earthing_presets(t3, earthnetworks.earthing_systems(t3))
    assert t3.fields[neutral_lv]['value'] == constants.NEUTRAL_SOLID

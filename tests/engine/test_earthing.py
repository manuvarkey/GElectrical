"""Earthing systems, disconnection time limits and IT first fault (ADR 0037)"""

import math

import networkx as nx
import pytest

from gelectrical.core import constants, fields
from gelectrical.model import project  # noqa: F401  (import order: model before elementmodel)
from gelectrical.model import earthing as em
from gelectrical.model import earthingrules as er
from gelectrical.model import earthnetworks
from gelectrical.model import rulescheck
from gelectrical.model.analysiscontext import AnalysisContext
from gelectrical.model.itfaults import ItFaults
from gelectrical.model.zonesolver import ReturnPathModel
from gelectrical.model.networkmodel import NetworkModel, add_element_edge
from gelectrical.elementmodel import registry

# Version 1 earthing inputs (ADR 0043). Tests give them to ``new`` and
# ``set_v1``; they become earth networks (ADR 0047) by the mapping of the
# file migration (``earthnetworks.v1_networks``).
V1_CODES = ('neutral_body', 're_earth', 're_ohm', 'rb_earth', 'rb_ohm', 'earth_electrode', 'r_electrode')


def _is_v1(code, key, value):
    # A grid *Electrode* with RB is a version 1 input too
    if code == 'element_grid' and key == 'neutral_earthing':
        return value == constants.NEUTRAL_ELECTRODE
    return key.replace('_mv', '').replace('_lv', '') in V1_CODES


def new(code, **values):
    element = registry.ELEMENT_MODELS[code](project_settings=fields.new_project_settings())
    element.v1_inputs = {}
    for key, value in values.items():
        if _is_v1(code, key, value):
            element.v1_inputs[key] = value
        else:
            element.set_text_field_value(key, value)
    return element


def apply_v1(networks, element, default_system='TN-S'):
    """Set the network fields of ``element`` from its version 1 inputs
    (``element.v1_inputs``, defaults for the rest), adding networks to
    ``networks``"""
    values = {code: field['value'] for code, field in element.fields.items()}
    values.update(getattr(element, 'v1_inputs', {}))
    ref = element.fields['ref']['value']
    new_fields = earthnetworks.v1_networks(element.code, values, ref, default_system,
                                           lambda name, r: earthnetworks.add_network(networks, name, r))
    for code in earthnetworks.network_field_codes(element):
        element.fields[code]['value'] = new_fields.get(code, constants.EARTH_NETWORK_NONE)
    if 'neutral_earthing' in new_fields:   # a grid Electrode becomes Solid
        element.set_text_field_value('neutral_earthing', new_fields['neutral_earthing'])
    earthnetworks.refresh_network_fields([element], networks)


def set_v1(net, element, **values):
    """Change version 1 earthing inputs of an element already in ``net``.
    The networks made from its earlier inputs are replaced, as loading a
    version 1 file makes them once (new network names would otherwise get
    a number: ``add_network`` keeps names unique)"""
    element.v1_inputs = {**getattr(element, 'v1_inputs', {}), **values}
    own = {element.fields[code]['value'] for code in earthnetworks.network_field_codes(element)}
    others = {e.fields[code]['value'] for e in net.model.base_elements.values() if e is not element
              for code in earthnetworks.network_field_codes(e)}
    for uid in own - others:
        net.networks.pop(uid, None)
    apply_v1(net.networks, element)


def project_settings(**values):
    """Default project settings with ``values`` set on the page that holds each code"""
    settings = fields.new_project_settings()
    for key, value in values.items():
        page = next(page for page, page_fields in settings.items() if key in page_fields)
        settings[page][key]['value'] = value
    return settings


class Net:
    """Builds a NetworkModel graph by hand: ``node`` elements (busbars) sit on
    one gnode, ``edge`` elements join two gnodes, sources and loads get their
    own terminal node as in ``NetworkModel.build_graph_model``"""

    def __init__(self):
        self.model = NetworkModel(type('Project', (), {'drawing_models': []})())
        self.networks = self.model.project.earth_networks = {}
        self.model.graph = nx.MultiGraph()
        self.model.gnode_element_mapping_inverted = {}
        self.model.base_elements = {}
        self.next_term = 1000
        self.count = 0

    def add(self, element, *gnodes):
        ekey = (0, self.count)
        self.count += 1
        m = self.model
        m.base_elements[ekey] = element
        m.gnode_element_mapping_inverted[ekey] = list(gnodes)
        if element.code != 'element_busbar' or getattr(element, 'v1_inputs', None):
            apply_v1(self.networks, element)
        m.global_nodes |= set(gnodes)
        ref = element.fields['ref']['value']
        if element.code == 'element_busbar':
            m.graph.add_node(gnodes[0])
        elif len(gnodes) == 1 and element.code in constants.SUPPLY_ELEMENT_CODES:
            add_element_edge(m.graph, self.next_term, gnodes[0], ekey, element.code, ref)
            m.graph_source_nodes.add(self.next_term)
            self.next_term += 1
        elif len(gnodes) == 1:
            add_element_edge(m.graph, gnodes[0], self.next_term, ekey, element.code, ref)
            m.graph_sink_nodes.add(self.next_term)
            self.next_term += 1
        elif len(gnodes) == 2:
            add_element_edge(m.graph, gnodes[0], gnodes[1], ekey, element.code, ref)
        else:
            add_element_edge(m.graph, gnodes[0], gnodes[1], ekey, element.code, ref)
            add_element_edge(m.graph, gnodes[0], gnodes[2], ekey, element.code, ref)
        return ekey

    def build(self, r_grid=None, **settings):
        m = self.model
        m.graph_with_status = m.graph.copy()
        m.graph_source_nodes_with_status = set(m.graph_source_nodes)
        # Earth electrodes: local electrodes of the busbars at the given gnodes
        for ekey, element in m.base_elements.items():
            if element.code == 'element_busbar':
                value = (r_grid or {}).get(m.gnode_element_mapping_inverted[ekey][0], 0)
                set_v1(self, element, earth_electrode=constants.ELECTRODE_LOCAL if value else constants.ELECTRODE_NONE,
                       r_electrode=value or 10)
        fields = project_settings(**settings)
        return em.EarthingModel(m, fields, ReturnPathModel.of_project(m, fields))


def radial(trafo_system='Default', load_code='element_load', device=None, **load_values):
    """Grid (11 kV) - T1 - B1 (gnode 2) - Q1 - W1 - X1"""
    net = Net()
    keys = {}
    keys['G1'] = net.add(new('element_grid', ref='G1'), 1)
    keys['T1'] = net.add(new('element_transformer', ref='T1', earthing_system=trafo_system), 1, 2)
    keys['B1'] = net.add(new('element_busbar', ref='B1'), 2)
    keys['Q1'] = net.add(device or new('element_circuitbreaker', ref='Q1'), 2, 3)
    keys['W1'] = net.add(new('element_line_cable', ref='W1'), 3, 4)
    keys['X1'] = net.add(new(load_code, ref='X1', **load_values), 4)
    return net, keys


def mcb(ref, i_n, **values):
    cb = new('element_circuitbreaker', ref=ref, type='LV breakers', subtype='MCB')
    cb.set_text_field_value('In', i_n)
    for key, value in values.items():
        cb.set_text_field_value(key, value)
    return cb


def rccb(ref, i0=0.03):
    cb = new('element_circuitbreaker', ref=ref, type='LV breakers', subtype='RCCB')
    cb.set_text_field_value('I0', i0)
    return cb


# Resolution (ADR 0037 section 2)

def test_sources_set_their_zone_and_default_comes_from_settings():
    net, k = radial(trafo_system='TT')
    earthing = net.build(default_earthing_system='TN-C')
    assert earthing.element_system(k['G1']) == 'TN-C'  # grid on Default
    assert earthing.element_system(k['T1']) == 'TT'  # LV winding
    assert earthing.element_system(k['X1']) == 'TT'
    assert earthing.element_origin(k['W1']) == k['T1']
    assert earthing.system_label(k['X1']) == 'TT (from T1)'


def test_busbar_override_applies_downstream_only():
    net = Net()
    t1 = net.add(new('element_transformer', ref='T1', earthing_system='TN-C'), 1, 2)
    net.add(new('element_grid', ref='G1'), 1)
    q1 = net.add(new('element_circuitbreaker', ref='Q1'), 2, 3)
    b2 = net.add(new('element_busbar', ref='B2', earthing_system='TN-C-S'), 3)
    w2 = net.add(new('element_line_cable', ref='W2'), 3, 4)
    q3 = net.add(new('element_circuitbreaker', ref='Q3'), 2, 5)
    earthing = net.build()
    assert earthing.element_system(q1) == 'TN-C'  # first node is upstream of B2
    assert earthing.element_system(w2) == 'TN-C-S'
    assert earthing.element_origin(w2) == b2
    assert earthing.element_system(q3) == 'TN-C'
    assert earthing.overrides[b2]['parent'] == 'TN-C'
    assert earthing.element_system(t1) == 'TN-C'


def test_nested_overrides_take_the_nearest():
    net = Net()
    net.add(new('element_transformer', ref='T1', earthing_system='TN-C'), 1, 2)
    net.add(new('element_grid', ref='G1'), 1)
    net.add(new('element_circuitbreaker', ref='Q1'), 2, 3)
    b2 = net.add(new('element_busbar', ref='B2', earthing_system='TN-C-S'), 3)
    net.add(new('element_line_cable', ref='W2'), 3, 4)
    b3 = net.add(new('element_busbar', ref='B3', earthing_system='TT'), 4)
    w3 = net.add(new('element_line_cable', ref='W3'), 4, 5)
    earthing = net.build()
    assert earthing.element_system(w3) == 'TT'
    assert earthing.element_origin(w3) == b3
    assert earthing.overrides[b3]['parent'] == 'TN-C-S'
    assert earthing.overrides[b2]['parent'] == 'TN-C'


def test_override_on_the_source_busbar_covers_the_zone():
    net, k = radial(trafo_system='TN-S')
    net.model.base_elements[k['B1']].set_text_field_value('earthing_system', 'TT')
    earthing = net.build()
    assert earthing.element_system(k['X1']) == 'TT'
    assert earthing.overrides[k['B1']]['parent'] == 'TN-S'


def test_three_winding_transformer_sets_both_secondaries():
    net = Net()
    net.add(new('element_grid', ref='G1'), 1)
    t = net.add(new('element_transformer3w', ref='T1', earthing_system_mv='IT', earthing_system_lv='TT'), 1, 2, 3)
    earthing = net.build()
    assert earthing.node_system[2] == 'IT'
    assert earthing.node_system[3] == 'TT'
    assert earthing.element_system(t) == 'TT'


# Rules E-01, E-02, E-03, E-12

def rules(net, earthing):
    return rulescheck.earthing_rules_check(AnalysisContext(net.model, earthing))


@pytest.mark.parametrize('source, override, ok', [('TN-C', 'TN-C-S', True), ('TN-S', 'TN-C-S', False),
                                                  ('TT', 'TN-C-S', False), ('TN-S', 'TT', True),
                                                  ('IT', 'TT', False)])
def test_e01_override_transitions(source, override, ok):
    net, k = radial(trafo_system=source)
    net.model.base_elements[k['B1']].set_text_field_value('earthing_system', override)
    result = rules(net, net.build())[er.E01]
    assert (k['B1'] in result['pass']) == ok
    assert (k['B1'] in result['fail']) == (not ok)


def test_e02_conflicting_sources_and_e03_parallel_sources():
    net, k = radial(trafo_system='TN-S')
    g2 = net.add(new('element_generator', ref='G2', earthing_system='TN-C'), 2)
    result = rules(net, net.build())
    assert result[er.E02]['fail'] == {k['T1'], g2}
    net.model.base_elements[g2].set_text_field_value('earthing_system', 'TN-S')
    result = rules(net, net.build())
    assert k['T1'] in result[er.E02]['pass']
    assert result[er.E03]['fail'] == {k['T1'], g2}
    assert result[er.E03]['level'] == er.WARNING


def test_e03_change_over_switch_separates_sources():
    net = Net()
    net.add(new('element_grid', ref='G1'), 1)
    t1 = net.add(new('element_transformer', ref='T1'), 1, 2)
    g2 = net.add(new('element_generator', ref='G2'), 3)
    net.add(new('element_co_switch', ref='S1'), 4, 2, 3)
    result = rules(net, net.build())
    assert {t1, g2} <= result[er.E03]['pass']


def _changeover(poles=None, generator_system='TN-S', coupler=False, neutral='Solid'):
    """T1 (gnode 2) and generator G2 (gnode 3) feed B1 (gnode 4) through a
    changeover switch K1, or through two breakers with a coupler Q3 left
    open between gnodes 2 and 3 when ``coupler`` is set"""
    net = Net()
    keys = {}
    net.add(new('element_grid', ref='G1'), 1)
    keys['T1'] = net.add(new('element_transformer', ref='T1', earthing_system='TN-S'), 1, 2)
    keys['G2'] = net.add(new('element_generator', ref='G2', earthing_system=generator_system,
                             neutral_earthing=neutral), 3)
    if coupler:
        keys['Q3'] = net.add(mcb('Q3', 63, closed=False, **({'poles': poles} if poles else {})), 2, 3)
    else:
        co = new('element_co_switch', ref='K1')
        if poles:
            co.set_text_field_value('poles', poles)
        keys['K1'] = net.add(co, 4, 2, 3)
    return net, keys


def test_changeover_is_four_pole_by_default():
    assert new('element_co_switch').fields['poles']['value'] == 'TPN'


@pytest.mark.parametrize('poles, ok', [(None, True), ('TPN', True), ('FP', True), ('TP', False)])
def test_e27_changeover_between_bonded_sources(poles, ok):
    net, k = _changeover(poles)
    result = rules(net, net.build())[er.E27]
    assert result['level'] == er.WARNING
    assert (k['K1'] in result['pass']) == ok
    assert (k['K1'] in result['fail']) == (not ok)


@pytest.mark.parametrize('poles, ok', [('TPN', True), ('TP', False)])
def test_e27_open_bus_coupler_between_bonded_sources(poles, ok):
    net, k = _changeover(poles, coupler=True)
    result = rules(net, net.build())[er.E27]
    assert (k['Q3'] in result['pass']) == ok
    assert (k['Q3'] in result['fail']) == (not ok)


@pytest.mark.parametrize('system, neutral', [('TT', 'Solid'), ('TN-C', 'Solid'), ('TN-S', 'Isolated')])
def test_e27_not_applied_without_two_separate_bonds(system, neutral):
    # A TT or isolated generator has no N-PE bond of its own; in TN-C the
    # neutral is the PEN, which E-05 keeps unswitched
    net, k = _changeover('TP', generator_system=system, neutral=neutral)
    if system == 'TN-C':
        net.model.base_elements[k['T1']].set_text_field_value('earthing_system', 'TN-C')
    result = rules(net, net.build()).get(er.E27, {'pass': set(), 'fail': set()})
    assert k['K1'] not in result['pass'] | result['fail']


def test_e12_imd():
    net, k = radial(trafo_system='IT')
    result = rules(net, net.build())
    assert k['T1'] in result[er.E12]['fail']
    net.model.base_elements[k['T1']].set_text_field_value('imd_provided', True)
    assert k['T1'] in rules(net, net.build())[er.E12]['pass']


# TN-C rules E-04, E-05, E-06

def test_e04_pen_size():
    net, k = radial(trafo_system='TN-C')
    cable = net.model.base_elements[k['W1']]
    cable.set_text_field_value('conductor_material', 'Copper')
    cable.set_text_field_value('conductor_cross_section', 6)
    cable.set_text_field_value('cpe', 'Neutral')
    assert k['W1'] in rules(net, net.build())[er.E04]['fail']
    cable.set_text_field_value('conductor_cross_section', 10)
    assert k['W1'] in rules(net, net.build())[er.E04]['pass']


def test_e05_pen_switching_and_e06_rcd():
    net, k = radial(trafo_system='TN-C', device=mcb('Q1', 32, poles='TPN'))
    result = rules(net, net.build())
    assert k['Q1'] in result[er.E05]['fail']
    net, k = radial(trafo_system='TN-C', device=rccb('Q1'))
    result = rules(net, net.build())
    assert k['Q1'] in result[er.E06]['fail']
    net, k = radial(trafo_system='TN-S', device=rccb('Q1'))
    assert er.E06 not in rules(net, net.build())


# TT rules E-08, E-10

def tt_net(device):
    """TT grid G1 - W0 (no PE) - B1 (gnode 2) - Q1 - W1 (no PE) - X1. RA at
    Q1 comes from B1 only.

    The TT installation is behind a supply cable without a protective
    conductor: at the grid bus itself the exposed parts are on the grid's
    neutral earth whatever system the grid declares (ADR 0066)."""
    net = Net()
    keys = {}
    keys['G1'] = net.add(new('element_grid', ref='G1', earthing_system='TT'), 1)
    keys['W0'] = net.add(new('element_line_cable', ref='W0', cpe='None'), 1, 2)
    keys['B1'] = net.add(new('element_busbar', ref='B1'), 2)
    keys['Q1'] = net.add(device, 2, 3)
    keys['W1'] = net.add(new('element_line_cable', ref='W1', cpe='None'), 3, 4)
    keys['X1'] = net.add(new('element_load', ref='X1'), 4)
    return net, keys


def test_e08_touch_voltage_and_e10_rcd():
    net, k = tt_net(rccb('Q1', 0.3))
    earthing = net.build(r_grid={2: 100})
    result = rules(net, earthing)
    assert k['Q1'] in result[er.E08]['pass']  # 100 x 0.3 = 30 V
    assert k['X1'] in result[er.E10]['pass']
    earthing = net.build(r_grid={2: 200})
    assert k['Q1'] in rules(net, earthing)[er.E08]['fail']  # 60 V
    earthing = net.build(r_grid={2: 200}, touch_voltage_limit=25)
    assert k['Q1'] in rules(net, earthing)[er.E08]['fail']
    assert k['Q1'] in rules(net, net.build())[er.E08_NV]['fail']  # exposed parts reach no earth


def test_tt_substation_board_is_on_the_substation_earth():
    # TT-a (Linked): a board at the transformer LV node has its exposed
    # parts on RE together with the neutral, so RA there includes RE
    net, k = radial(trafo_system='TT', device=rccb('Q1', 0.3))
    t1 = net.model.base_elements[k['T1']]
    set_v1(net, t1, re_earth=constants.EARTH_ELECTRODE, re_ohm=4)
    earthing = net.build(r_grid={2: 200})
    assert earthing.node_ra[2] == pytest.approx(1/(1/4 + 1/200))


def test_e10_tt_load_without_rcd():
    net, k = radial(trafo_system='TT', device=mcb('Q1', 16))
    result = rules(net, net.build())
    assert k['X1'] in result[er.E10]['fail']
    assert result[er.E10]['level'] == er.WARNING


# E-13

def test_e13_socket_circuit_needs_30ma_rcd():
    net, k = radial(trafo_system='TN-S', device=mcb('Q1', 16))
    assert k['X1'] in rules(net, net.build())[er.E13]['fail']
    # 30 mA RCCB upstream of the MCB
    net = Net()
    net.add(new('element_grid', ref='G1'), 1)
    net.add(new('element_transformer', ref='T1'), 1, 2)
    net.add(rccb('F1', 0.03), 2, 3)
    net.add(mcb('Q1', 16), 3, 4)
    net.add(new('element_line_cable', ref='W1'), 4, 5)
    x1 = net.add(new('element_load', ref='X1'), 5)
    assert x1 in rules(net, net.build())[er.E13]['pass']


def test_e13_not_for_fixed_equipment_or_above_32a():
    net, k = radial(device=mcb('Q1', 16), supply_type=constants.SUPPLY_TYPE_FIXED)
    assert er.E13 not in rules(net, net.build())
    net, k = radial(device=mcb('Q1', 40))
    assert er.E13 not in rules(net, net.build())


# E-23: declared system against the earth connections (ADR 0047 phase 3)

def sub_board(system, cpe, vn_kv=0.415):
    """TN-S transformer T1 - B1 (gnode 2) - W1 (PE as given) - B2 (gnode 3,
    declared ``system``, own electrode RA 10 ohm)"""
    net = Net()
    net.add(new('element_grid', ref='G1'), 1)
    net.add(new('element_transformer', ref='T1', earthing_system='TN-S'), 1, 2)
    b1 = net.add(new('element_busbar', ref='B1'), 2)
    net.add(new('element_line_cable', ref='W1', cpe=cpe), 2, 3)
    b2 = net.add(new('element_busbar', ref='B2', earthing_system=system), 3)
    earthing = net.build(r_grid={3: 10})
    earthing.node_voltage = lambda gnode: 11 if gnode == 1 else vn_kv
    return rules(net, earthing), b1, b2


PE_CORE = 'As an additional core\nin cable/ conduit'


@pytest.mark.parametrize('system, cpe, rule', [
    ('TT', PE_CORE, er.E23_TN),       # declared TT, PE joins B2 to the neutral
    ('Default', 'None', er.E23_TT),   # declared TN, B2 reaches the neutral only through the ground
])
def test_e23_declared_system_differs_from_the_earth_connections(system, cpe, rule):
    result, b1, b2 = sub_board(system, cpe)
    assert result[rule]['fail'] == {b2}
    assert result[rule]['level'] == er.WARNING
    other = er.E23_TT if rule == er.E23_TN else er.E23_TN
    assert other not in result


@pytest.mark.parametrize('system, cpe', [('Default', PE_CORE), ('TT', 'None')])
def test_e23_silent_when_the_declared_system_matches(system, cpe):
    result, _b1, _b2 = sub_board(system, cpe)
    assert er.E23_TN not in result and er.E23_TT not in result


@pytest.mark.parametrize('r_b', [0.0, 100.0])
def test_e23_does_not_depend_on_the_source_earth_resistance(r_b):
    # TN or TT is a matter of which conductors join the exposed parts to
    # the neutral, not of how well the neutral is earthed
    net = Net()
    net.add(new('element_grid', ref='G1', earthing_system='TN-S',
                neutral_earthing=constants.NEUTRAL_ELECTRODE, rb_ohm=r_b), 1)
    net.add(new('element_busbar', ref='B1'), 1)
    net.add(new('element_line_cable', ref='W1', cpe='None'), 1, 2)
    b2 = net.add(new('element_busbar', ref='B2'), 2)
    earthing = net.build(r_grid={2: 10})
    earthing.node_voltage = lambda gnode: 0.415
    assert rules(net, earthing)[er.E23_TT]['fail'] == {b2}


def test_e23_not_for_mv_nodes():
    result, _b1, _b2 = sub_board('TT', PE_CORE, vn_kv=11)
    assert er.E23_TN not in result


# E-24: supply grid drawn inside the substation (C20)

OH_EARTH_RETURN = 'OH Line - \n3 phase with earth return\nTriangular arrangement'


def grid_supply(line=None, neutral_earthing=None, vn_kv=11):
    """G1 (gnode 1) - [line] - T1 HV - T1 - B1 (0.415 kV)"""
    net = Net()
    grid = {} if neutral_earthing is None else {'neutral_earthing': neutral_earthing}
    net.add(new('element_grid', ref='G1', **grid), 1)
    hv = 1
    if line is not None:
        net.add(line, 1, 5)
        hv = 5
    t1 = net.add(new('element_transformer', ref='T1'), hv, 2)
    net.add(new('element_busbar', ref='B1'), 2)
    earthing = net.build()
    earthing.node_voltage = lambda gnode: 0.415 if gnode == 2 else vn_kv
    return rules(net, earthing), t1


def test_e24_grid_at_the_transformer_hv_terminal():
    result, t1 = grid_supply()
    assert result[er.E24]['fail'] == {t1}
    assert result[er.E24]['level'] == er.WARNING


def test_e24_line_without_earth_return_data_counts_as_drawn_at_the_terminal():
    result, t1 = grid_supply(new('element_line', ref='WH', length_km=2, return_distance_mm=0))
    assert result[er.E24]['fail'] == {t1}


def test_e24_silent_with_a_generic_line_with_return_conductor_data():
    # The return conductor distance gives the line its earth coupling (C28)
    line = new('element_line', ref='WH', length_km=2, r_ohm_per_km=0.16, r0g_ohm_per_km=1.0,
               return_distance_mm=30)
    result, _t1 = grid_supply(line)
    assert er.E24 not in result
    line.set_text_field_value('return_conductor', constants.RETURN_NOT_CONNECTED)
    result, _t1 = grid_supply(line)
    assert er.E24 not in result


def test_e24_silent_with_a_supply_line_or_an_isolated_grid_neutral():
    result, _t1 = grid_supply(new('element_line_custom', ref='WH', laying_type=OH_EARTH_RETURN, length_km=2))
    assert er.E24 not in result
    result, _t1 = grid_supply(neutral_earthing=constants.NEUTRAL_ISOLATED)
    assert er.E24 not in result
    result, _t1 = grid_supply(vn_kv=0.415)   # an LV/LV transformer
    assert er.E24 not in result


def test_e25_parallel_circuits_without_spacing():
    # Two circuits with an earth path and no spacing between them (C30)
    line = new('element_line_custom', ref='WH', laying_type=OH_EARTH_RETURN, length_km=2, parallel=2)
    result, _t1 = grid_supply(line)
    assert result[er.E25]['fail'] == {line_key(result, er.E25)}
    assert result[er.E25]['level'] == er.WARNING
    line.set_text_field_value('circuit_spacing_m', 3)
    result, _t1 = grid_supply(line)
    assert er.E25 not in result


def test_e25_silent_for_one_circuit_or_no_earth_path():
    result, _t1 = grid_supply(new('element_line_custom', ref='WH', laying_type=OH_EARTH_RETURN, length_km=2))
    assert er.E25 not in result
    # A generic line without return conductor data has no earth path
    result, _t1 = grid_supply(new('element_line', ref='WH', length_km=2, parallel=2, return_distance_mm=0))
    assert er.E25 not in result


def line_key(result, caption):
    """The one element listed by a rule"""
    (key,) = result[caption]['fail']
    return key


# Disconnection time limits (ADR 0037 section 3)

@pytest.mark.parametrize('system, vn_kv, i_n, supply, limit', [
    ('TN-S', 0.4, 32, constants.SUPPLY_TYPE_SOCKETS, 0.4),
    ('TN-S', 0.4, 63, constants.SUPPLY_TYPE_SOCKETS, 0.4),
    ('TN-S', 0.4, 80, constants.SUPPLY_TYPE_SOCKETS, 5),
    ('TN-S', 0.4, 32, constants.SUPPLY_TYPE_FIXED, 0.4),
    ('TN-S', 0.4, 40, constants.SUPPLY_TYPE_FIXED, 5),
    ('TN-S', 0.415, 32, constants.SUPPLY_TYPE_SOCKETS, 0.4),  # U0 240 V: 230 V row (up to 253 V)
    ('TT', 0.415, 32, constants.SUPPLY_TYPE_SOCKETS, 0.2),
    ('TN-S', 0.438, 32, constants.SUPPLY_TYPE_SOCKETS, 0.4),  # U0 252.9 V
    ('TN-S', 0.48, 32, constants.SUPPLY_TYPE_SOCKETS, 0.2),  # U0 277 V
    ('TN-S', 0.208, 32, constants.SUPPLY_TYPE_SOCKETS, 0.8),  # U0 120 V
    ('TN-S', 0.69, 32, constants.SUPPLY_TYPE_SOCKETS, 0.2),  # U0 398 V
    ('TN-S', 1.0, 32, constants.SUPPLY_TYPE_SOCKETS, 0.1),  # U0 577 V
    ('TT', 0.4, 32, constants.SUPPLY_TYPE_SOCKETS, 0.2),
    ('TT', 0.4, 80, constants.SUPPLY_TYPE_SOCKETS, 1),
    ('IT', 0.4, 32, constants.SUPPLY_TYPE_SOCKETS, 0.4),
    ('TN-S', 11, 32, constants.SUPPLY_TYPE_SOCKETS, 5),  # above 1 kV
])
def test_disconnection_limit(system, vn_kv, i_n, supply, limit):
    net, k = radial(trafo_system=system, device=mcb('Q1', i_n), supply_type=supply)
    earthing = net.build(max_disc_time=5)
    assert earthing.disconnection_limit(k['W1'], vn_kv)[0] == pytest.approx(limit)
    assert earthing.disconnection_limit(k['X1'], vn_kv)[0] == pytest.approx(limit)


def test_disconnection_limit_basis_and_settings():
    net, k = radial(trafo_system='TT', device=mcb('Q1', 32))
    earthing = net.build(tt_use_tn_times=True, disc_time_tn_230=0.35)
    limit, basis = earthing.disconnection_limit(k['W1'], 0.4)
    assert limit == 0.35
    assert basis == 'Table 41.1, TT with TN times, U0 231 V, final circuit, socket outlets, In 32 A'
    assert earthing.disconnection_limit(k['W1'], None)[0] == 5


def test_distribution_circuit_and_manual_circuit_type():
    net = Net()
    net.add(new('element_grid', ref='G1'), 1)
    net.add(new('element_transformer', ref='T1'), 1, 2)
    q1 = net.add(mcb('Q1', 32), 2, 3)
    w1 = net.add(new('element_line_cable', ref='W1'), 3, 4)
    w2 = net.add(new('element_line_cable', ref='W2'), 4, 5)
    net.add(mcb('Q2', 16), 5, 6)
    x1 = net.add(new('element_load', ref='X1'), 6)
    earthing = net.build()
    assert earthing.circuit_class(w1)[0] == constants.CIRCUIT_TYPE_DISTRIBUTION
    assert earthing.disconnection_limit(w1, 0.4)[0] == 5
    assert earthing.circuit_class(x1)[1] == 16  # nearest protective device
    # The override on the protective device covers every line in series under it
    assert 'circuit_type' not in net.model.base_elements[w1].fields
    net.model.base_elements[q1].set_text_field_value('circuit_type', constants.CIRCUIT_TYPE_FINAL_FIXED)
    for line in (w1, w2):
        assert earthing.circuit_class(line)[:2] == (constants.CIRCUIT_TYPE_FINAL_FIXED, 32)
        assert earthing.disconnection_limit(line, 0.4)[0] == 0.4
    assert earthing.circuit_class(x1)[0] == constants.CIRCUIT_TYPE_FINAL_SOCKETS  # below Q2, not Q1


# IT first fault (ADR 0037 section 4)

def it_net(c_nf_per_km=300.0, leak_uf=1.0, z_imd=0.0, xn=0.0, r_e=10):
    """Grid - T1 (IT, substation earth RE = ``r_e``) - B1 (gnode 2) - Q1 -
    W1. The exposed parts at B1 are on RE, so RA at B1 is RE (in parallel
    with any busbar electrode given to ``build``)."""
    net = Net()
    net.add(new('element_grid', ref='G1'), 1)
    t1 = net.add(new('element_transformer', ref='T1', earthing_system='IT', it_c_leak_uf=leak_uf,
                     z_imd_ohm=z_imd, neutral_earthing='Impedance' if xn else 'Isolated', xn_ohm=xn,
                     re_earth=constants.EARTH_ELECTRODE, re_ohm=r_e), 1, 2)
    b1 = net.add(new('element_busbar', ref='B1'), 2)
    net.add(mcb('Q1', 32), 2, 3)
    cable = new('element_line_custom', ref='W1')
    cable.fields['c_nf_per_km']['value'] = c_nf_per_km
    cable.fields['c0g_nf_per_km']['value'] = 0
    cable.fields['length_km']['value'] = 0.5
    cable.fields['parallel']['value'] = 2
    net.add(cable, 3, 4)
    return net, t1, b1


def test_it_first_fault_capacitance_only():
    net, t1, b1 = it_net()
    earthing = net.build()
    earthing.node_voltage = lambda node: 0.4
    result = ItFaults(earthing).first[b1]
    c_uf = 300*0.5*2*1e-3 + 1.0
    assert result['c_total_uf'] == pytest.approx(c_uf)
    y = 3*2*math.pi*50*c_uf*1e-6
    i_d = (400/math.sqrt(3))/abs(1/(1j*y) + 10)
    assert result['id_a'] == pytest.approx(i_d)
    assert result['u_touch_v'] == pytest.approx(10*i_d)


def test_it_first_fault_with_imd_and_neutral_impedance():
    net, t1, b1 = it_net(c_nf_per_km=0, leak_uf=0, z_imd=1000, xn=2000, r_e=5)
    earthing = net.build()
    earthing.node_voltage = lambda node: 0.4
    result = ItFaults(earthing).first[b1]
    y = 1/1000 + 1/(2000j)
    assert result['id_a'] == pytest.approx((400/math.sqrt(3))/abs(1/y + 5))


def test_it_first_fault_c0_preferred_and_not_verifiable():
    net, t1, b1 = it_net(leak_uf=0)
    cable = [e for e in net.model.base_elements.values() if e.code == 'element_line_custom'][0]
    cable.fields['c0g_nf_per_km']['value'] = 100
    earthing = net.build()
    earthing.node_voltage = lambda node: 0.4
    assert ItFaults(earthing).first[b1]['c_total_uf'] == pytest.approx(0.1)
    net, t1, b1 = it_net(c_nf_per_km=0, leak_uf=0)
    earthing = net.build()
    earthing.node_voltage = lambda node: 0.4
    assert ItFaults(earthing).first[b1]['id_a'] is None
    assert b1 in rules(net, earthing)[er.E11_NV]['fail']
    # A board whose exposed parts reach no earth (behind W1 without a
    # return conductor, no electrode): not verifiable either
    net, t1, b1 = it_net()
    b2 = net.add(new('element_busbar', ref='B2'), 4)
    earthing = net.build()
    assert earthing.node_ra[4] is None
    earthing.node_voltage = lambda node: 0.4
    assert ItFaults(earthing).first[b2]['id_a'] is None


def test_e11_touch_voltage():
    net, t1, b1 = it_net()
    earthing = net.build()
    earthing.node_voltage = lambda node: 0.4
    assert b1 in rules(net, earthing)[er.E11]['pass']  # about 0.28 A x 10 ohm
    net, t1, b1 = it_net(r_e=300)
    earthing = net.build()  # about 0.27 A x 300 ohm
    earthing.node_voltage = lambda node: 0.4
    assert b1 in rules(net, earthing)[er.E11]['fail']


def test_old_files_load_with_defaults():
    busbar = new('element_busbar')
    busbar.set_model({'code': 'element_busbar', 'x': 0, 'y': 0, 'orientation': 'vertical', 'ports': [],
                      'fields': {'ref': {'value': 'B1'}, 'r_grid': {'value': 4}}})
    assert busbar.fields['earthing_system']['value'] == constants.EARTHING_INHERIT
    settings = fields.update_fields_dict(fields.new_project_settings(),
                                         {'Rules Check': {'max_disc_time': {'value': 3, 'type': 'float'},
                                                          # Earthing settings stored on Rules Check before the
                                                          # Earthing page are dropped: the new defaults apply
                                                          'default_earthing_system': {'value': 'TT', 'type': 'str'}}})
    assert settings['Rules Check']['max_disc_time']['value'] == 3
    assert 'default_earthing_system' not in settings['Rules Check']
    assert settings['Earthing']['default_earthing_system']['value'] == 'TN-S'


# Elements in parallel between the same two nodes (backlog C23): the network
# graph keeps an edge for each, as the pandapower model keeps each element

def _parallel_feeders(w1=None, bypass=None):
    """G1 (1) - CB (1-2) - W1 and W2 in parallel (2-3) - X1 load (3); an
    optional switch SW across CB. ``w1``, ``bypass``: extra field values.
    The graph is built by ``NetworkModel.build_graph_model``."""
    net = Net()
    k = {'G1': net.add(new('element_grid', ref='G1'), 1),
         'CB': net.add(new('element_circuitbreaker', ref='CB'), 1, 2)}
    if bypass is not None:
        k['SW'] = net.add(new('element_switch', ref='SW', **bypass), 1, 2)
    k['W1'] = net.add(new('element_line_cable', ref='W1', **(w1 or {})), 2, 3)
    k['W2'] = net.add(new('element_line_cable', ref='W2'), 2, 3)
    k['X1'] = net.add(new('element_load', ref='X1'), 3)
    net.model.build_graph_model()
    return net.model, k


def test_parallel_lines_are_both_found():
    model, k = _parallel_feeders()
    assert set(model.topology.nearest_below(k['CB'], constants.LINE_ELEMENT_CODES)) == {k['W1'], k['W2']}
    assert set(model.topology.nearest_above(k['X1'], constants.LINE_ELEMENT_CODES)) == {k['W1'], k['W2']}
    assert set(model.topology.all_above(k['X1'], constants.LINE_ELEMENT_CODES)) == {k['W1'], k['W2']}
    assert set(model.topology.nearest_above(k['W1'], constants.PROTECTION_ELEMENT_CODES)) == {k['CB']}
    assert set(model.topology.nearest_above(k['W2'], constants.PROTECTION_ELEMENT_CODES)) == {k['CB']}
    # Each line is fed at node 2 (its far end, node 3, is where it is checked)
    assert model.topology.nodes_above(k['W1']) & {2, 3} == model.topology.nodes_above(k['W2']) & {2, 3} == {2}


def test_one_of_two_parallel_lines_out_of_service():
    model, k = _parallel_feeders(w1={'in_service': False})
    # W2 still feeds the load; only W1 leaves the in-service graph
    assert set(model.topology.nearest_above(k['X1'], constants.LINE_ELEMENT_CODES)) == {k['W2']}
    assert set(model.topology.nearest_above(k['X1'], constants.PROTECTION_ELEMENT_CODES)) == {k['CB']}
    assert set(model.topology.nearest_above(k['X1'], constants.LINE_ELEMENT_CODES, in_service=False)) \
        == {k['W1'], k['W2']}


def test_open_bypass_switch_keeps_the_breaker_in_service():
    # An open switch across the breaker must not cut the path through it
    model, k = _parallel_feeders(bypass={'closed': False})
    assert set(model.topology.nearest_above(k['X1'], constants.PROTECTION_ELEMENT_CODES)) == {k['CB']}
    assert set(model.topology.nearest_below(k['CB'], constants.LOAD_ELEMENT_CODES)) == {k['X1']}
    # Closed, the bypass switch is a second way from the grid to the lines
    model, k = _parallel_feeders(bypass={'closed': True})
    assert set(model.topology.nearest_above(k['W1'], constants.SWITCH_ELEMENT_CODES)) == {k['CB'], k['SW']}


def test_zones_cut_only_the_transformer_of_a_parallel_pair():
    # A transformer and a line between the same nodes: cutting the
    # transformer leaves the line's edge, whatever the drawing order
    for order in (('T1', 'W1'), ('W1', 'T1')):
        net = Net()
        net.add(new('element_grid', ref='G1'), 1)
        for ref in order:
            code = 'element_transformer' if ref == 'T1' else 'element_line_cable'
            net.add(new(code, ref=ref), 1, 2)
        net.model.build_graph_model()
        zone = next(nodes for nodes in net.model.topology.zones() if 1 in nodes)
        assert 2 in zone


def test_parallel_pairs_in_series_do_not_multiply_the_paths():
    # 20 stages of two cables in parallel: 2**20 element combinations. The
    # searches walk node paths and look at the parallel elements together.
    import time
    net = Net()
    net.add(new('element_grid', ref='G1'), 1)
    for i in range(20):
        net.add(new('element_circuitbreaker', ref='Q%d' % i), 2*i + 1, 2*i + 2)
        net.add(new('element_line_cable', ref='Wa%d' % i), 2*i + 2, 2*i + 3)
        net.add(new('element_line_cable', ref='Wb%d' % i), 2*i + 2, 2*i + 3)
    load = net.add(new('element_load', ref='X1'), 41)
    model = net.model
    model.build_graph_model()
    start = time.perf_counter()
    lines = model.topology.all_above(load, constants.LINE_ELEMENT_CODES)
    nearest = model.topology.nearest_above(load, constants.LINE_ELEMENT_CODES)
    assert len(lines) == 40
    assert {model.base_elements[k].fields['ref']['value'] for k in nearest} == {'Wa19', 'Wb19'}
    assert time.perf_counter() - start < 2

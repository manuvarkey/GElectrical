"""Circuit phases (ADR 0086 stage 1): the phases of each circuit from the
topology, the choice of the load flow, and single phase and phase to phase
loads checked against hand calculations."""

import cmath
import math
import os
from types import SimpleNamespace

import pytest

from gelectrical.model.project import ProjectModel  # noqa: F401 (import order of the engine)
from gelectrical.core import constants
from gelectrical.core.fields import new_project_settings
from gelectrical.elementmodel import busbar, generator, grid, impedance, line, load, switch, transformer
from gelectrical.elementmodel.registry import ELEMENT_MODELS
from gelectrical.model import ruleinfo
from gelectrical.model.circuitphases import CircuitView
from gelectrical.model.networkmodel import NetworkModel
from gelectrical.model.studies import LoadFlowStudy, PowerNetworks, TimeSeriesStudy, choose_load_flow
from gelectrical.model.studyresults import StudyResults, SymmetricalFault, SymmetricalFaultResult
from gelectrical.model.zonesolver import ReturnPathModel
from gelectrical.persistence import migrations

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PROJECT = os.path.join(ROOT, 'tests', 'circuit_phases', 'circuit_phases.gepro')
PHASES = {'A': 0, 'B': -120, 'C': 120}


def make(cls, **values):
    element = cls()
    for code, value in values.items():
        element.fields[code]['value'] = value
    return element


def network(*parts):
    """A network of ``(element, node, ...)`` without a drawing"""
    net = NetworkModel(SimpleNamespace(drawing_models=[]))
    for index, (element, *nodes) in enumerate(parts):
        ekey = (0, index)
        net.base_elements[ekey] = element
        net.gnode_element_mapping_inverted[ekey] = list(nodes)
        for port, node in enumerate(nodes):
            net.node_mapping['%s:%d' % (ekey, port)] = node
            net.global_nodes.add(node)
    net.gnode_df_mapping = {node: 1 for node in net.global_nodes}
    for ekey, element in net.base_elements.items():
        if element.code == 'element_busbar':
            net.gnode_df_mapping[net.element_nodes(ekey)[0]] = element.fields['DF']['value']
    net.build_graph_model()
    return net


def key(net, ref):
    (found,) = [ekey for ekey, element in net.base_elements.items() if element.fields['ref']['value'] == ref]
    return found


def source(**values):
    # A stiff 415 V supply, so that the voltage at its node is 1 pu
    return make(grid.Grid, **{'ref': 'G1', 'vn_kv': 0.415, 's_sc_max_mva': 1e6, 's_sc_min_mva': 1e6, **values})


def breaker(ref, phases='Inherit', **values):
    return make(switch.CircuitBreaker, ref=ref, circuit_phases=phases, **values)


def wire(ref, phases='Inherit', r=2.0, x=0.2, rn=3.0, xn=0.3, **values):
    """A line with the conductor impedances R + jX of a phase and Rn + jXn of the
    neutral, in Ohm for its whole length: Z0 = Z1 + 3 Zn"""
    return make(line.Line, **{'ref': ref, 'circuit_phases': phases, 'length_km': 1, 'r_ohm_per_km': r, 'x_ohm_per_km': x,
                              'r0n_ohm_per_km': r + 3*rn, 'x0n_ohm_per_km': x + 3*xn, 'c_nf_per_km': 0,
                              'c0n_nf_per_km': 0, 'max_i_ka': 0.05, 'df': 0.8, **values})


def load_1ph(ref, phase='As circuit', **values):
    return make(load.SinglePhaseLoad, **{'ref': ref, 'phase': phase, 'sn_kva': 2, 'cos_phi': 0.9, **values})


# Phases from the topology

def test_a_circuit_inherits_the_phases_down_to_the_load():
    net = network((source(), 1), (breaker('Q1', 'A'), 1, 2), (wire('W1'), 2, 3), (load_1ph('X1'), 3),
                  (breaker('Q2'), 1, 4), (make(load.Load, ref='X2'), 4))
    circuits = net.circuit_phases
    assert [circuits.of_node(node) for node in (1, 2, 3, 4)] == ['ABC', 'A', 'A', 'ABC']
    assert circuits.of_element(key(net, 'X1')) == 'A' and circuits.of_element(key(net, 'W1')) == 'A'
    assert circuits.reduced_starts() == {key(net, 'Q1')}
    assert not (circuits.misfits | circuits.joined | circuits.open_loads | circuits.load_misfits)


@pytest.mark.parametrize('above, below, fits', [
    ('ABC', 'A', True), ('ABC', 'C-A', True), ('A', 'A', True), ('A', 'B', False), ('A', 'ABC', False),
    ('A-B', 'A', False), ('A-B', 'A-B', True), ('A-B', 'B-C', False)])
def test_a_circuit_can_only_lose_phases(above, below, fits):
    net = network((source(), 1), (breaker('Q1', above), 1, 2), (wire('W1', below), 2, 3))
    assert (net.circuit_phases.misfits == set()) is fits
    assert (key(net, 'W1') in net.circuit_phases.misfits) is not fits


@pytest.mark.parametrize('phase, circuit, fits', [
    ('As circuit', 'A', True), ('A', 'A', True), ('B', 'A', False), ('A-B', 'A', False), ('A', 'A-B', False),
    ('B-C', 'B-C', True), ('B-C', 'ABC', True), ('C', 'ABC', True)])
def test_the_phase_of_a_load_has_to_be_part_of_its_circuit(phase, circuit, fits):
    net = network((source(), 1), (breaker('Q1', circuit), 1, 2), (load_1ph('X1', phase), 2))
    assert (net.circuit_phases.load_misfits == set()) is fits


def test_as_circuit_on_a_three_phase_circuit_is_an_open_phase():
    net = network((source(), 1), (load_1ph('X1'), 1))
    assert net.circuit_phases.open_loads == {key(net, 'X1')}
    assert net.circuit_phases.of_element(key(net, 'X1')) is None    # no phase is assumed


def test_three_phase_equipment_does_not_fit_a_single_phase_circuit():
    net = network((source(), 1), (breaker('Q1', 'A'), 1, 2), (make(load.Load, ref='X1'), 2),
                  (make(transformer.Transformer, ref='T1'), 2, 3))
    assert net.circuit_phases.load_misfits == {key(net, 'X1')}
    assert net.circuit_phases.misfits == {key(net, 'T1')}


def test_the_output_of_a_transformer_is_three_phase_again():
    net = network((source(vn_kv=11), 1), (breaker('Q1', 'ABC'), 1, 2), (make(transformer.Transformer, ref='T1'), 2, 3),
                  (breaker('Q2', 'B'), 3, 4))
    assert [net.circuit_phases.of_node(node) for node in (2, 3, 4)] == ['ABC', 'ABC', 'B']


@pytest.mark.parametrize('position, phase', [(1, 'A'), (2, 'C')])
def test_behind_a_changeover_the_circuit_follows_the_selected_way(position, phase):
    net = network((source(), 1), (breaker('Q1', 'A'), 1, 2), (breaker('Q2', 'C'), 1, 3),
                  (make(switch.ChangeOver, ref='K1', position=position), 4, 2, 3), (load_1ph('X1'), 4),
                  (load_1ph('X2', 'A'), 4))
    circuits = net.circuit_phases
    assert circuits.of_element(key(net, 'X1')) == phase
    assert circuits.joined == set()     # supplies on two phases are allowed
    assert circuits.load_misfits == (set() if phase == 'A' else {key(net, 'X2')})


def test_circuits_with_different_phases_connected_together():
    parts = [(source(), 1), (breaker('Q1', 'A'), 1, 2), (breaker('Q2', 'B'), 1, 3), (load_1ph('X1'), 3)]
    for tie in (breaker('Q3'), breaker('Q3', 'B')):
        net = network(*parts, (tie, 2, 3))
        assert net.circuit_phases.joined
    # Open, the tie connects nothing
    net = network(*parts, (breaker('Q3', closed=False), 2, 3))
    assert not net.circuit_phases.joined and net.circuit_phases.of_node(3) == 'B'


def test_two_supplies_on_the_same_phase_in_parallel_are_allowed():
    net = network((source(), 1), (breaker('Q1', 'A'), 1, 2), (breaker('Q2', 'A'), 1, 2), (load_1ph('X1'), 2))
    assert net.circuit_phases.of_node(2) == 'A' and not net.circuit_phases.joined


def test_a_circuit_without_supply_has_no_phases():
    net = network((source(), 1), (breaker('Q1', 'A', closed=False), 1, 2), (load_1ph('X1'), 2))
    circuits = net.circuit_phases
    assert circuits.of_node(2) is None and not circuits.has_supply(2)
    assert not circuits.open_loads and not circuits.reduced_starts()


# Choice of the load flow

def choice(net, setting=False):
    return choose_load_flow(PowerNetworks(net, 50, 'load_flow').load_flow, setting)


def test_a_single_phase_circuit_makes_the_load_flow_unbalanced_and_says_so():
    chosen = choice(network((source(), 1), (breaker('Q7', 'A'), 1, 2), (load_1ph('X1'), 2)))
    assert chosen.three_phase and chosen.solves_circuits
    (message,) = chosen.messages
    assert message.kind == 'info' and 'Q7' in message.text and message.ekeys == ((0, 1),)


def test_single_phase_loads_without_circuit_phases_keep_the_balanced_run_with_a_warning():
    net = network((source(), 1), (load_1ph('X1', 'A'), 1), (load_1ph('X2', 'B', in_service=False), 1))
    chosen = choice(net)
    assert not chosen.three_phase and chosen.solves_circuits
    (message,) = chosen.messages
    assert message.kind == 'warning' and 'X1' in message.text and 'X2' not in message.text
    assert choice(net, True) == (True, True, ())    # as set


def test_no_message_without_single_phase_elements():
    assert choice(network((source(), 1), (make(load.Load, ref='X1'), 1))) == (False, True, ())


def test_an_open_phase_stops_the_unbalanced_run():
    net = network((source(), 1), (load_1ph('X1'), 1))
    chosen = choice(net, True)
    assert not chosen.three_phase
    assert 'open' in chosen.messages[0].text and 'X1' in chosen.messages[0].text


@pytest.mark.parametrize('part', [
    (make(generator.Generator, ref='N1', vn_kv=0.415), 1), (make(impedance.Impedance, ref='N1'), 1, 5)])
def test_where_pandapower_cannot_run_it_the_balanced_run_leaves_the_circuit_out(part):
    net = network((source(), 1), (breaker('Q1', 'A'), 1, 2), (wire('W1'), 2, 3), (load_1ph('X1'), 3),
                  (wire('W2'), 1, 4), (make(load.Load, ref='X2'), 4), part)
    chosen = choice(net)
    assert not chosen.three_phase and not chosen.solves_circuits
    (message,) = chosen.messages
    assert message.kind == 'warning' and 'N1' in message.text and 'not calculated' in message.text
    results = results_of(net, chosen.three_phase)
    single, three = (results.element_results[key(net, ref)] for ref in ('W1', 'W2'))
    assert not {'loading_percent_max', 'pl_mw_max', 'pl_perc_max', 'delv_max'} & set(single)
    assert {'loading_percent_max', 'pl_mw_max', 'pl_perc_max', 'delv_max'} <= set(three)
    assert 'delv_perc_max' not in results.node_results[3] and 'delv_perc_max' in results.node_results[4]


def test_circuits_that_do_not_fit_are_not_calculated():
    net = network((source(), 1), (breaker('Q1', 'A'), 1, 2), (load_1ph('X1', 'B'), 2))
    chosen = choice(net)
    assert not chosen.three_phase and 'X1' in chosen.messages[0].text


# Load flow against hand calculations

def results_of(net, three_phase=True, diversity=False):
    power = PowerNetworks(net, 50, 'load_flow').load_flow
    results = StudyResults()
    results.add_network(power.node_voltages, power.elements, net.circuit_phases)
    results.add_load_flow(LoadFlowStudy(power, ReturnPathModel(net, 50, 100), three_phase, diversity).run())
    return results


def two_wire_circuit(e_v, z_loop, s_va, cos_phi):
    """``(U at the load, I)`` of a load of constant power at the end of a loop of
    two conductors: S = U I*, U = E - Z I"""
    s = cmath.rect(s_va, math.acos(cos_phi))
    u = complex(e_v)
    for _ in range(200):
        u = e_v - z_loop*(s/u).conjugate()
    return abs(u), s_va/abs(u)


@pytest.mark.parametrize('phase', ['A', 'B', 'C'])
def test_load_between_phase_and_neutral(phase):
    net = network((source(), 1), (breaker('Q1', phase), 1, 2), (wire('W1'), 2, 3), (load_1ph('X1'), 3))
    results = results_of(net)
    # Out on the phase conductor, back on the neutral
    e_v = 415/math.sqrt(3)
    u, i = two_wire_circuit(e_v, 2 + 0.2j + 3 + 0.3j, 2000, 0.9)
    fields = results.element_results[key(net, 'W1')]
    assert fields['loading_percent_max']['value'] == pytest.approx(i/(50*0.8)*100, abs=0.06)
    assert fields['i_ka_max']['value'] == pytest.approx(i/1000, abs=1e-4)
    assert fields['i_n_ka_max']['value'] == pytest.approx(i/1000, abs=1e-4)
    assert fields['pl_mw_max']['value'] == pytest.approx(i**2*(2 + 3)/1e6, abs=1e-5)
    node = results.node_results[3]
    assert node['delv_perc_max']['value'] == pytest.approx((1 - u/e_v)*100, abs=1e-3)
    # Only the phase that is there
    voltages = [code for code in node if code.startswith('vm_') or code.startswith('delv')]
    assert voltages == ['vm_%s_pu' % phase.lower(), 'delv_perc_max']
    assert node['circuit_phases']['value'] == phase and 'unbalance_perc' not in node


@pytest.mark.parametrize('phases', ['A-B', 'B-C', 'C-A'])
def test_load_between_two_phases(phases):
    net = network((source(), 1), (breaker('Q1', phases), 1, 2), (wire('W1'), 2, 3), (load_1ph('X1'), 3))
    results = results_of(net)
    # Out on one phase conductor, back on the other: the neutral takes no part
    u, i = two_wire_circuit(415, 2*(2 + 0.2j), 2000, 0.9)
    fields = results.element_results[key(net, 'W1')]
    assert fields['loading_percent_max']['value'] == pytest.approx(i/(50*0.8)*100, abs=0.06)
    assert fields['i_ka_max']['value'] == pytest.approx(i/1000, abs=1e-4)
    assert fields['pl_mw_max']['value'] == pytest.approx(i**2*4/1e6, abs=1e-5)
    assert 'i_n_ka_max' not in fields
    node = results.node_results[3]
    assert node['delv_perc_max']['value'] == pytest.approx((1 - u/415)*100, abs=1e-3)
    size, angle = node['vm_%s_pu' % phases.replace('-', '').lower()]['value'].split(' < ')
    assert float(size) == pytest.approx(u/415, abs=1e-4)
    first, second = (cmath.rect(1, math.radians(PHASES[phase])) for phase in phases.split('-'))
    difference = float(angle) - math.degrees(cmath.phase(first - second))
    assert abs((difference + 180) % 360 - 180) < 1
    load_fields = results.element_results[key(net, 'X1')]
    assert load_fields['p_mw']['value'] == pytest.approx(0.0018) and 'p_a_mw' not in load_fields


def test_loads_joined_to_the_grid_without_a_line():
    # pandapower alone stops here: no voltage is unknown
    net = network((source(), 1), (breaker('Q1', 'A'), 1, 2), (load_1ph('X1'), 2), (breaker('Q2', 'B-C'), 1, 3),
                  (load_1ph('X2'), 3))
    results = results_of(net)
    for node in (2, 3):
        assert results.node_results[node]['delv_perc_max']['value'] == pytest.approx(0)
    assert float(results.node_results[2]['vm_a_pu']['value'].split(' < ')[0]) == pytest.approx(1)
    # The same for the hours of a day
    profile = constants.default_load_profile()
    series = TimeSeriesStudy(PowerNetworks(net, 50, 'load_flow').load_flow, ReturnPathModel(net, 50, 100), profile, True).run()
    assert set(series.nodes) == {1, 2, 3}
    power = PowerNetworks(net, 50, 'load_flow').load_flow
    buses = len(power.net.bus)
    LoadFlowStudy(power, ReturnPathModel(net, 50, 100), True, False).run()
    assert len(power.net.bus) == buses and power.net.line.empty     # nothing is left behind


def test_a_static_generator_between_two_phases_raises_the_voltage():
    net = network((source(), 1), (breaker('Q1', 'B-C'), 1, 2), (wire('W1'), 2, 3),
                  (make(generator.SinglePhaseStaticGenerator, ref='S1', p_kw=2, q_kvar=0), 3))
    results = results_of(net)
    u, i = two_wire_circuit(415, -2*(2 + 0.2j), 2000, 1)     # the current runs the other way
    assert results.node_results[3]['delv_perc_max']['value'] == pytest.approx((1 - u/415)*100, abs=1e-3)
    assert results.element_results[key(net, 'W1')]['i_ka_max']['value'] == pytest.approx(i/1000, abs=1e-4)


def test_diversity_of_a_load_between_two_phases():
    # The busbar takes half of the load off the feeder
    net = network((source(), 1), (breaker('Q1', 'A-B'), 1, 2), (wire('W1'), 2, 3),
                  (make(busbar.BusBar, ref='B1', DF=0.5), 3), (breaker('Q2'), 3, 4), (load_1ph('X1'), 4))
    results = results_of(net, diversity=True)
    u, i = two_wire_circuit(415, 2*(2 + 0.2j), 1000, 0.9)
    assert results.element_results[key(net, 'W1')]['i_ka_max']['value'] == pytest.approx(i/1000, abs=1e-4)
    assert results.node_results[3]['delv_perc_max']['value'] == pytest.approx((1 - u/415)*100, abs=1e-3)


# Short circuit results

@pytest.mark.parametrize('phases, shown', [
    ('ABC', ['ikss_ka_3ph_max', 'ikss_ka_3ph_min', 'ipss_ka_3ph_max', 'ikss_ka_2ph_min']),
    ('A', []), ('A-B', ['ikss_ka_2ph_min'])])
def test_faults_that_cannot_occur_are_not_shown(phases, shown):
    from modern.backend.dto import result_fields
    net = network((source(), 1), (breaker('Q1', phases), 1, 2), (load_1ph('X1', 'A'), 2))
    results = StudyResults()
    results.add_network({1: 0.415, 2: 0.415}, [], net.circuit_phases)
    results.add_symmetrical_faults(SymmetricalFaultResult({2: SymmetricalFault(10, 8, 20, 7, 1j, 1j)}))
    node = results.node_results[2]
    assert [record['code'] for record in result_fields(node) if 'ss_ka' in record['code']] == shown
    # Kept for the checks against the largest fault
    assert node['ikss_ka_3ph_max']['value'] == 10


# Old files

# The single-phase transformer is newer than the empty phase, so no old file has one without it
@pytest.mark.parametrize('code', [code for code in constants.SINGLE_PHASE_CODES if code != constants.TRAFO_1PH_CODE])
def test_a_stored_load_without_a_phase_keeps_phase_a(code):
    page = ['DrawingModel', {'elements': [{'code': code, 'fields': {'ref': {'value': 'X1', 'type': 'str'}}},
                                          {'code': code, 'fields': {'phase': {'value': 'C', 'type': 'str'}}}]}]
    pages = migrations.migrate_element_defaults({'proj_drawing_page_0': page})
    assert [element['fields']['phase']['value'] for element in pages['proj_drawing_page_0'][1]['elements']] == ['A', 'C']


# The test project, end to end

def analyse(change=None, method='Power flow', rules=True):
    from gelectrical.analysis import pipeline
    from gelectrical.persistence import gepro
    model = ProjectModel()
    gepro.load_project(model, PROJECT)
    elements = {element.fields['ref']['value']: element for element in model.drawing_models[0].elements
                if 'ref' in element.fields}
    if change:
        change(elements)
    result = pipeline.run_analysis(model, pipeline.AnalysisSettings(pf_method=method))
    messages = pipeline.run_rules_check(model) if rules else {}
    return elements, result, {(caption.split(' - ')[-1], (entry[0]['message'] if isinstance(entry[0], dict) else entry[0])[:4]):
                              {model.networkmodel.base_elements[ekey].fields['ref']['value'] for ekey in entry[1][0][1]}
                              for caption, entries in messages.items() for entry in entries}


@pytest.mark.parametrize('method', ['Power flow', 'Time series'])
def test_project_with_single_phase_circuits(method):
    elements, result, rules = analyse(method=method)
    assert result.diagnostics['Load Flow'][0][0]['type'] == 'info'
    # The changeover is on way 1, phase A
    assert elements['W5'].res_fields['circuit_phases']['value'] == 'A'
    # 5 kW between two phases at about 1.04 x 415 V
    assert elements['W4'].res_fields['i_ka_max']['value'] == pytest.approx(5/(415*1.035), rel=0.01)
    single = {'W2', 'W3', 'W4', 'W5', 'W7', 'W8', 'W9'}
    assert single <= rules['Passed', 'L-02'] and {'X2', 'X4', 'X5', 'X8', 'X9', 'M3'} <= rules['Passed', 'V-01']
    assert single - {'W4'} <= rules['Passed', 'L-07'] and 'W4' not in rules['Passed', 'L-07']
    assert rules['Passed', 'V-05'] == {'X2', 'M3', 'X4', 'X5', 'X8', 'X9'}
    assert rules['Passed', 'V-07'] == {'Q2', 'Q3', 'Q4', 'Q5', 'Q6', 'Q7'}
    assert not [rule for rule in rules if rule[0] != 'Passed' and rule[1] in ('V-05', 'V-06', 'V-07', 'V-08')]


def test_project_with_the_changeover_on_the_other_phase():
    def change(elements):
        elements['K1'].fields['position']['value'] = 2
    elements, _result, _rules = analyse(change, rules=False)
    assert elements['W5'].res_fields['circuit_phases']['value'] == 'C'


def test_project_rules_name_what_does_not_fit():
    def change(elements):
        elements['X2'].fields['phase']['value'] = 'B'               # on phase A
        elements['W3'].fields['circuit_phases']['value'] = 'C'      # behind Q3 on phase B
        elements['Q4'].fields['circuit_phases']['value'] = 'Inherit'  # DP on a three phase board, load open
    _elements, result, rules = analyse(change)
    assert rules['Failed', 'V-05'] == {'X2', 'X4'}
    assert rules['Failed', 'V-06'] == {'W3'}
    assert rules['Warnings', 'V-08'] == {'Q4', 'W4'}
    assert all('balanced' in entry[0]['message'] for entry in result.diagnostics['Load Flow'])


# Laying methods with one phase (V-08, C113). {element: {field: {method: one phase}}}
OH_3PH, OH_1PH = 'OH Line - \n3 phase with ', 'OH Line - \n1 phase with neutral'
ONE_PHASE = {
    'element_line': {'type': {'Over Head': False, 'Under Ground': False}},
    'element_line_bus': {'type': {'Over Head': False, 'Under Ground': False}},
    # The laying methods of a cable hold for one and for three phases. Its type tells which
    'element_line_cable': {'type_of_cable': {'1ph': True, '3ph': False}},
    'element_line_custom': {'laying_type': {
        OH_3PH + 'earth return\nGeneral geometry': False,
        OH_3PH + 'earth return\nTriangular arrangement': False,
        OH_3PH + 'earth return\nFlat arrangement': False,
        OH_3PH + 'neutral\nHorizontal arrangement': False,
        OH_3PH + 'neutral\nVertical arrangement': False,
        OH_1PH: True,
        'UG cable - \n3 phase multicore with armour': False,
        # Three cables with one core each
        'UG cable - \n1 core with screen\nTrefoil': False,
        'UG cable - \n1 core with screen\nFlat': False}},
}


def new_line(code, **values):
    element = ELEMENT_MODELS[code](project_settings=new_project_settings())
    for name, value in values.items():
        element.set_text_field_value(name, value)
    return element


def test_every_laying_method_says_whether_it_has_one_phase():
    """If this fails for a new line element or a new laying method: decide whether it has one phase, in
    ``is_single_phase`` of the element and here."""
    assert set(ONE_PHASE) == set(constants.LINE_ELEMENT_CODES)
    for code, fields in ONE_PHASE.items():
        for name, methods in fields.items():
            assert set(new_line(code).fields[name]['selection_list']) == set(methods), code
            for method, one_phase in methods.items():
                net = network((source(), 1), (new_line(code, ref='W1', **{name: method}), 1, 2))
                assert CircuitView(net, key(net, 'W1')).two_wire is one_phase, (code, method)
    # The methods of a cable say nothing about its phases, so a new one has to be looked at too
    methods = new_line('element_line_cable').fields['laying_type']['selection_list']
    assert [method.split(' - ')[0].split()[-1] for method in methods] == ['A1', 'A2', 'B1', 'B2', 'C', 'D1', 'D2', 'E', 'F', 'G']


@pytest.mark.parametrize('ref, method, status', [
    ('W1', OH_1PH, ruleinfo.WARNED),                                    # on a circuit with three phases
    ('W3', OH_1PH, ruleinfo.PASSED),                                     # behind Q3 on phase B
    ('W1', OH_3PH + 'neutral\nVertical arrangement', None)])
def test_project_with_a_custom_geometry_line(ref, method, status):
    from gelectrical.analysis import pipeline
    from gelectrical.persistence import gepro
    model = ProjectModel()
    gepro.load_project(model, PROJECT)
    elements = model.drawing_models[0].elements
    (index,) = [k for k, element in enumerate(elements) if element.fields.get('ref', {}).get('value') == ref]
    custom = new_line('element_line_custom', ref=ref, laying_type=method)
    custom.x, custom.y, custom.orientation = elements[index].x, elements[index].y, elements[index].orientation
    elements[index] = custom
    pipeline.run_analysis(model, pipeline.AnalysisSettings(pf_method='Power flow'))
    pipeline.run_rules_check(model)
    found = {result.status for result in model.analysis.rule_results if result.rule.id == 'V-08'
             and model.networkmodel.base_elements[result.ekey].fields['ref']['value'] == ref}
    assert found == ({status} if status else set())


def test_project_where_the_unbalanced_run_is_not_possible():
    def change(elements):
        elements['T1'].fields['vector_group']['value'] = 'Yyn'
    _elements, _result, rules = analyse(change)
    single = {'W2', 'W3', 'W4', 'W5', 'W7', 'W8', 'W9'}
    assert rules['Not checked', 'L-02'] == single
    assert rules['Not checked', 'L-07'] == single - {'W4'}
    assert rules['Not checked', 'V-01'] == {'X2', 'X4', 'X5', 'X8', 'X9', 'M3'}
    assert 'W1' in rules['Passed', 'L-02'] and 'X1' in rules['Passed', 'V-01']

"""Lookups in networks that are not plainly radial (ADR 0065, stage 1)

The baseline projects hold no circuit fed by two protective devices in
parallel, so these small networks fix what the lookups answer there, and
for a closed bypass, two sources and a ring.
"""

import pytest

from gelectrical.core import constants, fields
from gelectrical.model import project  # noqa: F401  (import order: model before elementmodel)
from gelectrical.model.disconnection import Disconnection
from gelectrical.model.faultzones import FaultZones
from gelectrical.model.topology import CLEARING, LINE_CURVE

from .test_earthing import Net, new

DEVICES = constants.PROTECTION_ELEMENT_CODES
LINES = constants.LINE_ELEMENT_CODES


def network(*elements):
    """``(net, keys)`` from ``(ref, code, gnodes, field values)`` entries"""
    net, keys = Net(), {}
    for ref, code, gnodes, *values in elements:
        keys[ref] = net.add(new('element_' + code, ref=ref, **(values[0] if values else {})), *gnodes)
    net.model.build_graph_model()
    return net, keys


def above(net, keys, ref, codes=DEVICES):
    """References of the nearest elements of ``codes`` above ``ref``"""
    found = net.model.topology.nearest_above(keys[ref], codes)
    return {element.fields['ref']['value'] for element in found.values()}


def below(net, keys, ref, codes):
    found = net.model.topology.nearest_below(keys[ref], codes)
    return {element.fields['ref']['value'] for element in found.values()}


def sides(net, keys, ref):
    """``(source side, load side)`` nodes of an element"""
    return tuple(set(side) for side in net.model.topology.sides(keys[ref]))


# Two devices in parallel

def test_two_breakers_between_the_same_nodes_are_both_above_the_circuit():
    net, k = network(('G1', 'grid', [1]), ('Q1', 'circuitbreaker', [1, 2]), ('Q2', 'circuitbreaker', [1, 2]),
                     ('W1', 'line_cable', [2, 3]), ('X1', 'load', [3]))
    assert above(net, k, 'W1') == above(net, k, 'X1') == {'Q1', 'Q2'}
    # The other breaker is in parallel, so it is not above this one
    assert above(net, k, 'Q1') == set()
    assert sides(net, k, 'Q1') == ({1}, {2}) and sides(net, k, 'W1') == ({2}, {3})


def test_two_feeders_in_parallel_with_a_breaker_each():
    net, k = network(('G1', 'grid', [1]), ('Q1', 'circuitbreaker', [1, 2]), ('Q2', 'circuitbreaker', [1, 3]),
                     ('W1', 'line_cable', [2, 4]), ('W2', 'line_cable', [3, 4]), ('X1', 'load', [4]))
    assert above(net, k, 'X1') == {'Q1', 'Q2'}
    assert above(net, k, 'X1', LINES) == {'W1', 'W2'}
    # W1 is fed from both ends: over Q1, and over W2 back through node 4.
    # It has no load side
    assert above(net, k, 'W1') == {'Q1', 'Q2'}
    assert sides(net, k, 'W1') == ({2, 4}, set())


# A closed bypass

@pytest.mark.parametrize('closed, expected', [(True, {'Q1', 'Q0'}), (False, {'Q1'})])
def test_a_closed_bypass_lets_the_search_go_on_to_the_next_device(closed, expected):
    net, k = network(('G1', 'grid', [1]), ('Q0', 'circuitbreaker', [1, 2]), ('Q1', 'circuitbreaker', [2, 3]),
                     ('S1', 'switch', [2, 3], {'closed': closed}), ('X1', 'load', [3]))
    assert above(net, k, 'X1') == expected
    assert below(net, k, 'Q0', constants.LOAD_ELEMENT_CODES) == {'X1'}


# Two sources, and a ring

def test_two_sources_put_a_device_of_each_above_the_circuit():
    net, k = network(('G1', 'grid', [1]), ('G2', 'grid', [2]), ('Q1', 'circuitbreaker', [1, 3]),
                     ('Q2', 'circuitbreaker', [2, 3]), ('W1', 'line_cable', [3, 4]), ('X1', 'load', [4]))
    assert above(net, k, 'X1') == {'Q1', 'Q2'}
    assert sides(net, k, 'W1') == ({3}, {4})
    # Q1 is fed from both sides, and Q2 is above it from the second source
    assert above(net, k, 'Q1') == {'Q2'}
    assert sides(net, k, 'Q1') == ({1, 3}, set())


def test_one_of_two_sources_out_of_service():
    net, k = network(('G1', 'grid', [1]), ('G2', 'grid', [2], {'in_service': False}),
                     ('Q1', 'circuitbreaker', [1, 3]), ('Q2', 'circuitbreaker', [2, 3]),
                     ('W1', 'line_cable', [3, 4]), ('X1', 'load', [4]))
    assert above(net, k, 'X1') == {'Q1'}
    assert sides(net, k, 'Q1') == ({1}, {3})


def test_a_ring_is_fed_both_ways_and_opens_with_a_line_out_of_service():
    def ring(**w3):
        return network(('G1', 'grid', [1]), ('Q1', 'circuitbreaker', [1, 2]), ('W1', 'line_cable', [2, 3]),
                       ('W2', 'line_cable', [3, 4]), ('W3', 'line_cable', [4, 2], w3), ('Q3', 'fuse', [3, 5]),
                       ('X1', 'load', [5]))
    net, k = ring()
    assert sides(net, k, 'W2') == ({3, 4}, set())
    assert above(net, k, 'Q3', LINES) == {'W1', 'W2'}
    assert above(net, k, 'W2') == {'Q1'}
    net, k = ring(in_service=False)
    assert sides(net, k, 'W2') == ({3}, {4})
    assert above(net, k, 'Q3', LINES) == {'W1'}


# Clearing times

def _two_breakers(vn_device=0.415):
    """G1 (1) - Q1 20 A and Q2 63 A in parallel (1-2) - W1 (2-3) - X1 (3),
    with a lowest fault of 0.35 kA at 0.415 kV"""
    net, keys = Net(), {}
    keys['G1'] = net.add(new('element_grid', ref='G1'), 1)
    for ref, rating in (('Q1', 20), ('Q2', 63)):
        device = new('element_circuitbreaker', ref=ref, type='LV breakers', subtype='MCB', prot_curve_type='C Curve')
        device.set_text_field_value('In', rating)
        device.res_fields = {'vn_kv': fields.get_field_dict('float', 'Vn', 'kV', vn_device)}
        keys[ref] = net.add(device, 1, 2)
    keys['W1'] = net.add(new('element_line_cable', ref='W1'), 2, 3)
    keys['X1'] = net.add(new('element_load', ref='X1'), 3)
    earthing = net.build()
    earthing.node_voltage = lambda gnode: 0.415
    nodes = {gnode: {code: {'value': value} for code, value in (
        ('vn_kv', 0.415), ('ikss_ka_2ph_min', ik), ('ikss_ka_1ph_min', ik))} for gnode, ik in ((1, 5), (2, 3), (3, 0.35))}
    return net.model, earthing, keys, nodes


def _disconnection_time(model, nodes, earthing, ekey):
    return Disconnection(model, FaultZones(model, nodes, earthing), earthing).time(ekey)


def _upper_time(element, current):
    return max(element.line_protection_model.get_time(current))


def test_the_slowest_of_two_parallel_devices_sets_the_clearing_time():
    model, earthing, k, nodes = _two_breakers()
    q1, q2 = (model.base_elements[k[ref]] for ref in ('Q1', 'Q2'))
    # At 350 A the 20 A breaker trips at once and the 63 A one on its slow part
    slow = _upper_time(q2, 350)
    assert slow > 1 > _upper_time(q1, 350)
    t_s, basis = _disconnection_time(model, nodes, earthing, k['X1'])
    assert t_s == slow and basis == 'Ik min 0.350 kA, cleared by Q2'
    t_f, basis = earthing.fault_duration(k['X1'], 3, 0.35)
    assert t_f == slow and basis == 'Earth fault at X1, 0.35 kA, cleared by Q2'


def test_a_generator_fault_is_cleared_at_the_current_that_lasts():
    """The voltage comes from the largest current, the time from the one that the fault never falls below"""
    model, earthing, k, _nodes = _two_breakers()
    earthing.lasting_fault_ka = {3: 0.35}
    assert earthing.fault_duration(k['X1'], 3, 0.7) == (_upper_time(model.base_elements[k['Q2']], 350),
                                                        'Earth fault at X1, 0.35 kA, cleared by Q2')


def test_a_device_at_another_voltage_sees_the_referred_current():
    # Devices at twice the voltage of the fault see half its current
    model, earthing, k, _nodes = _two_breakers(vn_device=0.83)
    slow = _upper_time(model.base_elements[k['Q2']], 0.7*1000*(0.415/0.83))
    assert earthing.fault_duration(k['X1'], 3, 0.7)[0] == slow


def test_a_device_that_does_not_trip_is_named():
    model, earthing, k, nodes = _two_breakers()
    for results in nodes.values():
        results['ikss_ka_1ph_min'] = {'value': 0.03}
    t_s, basis = _disconnection_time(model, nodes, earthing, k['X1'])
    assert t_s is None and basis.startswith('Ik min 0.030 kA: below the curve of Q') and basis.endswith('not disconnected')
    t_f, basis = earthing.fault_duration(k['X1'], 3, 0.03)
    assert t_f >= 1e5 and basis.endswith('not cleared')
    # A device without a curve never clears the fault
    model.base_elements[k['Q1']].line_protection_model = None
    assert _disconnection_time(model, nodes, earthing, k['X1']) == (None, 'Ik min 0.030 kA: no tripping curve for Q1')
    assert earthing.fault_duration(k['X1'], 3, 0.35) \
        == (1e6, 'Earth fault at X1, 0.35 kA: no tripping curve for Q1, not cleared')


# Remembered answers

def test_answers_are_remembered_and_read_only():
    net, k = network(('G1', 'grid', [1]), ('Q1', 'circuitbreaker', [1, 2]), ('B1', 'busbar', [2]), ('X1', 'load', [2]))
    topology = net.model.topology
    assert net.model.topology is topology
    found = topology.nearest_above(k['X1'], DEVICES)
    assert topology.nearest_above(k['X1'], DEVICES) is found
    # Shared between callers, so no caller can change them
    with pytest.raises(TypeError):
        found['x'] = None
    with pytest.raises(TypeError):
        topology.busbars_by_node()[9] = ()
    assert isinstance(topology.sides(k['Q1']).source, frozenset)


def test_answers_do_not_outlive_the_graph():
    net, k = network(('G1', 'grid', [1]), ('Q1', 'circuitbreaker', [1, 2]), ('S1', 'switch', [2, 3]), ('X1', 'load', [3]))
    assert above(net, k, 'X1') == {'Q1'}
    old = net.model.topology
    net.model.base_elements[k['S1']].fields['closed']['value'] = False
    net.model.build_graph_model()
    assert net.model.topology is not old
    assert above(net, k, 'X1') == set()


def test_the_curve_of_a_device_is_read_each_time():
    # A curve is an input of the device, not part of the graph
    model, _earthing, k, _nodes = _two_breakers()
    assert set(model.topology.devices_above(k['X1'], LINE_CURVE)) == {k['Q1'], k['Q2']}
    model.base_elements[k['Q1']].line_protection_model = None
    assert set(model.topology.devices_above(k['X1'], LINE_CURVE)) == {k['Q2']}
    assert set(model.topology.devices_above(k['X1'])) == {k['Q1'], k['Q2']}


# Transformers on the way to a device (ADR 0065 D2)

def test_transformers_between_a_fault_and_a_device():
    net, k = network(('G1', 'grid', [1]), ('Q1', 'circuitbreaker', [1, 2]), ('T1', 'transformer', [2, 3]),
                     ('T2', 'transformer', [3, 4]), ('T3', 'transformer', [3, 4]),
                     ('Q2', 'circuitbreaker', [4, 5]), ('X1', 'load', [5]))
    between = net.model.topology.transformers_between
    # The nearest transformer comes first. T2 and T3 are in parallel, so there
    # are two paths
    assert between(5, k['Q1']) == {(k['T2'], k['T1']), (k['T3'], k['T1'])}
    assert between(3, k['Q1']) == {(k['T1'],)}
    assert between(5, k['Q2']) == {()}     # above, with no transformer between
    assert between(1, k['Q2']) == set()    # not above


# The device that clears a fault (ADR 0065 D1)

def clearing(net, keys, ref):
    found = net.model.topology.devices_above(keys[ref], CLEARING)
    return {element.fields['ref']['value'] for element in found.values()}


def test_a_contactor_without_a_curve_is_passed_over():
    net, k = network(('G1', 'grid', [1]), ('Q1', 'circuitbreaker', [1, 2]), ('K1', 'contactor', [2, 3]),
                     ('K2', 'contactor', [3, 4]), ('X1', 'load', [4]))
    for ref in ('K1', 'K2'):
        net.model.base_elements[k[ref]].line_protection_model = None
    assert above(net, k, 'X1') == {'K2'}
    assert clearing(net, k, 'X1') == {'Q1'}
    # With an overload relay the contactor has a curve of its own
    net.model.base_elements[k['K1']].line_protection_model = object()
    assert clearing(net, k, 'X1') == {'K1'}


def test_nothing_clears_the_fault_above_a_lone_contactor():
    net, k = network(('G1', 'grid', [1]), ('K1', 'contactor', [1, 2]), ('X1', 'load', [2]))
    net.model.base_elements[k['K1']].line_protection_model = None
    assert clearing(net, k, 'X1') == set()


@pytest.mark.parametrize('code', ['circuitbreaker', 'fuse'])
def test_a_breaker_or_fuse_without_a_curve_is_not_passed_over(code):
    # The breaker should clear the fault but its curve is missing. The checks must
    # report that, and not use the device above it instead
    net, k = network(('G1', 'grid', [1]), ('Q1', 'circuitbreaker', [1, 2]), ('F1', code, [2, 3]), ('X1', 'load', [3]))
    device = net.model.base_elements[k['F1']]
    device.line_protection_model = device.ground_protection_model = None
    assert clearing(net, k, 'X1') == {'F1'}


def test_a_contactor_beside_a_breaker_leaves_both_ways_covered():
    net, k = network(('G1', 'grid', [1]), ('Q0', 'circuitbreaker', [1, 2]), ('K1', 'contactor', [2, 3]),
                     ('Q1', 'circuitbreaker', [2, 3]), ('X1', 'load', [3]))
    net.model.base_elements[k['K1']].line_protection_model = None
    assert clearing(net, k, 'X1') == {'Q0', 'Q1'}


# The parts of the network and what feeds them (backlog C165)

def test_supply_parts():
    """One list for the phases, the power network, the devices above and the network checks"""
    net, k = network(('G1', 'grid', [1]), ('T1', 'transformer', [1, 2]), ('Q1', 'circuitbreaker', [2, 3]), ('X1', 'load', [3]),
                     ('G2', 'generator', [4]), ('G3', 'generator', [4]), ('S1', 'staticgenerator', [4]),
                     ('Q2', 'circuitbreaker', [4, 5]), ('X2', 'load', [5]), ('S2', 'staticgenerator', [6]), ('B7', 'busbar', [7]))
    net.model.base_elements[k['Q2']].fields['closed']['value'] = False
    net.model.base_elements[k['G3']].fields['in_service']['value'] = False
    net.model.build_graph_model()
    parts = [(set(part.nodes), {name for name in k if k[name] in part.sources}, {name for name in k if k[name] in part.inverters})
             for part in net.model.topology.supply_parts()]
    assert parts == [({1, 2, 3}, {'G1'}, set()), ({4}, {'G2'}, {'S1'}), ({5}, set(), set()), ({6}, set(), {'S2'}),
                     ({7}, set(), set())]

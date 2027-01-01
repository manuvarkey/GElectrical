# SPDX-License-Identifier: GPL-3.0-or-later
"""Fault zones, let-through, selectivity and disconnection of a network
(ADR 0065 P10)

What the other tests and the baseline projects do not hold: which device
each part looks at, where no value is given, and the order of the results."""

import copy
from types import SimpleNamespace

import pytest

from gelectrical.core import fields
from gelectrical.model import project  # noqa: F401  (import order: model before elementmodel)
from gelectrical.model import protectionresults
from gelectrical.model.disconnection import Disconnection
from gelectrical.model.earthing import EarthingModel
from gelectrical.model.zonesolver import ReturnPathModel
from gelectrical.model.earthselectivity import EarthSelectivity
from gelectrical.model.faultzones import FaultZones
from gelectrical.model.letthrough import LetThrough
from gelectrical.model.networkselectivity import Selectivity
from gelectrical.model.ruleinfo import MissingData, NoCurve

from .test_earthing import new, project_settings
from .test_network_lookup import network
from .test_selectivity import _radial_mcbs, _zone_network, block

ENERGY = {'in_a': [16], 'un_kv': None, 'i2t': [[1, 1e4], [10, 1e5]]}


def parts(net, nodes, earthing=None, it_faults=None):
    """The questions of these tests"""
    hz = earthing.frequency_hz if earthing is not None else 50
    zones, lines = FaultZones(net.model, nodes, earthing), LetThrough(net.model, nodes, hz)
    pairs = Selectivity(net.model, nodes, hz)
    earth_pairs = EarthSelectivity(net.model, zones, pairs)
    disconnection = Disconnection(net.model, zones, earthing, it_faults)
    return SimpleNamespace(
        ik_min=zones.ik_min, node_min_faults=zones.node_min_faults, selectivity=pairs.result, let_through=lines.values,
        faults=disconnection.faults, time=disconnection.time, trip=disconnection.trip_values,
        write=lambda: protectionresults.write_element_results(net.model, zones, pairs, earth_pairs, disconnection, lines))


def earthing_of(net, **settings):
    fields = project_settings(**settings)
    earthing = EarthingModel(net.model, fields, ReturnPathModel.of_project(net.model, fields))
    earthing.node_voltage = lambda gnode: 0.415
    return earthing


MCB = dict(type='LV breakers', subtype='MCB', prot_curve_type='C Curve')


def feeder(*elements, voltages=None, let_through=(), **ratings):
    """``(net, keys, nodes)`` of a network with devices rated ``ratings`` (A),
    let-through data in the devices ``let_through``, and at every node an Ik
    of 6 kA (three phase), 4.8 kA (L-G), 3 kA (L-L, lowest) and 2 kA (L-G,
    lowest)"""
    net, k = network(*elements)
    voltages = voltages or {}
    for ref, key in k.items():
        element = net.model.base_elements[key]
        if ref in ratings:
            element.set_text_field_value('In', ratings[ref])
        if ref in let_through:
            curve = copy.deepcopy(element.fields['pcurve_l']['value'])
            curve['let_through'] = block(charts=[ENERGY])
            element.fields['custom']['value'] = True
            element.fields['pcurve_l']['value'] = curve
            element.calculate_parameters()
        gnode = net.model.element_nodes(key)[0]
        element.res_fields = {'vn_kv': fields.get_field_dict('float', 'Vn', 'kV', voltages.get(gnode, 0.415))}
    gnodes = {gnode for key in k.values() for gnode in net.model.element_nodes(key)}
    nodes = {gnode: {code: {'value': value} for code, value in (
        ('vn_kv', voltages.get(gnode, 0.415)), ('ikss_ka_3ph_max', 6), ('ikss_ka_1ph_max', 4.8),
        ('ikss_ka_2ph_min', 3), ('ikss_ka_1ph_min', 2))} for gnode in gnodes}
    return net, k, nodes


# Which device: the nearest that clears a fault, or the nearest with a curve (ADR 0065 F2)

def test_let_through_stops_at_a_device_without_a_curve_and_selectivity_goes_past():
    def build(middle):
        return feeder(('G1', 'grid', [1]), ('Q1', 'circuitbreaker', [1, 2], MCB), (middle, 'circuitbreaker', [2, 3], MCB),
                      ('W1', 'line_cable', [3, 4]), ('Q3', 'circuitbreaker', [4, 5], MCB), ('X1', 'load', [5]),
                      let_through=('Q1',), Q1=63, Q3=16)
    net, k, nodes = build('Q2')
    net.model.base_elements[k['Q2']].line_protection_model = None
    data = parts(net, nodes)
    # Q2 should clear the fault, so its missing curve is missing data: no
    # let-through is taken from Q1. Selectivity is a question of two curves
    assert data.let_through(k['W1']) is None
    assert data.selectivity(k['Q3']).upstream == k['Q1']


def test_let_through_goes_past_a_contactor_without_a_curve():
    net, k, nodes = feeder(('G1', 'grid', [1]), ('Q1', 'circuitbreaker', [1, 2], MCB), ('K1', 'contactor', [2, 3]),
                           ('W1', 'line_cable', [3, 4]), ('X1', 'load', [4]), let_through=('Q1',), Q1=16)
    net.model.base_elements[k['K1']].line_protection_model = None
    assert parts(net, nodes).let_through(k['W1'])['i2t_3ph'] == pytest.approx(60000)


def test_no_let_through_from_two_devices_in_parallel():
    # It is not known how the fault current divides between the two devices
    net, k, nodes = feeder(('G1', 'grid', [1]), ('Q1', 'circuitbreaker', [1, 2], MCB),
                           ('Q2', 'circuitbreaker', [1, 2], MCB), ('W1', 'line_cable', [2, 3]), ('X1', 'load', [3]),
                           let_through=('Q1', 'Q2'), Q1=16, Q2=16)
    assert parts(net, nodes).let_through(k['W1']) is None


@pytest.mark.parametrize('vn_hv', [11, 0.415])
def test_no_let_through_across_a_transformer(vn_hv):
    # Also with the same voltage on both sides
    net, k, nodes = feeder(('G1', 'grid', [1]), ('Q1', 'circuitbreaker', [1, 2], MCB), ('T1', 'transformer', [2, 3]),
                           ('W1', 'line_cable', [3, 4]), ('X1', 'load', [4]),
                           let_through=('Q1',), voltages={1: vn_hv, 2: vn_hv}, Q1=16)
    assert parts(net, nodes).let_through(k['W1']) is None


def test_the_grid_frequency_reaches_the_pre_arcing_i2t_of_selectivity():
    # The fuse has a cut-off chart only: at 60 Hz the derived pre-arcing I2t
    # is 5/6 of the 50 Hz one, and with it the current up to which the pair is selective
    def is_a(hz):
        net, k, nodes = feeder(('G1', 'grid', [1]), ('F1', 'fuse', [1, 2]), ('Q1', 'circuitbreaker', [2, 3], MCB),
                               ('X1', 'load', [3]), let_through=('Q1',), Q1=16)
        fuse = net.model.base_elements[k['F1']]
        fuse.set_text_field_value('In', 100)
        fuse.calculate_parameters()
        curve = copy.deepcopy(fuse.fields['pcurve_l']['value'])
        curve['let_through'] = block(charts=[{'in_a': [100], 'un_kv': None,
                                              'ipk': [[2, 4], [80, 20]]}])
        fuse.fields['pcurve_l']['value'] = curve
        result = parts(net, nodes, earthing_of(net, grid_frequency=hz)).selectivity(k['Q1'])
        assert result.method == 'Energy, pre-arcing I²t derived from the cut-off chart'
        return result.is_a
    assert is_a(60) == pytest.approx(is_a(50)*50/60, rel=0.01)


# Zones of Ik min

def test_the_zone_of_ik_min_ends_at_devices_with_a_curve_and_at_transformers():
    net, k, nodes = feeder(('G1', 'grid', [1]), ('Q1', 'circuitbreaker', [1, 2], MCB), ('Q2', 'circuitbreaker', [2, 3], MCB),
                           ('W1', 'line_cable', [3, 4]), ('T1', 'transformer', [4, 5]), ('X1', 'load', [5]))
    nodes[4]['ikss_ka_1ph_min']['value'] = 0.5
    nodes[5]['ikss_ka_1ph_min']['value'] = 0.1
    data = parts(net, nodes)
    # Node 5 is beyond the transformer; Q1 protects up to Q2
    assert data.ik_min(k['Q2']) == 0.5 and data.ik_min(k['Q1']) == 2
    # Without a curve Q2 does not end the zone, so Q1 protects up to the transformer
    net.model.base_elements[k['Q2']].line_protection_model = None
    assert parts(net, nodes).ik_min(k['Q1']) == 0.5


def test_a_device_fed_from_both_sides_protects_the_zones_on_both():
    net, k, nodes = feeder(('G1', 'grid', [1]), ('G2', 'grid', [2]), ('Q1', 'circuitbreaker', [1, 2], MCB),
                           ('X1', 'load', [1]), ('X2', 'load', [2]))
    for low in (1, 2):
        values = copy.deepcopy(nodes)
        values[low]['ikss_ka_1ph_min']['value'] = 0.7
        assert parts(net, values).ik_min(k['Q1']) == 0.7


def test_the_fault_onto_a_conductor_joined_at_one_end_replaces_the_l_g_fault():
    # ADR 0046: at the far end of W2 (node 6) the fault onto its armour
    net, k, nodes = _zone_network()
    earthing = earthing_of(net)
    earthing.line_faults = {k['W2']: (5, 1.3)}
    data = parts(net, nodes, earthing)
    assert data.node_min_faults(6) == {(1, -1, 0): pytest.approx(1.56), (1, 0, 0): 1.3}
    assert data.node_min_faults(5)[(1, 0, 0)] == 3
    assert data.ik_min(k['Q2']) == 1.3
    (fault,) = data.faults(k['W2']).values()
    assert (fault.kind, fault.i_ka) == ('L-G', 1.3)


# Disconnection

def test_the_disconnection_time_is_left_out_where_the_rules_do_not_apply():
    net, k, nodes = _zone_network()
    earthing = earthing_of(net)
    assert parts(net, nodes, earthing).time(k['X1'])[1] == 'Ik min 1.000 kA, cleared by Q2'
    # No earthing model, no results, or an IT second fault (rules E-17, E-18)
    assert parts(net, nodes).time(k['X1']) is None
    assert parts(net, {}, earthing).time(k['X1']) is None
    second = SimpleNamespace(second_elements={k['X1']})
    assert parts(net, nodes, earthing, second).time(k['X1']) is None
    assert parts(net, nodes, earthing, second).time(k['W2']) is not None


def test_the_disconnection_time_says_what_is_missing():
    net, k, nodes = feeder(('G1', 'grid', [1]), ('W1', 'line_cable', [1, 2]), ('Q1', 'circuitbreaker', [2, 3], MCB),
                           ('X1', 'load', [3]))
    for results in nodes.values():
        for code in ('ikss_ka_1ph_min', 'ikss_ka_2ph_min'):
            del results[code]
    data = parts(net, nodes, earthing_of(net))
    assert data.time(k['W1']) == (None, 'No protective device upstream')
    assert data.time(k['X1']) == (None, 'No fault current found for the check')
    assert data.faults(k['X1']) == {}


def test_the_trip_check_compares_the_current_at_the_time_limit_with_the_fault():
    net, k, nodes = _zone_network()
    q2 = net.model.base_elements[k['Q2']]
    x1 = net.model.base_elements[k['X1']]
    # No time limit, no check
    x1.res_fields = {}
    with pytest.raises(MissingData):
        parts(net, nodes).trip(k['X1'], k['Q2'])
    x1.res_fields = {'disc_time_limit': {'value': 0.4}}
    i_a, fault_a = parts(net, nodes).trip(k['X1'], k['Q2'])
    assert i_a == max(q2.line_protection_model.get_current(0.4)) and fault_a == pytest.approx(1000)
    # A device that is not above the element has no fault to clear here
    with pytest.raises(MissingData):
        parts(net, nodes).trip(k['X1'], k['Q1'])
    # Without a trip curve in any device above the check fails for the nearest (ADR 0107)
    for ref in ('Q1', 'Q2'):
        device = net.model.base_elements[k[ref]]
        device.line_protection_model = device.ground_protection_model = None
    with pytest.raises(NoCurve):
        parts(net, nodes).trip(k['X1'], k['Q2'])


# Results

def test_the_order_of_the_result_fields():
    # The inspector and the reports list the results in this order
    net, k, nodes = _radial_mcbs(block(charts=[dict(ENERGY, un_kv=[0.38, 0.4], ipk=[[1, 1.2], [6, 3.6]])]))
    for results in nodes.values():
        results['ikss_ka_2ph_min'], results['ikss_ka_1ph_min'] = {'value': 1}, {'value': 0.8}
    k['W3'] = net.add(new('element_line_bus', ref='W3'), 5, 7)
    nodes[7] = nodes[6]
    net.build()
    elements = net.model.base_elements
    for ref in ('W2', 'W3', 'X1'):
        elements[k[ref]].res_fields = {'disc_time_limit': {'value': 5}}
    parts(net, nodes, earthing_of(net)).write()
    assert list(elements[k['Q2']].res_fields) == ['vn_kv', 'ik_max_ka', 'ik_min_ka', 'sel_is_ka', 'sel_method',
                                                  'sel_result']
    time = ['disc_time_limit', 'disc_time', 'disc_time_from']
    assert list(elements[k['X1']].res_fields) == time
    let_through = ['i2t_lt_3ph', 'i2t_lt_1ph', 'k2s2_ph']
    w2, w3 = elements[k['W2']].res_fields, elements[k['W3']].res_fields
    assert list(w2) == time + let_through + ['k2s2_pe', 'lt_note']
    assert list(w3) == time + let_through + ['k2s2_pe', 'ip_cut_ka', 'lt_note']
    # A bus trunking withstands Icw for 1 s, a cable k²S²
    assert (w2['k2s2_ph']['caption'], w3['k2s2_ph']['caption']) == ('k²S² phase', 'Icw² t')
    assert w2['k2s2_ph']['tooltip'] != w3['k2s2_ph']['tooltip']

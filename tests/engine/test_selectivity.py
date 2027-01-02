"""Let-through data and short-circuit selectivity (ADR 0059)

Each selectivity method has one pair worked out by hand. The devices are
simple point curves so that the expected values can be followed on paper.
"""

import copy
import math
import os

import numpy as np
import pytest

from gelectrical.core import fields
from gelectrical.model import project  # noqa: F401  (import order: model before elementmodel)
from gelectrical.model import rulescheck, selectivity
from gelectrical.model.protection import ProtectionModel
from gelectrical.model.analysiscontext import AnalysisContext
from gelectrical.model.disconnection import Disconnection
from gelectrical.model.faultzones import FaultZones
from gelectrical.model.letthrough import LetThrough
from gelectrical.model.networkselectivity import Selectivity
from gelectrical.model.protectionduty import curve_clearing_time, largest, node_faults
from gelectrical.model.selectivity import Device
from gelectrical.model.shortcircuitdata import (ShortCircuitData, device_sc_data, log_interpolate, select_chart,
                                               validate_let_through)

from .helpers import selectivity_limit
from .test_earthing import Net, new


def block(**charts_and_values):
    """A valid let-through block; keyword ``charts`` replaces the charts"""
    out = {'version': 1, 'source': 'test', 'limiting': True, 'icw': None, 'ii_min': None,
           'charts': [{'in_a': [16], 'un_kv': [0.38, 0.415], 'i2t': [[1, 1e4], [10, 1e5]],
                       'ipk': [[1, 1.2], [3, 2.6], [6, 3.6]]}]}
    out.update(charts_and_values)
    return out


def model(upper, lower):
    """Protection model from point curves ``[(A, s), ...]``"""
    m = ProtectionModel('test', {}, {'curve_u': [('point', i, t) for i, t in upper],
                                     'curve_l': [('point', i, t) for i, t in lower]})
    m.evaluate_curves({})
    return m


# A 16 A MCB, C curve: clears in 10 ms from 160 A, trips at the earliest from 80 A
MCB_C16 = ([(23, 3600), (160, 10), (160, 0.01), (25000, 0.01)],
           [(18, 3600), (80, 5), (80, 0.001), (25000, 0.001)])
# A 250 A MCCB with Ii min = 2.0 kA (Im 10 x In, -20 %)
MCCB_250 = ([(325, 7200), (3000, 2), (3000, 0.02), (100000, 0.02)],
            [(262, 7200), (2000, 1), (2000, 0.001), (100000, 0.001)])


# Data model

def test_valid_block_has_no_errors():
    assert validate_let_through(block()) == []


@pytest.mark.parametrize('change, message', [
    ({'version': 2}, 'version'),
    ({'limiting': 'yes'}, 'limiting'),
    ({'icw': {'ka': -1, 't_s': 1}}, 'icw'),
    ({'charts': [{'in_a': [], 'i2t': []}]}, 'in_a'),
    ({'charts': [{'in_a': [16], 'i2t': [[3, 1], [1, 2]]}]}, 'rise'),
    ({'charts': [{'in_a': [16], 'un_kv': [0.44, 0.4]}]}, 'un_kv'),
    ({'extra': 1}, 'Unknown'),
])
def test_invalid_blocks_are_reported(change, message):
    errors = validate_let_through(block(**change))
    assert errors and any(message in error for error in errors)


def test_placeholder_values_are_valid_but_give_no_value():
    data = block(charts=[{'in_a': [16], 'un_kv': None, 'i2t': [[3, None], [6, None]], 'ipk': []}])
    assert validate_let_through(data) == []
    sc = ShortCircuitData(data, 16, 0.415)
    assert sc.chart is not None and not sc.has_i2t and sc.i2t(4) is None


def test_values_are_interpolated_on_log_log_axes_and_not_beyond_the_chart():
    points = [[1, 1e4], [100, 1e6]]
    assert log_interpolate(points, 10) == pytest.approx(1e5)
    assert log_interpolate(points, 1) == 1e4
    assert log_interpolate(points, 100) == 1e6
    assert log_interpolate(points, 0.5) is None
    assert log_interpolate(points, 101) is None


def test_chart_voltage_order_at_415_v():
    # The order of ADR 0059 §2: a chart covering 415 V, then 440 V, then 400 V
    covering = {'in_a': [16], 'un_kv': [0.38, 0.415]}
    higher = {'in_a': [16], 'un_kv': 0.44}
    lower = {'in_a': [16], 'un_kv': 0.4}
    assert select_chart([lower, higher, covering], 16, 0.415) == (covering, None)
    assert select_chart([lower, higher], 16, 0.415) == (higher, None)
    chart, note = select_chart([lower], 16, 0.415)
    assert chart is lower and note == '400 V chart used at 415 V'
    # Below the 5 % margin: no chart
    assert select_chart([{'in_a': [16], 'un_kv': 0.38}], 16, 0.415) == (None, None)


def test_chart_is_chosen_by_rating():
    small = {'in_a': [6, 10, 16], 'un_kv': None}
    large = {'in_a': [20, 25, 32], 'un_kv': None}
    assert select_chart([small, large], 25, 0.415)[0] is large
    assert select_chart([small, large], 40, 0.415)[0] is None


def test_non_limiting_device_has_no_let_through():
    sc = ShortCircuitData(block(limiting=False), 16, 0.415)
    assert not sc.has_i2t and not sc.has_ipk and sc.i2t(3) is None


def test_library_block_stays_with_the_curves_of_a_breaker():
    cb = new('element_circuitbreaker', ref='Q1')
    cb.set_text_field_value('In', 16)
    data = copy.deepcopy(cb.fields['pcurve_l']['value'])
    data['let_through'] = block()
    cb.fields['custom']['value'] = True
    cb.fields['pcurve_l']['value'] = data
    cb.calculate_parameters()
    assert cb.fields['pcurve_l']['value']['let_through'] == block()
    assert cb.line_protection_model.data_struct['let_through'] == block()
    # Re-evaluating the model (a parameter change) keeps it
    assert 'let_through' in cb.line_protection_model.get_evaluated_model(cb.fields)
    assert device_sc_data(cb, 0.415, 50).has_i2t


def test_curves_without_block_keep_their_stored_form():
    cb = new('element_circuitbreaker', ref='Q1')
    assert 'let_through' not in cb.fields['pcurve_l']['value']


def test_curve_file_check_rejects_a_bad_block():
    data = fields.get_blank_data_struct('protection')
    assert fields.validate_protection_data_struct(data, 'pcurve_l')
    data['let_through'] = block()
    assert fields.validate_protection_data_struct(data, 'pcurve_l')
    assert not fields.validate_protection_data_struct(data, 'pcurve_g')
    data['let_through'] = block(version=7)
    assert not fields.validate_protection_data_struct(data, 'pcurve_l')


def test_generic_gg_fuse_gives_its_minimum_pre_arcing_i2t():
    fuse = new('element_fuse', ref='F1')
    fuse.set_text_field_value('In', 63)
    sc = device_sc_data(fuse, 0.415, 50)
    # IEC 60269-1: 63 A gG, minimum pre-arcing I2t 9 x 1e3 A2s
    assert sc.i2t_prearc == pytest.approx(9000)
    # No operating I2t: as a downstream device it uses the curves
    assert not sc.has_i2t


def test_k2s2_of_a_2_5_mm2_copper_pvc_cable():
    # k = 115 for copper with PVC up to 300 mm2: 115^2 x 2.5^2 = 82,656 A2s
    assert (115*2.5)**2 == pytest.approx(82656.25)
    cable = new('element_line_cable', ref='W1')
    cable.set_text_field_value('conductor_material', 'Copper')
    cable.set_text_field_value('insulation_material', 'PVC')
    cable.set_text_field_value('conductor_cross_section', 2.5)
    cable.calculate_parameters()
    rating = cable.fields['phase_sc_current_rating']['value']*1000
    # The stored 1 s rating is kS, rounded to 1 A
    assert rating**2 == pytest.approx(82656.25, rel=0.005)


# Selectivity: one hand-worked pair per method

def test_curves_apart_up_to_the_fault_is_total():
    # A 16 A MCB below a breaker that trips at 20 kA at the earliest
    up = model([(400, 7200), (25000, 2), (25000, 0.02), (100000, 0.02)],
               [(300, 7200), (20000, 1), (20000, 0.001), (100000, 0.001)])
    down = Device(model(*MCB_C16), isc_a=10000)
    result = selectivity_limit(down, Device(up), 6000)
    assert result.result == 'Total' and result.method == 'Curves'
    # Searched up to the breaking capacity of the downstream device
    assert result.is_a == pytest.approx(10000)


def test_overlap_at_one_second_is_not_selective():
    # The upstream device may trip in 0.5 s from 100 A, where the MCB takes
    # more than 10 s
    up = model([(120, 3600), (150, 1), (100000, 1)], [(60, 3600), (100, 0.5), (100000, 0.5)])
    result = selectivity_limit(Device(model(*MCB_C16)), Device(up), 6000)
    assert result.result == 'Not selective' and result.method == 'Curves'


def test_overlap_in_the_instantaneous_zone_is_partial_by_curves():
    # No let-through data: Is is the instantaneous trip of the upstream breaker
    result = selectivity_limit(Device(model(*MCB_C16), isc_a=10000), Device(model(*MCCB_250)), 6000)
    assert result.result == 'Partial' and result.method == 'Curves'
    assert result.is_a == pytest.approx(2000, rel=0.01)


def test_peak_method_hand_worked_pair():
    # Upstream Ii min 2.0 kA: its release acts at sqrt(2) x 2.0 = 2.83 kA peak.
    # The MCB cuts off at 2.6 kA peak at 3 kA and 3.6 kA peak at 6 kA; on
    # log-log axes the peak reaches 2.83 kA at 3 x (2.83/2.6)^(ln 2/ln(3.6/2.6))
    sc = ShortCircuitData(block(), 16, 0.415)
    down = Device(model(*MCB_C16), sc, isc_a=10000)
    result = selectivity_limit(down, Device(model(*MCCB_250)), 6000)
    expected = 3000*(2*math.sqrt(2)/2.6)**(math.log(2)/math.log(3.6/2.6))
    assert expected == pytest.approx(3588, rel=0.001)
    assert result.method == 'Peak' and result.result == 'Partial'
    assert result.is_a == pytest.approx(expected, rel=0.002)
    assert result.is_a <= expected  # on the safe side
    # With 3 kA at the MCB the pair is total
    assert selectivity_limit(down, Device(model(*MCCB_250)), 3000).result == 'Total'


def test_peak_method_uses_ii_min_of_the_data():
    sc = ShortCircuitData(block(), 16, 0.415)
    up_sc = ShortCircuitData(block(ii_min=1.9, charts=[]), 250, 0.415)
    result = selectivity_limit(Device(model(*MCB_C16), sc, isc_a=10000),
                               Device(model(*MCCB_250), up_sc), 6000)
    expected = 3000*(1.9*math.sqrt(2)/2.6)**(math.log(2)/math.log(3.6/2.6))
    assert result.is_a == pytest.approx(expected, rel=0.002)


def test_energy_method_hand_worked_pair():
    # Upstream fuse: pre-arcing I2t 50,000 A2s; its lower curve reaches 10 ms
    # at 3 kA. The MCB lets through 1e4 x (I/1 kA) A2s: 50,000 A2s at 5 kA
    fuse = model([(400, 3600), (2000, 1), (6000, 0.01), (100000, 0.004)],
                 [(250, 3600), (1000, 1), (3000, 0.01), (100000, 0.001)])
    fuse_sc = ShortCircuitData(block(charts=[{'in_a': [100], 'un_kv': None, 'i2t_prearc': 50000}]), 100, 0.415)
    sc = ShortCircuitData(block(), 16, 0.415)
    result = selectivity_limit(Device(model(*MCB_C16), sc, isc_a=10000), Device(fuse, fuse_sc, fuse=True), 8000)
    assert result.method == 'Energy' and result.result == 'Partial'
    assert result.is_a == pytest.approx(5000, rel=0.002) and result.is_a <= 5000
    # Without the operating I2t of the downstream device: curves
    result = selectivity_limit(Device(model(*MCB_C16), isc_a=10000), Device(fuse, fuse_sc, fuse=True), 8000)
    assert result.method == 'Curves' and result.is_a < 3100


def test_energy_method_across_a_transformer():
    # Upstream current half the downstream one: I2t referred by the square,
    # so the MCB's 50,000 A2s becomes 12,500 A2s on the fuse side
    fuse = model([(200, 3600), (1000, 1), (3000, 0.01), (50000, 0.004)],
                 [(125, 3600), (500, 1), (1500, 0.01), (50000, 0.001)])
    fuse_sc = ShortCircuitData(block(charts=[{'in_a': [100], 'un_kv': None, 'i2t_prearc': 12500}]), 100, 11)
    sc = ShortCircuitData(block(), 16, 0.415)
    result = selectivity_limit(Device(model(*MCB_C16), sc, isc_a=10000), Device(fuse, fuse_sc, fuse=True), 8000,
                               ratio=0.5)
    assert result.method == 'Energy'
    assert result.is_a == pytest.approx(5000, rel=0.002)


def test_short_time_delay_caps_is_at_icw():
    # Upstream ACB with a 0.2 s short-time delay and no instantaneous trip;
    # Icw 8 kA: selective up to 8 kA only
    acb = model([(1000, 7200), (5000, 0.4), (200000, 0.4)], [(800, 7200), (4000, 0.2), (200000, 0.2)])
    acb_sc = ShortCircuitData(block(limiting=False, charts=[], icw={'ka': 8, 't_s': 1}), 800, 0.415)
    down = Device(model(*MCB_C16), isc_a=15000)
    result = selectivity_limit(down, Device(acb, acb_sc), 10000)
    assert result.method == 'Short-time delay' and result.result == 'Partial'
    assert result.is_a == pytest.approx(8000)
    # Without Icw the curves alone: total
    assert selectivity_limit(down, Device(acb), 10000).result == 'Total'


def test_fault_is_capped_at_the_breaking_capacity():
    result = selectivity_limit(Device(model(*MCB_C16), isc_a=6000), Device(model(*MCCB_250)), 9000)
    assert result.ik_max_a == 6000


def test_combine_takes_the_worst_result():
    a = selectivity.SelectivityResult(5000, 'Curves', 'Total', 3000)
    b = selectivity.SelectivityResult(2000, 'Peak', 'Partial', 3000)
    c = selectivity.SelectivityResult(1000, 'Curves', 'Partial', 3000)
    assert selectivity.combine([a, b, c]) is c
    assert selectivity.combine([None]) is None


# Network values and rules

def _radial_mcbs(down_block=None, w2_xsec=None):
    """Grid - T1 - B1 (2) - Q1 - W1 - B2 (4) - Q2 - W2 - X1, with the
    analysis results set by hand. ``w2_xsec`` sets the phase and CPE
    cross-section of W2 (mm²), with the CPE a core of the cable."""
    net = Net()
    k = {}
    k['G1'] = net.add(new('element_grid', ref='G1'), 1)
    k['T1'] = net.add(new('element_transformer', ref='T1'), 1, 2)
    k['B1'] = net.add(new('element_busbar', ref='B1'), 2)
    k['Q1'] = net.add(new('element_circuitbreaker', ref='Q1', type='LV breakers', subtype='MCCB',
                          prot_curve_type='Thermal Magnetic'), 2, 3)
    k['W1'] = net.add(new('element_line_cable', ref='W1'), 3, 4)
    k['B2'] = net.add(new('element_busbar', ref='B2'), 4)
    q2 = new('element_circuitbreaker', ref='Q2', type='LV breakers', subtype='MCB', prot_curve_type='C Curve')
    q2.set_text_field_value('In', 16)
    if down_block is not None:
        data = copy.deepcopy(q2.fields['pcurve_l']['value'])
        data['let_through'] = down_block
        q2.fields['custom']['value'] = True
        q2.fields['pcurve_l']['value'] = data
        q2.calculate_parameters()
    k['Q2'] = net.add(q2, 4, 5)
    w2_values = {} if w2_xsec is None else {'conductor_cross_section': w2_xsec, 'cpe_cross_section': w2_xsec,
                                            'cpe': 'As an additional core\nin cable/ conduit'}
    k['W2'] = net.add(new('element_line_cable', ref='W2', **w2_values), 5, 6)
    k['X1'] = net.add(new('element_load', ref='X1'), 6)
    net.build()
    for key in ('Q1', 'Q2', 'W1', 'W2'):
        net.model.base_elements[k[key]].res_fields = {'vn_kv': fields.get_field_dict('float', 'Vn', 'kV', 0.415)}
    nodes = {}
    for gnode, ik in ((2, 20), (3, 20), (4, 6), (5, 6), (6, 2)):
        nodes[gnode] = {code: {'value': value} for code, value in (
            ('vn_kv', 0.415), ('ikss_ka_3ph_max', ik), ('ikss_ka_1ph_max', ik*0.8), ('ipss_ka_3ph_max', ik*2))}
    return net, k, nodes


def _write_results(net, nodes):
    AnalysisContext(net.model, node_results=nodes).write_protection_results()


def test_network_pair_gets_selectivity_results():
    net, k, nodes = _radial_mcbs()
    _write_results(net, nodes)
    res = net.model.base_elements[k['Q2']].res_fields
    assert res['sel_result']['value'] in ('Total', 'Partial', 'Not selective')
    assert res['sel_method']['value'] == 'Curves'
    assert res['sel_is_ka']['unit'] == 'kA' and res['sel_is_ka']['tooltip']
    # The device at the top has no upstream device: no result
    assert 'sel_result' not in net.model.base_elements[k['Q1']].res_fields


def test_search_goes_past_a_switch_without_curves():
    # B1 (2) - Q1 - K1 (contactor, no relay) - Q2: Q2 is checked against Q1
    net = Net()
    k = {}
    k['G1'] = net.add(new('element_grid', ref='G1'), 1)
    k['T1'] = net.add(new('element_transformer', ref='T1'), 1, 2)
    k['Q1'] = net.add(new('element_circuitbreaker', ref='Q1', type='LV breakers', subtype='MCCB',
                          prot_curve_type='Thermal Magnetic'), 2, 3)
    k['K1'] = net.add(new('element_contactor', ref='K1'), 3, 4)
    q2 = new('element_circuitbreaker', ref='Q2', type='LV breakers', subtype='MCB', prot_curve_type='C Curve')
    q2.set_text_field_value('In', 16)
    k['Q2'] = net.add(q2, 4, 5)
    k['X1'] = net.add(new('element_load', ref='X1'), 5)
    net.build()
    elements = net.model.base_elements
    assert getattr(elements[k['K1']], 'line_protection_model', None) is None
    for key in ('Q1', 'K1', 'Q2'):
        elements[k[key]].res_fields = {'vn_kv': fields.get_field_dict('float', 'Vn', 'kV', 0.415)}
    nodes = {gnode: {code: {'value': value} for code, value in (
        ('vn_kv', 0.415), ('ikss_ka_3ph_max', 6), ('ikss_ka_1ph_max', 5))} for gnode in (2, 3, 4, 5)}
    data = Selectivity(net.model, nodes, 50)
    assert data.result(k['Q2']).upstream == k['Q1']
    # The contactor itself does not clear a fault: no result
    assert data.result(k['K1']) is None


def test_line_let_through_from_the_upstream_device():
    # Q2 lets through 1e4 x (I/1 kA) A2s: 60,000 A2s at 6 kA (3ph), 48,000 at 4.8 kA (L-G)
    net, k, nodes = _radial_mcbs(down_block=block(charts=[
        {'in_a': [16], 'un_kv': [0.38, 0.415], 'i2t': [[1, 1e4], [10, 1e5]], 'ipk': []}]))
    data = LetThrough(net.model, nodes, 50)
    values = data.values(k['W2'])
    assert values['i2t_3ph'] == pytest.approx(60000)
    assert values['i2t_1ph'] == pytest.approx(48000)
    w2 = net.model.base_elements[k['W2']]
    rating = w2.fields['phase_sc_current_rating']['value']*1000
    assert values['k2s2_phase'] == pytest.approx(rating**2)
    # W1 is fed by Q1, a breaker without data: curves alone
    assert data.values(k['W1']) is None
    _write_results(net, nodes)
    assert w2.res_fields['i2t_lt_3ph']['value'] == pytest.approx(60000)
    assert w2.res_fields['k2s2_ph']['unit'] == 'A²s'


def test_rules_read_the_results():
    net, k, nodes = _radial_mcbs()
    _write_results(net, nodes)
    q2 = net.model.base_elements[k['Q2']]
    rules = {caption: rulescheck.electrical_rules[caption]
             for caption in (rulescheck.SELECTIVITY, rulescheck.PARTIAL_SELECTIVITY)}
    for value, failed in (('Total', set()), ('Partial', {rulescheck.PARTIAL_SELECTIVITY}),
                          ('Not selective', {rulescheck.SELECTIVITY})):
        q2.res_fields['sel_result']['value'] = value
        net.model.node_elements = {}
        _passed, fails, _not_checked = rulescheck.rules_check(AnalysisContext(net.model), {}, {}, rules)
        assert {caption for caption, keys in fails.items() if k['Q2'] in keys} == failed


class _Node:
    """Node element with analysis results only"""

    def __init__(self, results):
        self.code = 'element_display_node'
        self.fields = {}
        self.res_fields = {code: dict(value) for code, value in results.items()}


def _rules_on(net, nodes, captions):
    net.model.node_elements = {(0, gnode): _Node(results) for gnode, results in nodes.items()}
    rules = {caption: rulescheck.electrical_rules[caption] for caption in captions}
    return rulescheck.rules_check(AnalysisContext(net.model), {}, {}, rules)[:2]


@pytest.mark.parametrize('i2t_at_1ka, fails, xsec', [(None, False, None), (10, False, None), (3e4, True, 1.5)])
def test_line_rule_uses_the_let_through_of_a_limiting_device(i2t_at_1ka, fails, xsec):
    # Q2 (16 A, C curve) clears 6 kA in 10 ms; its let-through at 6 kA is
    # 6 x i2t_at_1ka against k2S2 of W2. The values stay below the
    # prospective I2t at 6 kA (360,000 A2s), so the limit to the prospective
    # value (addendum A1) does not change them; to fail, W2 is a 1.5 mm²
    # cable whose k2S2 is below that.
    down_block = None if i2t_at_1ka is None else block(charts=[
        {'in_a': [16], 'un_kv': None, 'i2t': [[1, i2t_at_1ka], [10, 10*i2t_at_1ka]], 'ipk': []}])
    net, k, nodes = _radial_mcbs(down_block, xsec)
    w2 = net.model.base_elements[k['W2']]
    w2.res_fields = {}
    caption = 'Line protection by upstream breaker'
    _passed, failed = _rules_on(net, nodes, [caption])
    assert (k['W2'] in failed.get(caption, set())) == fails
    if i2t_at_1ka is not None:
        k2s2 = (w2.fields['phase_sc_current_rating']['value']*1000)**2
        assert (6*i2t_at_1ka > k2s2) == fails


def test_bus_trunking_rule_uses_the_cut_off_peak():
    # Bus trunking with Ipk 10 kA after Q2; prospective peak 12 kA, cut-off 3.6 kA
    net, k, nodes = _radial_mcbs(block())
    bus = new('element_line_bus', ref='W3')
    bus.set_text_field_value('i_pk', 10)
    k['W3'] = net.add(bus, 5, 7)
    k['B3'] = net.add(new('element_busbar', ref='B3'), 7)
    net.build()
    nodes[7] = nodes[6]
    caption = 'Bus trunking peak withstand current > Peak fault current'
    _passed, failed = _rules_on(net, nodes, [caption])
    assert k['W3'] not in failed.get(caption, set())
    assert LetThrough(net.model, nodes, 50).values(k['W3'])['ip_cut'] == pytest.approx(3600)
    # Without data the prospective peak fails it
    net2, k2, nodes2 = _radial_mcbs()
    bus2 = new('element_line_bus', ref='W3')
    bus2.set_text_field_value('i_pk', 10)
    k2['W3'] = net2.add(bus2, 5, 7)
    net2.build()
    nodes2[7] = nodes2[6]
    _passed, failed = _rules_on(net2, nodes2, [caption])
    assert k2['W3'] in failed.get(caption, set())


@pytest.mark.parametrize('i2t_at_1ka, fails, xsec', [(10, False, None), (3e4, True, 1.5)])
def test_cpe_rule_uses_the_let_through_when_cleared_in_under_0_1_s(i2t_at_1ka, fails, xsec):
    # Largest L-G fault at the start of W2: 4.8 kA, cleared by Q2 in 10 ms.
    # The let-through stays below the prospective I2t at 4.8 kA (230,400
    # A2s); to fail, W2 has a 1.5 mm² CPE.
    net, k, nodes = _radial_mcbs(block(charts=[
        {'in_a': [16], 'un_kv': None, 'i2t': [[1, i2t_at_1ka], [10, 10*i2t_at_1ka]], 'ipk': []}]), xsec)
    w2 = net.model.base_elements[k['W2']]
    w2.res_fields = {}
    caption = rulescheck.CPE_MAX
    _passed, failed = _rules_on(net, nodes, [caption])
    assert (k['W2'] in failed.get(caption, set())) == fails
    k2s2_pe = (w2.fields['cpe_sc_current_rating']['value']*1000)**2
    assert LetThrough(net.model, nodes, 50).view(k['W2']).get('lt_i2t_pe') == pytest.approx(4.8*i2t_at_1ka)
    assert (4.8*i2t_at_1ka > k2s2_pe) == fails


def test_coordination_view_marks_is():
    from gelectrical.model import coordination
    net, k, nodes = _radial_mcbs()
    _write_results(net, nodes)
    q1, q2 = net.model.base_elements[k['Q1']], net.model.base_elements[k['Q2']]
    graphs = coordination.coordination_dataset([q1, q2], 5, 50, voltages=[0.415, 0.415])
    marks = [item for item in graphs['line']['items'] if item['role'] == coordination.ROLE_SELECTIVITY]
    assert len(marks) == 1 and marks[0]['element'] == 1
    is_ka = q2.res_fields['sel_is_ka']['value']
    assert marks[0]['model']['xval'] == [pytest.approx(is_ka*1000)]*2
    assert marks[0]['model']['title'].startswith('Is (Q2) = ')
    assert not [item for item in graphs.get('ground', {}).get('items', [])
                if item['role'] == coordination.ROLE_SELECTIVITY]


def test_let_through_graphs_of_the_coordination_view():
    from gelectrical.model import coordination
    net, k, nodes = _radial_mcbs(down_block=block())
    elements = net.model.base_elements
    q1, q2, w2 = elements[k['Q1']], elements[k['Q2']], elements[k['W2']]
    graphs = coordination.coordination_dataset([q1, q2, w2], 5, 50, voltages=[0.415]*3)
    energy, peak = graphs['energy'], graphs['peak']
    assert energy['axes']['y']['unit'] == 'A²s' and peak['axes']['y']['label'] == 'Cut-off peak'

    def by_role(graph, role):
        return [item for item in graph['items'] if item['role'] == role]

    # Q2's chart: points in kA prospective drawn in A, I²t in A²s, peaks in A
    curve = by_role(energy, coordination.ROLE_LET_THROUGH)
    assert len(curve) == 1 and curve[0]['element'] == 1
    assert curve[0]['model']['xval'] == [1000, 10000] and curve[0]['model']['yval'] == [1e4, 1e5]
    curve = by_role(peak, coordination.ROLE_LET_THROUGH)
    assert curve[0]['model']['xval'] == [1000, 3000, 6000]
    assert curve[0]['model']['yval'] == [pytest.approx(1200), pytest.approx(2600), pytest.approx(3600)]
    # W2: k²S² of the phase conductors (and of the PE conductor if it has one)
    rating = w2.fields['phase_sc_current_rating']['value']*1000
    levels = by_role(energy, coordination.ROLE_WITHSTAND)
    assert levels[0]['element'] == 2 and levels[0]['model']['yval'] == [pytest.approx(rating**2)]*2
    assert levels[0]['model']['title'].startswith('k²S² phase W2 = ') and levels[0]['symbol'] == 'k²S² W2'
    # The protective conductor has a role of its own, so that each can be switched off
    assert len(levels) == 1
    assert [item['symbol'] for item in by_role(energy, coordination.ROLE_WITHSTAND_PE)] in ([], ['k²S² PE W2'])
    # Q1 and Q2 have instantaneous trips: the peak at which they act, √2 x Ii min
    thresholds = by_role(peak, coordination.ROLE_PEAK_THRESHOLD)
    assert [item['element'] for item in thresholds] == [0, 1]
    pickup = selectivity.instantaneous_pickup(Device(q2.line_protection_model, None, False, 0))
    assert thresholds[1]['model']['yval'] == [pytest.approx(math.sqrt(2)*pickup)]*2


def test_let_through_graph_values_are_referred_to_the_graph_voltage():
    from gelectrical.model import coordination
    net, k, nodes = _radial_mcbs(down_block=block())
    q2 = net.model.base_elements[k['Q2']]
    items = coordination.let_through_items(q2, 0.415, 0.5, 50)
    curve = items['energy'][0][1]
    assert curve['xval'] == [500, 5000] and curve['yval'] == [2500, 25000]
    curve = items['peak'][0][1]
    assert curve['xval'][0] == 500 and curve['yval'][0] == pytest.approx(600)


def test_generic_gg_fuse_shows_its_pre_arcing_i2t():
    from gelectrical.model import coordination
    fuse = new('element_fuse', ref='F1')
    fuse.set_text_field_value('In', 63)
    fuse.calculate_parameters()
    items = coordination.let_through_items(fuse, 0.415, 1, 50)
    levels = [model for role, model, symbol in items['energy'] if role == coordination.ROLE_PREARC and symbol == 'Arc I²t F1']
    assert levels and levels[0]['yval'] == [9000, 9000]
    assert levels[0]['title'] == 'Pre-arcing I²t F1 = 9,000 A²s'
    # A fuse has no instantaneous release
    assert not items['peak']


def _fuse_with_cutoff_chart_only():
    """100 A fuse whose data gives no pre-arcing I²t, so it is derived from
    the cut-off chart"""
    fuse = new('element_fuse', ref='F1')
    fuse.set_text_field_value('In', 100)
    fuse.calculate_parameters()
    curve = copy.deepcopy(fuse.fields['pcurve_l']['value'])
    curve['let_through'] = block(charts=[{'in_a': [100], 'un_kv': None, 'ipk': [[2, 4], [80, 20]]}])
    fuse.fields['pcurve_l']['value'] = curve
    return fuse


@pytest.mark.parametrize('hz', [50, 60])
def test_derived_pre_arcing_i2t_is_shown_at_the_grid_frequency(hz):
    """The let-through graph and the curve dialog show the value that the
    selectivity check uses, also at 60 Hz (backlog C74)"""
    from gelectrical.model import coordination
    fuse = _fuse_with_cutoff_chart_only()
    used = device_sc_data(fuse, 0.415, hz).i2t_prearc
    # At 60 Hz the derived value is 5/6 of that at 50 Hz
    assert used == pytest.approx(device_sc_data(fuse, 0.415, 50).i2t_prearc*50/hz, rel=0.01)

    def level(items):
        return [item['model']['yval'][0] for item in items if item['role'] == coordination.ROLE_PREARC]

    # The settings of a project reach the graph
    project = type('Project', (), {'get_project_fields': lambda self, page: {
        'Rules Check': {'max_disc_time': {'value': 5}}, 'Simulation': {'grid_frequency': {'value': hz}}}[page]})()
    graphs = coordination.project_dataset(project, [fuse], voltages=[0.415])
    assert level(graphs['energy']['items']) == [used]
    # The curve dialog: the row and the graph
    view = coordination.let_through_view(fuse, 0.415, hz)
    assert level(view['graphs']['energy']['items']) == [used]
    row = next(row for row in view['rows'] if row['label'] == 'Pre-arcing I²t')
    assert row['value'].startswith(coordination._format_si(used, 'A²s'))


# Library curve files

def _curve_files():
    import glob
    import os
    root = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
                        'gelectrical', 'database')
    return sorted(glob.glob(os.path.join(root, '*', '*.json')))


def test_every_library_let_through_block_is_valid():
    import json
    found = 0
    for path in _curve_files():
        with open(path, encoding='utf-8') as fp:
            data = json.load(fp)
        if isinstance(data, dict) and 'let_through' in data:
            found += 1
            assert validate_let_through(data['let_through']) == [], path
            assert fields.validate_protection_data_struct(data, 'pcurve_l'), path
    assert found >= 6  # the generic MCB energy class files


@pytest.mark.parametrize('name, curve, i2t_at_6ka', [('mcb_b_class3', 'B Curve', 35000), ('mcb_c_class2', 'C Curve', None)])
def test_generic_mcb_class_files_have_the_generic_curves(name, curve, i2t_at_6ka):
    import json
    import os
    path = next(p for p in _curve_files() if os.path.basename(p) == name + '.json')
    with open(path, encoding='utf-8') as fp:
        data = json.load(fp)
    generic = new('element_circuitbreaker', ref='Q1', type='LV breakers', subtype='MCB', prot_curve_type=curve)
    generic.set_text_field_value('In', 16)
    library = new('element_circuitbreaker', ref='Q1', type='LV breakers', subtype='MCB', prot_curve_type=curve)
    library.set_text_field_value('In', 16)
    library.fields['custom']['value'] = True
    library.fields['pcurve_l']['value'] = data
    library.calculate_parameters()
    import numpy as np
    assert np.allclose(np.array(library.line_protection_model.polygon.exterior.coords),
                       np.array(generic.line_protection_model.polygon.exterior.coords))
    # Class 3 (BEAMA guide 3.4.9): 35,000 A2s for 16 A at Icn 6 kA; class 2
    # holds placeholders, so no value until the limits are entered
    library.fields['Isc']['value'] = 6
    sc = device_sc_data(library, 0.415, 50)
    assert sc is not None and sc.chart is not None and sc.i2t(6) == i2t_at_6ka


def _class_mcb(curve, energy_class, in_a, icn_ka):
    import json
    import os
    name = 'mcb_%s_class%d' % (curve[0].lower(), energy_class)
    path = next(p for p in _curve_files() if os.path.basename(p) == name + '.json')
    with open(path, encoding='utf-8') as fp:
        data = json.load(fp)
    mcb = new('element_circuitbreaker', ref='Q1', type='LV breakers', subtype='MCB', prot_curve_type=curve)
    mcb.set_text_field_value('In', in_a)
    mcb.fields['custom']['value'] = True
    mcb.fields['pcurve_l']['value'] = data
    mcb.fields['Isc']['value'] = icn_ka
    mcb.calculate_parameters()
    return mcb


@pytest.mark.parametrize('curve, in_a, icn_ka, value', [
    # One value per (Icn row, rated current band), as given by the owner
    ('B Curve', 10, 3, 15000), ('B Curve', 25, 4.5, 32000), ('B Curve', 40, 6, 54000), ('B Curve', 63, 10, 135000),
    ('C Curve', 16, 3, 17000), ('C Curve', 32, 4.5, 37000), ('C Curve', 40, 6, 63000), ('C Curve', 50, 10, 145000)])
def test_mcb_energy_class_3_uses_the_row_of_its_own_icn(curve, in_a, icn_ka, value):
    sc = device_sc_data(_class_mcb(curve, 3, in_a, icn_ka), 0.415, 50)
    assert sc.i2t_source == 'class'
    # Flat up to Icn, nothing above it
    assert sc.i2t(icn_ka/2) == value and sc.i2t(icn_ka) == value
    assert sc.i2t(icn_ka*1.01) is None
    # Limited to the prospective I2t (Ik2 x 0.01 s without a DC part) where that is lower
    assert sc.i2t_limited(1, kappa=1) == pytest.approx(min(value, 1e4))


def test_mcb_energy_class_has_no_value_between_rows_or_for_class_1():
    # Icn 8 kA is not a row of the table: no interpolation between rows
    assert not device_sc_data(_class_mcb('B Curve', 3, 16, 8), 0.415, 50).has_i2t
    # Class 1 states no limit
    sc = device_sc_data(_class_mcb('C Curve', 1, 16, 6), 0.415, 50)
    assert sc is None or not sc.has_i2t


def test_library_mcbs_of_class_3_carry_the_class_limits():
    for category, item, value in (('MCB - L&T', '16A, C Curve', 80000), ('MCB - Legrand DX3', '32A, B Curve', 90000)):
        mcb = _library_pick('element_circuitbreaker', category, item)
        assert mcb.fields['Isc']['value'] == 10
        sc = device_sc_data(mcb, 0.415, 50)
        assert sc.i2t_source == 'class' and sc.i2t(10) == value


def _library_pick(code, category, item):
    """An element set to a library item, as the database dialog does it"""
    from gelectrical.core.database import load_database, validate_database_item
    element = new(code, ref='Q1')
    data = load_database(element.database_path)
    values = validate_database_item(element.fields, data[category][item], element.database_path)
    for key, value in values.items():
        element.fields[key]['value'] = value
    element.calculate_parameters()
    return element


def test_library_nsx_breaker_carries_the_catalogue_let_through():
    cb = _library_pick('element_circuitbreaker', 'MCCB - Schneider NSX', '100A, TM-D')
    sc = device_sc_data(cb, 0.415, 50)
    # Catalogue page H-22, NSX250 curve at 25 kA: 6.95e5 A2s, 15.9 kA peak
    assert sc.i2t(25) == pytest.approx(6.95e5)
    assert sc.ipk(25) == pytest.approx(15.9)


@pytest.mark.parametrize('category, item, prearc, operating', [
    # L&T: IS 13703 (Part 2/Sec 2) Table H; Schneider: IEC 60269-1 Table 6
    ('gG fuse - L&T HF', '25A, gG, HF', 1210, True),
    ('gG fuse - L&T HN', '100A, gG, HN', 21200, True),
    ('gG fuse - Schneider NH', '100A, gG, NH', 27000, False),
    ('gG fuse - Schneider NH', '1250A, gG, NH', 13.7e6, False),
])
def test_library_gg_fuses_carry_the_minimum_pre_arcing_i2t(category, item, prearc, operating):
    fuse = _library_pick('element_fuse', category, item)
    sc = device_sc_data(fuse, 0.415, 50)
    assert sc.i2t_prearc == pytest.approx(prearc)
    assert sc.has_i2t == operating


def test_library_fuses_outside_table_6_have_no_pre_arcing_i2t():
    # aM fuses are not covered by IEC 60269-1 Table 6 (and the Schneider
    # catalogue gives no cut-off chart)
    fuse = _library_pick('element_fuse', 'aM fuse - Schneider NH', '100A, aM, NH')
    sc = device_sc_data(fuse, 0.415, 50)
    assert sc is None or (sc.i2t_prearc is None and not sc.has_i2t and not sc.has_ipk)
    # Table 6 starts at 16 A: a 10 A L&T fuse has its cut-off line only
    # ... but IS 13703-2-2 Table H covers it (addendum A4): 67.6 A2s minimum
    # pre-arcing, 640 A2s maximum operating I2t
    fuse = _library_pick('element_fuse', 'gG fuse - L&T HF', '10A, gG, HF')
    sc = device_sc_data(fuse, 0.415, 50)
    assert sc.prearc_source == 'chart' and sc.i2t_prearc == pytest.approx(67.6)
    assert sc.i2t_source == 'operating' and sc.i2t(10) == pytest.approx(640)
    assert sc.ipk(79.4) == pytest.approx(2.77)


@pytest.mark.parametrize('category, item, ipk_start, ipk_end', [
    # L&T catalogue page 10 (HF) and 11 (HN): two 63 A fuses, two lines
    ('gG fuse - L&T HF', '63A, gG, HF', [0.6, 1.47], [80.6, 7.31]),
    ('gG fuse - L&T HN', '63A, gG, HN', [1.33, 3.04], [100, 10.7]),
    ('gG fuse - L&T HN', '400A, gG, HN', [7.98, 17.5], [100, 41.8]),
])
def test_library_lnt_fuses_carry_the_catalogue_cut_off_lines(category, item, ipk_start, ipk_end):
    fuse = _library_pick('element_fuse', category, item)
    sc = device_sc_data(fuse, 0.415, 50)
    assert sc.ipk(ipk_start[0]) == pytest.approx(ipk_start[1])
    assert sc.ipk(ipk_end[0]) == pytest.approx(ipk_end[1])
    # A straight line on log-log axes between the two ends
    mid = math.sqrt(ipk_start[0]*ipk_end[0])
    assert sc.ipk(mid) == pytest.approx(math.sqrt(ipk_start[1]*ipk_end[1]))
    # Below the start the fuse does not cut off: no value
    assert sc.ipk(ipk_start[0]*0.9) is None


@pytest.mark.parametrize('category, item, icw', [
    # L&T C-Power page 6: Icw (1 s) equals Icu for every version
    ('ACB - L&T CPOWER', '800A, TM, DN1', 50),
    ('ACB - L&T CPOWER', '2500A, MP, SR18G', 60),
    ('ACB - L&T CPOWER', '3200A, TM, DN1', 75),
    ('ACB - L&T CPOWER', '6300A, MP, SR18G', 95),
    # Legrand DMX3: 50 kA versions of the DMX3 2500/4000, 100 kA DMX3 6300
    ('ACB - Legrand DMX3', '1000A, MP4, DMX3 2500', 50),
    ('ACB - Legrand DMX3', '6300A, MP4, DMX3 6300', 100),
])
def test_library_acbs_carry_their_icw(category, item, icw):
    cb = _library_pick('element_circuitbreaker', category, item)
    sc = device_sc_data(cb, 0.415, 50)
    assert sc.icw_ka == icw and sc.icw_t_s == 1
    assert not sc.has_i2t and not sc.has_ipk


@pytest.mark.parametrize('item, i2t_at_50, ipk_at_50, icw', [
    # Legrand DPX3 electronic sheets, 415 V charts: one curve per rating group
    ('100A, MP-Sg, DPX3 250', 1.14e6, 21.4, None),
    ('250A, MP-Sg, DPX3 250', 2.0e6, 28.2, None),
    ('400A, MP-Sg, DPX3 630', 4.53e6, 43.0, None),
    ('800A, MP-Sg, DPX3 1600', 1.25e7, 59.9, 10),
    ('1250A, MP-Sg, DPX3 1600', 1.55e7, 71.8, 15),
    ('1600A, MP-Sg, DPX3 1600', 2.02e7, 77.3, 20),
])
def test_library_legrand_dpx3_electronic_carry_their_charts(item, i2t_at_50, ipk_at_50, icw):
    cb = _library_pick('element_circuitbreaker', 'MCCB - Legrand DPX3', item)
    sc = device_sc_data(cb, 0.415, 50)
    assert sc.i2t(50) == pytest.approx(i2t_at_50)
    assert sc.ipk(50) == pytest.approx(ipk_at_50)
    assert sc.icw_ka == icw
    if icw is not None:
        assert sc.icw_t_s == 0.5
    # The 630 frame does not limit below 5 kA: no value there
    if 'DPX3 630' in item:
        assert sc.i2t(4) is None and sc.ipk(4) is None


@pytest.mark.parametrize('item, ii_a', [
    # Technical sheets F01959EN/04 page 19 and F01964EN/02 pages 4 to 6 and 19. The value belongs to
    # the frame: a 250 A breaker of the 630 frame has 5 kA, a 630 A breaker of the 1600 frame 15 kA
    ('250A, MP-Sg, DPX3 630', 5000),
    ('630A, MP-Sg, DPX3 630', 5000),
    ('500A, MP-Sg, DPX3 1600', 15000),
    ('630A, MP-Sg, DPX3 1600', 15000),
    ('800A, MP-Sg, DPX3 1600', 15000),
    ('1000A, MP-Sg, DPX3 1600', 15000),
    ('1250A, MP-Sg, DPX3 1600', 15000),
    ('1600A, MP-Sg, DPX3 1600', 20000),
])
def test_library_legrand_dpx3_electronic_have_the_instantaneous_trip_of_their_frame(item, ii_a):
    cb = _library_pick('element_circuitbreaker', 'MCCB - Legrand DPX3', item)
    cb.fields['pcurve_l']['value']['parameters']['t_m'][2] = 0.3
    cb.calculate_parameters()
    curves = cb.line_protection_model
    # Ii has a tolerance of 20 %: the delay holds below 0.8 Ii, and the trip is instantaneous above 1.2 Ii
    assert curve_clearing_time(curves, 1.19 * ii_a) > 0.3
    assert curve_clearing_time(curves, 1.21 * ii_a) <= 0.01
    vertical = [i_a for i_a, t_s in curves.linestring_lower.coords if t_s < 0.05]
    assert min(vertical) == pytest.approx(0.8 * ii_a, rel=1e-3)


@pytest.mark.parametrize('item, i_a', [
    # A current between Isd and Ii with Ir = In and Isd = 6 Ir
    ('100A, MP-Sg, DPX3 250', 2000), ('400A, MP-Sg, DPX3 630', 3500), ('630A, MP-Sg, DPX3 1600', 10000)])
def test_library_legrand_dpx3_electronic_take_up_to_70_ms_at_the_delay_setting_0(item, i_a):
    """The sheets draw the setting 0 at 0.07 s: F01362EN/07 pages 12 and 13, F01959EN/04 pages 18 and 19,
    F01964EN/02 page 19. This is used as the longest time, with the 20 % of the other settings. No
    sheet states a shortest time, so the lower curve has no delay and gives no selectivity"""
    cb = _library_pick('element_circuitbreaker', 'MCCB - Legrand DPX3', item)
    cb.fields['pcurve_l']['value']['parameters']['t_m'][2] = 0
    cb.calculate_parameters()
    assert cb.line_protection_model.get_time(i_a) == pytest.approx((0.001, 0.07*1.2))
    # Above Ii the trip stays instantaneous
    assert curve_clearing_time(cb.line_protection_model, 26000) <= 0.01
    # Above a miniature circuit breaker, Is ends where the breaker can trip first: at 0.9 Isd
    limit = selectivity_limit(Device(model(*MCB_C16), isc_a=36000), Device(cb.line_protection_model), 30000)
    assert limit.is_a == pytest.approx(0.9*6*cb.fields['In']['value'], rel=1e-3)


def test_library_legrand_dpx3_electronic_delay_setting_0_with_i2t():
    """With I²t on, the sheets draw a sloping line of 0.07 s at 12 x Ir"""
    cb = _library_pick('element_circuitbreaker', 'MCCB - Legrand DPX3', '630A, MP-Sg, DPX3 1600')
    parameters = cb.fields['pcurve_l']['value']['parameters']
    parameters['t_m'][2] = 0
    parameters['i2t_on'][2] = True
    cb.calculate_parameters()
    at_8_ir = 0.07*(12/8)**2
    assert cb.line_protection_model.get_time(8*630) == pytest.approx((0.001, 1.2*at_8_ir), rel=0.01)
    assert cb.line_protection_model.get_time(11000) == pytest.approx((0.001, 0.07*1.2))


def test_library_legrand_dpx3_charts_apply_at_400_v_but_not_at_690_v():
    cb = _library_pick('element_circuitbreaker', 'MCCB - Legrand DPX3', '630A, MP-Sg, DPX3 630')
    assert device_sc_data(cb, 0.4, 50).ipk(50) == pytest.approx(43.0)
    sc = device_sc_data(cb, 0.69, 50)
    assert sc is None or (not sc.has_i2t and not sc.has_ipk)


def test_am_operating_i2t_of_iec_60269_2_table_c():
    from gelectrical.elementmodel.switch import am_operating_i2t
    assert am_operating_i2t(100, 0.23) == 18*100**2
    assert am_operating_i2t(100, 0.4) == 18*100**2      # 1996 corrigendum: Un <= 400 V
    assert am_operating_i2t(100, 0.415) == 24*100**2
    assert am_operating_i2t(100, 0.5) == 24*100**2
    assert am_operating_i2t(100, 0.69) == 35*100**2
    assert am_operating_i2t(100, 1.0) is None


@pytest.mark.parametrize('un_kv, k', [(0.4, 18), (0.415, 24), (0.69, 35)])
def test_generic_am_fuse_curve_takes_k_by_rated_voltage(un_kv, k):
    # Backlog C55: the 0.01 s point of the upper curve is sqrt(K x In2 / 0.01)
    # with K from IEC 60269-2 Table C for the fuse's rated voltage
    fuse = new('element_fuse', ref='F1')
    fuse.set_text_field_value('subtype', 'aM')
    fuse.set_text_field_value('prot_curve_type', 'aM IEC')
    fuse.set_text_field_value('In', 100)
    fuse.set_text_field_value('Un', un_kv)
    _parameters, curves = fuse.get_line_protection_model()
    point = [row for row in curves['curve_u'] if row[2] == 0.01][0]
    assert point[1] == pytest.approx(math.sqrt(k*100**2/0.01))


def test_generic_am_fuse_gives_its_maximum_operating_i2t():
    fuse = new('element_fuse', ref='F1')
    fuse.set_text_field_value('subtype', 'aM')
    fuse.set_text_field_value('prot_curve_type', 'aM IEC')
    fuse.set_text_field_value('In', 100)
    sc = device_sc_data(fuse, 0.415, 50)
    # 415 V: 24 x In2 = 240,000 A2s, from sqrt(240,000 / 0.01) = 4.90 kA
    # up to the breaking capacity (50 kA)
    assert sc.i2t(10) == pytest.approx(240000)
    assert sc.i2t(50) == pytest.approx(240000)
    assert sc.i2t(4.8) is None
    assert sc.i2t_prearc is None and not sc.has_ipk


def test_library_tools_are_up_to_date():
    import subprocess, sys
    for tool in ('let_through_schneider.py', 'let_through_gg_fuses.py', 'let_through_acb.py',
                 'let_through_legrand.py', 'let_through_mcb_class.py'):
        path = os.path.join(os.path.dirname(__file__), '..', '..', 'tools', 'standards', tool)
        result = subprocess.run([sys.executable, path, '--check'], capture_output=True, text=True)
        assert result.returncode == 0, result.stdout


# ADR 0059 addendum (2026-12-21)

# A1: prospective values and the limit to them

@pytest.mark.parametrize('i_ka, n', [(1, 1.41), (1.5, 1.41), (3, 1.42), (4.5, 1.47), (5, 1.5), (10, 1.7),
                                     (15, 2.0), (25, 2.1), (60, 2.2)])
def test_n_factor_by_fault_current(i_ka, n):
    from gelectrical.model.shortcircuitdata import n_factor, prospective_peak_ka
    assert n_factor(i_ka) == n
    # n is the peak divided by the rms value: 10 kA at cos phi 0.5 has a peak of 17 kA
    assert prospective_peak_ka(i_ka) == pytest.approx(n*i_ka)
    # kappa of the node result replaces n
    assert prospective_peak_ka(i_ka, kappa=1.8) == pytest.approx(1.8*math.sqrt(2)*i_ka)


def test_let_through_is_limited_to_the_prospective_values():
    from gelectrical.model.shortcircuitdata import prospective_i2t
    sc = ShortCircuitData(block(charts=[{'in_a': [16], 'un_kv': None, 'i2t': [[1, 1e5], [10, 1e6]],
                                         'ipk': [[1, 5], [10, 50]]}]), 16, 0.415)
    # I2t at 1 kA: Ik2 x 0.01 s = 10,000 A2s, below the chart's 100,000
    assert prospective_i2t(1, 1, 50) == pytest.approx(1e4)
    assert sc.i2t(1) == pytest.approx(1e5) and sc.i2t_limited(1, kappa=1) == pytest.approx(1e4)
    # With a DC part more, by hand for kappa 1.5: 1 - 0.5^2 = 0.75, 0.75/(100 x ln 2) = 0.01082 s.
    # Without a known kappa the largest DC part there can be, 0.02 s
    assert sc.i2t_limited(1, kappa=1.5) == pytest.approx(1e6*0.02082, rel=1e-3)
    assert sc.i2t_limited(1) == pytest.approx(3e4)
    # Peak at 1 kA: kappa x sqrt 2 x Ik, without a known kappa the largest there can be
    assert sc.ipk_limited(1) == pytest.approx(2*math.sqrt(2))
    assert sc.ipk_limited(1, kappa=1.8) == pytest.approx(1.8*math.sqrt(2))
    # A chart below the prospective values is used as it is
    sc = ShortCircuitData(block(), 16, 0.415)
    assert sc.i2t_limited(6) == pytest.approx(sc.i2t(6)) and sc.ipk_limited(6) == pytest.approx(sc.ipk(6))


def test_kappa_of_the_node_result():
    # kappa = ip / (sqrt 2 x I"k3): the nodes of _radial_mcbs have ip = 2 x Ik
    net, k, nodes = _radial_mcbs()
    assert largest(node.kappa for node in node_faults(nodes, {4, 5})) == pytest.approx(2/math.sqrt(2))
    assert largest(node.kappa for node in node_faults(nodes, {99})) is None
    # Above Ii the prospective peak is above sqrt 2 x Ii (kappa >= 1), so the
    # limit never moves Is of the peak method: only a cut-off chart does
    sc = ShortCircuitData(block(charts=[{'in_a': [16], 'un_kv': None, 'ipk': [[1, 2.5], [10, 25]]}]), 16, 0.415)
    result = selectivity_limit(Device(model(*MCB_C16), sc, isc_a=10000), Device(model(*MCCB_250)), 6000, kappa=1.02)
    assert result.method == 'Curves' and result.is_a == pytest.approx(2000, rel=0.01)


def test_prospective_reference_lines_on_the_let_through_graphs():
    from gelectrical.model import coordination
    items = coordination.prospective_items()
    energy, peak = items['energy'], items['peak']
    assert energy['yval'][0] == pytest.approx(energy['xval'][0]**2*0.03)
    assert energy['yval'][-1] == pytest.approx(energy['xval'][-1]**2*0.03)
    # A step at each change of n, rising throughout
    assert all(b >= a for a, b in zip(peak['xval'], peak['xval'][1:]))
    assert all(b > a for a, b in zip(peak['yval'], peak['yval'][1:]))
    assert peak['yval'][-1] == pytest.approx(2.2*peak['xval'][-1])


def test_prospective_peak_line_uses_the_current_at_the_device():
    # Two devices at 415 V drawn at 11 kV: n is that of the fault at 415 V.
    # 25 kA has n = 2.1, so its peak is 52.5 kA; both are drawn x 0.415/11.
    from gelectrical.model import coordination
    net, k, nodes = _radial_mcbs(down_block=block())
    q1, q2 = net.model.base_elements[k['Q1']], net.model.base_elements[k['Q2']]

    def lines(voltages):
        graph = coordination.coordination_dataset([q1, q2], 5, 50, voltages=voltages)['peak']
        return [item['model'] for item in graph['items'] if item['role'] == coordination.ROLE_PROSPECTIVE]

    both = lines([11, 0.415])
    assert [line['title'][-9:] for line in both] == [' at 11 kV', '0.415 kV'.rjust(9)]
    scale = 0.415/11
    lv = both[1]
    drawn = np.exp(np.interp(math.log(25000*scale), np.log(lv['xval']), np.log(lv['yval'])))
    assert drawn == pytest.approx(2.1*25000*scale)
    # At one voltage there is one line, the same as before
    assert lines([0.415, 0.415]) == [coordination.prospective_items()['peak']]


# A5: pre-arcing I2t derived from the cut-off chart

def test_derived_pre_arcing_i2t_of_a_point_at_2_ms():
    from gelectrical.model.shortcircuitdata import derived_prearc_i2t
    # A cut-off of 8.31 kA at 10 kA prospective (50 Hz) is reached 2 ms after
    # the fault starts: I2t = 2 Ips2 (ts/2 - sin(2 w ts)/(4 w)) = 48,600 A2s
    w = 2*math.pi*50
    ic = math.sqrt(2)*10*math.sin(w*0.002)
    expected = 2*1e4**2*(0.001 - math.sin(2*w*0.002)/(4*w))
    assert expected == pytest.approx(48620, rel=0.001)
    assert derived_prearc_i2t([[10, ic]], 50) == pytest.approx(expected)
    # Below 1 ms the sine rise is not used (at 50 Hz a cut-off below the
    # prospective peak is reached within 5 ms, a quarter period)
    assert derived_prearc_i2t([[10, math.sqrt(2)*10*math.sin(w*0.0005)]], 50) is None
    # At or above the prospective peak there is no cut-off
    assert derived_prearc_i2t([[10, 15]], 50) is None


def test_derived_pre_arcing_i2t_is_the_lowest_value_from_1_to_5_ms():
    from gelectrical.model.shortcircuitdata import _annex_c, derived_prearc_i2t, log_interpolate
    points = [[0.6, 1.47], [80.6, 7.31]]  # L&T HF 63 A cut-off line
    value = derived_prearc_i2t(points, 50)
    w = 2*math.pi*50
    # Every chart current with ts in 1 to 5 ms gives at least that value
    samples = [0.6*(80.6/0.6)**(k/2000) for k in range(2001)]
    cutoffs = [(i, log_interpolate(points, i)) for i in samples]
    found = [r for r in (_annex_c(i, ic, w) for i, ic in cutoffs if ic is not None) if r]
    valid = [i2t for ts, i2t in found if 1e-3 <= ts <= 5e-3]
    assert valid and value <= min(valid)*(1 + 1e-6) and value >= min(valid)*0.99


def test_derived_pre_arcing_i2t_is_marked_and_used_only_without_other_data():
    sc = ShortCircuitData(block(charts=[{'in_a': [100], 'un_kv': None, 'ipk': [[10, 8.31]]}]), 100, 0.415,
                          fuse=True)
    assert sc.prearc_source == 'derived' and sc.i2t_prearc == pytest.approx(48620, rel=0.002)
    # Not for a breaker, and not where the maker gives a value
    assert ShortCircuitData(block(charts=[{'in_a': [100], 'un_kv': None, 'ipk': [[10, 8.31]]}]),
                            100, 0.415).i2t_prearc is None
    sc = ShortCircuitData(block(charts=[{'in_a': [100], 'un_kv': None, 'ipk': [[10, 8.31]], 'i2t_prearc': 9000}]),
                          100, 0.415, fuse=True)
    assert sc.prearc_source == 'chart' and sc.i2t_prearc == 9000


def test_selectivity_names_a_derived_pre_arcing_i2t():
    fuse = model([(400, 3600), (2000, 1), (6000, 0.01), (100000, 0.004)],
                 [(250, 3600), (1000, 1), (3000, 0.01), (100000, 0.001)])
    fuse_sc = ShortCircuitData(block(charts=[{'in_a': [100], 'un_kv': None, 'ipk': [[10, 8.31]]}]), 100, 0.415,
                               fuse=True)
    sc = ShortCircuitData(block(), 16, 0.415)
    result = selectivity_limit(Device(model(*MCB_C16), sc, isc_a=10000), Device(fuse, fuse_sc, fuse=True), 8000)
    assert result.method == 'Energy, pre-arcing I²t derived from the cut-off chart'


# A3, A4, A6: operating I2t of fuses and fuse under fuse

@pytest.mark.parametrize('category, item, prearc, operating', [
    # IS 13703 (Part 2/Sec 2) Section I Table H, gG
    ('gG fuse - L&T HF', '32A, gG, HF', 2500, 5750),
    ('gG fuse - L&T HN', '100A, gG, HN', 21200, 64000),
    ('gG fuse - L&T HN', '800A, gG, HN', 2700000, 10000000)])
def test_lnt_fuses_carry_table_h_i2t(category, item, prearc, operating):
    fuse = _library_pick('element_fuse', category, item)
    block = fuse.fields['pcurve_l']['value']['let_through']
    assert 'IS 13703' in block['source'] and 'Table H' in block['source']
    sc = device_sc_data(fuse, 0.415, 50)
    assert sc.i2t_prearc == prearc and sc.i2t_source == 'operating'
    # Constant over the current-limiting range: from the start of the
    # cut-off chart up to the breaking capacity
    start = sc.chart['ipk'][0][0]
    assert sc.i2t(start) == operating and sc.i2t(sc.icn_ka) == operating
    assert sc.i2t(start*0.9) is None and sc.i2t(sc.icn_ka*1.01) is None


def test_operating_i2t_is_a_generic_chart_value():
    # Any device with the scalar lets it through; an I2t chart comes first
    lt = block(charts=[{'in_a': [32], 'un_kv': None, 'i2t_operating': 2000}])
    sc = ShortCircuitData(lt, 32, 0.415, icn_ka=80)
    # Without a cut-off chart the range starts where Ik2 x 0.01 s = 2,000 A2s
    assert sc.i2t_source == 'operating' and sc.i2t(50) == 2000 and sc.i2t(81) is None
    assert sc.i2t(0.4) is None and sc.i2t(0.45) == 2000
    # The breaking capacity bounds the range: without it, no value
    assert ShortCircuitData(lt, 32, 0.415).i2t_source is None
    lt['charts'][0]['i2t'] = [[1, 900], [80, 1500]]
    assert ShortCircuitData(lt, 32, 0.415, icn_ka=80).i2t_source == 'chart'
    assert validate_let_through(block(charts=[{'in_a': [32], 'i2t_operating': -1}]))


def _fuse_pair(operating):
    upper = model([(400, 3600), (2000, 1), (6000, 0.01), (100000, 0.004)],
                  [(250, 3600), (1000, 1), (3000, 0.01), (100000, 0.001)])
    upper_sc = ShortCircuitData(block(charts=[{'in_a': [100], 'un_kv': None, 'i2t_prearc': 50000}]), 100, 0.415,
                                fuse=True)
    chart = {'in_a': [16], 'un_kv': None}
    if operating is not None:
        chart['i2t_operating'] = operating
    lower_sc = ShortCircuitData(block(charts=[chart]), 16, 0.415, icn_ka=50, fuse=True)
    lower = Device(model(*MCB_C16), lower_sc, fuse=True, isc_a=50000)
    return selectivity_limit(lower, Device(upper, upper_sc, fuse=True), 20000)


def test_fuse_under_fuse_compares_operating_with_pre_arcing_i2t():
    # Lower fuse: operating I2t 20,000 A2s below the upper fuse's pre-arcing
    # 50,000 A2s up to its breaking capacity: total
    result = _fuse_pair(20000)
    assert result.method == 'Energy' and result.result == 'Total'
    # 60,000 A2s: above the pre-arcing I2t once the prospective I2t passes
    # 50,000 A2s (Ik = 2.24 kA), below the overlap of the curves: curves
    result = _fuse_pair(60000)
    assert result.method == 'Curves' and result.result == 'Partial'


def test_no_operating_i2t_is_estimated():
    # No operating I2t in the data: the curves alone
    result = _fuse_pair(None)
    assert result.method == 'Curves'
    # The Schneider gG fuses carry the Table 6 pre-arcing I2t only
    fuse = _library_pick('element_fuse', 'gG fuse - Schneider NH', '100A, gG, NH')
    sc = device_sc_data(fuse, 0.415, 50)
    assert sc.i2t_prearc == 27000 and not sc.has_i2t


# A2: Ik max and Ik min of each device

class _Earthing:
    """Earthing model with node systems only"""

    def __init__(self, node_system=None, zones=None, node_zone=None):
        self.node_system = node_system or {}
        self.zones = zones or []
        self.node_zone = node_zone or {}
        self.frequency_hz = 50
        self.line_faults = {}


def _zone_network(node_values=None):
    """``_radial_mcbs`` with L-L and L-G minimum faults: L-L 0.78 x Ik,
    L-G 0.5 x Ik at each node, changed by ``node_values`` ({gnode: {code: kA}})"""
    net, k, nodes = _radial_mcbs()
    for gnode, results in nodes.items():
        ik = results['ikss_ka_3ph_max']['value']
        results['ikss_ka_2ph_min'] = {'value': 0.78*ik}
        results['ikss_ka_1ph_min'] = {'value': 0.5*ik}
        for code, value in (node_values or {}).get(gnode, {}).items():
            results[code] = {'value': value}
    return net, k, nodes


def test_ik_max_and_ik_min_of_each_device():
    net, k, nodes = _zone_network()
    data = FaultZones(net.model, nodes)
    # Q2 (nodes 4, 5): Ik max 6 kA; its zone is W2 and X1 (nodes 5, 6), the
    # lowest fault the L-G fault at node 6: 0.5 x 2 = 1.0 kA
    assert data.ik_max(k['Q2']) == pytest.approx(6)
    assert data.ik_min(k['Q2']) == pytest.approx(1.0)
    # Q1's zone ends at Q2: nodes 3 and 4, lowest 0.5 x 6 = 3.0 kA
    assert data.ik_min(k['Q1']) == pytest.approx(3.0)
    _write_results(net, nodes)
    res = net.model.base_elements[k['Q2']].res_fields
    assert res['ik_max_ka']['value'] == pytest.approx(6) and res['ik_min_ka']['value'] == pytest.approx(1.0)
    assert res['ik_max_ka']['tooltip'] and res['ik_min_ka']['tooltip'] != res['ik_max_ka']['tooltip']


def test_ik_min_is_line_to_line_in_it_systems():
    net, k, nodes = _zone_network()
    earthing = _Earthing({5: 'IT', 6: 'IT'})
    assert FaultZones(net.model, nodes, earthing).ik_min(k['Q2']) == pytest.approx(0.78*2)
    # TN and TT: the lower of L-L and L-G
    earthing = _Earthing({5: 'TT', 6: 'TT'})
    assert FaultZones(net.model, nodes, earthing).ik_min(k['Q2']) == pytest.approx(1.0)


def test_ik_min_is_line_to_line_after_a_3_wire_feeder():
    net, k, nodes = _zone_network()
    w2 = net.model.base_elements[k['W2']]
    w2.fields['cpe']['value'] = 'None'
    w2.fields['neutral_xsec']['value'] = 0
    assert FaultZones(net.model, nodes).ik_min(k['Q2']) == pytest.approx(0.78*2)


@pytest.mark.parametrize('neutral, ll_only', [('Impedance', True), ('Isolated', True), ('Solid', False)])
def test_ik_min_on_mv_with_high_impedance_earthing(neutral, ll_only):
    from gelectrical.model.earthing import Anchor
    net, k, nodes = _zone_network({g: {'vn_kv': 11} for g in (5, 6)})
    net.model.base_elements[k['T1']].fields['neutral_earthing']['value'] = neutral
    zone = {'anchors': [Anchor(2, k['T1'], 'TN-S')]}
    earthing = _Earthing({5: 'TN-S', 6: 'TN-S'}, [zone], {5: 0, 6: 0})
    value = FaultZones(net.model, nodes, earthing).ik_min(k['Q2'])
    assert value == pytest.approx(0.78*2 if ll_only else 1.0)


def test_disconnection_check_reads_ik_min_of_the_upstream_device():
    net, k, nodes = _zone_network()
    zones = FaultZones(net.model, nodes)
    for ref in ('W2', 'X1'):
        (fault,) = Disconnection(net.model, zones).faults(k[ref]).values()
        # The time limit is for the fault to earth (ADR 0091), here the smallest one
        assert fault.kind == 'L-G'
        assert fault.i_ka == pytest.approx(zones.ik_min(k['Q2'])) == pytest.approx(1.0)


@pytest.mark.parametrize('lg_at_6, fails', [(1.0, False), (0.1, True)])
def test_disconnection_rules_use_ik_min_of_the_zone(lg_at_6, fails):
    # Q2 (16 A, C curve) clears in 0.4 s from 160 A at the latest: a lowest
    # fault of 100 A at the end of its zone fails both W2 and X1
    net, k, nodes = _zone_network({6: {'ikss_ka_1ph_min': lg_at_6}})
    for key in ('W2', 'X1'):
        net.model.base_elements[k[key]].res_fields['disc_time_limit'] = {'value': 0.4}
    captions = [rulescheck.DISC_LINE, rulescheck.DISC_LOAD]
    _passed, failed = _rules_on(net, nodes, captions)
    assert (k['W2'] in failed.get(captions[0], set())) == fails
    assert (k['X1'] in failed.get(captions[1], set())) == fails


def test_ik_min_keeps_a_zero_line_to_earth_fault():
    # No earth return path at node 6: the L-G fault current is 0 and the
    # fault is not cleared, so Ik min is 0 (a missing result is left out)
    net, k, nodes = _zone_network({6: {'ikss_ka_1ph_min': 0.0}})
    assert FaultZones(net.model, nodes).ik_min(k['Q2']) == 0
    net, k, nodes = _zone_network({6: {'ikss_ka_1ph_min': float('nan')}})
    assert FaultZones(net.model, nodes).ik_min(k['Q2']) == pytest.approx(0.78*2)

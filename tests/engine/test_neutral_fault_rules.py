# SPDX-License-Identifier: GPL-3.0-or-later
"""How the checks use the fault between phase and neutral (ADR 0086 D3): the
smallest one for the disconnection of a circuit of phase and neutral, the largest
one that can occur on a circuit for breaking capacity, selectivity and let-through."""

import math
from types import SimpleNamespace

import pytest

from gelectrical.core.fields import get_field_dict
from gelectrical.model.analysiscontext import AnalysisContext
from gelectrical.model.protectionduty import LINE_EARTH, LINE_LINE, LINE_NEUTRAL, NodeFaults
from gelectrical.model.rulescheck import rules_check

from .test_protection_parts import MCB, feeder, parts
from .test_rule_errors import ALL_RULES
from .test_selectivity import _Node

RCCB = dict(type='LV breakers', subtype='RCCB')


def values(**faults):
    """Results of a node, by the ends of their codes, in kA"""
    fields = {'ikss_ka_%s' % code: {'value': value} for code, value in faults.items() if code != 'phases'}
    if 'phases' in faults:
        fields['circuit_phases'] = {'value': faults['phases']}
    return fields


def circuit(phases='A', middle=(), ln_min=1.0, ln_max=7.0, lg_min=2.0, **ratings):
    """G1 - Q1 - (middle) - W1 - X1. The circuit after Q1 has ``phases``"""
    chain = [('G1', 'grid', [1]), ('Q1', 'circuitbreaker', [1, 2], MCB), *middle,
             ('W1', 'line_cable', [3 if middle else 2, 4]), ('X1', 'load', [4])]
    net, k, nodes = feeder(*chain, **{'Q1': 16, **ratings})
    for gnode, node in nodes.items():
        node['ikss_ka_1ph_min'] = {'value': lg_min}
        node.update(values(**{code: value for code, value in (('ln_min', ln_min), ('ln_max', ln_max)) if value is not None}))
        if gnode > 1 and phases != 'ABC':
            node['circuit_phases'] = {'value': phases}
            if phases in 'ABC':
                del node['ikss_ka_2ph_min']
    for ref in k:
        element = net.model.base_elements[k[ref]]
        if ref != 'G1' and phases != 'ABC':
            element.res_fields['circuit_phases'] = {'value': phases}
        if ref in ('W1', 'X1'):
            element.res_fields['disc_time_limit'] = get_field_dict('float', '', 's', 0.4)
    return net, k, nodes


# Largest fault

@pytest.mark.parametrize('faults, ik_max', [
    # Three phases: also the fault to the neutral, close to a Dyn transformer
    (dict(phases='ABC', ln_max=7), 7), (dict(phases='ABC', ln_max=5), 6), (dict(phases='ABC'), 6),
    # Phase and neutral: no fault between phases
    (dict(phases='A', ln_max=5), 5), (dict(phases='A', ln_max=3), 4.8),
    # Two phases: Ik2 = sqrt(3)/2 Ik3, and no neutral
    (dict(phases='A-B', ln_max=7), math.sqrt(3)/2*6),
    # Not known: no value from the other faults
    (dict(phases='A'), None)])
def test_largest_fault_of_a_circuit(faults, ik_max):
    node = NodeFaults(values(**{'3ph_max': 6, '1ph_max': 4.8, **faults}))
    assert node.ik_max == (None if ik_max is None else pytest.approx(ik_max))


def test_neutral_of_a_line_not_known():
    node = {**values(**{'3ph_max': 6, '1ph_max': 4.8}), 'ln_fault_path': {'value': 'not known'}}
    assert NodeFaults(node).ik_max is None
    assert NodeFaults(node, 'A-B').ik_max is not None


def rule_result(net, nodes, prefix, ref, k):
    caption = next(caption for caption, rule in ALL_RULES.items() if rule.id == prefix)
    net.model.node_elements = {(0, gnode): _Node(results) for gnode, results in nodes.items()}
    context = AnalysisContext(net.model)
    passed, failed, missing = rules_check(context, {}, {}, {caption: ALL_RULES[caption]})
    for verdict, found in (('passed', passed), ('failed', failed), ('not checked', missing)):
        if k[ref] in found.get(caption, ()):
            return verdict
    return None


@pytest.mark.parametrize('phases, ln_max, verdict', [
    ('ABC', 7, 'failed'), ('ABC', 6, 'passed'), ('A', 7, 'failed'), ('A', 6, 'passed'), ('A', None, 'not checked'),
    ('A-B', 7, 'passed')])
def test_breaking_capacity(phases, ln_max, verdict):
    net, k, nodes = circuit(phases, ln_max=ln_max)
    net.model.base_elements[k['Q1']].fields['Isc']['value'] = 6.5
    assert rule_result(net, nodes, 'P-03', 'Q1', k) == verdict


# Smallest fault

def test_smallest_faults_of_a_circuit():
    for phases, kinds in (('ABC', {LINE_LINE, LINE_EARTH}), ('A', {LINE_NEUTRAL, LINE_EARTH}), ('A-B', {LINE_LINE, LINE_EARTH})):
        net, k, nodes = circuit(phases)
        data = parts(net, nodes)
        assert set(data.node_min_faults(4)) == kinds
        assert data.ik_min(k['Q1']) == (1 if phases == 'A' else 2)


def test_both_faults_must_be_cleared():
    # C curve of 16 A: the instantaneous release at 160 A clears both, 100 A does not
    for ln_min, cleared in ((0.5, True), (0.1, False)):
        net, k, nodes = circuit(ln_min=ln_min)
        data = parts(net, nodes, SimpleNamespace(node_system={}, line_faults={}, node_zone={}, frequency_hz=50))
        faults = data.faults(k['W1'])[k['Q1']]
        assert [(fault.i_ka, fault.to_neutral) for fault in faults] == [(ln_min, True), (2, False)]
        i_a, i_f = data.trip(k['W1'], k['Q1'])
        assert (i_a < i_f) == cleared
        t_s, basis = data.time(k['W1'])
        assert basis.startswith('L-N fault %.3f kA' % ln_min) and (t_s is not None and t_s < 0.4) == cleared
        assert rule_result(net, nodes, 'P-01', 'W1', k) == ('passed' if cleared else 'failed')


def test_an_rccb_leaves_this_fault_to_the_breaker_above():
    middle = [('Q2', 'circuitbreaker', [2, 3], RCCB)]
    for i_n, verdict in ((16, 'passed'), (100, 'failed')):
        net, k, nodes = circuit(middle=middle, ln_min=0.5, Q1=i_n)
        faults = parts(net, nodes).faults(k['W1'])
        assert [fault.to_neutral for fault in faults[k['Q2']]] == [False]
        assert [fault.to_neutral for fault in faults[k['Q1']]] == [True]
        assert rule_result(net, nodes, 'P-01', 'W1', k) == verdict


# Faults between phases and to earth, each with the curve that detects it (backlog C116)

RCBO = dict(type='LV breakers', subtype='RCBO', prot_curve_type='C Curve')


@pytest.mark.parametrize('phases', ['A-B', 'ABC'])
def test_an_earth_fault_release_does_not_clear_a_fault_between_phases(phases):
    """By hand: C16 trips at once above 10 x 16 = 160 A, and its residual current part at
    30 mA. A fault between phases of 100 A needs the thermal release (seconds), one of
    200 A does not. The fault to earth of 50 A trips the residual current part."""
    for ll_min, verdict in ((0.1, 'failed'), (0.2, 'passed')):
        net, k, nodes = circuit(phases, lg_min=0.05)
        device = net.model.base_elements[k['Q1']]
        for code, value in dict(RCBO, In=16, I0=0.03).items():
            device.set_text_field_value(code, value)
        device.calculate_parameters()
        assert device.ground_protection_model is not None
        for node in nodes.values():
            node['ikss_ka_2ph_min'] = {'value': ll_min}
        data = parts(net, nodes, SimpleNamespace(node_system={}, line_faults={}, node_zone={}, frequency_hz=50))
        faults = data.faults(k['W1'])[k['Q1']]
        assert [(fault.kind, fault.i_ka) for fault in faults] == [('L-G', 0.05), ('L-L', ll_min)]
        t_s, basis = data.time(k['W1'])
        assert (t_s < 0.4) == (verdict == 'passed')
        # 200 A trips the breaker at once, so the residual current part is the slower one
        assert basis == ('L-L fault 0.100 kA' if verdict == 'failed' else 'Ik min 0.050 kA') + ', cleared by Q1'
        if verdict == 'failed':
            assert t_s == pytest.approx(max(device.line_protection_model.get_time(100)))
        assert rule_result(net, nodes, 'P-01', 'W1', k) == rule_result(net, nodes, 'P-02', 'X1', k) == verdict


@pytest.mark.parametrize('system', ['TT', 'IT'])
@pytest.mark.parametrize('phases', ['A-B', 'ABC'])
def test_an_rccb_leaves_a_fault_between_phases_to_the_breaker_above(phases, system):
    """The RCCB clears the fault to earth. The breaker above must clear 500 A between
    phases: C16 does (160 A), C100 does not (1000 A). In IT the fault between phases is
    the only one, and the RCCB must not be asked to clear it either."""
    earthing = SimpleNamespace(node_system=dict.fromkeys(range(1, 5), system), line_faults={}, node_zone={}, frequency_hz=50)
    middle = [('Q2', 'circuitbreaker', [2, 3], RCCB)]
    for i_n, cleared in ((16, True), (100, False)):
        net, k, nodes = circuit(phases, middle=middle, lg_min=0.02, Q1=i_n)
        for node in nodes.values():
            node['ikss_ka_2ph_min'] = {'value': 0.5}
        data = parts(net, nodes, earthing)
        kinds = {key: [fault.kind for fault in seen] for key, seen in data.faults(k['W1']).items()}
        assert kinds == ({k['Q2']: ['L-G'], k['Q1']: ['L-L']} if system == 'TT' else {k['Q1']: ['L-L']})
        i_a, i_f = data.trip(k['W1'], k['Q2'])
        assert i_f == pytest.approx(500) and (i_a < i_f) == cleared


def test_an_rccb_without_overcurrent_protection_above_fails():
    net, k, nodes = feeder(('G1', 'grid', [1]), ('Q2', 'circuitbreaker', [1, 2], RCCB), ('W1', 'line_cable', [2, 3]),
                           ('X1', 'load', [3]))
    net.model.base_elements[k['W1']].res_fields['disc_time_limit'] = get_field_dict('float', '', 's', 0.4)
    assert rule_result(net, nodes, 'P-01', 'W1', k) == 'failed'


def test_not_checked_where_the_fault_is_not_known():
    net, k, nodes = circuit(ln_min=None, ln_max=None)
    assert parts(net, nodes).ik_min(k['Q1']) is None
    assert [rule_result(net, nodes, rule, ref, k) for rule, ref in (('P-01', 'W1'), ('P-02', 'X1'))] == ['not checked']*2
    # A three phase circuit does not need it for the disconnection
    net, k, nodes = circuit('ABC', ln_min=None, ln_max=None)
    assert rule_result(net, nodes, 'P-01', 'W1', k) == 'passed'


def test_selectivity_up_to_the_largest_fault():
    chain = [('Q2', 'circuitbreaker', [2, 3], MCB)]
    for phases, expected in (('A', 7), ('A-B', math.sqrt(3)/2*6), ('ABC', 7)):
        net, k, nodes = circuit(phases, middle=chain, Q1=63, Q2=16)
        (case,) = AnalysisContext(net.model, node_results=nodes).selectivity.cases(k['Q2'])
        assert case.ik_a == pytest.approx(expected*1000)


def test_let_through_at_the_largest_fault():
    net, k, nodes = feeder(('G1', 'grid', [1]), ('Q1', 'circuitbreaker', [1, 2], MCB), ('W1', 'line_cable', [2, 3]),
                           ('X1', 'load', [3]), let_through=('Q1',), Q1=16)
    before = parts(net, nodes).let_through(k['W1'])
    assert before['i2t_ln'] is None
    for node in nodes.values():
        node.update(values(ln_max=7))
    after = parts(net, nodes).let_through(k['W1'])
    assert after['i2t_phase'] == after['i2t_ln'] > before['i2t_phase']
    assert after['i2t_3ph'] == before['i2t_3ph']

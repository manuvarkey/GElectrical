# SPDX-License-Identifier: GPL-3.0-or-later
"""The checks with the line curve of a device pass over an RCCB (ADR 0092 part 1,
backlog C120): the breaker or fuse above it protects the line, transformer and motor.
And lines without a short-time current rating (part 3, C122)."""

import pytest

from gelectrical.model.analysiscontext import AnalysisContext
from gelectrical.model.coordinationstudy import protection_path, study
from gelectrical.model.rulescheck import check_rules

from .test_neutral_fault_rules import RCCB, cable, rule_result
from .test_protection_parts import MCB, feeder, parts
from .test_rule_errors import ALL_RULES
from .test_selectivity import _Node

CURVE_RULES = [('L-04', 'W1'), ('T-02', 'T1'), ('T-03', 'T1'), ('V-02', 'M1'), ('V-03', 'M1')]

NO_DEVICE = 'There is no breaker or fuse with overcurrent protection above the line'


def circuit(ref, *devices, **ratings):
    """G1 - devices - W1 - M1, or G1 - devices - T1 - X1"""
    n = len(devices) + 1
    chain = [('G1', 'grid', [1]), *((name, 'circuitbreaker', [i, i + 1], fields) for i, (name, fields) in enumerate(devices, 1))]
    chain += [('T1', 'transformer', [n, n + 1]), ('X1', 'load', [n + 1])] if ref == 'T1' else \
        [('W1', 'line_cable', [n, n + 1]), ('M1', 'async_motor_3ph', [n + 1])]
    return feeder(*chain, **ratings)


@pytest.mark.parametrize('rule, ref', CURVE_RULES)
@pytest.mark.parametrize('i_n', [16, 100])
def test_the_breaker_above_decides(rule, ref, i_n):
    # The same verdict as without the RCCB
    direct, k, nodes = circuit(ref, ('Q1', MCB), Q1=i_n)
    below, k2, nodes2 = circuit(ref, ('Q1', MCB), ('Q2', RCCB), Q1=i_n)
    if ref == 'W1':
        cable(direct, k), cable(below, k2)
    verdict = rule_result(direct, nodes, rule, ref, k)
    assert verdict in ('passed', 'failed') and rule_result(below, nodes2, rule, ref, k2) == verdict


def test_by_hand():
    """Line of 20 A and 2 kA for 1 s, largest fault 6 kA. C16: 16 A <= 20 A, and 6000^2 x 0.01 =
    360000 A2s is below 2000^2 = 4000000. C32 is above the rating of the line."""
    for i_n, verdict in ((16, 'passed'), (32, 'failed')):
        net, k, nodes = circuit('W1', ('Q1', MCB), ('Q2', RCCB), Q1=i_n)
        cable(net, k)
        assert rule_result(net, nodes, 'L-04', 'W1', k) == verdict


@pytest.mark.parametrize('rule, ref', CURVE_RULES)
def test_an_rccb_alone_still_fails(rule, ref):
    net, k, nodes = circuit(ref, ('Q2', RCCB))
    assert rule_result(net, nodes, rule, ref, k) == 'failed'


def reasons(net, nodes, k, *ids):
    """``{rule: (status, missing data)}`` of W1"""
    net.model.node_elements = {(0, gnode): _Node(results) for gnode, results in nodes.items()}
    rules = {caption: rule for caption, rule in ALL_RULES.items() if rule.id in ids}
    return {r.rule.id: (r.status, r.reason) for r in check_rules(AnalysisContext(net.model), {}, {}, rules, {k['W1']})}


@pytest.mark.parametrize('devices, i_n, expected', [
    ([('Q1', MCB)], 16, ('not_checked', 'short-time current rating of W1. The overload protection is sufficient, the '
                                        'short circuit protection is not known')),
    ([('Q1', MCB)], 32, ('failed', 'Overload: the rated current of Q1 (32 A) is above the current rating of W1 (20 A)')),
    ([('Q2', RCCB)], 16, ('failed', NO_DEVICE)), ([], 16, ('failed', NO_DEVICE))])
def test_a_line_without_a_short_time_current_rating(devices, i_n, expected):
    # Backlog C122, as the NAYY cables of the library
    net, k, nodes = circuit('W1', *devices, **({'Q1': i_n} if ('Q1', MCB) in devices else {}))
    cable(net, k, i_sc=0)
    assert reasons(net, nodes, k, 'L-04') == {'L-04': expected}


def test_a_protective_conductor_without_a_short_time_current_rating():
    # Only a generic line has this rating as an input. 0 of a cable: no protective conductor
    for code, r_0g, expected in (('line', 1, ('not_checked', 'short-time current rating of the protective conductor of W1')),
                                 ('line', 10000, ('failed', '')), ('line_cable', 1, ('failed', ''))):
        net, k, nodes = feeder(('G1', 'grid', [1]), ('Q1', 'circuitbreaker', [1, 2], MCB), ('W1', code, [2, 3]),
                               ('X1', 'load', [3]), Q1=16)
        fields = net.model.base_elements[k['W1']].fields
        fields['cpe_sc_current_rating']['value'], fields['r0g_ohm_per_km']['value'] = 0, r_0g
        assert reasons(net, nodes, k, 'L-05', 'L-06') == {'L-05': expected, 'L-06': expected}
        fields['cpe_sc_current_rating']['value'] = 5
        assert reasons(net, nodes, k, 'L-05', 'L-06') == {'L-05': ('passed', ''), 'L-06': ('passed', '')}


def test_protective_conductor_without_a_rating_and_with_let_through_data():
    net, k, nodes = feeder(('G1', 'grid', [1]), ('Q1', 'circuitbreaker', [1, 2], MCB), ('W1', 'line', [2, 3]),
                           ('X1', 'load', [3]), let_through=('Q1',), Q1=16)
    fields = net.model.base_elements[k['W1']].fields
    fields['r0g_ohm_per_km']['value'] = 1
    for rating, status in ((0, 'not_checked'), (5, 'passed')):
        fields['cpe_sc_current_rating']['value'] = rating
        assert reasons(net, nodes, k, 'L-05')['L-05'][0] == status


def test_let_through_of_the_breaker_above():
    # The energy for the phases comes from Q1. The RCCB clears the fault to earth, so L-05
    # still takes its time
    net, k, nodes = feeder(('G1', 'grid', [1]), ('Q1', 'circuitbreaker', [1, 2], MCB), ('Q2', 'circuitbreaker', [2, 3], RCCB),
                           ('W1', 'line_cable', [3, 4]), ('X1', 'load', [4]), let_through=('Q1',), Q1=16)
    direct, k2, nodes2 = feeder(('G1', 'grid', [1]), ('Q1', 'circuitbreaker', [1, 2], MCB), ('W1', 'line_cable', [2, 3]),
                                ('X1', 'load', [3]), let_through=('Q1',), Q1=16)
    below, above = parts(net, nodes).let_through(k['W1']), parts(direct, nodes2).let_through(k2['W1'])
    assert below['i2t_phase'] == above['i2t_phase'] > 0
    assert 'i2t_pe' in above and 'i2t_pe' not in below


def test_the_coordination_view_shows_the_breaker():
    net, k, nodes = circuit('W1', ('Q1', MCB), ('Q2', RCCB), Q1=16)
    cable(net, k)
    path = protection_path(net.model, k['W1'])
    assert path[:3] == [k['Q1'], k['Q2'], k['W1']]
    rule_result(net, nodes, 'L-04', 'W1', k)   # gives the nodes their results
    checks = study(AnalysisContext(net.model, node_results=nodes), path, {}, {})['checks']
    (check,) = [check for check in checks if check['element'] == k['W1']]
    assert check['device'] == k['Q1'] and {rule['id']: rule['status'] for rule in check['rules']}['L-04'] == 'passed'
    # Without a breaker the RCCB is shown, as nothing else could be
    net, k, nodes = circuit('W1', ('Q2', RCCB))
    assert protection_path(net.model, k['W1'])[:2] == [k['Q2'], k['W1']]

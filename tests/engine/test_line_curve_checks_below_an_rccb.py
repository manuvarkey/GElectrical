# SPDX-License-Identifier: GPL-3.0-or-later
"""The checks with the line curve of a device pass over an RCCB (ADR 0092 part 1,
backlog C120): the breaker or fuse above it protects the line, transformer and motor."""

import pytest

from gelectrical.model.analysiscontext import AnalysisContext
from gelectrical.model.coordinationstudy import protection_path, study

from .test_neutral_fault_rules import RCCB, cable, rule_result
from .test_protection_parts import MCB, feeder, parts

CURVE_RULES = [('L-04', 'W1'), ('T-02', 'T1'), ('T-03', 'T1'), ('V-02', 'M1'), ('V-03', 'M1')]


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

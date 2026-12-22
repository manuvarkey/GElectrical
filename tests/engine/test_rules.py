# SPDX-License-Identifier: GPL-3.0-or-later
"""The Rule class and how the rules check runs it (ADR 0065 P5)"""

import pytest

from gelectrical.model import project  # noqa: F401  (import order: model before elementmodel)
from gelectrical.model import earthingrules, rulescheck
from gelectrical.model.analysiscontext import AnalysisContext
from gelectrical.model.ruleinfo import (CLEARING_DEVICE, FAIL, SELF, UPSTREAM, UPSTREAM_NODE, WARNING, Each, Rule)

from .test_network_lookup import network

ALL_RULES = dict(rulescheck.electrical_rules, **earthingrules.earthing_rules)


def _line_net():
    return network(('G1', 'grid', [1]), ('Q1', 'circuitbreaker', [1, 2]), ('W1', 'line_cable', [2, 3]),
                   ('X1', 'load', [3]))


def _run(net, *rules):
    return rulescheck.rules_check(AnalysisContext(net.model), {}, {}, {rule.caption: rule for rule in rules})


def _rule(check, inputs=None, **kwargs):
    return Rule(id='L-99', caption='Test rule', clause=None, codes=['element_line_cable'], check=check,
                inputs=inputs or {}, **kwargs)


def test_every_rule_is_a_rule_with_its_own_caption():
    for caption, rule in ALL_RULES.items():
        assert isinstance(rule, Rule) and rule.caption == caption
        assert rule.level in (FAIL, WARNING)
        assert rule.group == rule.id[0]


def test_rule_inputs_are_checked_when_written():
    with pytest.raises(ValueError):
        Each('sideways', 'e.f.ref')
    with pytest.raises(ValueError):
        Each(UPSTREAM, 'e.f.ref')
    with pytest.raises(ValueError):
        _rule('True', level='error')


def test_a_rule_without_inputs_checks_the_element_once():
    net, k = _line_net()
    assert _run(net, _rule('False')) == ({}, {'Test rule': {k['W1']}})
    assert _run(net, _rule('True')) == ({'Test rule': {k['W1']}}, {})


def test_when_selects_the_elements():
    net, k = _line_net()
    assert _run(net, _rule('False', when="e.f.ref == 'X9'")) == ({}, {})


def test_named_values_are_read_by_name():
    net, k = _line_net()
    rule = _rule("line.ref == 'W1' and device.ref == 'Q1'",
                 {'line': Each(SELF, {'ref': 'e.f.ref'}), 'device': Each(CLEARING_DEVICE, {'ref': 'e.f.ref'})})
    assert _run(net, rule) == ({'Test rule': {k['W1']}}, {})


def test_one_missing_value_makes_the_whole_input_missing():
    # The rating is there, the loading result is not: the input is None, so
    # a check that reads only the rating still fails, as the old tuples did
    net, k = _line_net()
    rule = _rule('line.ref == "W1"', {'line': Each(SELF, {'ref': 'e.f.ref', 'loading': 'e.r.loading_percent_max'})})
    assert _run(net, rule) == ({}, {'Test rule': {k['W1']}})
    # One value alone is None where it is missing
    rule = _rule('line is None', {'line': Each(SELF, 'e.r.loading_percent_max')})
    assert _run(net, rule) == ({'Test rule': {k['W1']}}, {})


def test_an_input_that_finds_nothing_fails_or_passes_the_rule():
    net, k = _line_net()
    inputs = {'source': Each(UPSTREAM, 'e.f.ref', ('element_transformer',))}
    assert _run(net, _rule('True', inputs)) == ({}, {'Test rule': {k['W1']}})
    assert _run(net, _rule('False', inputs, if_none_found='pass')) == ({'Test rule': {k['W1']}}, {})


def test_every_combination_must_pass():
    net, k = network(('G1', 'grid', [1]), ('Q1', 'circuitbreaker', [1, 2]), ('W1', 'line_cable', [2, 3]),
                     ('X1', 'load', [3]))
    rule = _rule("device == 'Q1' and node is None",
                 {'device': Each(CLEARING_DEVICE, 'e.f.ref'), 'node': Each(UPSTREAM_NODE, 'e.r.vn_kv')})
    net.model.node_elements = {}
    # No node elements: the node input finds nothing and fails the rule
    assert _run(net, rule) == ({}, {'Test rule': {k['W1']}})

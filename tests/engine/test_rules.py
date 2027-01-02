# SPDX-License-Identifier: GPL-3.0-or-later
"""The Rule class and how the rules check runs it (ADR 0065 P5)"""

import pytest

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
    assert _run(net, _rule('False')) == ({}, {'Test rule': {k['W1']}}, {})
    assert _run(net, _rule('True')) == ({'Test rule': {k['W1']}}, {}, {})


def test_when_selects_the_elements():
    net, k = _line_net()
    assert _run(net, _rule('False', when="e.f.ref == 'X9'")) == ({}, {}, {})


def test_named_values_are_read_by_name():
    net, k = _line_net()
    rule = _rule("line.ref == 'W1' and device.ref == 'Q1'",
                 {'line': Each(SELF, {'ref': 'e.f.ref'}), 'device': Each(CLEARING_DEVICE, {'ref': 'e.f.ref'})})
    assert _run(net, rule) == ({'Test rule': {k['W1']}}, {}, {})


def test_one_missing_value_makes_the_whole_input_missing():
    # The reference is there, the loading result is not: the whole input is
    # missing, so a check that reads only the reference is not checked either
    net, k = _line_net()
    rule = _rule('line.ref == "W1"', {'line': Each(SELF, {'ref': 'e.f.ref', 'loading': 'e.r.loading_percent_max'})})
    assert _run(net, rule) == ({}, {}, {'Test rule': {k['W1']: 'analysis results'}})
    # One value alone: the check cannot read it, so it cannot pass by accident
    rule = _rule('line is None', {'line': Each(SELF, 'e.r.loading_percent_max')})
    assert _run(net, rule) == ({}, {}, {'Test rule': {k['W1']: 'analysis results'}})


def test_a_check_that_does_not_read_the_missing_input_is_decided():
    net, k = _line_net()
    rule = _rule('True or line', {'line': Each(SELF, 'e.r.loading_percent_max')})
    assert _run(net, rule) == ({'Test rule': {k['W1']}}, {}, {})


def test_an_input_that_finds_nothing_fails_or_passes_the_rule():
    net, k = _line_net()
    inputs = {'source': Each(UPSTREAM, 'e.f.ref', ('element_transformer',))}
    assert _run(net, _rule('True', inputs)) == ({}, {'Test rule': {k['W1']}}, {})
    assert _run(net, _rule('False', inputs, if_none_found='pass')) == ({'Test rule': {k['W1']}}, {}, {})


def test_every_combination_must_pass():
    net, k = network(('G1', 'grid', [1]), ('Q1', 'circuitbreaker', [1, 2]), ('W1', 'line_cable', [2, 3]),
                     ('X1', 'load', [3]))
    rule = _rule("device == 'Q1' and node is None",
                 {'device': Each(CLEARING_DEVICE, 'e.f.ref'), 'node': Each(UPSTREAM_NODE, 'e.r.vn_kv')})
    net.model.node_elements = {}
    # No node elements: the node input finds nothing and fails the rule
    assert _run(net, rule) == ({}, {'Test rule': {k['W1']}}, {})


# Voltage ratios read by name (ADR 0065 P5)

def test_no_rule_works_out_a_voltage_ratio():
    for rule in ALL_RULES.values():
        for expression in rule.expressions():
            assert 'refer(' not in expression, rule.id
        # Voltages are read only by the device values in Python
        assert 'vn_kv' not in rule.check, rule.id
    assert 'refer' not in rulescheck.RULES_POLICY.functions


class _Node:
    def __init__(self, vn_kv):
        self.code = 'element_display_node'
        self.fields = {}
        self.res_fields = {} if vn_kv is None else {'vn_kv': {'value': vn_kv}}


def _device_view(device_kv, source_kv, load_kv):
    from gelectrical.model.disconnection import DeviceView
    net, k = network(('G1', 'grid', [1]), ('Q1', 'circuitbreaker', [1, 2]), ('T1', 'transformer', [2, 3]),
                     ('W1', 'line_cable', [3, 4]), ('X1', 'load', [4]))
    net.model.node_elements = {(0, 3): _Node(source_kv), (0, 4): _Node(load_kv)}
    net.model.base_elements[k['Q1']].res_fields = {'vn_kv': {'value': device_kv}}
    context = AnalysisContext(net.model)
    return DeviceView(context.disconnection, k['W1'], k['Q1'])


def test_voltage_ratios_of_a_device_beyond_a_transformer():
    from gelectrical.model.protectionduty import refer
    view = _device_view(11, 0.415, 0.41)
    # A current at the device (11 kV) is larger at the line (0.415 kV), and
    # exactly the value refer() gives
    assert view.get('to_line') == refer(1, 11, 0.415)
    assert view.get('from_origin') == refer(1, 0.415, 11)
    assert view.get('from_far_end') == refer(1, 0.41, 11)


def test_voltage_ratio_of_a_device_beyond_a_three_winding_transformer():
    """It has no vector group data, but the current changes with the voltage all the same. With
    a factor of 1 rule L-04 compared the 20 A at 33 kV with the rating of the LV cable"""
    from gelectrical.model.disconnection import DeviceView
    from gelectrical.model.protectionduty import LINE_EARTH, LINE_LINE, LINE_NEUTRAL, fault_of, refer
    net, k = network(('G1', 'grid', [1]), ('Q1', 'circuitbreaker', [1, 2]), ('T1', 'transformer3w', [2, 3, 4]),
                     ('W1', 'line_cable', [4, 5]), ('X1', 'load', [5]))
    net.model.node_elements = {(0, 4): _Node(0.415), (0, 5): _Node(0.415)}
    net.model.base_elements[k['Q1']].res_fields = {'vn_kv': {'value': 33}}
    view = DeviceView(AnalysisContext(net.model).disconnection, k['W1'], k['Q1'])
    assert view.get('to_line') == refer(1, 33, 0.415)
    # The division between the phases and the releases that trip stay as they are
    for kind in (LINE_EARTH, LINE_LINE, LINE_NEUTRAL):
        fault = fault_of(kind, 1, 0.415)
        seen = fault.through(net.model.base_elements[k['T1']])
        assert seen.transformed
        assert (seen.phases, seen.trips_earth_release) == (fault.phases, fault.trips_earth_release)


@pytest.mark.parametrize('device_kv, source_kv', [(None, 0.415), (11, None), (11, 0), ('11', 0.415)])
def test_a_missing_voltage_is_missing_data(device_kv, source_kv):
    from gelectrical.core.expressions import ExpressionError
    view = _device_view(device_kv, source_kv, 0.415)
    with pytest.raises(ExpressionError):
        view.get('to_line')


def test_no_device_voltage_result_is_missing_data():
    from gelectrical.core.expressions import ExpressionError
    view = _device_view(11, 0.415, 0.415)
    view.device.res_fields = {}
    with pytest.raises(ExpressionError):
        view.get('to_line')


def test_a_field_the_element_type_does_not_have_is_none_as_before():
    # A line has no poles field: the value can never be entered, so it is not
    # missing data. The check runs on None as before D3: it fails where it
    # cannot use None, and is decided where it can.
    net, k = _line_net()
    inputs = {'line': Each(SELF, 'e.f.poles')}
    assert _run(net, _rule('line > 1', inputs)) == ({}, {'Test rule': {k['W1']}}, {})
    assert _run(net, _rule("line in ('TPN',)", inputs)) == ({}, {'Test rule': {k['W1']}}, {})
    assert _run(net, _rule('line is None', inputs)) == ({'Test rule': {k['W1']}}, {}, {})

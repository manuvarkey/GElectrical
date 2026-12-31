# SPDX-License-Identifier: GPL-3.0-or-later
"""A fault in the program must not look like a rule result (ADR 0065, F3).

Missing data gives Not checked (ADR 0065 D3); no device or no trip curve
fails a rule. An error in the code behind a rule is listed under a heading
of its own: once it went unseen, and two RCD rules were missing from the
results."""

import re

import pytest

from gelectrical.model import project  # noqa: F401  (import order: model before elementmodel)
from gelectrical.model import conductorheating, disconnection, earthingrules, letthrough, lineprotection, rulescheck
from gelectrical.model.analysiscontext import AnalysisContext
from gelectrical.model.protection import ProtectionModel
from gelectrical.model.ruleinfo import SELF, Each, Rule

from .test_network_lookup import network
from .test_selectivity import _rules_on

ALL_RULES = dict(rulescheck.electrical_rules, **earthingrules.earthing_rules)
LINE_PROTECTION = 'Line protection by upstream breaker'


def _check(net, rules):
    return rulescheck.rules_check(AnalysisContext(net.model), {}, {}, rules)[:2]


def _line_net():
    return network(('G1', 'grid', [1]), ('Q1', 'circuitbreaker', [1, 2]), ('W1', 'line_cable', [2, 3]),
                   ('X1', 'load', [3]))


@pytest.mark.parametrize('place', ['match', 'argument', 'method'])
def test_a_program_error_is_reported_and_not_a_result(monkeypatch, place):
    def broken(*args, **kwargs):
        return missing_name  # noqa: F821  (the fault under test)
    net, k = _line_net()
    match, argument, check = 'True', "'x'", 'arg1'
    if place == 'method':
        monkeypatch.setattr(ProtectionModel, 'get_time', broken)
        argument = 'e.damage_model.get_time(1)'
    else:
        monkeypatch.setitem(letthrough.VIEW_VALUES, 'lt_i2t_pe', broken)
        monkeypatch.setattr(letthrough.LetThrough, 'values', lambda self, ekey: {'note': None})
        if place == 'match':
            match = 'p.lt_i2t_pe'
        else:
            argument = 'p.lt_i2t_pe'
    rule = Rule(id='L-99', caption='Rule', clause=None, codes=['element_line_cable'], when=match, check=check,
                inputs={'arg1': Each(SELF, argument)})
    passes, fails = _check(net, {'Rule': rule})
    assert passes == {} and fails == {rulescheck.PROGRAM_ERROR % 'Rule': {k['W1']}}


def test_missing_data_is_not_a_failed_rule():
    # No analysis results: the loading is not known, so the rule is not
    # checked (ADR 0065 D3), and it is not listed under Failed
    net, k = _line_net()
    caption = 'Line loading % < 100%'
    passes, fails, not_checked = rulescheck.rules_check(AnalysisContext(net.model), {}, {},
                                                        {caption: ALL_RULES[caption]})
    assert passes == {} and fails == {} and not_checked == {caption: {k['W1']: 'analysis results'}}


def test_the_program_error_is_shown_in_the_messages():
    net, k = _line_net()
    data = rulescheck.get_message_data_struct(net.model, {}, {rulescheck.PROGRAM_ERROR % 'Rule': {k['W1']}})
    ((message, _elements),) = data['Electrical Rules Check - Failed']
    assert message['message'] == 'Not checked because of a program error: Rule\nElements: W1'


def test_every_value_name_in_the_rules_exists():
    # When a rule runs, an unknown name looks the same as missing data
    known = {'g': earthingrules.VIEW_VALUES, 'p': {**letthrough.VIEW_VALUES, **letthrough.KNOWN, 'pe_withstands': None}, 'd': {**disconnection.DEVICE_VALUES, **conductorheating.HEATING_VALUES,
                   conductorheating.LINE_PROTECTED: None}, 'n': rulescheck.NODE_VALUES}
    names = {pair for expression in rulescheck.rule_expressions(ALL_RULES)
             for pair in re.findall(r'\b([gpdn])\.(\w+)', expression)}
    assert {view for view, _name in names} == set(known)
    assert [pair for pair in names if pair[1] not in known[pair[0]]] == []


# Rated current of a device beyond a transformer (backlog C72)

@pytest.mark.parametrize('rating_a, passed', [(100, False), (300, True)])
def test_rated_current_is_referred_to_the_voltage_of_the_line(monkeypatch, rating_a, passed):
    # 10 A at 11 kV is 265 A at 0.415 kV. The other checks are set to pass
    monkeypatch.setattr(lineprotection, 'sure_trip_current', lambda model: 10)
    monkeypatch.setattr(lineprotection.LineProtection, '_short_circuit', lambda *args: None)
    net, k = network(('G1', 'grid', [1]), ('Q1', 'circuitbreaker', [1, 2]), ('T1', 'transformer', [2, 3]),
                     ('W1', 'line_cable', [3, 4]), ('X1', 'load', [4]))
    fields = net.model.base_elements[k['W1']].fields
    fields['max_i_ka']['value'], fields['df']['value'], fields['parallel']['value'] = rating_a/1000, 1, 1
    device = net.model.base_elements[k['Q1']]
    device.fields['In']['value'] = 10
    device.res_fields = {'vn_kv': {'value': 11}}
    faults = {code: {'value': 5} for code in ('ikss_ka_3ph_max', 'ikss_ka_1ph_max')}
    nodes = {g: dict(faults, vn_kv={'value': 0.415 if g > 2 else 11}) for g in (1, 2, 3, 4)}
    passes, fails = _rules_on(net, nodes, [LINE_PROTECTION])
    assert (k['W1'] in passes.get(LINE_PROTECTION, ())) == passed
    assert (k['W1'] in fails.get(LINE_PROTECTION, ())) != passed

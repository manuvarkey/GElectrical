# SPDX-License-Identifier: GPL-3.0-or-later
"""Missing data gives *Not checked* with a reason, not *Failed* (ADR 0065 D3).

Decisions of the owner (2026-12-23): a breaker or fuse without a trip curve
still fails the rule (D1), and so does a rule input that finds no element
at all, such as no protective device above a line. A check that passed only
because a value was missing is Not checked too."""

import pytest

from gelectrical.model import project  # noqa: F401  (import order: model before elementmodel)
from gelectrical.model import rulescheck
from gelectrical.model.analysiscontext import AnalysisContext
from gelectrical.model.ruleinfo import split_message

from .test_network_lookup import network
from .test_selectivity import _Node, _radial_mcbs

LOADING = 'Line loading % < 100%'
BREAKING = 'Device breaking capacity > Maximum fault current'
LINE_PROTECTION = 'Line protection by upstream breaker'
THREE_PHASE = 'Three phase load connected to three phase line'


def _check(model, captions):
    rules = {caption: rulescheck.RULES[caption] for caption in captions}
    return rulescheck.rules_check(AnalysisContext(model), {}, {}, rules)


def _with_nodes(net, nodes):
    net.model.node_elements = {(0, gnode): _Node(results) for gnode, results in nodes.items()}
    return net.model


def test_a_missing_result_is_not_checked_with_its_reason():
    # No analysis results: the loading of W1 is not known
    net, k = network(('G1', 'grid', [1]), ('Q1', 'circuitbreaker', [1, 2]), ('W1', 'line_cable', [2, 3]),
                     ('X1', 'load', [3]))
    passed, failed, not_checked = _check(net.model, [LOADING])
    assert passed == {} and failed == {}
    assert not_checked == {LOADING: {k['W1']: 'analysis results'}}


def test_a_missing_input_names_the_value():
    # Q2 has no breaking capacity Isc; the fault level below it is known
    net, k, nodes = _radial_mcbs()
    net.model.base_elements[k['Q2']].fields['Isc']['value'] = None
    passed, failed, not_checked = _check(_with_nodes(net, nodes), [BREAKING])
    assert k['Q2'] not in passed.get(BREAKING, ()) and k['Q2'] not in failed.get(BREAKING, ())
    assert not_checked[BREAKING][k['Q2']] == 'Isc'
    # Q1 has its data and is checked as before
    assert k['Q1'] in passed.get(BREAKING, set()) | failed.get(BREAKING, set())


def test_a_device_without_a_trip_curve_still_fails():
    net, k, nodes = _radial_mcbs()
    net.model.base_elements[k['Q2']].line_protection_model = None
    passed, failed, not_checked = _check(_with_nodes(net, nodes), [LINE_PROTECTION])
    assert k['W2'] in failed[LINE_PROTECTION]
    assert k['W2'] not in not_checked.get(LINE_PROTECTION, {})


def test_no_device_above_still_fails():
    net, k = network(('G1', 'grid', [1]), ('W1', 'line_cable', [1, 2]), ('X1', 'load', [2]))
    passed, failed, not_checked = _check(net.model, [LINE_PROTECTION])
    assert failed == {LINE_PROTECTION: {k['W1']}} and not_checked == {}


def test_a_pass_on_missing_data_is_not_checked():
    # The poles of Q1 are not given: before, the empty value was "not in" the
    # single phase list and V-04 passed
    net, k = network(('G1', 'grid', [1]), ('Q1', 'circuitbreaker', [1, 2]), ('X1', 'load', [2]))
    net.model.base_elements[k['Q1']].fields['poles']['value'] = None
    passed, failed, not_checked = _check(net.model, [THREE_PHASE])
    assert passed == {} and failed == {}
    assert not_checked == {THREE_PHASE: {k['X1']: 'Poles of Q1'}}


def test_messages_have_a_not_checked_group():
    net, k = network(('G1', 'grid', [1]), ('Q1', 'circuitbreaker', [1, 2]), ('W1', 'line_cable', [2, 3]),
                     ('W2', 'line_cable', [3, 4]), ('X1', 'load', [4]))
    not_checked = {LOADING: {k['W1']: 'analysis results', k['W2']: 'analysis results'}}
    data = rulescheck.get_message_data_struct(net.model, {}, {}, {}, not_checked)
    assert list(data) == ['Electrical Rules Check - Failed', 'Electrical Rules Check - Not checked',
                          'Electrical Rules Check - Passed']
    ((message, elements),) = data['Electrical Rules Check - Not checked']
    assert message == {'message': 'L-02 Line loading % < 100%\nStandard: IEC 60364-4-43 433.1\n'
                                  'Missing data: analysis results\nElements: W1, W2', 'type': 'info'}
    assert sorted(elements[0][1]) == sorted((k['W1'], k['W2']))
    assert split_message(message['message']) == ('Line loading % < 100%', 'W1, W2')


def test_one_message_for_each_reason():
    net, k = network(('G1', 'grid', [1]), ('Q1', 'circuitbreaker', [1, 2]), ('W1', 'line_cable', [2, 3]),
                     ('W2', 'line_cable', [3, 4]), ('X1', 'load', [4]))
    not_checked = {LOADING: {k['W1']: 'analysis results', k['W2']: 'Iz'}}
    data = rulescheck.get_message_data_struct(net.model, {}, {}, {}, not_checked)
    texts = sorted(message['message'].split('\n')[-2:][0] for message, _ in data['Electrical Rules Check - Not checked'])
    assert texts == ['Missing data: Iz', 'Missing data: analysis results']


def test_no_not_checked_group_when_everything_was_checked():
    net, k = network(('G1', 'grid', [1]), ('W1', 'line_cable', [1, 2]), ('X1', 'load', [2]))
    data = rulescheck.get_message_data_struct(net.model, {}, {LOADING: {k['W1']}}, {}, {})
    assert list(data) == ['Electrical Rules Check - Failed', 'Electrical Rules Check - Passed']


def test_earthing_rules_check_reports_not_checked():
    from gelectrical.model import earthingrules as er
    from .test_earthing import mcb, radial, rules
    net, k = radial(trafo_system='TT', device=mcb('Q1', 16))
    result = rules(net, net.build())
    assert k['X1'] in result[er.E10]['fail']
    assert result[er.E10]['not_checked'] == {}


DISC_LINE = rulescheck.DISC_LINE


def test_disconnection_without_fault_currents_in_the_zone_names_the_device(monkeypatch):
    # The fault currents at W2 are known, those in the zone of the device above are
    # not: the disconnection time cannot be checked
    from gelectrical.model.faultzones import FaultZones
    from gelectrical.model.protectionduty import LINE_EARTH
    net, k, nodes = _radial_mcbs()
    model = _with_nodes(net, nodes)
    monkeypatch.setattr(FaultZones, 'node_min_faults', lambda self, gnode: {} if gnode == 'no' else {LINE_EARTH: 2.0})
    monkeypatch.setattr(FaultZones, 'zone_nodes', lambda self, dkey: {'no'})
    passed, failed, not_checked = _check(model, [DISC_LINE])
    assert not_checked[DISC_LINE][k['W2']] == 'smallest earth fault current in the circuit of Q2'
    assert k['W2'] not in failed.get(DISC_LINE, ())


def test_disconnection_without_fault_currents_names_the_place():
    # The nodes have results, but no fault current the disconnection check
    # can use (the nodes of this network carry no fault zone results)
    net, k, nodes = _radial_mcbs()
    passed, failed, not_checked = _check(_with_nodes(net, nodes), [DISC_LINE])
    assert not_checked[DISC_LINE][k['W2']] == 'short circuit results at the load end of W2'


def test_a_line_without_a_load_end_still_fails(monkeypatch):
    # Both nodes of W2 on its source side: no fault at its load end can be
    # found. That is not missing data, and the rule fails as before.
    from gelectrical.model.topology import NetworkTopology as Topology, Sides
    net, k, nodes = _radial_mcbs()
    model = _with_nodes(net, nodes)
    sides = Topology.sides
    monkeypatch.setattr(Topology, 'sides', lambda self, ekey: Sides(frozenset({5, 6}), frozenset())
                        if ekey == k['W2'] else sides(self, ekey))
    passed, failed, not_checked = _check(model, [DISC_LINE])
    assert k['W2'] in failed[DISC_LINE]
    assert k['W2'] not in not_checked.get(DISC_LINE, {})


def test_a_field_the_element_type_does_not_have_keeps_the_old_verdict():
    # A plain switch has no poles field, so its poles can never be entered.
    # The value is None, as before: V-04 passes on it as it did, and is not
    # listed as Not checked.
    net, k = network(('G1', 'grid', [1]), ('Q1', 'circuitbreaker', [1, 2]), ('X1', 'load', [2]))
    del net.model.base_elements[k['Q1']].fields['poles']
    passed, failed, not_checked = _check(net.model, [THREE_PHASE])
    assert not_checked == {} and failed == {}
    assert passed == {THREE_PHASE: {k['X1']}}

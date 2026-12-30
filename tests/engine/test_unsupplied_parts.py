# SPDX-License-Identifier: GPL-3.0-or-later
"""Parts of the network that no grid or generator feeds (backlog C147): no load flow result, a note
that says why, and *Not checked* in the rules that need the result. The part with a supply keeps
its values and verdicts."""

import math
import os
from types import SimpleNamespace

import pytest

from gelectrical.analysis import pipeline
from gelectrical.core import constants
from gelectrical.core.fields import new_project_settings
from gelectrical.elementmodel import busbar, line, load, switch, transformer
from gelectrical.model.analysiscontext import AnalysisContext
from gelectrical.model.project import ProjectModel
from gelectrical.model.rulescheck import check_rules, electrical_rules
from gelectrical.model.studies import LoadFlowStudy, PowerNetworks, TimeSeriesStudy
from gelectrical.model.studies.choice import unsolved_messages
from gelectrical.model.studyresults import NOTE_NO_SUPPLY, StudyResults
from gelectrical.model.zonesolver import ReturnPathModel
from gelectrical.persistence import gepro

from .test_circuit_phases import ROOT, breaker, key, load_1ph, make, network, source, wire

REASON = 'load flow result, as there is no supply from a grid or generator'
# The rules that read a load flow result. V-09 and V-10 are for a generator in service, so for a part with a supply
LOAD_FLOW_RULES = ('L-02', 'L-03', 'L-07', 'T-01', 'V-01', 'V-11')
METHODS = ('Power flow', 'Power flow with diversity', 'Time series')
RUNS = pytest.mark.parametrize('method, three_phase', [(method, three_phase) for method in METHODS for three_phase in (False, True)])


def cable(ref, **values):
    """A cable with a neutral, so that L-07 applies to it"""
    element = line.LTCableIEC(project_settings=new_project_settings())
    for code, value in {'ref': ref, 'length_km': 0.01, **values}.items():
        element.fields[code]['value'] = value
    return element


def building(ref):
    return make(load.Load, ref=ref, sn_kva=5, cos_phi=0.8)


def unit(ref='T1'):
    return make(transformer.Transformer, ref=ref, vn_hv_kv=0.415, vn_lv_kv=0.415, vn_lv_sys_kv=0.415, sn_mva=0.1)


def unit_1ph(ref='T1'):
    return make(transformer.SinglePhaseTransformer, ref=ref, phase='A', sn_kva=10, vn_hv_kv=0.23, vn_lv_kv=0.23, vk_percent=3,
                p_load_w=210, p_iron_w=130, i0_percent=3)


def live(*parts):
    """``parts`` beside a part with a supply: grid, 1, W1, 2, X1"""
    return network((source(), 1), (cable('W1'), 1, 2), (building('X1'), 2), *parts)


def analyse(net, method='Power flow', three_phase=False, profiles=None, limits=None):
    """``(StudyResults, {(rule, ref): (status, reason)})`` of the load flow and the rules that read it.
    ``profiles``: the load profiles of a time series. ``limits``: ``{code: value}`` of the rules settings"""
    power, return_path = PowerNetworks(net, 50, 'load_flow').load_flow, ReturnPathModel(net, 50, 100)
    net.two_wire.set_node_voltages(power.node_voltages)
    results = StudyResults()
    results.add_network(power.node_voltages, power.elements, net.circuit_phases, net.two_wire)
    if method == 'Time series':
        results.add_time_series(TimeSeriesStudy(power, return_path, profiles or constants.default_load_profile(), three_phase).run())
    else:
        results.add_load_flow(LoadFlowStudy(power, return_path, three_phase, method == 'Power flow with diversity').run())
    results.copy_to_elements(net)
    context = AnalysisContext(net, results=results, node_results=results.node_results)
    # The rules read the voltage drop at the node elements, which only a project has otherwise
    net.node_elements = {(0, gnode): SimpleNamespace(code='element_node', fields={}, res_fields=fields)
                         for gnode, fields in results.node_results.items()}
    settings = new_project_settings()
    for code, value in (limits or {}).items():
        settings['Rules Check'][code]['value'] = value
    rules = {caption: rule for caption, rule in electrical_rules.items() if rule.id in LOAD_FLOW_RULES}
    found = check_rules(context, settings['Simulation'], settings['Rules Check'], rules)
    return results, {(result.rule.id, net.base_elements[result.ekey].fields['ref']['value']): (result.status, result.reason)
                     for result in found}


def values_of(results):
    """All values that the load flow gave, without those of the earthing and the network"""
    return [value for flow in results.load_flow.elements.values() for value in flow.values.values()] + [
        value for node in results.load_flow.nodes.values() for value in node.values()]


def has_nan(value):
    return any(map(has_nan, value)) if isinstance(value, (list, tuple)) else isinstance(value, float) and math.isnan(value)


def assert_no_supply(net, results, rules, refs, nodes, three_phase):
    """The elements ``refs`` and the ``nodes``, and no others, have no result, only the note"""
    ekeys = {key(net, ref) for ref in refs}
    noted = {ekey for ekey, fields in results.element_results.items() if 'load_flow_note' in fields}
    assert noted == ekeys
    assert {gnode for gnode, fields in results.node_results.items() if 'load_flow_note' in fields} == set(nodes)
    for fields in [results.element_results[ekey] for ekey in ekeys] + [results.node_results[gnode] for gnode in nodes]:
        assert fields['load_flow_note']['value'] == NOTE_NO_SUPPLY
        assert set(fields) <= {'load_flow_note', 'vn_kv', 'vn_curves_kv', 'circuit_phases'}
    assert not set(nodes) & set(results.load_flow.nodes) and not ekeys & set(results.load_flow.elements)
    assert not has_nan(values_of(results))
    # Each rule that reads a load flow result says so, and the others keep their verdict
    for (rule, ref), (status, reason) in rules.items():
        if ref in refs:
            assert status == 'not_checked' and reason.startswith(REASON), (rule, ref)
        else:
            assert status == 'passed', (rule, ref, reason)
    lines = {ref for ref in refs if net.base_elements[key(net, ref)].code in constants.LINE_ELEMENT_CODES}
    for ref in lines:
        assert {('L-02', ref), ('L-03', ref)} <= set(rules)
        # The neutral current is a result of an unbalanced run only
        assert (('L-07', ref) in rules) == three_phase
    # The message is one of the diagnostics
    assert unsolved_messages(net, results.load_flow.unsolved) == []


@RUNS
def test_behind_an_open_switch(method, three_phase):
    behind = [(breaker('Q2', closed=False), 2, 3), (make(busbar.BusBar, ref='B3', DF=0.5), 3), (cable('W3'), 3, 4),
              (building('X4'), 4)]
    net = live(*behind)
    results, rules = analyse(net, method, three_phase)
    assert_no_supply(net, results, rules, {'W3', 'X4', 'B3'}, {3, 4}, three_phase)
    assert rules['V-01', 'X4'] == rules['V-11', 'X4'] == ('not_checked', REASON + ' at the source end')
    # The part with a supply is the same as alone
    alone, rules_alone = analyse(live(), method, three_phase)
    assert {gnode: results.load_flow.nodes[gnode] for gnode in (1, 2)} == alone.load_flow.nodes
    for ref in ('G1', 'W1', 'X1'):
        assert results.element_results[key(net, ref)] == alone.element_results[key(net, ref)]
    assert {rule: verdict for rule, verdict in rules.items() if rule[1] in ('W1', 'X1')} == rules_alone


@RUNS
def test_a_load_alone(method, three_phase):
    net = live((building('X3'), 3))
    results, rules = analyse(net, method, three_phase)
    assert_no_supply(net, results, rules, {'X3'}, {3}, three_phase)


@RUNS
def test_a_line_connected_at_neither_end(method, three_phase):
    net = live((cable('W3'), 3, 4))
    results, rules = analyse(net, method, three_phase)
    assert_no_supply(net, results, rules, {'W3'}, {3, 4}, three_phase)


@pytest.mark.parametrize('three_phase', [False, True])
def test_a_line_connected_at_one_end_has_a_supply(three_phase):
    """It has a voltage and no load, so its 0 is a result"""
    net = live((cable('W3'), 2, 3))
    results, rules = analyse(net, three_phase=three_phase)
    assert_no_supply(net, results, rules, set(), set(), three_phase)
    assert results.element_results[key(net, 'W3')]['loading_percent_max']['value'] == pytest.approx(0, abs=0.1)
    assert results.load_flow.nodes[3]


@RUNS
@pytest.mark.parametrize('behind_unit', [False, True])
def test_a_line_out_of_service(behind_unit, method, three_phase):
    """What it fed has no result, and neither has the line itself"""
    start = [(unit_1ph(), 2, 3)] if behind_unit else [(breaker('Q2'), 2, 3)]
    net = live(*start, (cable('W4', in_service=False), 3, 4), (cable('W5'), 4, 5), (load_1ph('X5', 'A'), 5))
    results, rules = analyse(net, method, three_phase)
    assert_no_supply(net, results, rules, {'W4', 'W5', 'X5'}, {4, 5}, three_phase)


@RUNS
def test_a_line_out_of_service_between_parts_with_a_supply(method, three_phase):
    """Its 0 is a result"""
    net = live((source(ref='G2'), 3), (cable('W3', in_service=False), 2, 3))
    results, rules = analyse(net, method, three_phase)
    assert_no_supply(net, results, rules, set(), set(), three_phase)
    assert results.element_results[key(net, 'W3')]['loading_percent_max']['value'] == 0


@pytest.mark.parametrize('three_phase', [False, True])
def test_a_line_out_of_service_between_two_parts_without_supply(three_phase):
    net = live((building('X3'), 3), (cable('W3', in_service=False), 3, 4), (building('X4'), 4))
    results, rules = analyse(net, three_phase=three_phase)
    assert_no_supply(net, results, rules, {'X3', 'W3', 'X4'}, {3, 4}, three_phase)


@RUNS
def test_a_transformer_without_supply(method, three_phase):
    net = live((unit(), 3, 4), (cable('W4'), 4, 5), (building('X5'), 5))
    results, rules = analyse(net, method, three_phase)
    assert_no_supply(net, results, rules, {'T1', 'W4', 'X5'}, {3, 4, 5}, three_phase)
    assert rules['T-01', 'T1'] == ('not_checked', REASON)


@pytest.mark.parametrize('three_phase', [False, True])
@pytest.mark.parametrize('position', [1, 2])
def test_a_changeover_switch_to_the_other_source(position, three_phase):
    """Only the way that is not selected has no supply, and nothing if both have one"""
    def parts(second):
        return [(source(ref='G1'), 1), *second, (cable('W3'), 3, 4), (building('X4'), 4),
                (make(switch.ChangeOver, ref='K1', position=position), 5, 1, 4), (cable('W5'), 5, 6), (building('X6'), 6)]
    net = network(*parts([(source(ref='G2'), 3)]))
    results, rules = analyse(net, three_phase=three_phase)
    assert_no_supply(net, results, rules, set(), set(), three_phase)
    # Without the second grid
    net = network(*parts([]))
    results, rules = analyse(net, three_phase=three_phase)
    if position == 1:
        assert_no_supply(net, results, rules, {'W3', 'X4'}, {3, 4}, three_phase)
    else:
        assert_no_supply(net, results, rules, {'W3', 'X4', 'W5', 'X6'}, {3, 4, 5, 6}, three_phase)


@RUNS
def test_a_single_phase_transformer_whose_primary_has_no_supply(method, three_phase):
    net = live((breaker('Q3', closed=False), 2, 3), (unit_1ph(), 3, 4), (cable('W4'), 4, 5), (load_1ph('X5'), 5))
    results, rules = analyse(net, method, three_phase)
    assert_no_supply(net, results, rules, {'T1', 'W4', 'X5'}, {3, 4, 5}, three_phase)
    assert {('T-01', 'T1'), ('V-01', 'X5')} <= set(rules)


@RUNS
def test_an_open_switch_behind_a_single_phase_transformer(method, three_phase):
    net = live((unit_1ph(), 2, 4), (breaker('Q4', closed=False), 4, 5), (cable('W5'), 5, 6), (load_1ph('X6'), 6))
    results, rules = analyse(net, method, three_phase)
    assert_no_supply(net, results, rules, {'W5', 'X6'}, {5, 6}, three_phase)
    assert rules['T-01', 'T1'][0] == 'passed'


# Projects

def project_verdicts(name, method, three_phase):
    model = ProjectModel()
    gepro.load_project(model, os.path.join(ROOT, 'tests', 'projects', name + '.gepro'))
    model.fields['Simulation']['power_flow_3ph']['value'] = three_phase
    result = pipeline.run_analysis(model, pipeline.AnalysisSettings(pf_method=method))
    pipeline.run_rules_check(model)
    elements = model.networkmodel.base_elements
    return model, result, {(entry.rule.id, elements[entry.ekey].fields['ref']['value']): (entry.status, entry.reason)
                           for entry in model.analysis.rule_results}


@RUNS
def test_project_with_parts_without_supply(method, three_phase):
    model, result, rules = project_verdicts('cov_multisheet', method, three_phase)
    no_supply = {rule for rule, (_status, reason) in rules.items() if reason.startswith(REASON)}
    assert {('L-02', 'W14'), ('L-03', 'W14'), ('V-01', 'X13'), ('V-01', 'X14'), ('V-11', 'X13'), ('V-11', 'X14')} <= no_supply
    assert {ref for _rule, ref in no_supply} <= {'W13', 'W14', 'X13', 'X14'}
    # The rules for protection are checked there as before
    assert rules['L-04', 'W14'][0] != 'not_checked'
    # One message for each part, and no second one from the load flow
    messages = [entry[0]['message'] for entries in result.diagnostics.values() for entry in entries]
    assert len([text for text in messages if text.startswith('No grid or generator in service supplies')]) == 2

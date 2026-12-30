# SPDX-License-Identifier: GPL-3.0-or-later
"""A part of the network that nothing gives a nominal voltage (backlog C153): no grid, generator
or transformer in it, and no open switch or line out of service to a part with one. It must not
stop the calculation of the other parts, and no made-up voltage may be shown."""

import os

import pytest

from gelectrical.analysis import pipeline  # noqa: F401  (loaded first: importing an element alone is circular)
from gelectrical.core import constants
from gelectrical.elementmodel import busbar, generator, load
from gelectrical.model.project import ProjectModel
from gelectrical.model.ruleinfo import NO_INVERTER_FAULT
from gelectrical.model.studies import PowerNetworks, run_diagnostics
from gelectrical.model.studyresults import NOTE_NO_REFERENCE, NOTE_NO_SUPPLY
from gelectrical.persistence import gepro
from gelectrical.reports import networkgraphs

from .test_circuit_phases import ROOT, breaker, key, make, network
from .test_no_fault_current_without_supply import analyse, grid, supplied, trunking
from .test_no_fault_current_without_supply import breaker as rated_breaker
from .test_unsupplied_parts import METHODS, building, cable

NO_SUPPLY = 'No grid or generator in service supplies'


def bar(ref, **values):
    return make(busbar.BusBar, ref=ref, **values)


def inverter(ref):
    return make(generator.StaticGenerator, ref=ref)


def diagnose(net):
    """``(texts, code)`` of the diagnostics"""
    messages, code = run_diagnostics(PowerNetworks(net, 50, 'load_flow').load_flow)
    return [text['message'] if isinstance(text, dict) else text for text, _model in messages], code


PARTS = {
    'busbar alone': [(bar('B9'), 11)],
    'busbar, line and load': [(bar('B9'), 11), (cable('W9'), 11, 12), (building('X9'), 12)],
    'without a busbar': [(cable('W9'), 11, 12), (building('X9'), 12)],
    'two parts and an open switch': [(bar('B9'), 11), (breaker('Q9', closed=False), 11, 12), (bar('B10'), 12), (building('X9'), 12)],
    'motor and bus trunking': [(bar('B9'), 11), (trunking('W9'), 11, 12), (make(load.Motor3ph, ref='M9'), 12)],
    'inverter': [(bar('B9'), 11), (inverter('PV9'), 11), (cable('W9'), 11, 12), (building('X9'), 12)],
}


@pytest.mark.parametrize('name', PARTS)
def test_the_part_with_a_supply_is_calculated(name):
    net = network(*supplied(), *PARTS[name])
    dead = {gnode for gnode in net.global_nodes if gnode > 10}
    # Step 1: only the message about the supply, once for each part, and no error
    texts, code = diagnose(net)
    assert code == constants.WARNING
    assert len([text for text in texts if text.startswith(NO_SUPPLY)]) == (2 if name.startswith('two parts') else 1)
    assert not [text for text in texts if 'nominal voltage' in text]
    # Step 2: the other part has the same results and verdicts as alone
    context, rules = analyse(net)
    alone_context, alone = analyse(network(*supplied()))
    for gnode in (1, 2, 3):
        assert context.results.node_results[gnode] == alone_context.results.node_results[gnode]
    assert {rule: verdict for rule, verdict in rules.items() if rule[1] in ('G1', 'Q1', 'W1', 'X1')} == alone
    # Step 3: no voltage and a note in the part without a supply
    assert context.results.node_results.keys() == net.global_nodes
    for gnode in dead:
        fields = context.results.node_results[gnode]
        assert 'vn_kv' not in fields and context.earthing.node_voltage(gnode) is None
        assert fields['load_flow_note']['value'] == (NOTE_NO_REFERENCE if name == 'inverter' else NOTE_NO_SUPPLY)
    for ekey, element in net.base_elements.items():
        if set(net.element_nodes(ekey)) <= dead:
            assert 'vn_kv' not in element.res_fields


@pytest.mark.parametrize('name', ['busbar, line and load', 'inverter'])
def test_without_any_supply_the_calculation_stops(name):
    texts, code = diagnose(network(*PARTS[name]))
    assert code == constants.ERROR
    assert [text for text in texts if text.startswith(NO_SUPPLY)] and not [text for text in texts if 'nominal voltage' in text]


def test_an_invalid_voltage_in_a_part_with_a_supply_is_still_critical():
    texts, code = diagnose(network((grid(vn_kv=0), 1), (cable('W1'), 1, 2), (building('X1'), 2), *PARTS['busbar, line and load']))
    assert code == constants.ERROR
    # The nodes 11 and 12 have no supply, and are not named
    named = [text.split('Nodes: ')[1] for text in texts if text.startswith('The nominal voltage here is not known')]
    assert sorted(named) == ['1', '2']


def test_an_invalid_value_in_a_part_with_a_supply_is_still_critical():
    texts, code = diagnose(network((grid(), 1), (cable('W1', length_km=0), 1, 2), (building('X1'), 2), *PARTS['busbar alone']))
    assert code == constants.ERROR
    assert [text for text in texts if text.startswith('A value is missing or not possible') and text.endswith('W1')]


def test_different_voltages_with_a_supply_are_still_critical():
    net = network((grid(), 1), (grid(ref='G2', vn_kv=11), 2), (breaker('Q1', closed=False), 1, 2), *PARTS['busbar alone'])
    texts, code = diagnose(net)
    assert code == constants.ERROR
    assert [text for text in texts if text.startswith('The nominal voltage')]


def test_behind_an_open_switch_the_voltage_is_that_of_the_other_side():
    net = network(*supplied(), (breaker('Q9', closed=False), 3, 11), (bar('B9'), 11))
    context, _rules = analyse(net)
    assert net.base_elements[key(net, 'B9')].res_fields['vn_kv']['value'] == 0.415
    assert context.results.node_results[11]['vn_kv']['value'] == 0.415


@pytest.mark.parametrize('three_phase', [False, True])
@pytest.mark.parametrize('method', METHODS)
def test_project_with_a_part_without_voltage(method, three_phase):
    model = ProjectModel()
    gepro.load_project(model, os.path.join(ROOT, 'tests', 'projects', 'edge', 'islanded.gepro'))
    model.fields['Simulation']['power_flow_3ph']['value'] = three_phase
    result = pipeline.run_analysis(model, pipeline.AnalysisSettings(pf_method=method))
    pipeline.run_rules_check(model)
    assert result.completed
    texts = [entry[0]['message'] if isinstance(entry[0], dict) else entry[0]
             for entries in result.diagnostics.values() for entry in entries]
    assert len([text for text in texts if text.startswith(NO_SUPPLY)]) == 1
    assert not [text for text in texts if 'nominal voltage' in text]
    # The rules that need results are not checked in the part without a supply, and checked in the other
    elements = model.networkmodel.base_elements
    verdicts = {(entry.rule.id, elements[entry.ekey].fields['ref']['value']): entry.status for entry in model.analysis.rule_results}
    for rule in ('L-02', 'L-03', 'L-05', 'L-06', 'L-09', 'P-01'):
        assert verdicts[rule, 'W2'] == 'not_checked'
    assert verdicts['V-01', 'X2'] == verdicts['P-02', 'X3'] == 'not_checked'
    assert verdicts['L-02', 'W1'] == verdicts['V-01', 'X1'] == 'passed'
    # The network graph has no voltage at these nodes
    graph = networkgraphs.power_graph(model)
    unknown = model.power_networks.load_flow.unknown_voltages
    assert len(unknown) == 2 and list(graph.colours.values()) == ['0.415 kV']
    for gnode in unknown:
        assert graph.items['n', gnode].colour == '' and not [text for text in graph.items['n', gnode].lines if 'kV' in text]


@pytest.mark.parametrize('rated_a, status', [(32, 'not_checked'), (400, 'failed')])
def test_overload_protection_is_checked_without_a_voltage(rated_a, status):
    """The breaker and the line have the same voltage, so their currents can be compared"""
    parts = [(inverter('PV2'), 5), (rated_breaker('Q2', In=rated_a), 5, 6), (cable('W2'), 6, 7), (building('X2'), 7)]
    context, rules = analyse(network(*supplied(), *parts))
    assert 'vn_kv' not in context.results.node_results[5]
    assert rules['L-04', 'W2'][0] == status
    expected = NO_INVERTER_FAULT + '. The overload protection is sufficient' if status == 'not_checked' else 'Overload:'
    assert rules['L-04', 'W2'][1].startswith(expected)

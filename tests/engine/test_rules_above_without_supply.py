# SPDX-License-Identifier: GPL-3.0-or-later
"""Rules that look for a device above, and rules on the voltages of an earth fault on the high
voltage side, in a part of the network that no grid or generator feeds (backlog C152).

Test projects with one switch opened or one source taken out."""

import os

import pytest

from gelectrical.analysis import pipeline
from gelectrical.elementmodel.generator import SinglePhaseStaticGenerator, StaticGenerator
from gelectrical.model.project import ProjectModel
from gelectrical.model.ruleinfo import NO_DEVICE_ABOVE, NO_EARTHING_SYSTEM, NO_HV_FAULT
from gelectrical.persistence import gepro

from .test_circuit_phases import make, network
from .test_no_fault_current_without_supply import analyse, breaker, building, cable, supplied

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
NO_DEVICE = ('not_checked', NO_DEVICE_ABOVE)
NO_VOLTAGE = ('not_checked', NO_HV_FAULT)


def verdicts(name, **changes):
    """``{(rule, ref): (status, reason)}`` of a project. ``changes``: ``{ref: (field, value)}``, with _ for -"""
    model = ProjectModel()
    gepro.load_project(model, os.path.join(ROOT, *name.split('/')) + '.gepro')
    changes = {ref.replace('_', '-'): change for ref, change in changes.items()}
    changed = set()
    for page in model.drawing_models:
        for element in page.elements:
            ref = element.fields['ref']['value'] if 'ref' in element.fields else None
            if ref in changes:
                code, value = changes[ref]
                element.fields[code]['value'] = value
                changed.add(ref)
    assert changed == set(changes)
    pipeline.run_analysis(model, pipeline.AnalysisSettings())
    pipeline.run_rules_check(model)
    elements = model.networkmodel.base_elements
    return {(entry.rule.id, elements[entry.ekey].fields['ref']['value']): (entry.status, entry.reason)
            for entry in model.analysis.rule_results}


OPEN, OUT = ('closed', False), ('in_service', False)


def test_a_missing_rcd_is_a_warning_only_with_a_supply():
    name = 'tests/projects/cov_earthing'
    assert verdicts(name)['E-10', 'X5'][0] == 'warning'
    assert verdicts(name, Q7=OPEN)['E-10', 'X5'] == NO_DEVICE


@pytest.mark.parametrize('name, change, ref', [
    ('tests/projects/cov_earth_topology', {'G4': OUT}, 'X4'),
    ('tests/circuit_phases/circuit_phases', {'Q5': OPEN}, 'X5')])
def test_socket_circuits_without_a_known_breaker(name, change, ref):
    """E-13 is for circuits up to a rated current, which is that of the breaker above. Without a supply
    it is not known, also where a breaker is on the way of a changeover switch that is not selected (C156)"""
    assert verdicts(name)['E-13', ref][0] == 'warning'
    assert ('E-13', ref) not in verdicts(name, **change)


def test_three_phase_load_and_the_poles_of_the_device_above():
    parts = [(breaker('Q9', closed=False), 3, 5), (cable('W2'), 5, 6), (building('X2'), 6)]
    _context, rules = analyse(network(*supplied(), *parts))
    assert rules['V-04', 'X2'] == NO_DEVICE
    assert rules['V-04', 'X1'][0] == 'passed'
    # With a supply and no device above there is nothing to check, so it passes as before
    _context, rules = analyse(network(supplied()[0], (cable('W1'), 1, 2), (building('X1'), 2)))
    assert rules['V-04', 'X1'][0] == 'passed'


@pytest.mark.parametrize('inverter', [StaticGenerator, SinglePhaseStaticGenerator])
def test_a_part_with_inverters_only(inverter):
    parts = [(breaker('Q9', closed=False), 3, 5), (make(inverter, ref='PV2'), 5), (cable('W2'), 5, 6), (building('X2'), 6)]
    _context, rules = analyse(network(*supplied(), *parts))
    assert rules['V-04', 'X2'] == NO_DEVICE


def test_voltages_of_an_hv_earth_fault_without_any_supply():
    """B23 and B24 are behind a transformer. Its high voltage side has no supply without G4"""
    boards = [('E-22', 'B23'), ('E-15', 'B24'), ('E-22', 'B24')]
    before, after = verdicts('tests/projects/cov_neutral_currents'), verdicts('tests/projects/cov_neutral_currents', G4=OUT)
    for board in boards:
        assert before[board][0] in ('passed', 'failed'), board
        assert after[board] == NO_VOLTAGE, board


@pytest.mark.parametrize('name, switch', [('sample_files/sample', 'A1_Q1'), ('tests/projects/cov_earth_topology', 'Q4')])
def test_voltages_of_an_hv_earth_fault_with_a_supply_behind_an_open_lv_switch(name, switch):
    """The protective conductor brings the voltage behind the open switch, so these rules are still checked"""
    before, after = [{rule: status for rule, (status, _reason) in rules.items() if rule[0] in ('E-15', 'E-22')}
                     for rules in (verdicts(name), verdicts(name, **{switch: OPEN}))]
    assert before.keys() == after.keys() and 'not_checked' not in after.values()
    # Uf of the sample is 2990 V, with the switch closed or open
    if switch == 'A1_Q1':
        assert before['E-15', 'A1-B1'] == after['E-15', 'A1-B1'] == 'failed'


def test_pen_conductor_without_a_known_earthing_system():
    """The earthing system follows from the source. W1 has a supply in TN-S, W2 has none (E-21)"""
    found = verdicts('tests/projects/edge/islanded')
    assert found['E-21', 'W1'][0] == 'warning'
    assert found['E-21', 'W2'] == ('not_checked', NO_EARTHING_SYSTEM)

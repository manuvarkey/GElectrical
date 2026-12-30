# SPDX-License-Identifier: GPL-3.0-or-later
"""Rules that need a fault current, in a part of the network that no grid or generator feeds
(backlog C150): *Not checked*, never passed or failed. Where there is a supply, a fault current
of 0 or one too small to trip a device still fails."""

from types import SimpleNamespace

import pytest

from gelectrical.analysis import pipeline  # noqa: F401  (loaded first: importing an element alone is circular)
from gelectrical.core.fields import new_project_settings
from gelectrical.elementmodel import line, load, switch, transformer
from gelectrical.elementmodel.generator import Generator, SinglePhaseStaticGenerator, StaticGenerator
from gelectrical.model.analysiscontext import AnalysisContext
from gelectrical.model.coordinationstudy import study
from gelectrical.model.ruleinfo import NO_DEVICE_ABOVE, NO_FAULT_CURRENT, NO_INVERTER_FAULT
from gelectrical.model.rulescheck import RULES, check_rules
from gelectrical.model.studies import EarthFaultStudy, FaultSettings, LoadFlowStudy, PowerNetworks, SymmetricalFaultStudy
from gelectrical.model.studyresults import StudyResults
from gelectrical.model.zonesolver import ReturnPathModel

from .test_circuit_phases import key, load_1ph, make, network, source
from .test_circuit_phases import breaker as any_breaker
from .test_unsupplied_parts import METHODS, building, cable, project_verdicts, unit, unit_1ph

# The rules that need a fault current of the element
FAULT_CURRENT_RULES = {'L-05', 'L-06', 'L-08', 'L-09', 'T-02', 'P-01', 'P-02', 'P-03', 'V-02', 'E-17'}
# Those that need the breaker or fuse above
DEVICE_RULES = {'L-04', 'T-03', 'V-03', 'E-18'}
NO_FAULT = ('not_checked', NO_FAULT_CURRENT)
NO_DEVICE = ('not_checked', NO_DEVICE_ABOVE)
INVERTER = ('not_checked', NO_INVERTER_FAULT)


def breaker(ref, **values):
    return any_breaker(ref, **{'In': 32, 'Isc': 10, **values})


def motor(ref):
    return make(load.Motor3ph, ref=ref)


def trunking(ref):
    element = line.BusTrunking(project_settings=new_project_settings())
    element.fields['ref']['value'] = ref
    return element


def grid(**values):
    return source(**{'s_sc_max_mva': 10, 's_sc_min_mva': 8, **values})


def supplied():
    """A part with a supply: grid, 1, Q1, 2, W1, 3, X1"""
    return [(grid(), 1), (breaker('Q1'), 1, 2), (cable('W1'), 2, 3), (building('X1'), 3)]


def analyse(net):
    """``(context, {(rule, ref): (status, reason)})`` of the load flow, the short circuits and all rules"""
    power, return_path = PowerNetworks(net, 50), ReturnPathModel(net, 50, 100)
    net.two_wire.set_node_voltages(power.load_flow.node_voltages)
    results = StudyResults()
    results.add_network(power.load_flow.node_voltages, power.load_flow.elements, net.circuit_phases, net.two_wire)
    results.add_load_flow(LoadFlowStudy(power.load_flow, return_path, False, False).run())
    results.add_symmetrical_faults(SymmetricalFaultStudy(power.line_fault, FaultSettings()).run())
    results.add_earth_faults(EarthFaultStudy(power.earth_fault, FaultSettings(), return_path).run())
    settings = new_project_settings()
    net.node_elements = {}
    context = AnalysisContext.of_run(net, settings, return_path, results, results.node_results)
    context.write_node_results()
    results.copy_to_elements(net)
    context.write_earthing_results()
    context.write_protection_results()
    # The rules read the faults at the node elements, which only a project has otherwise
    net.node_elements = {(0, gnode): SimpleNamespace(code='element_node', fields={}, res_fields=fields)
                         for gnode, fields in results.node_results.items()}
    found = check_rules(context, settings['Simulation'], settings['Rules Check'], RULES)
    return context, {(result.rule.id, net.base_elements[result.ekey].fields['ref']['value']): (result.status, result.reason)
                     for result in found}


def verdicts_at(rules, refs):
    """The verdicts of the rules that need a fault current or the device above, at the elements ``refs``"""
    return {(rule, ref): verdict for (rule, ref), verdict in rules.items()
            if ref in refs and rule in FAULT_CURRENT_RULES | DEVICE_RULES}


def assert_not_checked(rules, refs):
    """None of these rules passes or fails at the elements ``refs``, and each says why"""
    found = verdicts_at(rules, refs)
    assert found
    for (rule, ref), (status, reason) in found.items():
        assert status == 'not_checked', (rule, ref)
        assert reason.startswith((NO_FAULT_CURRENT, NO_DEVICE_ABOVE)), (rule, ref, reason)


def test_the_rules_that_need_a_fault_current_are_marked():
    marked = {rule.id for rule in RULES.values() if rule.fault_currents}
    assert marked == FAULT_CURRENT_RULES


@pytest.mark.parametrize('start', ['open breaker', 'transformer', 'line out of service'])
def test_a_part_without_supply(start):
    parts = {'open breaker': [(breaker('Q9', closed=False), 3, 5)],
             'transformer': [(breaker('Q9', closed=False), 3, 4), (unit('T9'), 4, 5)],
             'line out of service': [(cable('W9', in_service=False), 3, 5)]}[start]
    # One breaker with a line, a load and a motor
    parts += [(breaker('Q2'), 5, 6), (cable('W2'), 6, 7), (building('X2'), 7), (motor('M2'), 7),
              (trunking('W3'), 7, 8)]
    _context, rules = analyse(network(*supplied(), *parts))
    dead = {'Q2', 'W2', 'X2', 'M2', 'W3'} | ({'T9'} if start == 'transformer' else set()) | (
        {'W9'} if start == 'line out of service' else set())
    assert_not_checked(rules, dead)
    expected = {('L-08', 'W3'), ('L-05', 'W2'), ('L-06', 'W2'), ('L-09', 'W2'), ('P-01', 'W2'), ('P-02', 'X2'), ('P-02', 'M2'),
                ('P-03', 'Q2'), ('V-02', 'M2')} | ({('T-02', 'T9')} if start == 'transformer' else set())
    assert expected <= {rule for rule, verdict in rules.items() if verdict == NO_FAULT}
    # The part with a supply has the same verdicts as alone
    _context, alone = analyse(network(*supplied()))
    assert {rule: verdict for rule, verdict in rules.items() if rule[1] in ('G1', 'Q1', 'W1', 'X1')} == alone
    assert all(status != 'not_checked' for (rule, _ref), (status, _reason) in alone.items() if rule in ('L-05', 'L-06', 'P-01', 'P-02'))


@pytest.mark.parametrize('position', [1, 2])
def test_the_way_of_a_changeover_switch_without_a_source(position):
    """Its circuit is not checked in this position, and is checked when its source is there"""
    def parts(second):
        return [*supplied(), *second, (make(switch.ChangeOver, ref='K1', position=position), 5, 3, 4), (breaker('Q4'), 5, 6),
                (cable('W4'), 6, 7), (building('X4'), 7)]
    _context, rules = analyse(network(*parts([])))
    if position == 2:
        assert_not_checked(rules, {'W4', 'X4'})
        assert rules['P-02', 'X4'] == NO_FAULT
    else:
        assert all(NO_FAULT_CURRENT not in reason for _status, reason in verdicts_at(rules, {'W4', 'X4'}).values())
    _context, rules = analyse(network(*parts([(grid(ref='G2'), 4)])))
    assert all(NO_FAULT_CURRENT not in reason for _status, reason in rules.values())
    assert rules['P-02', 'X4'][0] in ('passed', 'failed')


@pytest.mark.parametrize('in_service', [True, False])
def test_a_generator_out_of_service(in_service):
    parts = [(make(Generator, ref='G2', in_service=in_service), 5), (breaker('Q2'), 5, 6), (cable('W2'), 6, 7), (building('X2'), 7)]
    _context, rules = analyse(network(*supplied(), *parts))
    if in_service:
        assert all(NO_FAULT_CURRENT not in reason for _status, reason in rules.values())
    else:
        assert_not_checked(rules, {'Q2', 'W2', 'X2'})


def test_behind_a_single_phase_transformer():
    parts = [(breaker('Q9', closed=False), 3, 5), (unit_1ph(), 5, 6), (breaker('Q6'), 6, 7), (cable('W7'), 7, 8), (load_1ph('X8'), 8)]
    _context, rules = analyse(network(*supplied(), *parts))
    assert_not_checked(rules, {'Q6', 'W7', 'X8'})
    parts = [(unit_1ph(), 3, 5), (breaker('Q9', closed=False), 5, 6), (breaker('Q6'), 6, 7), (cable('W7'), 7, 8), (load_1ph('X8'), 8)]
    _context, rules = analyse(network(*supplied(), *parts))
    assert_not_checked(rules, {'Q6', 'W7', 'X8'})


@pytest.mark.parametrize('closed', [True, False])
def test_the_second_earth_fault_of_an_it_system(closed):
    supply = make(transformer.Transformer, ref='T1', vn_hv_kv=11, vn_lv_kv=0.415, vn_lv_sys_kv=0.415, sn_mva=0.4,
                  earthing_system='IT', neutral_earthing='Isolated')
    parts = [(grid(vn_kv=11, s_sc_max_mva=100, s_sc_min_mva=80), 1), (any_breaker('Q9', closed=closed), 1, 2), (supply, 2, 3),
             (breaker('Q2'), 3, 4), (cable('W2'), 4, 5), (building('X2'), 5)]
    _context, rules = analyse(network(*parts))
    if closed:
        assert rules['E-17', 'W2'][0] in ('passed', 'failed')
    else:
        assert_not_checked(rules, {'T1', 'Q2', 'W2', 'X2'})
        assert rules['E-17', 'W2'] == rules['E-17', 'X2'] == NO_FAULT


@pytest.mark.parametrize('rated_a, status', [(32, 'not_checked'), (400, 'failed')])
def test_the_overload_part_of_l_04_is_still_checked(rated_a, status):
    """A line out of service that leads to a part without supply has a device above"""
    net = network((grid(), 1), (breaker('Q1', In=rated_a), 1, 3), (cable('W9', in_service=False), 3, 5), (building('X2'), 5))
    context, rules = analyse(net)
    verdict, reason = rules['L-04', 'W9']
    assert verdict == status
    if status == 'failed':
        assert reason.startswith('Overload: the rated current of Q1') and 'Short circuit' not in reason
    else:
        assert reason == NO_FAULT_CURRENT + '. The overload protection is sufficient, the short circuit protection is not known'
        # The coordination study has the same verdict and reason
        settings = new_project_settings()
        found = study(context, [key(net, 'Q1'), key(net, 'W9')], settings['Simulation'], settings['Rules Check'])
        (check,) = [check for check in found['checks'] if check['element'] == key(net, 'W9')]
        assert check['status'] == 'not_checked' and NO_FAULT_CURRENT in check['reason']


# Parts that only solar inverters feed (backlog C151)

@pytest.mark.parametrize('inverter', [StaticGenerator, SinglePhaseStaticGenerator])
@pytest.mark.parametrize('with_breaker', [True, False])
def test_a_part_with_inverters_only(inverter, with_breaker):
    """The run does not calculate their fault current, so the rules that need it say so"""
    parts = [(breaker('Q9', closed=False), 3, 5), (make(inverter, ref='PV2'), 5)]
    parts += [(breaker('Q2'), 5, 6)] if with_breaker else [(cable('W4'), 5, 6)]
    parts += [(cable('W2'), 6, 7), (building('X2'), 7), (motor('M2'), 7), (trunking('W3'), 7, 8), (unit('T2'), 7, 9)]
    _context, rules = analyse(network(*supplied(), *parts))
    dead = {'W2', 'W3', 'X2', 'M2', 'T2'} | ({'Q2'} if with_breaker else {'W4'})
    found = verdicts_at(rules, dead)
    for (rule, ref), (status, reason) in found.items():
        if with_breaker and rule in ('T-03', 'V-03'):
            assert status != 'not_checked'  # The starting or inrush current and the breaker are known
            continue
        assert status == 'not_checked' and NO_FAULT_CURRENT not in reason, (rule, ref, reason)
        if rule in FAULT_CURRENT_RULES:
            assert reason == NO_INVERTER_FAULT, (rule, ref)
    assert {('L-05', 'W2'), ('L-06', 'W2'), ('L-09', 'W2'), ('P-01', 'W2'), ('P-02', 'X2'), ('V-02', 'M2'), ('T-02', 'T2'),
            ('L-08', 'W3')} <= set(found)
    if with_breaker:
        assert rules['P-03', 'Q2'] == INVERTER
        assert rules['L-04', 'W2'][1].startswith(NO_INVERTER_FAULT + '. The overload protection is sufficient')
    else:
        assert rules['L-04', 'W2'] == rules['L-04', 'W4'] == NO_DEVICE
    # The part with a supply has the same verdicts as alone
    _context, alone = analyse(network(*supplied()))
    assert {rule: verdict for rule, verdict in rules.items() if rule[1] in ('G1', 'Q1', 'W1', 'X1')} == alone


@pytest.mark.parametrize('other', [grid, lambda ref: make(Generator, ref=ref)])
def test_an_inverter_beside_a_grid_or_generator(other):
    """They have a fault current, so the rules are checked"""
    parts = [(other(ref='G2'), 5), (make(StaticGenerator, ref='PV2'), 5), (breaker('Q2'), 5, 6), (cable('W2'), 6, 7), (building('X2'), 7)]
    _context, rules = analyse(network(*supplied(), *parts))
    assert all(NO_INVERTER_FAULT not in reason for _status, reason in rules.values())
    assert rules['L-05', 'W2'][0] in ('passed', 'failed') and rules['P-02', 'X2'][0] in ('passed', 'failed')


# With a supply: a fault current that is too small, or 0, is a danger and still fails

def test_a_fault_too_small_to_trip_still_fails():
    parts = [(grid(), 1), (breaker('Q1'), 1, 2), (cable('W1', length_km=3), 2, 3), (building('X1'), 3)]
    _context, rules = analyse(network(*parts))
    for rule in (('L-09', 'W1'), ('P-01', 'W1'), ('P-02', 'X1')):
        assert rules[rule][0] == 'failed', rule


def test_no_earth_fault_current_with_a_supply_still_fails():
    """The neutral of the supply has no connection to earth, so an earth fault has no way back"""
    parts = [(grid(neutral_earthing='Isolated'), 1), (breaker('Q1'), 1, 2), (cable('W1'), 2, 3), (building('X1'), 3)]
    context, rules = analyse(network(*parts))
    assert context.results.node_results[3]['ikss_ka_1ph_min']['value'] == pytest.approx(0, abs=1e-3)
    assert rules['P-01', 'W1'][0] == rules['P-02', 'X1'][0] == 'failed'


def test_no_device_above_with_a_supply_still_fails():
    _context, rules = analyse(network((grid(), 1), (cable('W1'), 1, 2), (building('X1'), 2), (motor('M1'), 2)))
    for rule in (('L-04', 'W1'), ('L-05', 'W1'), ('L-06', 'W1'), ('P-01', 'W1'), ('P-02', 'X1'), ('V-02', 'M1'), ('V-03', 'M1')):
        assert rules[rule][0] == 'failed', rule


def test_an_open_breaker_with_a_supply_on_one_side():
    """It can be closed onto the fault current of the side with the supply. Where that side is
    the one of the load, its breaking capacity is checked, and it is too small here"""
    small = breaker('Q9', closed=False, Isc=0.1)
    _context, rules = analyse(network(*supplied(), (small, 5, 3), (building('X5'), 5)))
    assert rules['P-03', 'Q9'][0] == 'failed'
    small = breaker('Q9', closed=False, Isc=0.1)
    _context, rules = analyse(network(*supplied(), (small, 3, 5), (building('X5'), 5)))
    assert rules['P-03', 'Q9'] == NO_FAULT
    # Selectivity reads the fault current on the side with the supply
    assert rules['P-04', 'Q9'][0] in ('passed', 'failed')


@pytest.mark.parametrize('three_phase', [False, True])
@pytest.mark.parametrize('method', METHODS)
def test_project_with_parts_without_supply(method, three_phase):
    _model, _result, rules = project_verdicts('cov_multisheet', method, three_phase)
    assert_not_checked(rules, {'W13', 'W14', 'X13', 'X14'})
    for rule in ('L-05', 'L-06', 'L-09', 'P-01'):
        assert rules[rule, 'W13'] == rules[rule, 'W14'] == NO_FAULT
    assert rules['P-02', 'X13'] == rules['P-02', 'X14'] == NO_FAULT
    assert rules['L-04', 'W14'] == NO_DEVICE
    assert rules['L-04', 'W13'][0] == 'not_checked'
    # Nowhere else in the project, but for the open switch above
    assert {ref for (_rule, ref), (_status, reason) in rules.items()
            if reason.startswith((NO_FAULT_CURRENT, NO_DEVICE_ABOVE))} <= {'W13', 'W14', 'X13', 'X14', 'Q14'}

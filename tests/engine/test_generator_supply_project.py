# SPDX-License-Identifier: GPL-3.0-or-later
"""The project ``cov_generator_supply`` (ADR 0094), networks supplied only by generators, end to end.

The main results are compared with hand calculations of the load flow. They use the data of the
drawing and data sheets, written out again here, and nothing of the engine."""

import math
import os
from types import SimpleNamespace

import pytest

from gelectrical import persistence, undo
from gelectrical.analysis import pipeline
from gelectrical.core import constants
from gelectrical.elementmodel import busbar
from gelectrical.model.powerengine.diagnostics import run_diagnostics
from gelectrical.model.project import ProjectModel
from gelectrical.model.studies import PowerNetworks
from gelectrical.reports.document.fieldrows import field_table

from .test_generator_supply import building, inverter, make, network, source

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PROJECT = os.path.join(ROOT, 'tests', 'projects', 'cov_generator_supply.gepro')
U_KV = 0.415

# Impedance in Ohm/km. Aluminium at 90 °C in the ground, copper at 70 °C in conduit
AL_300, AL_95, AL_70 = 0.126 + 0.08j, 0.397 + 0.08j, 0.539 + 0.08j
CU_25, CU_16, CU_10, CU_6 = 0.886 + 0.17j, 1.385 + 0.17j, 2.216 + 0.17j, 3.693 + 0.17j


def analysed(**generator_values):
    """The project after an analysis and a rules check, with other values of all its generators"""
    model = ProjectModel(stack=undo.Stack())
    persistence.load_project(model, PROJECT)
    for element in (element for drawing in model.drawing_models for element in drawing.elements):
        for code, value in generator_values.items() if element.code == 'element_generator' else ():
            element.fields[code]['value'] = value
    pipeline.run_analysis(model)
    model.run_rulescheck()
    net = model.networkmodel
    keys = {element.fields['ref']['value']: ekey for ekey, element in net.base_elements.items() if 'ref' in element.fields}
    refs = {ekey: ref for ref, ekey in keys.items()}
    return SimpleNamespace(
        network=net, keys=keys, refs=refs, rules=model.analysis.rule_results, element=lambda ref: net.base_elements[keys[ref]],
        result=lambda ref, code: net.base_elements[keys[ref]].res_fields[code]['value'],
        status=lambda rule, ref: next(result.status for result in model.analysis.rule_results
                                      if result.rule.id == rule and result.ekey == keys[ref]),
        sides=lambda ref: [side.context.fault_zones.node_results[side.context.network.element_nodes(side.ekey)[0]]['ikss_ka_3ph_max']['value']
                           for side in model.analysis.supply_sides.of(keys[ref])],
        found=lambda rule, status: {refs[result.ekey] for result in model.analysis.rule_results
                                    if result.rule.id == rule and result.status == status})


@pytest.fixture(scope='module')
def project():
    """The project as it is: no lowest current"""
    return analysed()


@pytest.fixture(scope='module')
def with_lowest_current():
    return analysed(ik_lowest=2.45)


# Hand calculation. Powers in MVA, voltages in kV between phases, impedances in Ohm

def power(sn_kva, cos_phi):
    return sn_kva/1000*complex(cos_phi, math.sqrt(1 - cos_phi**2))


def feed(z, s_end, u_1):
    """A line ``z`` from a node at ``u_1`` to a load ``s_end(u_2)``: ``(power at its start, u_2)``"""
    u_2 = u_1
    for _ in range(8):      # each step makes the error at least 10 times smaller
        current = (s_end(u_2)/u_2).conjugate()      # times sqrt(3), in kA
        u_2 = u_1 - z*current
    return s_end(u_2) + z*abs(current)**2, u_2


def circuit(z, sn_kva, cos_phi):
    """A final circuit: its power as function of the voltage at its start"""
    return lambda u: feed(z, lambda _u: power(sn_kva, cos_phi), u)[0]


def board_b2(u):
    circuits = (circuit(0.04*AL_95, 60, 0.8), circuit(0.05*AL_95, 60, 0.8), circuit(0.03*CU_16, 30, 0.95), circuit(0.025*CU_6, 3, 0.9))
    return sum(s(u) for s in circuits)


def board_b1(u):
    chiller = circuit(0.06*AL_300/2, 400, 0.85)
    return 2*chiller(u) + feed(0.12*AL_300, board_b2, u)[0]


def percent_loading(s, u, ampacity_ka):
    return 100*abs(s)/(math.sqrt(3)*abs(u)*ampacity_ka)


def near_power(s):
    # The results are rounded to 0.1 kW
    return pytest.approx(s, abs=1.01e-4)


def power_of(project, ref):
    return complex(project.result(ref, 'p_mw'), project.result(ref, 'q_mvar'))


def voltage_of(project, ref):
    """Voltage of a busbar in pu, from the text with its angle"""
    return float(project.result(ref, 'vm_pu').split('<')[0])


def test_two_sets_share_by_rating_and_the_large_one_holds_the_voltage(project):
    # G2 (0.5 MVA) gives half of what G1 (1 MVA) gives, so 2/3 of all goes through the cable W1
    share, z_w1 = 0, 0.05*AL_300/5
    for _ in range(12):
        s_w1, u_b1 = feed(z_w1, lambda u: board_b1(u) - share, U_KV)
        share = (s_w1 + share)/3
    assert power_of(project, 'G1') == near_power(s_w1)
    assert power_of(project, 'G2') == near_power(share)
    assert project.result('G1', 'vm_pu') == 1
    assert voltage_of(project, 'B1') == pytest.approx(abs(u_b1)/U_KV, abs=6e-5)
    u_b2 = feed(0.12*AL_300, board_b2, u_b1)[1]
    assert voltage_of(project, 'B2') == pytest.approx(abs(u_b2)/U_KV, abs=6e-5)
    # Five cables of 326 A each
    assert project.result('W1', 'loading_percent_max') == pytest.approx(percent_loading(s_w1, U_KV, 5*0.326), abs=0.06)


def transformer(position, s_lv):
    """T11, 1.6 MVA, 11/0.433 kV: ``(power at 11 kV, voltage at 415 V)`` for a tap position. T circuit:
    the magnetising current of 2 % and the no-load loss of 1.5267 kW are in the middle of the impedance"""
    half_z = 0.433**2/1.6*complex(0.006108, math.sqrt(0.0625**2 - 0.006108**2))/2
    no_load = complex(0.0015267, math.sqrt((0.02*1.6)**2 - 0.0015267**2))

    def middle(u):
        return feed(half_z, s_lv, u)[0] + no_load*(abs(u)/0.433)**2

    s_hv, u_middle = feed(half_z, middle, 0.433/(1 + 0.0125*position))
    return s_hv, feed(half_z, s_lv, u_middle)[1]


def test_tap_changer_behind_a_set(project):
    def campus(u):
        return circuit(0.04*AL_300/5, 1000, 0.85)(u)
    # Position 0 gives more than the nominal voltage, so the tap changer goes up step by step until
    # the voltage is within 0.75 steps of the nominal voltage (ADR 0095)
    position = 0
    while abs(transformer(position, campus)[1])/U_KV > 1 + 0.75*0.0125:
        position += 1
    s_hv, u_lv = transformer(position, campus)
    assert position == 1
    assert voltage_of(project, 'B11') == pytest.approx(abs(u_lv)/U_KV, abs=6e-5)
    assert power_of(project, 'G11') == near_power(s_hv)
    assert project.result('T11', 'loading_percent_max') == pytest.approx(100*abs(s_hv)/1.6, abs=0.1)
    s_w13 = campus(u_lv)
    assert project.result('W13', 'loading_percent_max') == pytest.approx(percent_loading(s_w13, u_lv, 5*0.326), abs=0.1)


def test_no_result_for_solar_only(project):
    for ref in ('G21', 'W21', 'X21'):
        assert project.result(ref, 'load_flow_note') == 'Not calculated: no grid or generator holds the voltage here'
    assert 'p_mw' not in project.element('G21').res_fields
    for rule in ('L-02', 'L-03'):
        assert project.status(rule, 'W21') == 'not_checked'


def test_changeover_switch_in_the_position_of_the_set(project):
    def board(u):
        return circuit(0.02*CU_10, 15, 0.95)(u) + circuit(0.02*CU_25, 30, 0.8)(u) - 0.01     # less 10 kW of solar
    s_set, u_board = feed(0.03*AL_70, board, U_KV)
    assert power_of(project, 'G41') == 0
    assert power_of(project, 'G42') == near_power(s_set)
    assert voltage_of(project, 'B41') == pytest.approx(abs(u_board)/U_KV, abs=6e-5)


def test_load_rules_of_the_sets(project):
    s_small = circuit(0.02*CU_25, 40, 0.8)(U_KV)
    s_solar = circuit(0.02*CU_16, 30, 0.9)(U_KV) - 0.06
    assert power_of(project, 'G51') == near_power(s_small) and abs(s_small) > 0.035
    assert power_of(project, 'G53') == near_power(s_solar) and s_solar.real < 0
    assert project.found('V-09', 'failed') == {'G51'}
    assert project.found('V-10', 'warning') == {'G53'}


def test_final_circuit_with_a_large_breaker(project):
    """For the later stages of ADR 0094: Q45 (C63) trips at once from 630 A. The fault current at the
    start of the fault is larger, but 3 times the rated current of the set is far below it"""
    rated_a = 62.5/(math.sqrt(3)*U_KV)
    at_board = project.result('B41', 'ikss_ka_1ph_min')*1000
    assert at_board > 630 > 2*3*rated_a


def test_report_of_a_solar_inverter_without_a_profile(project):
    """The inverter was placed with the profile 0, before C157. Loading gives it the first profile"""
    assert project.element('G46').fields['load_profile']['value'] == 'load_prof_1'
    row = next(row for row in field_table(project.element('G46').report_fields()).rows if row.caption == 'Generation Profile')
    assert row.cell.value == 'Flat'


def test_line_curve_clears_an_earth_fault_without_an_earth_fault_release(with_lowest_current):
    """The earth fault release of Q3 is off (C154)"""
    # Q3 trips from 4 x 0.95 x 630 A = 2.4 kA, less than the fault current
    assert with_lowest_current.result('W3', 'disc_time') < 5
    assert with_lowest_current.status('P-01', 'W3') == 'passed'


def test_smallest_fault_with_and_without_the_lowest_current(project, with_lowest_current):
    """All rules that need the smallest fault are Not checked without it, and none on the circuits of the sets with it"""
    circuits = {'W3', 'W4', 'W5', 'W6', 'W7', 'W8', 'W9', 'W13', 'W44', 'W45', 'W52', 'W54'}
    for rule in ('L-06', 'L-09', 'P-01'):
        assert circuits <= project.found(rule, 'not_checked')
        assert not circuits & with_lowest_current.found(rule, 'not_checked')
    # At the terminals of the 62.5 kVA set, by hand. Q52 behind the 35 kVA set is too slow
    rated_ka = 0.0625/(math.sqrt(3)*U_KV)
    assert with_lowest_current.result('B41', 'ikss_ka_3ph_min') == pytest.approx(0.95*2.45*rated_ka, rel=0.01)
    assert with_lowest_current.found('P-01', 'failed') - project.found('P-01', 'failed') == {'W52'}


def test_grid_is_not_above_the_circuits_on_the_set(project):
    above = {project.refs[key] for key in project.network.topology.all_above(project.keys['Q44'], constants.PROTECTION_ELEMENT_CODES)}
    assert 'Q42' in above
    assert 'Q41' not in above


def test_solar_does_not_decide_what_is_above(project):
    """ADR 0098 part 1: the breaker of the source is above the board with solar, and nothing is above that breaker"""
    topology = project.network.topology
    for solar, main, circuits in (('Q46', 'Q42', ('Q44', 'Q45')), ('Q55', 'Q53', ('Q54',))):
        for ref in circuits:
            assert {project.refs[key] for key in topology.devices_above(project.keys[ref])} == {main}
        assert not topology.devices_above(project.keys[main])
        assert project.status('P-03', main) == 'passed'
    # The rule says that the current of the inverter is left out, only where one feeds the fault
    notes = {project.refs[result.ekey]: result.reason for result in project.rules if result.rule.id == 'P-03'}
    assert notes['Q42'] == notes['Q44'] == 'The fault current of solar inverters is not included here: G46'
    assert notes['Q54'].endswith(': G55') and notes['Q3'] == ''


def test_busbar_in_a_part_with_solar_only():
    net = network((source(), 1), (building('X1', 10), 1), (inverter('G2', 0.01), 2), (building('X2', 10), 2),
                  (make(busbar.BusBar, ref='B2'), 2))
    assert run_diagnostics(PowerNetworks(net, 50, 'load_flow').load_flow)[1] != constants.ERROR


def test_breaking_capacity_with_a_supply_on_both_sides(project):
    """Q1 lies between G1 and the board that G2 feeds too. Three phase fault at the board: 18.77 kA, of
    which 10.95 kA come from G1. Largest earth fault there: 25.67 kA. Of it no more than (2 x 10.95/18.77
    + 1)/3 = 72 % come from G1. The breaking capacity is 42 kA (ADR 0098 part 2)"""
    from_g1, from_board = project.sides('Q1')
    assert (from_g1, from_board) == pytest.approx((10.95, 7.82), abs=0.005)
    assert from_g1 + from_board == pytest.approx(18.77, abs=0.01)
    assert project.result('Q1', 'ik_max_ka') == pytest.approx(25.67*(2*10.95/18.77 + 1)/3, abs=0.01)
    assert project.status('P-03', 'Q1') == project.status('P-03', 'Q2') == 'passed'
    # Two incoming breakers of one board are no pair
    assert not {'Q1', 'Q2'} & (project.found('P-04', 'passed') | project.found('P-04', 'failed'))

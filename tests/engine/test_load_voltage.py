# SPDX-License-Identifier: GPL-3.0-or-later
"""Rule V-11: the voltage at each load is within the limits of the project (backlog C149), against hand
calculations"""

import cmath
import math
import os

import pytest

from gelectrical.analysis import pipeline
from gelectrical.core import constants
from gelectrical.elementmodel import generator, load
from gelectrical.model.project import ProjectModel
from gelectrical.model.ruleinfo import shown_caption
from gelectrical.model.rulescheck import RULES
from gelectrical.persistence import gepro

from .test_circuit_phases import ROOT, breaker, load_1ph, make, network, source, wire
from .test_generator_supply import cable, gen_set
from .test_transformer_taps import grid, unit
from .test_transformers_opendss import phase_load
from .test_two_wire_circuits import by_hand as behind_1ph_transformer, feeder
from .test_unsupplied_parts import RUNS, analyse

BOTH = pytest.mark.parametrize('three_phase', [False, True])
U_KV = 0.415
E = U_KV*1e3/math.sqrt(3)      # V, phase to neutral
TURN = cmath.exp(-2j*math.pi/3)
Z, Z_N = 2 + 0.2j, 3 + 0.3j    # Ohm, of ``wire``


def building(sn_kva=5, ref='X1', **values):
    return make(load.Load, ref=ref, sn_kva=sn_kva, cos_phi=1, **values)


def verdict(net, ref='X1', **options):
    """``(status, message)`` of V-11 for the load ``ref``"""
    _results, rules = analyse(net, **options)
    return rules['V-11', ref]


def solve(e, z, s):
    """Voltage behind the impedance ``z`` for a load of constant power ``s``"""
    u = e
    for _ in range(200):
        u = e - z*(s/u).conjugate()
    return u


def percent(value):
    return '%g %% of the nominal voltage' % round(value*100, 2)


# At, just below and just above the limits

@RUNS
@pytest.mark.parametrize('vm_pu, message', [
    (0.9, ''), (0.8999, '89.99 % of the nominal voltage, below the limit of 90 %'), (0.9001, ''),
    (1.1, ''), (1.1001, '110.01 % of the nominal voltage, above the limit of 110 %'), (1.0999, ''),
    (0.899999, '')])    # shown as 0.9 pu in the results
def test_limits(vm_pu, message, method, three_phase):
    """A load at the terminals of a stiff grid has its voltage"""
    status, reason = verdict(network((source(vm_pu=vm_pu), 1), (building(), 1)), method=method, three_phase=three_phase)
    assert status == ('warning' if message else 'passed')
    assert reason == ('at 0 h ' + message if message and method == 'Time series' else message)


@BOTH
def test_changed_limits(three_phase):
    net = network((source(vm_pu=0.95), 1), (building(), 1))
    assert verdict(net, three_phase=three_phase, limits={'min_load_voltage': 95, 'max_load_voltage': 95}) == ('passed', '')
    assert verdict(net, three_phase=three_phase, limits={'min_load_voltage': 95.5}) == (
        'warning', '95 % of the nominal voltage, below the limit of 95.5 %')
    assert verdict(net, three_phase=three_phase, limits={'max_load_voltage': 94}) == (
        'warning', '95 % of the nominal voltage, above the limit of 94 %')


@BOTH
def test_a_wrong_tap_that_the_voltage_drop_does_not_show(three_phase):
    """No-load voltage 1/(1 + 5 x 2.5 %) = 0.8889 pu, with no drop behind the transformer"""
    net = network((grid(), 1), (unit('T1', tap_pos=5), 1, 2), (building(0.001), 2))
    _results, rules = analyse(net, three_phase=three_phase)
    assert rules['V-01', 'X1'] == ('passed', '')
    assert rules['V-11', 'X1'] == ('warning', '88.89 % of the nominal voltage, below the limit of 90 %')


def test_a_load_out_of_service_is_checked_as_for_the_voltage_drop():
    for three_phase in (False, True):
        net = network((source(vm_pu=0.8), 1), (building(in_service=False), 1), (load_1ph('X2', in_service=False), 1))
        _results, rules = analyse(net, three_phase=three_phase)
        for ref in ('X1', 'X2'):
            assert rules['V-01', ref][0] == 'passed' and rules['V-11', ref][0] == 'warning'


# The phases that a load uses

def test_only_the_phase_of_the_load_counts():
    """A load on phase B lowers its own voltage, and moves the neutral for the others"""
    s = 2e3*cmath.exp(1j*math.acos(0.9))
    net = network((source(), 1), (wire('W1'), 1, 2), *((load_1ph('X' + phase, phase, sn_kva=2 if phase == 'B' else 1e-6), 2)
                                                       for phase in 'ABC'), (building(1e-6, 'X3'), 2))
    u_b = solve(E*TURN, Z + Z_N, s)
    i_b = (s/u_b).conjugate()
    values = {'XB': abs(u_b)/E, 'XA': abs(E - Z_N*i_b)/E, 'XC': abs(E*TURN**2 - Z_N*i_b)/E}
    assert values['XB'] < 0.85 and 0.9 < values['XA'] < 1.1 and 0.9 < values['XC'] < 1.1
    _results, rules = analyse(net, three_phase=True)
    low = ('warning', percent(values['XB']) + ', below the limit of 90 %')
    assert rules['V-11', 'XB'] == rules['V-11', 'X3'] == low      # the three phase load has its worst phase
    assert rules['V-11', 'XA'] == rules['V-11', 'XC'] == ('passed', '')
    # The right values, and not only the right side of a limit
    for ref in ('XA', 'XC'):
        assert verdict(net, ref, three_phase=True, limits={'min_load_voltage': 115}) == (
            'warning', percent(values[ref]) + ', below the limit of 115 %')


@pytest.mark.parametrize('method', ['Power flow', 'Time series'])
@pytest.mark.parametrize('circuit', ['ABC', 'A-B'])
def test_a_load_between_two_phases(circuit, method):
    """Its voltage is that between the phases, in % of the line to line voltage"""
    s = 6e3*cmath.exp(1j*math.acos(0.9))
    net = network((source(), 1), (breaker('Q1', circuit), 1, 2), (wire('W1'), 2, 3), (load_1ph('X1', 'A-B', sn_kva=6), 3))
    e = E*(1 - TURN)
    profiles = constants.default_load_profile()
    for profile in profiles.values():
        profile[1][0].update(xval=list(range(25)), yval=[0.5]*18 + [1] + [0.5]*6)
    expected = percent(abs(solve(e, 2*Z, s))/abs(e))
    assert verdict(net, method=method, three_phase=True, profiles=profiles) == (
        'warning', ('at 18 h ' if method == 'Time series' else '') + expected + ', below the limit of 90 %')


def test_a_three_phase_load_in_delta_has_the_voltages_between_the_phases():
    """A load from A to neutral lowers one phase much more than any voltage between phases"""
    net = network((source(), 1), (wire('W1'), 1, 2), (load_1ph('X1', 'A', sn_kva=2), 2),
                  (phase_load('X2', 'delta', [1e-6]*3), 2), (phase_load('X3', 'wye', [1e-6]*3), 2))
    u_a = solve(E, Z + Z_N, 2e3*cmath.exp(1j*math.acos(0.9)))
    i_a = (2e3*cmath.exp(1j*math.acos(0.9))/u_a).conjugate()
    # The neutral moves all three phases alike, so only the drop in the conductor of A is left
    between = min(abs(E - Z*i_a - E*TURN), abs(E*TURN**2 - E + Z*i_a))/E/math.sqrt(3)
    assert abs(u_a)/E < 0.9 < between
    _results, rules = analyse(net, three_phase=True, limits={'min_load_voltage': 99})
    assert rules['V-11', 'X2'] == ('warning', percent(between) + ', below the limit of 99 %')
    assert rules['V-11', 'X3'] == ('warning', percent(abs(u_a)/E) + ', below the limit of 99 %')


# Over a day

@BOTH
def test_high_at_noon_and_low_in_the_evening(three_phase):
    """15 kW of solar power at 12 h and 10 kW of load at 19 h, at the end of a cable of 2 Ohm"""
    profiles = constants.default_load_profile()
    shape = next(iter(profiles.values()))
    for uid, peak in (('sun', 12), ('evening', 19)):
        profiles[uid] = [uid, [{**shape[1][0], 'xval': list(range(25)), 'yval': [float(hour == peak) for hour in range(25)]}]]
    net = network((source(), 1), (wire('W1', max_i_ka=1), 1, 2), (building(10, load_profile='evening'), 2),
                  (make(generator.StaticGenerator, ref='G2', p_mw=0.015, q_mvar=0, load_profile='sun'), 2))
    low, high = (abs(solve(U_KV, Z, s))/U_KV for s in (0.010, -0.015))
    assert low < 0.9 and high > 1.1
    assert verdict(net, method='Time series', three_phase=three_phase, profiles=profiles) == (
        'warning', 'at 19 h %s, below the limit of 90 %%; at 12 h %s, above the limit of 110 %%' % (percent(low), percent(high)))


# Other supplies

@RUNS
def test_behind_a_single_phase_transformer(method, three_phase):
    profiles = constants.default_load_profile()
    for profile in profiles.values():
        profile[1][0].update(xval=list(range(25)), yval=[1]*25)
    options = {'method': method, 'three_phase': three_phase, 'profiles': profiles}
    if three_phase:
        voltage = abs(behind_1ph_transformer('A')[2])/230
    else:
        # A balanced run divides the load over the phases of the line above, so the hand calculation does not hold
        voltage = analyse(feeder('A'), three_phase=False)[0].load_flow.nodes[4]['vm_pu']
    expected = round(voltage*100, 2)
    assert verdict(feeder('A'), limits={'min_load_voltage': expected}, **options) == ('passed', '')
    status, reason = verdict(feeder('A'), limits={'min_load_voltage': expected + 0.01}, **options)
    assert status == 'warning'
    assert reason.removeprefix('at 0 h ') == '%g %% of the nominal voltage, below the limit of %g %%' % (expected, expected + 0.01)


@pytest.mark.parametrize('method', ['Power flow', 'Time series'])
def test_a_network_of_generators_only(method):
    net = network((gen_set('G1', sn_mva=0.2, vm_pu=0.93), 1), (cable('W1', Z/20), 1, 2), (building(50), 2))
    profiles = constants.default_load_profile()
    for profile in profiles.values():
        profile[1][0].update(xval=list(range(25)), yval=[1]*25)
    voltage = abs(solve(0.93*U_KV, Z/20, 0.05))/U_KV
    assert voltage < 0.9
    status, reason = verdict(net, method=method, profiles=profiles)
    assert (status, reason.removeprefix('at 0 h ')) == ('warning', percent(voltage) + ', below the limit of 90 %')
    # An unbalanced run gives no result with a generator. It needs a grid in another part of the network
    net = network((gen_set('G1'), 1), (building(50), 1), (source(ref='G2'), 2))
    _results, rules = analyse(net, method, True)
    assert rules['V-11', 'X1'] == rules['V-01', 'X1'] and rules['V-11', 'X1'][0] == 'not_checked'


def test_a_circuit_of_one_phase_is_not_checked_in_a_balanced_run():
    net = network((source(vm_pu=0.8), 1), (breaker('Q1', 'A'), 1, 2), (load_1ph('X1'), 2))
    _results, rules = analyse(net)
    assert rules['V-11', 'X1'] == rules['V-01', 'X1']
    assert rules['V-11', 'X1'] == ('not_checked', 'unbalanced load flow, which a circuit with one or two phases needs')


# Projects

def test_an_old_file_gets_the_default_limits(tmp_path):
    """The file does not have the settings. Set and saved, they keep their values"""
    path = os.path.join(ROOT, 'tests', 'projects', 'edge', 'unusual_values.gepro')
    assert 'min_load_voltage' not in str(gepro.read_gepro(path))
    model = ProjectModel()
    gepro.load_project(model, path)
    limits = model.fields['Rules Check']
    assert (limits['min_load_voltage']['value'], limits['max_load_voltage']['value']) == (90, 110)
    limits['min_load_voltage']['value'] = 85
    gepro.save_project(model, str(tmp_path/'saved.gepro'))
    again = ProjectModel()
    gepro.load_project(again, str(tmp_path/'saved.gepro'))
    assert (again.fields['Rules Check']['min_load_voltage']['value'], again.fields['Rules Check']['max_load_voltage']['value']) == (85, 110)


def test_message_and_caption():
    model = ProjectModel()
    gepro.load_project(model, os.path.join(ROOT, 'tests', 'projects', 'edge', 'unusual_values.gepro'))
    pipeline.run_analysis(model, pipeline.AnalysisSettings())
    messages = pipeline.run_rules_check(model)
    (found,) = [message['message'] for message, _model in messages['Electrical Rules Check - Warnings']
                if message['message'].startswith('V-11')]
    title, wrong, elements = found.split('\n')
    assert title == 'V-11 Voltage at the load is from 90 % to 110 % of the nominal voltage'
    assert wrong.startswith('Found: 8') and wrong.endswith(' % of the nominal voltage, below the limit of 90 %')
    assert elements.startswith('Elements: ')
    rule = next(rule for rule in RULES.values() if rule.id == 'V-11')
    model.fields['Rules Check']['min_load_voltage']['value'] = 94
    assert shown_caption(rule, model.fields['Rules Check']) == 'Voltage at the load is from 94 % to 110 % of the nominal voltage'

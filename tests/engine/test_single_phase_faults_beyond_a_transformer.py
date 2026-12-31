# SPDX-License-Identifier: GPL-3.0-or-later
"""A fault of one LV phase, to the protective conductor or to the neutral, as the device on
the HV side sees it (backlog C117, ADR 0091 part 2): the HV line currents against symmetrical
components and OpenDSS, and the rules T-02, L-04 and V-02."""

import cmath
import math
from types import SimpleNamespace

import pytest
from dss import DSS

from gelectrical.model import coordinationstudy
from gelectrical.model.analysiscontext import AnalysisContext
from gelectrical.model.protectionduty import LINE_EARTH, LINE_LINE, LINE_NEUTRAL, fault_of

from .test_neutral_fault import U_N, feeder as study, ik, source
from .test_neutral_fault_rules import rule_result, values
from .test_protection_parts import MCB, feeder
from .test_selectivity import model
from .test_transformer_protection import new

# Currents of the faults in the LV phases a, b, c, for a fault current of 1
LV_PHASES = {LINE_EARTH: (1, 0, 0), LINE_NEUTRAL: (1, 0, 0), LINE_LINE: (1, -1, 0)}


# Currents in the HV lines

@pytest.mark.parametrize('fault', [LINE_EARTH, LINE_NEUTRAL, LINE_LINE])
@pytest.mark.parametrize('group, shift_deg, zero_passes', [('Dyn', 30, False), ('Yzn', 30, False), ('Yyn', 0, False),
                                                           ('YNyn', 0, True)])
def test_against_symmetrical_components(group, shift_deg, zero_passes, fault):
    """The positive sequence is turned by the vector group in one direction and the negative
    one in the other. The zero sequence passes with both star points earthed only"""
    a = cmath.rect(1, 2*math.pi/3)
    i_a, i_b, i_c = LV_PHASES[fault]
    i_0, i_1, i_2 = (i_a + i_b + i_c)/3, (i_a + a*i_b + a*a*i_c)/3, (i_a + a*a*i_b + a*i_c)/3
    turn = cmath.rect(1, math.radians(shift_deg))
    i_0, i_1, i_2 = i_0*zero_passes, i_1*turn, i_2/turn
    lines = [abs(i_0 + i_1 + i_2), abs(i_0 + a*a*i_1 + a*i_2), abs(i_0 + a*i_1 + a*a*i_2)]
    seen = fault_of(fault, 1, 0.415).through(new('element_transformer', vector_group=group))
    assert sorted(abs(i) for i in seen.phases) == pytest.approx(sorted(lines), abs=1e-12)
    assert seen.share == pytest.approx(max(lines))


def opendss_fault(system, case, s_mva):
    """``(fault current, HV line currents)`` (A) of a fault between phase and neutral at the LV
    terminals of a Dyn transformer, 11/0.415 kV, with the impedances of :func:`source`"""
    z_1, z_t = source(case, s_mva)
    z_grid = (z_1 - z_t)*(11000/U_N)**2
    c = {'max': 1.05, 'min': 0.95}[case]
    percent = z_t/(U_N**2/1e6)*100
    run = DSS.Text.Commands
    # The star point is earthed directly (TN), through an electrode (TT) or left open (IT)
    r_earth = {'TN-S': 1e-6, 'TT': 10, 'IT': 1e7}[system]
    run('\n'.join([
        'Clear', 'Set DefaultBaseFrequency=50',
        'New Circuit.c bus1=hv basekv=11 pu=%r phases=3 R1=%r X1=%r R0=%r X0=%r baseFreq=50' % (
            c, z_grid.real, z_grid.imag, z_grid.real, z_grid.imag),
        'New Transformer.t phases=3 windings=2 buses=(hv.1.2.3, lv.1.2.3.4) conns=(delta, wye) kvs=(11, 0.415) '
        'kvas=(1000, 1000) xhl=%r %%rs=(%r, %r) %%noloadloss=0 %%imag=0 ppm_antifloat=0 basefreq=50' % (
            percent.imag, percent.real/2, percent.real/2),
        'New Reactor.re bus1=lv.4 bus2=lv.0 phases=1 r=%r x=0 basefreq=50' % r_earth,
        'New Fault.f bus1=lv.1 bus2=lv.4 phases=1 r=1e-6',
        'Set tolerance=1e-10', 'Set maxiterations=100', 'Solve mode=snapshot']))
    circuit = DSS.ActiveCircuit
    assert circuit.Solution.Converged

    def currents(name, count):
        circuit.SetActiveElement(name)
        found = circuit.ActiveCktElement.Currents
        return [abs(complex(found[2*k], found[2*k + 1])) for k in range(count)]
    return currents('Fault.f', 1)[0], currents('Transformer.t', 3)


@pytest.mark.parametrize('case, s_mva', [('max', 500), ('min', 400)])
@pytest.mark.parametrize('system', ['TN-S', 'TT', 'IT'])
def test_dyn_against_opendss_and_by_hand(system, case, s_mva):
    """TN, TT and IT give the same fault between phase and neutral: the earth has no part in it"""
    z_1, z_0 = source(case, s_mva)
    by_hand = ik(case, z_1, z_0)*1000
    fault_a, lines = opendss_fault(system, case, s_mva)
    assert fault_a == pytest.approx(by_hand, rel=1e-3)
    earths = dict(transformer=dict(neutral_earthing='Isolated', neutral_distributed=True)) if system == 'IT' else {}
    result = study(system, re_ohm=10 if system == 'TT' else 0, **earths)[0].neutral[2]
    assert (result.ik_max if case == 'max' else result.ik_min)*1000 == pytest.approx(by_hand, rel=2e-3)
    # Two HV lines carry 1/sqrt(3) of the fault current at their voltage, the third nothing
    seen = fault_of(LINE_NEUTRAL, fault_a/1000, 0.415).through(new('element_transformer', vector_group='Dyn'))
    assert sorted(lines) == pytest.approx(sorted(abs(i)*fault_a*415/11000 for i in seen.phases), rel=1e-4, abs=0.02)
    device = SimpleNamespace(res_fields={'vn_kv': {'value': 11}})
    assert seen.seen_by(device) == pytest.approx(fault_a/math.sqrt(3)*415/11000)


# Rules

def protected(ref, group='Dyn', lg_max=26.9, ln_max=26.9, unknown=False):
    """Q1 (11 kV) - T1 - W1 - M1. The curve of Q1 is the damage curve of ``ref`` at 0.8 of its
    currents: it protects against a fault that Q1 sees in full, not where Q1 sees less than 0.8.
    The currents have no DC part (ip = sqrt 2 Ik3)"""
    net, k, nodes = feeder(('G1', 'grid', [1]), ('Q1', 'circuitbreaker', [1, 2]), ('T1', 'transformer', [2, 3]),
                           ('W1', 'line_cable', [3, 4]), ('M1', 'async_motor_3ph', [4]), voltages={1: 11, 2: 11})
    elements = {name: net.model.base_elements[key] for name, key in k.items()}
    elements['T1'].set_text_field_value('vector_group', group)
    elements['Q1'].res_fields['vn_kv']['value'] = 11
    elements['Q1'].fields['In']['value'] = 1
    damage = elements[ref].damage_model.linestring_upper
    ratio = (elements['T1'].fields['vn_lv_kv']['value'] if ref == 'T1' else 0.415)/11
    points = [(i*ratio*0.8, t*0.9) for i, t in damage.coords]
    points.append((points[-1][0]*100, points[-1][1]))
    elements['Q1'].line_protection_model = model(points, [(i*0.5, t*0.5) for i, t in points])
    for gnode in (3, 4):
        nodes[gnode].update(values(**{'3ph_max': 26.5, '1ph_max': lg_max}), ipss_ka_3ph_max={'value': math.sqrt(2)*26.5})
        if ln_max is not None:
            nodes[gnode].update(values(ln_max=ln_max))
        if unknown:
            nodes[gnode]['ln_fault_path'] = {'value': 'not known'}
    return net, k, nodes


@pytest.mark.parametrize('rule, ref', [('T-02', 'T1'), ('L-04', 'W1'), ('V-02', 'M1')])
@pytest.mark.parametrize('system, group, faults, verdict', [
    # TN: the fault to earth is as large as the one to the neutral, and fails the rule alone
    ('TN', 'Dyn', dict(), 'failed'),
    # TT: 20 A to earth protects nothing, 26.9 kA to the neutral decides
    ('TT', 'Dyn', dict(lg_max=0.02), 'failed'),
    ('IT with neutral', 'Dyn', dict(lg_max=0), 'failed'),
    # Nothing but the three phase fault can occur, which Q1 sees in full
    ('IT without neutral', 'Dyn', dict(lg_max=0, ln_max=None), 'passed'),
    # Q1 sees the whole current of one phase
    ('TT', 'YNyn', dict(lg_max=0.02), 'passed')])
def test_rules_of_the_transformer_line_and_motor(rule, ref, system, group, faults, verdict):
    net, k, nodes = protected(ref, group, **faults)
    assert rule_result(net, nodes, rule, ref, k) == verdict


@pytest.mark.parametrize('rule, ref', [('T-02', 'T1'), ('L-04', 'W1'), ('V-02', 'M1')])
def test_a_fault_below_the_start_of_the_damage_curve(rule, ref):
    """Backlog C119: 20 A to earth does no damage. The three phase fault passes, and there is
    no fault to the neutral. 26.9 kA to earth still fails."""
    for lg_max, verdict in ((0.02, 'passed'), (26.9, 'failed')):
        net, k, nodes = protected(ref, lg_max=lg_max, ln_max=None)
        assert rule_result(net, nodes, rule, ref, k) == verdict


def test_a_fault_above_the_rated_current_of_the_transformer_still_fails():
    # The damage curve starts at 2 times the rated current. Below it, only a current up to
    # the rated one is known to do no damage
    for factor, verdict in ((0.95, 'passed'), (1.5, 'failed')):
        net, k, nodes = protected('T1', ln_max=None)
        fields = net.model.base_elements[k['T1']].fields
        rated_ka = fields['sn_mva']['value']/(math.sqrt(3)*fields['vn_lv_kv']['value'])
        for node in nodes.values():
            node['ikss_ka_1ph_max'] = {'value': factor*rated_ka}
        assert rule_result(net, nodes, 'T-02', 'T1', k) == verdict


def test_line_and_motor_with_a_small_largest_fault():
    """A line of 20 A: all faults below 1.45 x 20 = 29 A. The line passes if the rated current of
    the device is not above 20 A. The curve of a motor is for its locked rotor current: a
    supply that cannot give this current does not show that the motor is protected."""
    for i_n, verdict in ((16, 'passed'), (32, 'failed')):
        net, k, nodes = feeder(('G1', 'grid', [1]), ('Q1', 'circuitbreaker', [1, 2], MCB), ('W1', 'line_cable', [2, 3]),
                               ('M1', 'async_motor_3ph', [3]), Q1=i_n)
        line = net.model.base_elements[k['W1']]
        for code, value in (('max_i_ka', 0.02), ('df', 1), ('parallel', 1)):
            line.fields[code]['value'] = value
        line.calculate_damage_curve()
        for node in nodes.values():
            node.update(values(**{'3ph_max': 0.025, '1ph_max': 0.025}))
        assert rule_result(net, nodes, 'L-04', 'W1', k) == verdict
        motor = net.model.base_elements[k['M1']]
        assert motor.damage_model.linestring_upper.bounds[0] > 25
        assert rule_result(net, nodes, 'V-02', 'M1', k) == 'failed'


def test_transformer_rule_where_the_neutral_is_not_known():
    net, k, nodes = protected('T1', 'YNyn', ln_max=None, unknown=True)
    assert rule_result(net, nodes, 'T-02', 'T1', k) == 'not checked'
    # Another fault that fails is enough to fail the rule
    net, k, nodes = protected('T1', 'Dyn', ln_max=None, unknown=True)
    assert rule_result(net, nodes, 'T-02', 'T1', k) == 'failed'


def test_the_coordination_view_agrees_with_the_rule():
    net, k, nodes = protected('T1', lg_max=0.02)
    strips, _panels = coordinationstudy._protection_strips(AnalysisContext(net.model, node_results=nodes), k['T1'], k['Q1'])
    three, single = strips
    assert single['i_max_a'] == pytest.approx(26900) and single['share'] == pytest.approx(1/math.sqrt(3))
    assert {part['status'] for part in three['intervals']} <= {'protected', 'not_proven'}
    assert 'not_protected' in {part['status'] for part in single['intervals']}

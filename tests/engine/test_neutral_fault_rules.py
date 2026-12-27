# SPDX-License-Identifier: GPL-3.0-or-later
"""How the checks use the faults between live conductors (ADR 0086 D3, ADR 0091): the
smallest one for Ik min and for the heating of the conductors (L-09), the largest
one that can occur on a circuit for breaking capacity, selectivity and let-through."""

import math
from types import SimpleNamespace

import pytest

from gelectrical.core.fields import get_field_dict
from gelectrical.model.analysiscontext import AnalysisContext
from gelectrical.model.protectionduty import LINE_EARTH, LINE_LINE, LINE_NEUTRAL, NodeFaults
from gelectrical.model.ruleinfo import MissingData
from gelectrical.model.rulescheck import rules_check

from .test_protection_parts import MCB, feeder, parts
from .test_rule_errors import ALL_RULES
from .test_selectivity import _Node, model

RCCB = dict(type='LV breakers', subtype='RCCB')


def values(**faults):
    """Results of a node, by the ends of their codes, in kA"""
    fields = {'ikss_ka_%s' % code: {'value': value} for code, value in faults.items() if code != 'phases'}
    if 'phases' in faults:
        fields['circuit_phases'] = {'value': faults['phases']}
    return fields


def circuit(phases='A', middle=(), ln_min=1.0, ln_max=7.0, lg_min=2.0, **ratings):
    """G1 - Q1 - (middle) - W1 - X1. The circuit after Q1 has ``phases``"""
    chain = [('G1', 'grid', [1]), ('Q1', 'circuitbreaker', [1, 2], MCB), *middle,
             ('W1', 'line_cable', [3 if middle else 2, 4]), ('X1', 'load', [4])]
    net, k, nodes = feeder(*chain, **{'Q1': 16, **ratings})
    for gnode, node in nodes.items():
        node['ikss_ka_1ph_min'] = {'value': lg_min}
        node.update(values(**{code: value for code, value in (('ln_min', ln_min), ('ln_max', ln_max)) if value is not None}))
        if gnode > 1 and phases != 'ABC':
            node['circuit_phases'] = {'value': phases}
            if phases in 'ABC':
                del node['ikss_ka_2ph_min']
    for ref in k:
        element = net.model.base_elements[k[ref]]
        if ref != 'G1' and phases != 'ABC':
            element.res_fields['circuit_phases'] = {'value': phases}
        if ref in ('W1', 'X1'):
            element.res_fields['disc_time_limit'] = get_field_dict('float', '', 's', 0.4)
    return net, k, nodes


# Largest fault

@pytest.mark.parametrize('faults, ik_max', [
    # Three phases: also the fault to the neutral, close to a Dyn transformer
    (dict(phases='ABC', ln_max=7), 7), (dict(phases='ABC', ln_max=5), 6), (dict(phases='ABC'), 6),
    # Phase and neutral: no fault between phases
    (dict(phases='A', ln_max=5), 5), (dict(phases='A', ln_max=3), 4.8),
    # Two phases: Ik2 = sqrt(3)/2 Ik3, and no neutral
    (dict(phases='A-B', ln_max=7), math.sqrt(3)/2*6),
    # Not known: no value from the other faults
    (dict(phases='A'), None)])
def test_largest_fault_of_a_circuit(faults, ik_max):
    node = NodeFaults(values(**{'3ph_max': 6, '1ph_max': 4.8, **faults}))
    assert node.ik_max == (None if ik_max is None else pytest.approx(ik_max))


def test_neutral_of_a_line_not_known():
    node = {**values(**{'3ph_max': 6, '1ph_max': 4.8}), 'ln_fault_path': {'value': 'not known'}}
    assert NodeFaults(node).ik_max is None
    assert NodeFaults(node, 'A-B').ik_max is not None


def rule_result(net, nodes, prefix, ref, k):
    caption = next(caption for caption, rule in ALL_RULES.items() if rule.id == prefix)
    net.model.node_elements = {(0, gnode): _Node(results) for gnode, results in nodes.items()}
    context = AnalysisContext(net.model)
    passed, failed, missing = rules_check(context, {}, {}, {caption: ALL_RULES[caption]})
    for verdict, found in (('passed', passed), ('failed', failed), ('not checked', missing)):
        if k[ref] in found.get(caption, ()):
            return verdict
    return None


@pytest.mark.parametrize('phases, ln_max, verdict', [
    ('ABC', 7, 'failed'), ('ABC', 6, 'passed'), ('A', 7, 'failed'), ('A', 6, 'passed'), ('A', None, 'not checked'),
    ('A-B', 7, 'passed')])
def test_breaking_capacity(phases, ln_max, verdict):
    net, k, nodes = circuit(phases, ln_max=ln_max)
    net.model.base_elements[k['Q1']].fields['Isc']['value'] = 6.5
    assert rule_result(net, nodes, 'P-03', 'Q1', k) == verdict


# Smallest fault

def test_smallest_faults_of_a_circuit():
    for phases, kinds in (('ABC', {LINE_LINE, LINE_NEUTRAL, LINE_EARTH}), ('A', {LINE_NEUTRAL, LINE_EARTH}), ('A-B', {LINE_LINE, LINE_EARTH})):
        net, k, nodes = circuit(phases)
        data = parts(net, nodes)
        assert set(data.node_min_faults(4)) == kinds
        assert data.ik_min(k['Q1']) == (2 if phases == 'A-B' else 1)


def cable(net, k, neutral=1.0, i_z=20, i_sc=2.0):
    """The line W1 with a rated current ``i_z`` (A), a rating of ``i_sc`` (kA, 1 s) and a
    neutral of ``neutral`` times the size of a phase"""
    line = net.model.base_elements[k['W1']]
    for code, value in (('max_i_ka', i_z/1000), ('df', 1), ('parallel', 1), ('phase_sc_current_rating', i_sc),
                        ('neutral_xsec', neutral)):
        line.fields[code]['value'] = value
    line.calculate_damage_curve()
    return line


def heating(net, k, nodes, device='Q1'):
    return AnalysisContext(net.model, node_results=nodes).conductor_heating.times(k['W1'], k[device])


EARTHING = SimpleNamespace(node_system={}, line_faults={}, node_zone={}, frequency_hz=50)


def test_the_disconnection_time_is_for_faults_to_earth_only():
    # C curve of 16 A: 2 kA to earth trips it at once. 100 A between phase and neutral
    # does not, but the time limit against electric shock is not for that fault
    for phases in ('A', 'A-B', 'ABC'):
        net, k, nodes = circuit(phases, ln_min=0.1)
        data = parts(net, nodes, EARTHING)
        fault = data.faults(k['W1'])[k['Q1']]
        assert (fault.kind, fault.i_ka) == ('L-G', 2)
        t_s, basis = data.time(k['W1'])
        assert t_s < 0.4 and basis == ('Ik min' if phases == 'A-B' else 'L-G fault') + ' 2.000 kA, cleared by Q1'
        assert rule_result(net, nodes, 'P-01', 'W1', k) == rule_result(net, nodes, 'P-02', 'X1', k) == 'passed'


def test_equal_faults_are_named_alike_on_every_computer():
    # L-N and L-G next to a source: equal, but for the last digit of either
    for ln_min in (2*(1 - 1e-15), 2, 2*(1 + 1e-15)):
        net, k, nodes = circuit('A', ln_min=ln_min, lg_min=2)
        assert parts(net, nodes, EARTHING).time(k['X1'])[1] == 'Ik min 2.000 kA, cleared by Q1'


def test_no_disconnection_time_where_no_earth_fault_is_to_be_cleared():
    net, k, nodes = circuit('ABC')
    system = SimpleNamespace(node_system=dict.fromkeys(range(1, 5), 'IT'), line_faults={}, node_zone={}, frequency_hz=50)
    assert parts(net, nodes, system).time(k['W1']) is None
    assert parts(net, nodes, system).faults(k['W1']) == {}


# Smallest fault between live conductors: L-09

def test_half_a_neutral():
    """By hand: C16, L-N and L-L 100 A. The thermal release takes t, read from its curve. Phase
    conductors of 300 A for 1 s withstand 100 A for (300/100)^2 = 9 s and more, half a
    neutral for (150/100)^2 = 2.25 s."""
    for neutral, withstand in ((1, None), (0.5, 2.25), (2, None)):
        net, k, nodes = circuit('ABC', ln_min=0.1)
        line = cable(net, k, neutral, i_sc=0.3)
        for node in nodes.values():
            node['ikss_ka_2ph_min'] = {'value': 0.1}
        clearing_s, withstand_s = heating(net, k, nodes)
        assert clearing_s == pytest.approx(max(net.model.base_elements[k['Q1']].line_protection_model.get_time(100)))
        # A larger neutral does not help, as the current flows in the phase as well
        assert withstand_s == pytest.approx(withstand or line.withstand_time(100))
        assert rule_result(net, nodes, 'L-09', 'W1', k) == ('passed' if clearing_s <= withstand_s else 'failed')
        assert withstand or withstand_s > 5
    assert rule_result(net, nodes, 'L-04', 'W1', k) is not None


def test_largest_fault_with_half_a_neutral():
    """C121. By hand: C16 clears in 0.01 s. Half a neutral of a line of 800 A for 1 s withstands
    400^2 = 160000 A2s, the phase conductors 640000. In 0.01 s, 3 kA carries 90000 A2s and 7 kA
    490000: only the let-through energy could show that the neutral withstands this."""
    for neutral, ln_max, verdict in ((0.5, 3, 'passed'), (0.5, 7, 'not checked'), (1, 7, 'passed'), (2, 7, 'passed'),
                                     (0.5, None, 'not checked'), (1, None, 'passed')):
        net, k, nodes = circuit('ABC', ln_max=ln_max)
        cable(net, k, neutral, i_sc=0.8)
        assert rule_result(net, nodes, 'L-09', 'W1', k) == verdict
        if verdict == 'not checked':
            with pytest.raises(MissingData) as error:
                heating(net, k, nodes)
            assert error.value.reason == ('largest fault current between phase and neutral at the source end' if ln_max is None
                                          else 'let-through energy (I²t) of Q1 for the largest fault')


def test_let_through_energy_of_the_largest_fault_with_a_reduced_neutral():
    # The same line. The energy that Q1 lets through at 7 kA decides
    for neutral in (0.5, 0.2):
        net, k, nodes = feeder(('G1', 'grid', [1]), ('Q1', 'circuitbreaker', [1, 2], MCB), ('W1', 'line_cable', [2, 3]),
                               ('X1', 'load', [3]), let_through=('Q1',), Q1=16)
        for node in nodes.values():
            node.update(values(ln_min=1, ln_max=7))
        cable(net, k, neutral, i_sc=0.8)
        energy = AnalysisContext(net.model, node_results=nodes).let_through.energy(k['W1'], k['Q1'], 7)
        assert 25600 < energy < 160000     # (0.2 x 800)^2 and (0.5 x 800)^2
        assert rule_result(net, nodes, 'L-09', 'W1', k) == ('passed' if neutral == 0.5 else 'failed')


def test_the_worst_fault_can_lie_between_the_ends_of_the_line():
    """A breaker with a short time delay of 0.3 s up to 12 kA, and 0.02 s above. By hand, half a
    neutral of 10 kA for 1 s withstands 5000^2 = 25e6 A2s. At the far end 5 kA carries
    5000^2 x 0.3 = 7.5e6, at the origin 14 kA carries 14000^2 x 0.02 = 3.9e6. Just below 12 kA
    it is 12000^2 x 0.3 = 43e6. The full conductor withstands 100e6."""
    for neutral, verdict in ((0.5, 'failed'), (1, 'passed')):
        net, k, nodes = circuit('ABC', ln_min=5, ln_max=14)
        cable(net, k, neutral, i_z=300, i_sc=10)
        points = [(200, 3600), (1000, 100), (1000, 0.3), (12000, 0.3), (12000, 0.02), (50000, 0.02)]
        net.model.base_elements[k['Q1']].line_protection_model = model(points, [(i*0.8, t*0.5) for i, t in points])
        assert rule_result(net, nodes, 'L-09', 'W1', k) == verdict
        if neutral == 0.5:
            clearing_s, withstand_s = heating(net, k, nodes)
            assert (clearing_s, withstand_s) == (pytest.approx(0.3), pytest.approx(25e6/12000**2, rel=1e-4))


def test_five_seconds_is_no_limit():
    """The owner, 2026-12-27: longer faults are compared with the damage curve. By hand:
    from 1.45 x 20 = 29 A at 3600 s to 2000/sqrt(10) = 632 A at 10 s, straight on a
    logarithmic chart."""
    net, k, nodes = circuit('ABC', ln_min=0.06)
    line = cable(net, k)
    expected = 10*(3600/10)**(math.log(632.4555/60)/math.log(632.4555/29))
    assert line.withstand_time(60) == pytest.approx(expected, rel=1e-4)
    clearing_s, withstand_s = heating(net, k, nodes)
    assert 5 < clearing_s < withstand_s == pytest.approx(expected, rel=1e-4)
    assert rule_result(net, nodes, 'L-09', 'W1', k) == 'passed'
    # Up to 5 s the formula alone counts
    assert line.withstand_time(1000) == pytest.approx(4)
    assert line.withstand_time(1000, 0.5) == pytest.approx(1)


@pytest.mark.parametrize('i_n, i_z, ln_min, verdict', [
    (16, 20, 0.018, 'passed'),   # carried without a time limit, and never tripped
    (16, 20, 0.022, 'failed'),   # above Iz, and below the curve of the device (1.45 x 16 = 23.2 A)
    (16, 20, 0.026, 'passed'),   # above Iz, cleared within the hour
    (20, 20, 0.028, 'failed'),   # the same with a device rated as the line: 1.45 x 20 = 29 A
    (32, 20, 0.018, 'passed'),   # carried without a time limit, whatever the device
    (32, 20, 0.026, 'failed'),   # no overload protection: 32 A > 20 A, the fault stays on
    (32, 20, 0.034, 'failed')])  # above 1.45 x 20 A, and below the curve of the device
def test_a_fault_in_the_range_of_the_overload_protection(i_n, i_z, ln_min, verdict):
    """The rated current of the device is not above that of the line (433.1), but this does not
    show that a short circuit is cleared (434.5.2)"""
    net, k, nodes = circuit('A', ln_min=ln_min, Q1=i_n)
    cable(net, k, i_z=i_z)
    assert rule_result(net, nodes, 'L-09', 'W1', k) == verdict


def test_time_limit_just_above_the_rated_current():
    """By hand: the damage curve starts at 1.45 x 20 = 29 A with 3600 s. A smaller current heats
    the line less, so it is withstood for at least as long. The curve of a
    C16 breaker starts at 1.45 x 16 = 23.2 A. At 26 A it takes 125/((26/23.2)^2 - 1) = 489 s."""
    net, k, nodes = circuit('A', ln_min=0.026)
    cable(net, k)
    clearing_s, withstand_s = heating(net, k, nodes)
    assert clearing_s == pytest.approx(125/((26/23.2)**2 - 1), rel=2e-2) and withstand_s == 3600
    # A slow device decides: 1 h is the limit from 20 to 29 A
    for t_s, verdict in ((3500, 'passed'), (3700, 'failed')):
        points = [(21, t_s), (28, t_s), (28, 0.01), (50000, 0.01)]
        net.model.base_elements[k['Q1']].line_protection_model = model(points, [(i*0.8, t*0.5) for i, t in points])
        assert rule_result(net, nodes, 'L-09', 'W1', k) == verdict


def test_all_faults_above_the_rating_of_a_reduced_neutral():
    """Half a neutral of a line of 40 A carries 20 A. At the far end 18 A flow, which it carries.
    Nearer to the source a fault has 20 to 23.2 A, and C16 never clears it. C10 trips from
    14.5 A on."""
    for i_n, verdict in ((16, 'failed'), (10, 'passed')):
        net, k, nodes = circuit('A', ln_min=0.018, ln_max=1, Q1=i_n)
        cable(net, k, 0.5, i_z=40)
        assert rule_result(net, nodes, 'L-09', 'W1', k) == verdict


def test_a_line_without_a_rated_current():
    # 100 A is cleared in t s. The formula alone gives (2000/100)^2 = 400 s
    for i_sc, verdict in ((2.0, 'passed'), (0.23, 'not checked'), (0.1, 'failed')):
        net, k, nodes = circuit('A', ln_min=0.1)
        cable(net, k, i_z=0, i_sc=i_sc)
        clearing_s = max(net.model.base_elements[k['Q1']].line_protection_model.get_time(100))
        assert 5.29 < clearing_s < 400
        assert rule_result(net, nodes, 'L-09', 'W1', k) == verdict


@pytest.mark.parametrize('i_n, i_z, ln_min, verdict', [
    (16, 20, 0.1, 'not checked'),    # cleared in seconds
    (16, 20, 1, 'not checked'),      # cleared at once
    (16, 20, 0.018, 'passed'),       # carried without a time limit
    (16, 20, 0.022, 'failed'),       # above the rated current and never cleared
    (16, 20, 0.026, 'not checked'),  # above the rated current, cleared in minutes
    (32, 20, 0.034, 'failed'),       # above the rated current and never cleared
    (32, 0, 0.034, 'not checked')])  # no rated current either
def test_a_line_without_a_short_time_current_rating(i_n, i_z, ln_min, verdict):
    # As the NAYY cables of the library
    net, k, nodes = circuit('A', ln_min=ln_min, Q1=i_n)
    cable(net, k, i_z=i_z, i_sc=0)
    assert rule_result(net, nodes, 'L-09', 'W1', k) == verdict
    if verdict == 'not checked':
        with pytest.raises(MissingData) as error:
            heating(net, k, nodes)
        assert error.value.reason == 'short-time current rating of W1'


RCBO = dict(type='LV breakers', subtype='RCBO', prot_curve_type='C Curve')


@pytest.mark.parametrize('phases', ['A-B', 'ABC'])
def test_an_earth_fault_release_does_not_clear_a_fault_between_phases(phases):
    """C116. By hand: C16 trips at once above 10 x 16 = 160 A, and its residual current part
    at 30 mA. A fault between phases of 100 A needs the thermal release (seconds), one of
    200 A does not. The line withstands 100 A for (200/100)^2 = 4 s."""
    for ll_min, verdict in ((0.1, 'failed'), (0.2, 'passed')):
        net, k, nodes = circuit(phases, lg_min=0.05, ln_min=5)
        cable(net, k, i_sc=0.2)
        device = net.model.base_elements[k['Q1']]
        for code, value in dict(RCBO, In=16, I0=0.03).items():
            device.set_text_field_value(code, value)
        device.calculate_parameters()
        assert device.ground_protection_model is not None
        for node in nodes.values():
            node['ikss_ka_2ph_min'] = {'value': ll_min}
            del node['ikss_ka_ln_min']
        clearing_s, withstand_s = heating(net, k, nodes)
        assert clearing_s == pytest.approx(max(device.line_protection_model.get_time(ll_min*1000)))
        assert withstand_s == pytest.approx((0.2/ll_min)**2)
        assert rule_result(net, nodes, 'L-09', 'W1', k) == verdict
        # The residual current part clears the fault to earth
        assert rule_result(net, nodes, 'P-01', 'W1', k) == 'passed'


@pytest.mark.parametrize('phases', ['A', 'A-B', 'ABC'])
def test_an_rccb_leaves_these_faults_to_the_breaker_above(phases):
    """C16 clears 500 A at once (above 160 A), C100 with its thermal release only. The line
    withstands it for (1000/500)^2 = 4 s."""
    middle = [('Q2', 'circuitbreaker', [2, 3], RCCB)]
    for i_n, verdict in ((16, 'passed'), (100, 'failed')):
        net, k, nodes = circuit(phases, middle=middle, ln_min=0.5, Q1=i_n)
        cable(net, k, i_sc=1)
        for node in nodes.values():
            if phases != 'A':
                node['ikss_ka_2ph_min'] = {'value': 0.5}
        assert heating(net, k, nodes)[1] == pytest.approx(4)
        assert rule_result(net, nodes, 'L-09', 'W1', k) == verdict
        # The fault to earth is cleared by the RCCB
        assert set(parts(net, nodes).faults(k['W1'])) == {k['Q2']}


def test_an_rccb_without_overcurrent_protection_above():
    # L-04 reports it. L-09 does not repeat it
    net, k, nodes = feeder(('G1', 'grid', [1]), ('Q2', 'circuitbreaker', [1, 2], RCCB), ('W1', 'line_cable', [2, 3]),
                           ('X1', 'load', [3]))
    assert rule_result(net, nodes, 'L-04', 'W1', k) == 'failed'
    assert rule_result(net, nodes, 'L-09', 'W1', k) is None


def test_let_through_energy_of_the_smallest_fault():
    # 3 kA carries 3000^2 x 0.01 = 90000 A2s in 0.01 s. The line withstands 200^2 = 40000
    net, k, nodes = circuit('ABC', ln_min=3)
    cable(net, k, i_sc=0.2)
    for node in nodes.values():
        node['ikss_ka_2ph_min'] = {'value': 3}
    assert rule_result(net, nodes, 'L-09', 'W1', k) == 'not checked'
    net, k, nodes = feeder(('G1', 'grid', [1]), ('Q1', 'circuitbreaker', [1, 2], MCB), ('W1', 'line_cable', [2, 3]),
                           ('X1', 'load', [3]), let_through=('Q1',), Q1=16)
    cable(net, k, i_sc=0.2)
    context = AnalysisContext(net.model, node_results=nodes)
    energy = context.let_through.energy(k['W1'], k['Q1'], 3)
    assert 0 < energy < 90000
    clearing_s, withstand_s = heating(net, k, nodes)
    assert (clearing_s, withstand_s) == (pytest.approx(energy/3000**2), pytest.approx(40000/3000**2))


def test_size_of_the_neutral_from_the_resistances():
    from gelectrical.elementmodel.line import Line
    # Bus trunking and custom lines: Rn = (R0n - R)/3, so half a neutral has R0n = 7 R
    line = SimpleNamespace(fields={code: {'value': value} for code, value in (('r_ohm_per_km', 0.1), ('r0n_ohm_per_km', 0.7))},
                           has_neutral=lambda: True)
    assert Line.neutral_size(line) == pytest.approx(0.5)
    line.fields['r0n_ohm_per_km']['value'] = 0.1
    assert Line.neutral_size(line) is None
    line.has_neutral = lambda: False
    line.fields['r0n_ohm_per_km']['value'] = 10000
    assert Line.neutral_size(line) is None


def test_not_checked_where_the_fault_is_not_known():
    # Ik min needs it on a circuit of phase and neutral. The disconnection does not
    net, k, nodes = circuit(ln_min=None, ln_max=None)
    assert parts(net, nodes).ik_min(k['Q1']) is None
    assert [rule_result(net, nodes, rule, ref, k) for rule, ref in
            (('P-01', 'W1'), ('P-02', 'X1'), ('L-09', 'W1'))] == ['passed', 'passed', 'not checked']
    # On a three phase circuit only L-09 needs it, unless the fault between phases fails it
    for i_sc, verdict in ((2, 'not checked'), (0.01, 'failed')):
        net, k, nodes = circuit('ABC', ln_min=None, ln_max=None)
        cable(net, k, i_sc=i_sc)
        for node in nodes.values():
            node['ln_fault_path'] = {'value': 'not known'}
            node['ikss_ka_2ph_min'] = {'value': 0.1}
        assert parts(net, nodes).ik_min(k['Q1']) == 0.1
        assert rule_result(net, nodes, 'P-01', 'W1', k) == 'passed'
        assert rule_result(net, nodes, 'L-09', 'W1', k) == verdict


def test_selectivity_up_to_the_largest_fault():
    chain = [('Q2', 'circuitbreaker', [2, 3], MCB)]
    for phases, expected in (('A', 7), ('A-B', math.sqrt(3)/2*6), ('ABC', 7)):
        net, k, nodes = circuit(phases, middle=chain, Q1=63, Q2=16)
        (case,) = AnalysisContext(net.model, node_results=nodes).selectivity.cases(k['Q2'])
        assert case.ik_a == pytest.approx(expected*1000)


def test_let_through_at_the_largest_fault():
    net, k, nodes = feeder(('G1', 'grid', [1]), ('Q1', 'circuitbreaker', [1, 2], MCB), ('W1', 'line_cable', [2, 3]),
                           ('X1', 'load', [3]), let_through=('Q1',), Q1=16)
    before = parts(net, nodes).let_through(k['W1'])
    assert before['i2t_ln'] is None
    for node in nodes.values():
        node.update(values(ln_max=7))
    after = parts(net, nodes).let_through(k['W1'])
    assert after['i2t_phase'] == after['i2t_ln'] > before['i2t_phase']
    assert after['i2t_3ph'] == before['i2t_3ph']

# SPDX-License-Identifier: GPL-3.0-or-later
"""Rule L-04 (ADR 0093, option H): the overload protection of a line by two numbers, and its
short circuit protection by the curves from the smallest to the largest fault."""

import math
from types import SimpleNamespace

import pytest

from gelectrical.model import coordinationstudy, lineprotection
from gelectrical.model.analysiscontext import AnalysisContext
from gelectrical.model.lineprotection import SECOND_EARTH_FAULT, Curve, FaultRange, Trip
from gelectrical.model.protectionduty import LINE_EARTH, LINE_LINE, LINE_NEUTRAL, fault_of
from gelectrical.model.rulescheck import check_rules

from .test_conventional_times import SIZES, breaker, fuse
from .test_line_checks import NO_DEVICE
from .test_neutral_fault_rules import RCBO, RCCB, cable, circuit, rule_result, values
from .test_protection_parts import MCB, feeder
from .test_rule_errors import ALL_RULES
from .test_selectivity import _Node, model

UNKNOWN = '. The overload protection is sufficient, the short circuit protection is not known'


def verdict(net, k, nodes, ref='W1'):
    """``(status, reason)`` of L-04"""
    net.model.node_elements = {(0, gnode): _Node(results) for gnode, results in nodes.items()}
    rules = {caption: rule for caption, rule in ALL_RULES.items() if rule.id == 'L-04'}
    (result,) = check_rules(AnalysisContext(net.model), {}, {}, rules, {k[ref]})
    return result.status, result.reason


def faults(nodes, low, high, lg_low=None, lg_high=None):
    """All faults from ``low`` to ``high`` (kA), those to earth from ``lg_low`` to ``lg_high``"""
    lg_low, lg_high = low if lg_low is None else lg_low, high if lg_high is None else lg_high
    for node in nodes.values():
        node.update(values(**{'2ph_min': low, '3ph_min': low, 'ln_min': low, '3ph_max': high, 'ln_max': high,
                              '1ph_min': lg_low, '1ph_max': lg_high}))


def line_with(element, i_z, i_sc, low=3, high=4, **earth):
    """Q1 - W1 - X1 with the curve and rated current of ``element``, and a line of ``i_z`` (A) and
    ``i_sc`` (kA, 1 s)"""
    net, k, nodes = circuit('ABC')
    device = net.model.base_elements[k['Q1']]
    device.line_protection_model = element.line_protection_model
    device.ground_protection_model = getattr(element, 'ground_protection_model', None)
    device.fields['In']['value'] = element.fields['In']['value']
    cable(net, k, i_z=i_z, i_sc=i_sc)
    faults(nodes, low, high, **earth)
    return net, k, nodes


def pvc(i_z):
    """Rating (kA, 1 s) of the smallest copper cable with PVC insulation for ``i_z``"""
    return 0.115*next((size for rating, size in SIZES if rating >= i_z), 2*300)


# Overload: two numbers (433.1)

LIMITS = [(lambda: breaker('MCB', 'C Curve', 80), 80), *((lambda i_n=i_n: fuse(i_n), 1.6*i_n/1.45) for i_n in (80, 200, 630))]


@pytest.mark.parametrize('element, i_z', LIMITS)
def test_a_device_at_the_limit_of_the_overload_protection(element, i_z):
    """MCB 80 A with Iz = In, and gG fuses with 1.45 Iz = I2 = 1.6 In. They take 2 h to 4 h at I2, where the damage
    curve starts with 1 h. 433.1 allows this. A fault of 10 In and more is cleared in time."""
    device = element()
    i_n = device.fields['In']['value']
    low, i_sc = i_n/100, 2*pvc(i_z)
    for digits in (0, 1e-12, -1e-12):
        assert verdict(*line_with(device, i_z*(1 + digits) if digits > 0 or i_n != i_z else i_z, i_sc, low, 2*low)) == ('passed', '')
    # A smallest fault at which the device is still too slow fails the short circuit part
    status, reason = verdict(*line_with(device, i_z, i_sc, 1.46*i_z/1000, 2*low))
    assert status == 'failed' and reason.startswith('Short circuit: Q1 takes up to ')


@pytest.mark.parametrize('element, i_z', LIMITS)
def test_a_device_just_outside_the_limit(element, i_z):
    device = element()
    i_n = device.fields['In']['value']
    status, reason = verdict(*line_with(device, i_z*0.999, 2*pvc(i_z), i_n/100, i_n/50))
    assert status == 'failed'
    if i_n == i_z:
        assert reason == 'Overload: the rated current of Q1 (80 A) is above the current rating of W1 (79.92 A)'
    else:
        assert reason == ('Overload: Q1 is sure to trip only from %.4g A. This must not be above %.4g A, 1.45 times the current '
                          'rating of W1' % (1.6*i_n, 1.6*i_n*0.999))


def test_overload_where_the_largest_fault_is_small():
    """I2 counts also where no fault reaches 1.45 Iz. By hand: a gG fuse of 20 A trips surely from 32 A, the line of
    21 A allows 30.45 A."""
    assert verdict(*line_with(fuse(20), 21, 2, 0.025, 0.029))[0] == 'failed'
    assert verdict(*line_with(fuse(20), 22.1, 2, 0.025, 0.029)) == ('passed', '')


def test_a_magnetic_release_gives_no_overload_protection():
    """Sure to trip from 160 A only. The overload protection may be elsewhere (433.2, 433.3), but nothing in the project
    says so: the rule fails, and names this part alone"""
    device = SimpleNamespace(line_protection_model=model([(160, 1e5), (160, 0.02), (1e4, 0.02)], [(128, 1e5), (128, 0.01), (1e4, 0.01)]),
                             fields={'In': {'value': 16}})
    assert verdict(*line_with(device, 20, 2)) == (
        'failed', 'Overload: Q1 is sure to trip only from 160 A. This must not be above 29 A, 1.45 times the current rating of W1')


def test_both_parts_are_named():
    # C32 on a line of 20 A and 172.5 A for 1 s, smallest fault 100 A
    net, k, nodes = line_with(breaker('MCB', 'C Curve', 32), 20, 0.1725, 0.1, 1)
    status, reason = verdict(net, k, nodes)
    assert status == 'failed' and reason.startswith('Overload: the rated current of Q1 (32 A)') and '. Short circuit: Q1 takes' in reason


def test_no_device_and_no_curve():
    net, k, nodes = feeder(('G1', 'grid', [1]), ('W1', 'line_cable', [1, 2]), ('X1', 'load', [2]))
    assert verdict(net, k, nodes) == ('failed', NO_DEVICE)
    net, k, nodes = line_with(breaker('MCB', 'C Curve', 16), 20, 2)
    net.model.base_elements[k['Q1']].line_protection_model = None
    assert verdict(net, k, nodes) == ('failed', 'Q1 has no trip curve')


# Short circuit: from the smallest to the largest fault (434.5.2)

def test_c16_on_a_small_cable():
    """1.5 mm2 with 16 A, 172.5 A for 1 s. By hand: at 54.5 A the breaker takes 125/((54.5/23.2)^2 - 1) = 27.6 s, the
    cable withstands 10 s. From 160 A on it trips at once."""
    mcb = breaker('MCB', 'C Curve', 16)
    assert verdict(*line_with(mcb, 16, 0.1725, 0.2, 1)) == ('passed', '')
    assert verdict(*line_with(mcb, 16, 0.1725, 0.0545, 1)) == (
        'failed', 'Short circuit: Q1 takes up to 27.6 s to clear 54.55 A (L-L). The conductors withstand it for 10 s')
    # Just below 160 A it takes 2.68 s, and the cable withstands 1.16 s. All faults up to the largest count
    assert verdict(*line_with(mcb, 16, 0.1725, 0.15, 1))[0] == 'failed'
    # A larger cable for the same breaker
    assert verdict(*line_with(mcb, 16, 0.46, 0.0545, 1)) == ('passed', '')


@pytest.mark.parametrize('code, reason', [
    ('2ph_min', 'smallest fault current between phases at the load end'),
    ('1ph_min', 'smallest L-G fault current at the load end'),
    ('ln', 'fault current between phase and neutral at the source end; smallest fault current between phase and neutral at '
           'the load end')])
def test_a_smallest_fault_that_is_not_known(code, reason):
    mcb = breaker('MCB', 'C Curve', 16)
    net, k, nodes = line_with(mcb, 20, 2, 0.5, 1)
    for node in nodes.values():
        if code == 'ln':
            del node['ikss_ka_ln_min'], node['ikss_ka_ln_max']
            node['ln_fault_path'] = {'value': 'not known'}
        else:
            del node['ikss_ka_' + code]
    assert verdict(net, k, nodes) == ('not_checked', reason + UNKNOWN)
    # What is known can still fail: the overload part, and the largest fault
    cable(net, k, i_z=15, i_sc=2)
    assert verdict(net, k, nodes)[0] == 'failed'
    # By hand: L-L is 86.6 A at the origin. C16 takes 125/((86.6/23.2)^2 - 1) = 9.7 s, the line withstands
    # (172.5/86.6)^2 = 4 s
    for node in nodes.values():
        for name in ('3ph_max', '1ph_max') + (('ln_max',) if code != 'ln' else ()):
            node['ikss_ka_' + name] = {'value': 0.1}
    cable(net, k, i_z=20, i_sc=0.1725)
    assert verdict(net, k, nodes)[1].startswith('Short circuit: Q1 takes up to 9.66 s to clear 86.6 A (L-L).')


def test_no_results_at_the_load_end():
    net, k, nodes = line_with(breaker('MCB', 'C Curve', 16), 20, 2, 0.5, 1)
    for code in [code for code in nodes[4] if code.endswith('_min')]:
        del nodes[4][code]
    assert verdict(net, k, nodes) == ('not_checked', 'short circuit results at the load end' + UNKNOWN)
    assert rule_result(net, nodes, 'L-09', 'W1', k) == 'not checked'


def test_a_smaller_fault_behind_a_thinner_cable():
    """W1 - W2 - X1 below one breaker. A fault at the end of W2 flows in W1 too. C16 takes 27.7 s for 54.5 A, W1 withstands
    it for 10 s, though a fault at its own end is cleared at once."""
    for middle, status in ((('W2', 'line_cable', [3, 4]), 'failed'), (('Q2', 'circuitbreaker', [3, 4], MCB), 'passed')):
        net, k, nodes = feeder(('G1', 'grid', [1]), ('Q1', 'circuitbreaker', [1, 2], MCB), ('W1', 'line_cable', [2, 3]), middle,
                               ('X1', 'load', [4]), Q1=16)
        cable(net, k, i_z=16, i_sc=0.1725)
        faults({gnode: node for gnode, node in nodes.items() if gnode < 4}, 0.5, 1)
        faults({4: nodes[4]}, 0.0545, 0.5)
        assert verdict(net, k, nodes)[0] == status


# Faults to earth

def test_a_small_earth_fault_of_a_tt_system():
    """Line of 16 A, C16, L-G 40 to 50 A and all other faults from 0.5 kA on. By hand at 40 A: C16 takes 63 s, the cable (16 A, 172.5 A for 1 s)
    withstands 51 s. The residual current part of an RCBO clears it at once."""
    earth = dict(lg_low=0.04, lg_high=0.05)
    mcb = breaker('MCB', 'C Curve', 16)
    status, reason = verdict(*line_with(mcb, 16, 0.1725, 0.5, 1, **earth))
    assert status == 'failed' and '(L-G)' in reason
    rcbo = breaker('RCBO', 'C Curve', 16)
    assert rcbo.ground_protection_model is not None
    assert verdict(*line_with(rcbo, 16, 0.1725, 0.5, 1, **earth)) == ('passed', '')
    # The release does not help with a fault between live conductors
    assert verdict(*line_with(rcbo, 16, 0.1725, 0.05, 1, **earth))[0] == 'failed'
    # Below 1.45 Iz there is no damage curve. P-01 checks that such a fault is disconnected
    assert verdict(*line_with(mcb, 16, 0.1725, 0.5, 1, lg_low=0.01, lg_high=0.02)) == ('passed', '')
    # No way back to the source: no current that heats the line
    assert verdict(*line_with(mcb, 16, 0.1725, 0.5, 1, lg_low=0, lg_high=0)) == ('passed', '')


@pytest.mark.parametrize('lg_low, others, status', [(0.05, 0.5, 'passed'), (0.05, 0.1, 'failed'), (0.5, 0.5, 'passed')])
def test_an_rccb_between_the_breaker_and_the_line(lg_low, others, status):
    # The RCCB clears the fault to earth, and C16 must clear the others
    net, k, nodes = circuit('ABC', middle=[('Q2', 'circuitbreaker', [2, 3], RCCB)])
    cable(net, k, i_z=16, i_sc=0.1725)
    faults(nodes, others, 1, lg_low=lg_low)
    assert verdict(net, k, nodes)[0] == status


def test_a_slow_earth_fault_release_and_a_fast_line_curve():
    """The fastest of the two counts, and they can cross. By hand: the release takes 5 s from 1 A on, the line curve 100 s
    up to 200 A and 0.02 s above. The line (1 kA, 1 s) withstands 10 s at 316 A and 1 h at 29 A,
    so 10 x 360^(log(316/200)/log(316/29)) = 30.9 s at 200 A."""
    line_curve = model([(20, 3600), (25, 100), (200, 100), (200, 0.02), (1e4, 0.02)], [(18, 1800), (20, 50), (160, 50), (160, 0.01), (1e4, 0.01)])
    release = model([(1, 5), (1e4, 5)], [(0.5, 2), (1e4, 2)])
    device = SimpleNamespace(line_protection_model=line_curve, ground_protection_model=release, fields={'In': {'value': 16}})
    assert verdict(*line_with(device, 20, 1, 0.3, 0.9, lg_low=0.1)) == ('passed', '')
    device.ground_protection_model = None
    assert verdict(*line_with(device, 20, 1, 0.3, 0.9, lg_low=0.1)) == (
        'failed', 'Short circuit: Q1 takes up to 100 s to clear 200 A (L-G). The conductors withstand it for 30.9 s')


def test_the_second_earth_fault_of_an_it_system():
    """It can be the smallest fault of all. Both faults can be below Q1, where no residual current flows, so its line
    curve has to clear it"""
    for i_ka, status in ((0.0545, 'failed'), (0.3, 'passed'), (None, 'not_checked')):
        net, k, nodes = line_with(breaker('RCBO', 'C Curve', 16), 16, 0.1725, 0.5, 1, lg_low=0, lg_high=0)

        def second_at(_ekey, _device_key, i_ka=i_ka):
            if i_ka is None:
                raise lineprotection.MissingData('earth connection')
            return fault_of(LINE_LINE, i_ka, 0.415)
        context = AnalysisContext(net.model, node_results=nodes)
        context.line_protection.it_faults = SimpleNamespace(second_elements={k['W1']: (4,)}, second_at=second_at)
        ranges, missing = context.line_protection.ranges(k['W1'], k['Q1'])
        found = [faults for faults in ranges if faults.kind == SECOND_EARTH_FAULT]
        assert (missing == ['earth connection']) == (not found) == (status == 'not_checked')
        if found:
            worst = context.line_protection.slowest(k['W1'], found[0])
            assert (worst.clearing_s > worst.withstand_s) == (status == 'failed')


# Transformer, bus trunking, let-through energy

def test_a_device_behind_a_transformer():
    """Q1 at 11 kV clears 10 A and more in 2 s, and is sure to trip from 5 A. By hand for a Dyn transformer: 10 A are 265 A
    at 415 V for a three phase fault, 230 A for L-L, and 459 A for a fault of one phase. Below that it takes 100 s. The
    line (100 A, 3 kA for 1 s) withstands 400 A for 56 s and more."""
    for low, lg_low, status in ((0.5, 0.5, 'passed'), (0.4, 0.5, 'failed'), (0.5, 0.4, 'failed')):
        net, k, nodes = feeder(('G1', 'grid', [1]), ('Q1', 'circuitbreaker', [1, 2], MCB), ('T1', 'transformer', [2, 3]),
                               ('W1', 'line_cable', [3, 4]), ('X1', 'load', [4]), voltages={1: 11, 2: 11})
        elements = {ref: net.model.base_elements[key] for ref, key in k.items()}
        elements['T1'].set_text_field_value('vector_group', 'Dyn')
        elements['Q1'].res_fields['vn_kv']['value'] = 11
        elements['Q1'].fields['In']['value'] = 3
        elements['Q1'].line_protection_model = model([(5, 100), (10, 100), (10, 2), (1e4, 2)], [(4, 50), (8, 50), (8, 1), (1e4, 1)])
        cable(net, k, i_z=100, i_sc=3)
        faults(nodes, low, 1, lg_low=lg_low)
        for node in nodes.values():
            node.update(values(**{'2ph_min': 0.35, '3ph_min': 0.4}))
        found, reason = verdict(net, k, nodes)
        assert found == status
        if status == 'failed':
            assert ('L-N' if low == 0.4 else 'L-G') in reason
        ranges, missing = AnalysisContext(net.model, node_results=nodes).line_protection.ranges(k['W1'], k['Q1'])
        assert missing == [] and {faults.kind: faults.share for faults in ranges} == {
            LINE_LINE: pytest.approx(2/math.sqrt(3)), '3ph': 1, LINE_NEUTRAL: pytest.approx(1/math.sqrt(3)), LINE_EARTH: pytest.approx(1/math.sqrt(3))}
        # The strips of the coordination view agree with the rule
        strips, _panels = coordinationstudy._protection_strips(AnalysisContext(net.model, node_results=nodes), k['W1'], k['Q1'])
        assert [strip['fault'] for strip in strips] == ['3ph', 'lg']
        assert any(part['status'] == 'not_protected' for strip in strips for part in strip['intervals']) == (status == 'failed')


def test_the_overload_currents_are_at_the_voltage_of_the_line():
    net, k, nodes = feeder(('G1', 'grid', [1]), ('Q1', 'circuitbreaker', [1, 2], MCB), ('T1', 'transformer', [2, 3]),
                           ('W1', 'line_cable', [3, 4]), ('X1', 'load', [4]), voltages={1: 11, 2: 11}, Q1=10)
    net.model.base_elements[k['Q1']].res_fields['vn_kv']['value'] = 11
    cable(net, k, i_z=100, i_sc=100)
    assert verdict(net, k, nodes)[1].startswith('Overload: the rated current of Q1 (265.1 A) is above the current rating of W1 (100 A) '
                                                '(currents at the voltage of W1)')


@pytest.mark.parametrize('t_s, low, high, status', [
    (0.02, 5, 9, 'passed'),      # below Icw
    (0.02, 5, 12, 'failed'),     # the curve ends at Icw with 0.01 s
    (0.01, 5, 12, 'passed'),
    (2, 5, 9, 'passed'), (2, 5, 9.99, 'passed'), (5, 5, 9, 'failed')])
def test_bus_trunking(t_s, low, high, status):
    """Icw 10 kA for 1 s. By hand: 5 kA for 4 s, 9 kA for 1.23 s"""
    net, k, nodes = feeder(('G1', 'grid', [1]), ('Q1', 'circuitbreaker', [1, 2], MCB), ('W1', 'line_bus', [2, 3]), ('X1', 'load', [3]))
    bus = net.model.base_elements[k['W1']]
    for code, value in (('i_cw', 10), ('phase_sc_current_rating', 10), ('max_i_ka', 0.4), ('df', 1), ('parallel', 1)):
        bus.fields[code]['value'] = value
    bus.calculate_damage_curve()
    device = net.model.base_elements[k['Q1']]
    device.fields['In']['value'] = 400
    device.line_protection_model = model([(520, 3600), (4000, 10), (4000, t_s), (5e4, t_s)], [(420, 1800), (3200, 5), (3200, t_s/2), (5e4, t_s/2)])
    faults(nodes, low, high)
    expected = 'failed' if t_s == 2 else status
    assert verdict(net, k, nodes)[0] == expected


def test_let_through_energy_at_the_largest_fault():
    # Decided at the origin, so it also fails where a smallest fault is not known
    for i_sc, known, status in ((0.8, True, 'passed'), (0.2, True, 'failed'), (0.2, False, 'failed'), (0.8, False, 'not_checked')):
        net, k, nodes = feeder(('G1', 'grid', [1]), ('Q1', 'circuitbreaker', [1, 2], MCB), ('W1', 'line_cable', [2, 3]),
                               ('X1', 'load', [3]), let_through=('Q1',), Q1=16)
        cable(net, k, i_sc=i_sc)
        if not known:
            for node in nodes.values():
                del node['ikss_ka_1ph_min']
        found, reason = verdict(net, k, nodes)
        assert found == status
        if status == 'failed':
            assert reason.startswith('Short circuit: Q1 lets through 6e+04 A²s at the largest fault. The conductors withstand')


# The worst current of a range

def test_the_worst_current_is_found():
    """Against the comparison of the whole curves, which L-04 used before, and against a scan of 2000 currents"""
    counts = {True: 0, False: 0}
    for device in (*(breaker('MCB', 'C Curve', i_n) for i_n in (16, 40, 63)), fuse(32), fuse(200), breaker('MCCB', 'Microprocessor', 100)):
        trip = Trip([[Curve(device.line_protection_model)]])
        i_n = device.fields['In']['value']
        for i_z in (0.9*i_n, 1.2*i_n, 2*i_n):
            for i_sc in (0.01*i_n, 0.05*i_n):
                net, k, nodes = line_with(device, i_z, i_sc)
                line = net.model.base_elements[k['W1']]
                protection = AnalysisContext(net.model, node_results=nodes).line_protection
                for high in (3*i_n, 30*i_n, 1e5):
                    whole = protection.slowest(k['W1'], FaultRange(LINE_LINE, 1e-3, high, 1, trip))
                    contained = device.line_protection_model.contains(line.damage_model.linestring_upper_log, curve='upper',
                                                                      direction='right', i_max=high, below_start=True)
                    passes = whole is None or whole.clearing_s <= whole.withstand_s
                    assert passes == contained, (i_n, i_z, i_sc, high)
                    counts[passes] += 1
                    low = 2.5*i_n
                    part = protection.slowest(k['W1'], FaultRange(LINE_LINE, low, high, 1, trip))
                    ratios = [device.line_protection_model.clearing_time(i)/line.withstand_time(i)
                              for i in (low*(high/low)**(n/2000) for n in range(1, 2000)) if 1.45*i_z < i < min(10000*i_sc, 10**trip.end)]
                    if ratios:
                        assert part.clearing_s/part.withstand_s >= max(ratios)*(1 - 1e-6)
    assert min(counts.values()) > 5

# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Manu Varkey

"""Selectivity for earth faults (ADR 0076): pairs worked out by hand, and the
network values they are used with"""

import math

import pytest

from gelectrical.model import project  # noqa: F401  (import order: model before elementmodel)
from gelectrical.model.analysiscontext import AnalysisContext
from gelectrical.model.coordinationstudy import study
from gelectrical.model.earthselectivity import (NO_TRIP, REASON_NOT_COUNTED, REASON_UNKNOWN, EarthPair,
                                                earth_intervals, earth_result)
from gelectrical.model.selectivity import Device
from gelectrical.model.shortcircuitdata import ShortCircuitData

from .test_earthing import Net, new
from .test_selectivity import MCB_C16, MCCB_250, block, model

# Ground release: trips from 100 A, 0.4 s with 0.3 to 0.5 s of tolerance
GROUND_04 = ([(110, 1e5), (110, 0.5), (50000, 0.5)], [(90, 1e5), (90, 0.3), (50000, 0.3)])
# Ground release with a shorter delay below it: from 30 A, 0.05 to 0.15 s
GROUND_01 = ([(33, 1e5), (33, 0.15), (50000, 0.15)], [(27, 1e5), (27, 0.05), (50000, 0.05)])
# A large fuse: clears 1 kA in 10 s, 10 kA in 0.01 s (I^3 slope), melts at 0.8 of the current
FUSE = ([(1000, 10), (10000, 0.01), (50000, 0.004)], [(800, 10), (8000, 0.01), (50000, 0.002)])


def rcd(i0, selective):
    """The curves of an RCD as in ``elementmodel/switch.py``"""
    upper = [(i0, 0.5), (2*i0, 0.2), (5*i0, 0.15)] if selective else [(i0, 0.3), (2*i0, 0.15), (max(5*i0, 0.25), 0.04)]
    return model([(i0, 1e5)] + upper + [(50000, upper[-1][1])],
                 [(i0/2, 1e5), (i0/2, 0.06 if selective else 0.001), (50000, 0.06 if selective else 0.001)])


def check(down, up, i_lo, i_hi, **values):
    pair = EarthPair(('up',), down, up, **values)
    return earth_result(pair, earth_intervals(pair, i_lo, i_hi))


def spans(result):
    return [part.status for part in result.intervals]


# Pairs worked out by hand

def test_ground_release_above_a_fuse_is_selective_only_at_large_currents():
    # The fuse clears in 0.3 s at 1000 x (10/0.3)^(1/3) = 3218 A. Below that the
    # ground release above it trips first.
    up = Device(None, ground=model(*GROUND_04))
    result = check(Device(model(*FUSE), fuse=True), up, 50, 6000)
    limit = 1000*(10/0.3)**(1/3)
    assert limit == pytest.approx(3218, rel=1e-3)
    # Up to 90 A neither trips
    assert spans(result) == [NO_TRIP, 'not_selective', 'selective']
    assert result.intervals[1].i_lo == pytest.approx(90, rel=1e-3)
    assert result.intervals[1].i_hi == pytest.approx(limit, rel=2e-3)
    assert result.result == 'Not selective'
    assert result.open_ranges == [(result.intervals[1].i_lo, result.intervals[1].i_hi)]
    # Large earth faults only: total
    assert check(Device(model(*FUSE), fuse=True), up, 3500, 6000).result == 'Total'


def test_two_ground_releases_are_graded_by_time():
    down, up = Device(None, ground=model(*GROUND_01)), Device(None, ground=model(*GROUND_04))
    # 0.15 s below, 0.3 s above
    assert check(down, up, 40, 5000).result == 'Total'
    # The other way round the upper one trips first at every current
    result = check(up, down, 40, 5000)
    assert result.result == 'Not selective' and spans(result) == ['not_selective']


def test_ground_release_above_a_breaker_without_one():
    # The MCB clears 90 A to 160 A only after 10 s and more, where the ground
    # release trips in 0.3 s. From 160 A it clears in 0.01 s. Its line releases
    # overlap with those of the upper breaker from 2 kA on, below 0.1 s.
    up = Device(model(*MCCB_250), ground=model(*GROUND_04))
    result = check(Device(model(*MCB_C16), isc_a=10000), up, 50, 6000)
    assert spans(result) == ['selective', 'not_selective', 'selective', 'not_proven']
    assert [part.i_hi for part in result.intervals] == pytest.approx([90, 160, 2000, 6000], rel=2e-3)
    assert result.result == 'Not selective'
    assert [end for ends in result.open_ranges for end in ends] == pytest.approx([90, 160, 2000, 6000], rel=2e-3)
    # For large faults only the fast overlap is left: partial, as in the line check
    assert check(Device(model(*MCB_C16), isc_a=10000), up, 500, 6000).result == 'Partial'
    # Up to 2 kA nothing overlaps
    assert check(Device(model(*MCB_C16), isc_a=10000), up, 500, 1900).result == 'Total'


def test_line_releases_below_100_ms_use_the_let_through_data():
    # Peak method of ADR 0059: Is = 3588 A for this pair of line releases
    up = Device(model(*MCCB_250), ground=model(*GROUND_04))
    down = Device(model(*MCB_C16), ShortCircuitData(block(), 16, 0.415), isc_a=10000)
    result = check(down, up, 500, 6000)
    limit = 3000*(2*math.sqrt(2)/2.6)**(math.log(2)/math.log(3.6/2.6))
    assert spans(result) == ['selective', 'selective', 'not_selective']
    assert result.intervals[-1].i_lo == pytest.approx(limit, rel=2e-3) and result.intervals[-1].method == 'Peak'
    # Not selective, but only below 0.1 s: partial
    assert result.result == 'Partial'


@pytest.mark.parametrize('t_s, limit', [(1, 4000), (0.1, 2000)])
def test_icw_ends_the_selective_range_for_earth_faults(t_s, limit):
    # Line releases of the upper breaker: 0.2 to 0.4 s. An Icw of 4 kA for 0.1 s is 2 kA for 0.4 s
    line = model([(700, 7200), (1000, 0.4), (50000, 0.4)], [(600, 7200), (900, 0.2), (50000, 0.2)])
    sc = ShortCircuitData(block(limiting=False, charts=[], icw={'ka': 4, 't_s': t_s}), 800, 0.415)
    result = check(Device(model(*MCB_C16), isc_a=10000), Device(line, sc, ground=model(*GROUND_04)), 500, 6000)
    assert spans(result) == ['selective', 'not_selective'] and result.result == 'Partial'
    assert result.intervals[-1].method == 'Short-time delay'
    assert result.intervals[-1].i_lo == pytest.approx(limit, rel=1e-3)


def test_rcds_in_series():
    lower = Device(None, ground=rcd(0.03, False))
    # A Selective 300 mA RCD waits 0.06 s; the 30 mA one has cleared in 0.04 s from 0.25 A
    assert check(lower, Device(None, ground=rcd(0.3, True)), 10, 5000).result == 'Total'
    # Two instantaneous RCDs may both trip, whatever their rated currents
    result = check(lower, Device(None, ground=rcd(0.3, False)), 10, 5000)
    assert result.result == 'Not selective' and spans(result) == ['not_selective']


def test_only_missing_data_gives_not_proven():
    # The RCD clears in 0.04 s; the MCB above it may trip in 1 ms from 80 A
    result = check(Device(None, ground=rcd(0.03, False)), Device(model(*MCB_C16)), 500, 3000)
    assert result.result == 'Not proven' and spans(result) == ['not_proven']


def test_ground_release_beyond_a_dyn_transformer_sees_nothing():
    # 11/0.415 kV: the HV side has 0.0377 x 1/sqrt(3) = 0.0218 of the current.
    # The upper line release trips from 90/0.0218 = 4131 A in 0.3 s; the
    # ground release below has cleared in 0.15 s.
    down = Device(None, ground=model(*GROUND_01))
    up = Device(model(*GROUND_04), ground=model([(2, 1e5), (2, 0.02), (50000, 0.02)],
                                                [(1, 1e5), (1, 0.01), (50000, 0.01)]))
    ratio = 0.415/11/math.sqrt(3)
    assert check(down, up, 100, 20000, line_ratio=ratio, ground_ratio=0, share=1/math.sqrt(3)).result == 'Total'
    # With the residual current passed on, its ground release would trip first
    assert check(down, up, 100, 20000, line_ratio=ratio, ground_ratio=ratio).result == 'Not selective'
    # Without a ground release below, the line check covers the pair
    assert not EarthPair(('up',), Device(model(*FUSE)), up, ratio, 0).uses_ground
    assert EarthPair(('up',), Device(model(*FUSE)), up, ratio, ratio).uses_ground


# In a network

def _network():
    """Grid - T1 (Dyn) - Q1 (MCCB with ground release) - Q2 (RCCB) - Q3 (MCB) - W1 - X1"""
    net, k = Net(), {}
    k['G1'] = net.add(new('element_grid', ref='G1'), 1)
    k['Q0'] = net.add(new('element_circuitbreaker', ref='Q0', type='MV breakers', subtype='CB',
                          prot_curve_type='Microprocessor', prot_0_curve_type='Microprocessor'), 1, 2)
    k['T1'] = net.add(new('element_transformer', ref='T1'), 2, 3)
    k['Q1'] = net.add(new('element_circuitbreaker', ref='Q1', type='LV breakers', subtype='MCCB',
                          prot_curve_type='Thermal Magnetic', prot_0_curve_type='Magnetic'), 3, 4)
    k['Q2'] = net.add(new('element_circuitbreaker', ref='Q2', type='LV breakers', subtype='RCCB'), 4, 5)
    k['Q3'] = net.add(new('element_circuitbreaker', ref='Q3', type='LV breakers', subtype='MCB',
                          prot_curve_type='C Curve'), 5, 6)
    k['W1'] = net.add(new('element_line_cable', ref='W1'), 6, 7)
    k['X1'] = net.add(new('element_load', ref='X1'), 7)
    net.build()
    nodes = {gnode: {code: {'value': value} for code, value in (
        ('vn_kv', 11 if gnode < 3 else 0.415), ('ikss_ka_3ph_max', ik), ('ikss_ka_1ph_max', ik*0.8),
        ('ikss_ka_1ph_min', ik*0.5), ('ikss_ka_2ph_min', ik*0.7))}
        for gnode, ik in ((1, 20), (2, 20), (3, 10), (4, 10), (5, 10), (6, 10), (7, 1))}
    for ref, vn in (('Q0', 11), ('Q1', 0.415), ('Q2', 0.415), ('Q3', 0.415)):
        net.model.base_elements[k[ref]].res_fields = {'vn_kv': {'value': vn}}
    return net, k, nodes


def test_pairs_and_fault_range_of_a_network():
    net, k, nodes = _network()
    context = AnalysisContext(net.model, node_results=nodes)
    earth = context.earth_selectivity
    above = {ref: [result.upstream for result in earth.results(k[ref])] for ref in ('Q0', 'Q1', 'Q2', 'Q3')}
    # The RCCB counts as a device here, unlike in the line check
    assert above == {'Q0': [], 'Q1': [k['Q0']], 'Q2': [k['Q1']], 'Q3': [k['Q2']]}
    assert {case.upstream for case in context.selectivity.cases(k['Q3'])} == {k['Q1']}
    # The zone of Q1 ends at the RCCB, that of Q3 goes to the end of the cable
    assert context.fault_zones.earth_fault_range(k['Q1']) == (5, 8, '')
    assert context.fault_zones.earth_fault_range(k['Q3']) == (0.5, 8, '')
    # Behind the Dyn transformer the ground release of Q0 sees nothing
    pair = earth.results(k['Q1'])[0].pair
    assert pair.ground_ratio == 0 and pair.line_ratio == pytest.approx(0.415/11/math.sqrt(3))
    assert pair.share == pytest.approx(1/math.sqrt(3))


def test_results_are_written_beside_the_line_results():
    net, k, nodes = _network()
    AnalysisContext(net.model, node_results=nodes).write_protection_results()
    res = net.model.base_elements[k['Q3']].res_fields
    # An instantaneous RCCB may trip with the MCB below it at every earth fault
    assert res['sel_lg_result']['value'] == 'Not selective'
    assert res['sel_lg_open']['value'] == '0.5 to 8 kA'
    assert 'sel_result' in res
    # An RCCB has no line protection, so only the earth fault result
    res = net.model.base_elements[k['Q2']].res_fields
    assert 'sel_result' not in res and 'sel_lg_result' in res
    assert 'sel_lg_result' not in net.model.base_elements[k['Q0']].res_fields


def test_no_verdict_without_a_known_earth_fault_current(monkeypatch):
    net, k, nodes = _network()
    for reason, text in (('unknown', REASON_UNKNOWN), ('not counted', REASON_NOT_COUNTED)):
        context = AnalysisContext(net.model, node_results=nodes)
        monkeypatch.setattr(context.fault_zones, 'lg_unknown', lambda gnode, r=reason: r == 'unknown')
        monkeypatch.setattr(context.fault_zones, 'earth_fault_not_counted', lambda gnode, r=reason: r == 'not counted')
        result, = context.earth_selectivity.results(k['Q3'])
        assert (result.result, result.reason) == ('', text)
        assert context.earth_selectivity.result(k['Q3']) is None


def test_study_shows_the_check(monkeypatch):
    net, k, nodes = _network()
    context = AnalysisContext(net.model, node_results=nodes)
    from gelectrical.model import rulescheck
    monkeypatch.setattr(rulescheck, 'check_rules', lambda *args: [])
    checks = [check for check in study(context, [k['Q2'], k['Q3']], {}, {})['checks'] if check['group'] == 'earth']
    found, = checks
    assert (found['device'], found['element'], found['status']) == (k['Q2'], k['Q3'], 'failed')
    strip, = found['strips']
    assert strip['fault'] == 'lg' and (strip['ik_min_a'], strip['i_max_a']) == pytest.approx((500, 8000))
    assert {part['panel'] for part in strip['intervals']} == {'time'} and found['levels'] == []
    assert len(strip['readout']['clear_s']) == len(strip['readout']['current_a'])

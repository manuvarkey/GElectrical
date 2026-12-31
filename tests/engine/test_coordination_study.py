# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Manu Varkey

"""Checks and strips of a coordination study (ADR 0075)"""

import copy
import math

import pytest

from gelectrical.model import project  # noqa: F401  (import order: model before elementmodel)
from gelectrical.model import coordinationstudy, ruleinfo, selectivity
from gelectrical.model.analysiscontext import AnalysisContext
from gelectrical.model.coordination import voltage_bases
from gelectrical.model.coordinationstudy import protection_path, study, with_curves
from gelectrical.model.selectivity import Device, selectivity_limit, split_range, status_intervals
from gelectrical.model.shortcircuitdata import ShortCircuitData

from .test_earthing import new
from .test_selectivity import MCB_C16, MCCB_250, _Node, _radial_mcbs, block, model


def spans(intervals):
    return [(part.status, part.method) for part in intervals]


# Intervals

def test_split_range_follows_two_changes_in_one_step():
    # The status changes twice between two currents that are looked at
    parts = split_range(lambda i: ('a' if i < 102 else 'b' if i < 103 else 'c', ''), 100, 200)
    assert [part.status for part in parts] == ['a', 'b', 'c']
    assert [part.i_hi for part in parts] == pytest.approx([102, 103, 200], rel=1e-4)
    assert parts[0].i_lo == 100
    # Without gaps, and nothing for an empty range
    assert [part.i_lo for part in parts[1:]] == pytest.approx([part.i_hi for part in parts[:-1]], rel=1e-4)
    assert split_range(lambda i: ('a', ''), 200, 100) == []


def test_overlap_in_the_instantaneous_zone_without_data_is_not_proven():
    down, up = Device(model(*MCB_C16), isc_a=10000), Device(model(*MCCB_250))
    parts = status_intervals(down, up, 6000)
    assert spans(parts) == [('selective', 'Curves'), ('not_proven', 'No maker data')]
    # The upstream breaker can trip from 2 kA on
    assert parts[0].i_hi == pytest.approx(2000, rel=1e-3) and parts[-1].i_hi == 6000


def test_peak_method_moves_the_limit_and_names_itself():
    # The pair of ADR 0059: Is = 3.59 kA by the peak method
    down = Device(model(*MCB_C16), ShortCircuitData(block(), 16, 0.415), isc_a=10000)
    up = Device(model(*MCCB_250))
    result = selectivity_limit(down, up, 6000)
    parts = status_intervals(down, up, 6000)
    assert [part.status for part in parts] == ['selective', 'selective', 'not_selective']
    assert parts[-1].method == 'Peak' and parts[-1].i_lo == pytest.approx(result.is_a, rel=1e-3)


def test_overlap_at_long_times_ends_again():
    # The upper curve is crossed at long times, and is apart again where the
    # lower device trips instantaneously
    down = Device(model([(20, 3600), (100, 100), (100, 0.01), (10000, 0.01)],
                        [(15, 3600), (80, 5), (80, 0.001), (10000, 0.001)]), isc_a=10000)
    up = Device(model([(60, 3600), (400, 60), (3000, 0.5), (10000, 0.5)],
                      [(40, 3600), (90, 60), (1000, 0.3), (10000, 0.3)]))
    parts = status_intervals(down, up, 5000)
    assert [part.status for part in parts] == ['selective', 'not_selective', 'selective']
    assert parts[1].i_hi == pytest.approx(100, rel=1e-3)
    assert selectivity_limit(down, up, 5000).result == 'Not selective'


def test_short_time_withstand_ends_the_selective_range():
    down = Device(model(*MCB_C16), isc_a=50000)
    # A short-time delay of 0.2 to 0.4 s, for which the Icw for 1 s holds
    up = Device(model([(300, 3600), (2000, 0.4), (100000, 0.4)], [(250, 3600), (1500, 0.2), (100000, 0.2)]),
                ShortCircuitData(block(charts=[], limiting=False, icw={'ka': 20, 't_s': 1}), 250, 0.415))
    parts = status_intervals(down, up, 30000)
    assert spans(parts) == [('selective', 'Curves'), ('not_selective', 'Short-time delay')]
    assert parts[1].i_lo == pytest.approx(20000, rel=1e-3)


# Generic devices of many ratings against the function that decides Is

def _generic(code, i_n, **values):
    element = new(code, ref='X')
    for field, value in values.items():
        element.set_text_field_value(field, value)
    element.set_text_field_value('In', i_n)
    element.calculate_parameters()
    return element


def _device(element):
    from gelectrical.model.shortcircuitdata import device_sc_data
    return Device(element.line_protection_model, device_sc_data(element, 0.415, 50),
                  element.code == 'element_fuse', element.fields['Isc']['value']*1000)


@pytest.fixture(scope='module')
def devices():
    mcb = dict(type='LV breakers', subtype='MCB', prot_curve_type='C Curve')
    mccb = dict(type='LV breakers', subtype='MCCB', prot_curve_type='Thermal Magnetic')
    found = {('mcb', i_n): _device(_generic('element_circuitbreaker', i_n, **mcb)) for i_n in (10, 20, 40, 63)}
    found.update({('mccb', i_n): _device(_generic('element_circuitbreaker', i_n, **mccb)) for i_n in (100, 250)})
    found.update({('fuse', i_n): _device(_generic('element_fuse', i_n)) for i_n in (16, 40, 63, 125, 250)})
    return found


@pytest.mark.parametrize('ratio', [1.0, 0.415/11*10])
@pytest.mark.parametrize('ik_a', [1500, 9000])
def test_intervals_agree_with_the_selectivity_limit(devices, ik_a, ratio):
    checked = 0
    for (_kind1, small), down in devices.items():
        for (_kind2, large), up in devices.items():
            if small >= large:
                continue
            result = selectivity_limit(down, up, ik_a, ratio)
            parts = status_intervals(down, up, ik_a, ratio)
            bad = [part for part in parts if part.status != 'selective']
            overlap = [part for part in bad if part.status == 'not_selective' and part.method == 'Curves']
            assert parts[-1].i_hi == result.ik_max_a
            assert (result.result == 'Total') == (not bad)
            assert (result.result == 'Not selective') == bool(overlap)
            if bad and result.is_a > parts[0].i_lo:
                assert bad[0].i_lo == pytest.approx(result.is_a, rel=2e-3)
            checked += 1
    assert checked > 30


def test_the_limit_is_found_in_a_narrow_overlap(devices):
    """C curve MCB 40 A below a gG fuse 125 A: the clearing curve of the MCB crosses the pre-arcing curve of the fuse
    just before its drop at 10 In = 400 A. The overlap is narrower than one step of the search (C96)"""
    result = selectivity_limit(devices['mcb', 40], devices['fuse', 125], 9000)

    # By hand: the crossing of the two straight parts, on log scales. MCB (384.6 A, 5.818 s) to (400 A, 5.369 s), fuse
    # (394.7 A, 5.623 s) to (404 A, 5.012 s)
    def straight(i_1, t_1, i_2, t_2):
        slope = math.log(t_2/t_1)/math.log(i_2/i_1)
        return slope, math.log(t_1) - slope*math.log(i_1)
    (slope_1, start_1), (slope_2, start_2) = (straight(384.6, 5.818, 400, 5.3691), straight(394.7, 5.6234, 404.0, 5.0119))
    crossing = math.exp((start_2 - start_1)/(slope_1 - slope_2))
    assert crossing == pytest.approx(397.3, abs=0.2)
    assert result.is_a == pytest.approx(crossing, rel=5e-4)
    assert (result.result, result.method) == ('Not selective', 'Curves')


# The study of a network

def _context(net, nodes):
    net.model.node_elements = {(0, gnode): _Node(results) for gnode, results in nodes.items()}
    context = AnalysisContext(net.model, node_results=nodes)
    context.write_protection_results()
    return context


def _study(net, k, nodes, refs, lowest=1):
    # The smallest faults at the far ends, for rules L-04 and L-09: cleared at once
    for results in nodes.values():
        results.setdefault('ikss_ka_2ph_min', {'value': lowest})
        results.setdefault('ikss_ka_1ph_min', {'value': lowest})
    return study(_context(net, nodes), [k[ref] for ref in refs], {}, {})


def test_checks_come_from_the_network_and_the_selection():
    net, k, nodes = _radial_mcbs(block())
    names = {key: ref for ref, key in k.items()}

    def pairs(refs):
        return [(c['group'], names[c['device']], names[c['element']]) for c in _study(net, k, nodes, refs)['checks']]

    # The order of the selection does not matter
    expected = [('selectivity', 'Q1', 'Q2'), ('protection', 'Q1', 'W1'), ('protection', 'Q2', 'W2')]
    assert pairs(['Q1', 'W1', 'Q2', 'W2']) == expected
    assert sorted(pairs(['W2', 'Q2', 'W1', 'Q1'])) == sorted(expected)
    # A check needs both of its elements
    assert pairs(['Q1', 'W2']) == [] and pairs(['Q2']) == []


def test_selectivity_check_shows_the_result_of_the_engine():
    net, k, nodes = _radial_mcbs(block())
    found = _study(net, k, nodes, ['Q1', 'Q2'])
    check = found['checks'][0]
    result = net.model.base_elements[k['Q2']].res_fields
    assert check['result'] == result['sel_result']['value']
    strip = check['strips'][0]
    assert strip['is_a']/1000 == pytest.approx(result['sel_is_ka']['value'], rel=1e-3)
    assert (strip['fault'], strip['share'], strip['vn_kv'], strip['i_max_a']) == ('max', 1.0, 0.415, 6000)
    # The peak decides below a breaker with an instantaneous trip
    assert check['panels'] == ['time', 'peak']
    values = strip['readout']
    assert len({len(v) for v in values.values() if isinstance(v, list)}) == 1
    pickup = selectivity.instantaneous_pickup(Device(net.model.base_elements[k['Q1']].line_protection_model))
    assert values['peak_limit'] == pytest.approx(math.sqrt(2)*pickup)
    assert values['peak'][-1] == pytest.approx(3600)
    assert values['peak_margin_perc'][-1] == pytest.approx((1 - 3600/values['peak_limit'])*100)
    # Fault range of each device: nodes 4 and 5 have 6 kA
    ranges = {item['ekey']: item for item in found['ranges']}
    assert ranges[k['Q2']]['ik_max_a'] == 6000 and ranges[k['Q1']]['ik_max_a'] == 20000


def test_line_check_uses_the_let_through_and_the_rule():
    net, k, nodes = _radial_mcbs(block(charts=[
        {'in_a': [16], 'un_kv': None, 'i2t': [[0.1, 3e3], [10, 3e5]], 'ipk': []}]), 1.5)
    check = _study(net, k, nodes, ['Q2', 'W2'])['checks'][0]
    # 1.8 x 10^5 A2s at 6 kA, above k2S2 of 1.5 mm2: the rule fails
    assert [(rule['id'], rule['status']) for rule in check['rules']] == [
        ('L-04', ruleinfo.FAILED), ('L-09', ruleinfo.PASSED)]
    assert check['status'] == ruleinfo.FAILED and check['panels'] == ['time', 'energy']
    last = check['strips'][0]['intervals'][-1]
    assert (last['status'], last['method']) == ('not_protected', 'Energy')
    # It fails from where the let-through reaches k2S2: 30 A2s for each A, and
    # not more than the prospective Ik2 x 0.01 s
    limit = check['strips'][0]['readout']['i2t_limit']
    assert last['i_lo'] == pytest.approx(max(limit/30, math.sqrt(limit/0.01)), rel=0.01)


def test_beyond_the_damage_curve_nothing_is_proven():
    # Without let-through data the damage curve of the line ends at 0.01 s
    net, k, nodes = _radial_mcbs(w2_xsec=2.5)
    strip = _study(net, k, nodes, ['Q2', 'W2'])['checks'][0]['strips'][0]
    end = net.model.base_elements[k['W2']].damage_model.linestring_upper.bounds[2]
    assert end < 6000
    assert [(p['status'], p['method']) for p in strip['intervals']] == [
        ('protected', 'Curves'), ('not_proven', 'Beyond the damage curve')]
    assert strip['intervals'][1]['i_lo'] == pytest.approx(end, rel=1e-3)
    # Rule L-04 does not pass there either (ADR 0077)
    check = _study(net, k, nodes, ['Q2', 'W2'])['checks'][0]
    assert check['status'] == ruleinfo.NOT_CHECKED
    assert check['reason'].startswith('let-through energy (I²t) of Q2 for the largest fault. ')


def test_line_rule_passes_up_to_the_end_of_the_damage_curve():
    # 2.5 mm2: the damage curve ends at 3.57 kA. Below it the curves decide.
    def status(ik_ka, lowest=1, **kwargs):
        net, k, nodes = _radial_mcbs(**kwargs)
        for values in nodes.values():
            values.update({code: {'value': ik_ka} for code in ('ikss_ka_3ph_max', 'ikss_ka_1ph_max')})
        return _study(net, k, nodes, ['Q2', 'W2'], lowest)['checks'][0]['status']

    assert status(3.5, w2_xsec=2.5) == ruleinfo.PASSED
    assert status(3.6, w2_xsec=2.5) == ruleinfo.NOT_CHECKED
    # A line that fails by its curves still fails, and data decides again
    # (C16 is too slow for a fault of 60 A on 1.5 mm2)
    assert status(6, 0.06, w2_xsec=1.5) == ruleinfo.FAILED
    assert status(6, w2_xsec=1.5) == ruleinfo.NOT_CHECKED
    data = block(charts=[{'in_a': [16], 'un_kv': None, 'i2t': [[0.1, 1e3], [10, 1e5]], 'ipk': []}])
    assert status(6, down_block=data, w2_xsec=2.5) == ruleinfo.PASSED


def test_edited_curves_leave_the_analysis_alone():
    net, k, nodes = _radial_mcbs()
    context = _context(net, nodes)
    old = net.model.base_elements[k['Q2']]
    before = study(context, [k['Q1'], k['Q2']], {}, {})
    edited = copy.copy(old)
    edited.fields = copy.deepcopy(old.fields)
    edited.line_protection_model = model([(23, 3600), (160, 100), (9000, 90), (10000, 90)],
                                         [(18, 3600), (80, 50), (10000, 40)])
    changed = with_curves(context, {k['Q2']: edited})
    after = study(changed, [k['Q1'], k['Q2']], {}, {})
    assert after['checks'][0]['result'] == 'Not selective' != before['checks'][0]['result']
    assert after['ranges'] == before['ranges']
    assert net.model.base_elements[k['Q2']] is old
    assert study(context, [k['Q1'], k['Q2']], {}, {}) == before
    assert with_curves(context, {}) is context


def test_what_cannot_be_checked_says_why():
    net, k, nodes = _radial_mcbs()
    for values in nodes.values():
        values.update({code: {'value': 0} for code in ('ikss_ka_3ph_max', 'ikss_ka_1ph_max')})
    check = _study(net, k, nodes, ['Q1', 'Q2'])['checks'][0]
    assert (check['status'], check['reason']) == (ruleinfo.NOT_CHECKED, coordinationstudy.REASON_NO_FAULT)
    assert check['strips'] == []


# The path to study together, the ranges of the limits, the voltages (stage 4)

def test_path_goes_from_the_clearing_device_to_the_next_one():
    net, k, _nodes = _radial_mcbs(block())
    names = {key: ref for ref, key in k.items()}

    def path(ref):
        return [names[key] for key in protection_path(net.model, k[ref])]

    # Busbars have no curve, so they are left out
    assert path('W1') == ['Q1', 'W1', 'Q2']
    assert path('Q1') == ['Q1', 'W1', 'Q2']
    # The last device: up to the one above it, and nothing protects below it
    assert path('Q2') == ['Q1', 'W1', 'Q2']
    assert path('W2') == ['Q2', 'W2']
    # Nothing above the transformer clears a fault
    assert path('T1') == ['T1', 'Q1']


def test_elements_between_are_in_order_from_the_supply():
    net, k, _nodes = _radial_mcbs(block())
    names = {key: ref for ref, key in k.items()}

    def between(upper, lower):
        return [names[key] for key in net.model.topology.elements_between(k[upper], k[lower]) if key in names]

    assert [ref for ref in between('T1', 'X1') if ref[0] != 'B'] == ['Q1', 'W1', 'Q2', 'W2']
    assert [ref for ref in between('Q1', 'Q2') if ref[0] != 'B'] == ['W1']
    # Against the direction of supply there is no way down
    assert between('Q2', 'Q1') == []


def test_limits_have_the_currents_at_which_they_are_used():
    net, k, nodes = _radial_mcbs(block())
    check = _study(net, k, nodes, ['Q1', 'Q2'])['checks'][0]
    # The peak decides: the limit is the release peak of the upper device
    assert [(level['ekey'], level['panel'], level['vn_kv']) for level in check['levels']] == [(k['Q1'], 'peak', 0.415)]
    used = [part for part in check['strips'][0]['intervals'] if part['method'].startswith('Peak')]
    assert (check['levels'][0]['i_lo'], check['levels'][0]['i_hi']) == (used[0]['i_lo'], used[-1]['i_hi'])
    # A protection check has the limit of the line, k2S2
    net, k, nodes = _radial_mcbs(block(charts=[
        {'in_a': [16], 'un_kv': None, 'i2t': [[0.1, 3e3], [10, 3e5]], 'ipk': []}]), 1.5)
    check = _study(net, k, nodes, ['Q2', 'W2'], 0.1)['checks'][0]
    assert [(level['ekey'], level['panel']) for level in check['levels']] == [(k['W2'], 'energy')]
    # Each part of the range names the graph that shows it
    assert {(part['method'], part['panel']) for part in check['strips'][0]['intervals']} == \
        {('Curves', 'time'), ('Energy', 'energy')}


def test_a_line_has_its_energy_limit_without_let_through_data():
    # k2S2 goes on where the damage curve ends (0.01 s), so it is always shown
    net, k, nodes = _radial_mcbs(w2_xsec=1.5)
    check = _study(net, k, nodes, ['Q2', 'W2'])['checks'][0]
    assert check['panels'] == ['time']
    strip = check['strips'][0]
    assert [(level['panel'], level['i_lo'], level['i_hi']) for level in check['levels']] == \
        [('energy', strip['intervals'][0]['i_lo'], strip['i_max_a'])]
    assert {part['panel'] for part in strip['intervals']} == {'time'}


def test_the_strip_of_a_line_has_the_faults_that_can_occur():
    """From the smallest to the largest fault, as rule L-04. 60 A on 1.5 mm2 is too slow for C16, 1 kA is not. With an
    earth fault of 80 to 100 A and all others from 1 kA on, the strip has a gap between"""
    for lowest, largest_lg, status in ((0.06, 3.5, 'not_protected'), (1, 3.5, 'protected'), (None, 0.1, 'not_protected')):
        net, k, nodes = _radial_mcbs(w2_xsec=2.5 if lowest else 1.5)
        for values in nodes.values():
            values.update({'ikss_ka_3ph_max': {'value': 1.5}, 'ikss_ka_1ph_max': {'value': min(largest_lg, 1.5)}})
            if lowest is None:
                values.update({'ikss_ka_1ph_min': {'value': 0.08}, 'ikss_ka_2ph_min': {'value': 1}})
        if lowest == 0.06:
            line = net.model.base_elements[k['W2']]
            line.fields['phase_sc_current_rating']['value'] = 0.1725
            line.calculate_damage_curve()
        check = _study(net, k, nodes, ['Q2', 'W2'], lowest)['checks'][0]
        (strip,) = check['strips']
        parts, start = strip['intervals'], {0.06: 60, 1: 1000, None: 80}[lowest]
        assert (parts[0]['i_lo'], parts[0]['status']) == (pytest.approx(start), status)
        assert (check['status'] == ruleinfo.FAILED) == (status == 'not_protected')
        gaps = [(a['i_hi'], b['i_lo']) for a, b in zip(parts, parts[1:]) if b['i_lo'] > a['i_hi']*1.01]
        assert gaps == ([(pytest.approx(100), pytest.approx(1000))] if lowest is None else [])
        assert strip['i_max_a'] == 1500 and strip['ik_min_a'] == pytest.approx(start)


def test_voltages_to_choose_from():
    breaker, cable, load = new('element_circuitbreaker'), new('element_line_cable'), new('element_load')
    # Highest first, and the voltage that most elements with a curve have
    assert voltage_bases([breaker, cable, cable, load], [11, 0.415, 0.415, 33]) == ([11, 0.415], 0.415)
    assert voltage_bases([breaker, cable], [11, 0.415]) == ([11, 0.415], 0.415)
    assert voltage_bases([load], [0.415]) == ([], None)

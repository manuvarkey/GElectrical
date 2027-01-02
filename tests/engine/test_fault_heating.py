"""Which data describes a device in a short circuit, and the DC part of the fault current
(ADR 0059 B1 to B4, backlog C182)."""

import math
import re
from dataclasses import replace

import numpy as np
import pytest

from gelectrical.model.analysiscontext import AnalysisContext
from gelectrical.model.faultheating import FaultHeating, dc_time
from gelectrical.model.letthrough import LetThrough
from gelectrical.model.lineprotection import Curve, FaultRange, LineProtection, Trip
from gelectrical.model.protectionduty import LINE_LINE, has_virtual_times, limits_current, limits_current_from
from gelectrical.model.ruleinfo import MissingData
from gelectrical.model.selectivity import Device, Pair, instantaneous_pickup
from gelectrical.model.shortcircuitdata import ShortCircuitData, device_sc_data

from .test_conventional_times import fuse
from .test_line_protection import cable, circuit, faults, rule_result, verdict
from .helpers import selectivity_limit
from .test_selectivity import MCB_C16, _library_pick, _radial_mcbs, block, model
from .test_earthing import new


# The DC part

@pytest.mark.parametrize('kappa', [1.02, 1.3, 1.746, 1.95])
@pytest.mark.parametrize('t_s, hz', [(0.02, 50), (0.084, 50), (0.084, 60)])
def test_dc_time_against_the_integral_of_the_dc_part(kappa, t_s, hz):
    """The DC part starts at sqrt 2 I and has died down to (kappa - 1) of this after half a cycle"""
    times = np.linspace(0, t_s, 200001)
    dc = math.sqrt(2)*(kappa - 1)**(times*2*hz)
    assert dc_time(t_s, kappa, hz) == pytest.approx(np.trapezoid(dc**2, times), rel=1e-6)


def test_dc_time_at_the_ends():
    # No DC part with resistance alone. Without resistance it does not die away: twice the time on top
    assert dc_time(0.08, 1, 50) == 0 and dc_time(0.08, 1 + 1e-9, 50) < 1e-3
    assert dc_time(0.08, 2, 50) == pytest.approx(0.16) and dc_time(0.08, 2 - 1e-9, 50) == pytest.approx(0.16)


def test_the_dc_part_counts_between_half_a_cycle_and_a_tenth_of_a_second():
    heating = FaultHeating(1.5, 50)
    for t_s in (0.001, 0.01, 0.01*(1 + 1e-9), 0.1, 1):
        assert heating.time(t_s) == t_s
    # By hand: ln 0.5 = -0.693, (1 - exp(-4 x 50 x 0.08 x 0.693))/(2 x 50 x 0.693) = 0.01443 s
    assert heating.time(0.08) == pytest.approx(0.08 + 0.01443, rel=1e-4)
    # The time of a fuse has the heat of the DC part in it
    assert FaultHeating(1.5, 50, virtual_times=True).time(0.08) == 0.08
    assert has_virtual_times(fuse(100)) and not has_virtual_times(new('element_circuitbreaker'))


def test_without_a_peak_current_the_result_is_only_given_if_it_does_not_matter():
    heating = FaultHeating(None, 50)
    # With the largest DC part there can be 0.02 s heats like 0.06 s
    assert heating.time(0.02) == pytest.approx(0.06)
    assert not heating.dc_decides(0.02, 0.061) and not heating.dc_decides(0.02, 0.019)
    with pytest.raises(MissingData, match='peak short-circuit current'):
        heating.dc_decides(0.02, 0.059)


# Half a cycle

def test_from_which_current_a_device_limits():
    mcb = model(*MCB_C16)
    assert limits_current_from(mcb) == pytest.approx(160) and limits_current(mcb, 161) and not limits_current(mcb, 159)
    slow = model([(100, 10), (100, 0.02), (1e4, 0.02)], [(80, 10), (80, 0.001), (1e4, 0.001)])
    assert limits_current_from(slow) is None and not limits_current(slow, 9000)
    # Sloping, by hand: 1 s at 100 A to 1 ms at 1 kA is t = (100/I)^3, 0.01 s at 464.2 A
    sloping = model([(100, 1), (1000, 0.001)], [(80, 1), (800, 0.001)])
    assert limits_current_from(sloping) == pytest.approx(100*100**(1/3), rel=1e-6)


def slow_lower_device(let_through):
    """A 16 A breaker that takes 0.02 s from 160 A on, and 0.01 s from 2 kA on"""
    curve = model([(23, 3600), (160, 10), (160, 0.02), (2000, 0.02), (2000, 0.01), (25000, 0.01)], MCB_C16[1])
    return Device(curve, ShortCircuitData(let_through, 16, 0.415), False, 25000)


def test_let_through_data_of_the_lower_device_holds_only_within_half_a_cycle():
    """Above a breaker of Ii min 1.2 kA the curves overlap from there. The chart stays below its peak of 1.7 kA for some
    more, but the lower device limits the current from 2 kA only"""
    upper = Device(model([(300, 7200), (1500, 2), (1500, 0.02), (1e5, 0.02)],
                         [(262, 7200), (1200, 1), (1200, 0.001), (1e5, 0.001)]))
    down = slow_lower_device(block())
    pair = Pair(down, upper)
    assert pair.down_peak(1500) is None and pair.down_i2t(1500) is None
    assert pair.down_peak(3000) == pytest.approx(2600) and pair.down_i2t(3000) == pytest.approx(3e4)
    found = selectivity_limit(down, upper, 6000)
    assert (found.is_a, found.method) == (pytest.approx(1200, rel=1e-5), 'Curves')
    fast = Device(model(*MCB_C16), ShortCircuitData(block(), 16, 0.415), False, 25000)
    found = selectivity_limit(fast, upper, 6000)
    assert found.is_a > 1400 and found.method == 'Peak'


def test_a_breaker_that_waits_longer_than_half_a_cycle_has_no_instantaneous_trip():
    def pickup(t_s):
        return instantaneous_pickup(Device(model([(300, 9), (300, 0.09), (1e5, 0.09)], [(200, 9), (200, t_s), (1e5, t_s)])))
    assert pickup(0.01) == pytest.approx(200) and pickup(0.02) is None


def test_the_cut_off_peak_of_bus_trunking_needs_a_fast_device():
    net, k, nodes = _radial_mcbs(block())
    k['W3'] = net.add(new('element_line_bus', ref='W3'), 5, 7)
    net.add(new('element_busbar', ref='B3'), 7)
    net.build()
    nodes[7] = nodes[6]
    assert LetThrough(net.model, nodes, 50).values(k['W3'])['ip_cut'] == pytest.approx(3600)
    net.model.base_elements[k['Q2']].line_protection_model = model(
        [(23, 3600), (160, 10), (160, 0.02), (25000, 0.02)], MCB_C16[1])
    assert LetThrough(net.model, nodes, 50).values(k['W3']) is None


def test_the_chart_of_the_maker_counts_with_the_dc_part_in_it():
    """NSX250 Micrologic: 11.6 ms at 5 kA by the chart. The symmetrical current alone would give 10 ms"""
    data = device_sc_data(_library_pick('element_circuitbreaker', 'MCCB - Schneider NSX', '250A, Micrologic'), 0.415, 50)
    assert data.i2t_limited(5, 1.5) == data.i2t(5) == pytest.approx(5000**2*0.0116, rel=5e-3)
    assert data.i2t_limited(5, 1) == pytest.approx(5000**2*0.01)


# The rules

def line_below(device, i_z, i_sc, i_ka, kappa):
    """Q1 - W1 - X1 with the library device ``device`` as Q1, and all faults of ``i_ka``"""
    net, k, nodes = circuit('ABC')
    q1 = net.model.base_elements[k['Q1']]
    for code in ('In', 'Isc', 'pcurve_l'):
        q1.fields[code]['value'] = device.fields[code]['value']
    q1.line_protection_model, q1.ground_protection_model = device.line_protection_model, None
    line = cable(net, k, i_z=i_z, i_sc=i_sc)
    faults(nodes, i_ka, i_ka)
    for node in nodes.values():
        node['ipss_ka_3ph_max'] = {'value': kappa*math.sqrt(2)*i_ka}
    return net, k, nodes, line


def dpx3(delay_s, i_r=0.4):
    """The electronic DPX3 250 of 100 A. With delay 0 it takes up to 0.084 s below its instantaneous trip"""
    breaker = _library_pick('element_circuitbreaker', 'MCCB - Legrand DPX3', '100A, MP-Sg, DPX3 250')
    parameters = breaker.fields['pcurve_l']['value']['parameters']
    parameters['t_m'][2], parameters['i_r'][2] = delay_s, i_r
    breaker.calculate_parameters()
    return breaker


def test_a_breaker_with_a_short_delay_is_checked_by_its_curve():
    """C182: 6 mm² copper cable (0.69 kA for 1 s) at 3 kA. The maker's chart holds only for a trip without delay"""
    net, k, nodes, _line = line_below(dpx3(0), 41, 0.69, 3, 1.02)
    status, reason = verdict(net, k, nodes)
    assert status == 'failed' and 'takes up to 0.084 s to clear 3000 A' in reason
    assert 'The conductors withstand it for 0.0529 s' in reason
    assert LetThrough(net.model, nodes, 50).values(k['W1']) is None


@pytest.mark.parametrize('i_sc, kappa, status', [(0.9, 1.02, 'passed'), (0.9, 1.5, 'failed'), (0.95, 1.5, 'passed')])
def test_the_dc_part_in_the_cable_check(i_sc, kappa, status):
    """0.084 s at 3 kA. The cable withstands (0.9/3)² = 0.09 s or (0.95/3)² = 0.1003 s. By hand with kappa 1.5:
    0.084 + 0.0144 = 0.0984 s"""
    net, k, nodes, line = line_below(dpx3(0), 41, i_sc, 3, kappa)
    found, reason = verdict(net, k, nodes)
    assert found == status
    if status == 'failed':
        assert re.fullmatch(r'Short circuit: Q1 takes up to 0\.084 s to clear 3000 A \(.*\)\. With the DC part of the fault current this '
                            r'heats the conductors like 0\.0984 s\. The conductors withstand it for 0\.09 s', reason)
    # The protective conductor and the smallest faults in the same way
    line.fields['cpe_sc_current_rating']['value'] = i_sc
    assert [rule_result(net, nodes, rule, 'W1', k) for rule in ('L-05', 'L-06', 'L-09')] == [status]*3


@pytest.mark.parametrize('i_ka', [3, 6, 10])
def test_a_slow_breaker_fails_also_beyond_the_end_of_the_damage_curve(i_ka):
    """The damage curve of the cable (0.3 kA for 1 s) ends at 3 kA and 0.01 s. No let-through energy is
    asked for, as a breaker that takes 0.02 s does not limit the current"""
    breaker = _library_pick('element_circuitbreaker', 'MCCB - L&T DSINE', '25A, TM, DN0')
    net, k, nodes, _line = line_below(breaker, 28.75, 0.3, i_ka, 1.2)
    status, reason = verdict(net, k, nodes)
    assert status == 'failed' and 'takes up to 0.02 s to clear %d A' % (i_ka*1000) in reason


def test_the_slow_part_below_the_limited_currents_counts():
    """Faults from 4 to 10 kA, all beyond the damage curve. The NSX takes 0.055 s up to 7.5 kA and limits the
    current only from there, so the let-through energy at 10 kA alone does not show that the cable is protected"""
    breaker = _library_pick('element_circuitbreaker', 'MCCB - Schneider NSX', '250A, Micrologic')
    curve = Curve(breaker.line_protection_model, 1, FaultHeating(1.02, 50))
    line = new('element_line_cable')
    line.fields['phase_sc_current_rating']['value'], line.fields['parallel']['value'] = 0.35, 1
    line.calculate_damage_curve()
    protection = LineProtection(type('N', (), {'base_elements': {1: line}})(), None, None)
    faults_range = FaultRange(LINE_LINE, 4000, 10000, 1, Trip([[curve]]), 4000)
    assert protection.slowest(1, faults_range) is None
    found = protection.beyond_damage_curve(1, faults_range, 7500)
    assert (found.clearing_s, found.withstand_s) == (pytest.approx(0.055), pytest.approx((0.35/4)**2, rel=1e-4))
    # Where the breaker limits the current the trip curve says nothing
    assert protection.beyond_damage_curve(1, replace(faults_range, i_lo=8000)) is None


def test_no_dc_part_known():
    net, k, nodes, _line = line_below(dpx3(0), 41, 0.9, 3, 1.5)
    for node in nodes.values():
        del node['ipss_ka_3ph_max']
    status, reason = verdict(net, k, nodes)
    assert status == 'not_checked' and 'peak short-circuit current' in reason


def test_a_sloping_curve_is_bent_by_the_dc_part():
    """The DC part starts to count between two points of the curve. Compared with a fine search"""
    heating = FaultHeating(1.5, 50)
    trip = Trip([[Curve(model([(1000, 0.3), (5000, 0.012), (9000, 0.012)], [(900, 0.2), (4000, 0.001), (9000, 0.001)]), 1, heating)]])
    currents = np.geomspace(1001, 9000, 20001)
    worst = max(trip.heating_time(i)*i**2 for i in currents)
    line = new('element_line_cable')
    for i_sc in (0.99, 1.01):
        line.fields['phase_sc_current_rating']['value'] = math.sqrt(worst)/1000*i_sc
        line.fields['parallel']['value'] = 1
        line.calculate_damage_curve()
        network = type('N', (), {'base_elements': {1: line}})()
        found = LineProtection(network, None, None).slowest(1, FaultRange(LINE_LINE, 1001, 9000, 1, trip, 1001))
        assert (found.heating_s <= found.withstand_s) == (i_sc > 1)


# Library data

@pytest.mark.parametrize('item, i_n', [('40A, Micrologic', 40), ('250A, Micrologic', 250), ('630A, Micrologic', 630)])
def test_reflex_tripping_of_the_schneider_nsx(item, i_n):
    """User guide DOCA0188EN-03 pages 173 and 175: below 10 ms from 30 x In on"""
    breaker = _library_pick('element_circuitbreaker', 'MCCB - Schneider NSX', item)
    curves = breaker.line_protection_model
    assert limits_current_from(curves) == pytest.approx(30*i_n)
    assert curves.clearing_time(29*i_n) == pytest.approx(0.055) and curves.clearing_time(31*i_n) == pytest.approx(0.01)


def test_each_library_breaker_with_a_let_through_chart_limits_the_current():
    """Otherwise its chart would never be used"""
    from gelectrical.core.database import load_database
    seen = 0
    for category, items in load_database(new('element_circuitbreaker').database_path).items():
        for item in items:
            breaker = _library_pick('element_circuitbreaker', category, item)
            data = device_sc_data(breaker, 0.415, 50)
            if data is not None and data.has_i2t:
                seen += 1
                assert limits_current_from(breaker.line_protection_model) < breaker.fields['Isc']['value']*1000, item
    assert seen > 50

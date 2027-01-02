# SPDX-License-Identifier: GPL-3.0-or-later
"""An earth fault is cleared by the first release of a device to trip (C163, ADR 0097): the line curve or the earth
fault release. All rules and results use this one answer."""

from types import SimpleNamespace

import pytest

from gelectrical.model.project import ProjectModel  # noqa: F401 (import order of the engine)
from gelectrical.core import constants
from gelectrical.model import earthnetworks
from gelectrical.model.protection import ProtectionModel
from gelectrical.model.protectionduty import (LINE_EARTH, LINE_LINE, LINE_NEUTRAL, NO_TRIP_TIME, Releases, clearing_time,
                                              fault_of, operating_current)

from .test_circuit_phases import network
from .test_neutral_fault_rules import rule_result
from .test_no_fault_current_without_supply import analyse, breaker, building, cable, grid
from .test_protection_parts import MCB, feeder, parts


def curve(upper, lower):
    points = {name: [('point', i, t) for i, t in values] for name, values in (('curve_u', upper), ('curve_l', lower))}
    model = ProtectionModel('Q1', {}, points)
    model.get_evaluated_model({})
    return model


# Line curve: 100 to 200 s up to 1000 A, then 0.01 to 0.02 s. Earth fault release: 0.3 to 0.4 s from 200 A
LINE = curve([(160, 1e5), (160, 200), (1000, 200), (1000, 0.02), (1e4, 0.02)], [(130, 1e5), (130, 100), (800, 100), (800, 0.01), (1e4, 0.01)])
EARTH = curve([(200, 1e5), (200, 0.4), (1e4, 0.4)], [(150, 1e5), (150, 0.3), (1e4, 0.3)])


def device(line=LINE, earth=EARTH, ref='Q1', subtype='CB'):
    fields = {code: {'value': value} for code, value in (('ref', ref), ('subtype', subtype), ('I0', 0.03))}
    return SimpleNamespace(code='element_circuitbreaker', line_protection_model=line, ground_protection_model=earth,
                           fields=fields, res_fields={})


@pytest.mark.parametrize('i_a, shortest, longest', [
    (140, 100, None),        # below the earth fault release, and the line curve may trip
    (180, 0.3, 200),         # the earth fault release may trip, only the line curve is sure to
    (500, 0.3, 0.4),         # the earth fault release
    (900, 0.01, 0.4),        # the line curve may trip at once, but only the earth fault release is sure to
    (2000, 0.01, 0.02)])     # the line curve
def test_the_time_of_the_first_release(i_a, shortest, longest):
    """For the longest time, the longest of each release and then the smaller one. For the shortest time the
    smallest of all, as selectivity takes it for the device above"""
    times = fault_of(LINE_EARTH, i_a/1000, None).curve_of(device()).get_time(i_a)
    assert min(times) == pytest.approx(shortest, rel=1e-6)
    assert max(times) >= NO_TRIP_TIME if longest is None else max(times) == pytest.approx(longest, rel=1e-6)


def test_all_devices_must_trip_each_with_its_first_release():
    fault = fault_of(LINE_EARTH, 2, None)
    slow = device(line=None, ref='Q2')
    assert clearing_time({1: device()}, {1: [fault]}).t_s == pytest.approx(0.02)
    duty = clearing_time({1: device(), 2: slow}, {1: [fault], 2: [fault]})
    assert (duty.ref, duty.t_s) == ('Q2', pytest.approx(0.4))


def test_the_deciding_device_is_known_if_two_have_the_same_reference():
    fault = fault_of(LINE_EARTH, 2, None)
    duty = clearing_time({1: device(), 2: device(line=None)}, {1: [fault], 2: [fault]})
    assert (duty.key, duty.ref, duty.t_s) == (2, 'Q1', pytest.approx(0.4))


@pytest.mark.parametrize('limit, i_a', [(5, 200), (0.45, 200), (0.1, 1000)])
def test_the_current_that_trips_a_device_in_time(limit, i_a):
    """5 s and 0.45 s: the earth fault release from 200 A. 0.1 s: only the line curve, from 1000 A"""
    assert operating_current(device(), fault_of(LINE_EARTH, 1, None), limit) == pytest.approx(i_a, rel=1e-6)


def test_the_current_from_which_a_device_is_sure_to_trip():
    assert Releases([LINE]).sure_trip_current() == pytest.approx(160)
    assert Releases([LINE, EARTH]).sure_trip_current() == pytest.approx(160)
    assert Releases([EARTH]).sure_trip_current() == pytest.approx(200)


def test_an_earth_fault_release_does_not_see_a_fault_between_live_conductors():
    for phases in (LINE_LINE, LINE_NEUTRAL):
        assert fault_of(phases, 1, None).curve_of(device()).models == (LINE,)
        assert fault_of(phases, 1, None).curve_of(device(line=None)) is None


@pytest.mark.parametrize('group', constants.VECTOR_GROUP_CURRENTS)
def test_both_releases_see_the_same_current(group):
    """Where the phase currents above a transformer do not add up to 0, their sum is the current of one phase"""
    trafo = SimpleNamespace(hv_phase_currents=lambda phases: [sum(k*i for k, i in zip(row, phases))
                                                              for row in constants.VECTOR_GROUP_CURRENTS[group]])
    seen = fault_of(LINE_EARTH, 1, None).through(trafo)
    if seen.trips_earth_release:
        assert abs(sum(seen.phases)) == pytest.approx(seen.share)
    assert seen.trips_earth_release == (group == 'YNyn')


# The rules, on a circuit: grid, Q1, W1, X1

RELEASES = {'MCB': 0.01, 'RCBO': 0.01, 'RCCB': 0.04}


@pytest.mark.parametrize('subtype', RELEASES)
def test_all_rules_use_the_same_answer(subtype):
    """A fault above 10 In = 160 A trips a C16 at once, in 0.01 s by its curve. Its residual current part takes 0.04 s.
    So an RCBO is as fast as the MCB. An RCCB has no line curve, so its own time counts"""
    networks = {}
    parts = [(grid(neutral_network=earthnetworks.add_network(networks, 'RB', 1.0)), 1), (breaker('Q1', In=16, I0=0.03, subtype=subtype, prot_curve_type='C Curve'), 1, 2),
             (cable('W1'), 2, 3), (building('X1'), 3)]
    parts[1][0].calculate_parameters()
    net = network(*parts)
    net.project.earth_networks = networks
    context, rules = analyse(net)
    q1, w1, x1 = (net.base_elements[(0, index)] for index in (1, 2, 3))
    faults = context.disconnection.faults((0, 2))
    assert faults[0, 1].i_ka*1000 > 160 and (q1.line_protection_model is None) == (subtype == 'RCCB')
    for element in (w1, x1):
        assert element.res_fields['disc_time']['value'] == pytest.approx(RELEASES[subtype])
    view = context.disconnection
    trip_a, fault_a = view.trip_values((0, 2), (0, 1))
    assert trip_a < fault_a and rules['P-01', 'W1'][0] == rules['P-02', 'X1'][0] == 'passed'
    assert rules['L-06', 'W1'][0] == 'passed'
    # The RCCB takes more than half a cycle, so the DC part heats the conductor too (kappa 1.746, by hand 0.0709 s)
    if subtype == 'RCCB':
        assert rules['L-05', 'W1'] == ('failed', 'An earth fault of 13912 A takes up to 0.04 s to clear. With the DC part of the '
                                       'fault current this heats the protective conductor like 0.0709 s. The protective '
                                       'conductor withstands it for 0.0664 s')
    else:
        assert rules['L-05', 'W1'][0] == 'passed'
    assert context.earthing.fault_duration((0, 2), 3, faults[0, 1].i_ka)[0] == pytest.approx(RELEASES[subtype])


@pytest.mark.parametrize('ik1_ka, used', [(0.1, False), (1, True)])
def test_let_through_data_is_for_a_trip_of_the_line_curve(ik1_ka, used):
    """C16 with an earth fault release of 0.04 s. 100 A does not trip the line curve at once, so the energy is
    100^2 x 0.04 s = 400 A2s, not the 100 A2s of a trip in 0.01 s. L-05 then takes the time of the earth fault release.
    With kappa = 1 the current has no DC part"""
    net, k, nodes = feeder(('G1', 'grid', [1]), ('Q1', 'circuitbreaker', [1, 2], MCB), ('W1', 'line_cable', [2, 3]),
                           ('X1', 'load', [3]), let_through=('Q1',), Q1=16)
    net.model.base_elements[k['Q1']].ground_protection_model = curve([(0.03, 1e5), (0.03, 0.04), (1e4, 0.04)],
                                                                     [(0.02, 1e5), (0.02, 0.01), (1e4, 0.01)])
    for node in nodes.values():
        node['ikss_ka_1ph_max'] = {'value': ik1_ka}
        node['ipss_ka_3ph_max'] = {'value': 2**0.5*node['ikss_ka_3ph_max']['value']}
    assert ('i2t_pe' in (parts(net, nodes).let_through(k['W1']) or {})) == used
    fields = net.model.base_elements[k['W1']].fields
    for rating_ka, status in ((0.019, 'failed'), (0.021, 'passed')) if not used else ():
        # By hand: 100 A x sqrt(0.04 s) = 20 A for 1 s
        fields['cpe_sc_current_rating']['value'] = rating_ka
        assert rule_result(net, nodes, 'L-05', 'W1', k) == status


def test_longest_time_above_the_end_of_a_curve():
    """C170: the curves end at 10 kA. Above it the longest time is that of the upper curve, not that of the lower one"""
    assert LINE.get_time(9e3) == pytest.approx((0.01, 0.02))
    assert LINE.get_time(2e4) == pytest.approx((0.01, 0.02))
    assert LINE.clearing_time(2e4) == pytest.approx(0.02)
    assert LINE.tripping_time(2e4) == pytest.approx(0.01)

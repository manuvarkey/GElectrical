# SPDX-License-Identifier: GPL-3.0-or-later
"""The second earth fault of an IT system where one device can feed both faults (C169). Their currents add up to 0 in
that device, so its earth fault release or residual current part does not trip. Only its line curve counts."""

import pytest

from gelectrical.model.project import ProjectModel  # noqa: F401 (import order of the engine)
from gelectrical.model.topology import SECOND_EARTH_FAULT

from .test_circuit_phases import network
from .test_no_fault_current_without_supply import analyse, breaker, building, cable, grid

IT = {'earthing_system': 'IT', 'neutral_earthing': 'Isolated', 'neutral_distributed': False}


def device(ref, subtype, **values):
    element = breaker(ref, **{'subtype': subtype, 'In': 32, 'I0': 0.03, 'prot_curve_type': 'C Curve', **values})
    element.calculate_parameters()
    return element


def checked(*parts):
    """``(network, context, verdicts)``. The lines are long, so that the second fault does not trip a C32 at once"""
    net = network((grid(**IT), 1), *parts)
    return (net, *analyse(net))


def circuits(count, start, first=10):
    """``count`` circuits at the node ``start``, each with a line and a load"""
    parts = []
    for i in range(count):
        parts += [(cable('W%d' % (first + i), length_km=0.4), start, first + i), (building('X%d' % (first + i)), first + i)]
    return parts


@pytest.mark.parametrize('subtype, count, verdict', [('RCBO', 1, 'passed'), ('RCBO', 2, 'failed'), ('MCB', 1, 'failed'),
                                                     ('RCCB', 1, 'passed'), ('RCCB', 2, 'failed')])
def test_one_device_for_one_or_more_circuits(subtype, count, verdict):
    net, context, rules = checked((device('Q0', 'MCB'), 1, 2), (device('Q1', subtype), 2, 3), *circuits(count, 3))
    assert {rules['E-17', ref][0] for ref in ('W10', 'X10')} == {verdict}
    # By hand: two phases at the ends of W10, each through a phase and the protective conductor. The sum of the
    # currents in Q1 is 0 with two circuits. The current is far below 10 In = 320 A, where a C curve trips at once
    fault = context.it_faults.second[10]
    assert 0.03 < fault['i_ka']*1000 < 5*32
    seen = context.it_faults.second_at((0, 3), (0, 2))
    assert seen.trips_earth_release == (count == 1)
    # An RCCB with both faults below it is passed over: the breaker above it has to clear them
    devices = net.topology.devices_above((0, 3), SECOND_EARTH_FAULT)
    assert list(devices) == [(0, 1 if (subtype, count) == ('RCCB', 2) else 2)]


def test_a_device_for_each_circuit_and_one_for_all():
    """Each circuit has its own RCBO, so X10 and X11 pass. The line W1 to the board has only the RCBO at its start, which
    feeds both circuits"""
    net, _context, rules = checked((device('Q1', 'RCBO', In=63), 1, 2), (cable('W1', length_km=0.4), 2, 3),
                                   (device('Q2', 'RCBO'), 3, 4), (device('Q3', 'RCBO'), 3, 5), *circuits(1, 4), *circuits(1, 5, 11))
    assert {ref: rules['E-17', ref][0] for ref in ('W1', 'W10', 'X10', 'W11', 'X11')} == {
        'W1': 'failed', 'W10': 'passed', 'X10': 'passed', 'W11': 'passed', 'X11': 'passed'}


def test_a_large_second_fault_is_cleared_by_the_line_curve():
    """Two circuits, but the current is above 10 In = 160 A of a C16"""
    _net, context, rules = checked((device('Q1', 'RCBO', In=16), 1, 2), (cable('W1', length_km=0.02), 2, 3), (building('X1'), 3),
                                   (building('X2'), 3))
    assert context.it_faults.second[3]['i_ka']*1000 > 160*1.05 and rules['E-17', 'X1'][0] == 'passed'


@pytest.mark.parametrize('parts, one', [
    ([(cable('W1'), 2, 3)], True),                                                 # a line that feeds nothing
    ([(cable('W1'), 2, 3), (cable('W2'), 3, 4)], True),                            # two in series
    ([(cable('W1'), 2, 3), (cable('W2'), 2, 3), (building('X1'), 3)], True),       # two in parallel to one load
    ([(cable('W1'), 2, 3), (building('X1'), 3), (cable('W2'), 3, 4)], False),      # a line that feeds nothing beside a load
    ([(cable('W1'), 2, 3), (cable('W2'), 2, 4)], False),
    ([(cable('W1'), 2, 3), (building('X1'), 3), (building('X2'), 3)], False),
    ([(cable('W1'), 2, 3), (building('X1'), 3), (grid(ref='G2'), 3)], False)])     # fed from both sides
def test_what_is_one_circuit(parts, one):
    net = network((grid(), 1), (device('Q1', 'RCBO'), 1, 2), *parts)
    assert net.topology.feeds_one_circuit((0, 1)) == one

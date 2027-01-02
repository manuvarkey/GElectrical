# SPDX-License-Identifier: GPL-3.0-or-later
"""The rated current and type of a circuit: with an RCCB in it, and behind a transformer (ADR 0106)"""

import pytest

from gelectrical.core import constants
from gelectrical.model import earthingrules as er

from .test_earthing import Net, mcb, new, rules

SOCKETS, FIXED = constants.SUPPLY_TYPE_SOCKETS, constants.SUPPLY_TYPE_FIXED
DISTRIBUTION = constants.CIRCUIT_TYPE_DISTRIBUTION
FINAL_SOCKETS, FINAL_FIXED = constants.CIRCUIT_TYPE_FINAL_SOCKETS, constants.CIRCUIT_TYPE_FINAL_FIXED


def rccb(ref, i_n, **values):
    device = new('element_circuitbreaker', ref=ref, type='LV breakers', subtype='RCCB')
    for code, value in {'In': i_n, 'I0': 0.3, **values}.items():
        device.set_text_field_value(code, value)
    return device


def fuse(ref, i_n):
    return new('element_fuse', ref=ref, In=i_n)


def contactor(ref, trip_unit):
    return new('element_contactor', ref=ref, trip_unit=trip_unit, In=9)


def board(*devices, supply=SOCKETS):
    """Grid - T1 - device - cable W1 - device - cable W2 ... - X1 (TN-S). The cable Wn is
    below the device n."""
    net, keys = Net(), {}
    net.add(new('element_grid', ref='G1'), 1)
    net.add(new('element_transformer', ref='T1', earthing_system='TN-S'), 1, 2)
    node = 2
    for number, device in enumerate(devices, 1):
        keys[device.fields['ref']['value']] = net.add(device, node, node + 1)
        keys['W%d' % number] = net.add(new('element_line_cable', ref='W%d' % number), node + 1, node + 2)
        node += 2
    keys['X1'] = net.add(new('element_load', ref='X1', supply_type=supply), node)
    return net, keys


@pytest.mark.parametrize('devices, supply, ref, i_n, circuit_type, limit', [
    # The table of the evaluation of the code structure, finding F1
    ([mcb('Q1', 16)], FIXED, 'X1', 16, FINAL_FIXED, 0.4),
    ([mcb('Q1', 16), rccb('Q2', 40)], FIXED, 'X1', 16, FINAL_FIXED, 0.4),
    ([mcb('Q1', 32), rccb('Q2', 80)], SOCKETS, 'X1', 32, FINAL_SOCKETS, 0.4),
    ([mcb('Q1', 16), rccb('Q2', 40)], FIXED, 'W1', 16, FINAL_FIXED, 0.4),
    ([mcb('Q1', 16), rccb('Q2', 40)], FIXED, 'W2', 16, FINAL_FIXED, 0.4),
    # The RCCB in front: the MCB ends the circuit between them
    ([rccb('Q1', 40), mcb('Q2', 16)], FIXED, 'X1', 16, FINAL_FIXED, 0.4),
    ([rccb('Q1', 40), mcb('Q2', 16)], FIXED, 'W1', 40, DISTRIBUTION, 5),
    # Two RCCBs, one after the other
    ([mcb('Q1', 16), rccb('Q2', 63), rccb('Q3', 40)], FIXED, 'X1', 16, FINAL_FIXED, 0.4),
    ([mcb('Q1', 16), rccb('Q2', 63), rccb('Q3', 40)], FIXED, 'W1', 16, FINAL_FIXED, 0.4),
    # An RCCB alone: its rated current is the highest that the circuit can have
    ([rccb('Q1', 40)], SOCKETS, 'X1', 40, FINAL_SOCKETS, 0.4),
    # The RCCB has the lowest rated current of the circuit
    ([mcb('Q1', 80), rccb('Q2', 63)], SOCKETS, 'X1', 63, FINAL_SOCKETS, 0.4),
    # A fuse is a device with overcurrent protection
    ([fuse('F1', 16), rccb('Q2', 40)], FIXED, 'X1', 16, FINAL_FIXED, 0.4),
    ([fuse('F1', 63), mcb('Q2', 16)], FIXED, 'W1', 63, DISTRIBUTION, 5),
    # A contactor is part of the circuit, with or without an overload relay
    ([mcb('Q1', 32), contactor('K1', False)], FIXED, 'W1', 32, FINAL_FIXED, 0.4),
    ([mcb('Q1', 32), contactor('K1', True)], FIXED, 'W1', 32, FINAL_FIXED, 0.4),
    ([mcb('Q1', 32), contactor('K1', True)], FIXED, 'X1', 32, FINAL_FIXED, 0.4),
    ([mcb('Q1', 16), contactor('K1', False), rccb('Q2', 40)], FIXED, 'X1', 16, FINAL_FIXED, 0.4),
])
def test_rated_current_type_and_limit(devices, supply, ref, i_n, circuit_type, limit):
    net, keys = board(*devices, supply=supply)
    earthing = net.build()
    assert earthing.circuit_class(keys[ref])[:2] == (circuit_type, i_n)
    assert earthing.disconnection_limit(keys[ref], 0.4)[0] == pytest.approx(limit)


@pytest.mark.parametrize('devices', [
    [mcb('Q1', 16), rccb('Q2', 40)],
    [mcb('Q1', 16), rccb('Q2', 25)],
    [rccb('Q1', 40), mcb('Q2', 16)],
])
def test_socket_outlets_behind_a_300_ma_rccb_are_reported(devices):
    """Rule E-13 applies up to 32 A. The rated current of the RCCB does not change that"""
    net, keys = board(*devices)
    assert keys['X1'] in rules(net, net.build())[er.E13]['fail']


def test_rccb_that_feeds_several_breakers_is_in_a_distribution_circuit():
    net = Net()
    net.add(new('element_grid', ref='G1'), 1)
    net.add(new('element_transformer', ref='T1', earthing_system='TN-S'), 1, 2)
    net.add(mcb('Q1', 32), 2, 3)
    w1 = net.add(new('element_line_cable', ref='W1'), 3, 4)
    net.add(rccb('Q2', 40), 4, 5)
    w2 = net.add(new('element_line_cable', ref='W2'), 5, 6)
    loads = []
    for number, i_n in ((3, 16), (4, 10)):
        net.add(mcb('Q%d' % number, i_n), 6, 10*number)
        loads.append((net.add(new('element_load', ref='X%d' % number), 10*number), i_n))
    earthing = net.build()
    for line in (w1, w2):
        assert earthing.circuit_class(line)[:2] == (DISTRIBUTION, 32)
    for load, i_n in loads:
        assert earthing.circuit_class(load)[:2] == (FINAL_SOCKETS, i_n)


def test_two_supplies_with_an_rccb_in_one_of_them():
    """The lowest rated current of the two ways counts, and the RCCB is not a device of its own"""
    net = Net()
    net.add(new('element_grid', ref='G1'), 1)
    net.add(new('element_grid', ref='G2'), 11)
    net.add(new('element_transformer', ref='T1', earthing_system='TN-S'), 1, 2)
    net.add(new('element_transformer', ref='T2', earthing_system='TN-S'), 11, 12)
    net.add(mcb('Q1', 20), 2, 3)
    net.add(rccb('Q2', 80), 3, 5)
    net.add(mcb('Q3', 32), 12, 5)
    x1 = net.add(new('element_load', ref='X1', supply_type=FIXED), 5)
    earthing = net.build()
    assert earthing.circuit_class(x1)[:2] == (FINAL_FIXED, 20)


@pytest.mark.parametrize('type_mcb, type_rccb, type_w1, type_x1', [
    # A type set on the RCCB counts below it, as before
    (None, DISTRIBUTION, FINAL_SOCKETS, DISTRIBUTION),
    # A type set on the MCB counts in its whole circuit, also below the RCCB
    (DISTRIBUTION, None, DISTRIBUTION, DISTRIBUTION),
    # Both: the nearest device above
    (DISTRIBUTION, FINAL_FIXED, DISTRIBUTION, FINAL_FIXED),
])
def test_circuit_type_set_by_hand(type_mcb, type_rccb, type_w1, type_x1):
    auto = constants.CIRCUIT_TYPE_AUTO
    net, keys = board(mcb('Q1', 16, circuit_type=type_mcb or auto), rccb('Q2', 40, circuit_type=type_rccb or auto))
    earthing = net.build()
    assert earthing.circuit_class(keys['W1'])[:2] == (type_w1, 16)
    assert earthing.circuit_class(keys['X1'])[:2] == (type_x1, 16)


def test_rccb_alone_behind_a_high_voltage_breaker():
    """No device with overcurrent protection on the low voltage side: the rated current of the
    breaker in front of the transformer does not raise that of the RCCB"""
    net = Net()
    net.add(new('element_grid', ref='G1'), 1)
    net.add(new('element_circuitbreaker', ref='Q1', custom=True, In=630), 1, 2)
    net.add(new('element_transformer', ref='T1', earthing_system='TN-S'), 2, 3)
    net.add(rccb('Q2', 40), 3, 4)
    x1 = net.add(new('element_load', ref='X1'), 4)
    earthing = net.build()
    assert earthing.circuit_class(x1)[:2] == (FINAL_SOCKETS, 40)
    assert earthing.disconnection_limit(x1, 0.4)[0] == 0.4


# Behind a transformer: the device on its other side is not one of the circuit (ADR 0106 D5)

def breaker(ref, i_n, **values):
    return new('element_circuitbreaker', ref=ref, custom=True, In=i_n, **values)


def behind(*devices, supply=FIXED, transformer='element_transformer', own=()):
    """Grid - devices in front - T1 - own devices - cable W1 - X1. With a three-winding
    transformer the circuit is at its LV winding"""
    net, keys, node = Net(), {}, 1
    net.add(new('element_grid', ref='G1'), 1)
    for device in devices:
        keys[device.fields['ref']['value']] = net.add(device, node, node + 1)
        node += 1
    # Node 90 is the MV winding, with nothing connected
    windings = (node, 90, node + 1) if transformer == 'element_transformer3w' else (node, node + 1)
    net.add(new(transformer, ref='T1'), *windings)
    node += 1
    for device in own:
        net.add(device, node, node + 1)
        node += 1
    keys['W1'] = net.add(new('element_line_cable', ref='W1'), node, node + 1)
    keys['X1'] = net.add(new('element_load', ref='X1', supply_type=supply), node + 1)
    return net, keys


TRANSFORMERS = ('element_transformer', 'element_transformer3w', constants.TRAFO_1PH_CODE)
NO_DEVICE_HERE = 'no protective device on this side of the transformer: distribution time. A circuit up to %d A needs'


@pytest.mark.parametrize('transformer', TRANSFORMERS)
@pytest.mark.parametrize('supply, circuit_type, rating', [(FIXED, FINAL_FIXED, 32), (SOCKETS, FINAL_SOCKETS, 63)])
def test_device_in_front_of_the_transformer_gives_no_rated_current(transformer, supply, circuit_type, rating):
    net, keys = behind(breaker('Q1', 20), supply=supply, transformer=transformer)
    earthing = net.build()
    for ref in ('W1', 'X1'):
        assert earthing.circuit_class(keys[ref])[:2] == (circuit_type, None)
        limit, basis = earthing.disconnection_limit(keys[ref], 0.4)
        assert limit == 5
        assert NO_DEVICE_HERE % rating in basis


@pytest.mark.parametrize('own, i_n, limit', [
    (mcb('Q2', 16), 16, 0.4),
    # An RCCB alone gives its own rated current, not that of the device in front
    (rccb('Q2', 25), 25, 0.4),
    (rccb('Q2', 40), 40, 5),
])
def test_device_behind_the_transformer(own, i_n, limit):
    net, keys = behind(breaker('Q1', 20), own=[own])
    earthing = net.build()
    assert earthing.circuit_class(keys['X1'])[:2] == (FINAL_FIXED, i_n)
    found, basis = earthing.disconnection_limit(keys['X1'], 0.4)
    assert found == limit
    assert 'transformer' not in basis


@pytest.mark.parametrize('circuit_type', [DISTRIBUTION, FINAL_SOCKETS])
def test_circuit_type_set_by_hand_stops_at_the_transformer(circuit_type):
    net, keys = behind(mcb('Q1', 6, circuit_type=circuit_type))
    assert net.build().circuit_class(keys['X1']) == (FINAL_FIXED, None, 'final circuit, fixed equipment')


def test_no_device_up_to_the_source():
    """Nothing is said of a transformer where no device is behind it either"""
    net, keys = behind()
    limit, basis = net.build().disconnection_limit(keys['X1'], 0.4)
    assert limit == 5
    assert basis.endswith('no protective device: distribution time')


@pytest.mark.parametrize('own, circuit_type, limit', [
    ([], FINAL_FIXED, 0.4),                 # the cable is the last circuit with a device
    ([mcb('Q2', 10)], DISTRIBUTION, 5),     # circuits with their own device are behind
])
def test_cable_in_front_of_the_transformer(own, circuit_type, limit):
    net, node = Net(), 4
    net.add(new('element_grid', ref='G1'), 1)
    net.add(mcb('Q1', 16), 1, 2)
    w1 = net.add(new('element_line_cable', ref='W1'), 2, 3)
    net.add(new('element_transformer', ref='T1'), 3, 4)
    for device in own:
        net.add(device, node, node + 1)
        node += 1
    net.add(new('element_load', ref='X1', supply_type=FIXED), node)
    earthing = net.build()
    assert earthing.circuit_class(w1)[:2] == (circuit_type, 16)
    assert earthing.disconnection_limit(w1, 0.4)[0] == limit


def test_second_supply_with_a_device_of_its_own():
    """A transformer and a generator feed the same load. Only the breaker of the generator is one of the circuit"""
    net = Net()
    net.add(new('element_grid', ref='G1'), 1)
    net.add(new('element_generator', ref='G2'), 10)
    net.add(breaker('Q1', 20), 1, 2)
    net.add(new('element_transformer', ref='T1'), 2, 3)
    net.add(mcb('Q2', 25), 10, 3)
    x1 = net.add(new('element_load', ref='X1', supply_type=FIXED), 3)
    assert net.build().circuit_class(x1)[:2] == (FINAL_FIXED, 25)


def test_rule_e_13_without_a_rated_current():
    """The rule asks for circuits up to 32 A. Without a rated current it does not apply"""
    net, keys = behind(breaker('Q1', 20), supply=SOCKETS)
    assert keys['X1'] not in rules(net, net.build()).get(er.E13, {}).get('fail', [])

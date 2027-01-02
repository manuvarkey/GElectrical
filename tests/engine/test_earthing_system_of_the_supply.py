"""The earthing system of a place is that of the source that supplies it (ADR 0108)"""

import pytest

from gelectrical.model import earthingrules as er
from gelectrical.model.faultzones import FaultZones
from gelectrical.model.itfaults import ItFaults

from .test_earthing import Net, it_net, mcb, new, rules


def _two_supplies(coupler_closed=False, generator_off=False):
    """T1 feeds board B1 (gnode 2) and T2 feeds board B2 (gnode 3) from one grid. The coupler QC is
    between the boards. Load X2 is on B2 behind Q2 (16 A) and W2. With ``generator_off`` a generator
    that is out of service takes the place of T1."""
    net, k = Net(), {}
    net.add(new('element_grid', ref='G1'), 1)
    if generator_off:
        k['G2'] = net.add(new('element_generator', ref='G2', earthing_system='TN-S', in_service=False), 2)
    else:
        k['T1'] = net.add(new('element_transformer', ref='T1', earthing_system='TN-S'), 1, 2)
    k['T2'] = net.add(new('element_transformer', ref='T2', earthing_system='TT'), 1, 3)
    k['B1'] = net.add(new('element_busbar', ref='B1'), 2)
    k['B2'] = net.add(new('element_busbar', ref='B2'), 3)
    k['QC'] = net.add(mcb('QC', 63, closed=coupler_closed), 2, 3)
    k['Q2'] = net.add(mcb('Q2', 16), 3, 4)
    k['W2'] = net.add(new('element_line_cable', ref='W2'), 4, 5)
    k['X2'] = net.add(new('element_load', ref='X2'), 5)
    return net, k


def test_load_behind_an_open_coupler_has_the_system_of_its_own_supply():
    net, k = _two_supplies()
    earthing = net.build()
    assert earthing.system_label(k['B1']) == 'TN-S (from T1)'
    assert earthing.system_label(k['X2']) == 'TT (from T2)'
    assert earthing.disconnection_limit(k['X2'], 0.4)[0] == 0.2
    # The protective conductor still joins both boards (ADR 0048)
    assert net.model.topology.joined_nodes(2) == net.model.topology.joined_nodes(3)
    found = rules(net, earthing)
    assert k['X2'] in found[er.E10]['fail']   # TT: no RCD above the load
    assert found[er.E02]['pass'] >= {k['T1'], k['T2']} and not found[er.E02]['fail']


def test_closed_coupler_between_different_systems_still_fails():
    net, k = _two_supplies(coupler_closed=True)
    earthing = net.build()
    assert rules(net, earthing)[er.E02]['fail'] == {k['T1'], k['T2']}
    assert earthing.element_system(k['X2']) == 'TN-S'   # the first source, as before


def test_source_out_of_service_does_not_set_the_system_of_a_supplied_part():
    net, k = _two_supplies(coupler_closed=True, generator_off=True)
    earthing = net.build()
    assert earthing.system_label(k['B1']) == earthing.system_label(k['X2']) == 'TT (from T2)'
    assert not rules(net, earthing)[er.E02]['fail']


def test_part_with_only_a_source_out_of_service_keeps_its_system():
    net, k = _two_supplies(generator_off=True)
    earthing = net.build()
    assert earthing.system_label(k['B1']) == 'TN-S (from G2)'
    assert earthing.system_label(k['X2']) == 'TT (from T2)'


@pytest.mark.parametrize('beside, label', [((2, 3), 'TN-S (from T1)'), ((3, 2), 'TN-S (from T1)'), ((3,), 'TT (from T2)')])
def test_board_without_a_supply_has_the_system_of_a_supply_beside_it(beside, label):
    # B3 (gnode 6) is behind one open breaker to each of the boards in ``beside``
    net, _k = _two_supplies()
    board = net.add(new('element_busbar', ref='B3'), 6)
    further = net.add(new('element_busbar', ref='B4'), 7)   # behind one more open breaker
    for gnode in beside:
        net.add(mcb('Q%d' % gnode, 63, closed=False), gnode, 6)
    net.add(mcb('Q7', 63, closed=False), 6, 7)
    earthing = net.build()
    assert earthing.system_label(board) == earthing.system_label(further) == label


def test_override_holds_up_to_the_open_point_of_a_ring():
    # T1 - B1 (2) - W3 - B3 (3, TT) - W4 - B4 (4) - QR open - B5 (5) - W5 - B1. B4 is supplied through B3 only
    net = Net()
    net.add(new('element_grid', ref='G1'), 1)
    net.add(new('element_transformer', ref='T1', earthing_system='TN-S'), 1, 2)
    b3 = net.add(new('element_busbar', ref='B3', earthing_system='TT'), 3)
    b4 = net.add(new('element_busbar', ref='B4'), 4)
    b5 = net.add(new('element_busbar', ref='B5'), 5)
    net.add(new('element_line_cable', ref='W3'), 2, 3)
    net.add(new('element_line_cable', ref='W4'), 3, 4)
    net.add(mcb('QR', 63, closed=False), 4, 5)
    net.add(new('element_line_cable', ref='W5'), 5, 2)
    # B6 has no supply, and is behind an open switch at B4
    b6 = net.add(new('element_busbar', ref='B6'), 6)
    net.add(mcb('Q6', 63, closed=False), 4, 6)
    earthing = net.build()
    assert [earthing.element_system(key) for key in (b3, b4, b5, b6)] == ['TT', 'TT', 'TN-S', 'TT']


def _standby_set(net, gnode, in_service=False, **values):
    """A generator at ``gnode``, out of service unless ``in_service``"""
    return net.add(new('element_generator', ref='G2', in_service=in_service, **values), gnode)


@pytest.mark.parametrize('in_service, verdict', [(False, 'fail'), (True, 'pass')])
def test_insulation_monitor_of_a_source_counts_only_in_service(in_service, verdict):
    net, t1, b1 = it_net()
    gnode = net.model.element_nodes(b1)[0]
    _standby_set(net, gnode, in_service, earthing_system='IT', imd_provided=True)
    assert t1 in rules(net, net.build())[er.E12][verdict]


@pytest.mark.parametrize('in_service, c_source_uf', [(False, 0), (True, 2)])
def test_leakage_capacitance_of_a_source_counts_only_in_service(in_service, c_source_uf):
    net, _t1, b1 = it_net(leak_uf=1)
    gnode = net.model.element_nodes(b1)[0]
    _standby_set(net, gnode, in_service, earthing_system='IT', it_c_leak_uf=2)
    earthing = net.build()
    earthing.node_voltage = lambda node: 0.4
    assert ItFaults(earthing).first[b1]['c_total_uf'] == pytest.approx(300*0.5*2*1e-3 + 1 + c_source_uf)


@pytest.mark.parametrize('in_service', [False, True])
def test_neutral_of_a_source_above_1_kv_counts_only_in_service(in_service):
    # The neutral of the grid is isolated, so its L-G fault is too small to count. The solidly earthed generator
    # gives a large one, but only in service
    net = Net()
    net.add(new('element_grid', ref='G1', neutral_earthing='Isolated'), 1)
    _standby_set(net, 1, in_service, neutral_earthing='Solid')
    zones = FaultZones(net.model, {1: {'vn_kv': {'value': 11}}}, net.build())
    assert zones.earth_fault_not_counted(1) is not in_service


def test_part_with_only_a_source_out_of_service_keeps_its_monitor():
    net = Net()
    g2 = _standby_set(net, 2, earthing_system='IT', imd_provided=True)
    net.add(new('element_busbar', ref='B1'), 2)
    assert g2 in rules(net, net.build())[er.E12]['pass']

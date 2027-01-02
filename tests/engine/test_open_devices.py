"""Open switching devices keep the protective conductor (ADR 0048, backlog C24)"""

import pytest

from gelectrical.model import project  # noqa: F401  (import order: model before elementmodel)
from gelectrical.model import zonesolver
from gelectrical.core.equipment import BOND, EARTH, PHASE, Section
from gelectrical.model.zonesolver import ZoneEarth, ZoneModel
from gelectrical.persistence import migrations

from .test_earthing import Net, new, radial, set_v1

F = 50
RHO = 100
NODE_KV = {1: 11, 2: 0.4, 3: 0.4, 4: 0.4, 5: 0.4, 6: 0.4}
Z_CC = complex(0.06, 0.04)


def _network(q2_closed, board_electrode=10):
    """Grid (11 kV) - T1 (TN-S, Linked, RE 2) - B1 (2) - Q1 - W1 - B3 (4)
    - Q2 - W2 - B2 (6), with an electrode at B2; Q2 open or closed"""
    net, k = radial(trafo_system='TN-S')
    trafo = net.model.base_elements[k['T1']]
    set_v1(net, trafo, re_earth=migrations.EARTH_ELECTRODE, re_ohm=2)
    k['B3'] = net.add(new('element_busbar', ref='B3'), 4)
    k['Q2'] = net.add(new('element_circuitbreaker', ref='Q2', closed=q2_closed), 4, 5)
    k['W2'] = net.add(new('element_line_cable', ref='W2'), 5, 6)
    k['B2'] = net.add(new('element_busbar', ref='B2'), 6)
    net.build(r_grid={6: board_electrode} if board_electrode else None)
    return net, k


def _zones(net):
    return zonesolver.earth_zones(net.model, set(net.model.global_nodes))


# Zones and links

def test_open_device_is_a_bond_between_two_zones():
    net, k = _network(q2_closed=False)
    zones = _zones(net)
    supplied = next(zone for zone in zones if 4 in zone.nodes)
    dead = next(zone for zone in zones if 6 in zone.nodes)
    assert supplied is not dead and not dead.sources
    assert (4, 5, k['Q2']) in supplied.bonds and (4, 5, k['Q2']) in dead.bonds
    groups = zonesolver.zone_groups(zonesolver.analysis_earth_model(net.model, 'TN-S'), zones)
    assert zones.index(dead) in groups[zones.index(supplied)]


def test_unselected_way_of_a_changeover_is_a_bond():
    net, k = radial(trafo_system='TN-S')
    co = new('element_co_switch', ref='K1')
    kc = net.add(co, 2, 5, 6)
    net.build()
    links = net.model.element_links(kc)
    assert links == [(2, 5, True), (2, 6, False)]
    co.set_text_field_value('position', 2)
    assert net.model.element_links(kc) == [(2, 6, True), (2, 5, False)]


def test_line_out_of_service_joins_nothing():
    # Owner, 2026-12-13: a cable's PE is connected with its phases
    net, k = radial(trafo_system='TN-S')
    net.model.base_elements[k['W1']].set_text_field_value('in_service', False)
    net.build()
    assert net.model.element_links(k['W1']) == []


# Results: an open device leaves the return layer as it was

def test_ra_is_the_same_with_the_device_open_or_closed():
    closed, _k = _network(q2_closed=True)
    opened, _k = _network(q2_closed=False)
    ra_closed = zonesolver.ReturnPathModel(closed.model, F, RHO).electrode_resistances()
    ra_open = zonesolver.ReturnPathModel(opened.model, F, RHO).electrode_resistances()
    for node in (2, 3, 4, 5, 6):
        assert ra_open[node] == pytest.approx(ra_closed[node])


def test_supplied_side_keeps_the_electrode_beyond_the_open_device():
    # A fault at B3 drives no current in W2's phase either way, so its loop
    # is the same with Q2 open or closed, and differs from the loop without
    # the electrode at B2
    closed, _k = _network(q2_closed=True)
    opened, _k = _network(q2_closed=False)
    without, _k = _network(q2_closed=False, board_electrode=0)
    dz_closed = zonesolver.ReturnPathModel(closed.model, F, RHO).corrections(NODE_KV)[4]['max']
    dz_open = zonesolver.ReturnPathModel(opened.model, F, RHO).corrections(NODE_KV)[4]['max']
    dz_without = zonesolver.ReturnPathModel(without.model, F, RHO).corrections(NODE_KV)[4]['max']
    assert dz_open == pytest.approx(dz_closed)
    assert abs(dz_open - dz_without) > 1e-6


def test_de_energised_board_receives_the_hv_fault_voltage():
    # Grid (node 0) - HV cable without a return conductor - T1 (TN-S,
    # Linked, RE 2) - B1 - Q1 - W1 - B3 - Q2 - W2 - B2. An HV fault at T1
    # returns through RE and the earth, which raises the LV PE; the PE
    # carries that voltage through Q2 to B2.
    def network(q2_closed):
        net = Net()
        k = {'G1': net.add(new('element_grid', ref='G1'), 0)}
        k['W0'] = net.add(new('element_line_cable', ref='W0', cpe='None'), 0, 1)
        k['T1'] = net.add(new('element_transformer', ref='T1', earthing_system='TN-S',
                              re_earth=migrations.EARTH_ELECTRODE, re_ohm=2), 1, 2)
        k['B1'] = net.add(new('element_busbar', ref='B1'), 2)
        k['Q1'] = net.add(new('element_circuitbreaker', ref='Q1'), 2, 3)
        k['W1'] = net.add(new('element_line_cable', ref='W1'), 3, 4)
        k['B3'] = net.add(new('element_busbar', ref='B3'), 4)
        k['Q2'] = net.add(new('element_circuitbreaker', ref='Q2', closed=q2_closed), 4, 5)
        k['W2'] = net.add(new('element_line_cable', ref='W2'), 5, 6)
        k['B2'] = net.add(new('element_busbar', ref='B2'), 6)
        net.build(r_grid={6: 10})
        return net

    node_kv = {0: 11, **NODE_KV}
    transfer_closed = zonesolver.ReturnPathModel(network(True).model, F, RHO).corrections(node_kv)[1]['transfer']
    transfer_open = zonesolver.ReturnPathModel(network(False).model, F, RHO).corrections(node_kv)[1]['transfer']
    assert 6 in transfer_open and abs(transfer_open[6]) > 0
    assert transfer_open[6] == pytest.approx(transfer_closed[6])


# Solver

def test_bond_joins_the_return_layers_only():
    # Source 0 (RB 1, bonded) feeds boards 1 and 2 by earth-return lines; an
    # open switch joins the boards, and board 2 has an electrode of 10. A
    # fault at 1 returns through the switch's PE and 2's electrode; no phase
    # current crosses the switch.
    nodes = [0, 1, 2]
    earth = ZoneEarth(frozenset(nodes), {'S': 1, 'E': 10}, ((0, 'S'), (2, 'E')), ((0, 'S'),))
    branches = [(0, 1, Section(EARTH, Z_CC)), (0, 2, Section(EARTH, Z_CC)), (1, 2, Section(BOND))]
    assert ZoneModel(nodes, branches, earth).solve().dz[1] == pytest.approx(1 + 10)


def test_it_second_fault_counts_a_shared_electrode_once():
    # Board 1 behind an earth-return line, board 2 with a metallic return to
    # the IT source, both on one electrode X: the second fault at board 1
    # returns through X to board 2 and back metallically (no earth in the loop)
    nodes = frozenset({0, 1, 2})
    branches = [(0, 1, Section(EARTH, Z_CC)), (0, 2, Section(PHASE, Z_CC))]
    shared = ZoneEarth(nodes, {'X': 10}, ((1, 'X'), (2, 'X')), ())
    earth = zonesolver._solidly_earthed(shared, {0: ['T1']})
    assert ZoneModel(nodes, branches, earth).solve().dz[1] == pytest.approx(0, abs=1e-9)

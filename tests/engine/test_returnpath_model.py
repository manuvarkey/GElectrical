# SPDX-License-Identifier: GPL-3.0-or-later
"""The return path model as a whole: its zones, its joins and the questions it
answers (ADR 0065 P3).

``test_returnpath.py`` checks the formulas and the solver. These tests fix how
a network is divided into zones and how the answers belong together.
"""

import random

import pytest

from gelectrical.core import constants
from gelectrical.model import project  # noqa: F401  (import order: model before elementmodel)
from gelectrical.model import earthvoltages, zonesolver
from gelectrical.core.equipment import BOND, COUPLED, EARTH, PHASE, ZERO, Section
from gelectrical.model.zonesolver import ZoneEarth, ZoneModel

from .test_earthing import Net, new, radial, set_v1

F = 50
RHO = 100
PE = 'As an additional core\nin cable/ conduit'


# The five questions that the return path model answers for a network

def corrections(net, node_vn_kv, system='TN-S'):
    return zonesolver.ReturnPathModel(net.model, F, RHO, system).corrections(node_vn_kv)


def electrode_resistances(net, system='TN-S'):
    return zonesolver.ReturnPathModel(net.model, F, RHO, system).electrode_resistances()


def it_second_fault(net, node_vn_kv, it_nodes, system='TN-S'):
    return zonesolver.ReturnPathModel(net.model, F, RHO, system).it_second_fault(node_vn_kv, it_nodes)


def worked_out_systems(net, system='TN-S'):
    return zonesolver.ReturnPathModel(net.model, F, RHO, system).worked_out_systems()


def grids_inside_substations(net, system='TN-S'):
    return zonesolver.ReturnPathModel(net.model, F, RHO, system).grids_inside_substations()


def feeder(trafo_system='TN-S', q2_closed=True, r_board=10, r_re=2, **w2):
    """Grid (node 1, 11 kV) - T1 - B1 (2) - Q1 - W1 (3-4) - B3 (4) - Q2 - W2
    (5-6) - B2 (6). T1 has the substation earth ``r_re`` and B2 an electrode
    ``r_board`` (Ohm, 0: none)"""
    net, k = radial(trafo_system=trafo_system)
    set_v1(net, net.model.base_elements[k['T1']], re_earth=constants.EARTH_ELECTRODE, re_ohm=r_re)
    k['B3'] = net.add(new('element_busbar', ref='B3'), 4)
    k['Q2'] = net.add(new('element_circuitbreaker', ref='Q2', closed=q2_closed), 4, 5)
    k['W2'] = net.add(new('element_line_cable', ref='W2', **w2), 5, 6)
    k['B2'] = net.add(new('element_busbar', ref='B2'), 6)
    net.build(r_grid={6: r_board} if r_board else None)
    return net, k


FEEDER_KV = {1: 11, 2: 0.4, 3: 0.4, 4: 0.4, 5: 0.4, 6: 0.4}


def zones_of(net, nodes=None):
    return zonesolver.earth_zones(net.model, set(net.model.global_nodes) if nodes is None else set(nodes))


# Zones

def test_zones_end_at_the_transformer_and_at_an_open_device():
    net, k = feeder(q2_closed=True)
    hv, lv = zones_of(net)
    assert (hv.nodes, hv.branches, hv.sources) == ([1], [], {1: [k['G1']]})
    assert lv.nodes == [2, 3, 4, 5, 6] and lv.sources == {2: [k['T1']]} and lv.bonds == []
    assert lv.branches == [(2, 3, k['Q1']), (3, 4, k['W1']), (4, 5, k['Q2']), (5, 6, k['W2'])]
    net, k = feeder(q2_closed=False)
    hv, lv, dead = zones_of(net)
    assert (lv.nodes, dead.nodes, dead.sources) == ([2, 3, 4], [5, 6], {})
    # Both zones list the open device. It is not inside either of them
    assert lv.bonds == dead.bonds == [(4, 5, k['Q2'])]
    assert lv.inner_bonds() == dead.inner_bonds() == []


def test_open_device_with_a_closed_one_in_parallel_is_inside_the_zone():
    net, k = feeder(q2_closed=False)
    k['Q3'] = net.add(new('element_circuitbreaker', ref='Q3'), 4, 5)
    net.build(r_grid={6: 10})
    _hv, lv = zones_of(net)
    assert lv.nodes == [2, 3, 4, 5, 6]
    assert lv.inner_bonds() == [(4, 5, k['Q2'])]
    # The open device is in parallel with a closed one, so it changes nothing
    closed, _k = feeder(q2_closed=True)
    assert corrections(net, FEEDER_KV)[6]['max'] == pytest.approx(corrections(closed, FEEDER_KV)[6]['max'])


def test_zones_of_the_nodes_with_a_voltage_are_other_zones():
    # Nodes 5 and 6 have no voltage. Their branches leave the zone, and an
    # element between a node that is kept and one that is not leaves it too
    net, k = feeder()
    _hv, every = zones_of(net)
    _hv, known = zones_of(net, {1, 2, 3, 4})
    assert every.nodes == [2, 3, 4, 5, 6] and known.nodes == [2, 3, 4]
    assert [ekey for _u, _w, ekey in known.branches] == [k['Q1'], k['W1']]
    # A node without a voltage in the middle does not split the zone, as the
    # parts are found in the whole network
    _hv, gap = zones_of(net, {1, 2, 3, 5, 6})
    assert gap.nodes == [2, 3, 5, 6]
    assert [ekey for _u, _w, ekey in gap.branches] == [k['Q1'], k['W2']]


# Joins: one rule for all answers of a zone

def _random_zone(seed):
    """A zone of 7 nodes and an attached zone of 3, with random sections,
    earth networks and links"""
    rnd = random.Random(seed)
    nodes = list(range(7))
    attached = ['a', 'b', 'c']

    def z():
        return complex(rnd.uniform(0.01, 0.2), rnd.uniform(0.01, 0.1))

    sections = []
    for _ in range(rnd.randint(3, 8)):
        u, w = rnd.sample(nodes, 2)
        kind = rnd.choice((COUPLED, PHASE, EARTH, ZERO, BOND))
        z_cs = z()/4
        sections.append((u, w, Section(kind, z(), z() + z_cs, z_cs) if kind == COUPLED else
                         Section(kind, z()) if kind in (PHASE, EARTH) else Section(kind)))
    networks = {'S': 1, 'E': 10, 'F': 20, 'I': 0, 'L': 5}
    body = [(rnd.choice(nodes + attached), uid) for uid in ('E', 'F', 'I') if rnd.random() < 0.5]
    if rnd.random() < 0.5:
        body.append((0, 'S'))
    attached_sections = [('a', 'b', Section(COUPLED, z(), z()))] if rnd.random() < 0.7 else []
    attached_sections += [('b', 'c', Section(BOND))] if rnd.random() < 0.5 else []
    attached_sections += [(rnd.choice(nodes), 'a', Section(BOND))] if rnd.random() < 0.7 else []
    links = [('L', rnd.choice(('E', 'F')), z())] if rnd.random() < 0.5 else []
    earth = ZoneEarth(frozenset(nodes), networks, tuple(body), ((0, 'S'),), frozenset(attached),
                      tuple(attached_sections), tuple(links))
    return nodes, sections, earth


@pytest.mark.parametrize('seed', range(40))
def test_all_answers_of_a_zone_use_the_same_joins(seed):
    # A node without an earth return path is a node without an earth
    # resistance. Both come from the return conductors that are joined
    nodes, sections, earth = _random_zone(seed)
    zone = ZoneModel(nodes, sections, earth)
    no_return = zone.no_return_nodes()
    r_a = zone.return_impedances()
    assert no_return == {node for node in nodes if r_a[node] is None}
    # One answer must not change the next, as they share the joins: a new zone
    # model that solves first gives the same values
    solved, alone = zone.solve(), ZoneModel(nodes, sections, earth).solve()
    assert (solved is None) == (alone is None)
    if solved is not None:
        assert (solved.dz, solved.voltages, solved.transfer) == (alone.dz, alone.voltages, alone.transfer)
    assert zone.return_impedances() == r_a and zone.no_return_nodes() == no_return


def test_the_joins_of_each_kind_of_section():
    # Source 0 and board 1, with the only electrode at the board
    earth = ZoneEarth(frozenset({0, 1}), {'S': 0, 'E': 10}, ((1, 'E'),), ((0, 'S'),))
    z = complex(0.1, 0.05)
    r_a = {kind: ZoneModel([0, 1], [(0, 1, Section(kind, z, z, z/4))], earth).return_impedances()[0]
           for kind in (COUPLED, PHASE, EARTH, ZERO, BOND)}
    assert r_a[EARTH] is None                                # no metallic return to the electrode
    assert r_a[PHASE] == r_a[ZERO] == r_a[BOND] == pytest.approx(10)    # return ends joined
    assert r_a[COUPLED] == pytest.approx(abs(10 + z))        # the conductor is in series


# Lines in parallel

def test_two_lines_in_parallel_are_one_line_of_two_circuits():
    # W2 twice between nodes 5 and 6, against one W2 with two circuits. Without
    # a spacing the circuits are not coupled, so both are the same
    double, k = feeder()
    double.add(new('element_line_cable', ref='W3'), 5, 6)
    double.build(r_grid={6: 10})
    single, _k = feeder(parallel=2)
    for case in ('max', 'min'):
        assert corrections(double, FEEDER_KV)[6][case] == pytest.approx(corrections(single, FEEDER_KV)[6][case])
    assert electrode_resistances(double)[4] == pytest.approx(electrode_resistances(single)[4])


# The five questions on one network

def test_corrections_and_electrode_resistances_use_their_own_node_sets():
    # B2 has no voltage: it gets 3*RA from the zones of all nodes, and the
    # boards before it are solved without the electrode of B2
    net, _k = feeder(r_board=10)
    all_kv = corrections(net, FEEDER_KV)
    r_a = electrode_resistances(net)
    some_kv = corrections(net, {**FEEDER_KV, 5: None, 6: None})
    assert some_kv[6]['max'] == some_kv[6]['min'] == complex(3*r_a[6], 0)
    assert some_kv[6]['basis'] is None and all_kv[6]['basis'] == earthvoltages.BASIS_MODEL
    without, _k = feeder(r_board=0)
    assert some_kv[4]['max'] == corrections(without, {1: 11, 2: 0.4, 3: 0.4, 4: 0.4})[4]['max']
    assert some_kv[4]['max'] != all_kv[4]['max']
    # RA counts the electrode of B2 all the same: 2 and 10 Ohm in parallel, or
    # a little more, as the protective conductors are in series with the 10 Ohm
    assert 1/(1/2 + 1/10) < r_a[2] < 1.7


def test_tt_board_in_series_with_the_source_earth():
    net, k = feeder(trafo_system='TT', cpe='None')
    result = corrections(net, FEEDER_KV)[6]
    # The fault at B2 returns through its electrode and the source earth. The
    # protective conductor of W1 then carries no current. pandapower counts it
    # in the loop, so the correction takes its part out again
    assert result['basis'] == earthvoltages.BASIS_MODEL and result['earth'][6] == 10
    r_source = sum(r for node, r in result['earth'].items() if node != 6)
    w1 = net.model.base_elements[k['W1']].return_path_section(F, RHO, 'max')
    assert result['max'] == pytest.approx(3*(10 + r_source - (w1.z_ss - 2*w1.z_cs)))
    assert worked_out_systems(net)[6] == 'TT'


def test_second_fault_of_interconnected_and_separately_earthed_boards():
    # B3 is joined to the IT source by a protective conductor, B2 is not
    net, _k = feeder(trafo_system='IT', cpe='None')
    result = it_second_fault(net, FEEDER_KV, {4, 6})
    assert set(result) == {4, 6}
    assert result[4]['interconnected'] and result[4]['r_a'] is None
    assert not result[6]['interconnected'] and result[6]['r_a'] == electrode_resistances(net)[6] == pytest.approx(10)
    # Only LV nodes that are asked for and have a voltage
    assert set(it_second_fault(net, {**FEEDER_KV, 4: None}, {1, 4, 6})) == {6}


def test_worked_out_systems_through_an_open_device():
    for q2_closed in (True, False):
        net, _k = feeder(q2_closed=q2_closed)
        systems = worked_out_systems(net)
        assert [systems.get(node) for node in (2, 3, 4)] == ['TN', 'TN', 'TN']
        # The zone beyond the open device has no source of its own
        assert systems.get(6) == ('TN' if q2_closed else None)


@pytest.mark.parametrize('line, inside', [(None, True), ({'cpe': PE}, False)])
def test_grid_drawn_at_the_transformer_or_behind_a_cable(line, inside):
    net = Net()
    g1 = net.add(new('element_grid', ref='G1'), 1)
    hv = 1
    if line is not None:
        net.add(new('element_line_cable', ref='W1', **line), 1, 2)
        hv = 2
    t1 = net.add(new('element_transformer', ref='T1', earthing_system='TN-S'), hv, 3)
    net.build()
    assert grids_inside_substations(net) == ({t1: [g1]} if inside else {})


def test_zone_that_cannot_be_solved_gets_no_value(monkeypatch):
    """A zone whose equations cannot be solved gets no correction value but
    the reason, and no IT second fault (ADR 0066 section 3; before, an
    estimate 3*RA stood in its place)"""
    net, _k = feeder()
    equations = zonesolver.solver._NodalEquations
    solve = equations.solve
    # Let every solve with more than one injected current per case fail: these
    # are the faults of the actual network. RA has one current per case
    monkeypatch.setattr(equations, 'solve', lambda self, injections: (
        None if any(len(case) > 1 for case in injections) else solve(self, injections)))
    result = corrections(net, FEEDER_KV)[6]
    assert result['basis'] == earthvoltages.BASIS_UNSOLVED and result['unsolved']
    assert not result['no_return'] and not result['split'] and not result['transfer']
    assert it_second_fault(net, FEEDER_KV, {6}) == {}


# Grid fault place: a fault into the return layer at a node (ADR 0066)

def test_return_layer_fault_takes_no_phase_current():
    """Two sources with 0.5 Ohm earths, joined by a line with earth return
    only (EARTH, no return conductor). A fault into the return layer at node
    0 sees only its own earth: Z_RE = 0.5 Ohm. The phase conductor of the
    line carries nothing (a plain two-layer solve lets the second source
    feed through it)."""
    from gelectrical.core.equipment import EARTH, Section
    nodes = [0, 1]
    line = Section(EARTH, 0.2+0.4j)
    model = zonesolver.ZoneModel(nodes, [(0, 1, line)], zonesolver.zone_earth(nodes, {}, {0: 0.5, 1: 0.5}))
    solved = model.return_layer_fault(0)
    assert solved.dz[0] == pytest.approx(0.5)
    assert solved.voltages[0] == {0: pytest.approx(0.5), 1: pytest.approx(0)}


def test_return_layer_fault_shares_with_a_return_conductor():
    """Joined by a return conductor instead: Z_RE = 0.5 || (Z_ss + 0.5), and
    the far earth rises by its share"""
    from gelectrical.core.equipment import COUPLED, Section
    nodes = [0, 1]
    line = Section(COUPLED, 0.3+0.5j, 0.4+0.6j, 0.05+0.3j)
    model = zonesolver.ZoneModel(nodes, [(0, 1, line)], zonesolver.zone_earth(nodes, {}, {0: 0.5, 1: 0.5}))
    solved = model.return_layer_fault(0)
    z_far = line.z_ss + 0.5
    z_re = 0.5*z_far/(0.5 + z_far)
    assert solved.dz[0] == pytest.approx(z_re)
    # The far earth gets the share through the conductor times its 0.5 Ohm
    assert solved.voltages[0][1] == pytest.approx(z_re/z_far*0.5)


def test_return_layer_fault_on_an_ideal_earth():
    """An ideal earth at the node takes the whole current at 0 V; the node
    still reports, so that its earth current is the fault current"""
    from gelectrical.core.equipment import COUPLED, Section
    nodes = [0, 1]
    line = Section(COUPLED, 0.3+0.5j, 0.4+0.6j, 0.05+0.3j)
    model = zonesolver.ZoneModel(nodes, [(0, 1, line)], zonesolver.zone_earth(nodes, {1: 2}, {0: 0}))
    solved = model.return_layer_fault(0)
    assert solved.dz[0] == 0 and solved.voltages[0] == {0: 0, 1: 0}


def test_return_layer_fault_without_earth():
    """A return part with no earth: no place to enter, no result"""
    from gelectrical.core.equipment import ZERO_SECTION
    nodes = [0, 1, 2]
    model = zonesolver.ZoneModel(nodes, [(1, 2, ZERO_SECTION)], zonesolver.zone_earth(nodes, {}, {0: 0.5}))
    assert model.return_layer_fault(2) is None


# Currents of the earth networks for each fault (earthing design, ADR 0080)

def test_network_currents_balance_and_match_the_earth_potentials():
    """For a fault in the zone, the current that the electrodes lead into the
    soil comes back through the source earths, so the sum is 0; and the
    values are those of the earth current split per node"""
    net, _k = feeder(trafo_system='TT', cpe='None')
    result = corrections(net, FEEDER_KV)
    fault_ka = {6: 0.02}
    currents = earthvoltages.network_currents(result, fault_ka)[6]
    assert sum(currents.values()) == pytest.approx(0, abs=1e-6)
    # The whole fault current goes into the soil at the board
    values = sorted(currents.values(), key=lambda i: i.real)
    assert values[-1] == pytest.approx(20)
    potentials = earthvoltages.earth_potentials(result, fault_ka)
    assert potentials[6]['i_e_ka']*1000 == pytest.approx(abs(values[-1]))


def test_network_currents_of_a_return_layer_fault():
    """The current enters at the grid node: the far earth takes its share, and
    both together take all of it, in the same direction as a fault in the zone"""
    from gelectrical.core.equipment import COUPLED, Section
    nodes = [0, 1]
    line = Section(COUPLED, 0.3+0.5j, 0.4+0.6j, 0.05+0.3j)
    earth = zonesolver.zone_earth(nodes, {}, {0: 0.5, 1: 0.5})
    solved = zonesolver.ZoneModel(nodes, [(0, 1, line)], earth).return_layer_fault(0)
    from gelectrical.model.zonesolver.solver import soil_currents
    currents = {uid: -i for uid, i in soil_currents(solved.networks[0], earth).items()}
    assert sum(currents.values()) == pytest.approx(1)
    assert currents['S:1'] == pytest.approx(solved.dz[0]/(line.z_ss + 0.5))

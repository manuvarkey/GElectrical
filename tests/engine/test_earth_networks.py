"""Earth networks built from the earthing inputs (ADR 0047 phase 1)"""

import pytest

from gelectrical.core import constants
from gelectrical.model import project  # noqa: F401  (import order: model before elementmodel)
from gelectrical.model import returnpath
from gelectrical.model.earthnetworks import BODY, NEUTRAL
from gelectrical.model.returnpath import EARTH, PHASE, Section, ZoneEarth, node_earths, solve_zone, zone_earth

from .test_earthing import new, radial

Z_CC = complex(0.06, 0.04)


def _with_re(r_e=2, **values):
    """Radial network with T1's substation earth RE an electrode of ``r_e``"""
    net, k = radial(trafo_system='TN-S')
    trafo = net.model.base_elements[k['T1']]
    trafo.set_text_field_value('re_earth', constants.EARTH_ELECTRODE)
    trafo.set_text_field_value('re_ohm', r_e)
    for key, value in values.items():
        trafo.set_text_field_value(key, value)
    return net, k


# Building the networks

def test_networks_of_a_radial_network():
    net, k = _with_re()
    net.build(r_grid={2: 10})
    model = net.model.earth_model()
    g1, t1, b1 = k['G1'], k['T1'], k['B1']
    assert model.networks[f'RB:{g1}'].r_earth == 0     # grid *Solid*: ideal earth
    assert model.networks[f'RE:{t1}'].r_earth == 2
    assert model.networks[f'RA:{b1}'].r_earth == 10
    assert model.networks[f'RE:{t1}'].name == 'RE T1'
    # The grid's connections count in its own zone only
    assert all(c.local for c in model.members(f'RB:{g1}'))
    # RE holds the HV earth, the LV neutral and the LV exposed parts (Linked)
    assert {(c.kind, c.gnode) for c in model.members(f'RE:{t1}')} == {(BODY, 1), (NEUTRAL, 2), (BODY, 2)}


def test_three_winding_transformer_has_one_network_per_winding():
    from .test_earthing import Net
    net = Net()
    net.add(new('element_grid', ref='G1'), 1)
    t3 = net.add(new('element_transformer3w', ref='T3'), 1, 2, 3)
    net.build()
    model = net.model.earth_model()
    nodes = {uid: {c.gnode for c in model.members(uid)} for uid in model.networks if str(t3) in uid}
    # No RE at the HV node (C07); the MV and LV windings are apart
    assert all(1 not in gnodes for gnodes in nodes.values())
    assert {frozenset(g) for g in nodes.values()} >= {frozenset({2}), frozenset({3})}


# The networks as the analysis sees them

def test_shared_re_joins_the_hv_and_lv_zones():
    net, k = _with_re()
    net.build()
    model = returnpath.analysis_earth_model(net.model)
    zones = returnpath.earth_zones(net.model, set(net.model.global_nodes))
    groups = returnpath.zone_groups(model, zones)
    hv = next(i for i, zone in enumerate(zones) if 1 in zone.nodes)
    lv = next(i for i, zone in enumerate(zones) if 2 in zone.nodes)
    assert sorted(groups[hv]) == sorted([hv, lv])


@pytest.mark.parametrize('r_e, values', [(0, {}),  # ideal RE: the 0 V reference joins nothing
                                         (2, {'neutral_body': constants.NEUTRAL_BODY_SEPARATE})])  # TN Separate
def test_zones_not_joined(r_e, values):
    net, k = _with_re(r_e, **values)
    net.build()
    model = returnpath.analysis_earth_model(net.model)
    zones = returnpath.earth_zones(net.model, set(net.model.global_nodes))
    groups = returnpath.zone_groups(model, zones)
    assert all(len(members) == 1 for members in groups.values())


def test_element_off_the_graph_feeds_nothing_and_joins_nothing():
    net, k = _with_re(earthing_system='TT', neutral_body=constants.NEUTRAL_BODY_SEPARATE)
    net.build()
    t1 = k['T1']
    model = net.model.earth_model()
    view = model.in_service_view(set(model_keys(net)) - {t1})
    connections = [c for c in view.connections if c.ekey == t1]
    # No neutral; RE split into one copy per node (HV earth, LV exposed parts)
    assert all(c.kind == BODY for c in connections)
    assert {c.network for c in connections} == {f'RE:{t1}@1', f'RE:{t1}@2'}
    # Linked: the LV body is the neutral's bond, so it goes as well
    net.model.base_elements[t1].set_text_field_value('neutral_body', constants.NEUTRAL_BODY_LINKED)
    view = net.model.earth_model().in_service_view(set(model_keys(net)) - {t1})
    assert [(c.kind, c.gnode) for c in view.connections if c.ekey == t1] == [(BODY, 1)]


def model_keys(net):
    return net.model.base_elements.keys()


def test_electrode_entries_count_each_network_once():
    net, k = _with_re(earthing_system='TT', neutral_body=constants.NEUTRAL_BODY_SEPARATE,
                      rb_earth=constants.EARTH_ELECTRODE, rb_ohm=5)
    net.build()
    entries = net.model.earth_model().entries()
    assert entries[2] == [(k['T1'], 5), (k['T1'], 2)]  # RB (neutral), RE (exposed parts)
    assert entries[1] == [(k['G1'], 0), (k['T1'], 2)]


# Solving with earth networks

def test_node_earths_from_networks():
    # Bonded source 0 on S (RB 1) with a board electrode E (5) at the same
    # node; TT source 1 with RB 3 and its exposed parts on RE 2
    earth = ZoneEarth(frozenset({0, 1}), {'S': 1, 'E': 5, 'RB': 3, 'RE': 2},
                      ((0, 'S'), (0, 'E'), (1, 'RE')), ((0, 'S'), (1, 'RB')))
    electrodes, sources, unbonded = node_earths(earth)
    assert electrodes == {0: 5, 1: 2}
    assert sources[0] == pytest.approx(1/(1 + 1/5)) and sources[1] == 3
    assert unbonded == {1}


def test_per_node_earths_give_the_same_networks():
    branches = [(0, 1, Section(EARTH, Z_CC))]
    per_node = solve_zone([0, 1], branches, {0: 5, 1: 20}, {0: 3}, unbonded={0})
    networks = solve_zone([0, 1], branches, earth=zone_earth([0, 1], {0: 5, 1: 20}, {0: 3}, {0}))
    assert per_node == networks
    assert per_node[1] == pytest.approx(3 + 20)


def test_two_boards_sharing_one_electrode():
    """ADR 0047: a case the old inputs could not hold. Board 1 is fed by an
    earth-return line; board 2 has a metallic return to the TN source. With
    both boards' exposed parts on one network, the fault at board 1 returns
    through that network to board 2 and back metallically: no earth in the
    loop."""
    branches = [(0, 1, Section(EARTH, Z_CC)), (0, 2, Section(PHASE, Z_CC))]
    nodes = frozenset({0, 1, 2})
    apart = ZoneEarth(nodes, {'S': 1, 'A': 10, 'B': 10}, ((0, 'S'), (1, 'A'), (2, 'B')), ((0, 'S'),))
    shared = ZoneEarth(nodes, {'S': 1, 'X': 10}, ((0, 'S'), (1, 'X'), (2, 'X')), ((0, 'S'),))
    # Apart: RA of board 1 in series with RB, parallel to RA of board 2 (on the source by its PE)
    assert solve_zone(nodes, branches, earth=apart)[1] == pytest.approx(10 + 1/(1/1 + 1/10))
    assert solve_zone(nodes, branches, earth=shared)[1] == pytest.approx(0, abs=1e-9)

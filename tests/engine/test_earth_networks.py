"""Earth networks built from the earthing inputs (ADR 0047 phase 1)"""

import pytest

from gelectrical.core import constants
from gelectrical.model import project  # noqa: F401  (import order: model before elementmodel)
from gelectrical.model import zonesolver
from gelectrical.model.earthnetworks import BODY, NEUTRAL, build_earth_model, electrode_entries
from gelectrical.core.equipment import EARTH, PHASE, Section
from gelectrical.model.zonesolver import ZoneEarth, ZoneModel, node_earths, zone_earth

from gelectrical.model import earthingrules as er

from .test_earthing import V1_CODES, Net, new, radial, set_v1

Z_CC = complex(0.06, 0.04)


def _with_re(r_e=2, **values):
    """Radial network with T1's substation earth RE an electrode of ``r_e``"""
    net, k = radial(trafo_system='TN-S')
    trafo = net.model.base_elements[k['T1']]
    for key, value in values.items():
        if key not in V1_CODES:
            trafo.set_text_field_value(key, value)
    set_v1(net, trafo, re_earth=constants.EARTH_ELECTRODE, re_ohm=r_e,
           **{key: value for key, value in values.items() if key in V1_CODES})
    return net, k


def _uid(model, name):
    """uid of the network called ``name`` that has connections"""
    return next(uid for uid, network in model.networks.items() if network.name == name and model.members(uid))


# Building the networks

def test_networks_of_a_radial_network():
    net, k = _with_re()
    net.build(r_grid={2: 10})
    model = build_earth_model(net.model, 'TN-S')
    g1 = k['G1']
    re_t1, ra_b1 = _uid(model, 'RE T1'), _uid(model, 'RA B1')
    rb_g1 = _uid(model, 'RB G1')
    assert model.networks[rb_g1].r_earth == 0           # grid *Solid*: ideal earth
    assert model.networks[re_t1].r_earth == 2
    assert model.networks[ra_b1].r_earth == 10
    # The grid's neutral and the exposed parts at its node are on the
    # network the user named (ADR 0066 decision 1)
    assert {(c.kind, c.ekey) for c in model.members(rb_g1)} == {(NEUTRAL, g1), (BODY, g1)}
    # and count in the grid's own zone only (C20)
    assert all(c.local for c in model.members(rb_g1))
    # RE holds the HV earth, the LV neutral and the LV exposed parts (Linked)
    assert {(c.kind, c.gnode) for c in model.members(re_t1)} == {(BODY, 1), (NEUTRAL, 2), (BODY, 2)}


def test_three_winding_transformer_has_one_network_per_winding():
    net = Net()
    net.add(new('element_grid', ref='G1'), 1)
    t3 = net.add(new('element_transformer3w', ref='T3'), 1, 2, 3)
    net.build()
    model = build_earth_model(net.model, 'TN-S')
    nodes = {uid: {c.gnode for c in model.members(uid)} for uid in model.networks
             if any(c.ekey == t3 for c in model.members(uid))}
    # No RE at the HV node (C07); the MV and LV windings are apart
    assert all(1 not in gnodes for gnodes in nodes.values())
    assert {frozenset(g) for g in nodes.values()} >= {frozenset({2}), frozenset({3})}


# The networks as the analysis sees them

def test_shared_re_joins_the_hv_and_lv_zones():
    net, k = _with_re()
    net.build()
    model = zonesolver.analysis_earth_model(net.model, 'TN-S')
    zones = zonesolver.earth_zones(net.model, set(net.model.global_nodes))
    groups = zonesolver.zone_groups(model, zones)
    hv = next(i for i, zone in enumerate(zones) if 1 in zone.nodes)
    lv = next(i for i, zone in enumerate(zones) if 2 in zone.nodes)
    assert sorted(groups[hv]) == sorted([hv, lv])


@pytest.mark.parametrize('r_e, values', [(0, {}),  # ideal RE: the 0 V reference joins nothing
                                         (2, {'neutral_body': constants.NEUTRAL_BODY_SEPARATE})])  # TN Separate
def test_zones_not_joined(r_e, values):
    net, k = _with_re(r_e, **values)
    net.build()
    model = zonesolver.analysis_earth_model(net.model, 'TN-S')
    zones = zonesolver.earth_zones(net.model, set(net.model.global_nodes))
    groups = zonesolver.zone_groups(model, zones)
    assert all(len(members) == 1 for members in groups.values())


def _parallel_transformers(r_e=2):
    """Grid - T1 and T2 (TN-S, Linked, RE ``r_e``) between gnodes 1 and 2 - B1.
    Both transformers are on the network graph (backlog C23)."""
    net = Net()
    k = {'G1': net.add(new('element_grid', ref='G1'), 1)}
    for ref in ('T1', 'T2'):
        k[ref] = net.add(new('element_transformer', ref=ref, earthing_system='TN-S', re_earth=constants.EARTH_ELECTRODE,
                             re_ohm=r_e), 1, 2)
    k['B1'] = net.add(new('element_busbar', ref='B1'), 2)
    net.build()
    return net, k


def test_parallel_transformers_both_count():
    net, k = _parallel_transformers()
    # Both transformers are on the network graph (backlog C23)
    assert len([1 for _u, _v, d in net.model.graph.edges(data=True) if d['code'] == 'element_transformer']) == 2
    model = zonesolver.analysis_earth_model(net.model, 'TN-S')
    zones = zonesolver.earth_zones(net.model, set(net.model.global_nodes))
    lv = next(i for i, zone in enumerate(zones) if 2 in zone.nodes)
    assert sorted(zones[lv].sources[2]) == sorted([k['T1'], k['T2']])
    # Both neutrals on their RE: RE1 || RE2 at the LV node; both REs join the HV and LV zones
    groups = zonesolver.zone_groups(model, zones)
    earth = zonesolver.ReturnPathModel(net.model, 50, 100).zone_set().model(lv, 'min').earth
    _electrodes, sources, unbonded = node_earths(earth)
    assert sources[2] == pytest.approx(1) and not unbonded
    assert len(groups[lv]) == 2


def test_parallel_cables_both_carry_return_current():
    net, k = radial(trafo_system='TN-S')
    w2 = net.add(new('element_line_cable', ref='W2'), 3, 4)
    net.build()
    zones = zonesolver.earth_zones(net.model, set(net.model.global_nodes))
    zone = next(zone for zone in zones if 3 in zone.nodes)
    assert {ekey for _u, _w, ekey in zone.branches} >= {k['W1'], w2}


def test_element_out_of_service_drops_all_its_earthing():
    net, k = radial(trafo_system='TT')
    gen = new('element_generator', ref='GEN1', re_earth=constants.EARTH_ELECTRODE, re_ohm=4)
    g1 = net.add(gen, 2)
    net.build()
    assert any(c.ekey == g1 for c in zonesolver.analysis_earth_model(net.model, 'TN-S').connections)
    gen.set_text_field_value('in_service', False)
    assert not any(c.ekey == g1 for c in zonesolver.analysis_earth_model(net.model, 'TN-S').connections)
    assert all(g1 not in ekeys for ekeys in electrode_entries(zonesolver.analysis_earth_model(net.model, 'TN-S')).values())
    # Lines too: a cable out of service is no branch
    net.model.base_elements[k['W1']].set_text_field_value('in_service', False)
    assert all(k['W1'] not in {e for _u, _w, e in zone.branches}
               for zone in zonesolver.earth_zones(net.model, set(net.model.global_nodes)))


def test_electrode_entries_count_each_network_once():
    net, k = _with_re(earthing_system='TT', neutral_body=constants.NEUTRAL_BODY_SEPARATE,
                      rb_earth=constants.EARTH_ELECTRODE, rb_ohm=5)
    net.build()
    entries = build_earth_model(net.model, 'TN-S').entries()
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


def test_per_node_earths_give_one_network_each():
    earth = zone_earth([0, 1], {0: 5, 1: 20}, {0: 3}, {0})
    assert earth.networks == {'S:0': 3, 'E:0': 5, 'E:1': 20}
    assert set(earth.body) == {(0, 'E:0'), (1, 'E:1')} and earth.neutral == ((0, 'S:0'),)
    dz = ZoneModel([0, 1], [(0, 1, Section(EARTH, Z_CC))], earth).solve().dz
    assert dz[1] == pytest.approx(3 + 20)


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
    assert ZoneModel(nodes, branches, apart).solve().dz[1] == pytest.approx(10 + 1/(1/1 + 1/10))
    assert ZoneModel(nodes, branches, shared).solve().dz[1] == pytest.approx(0, abs=1e-9)


def test_changeover_switch_joins_the_terminal_of_its_position():
    net, k = radial(trafo_system='TN-S')
    co = new('element_co_switch', ref='K1')
    kc = net.add(co, 2, 5, 6)
    net.build()

    def branches():
        zones = zonesolver.earth_zones(net.model, set(net.model.global_nodes))
        return {(u, w) for zone in zones for u, w, ekey in zone.branches if ekey == kc}

    assert branches() == {(2, 5)}
    co.set_text_field_value('position', 2)
    assert branches() == {(2, 6)}


# LV return earth of a transformer (ADR 0066 decision 5)

def test_lv_return_earth_automatic_follows_the_system():
    """*Automatic* (the default, also for files without the field): TT with
    a separate neutral earth RB puts the LV protective conductors on RE, as
    before the field existed"""
    net, k = _with_re(earthing_system='TT', neutral_body=constants.NEUTRAL_BODY_SEPARATE,
                      rb_earth=constants.EARTH_ELECTRODE, rb_ohm=5)
    trafo = net.model.base_elements[k['T1']]
    assert trafo.fields['return_network']['value'] == constants.EARTH_NETWORK_NONE
    net.build()
    model = build_earth_model(net.model, 'TN-S')
    re_t1 = _uid(model, 'RE T1')
    assert {(c.kind, c.gnode) for c in model.members(re_t1)} == {(BODY, 1), (BODY, 2)}


def test_lv_return_earth_chosen_network():
    """A network chosen as *LV return earth* takes the LV protective
    conductors at the transformer node; the HV earth stays on RE"""
    from gelectrical.model import earthnetworks
    net, k = _with_re(earthing_system='TT', neutral_body=constants.NEUTRAL_BODY_SEPARATE,
                      rb_earth=constants.EARTH_ELECTRODE, rb_ohm=5)
    trafo = net.model.base_elements[k['T1']]
    pe = earthnetworks.add_network(net.networks, 'PE T1', 3)
    trafo.fields['return_network']['value'] = pe
    net.build()
    model = build_earth_model(net.model, 'TN-S')
    assert {(c.kind, c.gnode) for c in model.members(pe)} == {(BODY, 2)}
    assert {(c.kind, c.gnode) for c in model.members(_uid(model, 'RE T1'))} == {(BODY, 1)}
    # The project list offers it, with *Automatic* for the empty value
    earthnetworks.refresh_network_fields([trafo], net.networks)
    choices = trafo.fields['return_network']['selection_list']
    assert choices[constants.EARTH_NETWORK_NONE][0] == 'Automatic' and pe in choices

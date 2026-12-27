# SPDX-License-Identifier: GPL-3.0-or-later
"""The impedances of the sources of a zone, from pandapower's network without the
zone (ADR 0086 D3). ``test_zone_solver_opendss.py`` has the comparison of two
transformers on one grid with OpenDSS."""

import math

import numpy as np
import pytest

from gelectrical.core import constants
from gelectrical.model.powerengine.network import PowerNetwork
from gelectrical.model.powerengine.shortcircuit import FaultSettings, run_short_circuit, with_equivalent_grids
from gelectrical.model.powerengine.sourcenetwork import source_network
from gelectrical.model.studies.faults import EarthFaultStudy
from gelectrical.model.zonesolver import ReturnPathModel

from .test_earthing import Net, new, set_v1
from .test_zone_conductors import F, RHO, cable

SETTINGS = FaultSettings()
TRANSFORMER = dict(vk_percent=4, vkr_percent=1.2, vk0_percent=4, vkr0_percent=1.2, mag0_percent=100)


def two_sources(grid_mva=500, second='element_transformer', earthing_system='TN-S', **values):
    """Grid (1) - T1 250 kVA - 2, and T2 1000 kVA (or a generator) at 3; W1 of 30 m
    between them and W2 of 150 m from 2 to the board B1 (4) with an electrode.
    ``values``: other inputs of the second source"""
    net, k = Net(), {}
    k['G1'] = net.add(new('element_grid', ref='G1', s_sc_max_mva=grid_mva, s_sc_min_mva=0.8*grid_mva), 1)
    k['T1'] = net.add(new('element_transformer', ref='T1', sn_mva=0.25, earthing_system=earthing_system, **TRANSFORMER), 1, 2)
    if second == 'element_transformer':
        k['T2'] = net.add(new(second, ref='T2', earthing_system=earthing_system, **{**TRANSFORMER, **values}), 1, 3)
    else:
        k['T2'] = net.add(new(second, ref='G2', earthing_system=earthing_system, **values), 3)
    for ref, ends, km in (('W1', (2, 3), 0.03), ('W2', (2, 4), 0.15)):
        k[ref] = net.add(cable(ref=ref, conductor_cross_section=240, cpe_cross_section=120, length_km=km), *ends)
    k['B1'] = net.add(new('element_busbar', ref='B1'), 4)
    for ref in ('T1', 'T2'):
        set_v1(net, net.model.base_elements[k[ref]], re_earth=constants.EARTH_ELECTRODE, re_ohm=1)
    net.build(r_grid={4: 10})
    model = net.model
    model.node_mapping = {'%s:%d' % (ekey, terminal): node for ekey, nodes in model.gnode_element_mapping_inverted.items()
                          for terminal, node in enumerate(nodes)}
    return net, k, PowerNetwork(model, constants.POWER_MODEL_GROUNDFAULT)


def matrices(power_network, k, case='max', generators=()):
    return source_network(power_network, (2, 3), [k['W1'], k['W2']], case, SETTINGS, generators)


def impedance(s_mva, percent=4, r_percent=1.2, c=1.05):
    """Impedance (Ohm at 415 V) of a transformer with its factor K_T (IEC 60909-0 3.3.3)"""
    x = math.sqrt(percent**2 - r_percent**2)/100
    return 0.95*c/(1 + 0.6*x)*complex(r_percent/100, x)*0.415**2/s_mva


def test_two_transformers_on_one_grid_by_hand():
    _net, k, power_network = two_sources(20)
    # Rated and nominal voltage the same here, so that the ratio is 1
    power_network.net.trafo['vn_lv_kv'] = 0.415
    network = matrices(power_network, k)
    x = 1.1*0.415**2/20/math.sqrt(1 + 0.1**2)
    z_grid, z_1, z_2 = complex(0.1*x, x), impedance(0.25), impedance(1)
    # The grid is in all elements of Z1: both transformers have it in common. The
    # zero sequence current stays in the delta windings
    assert np.linalg.inv(network.y1) == pytest.approx(np.array([[z_grid + z_1, z_grid], [z_grid, z_grid + z_2]]), rel=1e-3)
    z_0 = np.linalg.inv(network.y0)
    assert np.diag(z_0) == pytest.approx([z_1, z_2], rel=1e-2)
    assert abs(z_0[0, 1]) < 1e-9
    assert network.y0_star == pytest.approx(network.y0)


@pytest.mark.parametrize('case', ['max', 'min'])
@pytest.mark.parametrize('grid_mva', [500, 5])
@pytest.mark.parametrize('second', ['element_transformer', 'element_generator'])
def test_the_loop_taken_off_is_that_of_pandapower(second, grid_mva, case):
    """The correction is the actual loop less pandapower's. With the source impedances
    from the reduced network the second one is exactly the loop of a normal run"""
    net, k, power_network = two_sources(grid_mva, second)
    return_path = ReturnPathModel(net.model, F, RHO)
    result = EarthFaultStudy(power_network, SETTINGS, return_path).run()
    zones = return_path.zone_set()
    index = next(i for i, zone in enumerate(zones.zones) if 4 in zone.nodes)
    model = zones.model(index, case)
    assert model.feeder.nodes == (2, 3)
    generators = {k['T2']} if second == 'element_generator' else ()
    run = run_short_circuit(power_network, '1ph', case, SETTINGS, net=with_equivalent_grids(power_network, generators, 6))
    reference = model._reference_loops(model.sources)
    for node in (2, 3, 4):
        assert reference[node] == pytest.approx((2*run[node].z1 + run[node].z0)/3, rel=1e-12)
        # So the fault current is that of the whole loop
        c = 1.05 if case == 'max' else 0.95
        ik1 = c*0.415/math.sqrt(3)/abs(model.faults('L1', 'PE').loop(node))
        assert (result.nodes[node].ik1_max if case == 'max' else result.nodes[node].ik1_min) == pytest.approx(ik1, rel=1e-9)


def test_impedance_between_neutral_point_and_earth():
    net, k, power_network = two_sources(neutral_earthing=constants.NEUTRAL_IMPEDANCE, rn_ohm=0.5, xn_ohm=0.2)
    network = matrices(power_network, k)
    z_0, z_star = np.linalg.inv(network.y0), np.linalg.inv(network.y0_star)
    ratio = (0.415/0.433)**2
    assert z_0[0, 0] == pytest.approx(z_star[0, 0])
    assert z_0[1, 1] - z_star[1, 1] in (pytest.approx(3*(0.5 + 0.2j), rel=0.02), pytest.approx(3*(0.5 + 0.2j)*ratio, rel=0.02))
    # One source node with such an impedance needs the matrix too
    return_path = ReturnPathModel(net.model, F, RHO)
    assert [nodes for nodes, _cut in return_path.source_networks_needed({1: 11, 2: 0.4, 3: 0.4, 4: 0.4})] == [[2, 3]]


def test_transformer_without_supply_on_the_hv_side():
    """T2 on a dead HV busbar feeds nothing, but its delta winding still carries zero
    sequence current"""
    net, k, _power_network = two_sources()
    net.model.gnode_element_mapping_inverted[k['T2']] = [5, 3]
    net.model.global_nodes.add(5)
    net.model.node_mapping['%s:0' % (k['T2'],)] = 5
    network = matrices(PowerNetwork(net.model, constants.POWER_MODEL_GROUNDFAULT), k)
    assert abs(network.y1[1, 1]) < 1e-6*abs(network.y1[0, 0])
    assert abs(network.y0[1, 1]) > 2*abs(network.y0[0, 0])


def test_the_network_itself_does_not_change():
    _net, k, power_network = two_sources()
    before = {name: power_network.net[name].copy() for name in ('line', 'bus', 'trafo')}
    matrices(power_network, k)
    for name, table in before.items():
        assert table.equals(power_network.net[name])

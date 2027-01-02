# SPDX-License-Identifier: GPL-3.0-or-later
"""The impedances of the sources of a zone, from pandapower's network without the
zone (ADR 0086 D3). ``test_zone_solver_opendss.py`` has the comparison of two
transformers on one grid with OpenDSS."""

import math
from types import SimpleNamespace

import numpy as np
import pandapower as pp
import pytest

from gelectrical.core import constants
from gelectrical.model.powerengine import sourcenetwork
from gelectrical.model.powerengine.network import PowerNetwork
from gelectrical.model.powerengine.shortcircuit import FaultSettings, run_short_circuit, with_equivalent_grids
from gelectrical.model.powerengine.sourcenetwork import source_network
from gelectrical.model.studies.faults import EarthFaultStudy
from gelectrical.model.studies.generatorfaults import generator_faults
from gelectrical.model.zonesolver import ReturnPathModel
from gelectrical.persistence import migrations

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
        set_v1(net, net.model.base_elements[k[ref]], re_earth=migrations.EARTH_ELECTRODE, re_ohm=1)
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
    # Beside a grid, a generator without its lowest current does not count in the smallest fault
    sources = generator_faults(power_network)
    run = run_short_circuit(power_network, '1ph', case, SETTINGS, net=with_equivalent_grids(
        power_network, generators, 6, currents=sources.currents[case], x2=sources.x2[case]))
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


# (grid MVA, second source, vector group, case, then for Y1, Y0 and Y0 without the
# impedance in the neutral point the elements 11, 12 and 22 in 1/Ohm). Taken once from
# pandapower's own admittance matrices, which the engine used before
PANDAPOWER_MATRICES = [
    (0.5, 'element_transformer', 'Dyn', 'max',
     (8.213935038489-26.18266870789j, -8.164993847764+25.70694595224j, 8.360758610662-27.60983697482j),
     (10.25518350043-32.60940519595j, 0, 0.5722627854085-0.2312285019112j),
     (10.25518350043-32.60940519595j, 0, 41.02073400172-130.4376207838j)),
    (50000, 'element_transformer', 'Dyn', 'min',
     (9.998047914764-31.79529551126j, -0.0101551452883+0.01817383943171j, 39.96172622319-127.1266605267j),
     (10.00058670109-31.79983897112j, 0, 0.5722004777284-0.2312623800918j),
     (10.00058670109-31.79983897112j, 0, 40.00234680435-127.1993558845j)),
    (500, 'element_transformer', 'YNyn', 'max',
     (10.04051123772-32.21296247146j, -0.8586890508478+1.585770897946j, 37.58597779833-124.094537192j),
     (10.04077063114-32.21111691153j, -0.948486623318+1.146961538679j, 50.28834522399-94.76782238743j),
     (10.04075064459-32.21728611384j, -0.8577349283148+1.581799288731j, 37.58979779342-124.1237465891j)),
    (500, 'element_transformer', 'YNyn', 'min',
     (9.77079014051-31.37409540506j, -0.9191862423043+1.702974264231j, 36.32560183513-120.3874588275j),
     (9.771136747096-31.37139862206j, -1.016295892929+1.244010612584j, 48.53081696979-92.72677358868j),
     (9.771061361206-31.37854314581j, -0.9181049535604+1.698505977759j, 36.32993058414-120.4186546499j)),
    (500, 'element_transformer', 'Yzn', 'max',
     (10.04051123772-32.21296247146j, -0.8586890508478+1.585770897946j, 37.58597779833-124.094537192j),
     (0.000996722851456-0.3817240461134j, 0, 0.4450109199219-0.4266638324532j),
     (0.000996722851456-0.3817240461134j, 0, 0.003986891405824-1.526896184454j)),
    (5, 'element_generator', 'Dyn', 'max',
     (2.618029869901-14.01441348477j, 0, 7.246850344838-48.31311486347j),
     (10.25518350043-32.60940519595j, 0, 0.572477006223-0.2322098508417j),
     (10.25518350043-32.60940519595j, 0, 0-118.5602997187j)),
    (5, 'element_generator', 'Dyn', 'min',
     (2.335560311789-12.86391201993j, 0, 7.246850344838-48.31311486347j),
     (10.00058670109-31.79983897112j, 0, 0.572477006223-0.2322098508417j),
     (10.00058670109-31.79983897112j, 0, 0-118.5602997187j)),
]


@pytest.mark.parametrize('grid_mva, second, vector_group, case, y1, y0, y0_star', PANDAPOWER_MATRICES)
def test_the_matrices_are_those_of_pandapower(grid_mva, second, vector_group, case, y1, y0, y0_star):
    _net, k, power_network = two_sources(grid_mva, second, neutral_earthing=constants.NEUTRAL_IMPEDANCE, rn_ohm=0.5, xn_ohm=0.2)
    power_network.net.trafo['vector_group'] = vector_group
    network = matrices(power_network, k, case, {k['T2']} if second == 'element_generator' else ())
    for found, (y_11, y_12, y_22) in ((network.y1, y1), (network.y0, y0), (network.y0_star, y0_star)):
        assert found == pytest.approx(np.array([[y_11, y_12], [y_12, y_22]]), rel=1e-10, abs=1e-10)


def transformers_on_one_grid(sizes, grid_mva):
    """The parts of a :class:`PowerNetwork` that :func:`source_network` reads: a grid at
    11 kV and Dyn transformers of ``sizes`` (MVA) on it, each with an LV bus of its own"""
    net = pp.create_empty_network()
    hv_bus = pp.create_bus(net, vn_kv=11)
    pp.create_ext_grid(net, hv_bus, s_sc_max_mva=grid_mva, s_sc_min_mva=grid_mva, rx_max=0.1, rx_min=0.1,
                       x0x_max=1, x0x_min=1, r0x0_max=0.1, r0x0_min=0.1)
    buses = []
    for sn_mva in sizes:
        buses.append(pp.create_bus(net, vn_kv=0.415))
        pp.create_transformer_from_parameters(
            net, hv_bus, buses[-1], sn_mva=sn_mva, vn_hv_kv=11, vn_lv_kv=0.415, vk_percent=4, vkr_percent=1.2,
            pfe_kw=0, i0_percent=0, vector_group='Dyn', vk0_percent=4, vkr0_percent=1.2, mag0_percent=100,
            mag0_rx=0, si0_hv_partial=0.9)
    return SimpleNamespace(net=net, buses={bus: bus for bus in buses}, rows={}, ekeys={}, equipment={}), buses


@pytest.mark.parametrize('case, c_grid', [('max', 1.1), ('min', 1.0)])
@pytest.mark.parametrize('grid_mva', [0.5, 50000])
@pytest.mark.parametrize('sizes', [(1,), (1, 1), (0.05, 1, 50), (0.05, 0.25, 1, 1, 50)])
def test_one_to_five_transformers_by_hand(sizes, grid_mva, case, c_grid):
    power_network, buses = transformers_on_one_grid(sizes, grid_mva)
    network = source_network(power_network, buses, (), case, SETTINGS)
    # The impedance of the grid is common to all, that of each transformer is its own
    x = c_grid*0.415**2/grid_mva/math.sqrt(1 + 0.1**2)
    y_transformers = np.array([1/impedance(s) for s in sizes])
    if case == 'min':
        y_transformers *= impedance(1)/(complex(1.2, math.sqrt(4**2 - 1.2**2))/100*0.415**2)  # without K_T
    # The same in admittances: Y = diag(y) - y*yT / (1/z_grid + sum of y)
    y_grid = 1/complex(0.1*x, x)
    y1 = np.diag(y_transformers) - np.outer(y_transformers, y_transformers)/(y_grid + y_transformers.sum())
    assert network.y1 == pytest.approx(y1, rel=1e-9)
    # Seen from the LV side the delta windings keep the zero sequence apart
    assert network.y0 - np.diag(np.diag(network.y0)) == pytest.approx(0, abs=1e-9)


def test_sources_without_a_connection_between_them():
    power_network, buses = transformers_on_one_grid((1, 0.25), 500)
    net = power_network.net
    second_grid = pp.create_bus(net, vn_kv=11)
    pp.create_ext_grid(net, second_grid, s_sc_max_mva=5, s_sc_min_mva=5, rx_max=0.1, rx_min=0.1,
                       x0x_max=1, x0x_min=1, r0x0_max=0.1, r0x0_min=0.1)
    net.trafo.loc[1, 'hv_bus'] = second_grid
    network = source_network(power_network, buses, (), 'max', SETTINGS)
    for found, sn_mva, grid_mva in zip(np.diag(network.y1), (1, 0.25), (500, 5)):
        x = 1.1*0.415**2/grid_mva/math.sqrt(1 + 0.1**2)
        assert found == pytest.approx(1/(complex(0.1*x, x) + impedance(sn_mva)), rel=1e-9)
    assert abs(network.y1[0, 1]) < 1e-10
    assert abs(network.y0[0, 1]) < 1e-10


@pytest.mark.parametrize('test_mva', [0.1, 1000])
def test_the_size_of_the_test_lines_does_not_matter(monkeypatch, test_mva):
    _net, k, power_network = two_sources()
    usual = matrices(power_network, k)
    monkeypatch.setattr(sourcenetwork, 'TEST_MVA', test_mva)
    other = matrices(power_network, k)
    assert other.y1 == pytest.approx(usual.y1, rel=1e-9)
    assert other.y0 == pytest.approx(usual.y0, rel=1e-9, abs=1e-9)


def test_the_network_itself_does_not_change():
    _net, k, power_network = two_sources()
    before = {name: power_network.net[name].copy() for name in ('line', 'bus', 'trafo')}
    matrices(power_network, k)
    for name, table in before.items():
        assert table.equals(power_network.net[name])

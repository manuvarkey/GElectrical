# SPDX-License-Identifier: GPL-3.0-or-later
"""The fault between phase and neutral (ADR 0086 D3), against IEC 60909 by hand.

The equations are compared with OpenDSS in ``test_zone_solver_opendss.py``."""

import math

import pytest

from gelectrical.core import constants
from gelectrical.model import project  # noqa: F401  (import order: model before elementmodel)
from gelectrical.model.powerengine.network import PowerNetwork
from gelectrical.model.powerengine.shortcircuit import FaultSettings
from gelectrical.model.studies.faults import EarthFaultStudy, SymmetricalFaultStudy
from gelectrical.model.zonesolver import ReturnPathModel
from gelectrical.persistence import migrations

from .test_earthing import Net, new, set_v1
from .test_zone_conductors import F, RHO, cable

U_N, C = 415, {'max': 1.05, 'min': 0.95}   # tolerance +/- 6 % of the project settings
TRANSFORMER = dict(sn_mva=1, vn_lv_kv=0.415, vk_percent=5, vkr_percent=1, vk0_percent=5, vkr0_percent=1, mag0_percent=100)


def feeder(system='TN-S', grid_mva=(500, 400), re_ohm=0, electrode=0, transformer=None, **line):
    """Grid (1) - T1 of 1 MVA - 2 - W1 - busbar B1 (4). Results of both studies and W1"""
    net = Net()
    net.add(new('element_grid', ref='G1', s_sc_max_mva=grid_mva[0], s_sc_min_mva=grid_mva[1]), 1)
    t1 = net.add(new('element_transformer', ref='T1', earthing_system=system, **{**TRANSFORMER, **(transformer or {})}), 1, 2)
    w1 = net.add(cable(ref='W1', **line), 2, 4)
    net.add(new('element_busbar', ref='B1'), 4)
    if re_ohm:
        set_v1(net, net.model.base_elements[t1], re_earth=migrations.EARTH_ELECTRODE, re_ohm=re_ohm)
    net.build(r_grid={4: electrode} if electrode else None)
    return *studies(net, system), net.model.base_elements[w1]


def studies(net, system='TN-S'):
    """Results of the line to earth and the three phase run"""
    model = net.model
    model.node_mapping = {'%s:%d' % (ekey, terminal): node for ekey, nodes in model.gnode_element_mapping_inverted.items()
                          for terminal, node in enumerate(nodes)}
    faults = EarthFaultStudy(PowerNetwork(model, constants.POWER_MODEL_GROUNDFAULT), FaultSettings(),
                             ReturnPathModel(model, F, RHO, system)).run()
    symmetrical = SymmetricalFaultStudy(PowerNetwork(model, constants.POWER_MODEL_LINEFAULT), FaultSettings()).run()
    return faults, symmetrical


def source(case, s_mva):
    """``(Z1, Z0)`` at the transformer by IEC 60909-0: the grid (4.2) at 415 V in the
    positive sequence only, and the transformer with its factor K_T (6.3.3)"""
    # 11 kV grid with c = 1.1 or 1.0 and R/X = 0.1
    grid = new('element_grid')
    rx = grid.fields['rx_%s' % case]['value']
    x = {'max': 1.1, 'min': 1.0}[case]*U_N**2/(s_mva*1e6)/math.sqrt(1 + rx**2)
    x_t = math.sqrt(0.05**2 - 0.01**2)
    # pandapower uses K_T for the largest currents only
    k_t = 0.95*1.05/(1 + 0.6*x_t) if case == 'max' else 1
    z_t = k_t*complex(0.01, x_t)*U_N**2/1e6
    return complex(rx*x, x) + z_t, z_t


def ik(case, z1, z0):
    return C[case]*U_N*math.sqrt(3)/abs(2*z1 + z0)/1000


@pytest.mark.parametrize('system', ['TN-S', 'TT'])
def test_radial_network_by_hand(system):
    """One source: L-N at the transformer and at the end of the cable. TT has the
    same values, as the earth has no part in this fault"""
    earths = dict(re_ohm=2, electrode=30) if system == 'TT' else {}
    faults, _symmetrical, line = feeder(system, cpe='None' if system == 'TT' else 'As an additional core\nin cable/ conduit', **earths)
    for case, s_mva in (('max', 500), ('min', 400)):
        z1, z0 = source(case, s_mva)
        w1 = line.return_path_section(F, RHO, case)
        # Loop of phase and neutral of the cable
        z_line = w1.z_cc - 2*w1.z_cn + w1.z_nn
        for node, z in ((2, 0), (4, z_line)):
            fault = faults.neutral[node]
            value = fault.ik_max if case == 'max' else fault.ik_min
            assert value == pytest.approx(ik(case, z1, z0 + 3*z), rel=2e-3), (node, case)
    if system == 'TT':
        assert faults.nodes[4].ik1_max < 0.01 < faults.neutral[4].ik_max
    else:
        assert faults.nodes[2].ik1_max == pytest.approx(faults.neutral[2].ik_max, rel=1e-9)


@pytest.mark.parametrize('system', ['TN-S', 'TT'])
def test_larger_than_the_three_phase_fault_close_to_a_dyn_transformer(system):
    """The grid is in Z1 but not in Z0: Ik1/Ik3 = 3 Z1/(2 Z1 + Z0)"""
    faults, symmetrical, _line = feeder(system, grid_mva=(100, 80), re_ohm=2 if system == 'TT' else 0)
    z1, z0 = source('max', 100)
    ratio = faults.neutral[2].ik_max/symmetrical.nodes[2].ik3_max
    assert ratio == pytest.approx(abs(3*z1/(2*z1 + z0)), rel=2e-3)
    assert ratio > 1.05


def test_reduced_neutral():
    full, half = (feeder(neutral_xsec=xsec) for xsec in (1, 0.5))
    # The earth fault does not see the neutral. The other loop grows with it
    assert half[0].nodes[4].ik1_max == pytest.approx(full[0].nodes[4].ik1_max, rel=1e-9)
    z1, z0 = source('min', 400)
    w1 = half[2].return_path_section(F, RHO, 'min')
    assert half[0].neutral[4].ik_min == pytest.approx(ik('min', z1, z0 + 3*(w1.z_cc - 2*w1.z_cn + w1.z_nn)), rel=2e-3)
    assert half[0].neutral[4].ik_min < 0.8*full[0].neutral[4].ik_min


def test_it_system():
    """Only with *Neutral distributed*. The same values as in TN"""
    tn = feeder()[0]
    assert feeder('IT', transformer=dict(neutral_earthing=constants.NEUTRAL_ISOLATED, neutral_distributed=False))[0].neutral == {}
    it = feeder('IT', transformer=dict(neutral_earthing=constants.NEUTRAL_ISOLATED, neutral_distributed=True))[0]
    assert it.nodes[4].ik1_max == 0
    assert [it.neutral[4].ik_max, it.neutral[4].ik_min] == pytest.approx([tn.neutral[4].ik_max, tn.neutral[4].ik_min], rel=1e-6)


def test_nodes_without_a_neutral():
    # Not above 1 kV, and not after a line without a neutral
    assert set(feeder()[0].neutral) == {2, 4}
    assert set(feeder(neutral_xsec=0)[0].neutral) == {2}


@pytest.mark.parametrize('distance_mm, cpe, known', [(0, 'Separate', False), (30, 'Separate', True), (0, 'Neutral (PEN)', True)])
def test_lines_between_two_sources_need_the_return_conductor_distance(distance_mm, cpe, known):
    """N and PE both join the two star points. How they share the current depends on
    the distance D of the line. A PEN is one conductor, so nothing is shared"""
    net = Net()
    net.add(new('element_grid', ref='G1'), 1)
    for ref, node, s_mva in (('T1', 2, 0.25), ('T2', 3, 1)):
        net.add(new('element_transformer', ref=ref, earthing_system='TN-S', **{**TRANSFORMER, 'sn_mva': s_mva}), 1, node)
    for ref, ends in (('W1', (2, 4)), ('W2', (4, 3))):
        net.add(new('element_line', ref=ref, r_ohm_per_km=0.2, x_ohm_per_km=0.08, r0n_ohm_per_km=0.8, x0n_ohm_per_km=0.3,
                    r0g_ohm_per_km=0.8, x0g_ohm_per_km=0.3, cpe=cpe, return_distance_mm=distance_mm), *ends)
    net.build()
    faults, _symmetrical = studies(net)
    assert (faults.nodes[4].ik1_max is not None) == known
    assert (faults.neutral[4].ik_max is not None) == known


def test_neutral_that_is_not_known():
    """Z0n not above Z1: no value after the line, never an assumed one"""
    net = Net()
    net.add(new('element_grid', ref='G1'), 1)
    net.add(new('element_transformer', ref='T1', earthing_system='TN-S'), 1, 2)
    net.add(new('element_line', ref='W1', r0n_ohm_per_km=0.01, x0n_ohm_per_km=0.01, r_ohm_per_km=0.2, x_ohm_per_km=0.08), 2, 4)
    net.add(new('element_busbar', ref='B1'), 4)
    net.build()
    voltages = {1: 11, 2: 0.415, 4: 0.415}
    corrections = ReturnPathModel(net.model, F, RHO, 'TN-S').neutral_corrections(voltages)
    assert corrections[4] == {'max': None, 'min': None}
    assert abs(corrections[2]['max']) < 1e-9 and 1 not in corrections

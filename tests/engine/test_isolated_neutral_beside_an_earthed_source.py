# SPDX-License-Identifier: GPL-3.0-or-later
"""A transformer or grid with an isolated neutral beside an earthed source feeds an earth fault through its positive
and negative sequence only (C101). Checked by hand with the sequence networks."""

import math

import pytest

from gelectrical.model.project import ProjectModel  # noqa: F401 (import order of the engine)
from gelectrical.elementmodel import transformer
from gelectrical.model import earthnetworks

from .test_circuit_phases import make, network
from .test_no_fault_current_without_supply import analyse, building, cable, grid

C_LV, C_HV = 1.05, 1.1      # voltage factors of the largest fault (IEC 60909-0 Table 1, 6 %)


def earthed_network(*parts, re_ohm=1.0):
    """The largest and smallest L-G current (kA) at each node. ``parts`` as for :func:`network`; all sources are on one
    earth network"""
    networks = {}
    uid = earthnetworks.add_network(networks, 'RE', re_ohm)
    for element, *_nodes in parts:
        for code in ('neutral_network', 'body_network'):
            if code in element.fields:
                element.fields[code]['value'] = uid
    net = network(*parts)
    net.project.earth_networks = networks
    context, _rules = analyse(net)
    return {gnode: (fault.ik1_max, fault.ik1_min) for gnode, fault in context.results.earth_faults.nodes.items()}


def supply(**values):
    return grid(**{'ref': 'G1', 'vn_kv': 11, 's_sc_max_mva': 500, 's_sc_min_mva': 300, 'rx_max': 0.1, **values})


def unit(ref, neutral, group='Dyn'):
    return make(transformer.Transformer, ref=ref, sn_mva=1, vn_hv_kv=11, vn_lv_kv=0.415, vn_lv_sys_kv=0.415, vk_percent=6,
                vkr_percent=1, vk0_percent=5.5, vkr0_percent=1, mag0_percent=100, mag0_rx=0, si0_hv_partial=0.5,
                neutral_earthing=neutral, vector_group=group)


def transformer_impedances():
    """``(Z1, Z0)`` (Ohm at 415 V) of :func:`unit` as Dyn, with K_T = 0.95 c/(1 + 0.6 xT) (IEC 60909-0 eq. 12a). The
    delta is a short circuit in the zero sequence, so Z0 is the zero-sequence short-circuit impedance"""
    base = 0.415**2/1
    x_1, x_0 = math.sqrt(0.06**2 - 0.01**2), math.sqrt(0.055**2 - 0.01**2)
    k_t = 0.95*C_LV/(1 + 0.6*x_1)
    z_1, z_0 = k_t*complex(0.01, x_1), k_t*complex(0.01, x_0)
    return z_1*base, z_0*base


def grid_impedance():
    """Z1 of :func:`supply`, at 415 V"""
    z = C_HV*0.415**2/500
    x = z/math.sqrt(1 + 0.1**2)
    return complex(0.1*x, x)


def current(z_1, z_0):
    return math.sqrt(3)*C_LV*0.415/abs(2*z_1 + z_0)


@pytest.mark.parametrize('neutrals, earthed', [(('Solid', 'Solid'), 2), (('Solid', 'Isolated'), 1), (('Isolated', 'Solid'), 1)])
def test_two_transformers_on_one_busbar(neutrals, earthed):
    found = earthed_network((supply(), 1), *((unit('T%d' % i, neutral), 1, 2) for i, neutral in enumerate(neutrals)), (building('X1'), 2))
    z_1, z_0 = transformer_impedances()
    # Both transformers are in the positive and negative sequence. Before the correction both were in the zero
    # sequence too: 49.4 kA in place of 38.1 kA
    assert found[2][0] == pytest.approx(current(grid_impedance() + z_1/2, z_0/earthed), rel=1e-4)


def test_two_transformers_with_a_line_between():
    """The zone has two source nodes, so the return path model reads the impedances of the sources as well"""
    line = cable('W1', length_km=0.05)
    found = earthed_network((supply(), 1), (unit('T1', 'Solid'), 1, 2), (unit('T2', 'Isolated'), 1, 3), (line, 2, 3), (building('X1'), 2))
    z_t, z_0 = transformer_impedances()
    r_20 = line.sc_resistances()['r']*0.05
    z_line = complex(r_20, line.fields['x_ohm_per_km']['value']*0.05)
    # At the busbar of T1: T1 in parallel with T2 and the line, behind the grid. The zero sequence is that of T1 alone
    z_1 = grid_impedance() + z_t*(z_t + z_line)/(2*z_t + z_line)
    assert found[2][0] == pytest.approx(current(z_1, z_0), rel=1e-4)


@pytest.mark.parametrize('group', ['Dyn', 'Yyn', 'Yzn', 'YNyn'])
@pytest.mark.parametrize('case', [0, 1])
def test_the_zero_sequence_is_that_of_the_earthed_transformer(group, case):
    """3 E/I = 2 Z1 + Z0. With T2 isolated, Z0 is that of T1 alone, and 2 Z1 is that of two transformers"""
    def fault(*neutrals):
        parts = [(unit('T%d' % i, neutral, group), 1, 2) for i, neutral in enumerate(neutrals)]
        return earthed_network((supply(), 1), *parts, (building('X1'), 2))[2][case]
    both, one, alone = fault('Solid', 'Solid'), fault('Solid', 'Isolated'), fault('Solid')
    # T2 lowers Z1 only, so the current lies between the two others
    assert alone < one < both


def test_a_grid_with_an_isolated_neutral():
    """Two equal grids on one busbar, X0 = X1 and R0 = R1. One earthed: Z1/2 and Z0. Both: Z1/2 and Z0/2.
    The fault returns through the earth electrode here, which is left out with a resistance of almost 0"""
    values = dict(vn_kv=0.415, s_sc_max_mva=10, s_sc_min_mva=8, x0x_max=1, x0x_min=1, r0x0_max=0.1, r0x0_min=0.1, rx_min=0.1)
    both = earthed_network((supply(**values), 1), (supply(ref='G2', **values), 1), (building('X1'), 1), re_ohm=1e-9)[1]
    one = earthed_network((supply(**values), 1), (supply(ref='G2', neutral_earthing='Isolated', **values), 1), (building('X1'), 1), re_ohm=1e-9)[1]
    # 2/2 + 1/2 = 3/2 before, 2/2 + 1 = 2 now
    assert [i/k for i, k in zip(one, both)] == pytest.approx([0.75, 0.75], rel=1e-5)


def test_only_isolated_neutrals_have_no_earth_fault():
    found = earthed_network((supply(), 1), (unit('T1', 'Isolated'), 1, 2), (unit('T2', 'Isolated'), 1, 2), (building('X1'), 2))
    assert found[2] == (0, 0)

#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
# sourcenetwork
#
#  Copyright 2026 Manu Varkey <manuvarkey@gmail.com>
#
#  This program is free software; you can redistribute it and/or modify
#  it under the terms of the GNU General Public License as published by
#  the Free Software Foundation; either version 3 of the License, or
#  (at your option) any later version.
#
#  This program is distributed in the hope that it will be useful,
#  but WITHOUT ANY WARRANTY; without even the implied warranty of
#  MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#  GNU General Public License for more details.
#
#  You should have received a copy of the GNU General Public License
#  along with this program; if not, write to the Free Software
#  Foundation, Inc., 51 Franklin Street, Fifth Floor, Boston,
#  MA 02110-1301, USA.
#

"""What feeds a zone, as pandapower has it (ADR 0086 D3).

Two transformers on one busbar have the grid behind them in common, so they are
not two sources with an impedance each. :func:`source_network` takes the zone out
of pandapower's network and measures all that is left from the source nodes of the
zone. That is exact, for any number of sources and any network between them.

``calc_sc`` gives the impedance to earth at a node, but not the one between two
nodes: the voltage at node k for a current of 1 A into node i. A test line with a
known impedance from i to k shows it, as the fault at its midpoint m is also
calculated. With half the line, z, on each side:

* 1 A into m sends 1/2 A to each end and any current that goes round through the
  line, which does not change the mean. So the voltage at m is the mean of the
  voltages at i and k, plus z/2.
* 1 A into m acts on the rest of the network as 1/2 A into i and 1/2 A into k,
  so the voltage at i is (Zii + Zik)/2 and the one at k is (Zik + Zkk)/2.
* Together Zmm = z/2 + (Zii + 2*Zik + Zkk)/4, which gives Zik from three
  impedances that ``calc_sc`` has worked out.

The impedances hold the test lines too. Their admittances are known and are taken
off at the end. One run gives both sequences, with the correction factors of
IEC 60909 that any other run uses."""

import copy
from itertools import combinations

import numpy as np
import pandapower as pp
import pandapower.shortcircuit as sc

from ...core.equipment import SourceNetwork
from .shortcircuit import with_equivalent_grids

# Size (MVA) of the test grid and of each half of a test line. The result does not
# depend on it. About the size of a source keeps the rounding errors small
TEST_MVA = 10


def source_network(power_network, nodes, cut, case, settings, generators=(), currents=None, x2=(),
                   open_neutrals=()):
    """:class:`SourceNetwork` of the source ``nodes`` of a zone for the 'max' or 'min'
    ``case`` of the line to earth fault.

    ``cut`` are the keys of the lines and switching devices of the zone, which are
    taken away. ``generators`` are the keys of the generators that take part with
    their own X0, ``currents`` are those of the generators whose current is not that of the
    start of the fault, ``x2`` the keys of those with their X2, and ``open_neutrals`` those of the sources
    without a zero sequence (:func:`with_equivalent_grids`)."""
    matrices = []
    for neutral_impedances in (True, False):
        # Step 1: a copy of the network without the zone
        net = with_equivalent_grids(power_network, generators, settings.lv_tol_percent, neutral_impedances, currents, x2,
                                    open_neutrals)
        if net is power_network.net:
            net = copy.deepcopy(net)
        for ekey in cut:
            for table, row in power_network.rows.get(ekey, ()):
                if table in ('line', 'switch'):
                    net[table].at[row, 'in_service' if table == 'line' else 'closed'] = False
        if not neutral_impedances:
            for column in ('xn_ohm', 'rn_ohm'):
                if column in net.trafo.columns:
                    net.trafo[column] = 0.0
        # Step 2: its admittance matrices between the source nodes
        matrices.append(_measured_admittances(net, [power_network.buses[node] for node in nodes], case, settings))
    (y1, y0), (_y1, y0_star) = matrices
    return SourceNetwork(nodes=tuple(nodes), y1=y1, y0=y0, y0_star=y0_star)


def _measured_admittances(net, buses, case, settings):
    """``(Y1, Y0)`` in 1/Ohm between ``buses`` of ``net``, which gets the test grid and
    the test lines"""
    # Step 1: a test grid on a bus of its own, so that there is a supply and a way
    # to earth also where nothing else feeds. All source nodes of a zone have the
    # same nominal voltage
    vn_kv = net.bus.at[buses[0], 'vn_kv']
    grid_bus = pp.create_bus(net, vn_kv=vn_kv)
    pp.create_ext_grid(net, grid_bus, s_sc_max_mva=TEST_MVA, s_sc_min_mva=TEST_MVA, rx_max=1, rx_min=1,
                       x0x_max=1, x0x_min=1, r0x0_max=1, r0x0_min=1)

    # Step 2: a test line between any two of these buses, in two halves of z_half. At
    # 20 degrees pandapower does not change its resistance in the minimum case
    ends = [*buses, grid_bus]
    r = x = vn_kv**2/TEST_MVA
    z_half = complex(r, x)
    middles = {}
    for i, k in combinations(range(len(ends)), 2):
        middles[i, k] = pp.create_bus(net, vn_kv=vn_kv)
        for end in (ends[i], ends[k]):
            pp.create_line_from_parameters(net, end, middles[i, k], length_km=1, r_ohm_per_km=r, x_ohm_per_km=x,
                                           c_nf_per_km=0, r0_ohm_per_km=r, x0_ohm_per_km=x, c0_nf_per_km=0,
                                           max_i_ka=1, endtemp_degree=20)

    # Step 3: the impedances to earth at the ends and the midpoints
    sc.calc_sc(net, bus=[*ends, *middles.values()], fault='1ph', case=case, lv_tol_percent=settings.lv_tol_percent)
    res = net.res_bus_sc
    return [_admittances(res[r_column] + 1j*res[x_column], ends, middles, z_half)
            for r_column, x_column in (('rk_ohm', 'xk_ohm'), ('rk0_ohm', 'xk0_ohm'))]


def _admittances(z_bus, ends, middles, z_half):
    """The admittance matrix (1/Ohm) of one sequence between the source nodes, from the
    impedances ``z_bus`` (Ohm) to earth. ``ends`` are the buses of the source nodes and,
    last, of the test grid. ``middles`` is ``{(i, k): bus}``, the midpoints of the lines
    between them."""
    # Step 1: the impedances between the nodes, Zik = 2*Zmm - z - (Zii + Zkk)/2
    z = np.diag(z_bus[ends].to_numpy())
    for (i, k), middle in middles.items():
        z[i, k] = z[k, i] = 2*z_bus[middle] - z_half - (z[i, i] + z[k, k])/2
    # Step 2: the inverse is the admittance matrix, test lines included. Take them off
    y = np.linalg.inv(z)
    for i, k in middles:
        y_line = 1/(2*z_half)
        y[i, i] -= y_line
        y[k, k] -= y_line
        y[i, k] += y_line
        y[k, i] += y_line
    # Step 3: without the row and column of the test grid nothing of it is left
    return y[:-1, :-1]

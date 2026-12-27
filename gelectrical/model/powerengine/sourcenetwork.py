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
of pandapower's network and reduces all that is left to the source nodes of the
zone. That is exact, for any number of sources and any network between them.

pandapower keeps the matrices of a short circuit run to itself, so its own steps
are used here to build them (``calc_sc._calc_sc_1ph`` of the pinned version). They
hold the correction factors of IEC 60909 that a run uses. The tests compare the
result with the impedances of a normal run."""

import copy

import numpy as np
import pandapower as pp
from pandapower.auxiliary import _add_auxiliary_elements, _add_ppc_options, _add_sc_options, _clean_up, \
    _select_is_elements_numba
from pandapower.pd2ppc_zero import _pd2ppc_zero
from pandapower.pypower.idx_brch_sc import K_ST
from pandapower.results import init_results
from pandapower.shortcircuit.impedance import _calc_ybus
from pandapower.shortcircuit.ppc_conversion import _create_k_updated_ppci, _get_is_ppci_bus, _init_ppc

from ...core.equipment import SourceNetwork
from .shortcircuit import with_equivalent_grids


def source_network(power_network, nodes, cut, case, settings, generators=()):
    """:class:`SourceNetwork` of the source ``nodes`` of a zone for the 'max' or 'min'
    ``case`` of the line to earth fault.

    ``cut`` are the keys of the lines and switching devices of the zone, which are
    taken away. ``generators`` are the keys of the generators that take part with
    their own X0 (:func:`with_equivalent_grids`)."""
    matrices = []
    for neutral_impedances in (True, False):
        # Step 1: a copy of the network without the zone
        net = with_equivalent_grids(power_network, generators, settings.lv_tol_percent, neutral_impedances)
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
        # Step 2: pandapower leaves out a bus without a line or transformer, also if a
        # generator is on it. A line with nothing at its far end keeps the source
        # nodes in and carries no current
        buses = np.array([power_network.buses[node] for node in nodes])
        for bus in buses:
            end = pp.create_bus(net, vn_kv=net.bus.at[bus, 'vn_kv'])
            pp.create_line_from_parameters(net, bus, end, length_km=1, r_ohm_per_km=1, x_ohm_per_km=1, c_nf_per_km=0,
                                           max_i_ka=1, r0_ohm_per_km=1, x0_ohm_per_km=1, c0_nf_per_km=0,
                                           endtemp_degree=20)
        # Step 3: its admittance matrices, reduced to the source nodes
        matrices.append(_reduced_admittances(net, buses, case, settings))
    (y1, y0), (_y1, y0_star) = matrices
    return SourceNetwork(nodes=tuple(nodes), y1=y1, y0=y0, y0_star=y0_star)


def _reduced_admittances(net, buses, case, settings):
    """``(Y1, Y0)`` in 1/Ohm between ``buses``, with all the other buses worked out"""
    # Step 1: the settings of pandapower's calc_sc for a line to earth fault. A part
    # without supply stays in, as a transformer that is dead on the HV side
    # still carries zero sequence current
    net['_options'] = {}
    _add_ppc_options(net, calculate_voltage_angles=False, trafo_model='pi', check_connectivity=False, mode='sc',
                     switch_rx_ratio=2, init_vm_pu='flat', init_va_degree='flat', enforce_q_lims=False,
                     enforce_p_lims=False, recycle=None)
    _add_sc_options(net, fault='1ph', case=case, lv_tol_percent=settings.lv_tol_percent, tk_s=1., topology='auto',
                    r_fault_ohm=0., x_fault_ohm=0., kappa=False, ip=False, ith=False, branch_results=False,
                    kappa_method='C', return_all_currents=False, inverse_y=True, use_pre_fault_voltage=False)
    init_results(net, 'sc')
    # The copy can still have these from a run of the whole network
    none = np.array([], dtype=np.int64)
    net['_isolated_buses'], net['_isolated_buses_dc'] = none, none
    net['_is_elements_final'] = _select_is_elements_numba(net, none, none, 1)

    # Step 2: both sequence networks, as in calc_sc
    _add_auxiliary_elements(net)
    ppc, ppci = _init_ppc(net)
    _others, ppci, _units = _create_k_updated_ppci(net, ppci, ppci_bus=_get_is_ppci_bus(net, buses))
    vn_kv = net.bus.loc[buses, 'vn_kv'].to_numpy()
    results = [_reduced(net, ppci, buses, vn_kv)]
    _ppc_0, ppci_0 = _pd2ppc_zero(net, ppc['branch'][:, K_ST])
    results.append(_reduced(net, ppci_0, buses, vn_kv))
    _clean_up(net)
    return results


def _reduced(net, ppci, buses, vn_kv):
    """The admittance matrix (1/Ohm) of one sequence network between ``buses`` (Kron
    reduction): Y = Yss - Ysr * Yrr^-1 * Yrs, s the source nodes and r the rest"""
    _calc_ybus(ppci)
    y = ppci['internal']['Ybus'].toarray()
    index = net._pd2ppc_lookups['bus'][buses]
    # Only what is joined to the source nodes counts. The cut leaves other parts
    # with no connection to earth, whose equations have no solution
    reached, new = set(index.tolist()), set(index.tolist())
    while new:
        new = {int(k) for i in new for k in np.flatnonzero(y[i])} - reached
        reached |= new
    rest = sorted(reached - set(index.tolist()))
    reduced = y[np.ix_(index, index)]
    if rest:
        reduced = reduced - y[np.ix_(index, rest)] @ np.linalg.solve(y[np.ix_(rest, rest)], y[np.ix_(rest, index)])
    return reduced*net.sn_mva/np.outer(vn_kv, vn_kv)

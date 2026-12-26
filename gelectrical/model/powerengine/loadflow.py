#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
# loadflow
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

"""Load flow with pandapower: a single run, and a run for each hour of a day.

The values are those of pandapower's result tables: powers in MW and MVAr,
currents in kA, voltages in pu. They stay numpy floats, as the results are
rounded with their ``round``, which differs from that of Python floats."""

import pandapower as pp
from pandapower import control

# Tables with the power of loads and static generators -> their columns, P then Q
POWER_COLUMNS = {
    'sgen': ('p_mw', 'q_mvar'),
    'asymmetric_sgen': ('p_a_mw', 'p_b_mw', 'p_c_mw', 'q_a_mvar', 'q_b_mvar', 'q_c_mvar'),
    'load': ('p_mw', 'q_mvar'),
    'asymmetric_load': ('p_a_mw', 'p_b_mw', 'p_c_mw', 'q_a_mvar', 'q_b_mvar', 'q_c_mvar'),
}


def element_power(power_network, ekey):
    """``(P, Q)`` that a load or static generator is given in the network: each
    a tuple with the total, or with the power of the three phases. None for an
    element of another kind."""
    table, row = power_network.elements[ekey]
    columns = POWER_COLUMNS.get(table)
    if columns is None:
        return None
    values = [power_network.net[table].at[row, column] for column in columns]
    middle = len(values)//2
    return tuple(values[:middle]), tuple(values[middle:])


def add_injections(power_network, injections, three_phase):
    """Add static generators that feed power into nodes: ``injections`` is
    ``[(gnode, P, Q)]``, for an unbalanced run with P and Q of the three phases"""
    for gnode, p, q in injections:
        bus = power_network.buses[gnode]
        if three_phase:
            pp.create_asymmetric_sgen(power_network.net, bus, p_a_mw=p[0], p_b_mw=p[1], p_c_mw=p[2],
                                      q_a_mvar=q[0], q_b_mvar=q[1], q_c_mvar=q[2])
        else:
            # type='wye': pandapower < 3.5 default, now None
            pp.create_sgen(power_network.net, bus, p_mw=p, q_mvar=q, type='wye')


def run_load_flow(power_network, three_phase):
    """``(nodes, elements)`` of one load flow: ``{gnode: {quantity: value}}`` and
    ``{ekey: (kind, {quantity: value})}``, where the kind is the pandapower table.
    Switches have no results."""
    net = power_network.net
    if three_phase:
        pp.runpp_3ph(net, run_control=True)
    else:
        # Transformers with an on-load tap changer get a controller
        for row in net.trafo.index:
            if net.trafo.at[row, 'oltc']:
                control.DiscreteTapControl.from_tap_step_percent(net, row, 1, order=1)
        pp.runpp(net, run_control=True, calculate_voltage_angles=True)
    suffix = '_3ph' if three_phase else ''

    def values(kind, row):
        result = getattr(net, 'res_' + kind + suffix).loc[row]
        return dict(zip(result.index, result.to_numpy()))

    nodes = {gnode: values('bus', bus) for bus, gnode in power_network.nodes.items()}
    elements = {ekey: (kind, values(kind, row)) for ekey, (kind, row) in power_network.elements.items()
                if kind != 'switch'}
    return nodes, elements

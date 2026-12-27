#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
# timeseries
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

"""Load flow for each hour of a day with pandapower"""

import pandapower as pp
import pandas as pd
from pandapower import control, timeseries
from pandapower.timeseries.data_sources.frame_data import DFData

from .loadflow import POWER_COLUMNS, solvable


def run_time_series(power_network, three_phase, factors, hours, node_quantities, quantities):
    """``(nodes, elements)`` of a load flow for each of ``hours``:
    ``{gnode: {quantity: [value of each hour]}}`` and
    ``{ekey: (kind, {quantity: [value of each hour]})}``.

    ``factors``: ``{ekey: [part of its power in each hour]}`` of the loads and
    static generators. ``node_quantities`` names the values wanted of the nodes,
    ``quantities`` those of the elements, by pandapower table. Elements of
    other tables are left out."""
    net = power_network.net

    # Step 1: controllers that set the power of each hour
    for table, columns in POWER_COLUMNS.items():
        index = net[table].index
        profiles = [factors[power_network.ekeys[table, row]] for row in index]
        for column in columns:
            power = pd.DataFrame({row: [factor*net[table].at[row, column] for factor in profile]
                                  for row, profile in zip(index, profiles)}, index=list(hours), columns=index)
            control.ConstControl(net, element=table, element_index=index, variable=column,
                                 data_source=DFData(power), profile_name=index)

    # Step 2: run the hours and record the values that are wanted
    suffix = '_3ph' if three_phase else ''
    wanted = {ekey: (kind, row) for ekey, (kind, row) in power_network.elements.items() if kind in quantities}
    variables = [('res_bus' + suffix, quantity) for quantity in node_quantities]
    variables += [('res_' + kind + suffix, quantity) for kind in dict.fromkeys(kind for kind, _row in wanted.values())
                  for quantity in quantities[kind]]
    writer = timeseries.OutputWriter(net, hours, output_path=None, log_variables=variables)
    if three_phase:
        with solvable(net):
            timeseries.run_timeseries(net, time_steps=hours, run=pp.runpp_3ph)
    else:
        timeseries.run_timeseries(net, time_steps=hours)

    # Step 3: the values by node and element
    def values(kind, row, names):
        tables = {name: writer.np_results['res_' + kind + suffix + '.' + name] for name in names}
        return {name: [table[hour][row] for hour in hours] for name, table in tables.items()}

    nodes = {gnode: values('bus', bus, node_quantities) for bus, gnode in power_network.nodes.items()}
    return nodes, {ekey: (kind, values(kind, row, quantities[kind])) for ekey, (kind, row) in wanted.items()}

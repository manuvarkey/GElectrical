#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
# powerbalance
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

"""Check that the unbalanced load flow has the power of every element.

``runpp_3ph`` of pandapower leaves out what it does not know without a message, for
example a static generator that is connected neither in star nor in delta. The current
of such an element is then missing in all lines above it, and an overloaded cable looks
right (backlog C124). So after each run the power from the grids is compared with that of the
elements and the losses."""

import numpy as np

from .loadflow import POWER_COLUMNS, joined_buses
from .zoneexchange import network_loads, phase_currents, phase_voltages

# Tables of pandapower with a constant power -> its sign as a load
SIGNS = {'load': 1, 'asymmetric_load': 1, 'sgen': -1, 'asymmetric_sgen': -1}
# pandapower repeats its run until the power of each node changes by less than
# 3e-8 MVA. The difference that remains can add up over the nodes
TOLERANCE_MVA = 1e-7
# Rounding: the difference that is allowed, as a part of all the power that is added up
TOLERANCE = 1e-6


class PowerLeftOut(RuntimeError):
    """The load flow does not have the power of all elements"""


def check_power(power_network):
    """Raise :class:`PowerLeftOut` if the power from the grids in the last unbalanced run
    is not that of the elements with a supply and of the losses."""
    net = power_network.net
    voltages = net.res_bus_3ph[['vm_a_pu', 'vm_b_pu', 'vm_c_pu']]
    supplied = set(voltages.index[voltages.notna().all(axis=1)])
    # The power of an impedance follows the square of the voltage, in each phase
    squares = (voltages**2).mean(axis=1)

    # Step 1: the power of the elements, as entered. The connection does not count here
    powers, left_out = [], []

    def in_use(table):
        frame = net[table]
        return frame[frame.in_service.astype(bool) & frame.bus.isin(supplied)]

    for table, sign in SIGNS.items():
        frame, columns = in_use(table), list(POWER_COLUMNS[table])
        middle = len(columns)//2
        p, q = frame[columns[:middle]].sum(axis=1), frame[columns[middle:]].sum(axis=1)
        values = sign*frame.scaling.to_numpy()*(p + 1j*q).to_numpy()
        powers.extend(values)
        left_out.extend((table, row) for row, value, connection in zip(frame.index, values, frame.type)
                        if value and connection not in ('wye', 'delta'))
    frame = in_use('shunt')
    ratio = (net.bus.vn_kv.loc[frame.bus].to_numpy()/frame.vn_kv.to_numpy())**2*squares.loc[frame.bus].to_numpy()
    powers.extend((frame.p_mw + 1j*frame.q_mvar).to_numpy()*frame.step.to_numpy()*ratio)
    # pandapower has only a part of a ward and no result for it, also where it is not supplied
    left_out.extend(('ward', row) for row in net.ward.index[net.ward.in_service.astype(bool)])
    if left_out:
        names = [str(net[table].at[row, 'name']) for table, row in left_out]
        raise PowerLeftOut('The unbalanced load flow cannot calculate these elements: %s. Without their power the '
                           'currents would be too low, so no results are shown.' % ', '.join(names))

    # Step 2: compare with the power from the grids
    losses = [complex(net[table]['pl_%s_mw' % phase].sum(), net[table]['ql_%s_mvar' % phase].sum())
              for table in ('res_line_3ph', 'res_trafo_3ph') if len(net[table]) for phase in 'abc']
    grids = [power for power in source_powers(power_network).values() if not np.isnan(power).any()]
    entering = sum(power.sum() for power in grids)
    difference = abs(entering - sum(powers) - sum(losses))
    size = sum(map(abs, (entering, *powers, *losses)))
    if difference > TOLERANCE_MVA*len(net.bus) + TOLERANCE*size:
        raise PowerLeftOut('The unbalanced load flow is not consistent: the power from the grids differs by %.3g kVA from '
                           'the power of the elements and the losses. No results are shown.' % (difference*1e3))


def source_powers(power_network):
    """``{(row of a grid, ...): MVA of the three phases}``: the power that the grids at one
    node give together in the last unbalanced run. Closed switches join buses to one node.

    pandapower takes the power of a grid from the lines, transformers and shunts at its node. It
    leaves out the loads and static generators there, and gives each of several
    grids the power of all of them."""
    net = power_network.net
    joined = joined_buses(net)
    grids = {}
    for row, bus in net.ext_grid.bus[net.ext_grid.in_service.astype(bool)].items():
        grids.setdefault(joined[bus], []).append(row)

    # Step 1: what pandapower has
    powers = {}
    for node, rows in grids.items():
        values = net.res_ext_grid_3ph.loc[rows[0]]
        powers[node] = np.array([complex(values['p_%s_mw' % phase], values['q_%s_mvar' % phase]) for phase in 'abc'])

    # Step 2: the loads at these nodes. A node without a voltage has no result to correct
    solved = {node for node, power in powers.items() if not np.isnan(power).any()}
    at_grid = {(table, row) for table in SIGNS for row, bus, in_service in zip(
        net[table].index, net[table].bus, net[table].in_service) if in_service and joined[bus] in solved}
    for load in network_loads(power_network, only=at_grid) if at_grid else ():
        bus = power_network.buses[load.node]
        voltage = phase_voltages(net, bus)
        powers[joined[bus]] += voltage*np.conj(phase_currents(load, voltage))/1e6
    return {tuple(rows): powers[node] for node, rows in grids.items()}


def grid_powers(power_network):
    """``{ekey: MVA of the three phases}`` of the grids whose power in the results of
    pandapower is not right (:func:`source_powers`). Several grids at one node share the
    power equally, as in a balanced run."""
    net = power_network.net
    result = {}
    for rows, power in source_powers(power_network).items():
        share = power/len(rows)
        for row in rows:
            values = net.res_ext_grid_3ph.loc[row]
            own = np.array([complex(values['p_%s_mw' % phase], values['q_%s_mvar' % phase]) for phase in 'abc'])
            if not np.array_equal(own, share, equal_nan=True):
                result[power_network.ekeys['ext_grid', row]] = share
    return result

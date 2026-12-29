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
elements and the losses.

The power of a grid is not read from pandapower, which has it wrong (:func:`source_powers`). It
is what leaves the node of the grid. An element left out at that node would then not
be noticed, as it is in both sums. So the voltage of the grid is compared as well: it has to
be the voltage drop of these currents in the impedance of the grid."""

import math

import numpy as np

from .loadflow import POWER_COLUMNS, joined_buses
from .zoneexchange import complex_power, network_loads, phase_currents, phase_voltages

# Tables of pandapower with a constant power -> its sign as a load
SIGNS = {'load': 1, 'asymmetric_load': 1, 'sgen': -1, 'asymmetric_sgen': -1}
# pandapower repeats its run until the power of each node changes by less than
# 3e-8 MVA. The difference that remains can add up over the nodes
TOLERANCE_MVA = 1e-7
# Voltage factor c with which pandapower gets the impedance of a grid from its short circuit power
C_GRID = 1.1
TURN = np.exp(2j*np.pi/3)
# Rounding: the difference that is allowed, as a part of all the power that is added up
TOLERANCE = 1e-6


class PowerLeftOut(RuntimeError):
    """The load flow does not have the power of all elements"""


def check_power(power_network):
    """Raise :class:`PowerLeftOut` if the power from the grids in the last unbalanced run
    is not that of the elements with a supply and of the losses, or if the voltages of a
    grid do not fit to its currents."""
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
    grids = {rows: power for rows, power in source_powers(power_network).items() if not np.isnan(power).any()}
    entering = sum(power.sum() for power in grids.values())
    difference = abs(entering - sum(powers) - sum(losses))
    size = sum(map(abs, (entering, *powers, *losses)))
    tolerance = TOLERANCE_MVA*len(net.bus) + TOLERANCE*size
    if difference > tolerance:
        raise PowerLeftOut('The unbalanced load flow is not consistent: the power from the grids differs by %.3g kVA from '
                           'the power of the elements and the losses. No results are shown.%s' % (difference*1e3, _advice_on_shunts(net)))

    # Step 3: compare the voltages of the grids with their currents
    shunts = _powers_at_grids(power_network, ('shunt',))
    for rows, power in grids.items():
        difference, one_pass = _impedance_difference(net, rows, power - shunts[rows])
        if difference > tolerance + one_pass:
            raise PowerLeftOut('The unbalanced load flow is not consistent: the voltages at the grid %s do not fit to its '
                               'currents, by %.3g kVA. No results are shown.%s' % (
                                   net.ext_grid.at[rows[0], 'name'], difference*1e3, _advice_on_shunts(net)))


def _advice_on_shunts(net):
    """What to do about shunts and capacitors at the node of a grid, or '' without any in service. pandapower
    puts them in the place of the zero sequence impedance of the grid (backlog C142)."""
    joined = joined_buses(net)
    grids = {joined[bus] for bus in net.ext_grid.bus}
    shunts = net.shunt[net.shunt.in_service.astype(bool)]
    names = [str(name) for name, bus in zip(shunts.name, shunts.bus) if joined[bus] in grids]
    if not names:
        return ''
    return (' The cause can be a shunt or capacitor directly at a grid: %s. Put a line, for example a short cable, '
            'between the grid and it.' % ', '.join(names))


def _impedance_difference(net, rows, power):
    """How far the negative and zero sequence voltage at the grids ``rows`` of one node is
    from the voltage drop of their currents, as a power in MVA. The grids give the ``power``
    of the three phases together.

    The second value is how much the currents can change in one pass of pandapower. It
    ends its passes when the other nodes no longer change, and the voltage of the grid can then be
    one pass behind (backlog C140).

    Here ``power`` is without the shunts at the node. pandapower leaves them out in the negative
    sequence, which hardly changes the voltage. In the zero sequence it puts them in the
    place of the grid, and the voltage is then far off (backlog C142)."""
    voltage = phase_voltages(net, net.ext_grid.at[rows[0], 'bus'])
    current = np.conj(power*1e6/voltage)
    y_2 = y_0 = 0
    for row in rows:
        grid = net.ext_grid.loc[row]
        z = C_GRID*net.bus.at[grid.bus, 'vn_kv']**2/grid.s_sc_max_mva
        x = z/math.hypot(1, grid.rx_max)
        y_2 += 1/complex(grid.rx_max*x, x)
        y_0 += 1/(complex(grid.r0x0_max, 1)*grid.x0x_max*x)
    v_1, v_2, v_0 = (np.array([[1, TURN, TURN**2], [1, TURN**2, TURN], [1, 1, 1]]) @ voltage)/3
    i_2, i_0 = (np.array([[1, TURN**2, TURN], [1, 1, 1]]) @ current)/3
    difference = 3*max(abs(i_2 + y_2*v_2), abs(i_0 + y_0*v_0))*abs(v_1)/1e6
    return difference, 2*abs(power).sum()*(abs(v_2) + abs(v_0))/abs(v_1)


def source_powers(power_network):
    """``{(row of a grid, ...): MVA of the three phases}``: the power that the grids at one
    node give together in the last unbalanced run. Closed switches join buses to one node.

    It is what leaves the node: into the lines, transformers, loads, static generators and
    shunts there. pandapower's own value (``res_ext_grid_3ph``) is not used:

    - It is wrong if Z0 of the grid is not Z1. pandapower works it out from the voltage and takes
      the impedance of the grid out again, but in the zero sequence it takes out that of
      the negative sequence (backlog C141).
    - It leaves out the loads and static generators at the node (backlog C123).
    - Each of several grids has the power of all of them."""
    return _powers_at_grids(power_network, (*SIGNS, 'shunt', 'line', 'trafo'))


def _powers_at_grids(power_network, tables):
    """The part of :func:`source_powers` that goes into the elements in ``tables``"""
    net = power_network.net
    joined = joined_buses(net)
    grids = {}
    for row, bus in net.ext_grid.bus[net.ext_grid.in_service.astype(bool)].items():
        grids.setdefault(joined[bus], []).append(row)
    # A node without a voltage has no result
    solved = {node for node, rows in grids.items() if not np.isnan(phase_voltages(net, net.ext_grid.at[rows[0], 'bus'])).any()}
    powers = {node: np.full(3, 0 if node in solved else np.nan, dtype=complex) for node in grids}

    def at_grid(table, column='bus'):
        return [(row, joined[bus]) for row, bus, in_service in zip(net[table].index, net[table][column], net[table].in_service)
                if in_service and joined[bus] in solved]

    # Step 1: both ends of the lines and transformers
    for table, column, end in (('line', 'from_bus', 'from'), ('line', 'to_bus', 'to'),
                               ('trafo', 'hv_bus', 'hv'), ('trafo', 'lv_bus', 'lv')):
        for row, node in at_grid(table, column) if table in tables else ():
            values = net['res_%s_3ph' % table].loc[row]
            powers[node] += complex_power(values, 'p_%s_' + end + '_mw', 'q_%s_' + end + '_mvar')/1e6

    # Step 2: the loads, static generators and shunts
    rows = {(table, row) for table in (*SIGNS, 'shunt') if table in tables for row, _node in at_grid(table)}
    for load in network_loads(power_network, only=rows) if rows else ():
        bus = power_network.buses[load.node]
        voltage = phase_voltages(net, bus)
        powers[joined[bus]] += voltage*np.conj(phase_currents(load, voltage))/1e6
    return {tuple(rows): powers[node] for node, rows in grids.items()}


def grid_powers(power_network):
    """``{ekey: MVA of the three phases}`` of each grid. Several grids at one node share the
    power equally, as in a balanced run."""
    return {power_network.ekeys['ext_grid', row]: power/len(rows)
            for rows, power in source_powers(power_network).items() for row in rows}

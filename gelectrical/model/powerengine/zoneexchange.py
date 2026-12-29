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

"""What pandapower and the zone solver tell each other in an unbalanced load flow
(ADR 0086 D4).

pandapower solves the whole network, also the zones that its model does not cover.
At each node of such a zone where a grid or transformer is connected (a *border
node*), a load is added. It has the difference between the currents of the zone solver
and those of pandapower, so that the network outside sees the real zone.

Voltages are in V from phase to neutral and currents in A, both as arrays of the
phases A, B and C."""

import math

import numpy as np
import pandapower as pp

from ...core.equipment import PHASES, GridData, Load, N, SourceData, TransformerData
from .loadflow import joined_buses

NAME = 'zone solver'  # of the loads at the border nodes
PAIRS = tuple(zip(PHASES, (*PHASES[1:], PHASES[0])))  # A-B, B-C, C-A as pandapower has them


def _by_phase(row, pattern):
    return np.array([row[pattern % phase] for phase in 'abc'], dtype=float)


def complex_power(row, p, q):
    """Power (VA) of the three phases in a ``row``, whose columns have the names ``p`` and ``q``"""
    return (_by_phase(row, p) + 1j*_by_phase(row, q))*1e6


def phase_voltages(net, bus):
    """Voltage of a bus in the last unbalanced run"""
    row = net.res_bus_3ph.loc[bus]
    return (_by_phase(row, 'vm_%s_pu')*np.exp(1j*np.radians(_by_phase(row, 'va_%s_degree')))
            * net.bus.at[bus, 'vn_kv']*1e3/math.sqrt(3))


def phase_currents(load, voltage):
    """Currents that a :class:`Load` draws from the three phases at the ``voltage`` of its node"""
    a, b = PHASES.index(load.a), None if load.b == N else PHASES.index(load.b)
    u = voltage[a] - (0 if b is None else voltage[b])
    current = np.conj(load.s_va/u) if load.constant_power else np.conj(load.s_va)/load.u_v**2*u
    currents = np.zeros(3, dtype=complex)
    currents[a] = current
    if b is not None:
        currents[b] = -current
    return currents


def set_connections(power_network, neutral_nodes):
    """Loads and static generators of three equal phases that have no neutral
    conductor take no zero sequence current: they are connected between the phases.
    That is so for motors, and for all at a node that is not in ``neutral_nodes``.
    With balanced voltages it is the same as from phase to neutral.

    The older motor element is a static generator of the type *motor*, for the short
    circuit. An unbalanced load flow leaves out all types but star and delta."""
    net = power_network.net
    for table in ('load', 'sgen'):
        for row in net[table].index[net[table].type.isin(('wye', 'motor'))]:
            motor = power_network.is_motor((table, row))
            if motor or power_network.nodes[net[table].at[row, 'bus']] not in neutral_nodes:
                net[table].at[row, 'type'] = 'delta'


def take_out(power_network, nodes):
    """Switch off the loads from phase to neutral at ``nodes``, which no neutral reaches,
    and return them as ``[(table, row)]``. pandapower finds no solution with them: its
    zero sequence impedance has no way back there. The zone solver has them instead."""
    net = power_network.net
    rows = [(table, row) for table in ('asymmetric_load', 'asymmetric_sgen')
            for row in net[table].index[net[table].in_service.astype(bool) & (net[table].type == 'wye')]
            if power_network.nodes[net[table].at[row, 'bus']] in nodes]
    switch(power_network, rows, False)
    return rows


def switch(power_network, rows, on):
    """Switch the ``rows`` ``[(table, row)]`` on or off"""
    for table, row in rows:
        power_network.net[table].at[row, 'in_service'] = on


def add_powers(power_network, rows, elements):
    """Give the elements of the loads that are taken out their power, which pandapower has
    as 0"""
    for table, row in rows:
        ekey = power_network.ekeys.get((table, row))
        if ekey in elements:
            values = power_network.net[table].loc[row]
            elements[ekey][1].update({name: values[name]*values['scaling'] for name in elements[ekey][1] if name in values})


def network_loads(power_network, only=None):
    """``[Load]``: the loads, static generators and shunts of the network, as its tables
    have them now without those of :class:`ZoneBorder`, or those of the rows ``only``
    ``[(table, row)]``. The order stays the same for each hour of a time series.

    Rows that are neither in star nor in delta are left out, as pandapower leaves them out.
    :func:`powerbalance.check_power` makes sure that there are none with a power."""
    net = power_network.net
    loads = []

    def add(bus, powers, delta, constant_power=True):
        """The loads of one row: ``powers`` (VA) of the phases to N, or between them (``delta``)"""
        node, u_ll = power_network.nodes[bus], net.bus.at[bus, 'vn_kv']*1e3
        ends = PAIRS if delta else [(c, N) for c in PHASES]
        u_v = u_ll if delta else u_ll/math.sqrt(3)
        loads.extend(Load(node=node, a=a, b=b, s_va=complex(s), u_v=u_v, constant_power=constant_power)
                     for (a, b), s in zip(ends, powers))

    for table, sign in (('load', 1), ('sgen', -1), ('asymmetric_load', 1), ('asymmetric_sgen', -1)):
        for row in net[table].itertuples():
            wanted = row.in_service and row.name != NAME if only is None else (table, row.Index) in only
            if not wanted or row.type not in ('wye', 'delta'):
                continue
            values = row._asdict()
            powers = (complex_power(values, 'p_%s_mw', 'q_%s_mvar') if table.startswith('asymmetric')
                      else np.full(3, complex(row.p_mw, row.q_mvar)*1e6/3))
            add(row.bus, sign*row.scaling*powers, row.type == 'delta')
    for row in net.shunt[net.shunt.in_service.astype(bool)].itertuples():
        if only is not None and ('shunt', row.Index) not in only:
            continue
        # The power of a shunt is that at its own rated voltage
        power = complex(row.p_mw, row.q_mvar)*1e6/3*row.step*(net.bus.at[row.bus, 'vn_kv']/row.vn_kv)**2
        add(row.bus, np.full(3, power), True, constant_power=False)
    return loads


def source_data(power_network):
    """``{node: {ekey: SourceData}}``: the impedance of each grid and transformer at the
    node that it feeds.

    pandapower gives the voltage and current there, and the voltage behind the
    impedance follows from both. The result does not depend on the impedance, which only
    makes the two solvers agree after a few passes."""
    result = {}
    for (table, row), data in power_network.equipment.items():
        if isinstance(data, GridData):
            bus, z = power_network.net.ext_grid.at[row, 'bus'], data.vn_kv**2/data.s_sc_max_mva
        elif isinstance(data, TransformerData):
            bus, z = power_network.net.trafo.at[row, 'lv_bus'], data.vn_lv_kv**2/data.sn_mva*data.vk_percent/100
        else:
            continue
        result.setdefault(power_network.nodes[bus], {})[power_network.ekeys[table, row]] = SourceData(z1=1j*z, z0=1j*z, e_v=0)
    return result


class ZoneBorder:
    """The border nodes of the zones with the nodes ``solved``, and the values of
    pandapower there. ``lines`` are the ekeys of the lines of these zones."""

    def __init__(self, power_network, solved, lines):
        self.power_network = power_network
        net = power_network.net
        # Step 1: the terminals of grids and transformers in the zones, as
        # [(node, ekey, table, row, side)], the side None for a grid
        self.terminals = []
        for table, column, side in (('ext_grid', 'bus', None), ('trafo', 'lv_bus', 'lv'), ('trafo', 'hv_bus', 'hv')):
            for row, bus in net[table][column].items():
                node = power_network.nodes[bus]
                if node in solved and net[table].at[row, 'in_service']:
                    self.terminals.append((node, power_network.ekeys[table, row], table, row, side))

        # Step 2: nodes that closed switches join are one border node
        joined = joined_buses(net)
        buses = {node: joined[power_network.buses[node]] for node, *_rest in self.terminals}
        found = list(dict.fromkeys(buses.values()))
        self.index = {node: found.index(bus) for node, bus in buses.items()}
        self.nodes = {node: found.index(joined[bus]) for node, bus in power_network.buses.items() if joined[bus] in found}
        self.base_v = np.array([net.bus.at[bus, 'vn_kv']*1e3/math.sqrt(3) for bus in found])
        self.rows = [pp.create_asymmetric_load(net, bus, p_a_mw=0, name=NAME, type='wye') for bus in found]
        self.admittances = self._line_admittances(found, joined, lines)

    def _line_admittances(self, border, joined, lines):
        """Admittances (1/Ohm) of pandapower between the phases of the border nodes, through
        the ``lines``. It tells how far a change of their voltages changes the
        currents that pandapower has for the zone."""
        net = self.power_network.net
        rows = [row for ekey in lines for table, row in self.power_network.rows[ekey] if table == 'line']
        buses = list(dict.fromkeys([*border, *(joined[net.line.at[row, end]] for row in rows for end in ('from_bus', 'to_bus'))]))
        index = {bus: k for k, bus in enumerate(buses)}
        count = len(border)
        reduced = []
        for r, x in (('r_ohm_per_km', 'x_ohm_per_km'), ('r0_ohm_per_km', 'x0_ohm_per_km')):
            y = np.zeros((len(buses), len(buses)), dtype=complex)
            for row in rows:
                line = net.line.loc[row]
                a, b = index[joined[line.from_bus]], index[joined[line.to_bus]]
                if a != b:
                    value = line.parallel/(complex(line[r], line[x])*line.length_km)
                    y[[a, b], [a, b]] += value
                    y[[a, b], [b, a]] -= value
            inner = y[:count, count:] @ np.linalg.solve(y[count:, count:], y[count:, :count]) if len(buses) > count else 0
            reduced.append(y[:count, :count] - inner)
        y1, y0 = reduced
        same = np.eye(3)
        return np.kron((y0 + 2*y1)/3, same) + np.kron((y0 - y1)/3, 1 - same)

    def reset(self, nodes):
        """Take the added loads at the border nodes in ``nodes`` back to 0"""
        rows = [self.rows[border] for node, border in self.index.items() if node in nodes]
        columns = [name % phase for name in ('p_%s_mw', 'q_%s_mvar') for phase in 'abc']
        self.power_network.net.asymmetric_load.loc[rows, columns] = 0.0

    def remove(self):
        """Take the added loads out of the network again"""
        self.power_network.net.asymmetric_load.drop(self.rows, inplace=True)

    # Values of the last run of pandapower

    def voltages(self):
        """Voltage of each border node: one row for each, with the three phases"""
        net = self.power_network.net
        bus = net.asymmetric_load.loc[self.rows, 'bus']
        results = net.res_bus_3ph.loc[bus]
        return np.array([_by_phase(row, 'vm_%s_pu')*np.exp(1j*np.radians(_by_phase(row, 'va_%s_degree')))
                         for _bus, row in results.iterrows()]).reshape(-1, 3)*self.base_v[:, None]

    def terminal_currents(self, voltages, loads):
        """``{(node, ekey, side): current}`` from each grid and transformer into the zone.
        ``loads`` are those of the network in this run.

        The current of a grid is what the lines, transformers and loads at its node
        take. pandapower's own result for a grid lacks loads at the same node.
        Several grids at one node share it equally."""
        net = self.power_network.net
        currents, grids = {}, {}
        # Step 1: the transformers, and the grids without a value yet
        for node, ekey, table, row, side in self.terminals:
            border = self.index[node]
            if side is None:
                currents[node, ekey, side] = np.zeros(3, dtype=complex)
                grids.setdefault(border, []).append((node, ekey, side))
            else:
                values = net.res_trafo_3ph.loc[row]
                power = complex_power(values, 'p_%s_' + side + '_mw', 'q_%s_' + side + '_mvar')
                currents[node, ekey, side] = -np.conj(power/voltages[border])
        if not grids:
            return currents

        # Step 2: what the lines and loads take at each border node
        taken = self.added_currents(voltages)
        for end in ('from', 'to'):
            for row, bus in net.line[end + '_bus'].items():
                border = self.nodes.get(self.power_network.nodes.get(bus))
                if border is not None and net.line.at[row, 'in_service']:
                    values = net.res_line_3ph.loc[row]
                    power = complex_power(values, 'p_%s_' + end + '_mw', 'q_%s_' + end + '_mvar')
                    taken[border] += np.conj(power/voltages[border])
        for load in loads:
            if load.node in self.nodes:
                border = self.nodes[load.node]
                taken[border] += phase_currents(load, voltages[border])

        # Step 3: the grids give what the transformers do not
        for border, keys in grids.items():
            rest = taken[border] - sum(current for (node, _ekey, side), current in currents.items()
                                       if side is not None and self.index[node] == border)
            currents.update(dict.fromkeys(keys, rest/len(keys)))
        return currents

    # The loads at the border nodes

    def added_currents(self, voltages):
        """Currents of the added loads in the last run"""
        rows = self.power_network.net.asymmetric_load.loc[self.rows]
        power = np.array([complex_power(row, 'p_%s_mw', 'q_%s_mvar') for _index, row in rows.iterrows()]).reshape(-1, 3)
        return np.conj(power/voltages)

    def correct(self, voltages, outside, zone_voltages, zone_currents):
        """Set the added loads so that the next run has the currents ``zone_currents`` of
        the zone solver at its voltages ``zone_voltages``. ``voltages`` and
        ``outside`` are the voltages of the last run and the currents into the zone."""
        own = outside - self.added_currents(voltages)
        own += (self.admittances @ (zone_voltages - voltages).ravel()).reshape(-1, 3)
        power = zone_voltages*np.conj(zone_currents - own)/1e6
        table = self.power_network.net.asymmetric_load
        for k, phase in enumerate('abc'):
            table.loc[self.rows, 'p_%s_mw' % phase] = power[:, k].real
            table.loc[self.rows, 'q_%s_mvar' % phase] = power[:, k].imag


def line_current_sums(power_network, ekeys):
    """``{ekey: A}``: the sum of the phase currents of lines, from the first to the
    second terminal, from the last run. It is the mean of both ends, which the
    capacitance of the line makes a little different."""
    net = power_network.net
    result = {}
    for ekey in ekeys:
        table, row = power_network.elements[ekey]
        values, line = net.res_line_3ph.loc[row], net.line.loc[row]
        total = 0
        for end, sign in (('from', 1), ('to', -1)):
            power = complex_power(values, 'p_%s_' + end + '_mw', 'q_%s_' + end + '_mvar')
            total += sign*np.conj(power/phase_voltages(net, line[end + '_bus'])).sum()/2
        result[ekey] = total
    return result


def supplied_together(power_network, nodes):
    """The nodes that lines, closed switches and transformers join to ``nodes``"""
    graph = pp.topology.create_nxgraph(power_network.net)
    buses = {power_network.buses[node] for node in nodes}
    return {power_network.nodes[bus] for part in pp.topology.connected_components(graph) if buses & part
            for bus in part if bus in power_network.nodes}

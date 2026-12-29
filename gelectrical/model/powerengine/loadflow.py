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

from contextlib import contextmanager

import networkx as nx
import numpy as np
import pandapower as pp
from networkx.utils import UnionFind
from pandapower import control, topology

from .translation import phase_parts

NotConverged = pp.LoadflowNotConverged

# Tables with the power of loads and static generators -> their columns, P then Q
POWER_COLUMNS = {
    'sgen': ('p_mw', 'q_mvar'),
    'asymmetric_sgen': ('p_a_mw', 'p_b_mw', 'p_c_mw', 'q_a_mvar', 'q_b_mvar', 'q_c_mvar'),
    'load': ('p_mw', 'q_mvar'),
    'asymmetric_load': ('p_a_mw', 'p_b_mw', 'p_c_mw', 'q_a_mvar', 'q_b_mvar', 'q_c_mvar'),
}


def element_power(power_network, ekey):
    """``(P, Q)`` that a load or static generator draws in the load flow: each a tuple with
    the total, or with the power of the three phases (AB, BC and CA for a load between two
    phases). None for an element of another kind.

    It counts the demand factor of the element (``scaling`` in the tables), and is 0 if the
    element is out of service (C138)."""
    table, row = power_network.elements[ekey]
    columns = POWER_COLUMNS.get(table)
    if columns is None:
        return None
    values = power_network.net[table].loc[row]
    factor = values['scaling'] if values['in_service'] else 0
    values = [values[column]*factor for column in columns]
    middle = len(values)//2
    return tuple(values[:middle]), tuple(values[middle:])


def set_transformer_power(power_network, ekey, s_va):
    """Set the power (complex, VA) that a single-phase transformer takes at its primary"""
    table, row = power_network.elements[ekey]
    parts = phase_parts(power_network.equipment[table, row].phase)
    power_network.net[table].loc[row, list(POWER_COLUMNS[table])] = [
        value*part/1e6 for value in (s_va.real, s_va.imag) for part in parts]


def add_injection(power_network, gnode, power, connection):
    """Add a static generator that feeds the ``power`` (complex, MVA) into a node, and return
    its row. In an unbalanced run the power is that of the three phases ('wye') or
    of AB, BC and CA ('delta'). In a balanced one it is the total."""
    net, bus = power_network.net, power_network.buses[gnode]
    if np.ndim(power):
        row = pp.create_asymmetric_sgen(net, bus, p_a_mw=0, type=connection)
        set_phase_powers(power_network, 'asymmetric_sgen', row, power)
        return row
    # type='wye': pandapower < 3.5 default, now None
    return pp.create_sgen(net, bus, p_mw=power.real, q_mvar=power.imag, type='wye')


def set_phase_powers(power_network, table, row, power):
    """Change the power (complex, MVA) of the three phases of a ``row`` of the ``table``
    'asymmetric_load' or 'asymmetric_sgen'. Returns the largest change of a phase (MVA)."""
    frame, columns = power_network.net[table], list(POWER_COLUMNS[table])
    before = frame.loc[row, columns].to_numpy(dtype=float)
    values = np.concatenate([np.real(power), np.imag(power)])
    frame.loc[row, columns] = values
    return np.abs(values - before).max()


class ShuntLoads:
    """The shunts and capacitors of ``power_network`` (:class:`PowerNetwork`) as loads between the
    phases, for unbalanced runs. :meth:`remove` puts the shunts back.

    They are connected between the phases, without a neutral (backlog C143), but pandapower has shunts
    only from phase to neutral. The shunts leave the table, as pandapower 3.5.6 puts 0 in the
    place of the grid also for one that is out of service at the same node (backlog C142).

    ``rows``: ``{row of the shunt: row of its load}``, for the shunts in service. The loads start
    without a power. With the rated power a capacitor could cancel the loads at its node exactly, and
    pandapower then ends the first run too early (backlog C140)."""

    NAME = 'shunt between the phases'  # of the loads

    def __init__(self, power_network):
        self.power_network = power_network
        net = power_network.net
        self.shunts = net.shunt
        net.shunt = net.shunt.iloc[:0].copy()
        self.rows = {}
        for row in self.shunts.index[self.shunts.in_service.astype(bool)]:
            load = pp.create_asymmetric_load(net, self.shunts.at[row, 'bus'], p_a_mw=0, name=self.NAME, type='delta')
            self.rows[row] = load

    def _power(self, row):
        """Power (complex, MVA) of a shunt at the nominal voltage of its node. The power that is
        entered is that at the rated voltage of the shunt."""
        shunt = self.shunts.loc[row]
        ratio = self.power_network.net.bus.at[shunt.bus, 'vn_kv']/shunt.vn_kv
        return complex(shunt.p_mw, shunt.q_mvar)*shunt.step*ratio**2

    def phase_powers(self, row, voltage):
        """Power (complex, MVA) that a shunt takes between A and B, B and C, C and A. It follows the
        square of the voltage between the phases. ``voltage``: from phase to neutral, in pu."""
        between = (voltage - np.roll(voltage, -1))/np.sqrt(3)
        return self._power(row)/3*np.abs(between)**2

    def remove(self):
        """Take the loads out and put the shunts back into the network"""
        net = self.power_network.net
        net.asymmetric_load.drop(list(self.rows.values()), inplace=True)
        net.shunt = self.shunts


# Vector groups for which pandapower has the zero sequence of an unbalanced load flow
UNBALANCED_VECTOR_GROUPS = ('dyn', 'ynyn', 'yzn')


def unbalanced_obstacles(power_network):
    """``[(reason, {ekey, ...})]``: what pandapower cannot calculate in an
    unbalanced load flow. The reasons complete the sentence "because ...".

    A generator in service gives no valid voltages, and a ward is left out without
    a message. The others stop the calculation, some also when they are out of
    service (backlog C36)."""
    net = power_network.net

    def ekeys(table, rows):
        return {power_network.ekeys[table, row] for row in rows}

    def in_service(table):
        return net[table].index[net[table].in_service.astype(bool)]

    unsupported = (ekeys('gen', in_service('gen')) | ekeys('impedance', net.impedance.index)
                   | ekeys('ward', in_service('ward')) | ekeys('xward', net.xward.index)
                   | ekeys('trafo3w', net.trafo3w.index))
    groups = {row for row in net.trafo.index
              if str(net.trafo.at[row, 'vector_group']).lower() not in UNBALANCED_VECTOR_GROUPS}
    return [('an unbalanced load flow is not possible with these elements', unsupported),
            ('an unbalanced load flow is not possible with the vector group of these transformers',
             ekeys('trafo', groups))]


def joined_buses(net):
    """``{bus: one bus of its node}``: closed switches join buses to one node"""
    joined = UnionFind(net.bus.index)
    for row in net.switch.itertuples():
        if row.closed and row.et == 'b':
            joined.union(row.bus, row.element)
    return joined


def _only_source_nodes(net):
    """True if no line or transformer leads from the nodes of the grids to other
    nodes: everything supplied is joined to a grid by closed switches"""
    graph = topology.create_nxgraph(net, include_lines=False, include_trafos=False, include_trafo3ws=False,
                                    include_impedances=False)
    at_source = set()
    for bus in net.ext_grid.bus[net.ext_grid.in_service.astype(bool)]:
        at_source |= nx.node_connected_component(graph, bus)
    return not any((first in at_source) != (second in at_source)
                   for table, ends in (('line', ('from_bus', 'to_bus')), ('trafo', ('hv_bus', 'lv_bus')))
                   for first, second, in_service in zip(net[table][ends[0]], net[table][ends[1]], net[table].in_service)
                   if in_service)


@contextmanager
def solvable(net):
    """The unbalanced load flow of pandapower 3.5.6 stops with an error if all nodes
    are source nodes, as no voltage is unknown. An unloaded line to a node of its
    own gives it one. No current flows in it, so it changes no result. It is
    taken out again after the run."""
    if not len(net.ext_grid) or not _only_source_nodes(net):
        yield
        return
    source = net.ext_grid.bus[net.ext_grid.in_service.astype(bool)].iloc[0]
    end = pp.create_bus(net, vn_kv=net.bus.at[source, 'vn_kv'])
    line = pp.create_line_from_parameters(net, source, end, length_km=1, r_ohm_per_km=1, x_ohm_per_km=1, c_nf_per_km=0,
                                          max_i_ka=1, r0_ohm_per_km=1, x0_ohm_per_km=1, c0_nf_per_km=0)
    try:
        yield
    finally:
        net.line.drop(line, inplace=True)
        net.bus.drop(end, inplace=True)


def run_load_flow(power_network, three_phase):
    """``(nodes, elements)`` of one load flow: ``{gnode: {quantity: value}}`` and
    ``{ekey: (kind, {quantity: value})}``, where the kind is the pandapower table.
    Switches have no results."""
    if three_phase:
        run_unbalanced(power_network)
    else:
        add_tap_controllers(power_network)
        run_balanced(power_network)
    return results(power_network, three_phase)


def add_tap_controllers(power_network):
    """Transformers with an on-load tap changer get a controller for the balanced load
    flow. Do this once, also if the load flow is repeated."""
    net = power_network.net
    for row in net.trafo.index:
        if net.trafo.at[row, 'oltc']:
            control.DiscreteTapControl.from_tap_step_percent(net, row, 1, order=1)


def run_balanced(power_network):
    """One run of the balanced load flow of pandapower"""
    pp.runpp(power_network.net, run_control=True, calculate_voltage_angles=True)


def run_unbalanced(power_network):
    """One run of the unbalanced load flow of pandapower"""
    with solvable(power_network.net):
        pp.runpp_3ph(power_network.net, run_control=True)


def results(power_network, three_phase):
    """The results of the last run, as :func:`run_load_flow` gives them"""
    net = power_network.net
    suffix = '_3ph' if three_phase else ''

    def values(kind, row):
        if three_phase and kind == 'shunt':
            return {}  # pandapower has no result of a shunt in an unbalanced run
        result = getattr(net, 'res_' + kind + suffix).loc[row]
        return dict(zip(result.index, result.to_numpy()))

    nodes = {gnode: values('bus', bus) for bus, gnode in power_network.nodes.items()}
    elements = {ekey: (kind, values(kind, row)) for ekey, (kind, row) in power_network.elements.items()
                if kind != 'switch'}
    return nodes, elements

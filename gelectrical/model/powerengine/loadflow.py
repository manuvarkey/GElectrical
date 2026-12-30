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

import math
from contextlib import contextmanager
from typing import NamedTuple

import networkx as nx
import numpy as np
import pandapower as pp
from networkx.utils import UnionFind
from pandapower import control, topology
from pandapower.auxiliary import ControllerNotConverged

from ..noresult import NoResult
from .translation import phase_parts


class NotConverged(NoResult):
    """The load flow found no solution"""


class NoTapPosition(NoResult):
    """The on-load tap changers did not come to rest"""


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
        set_injection(power_network, row, power)
        return row
    # type='wye': pandapower < 3.5 default, now None
    return pp.create_sgen(net, bus, p_mw=power.real, q_mvar=power.imag, type='wye')


def set_injection(power_network, row, power):
    """Change the power of the three phases of an :func:`add_injection`. Returns the largest
    change of a phase (MVA)."""
    table, columns = power_network.net.asymmetric_sgen, list(POWER_COLUMNS['asymmetric_sgen'])
    before = table.loc[row, columns].to_numpy(dtype=float)
    table.loc[row, columns] = values = np.concatenate([np.real(power), np.imag(power)])
    return np.abs(values - before).max()


# Vector groups for which pandapower has the zero sequence of an unbalanced load flow
UNBALANCED_VECTOR_GROUPS = ('dyn', 'ynyn', 'yzn')


def unbalanced_obstacles(power_network, generators=True):
    """``[(reason, {ekey, ...})]``: what pandapower cannot calculate in an
    unbalanced load flow. The reasons complete the sentence "because ...".

    pandapower stops at these elements, also when they are out of service, and it has only a part of a
    ward. A generator in service gives no valid voltages in its part of the network. ``generators``: name them too."""
    net = power_network.net
    unsupported = {power_network.ekeys[table, row] for table in ('impedance', 'ward', 'xward', 'trafo3w')
                   for row in net[table].index}
    if generators:
        unsupported |= {power_network.ekeys['gen', row] for row in net.gen.index[net.gen.in_service.astype(bool)]}
    groups = {power_network.ekeys['trafo', row] for row in net.trafo.index
              if str(power_network.equipment['trafo', row].vector_group).lower() not in UNBALANCED_VECTOR_GROUPS}
    return [('an unbalanced load flow is not possible with these elements', unsupported),
            ('an unbalanced load flow is not possible with the vector group of these transformers', groups)]


def joined_buses(net):
    """``{bus: one bus of its node}``: closed switches join buses to one node"""
    joined = UnionFind(net.bus.index)
    for row in net.switch.itertuples():
        if row.closed and row.et == 'b':
            joined.union(row.bus, row.element)
    return joined


def advice_on_shunts(net):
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


@contextmanager
def no_solution_in_words(net, unbalanced=False):
    """The error of pandapower without a solution, as a :class:`NotConverged` that says what to check"""
    try:
        yield
    except pp.LoadflowNotConverged:
        raise NotConverged('The load flow found no solution. The loads may be too large for the lines and transformers, or a '
                           'length or impedance may be wrong.%s' % (advice_on_shunts(net) if unbalanced else '')) from None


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


# An on-load tap changer moves when the voltage is further than this from the nominal one, as part of a step.
# It has to be more than half a step. A step can change the voltage by more than its own percentage, and with
# a narrow band the tap would then go to and fro without end
TAP_BAND = 0.75


def _transformers_to_source(net):
    """``{bus: number of transformers on the way to the nearest source that holds the voltage}``. A bus
    without such a source is not in it."""
    sources = {*net.ext_grid.bus[net.ext_grid.in_service.astype(bool)],
               *net.gen.bus[net.gen.in_service.astype(bool) & net.gen.slack.astype(bool)]}
    if not sources:
        return {}

    def weight(_bus, _other, edges):
        # ``edges``: {(table, row): ...} of all connections between the two buses. Only a transformer counts
        return int(all(table in ('trafo', 'trafo3w') for table, _row in edges))
    return nx.multi_source_dijkstra_path_length(topology.create_nxgraph(net), sources, weight=weight)


class TapChanger(NamedTuple):
    """An on-load tap changer that the load flow controls. ``side``: 'hv' or 'lv', whose voltage
    it holds within ``band`` (pu) of the nominal one"""
    row: int
    side: str
    band: float


class TapPosition(NamedTuple):
    """The tap position that an on-load tap changer ended at, with its limits. ``vm_pu`` is the voltage on
    the ``side`` ('hv' or 'lv') that it controls. ``holds``: this voltage is near the nominal one"""
    position: int
    lowest: int
    highest: int
    side: str
    vm_pu: float
    holds: bool


def add_tap_controllers(power_network):
    """Transformers with an on-load tap changer get a controller for the balanced load
    flow. It holds the nominal voltage within ``TAP_BAND``. Do this once, also if the load flow is repeated.
    Returns the :class:`TapChanger` of each.

    It controls the side that the transformer supplies. That is the secondary, unless the source is on
    that side, as with a step-up transformer. On the side of the source a tap hardly changes the voltage,
    so the tap would run to its limit there."""
    net = power_network.net
    # The table has the column of the tap changers only with a transformer in it
    rows = [row for row in net.trafo.index if net.trafo.at[row, 'oltc'] and net.trafo.at[row, 'tap_step_percent']]
    distance = _transformers_to_source(net) if rows else {}
    grids = set(net.ext_grid.bus[net.ext_grid.in_service.astype(bool)])
    changers = []
    for row in rows:
        hv, lv = (distance.get(net.trafo.at[row, side], math.inf) for side in ('hv_bus', 'lv_bus'))
        changer = TapChanger(row, 'hv' if lv < hv else 'lv', TAP_BAND*abs(net.trafo.at[row, 'tap_step_percent'])/100)
        # With a grid at the controlled side there is nothing to control, and pandapower leaves the tap as set
        if net.trafo.at[row, changer.side + '_bus'] not in grids:
            control.DiscreteTapControl(net, row, 1 - changer.band, 1 + changer.band, side=changer.side, order=1)
            changers.append(changer)
    return changers


def tap_positions(power_network, changers):
    """``{ekey: TapPosition}`` of the ``changers`` (:func:`add_tap_controllers`) after the last run"""
    net, found = power_network.net, {}
    for changer in changers:
        trafo = net.trafo.loc[changer.row]
        vm_pu = net.res_bus.vm_pu[trafo[changer.side + '_bus']]
        found[power_network.ekeys['trafo', changer.row]] = TapPosition(
            int(trafo.tap_pos), int(trafo.tap_min), int(trafo.tap_max), changer.side, vm_pu, abs(vm_pu - 1) < changer.band)
    return found


def run_balanced(power_network):
    """One run of the balanced load flow of pandapower"""
    net = power_network.net
    try:
        with no_solution_in_words(net):
            pp.runpp(net, run_control=True, calculate_voltage_angles=True)
    except ControllerNotConverged:
        # Mostly a set position beyond the limits, from which the tap cannot move back. pandapower also stops after 30 steps
        elements = power_network.network.base_elements
        names = [elements[power_network.ekeys['trafo', int(controller.element_index)]].fields['ref']['value']
                 for controller in net.controller.object if not controller.is_converged(net)]
        raise NoTapPosition('The load flow found no tap position for the on-load tap changer of: %s. Check the current tap '
                            'position and its limits.' % ', '.join(names)) from None


def run_unbalanced(power_network):
    """One run of the unbalanced load flow of pandapower"""
    net = power_network.net
    # It stops with an error if a generator is a reference (ADR 0094). Without one, the part of
    # the network with the generator has no result, and the others are not affected
    net.gen['slack'] = False
    # A shunt that is out of service at the node of a grid would still change the impedance of the
    # grid in pandapower (backlog C142). So only those in service are in the table during the run
    shunts = net.shunt
    net.shunt = shunts[shunts.in_service.astype(bool)]
    try:
        with solvable(net), no_solution_in_words(net, unbalanced=True):
            pp.runpp_3ph(net, run_control=True)
        # The results have a row for every shunt, as for other elements out of service
        net.res_shunt_3ph = net.res_shunt_3ph.reindex(shunts.index)
    finally:
        net.shunt = shunts


def results(power_network, three_phase):
    """``(nodes, elements)`` of the last run: ``{gnode: {quantity: value}}`` and
    ``{ekey: (kind, {quantity: value})}``, where the kind is the pandapower table.
    Switches have no results."""
    net = power_network.net
    suffix = '_3ph' if three_phase else ''

    def values(kind, row):
        result = getattr(net, 'res_' + kind + suffix).loc[row]
        return dict(zip(result.index, result.to_numpy()))

    nodes = {gnode: values('bus', bus) for bus, gnode in power_network.nodes.items()}
    elements = {ekey: (kind, values(kind, row)) for ekey, (kind, row) in power_network.elements.items()
                if kind != 'switch'}
    return nodes, elements

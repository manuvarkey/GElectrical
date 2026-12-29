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

"""Unbalanced load flow with pandapower and the zone solver (ADR 0086 D4)"""

import logging
import math
from functools import partial

import numpy as np

from ...core.equipment import PE, N
from ..powerengine import loadflow, powerbalance, zoneexchange
from ..studyresults import NOTE_NO_DATA, NOTE_NOT_CONVERGED, NOTE_OPEN_NEUTRAL, UnsolvedZones
from .followingpowers import FollowingPowers

log = logging.getLogger(__name__)

# The two solvers agree if the voltages and currents of two passes do so within these
TOLERANCE_V = 1e-4
TOLERANCE_A = 1e-3
MAX_PASSES = 60

RETURN_CURRENTS = {N: 'i_n_ka', PE: 'i_pe_ka'}

class UnbalancedLoadFlow:
    """The unbalanced load flow of ``power_network`` (:class:`PowerNetwork`) with its
    ``return_path`` (:class:`ReturnPathModel`).

    pandapower solves the network. Its voltages and currents are kept in every zone
    where its model holds, and the zone solver adds N and PE there. The other zones
    are solved by both in turns until they agree.

    :meth:`run` can be called again after the powers in the tables of the network have
    changed, as in a time series. It then starts from the result of the last run.
    Use it in a ``with`` block: it takes what it added to the network out again."""

    def __init__(self, power_network, return_path):
        self.power_network = power_network
        self.return_path = return_path
        self.zones = None    # LoadFlowZones, made after the first run
        self.border = None   # ZoneBorder of the zones that are solved in turns
        self.failures = {}   # {nodes of a network without a result: (reason, its causes)}
        self.failed = set()  # all these nodes
        self.taken_out = []  # rows of the loads that only the zone solver has
        zoneexchange.set_connections(power_network, return_path.neutral_nodes())
        # The shunts are loads between the phases here, for pandapower and the zone solver alike
        self.following = FollowingPowers(power_network)
        self.shunts = loadflow.ShuntLoads(power_network)
        for row, load in self.shunts.rows.items():
            node = power_network.nodes[self.shunts.shunts.at[row, 'bus']]
            self.following.add(node, 'asymmetric_load', load, partial(self.shunts.phase_powers, row))

    def __enter__(self):
        return self

    def __exit__(self, *_exception):
        zoneexchange.switch(self.power_network, self.taken_out, True)
        if self.border is not None:
            self.border.remove()
        self.shunts.remove()

    def run(self):
        """``(nodes, elements)`` as :func:`loadflow.run_load_flow`, with N and PE. A node
        or element without a result (:attr:`failed`) is not in them."""
        return self.following.run(self._solve)

    def _solve(self):
        """The same with the powers that are in the tables now"""
        if self.zones is None:
            # Not before the first run, as the diversity of the busbars adds rows
            without_neutral = self.return_path.low_voltage_nodes() - self.return_path.neutral_nodes()
            self.taken_out = zoneexchange.take_out(self.power_network, without_neutral)
        self._run_pandapower()
        if self.zones is None:
            self._find_zones()
        self.failures, self.failed = {}, set()
        loads = self._loads()
        if self.border is not None:
            self._solve_in_turns(loads)
            if self.failed:
                # The other networks are not connected to those without a result
                self.border.reset(self.failed)
                self._run_pandapower()
        nodes, elements = loadflow.results(self.power_network, True)
        for ekey, power in powerbalance.grid_powers(self.power_network).items():
            elements[ekey][1].update(self._phase_powers(power))
        zoneexchange.add_powers(self.power_network, self.taken_out, elements)
        if self.failed:
            network = self.power_network.network
            nodes = {gnode: values for gnode, values in nodes.items() if gnode not in self.failed}
            elements = {ekey: flow for ekey, flow in elements.items() if not self.failed & set(network.element_nodes(ekey))}
        self._add_return_conductors(loads, nodes, elements)
        return nodes, elements

    def _run_pandapower(self):
        """One run of pandapower, which has to contain the power of every element"""
        loadflow.run_unbalanced(self.power_network)
        powerbalance.check_power(self.power_network)

    def _loads(self):
        """All loads as the zone solver has them"""
        return (zoneexchange.network_loads(self.power_network)
                + zoneexchange.network_loads(self.power_network, only=self.taken_out))

    def _find_zones(self):
        """The zones to solve, from the first run of pandapower"""
        network = self.power_network
        voltages = network.net.res_bus_3ph['vm_a_pu']
        supplied = {node for bus, node in network.nodes.items() if not math.isnan(voltages.at[bus])}
        self.zones = self.return_path.load_flow_zones(self._loads(), supplied,
                                                      zoneexchange.source_data(network))
        solved = {node for group in self.zones.solved for node in group.solved_nodes}
        if solved:
            lines = [ekey for group in self.zones.solved for ekey, index in group.lines.items()
                     if group.sections[index][0] in solved]
            self.border = zoneexchange.ZoneBorder(network, solved, lines)

    def unsolved(self):
        """``[UnsolvedZones]``: the parts of the network without a result in the last run"""
        network = self.power_network.network

        def at(nodes, ekeys):
            return tuple(sorted(ekey for ekey in ekeys if nodes & set(network.element_nodes(ekey))))

        busbars = [ekey for ekey, element in network.base_elements.items() if element.code == 'element_busbar']
        loads = [ekey for ekey, (kind, _row) in self.power_network.elements.items() if kind.startswith('asymmetric')]
        found = []
        for part, (reason, causes) in self.failures.items():
            solved = {node for group in self.zones.solved for node in group.solved_nodes & part}
            if reason == NOTE_OPEN_NEUTRAL:
                causes = at(causes, loads)
            found.append(UnsolvedZones(reason, at(solved, busbars), tuple(sorted(causes)), tuple(sorted(part)),
                                       at(part, self.power_network.elements)))
        return found

    # Zones solved in turns

    def _fail(self, group, reason, causes=()):
        """No result for all that is supplied together with ``group``, as it gets a wrong
        current from it"""
        part = zoneexchange.supplied_together(self.power_network, group.solved_nodes)
        self.failures[frozenset(part)] = (reason, set(causes))
        self.failed |= part

    def _solve_in_turns(self, loads):
        """Repeat pandapower and the zone solver until both have the same voltages and
        currents at the border. The networks for which that fails are in ``failures``."""
        border = self.border
        in_pandapower = zoneexchange.network_loads(self.power_network)
        for group in self.zones.solved:
            open_neutral = group.nodes_with_open_neutral(loads)
            if open_neutral:
                self._fail(group, NOTE_OPEN_NEUTRAL, open_neutral)
        for count in range(MAX_PASSES):
            groups = [group for group in self.zones.solved if not group.nodes & self.failed]
            if not groups:
                return
            # Step 1: what pandapower has at the border
            voltages = border.voltages()
            currents = border.terminal_currents(voltages, in_pandapower)
            outside = self._sums(currents)
            # Step 2: the zones, each source as a voltage behind its impedance
            zone_voltages, zone_currents = np.array(voltages), dict(currents)
            for group in groups:
                if not self._solve_group(group, loads, voltages, currents):
                    self._fail(group, NOTE_NOT_CONVERGED)
                elif not group.phases_agree():
                    self._fail(group, NOTE_NO_DATA, group.lines_without_data)
                else:
                    for node, ekey, side in currents:
                        if node in group.solved_nodes:
                            zone_voltages[border.index[node]] = group.phase_voltages(node)
                            if side != 'hv':
                                zone_currents[node, ekey, side] = group.source_currents(node, ekey)
            taken = self._sums(zone_currents)
            # Step 3: compare, and pass the difference on to pandapower
            dv = np.abs(zone_voltages - voltages).max(axis=1)
            di = np.abs(taken - outside).max(axis=1)
            away = (dv > TOLERANCE_V) | (di > TOLERANCE_A + 1e-6*np.abs(outside).max(axis=1))
            for node, row in border.index.items():
                away[row] &= node not in self.failed
            if not away.any():
                log.info('UnbalancedLoadFlow - zones solved after %d passes', count + 1)
                return
            border.correct(voltages, outside, zone_voltages, taken)
            try:
                self._run_pandapower()
            except loadflow.NotConverged:
                break
        for group in self.zones.solved:
            if any(away[border.index[node]] for node in group.sources):
                self._fail(group, NOTE_NOT_CONVERGED)

    def _sums(self, currents):
        """The currents of the terminals added up for each border node"""
        total = np.zeros((len(self.border.rows), 3), dtype=complex)
        for (node, _ekey, _side), current in currents.items():
            total[self.border.index[node]] += current
        return total

    def _solve_group(self, group, loads, voltages=None, currents=None):
        """Solve a group of zones with the last result of pandapower"""
        emfs, taken = {}, {}
        for (node, ekey, side), current in (currents or {}).items():
            if side == 'hv':
                taken[node] = taken.get(node, 0) - current
            elif node in group.sources:
                z = group.source(node, ekey).z1
                emfs[node, ekey] = voltages[self.border.index[node]] + z*current
        lines = [ekey for ekey, index in group.lines.items() if group.sections[index][0] not in group.solved_nodes]
        return group.solve(loads, emfs, taken, zoneexchange.line_current_sums(self.power_network, lines))

    # Results

    def _add_return_conductors(self, loads, nodes, elements):
        """Put N and PE of all zones, and the phases of the zones solved in turns, into
        the results"""
        # pandapower gives a neutral current for each line. It is the sum of the
        # phase currents, also where the line has no neutral
        for kind, values in elements.values():
            if kind == 'line':
                values.pop('i_n_ka', None)
        for group in self.zones.groups:
            if group.nodes & self.failed:
                continue
            if not group.solved_nodes and not self._solve_group(group, loads):
                log.warning('UnbalancedLoadFlow - N and PE of nodes %s not solved', sorted(group.nodes)[:5])
                for ekey in group.lines_with_neutral:
                    elements[ekey][1]['i_n_ka'] = None
                continue
            for node, (u_n_pe, u_pe) in group.protective_voltages().items():
                if node in group.solved_nodes:
                    nodes[node].update(self._node_values(group, node))
                nodes[node].update({name: np.float64(value) for name, value in (('u_n_pe_v', u_n_pe), ('u_pe_v', u_pe))
                                    if value is not None})
            for node, ekeys in group.sources.items():
                for ekey in ekeys:
                    if elements[ekey][0] == 'ext_grid':
                        elements[ekey][1].update(self._grid_values(group, node, ekey))
            for ekey, currents in group.return_currents().items():
                if group.sections[group.lines[ekey]][0] in group.solved_nodes:
                    elements[ekey] = ('line', self._line_values(group, ekey))
                elements[ekey][1].update({RETURN_CURRENTS[c]: None if value is None else np.float64(value/1e3)
                                          for c, value in currents.items()})

    @staticmethod
    def _grid_values(group, node, ekey):
        """Power of a grid at a node of a zone solved in turns. pandapower's own value
        contains the added loads."""
        return UnbalancedLoadFlow._phase_powers(group.phase_voltages(node)*np.conj(group.source_currents(node, ekey))/1e6)

    @staticmethod
    def _phase_powers(power):
        """The power (MVA) of the three phases in the words of pandapower"""
        return {name % phase: value for k, phase in enumerate('abc')
                for name, value in (('p_%s_mw', power[k].real), ('q_%s_mvar', power[k].imag))}

    def _node_values(self, group, node):
        """Voltages of a node in the words of pandapower, from the zone solver"""
        base = self.power_network.node_voltages[node]*1e3/math.sqrt(3)
        voltages = group.phase_voltages(node)/base
        turn = np.exp(2j*np.pi/3)
        v1, v2 = (voltages @ [1, turn, turn**2])/3, (voltages @ [1, turn**2, turn])/3
        values = {'unbalance_percent': abs(v2/v1)*100}
        for phase, voltage in zip('abc', voltages):
            values['vm_%s_pu' % phase] = abs(voltage)
            values['va_%s_degree' % phase] = np.degrees(np.angle(voltage))
        return values

    def _line_values(self, group, ekey):
        """Values of a line in the words of pandapower, from the zone solver"""
        index = group.lines[ekey]
        u, _w, _section = group.sections[index]
        start = group.phase_voltages(u)
        into, out, losses = group.line_flow(index)
        s_from = start*np.conj(into)/1e6
        size = np.maximum(np.abs(into), np.abs(out))
        # The losses are those of all conductors, N and PE included. They are
        # divided over the phases by the square of their currents
        share = size**2/max(np.sum(size**2), 1e-12)
        limit = self.power_network.line_limit_ka(ekey)
        values = {}
        for k, phase in enumerate('abc'):
            values.update({'p_%s_from_mw' % phase: s_from[k].real, 'q_%s_from_mvar' % phase: s_from[k].imag,
                           'pl_%s_mw' % phase: losses*share[k]/1e6, 'i_%s_ka' % phase: size[k]/1e3,
                           'loading_%s_percent' % phase: size[k]/1e3/limit*100})
        values['loading_percent'] = max(values['loading_%s_percent' % phase] for phase in 'abc')
        return values

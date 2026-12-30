#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
# diversity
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

"""The diversity factors of busbars in a load flow.

A busbar with a diversity factor DF takes the part (1 - DF) of the power of the loads
below it off its feeder. The loads stay as they are, and the busbar gets static generators
that give this part back.

In an unbalanced run the part has to be given back in the phases in which it flows at the
busbar. Behind a Dyn transformer a load on one phase is a current in two phases of the
primary. So the part is taken as the same load, connected to the busbar through transformers
without impedance. This is what a busbar on the side of the load does as well: it takes the load
off as if it were connected to the busbar itself, without the lines between them."""

import cmath
import math
from functools import cached_property
from typing import NamedTuple

import networkx as nx
import numpy as np

from ...core import constants
from ..noresult import NoResult
from ..powerengine import loadflow
from ..powerengine.translation import phase_parts

TOLERANCE_MVA = 1e-8  # that of pandapower for the power at a node
MAX_PASSES = 50
TURN = cmath.exp(2j*math.pi/3)
TO_PHASES = np.array([[1, 1, 1], [1, TURN**2, TURN], [1, TURN, TURN**2]])  # from zero, positive and negative sequence
# Vector groups that pass the zero sequence on. The others have a winding without a neutral
ZERO_SEQUENCE_GROUPS = ('YNyn',)


class DifferentTransformers(NoResult):
    """A load is fed through transformers that do not turn its currents the same way"""


class Transfer(NamedTuple):
    """What the transformers between a busbar and a load do to voltages and currents.
    Impedance and ratio do not count."""
    shift_degree: float  # angle of the voltage at the busbar, seen from that at the load
    zero_sequence: bool  # it passes all of them

    def then(self, other):
        """This transfer and another one behind it"""
        return Transfer((self.shift_degree + other.shift_degree) % 360, self.zero_sequence and other.zero_sequence)

    def factors(self):
        """The voltage of each sequence (zero, positive, negative) behind the transformers, as a
        multiple of that at the busbar"""
        turn = cmath.exp(-1j*math.radians(self.shift_degree))
        return np.array([turn if self.zero_sequence else 0, turn, turn.conjugate()])

    def power_at_busbar(self, voltage, connection, power):
        """The power of a load, for each phase at the busbar, or for AB, BC and CA if the
        transformers do not pass the zero sequence.

        ``voltage``: the three phases at the busbar. ``connection`` and ``power`` are those of the
        load: three phases ('wye') or between them ('delta')."""
        # Step 1: the voltage at the load, and its currents
        factors = self.factors()
        behind = TO_PHASES @ (factors*np.linalg.solve(TO_PHASES, voltage))
        across = behind - np.roll(behind, -1) if connection == 'delta' else behind
        current = np.conj(power/across)
        if connection == 'delta':
            current = current - np.roll(current, 1)
        # Step 2: the currents at the busbar. An ideal transformer keeps the power, so they turn back
        current = TO_PHASES @ (np.conj(factors)*np.linalg.solve(TO_PHASES, current))
        # Step 3: the power. Without a zero sequence the currents add up to 0, so they can flow
        # between the phases, where no neutral is needed
        if self.zero_sequence:
            return voltage*np.conj(current)
        return (voltage - np.roll(voltage, -1))*np.conj(current - np.roll(current, -1))/3


SAME_PHASES = Transfer(0, True)


class Part(NamedTuple):
    """What a busbar takes off for all loads with the same connection and :class:`Transfer`"""
    gnode: int
    connection: str
    transfer: Transfer


def busbars_passed_by(network):
    """``{busbar: {load, ...}}``: the busbars with a diversity factor, and loads that they feed only in
    part, as there is also a way from a source to the load that does not pass the busbar: in a ring, or with
    sources in parallel. The part that flows at the busbar is not known, so its factor cannot be used (C38)."""
    topology, found = network.topology, {}
    loads = [ekey for ekey, element in network.base_elements.items() if element.code in constants.LOAD_ELEMENT_CODES]
    for ekey, element in network.base_elements.items():
        node = network.element_nodes(ekey)[0] if element.code == 'element_busbar' else None
        if node is None or network.gnode_df_mapping[node] == 1:
            continue
        around = topology.supplied_without(node)
        partly = {load for load in loads if network.element_nodes(load)[0] in around and node in topology.nodes_above(load)}
        if partly:
            found[ekey] = partly
    return found


class Diversity:
    """What the diversity factors of all busbars take off in the network ``power_network``
    (:class:`PowerNetwork`), for a balanced run or an unbalanced one (``three_phase``)."""

    def __init__(self, power_network, three_phase):
        self.power_network = power_network
        self.network = power_network.network
        self.three_phase = three_phase
        self.factors = {**self.network.gnode_df_mapping, **{
            self.network.element_nodes(ekey)[0]: 1 for ekey in busbars_passed_by(self.network)}}
        self.behind = {}  # {ekey of a single-phase transformer: [(gnode, P, Q)]}, at the busbars of its circuit
        self._turned = []  # [(Part, power, row)] whose power follows from the voltage of the busbar
        for part, power in self._parts().items():
            self._add(part, power)

    # What is taken off

    def _parts(self):
        """``{Part: power}`` of all busbars. The power (MVA) is that of the three phases in an
        unbalanced run, and otherwise the total."""
        parts = {}
        factors = self.factors
        topology = self.network.topology
        for ekey, element in self.network.base_elements.items():
            if element.code != 'element_busbar':
                continue
            busbar = self.network.element_nodes(ekey)[0]
            for load in topology.nearest_below(ekey, codes=constants.LOAD_ELEMENT_CODES):
                if not self._feeds(ekey, load):
                    continue
                # Step 1: the share of the load that this busbar takes off. It sees only what
                # the busbars between them leave
                between = topology.nodes_between(busbar, self.network.element_nodes(load)[0]) - {busbar}
                left = np.prod([factors[gnode] for gnode in between])
                share = left*(1 - factors[busbar])
                # Step 2: the power, and how it flows at the busbar. A balanced run needs the total only
                power = self._load_power(load)
                if self.three_phase:
                    connection, transfer = self._connection(ekey, load)
                else:
                    connection, transfer = 'wye', SAME_PHASES
                    power = power.sum()
                # Step 3: add it to what the busbar takes off in the same way for other loads
                part = Part(busbar, connection, transfer)
                parts[part] = parts.get(part, 0) + share*power
        return parts

    def _load_power(self, ekey):
        """Power (MVA) that a load draws from each phase, or from AB, BC and CA. One behind a
        single-phase transformer draws it from the phases that the transformer is connected to."""
        circuit = self._two_wire_circuit(ekey)
        if circuit is None:
            p, q = loadflow.element_power(self.power_network, ekey)
            power = np.array(p) + 1j*np.array(q)
            if len(power) == 1:
                return np.ones(3)*power/3  # one value for the three phases together
            return power
        two_wire = self.network.two_wire
        own = two_wire.of_node(self.network.element_nodes(ekey)[0])
        power = sum(load.s_va for load in two_wire.loads(own).get(ekey, ()))/1e6
        phase = circuit.data.phase
        if phase not in constants.PHASES_REDUCED:
            phase = None  # not set
        return power*np.array(phase_parts(phase), dtype=complex)

    def _two_wire_circuit(self, load):
        """The :class:`TwoWireCircuit` that connects a load to the three phase network, or
        None. Of circuits one behind another it is the first."""
        two_wire, node = self.network.two_wire, self.network.element_nodes(load)[0]
        circuit, seen = None, set()
        while two_wire.of_node(node) is not None and node not in seen:
            seen.add(node)
            circuit = two_wire.of_node(node)
            node = circuit.primary
        return circuit

    def _feeding_node(self, load):
        """The node of the three phase network from which a load gets its power"""
        circuit = self._two_wire_circuit(load)
        return self.network.element_nodes(load)[0] if circuit is None else circuit.primary

    def _feeds(self, busbar, load):
        """True if the load flow has the current of a load at a busbar. It has none if the only way
        is a single-phase transformer that is not calculated, as its circuit has another supply."""
        node = self.network.element_nodes(busbar)[0]
        if self.network.two_wire.of_node(node) is not None:
            return True  # the load is in the same circuit or behind it
        zone_of, graph = self._zones
        return nx.has_path(graph, zone_of[node], zone_of[self._feeding_node(load)])

    def _between_phases(self, ekey):
        """True for a load that is connected between the phases: a single phase load between
        two phases, an asymmetric load in delta, and a load of three equal phases without
        a neutral"""
        circuit = self._two_wire_circuit(ekey)
        if circuit is not None:
            return '-' in (circuit.data.phase or '')
        table, row = self.power_network.elements[ekey]
        # The network has the connection of every load, also that of an asymmetric load in
        # delta (C112) and of loads that no neutral reaches (zoneexchange.set_connections)
        return self.power_network.net[table].at[row, 'type'] == 'delta'

    def _connection(self, busbar, load):
        """``(connection, transfer)`` of a load, seen from a busbar"""
        connection = 'delta' if self._between_phases(load) else 'wye'
        node = self.network.element_nodes(busbar)[0]
        if self.factors[node] == 1:
            return connection, SAME_PHASES  # nothing is taken off, so the transformers do not matter
        if self.network.two_wire.of_node(node) is not None:
            return connection, SAME_PHASES  # both are behind the same single-phase transformer
        return connection, self._transfer(busbar, self._feeding_node(load))

    # The transformers between a busbar and a load

    def _transfer(self, busbar, node):
        """The :class:`Transfer` from a busbar to the node of a load, on the way with the
        fewest transformers"""
        zone_of, graph = self._zones
        start = zone_of[self.network.element_nodes(busbar)[0]]
        # Step 1: every such way, with every choice between parallel transformers. The transfers of
        # the transformers on it are put one behind another
        found = set()
        for way in nx.all_shortest_paths(graph, start, zone_of[node]):
            transfers = {SAME_PHASES}
            for zone, following in zip(way, way[1:]):
                steps = set()
                for ekey in graph[zone][following]:
                    primary = zone_of[self.network.element_nodes(ekey)[0]]
                    steps.add(self._transformer_transfer(ekey, from_primary=zone == primary))
                transfers = {before.then(step) for before in transfers for step in steps}
            found |= transfers
        # Step 2: all have to agree
        if len(found) > 1:
            raise DifferentTransformers(
                'The diversity factor of the busbar %s cannot be used in an unbalanced load flow. Transformers with a different '
                'vector group or phase shift feed the same loads below it.' % self.network.base_elements[busbar].fields['ref']['value'])
        return found.pop()

    @cached_property
    def _zones(self):
        """``(zone of each node, graph)``: nodes joined without transformers are one zone. The
        graph joins the zones, with an edge for each transformer, whose key is its ekey."""
        edges = list(self.network.graph_with_status.edges(data=True))
        joined = nx.Graph()
        joined.add_nodes_from(self.network.graph_with_status)
        joined.add_edges_from((u, v) for u, v, data in edges if data['code'] not in constants.TRAFO_ELEMENT_CODES)
        zone_of = {node: zone for zone, nodes in enumerate(nx.connected_components(joined)) for node in nodes}
        graph = nx.MultiGraph()
        graph.add_nodes_from(zone_of.values())
        graph.add_edges_from((zone_of[u], zone_of[v], data['key']) for u, v, data in edges
                             if data['code'] in ('element_transformer', 'element_transformer3w'))
        return zone_of, graph

    def _transformer_transfer(self, ekey, from_primary):
        """The :class:`Transfer` of one transformer, from its primary to its secondary or back"""
        data = self.power_network.equipment[self.power_network.elements[ekey]]
        shift = data.shift_degree if from_primary else -data.shift_degree
        return Transfer(shift % 360, data.vector_group in ZERO_SEQUENCE_GROUPS)

    # In the network

    def _add(self, part, power):
        """Give a part back at its busbar"""
        circuit = self.network.two_wire.of_node(part.gnode)
        if circuit is not None:
            # It belongs to the circuit behind a single-phase transformer
            power = np.sum(power)
            self.behind.setdefault(circuit.ekey, []).append((part.gnode, power.real, power.imag))
        elif part.transfer == SAME_PHASES:
            loadflow.add_injection(self.power_network, part.gnode, power, part.connection)
        else:
            connection = 'wye' if part.transfer.zero_sequence else 'delta'
            given_back = part.transfer.power_at_busbar(np.array([1, TURN**2, TURN]), part.connection, power)
            row = loadflow.add_injection(self.power_network, part.gnode, given_back, connection)
            self._turned.append((part, power, row))

    def repeated(self, run):
        """``run`` as a function that repeats it until the power given back fits to the
        voltages of the busbars. ``run()`` gives ``(nodes, elements)`` of a load flow."""
        def repeat():
            for _ in range(MAX_PASSES):
                nodes, elements = run()
                if self._update(nodes) <= TOLERANCE_MVA:
                    return nodes, elements
            raise loadflow.NotConverged('The load flow found no solution with the diversity factors of the busbars.')
        return repeat if self._turned else run

    def _update(self, nodes):
        """Work out the powers given back from the voltages in ``nodes``. Returns the
        largest change (MVA)."""
        changes = [0]
        for part, power, row in self._turned:
            values = nodes.get(part.gnode)
            if values is None or math.isnan(values['vm_a_pu']):
                continue  # no result or no supply
            size = np.array([values['vm_%s_pu' % c] for c in 'abc'])
            angle = np.radians([values['va_%s_degree' % c] for c in 'abc'])
            given_back = part.transfer.power_at_busbar(size*np.exp(1j*angle), part.connection, power)
            changes.append(loadflow.set_injection(self.power_network, row, given_back))
        return max(changes)

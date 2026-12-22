#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
# topology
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

"""Lookups in the network graph (ADR 0065)

:class:`NetworkTopology` answers where an element is in the network: which
of its nodes face the source, which devices are above it, which loads are
below it, which busbar is at a node. Every answer is worked out once and
remembered.

It owns no connectivity. The elements, their nodes and the graphs belong to
:class:`NetworkModel`; this class reads them. It is valid for the graph it
was made for: ``NetworkModel.topology`` gives a new one once the graph is
built again. The answers are shared between callers, so they are read-only.

"Above" is towards a source and "below" is towards the loads. The searches
follow the elements in service unless ``in_service`` is False.
"""

import functools
import itertools
from collections import namedtuple
from types import MappingProxyType

from ..core import constants
from .protectionduty import is_rcd, only_switches

# Nodes of an element towards the source and towards the loads. An element
# fed from both ends has both nodes on the source side and none on the other
Sides = namedtuple('Sides', 'source load')

# What :meth:`NetworkTopology.devices_above` looks for
NEAREST = 'nearest'          # the next device, even one without a tripping curve
CLEARING = 'clearing'        # the next device that is there to clear a fault
LINE_CURVE = 'line curve'    # the next device that has a line protection curve
RCD = 'rcd'                  # every RCD up to the first transformer


# Graph helpers

def edge_elements(graph, u, v):
    """Edge data of every element between nodes ``u`` and ``v`` of a
    network multigraph ([] if none), in key order"""
    edges = graph.get_edge_data(u, v) or {}
    return [edges[k] for k in sorted(edges)]


def node_graph(graph):
    """Simple graph with the nodes and node pairs of a network multigraph.
    Path searches run on it: on the multigraph every combination of parallel
    elements would be a path of its own, which grows as 2**n with n parallel
    pairs in series. The searches then look at all the elements of each node
    pair together (:func:`edge_elements`)."""
    import networkx as nx  # lazy: keeps networkx off the backend start path
    return nx.Graph(graph)


def remembered(method):
    """Keep each answer of a :class:`NetworkTopology` method for the next
    call with the same arguments. The arguments must be hashable (code lists
    as tuples)."""
    name = method.__name__

    @functools.wraps(method)
    def wrapper(self, *args, **kwargs):
        key = (name, args, tuple(sorted(kwargs.items())))
        if key not in self._answers:
            self._answers[key] = method(self, *args, **kwargs)
        return self._answers[key]
    return wrapper


class NetworkTopology:
    """Where the elements of a :class:`NetworkModel` are in its graph (see
    the module docstring)"""

    def __init__(self, network):
        self.network = network
        # The data these answers are for (see is_current)
        self._made_for = self._data_of(network)
        self._answers = dict()

    @staticmethod
    def _data_of(network):
        return (network.base_elements, network.gnode_element_mapping_inverted, network.graph,
                network.graph_with_status, network.graph_source_nodes, network.graph_source_nodes_with_status,
                network.graph_sink_nodes)

    def is_current(self):
        """False once the network's elements or graphs were built again"""
        return all(ours is theirs for ours, theirs in zip(self._made_for, self._data_of(self.network)))

    # Busbars

    @remembered
    def busbars_by_node(self):
        """``{gnode: (busbar ekey, ...)}``, the keys sorted"""
        results = dict()
        for ekey, element in sorted(self.network.base_elements.items()):
            gnodes = self.network.element_nodes(ekey)
            if element.code == 'element_busbar' and gnodes:
                results.setdefault(gnodes[0], []).append(ekey)
        return MappingProxyType({gnode: tuple(ekeys) for gnode, ekeys in results.items()})

    def busbar_at(self, gnode):
        """Key of the (first) busbar at a node, or None"""
        busbars = self.busbars_by_node().get(gnode)
        return busbars[0] if busbars else None

    # Nodes on the way to the sources

    def _graph(self, in_service):
        """``(graph, source terminal nodes)`` to search in"""
        network = self.network
        if in_service:
            return network.graph_with_status, network.graph_source_nodes_with_status
        return network.graph, network.graph_source_nodes

    @remembered
    def _node_graph(self, in_service):
        return node_graph(self._graph(in_service)[0])

    def _paths(self, start, end, in_service):
        """All node paths from ``start`` to ``end`` (none if either is not in
        the graph)"""
        import networkx as nx  # lazy: keeps networkx off the backend start path
        try:
            yield from nx.all_simple_paths(self._node_graph(in_service), start, end)
        except nx.NodeNotFound:
            return

    @remembered
    def nodes_between(self, gnode1, gnode2, in_service=True):
        """Every node on a path between two nodes, both included"""
        return frozenset(itertools.chain.from_iterable(self._paths(gnode1, gnode2, in_service)))

    @remembered
    def nodes_above(self, ekey, source_node=None, in_service=True):
        """Every node on a path from an element to the sources (or to one
        ``source_node``), its own nodes on the way included"""
        graph, sources = self._graph(in_service)
        gnodes = self.network.element_nodes(ekey)
        g0 = gnodes[0]
        result = set()
        for source in ([source_node] if source_node else sources):
            result.update(itertools.chain.from_iterable(self._paths(g0, source, in_service)))
        # The search starts at the first node. If only the element itself is
        # connected there, that node is on its load side
        if result and not set(graph.adj[g0]) - set(gnodes):
            result.remove(g0)
        return frozenset(result)

    @remembered
    def sides(self, ekey):
        """:class:`Sides` of an element. An element with one node has it on
        both sides."""
        gnodes = frozenset(self.network.element_nodes(ekey))
        if len(gnodes) <= 1:
            return Sides(gnodes, gnodes)
        source = self.nodes_above(ekey) & gnodes
        return Sides(source, gnodes - source)

    def fault_nodes(self, ekey):
        """Nodes where a fault of the circuit is taken: :meth:`check_nodes`,
        or all nodes of an element fed from both ends"""
        return self.check_nodes(ekey) or tuple(self.network.element_nodes(ekey))

    @remembered
    def check_nodes(self, ekey):
        """Nodes whose fault current is used to check the protection of a
        line or load (sorted): the supply node of a load and the far end of
        a line, as in the disconnection rules"""
        sides = self.sides(ekey)
        is_load = self.network.base_elements[ekey].code in constants.LOAD_ELEMENT_CODES
        return tuple(sorted(sides.source if is_load else sides.load))

    # Elements above and below

    def _first_matches(self, graph, u, v, codes, results):
        """Add the elements of ``codes`` (all if None) between ``u`` and
        ``v`` to ``results``. Returns True if the search stops here: every
        element of the pair matched. Where one in parallel does not match
        (a closed bypass switch across a breaker), a route continues past
        it, so the search goes on. This gives the same result as following
        each parallel element as a path of its own."""
        data = edge_elements(graph, u, v)
        matched = 0
        for item in data:
            element = self.network.base_elements[item['key']]
            if codes is None or element.code in codes:
                results[item['key']] = element
                matched += 1
        return matched == len(data)

    @remembered
    def nearest_above(self, ekey, codes=None, in_service=True):
        """``{ekey: element}``: the first element of ``codes`` (a tuple; any
        if None) on each way to a source"""
        graph, sources = self._graph(in_service)
        sinks = self.network.graph_sink_nodes
        gnodes = self.network.element_nodes(ekey)
        results = dict()
        # Nothing is above a source
        if self.network.base_elements[ekey].code not in constants.SUPPLY_ELEMENT_CODES:
            for source in sources:
                for path in self._paths(gnodes[0], source, in_service):
                    for u, v in zip(path, path[1:]):
                        # A load ends the way
                        if {u, v} & sinks:
                            break
                        # Skip the element's own node pair; at a source there
                        # is no need to check for it
                        if {u, v} & sources or not {u, v}.issubset(gnodes):
                            if self._first_matches(graph, u, v, codes, results):
                                break
        return MappingProxyType(results)

    @remembered
    def all_above(self, ekey, codes, stop_codes=(), in_service=True):
        """``{ekey: element}``: all elements of ``codes`` on the ways to the
        sources, not only the first. A way ends at a load or at an element of
        ``stop_codes`` (for example transformers, to stay inside one voltage
        level)."""
        graph, sources = self._graph(in_service)
        sinks = self.network.graph_sink_nodes
        gnodes = self.network.element_nodes(ekey)
        results = dict()
        if graph is None or not gnodes or gnodes[0] not in graph:
            return MappingProxyType(results)
        for source in sources:
            for path in self._paths(gnodes[0], source, in_service):
                for u, v in zip(path, path[1:]):
                    if {u, v} & sinks:
                        break
                    # Each element in parallel: stop elements end their route,
                    # the way goes on while one of them is not a stop element
                    goes_on = False
                    for item in edge_elements(graph, u, v):
                        key = item['key']
                        element = self.network.base_elements[key]
                        if element.code in stop_codes:
                            continue
                        goes_on = True
                        # Skip the edges of the element itself
                        if key != ekey and not {u, v}.issubset(gnodes) and element.code in codes:
                            results[key] = element
                    if not goes_on:
                        break
        return MappingProxyType(results)

    @remembered
    def nearest_below(self, ekey, codes=None, in_service=True):
        """``{ekey: element}``: the first element of ``codes`` (a tuple; any
        if None) on each way to a load"""
        graph, sources = self._graph(in_service)
        sinks = self.network.graph_sink_nodes
        gnodes = self.network.element_nodes(ekey)
        code = self.network.base_elements[ekey].code
        results = dict()
        # Nothing is below a load
        if len(gnodes) == 1 and code not in (*constants.SUPPLY_ELEMENT_CODES, 'element_busbar'):
            return MappingProxyType(results)
        for source in sources:
            # Step 1: where to start, and the nodes towards this source, which
            # the ways to the loads must not use
            if code in constants.SUPPLY_ELEMENT_CODES:
                upstream, starts = frozenset(), [gnodes[0]]
            elif code == 'element_busbar':
                upstream = self.nodes_above(ekey, source, in_service) - {gnodes[0]}
                starts = [gnodes[0]]
            else:
                upstream = self.nodes_above(ekey, source, in_service)
                if not upstream:   # not fed from this source
                    continue
                starts = [gnode for gnode in gnodes if gnode not in upstream]
            # Step 2: follow the ways to the loads
            for start in starts:
                for path in self._paths(start, sinks, in_service):
                    if upstream.intersection(path):
                        continue
                    for u, v in zip(path, path[1:]):
                        # A source ends the way
                        if {u, v} & sources:
                            break
                        # Skip the element's own node pair; at a load there is
                        # no need to check for it
                        if {u, v} & sinks or not {u, v}.issubset(gnodes):
                            if self._first_matches(graph, u, v, codes, results):
                                break
        return MappingProxyType(results)

    def devices_above(self, ekey, role=NEAREST):
        """``{ekey: element}``: the protective devices above an element.

        * :data:`NEAREST`: the next one on each way to a source. It may have
          no tripping curve (a contactor without a relay).
        * :data:`CLEARING`: the next one that is there to clear a fault. A
          contactor without a relay only switches, so the search goes on above
          it. A breaker or fuse without a curve is still found: its curve is
          missing data, and the checks must say so.
        * :data:`LINE_CURVE`: the next one with a line protection curve. A
          device without one does not clear a short circuit, so the search
          goes on above it.
        * :data:`RCD`: every residual current device up to the first
          transformer.

        The curves and types are read each time, not remembered: they are
        inputs of the devices, not part of the graph."""
        if role == RCD:
            breakers = self.all_above(ekey, ('element_circuitbreaker',), constants.TRAFO_ELEMENT_CODES)
            return {key: element for key, element in breakers.items() if is_rcd(element)}
        nearest = self.nearest_above(ekey, constants.PROTECTION_ELEMENT_CODES)
        if role == NEAREST:
            return nearest
        # The other two roles pass over some devices and go on above them
        if role == CLEARING:
            passed_over = only_switches
        else:
            def passed_over(element):
                return getattr(element, 'line_protection_model', None) is None
        found, seen = dict(), {ekey}
        pending = list(nearest.items())
        while pending:
            key, element = pending.pop(0)
            if key in seen:
                continue
            seen.add(key)
            if passed_over(element):
                pending.extend(self.nearest_above(key, constants.PROTECTION_ELEMENT_CODES).items())
            else:
                found[key] = element
        return found

    @remembered
    def transformers_between(self, gnode, device_key):
        """The ways from a node up to a device, each as a tuple of the keys of
        the transformers on it, in order: a set, empty if the device is not
        between the node and a source."""
        graph, sources = self._graph(True)
        sinks = self.network.graph_sink_nodes
        ways = set()
        for source in sources:
            for path in self._paths(gnode, source, True):
                # Transformers in parallel make a way each
                so_far = [()]
                for u, v in zip(path, path[1:]):
                    if {u, v} & sinks:
                        break
                    keys = [item['key'] for item in edge_elements(graph, u, v)]
                    if device_key in keys:
                        ways.update(so_far)
                        break
                    transformers = [key for key in keys
                                    if self.network.base_elements[key].code in constants.TRAFO_ELEMENT_CODES]
                    if transformers:
                        so_far = [way + (key,) for way in so_far for key in transformers]
        return frozenset(ways)

    # Zones

    @remembered
    def zone_graph(self, in_service=False, cut_codes=constants.TRAFO_ELEMENT_CODES, cut_keys=frozenset()):
        """The network graph without the elements of ``cut_codes`` and
        ``cut_keys``; None before the graph is built.

        By default the cut is at transformers, so each connected part is one
        voltage level. Every global node is kept, also unconnected ones."""
        import networkx as nx  # lazy: keeps networkx off the backend start path
        graph = self._graph(in_service)[0]
        if graph is None:
            return None
        graph = graph.copy()
        graph.add_nodes_from(self.network.global_nodes)
        # Cut only the edges of those elements: a parallel element keeps its own
        graph.remove_edges_from([(u, v, k) for u, v, k, data in graph.edges(keys=True, data=True)
                                 if data.get('code') in cut_codes or data.get('key') in cut_keys])
        return nx.freeze(graph)

    @remembered
    def zones(self, in_service=False, cut_codes=constants.TRAFO_ELEMENT_CODES, cut_keys=frozenset()):
        """Connected parts of :meth:`zone_graph` as node sets, sorted by their
        lowest node. They include the graph's terminal nodes of sources and
        loads."""
        import networkx as nx  # lazy: keeps networkx off the backend start path
        graph = self.zone_graph(in_service, cut_codes, cut_keys)
        if graph is None:
            return ()
        return tuple(frozenset(nodes) for nodes in sorted(nx.connected_components(graph), key=min))

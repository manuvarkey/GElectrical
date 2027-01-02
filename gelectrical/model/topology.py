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
below it, which busbar is at a node. Most answers are kept after the first
search, as the same question is asked many times in one analysis.

The elements, their nodes and the graphs belong to :class:`NetworkModel`. This
class only reads them. If the graph is built again, the kept answers are out of
date, so ``NetworkModel.topology`` then returns a new object. Several callers
get the same answer object, so the answers are read-only.

"Above" is towards a source and "below" is towards the loads. The searches
follow the elements in service unless ``in_service`` is False.
"""

import functools
import itertools
from collections import namedtuple
from types import MappingProxyType
from typing import NamedTuple

from ..core import constants
from ..core.protection import only_earth_faults, releases
from .protectionduty import is_rcd

# The nodes of an element, split into those towards the source and those towards
# the loads. If an element is fed from both ends, both nodes are on the source
# side and the load side is empty.
Sides = namedtuple('Sides', 'source load')


class SupplyPart(NamedTuple):
    """A part of the network that lines, transformers and closed switches join, with the keys of
    what feeds it: the elements in service only"""
    nodes: frozenset
    grids: tuple
    generators: tuple
    inverters: tuple

    @property
    def sources(self):
        """The grids and generators. Either of them can hold the voltage, an inverter cannot"""
        return self.grids + self.generators


# The devices that start and end a circuit (:meth:`NetworkTopology.circuit_devices`)
CIRCUIT_DEVICE_CODES = ('element_circuitbreaker', 'element_fuse')

# What :meth:`NetworkTopology.devices_above` looks for
NEAREST = 'nearest'          # the next device, even one without a trip curve
CLEARING = 'clearing'        # the next device with a trip curve that clears an earth fault
OVERCURRENT = 'overcurrent'  # the next one that clears a fault without earth current
SECOND_EARTH_FAULT = 'second earth fault'  # the next one that clears the second earth fault of an IT system
RCD = 'rcd'                  # every RCD up to the first transformer


# Graph helpers

def switched_nodes(network, gnode):
    """The nodes connected to ``gnode`` by closed switching devices and the
    selected way of changeover switches only, without a line, impedance or
    transformer between. For a transformer this is the LV board in the
    substation."""
    import networkx as nx  # lazy: keeps networkx off the backend start path
    switched = nx.Graph((u, w) for ekey, element in network.base_elements.items()
                        if element.code in (*constants.SWITCH_ELEMENT_CODES, 'element_co_switch')
                        for u, w, closed in network.element_links(ekey) if closed)
    switched.add_node(gnode)
    return set(nx.node_connected_component(switched, gnode))


def edge_elements(graph, u, v):
    """Edge data of every element between nodes ``u`` and ``v`` of a
    network multigraph ([] if none), in key order"""
    edges = graph.get_edge_data(u, v) or {}
    return [edges[k] for k in sorted(edges)]


def node_graph(graph):
    """Simple graph with the nodes and node pairs of a network multigraph.

    Path searches use this graph. On the multigraph, each combination of
    parallel elements would count as a separate path, and n parallel pairs in
    series would give 2**n paths. Here there is one path, and the search then
    looks at all elements between two nodes together (:func:`edge_elements`)."""
    import networkx as nx  # lazy: keeps networkx off the backend start path
    return nx.Graph(graph)


def remembered(method):
    """Decorator for :class:`NetworkTopology` methods. It keeps each answer and
    returns it again when the method is called with the same arguments. The
    arguments must be hashable, so pass code lists as tuples."""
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
        # The graphs and elements that the kept answers belong to (see is_current)
        self._made_for = self._data_of(network)
        self._answers = dict()

    @staticmethod
    def _data_of(network):
        return (network.base_elements, network.gnode_element_mapping_inverted, network.graph,
                network.graph_with_status, network.graph_source_nodes, network.graph_source_nodes_with_status,
                network.graph_sink_nodes)

    def is_current(self):
        """True as long as the network still has the elements and graphs that
        this object was made for"""
        return all(ours is theirs for ours, theirs in zip(self._made_for, self._data_of(self.network)))

    # Busbars

    @remembered
    def busbars_by_node(self):
        """The busbars at each node: ``{gnode: (busbar ekey, ...)}``, with the
        keys sorted"""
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
        """Every node on a path from an element to the sources, or only to
        ``source_node`` if given. Nodes of the element itself are included if
        the path passes them."""
        graph, sources = self._graph(in_service)
        gnodes = self.network.element_nodes(ekey)
        g0 = gnodes[0]
        result = set()
        for source in ([source_node] if source_node else sources):
            result.update(itertools.chain.from_iterable(self._paths(g0, source, in_service)))
        # The search starts at the first node of the element. If nothing else is
        # connected to that node, it is the load side of the element, so it does
        # not belong to the nodes above.
        if result and not set(graph.adj[g0]) - set(gnodes):
            result.remove(g0)
        return frozenset(result)

    @remembered
    def sides(self, ekey):
        """The source side and load side nodes of an element (:class:`Sides`).
        If an element has only one node, it is on both sides."""
        gnodes = frozenset(self.network.element_nodes(ekey))
        if len(gnodes) <= 1:
            return Sides(gnodes, gnodes)
        if not self.network.element_in_service(ekey):
            # Open: no current shows the direction. A rule can still check it at the side with a supply
            source = self.nodes_above(ekey) & gnodes
            return Sides(source, gnodes - source)
        # A node is on the source side if it keeps a supply while the element is open. This does
        # not depend on the direction in which the element is drawn
        sources = self._graph(True)[1]
        source = frozenset(gnode for gnode in gnodes if any(node in sources for node in self._reached(gnode, ekey)))
        return Sides(source, gnodes - source)

    def _reached(self, gnode, open_key):
        """The nodes connected to ``gnode`` in service, one after the other, while the element
        ``open_key`` is open. Elements in parallel between the same nodes are open with it, as they
        are fed from the same side."""
        graph = self._graph(True)[0]
        own = set(self.network.element_nodes(open_key))
        seen, pending = {gnode}, [gnode]
        while pending:
            node = pending.pop()
            yield node
            for other in graph.adj.get(node, ()):
                if other not in seen and not {node, other} <= own:
                    seen.add(other)
                    pending.append(other)

    @remembered
    def supplied_without(self, gnode):
        """The nodes that keep a supply while the node ``gnode`` is taken out of the network"""
        import networkx as nx  # lazy: keeps networkx off the backend start path
        graph, sources = self._graph(True)
        graph = nx.restricted_view(graph, [gnode], [])
        return frozenset(itertools.chain.from_iterable(
            nx.node_connected_component(graph, source) for source in sources if source in graph))

    def is_fed_from_both_sides(self, ekey):
        """True for an element with two nodes that both keep a supply while it is open: between
        two sources, or in a ring"""
        return len(self.network.element_nodes(ekey)) == 2 and len(self.sides(ekey).source) == 2

    def reaches_a_load(self, gnode, open_key):
        """True if loads are connected to ``gnode`` while the element ``open_key`` is open"""
        network = self.network
        loads = {node for ekey, element in network.base_elements.items() if element.code in constants.LOAD_ELEMENT_CODES
                 for node in network.element_nodes(ekey)}
        return any(node in loads for node in self._reached(gnode, open_key))

    def fault_nodes(self, ekey):
        """The nodes at which a fault of this circuit is assumed. These are the
        :meth:`check_nodes`. An element fed from both ends has none, so all its
        nodes are used."""
        return self.check_nodes(ekey) or tuple(self.network.element_nodes(ekey))

    @remembered
    def check_nodes(self, ekey):
        """The nodes whose fault current is used to check the protection of a
        line or load, sorted. For a load this is the node that supplies it, for
        a line the far end, where the fault current is lowest."""
        sides = self.sides(ekey)
        is_load = self.network.base_elements[ekey].code in constants.LOAD_ELEMENT_CODES
        return tuple(sorted(sides.source if is_load else sides.load))

    @remembered
    def elements_between(self, upper, lower):
        """Keys of the elements on the way from ``upper`` down to ``lower``,
        without these two, from top to bottom"""
        starts, ends = self.sides(upper).load, self.sides(lower).source
        # A path back through the upper element is not the way down to the lower one
        above, graph = self.sides(upper).source, self._graph(True)[0]
        found = dict()
        for start, end in itertools.product(sorted(starts), sorted(ends)):
            for path in self._paths(start, end, True):
                if above.intersection(path):
                    continue
                for u, v in zip(path, path[1:]):
                    for item in edge_elements(graph, u, v):
                        found.setdefault(item['key'])
        return tuple(key for key in found if key not in (upper, lower))

    # Elements above and below

    def _first_matches(self, graph, u, v, codes, results):
        """Look at the elements between the nodes ``u`` and ``v``, and add those
        with a code in ``codes`` (any code if None) to ``results``.

        Returns True if the search can stop here, because every element between
        the two nodes matched. If one of several parallel elements does not
        match, the current can also flow through that one (for example a closed
        bypass switch across a breaker). The search must then go on."""
        data = edge_elements(graph, u, v)
        matched = 0
        for item in data:
            element = self.network.base_elements[item['key']]
            if codes is None or element.code in codes:
                results[item['key']] = element
                matched += 1
        return matched == len(data)

    @remembered
    def _ways_up(self, ekey, in_service=True):
        """The ways from ``ekey`` to the sources, each as a list of node pairs ``(u, v)``"""
        _graph, sources = self._graph(in_service)
        sinks = self.network.graph_sink_nodes
        gnodes = self.network.element_nodes(ekey)
        # Nothing is above a source
        if self.network.base_elements[ekey].code in constants.SOURCE_ELEMENT_CODES:
            return []
        ways = []
        for source in sources:
            for path in self._paths(gnodes[0], source, in_service):
                way = []
                for u, v in zip(path, path[1:]):
                    # A path that runs into a load leads to no source
                    if {u, v} & sinks:
                        break
                    # Skip the element itself. An element next to a source is
                    # never skipped.
                    if {u, v} & sources or not {u, v}.issubset(gnodes):
                        way.append((u, v))
                ways.append(way)
        return ways

    @remembered
    def nearest_above(self, ekey, codes=None, in_service=True):
        """The first element found on each path from ``ekey`` to a source, as
        ``{ekey: element}``. Only elements with a code in the tuple ``codes``
        are looked for, or any element if it is None."""
        graph, _sources = self._graph(in_service)
        results = dict()
        for way in self._ways_up(ekey, in_service):
            for u, v in way:
                if self._first_matches(graph, u, v, codes, results):
                    break
        return MappingProxyType(results)

    @remembered
    def all_above(self, ekey, codes, stop_codes=(), in_service=True):
        """All elements with a code in ``codes`` on the paths from ``ekey`` to
        the sources, as ``{ekey: element}``, not only the first ones.

        The search on a path ends at an element with a code in ``stop_codes``.
        With the transformer codes it stays inside one voltage level."""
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
                    # Look at all parallel elements between these two nodes. The
                    # path goes on if at least one of them is not a stop element.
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
        """The first element found on each path from ``ekey`` to a load, as
        ``{ekey: element}``. Only elements with a code in the tuple ``codes``
        are looked for, or any element if it is None."""
        graph, sources = self._graph(in_service)
        sinks = self.network.graph_sink_nodes
        gnodes = self.network.element_nodes(ekey)
        code = self.network.base_elements[ekey].code
        results = dict()
        # Nothing is below a load
        if len(gnodes) == 1 and code not in (*constants.SOURCE_ELEMENT_CODES, 'element_busbar'):
            return MappingProxyType(results)
        for source in sources:
            # Step 1: find the nodes to start from, and the nodes towards this
            # source. A path through those would lead up, not down to the loads.
            if code in constants.SOURCE_ELEMENT_CODES:
                upstream, starts = frozenset(), [gnodes[0]]
            elif code == 'element_busbar':
                upstream = self.nodes_above(ekey, source, in_service) - {gnodes[0]}
                starts = [gnodes[0]]
            else:
                upstream = self.nodes_above(ekey, source, in_service)
                if not upstream:   # not fed from this source
                    continue
                starts = [gnode for gnode in gnodes if gnode not in upstream]
            # Step 2: follow the paths to the loads
            for start in starts:
                for path in self._paths(start, sinks, in_service):
                    if upstream.intersection(path):
                        continue
                    for u, v in zip(path, path[1:]):
                        # A path that runs into a source leads to no load
                        if {u, v} & sources:
                            break
                        # Skip the element itself. An element next to a load is
                        # never skipped.
                        if {u, v} & sinks or not {u, v}.issubset(gnodes):
                            if self._first_matches(graph, u, v, codes, results):
                                break
        return MappingProxyType(results)

    def devices_above(self, ekey, role=NEAREST):
        """The protective devices above an element, as ``{ekey: element}``.

        ``role`` says which devices are meant:

        * :data:`NEAREST`: the first device on each path to a source, whatever
          it is. It may be a contactor without a relay, which has no trip curve.
        * :data:`CLEARING`: the first device with a trip curve, which clears an earth fault.
        * :data:`OVERCURRENT`: the first device with a line protection curve, which clears a fault
          that no earth current flows in. An RCCB has none.
        * :data:`SECOND_EARTH_FAULT`: the same for the second earth fault of an IT system. An earth
          fault release counts only if it cannot have both faults below it (:meth:`feeds_one_circuit`).
        * :data:`RCD`: all residual current devices up to the first transformer.

        A device without a usable trip curve is passed over (ADR 0107). If no device on the way to a
        source has one, the nearest breaker or fuse on this way is returned, so that the checks
        fail for the missing curve. A contactor without a relay only switches, and is never returned.

        This answer is not kept. It depends on the trip curves and types of the
        devices, and these can change while the graph stays the same."""
        if role == RCD:
            breakers = self.all_above(ekey, ('element_circuitbreaker',), constants.TRAFO_ELEMENT_CODES)
            return {key: element for key, element in breakers.items() if is_rcd(element)}
        if role == NEAREST:
            return self.nearest_above(ekey, constants.PROTECTION_ELEMENT_CODES)

        def clears(key, element):
            """True if the device has a trip curve for this fault"""
            if getattr(element, 'line_protection_model', None) is not None:
                return True
            if role == OVERCURRENT or not releases(element):
                return False
            return role == CLEARING or self.feeds_one_circuit(key)

        graph, _sources = self._graph(True)
        found = dict()
        for way in self._ways_up(ekey):
            without_curve = dict()   # the nearest breakers or fuses without a curve on this way
            for u, v in way:
                elements = {item['key']: self.network.base_elements[item['key']] for item in edge_elements(graph, u, v)}
                devices = {key: element for key, element in elements.items()
                           if element.code in constants.PROTECTION_ELEMENT_CODES}
                clearing = {key: element for key, element in devices.items() if clears(key, element)}
                found.update(clearing)
                # The fault is cleared on this way if all that is in parallel here clears it
                if len(clearing) == len(elements):
                    break
                without_curve = without_curve or {
                    key: element for key, element in devices.items() if key not in clearing
                    and element.code in CIRCUIT_DEVICE_CODES and (role == CLEARING or not only_earth_faults(element))}
            else:
                found.update(without_curve)
        return found

    def circuit_devices(self, ekey):
        """The breakers and fuses of the circuit that an element belongs to: ``(above, below)``,
        each as ``{ekey: element}`` with the nearest first.

        A circuit starts at a breaker or fuse, and ends where the next one starts another circuit.
        An RCCB does neither, as it gives no overcurrent protection. It is a part of the circuit, and
        the search goes on behind it. A contactor is a part of the circuit too, also one with an
        overload relay, and is not listed.

        * ``above``: the breaker or fuse at the start of the circuit, and the RCCBs on the way to it.
          The search stops at a transformer, as the circuit behind it is another one, with another
          voltage and current. So a circuit behind a transformer can have no device here.
        * ``below``: the breakers and fuses that end the circuit, also those behind a transformer. A line
          that feeds circuits with devices of their own is in a distribution circuit either way.

        This answer is not kept, as the type of a breaker can change while the graph stays the same."""
        def found_by(nearest, stop_codes=()):
            found, pending = dict(), [ekey]
            while pending:
                for key, element in sorted(nearest(pending.pop(0), CIRCUIT_DEVICE_CODES + stop_codes).items()):
                    if key not in found and element.code not in stop_codes:
                        found[key] = element
                        if only_earth_faults(element):
                            pending.append(key)
            return found
        below = found_by(self.nearest_below)
        return (found_by(self.nearest_above, constants.TRAFO_ELEMENT_CODES),
                {key: element for key, element in below.items() if not only_earth_faults(element)})

    @remembered
    def transformers_between(self, gnode, device_key):
        """The transformers between a node and a device above it.

        Returns a set with one entry for each path from the node to the device.
        An entry is a tuple with the keys of the transformers on that path, the
        nearest to the node first. It is an empty tuple if there is none. The
        set is empty if the device is not between the node and a source."""
        graph, sources = self._graph(True)
        sinks = self.network.graph_sink_nodes
        ways = set()
        for source in sources:
            for path in self._paths(gnode, source, True):
                # The transformers passed so far. Each of several parallel
                # transformers starts an entry of its own.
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
        """The network graph without the elements in ``cut_codes`` (codes) and
        ``cut_keys`` (element keys). None if the graph is not built yet.

        By default the transformers are left out, so each part that is still
        connected is one voltage level. All nodes stay in the graph, also those
        that are connected to nothing."""
        import networkx as nx  # lazy: keeps networkx off the backend start path
        graph = self._graph(in_service)[0]
        if graph is None:
            return None
        graph = graph.copy()
        graph.add_nodes_from(self.network.global_nodes)
        # Remove only the edges of these elements. An element in parallel stays
        # and keeps the two nodes connected.
        graph.remove_edges_from([(u, v, k) for u, v, k, data in graph.edges(keys=True, data=True)
                                 if data.get('code') in cut_codes or data.get('key') in cut_keys])
        return nx.freeze(graph)

    @remembered
    def zones(self, in_service=False, cut_codes=constants.TRAFO_ELEMENT_CODES, cut_keys=frozenset()):
        """The connected parts of :meth:`zone_graph`, each as a set of nodes,
        sorted by their lowest node. The sets also hold the extra end nodes that
        the graph has for each source and load."""
        import networkx as nx  # lazy: keeps networkx off the backend start path
        graph = self.zone_graph(in_service, cut_codes, cut_keys)
        if graph is None:
            return ()
        return tuple(frozenset(nodes) for nodes in sorted(nx.connected_components(graph), key=min))

    @remembered
    def supply_parts(self, cut_codes=()):
        """The parts of the network with what feeds them (:class:`SupplyPart`), sorted by their
        lowest node. This is the one place that says if and by what a place is supplied.

        ``cut_codes``: codes of elements that end a part, as in :meth:`zone_graph`."""
        graph, elements = self.zone_graph(True, cut_codes), self.network.base_elements
        # The nodes of electrical elements. The graph has more: an extra end node for each source
        # and load, and the nodes of references alone
        used = {gnode for ekey, element in elements.items() if element.code not in constants.NON_ELEMENT_CODES
                for gnode in self.network.element_nodes(ekey)}
        parts = []
        for zone in self.zones(True, cut_codes):
            nodes = zone & used
            if nodes:
                keys = sorted({data['key'] for _u, _v, data in graph.edges(nodes, data=True)})
                parts.append(SupplyPart(nodes, *(tuple(key for key in keys if elements[key].code in codes) for codes in (
                    ('element_grid',), ('element_generator',), constants.INVERTER_ELEMENT_CODES))))
        return tuple(parts)

    def supplies_of(self, gnode):
        """The :class:`SupplyPart` that a node belongs to"""
        return next(part for part in self.supply_parts() if gnode in part.nodes)

    @remembered
    def supply_graph(self, source_nodes):
        """The graph that says which source each place belongs to, up to the next transformer. Each
        connected part of it holds one supplied part of the network, and the places without a supply
        beside it.

        ``source_nodes``: the nodes at which sources feed the network, as a tuple. If a place without a
        supply is beside several supplied parts, it goes to the one whose source is first here."""
        import networkx as nx  # lazy: keeps networkx off the backend start path
        every_link = self.zone_graph()
        # Step 1: what is connected in service. ``source_of`` has the first source of each node
        graph = nx.MultiGraph(self.zone_graph(in_service=True))
        source_of = dict()
        for order, source_node in enumerate(source_nodes):
            for node in nx.node_connected_component(graph, source_node):
                source_of.setdefault(node, order)
        # Step 2: places without a source, which are behind open switches or elements out of service
        without = every_link.subgraph([node for node in every_link if node not in source_of])
        for place in nx.connected_components(without):
            graph.add_edges_from(without.subgraph(place).edges)
            # Join the place to one of the parts beside it
            beside = [(u, w) for u, w in every_link.edges(place) if w in source_of]
            first = min((source_of[w] for _u, w in beside), default=None)
            graph.add_edges_from((u, w) for u, w in beside if source_of[w] == first)
        return nx.freeze(graph)

    @remembered
    def joined_nodes(self, gnode):
        """The nodes that can be connected to ``gnode`` up to the next transformer, also through open
        switches. The protective conductor is not switched, so it joins these nodes at any time (ADR 0048)."""
        return next(zone for zone in self.zones() if gnode in zone)

    @remembered
    def nodes_beyond(self, ekey, cut_keys=frozenset()):
        """The nodes that the element ``ekey`` feeds: from its load side on, up to the
        next transformer, open switch or element in ``cut_keys``. In a ring these are also the nodes
        that are reached around the element."""
        graph = self.zone_graph(in_service=True, cut_keys=cut_keys)
        found = set(self.sides(ekey).load)
        pending = [gnode for gnode in found if graph is not None and gnode in graph]
        while pending:
            for _node, other, data in graph.edges(pending.pop(), data=True):
                if other not in found and data.get('key') != ekey:
                    found.add(other)
                    pending.append(other)
        return frozenset(found)

    @remembered
    def feeds_one_circuit(self, ekey):
        """True if all that the device ``ekey`` feeds up to the next transformer is one circuit: one
        load or transformer, or one line with nothing connected to its end.

        The two earth faults of an IT system are in two circuits. If a device feeds both, the
        currents of the two faults add up to 0 in it, and an earth fault release or RCD does not
        trip. A device that is fed from both sides may feed both faults as well."""
        below = self.nodes_beyond(ekey)
        elements, element_nodes = self.network.base_elements, self.network.element_nodes
        # Step 1: the loads and transformers below. A load out of service counts, it can be switched on
        ends = {key for key, element in elements.items() if below.intersection(element_nodes(key))
                and element.code in (*constants.CIRCUIT_LOAD_CODES, *constants.TRAFO_ELEMENT_CODES)}
        # Step 2: the lines that end below without any of these. A line that feeds other lines is
        # not an end itself
        lines = {key: set(element_nodes(key)) for key, element in elements.items()
                 if element.code in constants.LINE_ELEMENT_CODES and below.issuperset(element_nodes(key))}
        fed = {key: nodes for key, nodes in lines.items()
               if not any(self.nodes_beyond(key).intersection(element_nodes(end)) for end in ends)}
        for key in fed:
            if not any(nodes <= self.nodes_beyond(key) for other, nodes in lines.items() if other != key):
                ends.add(key)
        return len(ends) == 1

    @remembered
    def generators_feeding(self, ekey):
        """The generators that can be the only source of the element ``ekey``, as a sorted tuple of keys.

        The network does not say which switches may be opened or closed in operation, nor
        when the grid can be lost. So every switch, line and source counts as one that can be in
        use, and a generator counts if any connection leads from it to the element. Only a
        changeover switch is certain: it never joins its two ways. A generator on one
        way does not feed what is connected to the other way.

        A static generator does not count. It feeds a current into a network that another
        source holds at its voltage, and there are no fault currents without that source."""
        import networkx as nx  # lazy: keeps networkx off the backend start path
        graph = self._graph(False)[0]
        nodes = self.network.element_nodes(ekey)
        elements = self.network.base_elements
        if graph is None or not nodes or nodes[0] not in graph:
            return ()
        # Step 1: the generators that any connection joins to the element
        found = {data['key'] for _u, _v, data in graph.edges(nx.node_connected_component(graph, nodes[0]), data=True)
                 if elements[data['key']].code == 'element_generator'}
        # Step 2: each changeover switch by itself: with one of its two ways taken away, a
        # connection has to remain. With several of them this can only keep too many generators
        for key, element in elements.items():
            ways = self.network.element_nodes(key)
            if not found or element.code != 'element_co_switch' or len(ways) != 3:
                continue
            fed = set()  # the generators that still reach the element with only one way left
            for way in ways[1:]:
                part = nx.MultiGraph(graph)
                part.remove_edges_from([(u, v, k) for u, v, k, data in graph.edges(ways[0], keys=True, data=True)
                                        if data['key'] == key and v == way])
                joined = nx.node_connected_component(part, nodes[0])
                fed |= {generator for generator in found if self.network.element_nodes(generator)[0] in joined}
            found = fed
        return tuple(sorted(found))

    @remembered
    def only_source(self, ekey):
        """The generator that supplies the element ``ekey`` alone in the present switch position, if it is
        also the only one that can ever feed it (:meth:`generators_feeding`). Else None."""
        generators = self.generators_feeding(ekey)
        if len(generators) != 1:
            return None
        return generators[0] if self.supplies_of(self.network.element_nodes(ekey)[0]).sources == generators else None

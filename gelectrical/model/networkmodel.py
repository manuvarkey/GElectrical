#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
#
#  Copyright 2020 Manu Varkey <manuvarkey@gmail.com>
#
#  This program is free software; you can redistribute it and/or modify
#  it under the terms of the GNU General Public License as published by
#  the Free Software Foundation; either version 2 of the License, or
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
#

import logging, copy
import numpy as np

# local files import
from ..core import constants
from .circuitphases import CircuitPhases
from .topology import NetworkTopology
from .twowire import TwoWireCircuits

# Get logger object
log = logging.getLogger(__name__)

NAMES_SHOWN = 20  # names of elements in one message. The message selects all of them in the drawing


def add_element_edge(graph, u, v, ekey, code, ref):
    """Add the edge of element ``ekey`` between ``u`` and ``v`` to a network
    multigraph (:meth:`NetworkModel.build_graph_model`): the edge key and
    the ``key`` data are both the element key"""
    # add_edges_from, as add_edge takes ``key`` as the edge key argument
    graph.add_edges_from([(u, v, ekey, {'key': ekey, 'code': code, 'ref': ref})])


class NetworkModel:
    """Class for modelling a Network"""

    def __init__(self, project):
        """``project``: the ProjectModel (sheets and element registry)"""
        # Data
        self.project = project
        self.drawing_models = project.drawing_models

        # Generated
        self.base_elements = dict()  # Addressing by (page, slno)
        self.node_elements = dict()  # Addressing by (page, global_node)
        self.node_elements_bygnode = dict()  # (page, global_node) -> (node_element1, node_element2)
        self.global_nodes = set()  # Unique global node values after collapsing buses
        self.virtual_global_nodes = set()
        self.gnode_element_mapping = dict()  # Maps global_node -> [element1, ..]
        self.gnode_element_mapping_inverted = dict()  # Maps element -> [global_node1, ..]
        self.gnode_df_mapping = dict()  # Maps global_node -> DF
        self.node_mapping = dict()  # Maps local_node -> global_node i.e. ('(page,element):port') -> global_node
        self.port_mapping = dict()  # Maps (page,x,y) -> global_node
        self.port_mapping_inverted = dict()  # Maps global_node -> (page,x,y)

        # Graph data structures
        # Graph of network elements as edges and gnodes as nodes
        # Grids and generators start from a node of their own (graph_source_nodes)
        # Loads and inverters end in a node of their own (graph_sink_nodes)
        self.graph = None
        self.graph_with_status = None
        self.graph_source_nodes = set()
        self.graph_source_nodes_with_status = set()
        self.graph_sink_nodes = set()
        self._topology = None  # see the topology property
        self._circuit_phases = None  # see the circuit_phases property
        self._two_wire = None  # see the two_wire property

    # Build models

    @classmethod
    def of_project(cls, project, connections=True):
        """The network of the sheets of ``project`` as they are now. Without ``connections`` it only lists
        the elements, and has no nodes and no graph"""
        network = cls(project)
        network.setup_base_elements()
        if connections:
            network.setup_global_nodes()
            network.build_graph_model()
        return network

    def setup_base_elements(self):
        """Populate self.base_elements"""
        self.base_elements = dict()
        for k1, drawing_model in enumerate(self.drawing_models):
            for k2, element in enumerate(drawing_model.elements):
                self.base_elements[(k1, k2)] = element
        log.info('NetworkModel - setup_base_model - model generated')

    def setup_global_nodes(self):
        """Build network model from drawing sheets"""

        self.global_nodes = set()
        self.virtual_global_nodes = set()
        self.gnode_element_mapping = dict()
        self.gnode_element_mapping_inverted = dict()
        self.node_mapping = dict()
        self.port_mapping = dict()
        self.port_mapping_inverted = dict()
        self.gnode_df_mapping = dict()

        duplicate_ports_list = []
        cur_gnode_num = 1
        cur_vnode_num = 1

        # Populate self.port_mapping, self.virtual_global_nodes
        for k1, drawing_model in enumerate(self.drawing_models):
            for k2, element in enumerate(drawing_model.elements):
                code = str((k1, k2))
                nodes = element.get_nodes(code)
                for (p0, ports) in nodes:
                    gnode = cur_gnode_num
                    duplicate_ports = set()
                    if ports:
                        for port in ports:
                            # Get port in global coordinates
                            if len(port) == 2:
                                # If same page port ref add page number
                                map_port = (k1, *port)
                            else:
                                map_port = port
                            # Populate data
                            self.port_mapping[map_port] = gnode
                            if len(ports) > 1:
                                duplicate_ports.add(map_port)
                        if len(ports) > 1:
                            duplicate_ports_list.append(duplicate_ports)
                        cur_gnode_num += 1
                    else:
                        self.virtual_global_nodes.add(cur_vnode_num)
                        cur_vnode_num += 1
                        
        # Filter duplicates in self.port_mapping
        duplicate_ports_list_comb = self.combine_connected_nodes(duplicate_ports_list)
        for duplicate_ports in duplicate_ports_list_comb:
            gnode = cur_gnode_num
            for port in duplicate_ports:
                self.port_mapping[port] = gnode
            cur_gnode_num += 1

        # Renumber gnodes to avoid gaps in numbering
        port_mapping_mod = dict()
        gnodes = set(self.port_mapping.values())
        subs_dict = {gnode:new_gnode for new_gnode, gnode in enumerate(sorted(gnodes), start=1)}
        port_mapping_mod = {key:subs_dict[value] for key, value in self.port_mapping.items()}
        self.port_mapping = port_mapping_mod
        self.global_nodes = set(subs_dict.values())

        # Populate self.port_mapping_inverted
        for eid, gnode in self.port_mapping.items():
            if gnode not in self.port_mapping_inverted:
                self.port_mapping_inverted[gnode] = set()
            self.port_mapping_inverted[gnode].add(eid)

        # Populate self.node_mapping, self.gnode_element_mapping, self.gnode_element_mapping_inverted,
        #   self.gnode_df_mapping
        self.gnode_df_mapping = {gnode:1 for gnode in self.global_nodes}
        for k1, drawing_model in enumerate(self.drawing_models):
            for k2, element in enumerate(drawing_model.elements):
                code = str((k1, k2))
                nodes = element.get_nodes(code)
                self.gnode_element_mapping_inverted[(k1, k2)] = []
                # Add nodes
                for (p0, ports) in nodes:
                    port = ports[0]
                    # Get port in global coordinates
                    if len(port) == 2:
                        # If same page port ref add page number
                        map_port = (k1, *port)
                    else:
                        map_port = port
                    gnode = self.port_mapping[map_port]
                    self.node_mapping[p0] = gnode
                    if gnode in self.gnode_element_mapping:
                        self.gnode_element_mapping[gnode].append((k1, k2))
                    else:
                        self.gnode_element_mapping[gnode] = [(k1, k2)]
                    self.gnode_element_mapping_inverted[(k1, k2)].append(gnode)

                    # Update diversity factors
                    if element.code == 'element_busbar':
                        self.gnode_df_mapping[gnode] = element.fields['DF']['value']

        log.info('NetworkModel - setup_global_nodes - updated')

    def setup_node_elements(self):
        """Populate self.node_elements"""
        self.node_elements = dict()
        self.node_elements_bygnode = dict()

        for k1, drawing_model in enumerate(self.drawing_models):
            page_gnodes = set()
            # Prepare node elements
            for k2, element in enumerate(drawing_model.elements):
                gnodes = self.gnode_element_mapping_inverted[(k1,k2)]
                for gnode in gnodes:
                    if gnode not in page_gnodes:
                        ref = str(gnode)
                        # Select a port with coordinates (i.e. exclude reference ports)
                        port = None
                        for eport in self.port_mapping_inverted[gnode]:
                            if len(eport) == 3 and eport[0] == k1:
                                port = eport
                                break
                        if port:
                            DisplayElementNode = self.project.element_models['element_display_node']
                            node_element = DisplayElementNode(port[1:], ref)
                            self.node_elements[(k1, gnode)] = node_element
                            if gnode not in self.node_elements_bygnode:
                                self.node_elements_bygnode[gnode] = []
                            self.node_elements_bygnode[gnode].append(node_element)
                            page_gnodes.add(gnode)
        log.info('NetworkModel - setup_base_model - model generated')
        return self.node_elements

    def build_graph_model(self):
        """Build the network graph: one edge per element and node pair, keyed
        by the element key (backlog C23). It is a multigraph, so elements
        drawn in parallel between the same two nodes each keep their edge,
        as they each are in the pandapower model. Edge data: ``key`` (the
        element key), ``code`` and ``ref``.

        The graph has every source, also those out of service, as some questions are about
        all possible supplies. Which ones feed a place now is answered by
        :meth:`NetworkTopology.supply_parts`."""
        import networkx as nx  # lazy: keeps networkx off the backend start path
        self.graph = nx.MultiGraph()
        self.graph_source_nodes = set()
        self.graph_source_nodes_with_status = set()
        self.graph_sink_nodes = set()

        disabled_sources = []
        # Edges (u, v, element key) of what is out of service or open, and of the way
        # of a changeover switch that is not selected: only that edge is removed. A load
        # keeps its edge, as the rules also check loads that are out of service
        disabled_edges = []
        if self.global_nodes:
            term_node_count = max(self.global_nodes) + 1
        else:
            term_node_count = 1
        for ekey, element in self.base_elements.items():
            code = element.code
            if code not in (*constants.NON_ELEMENT_CODES, 'element_busbar'):
                if 'ref' in element.fields:
                    ref = element.fields['ref']['value']
                else:
                    ref = ''
                gnodes = self.gnode_element_mapping_inverted[ekey]
                # What an element joins is answered in one place, element_links. A transformer
                # has no links, as it ends a zone, but it is always closed
                if len(gnodes) > 1 and code not in constants.TRAFO_ELEMENT_CODES:
                    closed = {node for _first, node, is_closed in self.element_links(ekey) if is_closed}
                    disabled_edges += [(gnodes[0], node, ekey) for node in gnodes[1:] if node not in closed]
                # Single port elements
                if len(gnodes) == 1:
                    # Only grids and generators decide what is above and below. A solar inverter
                    # is like a load here: its fault current is small, so no device is chosen to
                    # clear it (ADR 0098 part 1)
                    if code in constants.SOURCE_ELEMENT_CODES:
                        add_element_edge(self.graph, term_node_count, gnodes[0], ekey, code, ref)
                        self.graph_source_nodes.add(term_node_count)
                        if not self.element_in_service(ekey):
                            disabled_sources.append(term_node_count)
                            disabled_edges.append((term_node_count, gnodes[0], ekey))
                        term_node_count += 1
                    else:
                        add_element_edge(self.graph, gnodes[0], term_node_count, ekey, code, ref)
                        self.graph_sink_nodes.add(term_node_count)
                        term_node_count += 1
                # Two port elements:
                elif len(gnodes) == 2:
                    add_element_edge(self.graph, gnodes[0], gnodes[1], ekey, code, ref)
                # Three port elements:
                elif len(gnodes) == 3:
                    add_element_edge(self.graph, gnodes[0], gnodes[1], ekey, code, ref)
                    add_element_edge(self.graph, gnodes[0], gnodes[2], ekey, code, ref)
        # Update self.graph_with_status
        self.graph_with_status = self.graph.copy()
        self.graph_with_status.remove_edges_from(disabled_edges)
        self.graph_source_nodes_with_status = copy.copy(self.graph_source_nodes)
        self.graph_source_nodes_with_status -= set(disabled_sources)

        log.info('NetworkModel - build_graph - model generated')

    def get_elements_sorted_loc(self, mode='horz-vert'):
        """Return elements sorted by location in drawing"""
        base_elements = dict()
        for k1, drawing_model in enumerate(self.drawing_models):
            x = np.array([e.x for e in drawing_model.elements], dtype=int)
            y = np.array([e.y for e in drawing_model.elements], dtype=int)
            if mode == 'horz-vert':
                ind = np.lexsort((x, y))
            elif mode == 'vert-horiz':
                ind = np.lexsort((y, x))
            for k2 in ind:
                element = drawing_model.elements[k2]
                base_elements[(k1, k2)] = element
        return base_elements

    # Lookups in the graph

    @property
    def topology(self):
        """The :class:`NetworkTopology` of the current graph. It answers where an
        element is in the network: devices above it, source and load side,
        busbars and zones. It keeps its answers, so a new one is made when the
        elements or the graph are built again."""
        if self._topology is None or not self._topology.is_current():
            self._topology = NetworkTopology(self)
        return self._topology

    @property
    def circuit_phases(self):
        """The :class:`CircuitPhases` of the current elements: the phases of every
        circuit. It is worked out once and kept, like :attr:`topology`."""
        topology = self.topology
        if self._circuit_phases is None or self._circuit_phases[0] is not topology:
            self._circuit_phases = (topology, CircuitPhases(self))
        return self._circuit_phases[1]

    @property
    def two_wire(self):
        """The :class:`TwoWireCircuits` of the current elements: the circuits behind
        single-phase transformers. Worked out once and kept, like :attr:`topology`."""
        topology = self.topology
        if self._two_wire is None or self._two_wire[0] is not topology:
            self._two_wire = (topology, TwoWireCircuits(self))
        return self._two_wire[1]

    def with_elements(self, elements):
        """The same network with some elements replaced, ``{ekey: element}``.
        This network is not changed."""
        network = copy.copy(self)
        network.base_elements = {**self.base_elements, **elements}
        network._topology = None    # its kept answers hold the old elements
        return network

    def split_element(self, ekey):
        """``(network, key of the second half)``: this network with an element of two nodes cut
        open into two halves, each from one of its nodes to a new node of its own
        (:mod:`supplysides`). This network is not changed."""
        node_1, node_2 = self.element_nodes(ekey)
        end_1 = max(self.global_nodes) + 1
        end_2 = end_1 + 1
        # The second half is one more element on the same page
        page = ekey[0]
        other_key = (page, max(slno for k1, slno in self.base_elements if k1 == page) + 1)
        network = self.with_elements({other_key: self.base_elements[ekey]})
        network.gnode_element_mapping_inverted = {**self.gnode_element_mapping_inverted, ekey: [node_1, end_1],
                                                  other_key: [end_2, node_2]}
        network.node_mapping = {**self.node_mapping, '%s:1' % (ekey,): end_1, '%s:0' % (other_key,): end_2,
                                '%s:1' % (other_key,): node_2}
        network.global_nodes = self.global_nodes | {end_1, end_2}
        network.gnode_df_mapping = {**self.gnode_df_mapping, end_1: 1, end_2: 1}
        # Each new end shows what the end of the whole element in its place shows
        network.node_elements = {**self.node_elements, **{(page, end): self.node_elements[(page, node)] for end, node in (
            (end_1, node_2), (end_2, node_1)) if (page, node) in self.node_elements}}
        network.build_graph_model()
        return network, other_key

    def _display_nodes(self, ekey, gnodes):
        """``{(page, gnode): node element}`` of ``gnodes`` on the page of an
        element"""
        keys = [(ekey[0], gnode) for gnode in gnodes]
        return {key: self.node_elements[key] for key in keys if key in self.node_elements}

    def get_upstream_node_of_element(self, ekey):
        """Node elements on the source side of an element"""
        return self._display_nodes(ekey, self.topology.sides(ekey).source)

    def get_downstream_node_of_element(self, ekey):
        """Node elements on the load side of an element"""
        return self._display_nodes(ekey, self.topology.sides(ekey).load)

    # Element and node queries

    def element_nodes(self, ekey):
        """Global nodes of an element in port order ([] if it has none)"""
        return self.gnode_element_mapping_inverted.get(ekey, [])

    def names(self, ekeys):
        """The names of elements for a message, at most ``NAMES_SHOWN`` of them"""
        refs = [str(self.base_elements[ekey].fields['ref']['value']) for ekey in sorted(ekeys)]
        more = len(refs) - NAMES_SHOWN
        return ', '.join(refs[:NAMES_SHOWN]) + (' and %d more' % more if more > 0 else '')

    def element_in_service(self, ekey):
        """False for an element with *In service* or *Closed* set to off, whatever kind of
        element it is (:meth:`ElementModel.is_in_service`)"""
        return self.base_elements[ekey].is_in_service()

    def in_service_keys(self):
        """Keys of the elements in service (:meth:`element_in_service`)"""
        return {ekey for ekey in self.base_elements if self.element_in_service(ekey)}

    def element_links(self, ekey):
        """``[(u, w, closed)]``: the node pairs that a line or switching
        device joins within a zone (transformers end a zone, so they have
        none).

        ``closed`` is False for a switching device left open and for the
        way of a changeover switch that is not selected: their phases are
        open, but the protective conductor runs through (backlog C24).
        Any other element out of service joins nothing.

        A changeover switch joins its common terminal to the terminal of
        its position, as in its pandapower model; any other element with
        three nodes joins the first to each of the others."""
        element = self.base_elements[ekey]
        gnodes = self.element_nodes(ekey)
        skip = (*constants.TRAFO_ELEMENT_CODES, *constants.NON_ELEMENT_CODES, 'element_busbar')
        if len(gnodes) < 2 or element.code in skip:
            return []
        if element.code == 'element_co_switch' and len(gnodes) == 3:
            ways = sorted(element.equipment(), key=lambda way: not way.closed)   # the closed way first
            return [tuple(gnodes[port] for port in way.terminals) + (way.closed,) for way in ways]
        if element.code in constants.SWITCH_ELEMENT_CODES:
            closed = self.element_in_service(ekey)
            return [(gnodes[0], node, closed) for node in gnodes[1:]]
        if not self.element_in_service(ekey):
            return []
        return [(gnodes[0], node, True) for node in gnodes[1:]]

    def source_windings(self):
        """``[(gnode, ekey, suffix)]``: each source winding that feeds a node
        and has neutral earthing inputs: grids and generators at their node,
        transformer secondary windings at their winding node. ``suffix`` is
        the field suffix ('' or '_mv'/'_lv')."""
        results = []
        for ekey, element in sorted(self.base_elements.items()):
            gnodes = self.element_nodes(ekey)
            if element.code in constants.SOURCE_ELEMENT_CODES and gnodes:
                results.append((gnodes[0], ekey, ''))
            elif element.code in ('element_transformer', constants.TRAFO_1PH_CODE) and len(gnodes) == 2:
                results.append((gnodes[1], ekey, ''))
            elif element.code == 'element_transformer3w' and len(gnodes) == 3:
                results.append((gnodes[1], ekey, '_mv'))
                results.append((gnodes[2], ekey, '_lv'))
        return results

    # Private functions

    def combine_connected_nodes(self, duplicate_ports_list):
        import networkx as nx  # lazy: keeps networkx off the backend start path
        from networkx.algorithms.components.connected import connected_components
        def to_edges(ports):
            """ 
                treat `ports` as a Graph and returns it's edges 
                to_edges(['a','b','c','d']) -> [(a,b), (b,c),(c,d)]
            """
            it = iter(ports)
            last = next(it)
            for current in it:
                yield last, current
                last = current

        G = nx.Graph()
        for part in duplicate_ports_list:
            # each sublist is a bunch of nodes
            G.add_nodes_from(part)
            # it also imlies a number of edges:
            G.add_edges_from(to_edges(part))
        return connected_components(G)

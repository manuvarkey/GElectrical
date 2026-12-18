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

import logging, json, itertools, copy
import numpy as np
from html import escape

# local files import
from ..core import constants

# Get logger object
log = logging.getLogger(__name__)


class Raw(object):
    def __init__(self, html):
        self.html = html

class Tag(object):
    def __init__(self, name):
        self.name = name

    def __call__(self, *args, **kwargs):
        attr = ' ' + ' '.join('%s="%s"' % (k, escape(v)) for k, v in kwargs.items())
        contents = ''.join(a.html if isinstance(a, Raw) else escape(str(a)) for a in args)
        return Raw('<%s%s>%s</%s>' % (self.name, attr.rstrip(), contents, self.name))


def add_element_edge(graph, u, v, ekey, code, ref):
    """Add the edge of element ``ekey`` between ``u`` and ``v`` to a network
    multigraph (:meth:`NetworkModel.build_graph_model`): the edge key and
    the ``key`` data are both the element key"""
    # add_edges_from, as add_edge takes ``key`` as the edge key argument
    graph.add_edges_from([(u, v, ekey, {'key': ekey, 'code': code, 'ref': ref})])


def edge_elements(graph, u, v):
    """Edge data of every element between nodes ``u`` and ``v`` of a
    network multigraph ([] if none), in key order"""
    edges = graph.get_edge_data(u, v) or {}
    return [edges[k] for k in sorted(edges)]


def node_graph(graph):
    """Simple graph with the nodes and node pairs of a network multigraph,
    cached on it. Path searches run on it: on the multigraph every
    combination of parallel elements would be a path of its own, which
    grows as 2**n with n parallel pairs in series. The searches then look
    at all the elements of each node pair together (:func:`edge_elements`)."""
    import networkx as nx  # lazy: keeps networkx off the backend start path
    # Keyed by the graph object and its size: a copy shares the attribute
    # dictionary entry, and the graphs are not edited once built
    key = (id(graph), graph.number_of_nodes(), graph.number_of_edges())
    cached = graph.graph.get('node_graph')
    if cached is None or cached[0] != key:
        cached = (key, nx.Graph(graph))
        graph.graph['node_graph'] = cached
    return cached[1]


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
        self.earthing = None  # EarthingModel of the last results update (ADR 0037)
        # Selectivity and let-through values of the last analysis (ADR 0059)
        self.protection_data = None
        self.node_mapping = dict()  # Maps local_node -> global_node i.e. ('(page,element):port') -> global_node
        self.port_mapping = dict()  # Maps (page,x,y) -> global_node
        self.port_mapping_inverted = dict()  # Maps global_node -> (page,x,y)

        # Graph data structures
        # Graph of network elements as edges and gnodes as nodes
        # Sources start from self.START_GNODE
        # Loads terminate in self.END_GNODE
        self.graph = None
        self.graph_with_status = None
        self.graph_source_nodes = set()
        self.graph_source_nodes_with_status = set()
        self.graph_sink_nodes = set()

    # Build models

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
        element key), ``code`` and ``ref``."""
        import networkx as nx  # lazy: keeps networkx off the backend start path
        self.graph = nx.MultiGraph()
        self.graph_source_nodes = set()
        self.graph_source_nodes_with_status = set()
        self.graph_sink_nodes = set()

        disabled_sources = []
        # Edges (u, v, element key) of lines and sources out of service and
        # of open switching devices: only that element's edge is removed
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
                if code in constants.LINE_ELEMENT_CODES and element.fields['in_service']['value'] == False:
                    disabled_edges.append((gnodes[0], gnodes[1], ekey))
                if code in constants.SWITCH_ELEMENT_CODES and element.fields['closed']['value'] == False:
                    disabled_edges.append((gnodes[0], gnodes[1], ekey))
                # Single port elements
                if len(gnodes) == 1:
                    if code in constants.SUPPLY_ELEMENT_CODES:
                        add_element_edge(self.graph, term_node_count, gnodes[0], ekey, code, ref)
                        self.graph_source_nodes.add(term_node_count)
                        if element.fields['in_service']['value'] == False:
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

    # Graph analysis functions

    def get_nodes_between_gnodes(self, gnode1, gnode2, ignore_disabled=True):
        import networkx as nx  # lazy: keeps networkx off the backend start path
        # Select graph
        if ignore_disabled:
            graph = self.graph_with_status
        else:
            graph = self.graph
        # Search in a path from gnode1 to gnode2
        try:
            simple_paths = nx.all_simple_paths(node_graph(graph), gnode1, gnode2)
            result = set(itertools.chain(*simple_paths))
            return result
        except nx.NodeNotFound:
            return set()
        
    def get_upstream_nodes(self, ekey, source_node=None, ignore_disabled=True):
        import networkx as nx  # lazy: keeps networkx off the backend start path
        # Select graph
        if ignore_disabled:
            graph = self.graph_with_status
            graph_source_nodes = self.graph_source_nodes_with_status
        else:
            graph = self.graph
            graph_source_nodes = self.graph_source_nodes
        # Setup
        gnodes = self.gnode_element_mapping_inverted[ekey]
        g0 = gnodes[0]
        result = set()
        # Search in a path from g0 to selected sources
        search_set = [source_node] if source_node else graph_source_nodes
        for source in search_set:
            try:
                simple_paths = nx.all_simple_paths(node_graph(graph), g0, source)
                paths_comb = set(itertools.chain(*simple_paths))
            except nx.NodeNotFound:
                continue
            result = result | paths_comb
        # If upstream nodes do not include selected gnode, remove gnode from set
        adj_nodes_g0 = set(graph.adj[g0]) - set(gnodes)
        if result and not adj_nodes_g0:  # If adj nodes of g0 is null
            result.remove(g0)
        return result

    def get_upstream_element(self, ekey, codes=None, ignore_disabled=True):
        import networkx as nx  # lazy: keeps networkx off the backend start path
        # Select graph
        if ignore_disabled:
            graph = self.graph_with_status
            graph_source_nodes = self.graph_source_nodes_with_status
        else:
            graph = self.graph
            graph_source_nodes = self.graph_source_nodes
        # Setup
        gnodes = self.gnode_element_mapping_inverted[ekey]
        element = self.base_elements[ekey]
        results = dict()
        # If source node, return null
        if element.code in constants.SUPPLY_ELEMENT_CODES:
            return results
        # Search in a path from g0 to all sources. Node paths; at each node
        # pair every element in parallel is looked at (see _first_matches)
        for source in graph_source_nodes:
            try:
                for path in nx.all_simple_paths(node_graph(graph), gnodes[0], source):
                    for u, v in zip(path, path[1:]):
                        e_pair = (u, v)
                        # Case 1 - 1 node load elements; break as cannot be upstream
                        if set(e_pair) & self.graph_sink_nodes:
                            break
                        # Case 2 - 1 node supply elements; no need to check if current element
                        # Case 3 - 2+ node elements; skip the element's own node pair
                        elif set(e_pair) & graph_source_nodes or not set(e_pair).issubset(set(gnodes)):
                            if self._first_matches(graph, u, v, codes, results):
                                break
            except nx.NodeNotFound:
                continue
        return results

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
            element = self.base_elements[item['key']]
            if codes is None or element.code in codes:
                results[item['key']] = element
                matched += 1
        return matched == len(data)

    def get_downstream_element(self, ekey, codes=None, ignore_disabled=True):
        import networkx as nx  # lazy: keeps networkx off the backend start path
        # Select graph
        if ignore_disabled:
            graph = self.graph_with_status
            graph_source_nodes = self.graph_source_nodes_with_status
        else:
            graph = self.graph
            graph_source_nodes = self.graph_source_nodes
        # Setup
        gnodes = self.gnode_element_mapping_inverted[ekey]
        element = self.base_elements[ekey]
        results = dict()
        # If load node, return null
        if len(gnodes) == 1 and element.code not in (constants.SUPPLY_ELEMENT_CODES + ('element_busbar',)):
            return results
        # Search in sink paths by excluding each path to source
        for source in graph_source_nodes:
            # If source element is selected, do not exclude upstream nodes
            if element.code in constants.SUPPLY_ELEMENT_CODES:
                upstream_nodes = set()
                start_gnodes = [gnodes[0]]
            # If busbar element is selected, do not exclude upstream nodes
            elif element.code in ('element_busbar',):
                upstream_nodes = self.get_upstream_nodes(ekey, source_node=source, ignore_disabled=ignore_disabled)
                if upstream_nodes:
                    upstream_nodes.remove(gnodes[0])
                start_gnodes = [gnodes[0]]
            # Else remove upstream element node from start paths
            else:
                upstream_nodes = self.get_upstream_nodes(ekey, source_node=source, ignore_disabled=ignore_disabled)
                if not upstream_nodes:  # If upstream nodes in null, skip source for calculation
                    continue
                # Select start nodes from nodes not in upstream_nodes
                start_gnodes = [gnode for gnode in gnodes if gnode not in upstream_nodes]
            for start_gnode in start_gnodes:
                try:
                    # Node paths; every element in parallel is looked at
                    for path in nx.all_simple_paths(node_graph(graph), start_gnode, self.graph_sink_nodes):
                        # If path shares nodes with upstream skip path
                        if not(set(path) & upstream_nodes):
                            for u, v in zip(path, path[1:]):
                                e_pair = (u, v)
                                # Case 1 - 1 node source elements; break as cannot be downstream
                                if set(e_pair) & graph_source_nodes:
                                    break
                                # Case 2 - 1 node load elements; no need to check if current element
                                # Case 3 - 2+ node elements; skip the element's own node pair
                                elif set(e_pair) & self.graph_sink_nodes or not set(e_pair).issubset(set(gnodes)):
                                    if self._first_matches(graph, u, v, codes, results):
                                        break
                except nx.NodeNotFound:
                    continue
        return results
    
    def get_downstream_element_of_node(self, gnode, codes=None, ignore_disabled=True):
        import networkx as nx  # lazy: keeps networkx off the backend start path
        # Select graph
        if ignore_disabled:
            graph = self.graph_with_status
            graph_source_nodes = self.graph_source_nodes_with_status
        else:
            graph = self.graph
            graph_source_nodes = self.graph_source_nodes
        # Find upstream nodes
        upstream_nodes = set()
        for source in graph_source_nodes:
            try:
                simple_paths = nx.all_simple_paths(node_graph(graph), gnode, source)
                paths_comb = set(itertools.chain(*simple_paths))
            except nx.NodeNotFound:
                continue
            upstream_nodes = upstream_nodes | paths_comb
        upstream_nodes.discard(gnode)
        # Search for all downstream elements
        element_keys = self.gnode_element_mapping[gnode]
        results = dict() 
        for ekey in element_keys:
            element_gnodes = set(self.gnode_element_mapping_inverted[ekey])
            element = self.base_elements[ekey]
            if not (element_gnodes & upstream_nodes) and element.code not in codes:
                el_results = self.get_downstream_element(ekey, codes=codes, ignore_disabled=ignore_disabled)
                results.update(el_results)
        return results

    def get_upstream_node_of_element(self, ekey, ignore_disabled=True):
        gnodes = set(self.gnode_element_mapping_inverted[ekey])
        results = dict()
        if len(gnodes) == 1:
            upstream_nodes_element = gnodes
        else:
            upstream_nodes = self.get_upstream_nodes(ekey, ignore_disabled=ignore_disabled)
            upstream_nodes_element = upstream_nodes & gnodes
        for gnode in upstream_nodes_element:
            key = (ekey[0], gnode)
            if key in self.node_elements:
                results[key] = self.node_elements[key]
        return results

    def get_downstream_node_of_element(self, ekey, ignore_disabled=True):
        gnodes = set(self.gnode_element_mapping_inverted[ekey])
        results = dict()
        if len(gnodes) == 1:
            downstream_nodes_element = gnodes
        else:
            upstream_nodes = self.get_upstream_nodes(ekey, ignore_disabled=ignore_disabled)
            upstream_nodes_element = upstream_nodes & gnodes
            downstream_nodes_element = gnodes - upstream_nodes_element
        for gnode in downstream_nodes_element:
            key = (ekey[0], gnode)
            if key in self.node_elements:
                results[key] = self.node_elements[key]
        return results

    def get_upstream_elements(self, ekey, codes, stop_codes=(), ignore_disabled=True):
        """All elements of ``codes`` on the paths from ``ekey`` to the sources.

        Unlike :meth:`get_upstream_element`, which stops at the nearest match
        on each path, this keeps walking and collects every match. A path
        stops at a load or at an element of ``stop_codes`` (for example
        transformers, to stay inside one voltage level)."""
        import networkx as nx  # lazy: keeps networkx off the backend start path
        if ignore_disabled:
            graph, sources = self.graph_with_status, self.graph_source_nodes_with_status
        else:
            graph, sources = self.graph, self.graph_source_nodes
        gnodes = self.element_nodes(ekey)
        results = dict()
        if graph is None or not gnodes or gnodes[0] not in graph:
            return results
        own_nodes = set(gnodes)
        for source in sources:
            try:
                paths = list(nx.all_simple_paths(node_graph(graph), gnodes[0], source))
            except nx.NodeNotFound:
                continue
            for path in paths:
                for u, v in zip(path, path[1:]):
                    # Loads end the path
                    if {u, v} & self.graph_sink_nodes:
                        break
                    # Each element in parallel: stop elements end their route,
                    # the path goes on while one of them is not a stop element
                    goes_on = False
                    for item in edge_elements(graph, u, v):
                        key = item['key']
                        element = self.base_elements[key]
                        if element.code in stop_codes:
                            continue
                        goes_on = True
                        # Skip the edges of the element itself
                        if key != ekey and not {u, v}.issubset(own_nodes) and element.code in codes:
                            results[key] = element
                    if not goes_on:
                        break
        return results

    def get_check_nodes(self, ekey):
        """Nodes whose fault current is used to check the protection of a
        line or load (sorted gnodes).

        A load is checked at its supply node and a line at its far end, as
        the disconnection rules in ``rulescheck`` do."""
        if self.base_elements[ekey].code in constants.LOAD_ELEMENT_CODES:
            keys = self.get_upstream_node_of_element(ekey)
        else:
            keys = self.get_downstream_node_of_element(ekey)
        return sorted(key[1] for key in keys)

    # Element and node queries

    def element_nodes(self, ekey):
        """Global nodes of an element in port order ([] if it has none)"""
        return self.gnode_element_mapping_inverted.get(ekey, [])

    def busbars_by_node(self):
        """``{gnode: [busbar ekey, ...]}``, the keys sorted"""
        results = dict()
        for ekey, element in sorted(self.base_elements.items()):
            gnodes = self.element_nodes(ekey)
            if element.code == 'element_busbar' and gnodes:
                results.setdefault(gnodes[0], []).append(ekey)
        return results

    def element_in_service(self, ekey):
        """False for a line or source switched out (*In service* off) and a
        switching device left open, as in :meth:`build_graph_model`; True
        for everything else (transformers have no such input).

        Read per element, so that it also serves views built from the
        element list (the earth model)."""
        element = self.base_elements[ekey]
        fields = element.fields
        if element.code in (*constants.LINE_ELEMENT_CODES, *constants.SUPPLY_ELEMENT_CODES):
            return fields.get('in_service', {}).get('value') is not False
        if element.code in constants.SWITCH_ELEMENT_CODES:
            return fields.get('closed', {}).get('value') is not False
        return True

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
        A line or source out of service joins nothing.

        A changeover switch joins its common terminal to the terminal of
        its position, as in its pandapower model; any other element with
        three nodes joins the first to each of the others."""
        element = self.base_elements[ekey]
        gnodes = self.element_nodes(ekey)
        skip = (*constants.TRAFO_ELEMENT_CODES, *constants.NON_ELEMENT_CODES, 'element_busbar')
        if len(gnodes) < 2 or element.code in skip:
            return []
        if element.code == 'element_co_switch' and len(gnodes) == 3:
            position = element.fields.get('position', {}).get('value')
            selected, other = (gnodes[2], gnodes[1]) if position == 2 else (gnodes[1], gnodes[2])
            return [(gnodes[0], selected, True), (gnodes[0], other, False)]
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
            if element.code in ('element_grid', 'element_generator') and gnodes:
                results.append((gnodes[0], ekey, ''))
            elif element.code == 'element_transformer' and len(gnodes) == 2:
                results.append((gnodes[1], ekey, ''))
            elif element.code == 'element_transformer3w' and len(gnodes) == 3:
                results.append((gnodes[1], ekey, '_mv'))
                results.append((gnodes[2], ekey, '_lv'))
        return results

    def earth_model(self, default_system='TN-S'):
        """Earth networks and the earthing connections to them, from the
        project's network list and the element fields
        (:func:`earthnetworks.build_earth_model`, ADR 0047).
        ``default_system`` replaces *Default* on grids."""
        from .earthnetworks import build_earth_model
        return build_earth_model(self, default_system)

    def zone_graph(self, ignore_disabled=False, cut_codes=constants.TRAFO_ELEMENT_CODES):
        """Copy of the network graph with the edges of ``cut_codes`` removed.

        By default the cut is at transformers, so each connected part is one
        voltage level. Every global node is kept, also unconnected ones.
        Returns None before the graph is built."""
        graph = self.graph_with_status if ignore_disabled else self.graph
        if graph is None:
            return None
        graph = graph.copy()
        graph.add_nodes_from(self.global_nodes)
        # Cut only the edges of those elements: a parallel element keeps its own
        graph.remove_edges_from([(u, v, k) for u, v, k, data in graph.edges(keys=True, data=True)
                                 if data.get('code') in cut_codes])
        return graph

    def zones(self, ignore_disabled=False, cut_codes=constants.TRAFO_ELEMENT_CODES):
        """Connected parts of :meth:`zone_graph` as node sets, sorted by their
        lowest node. They include the graph's terminal nodes of sources and
        loads."""
        import networkx as nx  # lazy: keeps networkx off the backend start path
        graph = self.zone_graph(ignore_disabled, cut_codes)
        if graph is None:
            return []
        return sorted(nx.connected_components(graph), key=min)

    # Export results routines

    def export_element_graph_html(self, filename):
        HTML, HEAD, STYLE, BODY, DIV = Tag('html'), Tag('head'), Tag('style'), Tag('body'), Tag('div')
        TABLE, TR, TH, TD, SCRIPT = Tag('table'), Tag('tr'), Tag('th'), Tag('td'), Tag('script')
        H2 = Tag('h2')
        # Style and headers
        style = 'tr:first {background:#e1e1e1;} th,td {text-align:center; border:1px solid #e1e1e1;}'
        nodes = [{'id': int(x), 'label': str(x)} for x in self.graph.nodes]
        edges = [{'from':  int(x), 'to':  int(y), 'label': d['ref']} for (x,y,d) in self.graph.edges(data=True)]
        nodes_json = json.dumps(nodes)
        edges_json = json.dumps(edges)
        script = "var data = {nodes: new vis.DataSet(%s), edges: new vis.DataSet(%s)};" % (nodes_json, edges_json)
        script += "var container = document.getElementById('net');"
        script += "var network = new vis.Network(container, data);"
        script += "network.setOptions({interaction: {zoomView: true}});"
        page = HTML(
            HEAD(STYLE(style)),
            BODY(DIV(id='net', style="border:1px solid #f1f1f1;max-width:90%")),
            SCRIPT(src="https://cdnjs.cloudflare.com/ajax/libs/vis/4.18.1/vis.min.js"),
            SCRIPT(Raw(script))
            )
        with open(filename, 'w', encoding='utf-8') as fp:
            fp.write(page.html)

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

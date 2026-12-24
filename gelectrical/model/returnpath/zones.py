#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
# gElectrical
# An electrical network analysis program
# Copyright (C) 2014-2026 Manu Varkey <manuvarkey@gmail.com>
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program.  If not, see <http://www.gnu.org/licenses/>.

"""The zones of a network and their earth connections (ADR 0047, 0048).

* A *zone* is a part of the network joined by lines and closed switching
  devices. It ends at the transformers, as the current of an earth fault
  returns to the winding that feeds it.
* A *group* is the set of zones whose protective conductors are connected,
  through an earth network that they share or through an open switching device.
  A fault in one zone raises the voltage of the protective conductors in the
  others.
* When one zone of a group is solved, the others are *attached* to it. They
  take part with their return layer only (the protective conductors), as their
  phase conductors carry no current for this fault.

:class:`ZoneSet` holds the zones of a network for one set of nodes and gathers
what the solver needs for each of them."""

from dataclasses import dataclass, field

from networkx.utils import UnionFind

from ..earthnetworks import BODY, NEUTRAL, build_earth_model
from .sections import BOND_SECTION, COUPLED, EARTH, line_section
from .solver import ZoneEarth, ZoneModel, network_key


# Zones of the network

@dataclass
class Zone:
    """Nodes joined by in-service lines and closed switching devices"""
    nodes: list      # gnodes of the zone
    branches: list   # [(u, w, ekey)] of the lines and closed switching devices
    sources: dict    # {gnode: [ekey]}: the source windings feeding each
                     # source node (grids, generators, transformer secondaries)
    bonds: list = field(default_factory=list)  # [(u, w, ekey)] open switching
                     # devices with at least one end in the zone (ADR 0048)

    def inner_bonds(self):
        """The open switching devices with both ends in the zone"""
        nodes = set(self.nodes)
        return [(u, w, ekey) for u, w, ekey in self.bonds if u in nodes and w in nodes]


def earth_zones(network, zone_nodes):
    """Split ``zone_nodes`` into :class:`Zone` objects.

    The zones are the parts of the in-service network joined by lines and
    closed switching devices (they end at transformers), keeping only
    ``zone_nodes``. Transformer secondary terminals are sources, as are
    grids and generators. Open switching devices do not join zones; each
    zone lists those it touches (``bonds``), whose protective conductor
    runs through (ADR 0048).

    This reads the element list (:meth:`NetworkModel.element_links`), not
    the network graph, as the graph keeps open switching devices out while
    their protective conductor runs through."""
    in_service = network.in_service_keys()

    # Step 1: source windings in service
    sources = {}
    for gnode, ekey, _suffix in network.source_windings():
        if ekey in in_service and gnode in zone_nodes:
            sources.setdefault(gnode, []).append(ekey)

    # Step 2: the node pairs joined by lines and closed switching devices,
    # and those of open devices (protective conductor only)
    links, bonds = [], []
    for ekey in sorted(network.base_elements):
        for u, w, closed in network.element_links(ekey):
            (links if closed else bonds).append((ekey, (u, w)))

    # Step 3: parts of the whole network, then the zone nodes of each part
    # with the branches between them and their sources
    parts = UnionFind(network.global_nodes)
    for _ekey, (u, w) in links:
        parts.union(u, w)
    members = {}
    for node in sorted(zone_nodes):
        if node in parts.parents:
            members.setdefault(parts[node], []).append(node)
    zones = []
    for nodes in sorted(members.values(), key=min):
        zone = Zone(nodes, [], {node: sources[node] for node in nodes if node in sources})
        node_set = set(nodes)
        for ekey, (u, w) in links:
            if u in node_set and w in node_set:
                zone.branches.append((u, w, ekey))
        zone.bonds = [(u, w, ekey) for ekey, (u, w) in bonds if u in node_set or w in node_set]
        zones.append(zone)
    return zones


# Earth networks of the analysis (ADR 0047)

def analysis_earth_model(network, default_system):
    """:class:`EarthModel` of a network as the analysis sees it (elements
    not in service drop out, see :meth:`EarthModel.in_service_view`).
    ``default_system`` replaces *Default* on the sources."""
    return build_earth_model(network, default_system).in_service_view(network.in_service_keys())


def _own_connections(model, zone):
    """``(body, neutral)`` connections of a zone's nodes: every exposed-parts
    connection, and the neutrals of the zone's in-service source windings"""
    nodes = set(zone.nodes)
    body = [(c.gnode, c.network) for c in model.connections if c.kind == BODY and c.gnode in nodes]
    neutral = [(c.gnode, c.network) for c in model.connections
               if c.kind == NEUTRAL and c.ekey in zone.sources.get(c.gnode, ())]
    return body, neutral


def zone_groups(model, zones):
    """``{zone index: [zone indices]}``: zones joined by an open switching
    device (ADR 0048), or by an earth network that the exposed parts of
    nodes in more than one of them are on.

    An ideal network (0 Ohm) joins nothing: it is the 0 V reference, so
    no voltage passes through it. Grid connections count in their own zone
    only (the upstream neutral is earthed at its own source, C20). Networks
    joined by earth links count as one here (:meth:`EarthModel.link_groups`).

    Networks coupled through the soil join the zones too (ADR 0081). There a
    source neutral counts as well, also that of a grid: it leads its own zone's
    fault current into the soil, which raises the network of the other zone."""
    zone_of = {node: i for i, zone in enumerate(zones) for node in zone.nodes}
    linked_root = model.link_groups()
    groups = UnionFind(range(len(zones)))
    for zone in zones:
        for u, w, _ekey in zone.bonds:
            if u in zone_of and w in zone_of:
                groups.union(zone_of[u], zone_of[w])
    first = {}
    for c in model.connections:
        if c.kind != BODY or c.local or model.networks[c.network].ideal or c.gnode not in zone_of:
            continue
        i = zone_of[c.gnode]
        root = linked_root.get(c.network, c.network)
        if root in first:
            groups.union(first[root], i)
        else:
            first[root] = i
    coupled = model.coupled_networks()
    if coupled:
        root_of = model.link_groups(coupled=True)
        roots = {root_of[uid] for uid in coupled}
        first = {}
        for c in model.connections:
            if c.gnode not in zone_of or root_of[c.network] not in roots:
                continue
            if c.network in coupled or (c.kind == BODY and not c.local):
                groups.union(first.setdefault(root_of[c.network], zone_of[c.gnode]), zone_of[c.gnode])
    result = {}
    for i in range(len(zones)):
        result.setdefault(groups[i], []).append(i)
    return {i: members for members in result.values() for i in members}


class ZoneSet:
    """The zones of a network for one set of nodes, with their sections and
    earth connections.

    ``nodes`` are the gnodes to divide into zones. ``earth_model`` is the
    :class:`EarthModel` of the analysis (:func:`analysis_earth_model`),
    ``f_hz`` the grid frequency and ``rho_ohm_m`` the soil resistivity of the
    project (Ohm.m).

    ``zones`` is a list of :class:`Zone`. ``groups`` is ``{zone index: [indices
    of the zones in its group]}`` (:func:`zone_groups`). The methods take the
    index of a zone in this list, and the case: 'max' for the largest fault
    current (cold conductors) or 'min' for the smallest (hot conductors). Each
    answer is worked out when it is first asked for, and then kept."""

    def __init__(self, network, earth_model, nodes, f_hz, rho_ohm_m):
        self.network = network
        self.earth_model = earth_model
        self.f_hz = f_hz
        self.rho_ohm_m = rho_ohm_m
        self.zones = earth_zones(network, nodes)
        self.groups = zone_groups(earth_model, self.zones)
        self._sections = {}  # (zone index, case) -> sections
        self._models = {}  # (zone index, case) -> ZoneModel

    def sections(self, index, case):
        """``[(u, w, Section)]`` of the branches of a zone, with the open
        switching devices inside it as BOND sections"""
        key = (index, case)
        if key not in self._sections:
            zone = self.zones[index]
            sections = [(u, w, line_section(self.network.base_elements[ekey], self.f_hz, self.rho_ohm_m, case))
                        for u, w, ekey in zone.branches]
            self._sections[key] = sections + [(u, w, BOND_SECTION) for u, w, _ekey in zone.inner_bonds()]
        return self._sections[key]

    def model(self, index, case):
        """The :class:`ZoneModel` of a zone, with its own earth networks and the
        return layers of the other zones of its group attached"""
        key = (index, case)
        if key not in self._models:
            self._models[key] = ZoneModel(self.zones[index].nodes, self.sections(index, case), self._earth(index, case))
        return self._models[key]

    def _earth(self, index, case):
        """:class:`ZoneEarth` of a zone: its own earth networks, and the return
        layers of the other zones of its group.

        In an attached zone only the return layer counts: the exposed-parts
        connections, and the neutrals of bonded source nodes (whose phase and
        return nodes are joined). A grid's connections are left out there, as
        the neutral of the supply network is earthed at its own source and not
        here (C20)."""
        model = self.earth_model
        zone = self.zones[index]
        body, neutral = _own_connections(model, zone)
        keep, branches, joins, attached_body = self._attached_layers(index, body, neutral, case)
        body = body + attached_body
        # An earth link can lead on to a network that no node here is connected
        # to. It takes a part of the earth current too, so it is added. So is a
        # network coupled through the soil: it is raised by the fault
        uids = model.linked_networks({uid for _node, uid in body + neutral}, coupled=True)
        links = tuple((link.a, link.b, link.z) for link in model.links if link.a in uids and link.b in uids)
        return ZoneEarth(frozenset(zone.nodes), {uid: model.resistance(uid) for uid in sorted(uids)}, tuple(body),
                         tuple(neutral), keep, branches, joins, links, tuple(model.couplings_between(uids)))

    def _attached_layers(self, index, zone_body, zone_neutral, case):
        """``(nodes, branches, joins, body)`` of the return layers of the zones
        attached to zone ``index`` (see :meth:`_earth`):

        * ``nodes``: the attached nodes that have a connection to the zone,
        * ``branches``: ``(a, b, Z)`` of their return conductors (Ohm),
        * ``joins``: ``(a, b)`` of the nodes joined without impedance. One of the
          two may be a node of the zone itself, where an open switching device is
          between it and an attached zone,
        * ``body``: ``(node, network)`` of their connections to earth networks.

        ``zone_body`` are the same connections of the zone itself, ``zone_neutral``
        those of its source neutrals."""
        model, zones, zone = self.earth_model, self.zones, self.zones[index]
        members = [i for i in self.groups.get(index, [index]) if i != index]
        empty = (frozenset(), (), (), [])
        if not members:
            return empty
        zone_nodes = set(zone.nodes)
        member_nodes = {node for i in members for node in zones[i].nodes}
        member_sources = {node: keys for i in members for node, keys in zones[i].sources.items()}

        # Step 1: return conductors of the attached zones, and the open
        # switching devices between the zones (their PE runs through)
        branches, joins = [], []
        for i in members:
            for u, w, sec in self.sections(i, case):
                if sec.kind == COUPLED and sec.z_ss:
                    branches.append((u, w, sec.z_ss))
                elif sec.kind != EARTH:
                    joins.append((u, w))
        # Which zone each node of the group is in (-1: the zone being solved).
        # A device inside one zone is already a BOND section of that zone.
        zone_of = {node: i for i in members for node in zones[i].nodes}
        zone_of.update({node: -1 for node in zone_nodes})
        bonds = {(u, w) for z in [zone, *(zones[i] for i in members)] for u, w, _ekey in z.bonds}
        joins += sorted(((u, w) for u, w in bonds if u in zone_of and w in zone_of and zone_of[u] != zone_of[w]),
                        key=str)

        # Step 2: their earth connections on the return layer: the exposed
        # parts, and the neutrals of bonded source nodes (grids excluded)
        connections = [c for c in model.connections if c.gnode in member_nodes and not c.local]
        body_uids = {}
        for c in connections:
            if c.kind == BODY:
                body_uids.setdefault(c.gnode, set()).add(c.network)
        neutrals = [c for c in connections if c.kind == NEUTRAL and c.ekey in member_sources.get(c.gnode, ())]
        bonded = {c.gnode for c in neutrals if c.network in body_uids.get(c.gnode, ())}
        body = [(c.gnode, c.network) for c in connections if c.kind == BODY]
        body += [(c.gnode, c.network) for c in neutrals if c.gnode in bonded]

        # Step 3: keep the attached parts that reach the zone being solved,
        # through return conductors or non-ideal networks; the others carry no
        # current for its faults
        parts = UnionFind()
        for a, b in joins:
            parts.union(a, b)
        for a, b, _z in branches:
            parts.union(a, b)
        for node, uid in body + list(zone_body):
            if not model.networks[uid].ideal:
                parts.union(node, network_key(uid))
        for link in model.links:
            if not (model.networks[link.a].ideal or model.networks[link.b].ideal):
                parts.union(network_key(link.a), network_key(link.b))
        # A soil coupling passes on a voltage too, also from a neutral's network
        coupled = model.coupled_networks()
        for node, uid in zone_neutral:
            if uid in coupled:
                parts.union(node, network_key(uid))
        for coupling in model.couplings:
            parts.union(*(network_key(uid) for uid in coupling.networks))
        roots = {parts[node] for node in zone_nodes if node in parts.parents}
        keep = frozenset(node for node in member_nodes if node in parts.parents and parts[node] in roots)
        if not keep:
            return empty
        reached = keep | zone_nodes
        return (keep, tuple(b for b in branches if b[0] in keep and b[1] in keep),
                tuple(j for j in joins if j[0] in reached and j[1] in reached),
                [(node, uid) for node, uid in body if node in keep])

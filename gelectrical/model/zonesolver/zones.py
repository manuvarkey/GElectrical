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
  take part with their protective conductors and neutrals only, as their
  phase conductors carry no current for this fault.

:class:`ZoneSet` holds the zones of a network for one set of nodes and gathers
what the solver needs for each of them."""

import copy
import math
from dataclasses import dataclass, field, replace

from networkx.utils import UnionFind

from ...core import constants
from ...core.equipment import (BOND_SECTION, CONDUCTORS, COUPLED, L1, N, NO_NEUTRAL, OPEN_NEUTRAL_SECTION,
                               OWN_NEUTRAL, PE, PEN_NEUTRAL, PHASE, UNKNOWN_NEUTRAL, ZERO_SECTION, BusbarData, GeneratorData,
                               GridData, LineData, SinglePhaseTransformerData, SwitchData, Transformer3wData,
                               TransformerData)
from ..earthnetworks import BODY, NEUTRAL, build_earth_model
from .solver import ZoneEarth, ZoneModel, network_key


def line_section(element, f_hz, rho_ohm_m, case):
    """Conductors (:class:`Section`) of a two-node element in its closed position:
    lines describe their own, everything else (switching devices) joins
    all conductors. For the case 'load' with the capacitance of the line."""
    if element.code not in constants.LINE_ELEMENT_CODES or not hasattr(element, 'return_path_section'):
        return ZERO_SECTION
    section = element.return_path_section(f_hz, rho_ohm_m, case)
    if case != 'load':
        return section
    data = next(data for data in element.equipment() if isinstance(data, LineData))
    scale, omega = data.length_km*data.parallel, 2*math.pi*f_hz
    return replace(section, y_1=complex(data.g_us_per_km*1e-6, omega*data.c_nf_per_km*1e-9)*scale,
                   y_0=1j*omega*data.c0n_nf_per_km*1e-9*scale)


def open_section(element):
    """Conductors of an open switching device: its PE is joined, and its neutral
    too unless its poles switch it (ADR 0048, 0053)"""
    switched = any(isinstance(data, SwitchData) and data.switches_neutral for data in element.equipment())
    return OPEN_NEUTRAL_SECTION if switched else BOND_SECTION


def source_winding(element, suffix):
    """``(kV, Ohm)`` of a source winding: the nominal voltage of the network on it,
    and the impedance between its neutral point and earth"""
    for data in element.equipment():
        if isinstance(data, (GridData, GeneratorData)):
            return data.vn_kv, getattr(data, 'z_neutral_ohm', 0j)
        if isinstance(data, TransformerData):
            return data.vn_lv_sys_kv, data.z_neutral_ohm
        if isinstance(data, SinglePhaseTransformerData):
            return data.vn_lv_kv, 0j
        if isinstance(data, Transformer3wData):
            return (data.vn_mv_sys_kv if suffix == '_mv' else data.vn_lv_sys_kv), 0j
    return None, 0j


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
    joined by earth links or coupled through the soil (ADR 0081) count as one
    here (:meth:`EarthModel.link_groups`).

    On a coupled network a source neutral counts as well, also that of a grid:
    it leads its own zone's fault current into the soil, which raises the
    networks of the other zone."""
    zone_of = {node: i for i, zone in enumerate(zones) for node in zone.nodes}
    root_of = model.link_groups()
    coupled = model.coupled_networks()
    groups = UnionFind(range(len(zones)))

    # Step 1: join the zones on both sides of an open switching device
    for zone in zones:
        for u, w, _ekey in zone.bonds:
            if u in zone_of and w in zone_of:
                groups.union(zone_of[u], zone_of[w])

    # Step 2: join the zones on the same earth network, each to the first one found on it
    first_on = {}  # {network, or one of those linked with it: zone index}
    for c in model.connections:
        joins = c.kind == BODY and not c.local and not model.networks[c.network].ideal
        if c.gnode in zone_of and (joins or c.network in coupled):
            i = zone_of[c.gnode]
            groups.union(first_on.setdefault(root_of[c.network], i), i)

    # Step 3: the members of the group of each zone
    result = {}
    for i in range(len(zones)):
        result.setdefault(groups[i], []).append(i)
    return {i: members for members in result.values() for i in members}


def _returns_side_by_side(section):
    """A line without the distance D (PHASE) with its PE as a conductor of its own,
    coupled with the phases and the neutral as if all lay far from the earth. Its
    loops from phase to PE and from phase to neutral stay the same. Only
    to test whether a result depends on D, never for a result."""
    if section.neutral != OWN_NEUTRAL:
        return section
    z_1, z_pe = section.z_cc - section.z_pp, section.z_pp
    z_n = section.z_nn + section.z_pp - 2*section.z_cn
    m = 10j*abs(section.z_cc)
    return replace(section, kind=COUPLED, z_cc=z_1 + m, z_pp=m, z_cn=m, z_cs=m, z_ns=m, z_nn=z_n + m, z_ss=z_pe + m)


def _missing_data(section):
    """True for a line whose data leaves a part of its impedances open"""
    return section.neutral == UNKNOWN_NEUTRAL or section.kind == PHASE and section.neutral == OWN_NEUTRAL


def _with_known_neutral(section, factor=0.01):
    """A neutral without data as a conductor, its impedance ``factor`` times that of a
    phase. Only to test whether a result depends on it."""
    if section.neutral != UNKNOWN_NEUTRAL:
        return section
    z_cn = section.z_pp
    return replace(section, neutral=OWN_NEUTRAL, z_cn=z_cn, z_ns=section.z_cs if section.kind == COUPLED else z_cn,
                   z_nn=z_cn + factor*section.z_1)


def _with_other_limits(section):
    """The other limit of what the data of a line leaves open"""
    section = _with_known_neutral(section, 100)
    return _returns_side_by_side(section) if section.kind == PHASE else section


def _with_sections(model, change, **inputs):
    """The :class:`ZoneModel` ``model`` with ``change(section)`` in place of each section, also of
    those of the attached zones. ``inputs``: what else is different (:meth:`ZoneModel.changed`)"""
    def changed(sections):
        return [(u, w, change(sec)) for u, w, sec in sections]
    return model.changed(sections=changed(model.sections),
                         earth=replace(model.earth, sections=tuple(changed(model.earth.sections))), **inputs)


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
    current (cold conductors), 'min' for the smallest (hot conductors) or 'load' for
    a load flow (conductors at working temperature). Each
    answer is worked out when it is first asked for, and then kept.

    A zone above 1 kV has no neutral conductor. The library has the zero sequence
    impedance of its cables with the return in the armour or screen, also as
    Z0n, and that would be taken for a neutral.

    ``conductors`` are those that take part. ``sources`` is ``{(gnode, ekey):
    SourceData}`` with the voltage and impedances of the sources.
    ``source_networks`` is ``{case: [SourceNetwork]}`` of the zones that need one
    (:meth:`source_networks_needed`). A source that is in neither is ideal."""

    def __init__(self, network, earth_model, nodes, f_hz, rho_ohm_m, conductors=CONDUCTORS, sources=None,
                 source_networks=None):
        self.network = network
        self.earth_model = earth_model
        self.f_hz = f_hz
        self.rho_ohm_m = rho_ohm_m
        self.conductors = conductors
        self.sources = sources or {}
        self.source_networks = source_networks or {}
        self._windings = {(node, ekey): source_winding(network.base_elements[ekey], suffix)
                          for node, ekey, suffix in network.source_windings()}
        self._use_zones(earth_zones(network, nodes))

    def _use_zones(self, zones):
        """Work out what follows from the ``zones``"""
        network = self.network
        self.zones = zones
        self.groups = zone_groups(self.earth_model, zones)
        self.has_neutral = [self._zone_has_neutral(zone) for zone in self.zones]
        joined = {node for ekey, element in network.base_elements.items() for node in network.element_nodes(ekey) or ()
                  if any(isinstance(data, BusbarData) and data.n_pe_joined for data in element.equipment())}
        # Nodes of each zone where N and PE are joined at a busbar
        self.n_pe_joined = [sorted(joined & set(zone.nodes), key=str) if has_neutral else []
                            for zone, has_neutral in zip(self.zones, self.has_neutral)]
        self._sections = {}  # (zone index, case) -> sections
        self._models = {}  # (zone index, case) -> ZoneModel

    def merged(self, members):
        """The same zones with those of the indices ``members`` as one, which comes
        first. It is for a load flow: a load current of one zone can return through
        the conductors of another one, so they are solved together."""
        parts = [self.zones[index] for index in members]
        one = Zone(sorted(node for zone in parts for node in zone.nodes),
                   [branch for zone in parts for branch in zone.branches],
                   {node: ekeys for zone in parts for node, ekeys in zone.sources.items()},
                   sorted({bond for zone in parts for bond in zone.bonds}, key=str))
        others = [zone for index, zone in enumerate(self.zones) if index not in members]
        result = copy.copy(self)
        result._use_zones([one, *others])
        return result

    def _zone_has_neutral(self, zone):
        """False for a zone above 1 kV"""
        voltages = [self._windings[node, ekey][0] for node, ekeys in zone.sources.items() for ekey in ekeys]
        return all(vn_kv is None or vn_kv <= constants.LV_LIMIT_KV for vn_kv in voltages)

    def sections(self, index, case):
        """``[(u, w, Section)]`` of the branches of a zone, with the open
        switching devices inside it"""
        key = (index, case)
        if key not in self._sections:
            zone = self.zones[index]
            sections = [(u, w, line_section(self.network.base_elements[ekey], self.f_hz, self.rho_ohm_m, case))
                        for u, w, ekey in zone.branches]
            sections += [(u, w, open_section(self.network.base_elements[ekey])) for u, w, ekey in zone.inner_bonds()]
            if not self.has_neutral[index]:
                sections = [(u, w, replace(sec, neutral=NO_NEUTRAL)) for u, w, sec in sections]
            self._sections[key] = sections
        return self._sections[key]

    def model(self, index, case):
        """The :class:`ZoneModel` of a zone, with its own earth networks and the
        protective conductors and neutrals of the other zones of its group attached.

        A neutral without data (UNKNOWN_NEUTRAL) carries no current in it.
        :meth:`uncertain_nodes` says where that matters."""
        key = (index, case)
        if key not in self._models:
            zone = self.zones[index]
            sources = {node: [self.sources.get((node, ekey)) for ekey in ekeys] for node, ekeys in zone.sources.items()}
            bonds = [node for i in self.groups.get(index, [index]) for node in self.n_pe_joined[i]]
            earth = self._earth(index, case)
            feeder = next((f for f in self.source_networks.get(case, ()) if set(f.nodes) <= set(zone.sources)), None)
            self._models[key] = ZoneModel(zone.nodes, self.sections(index, case), earth,
                                          bonds=[node for node in bonds if node in earth.nodes | earth.attached],
                                          conductors=self.conductors, sources=sources, feeder=feeder,
                                          neutral_impedances=self._neutral_impedances(index) if feeder else None)
        return self._models[key]

    # Load flow (ADR 0086 D4)

    def load_flow_models(self, index, sources, known):
        """The :class:`ZoneModel` of a zone for a load flow, one or two of them.

        ``sources`` is ``{node: [SourceData]}``, ``known`` are the nodes whose phase
        currents come from pandapower. There are two models if a line has data
        missing (:meth:`uncertain_nodes`): each takes the missing part at one of its
        limits. A value counts only where both give the same."""
        model = self.model(index, 'load')
        data_missing = any(_missing_data(sec) for _u, _w, sec in (*model.sections, *model.earth.sections))
        limits = (_with_known_neutral, _with_other_limits) if data_missing else (_with_known_neutral,)
        return [_with_sections(model, limit, sources=sources, known=known,
                               neutral_impedances=self._neutral_impedances(index)) for limit in limits]

    def lines_without_data(self, index):
        """The lines of a zone for which :meth:`load_flow_models` has two models"""
        return {ekey for (_u, _w, ekey), (_a, _b, sec) in zip(self.zones[index].branches, self.sections(index, 'load'))
                if _missing_data(sec)}

    def neutral_nodes(self, index):
        """The nodes of a zone that the neutral or PEN joins to the star point of one
        of its sources"""
        zone = self.zones[index]
        joined = UnionFind(zone.nodes)
        for u, w, sec in self.sections(index, 'load'):
            if sec.neutral != NO_NEUTRAL:
                joined.union(u, w)
        fed = {joined[node] for node in zone.sources} if self.has_neutral[index] else set()
        return {node for node in zone.nodes if joined[node] in fed}

    def neutral_shares_current(self, index):
        """True if a neutral conductor of the zone is joined to the PE or to earth at two
        or more places. The load current then returns through both. Places that a
        switching device joins are one."""
        model = self.model(index, 'load')
        points, nodes = model.points, [*model.nodes, *model.earth.attached]
        sections = [*model.sections, *model.earth.sections]
        # Step 1: the places, and the places that a neutral conductor joins. A PEN is
        # joined at both ends, but it is one conductor and no way beside the PE
        places = UnionFind(nodes)
        for u, w, sec in sections:
            if N in sec.joined:
                places.union(u, w)
        joined = UnionFind(places[node] for node in nodes)
        for u, w, sec in sections:
            if sec.neutral in (OWN_NEUTRAL, UNKNOWN_NEUTRAL) and N not in sec.joined:
                joined.union(places[u], places[w])
        # Step 2: count the places with a bond on each neutral
        earthed = {points[(PE, node)] for node in nodes} | {points[network_key(uid)] for uid in model.earth.networks}
        links = {node for node, _uid, _z in model.neutral_links}
        bonded = {}
        for node in nodes:
            if points[(N, node)] in earthed or node in links:
                bonded.setdefault(joined[places[node]], set()).add(places[node])
        return any(len(bonded.get(joined[places[node]], ())) > 1 for node in model.nodes)

    # Sources

    def use_source_networks(self, source_networks):
        """Work with ``source_networks`` ``{case: [SourceNetwork]}`` from now on. The
        zones and their sections stay."""
        self.source_networks = source_networks
        self._models = {}

    def source_networks_needed(self):
        """``[(source nodes, ekeys of the zone's lines and switching devices)]`` of the
        zones that need the impedances of their sources: those with two or more
        source nodes, and those with an impedance in a neutral point.

        With one source node each fault current goes through the same source
        impedance, in the actual network and in pandapower's. It drops out of the
        correction, so an ideal source gives the exact result."""
        return [(sorted(zone.sources, key=str), sorted({ekey for _u, _w, ekey in zone.branches}))
                for index, zone in enumerate(self.zones) if len(zone.sources) > 1 or self._neutral_impedances(index)]

    def _neutral_impedances(self, index):
        """``{(node, earth network): Ohm}`` between the star points of a zone and earth.
        Empty above 1 kV: the star points of two transformers are not joined
        there, so each impedance stays in the Z0 of its own source."""
        zone = self.zones[index]
        if not self.has_neutral[index]:
            return {}
        # The star points at one node are joined by the neutral busbar, so their
        # impedances to the same earth network are in parallel
        values = {}
        for c in self.earth_model.connections:
            if c.kind == NEUTRAL and c.ekey in zone.sources.get(c.gnode, ()):
                values.setdefault((c.gnode, c.network), []).append(self._windings[c.gnode, c.ekey][1])
        return {key: 1/sum(1/z for z in found) for key, found in values.items() if all(found)}

    # Neutrals without data

    def uncertain_nodes(self, index, case, conductor):
        """The nodes of a zone at which the loop between L1 and ``conductor`` (PE or N)
        depends on line data that is not there. Their fault gets no value.

        The loop is worked out again with the unknown part at its other limit. A
        node where both give the same does not depend on it:

        * a neutral whose impedance is not known: open, and without impedance,
        * a line without the distance to its return conductor (PHASE). It has the
          impedance of the whole loop, but not how it is shared between the phase and
          the return conductor. That is enough until the neutral and the PE share a
          current, so it is worked out with another way of sharing it."""
        model = self.model(index, case)
        everywhere = [*self.sections(index, case), *model.earth.sections]
        # Step 1: the variants of the zone
        variants = []
        unknown = [(u, w) for u, w, sec in everywhere if sec.neutral == UNKNOWN_NEUTRAL]
        if unknown:
            variants.append(model.changed(neutral_joins=unknown))
        if any(sec.kind == PHASE and sec.neutral == OWN_NEUTRAL for _u, _w, sec in everywhere) and model.neutral_takes_part():
            def shared_otherwise(section):
                if section.kind != PHASE:
                    return section
                # Line to earth: the PE alone. To the neutral: N and PE side by side
                return replace(section, neutral=NO_NEUTRAL) if conductor == PE else _returns_side_by_side(section)
            variants.append(_with_sections(model, shared_otherwise))
        if not variants:
            return set()

        # Step 2: the nodes at which one of them gives another loop
        faults = [m.faults(L1, conductor, through_ties=conductor == PE) for m in (model, *variants)]
        if None in faults:
            return set(model.nodes)

        def differs(loop, other):
            if loop is None or other is None:
                return loop is not other
            return abs(other - loop) > 1e-9*max(abs(loop), 1e-3)

        first, *others = faults
        return {node for node in model.nodes if any(differs(first.loop(node), other.loop(node)) for other in others)}

    def _earth(self, index, case):
        """:class:`ZoneEarth` of a zone: its own earth networks, and the protective
        conductors and neutrals of the other zones of its group.

        A grid's connections are left out in an attached zone, as
        the neutral of the supply network is earthed at its own source and not
        here (C20)."""
        model = self.earth_model
        zone = self.zones[index]
        body, neutral = _own_connections(model, zone)
        keep, sections, attached_body, attached_neutral = self._attached_conductors(index, body, neutral, case)
        body, neutral = body + attached_body, neutral + attached_neutral
        # An earth link can lead on to a network that no node here is connected
        # to. It takes a part of the earth current too, so it is added. So is a
        # network coupled through the soil: it is raised by the fault
        uids = model.linked_networks({uid for _node, uid in body + neutral}, coupled=True)
        links = tuple((link.a, link.b, link.z) for link in model.links if link.a in uids and link.b in uids)
        return ZoneEarth(frozenset(zone.nodes), {uid: model.resistance(uid) for uid in sorted(uids)}, tuple(body),
                         tuple(neutral), keep, sections, links, tuple(model.couplings_between(uids)))

    def _attached_conductors(self, index, zone_body, zone_neutral, case):
        """``(nodes, sections, body, neutral)`` of the zones attached to zone
        ``index`` (see :meth:`_earth`):

        * ``nodes``: the attached nodes that have a connection to the zone,
        * ``sections``: ``(a, b, Section)`` of the lines and switching devices
          between them. One of the two may be a node of the zone itself, where an
          open switching device is between it and an attached zone,
        * ``body``: ``(node, network)`` of their connections to earth networks,
        * ``neutral``: the same of their source neutrals. Empty where the neutral
          does not take part.

        ``zone_body`` are the same connections of the zone itself, ``zone_neutral``
        those of its source neutrals."""
        model, zones = self.earth_model, self.zones
        members = [i for i in self.groups.get(index, [index]) if i != index]
        nothing = (frozenset(), (), [], [])
        if not members:
            return nothing
        # The zone of each node of the group, the zone being solved included
        zone_of = {node: i for i in (index, *members) for node in zones[i].nodes}
        member_nodes = {node for i in members for node in zones[i].nodes}
        member_sources = {node: keys for i in members for node, keys in zones[i].sources.items()}

        # Step 1: lines and devices of the attached zones, and the open
        # switching devices between the zones (their PE runs through). A return
        # conductor without impedance (a line of no length) joins its ends
        sections = [(u, w, BOND_SECTION if sec.kind == COUPLED and not sec.z_ss else sec)
                    for i in members for u, w, sec in self.sections(i, case)]
        bonds = {bond for i in (index, *members) for bond in zones[i].bonds}
        for u, w, ekey in sorted(bonds, key=str):
            # A device inside one zone is already a section of that zone
            if u not in zone_of or w not in zone_of or zone_of[u] == zone_of[w]:
                continue
            section = open_section(self.network.base_elements[ekey])
            if not (self.has_neutral[zone_of[u]] and self.has_neutral[zone_of[w]]):
                section = replace(section, neutral=NO_NEUTRAL)
            sections.append((u, w, section))

        # Step 2: their earth connections: the exposed parts, and the neutrals of
        # the sources (grids excluded). The neutral of a bonded source is on the
        # PE too
        connections = [c for c in model.connections if c.gnode in member_nodes and not c.local]
        body_uids = {}
        for c in connections:
            if c.kind == BODY:
                body_uids.setdefault(c.gnode, set()).add(c.network)
        neutrals = [c for c in connections if c.kind == NEUTRAL and c.ekey in member_sources.get(c.gnode, ())]
        bonded = {c.gnode for c in neutrals if c.network in body_uids.get(c.gnode, ())}
        body = [(c.gnode, c.network) for c in connections if c.kind == BODY]
        body += [(c.gnode, c.network) for c in neutrals if c.gnode in bonded]
        neutral = [(c.gnode, c.network) for c in neutrals] if N in self.conductors else []

        # Step 3: leave out the nodes without a connection to the zone being solved
        keep = self._joined_to_zone(index, members, sections, body + list(zone_body), neutral, zone_neutral)
        if not keep:
            return nothing
        reached = keep.union(zones[index].nodes)
        return (keep, tuple(s for s in sections if s[0] in reached and s[1] in reached),
                [(node, uid) for node, uid in body if node in keep], [(node, uid) for node, uid in neutral if node in keep])

    def _joined_to_zone(self, index, members, sections, body, neutral, zone_neutral):
        """The nodes of the attached zones ``members`` that conductors or earth networks join
        to zone ``index``. The others carry no current for its faults.

        ``sections`` are the lines and devices of the attached zones, ``body`` the connections
        of the exposed parts of all these zones, ``neutral`` those of the source neutrals of the
        attached zones, and ``zone_neutral`` those of the zone itself."""
        model, networks = self.earth_model, self.earth_model.networks
        conductors = [c for c in (N, PE) if c in self.conductors]
        # The N and PE of the zone itself count as parts, whether N takes part or not
        own = [(c, node) for node in self.zones[index].nodes for c in (N, PE)]
        parts = UnionFind(own)

        # Step 1: what lines, devices and busbars join
        for u, w, sec in sections:
            for c in conductors:
                if c in sec.joined or c in sec.conductors:
                    parts.union((c, u), (c, w))
            if sec.neutral == PEN_NEUTRAL and N in conductors:
                parts.union((N, u), (PE, u))
        if N in conductors:
            for i in (index, *members):
                for node in self.n_pe_joined[i]:
                    parts.union((N, node), (PE, node))

        # Step 2: what earth networks and the links between them join. An ideal network joins
        # nothing, as it stays at 0 V
        for c, connections in ((PE, body), (N, neutral)):
            for node, uid in connections:
                if not networks[uid].ideal:
                    parts.union((c, node), network_key(uid))
        for link in model.links:
            if not (networks[link.a].ideal or networks[link.b].ideal):
                parts.union(network_key(link.a), network_key(link.b))
        # The neutral of the zone itself reaches them through its network, where the
        # neutrals take part. A soil coupling passes on a voltage in any case
        coupled = model.coupled_networks()
        for node, uid in zone_neutral:
            if uid in coupled or (N in conductors and not networks[uid].ideal):
                parts.union((N, node), network_key(uid))
        for coupling in model.couplings:
            parts.union(*(network_key(uid) for uid in coupling.networks))

        # Step 3: the nodes in one part with the zone. A node that nothing joins is in no part
        reached = {parts[point] for point in own}
        return frozenset(node for i in members for node in self.zones[i].nodes for c in conductors
                         if (c, node) in parts.parents and parts[(c, node)] in reached)

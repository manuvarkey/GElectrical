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

"""Earth-fault return path and earth electrodes (ADR 0038; IT second
fault, ADR 0039).

The current of a line-to-earth fault flows back to its sources through the
metallic return conductors of the lines (PE, PEN, armour, external CPE) and
through the earth between the earth electrodes. pandapower only knows one
fault loop per line, so this module works out how much the electrodes and
the earth change that loop, and hands the change back as a correction of
the zero-sequence impedance.

How it works, for each zone (nodes joined by lines and switches, ending at
transformers; LV and MV alike):

1. Build a network with two layers, a phase layer and a return layer. All
   voltages are measured against remote earth.
2. Each line or switch becomes a :class:`Section`:

   - COUPLED: a line with a metallic return and conductor data. It joins
     both layers through its 2x2 impedance matrix [[Z_cc, Z_cs],
     [Z_cs, Z_ss]] (Carson earth terms).
   - PHASE: a line with a metallic return but no conductor data. It is its
     fault loop Z_m in the phase layer, with the return ends joined.
   - EARTH: a line without a metallic return. It is its loop with earth
     return Z_cc; the current comes back through the earth.
   - ZERO: a switching device. It joins both layers of its two ends.

3. Earth electrodes connect the return layer to earth: busbar electrodes
   (RA, or RE above 1 kV), the substation earth RE at a transformer's HV
   node, and RE of a source with an isolated neutral. An earthed source
   joins its phase and return nodes and is earthed through RE or RB (0:
   ideal earth; ADR 0043). A source with an isolated neutral is not
   joined, so a zone fed only by such sources has no earth-fault current
   (the first fault of an IT system). A part of the return layer
   with no electrode and no source has *no earth return path*: a fault
   there drives no earth-fault current. The solver still ties such a part
   to earth at one node, only so that the equations can be solved; a
   single tie carries no current for faults elsewhere.
4. For a fault at node F, inject a unit current between the phase and return
   nodes of F. The voltage between them is the loop impedance seen from F.
5. Do the same on the simple network pandapower uses (every line as its
   fault loop Z_m, no electrodes). The difference of the two is the
   correction of the fault loop; the zero-sequence correction is three
   times that.

One matrix solve per zone handles all its fault nodes, so meshed networks
and parallel sources need nothing special.

A transformer's substation earth RE can be on the return layer of both its
zones: at the HV node, and at the LV node when the LV neutral or exposed
parts are on RE. RE is then one electrode shared by two zones. Each zone is
solved with the return layer of the other attached at RE (ADR 0045,
:class:`AttachedEarth`): the LV PEN and electrodes are in parallel with RE
for an HV fault, and the voltage they receive is the fault voltage of rule
E-15.
"""

import logging
import math
from collections import deque
from dataclasses import dataclass

import numpy as np

from ..core import constants

log = logging.getLogger(__name__)

# Return path basis recorded per node
BASIS_MODEL = 'Return path model'
BASIS_NO_RETURN = 'No earth return path'  # ADR 0043 decision 6
BASIS_ISOLATED = 'Isolated neutral'        # no earthed source in the zone

LV_LIMIT_KV = 1.0

# Section kinds (see the module docstring)
COUPLED = 'coupled'   # metallic return with conductor data
PHASE = 'phase'       # metallic return without data: loop Z_m, return ends joined
EARTH = 'earth'       # no metallic return: loop with earth return
ZERO = 'zero'         # switching device: both layers joined


# Carson earth terms (IEC 60909-3), per km

def earth_resistance_per_km(f_hz):
    """Earth return resistance R_e = omega*mu_0/8, Ohm/km"""
    return math.pi**2*f_hz*1e-4


def earth_return_depth(rho_ohm_m, f_hz):
    """Equivalent earth return depth delta = 658.5*sqrt(rho/f), m"""
    return 658.5*math.sqrt(rho_ohm_m/f_hz)


def reactance_per_km(f_hz, depth_m, distance_m):
    """omega*mu_0/(2*pi)*ln(delta/d), Ohm/km"""
    return 4*math.pi*f_hz*1e-4*math.log(depth_m/distance_m)


@dataclass
class Section:
    """One line or switching device on the return path. Impedances are in
    Ohm for the whole section, parallel circuits included."""
    kind: str = ZERO
    z_cc: complex = 0j
    z_ss: complex = 0j
    z_cs: complex = 0j

    @property
    def metallic(self):
        """True if the section has a metallic return"""
        return self.kind != EARTH

    @property
    def z_loop(self):
        """Fault loop impedance that pandapower uses for the section"""
        if self.kind == COUPLED:
            return self.z_cc - 2*self.z_cs + self.z_ss
        return self.z_cc


ZERO_SECTION = Section(ZERO)


def section_from_loop(z_m_per_km, r_ph_per_km, s_ph_mm2, d_cs_mm, length_km, parallel, f_hz, rho_ohm_m):
    """COUPLED section of a line from its metallic fault loop.

    ``z_m_per_km`` is the loop pandapower uses (phase + return). Z_cc and Z_cs
    follow from the phase resistance and the phase to return distance, and
    Z_ss is chosen so that Z_cc - 2*Z_cs + Z_ss = Z_m. That way the model
    gives pandapower's loop back when there are no electrodes. Parallel
    circuits divide the impedances (the coupling between them is ignored)."""
    r_e = earth_resistance_per_km(f_hz)
    depth = earth_return_depth(rho_ohm_m, f_hz)
    r_c = max(math.sqrt(max(s_ph_mm2, 0)/math.pi), 0.5)/1000
    d_cs = max(d_cs_mm, 0.5)/1000
    z_cc = complex(r_ph_per_km + r_e, reactance_per_km(f_hz, depth, 0.7788*r_c))
    z_cs = complex(r_e, reactance_per_km(f_hz, depth, d_cs))
    z_ss = z_m_per_km - z_cc + 2*z_cs
    scale = length_km/max(parallel, 1)
    return Section(COUPLED, z_cc*scale, z_ss*scale, z_cs*scale)


def line_section(element, f_hz, rho_ohm_m, case):
    """Return path section of a two-node element: lines describe their own,
    everything else (switching devices) joins both layers"""
    if element.code in constants.LINE_ELEMENT_CODES and hasattr(element, 'return_path_section'):
        return element.return_path_section(f_hz, rho_ohm_m, case)
    return ZERO_SECTION


# Solving one zone

class _UnionFind:
    """Groups keys that are joined together (each group has one root key)"""

    def __init__(self):
        self.parent = {}

    def find(self, key):
        self.parent.setdefault(key, key)
        while self.parent[key] != key:
            self.parent[key] = self.parent[self.parent[key]]
            key = self.parent[key]
        return key

    def union(self, a, b):
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.parent[rb] = ra


class _NodalEquations:
    """Nodal equations Y*V = I of a network.

    Only the nodes in ``nodes`` get an equation. Any other node is the earth
    reference at 0 V, so a branch to it only adds to the diagonal."""

    def __init__(self, nodes):
        self.index = {node: i for i, node in enumerate(nodes)}
        self.y = np.zeros((len(nodes), len(nodes)), dtype=complex)

    def _add(self, a, b, value):
        i, j = self.index.get(a), self.index.get(b)
        if i is not None and j is not None:
            self.y[i, j] += value

    def add_branch(self, a, b, z):
        """Branch of impedance ``z`` between nodes ``a`` and ``b``"""
        y = 1/z
        self._add(a, a, y)
        self._add(b, b, y)
        self._add(a, b, -y)
        self._add(b, a, -y)

    def add_coupled(self, ends_u, ends_w, z_matrix):
        """Two coupled branches: phase ``ends_u[0]-ends_w[0]`` and return
        ``ends_u[1]-ends_w[1]``, with the 2x2 impedance matrix ``z_matrix``"""
        y_matrix = np.linalg.inv(z_matrix)
        ends = (ends_u, ends_w)
        for k1 in range(2):
            for k2 in range(2):
                for e1, sign1 in ((0, 1), (1, -1)):
                    for e2, sign2 in ((0, 1), (1, -1)):
                        self._add(ends[e1][k1], ends[e2][k2], sign1*sign2*y_matrix[k1, k2])

    def add_shunt(self, a, g):
        """Admittance ``g`` from node ``a`` to earth"""
        self._add(a, a, g)

    def solve(self, injections):
        """Node voltages for each injection case.

        ``injections`` is a list of cases, each a list of ``(node, current)``.
        Returns a matrix with one column per case, or None if the network
        cannot be solved."""
        b = np.zeros((len(self.index), len(injections)), dtype=complex)
        for col, entries in enumerate(injections):
            for node, current in entries:
                if node in self.index:
                    b[self.index[node], col] += current
        if not self.index:
            return b
        try:
            x = np.linalg.solve(self.y, b)
        except np.linalg.LinAlgError:
            return None
        if not np.all(np.isfinite(x)):
            return None
        return x

    def voltage(self, x, col, node):
        """Voltage of ``node`` in case ``col`` of the solution ``x``"""
        return x[self.index[node], col] if node in self.index else 0j


def solve_zone(nodes, branches, electrodes, sources, split=False, unbonded=(), attached=None):
    """Loop impedance corrections of one zone.

    nodes      : node ids of the zone
    branches   : [(u, w, Section)]
    electrodes : {node: R} earth electrodes of nodes that are not sources;
                 0 means an ideal earth
    sources    : {node: R} earthed source nodes, earthed through RE or RB;
                 0 means an ideal earth
    split      : also return the return-layer voltages
    unbonded   : source nodes whose neutral is earthed on its own, apart
                 from the exposed parts (TT, IT): the neutral is not joined
                 to the return layer, and RB earths the phase side
    attached   : :class:`AttachedEarth`, the return layers of other zones
                 joined to this one through shared substation earths
                 (ADR 0045); they carry earth current only

    Returns ``{node: dz_loop}`` (Ohm), or None if the network cannot be
    solved. With ``split`` it returns ``(dz, voltages)``. ``voltages[F][k]``
    is the voltage to remote earth at each node k earthed through a
    resistance (electrodes and sources) for a unit fault current at node F. Scaled by the fault
    current this gives the earth current V/RE and the earth potential rise
    (ADR 0038 section 3). With ``attached``, ``(dz, voltages, transfer)``
    is returned: ``transfer[F][k]`` is the return-layer voltage at every
    attached node k (ADR 0045). ``voltages`` keeps the zone's own earthed
    nodes only."""
    nodes = list(nodes)
    if not sources:
        return None
    attached = attached or AttachedEarth()

    # Step 1: merge the layer nodes that are joined without impedance
    layers = _join_layers(nodes, branches, sources, unbonded)
    attached.join(layers)

    # Step 2: earth connections of the return layer (sources and electrodes)
    ground, shunts = _earth_connections(layers, electrodes, sources, unbonded)
    attached.add_earths(layers, ground, shunts)

    # Step 3: tie each part of the return layer that has no earth (no earth
    # return path) to earth at one node, so that the equations can be solved
    _earth_floating_parts(nodes, branches, sources, layers, ground, shunts, attached)

    # Step 4: actual network, unit fault current at each node
    actual, x = _solve_actual(nodes, branches, layers, ground, shunts, attached)
    if x is None:
        return None

    # Step 5: pandapower's network: one layer of fault loops, sources solidly earthed
    reference, reference_nodes, x_ref = _solve_reference(nodes, branches, sources)
    if x_ref is None:
        return None

    # Step 6: correction = actual loop - pandapower's loop
    result = {}
    for col, node in enumerate(nodes):
        p, r = layers.find(('p', node)), layers.find(('r', node))
        z_actual = actual.voltage(x, col, p) - actual.voltage(x, col, r) if p != r else 0j
        z_ref = reference.voltage(x_ref, col, reference_nodes.find(node))
        result[node] = complex(z_actual - z_ref)
    if not split:
        return result

    # Step 7: voltage at each earthed node, for the earth current split. A
    # node with an electrode on the exposed parts reports that one; an
    # unbonded neutral earth RB elsewhere reports the neutral.
    observed = {node: ('r', node) for node, r_e in electrodes.items()
                if r_e and (node not in sources or node in unbonded)}
    for node, r_b in sources.items():
        if r_b and node not in observed:
            observed[node] = ('p', node) if node in unbonded else ('r', node)
    voltages = {}
    for col, node in enumerate(nodes):
        voltages[node] = {k: complex(actual.voltage(x, col, layers.find(key)))
                          for k, key in sorted(observed.items(), key=lambda item: str(item[0]))}
    if not attached.nodes:
        return result, voltages

    # Step 8: return-layer voltage at every attached node (the voltage an
    # HV earth fault passes on to the LV exposed parts)
    transfer = {}
    for col, node in enumerate(nodes):
        transfer[node] = {k: complex(actual.voltage(x, col, layers.find(attached.key(k))))
                          for k in sorted(attached.nodes, key=str)}
    return result, voltages, transfer


def _join_layers(nodes, branches, sources, unbonded=()):
    """Merge layer nodes ``('p', node)`` and ``('r', node)`` that are joined
    without impedance: both layers across a switch, the return ends of a
    PHASE line, and phase to return at each bonded source"""
    layers = _UnionFind()
    for node in nodes:
        layers.find(('p', node))
        layers.find(('r', node))
    for u, w, sec in branches:
        if sec.kind == ZERO:
            layers.union(('p', u), ('p', w))
            layers.union(('r', u), ('r', w))
        elif sec.kind == PHASE:
            layers.union(('r', u), ('r', w))
    for node in sources:
        if node not in unbonded:
            layers.union(('p', node), ('r', node))
    return layers


def _earth_connections(layers, electrodes, sources, unbonded=()):
    """``(ground, shunts)``: return nodes joined straight to earth (ideal
    earths) and ``{return node: admittance to earth}``"""
    ground = set()
    shunts = {}
    for node, r_b in sources.items():
        # An unbonded neutral is earthed on the phase side of its source
        rep = layers.find(('p', node) if node in unbonded else ('r', node))
        if r_b:
            shunts[rep] = shunts.get(rep, 0) + 1/r_b
        else:
            ground.add(rep)
    for node, r_e in electrodes.items():
        if node in sources and node not in unbonded:
            continue
        rep = layers.find(('r', node))
        if r_e:
            shunts[rep] = shunts.get(rep, 0) + 1/r_e
        else:
            ground.add(rep)
    return ground, shunts


def _earth_floating_parts(nodes, branches, sources, layers, ground, shunts, attached=None):
    """Tie each part of the return layer that has no earth connection to
    earth at its node nearest to a source. Such a part has no earth return
    path (:func:`no_return_nodes`); the tie only keeps the equations
    solvable, and one tie carries no current. Adds to ``ground``."""
    parts = _UnionFind()
    for node in nodes:
        parts.find(layers.find(('r', node)))
    for u, w, sec in branches:
        if sec.kind == COUPLED:
            parts.union(layers.find(('r', u)), layers.find(('r', w)))
    if attached is not None:
        for a, b, _z in attached.branches:
            parts.union(layers.find(attached.key(a)), layers.find(attached.key(b)))
    earthed = {parts.find(rep) for rep in ground | set(shunts)}
    hops = _hops(nodes, branches, sources)
    for node in sorted(nodes, key=lambda n: (hops.get(n, math.inf), str(n))):
        rep = layers.find(('r', node))
        root = parts.find(rep)
        if root not in earthed:
            ground.add(rep)
            earthed.add(root)


def no_return_nodes(nodes, branches, electrodes, sources):
    """Nodes with *no earth return path* (ADR 0043 decision 6).

    The return part of a node is the set of return nodes joined by return
    conductors (COUPLED and PHASE sections) and switching devices (ZERO). A
    part that holds no electrode and no source cannot return earth-fault
    current. Returns the set of its nodes."""
    parts = _UnionFind()
    for node in nodes:
        parts.find(node)
    for u, w, sec in branches:
        if sec.kind != EARTH:
            parts.union(u, w)
    earthed = {parts.find(node) for node in list(sources) + list(electrodes) if node in parts.parent}
    return {node for node in nodes if parts.find(node) not in earthed}


def _solve_actual(nodes, branches, layers, ground, shunts, attached=None):
    """Two-layer network with a unit current from the return to the phase
    node of each fault node. Returns ``(equations, solution)``."""
    # Every merged layer node gets an equation, except those tied to earth
    keys = [key for node in nodes for key in (('p', node), ('r', node))]
    if attached is not None:
        keys += [attached.key(node) for node in attached.nodes]
    reps = sorted({layers.find(key) for key in keys}, key=str)
    equations = _NodalEquations([rep for rep in reps if rep not in ground])
    try:
        for u, w, sec in branches:
            pu, pw = layers.find(('p', u)), layers.find(('p', w))
            ru, rw = layers.find(('r', u)), layers.find(('r', w))
            if sec.kind == COUPLED:
                equations.add_coupled((pu, ru), (pw, rw),
                                      np.array([[sec.z_cc, sec.z_cs], [sec.z_cs, sec.z_ss]], dtype=complex))
            elif sec.kind in (PHASE, EARTH) and pu != pw:
                equations.add_branch(pu, pw, sec.z_cc)
        if attached is not None:
            for a, b, z in attached.branches:
                ra, rb = layers.find(attached.key(a)), layers.find(attached.key(b))
                if ra != rb:
                    equations.add_branch(ra, rb, z)
    except np.linalg.LinAlgError:  # a section matrix cannot be inverted
        return equations, None
    for rep, g in shunts.items():
        equations.add_shunt(rep, g)
    injections = []
    for node in nodes:
        p, r = layers.find(('p', node)), layers.find(('r', node))
        injections.append([(p, 1), (r, -1)] if p != r else [])
    return equations, equations.solve(injections)


def _solve_reference(nodes, branches, sources):
    """pandapower's view of the zone: one layer, each line as its fault loop,
    switches merged, sources solidly earthed. Returns ``(equations, merged
    nodes, solution)`` for a unit current at each node."""
    merged = _UnionFind()
    for node in nodes:
        merged.find(node)
    for u, w, sec in branches:
        if sec.kind == ZERO:
            merged.union(u, w)
    ground = {merged.find(node) for node in sources}
    equations = _NodalEquations(sorted({merged.find(node) for node in nodes} - ground, key=str))
    for u, w, sec in branches:
        a, b = merged.find(u), merged.find(w)
        if sec.kind != ZERO and a != b:
            equations.add_branch(a, b, sec.z_loop)
    x = equations.solve([[(merged.find(node), 1)] for node in nodes])
    return equations, merged, x


def _hops(nodes, branches, sources):
    """Number of sections from the nearest source, per node"""
    adjacent = {node: [] for node in nodes}
    for u, w, _ in branches:
        adjacent[u].append(w)
        adjacent[w].append(u)
    hops = {node: 0 for node in sources}
    queue = deque(sources)
    while queue:
        node = queue.popleft()
        for other in adjacent.get(node, []):
            if other not in hops:
                hops[other] = hops[node] + 1
                queue.append(other)
    return hops


def _parallel(values):
    """Parallel resistance of the non-zero ``values`` (0 if there are none)"""
    values = [v for v in values if v]
    if not values:
        return 0
    return 1/sum(1/v for v in values)


# Zones of the network

@dataclass
class Zone:
    """Nodes joined by in-service lines and switching devices"""
    nodes: list      # gnodes of the zone
    branches: list   # [(u, w, ekey)] of the lines and switching devices
    sources: dict    # {gnode: [ekey]}: the source windings feeding each
                     # source node (grids, generators, transformer secondaries)


def earth_zones(network, zone_nodes):
    """Split ``zone_nodes`` into :class:`Zone` objects.

    The zones are those of :meth:`NetworkModel.zones` for the in-service
    network (they end at transformers), keeping only ``zone_nodes``.
    Transformer secondary terminals are sources, as are grids and
    generators. Like every topology query, this reads the network graph,
    which has one edge per node pair: parallel circuits use the line's
    ``parallel`` field."""
    graph = network.graph_with_status
    if graph is None:
        return []

    # Step 1: source windings of the in-service network
    in_service = {data.get('key') for _u, _v, data in graph.edges(data=True)}
    sources = {}
    for gnode, ekey, _suffix in network.source_windings():
        if ekey in in_service and gnode in zone_nodes:
            sources.setdefault(gnode, []).append(ekey)

    # Step 2: one zone per connected part, with its branches and sources.
    # A branch is an edge between two zone nodes; transformer edges are
    # already cut, and the terminal edges of sources and loads end outside.
    zones = []
    for part in network.zones(ignore_disabled=True):
        nodes = sorted(node for node in part if node in zone_nodes)
        if not nodes:
            continue
        zone = Zone(nodes, [], {node: sources[node] for node in nodes if node in sources})
        for u, v, data in graph.subgraph(nodes).edges(data=True):
            if data.get('code') not in constants.TRAFO_ELEMENT_CODES:
                gnodes = network.element_nodes(data['key'])
                zone.branches.append((gnodes[0], gnodes[1], data['key']))
        zones.append(zone)
    return zones


def _zone_sections(network, zone, f_hz, rho_ohm_m, case):
    """``[(u, w, Section)]`` of the branches of ``zone``"""
    return [(u, w, line_section(network.base_elements[ekey], f_hz, rho_ohm_m, case))
            for u, w, ekey in zone.branches]


def _return_earths(zone, electrodes, source_earths):
    """``{node: R}``: the earths of the return layer of a zone, electrodes
    and bonded source neutrals (0: ideal earth)"""
    sources, unbonded = zone_sources(zone, electrodes, source_earths)
    earths = {g: electrodes[g] for g in zone.nodes if g in electrodes}
    earths.update({g: r for g, r in sources.items() if g not in unbonded})
    return earths


# Zones joined by a shared substation earth (ADR 0045, backlog C18)

@dataclass
class AttachedEarth:
    """Return layers of other zones, joined to the zone being solved
    through the substation earths RE they share with it.

    A transformer's RE is one electrode: the HV earth (in the HV zone) and,
    when the LV return conductors are on it, the LV earth (in the LV zone).
    For an HV earth fault the LV return conductors and their electrodes
    are in parallel with RE, and the other way round. Only the return
    layer of the other zones is needed: their phase conductors carry no
    current for a fault in this zone.

    Node names are gnodes. ``branches`` and ``joins`` may also end at nodes
    of the zone being solved (the shared RE nodes); those stand for the
    zone's own return nodes.

    The neutral earth of a grid is not part of an attached zone: the grid
    stands for the upstream network, whose neutral is earthed at its own
    source, not at the node where the grid is drawn. It earths the source
    loop of its own zone only."""
    zone_nodes: frozenset = frozenset()  # nodes of the zone being solved
    nodes: frozenset = frozenset()       # nodes of the attached zones
    branches: tuple = ()                 # (a, b, Z) return conductors
    joins: tuple = ()                    # (a, b) joined without impedance
    earths: dict = None                  # {attached node: R}, 0: ideal earth

    def key(self, node):
        """Layer key of a node: the zone's return node, or an attached node"""
        return ('r', node) if node in self.zone_nodes else ('a', node)

    def join(self, layers):
        for node in self.nodes:
            layers.find(self.key(node))
        for a, b in self.joins:
            layers.union(self.key(a), self.key(b))

    def add_earths(self, layers, ground, shunts):
        for node, r in (self.earths or {}).items():
            rep = layers.find(self.key(node))
            if r:
                shunts[rep] = shunts.get(rep, 0) + 1/r
            else:
                ground.add(rep)


def substation_links(network, zones, default_system='TN-S'):
    """Links of :meth:`NetworkModel.substation_earth_links` whose transformer
    is in service and whose two nodes are both in ``zones``"""
    graph = network.graph_with_status
    in_service = {data.get('key') for _u, _v, data in graph.edges(data=True)} if graph is not None else set()
    known = {node for zone in zones for node in zone.nodes}
    return [link for link in network.substation_earth_links(default_system)
            if link[0] in in_service and link[2] in known and link[3] in known]


def linked_zone_groups(zones, links):
    """Groups of zone indices joined by ``links`` (each zone in one group)"""
    zone_of = {node: i for i, zone in enumerate(zones) for node in zone.nodes}
    groups = _UnionFind()
    for i in range(len(zones)):
        groups.find(i)
    for _ekey, _r_e, hv, lv in links:
        groups.union(zone_of[hv], zone_of[lv])
    result = {}
    for i in range(len(zones)):
        result.setdefault(groups.find(i), []).append(i)
    return {i: members for members in result.values() for i in members}


def attached_earth(network, zones, index, links, groups, f_hz, rho_ohm_m, case, default_system='TN-S'):
    """:class:`AttachedEarth` of zone ``zones[index]``, or None if no other
    zone shares a substation earth with it.

    RE is counted once: the zone being solved keeps its own entry of a
    shared RE, and the attached side drops its copy. A link between two
    attached zones keeps RE at the HV node."""
    members = [i for i in groups.get(index, [index]) if i != index]
    if not members:
        return None
    zone_nodes = frozenset(zones[index].nodes)
    member_nodes = {node for i in members for node in zones[i].nodes}
    group_links = [link for link in links if link[2] in member_nodes | zone_nodes]

    # Step 1: drop the duplicate entry of each shared RE
    exclude = set()
    for ekey, _r_e, hv, lv in group_links:
        exclude.add((hv, ekey) if lv in zone_nodes else (lv, ekey))
    electrodes = network.node_electrodes(default_system, exclude)
    source_earths = {g: [entry for entry in entries if network.base_elements[entry[0]].code != 'element_grid']
                     for g, entries in network.source_earths(default_system, exclude).items()}

    # Step 2: return conductors and earths of the attached zones
    branches, joins, earths = [], [(hv, lv) for _ekey, _r_e, hv, lv in group_links], {}
    for i in members:
        zone = zones[i]
        for u, w, sec in _zone_sections(network, zone, f_hz, rho_ohm_m, case):
            if sec.kind == COUPLED and sec.z_ss:
                branches.append((u, w, sec.z_ss))
            elif sec.kind != EARTH:
                joins.append((u, w))
        earths.update(_return_earths(zone, electrodes, source_earths))

    # Step 3: keep the attached parts that reach the zone being solved; the
    # others carry no current for its faults
    parts = _UnionFind()
    for a, b in joins:
        parts.union(a, b)
    for a, b, _z in branches:
        parts.union(a, b)
    roots = {parts.find(node) for node in zone_nodes if node in parts.parent}
    keep = {node for node in member_nodes if node in parts.parent and parts.find(node) in roots}
    if not keep:
        return None
    inside = keep | zone_nodes
    return AttachedEarth(zone_nodes, frozenset(keep),
                         tuple(b for b in branches if b[0] in inside and b[1] in inside),
                         tuple(j for j in joins if j[0] in inside and j[1] in inside),
                         {node: r for node, r in earths.items() if node in keep})


# Line to earth fault corrections

def _correction(dz_max=0j, dz_min=0j, basis=None, split=None, earth=None, no_return=False, transfer=None):
    """One node entry of :func:`lg_corrections`"""
    return {'max': dz_max, 'min': dz_min, 'basis': basis, 'split': split, 'earth': earth or {},
            'no_return': no_return, 'transfer': transfer or {}}


def _simple_correction(r_a):
    """3*RA (RA of :func:`electrode_resistances`, None: no earth): used
    where the return path model cannot be solved"""
    r_a = r_a or 0
    return _correction(complex(3*r_a, 0), complex(3*r_a, 0))


def _no_return_correction(basis=BASIS_NO_RETURN):
    """Entry of a node with no earth return path, or in a zone fed only by
    sources with an isolated neutral: no earth-fault current"""
    return _correction(basis=basis, no_return=True)


def lg_corrections(network, node_vn_kv, f_hz, rho_ohm_m, default_system='TN-S'):
    """Zero-sequence corrections of the line-to-earth fault (ADR 0038, 0043).

    Returns ``{gnode: {'max', 'min', 'basis', 'split', 'earth', 'no_return'}}``
    for every node in ``node_vn_kv``:

    * ``max``, ``min``: dz0 (complex, Ohm) to add to pandapower's
      zero-sequence impedance at the node.
    * ``basis``: :data:`BASIS_MODEL` if the return path model was used,
      :data:`BASIS_NO_RETURN` for a node with no earth return path,
      :data:`BASIS_ISOLATED` for a zone fed only by sources with an
      isolated neutral.
    * ``split``: return-layer voltages of the maximum case for a unit fault
      current at the node (see :func:`solve_zone`).
    * ``earth``: the electrode (or source RE/RB) of each earthed node.
    * ``no_return``: True if the node has no earth return path or an
      isolated neutral; its earth-fault current is 0.
    * ``transfer``: return-layer voltages of the maximum case at the nodes
      of the zones that share a substation earth with this one, for a unit
      fault current at the node (ADR 0045).

    Zones joined by a shared substation earth RE are solved with each
    other's return layer attached (:func:`attached_earth`).

    A node without a voltage, or in a zone without a source or that cannot
    be solved, gets the simple 3*RA correction instead (RA of
    :func:`electrode_resistances`). ``default_system`` replaces *Default*
    on the sources."""
    known_nodes = {g for g, vn in node_vn_kv.items() if vn is not None}
    r_a = electrode_resistances(network, f_hz, rho_ohm_m, default_system)
    results = {g: _simple_correction(r_a.get(g)) for g in node_vn_kv if g not in known_nodes}
    electrodes = network.node_electrodes(default_system)
    source_earths = network.source_earths(default_system)
    zones = earth_zones(network, known_nodes)
    links = substation_links(network, zones, default_system)
    groups = linked_zone_groups(zones, links)
    for index, zone in enumerate(zones):
        def attach(case, index=index):
            return attached_earth(network, zones, index, links, groups, f_hz, rho_ohm_m, case, default_system)
        results.update(_zone_corrections(network, zone, electrodes, source_earths, r_a, f_hz, rho_ohm_m, attach))
    return results


def zone_sources(zone, electrodes, source_earths):
    """``(sources, unbonded)`` of the earthed sources of a zone.

    ``sources`` is ``{source node: R}``: each source node is earthed through
    its source windings (RE or RB). At a bonded source an electrode at the
    node is in parallel, as the neutral and the exposed parts are joined
    there. An ideal earth (0) on any of them makes the node ideally earthed.
    ``unbonded`` holds the source nodes whose neutral is earthed apart from
    the exposed parts (TT, IT; see :meth:`NetworkModel.earth_entries`). A
    node whose windings all have an isolated neutral is left out."""
    sources = {}
    unbonded = set()
    for node, keys in zone.sources.items():
        entries = [(r, bonded) for ekey, r, bonded in source_earths.get(node, []) if ekey in keys]
        if not entries:
            continue
        values = [r for r, _bonded in entries]
        bonded = any(flag for _r, flag in entries)
        if bonded and node in electrodes:
            values.append(electrodes[node])
        if not bonded:
            unbonded.add(node)
        sources[node] = 0 if 0 in values else _parallel(values)
    return sources, unbonded


def _zone_corrections(network, zone, electrodes, source_earths, r_a, f_hz, rho_ohm_m, attach=lambda case: None):
    """:func:`lg_corrections` entries of the nodes of one zone. ``attach``
    gives the :class:`AttachedEarth` of the zone for a case ('max', 'min')."""
    # Step 1: without a source there is nothing to solve against (an island
    # keeps pandapower's result)
    if not zone.sources:
        return {g: _simple_correction(r_a.get(g)) for g in zone.nodes}

    # Step 2: the earthed source nodes with their earth resistance, and the
    # electrodes elsewhere. Without an earthed source (isolated neutrals
    # only) a fault has no return path: the first fault of an IT system,
    # whose small capacitive current is not modelled here.
    sources, unbonded = zone_sources(zone, electrodes, source_earths)
    if not sources:
        return {g: _no_return_correction(BASIS_ISOLATED) for g in zone.nodes}
    zone_electrodes = {g: electrodes[g] for g in zone.nodes
                       if g in electrodes and (g not in sources or g in unbonded)}
    branches_max = _zone_sections(network, zone, f_hz, rho_ohm_m, 'max')

    # Step 3: nodes whose return part reaches no electrode and no bonded
    # source (an unbonded neutral earth is reached only through the earth)
    bonded = {g: r for g, r in sources.items() if g not in unbonded}
    no_return = no_return_nodes(zone.nodes, branches_max, zone_electrodes, bonded)
    results = {g: _no_return_correction() for g in no_return}

    # Step 4: no electrode anywhere: the metallic return alone, no correction
    if not zone_electrodes and not any(sources.values()):
        results.update({g: _correction() for g in zone.nodes if g not in no_return})
        return results

    # Step 5: solve the maximum case (with the earth current split) and the
    # minimum case, with the return layers of zones that share a
    # substation earth attached
    solved_max = solve_zone(zone.nodes, branches_max, zone_electrodes, sources, split=True, unbonded=unbonded,
                            attached=attach('max'))
    solved_min = solve_zone(zone.nodes, _zone_sections(network, zone, f_hz, rho_ohm_m, 'min'),
                            zone_electrodes, sources, unbonded=unbonded, attached=attach('min'))
    if solved_max is None or solved_min is None:
        log.warning('returnpath - lg_corrections - zone of nodes %s not solved', sorted(zone.nodes)[:5])
        results.update({g: _simple_correction(r_a.get(g)) for g in zone.nodes if g not in no_return})
        return results
    dz_max, voltages = solved_max[:2]
    transfer = solved_max[2] if len(solved_max) > 2 else {}

    # Step 6: the nodes earthed through a resistance, for the earth current
    earth = {g: r for g, r in zone_electrodes.items() if r}
    earth.update({node: r for node, r in sources.items() if r and node not in earth})
    results.update({g: _correction(3*dz_max[g], 3*solved_min[g], BASIS_MODEL, voltages[g], earth,
                                   transfer=transfer.get(g))
                    for g in zone.nodes if g not in no_return})
    return results


def transferred_voltages(corrections, fault_ka, per_fault=False):
    """``{gnode: V}``: the highest return-layer voltage (V) that an earth
    fault in a zone passes on to the nodes of the zones joined to it by a
    shared substation earth (ADR 0045). ``fault_ka`` maps a gnode to its
    maximum L-G fault current (kA).

    With ``per_fault`` the result is ``{gnode: {fault gnode: V}}``, one
    value for each fault, so that a check can pair each voltage with the
    time its own fault lasts (ADR 0046)."""
    results = {}
    for fault, entry in corrections.items():
        i_ka = fault_ka.get(fault)
        if not entry.get('transfer') or not i_ka or entry.get('no_return'):
            continue
        for node, voltage in entry['transfer'].items():
            value = abs(voltage)*i_ka*1000
            if per_fault:
                results.setdefault(node, {})[fault] = value
            else:
                results[node] = max(results.get(node, 0.0), value)
    return results


def earth_potentials(corrections, fault_ka):
    """Earth current and earth potential rise (ADR 0038 sections 3 and 5).

    ``corrections`` is the result of :func:`lg_corrections` and ``fault_ka``
    maps a gnode to its maximum L-G fault current (kA). Returns
    ``{earthed gnode: {'epr_v', 'i_e_ka', 'epr_received_v'}}``: the EPR and
    earth current for a fault at the node, and the highest EPR the node sees
    from faults at other nodes (None where no other fault was computed)."""
    results = {}
    for fault, entry in corrections.items():
        split = entry.get('split')
        i_ka = fault_ka.get(fault)
        if not split or not i_ka or entry.get('no_return'):
            continue
        for node, voltage in split.items():
            epr = abs(voltage)*i_ka*1000
            result = results.setdefault(node, {'epr_v': None, 'i_e_ka': None, 'epr_received_v': None})
            if node == fault:
                result['epr_v'] = epr
                result['i_e_ka'] = abs(voltage)/entry['earth'][node]*i_ka
            else:
                result['epr_received_v'] = max(result['epr_received_v'] or 0.0, epr)
    return results


# IT second fault (ADR 0039)

def metallic_groups(nodes, branches):
    """Union-find of the nodes joined by a metallic return (every section
    except EARTH)"""
    groups = _UnionFind()
    for node in nodes:
        groups.find(node)
    for u, w, sec in branches:
        if sec.metallic:
            groups.union(u, w)
    return groups


def electrode_resistances(network, f_hz, rho_ohm_m, default_system='TN-S'):
    """``{gnode: RA}``: resistance from the exposed parts at each node to
    remote earth (Ohm), or None where they reach no earth.

    RA is the Thevenin impedance (its magnitude) of the return layer seen
    from the node: the return conductors (PE, PEN, armour, screens) with
    their impedance, the electrodes and the earthed source neutrals (0:
    ideal earth). This is the earth the exposed parts at the node are
    earthed through (IEC 60364-4-41 411.5). A far electrode counts less
    than a near one, because the return conductor to it is in series. One
    definition for the TT touch voltage, the IT faults and the simple
    3*RA correction (ADR 0042, 0043).

    A source neutral earthed apart from the exposed parts (TT, IT) is not
    part of RA. The conductors are taken at their fault temperature (the
    minimum short-circuit case), which gives the higher RA.
    ``default_system`` replaces *Default* on the sources."""
    zones = earth_zones(network, set(network.global_nodes))
    links = substation_links(network, zones, default_system)
    groups = linked_zone_groups(zones, links)
    electrodes = network.node_electrodes(default_system)
    source_earths = network.source_earths(default_system)
    results = {}
    for index, zone in enumerate(zones):
        # The zone's own earths, and the return layers of the zones that
        # share a substation earth RE with it (ADR 0045)
        earths = _return_earths(zone, electrodes, source_earths)
        branches = _zone_sections(network, zone, f_hz, rho_ohm_m, 'min')
        attached = attached_earth(network, zones, index, links, groups, f_hz, rho_ohm_m, 'min', default_system)
        if attached is None:
            results.update(thevenin_to_earth(zone.nodes, branches, earths))
            continue
        earths.update(attached.earths)
        nodes = list(zone.nodes) + sorted(attached.nodes, key=str)
        impedances = thevenin_to_earth(nodes, branches, earths, attached.joins, attached.branches)
        results.update({g: impedances[g] for g in zone.nodes})
    return results


def thevenin_to_earth(nodes, branches, earths, joins=(), extra_branches=()):
    """``{node: |Z|}``: impedance from the return node of each node to
    remote earth through the return layer, or None where the return part
    of the node has no earth.

    ``earths`` is ``{node: R}`` (0: ideal earth). The return layer is the
    return conductors only: with no current in the phase conductors, the
    self impedance Z_ss of a return conductor (with its earth return terms)
    is all that matters. Switching devices and PHASE sections join the
    return nodes of their ends, as do the node pairs in ``joins`` (shared
    substation earths). ``extra_branches`` are further return conductors
    ``(a, b, Z)`` (those of attached zones)."""
    # Step 1: merge the return nodes joined without impedance
    layers = _UnionFind()
    for node in nodes:
        layers.find(node)
    for u, w, sec in branches:
        if sec.kind in (ZERO, PHASE):
            layers.union(u, w)
    for u, w in joins:
        layers.union(u, w)

    # Step 2: earth connections of the merged nodes
    ground, shunts = set(), {}
    for node, r in earths.items():
        rep = layers.find(node)
        if r:
            shunts[rep] = shunts.get(rep, 0) + 1/r
        else:
            ground.add(rep)

    # Step 3: return parts (joined by return conductors) that reach an earth
    parts = _UnionFind()
    for node in nodes:
        parts.find(layers.find(node))
    coupled = [(layers.find(u), layers.find(w), sec.z_ss) for u, w, sec in branches if sec.kind == COUPLED]
    coupled += [(layers.find(u), layers.find(w), z) for u, w, z in extra_branches]
    for a, b, _z in coupled:
        parts.union(a, b)
    earthed = {parts.find(rep) for rep in ground | set(shunts)}

    # Step 4: nodal equations of the earthed parts; ideal earths are the
    # 0 V reference
    reps = sorted({layers.find(node) for node in nodes}, key=str)
    unknown = [rep for rep in reps if parts.find(rep) in earthed and rep not in ground]
    equations = _NodalEquations(unknown)
    for a, b, z in coupled:
        if a != b:
            equations.add_branch(a, b, z)
    for rep, g in shunts.items():
        equations.add_shunt(rep, g)
    x = equations.solve([[(rep, 1)] for rep in unknown])

    # Step 5: the driving point impedance of each merged node
    impedance = {rep: 0.0 for rep in ground}
    if x is None:
        log.warning('returnpath - thevenin_to_earth - return layer of nodes %s not solved', sorted(nodes)[:5])
    else:
        for col, rep in enumerate(unknown):
            impedance[rep] = float(abs(equations.voltage(x, col, rep)))
    return {node: impedance.get(layers.find(node)) for node in nodes}


def it_second_fault(network, node_vn_kv, f_hz, rho_ohm_m, it_nodes, default_system='TN-S'):
    """Return path of the IT second fault (ADR 0039 sections 1 and 3).

    Returns ``{gnode: {'dz0', 'interconnected', 'r_a'}}`` for the LV nodes of
    ``it_nodes`` in zones with a source:

    * ``dz0``: zero-sequence correction of the minimum case, taken with the
      IT sources of the zone solidly earthed (RB 0).
    * ``interconnected``: True if the node's return conductors reach a
      source without passing through earth (exposed parts interconnected).
    * ``r_a``: otherwise the exposed parts are earthed in a group, and this
      is its RA (:func:`electrode_resistances`; None: no earth)."""
    lv_nodes = {g for g, vn in node_vn_kv.items() if vn is not None and vn <= LV_LIMIT_KV}
    electrodes = network.node_electrodes(default_system)
    r_a_by_node = electrode_resistances(network, f_hz, rho_ohm_m, default_system)
    results = {}
    for zone in earth_zones(network, lv_nodes):
        targets = [g for g in zone.nodes if g in it_nodes]
        if not targets or not zone.sources:
            continue

        # Step 1: solve the zone with its sources solidly earthed
        branches = _zone_sections(network, zone, f_hz, rho_ohm_m, 'min')
        sources = {node: 0 for node in zone.sources}
        zone_electrodes = {g: electrodes[g] for g in zone.nodes if g in electrodes and g not in sources}
        solved = solve_zone(zone.nodes, branches, zone_electrodes, sources) if zone_electrodes else None
        if zone_electrodes and solved is None:
            log.warning('returnpath - it_second_fault - zone of nodes %s not solved', sorted(zone.nodes)[:5])

        # Step 2: group the nodes by metallic return; a group with a source
        # has its exposed parts interconnected, otherwise they are earthed
        # through the group's electrodes
        groups = metallic_groups(zone.nodes, branches)
        source_roots = {groups.find(node) for node in sources}
        for g in targets:
            interconnected = groups.find(g) in source_roots
            r_a = None if interconnected else r_a_by_node.get(g)
            results[g] = {'dz0': 3*solved[g] if solved else 0j, 'interconnected': interconnected, 'r_a': r_a}
    return results

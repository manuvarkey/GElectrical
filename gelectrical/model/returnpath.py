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

3. Earth networks (ADR 0047, :mod:`earthnetworks`) connect the layers to
   earth. Each network is a node with a shunt 1/R to remote earth (0: an
   ideal earth), joined without impedance to the return layer at the nodes
   whose exposed parts are on it (busbar electrodes RA, the substation earth
   RE at both sides of a transformer) and to the phase side of the source
   nodes whose neutral is on it. A source whose neutral and exposed parts
   share a network is bonded: phase and return are joined there. A source
   with an isolated neutral is not joined, so a zone fed only by such
   sources has no earth-fault current (the first fault of an IT system). A
   part of the return layer with no network and no bonded source has *no
   earth return path*: a fault there drives no earth-fault current. The
   solver still ties such a part to earth at one node, only so that the
   equations can be solved; a single tie carries no current for faults
   elsewhere.
4. For a fault at node F, inject a unit current between the phase and return
   nodes of F. The voltage between them is the loop impedance seen from F.
5. Do the same on the simple network pandapower uses (every line as its
   fault loop Z_m, no electrodes). The difference of the two is the
   correction of the fault loop; the zero-sequence correction is three
   times that.

One matrix solve per zone handles all its fault nodes, so meshed networks
and parallel sources need nothing special.

Zones that share an earth network are solved together: the zone being
solved gets the return layers of the others attached (:class:`ZoneEarth`).
A transformer's substation earth RE serves both of its sides this way: the
LV PEN and electrodes are in parallel with RE for an HV fault, and the
voltage they receive is the fault voltage of rule E-15 (ADR 0045).
"""

import logging
import math
from collections import deque
from dataclasses import dataclass

import numpy as np

from ..core import constants
from .earthnetworks import BODY, NEUTRAL, build_earth_model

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


@dataclass
class ZoneEarth:
    """Earth connections of one zone solve (ADR 0047).

    Earth networks are nodes of the return path model. Each one has a shunt
    1/R to remote earth (an ideal network, R = 0, is the 0 V reference
    itself) and is joined without impedance to the layer nodes connected to
    it: ``body`` joins the return layer at a node, ``neutral`` the phase
    side (star point) of a source node. A source whose neutral and body are
    on the same network is *bonded*: its phase and return nodes are joined
    through the network.

    ``attached`` holds the nodes of other zones whose return layers are
    joined to this one through shared earth networks (a substation earth RE
    that serves both sides of a transformer, ADR 0045). They carry earth
    current only: their phase conductors carry none for a fault here.
    ``body`` may hold attached nodes too; ``neutral`` holds zone nodes only.

    Node names are gnodes; network names are their uids."""
    nodes: frozenset = frozenset()     # nodes of the zone being solved
    networks: dict = None              # {uid: R} (Ohm); 0: ideal earth
    body: tuple = ()                   # (gnode, uid): exposed parts on a network
    neutral: tuple = ()                # (gnode, uid): source star point on a network
    attached: frozenset = frozenset()  # nodes of attached zones
    branches: tuple = ()               # (a, b, Z): return conductors of attached zones
    joins: tuple = ()                  # (a, b): attached nodes joined without impedance

    def key(self, node):
        """Return-layer key of a node: the zone's return node, or an attached node"""
        return ('r', node) if node in self.nodes else ('a', node)


def _network_key(uid):
    """Layer key of an earth network"""
    return ('n', uid)


def zone_earth(nodes, electrodes, sources, unbonded=()):
    """:class:`ZoneEarth` from earths given per node, one network each.

    ``electrodes`` is ``{node: R}``: an electrode on the return layer at the
    node. ``sources`` is ``{node: R}``: the neutral earth of an earthed
    source node; it is on the return layer as well unless the node is in
    ``unbonded``. At a bonded source node ``R`` already includes the
    electrode there, so the electrode is not added again."""
    networks, body, neutral = {}, [], []
    for node, r in sources.items():
        uid = f'S:{node}'
        networks[uid] = r
        neutral.append((node, uid))
        if node not in unbonded:
            body.append((node, uid))
    for node, r in electrodes.items():
        if node in sources and node not in unbonded:
            continue
        uid = f'E:{node}'
        networks[uid] = r
        body.append((node, uid))
    return ZoneEarth(frozenset(nodes), networks, tuple(body), tuple(neutral))


def node_earths(earth):
    """``(electrodes, sources, unbonded)`` of the zone nodes of a
    :class:`ZoneEarth`, per node (0: ideal earth):

    * ``electrodes``: ``{node: R}`` of the networks that the exposed parts
      at the node are on, other than the network of a source neutral there;
    * ``sources``: ``{node: R}`` of each earthed source node: its neutral
      networks, with the electrodes in parallel when the source is bonded;
    * ``unbonded``: the source nodes whose neutral is earthed apart from the
      exposed parts (TT, IT)."""
    body, neutral = {}, {}
    for node, uid in earth.body:
        if node in earth.nodes and uid not in body.setdefault(node, []):
            body[node].append(uid)
    for node, uid in earth.neutral:
        neutral.setdefault(node, []).append(uid)
    electrodes, sources, unbonded = {}, {}, set()
    for node, uids in body.items():
        values = [earth.networks[uid] for uid in uids if uid not in neutral.get(node, ())]
        if values:
            electrodes[node] = 0 if 0 in values else 1/sum(1/value for value in values)
    for node, uids in neutral.items():
        values = [earth.networks[uid] for uid in uids]
        bonded = any(uid in body.get(node, ()) for uid in uids)
        if bonded and node in electrodes:
            values.append(electrodes[node])
        if not bonded:
            unbonded.add(node)
        sources[node] = 0 if 0 in values else _parallel(values)
    return electrodes, sources, unbonded


def solve_zone(nodes, branches, electrodes=None, sources=None, split=False, unbonded=(), earth=None):
    """Loop impedance corrections of one zone.

    nodes      : node ids of the zone
    branches   : [(u, w, Section)]
    earth      : :class:`ZoneEarth`, the earth networks of the zone and the
                 return layers of other zones joined to it through shared
                 networks (ADR 0045, 0047)
    split      : also return the return-layer voltages

    Instead of ``earth`` the earths may be given per node (see
    :func:`zone_earth`):

    electrodes : {node: R} earth electrodes of nodes that are not sources;
                 0 means an ideal earth
    sources    : {node: R} earthed source nodes, earthed through RE or RB;
                 0 means an ideal earth
    unbonded   : source nodes whose neutral is earthed on its own, apart
                 from the exposed parts (TT, IT): the neutral is not joined
                 to the return layer, and RB earths the phase side

    Returns ``{node: dz_loop}`` (Ohm), or None if the network cannot be
    solved. With ``split`` it returns ``(dz, voltages)``. ``voltages[F][k]``
    is the voltage to remote earth at each node k earthed through a
    resistance (electrodes and sources) for a unit fault current at node F.
    Scaled by the fault current this gives the earth current V/RE and the
    earth potential rise (ADR 0038 section 3). With attached zones,
    ``(dz, voltages, transfer)`` is returned: ``transfer[F][k]`` is the
    return-layer voltage at every attached node k (ADR 0045). ``voltages``
    keeps the zone's own earthed nodes only."""
    nodes = list(nodes)
    if earth is None:
        earth = zone_earth(nodes, electrodes or {}, sources or {}, unbonded)
    electrodes, sources, unbonded = node_earths(earth)
    if not sources:
        return None

    # Step 1: merge the layer nodes that are joined without impedance,
    # earth networks included
    layers = _join_layers(nodes, branches, earth)

    # Step 2: earth connections of the networks
    ground, shunts = _earth_connections(layers, earth)

    # Step 3: tie each part of the return layer that has no earth (no earth
    # return path) to earth at one node, so that the equations can be solved
    _earth_floating_parts(nodes, branches, sources, layers, ground, shunts, earth)

    # Step 4: actual network, unit fault current at each node
    actual, x = _solve_actual(nodes, branches, layers, ground, shunts, earth)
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
    if not earth.attached:
        return result, voltages

    # Step 8: return-layer voltage at every attached node (the voltage an
    # HV earth fault passes on to the LV exposed parts)
    transfer = {}
    for col, node in enumerate(nodes):
        transfer[node] = {k: complex(actual.voltage(x, col, layers.find(earth.key(k))))
                          for k in sorted(earth.attached, key=str)}
    return result, voltages, transfer


def _join_layers(nodes, branches, earth):
    """Merge layer nodes that are joined without impedance: both layers
    across a switch, the return ends of a PHASE line, the attached nodes
    joined together, and every layer node with the earth networks it is
    connected to (which joins phase to return at a bonded source)"""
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
    for node in earth.attached:
        layers.find(('a', node))
    for a, b in earth.joins:
        layers.union(earth.key(a), earth.key(b))
    for uid in earth.networks:
        layers.find(_network_key(uid))
    for node, uid in earth.body:
        layers.union(earth.key(node), _network_key(uid))
    for node, uid in earth.neutral:
        layers.union(('p', node), _network_key(uid))
    return layers


def _earth_connections(layers, earth):
    """``(ground, shunts)``: layer nodes joined straight to earth (ideal
    networks) and ``{layer node: admittance to earth}``"""
    ground = set()
    shunts = {}
    for uid, r in earth.networks.items():
        rep = layers.find(_network_key(uid))
        if r:
            shunts[rep] = shunts.get(rep, 0) + 1/r
        else:
            ground.add(rep)
    return ground, shunts


def _earth_floating_parts(nodes, branches, sources, layers, ground, shunts, earth):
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
    for a, b, _z in earth.branches:
        parts.union(layers.find(earth.key(a)), layers.find(earth.key(b)))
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


def _solve_actual(nodes, branches, layers, ground, shunts, earth):
    """Two-layer network with a unit current from the return to the phase
    node of each fault node. Returns ``(equations, solution)``."""
    # Every merged layer node gets an equation, except those tied to earth
    keys = [key for node in nodes for key in (('p', node), ('r', node))]
    keys += [earth.key(node) for node in earth.attached]
    keys += [_network_key(uid) for uid in earth.networks]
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
        for a, b, z in earth.branches:
            ra, rb = layers.find(earth.key(a)), layers.find(earth.key(b))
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

    The zones are the parts of the in-service network joined by lines and
    switching devices (they end at transformers), keeping only
    ``zone_nodes``. Transformer secondary terminals are sources, as are
    grids and generators.

    This reads the element list, not the network graph: the graph keeps
    one edge per node pair, so a second transformer or line between the
    same two nodes would be lost (its neutral earth, its return
    conductor)."""
    if network.graph_with_status is None:
        return []
    in_service = network.in_service_keys()

    # Step 1: source windings in service
    sources = {}
    for gnode, ekey, _suffix in network.source_windings():
        if ekey in in_service and gnode in zone_nodes:
            sources.setdefault(gnode, []).append(ekey)

    # Step 2: the in-service elements that join nodes within a zone, as
    # node pairs (every element with two or more nodes, except transformers,
    # where the zone ends)
    skip = (*constants.TRAFO_ELEMENT_CODES, *constants.NON_ELEMENT_CODES, 'element_busbar')
    links = []
    for ekey, element in sorted(network.base_elements.items()):
        gnodes = network.element_nodes(ekey)
        if len(gnodes) >= 2 and element.code not in skip and ekey in in_service:
            links += [(ekey, pair) for pair in _element_links(element, gnodes)]

    # Step 3: parts of the whole network, then the zone nodes of each part
    # with the branches between them and their sources
    parts = _UnionFind()
    for node in network.global_nodes:
        parts.find(node)
    for _ekey, (u, w) in links:
        parts.union(u, w)
    members = {}
    for node in sorted(zone_nodes):
        if node in parts.parent:
            members.setdefault(parts.find(node), []).append(node)
    zones = []
    for nodes in sorted(members.values(), key=min):
        zone = Zone(nodes, [], {node: sources[node] for node in nodes if node in sources})
        node_set = set(nodes)
        for ekey, (u, w) in links:
            if u in node_set and w in node_set:
                zone.branches.append((u, w, ekey))
        zones.append(zone)
    return zones


def _element_links(element, gnodes):
    """Node pairs an element joins: a changeover switch joins its common
    terminal to the terminal of its position (as in its pandapower model);
    any other element with three nodes joins the first to each of the
    others"""
    if element.code == 'element_co_switch' and len(gnodes) == 3:
        position = element.fields.get('position', {}).get('value')
        return [(gnodes[0], gnodes[2] if position == 2 else gnodes[1])]
    return [(gnodes[0], node) for node in gnodes[1:]]


def _zone_sections(network, zone, f_hz, rho_ohm_m, case):
    """``[(u, w, Section)]`` of the branches of ``zone``"""
    return [(u, w, line_section(network.base_elements[ekey], f_hz, rho_ohm_m, case))
            for u, w, ekey in zone.branches]


# Earth networks of the analysis (ADR 0047)

def analysis_earth_model(network, default_system='TN-S'):
    """:class:`EarthModel` of a network as the analysis sees it (elements
    not in service drop out, see :meth:`EarthModel.in_service_view`).
    ``default_system`` replaces *Default* on the sources."""
    return build_earth_model(network, default_system).in_service_view(network.in_service_keys())


def node_electrodes(model):
    """``{gnode: R}``: the earth networks that the exposed parts at each node
    are on, other than the network of a source neutral there, in parallel
    (0: ideal earth). Nodes without one are left out."""
    body, neutral = {}, {}
    for c in model.connections:
        target = body if c.kind == BODY else neutral
        uids = target.setdefault(c.gnode, [])
        if c.network not in uids:
            uids.append(c.network)
    results = {}
    for gnode, uids in body.items():
        values = [model.resistance(uid) for uid in uids if uid not in neutral.get(gnode, ())]
        if values:
            results[gnode] = 0 if 0 in values else 1/sum(1/value for value in values)
    return results


def _own_connections(model, zone):
    """``(body, neutral)`` connections of a zone's nodes: every exposed-parts
    connection, and the neutrals of the zone's in-service source windings"""
    nodes = set(zone.nodes)
    body = [(c.gnode, c.network) for c in model.connections if c.kind == BODY and c.gnode in nodes]
    neutral = [(c.gnode, c.network) for c in model.connections
               if c.kind == NEUTRAL and c.ekey in zone.sources.get(c.gnode, ())]
    return body, neutral


def zone_groups(model, zones):
    """``{zone index: [zone indices]}``: zones joined by an earth network
    that the exposed parts of nodes in more than one of them are on.

    An ideal network (0 Ohm) joins nothing: it is the 0 V reference, so
    no voltage passes through it. Grid connections count in their own zone
    only (the upstream neutral is earthed at its own source, C20)."""
    zone_of = {node: i for i, zone in enumerate(zones) for node in zone.nodes}
    groups = _UnionFind()
    for i in range(len(zones)):
        groups.find(i)
    first = {}
    for c in model.connections:
        if c.kind != BODY or c.local or model.networks[c.network].ideal or c.gnode not in zone_of:
            continue
        i = zone_of[c.gnode]
        if c.network in first:
            groups.union(first[c.network], i)
        else:
            first[c.network] = i
    result = {}
    for i in range(len(zones)):
        result.setdefault(groups.find(i), []).append(i)
    return {i: members for members in result.values() for i in members}


def zone_earth_of(network, model, zones, index, groups, f_hz, rho_ohm_m, case):
    """:class:`ZoneEarth` of zone ``zones[index]``: its own earth networks,
    and the return layers of the zones that share a network with it
    (``groups`` of :func:`zone_groups`).

    In an attached zone only the return layer counts: the exposed-parts
    connections, and the neutrals of bonded source nodes (whose phase and
    return nodes are joined). A grid's connections are left out there
    (C20)."""
    zone = zones[index]
    zone_nodes = frozenset(zone.nodes)
    body, neutral = _own_connections(model, zone)
    members = [i for i in groups.get(index, [index]) if i != index]
    attached = _attached_layers(network, model, zones, members, zone_nodes, body, f_hz, rho_ohm_m, case)
    keep, branches, joins, attached_body = attached
    body = body + attached_body
    uids = {uid for _node, uid in body + neutral}
    return ZoneEarth(zone_nodes, {uid: model.resistance(uid) for uid in sorted(uids)}, tuple(body), tuple(neutral),
                     keep, branches, joins)


def _attached_layers(network, model, zones, members, zone_nodes, zone_body, f_hz, rho_ohm_m, case):
    """``(nodes, branches, joins, body)`` of the return layers of the zones
    ``members`` that reach the zone of ``zone_nodes`` (see
    :func:`zone_earth_of`)"""
    empty = (frozenset(), (), (), [])
    if not members:
        return empty
    member_nodes = {node for i in members for node in zones[i].nodes}
    member_sources = {node: keys for i in members for node, keys in zones[i].sources.items()}

    # Step 1: return conductors of the attached zones
    branches, joins = [], []
    for i in members:
        for u, w, sec in _zone_sections(network, zones[i], f_hz, rho_ohm_m, case):
            if sec.kind == COUPLED and sec.z_ss:
                branches.append((u, w, sec.z_ss))
            elif sec.kind != EARTH:
                joins.append((u, w))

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
    parts = _UnionFind()
    for a, b in joins:
        parts.union(a, b)
    for a, b, _z in branches:
        parts.union(a, b)
    for node, uid in body + list(zone_body):
        if not model.networks[uid].ideal:
            parts.union(node, _network_key(uid))
    roots = {parts.find(node) for node in zone_nodes if node in parts.parent}
    keep = frozenset(node for node in member_nodes if node in parts.parent and parts.find(node) in roots)
    if not keep:
        return empty
    return (keep, tuple(b for b in branches if b[0] in keep and b[1] in keep),
            tuple(j for j in joins if j[0] in keep and j[1] in keep),
            [(node, uid) for node, uid in body if node in keep])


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
      of the zones that share an earth network with this one, for a unit
      fault current at the node (ADR 0045).

    Zones that share an earth network are solved with each other's return
    layer attached (:func:`zone_earth_of`, ADR 0047).

    A node without a voltage, or in a zone without a source or that cannot
    be solved, gets the simple 3*RA correction instead (RA of
    :func:`electrode_resistances`). ``default_system`` replaces *Default*
    on the sources."""
    known_nodes = {g for g, vn in node_vn_kv.items() if vn is not None}
    model = analysis_earth_model(network, default_system)
    r_a = electrode_resistances(network, f_hz, rho_ohm_m, default_system, model)
    results = {g: _simple_correction(r_a.get(g)) for g in node_vn_kv if g not in known_nodes}
    zones = earth_zones(network, known_nodes)
    groups = zone_groups(model, zones)
    for index, zone in enumerate(zones):
        def earth_for(case, index=index):
            return zone_earth_of(network, model, zones, index, groups, f_hz, rho_ohm_m, case)
        results.update(_zone_corrections(network, zone, r_a, f_hz, rho_ohm_m, earth_for))
    return results


def _zone_corrections(network, zone, r_a, f_hz, rho_ohm_m, earth_for):
    """:func:`lg_corrections` entries of the nodes of one zone. ``earth_for``
    gives the :class:`ZoneEarth` of the zone for a case ('max', 'min')."""
    # Step 1: without a source there is nothing to solve against (an island
    # keeps pandapower's result)
    if not zone.sources:
        return {g: _simple_correction(r_a.get(g)) for g in zone.nodes}

    # Step 2: the earthed source nodes with their earth resistance, and the
    # electrodes elsewhere. Without an earthed source (isolated neutrals
    # only) a fault has no return path: the first fault of an IT system,
    # whose small capacitive current is not modelled here.
    earth_max = earth_for('max')
    electrodes, sources, unbonded = node_earths(earth_max)
    if not sources:
        return {g: _no_return_correction(BASIS_ISOLATED) for g in zone.nodes}
    zone_electrodes = {g: r for g, r in electrodes.items() if g not in sources or g in unbonded}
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
    # minimum case, with the return layers of zones that share an earth
    # network attached
    solved_max = solve_zone(zone.nodes, branches_max, split=True, earth=earth_max)
    solved_min = solve_zone(zone.nodes, _zone_sections(network, zone, f_hz, rho_ohm_m, 'min'),
                            earth=earth_for('min'))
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


def electrode_resistances(network, f_hz, rho_ohm_m, default_system='TN-S', model=None):
    """``{gnode: RA}``: resistance from the exposed parts at each node to
    remote earth (Ohm), or None where they reach no earth.

    RA is the Thevenin impedance (its magnitude) of the return layer seen
    from the node: the return conductors (PE, PEN, armour, screens) with
    their impedance and the earth networks they are connected to (0: ideal
    earth). This is the earth the exposed parts at the node are earthed
    through (IEC 60364-4-41 411.5). A far electrode counts less than a near
    one, because the return conductor to it is in series. One definition
    for the TT touch voltage, the IT faults and the simple 3*RA correction
    (ADR 0042, 0043).

    A source neutral earthed apart from the exposed parts (TT, IT) is not
    part of RA. The conductors are taken at their fault temperature (the
    minimum short-circuit case), which gives the higher RA.
    ``default_system`` replaces *Default* on the sources; ``model`` is the
    :func:`analysis_earth_model` if the caller already has it."""
    if model is None:
        model = analysis_earth_model(network, default_system)
    zones = earth_zones(network, set(network.global_nodes))
    groups = zone_groups(model, zones)
    results = {}
    for index, zone in enumerate(zones):
        # The zone's own networks, and the return layers of the zones that
        # share a network with it (ADR 0045, 0047)
        earth = zone_earth_of(network, model, zones, index, groups, f_hz, rho_ohm_m, 'min')
        branches = _zone_sections(network, zone, f_hz, rho_ohm_m, 'min')
        _electrodes, sources, unbonded = node_earths(earth)

        # Each network is a node of the return layer, joined to the nodes on
        # it. At a bonded source the neutral networks are on the return
        # layer too (phase and return are joined there).
        joins = list(earth.joins) + [(node, _network_key(uid)) for node, uid in earth.body]
        joins += [(node, _network_key(uid)) for node, uid in earth.neutral
                  if node in sources and node not in unbonded]
        nodes = list(zone.nodes) + sorted(earth.attached, key=str) + [_network_key(uid) for uid in earth.networks]
        earths = {_network_key(uid): r for uid, r in earth.networks.items()}
        impedances = thevenin_to_earth(nodes, branches, earths, joins, earth.branches)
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
    model = analysis_earth_model(network, default_system)
    electrodes = node_electrodes(model)
    r_a_by_node = electrode_resistances(network, f_hz, rho_ohm_m, default_system, model)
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

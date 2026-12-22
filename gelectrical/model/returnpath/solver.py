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

"""The equations of one zone: phase conductors, return conductors and earth.

A zone is the part of the network between transformers. It has two layers: the
phase layer (the phase conductors) and the return layer (the PE, PEN, armour or
screen). The package docstring explains the method. This module needs only the
nodes, the sections and the earth connections of a zone, not the network."""

import logging
import math
from dataclasses import dataclass

import networkx as nx
import numpy as np
from networkx.utils import UnionFind

from .sections import BOND, COUPLED, EARTH, PHASE, ZERO

log = logging.getLogger(__name__)


# Solving one zone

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
    ``links`` are conductors between two of the ``networks`` (earth links,
    ADR 0047 section 6): branches of the return path model.

    Node names are gnodes; network names are their uids."""
    nodes: frozenset = frozenset()     # nodes of the zone being solved
    networks: dict = None              # {uid: R} (Ohm); 0: ideal earth
    body: tuple = ()                   # (gnode, uid): exposed parts on a network
    neutral: tuple = ()                # (gnode, uid): source star point on a network
    attached: frozenset = frozenset()  # nodes of attached zones
    branches: tuple = ()               # (a, b, Z): return conductors of attached zones
    joins: tuple = ()                  # (a, b): attached nodes joined without impedance
    links: tuple = ()                  # (uid, uid, Z): earth links between networks (phase 3c)

    def key(self, node):
        """Return-layer key of a node: the zone's return node, or an attached node"""
        return ('r', node) if node in self.nodes else ('a', node)


def _network_key(uid):
    """Layer key of an earth network"""
    return ('n', uid)


def zone_earth(nodes, electrodes, sources, unbonded=()):
    """:class:`ZoneEarth` from earths given per node, one network each: a
    short way to describe a simple zone.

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
            electrodes[node] = _parallel(values)
    for node, uids in neutral.items():
        values = [earth.networks[uid] for uid in uids]
        bonded = any(uid in body.get(node, ()) for uid in uids)
        if bonded and node in electrodes:
            values.append(electrodes[node])
        if not bonded:
            unbonded.add(node)
        sources[node] = _parallel(values)
    return electrodes, sources, unbonded


@dataclass
class ZoneSolution:
    """Result of :func:`solve_zone`, all for a unit fault current at each
    node F of the zone:

    * ``dz[F]``: correction of the fault loop impedance (Ohm), the actual
      loop minus pandapower's loop;
    * ``voltages[F][k]``: voltage to remote earth (V per A) of each node k
      of the zone earthed through a resistance (electrodes and sources).
      Scaled by the fault current it gives the earth current V/R and the
      earth potential rise (ADR 0038 section 3);
    * ``transfer[F][k]``: return-layer voltage (V per A) at each attached
      node k, the voltage the fault passes on to other zones (ADR 0045).
      Empty without attached zones."""
    dz: dict
    voltages: dict
    transfer: dict


def solve_zone(nodes, branches, earth):
    """Loop impedance corrections of one zone.

    nodes    : node ids of the zone
    branches : [(u, w, Section)]
    earth    : :class:`ZoneEarth`, the earth networks of the zone and the
               return layers of other zones joined to it (ADR 0045, 0047);
               :func:`zone_earth` builds one from earths given per node

    Returns a :class:`ZoneSolution`, or None if the zone has no earthed
    source or the network cannot be solved."""
    nodes = list(nodes)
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
    dz = {}
    for col, node in enumerate(nodes):
        p, r = layers[('p', node)], layers[('r', node)]
        z_actual = actual.voltage(x, col, p) - actual.voltage(x, col, r) if p != r else 0j
        z_ref = reference.voltage(x_ref, col, reference_nodes[node])
        dz[node] = complex(z_actual - z_ref)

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
        voltages[node] = {k: complex(actual.voltage(x, col, layers[key]))
                          for k, key in sorted(observed.items(), key=lambda item: str(item[0]))}

    # Step 8: return-layer voltage at every attached node (the voltage an
    # HV earth fault passes on to the LV exposed parts)
    transfer = {}
    if earth.attached:
        for col, node in enumerate(nodes):
            transfer[node] = {k: complex(actual.voltage(x, col, layers[earth.key(k)]))
                              for k in sorted(earth.attached, key=str)}
    return ZoneSolution(dz, voltages, transfer)


def _join_layers(nodes, branches, earth):
    """Merge layer nodes that are joined without impedance: both layers
    across a closed switch, the return ends of a PHASE line and of an open
    switch (BOND), the attached nodes joined together, and every layer node
    with the earth networks it is connected to (which joins phase to return
    at a bonded source)"""
    layers = UnionFind([(layer, node) for node in nodes for layer in ('p', 'r')])
    for u, w, sec in branches:
        if sec.kind == ZERO:
            layers.union(('p', u), ('p', w))
            layers.union(('r', u), ('r', w))
        elif sec.kind in (PHASE, BOND):
            layers.union(('r', u), ('r', w))
    for node in earth.attached:
        layers[('a', node)]
    for a, b in earth.joins:
        layers.union(earth.key(a), earth.key(b))
    for uid in earth.networks:
        layers[_network_key(uid)]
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
        rep = layers[_network_key(uid)]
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
    parts = UnionFind([layers[('r', node)] for node in nodes])
    for u, w, sec in branches:
        if sec.kind == COUPLED:
            parts.union(layers[('r', u)], layers[('r', w)])
    for a, b, _z in earth.branches:
        parts.union(layers[earth.key(a)], layers[earth.key(b)])
    for a, b, _z in earth.links:
        parts.union(layers[_network_key(a)], layers[_network_key(b)])
    earthed = {parts[rep] for rep in ground | set(shunts)}
    hops = _hops(nodes, branches, sources)
    for node in sorted(nodes, key=lambda n: (hops.get(n, math.inf), str(n))):
        rep = layers[('r', node)]
        root = parts[rep]
        if root not in earthed:
            ground.add(rep)
            earthed.add(root)


def no_return_nodes(nodes, branches, earth):
    """Nodes with *no earth return path* (ADR 0043 decision 6).

    The return part of a node is the set of return nodes joined by return
    conductors (COUPLED and PHASE sections), switching devices (ZERO, and
    BOND for open ones) and the return layers attached through ``earth``
    (a :class:`ZoneEarth`). A part that reaches no earth network cannot
    return earth-fault current. A bonded source counts, as its neutral
    network is on the return layer; an unbonded neutral earth is reached
    only through the earth. Returns the set of such nodes."""
    layers = _join_layers(nodes, branches, earth)
    parts = UnionFind([layers[key] for key in [('r', node) for node in nodes]
                       + [_network_key(uid) for uid in earth.networks]])
    for u, w, sec in branches:
        if sec.kind == COUPLED:
            parts.union(layers[('r', u)], layers[('r', w)])
    for a, b, _z in earth.branches:
        parts.union(layers[earth.key(a)], layers[earth.key(b)])
    for a, b, _z in earth.links:
        parts.union(layers[_network_key(a)], layers[_network_key(b)])
    earthed = {parts[layers[_network_key(uid)]] for uid in earth.networks}
    return {node for node in nodes if parts[layers[('r', node)]] not in earthed}


def _solve_actual(nodes, branches, layers, ground, shunts, earth):
    """Two-layer network with a unit current from the return to the phase
    node of each fault node. Returns ``(equations, solution)``."""
    # Every merged layer node gets an equation, except those tied to earth
    keys = [key for node in nodes for key in (('p', node), ('r', node))]
    keys += [earth.key(node) for node in earth.attached]
    keys += [_network_key(uid) for uid in earth.networks]
    # (groups in the order of their first key, so the equations come in the
    # same order whichever member represents a group)
    reps = list(dict.fromkeys(layers[key] for key in keys))
    equations = _NodalEquations([rep for rep in reps if rep not in ground])
    try:
        for u, w, sec in branches:
            pu, pw = layers[('p', u)], layers[('p', w)]
            ru, rw = layers[('r', u)], layers[('r', w)]
            if sec.kind == COUPLED:
                equations.add_coupled((pu, ru), (pw, rw),
                                      np.array([[sec.z_cc, sec.z_cs], [sec.z_cs, sec.z_ss]], dtype=complex))
            elif sec.kind in (PHASE, EARTH) and pu != pw:
                equations.add_branch(pu, pw, sec.z_cc)
        for a, b, z in earth.branches:
            ra, rb = layers[earth.key(a)], layers[earth.key(b)]
            if ra != rb:
                equations.add_branch(ra, rb, z)
        for a, b, z in earth.links:
            ra, rb = layers[_network_key(a)], layers[_network_key(b)]
            if ra != rb:
                equations.add_branch(ra, rb, z)
    except np.linalg.LinAlgError:  # a section matrix cannot be inverted
        return equations, None
    for rep, g in shunts.items():
        equations.add_shunt(rep, g)
    injections = []
    for node in nodes:
        p, r = layers[('p', node)], layers[('r', node)]
        injections.append([(p, 1), (r, -1)] if p != r else [])
    return equations, equations.solve(injections)


def _solve_reference(nodes, branches, sources):
    """pandapower's view of the zone: one layer, each line as its fault loop,
    closed switches merged, open ones left out, sources solidly earthed. Returns ``(equations, merged
    nodes, solution)`` for a unit current at each node."""
    merged = UnionFind(nodes)
    for u, w, sec in branches:
        if sec.kind == ZERO:
            merged.union(u, w)
    ground = {merged[node] for node in sources}
    equations = _NodalEquations([rep for rep in dict.fromkeys(merged[node] for node in nodes) if rep not in ground])
    for u, w, sec in branches:
        a, b = merged[u], merged[w]
        if sec.kind in (COUPLED, PHASE, EARTH) and a != b:
            equations.add_branch(a, b, sec.z_loop)
    x = equations.solve([[(merged[node], 1)] for node in nodes])
    return equations, merged, x


def _hops(nodes, branches, sources):
    """Number of sections from the nearest source, per node"""
    graph = nx.Graph()
    graph.add_nodes_from(nodes)
    graph.add_edges_from((u, w) for u, w, _sec in branches)
    return nx.multi_source_dijkstra_path_length(graph, set(sources) & set(graph))


def _parallel(values):
    """Resistances ``values`` in parallel (Ohm); 0 if any is 0 (an ideal
    earth). ``values`` must not be empty."""
    if 0 in values:
        return 0
    return 1/sum(1/v for v in values)


def return_impedances(nodes, branches, earth):
    """``{node: |Z|}``: impedance from the return node of each node to
    remote earth through the return layer, or None where the return part
    of the node has no earth.

    The layers are built as in :func:`solve_zone`, from the same
    :class:`ZoneEarth`. With no current in the phase conductors, the self
    impedance Z_ss of a return conductor (with its earth return terms) is
    all that matters. A source neutral earthed apart from the exposed parts
    (TT, IT) is joined to the phase side only, so it is not part of the
    result."""
    # Step 1: merge the layer nodes joined without impedance, and find the
    # earth connections of the networks
    layers = _join_layers(nodes, branches, earth)
    ground, shunts = _earth_connections(layers, earth)

    # Step 2: return conductors, and the return parts they join that reach
    # an earth
    conductors = [(layers[('r', u)], layers[('r', w)], sec.z_ss)
                  for u, w, sec in branches if sec.kind == COUPLED]
    conductors += [(layers[earth.key(a)], layers[earth.key(b)], z) for a, b, z in earth.branches]
    conductors += [(layers[_network_key(a)], layers[_network_key(b)], z) for a, b, z in earth.links]
    keys = [('r', node) for node in nodes] + [earth.key(node) for node in earth.attached]
    keys += [_network_key(uid) for uid in earth.networks]
    reps = list(dict.fromkeys(layers[key] for key in keys))  # in a fixed order, as in _solve_actual
    parts = UnionFind(reps)
    for a, b, _z in conductors:
        parts.union(a, b)
    earthed = {parts[rep] for rep in ground | set(shunts)}

    # Step 3: nodal equations of the earthed parts; ideal earths are the
    # 0 V reference
    unknown = [rep for rep in reps if parts[rep] in earthed and rep not in ground]
    equations = _NodalEquations(unknown)
    for a, b, z in conductors:
        if a != b:
            equations.add_branch(a, b, z)
    for rep, g in shunts.items():
        equations.add_shunt(rep, g)
    x = equations.solve([[(rep, 1)] for rep in unknown])

    # Step 4: the driving point impedance of each node
    impedance = {rep: 0.0 for rep in ground}
    if x is None:
        log.warning('returnpath - return_impedances - return layer of nodes %s not solved', sorted(nodes)[:5])
    else:
        for col, rep in enumerate(unknown):
            impedance[rep] = float(abs(equations.voltage(x, col, rep)))
    return {node: impedance.get(layers[('r', node)]) for node in nodes}

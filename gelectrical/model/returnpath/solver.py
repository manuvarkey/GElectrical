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
from dataclasses import dataclass, field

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

    def add_mutual(self, a, b, y):
        """Current ``y`` times the voltage of node ``b`` that leaves node ``a``
        to earth (one term beside the diagonal)"""
        self._add(a, b, y)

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
    ``couplings`` hold for ``networks`` that act on each other through the soil
    (ADR 0081). The inverse of their resistance matrix replaces their shunts 1/R.

    Node names are gnodes; network names are their uids."""
    nodes: frozenset = frozenset()     # nodes of the zone being solved
    networks: dict = None              # {uid: R} (Ohm); 0: ideal earth
    body: tuple = ()                   # (gnode, uid): exposed parts on a network
    neutral: tuple = ()                # (gnode, uid): source star point on a network
    attached: frozenset = frozenset()  # nodes of attached zones
    branches: tuple = ()               # (a, b, Z): return conductors of attached zones
    joins: tuple = ()                  # (a, b): attached nodes joined without impedance
    links: tuple = ()                  # (uid, uid, Z): earth links between networks (phase 3c)
    couplings: tuple = ()              # SoilCoupling between networks that are not ideal

    def key(self, node):
        """Return-layer key of a node: the zone's return node, or an attached node"""
        return ('r', node) if node in self.nodes else ('a', node)


def network_key(uid):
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
    """Result of :meth:`ZoneModel.solve`, all for a unit fault current at each
    node F of the zone:

    * ``dz[F]``: correction of the fault loop impedance (Ohm), the actual
      loop minus pandapower's loop;
    * ``voltages[F][k]``: voltage to remote earth (V per A) of each node k
      of the zone earthed through a resistance (electrodes and sources).
      Scaled by the fault current it gives the earth current V/R and the
      earth potential rise (ADR 0038 section 3). For networks coupled through
      the soil the current is that of :func:`soil_currents`;
    * ``transfer[F][k]``: return-layer voltage (V per A) at each attached
      node k, the voltage the fault passes on to other zones (ADR 0045).
      Empty without attached zones;
    * ``networks[F][uid]``: voltage to remote earth (V per A) of each earth
      network with a resistance. :func:`soil_currents` gives the current it
      leads into the soil, one value per network also where several networks meet at a node (the
      earthing design needs them all for the same fault, ADR 0080)."""
    dz: dict
    voltages: dict
    transfer: dict
    networks: dict = field(default_factory=dict)


class ZoneModel:
    """One zone for one case (the largest or the smallest fault current).

    ``nodes``    : node ids of the zone
    ``sections`` : [(u, w, Section)] between them, for the case
    ``earth``    : :class:`ZoneEarth`, the earth networks of the zone and the
                   return layers of other zones joined to it (ADR 0045, 0047);
                   :func:`zone_earth` builds one from earths given per node
    ``phase_joins``: (a, b) pairs of nodes whose phase layers are one point
                   while their return layers are apart. The open-end fault
                   place uses it: the far end of a return conductor that is
                   connected at the source end only is a node of its own,
                   with the phase of the far node (ADR 0066)

    A node of the zone is in the equations twice, once in each layer. These
    layer nodes are named ('p', node) in the phase layer, ('r', node) in the
    return layer, ('a', node) for a node of an attached zone and ('n', uid) for
    an earth network.

    Layer nodes are joined in two ways, and both are worked out here, once, for
    all the questions:

    * *Without impedance*, for example across a closed switch. Such nodes have
      the same voltage, so they are one node in the equations. ``layers`` is the
      union-find that gives this one node for each layer node.
    * *By a return conductor*, which has an impedance. All return nodes joined in
      either way are one return part. ``earthed`` holds the return parts that
      reach an earth network. In the others an earth fault has no way back.

    A soil coupling between earth networks (ADR 0081) is in the equations only. It
    is no conductor, so it changes neither ``layers`` nor ``parts``."""

    def __init__(self, nodes, sections, earth, phase_joins=()):
        self.nodes = list(nodes)
        self.sections = sections
        self.earth = earth
        self.phase_joins = tuple(phase_joins)

        # Step 1: merge the layer nodes that are joined without impedance,
        # earth networks included
        self.layers = self._join_layers()

        # Step 2: how the merged nodes are connected to earth: directly (ideal
        # networks) or through a resistance ({node: admittance in 1/Ohm}), and
        # the admittances between two of them through the soil [(a, b, 1/Ohm)]
        self.ground, self.shunts, self.mutual = self._earth_connections()

        # Step 3: the return conductors as [(a, b, Z)] between merged nodes, Z
        # in Ohm: those of the zone, those of the attached zones and the earth
        # links between networks
        layers = self.layers
        self.conductors = [(layers[('r', u)], layers[('r', w)], sec.z_ss)
                           for u, w, sec in sections if sec.kind == COUPLED]
        self.conductors += [(layers[earth.key(a)], layers[earth.key(b)], z) for a, b, z in earth.branches]
        self.conductors += [(layers[network_key(a)], layers[network_key(b)], z) for a, b, z in earth.links]

        # Step 4: the return parts that these conductors join, and those of them
        # that reach an earth network
        self.parts = UnionFind([layers[('r', node)] for node in self.nodes])
        for a, b, _z in self.conductors:
            self.parts.union(a, b)
        self.earthed = {self.parts[rep] for rep in self.ground | set(self.shunts)}

    def _join_layers(self):
        """Merge layer nodes that are joined without impedance: both layers
        across a closed switch, the return ends of a PHASE line and of an open
        switch (BOND), the attached nodes joined together, and every layer node
        with the earth networks it is connected to (which joins phase to return
        at a bonded source)"""
        earth = self.earth
        layers = UnionFind([(layer, node) for node in self.nodes for layer in ('p', 'r')])
        for u, w, sec in self.sections:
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
            layers[network_key(uid)]
        for node, uid in earth.body:
            layers.union(earth.key(node), network_key(uid))
        for node, uid in earth.neutral:
            layers.union(('p', node), network_key(uid))
        for a, b in self.phase_joins:
            layers.union(('p', a), ('p', b))
        return layers

    def _earth_connections(self):
        """``(ground, shunts, mutual)``: layer nodes joined straight to earth
        (ideal networks), ``{layer node: admittance to earth}`` and ``[(layer node,
        layer node, admittance)]`` of the networks coupled through the soil"""
        ground = set()
        shunts = {}
        mutual = []
        coupled = {uid for coupling in self.earth.couplings for uid in coupling.networks}
        for uid, r in self.earth.networks.items():
            rep = self.layers[network_key(uid)]
            if not r:
                ground.add(rep)
            elif uid not in coupled:
                shunts[rep] = shunts.get(rep, 0) + 1/r
        # Coupled networks: I = Y*U with Y = R^-1 (ADR 0081). Two of them that are
        # joined by a conductor without impedance have one voltage, so all four of
        # their terms add up at one node.
        for coupling in self.earth.couplings:
            reps = [self.layers[network_key(uid)] for uid in coupling.networks]
            y = np.linalg.inv(np.array(coupling.r, dtype=float))
            for i, a in enumerate(reps):
                for j, b in enumerate(reps):
                    if a == b:
                        shunts[a] = shunts.get(a, 0) + y[i, j]
                    else:
                        mutual.append((a, b, y[i, j]))
        return ground, shunts, mutual

    def _add_earths(self, equations):
        """Put the earth networks into the equations: their admittances to
        remote earth, and those between networks coupled through the soil"""
        for rep, g in self.shunts.items():
            equations.add_shunt(rep, g)
        for a, b, y in self.mutual:
            equations.add_mutual(a, b, y)

    # Nodes without an earth return path

    def no_return_nodes(self):
        """Nodes with *no earth return path* (ADR 0043 decision 6).

        The return part of a node is the set of return nodes joined by return
        conductors (COUPLED and PHASE sections), switching devices (ZERO, and
        BOND for open ones) and the return layers attached through ``earth``
        (a :class:`ZoneEarth`). A part that reaches no earth network cannot
        return earth-fault current. A bonded source counts, as its neutral
        network is on the return layer; an unbonded neutral earth is reached
        only through the earth. Returns the set of such nodes."""
        return {node for node in self.nodes if self.parts[self.layers[('r', node)]] not in self.earthed}

    # Loop impedance corrections

    def solve(self):
        """Loop impedance corrections of the zone.

        Returns a :class:`ZoneSolution`, or None if the zone has no earthed
        source or the network cannot be solved."""
        nodes, layers, earth = self.nodes, self.layers, self.earth
        loops = self._loops()
        if loops is None:
            return None
        electrodes, sources, unbonded, actual, x, reference, reference_nodes, x_ref = loops

        # Step 4: correction = actual loop - pandapower's loop
        dz = {}
        for col, node in enumerate(nodes):
            p, r = layers[('p', node)], layers[('r', node)]
            z_actual = actual.voltage(x, col, p) - actual.voltage(x, col, r) if p != r else 0j
            z_ref = reference.voltage(x_ref, col, reference_nodes[node])
            dz[node] = complex(z_actual - z_ref)

        # Step 5: voltage at each earthed node, for the earth current split
        observed = _observed_earths(electrodes, sources, unbonded)
        voltages = {}
        for col, node in enumerate(nodes):
            voltages[node] = {k: complex(actual.voltage(x, col, layers[key]))
                              for k, key in sorted(observed.items(), key=lambda item: str(item[0]))}

        # Step 6: return-layer voltage at every attached node (the voltage an
        # HV earth fault passes on to the LV exposed parts)
        transfer = {}
        if earth.attached:
            for col, node in enumerate(nodes):
                transfer[node] = {k: complex(actual.voltage(x, col, layers[earth.key(k)]))
                                  for k in sorted(earth.attached, key=str)}

        # Step 7: voltage of every earth network
        networks = {node: {uid: complex(actual.voltage(x, col, layers[network_key(uid)]))
                           for uid, r in earth.networks.items() if r}
                    for col, node in enumerate(nodes)}
        return ZoneSolution(dz, voltages, transfer, networks)

    def _loops(self):
        """Steps 1 to 3 of :meth:`solve`: ``(electrodes, sources, unbonded,
        actual, x, reference, reference_nodes, x_ref)``, or None if the zone
        has no earthed source or a network cannot be solved"""
        electrodes, sources, unbonded = node_earths(self.earth)
        if not sources:
            return None

        # Step 1: tie each part of the return layer that has no earth (no earth
        # return path) to earth at one node, so that the equations can be solved
        ground = self.ground | self._floating_ties(sources)

        # Step 2: actual network, unit fault current at each node
        actual, x = self._solve_actual(ground)
        if x is None:
            return None

        # Step 3: pandapower's network: one layer of fault loops, sources solidly earthed
        reference, reference_nodes, x_ref = self._solve_reference(sources)
        if x_ref is None:
            return None
        return electrodes, sources, unbonded, actual, x, reference, reference_nodes, x_ref

    def open_end_correction(self, end, source_end):
        """Correction of the open-end fault place (ADR 0066 section 2b).

        ``end`` is the open end of a return conductor connected at
        ``source_end`` only: a node of its own, whose phase layer is that of
        the far node (``phase_joins``). A unit current goes from the open end
        into the phase there. The result is that loop minus pandapower's loop
        at the source end, so that pandapower's loop at the source end plus
        this gives the loop of the fault. For a single radial feed this is the
        corrected loop at the source end plus the line's metallic loop: the
        closed form of ADR 0046.

        Returns the correction (complex, Ohm), or None if the zone cannot be
        solved."""
        loops = self._loops()
        if loops is None:
            return None
        _electrodes, _sources, _unbonded, actual, x, reference, reference_nodes, x_ref = loops
        layers = self.layers
        col = self.nodes.index(end)
        p, r = layers[('p', end)], layers[('r', end)]
        z_actual = actual.voltage(x, col, p) - actual.voltage(x, col, r)
        z_ref = reference.voltage(x_ref, self.nodes.index(source_end), reference_nodes[source_end])
        return complex(z_actual - z_ref)

    def _floating_ties(self, sources):
        """One layer node of each return part that has no earth connection: the
        one nearest to a source. :meth:`solve` ties it to earth. Such a part has
        no earth return path (:meth:`no_return_nodes`); the tie only keeps the
        equations solvable, and one tie carries no current."""
        ties = set()
        earthed = set(self.earthed)
        hops = _hops(self.nodes, self.sections, sources)
        for node in sorted(self.nodes, key=lambda n: (hops.get(n, math.inf), str(n))):
            rep = self.layers[('r', node)]
            root = self.parts[rep]
            if root not in earthed:
                ties.add(rep)
                earthed.add(root)
        return ties

    def _solve_actual(self, ground):
        """Two-layer network with a unit current from the return to the phase
        node of each fault node. The layer nodes in ``ground`` are at 0 V.
        Returns ``(equations, solution)``."""
        nodes, layers, earth = self.nodes, self.layers, self.earth
        # Every merged layer node gets an equation, except those tied to earth
        keys = [key for node in nodes for key in (('p', node), ('r', node))]
        keys += [earth.key(node) for node in earth.attached]
        keys += [network_key(uid) for uid in earth.networks]
        # (groups in the order of their first key, so the equations come in the
        # same order whichever member represents a group)
        reps = list(dict.fromkeys(layers[key] for key in keys))
        equations = _NodalEquations([rep for rep in reps if rep not in ground])
        try:
            for u, w, sec in self.sections:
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
                ra, rb = layers[network_key(a)], layers[network_key(b)]
                if ra != rb:
                    equations.add_branch(ra, rb, z)
        except np.linalg.LinAlgError:  # a section matrix cannot be inverted
            return equations, None
        self._add_earths(equations)
        injections = []
        for node in nodes:
            p, r = layers[('p', node)], layers[('r', node)]
            injections.append([(p, 1), (r, -1)] if p != r else [])
        return equations, equations.solve(injections)

    def _solve_reference(self, sources):
        """pandapower's view of the zone: one layer, each line as its fault loop,
        closed switches merged, open ones left out, sources solidly earthed.
        Returns ``(equations, merged nodes, solution)`` for a unit current at
        each node."""
        nodes, sections = self.nodes, self.sections
        merged = UnionFind(nodes)
        for u, w, sec in sections:
            if sec.kind == ZERO:
                merged.union(u, w)
        # pandapower has no open end: there the line reaches the far node
        for a, b in self.phase_joins:
            merged.union(a, b)
        ground = {merged[node] for node in sources}
        equations = _NodalEquations([rep for rep in dict.fromkeys(merged[node] for node in nodes)
                                     if rep not in ground])
        for u, w, sec in sections:
            a, b = merged[u], merged[w]
            if sec.kind in (COUPLED, PHASE, EARTH) and a != b:
                equations.add_branch(a, b, sec.z_loop)
        x = equations.solve([[(merged[node], 1)] for node in nodes])
        return equations, merged, x

    # Impedance of the return layer to earth

    def _return_layer_equations(self):
        """``(unknown, equations)``: the nodal equations of the return layer
        alone, with no current in the phase conductors.

        Only the earthed return parts are in them; ideal earths are the 0 V
        reference. ``unknown`` lists the merged nodes that have an equation,
        in a fixed order (as in :meth:`_solve_actual`)."""
        # Step 1: the merged nodes of the return layer, in a fixed order
        earth, layers, ground = self.earth, self.layers, self.ground
        keys = [('r', node) for node in self.nodes] + [earth.key(node) for node in earth.attached]
        keys += [network_key(uid) for uid in earth.networks]
        reps = list(dict.fromkeys(layers[key] for key in keys))

        # Step 2: return conductors (self impedance Z_ss with the earth return
        # terms) and the shunts of the earth networks
        unknown = [rep for rep in reps if self.parts[rep] in self.earthed and rep not in ground]
        equations = _NodalEquations(unknown)
        for a, b, z in self.conductors:
            if a != b:
                equations.add_branch(a, b, z)
        self._add_earths(equations)
        return unknown, equations

    def return_impedances(self):
        """``{node: |Z|}``: impedance from the return node of each node to
        remote earth through the return layer, or None where the return part
        of the node has no earth.

        With no current in the phase conductors, the self impedance Z_ss of a
        return conductor (with its earth return terms) is all that matters. A
        source neutral earthed apart from the exposed parts (TT, IT) is joined
        to the phase side only, so it is not part of the result."""
        # Step 1: the equations of the return layer, one current per node
        layers, ground = self.layers, self.ground
        unknown, equations = self._return_layer_equations()
        x = equations.solve([[(rep, 1)] for rep in unknown])

        # Step 2: the driving point impedance of each node
        impedance = {rep: 0.0 for rep in ground}
        if x is None:
            log.warning('returnpath - return_impedances - return layer of nodes %s not solved', sorted(self.nodes)[:5])
        else:
            for col, rep in enumerate(unknown):
                impedance[rep] = float(abs(equations.voltage(x, col, rep)))
        return {node: impedance.get(layers[('r', node)]) for node in self.nodes}


    # Fault into the return layer at a node (grid fault place, ADR 0066)

    def return_layer_fault(self, node):
        """A fault that drives its current straight into the return layer at
        ``node`` and back through remote earth, with no current in the phase
        conductors of the zone.

        This is the *grid fault place* of ADR 0066: the grid bus stands for the
        utility substation, and the grid's own data (Z1, Z0) already holds the
        network behind it with its neutral. So only the return layer is
        solved: the return conductors leaving the node, the earth networks and
        the return layers attached to the zone.

        Returns a :class:`ZoneSolution` for this one node, or None if the
        return part of the node has no earth or the equations cannot be
        solved. ``dz[node]`` is the impedance Z_RE from the node's return
        layer to remote earth (the loop correction; the zero-sequence one is
        3*Z_RE), ``voltages[node]`` the voltage of each earthed node and
        ``transfer[node]`` that of each attached node, per ampere."""
        layers, earth = self.layers, self.earth
        source = layers[('r', node)]
        if self.parts[source] not in self.earthed:
            return None

        # Step 1: a unit current into the return layer at the node. An ideal
        # earth there takes it all at 0 V.
        unknown, equations = self._return_layer_equations()
        if source in self.ground:
            x = equations.solve([[]])
        else:
            x = equations.solve([[(source, 1)]])
        if x is None:
            return None

        def voltage(key):
            return complex(equations.voltage(x, 0, layers[key]))

        # Step 2: the voltages for the earth current split and for the other
        # zones, as in solve()
        electrodes, sources, unbonded = node_earths(earth)
        observed = _observed_earths(electrodes, sources, unbonded)
        voltages = {k: voltage(key) for k, key in sorted(observed.items(), key=lambda item: str(item[0]))}
        # The node itself always reports, also on an ideal earth (0 V): its
        # earth current is then the whole fault current (ADR 0060)
        voltages.setdefault(node, voltage(('r', node)))
        transfer = {k: voltage(earth.key(k)) for k in sorted(earth.attached, key=str)} if earth.attached else None
        # The current is put in at the return layer here and drawn from it in
        # solve(): the sign is turned, so that both have the same direction
        networks = {uid: -voltage(network_key(uid)) for uid, r in earth.networks.items() if r}
        return ZoneSolution({node: voltage(('r', node))}, {node: voltages},
                            {node: transfer} if transfer is not None else {}, {node: networks})


def soil_currents(voltages, earth):
    """``{uid: A}``: current into the soil of each earth network with a
    resistance, from their ``voltages`` ``{uid: V}``: U/R, and R^-1*U for the
    networks that are coupled through the soil (ADR 0081)"""
    results = {uid: voltage/earth.networks[uid] for uid, voltage in voltages.items()}
    for coupling in earth.couplings:
        u = np.array([voltages[uid] for uid in coupling.networks], dtype=complex)
        currents = np.linalg.solve(np.array(coupling.r, dtype=float), u)
        # A network that nothing feeds has no current, except for rounding
        currents[np.abs(currents) < 1e-9*np.abs(currents).max(initial=0)] = 0
        results.update(zip(coupling.networks, currents.tolist()))
    return results


def earth_current(node, currents, earth):
    """Current into the soil (A) of the earth electrodes at a node of the zone,
    from the ``currents`` of the networks (:func:`soil_currents`): of those that
    its earth voltage is for (:func:`_observed_earths`). None if none of them is
    coupled through the soil: it is then the voltage of the node over its R."""
    body = {uid for gnode, uid in earth.body if gnode == node}
    neutral = {uid for gnode, uid in earth.neutral if gnode == node}
    if body & neutral:
        uids = body | neutral       # a bonded source has all of them on one point
    elif body and _parallel([earth.networks[uid] for uid in body]):
        uids = body                 # the electrode of the exposed parts
    else:
        uids = neutral              # a neutral earthed alone
    coupled = {uid for coupling in earth.couplings for uid in coupling.networks}
    if not uids & coupled:
        return None
    return sum(currents.get(uid, 0j) for uid in uids)


def _observed_earths(electrodes, sources, unbonded):
    """``{node: layer key}``: the layer node whose voltage gives the earth
    current at each node earthed through a resistance. A node with an
    electrode on the exposed parts reports that one; an unbonded neutral
    earth RB elsewhere reports the neutral."""
    observed = {node: ('r', node) for node, r_e in electrodes.items()
                if r_e and (node not in sources or node in unbonded)}
    for node, r_b in sources.items():
        if r_b and node not in observed:
            observed[node] = ('p', node) if node in unbonded else ('r', node)
    return observed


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

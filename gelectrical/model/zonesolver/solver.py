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

"""The equations of one zone: its conductors L1, L2, L3, N and PE, and the earth.

A zone is the part of the network between transformers. Each node of it is one
*point* for each conductor, and the lines and switching devices join the points
of their two ends. The package docstring explains the method. This module needs
only the nodes, the sections, the sources and the earth connections of a zone,
not the network."""

import logging
import math
from dataclasses import dataclass, field

import networkx as nx
import numpy as np
from networkx.utils import UnionFind

from ...core.equipment import BOND, CONDUCTORS, L1, N, OWN_NEUTRAL, PE, PEN_NEUTRAL, PHASES, ZERO, ZoneLoad

log = logging.getLogger(__name__)

# L2 and L3 against L1
_TURN = complex(-0.5, -math.sqrt(3)/2)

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
        """Coupled branches ``ends_u[k]-ends_w[k]``, one for each conductor k, with
        the impedance matrix ``z_matrix``"""
        self.add_admittances(ends_u, ends_w, np.linalg.inv(z_matrix))

    def add_admittances(self, ends_u, ends_w, y_matrix):
        """The same with the inverse of the impedance matrix"""
        for k1, (u1, w1) in enumerate(zip(ends_u, ends_w)):
            for k2, (u2, w2) in enumerate(zip(ends_u, ends_w)):
                y = y_matrix[k1, k2]
                self._add(u1, u2, y)
                self._add(u1, w2, -y)
                self._add(w1, u2, -y)
                self._add(w1, w2, y)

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

    Earth networks are points of the equations. Each one has a shunt
    1/R to remote earth (an ideal network, R = 0, is the 0 V reference
    itself) and is joined without impedance to the points connected to
    it: ``body`` joins the PE of a node, ``neutral`` the star point of a
    source node, which is on its N. A source whose neutral and body are
    on the same network is *bonded*: its N and PE are joined through the
    network.

    ``attached`` holds the nodes of other zones whose protective conductors are
    joined to this one, through shared earth networks (a substation earth RE
    that serves both sides of a transformer, ADR 0045) or an open switching
    device. Their phase conductors carry no current for a fault here, so they
    have only a PE and an N. ``sections`` are the lines and devices between
    them, and the open devices to the zone itself. ``body`` and ``neutral`` may
    hold attached nodes too.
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
    sections: tuple = ()               # (a, b, Section): lines and devices of attached zones
    links: tuple = ()                  # (uid, uid, Z): earth links between networks (phase 3c)
    couplings: tuple = ()              # SoilCoupling between networks that are not ideal


def network_key(uid):
    """Point of an earth network"""
    return ('earth', uid)


def zone_earth(nodes, electrodes, sources, unbonded=()):
    """:class:`ZoneEarth` from earths given per node, one network each: a
    short way to describe a simple zone.

    ``electrodes`` is ``{node: R}``: an electrode on the PE at the
    node. ``sources`` is ``{node: R}``: the neutral earth of an earthed
    source node; it is on the PE as well unless the node is in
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
        if node in earth.nodes:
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
    * ``transfer[F][k]``: voltage of the PE (V per A) at each attached
      node k, the voltage the fault passes on to other zones (ADR 0045).
      Empty without attached zones;
    * ``networks[F][uid]``: voltage to remote earth (V per A) of each earth
      network with a resistance. :func:`soil_currents` gives the current it
      leads into the soil, one value per network also where several networks
      meet at a node (the earthing design needs them all for the same fault,
      ADR 0080)."""
    dz: dict
    voltages: dict
    transfer: dict
    networks: dict = field(default_factory=dict)


@dataclass(frozen=True, kw_only=True)
class Load:
    """A load at a node between the conductors ``a`` and ``b``: phase and N, or two
    phases. ``s_va`` is its power (complex, VA) at the voltage ``u_v`` (V) between
    them. With ``constant_power`` it takes this power at any voltage, otherwise it
    is an impedance."""
    node: object
    a: str
    b: str
    s_va: complex
    u_v: float
    constant_power: bool = True


class ZoneModel:
    """One zone for one case (the largest or the smallest fault current).

    ``nodes``    : node ids of the zone
    ``sections`` : [(u, w, Section)] between them, for the case
    ``earth``    : :class:`ZoneEarth`, the earth networks of the zone and the
                   conductors of other zones joined to it (ADR 0045, 0047);
                   :func:`zone_earth` builds one from earths given per node
    ``phase_joins``: (a, b) pairs of nodes whose live conductors are one point
                   while their protective conductors are apart. The open-end fault
                   place uses it: the far end of a return conductor that is
                   connected at the source end only is a node of its own,
                   with the phase of the far node (ADR 0066)
    ``conductors``: the conductors that take part. The others carry no current
    ``sources``  : ``{node: [SourceData or None]}`` of the source nodes. None is an
                   ideal source, without impedance. By default there is an ideal
                   one at each node with an earthed star point
    ``feeder``   : :class:`SourceNetwork` of all the source nodes together, in place
                   of ``sources``. It holds what the sources have in common
    ``neutral_impedances``: ``{(node, earth network): Ohm}`` between a star point and
                   its network, where there is one. It needs a ``feeder``
    ``bonds``    : nodes where N and PE are joined, apart from the sources and the
                   ends of a PEN
    ``neutral_joins``: (a, b) pairs of nodes whose N is joined without impedance.
                   This is for the test whether a neutral without data has any
                   effect (:meth:`ZoneSet.uncertain_nodes`)

    A node of the zone has one point for each conductor, for example ('PE', node).
    An earth network is the point ('earth', uid). The star point of a source is on
    the N of its node, also where the N of the lines does not take part.

    Points are joined in two ways, and both are worked out here, once, for
    all the questions:

    * *Without impedance*, for example across a closed switch. Such points have
      the same voltage, so they are one in the equations. ``points`` is the
      union-find that gives this one for each point.
    * *By a conductor*, which has an impedance. All PE and N points joined in
      either way are one return part. ``earthed`` holds the return parts that
      reach an earth network. In the others an earth fault has no way back.

    A soil coupling between earth networks (ADR 0081) is in the equations only. It
    is no conductor, so it changes neither ``points`` nor ``parts``."""

    def __init__(self, nodes, sections, earth, phase_joins=(), conductors=CONDUCTORS, sources=None, bonds=(),
                 feeder=None, neutral_impedances=None, neutral_joins=()):
        self._inputs = dict(nodes=nodes, sections=sections, earth=earth, phase_joins=phase_joins, conductors=conductors,
                            sources=sources, bonds=bonds, feeder=feeder, neutral_impedances=neutral_impedances,
                            neutral_joins=neutral_joins)
        self.nodes = list(nodes)
        self.sections = sections
        self.earth = earth
        self.phase_joins = tuple(phase_joins)
        self.conductors = tuple(c for c in CONDUCTORS if c in conductors)
        self.feeder = feeder
        if feeder is not None:
            sources = {node: () for node in feeder.nodes}
        self.sources = {node: (None,) for node, _uid in earth.neutral} if sources is None else dict(sources)
        self.bonds = tuple(bonds)
        self.neutral_joins = tuple(neutral_joins)
        # Impedances between a star point and its earth network, as
        # [(node, uid, Ohm)]. Other neutrals are on their network directly
        self.neutral_links = [(node, uid, z) for (node, uid), z in (neutral_impedances or {}).items()
                              if z and feeder is not None and (node, uid) in earth.neutral]

        # Step 1: the conductors with an impedance, as [(u, w, Section,
        # conductors)]. Attached zones have no phases, so their lines have none
        own = [(u, w, sec, self.conductors) for u, w, sec in sections]
        attached = [(u, w, sec, tuple(c for c in self.conductors if c not in PHASES)) for u, w, sec in earth.sections]
        self.links = [(u, w, sec, tuple(c for c in sec.conductors if c in active)) for u, w, sec, active in own + attached]

        # Step 2: merge the points that are joined without impedance, earth
        # networks included
        self.points = self._join_points(own + attached)

        # Step 3: how the merged points are connected to earth: directly (ideal
        # networks) or through a resistance ({point: admittance in 1/Ohm}), and
        # the admittances between two of them through the soil [(a, b, 1/Ohm)]
        self.ground, self.shunts, self.mutual = self._earth_connections()

        # Step 4: the return parts that the PE and N conductors and the earth
        # links join, and those of them that reach an earth network
        self.parts = UnionFind([self.points[(PE, node)] for node in self.nodes])
        self._join_parts(self.parts, (N, PE))
        self.earthed = {self.parts[rep] for rep in self.ground | set(self.shunts)}

    def changed(self, **inputs):
        """The same zone with other ``inputs``, named as for the class"""
        return ZoneModel(**{**self._inputs, **inputs})

    def _join_points(self, sections):
        """Merge the points that are joined without impedance: those of a closed
        switch, the PE of an open one (and its N, unless the device switches the
        neutral), the PE ends of a PHASE line, N and PE at both ends of a PEN and
        at the ``bonds``, each earth network with what is connected to it (which
        joins N to PE at a bonded source), and the phases of an ideal source with
        its star point"""
        earth = self.earth
        phases = [c for c in self.conductors if c in PHASES]
        points = UnionFind([(c, node) for node in self.nodes for c in self.conductors])
        for node in earth.attached:
            for c in self.conductors:
                if c not in PHASES:
                    points[(c, node)]
        for u, w, sec, active in sections:
            for c in sec.joined:
                if c in active:
                    points.union((c, u), (c, w))
            if sec.neutral == PEN_NEUTRAL and N in active:
                points.union((N, u), (PE, u))
                points.union((N, w), (PE, w))
        for uid in earth.networks:
            points[network_key(uid)]
        for node, uid in earth.body:
            points.union((PE, node), network_key(uid))
        apart = {(node, uid) for node, uid, _z in self.neutral_links}
        for node, uid in earth.neutral:
            if (node, uid) not in apart:
                points.union((N, node), network_key(uid))
        for node in self.bonds:
            points.union((N, node), (PE, node))
        if N in self.conductors:
            for a, b in self.neutral_joins:
                points.union((N, a), (N, b))
        for node, sources in self.sources.items():
            if None in sources:
                for c in phases:
                    points.union((c, node), (N, node))
        for a, b in self.phase_joins:
            for c in self.conductors:
                if c != PE:
                    points.union((c, a), (c, b))
        return points

    def _join_parts(self, parts, conductors):
        """Join, in the union-find ``parts`` of merged points, the two ends of each
        of the ``conductors`` with an impedance, and of each earth link"""
        points = self.points
        for u, w, _sec, active in self.links:
            for c in active:
                if c in conductors:
                    parts.union(points[(c, u)], points[(c, w)])
        for a, b, _z in self._earth_branches():
            parts.union(a, b)

    def _earth_branches(self):
        """``[(point, point, Ohm)]``: the earth links between networks, and the
        impedances between a star point and its network"""
        points = self.points
        return ([(points[network_key(a)], points[network_key(b)], z) for a, b, z in self.earth.links]
                + [(points[(N, node)], points[network_key(uid)], z) for node, uid, z in self.neutral_links])

    def _earth_connections(self):
        """``(ground, shunts, mutual)``: points joined straight to earth
        (ideal networks), ``{point: admittance to earth}`` and ``[(point,
        point, admittance)]`` of the networks coupled through the soil"""
        ground = set()
        shunts = {}
        mutual = []
        coupled = {uid for coupling in self.earth.couplings for uid in coupling.networks}
        for uid, r in self.earth.networks.items():
            rep = self.points[network_key(uid)]
            if not r:
                ground.add(rep)
            elif uid not in coupled:
                shunts[rep] = shunts.get(rep, 0) + 1/r
        # Coupled networks: I = Y*U with Y = R^-1 (ADR 0081). Two of them that are
        # joined by a conductor without impedance have one voltage, so all four of
        # their terms add up at one node.
        for coupling in self.earth.couplings:
            reps = [self.points[network_key(uid)] for uid in coupling.networks]
            y = np.linalg.inv(np.array(coupling.r, dtype=float))
            for i, a in enumerate(reps):
                for j, b in enumerate(reps):
                    if a == b:
                        shunts[a] = shunts.get(a, 0) + y[i, j]
                    else:
                        mutual.append((a, b, y[i, j]))
        return ground, shunts, mutual

    # Equations

    def _all_points(self, conductors):
        """The merged points of ``conductors`` and of the earth networks. They come
        in the order of their first key, so that the equations are the same
        whichever member represents a group."""
        points = self.points
        keys = [(c, node) for node in self.nodes for c in self.conductors if c in conductors]
        keys += [(c, node) for node in self.earth.attached for c in self.conductors if c in conductors and c not in PHASES]
        if set(PHASES) & set(conductors):
            keys += [(N, node) for node in self.sources]
        keys += [network_key(uid) for uid in self.earth.networks]
        return list(dict.fromkeys(points[key] for key in keys))

    def _equations(self, unknown, conductors):
        """Nodal equations of the points ``unknown`` with the lines (only their
        ``conductors``), the sources, the earth links and the earth networks. All
        other points are at 0 V. None if the impedances of a line or source cannot
        be inverted."""
        points = self.points
        equations = _NodalEquations(unknown)
        try:
            for u, w, sec, active in self.links:
                active = [c for c in active if c in conductors]
                ends_u, ends_w = ([points[(c, node)] for c in active] for node in (u, w))
                if ends_u != ends_w:
                    equations.add_coupled(ends_u, ends_w, sec.matrix(active))
            phases = [c for c in active_phases(self.conductors) if c in conductors]
            for nodes, y1, _y0, y0_star in self._source_admittances():
                if phases:
                    equations.add_admittances([points[(N, node)] for node in nodes for _c in phases],
                                              [points[(c, node)] for node in nodes for c in phases],
                                              phase_matrix(y1, y0_star, phases))
        except np.linalg.LinAlgError:
            return None
        for a, b, z in self._earth_branches():
            if a != b:
                equations.add_branch(a, b, z)
        for rep, g in self.shunts.items():
            equations.add_shunt(rep, g)
        for a, b, y in self.mutual:
            equations.add_mutual(a, b, y)
        return equations

    def _impedance_sources(self):
        """``(node, SourceData)`` of the sources that are not ideal"""
        return [(node, source) for node, sources in self.sources.items() for source in sources if source is not None]

    def _source_admittances(self):
        """``[(nodes, y1, y0, y0_star)]`` of the sources that are not ideal, with
        matrices between the nodes as in :class:`SourceNetwork`"""
        blocks = []
        for node, source in self._impedance_sources():
            y1, y0 = (np.linalg.inv(np.array([[z]], dtype=complex)) for z in (source.z1, source.z0))
            blocks.append(((node,), y1, y0, y0))
        if self.feeder is not None:
            blocks.append((self.feeder.nodes, self.feeder.y1, self.feeder.y0, self.feeder.y0_star))
        return blocks

    def neutral_takes_part(self):
        """True if the neutral is joined to the PE or to an earth network at more than
        one place, so that it takes a share of an earth fault current"""
        points = self.points
        if N not in self.conductors:
            return False
        # Step 1: the places where a neutral meets a PE or an earth network
        earthed = {points[(PE, node)] for node in [*self.nodes, *self.earth.attached]}
        earthed |= {points[network_key(uid)] for uid in self.earth.networks}
        earthed |= {points[(N, node)] for node, _uid, _z in self.neutral_links}
        # Step 2: two of them that a neutral conductor joins
        neutrals = UnionFind()
        for u, w, _sec, active in self.links:
            if N in active:
                neutrals.union(points[(N, u)], points[(N, w)])
        found = [neutrals[rep] for rep in earthed if rep in neutrals.parents]
        if len(found) > len(set(found)):
            return True
        # Step 3: the PE ends of a line without conductor data (PHASE) are one point
        # here, so its two places look like one. Count the places as nodes: those
        # that a switching device joins are one place
        places = UnionFind(self.nodes)
        for u, w, sec in self.sections:
            if sec.kind in (ZERO, BOND):
                places.union(u, w)
        joined = UnionFind(places[node] for node in self.nodes)
        for u, w, sec in self.sections:
            if sec.neutral == OWN_NEUTRAL and sec.kind not in (ZERO, BOND):
                joined.union(places[u], places[w])
        bonded = {places[node] for node in self.nodes if points[(N, node)] in earthed}
        return len(bonded) > len({joined[place] for place in bonded})

    def _islands(self, loads=(), conductors=CONDUCTORS):
        """Union-find of the merged points that ``conductors``, sources, earth links and
        ``loads`` join. No current flows from one island to another, except
        through the earth."""
        points = self.points
        islands = UnionFind(self._all_points(conductors))
        self._join_parts(islands, conductors)
        for node in [*(node for node, _source in self._impedance_sources()), *(self.feeder.nodes if self.feeder else ())]:
            for c in active_phases(self.conductors):
                if c in conductors:
                    islands.union(points[(c, node)], points[(N, node)])
        for load in loads:
            islands.union(points[(load.a, load.node)], points[(load.b, load.node)])
        return islands

    def _reached(self, conductors):
        """Function that tells if a fault somewhere in the zone, with a current in
        ``conductors`` only, can give a point a voltage: a conductor or the soil
        joins it to the zone"""
        points = self.points
        islands = self._islands(conductors=conductors)
        for a, b, _y in self.mutual:
            islands.union(a, b)
        start = {islands[points[(c, node)]] for node in self.nodes for c in self.conductors if c in conductors}
        return lambda key: islands[points[key]] in start

    def _floating_ties(self, islands):
        """One point of each island that reaches no earth network, the one nearest
        to a source and there the N or PE first. Tying it to earth makes the
        equations solvable. It changes no current, as a single tie carries none,
        and sets only from where the voltages of that island count."""
        ties = set()
        earthed = {islands[rep] for rep in self.ground | set(self.shunts)}
        hops = _hops(self.nodes, self.sections, self.sources)
        nodes = sorted([*self.nodes, *self.earth.attached], key=lambda n: (hops.get(n, math.inf), str(n)))
        for node in nodes:
            for c in (PE, N, *PHASES):
                rep = self.points[(c, node)] if (c, node) in self.points.parents else None
                if rep in islands.parents and islands[rep] not in earthed:
                    ties.add(rep)
                    earthed.add(islands[rep])
        return ties

    # Nodes without an earth return path

    def no_return_nodes(self):
        """Nodes with *no earth return path* (ADR 0043 decision 6).

        The return part of a node is the set of PE points joined by return
        conductors (COUPLED and PHASE sections), switching devices (ZERO, and
        BOND for open ones) and the conductors attached through ``earth``
        (a :class:`ZoneEarth`). A part that reaches no earth network cannot
        return earth-fault current. A bonded source counts, as its neutral
        network is on its PE; an unbonded neutral earth is reached
        only through the earth. Returns the set of such nodes."""
        return {node for node in self.nodes if self.parts[self.points[(PE, node)]] not in self.earthed}

    # Faults between two conductors

    def faults(self, a, b, nodes=None, through_ties=False):
        """:class:`ZoneFaults` between the conductors ``a`` and ``b``, one at each of
        the ``nodes`` (default: all of the zone), each for a fault current of 1 A
        that leaves ``a`` and enters ``b``. The voltages of the sources are 0, so
        the result is the share of the fault alone. None if the equations cannot
        be solved.

        A node where the current has no way back has no loop. With
        ``through_ties`` it gets one all the same, as if its island had an ideal
        earth at the point of :meth:`_floating_ties`."""
        nodes = self.nodes if nodes is None else list(nodes)
        points = self.points
        # Step 1: a fault has a loop where both conductors are in one island, or
        # both islands reach the earth
        islands = self._islands()
        earthed = {islands[rep] for rep in self.ground | set(self.shunts)}

        def has_loop(node):
            pair = [islands[points[(c, node)]] for c in (a, b)]
            return through_ties or pair[0] == pair[1] or earthed.issuperset(pair)

        ground = self.ground | self._floating_ties(islands)

        # Step 2: solve all faults together. The signs give the loop impedance
        # as V(a) - V(b)
        equations = self._equations([rep for rep in self._all_points(CONDUCTORS) if rep not in ground], CONDUCTORS)
        if equations is None:
            return None
        injections = []
        for node in nodes:
            pa, pb = points[(a, node)], points[(b, node)]
            injections.append([(pa, 1), (pb, -1)] if pa != pb and has_loop(node) else [])
        x = equations.solve(injections)
        if x is None:
            return None
        return ZoneFaults(self, equations, x, a, b, {node: col for col, node in enumerate(nodes)},
                          {node for node in nodes if has_loop(node)})

    # Loop impedance corrections

    def solve(self):
        """Loop impedance corrections of the zone for the line to earth fault.

        Returns a :class:`ZoneSolution`, or None if the zone has no earthed
        source or the network cannot be solved."""
        nodes, earth = self.nodes, self.earth
        loops = self._loops()
        if loops is None:
            return None
        faults, reference = loops

        # Step 3: correction = actual loop - pandapower's loop
        dz = {node: complex(faults.loop(node) - reference[node]) for node in nodes}

        # Step 4: voltage at each earthed node, for the earth current split
        observed = _observed_earths(*node_earths(earth))
        voltages = {node: {k: faults.voltage(node, key) for k, key in sorted(observed.items(), key=lambda item: str(item[0]))}
                    for node in nodes}

        # Step 5: PE voltage at every attached node (the voltage an
        # HV earth fault passes on to the LV exposed parts). A zone that only a
        # neutral earth joins (TT) passes nothing on to its exposed parts
        reached = self._reached(CONDUCTORS)
        transfer = {}
        if earth.attached:
            attached = [k for k in sorted(earth.attached, key=str) if reached((PE, k))]
            transfer = {node: {k: faults.voltage(node, (PE, k)) for k in attached} for node in nodes}

        # Step 6: voltage of every earth network
        uids = [uid for uid, r in earth.networks.items() if r and reached(network_key(uid))]
        networks = {node: {uid: faults.voltage(node, network_key(uid)) for uid in uids} for node in nodes}
        return ZoneSolution(dz, voltages, transfer, networks)

    def neutral_corrections(self):
        """``{node: Ohm}``: loop of the fault between phase and neutral minus
        pandapower's loop of the line to earth fault, so that one run of pandapower
        serves both. Only the nodes that a neutral reaches are in it. None if the
        equations cannot be solved."""
        faults, reference = self.faults(L1, N), self._reference_loops(self.sources)
        if faults is None or reference is None:
            return None
        return {node: complex(faults.loop(node) - reference[node]) for node in self.nodes if faults.loop(node) is not None}

    def _loops(self):
        """Steps 1 and 2 of :meth:`solve`: ``(faults, {node: pandapower's loop})``, or
        None if the zone has no earthed source or a network cannot be solved"""
        _electrodes, sources, _unbonded = node_earths(self.earth)
        if not sources:
            return None

        # Step 1: actual network, unit fault current at each node. A phase that
        # no earthed source feeds has no fault loop to correct
        points, islands = self.points, self._islands()
        earthed = {islands[rep] for rep in self.ground | set(self.shunts)}
        if any(islands[points[(L1, node)]] not in earthed for node in self.nodes):
            return None
        # (The PE of a node without an earth return path is taken as earthed. No
        # result uses its value: :meth:`no_return_nodes` names these nodes)
        faults = self.faults(L1, PE, through_ties=True)
        if faults is None:
            return None

        # Step 2: pandapower's network
        reference = self._reference_loops(sources)
        return None if reference is None else (faults, reference)

    def open_end_correction(self, end, source_end):
        """Correction of the open-end fault place (ADR 0066 section 2b).

        ``end`` is the open end of a return conductor connected at
        ``source_end`` only: a node of its own, whose phase is that of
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
        faults, reference = loops
        return complex(faults.loop(end) - reference[source_end])

    def _reference_loops(self, sources):
        """``{node: (2*Z1 + Z0)/3}``: the fault loops as pandapower works them out, or
        None if they cannot be solved.

        pandapower solves one network for the positive and one for the zero
        sequence. Each line has its Z1 and the Z0 of its fault loop there, closed
        switches are merged and open ones left out. The sources are those of the
        actual network, with the impedances of their neutral points in Z0. An ideal
        source at one of the nodes ``sources`` is the 0 V reference."""
        nodes, sections = self.nodes, self.sections
        merged = UnionFind(nodes)
        for u, w, sec in sections:
            if sec.kind == ZERO:
                merged.union(u, w)
        # pandapower has no open end: there the line reaches the far node
        for a, b in self.phase_joins:
            merged.union(a, b)
        ground = {merged[node] for node in sources if None in self.sources.get(node, ())}
        unknown = [rep for rep in dict.fromkeys(merged[node] for node in nodes) if rep not in ground]
        voltages = []
        for sequence in (1, 0):
            equations = _NodalEquations(unknown)
            for u, w, sec in sections:
                a, b = merged[u], merged[w]
                if sec.conductors and a != b:
                    equations.add_branch(a, b, sec.z_1 if sequence else sec.z_0)
            try:
                for ends, y1, y0, _y0_star in self._source_admittances():
                    equations.add_admittances([None]*len(ends), [merged[node] for node in ends], y1 if sequence else y0)
            except np.linalg.LinAlgError:
                return None
            x = equations.solve([[(merged[node], 1)] for node in nodes])
            if x is None:
                return None
            voltages.append([equations.voltage(x, col, merged[node]) for col, node in enumerate(nodes)])
        return {node: (2*z1 + z0)/3 for node, z1, z0 in zip(nodes, *voltages)}

    # Impedance of the protective conductors to earth

    def _return_equations(self):
        """``(unknown, equations)``: the nodal equations of the PE and N conductors
        alone, with no current in the phase conductors.

        Ideal earths are the 0 V reference. A part that reaches no earth network
        carries no current; one point of it is tied to earth so that the equations
        can be solved. ``unknown`` lists the merged points that have an
        equation, in a fixed order (:meth:`_all_points`)."""
        reference = self.ground | self._floating_ties(self._islands(conductors=(N, PE)))
        unknown = [rep for rep in self._all_points((N, PE)) if rep not in reference]
        return unknown, self._equations(unknown, (N, PE))

    def return_impedances(self):
        """``{node: |Z|}``: impedance from the PE of each node to
        remote earth through the return conductors, or None where the return part
        of the node has no earth.

        With no current in the phase conductors, the self impedance Z_ss of a
        return conductor (with its earth return terms) is all that matters. A
        source neutral earthed apart from the exposed parts (TT, IT) is joined
        to the N only, so it is not part of the result."""
        # Step 1: the equations of the return conductors, one current per point
        points, ground = self.points, self.ground
        unknown, equations = self._return_equations()
        x = equations.solve([[(rep, 1)] for rep in unknown]) if equations is not None else None

        # Step 2: the driving point impedance of each node
        impedance = {rep: 0.0 for rep in ground}
        if x is None:
            log.warning('zonesolver - return_impedances - return layer of nodes %s not solved', sorted(self.nodes)[:5])
        else:
            for col, rep in enumerate(unknown):
                if self.parts[rep] in self.earthed:
                    impedance[rep] = float(abs(equations.voltage(x, col, rep)))
        return {node: impedance.get(points[(PE, node)]) for node in self.nodes}

    # Fault into the protective conductor at a node (grid fault place, ADR 0066)

    def return_layer_fault(self, node):
        """A fault that drives its current straight into the PE at
        ``node`` and back through remote earth, with no current in the phase
        conductors of the zone.

        This is the *grid fault place* of ADR 0066: the grid bus stands for the
        utility substation, and the grid's own data (Z1, Z0) already holds the
        network behind it with its neutral. So only the return conductors are
        solved: those leaving the node, the earth networks and
        the conductors attached to the zone.

        Returns a :class:`ZoneSolution` for this one node, or None if the
        return part of the node has no earth or the equations cannot be
        solved. ``dz[node]`` is the impedance Z_RE from the PE of the node
        to remote earth (the loop correction; the zero-sequence one is
        3*Z_RE), ``voltages[node]`` the voltage of each earthed node and
        ``transfer[node]`` that of each attached node, per ampere."""
        points, earth = self.points, self.earth
        source = points[(PE, node)]
        if self.parts[source] not in self.earthed:
            return None

        # Step 1: a unit current into the PE at the node. An ideal
        # earth there takes it all at 0 V.
        _unknown, equations = self._return_equations()
        if equations is None:
            return None
        x = equations.solve([[]] if source in self.ground else [[(source, 1)]])
        if x is None:
            return None

        def voltage(key):
            return complex(equations.voltage(x, 0, points[key]))

        # Step 2: the voltages for the earth current split and for the other
        # zones, as in solve()
        observed = _observed_earths(*node_earths(earth))
        voltages = {k: voltage(key) for k, key in sorted(observed.items(), key=lambda item: str(item[0]))}
        # The node itself always reports, also on an ideal earth (0 V): its
        # earth current is then the whole fault current (ADR 0060)
        voltages.setdefault(node, voltage((PE, node)))
        # The current is put in at the PE here and drawn from it in
        # solve(): the sign is turned, so that both have the same direction
        reached = self._reached((N, PE))
        transfer = ({k: -voltage((PE, k)) for k in sorted(earth.attached, key=str) if reached((PE, k))}
                    if earth.attached else None)
        networks = {uid: -voltage(network_key(uid)) for uid, r in earth.networks.items() if r and reached(network_key(uid))}
        return ZoneSolution({node: voltage((PE, node))}, {node: voltages},
                            {node: transfer} if transfer is not None else {}, {node: networks})

    # Load flow

    def load_flow(self, loads, tolerance_v=1e-6, max_passes=100):
        """:class:`ZoneState` with the voltages of the sources and the ``loads``
        (:class:`Load`), or None if it does not converge or cannot be solved. An
        ideal source has no voltage of its own, so every source needs its
        :class:`SourceData`.

        A load of constant power is its impedance at rated voltage, and a current
        that makes up the difference to its power. That current follows the
        voltage from pass to pass, and the equations stay the same."""
        if any(source is None for sources in self.sources.values() for source in sources):
            raise ValueError('A load flow needs the voltage and impedances of each source')
        points = self.points
        ground = self.ground | self._floating_ties(self._islands(loads))
        equations = self._equations([rep for rep in self._all_points(CONDUCTORS) if rep not in ground], CONDUCTORS)
        if equations is None:
            return None
        ends = [(points[(load.a, load.node)], points[(load.b, load.node)]) for load in loads]
        y_loads = [(load.s_va/load.u_v**2).conjugate() for load in loads]
        for (a, b), y in zip(ends, y_loads):
            if y:
                equations.add_branch(a, b, 1/y)

        # The voltage of a source as a current into its phases, Y*E
        fixed = []
        phases = active_phases(self.conductors)
        for node, source in self._impedance_sources():
            currents = np.linalg.solve(source_matrix(source, phases), source_voltages(source, phases))
            fixed += [(points[(c, node)], i) for c, i in zip(phases, currents)]
            fixed.append((points[(N, node)], -currents.sum()))

        # Repeat until no voltage changes any more
        before, extra = None, []
        for _ in range(max_passes):
            x = equations.solve([fixed + extra])
            if x is None:
                return None
            if before is not None and (not x.size or np.abs(x - before).max() <= tolerance_v):
                return ZoneState(self, equations, x, 0)
            before, extra = x, []
            for load, (a, b), y in zip(loads, ends, y_loads):
                u = equations.voltage(x, 0, a) - equations.voltage(x, 0, b)
                if load.constant_power and load.s_va:
                    if not u:
                        return None
                    i = y*u - (load.s_va/u).conjugate()
                    extra += [(a, i), (b, -i)]
        return None


def active_phases(conductors):
    """The phases among ``conductors``"""
    return [c for c in conductors if c in PHASES]


def phase_matrix(z1, z0, phases):
    """Impedance matrix (Ohm) of ``phases`` at each of several nodes, from the matrices
    ``z1`` and ``z0`` between the nodes: (Z0 + 2*Z1)/3 for a phase with itself,
    (Z0 - Z1)/3 for two different phases. The same holds for admittances."""
    own, between = (z0 + 2*z1)/3, (z0 - z1)/3
    same = np.eye(len(phases))
    return np.kron(own, same) + np.kron(between, 1 - same)


def source_matrix(source, phases):
    """Impedance matrix (Ohm) of ``phases`` of a :class:`SourceData`, between its
    star point and its terminals"""
    return phase_matrix(np.array([[source.z1]], dtype=complex), np.array([[source.z0]], dtype=complex), phases)


def source_voltages(source, phases):
    """Voltage (V) from the star point of a :class:`SourceData` to each of ``phases``"""
    return np.array([source.e_v*_TURN**PHASES.index(c) for c in phases], dtype=complex)


@dataclass
class ZoneState:
    """The voltages and currents of a zone, from one solution of its equations"""
    model: ZoneModel
    equations: _NodalEquations
    x: np.ndarray
    column: int
    with_sources: bool = True  # False: the voltages of the sources are 0

    def voltage(self, conductor, node):
        """Voltage to remote earth (V) of a conductor at a node"""
        return complex(self.equations.voltage(self.x, self.column, self.model.points[(conductor, node)]))

    def line_currents(self, index):
        """``{conductor: A}`` of the section ``index`` of the zone, from its first to
        its second end. Empty for a switching device, which has no impedance."""
        u, w, sec, active = self.model.links[index]
        if not active:
            return {}
        drop = np.array([self.voltage(c, u) - self.voltage(c, w) for c in active])
        return dict(zip(active, np.linalg.solve(sec.matrix(active), drop).tolist()))

    def source_currents(self, node, index=0):
        """``{phase: A}`` that the source ``index`` of a node feeds into the zone"""
        source, phases = self.model.sources[node][index], active_phases(self.model.conductors)
        drop = np.array([self.voltage(N, node) - self.voltage(c, node) for c in phases])
        if self.with_sources:
            drop = drop + source_voltages(source, phases)
        return dict(zip(phases, np.linalg.solve(source_matrix(source, phases), drop).tolist()))

    def zone_load(self, node, index=0):
        """:class:`ZoneLoad`: what the zone takes from the source ``index`` of a
        node, at its terminals (phase to star point)"""
        currents = self.source_currents(node, index)
        power = [(self.voltage(c, node) - self.voltage(N, node))*currents[c].conjugate()/1e6 if c in currents else 0j
                 for c in PHASES]
        return ZoneLoad(p_mw=tuple(s.real for s in power), q_mvar=tuple(s.imag for s in power))

    def soil_currents(self):
        """``{uid: A}`` into the soil of each earth network with a resistance"""
        points = self.model.points
        voltages = {uid: complex(self.equations.voltage(self.x, self.column, points[network_key(uid)]))
                    for uid, r in self.model.earth.networks.items() if r}
        return soil_currents(voltages, self.model.earth)


@dataclass
class ZoneFaults:
    """The faults of :meth:`ZoneModel.faults`: one between the conductors ``a`` and
    ``b`` at each node, for a fault current of 1 A"""
    model: ZoneModel
    equations: _NodalEquations
    x: np.ndarray
    a: str
    b: str
    columns: dict
    with_loop: set

    def voltage(self, node, point):
        """Voltage (V per A) of a point for the fault at ``node``"""
        return complex(self.equations.voltage(self.x, self.columns[node], self.model.points[point]))

    def loop(self, node):
        """Impedance (Ohm) of the fault loop at ``node``, None if there is no loop"""
        if node not in self.with_loop:
            return None
        points = self.model.points
        if points[(self.a, node)] == points[(self.b, node)]:
            return 0j
        return self.voltage(node, (self.a, node)) - self.voltage(node, (self.b, node))

    def state(self, node):
        """:class:`ZoneState` of the fault at ``node``. Its currents are those of a
        current of 1 A that is put in at ``a``, so they flow the other way than
        in the fault."""
        return ZoneState(self.model, self.equations, self.x, self.columns[node], with_sources=False)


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
    the voltage of the node is for (:func:`_observed_earths`)"""
    electrodes, sources, unbonded = node_earths(earth)
    conductor = _observed_earths(electrodes, sources, unbonded).get(node, (None,))[0]
    # The networks on that conductor; a bonded source has its neutral on the PE too
    connections = (earth.body if conductor == PE else ()) + (
        earth.neutral if conductor == N or node not in unbonded else ())
    return sum(currents.get(uid, 0j) for uid in {uid for gnode, uid in connections if gnode == node})


def _observed_earths(electrodes, sources, unbonded):
    """``{node: point}``: the point whose voltage gives the earth
    current at each node earthed through a resistance. A node with an
    electrode on the exposed parts reports that one; an unbonded neutral
    earth RB elsewhere reports the neutral."""
    observed = {node: (PE, node) for node, r_e in electrodes.items()
                if r_e and (node not in sources or node in unbonded)}
    for node, r_b in sources.items():
        if r_b and node not in observed:
            observed[node] = (N, node) if node in unbonded else (PE, node)
    return observed


def _hops(nodes, branches, sources):
    """Number of sections from the nearest source, per node"""
    graph = nx.Graph()
    graph.add_nodes_from(nodes)
    graph.add_edges_from((u, w) for u, w, _sec in branches)
    if not set(sources) & set(graph):
        return {}
    return nx.multi_source_dijkstra_path_length(graph, set(sources) & set(graph))


def _parallel(values):
    """Resistances ``values`` in parallel (Ohm); 0 if any is 0 (an ideal
    earth). ``values`` must not be empty."""
    if 0 in values:
        return 0
    return 1/sum(1/v for v in values)

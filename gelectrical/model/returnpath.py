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
   - ZERO: a closed switching device. It joins both layers of its two ends.
   - BOND: an open switching device (or the unselected way of a
     changeover). Its phases are open but the protective conductor runs
     through, so it joins the return layers of its ends only (ADR 0048).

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

Zones that share an earth network, or are joined by an open switching
device, are solved together: the zone being solved gets the return layers
of the others attached (:class:`ZoneEarth`). A zone without supply beyond
an open device is attached this way: it carries earth current only.
A transformer's substation earth RE serves both of its sides this way: the
LV PEN and electrodes are in parallel with RE for an HV fault, and the
voltage they receive is the fault voltage of rule E-15 (ADR 0045).
"""

import logging
import math
from dataclasses import dataclass, field, replace

import networkx as nx
import numpy as np
from networkx.utils import UnionFind

from ..core import constants
from .earthnetworks import BODY, NEUTRAL, build_earth_model

log = logging.getLogger(__name__)

# Return path basis recorded per node
BASIS_MODEL = 'Return path model'
BASIS_NO_RETURN = 'No earth return path'  # ADR 0043 decision 6
BASIS_ISOLATED = 'Isolated neutral'        # no earthed source in the zone
BASIS_ESTIMATE = 'Estimate 3·RA (return path not solved)'  # model could not be solved
BASIS_GRID = 'Grid neutral earth'          # fault at a supply grid's own node (ADR 0060)

# Section kinds (see the module docstring)
COUPLED = 'coupled'   # metallic return with conductor data
PHASE = 'phase'       # metallic return without data: loop Z_m, return ends joined
EARTH = 'earth'       # no metallic return: loop with earth return
ZERO = 'zero'         # closed switching device: both layers joined
BOND = 'bond'         # open switching device: return layers joined, phases open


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
BOND_SECTION = Section(BOND)


def section_from_loop(z_m_per_km, r_ph_per_km, s_ph_mm2, d_cs_mm, length_km, parallel, f_hz, rho_ohm_m):
    """COUPLED section of a line from its metallic fault loop.

    ``z_m_per_km`` is the loop pandapower uses (phase + return). Z_cc and Z_cs
    follow from the phase resistance and the phase to return distance, and
    Z_ss is chosen so that Z_cc - 2*Z_cs + Z_ss = Z_m. That way the model
    gives pandapower's loop back when there are no electrodes. Parallel
    circuits divide the impedances; the line adds the coupling between
    them through the earth (:func:`with_parallel_mutual`)."""
    r_e = earth_resistance_per_km(f_hz)
    depth = earth_return_depth(rho_ohm_m, f_hz)
    r_c = max(math.sqrt(max(s_ph_mm2, 0)/math.pi), 0.5)/1000
    d_cs = max(d_cs_mm, 0.5)/1000
    z_cc = complex(r_ph_per_km + r_e, reactance_per_km(f_hz, depth, 0.7788*r_c))
    z_cs = complex(r_e, reactance_per_km(f_hz, depth, d_cs))
    z_ss = z_m_per_km - z_cc + 2*z_cs
    scale = length_km/max(parallel, 1)
    return Section(COUPLED, z_cc*scale, z_ss*scale, z_cs*scale)


def earth_coupling_per_km(f_hz, rho_ohm_m, d_mm):
    """Mutual impedance per km between a conductor and a return conductor at
    distance ``d_mm``, both with earth return: Re + j*omega*mu_0/(2*pi)*ln(De/d)"""
    depth = earth_return_depth(rho_ohm_m, f_hz)
    return complex(earth_resistance_per_km(f_hz), reactance_per_km(f_hz, depth, max(d_mm, 0.5)/1000))


def parallel_mutual_per_km(f_hz, rho_ohm_m, parallel, spacing_m):
    """Earth coupling Z_m (Ohm/km) between the circuits of a line with
    ``parallel`` circuits side by side in a row, ``spacing_m`` apart
    (backlog C30). 0 for one circuit or when the spacing is not given.

    The circuits share one earth path, so each is coupled to the others
    through the earth: Z_m = Re + j*omega*mu_0/(2*pi)*ln(De/d) (Carson,
    IEC 60909-3), with d the geometric mean distance between the circuits
    (s for two, 1.26*s for three in a row). Within the distance between
    circuits the phase and the return conductor of a circuit are at about
    the same place, so one Z_m serves all four mutual terms."""
    if parallel <= 1 or spacing_m <= 0:
        return 0j
    gaps = [j - i for i in range(parallel) for j in range(i + 1, parallel)]
    gmd = spacing_m*math.exp(sum(math.log(g) for g in gaps)/len(gaps))
    return earth_coupling_per_km(f_hz, rho_ohm_m, gmd*1000)


def with_parallel_mutual(section, z_mutual, parallel):
    """``section`` (n circuits together) with the coupling between the
    circuits added: (n-1)/n * Z_m to Z_cc, Z_cs and Z_ss, ``z_mutual`` the
    Z_m of the whole length (Ohm). The metallic loop
    Z_cc - 2*Z_cs + Z_ss does not change; only the shared earth path does."""
    if not z_mutual or parallel <= 1 or section.kind != COUPLED:
        return section
    z = z_mutual*(parallel - 1)/parallel
    return Section(COUPLED, section.z_cc + z, section.z_ss + z, section.z_cs + z)


def section_from_split(z_ph_per_km, z_pe_per_km, d_mm, length_km, f_hz, rho_ohm_m):
    """COUPLED section of a line whose data give the phase and the return
    conductor impedances separately (bus trunking, ADR 0047 section 2d).

    ``z_ph_per_km`` and ``z_pe_per_km`` are the published phase and PE
    impedances: each is a conductor's own impedance less its coupling with
    the other. Adding the earth coupling Z_cs to both keeps the metallic loop
    Z_cc - 2*Z_cs + Z_ss = z_ph + z_pe, the published loop."""
    z_cs = earth_coupling_per_km(f_hz, rho_ohm_m, d_mm)
    return Section(COUPLED, (z_cs + z_ph_per_km)*length_km, (z_cs + z_pe_per_km)*length_km, z_cs*length_km)


def line_section(element, f_hz, rho_ohm_m, case):
    """Return path section of a two-node element in its closed position:
    lines describe their own, everything else (switching devices) joins
    both layers"""
    if element.code in constants.LINE_ELEMENT_CODES and hasattr(element, 'return_path_section'):
        return element.return_path_section(f_hz, rho_ohm_m, case)
    return ZERO_SECTION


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


def _zone_sections(network, zone, f_hz, rho_ohm_m, case):
    """``[(u, w, Section)]`` of the branches of ``zone``, with the open
    switching devices inside it as BOND sections"""
    sections = [(u, w, line_section(network.base_elements[ekey], f_hz, rho_ohm_m, case))
                for u, w, ekey in zone.branches]
    return sections + [(u, w, BOND_SECTION) for u, w, _ekey in zone.inner_bonds()]


# Earth networks of the analysis (ADR 0047)

def analysis_earth_model(network, default_system='TN-S'):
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
    joined by earth links count as one here (:meth:`EarthModel.link_groups`)."""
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
    result = {}
    for i in range(len(zones)):
        result.setdefault(groups[i], []).append(i)
    return {i: members for members in result.values() for i in members}


def zone_earth_of(network, model, zones, index, groups, f_hz, rho_ohm_m, case):
    """:class:`ZoneEarth` of zone ``zones[index]``: its own earth networks,
    and the return layers of the zones that share a network or an open
    switching device with it (``groups`` of :func:`zone_groups`).

    In an attached zone only the return layer counts: the exposed-parts
    connections, and the neutrals of bonded source nodes (whose phase and
    return nodes are joined). A grid's connections are left out there
    (C20)."""
    zone = zones[index]
    zone_nodes = frozenset(zone.nodes)
    body, neutral = _own_connections(model, zone)
    members = [i for i in groups.get(index, [index]) if i != index]
    attached = _attached_layers(network, model, zones, members, zone, body, f_hz, rho_ohm_m, case)
    keep, branches, joins, attached_body = attached
    body = body + attached_body
    # Networks reached through earth links, also those without a connection
    # here (phase 3c)
    uids = model.linked_networks({uid for _node, uid in body + neutral})
    links = tuple((link.a, link.b, link.z) for link in model.links if link.a in uids and link.b in uids)
    return ZoneEarth(zone_nodes, {uid: model.resistance(uid) for uid in sorted(uids)}, tuple(body), tuple(neutral),
                     keep, branches, joins, links)


def _attached_layers(network, model, zones, members, zone, zone_body, f_hz, rho_ohm_m, case):
    """``(nodes, branches, joins, body)`` of the return layers of the zones
    ``members`` that reach ``zone`` (see :func:`zone_earth_of`). ``joins``
    may hold a node of ``zone``: an open switching device between it and
    an attached zone."""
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
        for u, w, sec in _zone_sections(network, zones[i], f_hz, rho_ohm_m, case):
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
            parts.union(node, _network_key(uid))
    for link in model.links:
        if not (model.networks[link.a].ideal or model.networks[link.b].ideal):
            parts.union(_network_key(link.a), _network_key(link.b))
    roots = {parts[node] for node in zone_nodes if node in parts.parents}
    keep = frozenset(node for node in member_nodes if node in parts.parents and parts[node] in roots)
    if not keep:
        return empty
    reached = keep | zone_nodes
    return (keep, tuple(b for b in branches if b[0] in keep and b[1] in keep),
            tuple(j for j in joins if j[0] in reached and j[1] in reached),
            [(node, uid) for node, uid in body if node in keep])


# Line to earth fault corrections

def _correction(dz_max=0j, dz_min=0j, basis=None, split=None, earth=None, no_return=False, transfer=None):
    """One node entry of :func:`lg_corrections`"""
    return {'max': dz_max, 'min': dz_min, 'basis': basis, 'split': split, 'earth': earth or {},
            'no_return': no_return, 'transfer': transfer or {}}


def _simple_correction(r_a, basis=None):
    """3*RA (RA of :func:`electrode_resistances`, None: no earth): used
    for nodes the return path model does not cover (no voltage, no source
    in the zone) and, with ``basis`` :data:`BASIS_ESTIMATE`, where it
    cannot be solved"""
    r_a = r_a or 0
    return _correction(complex(3*r_a, 0), complex(3*r_a, 0), basis)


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
      isolated neutral, :data:`BASIS_ESTIMATE` where the model could not
      be solved and 3*RA is used instead (shown with the result, so that
      the estimate is not taken for a solved value).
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
    # A fault at a supply grid's own node returns through the grid's neutral
    # earth, whatever earthing system the grid sets downstream (ADR 0060)
    results.update(grid_node_corrections(network, model, known_nodes))
    return results


def grid_node_corrections(network, model, nodes):
    """Corrections of the faults at the nodes of supply grids (ADR 0060).

    The grid bus stands for the utility substation: the HV frame and the
    source neutral share one earth there (IEC 61936-1). An earth fault at
    the bus therefore returns through that earth RE, whatever earthing
    system the grid sets for the network downstream (the system, TT for
    example, applies downstream only). The fault loop is the grid's own
    zero-sequence impedance plus 3*RE, and all of the fault current flows
    into RE (reduction factor 1).

    RE is the grid's neutral earth (its ``neutral_network``), in parallel
    with the busbar electrodes at the node, which are on the same common
    earth. Nodes also fed by a transformer or generator, and grids with an
    isolated neutral, are left to the return path model.

    ``model`` is the :func:`analysis_earth_model`; ``nodes`` the nodes with
    a known voltage. Returns ``{gnode: correction}``."""
    in_service = network.in_service_keys()
    # Step 1: the source windings at each node, and the grid neutral earths
    # (an isolated neutral has no connection, so it is left out here)
    feeders, grid_earths = {}, {}
    for gnode, ekey, _suffix in network.source_windings():
        if ekey not in in_service or gnode not in nodes:
            continue
        element = network.base_elements[ekey]
        feeders.setdefault(gnode, []).append(element.code)
        if element.code != 'element_grid':
            continue
        for c in model.at_node(gnode, NEUTRAL):
            if c.ekey == ekey:
                grid_earths.setdefault(gnode, []).append(model.resistance(c.network))
    results = {}
    for gnode, earths in grid_earths.items():
        if any(code != 'element_grid' for code in feeders[gnode]):
            continue
        # Step 2: the common earth: grid neutral earths and busbar electrodes
        # (the grid's own connections are local, the busbar ones are not)
        values = earths + [model.resistance(c.network) for c in model.at_node(gnode, BODY) if not c.local]
        r_e = _parallel(values)
        # Step 3: dz0 = 3*RE; per unit of fault current RE rises by RE
        dz = complex(3*r_e, 0)
        results[gnode] = _correction(dz, dz, BASIS_GRID, split={gnode: complex(r_e, 0)}, earth={gnode: r_e})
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

    # Step 3: nodes whose return part reaches no earth network, in the
    # zone or through the attached return layers (an unbonded neutral earth
    # is reached only through the earth)
    no_return = no_return_nodes(zone.nodes, branches_max, earth_max)
    results = {g: _no_return_correction() for g in no_return}

    # Step 4: no electrode in the zone and ideal sources: the metallic return
    # alone, no correction. Electrodes of zones attached through a shared
    # network meet this zone at its own (ideal) earth and change nothing;
    # those beyond an open switching device do (ADR 0048).
    beyond_open_device = zone.bonds and any(node in earth_max.attached for node, _uid in earth_max.body)
    if not zone_electrodes and not any(sources.values()) and not beyond_open_device:
        results.update({g: _correction() for g in zone.nodes if g not in no_return})
        return results

    # Step 5: solve the maximum case (with the earth current split) and the
    # minimum case, with the return layers of the zones that share an earth
    # network or an open switching device attached
    solved_max = solve_zone(zone.nodes, branches_max, earth_max)
    solved_min = solve_zone(zone.nodes, _zone_sections(network, zone, f_hz, rho_ohm_m, 'min'), earth_for('min'))
    if solved_max is None or solved_min is None:
        log.warning('returnpath - lg_corrections - zone of nodes %s not solved', sorted(zone.nodes)[:5])
        results.update({g: _simple_correction(r_a.get(g), BASIS_ESTIMATE) for g in zone.nodes if g not in no_return})
        return results

    # Step 6: the nodes earthed through a resistance, for the earth current
    earth = {g: r for g, r in zone_electrodes.items() if r}
    earth.update({node: r for node, r in sources.items() if r and node not in earth})
    results.update({g: _correction(3*solved_max.dz[g], 3*solved_min.dz[g], BASIS_MODEL, solved_max.voltages[g],
                                   earth, transfer=solved_max.transfer.get(g))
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
                r_earth = entry['earth'][node]
                # An ideal earth (0 Ohm, a grid's neutral earth) takes all of
                # the fault current at its own node (ADR 0060)
                result['i_e_ka'] = abs(voltage)/r_earth*i_ka if r_earth else i_ka
            else:
                result['epr_received_v'] = max(result['epr_received_v'] or 0.0, epr)
    return results


def highest_epr(result):
    """The highest earth potential rise (V) in an entry of
    :func:`earth_potentials`: for a fault at the node or at another one"""
    return max(result['epr_v'] or 0.0, result['epr_received_v'] or 0.0)


# IT second fault (ADR 0039)

def metallic_groups(nodes, branches):
    """Union-find of the nodes joined by a metallic return (every section
    except EARTH)"""
    groups = UnionFind(nodes)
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
        results.update(return_impedances(zone.nodes, branches, earth))
    return results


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


def it_second_fault(network, node_vn_kv, f_hz, rho_ohm_m, it_nodes, default_system='TN-S'):
    """Return path of the IT second fault (ADR 0039 sections 1 and 3).

    Returns ``{gnode: {'dz0', 'interconnected', 'r_a'}}`` for the LV nodes of
    ``it_nodes`` in zones with a source:

    * ``dz0``: zero-sequence correction of the minimum case, taken with the
      IT sources of the zone solidly earthed (RB 0).
    * ``interconnected``: True if the node's return conductors reach a
      source without passing through earth (exposed parts interconnected).
    * ``r_a``: otherwise the exposed parts are earthed in a group, and this
      is its RA (:func:`electrode_resistances`; None: no earth).

    The earths are those of the line-to-earth fault (:func:`zone_earth_of`):
    an electrode shared by several boards counts once, and the return
    layers attached through shared networks or open switching devices
    count too (ADR 0048)."""
    lv_nodes = {g for g, vn in node_vn_kv.items() if vn is not None and vn <= constants.LV_LIMIT_KV}
    model = analysis_earth_model(network, default_system)
    r_a_by_node = electrode_resistances(network, f_hz, rho_ohm_m, default_system, model)
    zones = earth_zones(network, set(network.global_nodes))
    groups = zone_groups(model, zones)
    results = {}
    for index, zone in enumerate(zones):
        targets = [g for g in zone.nodes if g in it_nodes and g in lv_nodes]
        if not targets or not zone.sources:
            continue

        # Step 1: solve the zone with its sources solidly earthed
        branches = _zone_sections(network, zone, f_hz, rho_ohm_m, 'min')
        earth = _solidly_earthed(zone_earth_of(network, model, zones, index, groups, f_hz, rho_ohm_m, 'min'),
                                 zone.sources)
        solved = solve_zone(zone.nodes, branches, earth)
        if solved is None:
            # No result rather than one without the electrodes
            log.warning('returnpath - it_second_fault - zone of nodes %s not solved', sorted(zone.nodes)[:5])
            continue

        # Step 2: group the nodes by metallic return; a group with a source
        # has its exposed parts interconnected, otherwise they are earthed
        # through the group's electrodes
        metallic = metallic_groups(zone.nodes, branches)
        source_roots = {metallic[node] for node in zone.sources}
        for g in targets:
            interconnected = metallic[g] in source_roots
            r_a = None if interconnected else r_a_by_node.get(g)
            results[g] = {'dz0': 3*solved.dz[g], 'interconnected': interconnected, 'r_a': r_a}
    return results


def _solidly_earthed(earth, source_nodes):
    """``earth`` with each source node solidly earthed and bonded: an ideal
    network on its neutral and its exposed parts, in place of its own
    neutral earth. The second fault of an IT system closes through the
    protective conductors, as a first fault would in TN (ADR 0039)."""
    networks = dict(earth.networks)
    neutral = [(node, uid) for node, uid in earth.neutral if node not in source_nodes]
    body = list(earth.body)
    for node in sorted(source_nodes, key=str):
        uid = f'IT:{node}'
        networks[uid] = 0
        neutral.append((node, uid))
        body.append((node, uid))
    return replace(earth, networks=networks, neutral=tuple(neutral), body=tuple(body))


# Earthing system worked out from the connections (ADR 0047 section 4)

WORKED_TN = 'TN'
WORKED_TT = 'TT'


def worked_out_systems(network, f_hz, rho_ohm_m, default_system='TN-S'):
    """``{gnode: 'TN' | 'TT'}``: the earthing system that the earth
    connections give at each node fed by an earthed source neutral.

    * TN: the exposed parts at the node are joined to a source neutral by
      protective conductors (lines and switching devices with a metallic
      return, open devices included, ADR 0048), or are on the same earth
      network as it. Where there is both such a path and a separate
      electrode, the metallic path decides.
    * TT: the exposed parts reach earth only through earth networks that no
      source neutral of the zone is on: through the ground.

    Nodes whose zone has no earthed source neutral (IT, or no source) and
    nodes whose exposed parts reach no earth at all are left out: rules
    E-20 and "No earth fault current here" cover them."""
    model = analysis_earth_model(network, default_system)
    zones = earth_zones(network, set(network.global_nodes))
    results = {}
    for zone in zones:
        # Step 1: the earthed source neutrals of the zone, by network
        neutrals = {('net', c.network) for c in model.connections
                    if c.kind == NEUTRAL and c.ekey in zone.sources.get(c.gnode, ())}
        if not neutrals:
            continue
        # Step 2: the return layer of the zone joined by metallic returns,
        # with each node's exposed parts joined to the networks they are on
        branches = _zone_sections(network, zone, f_hz, rho_ohm_m, 'max')
        groups = metallic_groups(zone.nodes, branches)
        nodes = set(zone.nodes)
        for c in model.connections:
            if c.kind == BODY and c.gnode in nodes:
                groups.union(c.gnode, ('net', c.network))
        # An earth link is a conductor too: it joins its networks metallically
        for link in model.links:
            groups.union(('net', link.a), ('net', link.b))
        tn = {groups[key] for key in neutrals if key in groups.parents}
        # Step 3: TN where the node's part holds a source neutral's network,
        # TT where it holds only other networks
        earthed = {}
        for key in list(groups.parents):
            if isinstance(key, tuple):
                earthed[groups[key]] = True
        for node in zone.nodes:
            root = groups[node]
            if root in tn:
                results[node] = WORKED_TN
            elif earthed.get(root):
                results[node] = WORKED_TT
    return results


# Supply grid drawn inside a substation (ADR 0047 section 10, C20)

TRANSFORMER_CODES = ('element_transformer', 'element_transformer3w')


def grids_inside_substations(network, f_hz, rho_ohm_m, default_system='TN-S'):
    """``{transformer ekey: [grid ekey]}``: the transformers whose HV
    terminal reaches the earthed neutral of a supply grid without any
    earth coupling.

    That happens when the grid is drawn at the HV terminal, or joined to it
    only by switching devices and lines without earth return data (PHASE).
    The grid's neutral then counts as earthed inside the substation: an HV
    earth fault there returns to it without crossing the ground, so the
    substation's earth potential rise comes out as 0. A real supply line
    (an overhead line or a cable with screen data) puts the grid's neutral
    earth at its far end, and the fault current shares the ground with it."""
    model = analysis_earth_model(network, default_system)
    in_service = network.in_service_keys()
    zones = earth_zones(network, set(network.global_nodes))
    zone_of = {node: zone for zone in zones for node in zone.nodes}

    # Step 1: the grids with an earthed neutral, by node
    grids = {}
    for c in model.connections:
        element = network.base_elements.get(c.ekey)
        if c.kind == NEUTRAL and element is not None and element.code == 'element_grid':
            grids.setdefault(c.gnode, set()).add(c.ekey)
    if not grids:
        return {}

    # Step 2: per zone, the nodes joined without earth coupling: closed and
    # open switching devices, and lines whose return has no earth coupling
    uncoupled = {}
    for zone in zones:
        if not any(node in grids for node in zone.nodes):
            continue
        groups = UnionFind(zone.nodes)
        for u, w, sec in _zone_sections(network, zone, f_hz, rho_ohm_m, 'max'):
            if sec.kind in (PHASE, ZERO, BOND):
                groups.union(u, w)
        uncoupled[id(zone)] = groups

    # Step 3: transformer HV terminals in the same uncoupled part as a grid
    results = {}
    for ekey in sorted(network.base_elements):
        element = network.base_elements[ekey]
        nodes = network.element_nodes(ekey)
        if element.code not in TRANSFORMER_CODES or ekey not in in_service or not nodes:
            continue
        hv = nodes[0]
        zone = zone_of.get(hv)
        groups = uncoupled.get(id(zone)) if zone is not None else None
        if groups is None:
            continue
        found = sorted({grid for node, keys in grids.items() if node in groups.parents
                        and groups[node] == groups[hv] for grid in keys})
        if found:
            results[ekey] = found
    return results

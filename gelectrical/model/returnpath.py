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

3. Earth electrodes RE (busbar ``r_grid``) connect the return layer to
   earth. A source joins its phase and return nodes and is earthed through
   its electrode RB (0: solidly earthed). A part of the return layer with no
   electrode at all is earthed directly at its node nearest to a source.
4. For a fault at node F, inject a unit current between the phase and return
   nodes of F. The voltage between them is the loop impedance seen from F.
5. Do the same on the simple network pandapower uses (every line as its
   fault loop Z_m, no electrodes). The difference of the two is the
   correction of the fault loop; the zero-sequence correction is three
   times that.

One matrix solve per zone handles all its fault nodes, so meshed networks
and parallel sources need nothing special.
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

# Sources with an earthed neutral that return earth-fault current
EARTHED_SOURCE_CODES = ('element_grid', 'element_generator')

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


def solve_zone(nodes, branches, electrodes, sources, split=False):
    """Loop impedance corrections of one zone.

    nodes      : node ids of the zone
    branches   : [(u, w, Section)]
    electrodes : {node: RE} earth electrodes of nodes that are not sources
    sources    : {node: RB} source nodes; RB 0 means solidly earthed
    split      : also return the return-layer voltages

    Returns ``{node: dz_loop}`` (Ohm), or None if the network cannot be
    solved. With ``split`` it returns ``(dz, voltages)``. ``voltages[F][k]``
    is the voltage to remote earth at each earthed node k (electrodes and
    sources with RB) for a unit fault current at node F. Scaled by the fault
    current this gives the earth current V/RE and the earth potential rise
    (ADR 0038 section 3)."""
    nodes = list(nodes)
    if not sources:
        return None

    # Step 1: merge the layer nodes that are joined without impedance
    layers = _join_layers(nodes, branches, sources)

    # Step 2: earth connections of the return layer (sources and electrodes)
    ground, shunts = _earth_connections(layers, electrodes, sources)

    # Step 3: earth any part of the return layer that has no earth yet
    _earth_floating_parts(nodes, branches, sources, layers, ground, shunts)

    # Step 4: actual network, unit fault current at each node
    actual, x = _solve_actual(nodes, branches, layers, ground, shunts)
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

    # Step 7: voltage at each earthed node, for the earth current split
    observed = sorted(set(electrodes) | {node for node, r_b in sources.items() if r_b}, key=str)
    voltages = {}
    for col, node in enumerate(nodes):
        voltages[node] = {k: complex(actual.voltage(x, col, layers.find(('r', k)))) for k in observed}
    return result, voltages


def _join_layers(nodes, branches, sources):
    """Merge layer nodes ``('p', node)`` and ``('r', node)`` that are joined
    without impedance: both layers across a switch, the return ends of a
    PHASE line, and phase to return at each source"""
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
        layers.union(('p', node), ('r', node))
    return layers


def _earth_connections(layers, electrodes, sources):
    """``(ground, shunts)``: return nodes joined straight to earth (solidly
    earthed sources) and ``{return node: admittance to earth}``"""
    ground = set()
    shunts = {}
    for node, r_b in sources.items():
        rep = layers.find(('r', node))
        if r_b:
            shunts[rep] = shunts.get(rep, 0) + 1/r_b
        else:
            ground.add(rep)
    for node, r_e in electrodes.items():
        if r_e and node not in sources:
            rep = layers.find(('r', node))
            shunts[rep] = shunts.get(rep, 0) + 1/r_e
    return ground, shunts


def _earth_floating_parts(nodes, branches, sources, layers, ground, shunts):
    """Earth each part of the return layer that has no earth connection.

    Parts are return nodes joined by COUPLED lines. A part with no
    electrode would float, so it is earthed directly at its node nearest to
    a source (an earth return with no electrode resistance). Adds to
    ``ground``."""
    parts = _UnionFind()
    for node in nodes:
        parts.find(layers.find(('r', node)))
    for u, w, sec in branches:
        if sec.kind == COUPLED:
            parts.union(layers.find(('r', u)), layers.find(('r', w)))
    earthed = {parts.find(rep) for rep in ground | set(shunts)}
    hops = _hops(nodes, branches, sources)
    for node in sorted(nodes, key=lambda n: (hops.get(n, math.inf), str(n))):
        rep = layers.find(('r', node))
        root = parts.find(rep)
        if root not in earthed:
            ground.add(rep)
            earthed.add(root)


def _solve_actual(nodes, branches, layers, ground, shunts):
    """Two-layer network with a unit current from the return to the phase
    node of each fault node. Returns ``(equations, solution)``."""
    # Every merged layer node gets an equation, except those tied to earth
    reps = sorted({layers.find(key) for node in nodes for key in (('p', node), ('r', node))}, key=str)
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
    sources: dict    # {gnode: [ekey]}: transformer LV terminals ([]) and
                     # earthed grids and generators


def earth_zones(network, zone_nodes):
    """Split ``zone_nodes`` into :class:`Zone` objects.

    The zones are those of :meth:`NetworkModel.zones` for the in-service
    network (they end at transformers), keeping only ``zone_nodes``.
    Transformer LV terminals are sources, as are earthed grids and
    generators. Like every topology query, this reads the network graph,
    which has one edge per node pair: parallel circuits use the line's
    ``parallel`` field."""
    graph = network.graph_with_status
    if graph is None:
        return []

    # Step 1: sources of the in-service network
    sources = {}
    for u, v, data in graph.edges(data=True):
        code, ekey = data.get('code'), data.get('key')
        gnodes = network.element_nodes(ekey)
        if code in constants.TRAFO_ELEMENT_CODES:
            for gnode in gnodes[1:]:
                if gnode in zone_nodes:
                    sources.setdefault(gnode, [])
        elif code in EARTHED_SOURCE_CODES and gnodes and gnodes[0] in zone_nodes:
            sources.setdefault(gnodes[0], []).append(ekey)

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


# Line to earth fault corrections

def _correction(dz_max=0j, dz_min=0j, basis=None, split=None, earth=None):
    """One node entry of :func:`lg_corrections`"""
    return {'max': dz_max, 'min': dz_min, 'basis': basis, 'split': split, 'earth': earth or {}}


def _simple_correction(r_a):
    """3*RA (RA of :func:`electrode_resistances`): used where the return
    path model cannot be solved"""
    return _correction(complex(3*r_a, 0), complex(3*r_a, 0))


def lg_corrections(network, node_vn_kv, f_hz, rho_ohm_m):
    """Zero-sequence corrections of the line-to-earth fault (ADR 0038).

    Returns ``{gnode: {'max', 'min', 'basis', 'split', 'earth'}}`` for every
    node in ``node_vn_kv``:

    * ``max``, ``min``: dz0 (complex, Ohm) to add to pandapower's
      zero-sequence impedance at the node.
    * ``basis``: :data:`BASIS_MODEL` if the return path model was used.
    * ``split``: return-layer voltages of the maximum case for a unit fault
      current at the node (see :func:`solve_zone`).
    * ``earth``: the electrode (or source RB) of each earthed node.

    A node without a voltage, or in a zone without a source or that cannot
    be solved, gets the simple 3*RA correction instead (RA of
    :func:`electrode_resistances`)."""
    known_nodes = {g for g, vn in node_vn_kv.items() if vn is not None}
    r_a = electrode_resistances(network, f_hz, rho_ohm_m)
    results = {g: _simple_correction(r_a.get(g, 0)) for g in node_vn_kv if g not in known_nodes}
    electrodes = network.node_electrodes()
    for zone in earth_zones(network, known_nodes):
        results.update(_zone_corrections(network, zone, electrodes, r_a, f_hz, rho_ohm_m))
    return results


def _zone_corrections(network, zone, electrodes, r_a, f_hz, rho_ohm_m):
    """:func:`lg_corrections` entries of the nodes of one zone"""
    # Step 1: without a source there is nothing to solve against
    if not zone.sources:
        return {g: _simple_correction(r_a.get(g, 0)) for g in zone.nodes}

    # Step 2: a source is earthed through the electrode at its node in
    # parallel with the RB of its grids and generators
    sources = {}
    for node, keys in zone.sources.items():
        r_b = [network.base_elements[k].fields['r_b']['value'] for k in keys
               if 'r_b' in network.base_elements[k].fields]
        sources[node] = _parallel([electrodes.get(node, 0)] + r_b)
    zone_electrodes = {g: electrodes[g] for g in zone.nodes if g in electrodes and g not in sources}

    # Step 3: no electrode anywhere: the metallic return alone, no correction
    if not zone_electrodes and not any(sources.values()):
        return {g: _correction() for g in zone.nodes}

    # Step 4: solve the maximum case (with the earth current split) and the
    # minimum case
    solved_max = solve_zone(zone.nodes, _zone_sections(network, zone, f_hz, rho_ohm_m, 'max'),
                            zone_electrodes, sources, split=True)
    solved_min = solve_zone(zone.nodes, _zone_sections(network, zone, f_hz, rho_ohm_m, 'min'),
                            zone_electrodes, sources)
    if solved_max is None or solved_min is None:
        log.warning('returnpath - lg_corrections - zone of nodes %s not solved', sorted(zone.nodes)[:5])
        return {g: _simple_correction(r_a.get(g, 0)) for g in zone.nodes}
    dz_max, voltages = solved_max

    # Step 5: the earthed nodes and their resistances, for the earth current
    earth = dict(zone_electrodes)
    earth.update({node: r_b for node, r_b in sources.items() if r_b})
    return {g: _correction(3*dz_max[g], 3*solved_min[g], BASIS_MODEL, voltages[g], earth)
            for g in zone.nodes}


def earth_potentials(corrections, fault_ka):
    """Earth current and earth potential rise (ADR 0038 sections 3 and 5).

    ``corrections`` is the result of :func:`lg_corrections` and ``fault_ka``
    maps a gnode to its maximum L-G fault current (kA). Returns
    ``{earthed gnode: {'epr_v', 'i_e_ka', 'epr_received_v'}}``: the EPR and
    earth current for a fault at the node, and the highest EPR the node sees
    from faults at other nodes."""
    results = {}
    for fault, entry in corrections.items():
        split = entry.get('split')
        i_ka = fault_ka.get(fault)
        if not split or not i_ka:
            continue
        for node, voltage in split.items():
            epr = abs(voltage)*i_ka*1000
            result = results.setdefault(node, {'epr_v': None, 'i_e_ka': None, 'epr_received_v': 0.0})
            if node == fault:
                result['epr_v'] = epr
                result['i_e_ka'] = abs(voltage)/entry['earth'][node]*i_ka
            else:
                result['epr_received_v'] = max(result['epr_received_v'], epr)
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


def electrode_resistances(network, f_hz, rho_ohm_m):
    """``{gnode: RA}``: earth electrode resistance seen from each node (Ohm).

    RA is the parallel resistance of all electrodes joined to the node by
    metallic return conductors (PE, PEN, armour, screens) in the
    in-service network; 0 if there is none. This is the electrode the
    exposed parts at the node are earthed through (IEC 60364-4-41 411.5).
    One definition for the TT touch voltage, the IT faults and the simple
    3*RA correction (ADR 0042)."""
    electrodes = network.node_electrodes()
    results = {}
    for zone in earth_zones(network, set(network.global_nodes)):
        groups = metallic_groups(zone.nodes, _zone_sections(network, zone, f_hz, rho_ohm_m, 'max'))
        by_group = {}
        for node in zone.nodes:
            if node in electrodes:
                by_group.setdefault(groups.find(node), []).append(electrodes[node])
        for node in zone.nodes:
            results[node] = _parallel(by_group.get(groups.find(node), []))
    return results


def it_second_fault(network, node_vn_kv, f_hz, rho_ohm_m, it_nodes):
    """Return path of the IT second fault (ADR 0039 sections 1 and 3).

    Returns ``{gnode: {'dz0', 'interconnected', 'r_a'}}`` for the LV nodes of
    ``it_nodes`` in zones with a source:

    * ``dz0``: zero-sequence correction of the minimum case, taken with the
      IT sources of the zone solidly earthed (RB 0).
    * ``interconnected``: True if the node's return conductors reach a
      source without passing through earth (exposed parts interconnected).
    * ``r_a``: otherwise the exposed parts are earthed in a group, and this
      is its RA (:func:`electrode_resistances`; None: no electrode)."""
    lv_nodes = {g for g, vn in node_vn_kv.items() if vn is not None and vn <= LV_LIMIT_KV}
    electrodes = network.node_electrodes()
    r_a_by_node = electrode_resistances(network, f_hz, rho_ohm_m)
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
            r_a = None if interconnected else (r_a_by_node.get(g) or None)
            results[g] = {'dz0': 3*solved[g] if solved else 0j, 'interconnected': interconnected, 'r_a': r_a}
    return results

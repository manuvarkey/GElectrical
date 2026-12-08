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

"""Earth-fault return path and earth electrodes (ADR 0038, LV step; IT
second fault, ADR 0039).

The fault current of a line-to-earth fault returns to its sources through
the metallic return conductors of the lines (PE, PEN, armour, external CPE)
and through earth between the earth electrodes.

Each zone (the nodes connected by lines and switching devices, bounded
by transformers; LV and MV alike, ADR 0038 step 2) is solved as one
two-layer nodal network:

- a phase layer and a return layer, with voltages against remote earth;
- a line with a metallic return couples both layers through its 2x2
  impedance matrix [[Z_cc, Z_cs], [Z_cs, Z_ss]] (Carson earth terms);
- a line without a metallic return is a phase branch Z_cc (its loop with
  earth return); its current returns through earth;
- a line with a metallic return but no conductor data is a phase branch of
  its fault loop Z_m with the return nodes of both ends joined;
- switching devices join both layers of their ends;
- earth electrodes RE (busbar ``r_grid``) are shunts from the return layer
  to earth; a source (transformer LV terminal, earthed grid or generator)
  joins its phase and return nodes (ideal source) and is earthed through
  its electrode RB (0: solidly earthed);
- a part of the return layer with no electrode is earthed without
  resistance at its node nearest to a source (earth return with no
  electrode resistance, as before).

For a fault at node F, a unit current between the phase and return nodes of
F gives the loop impedance of the network seen from F (sources shorted).
The same network without electrodes, with every line as its single fault
loop Z_m, gives the loop that pandapower uses. The difference is the
correction of the fault loop; the zero-sequence correction is three times
that. One factorisation per zone serves all its fault nodes; meshed
networks and parallel sources need no special treatment.

The engine data stays in Python; this module imports no GTK.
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

# Section kinds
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
    """One line or device of the return path, impedances in Ohm for the
    whole section (parallel circuits included)"""
    kind: str = ZERO
    z_cc: complex = 0j
    z_ss: complex = 0j
    z_cs: complex = 0j

    @property
    def metallic(self):
        return self.kind != EARTH

    @property
    def z_loop(self):
        """Fault loop that pandapower uses for the section"""
        if self.kind == COUPLED:
            return self.z_cc - 2*self.z_cs + self.z_ss
        return self.z_cc


ZERO_SECTION = Section(ZERO)


def section_from_loop(z_m_per_km, r_ph_per_km, s_ph_mm2, d_cs_mm, length_km, parallel, f_hz, rho_ohm_m):
    """Coupled section of a line from its metallic fault loop ``z_m_per_km``
    (phase + return, the loop pandapower uses), its phase resistance and the
    phase to return distance. Z_ss follows from Z_m = Z_cc - 2*Z_cs + Z_ss,
    so the model reproduces Z_m without electrodes. Parallel circuits divide
    the impedances (mutual coupling between them neglected)."""
    r_e = earth_resistance_per_km(f_hz)
    depth = earth_return_depth(rho_ohm_m, f_hz)
    r_c = max(math.sqrt(max(s_ph_mm2, 0)/math.pi), 0.5)/1000
    d_cs = max(d_cs_mm, 0.5)/1000
    z_cc = complex(r_ph_per_km + r_e, reactance_per_km(f_hz, depth, 0.7788*r_c))
    z_cs = complex(r_e, reactance_per_km(f_hz, depth, d_cs))
    z_ss = z_m_per_km - z_cc + 2*z_cs
    scale = length_km/max(parallel, 1)
    return Section(COUPLED, z_cc*scale, z_ss*scale, z_cs*scale)


class _Nodes:
    """Union-find of network nodes"""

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


def _parallel(values):
    values = [v for v in values if v]
    if not values:
        return 0
    return 1/sum(1/v for v in values)


def _solve(size, stamps, rhs_columns):
    """Solve Y x = b for all columns; None when singular"""
    y = np.zeros((size, size), dtype=complex)
    for i, j, value in stamps:
        y[i, j] += value
    b = np.zeros((size, len(rhs_columns)), dtype=complex)
    for col, entries in enumerate(rhs_columns):
        for i, value in entries:
            b[i, col] += value
    try:
        x = np.linalg.solve(y, b)
    except np.linalg.LinAlgError:
        return None
    if not np.all(np.isfinite(x)):
        return None
    return x


def solve_zone(nodes, branches, electrodes, sources, split=False):
    """Loop impedance corrections of one zone.

    nodes      : node ids of the zone
    branches   : (u, w, Section)
    electrodes : {node: RE} earth electrodes of nodes that are not sources
    sources    : {node: RB} source nodes, RB 0 = solidly earthed
    split      : also return the return-layer voltages

    Returns {node: dz_loop} (Ohm), or None when the network cannot be
    solved. With ``split``: (dz, voltages), voltages {fault node: {earthed
    node: V}}, the voltage against remote earth of each electrode (and of
    each source earthed through RB) for a unit fault current at the fault
    node (ADR 0038 §3: earth current V/RE, EPR |V|*I_k1)."""
    nodes = list(nodes)
    if not sources:
        return None
    uf = _Nodes()
    for node in nodes:
        uf.find(('p', node))
        uf.find(('r', node))
    for u, w, sec in branches:
        if sec.kind == ZERO:
            uf.union(('p', u), ('p', w))
            uf.union(('r', u), ('r', w))
        elif sec.kind == PHASE:
            uf.union(('r', u), ('r', w))
    for node in sources:
        uf.union(('p', node), ('r', node))

    # Earth connections of the return layer
    ground = set()
    shunt = {}
    for node, r_b in sources.items():
        rep = uf.find(('r', node))
        if r_b:
            shunt[rep] = shunt.get(rep, 0) + 1/r_b
        else:
            ground.add(rep)
    for node, r_e in electrodes.items():
        if r_e and node not in sources:
            rep = uf.find(('r', node))
            shunt[rep] = shunt.get(rep, 0) + 1/r_e

    # Return-layer islands (joined by coupled sections) without any earth
    # connection are earthed at their node nearest to a source
    island = _Nodes()
    for node in nodes:
        island.find(uf.find(('r', node)))
    for u, w, sec in branches:
        if sec.kind == COUPLED:
            island.union(uf.find(('r', u)), uf.find(('r', w)))
    earthed = {island.find(rep) for rep in ground | set(shunt)}
    hops = _hops(nodes, branches, sources)
    for node in sorted(nodes, key=lambda n: (hops.get(n, math.inf), str(n))):
        rep = uf.find(('r', node))
        root = island.find(rep)
        if root not in earthed:
            ground.add(rep)
            earthed.add(root)

    def stamp_network(index, branch_list, shunts):
        stamps = []

        def add(a, b, y):
            ia, ib = index.get(a), index.get(b)
            if ia is not None:
                stamps.append((ia, ia, y))
            if ib is not None:
                stamps.append((ib, ib, y))
            if ia is not None and ib is not None:
                stamps.append((ia, ib, -y))
                stamps.append((ib, ia, -y))

        for kind, a, b, z in branch_list:
            if kind == 'single':
                add(a, b, 1/z)
            else:  # coupled: a, b = (p, r) of both ends, z = 2x2 matrix
                yb = np.linalg.inv(z)
                ends = (a, b)
                for k1 in range(2):
                    for k2 in range(2):
                        for e1, sign1 in ((0, 1), (1, -1)):
                            for e2, sign2 in ((0, 1), (1, -1)):
                                i = index.get(ends[e1][k1])
                                j = index.get(ends[e2][k2])
                                if i is not None and j is not None:
                                    stamps.append((i, j, sign1*sign2*yb[k1, k2]))
        for rep, g in shunts.items():
            if rep in index:
                stamps.append((index[rep], index[rep], g))
        return stamps

    # Actual network
    reps = sorted({uf.find(key) for node in nodes for key in (('p', node), ('r', node))}, key=str)
    index = {rep: i for i, rep in enumerate(r for r in reps if r not in ground)}
    branch_list = []
    for u, w, sec in branches:
        pu, pw, ru, rw = (uf.find(('p', u)), uf.find(('p', w)), uf.find(('r', u)), uf.find(('r', w)))
        if sec.kind == COUPLED:
            branch_list.append(('coupled', (pu, ru), (pw, rw),
                                np.array([[sec.z_cc, sec.z_cs], [sec.z_cs, sec.z_ss]], dtype=complex)))
        elif sec.kind in (PHASE, EARTH):
            if pu != pw:
                branch_list.append(('single', pu, pw, sec.z_cc))
    columns = []
    for node in nodes:
        entries = []
        p, r = uf.find(('p', node)), uf.find(('r', node))
        if p != r:
            if p in index:
                entries.append((index[p], 1))
            if r in index:
                entries.append((index[r], -1))
        columns.append(entries)
    try:
        x = _solve(len(index), stamp_network(index, branch_list, shunt), columns) if index else np.zeros((0, len(nodes)))
    except np.linalg.LinAlgError:
        return None
    if x is None:
        return None

    # Reference network: single layer of fault loops, sources solidly earthed
    ref_uf = _Nodes()
    for node in nodes:
        ref_uf.find(node)
    for u, w, sec in branches:
        if sec.kind == ZERO:
            ref_uf.union(u, w)
    ref_ground = {ref_uf.find(node) for node in sources}
    ref_reps = sorted({ref_uf.find(node) for node in nodes} - ref_ground, key=str)
    ref_index = {rep: i for i, rep in enumerate(ref_reps)}
    ref_branches = [('single', ref_uf.find(u), ref_uf.find(w), sec.z_loop) for u, w, sec in branches
                    if sec.kind != ZERO and ref_uf.find(u) != ref_uf.find(w)]
    ref_columns = [[(ref_index[ref_uf.find(node)], 1)] if ref_uf.find(node) in ref_index else [] for node in nodes]
    x_ref = (_solve(len(ref_index), stamp_network(ref_index, ref_branches, {}), ref_columns)
             if ref_index else np.zeros((0, len(nodes))))
    if x_ref is None:
        return None

    result = {}
    for col, node in enumerate(nodes):
        p, r = uf.find(('p', node)), uf.find(('r', node))
        if p == r:
            z_actual = 0j
        else:
            z_actual = ((x[index[p], col] if p in index else 0) - (x[index[r], col] if r in index else 0))
        rep = ref_uf.find(node)
        z_ref = x_ref[ref_index[rep], col] if rep in ref_index else 0j
        result[node] = complex(z_actual - z_ref)
    if not split:
        return result
    observed = sorted(set(electrodes) | {node for node, r_b in sources.items() if r_b}, key=str)
    voltages = {}
    for col, node in enumerate(nodes):
        entry = {}
        for k in observed:
            rep = uf.find(('r', k))
            entry[k] = complex(x[index[rep], col]) if rep in index else 0j
        voltages[node] = entry
    return result, voltages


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


# Network

def _electrodes(network):
    """gnode -> electrode resistance of the busbars at the node (parallel)"""
    by_gnode = {}
    for ekey, element in network.base_elements.items():
        if element.code == 'element_busbar' and element.fields['r_grid']['value']:
            gnode = network.gnode_element_mapping_inverted[ekey][0]
            by_gnode.setdefault(gnode, []).append(element.fields['r_grid']['value'])
    return {gnode: _parallel(values) for gnode, values in by_gnode.items()}


def _in_service(element):
    fields = element.fields
    if 'in_service' in fields and not fields['in_service']['value']:
        return False
    if 'closed' in fields and not fields['closed']['value']:
        return False
    return True


def line_section(element, f_hz, rho_ohm_m, case):
    """Return-path section of a two-port element"""
    if element.code in constants.LINE_ELEMENT_CODES and hasattr(element, 'return_path_section'):
        return element.return_path_section(f_hz, rho_ohm_m, case)
    return ZERO_SECTION


def earth_zones(network, lv_nodes):
    """Zones of ``lv_nodes``: (nodes, branch keys [(u, w, ekey)], source nodes {node:
    [grid element keys]}). Transformers bound the zones; their LV terminals
    and earthed grids and generators are the sources."""
    uf = _Nodes()
    for node in lv_nodes:
        uf.find(node)
    branches = []
    sources = {}
    for ekey, element in network.base_elements.items():
        code = element.code
        if code in constants.NON_ELEMENT_CODES or code == 'element_busbar':
            continue
        gnodes = network.gnode_element_mapping_inverted.get(ekey, [])
        if not _in_service(element):
            continue
        if code in constants.TRAFO_ELEMENT_CODES:
            for i, gnode in enumerate(gnodes):
                if i > 0 and gnode in lv_nodes:
                    sources.setdefault(gnode, [])
            continue
        if code in constants.SUPPLY_ELEMENT_CODES:
            if code in EARTHED_SOURCE_CODES and gnodes and gnodes[0] in lv_nodes:
                sources.setdefault(gnodes[0], []).append(ekey)
            continue
        if len(gnodes) != 2 or gnodes[0] not in lv_nodes or gnodes[1] not in lv_nodes:
            continue
        branches.append((gnodes[0], gnodes[1], ekey))
        uf.union(gnodes[0], gnodes[1])
    zones = {}
    for node in lv_nodes:
        zones.setdefault(uf.find(node), ([], [], {}))[0].append(node)
    for u, w, ekey in branches:
        zones[uf.find(u)][1].append((u, w, ekey))
    for node, keys in sources.items():
        zones[uf.find(node)][2][node] = keys
    return list(zones.values())


def lg_corrections(network, node_vn_kv, f_hz, rho_ohm_m):
    """Zero-sequence corrections of the line-to-earth fault (ADR 0038).

    Returns {gnode: {'max': dz0, 'min': dz0, 'basis': str or None,
    'split': {earthed node: V} or None, 'earth': {earthed node: R}}} for
    every node in ``node_vn_kv``; dz0 (complex, Ohm) is added to
    pandapower's zero-sequence impedance at the node. Nodes of all voltages
    use the return-path model, zone by zone (zones end at transformers);
    ``split`` holds the return-layer voltages of the maximum case for a
    unit fault current at the node and ``earth`` the electrode (or source
    RB) of each earthed node. A zone without a source, or one that cannot
    be solved, keeps 3*RA of the nearest electrode (``gnode_res_mapping``)."""
    def legacy(gnode):
        r_series = network.gnode_res_mapping.get(gnode, 0) or 0
        return {'max': complex(3*r_series, 0), 'min': complex(3*r_series, 0), 'basis': None,
                'split': None, 'earth': {}}

    known_nodes = {g for g, vn in node_vn_kv.items() if vn is not None}
    results = {g: legacy(g) for g in node_vn_kv if g not in known_nodes}
    electrodes = _electrodes(network)
    for nodes, branch_keys, source_keys in earth_zones(network, known_nodes):
        if not source_keys:
            results.update({g: legacy(g) for g in nodes})
            continue
        sources = {}
        for node, keys in source_keys.items():
            r_b = [network.base_elements[k].fields['r_b']['value'] for k in keys
                   if 'r_b' in network.base_elements[k].fields]
            sources[node] = _parallel([electrodes.get(node, 0)] + r_b)
        zone_electrodes = {g: electrodes[g] for g in nodes if g in electrodes and g not in sources}
        if not zone_electrodes and not any(sources.values()):
            results.update({g: {'max': 0j, 'min': 0j, 'basis': None, 'split': None, 'earth': {}} for g in nodes})
            continue
        earth = dict(zone_electrodes)
        earth.update({node: r_b for node, r_b in sources.items() if r_b})
        solved = {}
        voltages = None
        for case in ('max', 'min'):
            branches = [(u, w, line_section(network.base_elements[k], f_hz, rho_ohm_m, case))
                        for u, w, k in branch_keys]
            solved[case] = solve_zone(nodes, branches, zone_electrodes, sources, split=case == 'max')
            if case == 'max' and solved[case] is not None:
                solved[case], voltages = solved[case]
        if solved['max'] is None or solved['min'] is None:
            log.warning('returnpath - lg_corrections - zone of nodes %s not solved', sorted(nodes)[:5])
            results.update({g: legacy(g) for g in nodes})
            continue
        for g in nodes:
            results[g] = {'max': 3*solved['max'][g], 'min': 3*solved['min'][g], 'basis': BASIS_MODEL,
                          'split': voltages[g], 'earth': earth}
    return results


def earth_potentials(corrections, fault_ka):
    """Earth current and earth potential rise (ADR 0038 §3 and §5).

    ``corrections``: result of :func:`lg_corrections`; ``fault_ka``: {gnode:
    L-G fault current (kA)}, the maximum case. Returns {earthed gnode:
    {'epr_v': EPR for a fault at the node, 'i_e_ka': its earth current,
    'epr_received_v': highest EPR from faults at other nodes}}."""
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
    except an earth return)"""
    groups = _Nodes()
    for node in nodes:
        groups.find(node)
    for u, w, sec in branches:
        if sec.metallic:
            groups.union(u, w)
    return groups


def it_second_fault(network, node_vn_kv, f_hz, rho_ohm_m, it_nodes):
    """Return path of the IT second fault (ADR 0039 sections 1 and 3).

    The loop impedance of a node is taken with the IT sources of its zone
    solidly earthed (RB 0): the return-path model gives the zero-sequence
    correction for the minimum case. A node whose return conductors reach a
    source without an earth return has its exposed parts interconnected;
    otherwise its exposed parts are earthed in a group, with RA the
    electrodes of that group in parallel (None: no electrode).

    Returns {gnode: {'dz0': complex, 'interconnected': bool, 'r_a': float
    or None}} for the LV nodes of ``it_nodes`` in zones with a source."""
    lv_nodes = {g for g, vn in node_vn_kv.items() if vn is not None and vn <= LV_LIMIT_KV}
    electrodes = _electrodes(network)
    results = {}
    for nodes, branch_keys, source_keys in earth_zones(network, lv_nodes):
        targets = [g for g in nodes if g in it_nodes]
        if not targets or not source_keys:
            continue
        branches = [(u, w, line_section(network.base_elements[k], f_hz, rho_ohm_m, 'min'))
                    for u, w, k in branch_keys]
        sources = {node: 0 for node in source_keys}
        zone_electrodes = {g: electrodes[g] for g in nodes if g in electrodes and g not in sources}
        solved = solve_zone(nodes, branches, zone_electrodes, sources) if zone_electrodes else None
        if zone_electrodes and solved is None:
            log.warning('returnpath - it_second_fault - zone of nodes %s not solved', sorted(nodes)[:5])
        groups = metallic_groups(nodes, branches)
        source_roots = {groups.find(node) for node in sources}
        for g in targets:
            root = groups.find(g)
            interconnected = root in source_roots
            r_a = None
            if not interconnected:
                r_a = _parallel([electrodes[n] for n in nodes if n in electrodes and groups.find(n) == root]) or None
            results[g] = {'dz0': 3*solved[g] if solved else 0j, 'interconnected': interconnected, 'r_a': r_a}
    return results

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

"""Earth-fault return path and earth electrodes (ADR 0038, LV step).

The fault current of a line-to-earth fault returns to its source through
the metallic return conductors of the lines (PE, PEN, armour, external CPE)
and through earth between the earth electrodes on the way. For one section
with phase current I, metallic return current I_s and earth current
I - I_s, the return conductor loop gives (ADR 0038 §2)::

    Z_ss*I_s - Z_cs*I = V_k - V_(k-1)

where V are the electrode potentials, Z_ss the metallic return loop with
earth return and Z_cs its mutual impedance with the phase conductor (both
with Carson earth terms). The sections of the radial path from the source
to the fault form a ladder (§3); :func:`solve_chain` solves it for I = 1
and returns the change of the fault-loop impedance against the loop that
pandapower uses (metallic return alone, or earth return without electrode
resistance where a section has no metallic return). The zero-sequence
correction is three times that change.

:func:`lg_corrections` walks the network from every LV node to its source
(transformer terminal or grid/generator) and applies the solve where the
path is radial. Meshed paths and parallel sources keep a simplified value
and are reported (ADR 0038 Consequences).

The engine data stays in Python; this module imports no GTK.
"""

import logging
import math
from dataclasses import dataclass

import numpy as np

from ..core import constants

log = logging.getLogger(__name__)

# Return path basis recorded per node
BASIS_LADDER = 'Return path model'
BASIS_MESHED_METALLIC = 'Meshed: metallic return, electrodes neglected'
BASIS_MESHED_SERIES = 'Meshed: nearest electrode RA in series (simplified)'

# Sources with an earthed neutral that return earth-fault current
EARTHED_SOURCE_CODES = ('element_grid', 'element_generator')

LV_LIMIT_KV = 1.0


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
    """One section of the return path, impedances in Ohm for the whole
    section. ``metallic`` False: no metallic return (earth only)."""
    metallic: bool = True
    z_ss: complex = 0j
    z_cs: complex = 0j


ZERO_SECTION = Section(True, 0j, 0j)
EARTH_SECTION = Section(False, 0j, 0j)


def section_from_loop(z_m_per_km, r_ph_per_km, s_ph_mm2, d_cs_mm, length_km, parallel, f_hz, rho_ohm_m):
    """Section of a line with a metallic return from its metallic fault loop
    ``z_m_per_km`` (phase + return, the loop pandapower uses), its phase
    resistance and the phase to return distance. Z_ss follows from
    Z_m = Z_cc - 2*Z_cs + Z_ss, so the solve reproduces Z_m without
    electrodes."""
    r_e = earth_resistance_per_km(f_hz)
    depth = earth_return_depth(rho_ohm_m, f_hz)
    r_c = max(math.sqrt(max(s_ph_mm2, 0)/math.pi), 0.5)/1000
    d_cs = max(d_cs_mm, 0.5)/1000
    z_cc = complex(r_ph_per_km + r_e, reactance_per_km(f_hz, depth, 0.7788*r_c))
    z_cs = complex(r_e, reactance_per_km(f_hz, depth, d_cs))
    z_ss = z_m_per_km - z_cc + 2*z_cs
    scale = length_km/max(parallel, 1)
    return Section(True, z_ss*scale, z_cs*scale)


def solve_chain(sections, electrodes, r_b):
    """Solve the return-path ladder for a fault current of 1 A.

    sections   : Section per section 1..n, source (node 0) to fault (node n)
    electrodes : electrode resistance RE of nodes 1..n (0 or None: none)
    r_b        : source electrode resistance RB (0: solidly earthed)

    Returns a dict with ``dz_loop`` (change of the fault-loop impedance
    against pandapower's loop, Ohm), ``i_s`` (metallic return currents per
    section), ``v`` (electrode potentials of nodes 0..n) and ``i_e`` (earth
    current per node), or None when the system cannot be solved.

    A part of the path between two sections without metallic return that
    has no electrode is taken as earthed without resistance at its fault
    side node (earth return with no electrode resistance, as before)."""
    n = len(sections)
    if n == 0:
        return {'dz_loop': 0j, 'i_s': [], 'v': [0j], 'i_e': [1+0j]}
    res = [r_b or 0] + [r or 0 for r in electrodes]
    # Islands: runs of nodes joined by metallic sections
    ideal = [False]*(n + 1)
    ideal[0] = not res[0]
    island = [0]
    for k in range(1, n + 1):
        if not sections[k - 1].metallic:
            island.append(k)
            continue
        island.append(island[-1])
    for start in sorted(set(island)):
        if start == 0:
            continue
        nodes = [j for j in range(n + 1) if island[j] == start]
        if not any(res[j] for j in nodes):
            ideal[max(nodes)] = True

    # Unknowns: I_s,1..I_s,n, V_0..V_n
    size = 2*n + 1
    a = np.zeros((size, size), dtype=complex)
    b = np.zeros(size, dtype=complex)

    def i_s(k):  # k = 1..n
        return k - 1

    def v(j):  # j = 0..n
        return n + j

    row = 0
    for k in range(1, n + 1):
        sec = sections[k - 1]
        if sec.metallic:
            a[row, v(k)] = 1
            a[row, v(k - 1)] = -1
            a[row, i_s(k)] = -sec.z_ss
            b[row] = -sec.z_cs
        else:
            a[row, i_s(k)] = 1
        row += 1
    for j in range(n + 1):
        if ideal[j]:
            a[row, v(j)] = 1
        else:
            g = 1/res[j] if res[j] else 0
            if j == 0:
                a[row, i_s(1)] = 1
                a[row, v(0)] = -g
                b[row] = 1
            elif j == n:
                a[row, i_s(n)] = 1
                a[row, v(n)] = g
                b[row] = 1
            else:
                a[row, i_s(j + 1)] = 1
                a[row, i_s(j)] = -1
                a[row, v(j)] = -g
        row += 1
    try:
        x = np.linalg.solve(a, b)
    except np.linalg.LinAlgError:
        return None
    if not np.all(np.isfinite(x)):
        return None
    currents = [x[i_s(k)] for k in range(1, n + 1)]
    volts = [x[v(j)] for j in range(n + 1)]
    u = volts[n] - volts[0]
    ref = 0j
    for k in range(1, n + 1):
        sec = sections[k - 1]
        if sec.metallic:
            u -= sec.z_cs*currents[k - 1]
            ref += sec.z_ss - 2*sec.z_cs
    # Earth current from each node into the ground (KCL residual)
    i_e = []
    for j in range(n + 1):
        inflow = (currents[j] if j < n else 1)
        outflow = (currents[j - 1] if j > 0 else 1)
        i_e.append(inflow - outflow)
    return {'dz_loop': u - ref, 'i_s': currents, 'v': volts, 'i_e': i_e}


# Network paths

def _parallel(values):
    values = [v for v in values if v]
    if not values:
        return 0
    return 1/sum(1/v for v in values)


def _electrodes(network):
    """gnode -> electrode resistance of the busbars at the node (parallel)"""
    by_gnode = {}
    for ekey, element in network.base_elements.items():
        if element.code == 'element_busbar' and element.fields['r_grid']['value']:
            gnode = network.gnode_element_mapping_inverted[ekey][0]
            by_gnode.setdefault(gnode, []).append(element.fields['r_grid']['value'])
    return {gnode: _parallel(values) for gnode, values in by_gnode.items()}


def source_paths(network, gnode):
    """Distinct return paths from ``gnode`` to its sources, each as
    (gnodes from the source node to the fault node, edge keys of the
    sections, source element keys). A path ends at the first transformer
    (its terminal on the fault side is the source node) or at an earthed
    grid or generator."""
    import networkx as nx  # lazy, as in NetworkModel
    graph = network.graph_with_status
    paths = {}
    if graph is None or gnode not in graph:
        return []
    for source in network.graph_source_nodes_with_status:
        if source not in graph:
            continue
        try:
            simple_paths = list(nx.all_simple_paths(graph, gnode, source))
        except nx.NodeNotFound:
            continue
        for path in simple_paths:
            nodes = [path[0]]
            edges = []
            sources = ()
            for u, w in zip(path[:-1], path[1:]):
                data = graph.get_edge_data(u, w)
                code = data['code']
                if code in constants.TRAFO_ELEMENT_CODES:
                    sources = ('trafo',)
                    break
                if w == source:
                    if code in EARTHED_SOURCE_CODES:
                        sources = (data['key'],)
                    break
                nodes.append(w)
                edges.append(data['key'])
            if not sources:
                continue
            signature = (tuple(nodes), tuple(edges))
            paths.setdefault(signature, set()).update(s for s in sources if s != 'trafo')
    return [(list(reversed(nodes)), list(reversed(edges)), sorted(srcs, key=str))
            for (nodes, edges), srcs in paths.items()]


def line_section(element, f_hz, rho_ohm_m, case):
    """Return-path section of a two-port element on the path"""
    if element.code in constants.LINE_ELEMENT_CODES and hasattr(element, 'return_path_section'):
        return element.return_path_section(f_hz, rho_ohm_m, case)
    return ZERO_SECTION


def lg_corrections(network, node_vn_kv, f_hz, rho_ohm_m):
    """Zero-sequence corrections of the line-to-earth fault (ADR 0038).

    Returns {gnode: {'max': dz0, 'min': dz0, 'basis': str or None,
    'meshed': bool}} for every node in ``node_vn_kv``; dz0 (complex, Ohm)
    is added to pandapower's zero-sequence impedance at the node. LV nodes
    use the return-path model; MV nodes keep 3*RA of the nearest
    electrode (``gnode_res_mapping``) until the MV step of ADR 0038."""
    electrodes = _electrodes(network)
    results = {}
    for gnode, vn_kv in node_vn_kv.items():
        r_series = network.gnode_res_mapping.get(gnode, 0) or 0
        legacy = {'max': complex(3*r_series, 0), 'min': complex(3*r_series, 0),
                  'basis': None, 'meshed': False}
        if vn_kv is None or vn_kv > LV_LIMIT_KV:
            results[gnode] = legacy
            continue
        paths = source_paths(network, gnode)
        if not paths:
            results[gnode] = legacy
            continue
        involved = set()
        for nodes, _, _ in paths:
            involved.update(nodes)
        grid_rb = {nodes[0]: _parallel([network.base_elements[s].fields['r_b']['value']
                                        for s in srcs if 'r_b' in network.base_elements[s].fields])
                   for nodes, _, srcs in paths}
        if not any(electrodes.get(node) for node in involved) and not any(grid_rb.values()):
            results[gnode] = {'max': 0j, 'min': 0j, 'basis': None, 'meshed': False}
            continue
        if len(paths) > 1:
            metallic = all(line_section(network.base_elements[e], f_hz, rho_ohm_m, 'max').metallic
                           for _, edges, _ in paths for e in edges)
            if metallic:
                results[gnode] = {'max': 0j, 'min': 0j, 'basis': BASIS_MESHED_METALLIC, 'meshed': True}
            else:
                results[gnode] = dict(legacy, basis=BASIS_MESHED_SERIES, meshed=True)
            continue
        ((nodes, edges, srcs),) = paths
        r_b = _parallel([electrodes.get(nodes[0], 0), grid_rb.get(nodes[0], 0)])
        entry = {'basis': BASIS_LADDER, 'meshed': False}
        for case in ('max', 'min'):
            sections = [line_section(network.base_elements[e], f_hz, rho_ohm_m, case) for e in edges]
            solved = solve_chain(sections, [electrodes.get(node, 0) for node in nodes[1:]], r_b)
            if solved is None:
                log.warning('returnpath - lg_corrections - return path of node %s not solved', gnode)
                entry = dict(legacy)
                break
            entry[case] = complex(3*solved['dz_loop'])
        results[gnode] = entry
    return results

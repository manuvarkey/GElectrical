#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
# earthing
#
#  Copyright 2026 Manu Varkey <manuvarkey@gmail.com>
#
#  This program is free software; you can redistribute it and/or modify
#  it under the terms of the GNU General Public License as published by
#  the Free Software Foundation; either version 3 of the License, or
#  (at your option) any later version.
#
#  This program is distributed in the hope that it will be useful,
#  but WITHOUT ANY WARRANTY; without even the implied warranty of
#  MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#  GNU General Public License for more details.
#
#  You should have received a copy of the GNU General Public License
#  along with this program; if not, write to the Free Software
#  Foundation, Inc., 51 Franklin Street, Fifth Floor, Boston,
#  MA 02110-1301, USA.
#

"""Earthing systems, disconnection time limits and IT first fault (ADR 0037).

Headless: works on a built :class:`NetworkModel` (``base_elements``,
``graph``, ``graph_with_status``, ``gnode_element_mapping_inverted``,
``gnode_res_mapping`` and the upstream/downstream queries).

* :class:`EarthingModel` resolves the earthing system of every node: a source
  (grid, generator, transformer winding) sets the system of its zone, a
  busbar override (TN-C-S, TT) sets it for the nodes downstream of it.
* :meth:`EarthingModel.disconnection_limit` gives the IEC 60364-4-41
  Table 41.1 limit of a line or load with its basis.
* :meth:`EarthingModel.it_first_fault` gives the IT first-fault current and
  touch voltage per busbar.
* :meth:`EarthingModel.second_fault_inputs` gives the IT nodes and their
  source data for the IT second fault (ADR 0039).
* :func:`earthing_rules_check` runs rules E-01 to E-13 (E-07 and E-09 are the
  existing disconnection rules of ``rulescheck`` with the per-circuit limit)
  E-14, E-15 (earth potential rise) and E-17, E-18 (IT second fault).
"""

import cmath
import logging
import math

from ..core import constants, standards
from ..core.fields import get_field_dict

log = logging.getLogger(__name__)

PROTECTIVE_DEVICE_CODES = ('element_circuitbreaker', 'element_fuse')
RCD_SUBTYPES = ('RCCB', 'RCBO')
PEN_SWITCHING_POLES = ('SPN', 'DP', 'TPN', 'FP')
PEN_MIN_MM2 = {'Copper': 10, 'Aluminium': 16}  # IEC 60364-5-54 543.4.1
FINAL_LIMIT_SOCKETS_A = 63  # IEC 60364-4-41 411.3.2.2
FINAL_LIMIT_FIXED_A = 32
ADDITIONAL_PROTECTION_LIMIT_A = 32  # IEC 60364-4-41 411.3.3
ADDITIONAL_PROTECTION_IDN_A = 0.03
LV_LIMIT_KV = 1.0  # IEC 60364: up to 1000 V AC
# Upper U0 limits of the Table 41.1 rows (nominal U0 = Un/sqrt(3)). U0 of the
# IEC 60038 voltages 120/208 and 400/690 V lies up to 0.4 % above the row
# limit, so 120 V and 400 V get a 1 % tolerance. The 230 V row ends at 253 V
# (230 V + 10 %, IEC 60038 supply tolerance): 240/415 V networks (India, UK)
# take the 230 V row of IEC 60364-4-41 / IS 732, and 277/480 V stays in the
# 400 V row (owner, 2026-12-08)
U0_BAND_LIMITS = (('120', 120*1.01), ('230', 253.0), ('400', 400*1.01))

# Rule captions (results of the rules check)
E01 = 'Earthing system override allowed below the upstream system (E-01)'
E02 = 'Sources of a zone have the same earthing system (E-02)'
E03 = 'TN-S zone fed by a single source at a time (E-03)'
E04 = 'TN-C: PEN conductor at least 10 sq.mm Cu / 16 sq.mm Al (E-04)'
E05 = 'TN-C: no switching device opens the PEN conductor (E-05)'
E06 = 'TN-C: no RCD in a TN-C system (E-06)'
E08 = 'TT: RA x IΔn ≤ UL for the RCD (E-08)'
E08_NV = 'TT: earth electrode resistance RA given for the RCD check (E-08)'
E10 = 'TT: load protected by an RCD (E-10)'
E11 = 'IT: RA x Id ≤ UL for the first fault (E-11)'
E11_NV = 'IT: first fault verifiable (capacitance, IMD or neutral impedance and RA given) (E-11)'
E12 = 'IT: insulation monitoring device provided (E-12)'
E13 = 'Socket outlet circuit up to 32 A protected by a 30 mA RCD (E-13)'
E14 = 'Earth potential rise of the earth grid within the permissible touch voltage (E-14)'
E15 = 'TN: fault voltage from the high voltage earth grid within the permissible limit (E-15)'
E17 = 'IT: second fault disconnected within the TN time, exposed parts interconnected (E-17)'
E18 = 'IT: RA x Ia ≤ UL, exposed parts earthed in groups (E-18)'
E18_NV = 'IT: earth electrode resistance RA given for exposed parts earthed in groups (E-18)'

FAIL = 'fail'
WARNING = 'warning'
PASS = 'pass'


def _value(element, code):
    """Value of field ``code``; None for element classes without it (lines
    without a CPE or neutral size, transformers without in_service)"""
    field = element.fields.get(code)
    return None if field is None else field['value']


class EarthingModel:
    """Earthing system of every node of a network (ADR 0037 section 2)"""

    def __init__(self, network, project_fields):
        """``project_fields``: all project settings pages. The *Earthing* page
        gives the default system, UL and the Table 41.1 times; *Rules Check*
        the maximum disconnection time of circuits above 1 kV"""
        self.network = network
        self.settings = {code: field['value'] for code, field in project_fields['Earthing'].items()}
        self.max_disc_time = project_fields['Rules Check']['max_disc_time']['value']
        self.default_system = self.settings['default_earthing_system']
        self.zones = []  # [{'nodes', 'anchors': [(node, ekey, system)], 'system', 'conflict'}]
        self.node_zone = dict()  # gnode -> zone index
        self.node_system = dict()  # gnode -> system (None: no source)
        self.node_origin = dict()  # gnode -> ekey that defines the system
        self.overrides = dict()  # busbar ekey -> {'gnode', 'system', 'parent', 'zone', 'downstream'}
        self.it_results = dict()  # busbar or source ekey -> IT first fault result
        self.second_fault = dict()  # gnode -> IT second fault result (ADR 0039)
        self.earth_potentials = dict()  # gnode -> earth current and EPR (ADR 0038)
        self._node_voltage = None  # gnode -> kV, set by update_results
        self.resolve()

    # Resolution

    def source_system(self, value):
        return self.default_system if value == constants.EARTHING_DEFAULT else value

    def anchors(self):
        """``[(node, ekey, system)]``: supply node of grids and generators,
        secondary winding node of transformers"""
        net = self.network
        anchors = []
        for ekey, element in sorted(net.base_elements.items()):
            gnodes = net.gnode_element_mapping_inverted.get(ekey, [])
            if element.code in ('element_grid', 'element_generator') and gnodes:
                for u, v, data in net.graph.edges(gnodes[0], data=True):
                    if data.get('key') == ekey:
                        node = v if u == gnodes[0] else u
                        anchors.append((node, ekey, self.source_system(element.fields['earthing_system']['value'])))
            elif element.code == 'element_transformer' and len(gnodes) == 2:
                anchors.append((gnodes[1], ekey, self.source_system(element.fields['earthing_system']['value'])))
            elif element.code == 'element_transformer3w' and len(gnodes) == 3:
                anchors.append((gnodes[1], ekey, self.source_system(element.fields['earthing_system_mv']['value'])))
                anchors.append((gnodes[2], ekey, self.source_system(element.fields['earthing_system_lv']['value'])))
        return anchors

    def zone_graph(self, graph):
        """``graph`` without transformer edges (zones end at transformers)"""
        zone_graph = graph.copy()
        zone_graph.add_nodes_from(self.network.global_nodes)
        trafo_edges = [(u, v) for u, v, data in zone_graph.edges(data=True)
                       if data.get('code') in constants.TRAFO_ELEMENT_CODES]
        zone_graph.remove_edges_from(trafo_edges)
        return zone_graph

    def resolve(self):
        import networkx as nx  # lazy: keeps networkx off the backend start path
        net = self.network
        if net.graph is None:
            return
        graph = self.zone_graph(net.graph)
        anchors = self.anchors()
        busbar_overrides = []
        for ekey, element in sorted(net.base_elements.items()):
            if element.code == 'element_busbar':
                value = element.fields['earthing_system']['value']
                gnodes = net.gnode_element_mapping_inverted.get(ekey, [])
                if value != constants.EARTHING_INHERIT and gnodes:
                    busbar_overrides.append((ekey, gnodes[0], value))

        for index, nodes in enumerate(sorted(nx.connected_components(graph), key=min)):
            zone_anchors = [anchor for anchor in anchors if anchor[0] in nodes]
            systems = sorted(set(anchor[2] for anchor in zone_anchors))
            system = zone_anchors[0][2] if zone_anchors else None
            origin = zone_anchors[0][1] if zone_anchors else None
            self.zones.append({'nodes': nodes, 'anchors': zone_anchors, 'system': system,
                               'conflict': len(systems) > 1})
            # Downstream node sets of the overrides of this zone
            anchor_nodes = set(anchor[0] for anchor in zone_anchors)
            zone_overrides = []
            for ekey, gnode, value in busbar_overrides:
                if gnode in nodes:
                    if anchor_nodes:
                        reduced = graph.subgraph(nodes - {gnode})
                        reachable = set()
                        for anchor_node in anchor_nodes - {gnode}:
                            if anchor_node not in reachable:
                                reachable |= nx.node_connected_component(reduced, anchor_node)
                        downstream = nodes - reachable
                    else:
                        downstream = set(nodes)
                    zone_overrides.append((ekey, gnode, value, downstream))
            # Parent system of each override: the nearest enclosing override, or the zone
            for ekey, gnode, value, downstream in zone_overrides:
                enclosing = [o for o in zone_overrides
                             if o[0] != ekey and gnode in o[3] and len(o[3]) > len(downstream)]
                if enclosing:
                    parent = min(enclosing, key=lambda o: (len(o[3]), o[0]))
                    parent_system = parent[2]
                else:
                    parent_system = system
                self.overrides[ekey] = {'gnode': gnode, 'system': value, 'parent': parent_system,
                                        'zone': index, 'downstream': downstream}
            # Resolved system of each node: the nearest override, or the zone
            for node in nodes:
                self.node_zone[node] = index
                candidates = [o for o in zone_overrides if node in o[3]]
                if candidates:
                    nearest = min(candidates, key=lambda o: (len(o[3]), o[0]))
                    self.node_system[node] = nearest[2]
                    self.node_origin[node] = nearest[0]
                else:
                    self.node_system[node] = system
                    self.node_origin[node] = origin

    # Queries

    def element_node(self, ekey):
        """Node that gives the earthing system of an element (LV winding of
        transformers, first node otherwise)"""
        gnodes = self.network.gnode_element_mapping_inverted.get(ekey, [])
        if not gnodes:
            return None
        element = self.network.base_elements[ekey]
        if element.code in constants.TRAFO_ELEMENT_CODES:
            return gnodes[-1]
        return gnodes[0]

    def element_system(self, ekey):
        node = self.element_node(ekey)
        return self.node_system.get(node) if node is not None else None

    def element_origin(self, ekey):
        node = self.element_node(ekey)
        return self.node_origin.get(node) if node is not None else None

    def system_label(self, ekey):
        """``'TT (from B3)'``: resolved system and the element that sets it"""
        system = self.element_system(ekey)
        if system is None:
            return 'None (no source)'
        origin = self.element_origin(ekey)
        if origin is None or origin == ekey:
            return system
        ref = self.network.base_elements[origin].fields['ref']['value']
        return '%s (from %s)' % (system, ref) if ref else system

    def upstream_elements(self, ekey, codes):
        """All elements of ``codes`` on the paths from ``ekey`` to the sources,
        up to the first transformer (the nearest one is :meth:`NetworkModel.get_upstream_element`)"""
        import networkx as nx
        net = self.network
        graph = net.graph_with_status
        gnodes = net.gnode_element_mapping_inverted.get(ekey, [])
        results = dict()
        if graph is None or not gnodes or gnodes[0] not in graph:
            return results
        own = set(gnodes)
        for source in net.graph_source_nodes_with_status:
            try:
                for path in nx.all_simple_paths(graph, gnodes[0], source):
                    for u, v in zip(path, path[1:]):
                        key = graph.edges[u, v]['key']
                        element = net.base_elements[key]
                        if {u, v} & net.graph_sink_nodes:
                            break
                        if element.code in constants.TRAFO_ELEMENT_CODES:
                            break
                        if key != ekey and not {u, v}.issubset(own) and element.code in codes:
                            results[key] = element
            except nx.NodeNotFound:
                continue
        return results

    def upstream_rcds(self, ekey):
        return {key: element for key, element in self.upstream_elements(ekey, ('element_circuitbreaker',)).items()
                if element.fields['subtype']['value'] in RCD_SUBTYPES}

    # Disconnection time limit (ADR 0037 section 3)

    def circuit_class(self, ekey):
        """``(circuit_type, In, basis)`` of a line or load; ``In`` of the
        protective device of the circuit (None when there is none). A
        ``circuit_type`` other than *Auto* on that device overrides the
        classification for the whole circuit"""
        net = self.network
        element = net.base_elements[ekey]
        if element.code in constants.LOAD_ELEMENT_CODES:
            loads = {ekey: element}
            downstream_devices = {}
        else:
            loads = net.get_downstream_element(ekey, constants.LOAD_ELEMENT_CODES)
            downstream_devices = net.get_downstream_element(ekey, PROTECTIVE_DEVICE_CODES)
        devices = net.get_upstream_element(ekey, PROTECTIVE_DEVICE_CODES)
        currents = [device.fields['In']['value'] for device in devices.values() if device.fields['In']['value']]
        i_n = min(currents) if currents else None
        manual = next((device.fields['circuit_type']['value'] for _key, device in sorted(devices.items())
                       if device.fields['circuit_type']['value'] != constants.CIRCUIT_TYPE_AUTO),
                      constants.CIRCUIT_TYPE_AUTO)
        if manual != constants.CIRCUIT_TYPE_AUTO:
            return manual, i_n, 'circuit type set'
        if downstream_devices or not loads:
            return constants.CIRCUIT_TYPE_DISTRIBUTION, i_n, 'distribution circuit'
        sockets = any(load.fields['supply_type']['value'] == constants.SUPPLY_TYPE_SOCKETS
                      for load in loads.values())
        if sockets:
            return constants.CIRCUIT_TYPE_FINAL_SOCKETS, i_n, 'final circuit, socket outlets'
        return constants.CIRCUIT_TYPE_FINAL_FIXED, i_n, 'final circuit, fixed equipment'

    def disconnection_limit(self, ekey, vn_kv):
        """``(limit_s, basis)`` of a line or load (IEC 60364-4-41 Table 41.1)"""
        s = self.settings
        if vn_kv is None:
            return self.max_disc_time, 'nominal voltage unknown: maximum disconnection time'
        if vn_kv > LV_LIMIT_KV:
            return self.max_disc_time, 'circuit above 1 kV: maximum disconnection time'
        system = self.element_system(ekey)
        if system == 'TT' and not s['tt_use_tn_times']:
            column, column_text = 'tt', 'TT'
        elif system == 'TT':
            column, column_text = 'tn', 'TT with TN times'
        elif system == 'IT':
            column, column_text = 'tn', 'IT, TN times (411.6.4 a)'
        elif system is None:
            column, column_text = 'tn', 'no earthing system, TN times'
        else:
            column, column_text = 'tn', 'TN'
        circuit_type, i_n, class_text = self.circuit_class(ekey)
        u0 = vn_kv*1000/math.sqrt(3)
        in_text = ', In %g A' % i_n if i_n else ''
        final = False
        if circuit_type == constants.CIRCUIT_TYPE_FINAL_SOCKETS:
            final = i_n is not None and i_n <= FINAL_LIMIT_SOCKETS_A
        elif circuit_type == constants.CIRCUIT_TYPE_FINAL_FIXED:
            final = i_n is not None and i_n <= FINAL_LIMIT_FIXED_A
        if not final:
            if circuit_type != constants.CIRCUIT_TYPE_DISTRIBUTION:
                class_text += ', above the Table 41.1 rating' if i_n else ', no protective device'
            return (s['disc_time_%s_dist' % column],
                    '%s, %s%s: distribution time' % (column_text, class_text, in_text))
        band = next((name for name, limit in U0_BAND_LIMITS if u0 <= limit), 'above')
        return (s['disc_time_%s_%s' % (column, band)],
                'Table 41.1, %s, U0 %.0f V, %s%s' % (column_text, u0, class_text, in_text))

    # IT first fault (ADR 0037 section 4)

    def it_first_fault(self, frequency_hz, node_voltage):
        """``{busbar or source ekey: result}`` for each IT node. ``node_voltage``
        maps a gnode to its nominal voltage in kV (or None). Result keys:
        ``c_total_uf``, ``id_a`` (None: not verifiable), ``u_touch_v``, ``r_a``"""
        net = self.network
        omega = 2*math.pi*frequency_hz
        results = dict()
        for zone in self.zones:
            it_nodes = set(node for node in zone['nodes'] if self.node_system.get(node) == 'IT')
            if not it_nodes:
                continue
            c_lines_nf = 0
            for ekey, element in net.base_elements.items():
                fields = element.fields
                if element.code in constants.LINE_ELEMENT_CODES and fields['in_service']['value']:
                    gnodes = net.gnode_element_mapping_inverted.get(ekey, [])
                    if gnodes and set(gnodes) <= it_nodes:
                        c_nf = fields['c0g_nf_per_km']['value'] or fields['c_nf_per_km']['value'] or 0
                        c_lines_nf += c_nf*fields['length_km']['value']*fields['parallel']['value']
            admittance = 0j
            c_leak_uf = 0
            for node, ekey, system in zone['anchors']:
                element = net.base_elements[ekey]
                c_leak_uf += element.fields['it_c_leak_uf']['value'] or 0
                z_imd = element.fields['z_imd_ohm']['value'] or 0
                if z_imd > 0:
                    admittance += 1/z_imd
                if element.code == 'element_transformer':
                    xn = element.fields['xn_ohm']['value'] or 0
                    if xn > 0:
                        admittance += 1/(1j*xn)
            c_total_uf = c_lines_nf*1e-3 + c_leak_uf
            admittance += 1j*3*omega*c_total_uf*1e-6
            vn_kv = next((node_voltage(node) for node in sorted(it_nodes) if node_voltage(node)), None)
            # Check points: busbars of the IT part, else the IT sources
            points = [(ekey, net.gnode_element_mapping_inverted[ekey][0])
                      for ekey, element in sorted(net.base_elements.items())
                      if element.code == 'element_busbar' and net.gnode_element_mapping_inverted.get(ekey)
                      and net.gnode_element_mapping_inverted[ekey][0] in it_nodes]
            if not points:
                points = [(ekey, node) for node, ekey, system in zone['anchors'] if node in it_nodes]
            for ekey, node in points:
                r_a = net.gnode_res_mapping.get(node, 0) or 0
                result = {'c_total_uf': c_total_uf, 'r_a': r_a, 'id_a': None, 'u_touch_v': None}
                if abs(admittance) > 0 and r_a > 0 and vn_kv:
                    u0 = vn_kv*1000/math.sqrt(3)
                    i_d = u0/abs(1/admittance + r_a)
                    result['id_a'] = i_d
                    result['u_touch_v'] = r_a*i_d
                results[ekey] = result
        return results

    # Earth potential rise (ADR 0038 §5)

    def clearing_time(self, ekey, gnode, i_ka):
        """Fault duration (s) of an L-G fault of ``i_ka`` at ``gnode`` cleared
        by the protective devices upstream of ``ekey``: the longest upper
        curve time of the nearest devices (all of them must operate); without
        a device the maximum disconnection time of the rules check; a fault
        below the curves lasts (1e6 s)"""
        net = self.network
        devices = net.get_upstream_element(ekey, constants.PROTECTION_ELEMENT_CODES)
        if not devices:
            return self.max_disc_time
        vn_kv = self.node_voltage(gnode)
        times = []
        for device in devices.values():
            model = _device_model(device)
            if model is None:
                return 1e6
            try:
                times.append(max(model.get_time(i_ka*1000*_device_scale(device, vn_kv))))
            except (TypeError, ValueError):
                return 1e6
        return max(times)

    def epr_checks(self):
        """E-14 and E-15 values: ``[(rule, ekey, voltage, limit, t_f)]``"""
        net = self.network
        checks = []
        potentials = self.earth_potentials
        busbar_at = dict()
        for ekey, element in sorted(net.base_elements.items()):
            if element.code == 'element_busbar' and net.gnode_element_mapping_inverted.get(ekey):
                busbar_at.setdefault(net.gnode_element_mapping_inverted[ekey][0], ekey)

        def evaluate(ekey, node):
            result = potentials[node]
            epr = max(result['epr_v'] or 0, result['epr_received_v'] or 0)
            t_f = self.clearing_time(ekey, node, result['i_k1_ka']) if result.get('i_k1_ka') else self.max_disc_time
            return epr, t_f

        # E-14: earth grids above 1 kV
        for node, ekey in sorted(busbar_at.items()):
            if node not in potentials or net.base_elements[ekey].fields['r_grid']['value'] <= 0:
                continue
            vn_kv = self.node_voltage(node)
            if vn_kv is None or vn_kv <= LV_LIMIT_KV:
                continue
            epr, t_f = evaluate(ekey, node)
            checks.append((E14, ekey, epr, standards.permissible_touch_voltage(t_f), t_f))
        # E-15: TN installations supplied by a transformer whose high voltage
        # earth grid is connected to the LV neutral earthing (IS 732 4.5.2.2)
        for zone in self.zones:
            for node, ekey, system in zone['anchors']:
                element = net.base_elements[ekey]
                if element.code not in constants.TRAFO_ELEMENT_CODES or system not in constants.EARTHING_TN_SYSTEMS:
                    continue
                vn_lv = self.node_voltage(node)
                if vn_lv is None or vn_lv > LV_LIMIT_KV:
                    continue
                hv_node = net.gnode_element_mapping_inverted[ekey][0]
                if hv_node not in potentials or potentials[hv_node]['epr_v'] is None:
                    continue
                epr, t_f = evaluate(busbar_at.get(hv_node, ekey), hv_node)
                # PEN earthed at more than one point: Uf = 0.5*RE*IE
                others = [n for n in zone['nodes'] if n != node and n in busbar_at
                          and net.base_elements[busbar_at[n]].fields['r_grid']['value'] > 0]
                u_f = 0.5*epr if others else epr
                checks.append((E15, ekey, u_f, standards.permissible_touch_voltage(t_f), t_f))
        return checks

    def node_voltage(self, gnode):
        """Nominal voltage (kV) of a node from the last results update"""
        return self._node_voltage(gnode) if self._node_voltage else None

    # IT second fault (ADR 0039)

    def second_fault_inputs(self):
        """``(it_nodes, neutral_distributed, neutral_impedance)`` for
        :meth:`PandaPowerModel.run_it_second_fault`: the IT nodes, the IT
        nodes of zones whose IT sources distribute the neutral, and 3*Zn of
        the neutral earthing reactor to remove where a single transformer
        feeds the zone (the source neutral is taken as solidly earthed)"""
        net = self.network
        it_nodes = set(node for node, system in self.node_system.items() if system == 'IT')
        neutral_distributed = set()
        neutral_impedance = dict()
        for zone in self.zones:
            nodes = set(node for node in zone['nodes'] if node in it_nodes)
            it_anchors = [anchor for anchor in zone['anchors'] if anchor[2] == 'IT']
            if not nodes or not it_anchors:
                continue
            if any(net.base_elements[ekey].fields['neutral_distributed']['value'] for _node, ekey, _system in it_anchors):
                neutral_distributed |= nodes
            if len(zone['anchors']) == 1:
                element = net.base_elements[it_anchors[0][1]]
                xn = element.fields['xn_ohm']['value'] if 'xn_ohm' in element.fields else 0
                if xn:
                    neutral_impedance.update({node: 3j*xn for node in nodes})
        return it_nodes, neutral_distributed, neutral_impedance

    def check_node(self, ekey):
        """gnode of the fault current used for the disconnection check of a
        line (far end) or load (supply node), as in ``rulescheck``"""
        net = self.network
        element = net.base_elements[ekey]
        if element.code in constants.LOAD_ELEMENT_CODES:
            keys = net.get_upstream_node_of_element(ekey)
        else:
            keys = net.get_downstream_node_of_element(ekey)
        return sorted(key[1] for key in keys)

    def second_fault_elements(self):
        """``{ekey: [gnode]}``: lines and loads in IT zones checked for the
        second fault (E-17, E-18) in place of the disconnection rules"""
        results = dict()
        for ekey, element in sorted(self.network.base_elements.items()):
            if element.code not in constants.LINE_ELEMENT_CODES + constants.LOAD_ELEMENT_CODES:
                continue
            if self.element_system(ekey) != 'IT':
                continue
            nodes = self.check_node(ekey)
            if nodes and all(node in self.second_fault for node in nodes):
                results[ekey] = nodes
        return results

    # Results (inspector, report, rules)

    def update_results(self, node_voltage, frequency_hz):
        """Add earthing results to the elements' ``res_fields``: resolved
        system of every element, disconnection limit of lines and loads, IT
        first fault of busbars"""
        net = self.network
        self._node_voltage = node_voltage
        limits = dict()
        for ekey, element in net.base_elements.items():
            if element.code in constants.NON_ELEMENT_CODES:
                continue
            if self.element_node(ekey) is None:
                continue
            res = element.res_fields
            res['earthing_system'] = get_field_dict('str', 'Earthing system', '', self.system_label(ekey))
            if element.code in constants.LINE_ELEMENT_CODES + constants.LOAD_ELEMENT_CODES:
                limit, basis = self.disconnection_limit(ekey, node_voltage(self.element_node(ekey)))
                limits[ekey] = limit
                res['disc_time_limit'] = get_field_dict('float', 'Disconnection time limit', 's', limit)
                res['disc_time_basis'] = get_field_dict('str', 'Disconnection time basis', '', basis)
        self.it_results = self.it_first_fault(frequency_hz, node_voltage)
        for ekey, result in self.it_results.items():
            res = net.base_elements[ekey].res_fields
            res['it_c_total_uf'] = get_field_dict('float', 'IT: capacitance to earth', 'uF', round(result['c_total_uf'], 6))
            if result['id_a'] is not None:
                res['it_id_a'] = get_field_dict('float', 'IT: first fault current Id', 'A', round(result['id_a'], 6))
                res['it_u_touch_v'] = get_field_dict('float', 'IT: touch voltage RA x Id', 'V', round(result['u_touch_v'], 6))
            else:
                res['it_id_a'] = get_field_dict('str', 'IT: first fault current Id', 'A', 'Not verifiable')
        return limits


# Rules (ADR 0037 section 5)

def earthing_rules_check(network, earthing):
    """Rules E-01 to E-13 except E-07 and E-09 (``rulescheck``), E-14, E-15,
    E-17 and E-18, with the
    settings of ``earthing`` (:class:`EarthingModel`).

    Returns ``{caption: {'level': 'fail'|'warning', 'pass': set(ekey), 'fail': set(ekey)}}``.
    """
    results = dict()
    u_l = earthing.settings['touch_voltage_limit']

    def record(caption, level, ekey, ok):
        entry = results.setdefault(caption, {'level': level, 'pass': set(), 'fail': set()})
        entry['pass' if ok else 'fail'].add(ekey)

    # E-01: overrides
    for ekey, override in sorted(earthing.overrides.items()):
        parent = override['parent']
        if override['system'] == 'TN-C-S':
            ok = parent in ('TN-C', 'TN-C-S')
        else:  # TT
            ok = parent != 'IT'
        record(E01, FAIL, ekey, ok)

    # E-02, E-03, E-12: zone sources
    parallel_groups = _parallel_source_groups(network, earthing)
    for zone in earthing.zones:
        ekeys = sorted(set(anchor[1] for anchor in zone['anchors']))
        for ekey in ekeys:
            record(E02, FAIL, ekey, not zone['conflict'])
        if zone['system'] == 'IT' and not zone['conflict']:
            imd = any(network.base_elements[ekey].fields['imd_provided']['value'] for ekey in ekeys)
            for ekey in ekeys:
                record(E12, WARNING, ekey, imd)
    for group in parallel_groups:
        for ekey in group['ekeys']:
            record(E03, WARNING, ekey, len(group['ekeys']) == 1)

    for ekey, element in sorted(network.base_elements.items()):
        code = element.code
        if code in constants.NON_ELEMENT_CODES:
            continue
        system = earthing.element_system(ekey)

        # E-04: PEN size
        if system == 'TN-C' and code in constants.LINE_ELEMENT_CODES and _value(element, 'cpe') == 'Neutral':
            material = _value(element, 'conductor_material')
            area = _value(element, 'conductor_cross_section')
            neutral = _value(element, 'neutral_xsec')
            if material in PEN_MIN_MM2 and area is not None and neutral is not None:
                record(E04, FAIL, ekey, area*neutral >= PEN_MIN_MM2[material])

        # E-05: PEN switching
        if system == 'TN-C' and code in constants.SWITCH_ELEMENT_CODES and 'poles' in element.fields:
            record(E05, FAIL, ekey, element.fields['poles']['value'] not in PEN_SWITCHING_POLES)

        is_rcd = code == 'element_circuitbreaker' and element.fields['subtype']['value'] in RCD_SUBTYPES
        # E-06: RCD in TN-C
        if system == 'TN-C' and is_rcd:
            record(E06, FAIL, ekey, False)

        # E-08: TT touch voltage at the RCD
        if system == 'TT' and is_rcd:
            node = earthing.element_node(ekey)
            r_a = network.gnode_res_mapping.get(node, 0) or 0
            if r_a > 0:
                record(E08, FAIL, ekey, r_a*element.fields['I0']['value'] <= u_l)
            else:
                record(E08_NV, WARNING, ekey, False)

        if code in constants.LOAD_ELEMENT_CODES:
            rcds = None
            # E-10: TT loads with an RCD
            if system == 'TT':
                rcds = earthing.upstream_rcds(ekey)
                record(E10, WARNING, ekey, bool(rcds))
            # E-13: additional protection of socket outlet circuits
            if element.fields['supply_type']['value'] == constants.SUPPLY_TYPE_SOCKETS:
                circuit_type, i_n, _ = earthing.circuit_class(ekey)
                if (circuit_type == constants.CIRCUIT_TYPE_FINAL_SOCKETS and i_n is not None
                        and i_n <= ADDITIONAL_PROTECTION_LIMIT_A):
                    if rcds is None:
                        rcds = earthing.upstream_rcds(ekey)
                    ok = any((rcd.fields['I0']['value'] or 1e9) <= ADDITIONAL_PROTECTION_IDN_A for rcd in rcds.values())
                    record(E13, WARNING, ekey, ok)

    # E-11: IT first fault
    for ekey, result in sorted(earthing.it_results.items()):
        if result['id_a'] is None:
            record(E11_NV, WARNING, ekey, False)
        else:
            record(E11, FAIL, ekey, result['u_touch_v'] <= u_l)

    # E-14, E-15: earth potential rise (ADR 0038)
    for caption, ekey, voltage, limit, _t_f in earthing.epr_checks():
        record(caption, FAIL, ekey, voltage <= limit)

    # E-17, E-18: IT second fault (ADR 0039)
    for ekey, nodes in earthing.second_fault_elements().items():
        devices = network.get_upstream_element(ekey, constants.PROTECTION_ELEMENT_CODES)
        limit = network.base_elements[ekey].res_fields.get('disc_time_limit', {}).get('value')
        for node in nodes:
            fault = earthing.second_fault[node]
            if fault['interconnected']:
                # Smaller of I_2nd and the minimum symmetric current, as the
                # disconnection rules of the other systems
                i_a = fault['i_ka']*1000
                i_sym = fault.get('i_sym_min_ka')
                if i_sym:
                    i_a = min(i_a, i_sym*1000)
                ok = bool(devices) and limit is not None and all(
                    _disconnects(device, i_a, fault['vn_kv'], limit) for device in devices.values())
                record(E17, FAIL, ekey, ok)
            elif fault['r_a'] is None:
                record(E18_NV, WARNING, ekey, False)
            else:
                currents = [_operating_current(device, fault['vn_kv'], limit) for device in devices.values()]
                ok = bool(currents) and all(i is not None and fault['r_a']*i <= u_l for i in currents)
                record(E18, FAIL, ekey, ok)
    return results


def _device_model(device):
    """Earth fault protection model of a device, else its line model"""
    return getattr(device, 'ground_protection_model', None) or getattr(device, 'line_protection_model', None)


def _device_scale(device, vn_kv):
    """Current scale from the device voltage to the fault node voltage"""
    device_vn = device.res_fields.get('vn_kv', {}).get('value')
    return vn_kv/device_vn if vn_kv and device_vn else 1


def _disconnects(device, i_a, vn_kv, limit):
    """Device operates within ``limit`` (s) at the fault current ``i_a``
    (A): the upper curve current at ``limit`` is below ``i_a``"""
    model = _device_model(device)
    if model is None or limit is None:
        return False
    try:
        return max(model.get_current(limit))*_device_scale(device, vn_kv) < i_a
    except (TypeError, ValueError):
        return False


def _operating_current(device, vn_kv, limit):
    """Ia (A) of a device: IΔn of an RCD, else the upper curve current at
    the disconnection time limit"""
    if device.code == 'element_circuitbreaker' and device.fields['subtype']['value'] in RCD_SUBTYPES:
        return device.fields['I0']['value'] or None
    model = _device_model(device)
    if model is None or limit is None:
        return None
    try:
        return max(model.get_current(limit))*_device_scale(device, vn_kv)
    except (TypeError, ValueError):
        return None


def _parallel_source_groups(network, earthing):
    """TN-S sources that can feed one zone at the same time: zones of the
    in-service graph without transformer and change-over switch edges"""
    import networkx as nx
    if network.graph_with_status is None:
        return []
    graph = earthing.zone_graph(network.graph_with_status)
    co_edges = [(u, v) for u, v, data in graph.edges(data=True) if data.get('code') == 'element_co_switch']
    graph.remove_edges_from(co_edges)
    groups = dict()
    for zone in earthing.zones:
        if zone['system'] != 'TN-S' or zone['conflict']:
            continue
        for node, ekey, system in zone['anchors']:
            element = network.base_elements[ekey]
            if _value(element, 'in_service') is False or node not in graph:  # transformers have no in_service
                continue
            component = frozenset(nx.node_connected_component(graph, node))
            groups.setdefault(component, set()).add(ekey)
    return [{'ekeys': sorted(ekeys)} for _, ekeys in sorted(groups.items(), key=lambda item: min(item[0]))]

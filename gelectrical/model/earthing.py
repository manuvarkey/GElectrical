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

"""Earthing systems of the network nodes (ADR 0037 to 0039).

This module works on a built :class:`NetworkModel` and imports no GUI code.

:class:`EarthingModel` answers four questions:

* Which earthing system (TN-S, TN-C, TN-C-S, TT, IT) applies at each node?
  A source (grid, generator or transformer winding) sets the system of its
  zone, and a busbar can override it for everything downstream.
* What is the disconnection time limit of a line or load
  (IEC 60364-4-41 Table 41.1)?
* What are the IT first-fault current and touch voltage at each IT busbar?
* Which nodes and inputs do the IT second-fault checks use, and how long
  does an earth fault last (for the earth potential rise checks)?

The earthing rules (E-01 to E-27) that use these answers are in
:mod:`earthingrules`.
"""

import functools
import logging
import math
from collections import namedtuple

from ..core import constants
from ..core.fields import get_field_dict
from . import returnpath

log = logging.getLogger(__name__)

PROTECTIVE_DEVICE_CODES = ('element_circuitbreaker', 'element_fuse')
RCD_SUBTYPES = ('RCCB', 'RCBO')
FINAL_LIMIT_SOCKETS_A = 63  # IEC 60364-4-41 411.3.2.2
FINAL_LIMIT_FIXED_A = 32
LV_LIMIT_KV = 1.0  # IEC 60364 covers up to 1000 V AC

# Tooltips of the earthing results. Captions are the symbols of the
# standards (IEC 61936-1, IEC 60364-4-44); the tooltip says in plain words
# what the value is. HV: above 1 kV, LV: up to 1 kV.
TOOLTIP_UE = 'Voltage of the earth electrode here against remote earth, for an earth fault at this node.'
TOOLTIP_IE = 'Part of the earth fault current at this node that flows into the earth electrode here.'
TOOLTIP_UE_RECEIVED = 'Highest voltage of the earth electrode here, for an earth fault at another node of the same voltage.'
TOOLTIP_UTP = 'Permissible touch voltage for the time the HV earth fault lasts.'
TOOLTIP_R = 'Reduction factor r: share of the earth fault current at this node that flows into the earth here.'
TOOLTIP_UE_LIMIT = 'Highest UE that needs no touch voltage measures: UTp for the time the fault here lasts.'
TOOLTIP_U12_LIMIT = ('Highest permissible U1 or U2 here (U0: LV line to earth voltage).\n'
                     'Fault up to 5 s: U0 + 1200 V\n'
                     'Fault over 5 s: U0 + 250 V')
# Fault durations tF of the permissible values (ADR 0064): each limit shows
# the time it was read for, and which fault and device give that time
TOOLTIP_TF_UE = 'How long the earth fault at this node lasts: the time UE permissible is read for.'
TOOLTIP_TF_UE_BASIS = 'Which fault and which protective device give the time tF (UE permissible).'
TOOLTIP_TF_UTP = 'How long the HV earth fault used for UTp here lasts: the time UTp is read for.'
TOOLTIP_TF_UTP_BASIS = 'Which HV fault and which protective device give the time tF (UTp).'
TOOLTIP_TF_U12 = 'How long the HV earth fault used for U1/U2 permissible here lasts: the time the limit is read for.'
TOOLTIP_TF_U12_BASIS = 'Which HV fault and which protective device give the time tF (U1/U2 permissible).'
# The return conductor is connected at the source end only, so the fault
# current comes back on it (ADR 0046); max and min each get their own text
TOOLTIP_RETURN_FAULT_MAX = ('Fault current for a phase touching the return conductor (armour, screens) at the far end '
                            'of the cable, maximum case. The conductor is earthed at the source end only.')
TOOLTIP_RETURN_FAULT_MIN = ('Fault current for a phase touching the return conductor (armour, screens) at the far end '
                            'of the cable, minimum case, used for the disconnection check. The conductor is earthed '
                            'at the source end only.')
TOOLTIP_UF_BOARD = 'Voltage on the metal enclosures of LV equipment here, for the worst HV earth fault.'
TOOLTIP_U1_BOARD = ('Voltage between live parts and enclosure of the LV equipment here, in the substation, for the '
                    'worst HV earth fault: the rise of the neutral against the enclosures, plus U0.')
TOOLTIP_U2_BOARD = ('Voltage between live parts and enclosure of the LV equipment here, for the worst HV earth fault: '
                    'the rise of the neutral against the enclosures, plus U0.')
TOOLTIP_HV_SHARE = ('Part of an LV earth fault current that the HV protection sees, after the voltage ratio.\n'
                    '<i>Dyn, Yzn</i>: 0.577\n'
                    '<i>Yyn</i>: 0.667\n'
                    '<i>YNyn</i>: 1')

# Upper U0 limit of each Table 41.1 row (U0 = Un/sqrt(3)).
# - 120 V and 400 V get 1 % extra: U0 of the IEC 60038 voltages 120/208 V
#   and 400/690 V is up to 0.4 % above the row value.
# - The 230 V row ends at 253 V (230 V + 10 % supply tolerance), so
#   240/415 V networks (India, UK) use the 230 V row as IS 732 does, and
#   277/480 V stays in the 400 V row (owner, 2026-12-08).
U0_BAND_LIMITS = (('120', 120*1.01), ('230', 253.0), ('400', 400*1.01))

# A source that sets the earthing system of its zone. ``node`` is where the
# source feeds the zone: the node of a grid or generator, or a secondary
# winding node of a transformer.
Anchor = namedtuple('Anchor', 'node ekey system')

# A busbar whose earthing system differs from the one it is fed with.
# ``downstream`` holds the nodes that it sets the system for.
Override = namedtuple('Override', 'ekey gnode system downstream')


def is_rcd(element):
    """True for a residual current device (RCCB or RCBO breaker)"""
    return element.code == 'element_circuitbreaker' and element.fields['subtype']['value'] in RCD_SUBTYPES


def device_model(device):
    """Protection curve of a device used for earth faults: its earth-fault
    model if it has one, else its line model"""
    return getattr(device, 'ground_protection_model', None) or getattr(device, 'line_protection_model', None)


def device_scale(device, vn_kv):
    """Factor that converts a current at the fault node voltage ``vn_kv`` to
    the device's own voltage (1 if either voltage is unknown)"""
    device_vn = device.res_fields.get('vn_kv', {}).get('value')
    return vn_kv/device_vn if vn_kv and device_vn else 1


class EarthingModel:
    """Earthing system of every node of a network (ADR 0037 section 2)"""

    def __init__(self, network, project_fields):
        """``project_fields`` holds all project settings pages. The Earthing
        page gives the default system, UL and the Table 41.1 times. The Rules
        Check page gives the time limit for circuits above 1 kV."""
        self.network = network
        self.settings = {code: field['value'] for code, field in project_fields['Earthing'].items()}
        self.max_disc_time = project_fields['Rules Check']['max_disc_time']['value']
        self.frequency_hz = project_fields['Simulation']['grid_frequency']['value']
        self.default_system = self.settings['default_earthing_system']

        # Filled by resolve()
        self.zones = []  # [{'nodes', 'anchors': [Anchor], 'system', 'conflict'}]
        self.node_zone = dict()  # gnode -> zone index
        self.node_system = dict()  # gnode -> system (None: no source)
        self.node_origin = dict()  # gnode -> ekey of the element that sets the system
        self.overrides = dict()  # busbar ekey -> {'gnode', 'system', 'parent', 'zone', 'downstream'}

        # Filled after the short circuit analysis (see ProjectModel)
        self.it_results = dict()  # busbar or source ekey -> IT first fault result
        self.second_fault = dict()  # gnode -> IT second fault result (ADR 0039)
        self.earth_potentials = dict()  # gnode -> earth current and EPR (ADR 0038)
        self.transferred = dict()  # gnode -> voltage passed on by HV earth faults (ADR 0045)
        self.transferred_by_fault = dict()  # gnode -> {HV fault gnode: voltage} (ADR 0046)
        self.hv_side_factors = dict()  # gnode -> HV share of its L-G fault current (C10)
        self.line_faults = dict()  # line ekey -> (max, min) kA of a fault onto its return conductor (ADR 0046)
        self.lg_fault_ka = dict()  # gnode -> maximum L-G fault current (kA) of the last run
        self.no_return_nodes = set()  # gnodes with no earth return path (ADR 0043)
        self._node_voltage = None  # function gnode -> kV, set by update_results

        self.resolve()

    # Resolve the earthing system of each node

    def source_system(self, value):
        """System of a source field, with *Default* replaced by the project
        default"""
        return self.default_system if value == constants.EARTHING_DEFAULT else value

    def anchors(self):
        """All sources that set an earthing system, as :class:`Anchor`.

        A grid or generator is anchored at its own node, a transformer at
        each of its secondary winding nodes."""
        net = self.network
        anchors = []
        for ekey, element in sorted(net.base_elements.items()):
            gnodes = net.element_nodes(ekey)
            if element.code in ('element_grid', 'element_generator') and gnodes:
                anchors.append(Anchor(gnodes[0], ekey, self.source_system(element.fields['earthing_system']['value'])))
            elif element.code == 'element_transformer' and len(gnodes) == 2:
                anchors.append(Anchor(gnodes[1], ekey, self.source_system(element.fields['earthing_system']['value'])))
            elif element.code == 'element_transformer3w' and len(gnodes) == 3:
                anchors.append(Anchor(gnodes[1], ekey, self.source_system(element.fields['earthing_system_mv']['value'])))
                anchors.append(Anchor(gnodes[2], ekey, self.source_system(element.fields['earthing_system_lv']['value'])))
        return anchors

    def busbar_overrides(self):
        """``[(ekey, gnode, system)]`` of the busbars that set their own system"""
        net = self.network
        overrides = []
        for gnode, ekeys in net.busbars_by_node().items():
            for ekey in ekeys:
                value = net.base_elements[ekey].fields['earthing_system']['value']
                if value != constants.EARTHING_INHERIT:
                    overrides.append((ekey, gnode, value))
        return sorted(overrides)

    def resolve(self):
        """Fill the zones and the system of every node.

        A zone is a group of nodes connected without passing a transformer.
        Its system comes from its sources; busbar overrides change it below
        them."""
        net = self.network
        graph = net.zone_graph()
        if graph is None:
            return
        anchors = self.anchors()
        busbar_overrides = self.busbar_overrides()
        for index, nodes in enumerate(net.zones()):
            # Step 1: the zone takes the system of its first source
            zone_anchors = [anchor for anchor in anchors if anchor.node in nodes]
            systems = set(anchor.system for anchor in zone_anchors)
            system = zone_anchors[0].system if zone_anchors else None
            origin = zone_anchors[0].ekey if zone_anchors else None
            self.zones.append({'nodes': nodes, 'anchors': zone_anchors, 'system': system,
                               'conflict': len(systems) > 1})

            # Step 2: find the nodes each busbar override applies to
            anchor_nodes = set(anchor.node for anchor in zone_anchors)
            zone_overrides = [Override(ekey, gnode, value, self._downstream(graph, nodes, gnode, anchor_nodes))
                              for ekey, gnode, value in busbar_overrides if gnode in nodes]

            # Step 3: the parent system of an override is that of the nearest
            # override enclosing it, or the zone system
            for override in zone_overrides:
                enclosing = [o for o in zone_overrides
                             if o.ekey != override.ekey and override.gnode in o.downstream
                             and len(o.downstream) > len(override.downstream)]
                parent = _nearest(enclosing)
                self.overrides[override.ekey] = {'gnode': override.gnode, 'system': override.system,
                                                 'parent': parent.system if parent else system,
                                                 'zone': index, 'downstream': override.downstream}

            # Step 4: each node takes the system of its nearest override, or
            # the zone system
            for node in nodes:
                self.node_zone[node] = index
                nearest = _nearest([o for o in zone_overrides if node in o.downstream])
                self.node_system[node] = nearest.system if nearest else system
                self.node_origin[node] = nearest.ekey if nearest else origin

    @staticmethod
    def _downstream(graph, nodes, gnode, anchor_nodes):
        """Nodes of the zone ``nodes`` that lose all their sources when
        ``gnode`` is removed. A zone without sources is all downstream."""
        import networkx as nx  # lazy: keeps networkx off the backend start path
        if not anchor_nodes:
            return set(nodes)
        reduced = graph.subgraph(nodes - {gnode})
        reachable = set()
        for anchor_node in anchor_nodes - {gnode}:
            if anchor_node not in reachable:
                reachable |= nx.node_connected_component(reduced, anchor_node)
        return nodes - reachable

    # Queries per element

    def element_node(self, ekey):
        """Node whose system applies to an element: the LV winding node of a
        transformer, else the element's first node (None if it has none)"""
        gnodes = self.network.element_nodes(ekey)
        if not gnodes:
            return None
        if self.network.base_elements[ekey].code in constants.TRAFO_ELEMENT_CODES:
            return gnodes[-1]
        return gnodes[0]

    def element_system(self, ekey):
        node = self.element_node(ekey)
        return self.node_system.get(node) if node is not None else None

    def element_origin(self, ekey):
        node = self.element_node(ekey)
        return self.node_origin.get(node) if node is not None else None

    def system_label(self, ekey):
        """Text such as ``'TT (from B3)'``: the system and the element that sets it"""
        system = self.element_system(ekey)
        if system is None:
            return 'None (no source)'
        origin = self.element_origin(ekey)
        if origin is None or origin == ekey:
            return system
        ref = self.network.base_elements[origin].fields['ref']['value']
        return '%s (from %s)' % (system, ref) if ref else system

    def upstream_rcds(self, ekey):
        """All RCDs between an element and its sources, up to the first
        transformer"""
        breakers = self.network.get_upstream_elements(ekey, ('element_circuitbreaker',),
                                                      stop_codes=constants.TRAFO_ELEMENT_CODES)
        return {key: element for key, element in breakers.items() if is_rcd(element)}

    @functools.cached_property
    def node_ra(self):
        """``{gnode: RA}``: earth resistance of the exposed parts at each
        node, None where they reach no earth (see
        :func:`returnpath.electrode_resistances`)"""
        return returnpath.electrode_resistances(self.network, self.frequency_hz, self.settings['soil_resistivity'],
                                                self.default_system)

    def node_voltage(self, gnode):
        """Nominal voltage (kV) of a node from the last results update"""
        return self._node_voltage(gnode) if self._node_voltage else None

    # Disconnection time limit (ADR 0037 section 3)

    def circuit_class(self, ekey):
        """``(circuit_type, In, basis)`` of a line or load.

        ``In`` is the rating of the circuit's protective device (None if there
        is none). A circuit type other than *Auto* set on that device decides
        the type for the whole circuit."""
        net = self.network
        element = net.base_elements[ekey]

        # Step 1: find the loads and devices of the circuit
        if element.code in constants.LOAD_ELEMENT_CODES:
            loads = {ekey: element}
            downstream_devices = {}
        else:
            loads = net.get_downstream_element(ekey, constants.LOAD_ELEMENT_CODES)
            downstream_devices = net.get_downstream_element(ekey, PROTECTIVE_DEVICE_CODES)
        devices = net.get_upstream_element(ekey, PROTECTIVE_DEVICE_CODES)
        currents = [device.fields['In']['value'] for device in devices.values() if device.fields['In']['value']]
        i_n = min(currents) if currents else None

        # Step 2: a type set by hand on the device wins
        manual = next((device.fields['circuit_type']['value'] for _key, device in sorted(devices.items())
                       if device.fields['circuit_type']['value'] != constants.CIRCUIT_TYPE_AUTO),
                      constants.CIRCUIT_TYPE_AUTO)
        if manual != constants.CIRCUIT_TYPE_AUTO:
            return manual, i_n, 'circuit type set'

        # Step 3: otherwise classify from what the circuit feeds. A circuit
        # with more devices below it is a distribution circuit.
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

        # Step 1: above 1 kV, or without a voltage, the rules check maximum applies
        if vn_kv is None:
            return self.max_disc_time, 'nominal voltage unknown: maximum disconnection time'
        if vn_kv > LV_LIMIT_KV:
            return self.max_disc_time, 'circuit above 1 kV: maximum disconnection time'

        # Step 2: pick the TN or TT column of the table. IT uses the TN times
        # for the second fault (411.6.4 a).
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

        # Step 3: only final circuits up to the Table 41.1 rating use the
        # table; everything else gets the distribution circuit time
        circuit_type, i_n, class_text = self.circuit_class(ekey)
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

        # Step 4: the table row follows from U0
        u0 = vn_kv*1000/math.sqrt(3)
        band = next((name for name, limit in U0_BAND_LIMITS if u0 <= limit), 'above')
        return (s['disc_time_%s_%s' % (column, band)],
                'Table 41.1, %s, U0 %.0f V, %s%s' % (column_text, u0, class_text, in_text))

    # IT first fault (ADR 0037 section 4)

    def it_first_fault(self, frequency_hz, node_voltage):
        """First-fault current and touch voltage at each IT check point.

        ``node_voltage`` maps a gnode to its nominal voltage in kV (or None).
        Returns ``{busbar or source ekey: result}`` with the keys
        ``c_total_uf``, ``id_a`` (None: not verifiable), ``u_touch_v`` and ``r_a``."""
        net = self.network
        omega = 2*math.pi*frequency_hz
        busbars = net.busbars_by_node()
        results = dict()
        for zone in self.zones:
            it_nodes = set(node for node in zone['nodes'] if self.node_system.get(node) == 'IT')
            if not it_nodes:
                continue

            # Step 1: capacitance to earth of the in-service lines of the IT part
            c_lines_nf = 0
            for ekey, element in net.base_elements.items():
                fields = element.fields
                if element.code in constants.LINE_ELEMENT_CODES and fields['in_service']['value']:
                    gnodes = net.element_nodes(ekey)
                    if gnodes and set(gnodes) <= it_nodes:
                        c_nf = fields['c0g_nf_per_km']['value'] or fields['c_nf_per_km']['value'] or 0
                        c_lines_nf += c_nf*fields['length_km']['value']*fields['parallel']['value']

            # Step 2: admittance to earth: source leakage, insulation monitor,
            # neutral earthing reactor and the capacitance of all three phases
            admittance = 0j
            c_leak_uf = 0
            for anchor in zone['anchors']:
                element = net.base_elements[anchor.ekey]
                c_leak_uf += element.fields['it_c_leak_uf']['value'] or 0
                z_imd = element.fields['z_imd_ohm']['value'] or 0
                if z_imd > 0:
                    admittance += 1/z_imd
                if element.code == 'element_transformer':
                    z_n = element.neutral_impedance()
                    if z_n:
                        admittance += 1/z_n
            c_total_uf = c_lines_nf*1e-3 + c_leak_uf
            admittance += 1j*3*omega*c_total_uf*1e-6
            vn_kv = next((node_voltage(node) for node in sorted(it_nodes) if node_voltage(node)), None)

            # Step 3: check at the busbars of the IT part, else at its sources
            points = sorted((ekey, gnode) for gnode, ekeys in busbars.items() if gnode in it_nodes for ekey in ekeys)
            if not points:
                points = [(anchor.ekey, anchor.node) for anchor in zone['anchors'] if anchor.node in it_nodes]

            # Step 4: Id = U0/|Z + RA| and the touch voltage RA*Id at each point
            for ekey, node in points:
                r_a = self.node_ra.get(node)
                result = {'c_total_uf': c_total_uf, 'r_a': r_a, 'id_a': None, 'u_touch_v': None}
                if abs(admittance) > 0 and r_a is not None and vn_kv:
                    u0 = vn_kv*1000/math.sqrt(3)
                    i_d = u0/abs(1/admittance + r_a)
                    result['id_a'] = i_d
                    result['u_touch_v'] = r_a*i_d
                results[ekey] = result
        return results

    # Earth potential rise (ADR 0038 section 5)

    def clearing_time(self, ekey, gnode, i_ka):
        """How long (s) an earth fault of ``i_ka`` at ``gnode`` lasts
        (:meth:`fault_duration` without its basis)"""
        return self.fault_duration(ekey, gnode, i_ka)[0]

    def fault_duration(self, ekey, gnode, i_ka):
        """``(t_f, basis)``: how long (s) an HV earth fault of ``i_ka`` (kA)
        at ``gnode`` lasts, and a short text that says why (ADR 0064).

        The order is: the protective devices drawn upstream of ``ekey``,
        else the earth fault clearing time of the grids that feed the node,
        else the rules check maximum disconnection time."""
        place = self._place(gnode, ekey)

        # Step 1: no fault current, no clearing time to work out
        if not i_ka:
            return self.max_disc_time, 'No earth fault current at %s: maximum disconnection time' % place

        # Step 2: the nearest devices upstream. All of them must trip, so the
        # slowest upper-curve time counts. A device without a curve, or a
        # current below its curve, never clears the fault (1e6 s).
        fault = 'Earth fault at %s, %.2f kA' % (place, i_ka)
        devices = self.network.get_upstream_element(ekey, constants.PROTECTION_ELEMENT_CODES) if ekey else {}
        if devices:
            vn_kv = self.node_voltage(gnode)
            times = []
            for dkey, device in sorted(devices.items()):
                ref = device.fields['ref']['value']
                model = device_model(device)
                if model is None:
                    return 1e6, '%s: no tripping curve for %s, not cleared' % (fault, ref)
                try:
                    times.append((max(model.get_time(i_ka*1000*device_scale(device, vn_kv))), ref))
                except (TypeError, ValueError):
                    return 1e6, '%s: below the curve of %s, not cleared' % (fault, ref)
            t_f, ref = max(times)
            if t_f >= 1e5:
                return t_f, '%s: below the curve of %s, not cleared' % (fault, ref)
            return t_f, '%s, cleared by %s' % (fault, ref)

        # Step 3: no device drawn: the utility's clearing time, the longest
        # of the grids feeding this part of the network
        grids = []
        zone = self.node_zone.get(gnode)
        in_service = self.network.in_service_keys()
        for anchor in (self.zones[zone]['anchors'] if zone is not None else []):
            element = self.network.base_elements[anchor.ekey]
            if element.code == 'element_grid' and anchor.ekey in in_service:
                t_grid = element.fields.get('fault_clear_time', {}).get('value') or 0
                if t_grid > 0:
                    grids.append((t_grid, element.fields['ref']['value']))
        if grids:
            t_f, ref = max(grids)
            return t_f, '%s: no protective device upstream, clearing time of grid %s' % (fault, ref)
        return self.max_disc_time, '%s: no protective device upstream, maximum disconnection time' % fault

    def _place(self, gnode, ekey):
        """Name of a fault place for the result texts: the busbar there, else
        the element given, else an element connected there, else the node"""
        net = self.network
        busbars = net.busbars_by_node().get(gnode)
        keys = [busbars[0] if busbars else ekey]
        keys += sorted((key for key in net.base_elements if gnode in (net.element_nodes(key) or ())), key=str)
        for key in keys:
            element = net.base_elements.get(key) if key is not None else None
            if element is not None and element.fields.get('ref', {}).get('value'):
                return element.fields['ref']['value']
        return 'node %s' % (gnode,)

    # Results of the line to earth short circuit (ADR 0038, 0039)

    def apply_short_circuit(self, powermodel):
        """Earth potential rise and IT second fault from the last line to
        earth run of ``powermodel``. Both are added to its node results.

        IT nodes get no earth potential rise: a first fault in IT drives
        almost no earth current."""
        if powermodel is None:
            return
        # The busbar results of HV earth faults go to these node results too
        self.node_results = powermodel.node_results
        it_nodes = set(node for node, system in self.node_system.items() if system == 'IT')
        # Nodes with no earth return path, whose L-G current was set to 0.
        # Zones fed only by isolated neutrals (IT first fault) are expected
        # to have none and are not listed.
        self.no_return_nodes = {node for node, entry in getattr(powermodel, 'lg_corrections', {}).items()
                                if entry.get('basis') == returnpath.BASIS_NO_RETURN
                                and powermodel.lg_fault_ka.get(node) == 0}
        self.line_faults = dict(getattr(powermodel, 'line_fault_ka', {}))
        self.lg_fault_ka = dict(powermodel.lg_fault_ka)
        if powermodel.lg_fault_ka:
            self.earth_potentials = self.run_earth_potentials(powermodel, exclude=it_nodes)
            self.transferred_by_fault = self.run_transferred_voltages(powermodel)
            self.transferred = {node: max(values.values()) for node, values in self.transferred_by_fault.items()}
            self.add_hv_side_factors(powermodel)
        if powermodel.lg_min_impedances and it_nodes:
            self.second_fault = self.run_it_second_fault(powermodel, it_nodes)

    def add_hv_side_factors(self, powermodel):
        """``hv_side_factors``: for the nodes fed by one two-winding
        transformer, the share of their L-G fault current, referred by the
        voltage ratio, that the largest HV line current carries (1/sqrt(3)
        for Dyn; backlog C10). The coordination view uses it for the fault
        current seen by the HV protection; the transformer shows it as a
        result. Zones fed by several sources, or by a three-winding
        transformer, get none."""
        net = self.network
        self.hv_side_factors = dict()
        for zone in self.zones:
            anchors = zone['anchors']
            if len(anchors) != 1:
                continue
            element = net.base_elements[anchors[0].ekey]
            if element.code != 'element_transformer':
                continue
            factor = element.earth_fault_factor
            for node in zone['nodes']:
                if 'ikss_ka_1ph_max' in powermodel.node_results.get(node, {}):
                    self.hv_side_factors[node] = factor

    @staticmethod
    def run_earth_potentials(powermodel, exclude=()):
        """Earth current and earth potential rise (EPR) of the earthed nodes
        (ADR 0038 sections 3 and 5).

        Earthed nodes are busbars with an electrode and sources earthed
        through RB. The values come from the return path current split for
        the maximum L-G current. Nodes in ``exclude`` get no results.

        Adds the node results ``epr_v``, ``i_e_ka``, ``r_reduction`` and
        ``epr_received_v`` to the HV nodes.
        Returns ``{gnode: {'epr_v', 'i_e_ka', 'epr_received_v', 'i_k1_ka'}}``."""
        corrections = {g: entry for g, entry in powermodel.lg_corrections.items() if g not in exclude}
        results = returnpath.earth_potentials(corrections, powermodel.lg_fault_ka)
        for node, result in list(results.items()):
            if node in exclude:
                del results[node]
                continue
            result['i_k1_ka'] = powermodel.lg_fault_ka.get(node)
            # Shown on HV nodes only (ADR 0062): an LV earth is checked by the
            # LV rules (RA, touch voltage), the values here are for HV earths
            vn_field = powermodel.node_results.get(node, {}).get('vn_kv')
            if not vn_field or vn_field['value'] is None or vn_field['value'] <= LV_LIMIT_KV:
                continue
            node_result = powermodel.node_results.setdefault(node, dict())
            # Shown at every earthed node, 0 included: a fault whose current
            # returns only through metallic conductors gives UE = 0
            if result['epr_v'] is not None:
                node_result['epr_v'] = get_field_dict('float', 'UE', 'V', result['epr_v'], decimal=0,
                                                      tooltip=TOOLTIP_UE)
                node_result['i_e_ka'] = get_field_dict('float', 'IE', 'kA', result['i_e_ka'], decimal=3,
                                                       tooltip=TOOLTIP_IE)
                # Reduction factor r = IE / 3I0: the share of the fault
                # current that flows into the earth here (IEC 61936-1)
                if result['i_k1_ka']:
                    node_result['r_reduction'] = get_field_dict('float', 'r', '', result['i_e_ka']/result['i_k1_ka'],
                                                                decimal=3, tooltip=TOOLTIP_R)
            # Shown where faults at other nodes of the level were computed
            if result['epr_received_v'] is not None:
                node_result['epr_received_v'] = get_field_dict('float', 'UE (other faults, max)', 'V',
                                                               result['epr_received_v'], decimal=0,
                                                               tooltip=TOOLTIP_UE_RECEIVED)
        return results

    def network_potentials(self):
        """``{network uid: V}``: the worst earth potential rise (EPR) of each
        earth network, for the earthing overlay (ADR 0047 section 7, C29).

        A network takes the highest EPR, for a fault at the node or at
        other nodes, of the nodes that it is connected to. Networks that no
        node with an EPR result reaches (joined only by earth links, IT
        nodes, no analysis) get no value."""
        if not self.earth_potentials:
            return {}
        model = returnpath.analysis_earth_model(self.network, self.default_system)
        results = {}
        for gnode, result in self.earth_potentials.items():
            # Step 1: the node's EPR is the voltage of the networks of its
            # exposed parts. Only where it has none (a source neutral earthed
            # alone) is it the voltage of the neutral's network.
            connections = model.at_node(gnode, returnpath.BODY) or model.at_node(gnode, returnpath.NEUTRAL)
            epr = max(result['epr_v'] or 0.0, result['epr_received_v'] or 0.0)
            # Step 2: keep the highest value of each listed network. A grid's
            # neutral earth is on a copy of its network (C20): it counts for
            # the listed network it stands for.
            for connection in connections:
                network = model.networks.get(connection.network)
                uid = network.copy_of if network is not None and network.copy_of else connection.network
                results[uid] = max(results.get(uid, 0.0), epr)
        return results

    @staticmethod
    def run_transferred_voltages(powermodel):
        """Voltage that HV earth faults pass on to the LV return conductors
        through a shared substation earth RE (ADR 0045).

        Only faults above 1 kV count. Returns ``{gnode: {fault gnode: V}}``."""
        def vn_kv(node):
            field = powermodel.node_results.get(node, {}).get('vn_kv')
            return field['value'] if field else None

        corrections = {g: entry for g, entry in powermodel.lg_corrections.items()
                       if (vn_kv(g) or 0) > LV_LIMIT_KV}
        # Uf is shown on the LV busbars outside the substation, from the
        # busbar checks of update_results (ADR 0062)
        return returnpath.transferred_voltages(corrections, powermodel.lg_fault_ka, per_fault=True)

    def run_it_second_fault(self, powermodel, it_nodes):
        """IT second fault current at the nodes ``it_nodes`` (ADR 0039).

        Zs is the phase to PE loop of the minimum L-G case, with the IT
        sources taken as solidly earthed:

        * start from pandapower's impedances,
        * remove the neutral earthing impedance 3*Zn where one transformer
          feeds the zone,
        * add the return path correction for RB = 0.

        I_2nd = c_min*U/(2*Zs). Where the IT source distributes the neutral
        U0 replaces U; the neutral is then taken with the impedance of the PE
        loop.

        Adds the node results ``ikss_ka_2nd_min`` and ``it_exposed_parts``.
        Returns ``{gnode: {'i_ka', 'interconnected', 'r_a', 'vn_kv',
        'i_sym_min_ka'}}``."""
        _it_nodes, neutral_distributed, neutral_impedance = self.second_fault_inputs()
        results = dict()
        nodes = {g for g in it_nodes if g in powermodel.lg_min_impedances}
        if not nodes:
            return results

        # Step 1: return path of the second fault in each IT zone
        node_vn_kv = {g: value[3] for g, value in powermodel.lg_min_impedances.items()}
        paths = returnpath.it_second_fault(self.network, node_vn_kv, powermodel.f_hz,
                                           powermodel.soil_resistivity, nodes, self.default_system)

        # Step 2: fault current from the corrected loop impedance
        for node, path in paths.items():
            z1, z0, c_min, vn_kv = powermodel.lg_min_impedances[node]
            z_s = abs(2*z1 + z0 + path['dz0'] - neutral_impedance.get(node, 0))/3
            if not z_s:
                continue
            u_kv = vn_kv/math.sqrt(3) if node in neutral_distributed else vn_kv
            i_ka = c_min*u_kv/(2*z_s)
            node_result = powermodel.node_results.setdefault(node, dict())
            i_sym = node_result.get('ikss_ka_3ph_min')
            results[node] = {'i_ka': i_ka, 'interconnected': path['interconnected'], 'r_a': path['r_a'],
                             'vn_kv': vn_kv, 'i_sym_min_ka': i_sym['value'] if i_sym else None}
            node_result['ikss_ka_2nd_min'] = get_field_dict(
                'float', 'Isc (IT 2nd fault, min)', 'kA', i_ka, decimal=2)
            node_result['it_exposed_parts'] = get_field_dict(
                'str', 'IT exposed parts', '', 'Interconnected' if path['interconnected'] else 'In groups')
        return results

    # IT second fault (ADR 0039)

    def second_fault_inputs(self):
        """Inputs of :meth:`run_it_second_fault` as
        ``(it_nodes, neutral_distributed, neutral_impedance)``.

        * ``it_nodes``: all IT nodes.
        * ``neutral_distributed``: IT nodes of zones whose IT source carries
          the neutral to the loads.
        * ``neutral_impedance``: 3*Zn of the neutral earthing impedance, to
          remove where one transformer feeds the zone (the second fault is
          taken with the source neutral solidly earthed)."""
        net = self.network
        it_nodes = set(node for node, system in self.node_system.items() if system == 'IT')
        neutral_distributed = set()
        neutral_impedance = dict()
        for zone in self.zones:
            nodes = set(node for node in zone['nodes'] if node in it_nodes)
            it_anchors = [anchor for anchor in zone['anchors'] if anchor.system == 'IT']
            if not nodes or not it_anchors:
                continue
            if any(net.base_elements[anchor.ekey].fields['neutral_distributed']['value'] for anchor in it_anchors):
                neutral_distributed |= nodes
            if len(zone['anchors']) == 1:
                element = net.base_elements[it_anchors[0].ekey]
                z_n = element.neutral_impedance() if hasattr(element, 'neutral_impedance') else 0
                if z_n:
                    neutral_impedance.update({node: 3*z_n for node in nodes})
        return it_nodes, neutral_distributed, neutral_impedance

    def second_fault_elements(self):
        """``{ekey: [gnode]}``: lines and loads of IT zones that are checked
        for the second fault (E-17, E-18) instead of the disconnection rules.
        The gnodes are where the fault current is taken."""
        net = self.network
        results = dict()
        for ekey, element in sorted(net.base_elements.items()):
            if element.code not in constants.LINE_ELEMENT_CODES + constants.LOAD_ELEMENT_CODES:
                continue
            if self.element_system(ekey) != 'IT':
                continue
            nodes = net.get_check_nodes(ekey)
            if nodes and all(node in self.second_fault for node in nodes):
                results[ekey] = nodes
        return results

    # Results shown in the inspector and the report

    def update_results(self, node_voltage, frequency_hz):
        """Add the earthing results to the elements' ``res_fields``.

        Every element gets its earthing system, lines and loads their
        disconnection time limit, and IT busbars their first-fault result.
        Returns ``{ekey: limit_s}`` of the lines and loads."""
        net = self.network
        self._node_voltage = node_voltage
        limits = dict()

        # Step 1: system of every element, time limit of lines and loads
        for ekey, element in net.base_elements.items():
            if element.code in constants.NON_ELEMENT_CODES or self.element_node(ekey) is None:
                continue
            res = element.res_fields
            res['earthing_system'] = get_field_dict('str', 'Earthing system', '', self.system_label(ekey))
            if element.code in constants.LINE_ELEMENT_CODES + constants.LOAD_ELEMENT_CODES:
                limit, basis = self.disconnection_limit(ekey, node_voltage(self.element_node(ekey)))
                limits[ekey] = limit
                res['disc_time_limit'] = get_field_dict('float', 'Disconnection time limit', 's', limit)
                res['disc_time_basis'] = get_field_dict('str', 'Disconnection time limit basis', '', basis)
            # Fault onto a return conductor connected at the source end only
            # (ADR 0046): the disconnection check of the line uses it
            if ekey in self.line_faults:
                i_max, i_min = self.line_faults[ekey]
                res['ikss_ka_1ph_ret_max'] = get_field_dict('float', 'Isc (L-G onto return conductor, max)', 'kA',
                                                            i_max, decimal=2, tooltip=TOOLTIP_RETURN_FAULT_MAX)
                res['ikss_ka_1ph_ret_min'] = get_field_dict('float', 'Isc (L-G onto return conductor, min)', 'kA',
                                                            i_min, decimal=2, tooltip=TOOLTIP_RETURN_FAULT_MIN)

        # Step 2: IT first fault at the IT check points
        self.it_results = self.it_first_fault(frequency_hz, node_voltage)
        for ekey, result in self.it_results.items():
            res = net.base_elements[ekey].res_fields
            res['it_c_total_uf'] = get_field_dict('float', 'IT: capacitance to earth', 'uF', round(result['c_total_uf'], 6))
            if result['id_a'] is not None:
                res['it_id_a'] = get_field_dict('float', 'IT: first fault current Id', 'A', round(result['id_a'], 6))
                res['it_u_touch_v'] = get_field_dict('float', 'IT: touch voltage RA x Id', 'V', round(result['u_touch_v'], 6))
            else:
                res['it_id_a'] = get_field_dict('str', 'IT: first fault current Id', 'A', 'Not verifiable')

        # Step 3: transformer results of an HV earth fault (ADR 0045) and the
        # HV share of an LV earth fault (C10)
        self.add_transformer_results()
        return limits

    def add_transformer_results(self):
        """Results of HV earth faults (ADR 0062, ADR 0064) and the HV share
        of an LV L-G fault (C10):

        * HV nodes: UE permissible (UTp, rule E-14), next to UE;
        * LV nodes in the substation (the transformer's LV node, the nodes
          joined to it by switching devices and the busbars on RE): U1 and
          *U1/U2 permissible* (E-22);
        * other LV busbars: Uf with UTp (E-15), U2 and *U1/U2 permissible*
          (E-22);
        * each permissible value with its fault duration tF and the fault
          and device that give it;
        * transformers: the HV share of an LV fault only.

        The values go on the busbar at the node, if any, and on the node
        results, so node elements show them."""
        from .earthingrules import board_checks, hv_earth_checks  # imports this module
        net = self.network
        busbars = net.busbars_by_node()
        node_results = getattr(self, 'node_results', None)

        def put(gnode, ekeys, code, field):
            for ekey in ekeys:
                net.base_elements[ekey].res_fields[code] = dict(field)
            if node_results is not None and gnode in node_results:
                node_results[gnode][code] = dict(field)

        def put_time(gnode, ekeys, code, caption, check, tooltips):
            # The fault duration a limit is read for, and which fault and
            # device give it (ADR 0064)
            put(gnode, ekeys, code + '_t_s', get_field_dict('float', 'tF (%s)' % caption, 's', check.t_f,
                                                            decimal=2, tooltip=tooltips[0]))
            put(gnode, ekeys, code + '_basis', get_field_dict('str', 'tF basis (%s)' % caption, '', check.basis,
                                                              tooltip=tooltips[1]))

        # Step 1: UE permissible on the HV nodes that show UE
        for gnode, (check, _ekey) in hv_earth_checks(self).items():
            ekeys = busbars.get(gnode, [])
            put(gnode, ekeys, 'ue_limit_v',
                get_field_dict('float', 'UE permissible', 'V', check.limit, decimal=0, tooltip=TOOLTIP_UE_LIMIT))
            put_time(gnode, ekeys, 'ue_limit', 'UE permissible', check, (TOOLTIP_TF_UE, TOOLTIP_TF_UE_BASIS))
        # Step 2: the LV busbars and the LV nodes in the substation: U1
        # inside the substation, Uf, UTp and U2 elsewhere
        for ekey, gnode, inside, uf, us in board_checks(self):
            ekeys = busbars.get(gnode, [ekey] if ekey is not None else [])
            if inside:
                put(gnode, ekeys, 'u1_v', get_field_dict('float', 'U1', 'V', us.value, decimal=0,
                                                         tooltip=TOOLTIP_U1_BOARD))
            else:
                put(gnode, ekeys, 'uf_v', get_field_dict('float', 'Uf', 'V', uf.value, decimal=0,
                                                         tooltip=TOOLTIP_UF_BOARD))
                put(gnode, ekeys, 'u_tp_v', get_field_dict('float', 'UTp', 'V', uf.limit, decimal=0,
                                                           tooltip=TOOLTIP_UTP))
                put_time(gnode, ekeys, 'u_tp', 'UTp', uf, (TOOLTIP_TF_UTP, TOOLTIP_TF_UTP_BASIS))
                put(gnode, ekeys, 'u2_v', get_field_dict('float', 'U2', 'V', us.value, decimal=0,
                                                         tooltip=TOOLTIP_U2_BOARD))
            put(gnode, ekeys, 'u12_limit_v', get_field_dict('float', 'U1/U2 permissible', 'V', us.limit, decimal=0,
                                                            tooltip=TOOLTIP_U12_LIMIT))
            put_time(gnode, ekeys, 'u12_limit', 'U1/U2 permissible', us, (TOOLTIP_TF_U12, TOOLTIP_TF_U12_BASIS))
        # Step 3: the transformers: the HV share of an LV earth fault. U1 is
        # on the LV node of the substation, not on the transformer (ADR 0064)
        for ekey, element in net.base_elements.items():
            nodes = net.element_nodes(ekey)
            if element.code == 'element_transformer' and len(nodes) == 2 and nodes[1] in self.hv_side_factors:
                element.res_fields['lg_hv_factor'] = get_field_dict(
                    'float', 'L-G fault current share on HV side', '', self.hv_side_factors[nodes[1]], decimal=3,
                    tooltip=TOOLTIP_HV_SHARE)


def _nearest(overrides):
    """The override covering the fewest nodes (ties broken by key), or None"""
    if not overrides:
        return None
    return min(overrides, key=lambda o: (len(o.downstream), o.ekey))

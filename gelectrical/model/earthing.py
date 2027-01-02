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

:class:`EarthingModel` answers these questions:

* Which earthing system (TN-S, TN-C, TN-C-S, TT, IT) applies at each node?
  A source (grid, generator or transformer winding) sets the system of its
  zone, and a busbar can override it for everything downstream.
* What is the disconnection time limit of a line or load
  (IEC 60364-4-41 Table 41.1)?
* How high does the earth potential rise in an HV earth fault, and how
  long does the fault last?

The IT faults are in :mod:`itfaults`, the checks on HV earth faults in
:mod:`hvfaultchecks`, the results made from all of them in
:mod:`earthingresults` and the rules (E-01 to E-30) in
:mod:`earthingrules`.
"""

import logging
import math
from collections import namedtuple

from ..core import constants
from .earthnetworks import BODY, NEUTRAL
from .earthvoltages import (BASIS_NO_RETURN, coupled_voltages, earth_potentials, highest_epr, network_currents,
                            transferred_voltages)
from .protectionduty import CLEARED, NO_CURVE, FaultCurrent, carried_to, clearing_time
from .topology import CIRCUIT_DEVICE_CODES, CLEARING, RCD

log = logging.getLogger(__name__)

FINAL_LIMIT_SOCKETS_A = 63  # IEC 60364-4-41 411.3.2.2
FINAL_LIMIT_FIXED_A = 32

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


class EarthingModel:
    """Earthing system of every node of a network (ADR 0037 section 2)"""

    def __init__(self, network, project_fields, return_path=None, node_voltage=None):
        """``project_fields`` holds all project settings pages. The Earthing
        page gives the default system, UL and the Table 41.1 times. The Rules
        Check page gives the time limit for circuits above 1 kV.
        ``node_voltage(gnode)`` gives the nominal voltage (kV) of a node, or
        None; without it no voltage is known (topology only).
        ``return_path`` is the :class:`ReturnPathModel` of the network, or None
        if only the earthing systems and time limits are asked for."""
        self.network = network
        self.node_voltage = node_voltage or (lambda gnode: None)
        self.settings = {code: field['value'] for code, field in project_fields['Earthing'].items()}
        self.max_disc_time = project_fields['Rules Check']['max_disc_time']['value']
        self.frequency_hz = project_fields['Simulation']['grid_frequency']['value']
        self.default_system = self.settings['default_earthing_system']
        self.return_path = return_path

        # Filled by resolve()
        # [{'nodes', 'anchors', 'system', 'conflict'}]; see resolve(). ``anchors`` are the sources (Anchor) in service,
        # or all sources of the zone if none is in service
        self.zones = []
        self.node_zone = dict()  # gnode -> zone index
        self.node_system = dict()  # gnode -> system (None: no source)
        self.node_origin = dict()  # gnode -> ekey of the element that sets the system
        self.overrides = dict()  # busbar ekey -> {'gnode', 'system', 'parent', 'zone', 'downstream'}

        # Filled from the line to earth run (apply_earth_faults)
        self.earth_potentials = dict()  # gnode -> earth current and EPR (ADR 0038)
        self.network_currents = dict()  # fault gnode -> {earth network uid: A into the soil} (ADR 0080)
        self.transferred = dict()  # gnode -> voltage passed on by HV earth faults (ADR 0045)
        self.transferred_by_fault = dict()  # gnode -> {HV fault gnode: voltage} (ADR 0046)
        self.transferred_phasors = dict()  # the same voltages as phasors
        self.coupled_voltages = dict()  # network uid -> {fault gnode: phasor}, if coupled through the soil (ADR 0081)
        self.hv_side_factors = dict()  # gnode -> HV share of its L-G fault current (C10)
        self.line_faults = dict()  # line ekey -> (max, min) kA of a fault onto its return conductor (ADR 0046)
        self.lg_fault_ka = dict()  # gnode -> maximum L-G fault current (kA) of the last run
        self.lasting_fault_ka = dict()  # gnode -> L-G current (kA) that lasts, where only generators feed the fault
        self.no_return_nodes = set()  # gnodes with no earth return path (ADR 0043)
        self.unsolved_nodes = set()  # gnodes whose return path could not be solved: no L-G value (ADR 0066)

        self.resolve()

    # Resolve the earthing system of each node

    def source_system(self, value):
        """System of a source field, with *Default* replaced by the project
        default"""
        return self.default_system if value == constants.EARTHING_DEFAULT else value

    def anchors(self):
        """The sources that set an earthing system (:meth:`NetworkModel.source_windings`), as :class:`Anchor`"""
        elements = self.network.base_elements
        return [Anchor(gnode, ekey, self.source_system(elements[ekey].fields['earthing_system' + suffix]['value']))
                for gnode, ekey, suffix in self.network.source_windings()]

    def busbar_overrides(self):
        """``[(ekey, gnode, system)]`` of the busbars that set their own system"""
        net = self.network
        overrides = []
        for gnode, ekeys in net.topology.busbars_by_node().items():
            for ekey in ekeys:
                value = net.base_elements[ekey].fields['earthing_system']['value']
                if value != constants.EARTHING_INHERIT:
                    overrides.append((ekey, gnode, value))
        return sorted(overrides)

    def resolve(self):
        """Fill the zones and the system of every node.

        A zone is a group of nodes connected in service without passing a
        transformer, and the places without a supply beside it
        (:meth:`NetworkTopology.supply_graph`, ADR 0108). Its system comes from
        its sources; busbar overrides change it below them."""
        import networkx as nx  # lazy: keeps networkx off the backend start path
        net = self.network
        if net.topology.zone_graph() is None:
            return
        anchors = self.anchors()
        busbar_overrides = self.busbar_overrides()
        graph = net.topology.supply_graph(tuple(anchor.node for anchor in anchors))
        for index, nodes in enumerate(sorted(nx.connected_components(graph), key=min)):
            # Step 1: the zone takes the system of its first source in service. If
            # none is in service, it keeps the system of its first source. A source
            # out of service counts nowhere else (insulation monitor, neutral)
            zone_anchors = [anchor for anchor in anchors if anchor.node in nodes]
            supplies = [anchor for anchor in zone_anchors if net.element_in_service(anchor.ekey)] or zone_anchors
            systems = set(anchor.system for anchor in supplies)
            system = supplies[0].system if supplies else None
            origin = supplies[0].ekey if supplies else None
            self.zones.append({'nodes': nodes, 'anchors': supplies, 'system': system,
                               'conflict': len(systems) > 1})

            # Step 2: find the nodes each busbar override applies to
            anchor_nodes = set(anchor.node for anchor in supplies)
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
        return self.network.topology.devices_above(ekey, RCD)

    @property
    def node_ra(self):
        """``{gnode: RA}``: earth resistance of the exposed parts at each
        node, None where they reach no earth (see
        :meth:`ReturnPathModel.electrode_resistances`)"""
        return self.return_path.electrode_resistances()

    # Disconnection time limit (ADR 0037 section 3)

    def circuit_class(self, ekey):
        """``(circuit_type, In, basis)`` of a line or load (ADR 0106).

        * An RCCB gives no overcurrent protection, so it does not start or end a circuit
          (:meth:`NetworkTopology.circuit_devices`).
        * ``In`` is the rated current of the circuit: the lowest one of the breaker or fuse at its
          start and the RCCBs from there to the element. So an RCCB never raises it. It is None
          without any of these devices on this side of the transformer.
        * A circuit type other than *Auto*, set on one of these devices, holds for all that is
          below the device in the circuit. If several have one, the nearest to the element counts."""
        net = self.network
        element = net.base_elements[ekey]

        # Step 1: find the loads and devices of the circuit
        loads = ({ekey: element} if element.code in constants.LOAD_ELEMENT_CODES
                 else net.topology.nearest_below(ekey, constants.LOAD_ELEMENT_CODES))
        above, below = net.topology.circuit_devices(ekey)
        currents = [device.fields['In']['value'] for device in above.values() if device.fields['In']['value']]
        i_n = min(currents) if currents else None

        # Step 2: a type set by hand on a device above wins, the nearest first
        manual = next((device.fields['circuit_type']['value'] for device in above.values()
                       if device.fields['circuit_type']['value'] != constants.CIRCUIT_TYPE_AUTO), None)
        if manual:
            return manual, i_n, 'circuit type set'

        # Step 3: otherwise classify from what the circuit feeds. A circuit
        # that feeds other circuits is a distribution circuit.
        if below or not loads:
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
        if vn_kv > constants.LV_LIMIT_KV:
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
            note = ''
            if circuit_type != constants.CIRCUIT_TYPE_DISTRIBUTION:
                class_text += ', above the Table 41.1 rating' if i_n else ', no protective device'
                # A device on the other side of a transformer is not one of this circuit, so the rated
                # current is not known. Tell the user when the distribution time is too long
                topology = self.network.topology
                if not i_n and topology.nearest_above(ekey, CIRCUIT_DEVICE_CODES).keys() - topology.circuit_devices(ekey)[0]:
                    sockets = circuit_type == constants.CIRCUIT_TYPE_FINAL_SOCKETS
                    class_text += ' on this side of the transformer'
                    note = '. A circuit up to %d A needs the shorter time of Table 41.1' % (
                        FINAL_LIMIT_SOCKETS_A if sockets else FINAL_LIMIT_FIXED_A)
            return (s['disc_time_%s_dist' % column],
                    '%s, %s%s: distribution time%s' % (column_text, class_text, in_text, note))

        # Step 4: the table row follows from U0
        # Behind a single-phase transformer U0 is the voltage between its two poles
        u0 = self.network.two_wire.star_vn_kv(self.element_node(ekey), vn_kv)*1000/math.sqrt(3)
        band = next((name for name, limit in U0_BAND_LIMITS if u0 <= limit), 'above')
        return (s['disc_time_%s_%s' % (column, band)],
                'Table 41.1, %s, U0 %.0f V, %s%s' % (column_text, u0, class_text, in_text))

    # Earth potential rise (ADR 0038 section 5)

    def fault_duration(self, ekey, gnode, i_ka):
        """How long an HV earth fault of ``i_ka`` (kA) at ``gnode`` lasts, as
        ``(t_f, basis)``: the time in s, and a short text that says where it
        comes from (ADR 0064).

        The first of these that is available is used:

        1. the protective devices drawn above ``ekey``,
        2. the earth fault clearing time of the grids that feed the node,
        3. the maximum disconnection time of the rules check."""
        place = self._place(gnode, ekey)

        # Step 1: no fault current, no clearing time to work out
        if not i_ka:
            return self.max_disc_time, 'No earth fault current at %s: maximum disconnection time' % place

        # Step 2: the nearest devices above that are meant to clear a fault. All
        # of them must trip, so the longest time counts. If one has no trip curve,
        # or the current is too small to trip it, the fault is not cleared. The current of a
        # generator falls while the fault lasts, and a device needs longer then
        i_ka = min(i_ka, self.lasting_fault_ka.get(gnode) or i_ka)
        fault = 'Earth fault at %s, %.2f kA' % (place, i_ka)
        topology = self.network.topology
        devices = topology.devices_above(ekey, CLEARING) if ekey else {}
        if devices:
            earth_fault = FaultCurrent(i_ka, self.node_voltage(gnode))
            duty = clearing_time(devices, {key: [carried_to(topology, earth_fault, (gnode,), key)] for key in devices})
            if duty.outcome == CLEARED:
                return duty.t_s, '%s, cleared by %s' % (fault, duty.ref)
            reason = 'no tripping curve for' if duty.outcome == NO_CURVE else 'below the curve of'
            t_f = constants.NEVER_CLEARED_S if duty.t_s is None else duty.t_s
            return t_f, '%s: %s %s, not cleared' % (fault, reason, duty.ref)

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
        busbars = net.topology.busbars_by_node().get(gnode)
        keys = [busbars[0] if busbars else ekey]
        keys += sorted((key for key in net.base_elements if gnode in (net.element_nodes(key) or ())), key=str)
        for key in keys:
            element = net.base_elements.get(key) if key is not None else None
            if element is not None and element.fields.get('ref', {}).get('value'):
                return element.fields['ref']['value']
        return 'node %s' % (gnode,)

    # Results of the line to earth short circuit (ADR 0038, 0039)

    def apply_earth_faults(self, faults):
        """Earth potential rise and the voltages passed on, from the results
        of the line to earth run (:class:`EarthFaultResult`).

        IT nodes get no earth potential rise: a first fault in IT drives
        almost no earth current."""
        it_nodes = set(node for node, system in self.node_system.items() if system == 'IT')
        corrections = faults.corrections
        self.lg_fault_ka = dict(faults.fault_ka)
        self.lasting_fault_ka = dict(faults.lasting_ka)
        self.line_faults = dict(faults.line_fault_ka)
        # Nodes with no earth return path, whose L-G current was set to 0.
        # Zones fed only by isolated neutrals (IT first fault) are expected
        # to have none and are not listed.
        self.no_return_nodes = {node for node, entry in corrections.items()
                                if entry.get('basis') == BASIS_NO_RETURN and self.lg_fault_ka.get(node) == 0}
        self.unsolved_nodes = {node for node, entry in corrections.items() if entry.get('unsolved')}
        if self.lg_fault_ka:
            not_it = {g: entry for g, entry in corrections.items() if g not in it_nodes}
            self.earth_potentials = self.run_earth_potentials(not_it, exclude=it_nodes)
            self.network_currents = network_currents(not_it, self.lg_fault_ka)
            self.coupled_voltages = coupled_voltages(self.return_path.earth_model.couplings, self.network_currents)
            self.transferred_phasors = self.run_transferred_voltages(corrections)
            self.transferred_by_fault = {node: {fault: abs(voltage) for fault, voltage in values.items()}
                                         for node, values in self.transferred_phasors.items()}
            self.transferred = {node: max(values.values()) for node, values in self.transferred_by_fault.items()}
            self.add_hv_side_factors()

    def add_hv_side_factors(self):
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
                if node in self.lg_fault_ka:
                    self.hv_side_factors[node] = factor

    def run_earth_potentials(self, corrections, exclude=()):
        """Earth current and earth potential rise (EPR) of the earthed nodes
        (ADR 0038 sections 3 and 5).

        Earthed nodes are busbars with an electrode and sources earthed
        through RB. The values come from the return path current split for
        the maximum L-G current of the faults in ``corrections``. Nodes in
        ``exclude`` get no results.

        Returns ``{gnode: {'epr_v', 'i_e_ka', 'epr_received_v', 'i_k1_ka'}}``."""
        results = earth_potentials(corrections, self.lg_fault_ka)
        for node, result in list(results.items()):
            if node in exclude:
                del results[node]
                continue
            result['i_k1_ka'] = self.lg_fault_ka.get(node)
        return results

    def network_potentials(self):
        """``{network uid: V}``: the worst earth potential rise (EPR) of each
        earth network, for the earthing overlay (ADR 0047 section 7, C29).

        A network takes the highest EPR, for a fault at the node or at
        other nodes, of the nodes that it is connected to. One that is coupled
        to others through the soil takes its highest voltage for a fault
        anywhere, as a fault in another zone can raise it too. Networks that no
        node with an EPR result reaches (joined only by earth links, IT
        nodes, no analysis) get no value."""
        if not self.earth_potentials:
            return {}
        model = self.return_path.earth_model
        results = {}
        for gnode, result in self.earth_potentials.items():
            # Step 1: the node's EPR is the voltage of the networks of its
            # exposed parts. Only where it has none (a source neutral earthed
            # alone) is it the voltage of the neutral's network.
            connections = model.at_node(gnode, BODY) or model.at_node(gnode, NEUTRAL)
            epr = highest_epr(result)
            # Step 2: keep the highest value of each network
            for connection in connections:
                uid = connection.network
                results[uid] = max(results.get(uid, 0.0), epr)
        for uid, voltages in self.coupled_voltages.items():
            results[uid] = max(results.get(uid, 0.0), *map(abs, voltages.values()))
        return results

    def run_transferred_voltages(self, corrections):
        """Voltage that HV earth faults pass on to the LV return conductors
        through a shared substation earth RE (ADR 0045).

        Only faults above 1 kV count. Returns ``{gnode: {fault gnode: V}}`` (phasors)."""
        corrections = {g: entry for g, entry in corrections.items()
                       if (self.node_voltage(g) or 0) > constants.LV_LIMIT_KV}
        return transferred_voltages(corrections, self.lg_fault_ka)


def _nearest(overrides):
    """The override covering the fewest nodes (ties broken by key), or None"""
    if not overrides:
        return None
    return min(overrides, key=lambda o: (len(o.downstream), o.ekey))

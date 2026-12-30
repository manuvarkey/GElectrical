#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
# itfaults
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

"""Faults in IT systems (ADR 0037 section 4, ADR 0039).

* The *first fault* to earth drives only a small current through the
  capacitance of the network. The installation stays in service if the
  touch voltage it causes is low (rule E-11).
* A *second fault*, on another phase, is a short circuit through the
  protective conductors, which the devices must clear (E-17, E-18).

:class:`ItFaults` calculates both. It gets the earthing systems from an
:class:`earthing.EarthingModel`. The results are written elsewhere, in
``earthingresults.py``.
"""

import functools
import math
from dataclasses import replace

from ..core import constants
from .protectionduty import LINE_EARTH, LINE_LINE, NodeFaults, carried_to, fault_of
from .ruleinfo import MissingData

# Missing data where the exposed parts have no way to earth (E-18)
NO_EARTH = 'earth connection of the exposed parts (protective conductor or earth electrode)'


class ItFaults:
    """First and second faults of the IT parts of a network.

    ``results`` are the :class:`StudyResults` of the runs. Without a line to
    earth run there is no second fault."""

    def __init__(self, earthing, results=None):
        self.earthing = earthing
        self.network = earthing.network
        # Second fault at each IT node, {gnode: result}, see _second_fault
        self.second = self._second_fault(results)

    # First fault (ADR 0037 section 4)

    @functools.cached_property
    def first(self):
        """First-fault current and touch voltage at each IT check point:
        ``{busbar or source ekey: result}`` with the keys ``c_total_uf``,
        ``id_a`` (None: not verifiable), ``u_touch_v`` and ``r_a``."""
        net = self.network
        node_voltage = self.earthing.node_voltage
        omega = 2*math.pi*self.earthing.frequency_hz
        busbars = net.topology.busbars_by_node()
        results = dict()
        for zone in self.earthing.zones:
            it_nodes = set(node for node in zone['nodes'] if self.earthing.node_system.get(node) == 'IT')
            if not it_nodes:
                continue

            # Step 1: capacitance to earth of the in-service lines of the IT part
            c_lines_nf = 0
            for ekey, element in net.base_elements.items():
                fields = element.fields
                if element.code in constants.LINE_ELEMENT_CODES and net.element_in_service(ekey):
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
                if hasattr(element, 'neutral_impedance'):
                    z_n = element.neutral_impedance()
                    if z_n:
                        admittance += 1/z_n
            c_total_uf = c_lines_nf*1e-3 + c_leak_uf
            # A two-wire circuit has two poles. The fault earths one of them, and the current
            # is that of the other pole. The worst place of the insulation monitor is
            # there too. Both poles carry the voltage at RA
            two_wire = self._two_wire(it_nodes)
            admittance += 1j*(1 if two_wire else 3)*omega*c_total_uf*1e-6
            other_pole = 1j*omega*c_total_uf*1e-6 if two_wire else 0
            vn_kv = next((node_voltage(node) for node in sorted(it_nodes) if node_voltage(node)), None)

            # Step 3: check at the busbars of the IT part, else at its sources
            points = sorted((ekey, gnode) for gnode, ekeys in busbars.items() if gnode in it_nodes for ekey in ekeys)
            if not points:
                points = [(anchor.ekey, anchor.node) for anchor in zone['anchors'] if anchor.node in it_nodes]

            # Step 4: Id = U0/|Z + RA| and the touch voltage RA*Id at each point
            for ekey, node in points:
                r_a = self.earthing.node_ra.get(node)
                result = {'c_total_uf': c_total_uf, 'r_a': r_a, 'id_a': None, 'u_touch_v': None}
                if abs(admittance) > 0 and r_a is not None and vn_kv:
                    u0 = net.two_wire.star_vn_kv(node, vn_kv)*1000/math.sqrt(3)
                    i_d = u0/abs((1 + r_a*other_pole)/admittance + r_a)
                    result['id_a'] = i_d
                    result['u_touch_v'] = r_a*i_d
                results[ekey] = result
        return results

    # Second fault (ADR 0039)

    def _second_fault(self, study_results):
        """The second fault current at each IT node (ADR 0039).

        The current flows from one phase through the protective conductor to
        another phase, which is twice the loop of a normal L-G fault. So
        I = c_min*U/(2*Zs), where Zs is the impedance of the phase and protective
        conductor loop.

        Zs is taken from the smallest L-G fault, as if the IT source were solidly
        earthed:

        * start from pandapower's impedances,
        * add the correction of the return path model for RB = 0. It also takes
          out an impedance between the neutral point of a source and earth.

        If the neutral is distributed, the second fault may be on the neutral. U0
        then replaces U, and the neutral is assumed to have the same loop
        impedance as the protective conductor.

        Exposed parts that reach neither the source nor an electrode are connected
        to no earth. Their fault has no loop that could be worked out, so the
        current is None: any value would be that of an ideal earth (C115).

        Returns ``{gnode: {'i_ka', 'interconnected', 'r_a', 'vn_kv',
        'i_sym_min_ka', 'by_neutral'}}`` (``by_neutral``: the current returns
        by the neutral, not by a second phase)."""
        if study_results is None or study_results.earth_faults is None:
            return {}
        faults = {gnode: fault for gnode, fault in study_results.earth_faults.nodes.items() if fault.vn_kv}
        it_nodes, neutral_distributed = self._second_fault_inputs()
        results = dict()
        nodes = {g for g in it_nodes if g in faults}
        if not nodes:
            return results

        # Step 1: return path of the second fault in each IT zone
        node_vn_kv = {g: fault.vn_kv for g, fault in faults.items()}
        paths = self.earthing.return_path.it_second_fault(node_vn_kv, nodes)

        # Step 2: fault current from the corrected loop impedance
        for node, path in paths.items():
            fault, vn_kv = faults[node], faults[node].vn_kv
            z_s = abs(2*fault.z1_min + fault.z0_min + path['dz0'])/3
            if not z_s:
                continue
            # In a two-wire circuit the second fault is on the other pole
            star_vn_kv = self.network.two_wire.star_vn_kv(node, vn_kv)
            u_kv = star_vn_kv/math.sqrt(3) if node in neutral_distributed else vn_kv
            earthed = path['interconnected'] or path['r_a'] is not None
            i_ka = fault.c_min*u_kv/(2*z_s) if earthed else None
            results[node] = {'i_ka': i_ka, 'interconnected': path['interconnected'], 'r_a': path['r_a'],
                             'vn_kv': vn_kv, 'i_sym_min_ka': NodeFaults(study_results.node_results.get(node)).ik3_min,
                             'by_neutral': node in neutral_distributed}
        return results

    def _second_fault_inputs(self):
        """Inputs of :meth:`_second_fault` as ``(it_nodes, neutral_distributed)``: all
        IT nodes, and those of zones whose IT source carries the neutral to
        the loads."""
        net = self.network
        it_nodes = set(node for node, system in self.earthing.node_system.items() if system == 'IT')
        neutral_distributed = set()
        for zone in self.earthing.zones:
            nodes = set(node for node in zone['nodes'] if node in it_nodes)
            it_anchors = [anchor for anchor in zone['anchors'] if anchor.system == 'IT']
            if not nodes or not it_anchors:
                continue
            if self._two_wire(nodes) or any(net.base_elements[anchor.ekey].fields['neutral_distributed']['value']
                                            for anchor in it_anchors):
                neutral_distributed |= nodes
        return it_nodes, neutral_distributed

    def _two_wire(self, nodes):
        """True for the nodes of a circuit behind a single-phase transformer"""
        return any(self.network.two_wire.of_node(node) is not None for node in nodes)

    @functools.cached_property
    def second_elements(self):
        """The lines and loads in IT systems that are checked for the second fault
        (E-17, E-18) and not by the normal disconnection rules, as ``{ekey:
        gnodes}``. The gnodes are the nodes at which the fault is assumed."""
        net = self.network
        results = dict()
        for ekey, element in sorted(net.base_elements.items()):
            if element.code not in constants.LINE_ELEMENT_CODES + constants.LOAD_ELEMENT_CODES:
                continue
            if self.earthing.element_system(ekey) != 'IT':
                continue
            nodes = net.topology.check_nodes(ekey)
            if nodes and all(node in self.second for node in nodes):
                results[ekey] = nodes
        return results

    def second_vn_kv(self, ekey):
        """The voltage (kV) of the second fault of an element in
        :attr:`second_elements`: that of its first fault node. None for any
        other element."""
        nodes = self.second_elements.get(ekey)
        return self.second[nodes[0]]['vn_kv'] if nodes else None

    def second_at(self, ekey, device_key):
        """The second fault of an element in :attr:`second_elements`, as a device
        above it sees it (:class:`FaultCurrent`).

        The smallest fault current of its nodes is used. It flows in two phases,
        or in one phase and the neutral if the neutral is distributed. Raises
        :class:`ruleinfo.MissingData` where a node has no fault current."""
        nodes = self.network.topology.check_nodes(ekey)
        faults = [self.second[node] for node in nodes]
        if any(fault['i_ka'] is None for fault in faults):
            raise MissingData(NO_EARTH)
        i_ka = min(min(f['i_ka'], f['i_sym_min_ka'] or f['i_ka']) for f in faults)
        phases = LINE_EARTH if any(f['by_neutral'] for f in faults) else LINE_LINE
        # Both faults are to earth, mostly in two circuits. If the device feeds only one of
        # them, it carries the current of one phase, which an earth fault release detects. If it
        # feeds both, their currents add up to 0 there
        topology = self.network.topology
        fault = replace(fault_of(phases, i_ka, faults[0]['vn_kv']), earth_fault=topology.feeds_one_circuit(device_key))
        return carried_to(topology, fault, nodes, device_key)

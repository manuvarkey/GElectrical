#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
# faults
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

"""Short circuit studies: faults between the phases, and line to earth faults.

**Generators in the line to earth fault** (ADR 0084). A generator takes part in
the zero sequence with its own X0 and neutral impedance, for which the engine
puts a grid in its place (:func:`with_equivalent_grids`). One with an isolated
neutral carries no zero-sequence current: it feeds the fault through its
other sequences only. The same holds for a transformer or grid with an isolated
neutral beside an earthed source (:func:`open_neutrals`, C101).

**The smallest fault** takes a smaller current of each generator than the largest one, as its
current falls while the fault lasts (:mod:`generatorfaults`, ADR 0094)."""

import logging
import math

from ...core import constants
from ..earthnetworks import neutral_isolated
from ..noresult import NoResult
from ..powerengine.shortcircuit import earth_fault_obstacles, run_short_circuit, voltage_factors, with_equivalent_grids
from ..powerengine.sourcenetwork import source_network
from ..studyresults import EarthFault, EarthFaultResult, NeutralFault, SymmetricalFault, SymmetricalFaultResult

from .generatorfaults import generator_faults
from .twowirefaults import TwoWireFaults

log = logging.getLogger(__name__)

GENERATOR = 'element_generator'


class SymmetricalFaultStudy:
    """Three phase and line to line faults of ``power_network``
    (:class:`PowerNetwork`) with ``settings`` (:class:`FaultSettings`)"""

    def __init__(self, power_network, settings):
        self.power_network = power_network
        self.settings = settings

    def run(self):
        """The :class:`SymmetricalFaultResult`"""
        # Line to line fault, minimum case: the lowest fault where no L-G
        # fault can occur (IT, 3-wire feeders, MV with high-impedance
        # earthing), used for Ik min of the protection devices (ADR 0059
        # addendum A2). Run first, so that the network keeps the three phase
        # results of the runs below.
        power_network, tolerance = self.power_network, self.settings.lv_tol_percent
        sources = generator_faults(power_network)
        net = with_equivalent_grids(power_network, (), tolerance, currents=sources.currents['min'], x2=sources.x2['min'])
        ll_min = run_short_circuit(power_network, '2ph', 'min', self.settings, net=net)
        largest = run_short_circuit(power_network, '3ph', 'max', self.settings, peak=True)
        net = with_equivalent_grids(power_network, (), tolerance, currents=sources.currents['min'])
        smallest = run_short_circuit(power_network, '3ph', 'min', self.settings, peak=True, net=net)
        return SymmetricalFaultResult({gnode: SymmetricalFault(
            ik3_max=fault.ikss_ka, ik3_min=smallest[gnode].ikss_ka, ip3_max=fault.ip_ka, ik2_min=ll_min[gnode].ikss_ka,
            z1_max=fault.z1, z1_min=smallest[gnode].z1) for gnode, fault in largest.items()}, sources.unknown)


def generators_to_replace(network, return_path):
    """Keys of the generators in service that take part with their X0 in the L-G fault.

    An isolated neutral is left open, with one exception: an LV system where
    every neutral is isolated (IT). The current of its first earth fault is 0
    whatever X0 is, but the second fault is worked out from the same run with the
    source taken as solidly earthed (ADR 0039), and that needs X0.

    ``return_path`` is the :class:`ReturnPathModel` of the network."""
    elements = network.base_elements
    in_service = network.in_service_keys()
    generators = [(node, ekey) for node, ekey, _suffix in network.source_windings()
                  if elements[ekey].code == GENERATOR and ekey in in_service]
    if not generators:
        return set()
    earthed_nodes = return_path.earthed_source_nodes()
    return {ekey for node, ekey in generators
            if not neutral_isolated(elements[ekey])
            or (node not in earthed_nodes and elements[ekey].fields['vn_kv']['value'] <= constants.LV_LIMIT_KV)}


def open_neutrals(network, return_path):
    """Keys of the transformers and grids in service with an isolated neutral beside a source with an earthed
    one. pandapower would count their zero-sequence impedance as well.

    Where all neutrals are isolated they stay as they are: the first earth fault has no current
    in any case, and the second one is worked out from this run (see :func:`generators_to_replace`)."""
    elements, in_service = network.base_elements, network.in_service_keys()
    earthed_nodes = return_path.earthed_source_nodes()
    return {ekey for node, ekey, suffix in network.source_windings()
            if ekey in in_service and elements[ekey].code in ('element_transformer', 'element_grid')
            and node in earthed_nodes and neutral_isolated(elements[ekey], suffix)}


def corrected_earth_fault(fault, correction, c, vn_kv):
    """Line to earth fault current (kA) from the impedances of ``fault``
    (:class:`BusFault`) with ``correction`` (complex, Ohm) added to Z0. ``c`` is
    the voltage factor and ``vn_kv`` the nominal voltage (:meth:`TwoWireCircuits.star_vn_kv`)."""
    r0 = fault.z0.real + correction.real
    x0 = fault.z0.imag + correction.imag
    z_eff = ((fault.z1.real*2 + r0)**2 + (fault.z1.imag*2 + x0)**2)**0.5
    return c*vn_kv/((3**0.5)*z_eff)*3


class EarthFaultStudy:
    """Line to earth faults of ``power_network`` (:class:`PowerNetwork`) with
    ``settings`` (:class:`FaultSettings`).

    pandapower's zero-sequence impedance at each node is corrected for the
    earth electrodes and return conductors with ``return_path``, the
    :class:`ReturnPathModel` of the network (ADR 0038)."""

    def __init__(self, power_network, settings, return_path):
        self.power_network = power_network
        self.settings = settings
        self.return_path = return_path

    def run(self):
        """The :class:`EarthFaultResult`"""
        network, obstacles = self.power_network.network, earth_fault_obstacles(self.power_network)
        if obstacles:
            no_group = any(network.base_elements[ekey].code == 'element_transformer' for ekey in obstacles)
            raise NoResult('The line to ground short circuit cannot be calculated with these elements in the drawing: %s. This '
                           'program has no zero sequence impedance for them. To get the other results, switch off the line to '
                           'ground short circuit.%s' % (network.names(obstacles), ' Transformers with two windings need a vector '
                                                        'group.' if no_group else ''), obstacles)

        # Step 1: pandapower's L-G results, maximum and minimum case. Generators
        # are given their own zero-sequence impedance first (ADR 0084), and in the
        # minimum case a smaller current (ADR 0094)
        power_network, tolerance = self.power_network, self.settings.lv_tol_percent
        generators = generators_to_replace(power_network.network, self.return_path)
        isolated = open_neutrals(power_network.network, self.return_path)
        sources = generator_faults(power_network)
        solved = {case: run_short_circuit(power_network, '1ph', case, self.settings, net=with_equivalent_grids(
            power_network, generators, tolerance, currents=sources.currents[case], x2=sources.x2[case],
            open_neutrals=isolated)) for case in ('max', 'min')}

        # Step 2: return path corrections of every node
        voltages = power_network.node_voltages
        node_vn_kv = {gnode: voltages[gnode] for gnode in solved['max']}
        # Zones with more than one source node need the impedances of their sources,
        # with what these have in common (ADR 0086 D3)
        needed = self.return_path.source_networks_needed(node_vn_kv)
        self.return_path.use_source_networks({
            case: [source_network(power_network, nodes, cut, case, self.settings, generators, sources.currents[case],
                                  sources.x2[case], isolated)
                   for nodes, cut in needed]
            for case in ('max', 'min')})
        # The nodes behind single-phase transformers join those of pandapower here
        circuits = TwoWireFaults(power_network.network, self.return_path, self.settings)
        circuits.add_loops(solved, node_vn_kv)
        corrections = self.return_path.corrections(node_vn_kv, circuits.unknown)

        # Step 3: fault currents with the corrected Z0
        star_vn_kv = power_network.network.two_wire.star_vn_kv
        nodes = {gnode: EarthFault(None, None, basis) for gnode, basis in circuits.unknown.items()}
        for gnode, vn_kv in node_vn_kv.items():
            correction, largest, smallest = corrections[gnode], solved['max'][gnode], solved['min'][gnode]

            # A node whose return path could not be solved gets no L-G fault
            # current, only the reason (ADR 0066 section 3). No value means no
            # check can pass on it.
            if correction.get('unsolved'):
                nodes[gnode] = EarthFault(None, None, correction['basis'])
                continue

            c_max, c_min = voltage_factors(vn_kv, tolerance)
            ik1_max = corrected_earth_fault(largest, correction['max'], c_max, star_vn_kv(gnode, vn_kv))
            ik1_min = corrected_earth_fault(smallest, correction['min'], c_min, star_vn_kv(gnode, vn_kv))
            # A node with no earth return path, or in a zone fed only by
            # isolated neutrals, drives no earth-fault current (ADR 0043).
            # A node without supply (NaN) keeps pandapower's result.
            basis = correction['basis']
            if correction.get('no_return'):
                if math.isnan(ik1_max):
                    basis = None
                else:
                    ik1_max = ik1_min = 0.0
            nodes[gnode] = EarthFault(ik1_max, ik1_min, basis, z1_max=largest.z1, z1_min=smallest.z1,
                                      z0_max=largest.z0, z0_min=smallest.z0, c_min=c_min, vn_kv=vn_kv)

        # Step 4: faults onto return conductors connected at the source end only
        line_fault_ka = self._return_conductor_faults(solved, corrections, node_vn_kv)
        # Step 5: faults between phase and neutral, from the same run
        neutral = self._neutral_faults(solved, node_vn_kv)
        neutral.update({gnode: NeutralFault(None, None, basis) for gnode, basis in circuits.unknown.items()})
        return EarthFaultResult(nodes, corrections, self.return_path, line_fault_ka, neutral, sources.unknown,
                                {gnode: nodes[gnode].ik1_min for gnode in sources.only_generators if gnode in nodes})

    def _neutral_faults(self, solved, node_vn_kv):
        """``{gnode: NeutralFault}`` of the nodes with a neutral and a supply"""
        nodes = {}
        for gnode, corrections in self.return_path.neutral_corrections(node_vn_kv).items():
            if math.isnan(abs(solved['max'][gnode].z0)):
                continue
            if corrections['max'] is None:
                nodes[gnode] = NeutralFault(None, None)
                continue
            vn_kv = node_vn_kv[gnode]
            loop_vn_kv = self.power_network.network.two_wire.star_vn_kv(gnode, vn_kv)
            # The correction of the loop counts three times in Z0
            nodes[gnode] = NeutralFault(*(corrected_earth_fault(solved[case][gnode], 3*corrections[case], c, loop_vn_kv) for case, c
                                          in zip(('max', 'min'), voltage_factors(vn_kv, self.settings.lv_tol_percent))))
        return nodes

    def _return_conductor_faults(self, solved, corrections, node_vn_kv):
        """``{line ekey: (max, min)}``: L-G current (kA) of a fault from a
        phase onto the line's own return conductor at its far end, for the
        lines whose return conductor is connected at the source end only.

        For faults at the nodes such a conductor floats and the line counts
        as an earth return line. For a fault onto the conductor itself the
        current goes out on the phase and comes back on the conductor to
        the source end node A. This is the *open-end fault place* of the
        return path model (ADR 0066, replacing the closed form of ADR 0046):
        the loop is pandapower's loop at A plus the correction of the place.
        For a single radial feed that is the corrected loop at A plus the
        line's metallic loop. A line with no single source end (fed from
        both ends) gets no value."""
        network = self.power_network.network
        # Step 1: the source end node A (one node upstream, one downstream)
        lines = dict()
        for ekey, element in network.base_elements.items():
            if element.code not in constants.LINE_ELEMENT_CODES or not hasattr(element, 'return_bonding'):
                continue
            if element.return_bonding() != 'source':
                continue
            gnodes = network.element_nodes(ekey)
            if len(gnodes) != 2:
                continue
            try:
                upstream = network.topology.nodes_above(ekey) & set(gnodes)
            except Exception:
                continue
            if len(upstream) != 1:
                continue
            (node_a,) = upstream
            (node_b,) = set(gnodes) - upstream
            if node_vn_kv.get(node_a):
                lines[ekey] = (node_a, node_b)

        # Step 2: the corrections of the open-end places
        places = self.return_path.open_end_corrections(node_vn_kv, lines)
        results = dict()
        for ekey, (node_a, _node_b) in lines.items():
            # A source end whose return path could not be solved gets no value
            if corrections[node_a].get('unsolved'):
                continue
            # A source end with no earth return path drives no fault current
            if corrections[node_a].get('no_return'):
                results[ekey] = (0.0, 0.0)
                continue
            if ekey not in places:
                continue
            # Step 3: pandapower's loop at A plus the correction of the place
            vn_kv = node_vn_kv[node_a]
            values = []
            for case, c in zip(('max', 'min'), voltage_factors(vn_kv, self.settings.lv_tol_percent)):
                fault = solved[case][node_a]
                z_loop = (2*fault.z1 + fault.z0)/3 + places[ekey][case]
                if math.isnan(abs(z_loop)) or abs(z_loop) == 0:
                    values = None
                    break
                values.append(c*network.two_wire.star_vn_kv(node_a, vn_kv)/(3**0.5)/abs(z_loop))
            if values:
                results[ekey] = tuple(values)
        return results

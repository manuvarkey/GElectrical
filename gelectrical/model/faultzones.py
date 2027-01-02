#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
# faultzones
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

"""The fault currents a protective device meets (ADR 0059 addendum A2).

:class:`FaultZones` answers for each protection device:

- **Ik max**, the largest fault current at its terminals. Selectivity with
  the device above is checked up to this current.
- **Ik min**, the lowest fault current in the zone it protects. The zone
  starts at the load side of the device and ends at the far ends of the
  circuit or at the next protection device. The device must still trip for
  this small fault, so the disconnection rules use it.

The earthing decides which types of fault are counted. In an IT system, after
a 3-wire feeder and in an MV system with a high impedance neutral, an earth
fault drives only a small current, or has no conductor to return on. These
devices are not meant to clear it, so only the line to line fault is counted
there.

Where the circuit has a neutral, the fault between phase and neutral counts as well,
in every earthing system (ADR 0091). It is not a fault to earth.

A zone ends only at a device that has a trip curve. A device without one (for
example a plain contactor) does not clear faults, so the zone of the device
above it continues past it.
"""

import functools

from ..core import constants
from ..core.protection import releases
from .protectionduty import (LINE_EARTH, LINE_LINE, LINE_NEUTRAL, NodeFaults, largest, largest_fault,
                             node_faults)
from .supplysides import SupplySides
from .topology import CLEARING

# Neutral earthing of an MV source that keeps the earth fault current small.
# L-G faults of such a system are not counted for Ik min (ADR 0059 addendum A2)
HIGH_IMPEDANCE_NEUTRALS = (constants.NEUTRAL_IMPEDANCE, constants.NEUTRAL_ISOLATED)
# Earthing systems whose Ik min is the L-L fault alone
LL_ONLY_SYSTEMS = ('IT',)
PARTS_NOT_KNOWN = ('part of the fault current that flows through each of these devices, which feed the fault together:'
                   ' %s')


class FaultZones:
    """Ik max and Ik min of the protection devices of a network.

    ``node_results`` is ``{gnode: result fields}`` of the analysis and
    ``earthing`` its earthing model. Without an earthing model, L-G faults are
    counted at every node except after a 3-wire feeder. ``supply_sides``
    (:class:`supplysides.SupplySides`) has the devices that are fed from both sides.

    Each value is calculated when it is first asked for, and then kept."""

    def __init__(self, network, node_results, earthing=None, supply_sides=None):
        self.network = network
        self.node_results = node_results
        self.earthing = earthing
        self.supply_sides = supply_sides or SupplySides(network)
        self._zone_faults = dict()

    def ik_max(self, ekey):
        """Ik max (kA) of a protection device: the largest fault at its terminals
        that can occur on its circuit (:attr:`NodeFaults.ik_max`), or None. For a device that is
        fed from both sides it is the larger current of the two that can flow through it."""
        sides = self.supply_sides.of(ekey)
        if sides:
            return largest(side.context.fault_zones.ik_max(side.ekey) for side in sides)
        return largest_fault(node_faults(self.node_results, set(self.network.element_nodes(ekey)),
                                         self.network.base_elements[ekey]))

    @functools.cached_property
    def zone_of(self):
        """``{gnode: frozenset of the nodes of its zone}``.

        The network is split at every protection device with a trip curve and
        at every transformer. Each part that is still connected is one zone,
        protected by the device that feeds it."""
        return {node: zone for zone in self.network.topology.zones(cut_keys=self._zone_ends) for node in zone}

    @functools.cached_property
    def _zone_ends(self):
        """The devices with a line curve, where the zones of :attr:`zone_of` end"""
        return frozenset(ekey for ekey, element in self.network.base_elements.items()
                         if element.code in constants.PROTECTION_ELEMENT_CODES
                         and getattr(element, 'line_protection_model', None) is not None)

    @functools.cached_property
    def _earth_zone_of(self):
        """The same zones for earth faults: they also end at a device that has
        only a ground protection curve, for example an RCCB"""
        return {node: zone for zone in self.network.topology.zones(cut_keys=self._earth_zone_ends) for node in zone}

    @functools.cached_property
    def _earth_zone_ends(self):
        """The devices where the zones of :attr:`_earth_zone_of` end"""
        return frozenset(ekey for ekey, element in self.network.base_elements.items()
                         if element.code in constants.PROTECTION_ELEMENT_CODES and releases(element))

    def nodes_fed_by(self, ekey, earth_fault=False):
        """The nodes whose faults flow through a line and are cleared above it: from its
        load side to the next protection device or transformer. For an earth fault an RCCB
        ends this part too. A smaller fault on a thin branch heats the line before it as well."""
        return self.network.topology.nodes_beyond(ekey, self._earth_zone_ends if earth_fault else self._zone_ends)

    def earth_fault_range(self, ekey):
        """``(smallest, largest, reason)``: the L-G fault currents (kA) in the
        zone that a device protects, for the earth fault selectivity (ADR 0076).

        ``reason`` is empty, or says why there is no range: ``'unknown'`` (a
        return path could not be solved), ``'not counted'`` (:meth:`earth_fault_not_counted`
        everywhere) or ``'none'`` (no current flows)."""
        # Step 1: the nodes of the zone where L-G faults count. The largest
        # fault is at the terminals of the device.
        terminals = set(self.network.element_nodes(ekey))
        nodes = set()
        for gnode in self.network.topology.sides(ekey).load or terminals:
            nodes |= self._earth_zone_of.get(gnode, {gnode})
        if any(self.lg_unknown(gnode) for gnode in nodes):
            return None, None, 'unknown'
        counted = {gnode for gnode in nodes if not self.earth_fault_not_counted(gnode)}
        if not counted:
            return None, None, 'not counted'
        # Step 2: the currents. A fault with no way back (0 kA) trips nothing.
        lowest = [self.node_min_faults(gnode).get(LINE_EARTH) for gnode in counted]
        lowest = [value for value in lowest if value]
        top = largest(node.ik1_max for node in node_faults(
            self.node_results, {gnode for gnode in terminals if not self.earth_fault_not_counted(gnode)} or counted))
        if not lowest or not top:
            return None, None, 'none'
        return min(lowest), top, ''

    @functools.cached_property
    def _three_wire_nodes(self):
        """Nodes at the far end of 3-wire feeders, which are cables without a
        protective conductor and without a neutral. An L-G fault has no
        conductor to return on there, so it is not counted."""
        nodes = set()
        for ekey, element in self.network.base_elements.items():
            fields = element.fields
            if (element.code == 'element_line_cable' and fields.get('cpe', {}).get('value') == 'None'
                    and not fields.get('neutral_xsec', {}).get('value')):
                nodes |= self.network.topology.sides(ekey).load
        return nodes

    def _source_neutral(self, anchor):
        """Neutral earthing of the source or transformer winding that sets the
        earthing system (``anchor``), or None if it is not known"""
        net = self.network
        element = net.base_elements.get(anchor.ekey)
        if element is None:
            return None
        # A three-winding transformer has one field for each secondary winding
        suffix = ''
        if element.code == 'element_transformer3w':
            gnodes = net.element_nodes(anchor.ekey)
            suffix = '_mv' if len(gnodes) == 3 and anchor.node == gnodes[1] else '_lv'
        return element.fields.get('neutral_earthing' + suffix, {}).get('value')

    def earth_fault_not_counted(self, gnode):
        """True where the L-G fault is not one that the devices are meant to clear, so
        that it does not count for Ik min"""
        earthing = self.earthing
        # Case 1: an IT system
        if earthing is not None and earthing.node_system.get(gnode) in LL_ONLY_SYSTEMS:
            return True
        # Case 2: the far end of a 3-wire feeder
        if gnode in self._three_wire_nodes:
            return True
        # Case 3: an MV system where every source has an isolated neutral or
        # one earthed through an impedance. One solidly earthed source is
        # enough for a large L-G fault current.
        vn_kv = NodeFaults(self.node_results.get(gnode)).vn_kv
        if earthing is not None and vn_kv and vn_kv > constants.LV_LIMIT_KV and gnode in earthing.node_zone:
            anchors = earthing.zones[earthing.node_zone[gnode]]['anchors']
            neutrals = [self._source_neutral(anchor) for anchor in anchors]
            neutrals = [n for n in neutrals if n is not None]
            return bool(neutrals) and all(n in HIGH_IMPEDANCE_NEUTRALS for n in neutrals)
        return False

    @functools.cached_property
    def _line_fault_nodes(self):
        """``{gnode: kA}`` at the far end of lines whose return conductor
        (armour, screen) is connected at the source end only.

        A phase can touch that conductor at the far end, and the current then
        returns on it. This lowest fault current is used at the far node in
        place of the normal L-G fault current (ADR 0046)."""
        line_faults = self.earthing.line_faults if self.earthing is not None else {}
        found = dict()
        for ekey, (_i_max, i_min) in line_faults.items():
            if ekey in self.network.base_elements and i_min is not None:
                for gnode in self.network.topology.sides(ekey).load:
                    found[gnode] = min(i_min, found.get(gnode, i_min))
        return found

    def smallest_fault_missing(self, ekey):
        """The data without which the smallest fault at an element is not known, in plain words,
        or None. Its calculated value is then too high (:mod:`studies.generatorfaults`)."""
        for gnode in self.network.element_nodes(ekey) or ():
            field = (self.node_results.get(gnode) or {}).get('smallest_fault_missing')
            if field is not None:
                return field['value']
        return self.parts_missing(ekey)

    def parts_missing(self, ekey):
        """The devices above an element that feed a fault there together, in words, or None: for
        example the incoming breakers of a board with two supplies. Each carries a part of the current
        only and trips later than with the whole. Its own part is not worked out."""
        topology = self.network.topology
        shared = [element.fields['ref']['value'] for key, element in topology.devices_above(ekey, CLEARING).items()
                  if topology.is_fed_from_both_sides(key)]
        return PARTS_NOT_KNOWN % ', '.join(sorted(shared)) if shared else None

    def lg_unknown(self, gnode):
        """True where the L-G fault counts for Ik min but has no value,
        because its return path could not be solved (ADR 0066 section 3).
        Ik min is then not known: the L-L fault alone must not stand in for
        it, or a check could pass on a fault that is not the smallest."""
        earthing = self.earthing
        if earthing is None or gnode not in getattr(earthing, 'unsolved_nodes', ()):
            return False
        return not self.earth_fault_not_counted(gnode) and gnode not in self._line_fault_nodes

    def ln_unknown(self, gnode):
        """True on a circuit of phase and neutral whose fault between these two has no
        value: the neutral of a line is not known, or the source does not distribute
        one. Ik min is then not known, as for :meth:`lg_unknown`."""
        node = NodeFaults(self.node_results.get(gnode))
        return node.to_neutral and node.neutral_unknown

    def node_min_faults(self, gnode):
        """``{phases: kA}``: the lowest fault current at a node for each type
        of fault that is counted there.

        ``phases`` is :data:`protectionduty.LINE_LINE`,
        :data:`protectionduty.LINE_EARTH` or, on a circuit with a neutral,
        :data:`protectionduty.LINE_NEUTRAL`. The L-G fault is left out where
        the earthing makes it too small to count (:meth:`earth_fault_not_counted`).

        A current of 0 is kept: it means that an earth fault has no way back
        to the source, so no device will clear it, and the checks must see
        that. A missing result (a node without a source) is left out."""
        node = NodeFaults(self.node_results.get(gnode))
        # None on a circuit of phase and neutral, which has no line to line fault
        values = {LINE_LINE: node.ik2_min, LINE_NEUTRAL: None if '-' in node.phases else node.ikn_min}
        if not self.earth_fault_not_counted(gnode):
            values[LINE_EARTH] = self.min_earth_fault(gnode)
        return {phases: v for phases, v in values.items() if v is not None and v >= 0}

    def min_earth_fault(self, gnode):
        """The lowest L-G fault current (kA) at a node, also where the devices are not
        meant to clear it, or None"""
        line_faults = self._line_fault_nodes
        return line_faults[gnode] if gnode in line_faults else NodeFaults(self.node_results.get(gnode)).ik1_min

    def zone_nodes(self, ekey):
        """The nodes in the zone that a protection device protects. A device that is
        fed from both sides has no load side. It protects the zones on both sides then."""
        nodes = set()
        for gnode in self.network.topology.sides(ekey).load or set(self.network.element_nodes(ekey)):
            nodes |= self.zone_of.get(gnode, {gnode})
        return nodes

    def zone_faults(self, ekey):
        """``{phases: kA}``: the lowest fault current of each type
        (:meth:`node_min_faults`) in the zone that a protection device protects. None
        if a fault of the zone is not known (:meth:`lg_unknown`, :meth:`ln_unknown`):
        the lowest one is then not known either."""
        if ekey not in self._zone_faults:
            lowest = {}
            for gnode in self.zone_nodes(ekey):
                if self.lg_unknown(gnode) or self.ln_unknown(gnode):
                    lowest = None
                    break
                for phases, value in self.node_min_faults(gnode).items():
                    lowest[phases] = min(value, lowest.get(phases, value))
            self._zone_faults[ekey] = lowest
        return self._zone_faults[ekey]

    def ik_min(self, ekey):
        """Ik min (kA) of a protection device: the lowest fault current in the
        zone it protects, or None without results or where one of them is not known
        (:meth:`zone_faults`)"""
        return min((self.zone_faults(ekey) or {}).values(), default=None)

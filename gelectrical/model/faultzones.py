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

- **Ik max**, the largest fault at its terminals: the fault for which
  selectivity with the device above is judged.
- **Ik min**, the lowest fault in the zone it protects: from its downstream
  terminals to the far ends or the next protection device. The device must
  still clear this one, so the disconnection rules and the results read it.

Which faults count at a node depends on its earthing: in an IT system, after
a 3-wire feeder and in high impedance earthed MV systems only the line to
line fault does.

It works from the fault currents of the nodes and knows nothing of trip
curves, except that a device without one ends no zone.
"""

import functools

from ..core import constants
from .protectionduty import LINE_EARTH, LINE_LINE, NodeFaults, largest, node_faults

# Neutral earthing of a source that makes an MV system high impedance
# earthed (addendum A2): its L-G faults are left out of Ik min
HIGH_IMPEDANCE_NEUTRALS = (constants.NEUTRAL_IMPEDANCE, constants.NEUTRAL_ISOLATED)
# Earthing systems whose Ik min is the L-L fault alone
LL_ONLY_SYSTEMS = ('IT',)


class FaultZones:
    """Ik max and Ik min of the protection devices of a network.

    ``node_results`` is ``{gnode: result fields}`` of the analysis and
    ``earthing`` its earthing model (None: every node has L-G faults). Values
    are worked out on first use."""

    def __init__(self, network, node_results, earthing=None):
        self.network = network
        self.node_results = node_results
        self.earthing = earthing
        self._ik_min = dict()

    def ik_max(self, ekey):
        """Ik max (kA) of a protection device: the largest three phase or L-G
        maximum fault at its terminals, or None"""
        terminals = node_faults(self.node_results, set(self.network.element_nodes(ekey)))
        return largest(value for node in terminals for value in (node.ik3_max, node.ik1_max))

    @functools.cached_property
    def zone_of(self):
        """``{gnode: frozenset of the nodes of its zone}``. The network is
        cut at every protection device with a trip curve and at every
        transformer; each connected part is the zone of the device above
        it."""
        cut = frozenset(ekey for ekey, element in self.network.base_elements.items()
                        if element.code in constants.PROTECTION_ELEMENT_CODES
                        and getattr(element, 'line_protection_model', None) is not None)
        return {node: zone for zone in self.network.topology.zones(cut_keys=cut) for node in zone}

    @functools.cached_property
    def _three_wire_nodes(self):
        """Far-end nodes of cables with neither a protective conductor nor a
        neutral (3-wire feeders): no L-G fault there"""
        nodes = set()
        for ekey, element in self.network.base_elements.items():
            fields = element.fields
            if (element.code == 'element_line_cable' and fields.get('cpe', {}).get('value') == 'None'
                    and not fields.get('neutral_xsec', {}).get('value')):
                nodes |= self.network.topology.sides(ekey).load
        return nodes

    def _source_neutral(self, anchor):
        """Neutral earthing of the source winding of an earthing anchor"""
        net = self.network
        element = net.base_elements.get(anchor.ekey)
        if element is None:
            return None
        suffix = ''
        if element.code == 'element_transformer3w':
            gnodes = net.element_nodes(anchor.ekey)
            suffix = '_mv' if len(gnodes) == 3 and anchor.node == gnodes[1] else '_lv'
        return element.fields.get('neutral_earthing' + suffix, {}).get('value')

    def _ll_only(self, gnode):
        """True where only the L-L fault counts for Ik min: IT, a 3-wire
        feeder, or MV whose sources all have a high-impedance (impedance or
        isolated) neutral"""
        earthing = self.earthing
        if earthing is not None and earthing.node_system.get(gnode) in LL_ONLY_SYSTEMS:
            return True
        if gnode in self._three_wire_nodes:
            return True
        vn_kv = NodeFaults(self.node_results.get(gnode)).vn_kv
        if earthing is not None and vn_kv and vn_kv > constants.LV_LIMIT_KV and gnode in earthing.node_zone:
            anchors = earthing.zones[earthing.node_zone[gnode]]['anchors']
            neutrals = [self._source_neutral(anchor) for anchor in anchors]
            neutrals = [n for n in neutrals if n is not None]
            return bool(neutrals) and all(n in HIGH_IMPEDANCE_NEUTRALS for n in neutrals)
        return False

    @functools.cached_property
    def _line_fault_nodes(self):
        """``{gnode: kA}``: far nodes of lines whose return conductor is
        joined at the source end only, with the minimum fault onto that
        conductor (ADR 0046). It replaces the node's L-G fault there."""
        line_faults = self.earthing.line_faults if self.earthing is not None else {}
        found = dict()
        for ekey, (_i_max, i_min) in line_faults.items():
            if ekey in self.network.base_elements and i_min is not None:
                for gnode in self.network.topology.sides(ekey).load:
                    found[gnode] = min(i_min, found.get(gnode, i_min))
        return found

    def node_min_faults(self, gnode):
        """``{phases: kA}``: the lowest fault of each type that can occur at
        a node with its earthing: L-L, and L-G where an L-G fault counts (at
        the far end of a line with a return conductor joined at the source
        end only, the fault onto that conductor). A 0 is kept: an L-G fault
        with no return path is not cleared. A missing result (a node without
        a source) is left out."""
        node = NodeFaults(self.node_results.get(gnode))
        values = {LINE_LINE: node.ik2_min}
        if not self._ll_only(gnode):
            line_faults = self._line_fault_nodes
            values[LINE_EARTH] = line_faults[gnode] if gnode in line_faults else node.ik1_min
        return {phases: v for phases, v in values.items() if v is not None and v >= 0}

    def node_ik_min(self, gnode):
        """Lowest fault (kA) at a node (:meth:`node_min_faults`), or None"""
        return min(self.node_min_faults(gnode).values(), default=None)

    def ik_min(self, ekey):
        """Ik min (kA) of a protection device: the lowest fault in its zone,
        from its downstream terminals to the far ends or the next protection
        device. None without results."""
        if ekey not in self._ik_min:
            down_nodes = self.network.topology.sides(ekey).load
            # A device fed from both sides (no downstream side found): the
            # zones on all its terminals
            nodes = set()
            for gnode in down_nodes or set(self.network.element_nodes(ekey)):
                nodes |= self.zone_of.get(gnode, {gnode})
            values = [self.node_ik_min(gnode) for gnode in nodes]
            values = [v for v in values if v is not None]
            self._ik_min[ekey] = min(values) if values else None
        return self._ik_min[ekey]

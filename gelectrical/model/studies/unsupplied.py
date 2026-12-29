#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
# unsupplied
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

"""Parts of the network that a load flow gives no result for, because of what feeds them"""

from ..studyresults import NOTE_GENERATOR, NOTE_NO_REFERENCE, UnsolvedZones


class UnsuppliedParts:
    """The parts without a result in a load flow of ``power_network`` (:class:`PowerNetwork`):

    * In both runs, parts that only inverters feed, as nothing holds the voltage there.
    * In an unbalanced run (``three_phase``) all parts with a generator, as pandapower
      has no model for it.

    A part that nothing feeds at all is not one of them: it has no voltage, and the
    diagnostics say so."""

    def __init__(self, power_network, three_phase):
        self.unsolved = ()   # (UnsolvedZones, ...)
        self._nodes = set()  # what is in them
        self._ekeys = set()
        for part in power_network.parts:
            if three_phase and part.generators:
                self._add(power_network, part, NOTE_GENERATOR, part.generators)
            elif part.inverters and not part.has_reference:
                self._add(power_network, part, NOTE_NO_REFERENCE, part.inverters)

    def _add(self, power_network, part, reason, causes):
        ekeys = power_network.elements_within(part.nodes)
        elements = power_network.network.base_elements
        busbars = tuple(ekey for ekey in ekeys if elements[ekey].code == 'element_busbar')
        calculated = tuple(ekey for ekey in ekeys if ekey in power_network.elements)
        self.unsolved += (UnsolvedZones(reason, busbars, causes, tuple(sorted(part.nodes)), calculated),)
        self._nodes |= part.nodes
        self._ekeys.update(calculated)

    def taken_out(self, nodes, elements):
        """The results ``nodes`` and ``elements`` without these parts"""
        if not self.unsolved:
            return nodes, elements
        return ({gnode: values for gnode, values in nodes.items() if gnode not in self._nodes},
                {ekey: flow for ekey, flow in elements.items() if ekey not in self._ekeys})

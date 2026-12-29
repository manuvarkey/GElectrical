#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
# followingpowers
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

"""Powers that follow from the voltages in an unbalanced load flow"""

import numpy as np

from ..powerengine import loadflow

TOLERANCE_MVA = 1e-9  # a tenth of that of pandapower for the power at a node
MAX_PASSES = 50


class FollowingPowers:
    """The elements of ``power_network`` (:class:`PowerNetwork`) whose power is not constant, but
    depends on the voltage of their node: shunts and capacitors, and what busbars take off
    through transformers (:class:`Diversity`).

    pandapower has only constant powers between the phases. So the load flow is repeated with the
    powers that fit to its last voltages, until they no longer change. There is one repeat for all
    of them. The powers of the last run stay in the tables, so the next hour of a time series
    starts with them."""

    def __init__(self, power_network):
        self.power_network = power_network
        self._followers = []  # [(gnode, table, row, function: phase voltages in pu -> MVA of the phases)]

    def add(self, gnode, table, row, power_at):
        """Add a ``row`` of the ``table`` 'asymmetric_load' or 'asymmetric_sgen' at the node
        ``gnode``. ``power_at`` gives its power (three phases, complex, MVA) from the phase
        voltages (complex, pu)."""
        self._followers.append((gnode, table, row, power_at))

    def run(self, solve):
        """``(nodes, elements)`` of the load flow ``solve()``, with the powers that fit to its
        voltages. Without such elements it is called once."""
        if not self._followers:
            return solve()
        try:
            for _ in range(MAX_PASSES):
                nodes, elements = solve()
                if self._update(nodes) <= TOLERANCE_MVA:
                    return nodes, elements
        except loadflow.NotConverged as error:
            raise self._no_solution() from error
        raise self._no_solution()

    @staticmethod
    def _no_solution():
        return loadflow.NotConverged('The unbalanced load flow found no solution. The loads, shunts or capacitors may be too '
                                     'large for the supply.')

    def _update(self, nodes):
        """Set the powers that fit to the voltages in ``nodes``. Returns the largest change of
        a phase (MVA)."""
        changes = [0]
        for gnode, table, row, power_at in self._followers:
            values = nodes.get(gnode)
            if values is None or np.isnan(values['vm_a_pu']):
                continue  # no result or no supply
            size = np.array([values['vm_%s_pu' % c] for c in 'abc'])
            angle = np.radians([values['va_%s_degree' % c] for c in 'abc'])
            power = power_at(size*np.exp(1j*angle))
            changes.append(loadflow.set_phase_powers(self.power_network, table, row, power))
        return max(changes)

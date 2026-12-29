#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
# balanced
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

"""Balanced load flow with pandapower"""

import logging

from ..powerengine import loadflow
from ..powerengine.supplies import LoadSharing
from .diversity import MAX_PASSES, TOLERANCE_MVA
from .unsupplied import UnsuppliedParts

log = logging.getLogger(__name__)


class BalancedLoadFlow:
    """The balanced load flow of ``power_network`` (:class:`PowerNetwork`).

    :meth:`run` can be called again after the powers in the tables of the network have changed, as in
    a time series. The shares of generators then start from those of the last run."""

    def __init__(self, power_network):
        self.power_network = power_network
        self.sharing = LoadSharing(power_network)
        self.unsupplied = UnsuppliedParts(power_network, three_phase=False)

    def run(self):
        """``(nodes, elements)`` as :func:`loadflow.results`. Parts of the network where nothing
        holds the voltage are not in them."""
        try:
            self._run_with_shares()
        except loadflow.NotConverged:
            if not self.sharing.generators:
                raise
            elements = self.power_network.network.base_elements
            names = ', '.join(elements[ekey].fields['ref']['value'] for ekey in self.sharing.generators)
            raise loadflow.NotConverged('The load flow found no solution. These generators share the load of a network without a '
                                        'grid: %s. The load may be too large for the lines to them.' % names) from None
        return self.unsupplied.taken_out(*loadflow.results(self.power_network, False))

    def _run_with_shares(self):
        """Repeat the load flow until the generators share the load by rating"""
        for count in range(MAX_PASSES):
            loadflow.run_balanced(self.power_network)
            if self.sharing.update() <= TOLERANCE_MVA:
                log.info('BalancedLoadFlow - solved in %d runs', count + 1)
                return
        raise loadflow.NotConverged()

    def unsolved(self):
        """``(UnsolvedZones, ...)``: the parts of the network without a result"""
        return self.unsupplied.unsolved

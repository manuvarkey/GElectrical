#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
# supplies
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

"""Which source holds the voltage in each part of the network, and how generators share
the load where there is no grid (ADR 0094 stage 1).

A *part* is what lines, transformers and closed switches join (:meth:`NetworkTopology.supply_parts`).
A load flow needs one source in each part that holds the voltage and its angle, the *reference*:

* With a grid in service, the grid. The part is calculated with it, whatever else feeds it.
* Without a grid, the largest generator in service.
* With neither, there is none. An inverter (static generator) feeds its power into a voltage that
  another source holds, so it is never the reference.

All generators of a part without a grid share its load by rating, as sets that run in parallel
do. This is only for the balanced load flow."""

import numpy as np

from ...core import constants
from .loadflow import POWER_COLUMNS, add_injection, element_power

# Tables of the inverters: static generators with three phases and with one
INVERTERS = ('sgen', 'asymmetric_sgen')


def network_parts(power_network):
    """The :class:`topology.SupplyPart` list of a :class:`PowerNetwork`, with the largest generator
    first (:func:`reference_of`).

    It differs from the list of the whole network in one point, as the circuits behind single-phase
    transformers are not in the network of pandapower: a part ends at these transformers."""

    def by_size(ekey):
        """Of equal ones, that with the first key"""
        return -power_network.equipment[power_network.elements[ekey]].sn_mva, ekey

    parts = []
    for part in power_network.network.topology.supply_parts(cut_codes=(constants.TRAFO_1PH_CODE,)):
        nodes = part.nodes & power_network.buses.keys()
        if nodes:
            parts.append(part._replace(nodes=nodes, generators=tuple(sorted(part.generators, key=by_size))))
    return parts


def reference_of(part):
    """The generator that holds the voltage of a part. None with a grid, and without any generator"""
    return part.generators[0] if part.generators and not part.grids else None


def set_references(power_network):
    """Tell pandapower which generators hold the voltage"""
    gen = power_network.net.gen
    for part in power_network.parts:
        if reference_of(part) is not None:
            row = power_network.elements[reference_of(part)][1]
            gen.at[row, 'slack'] = True
            # pandapower works out Q from these limits. With its own of 1e9 MVAr, Q is rounded to 1e-7 MVAr,
            # and shares never settle. They do not limit Q, so their size does not matter
            gen.loc[row, ['min_q_mvar', 'max_q_mvar']] = -1.0, 1.0


class LoadSharing:
    """The load shared by rating between the generators of each part without a grid.

    The reference takes what the others leave. Each of the others is replaced by a fixed power,
    its share. The shares are known only from a load flow, as they contain the losses. So
    the run is repeated: :meth:`start` sets the first shares, and :meth:`update` corrects them
    after each run.

    Make it once for a network, as it changes its tables. A part with one generator needs none
    of this."""

    def __init__(self, power_network):
        self.power_network = power_network
        self.net = net = power_network.net
        self.generators = ()  # ekeys of all that share their load with others
        self._groups = []     # [(row of the reference, rows of the others, rows of their fixed powers)]
        self._loads = []      # [ekeys of the loads and inverters], for each group
        self._ratings = {}    # {row of a generator: part of the load of its group}
        for part in power_network.parts:
            if reference_of(part) is None or len(part.generators) < 2:
                continue
            self.generators += part.generators
            reference, *others = [power_network.elements[ekey][1] for ekey in part.generators]
            total = net.gen.sn_mva[[reference, *others]].sum()
            for row in others:
                # Without any rated power, the reference takes all
                self._ratings[row] = net.gen.at[row, 'sn_mva']/total if total else 0
            net.gen.loc[others, 'in_service'] = False
            fixed = [add_injection(power_network, power_network.nodes[net.gen.at[row, 'bus']], 0j, None) for row in others]
            self._groups.append((reference, others, fixed))
            self._loads.append([ekey for ekey in power_network.elements_within(part.nodes)
                                if power_network.elements.get(ekey, ('',))[0] in POWER_COLUMNS])

    def start(self):
        """The first shares, as if there were no losses. If the reference took the whole load in the
        first run, a cable from it could be too long for that, although it carries its share."""
        for (_reference, others, fixed), loads in zip(self._groups, self._loads):
            total = np.zeros(2)
            for ekey in loads:
                p, q = element_power(self.power_network, ekey)
                sign = -1 if self.power_network.elements[ekey][0] in INVERTERS else 1
                total += sign*np.array([sum(p), sum(q)])
            for row, fixed_row in zip(others, fixed):
                self.net.sgen.loc[fixed_row, ['p_mw', 'q_mvar']] = self._ratings[row]*total

    def update(self):
        """Work out the shares from the last run, for the next one. Returns the largest change
        of P or Q (MVA)."""
        net, changes = self.net, [0]
        for reference, others, fixed in self._groups:
            # Step 1: pandapower knows the others as fixed powers only. They get their results here
            for row, fixed_row in zip(others, fixed):
                net.res_gen.loc[row, ['p_mw', 'q_mvar']] = net.sgen.loc[fixed_row, ['p_mw', 'q_mvar']].to_numpy(dtype=float)
                net.res_gen.loc[row, ['vm_pu', 'va_degree']] = net.res_bus.loc[net.gen.at[row, 'bus'], ['vm_pu', 'va_degree']]
            # Step 2: what all of them give together, and the share of each
            total = net.res_gen.loc[[reference, *others], ['p_mw', 'q_mvar']].sum().to_numpy()
            for row, fixed_row in zip(others, fixed):
                share = self._ratings[row]*total
                changes.append(np.abs(share - net.res_gen.loc[row, ['p_mw', 'q_mvar']].to_numpy(dtype=float)).max())
                net.sgen.loc[fixed_row, ['p_mw', 'q_mvar']] = share
        return max(changes)

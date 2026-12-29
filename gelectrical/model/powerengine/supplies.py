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

A *part* is what lines, transformers and closed switches join. A load flow needs one source in
each part that holds the voltage and its angle, the *reference*:

* With a grid in service, the grid. The part is calculated with it, whatever else feeds it.
* Without a grid, the largest generator in service.
* With neither, there is none. An inverter (static generator) feeds its power into a voltage that
  another source holds, so it is never the reference.

All generators of a part without a grid share its load by rating, as sets that run in parallel
do. This is only for the balanced load flow."""

from typing import NamedTuple

import numpy as np
from pandapower import topology

from .loadflow import POWER_COLUMNS, add_injection, element_power

# Tables of the inverters: static generators with three phases and with one
INVERTERS = ('sgen', 'asymmetric_sgen')


class Part(NamedTuple):
    """One part of the network, with the elements in service that feed it"""
    nodes: frozenset
    grids: tuple       # ekeys
    generators: tuple  # ekeys, the largest one first
    inverters: tuple   # ekeys

    @property
    def reference(self):
        """The generator that holds the voltage. None with a grid, and without any generator"""
        return self.generators[0] if self.generators and not self.grids else None

    @property
    def has_reference(self):
        """True if a grid or a generator holds the voltage"""
        return bool(self.grids or self.generators)


def network_parts(power_network):
    """``[Part]`` of a :class:`PowerNetwork`"""
    net = power_network.net

    def feeding(table):
        """``[(node, ekey)]`` of the elements in service in a table"""
        rows = net[table].index[net[table].in_service.astype(bool)]
        return [(power_network.nodes[net[table].at[row, 'bus']], power_network.ekeys[table, row]) for row in rows]

    def by_size(ekey):
        """The largest generator first. Of equal ones, that with the first key"""
        return -power_network.equipment[power_network.elements[ekey]].sn_mva, ekey

    grids, generators = feeding('ext_grid'), feeding('gen')
    inverters = [entry for table in INVERTERS for entry in feeding(table)
                 if not power_network.is_motor(power_network.elements[entry[1]])]
    parts = []
    for buses in topology.connected_components(topology.create_nxgraph(net)):
        nodes = frozenset(power_network.nodes[bus] for bus in buses)
        found = ([ekey for node, ekey in entries if node in nodes] for entries in (grids, generators, inverters))
        part_grids, part_generators, part_inverters = found
        parts.append(Part(nodes, tuple(part_grids), tuple(sorted(part_generators, key=by_size)), tuple(part_inverters)))
    return parts


def set_references(power_network):
    """Tell pandapower which generators hold the voltage"""
    gen = power_network.net.gen
    for part in power_network.parts:
        if part.reference is not None:
            row = power_network.elements[part.reference][1]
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
            if part.reference is None or len(part.generators) < 2:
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

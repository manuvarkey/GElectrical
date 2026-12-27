#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
# loadflow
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

"""Load flow study"""

import cmath
import math

import numpy as np

from ...core import constants
from ..circuitphases import letters
from ..powerengine import loadflow
from ..studyresults import ElementFlow, LoadFlowResult
from .unbalanced import UnbalancedLoadFlow

# {quantity of the voltage drop: voltage it comes from}, for a balanced and an unbalanced run
DROPS = {False: {'drop': 'vm_pu'}, True: {'drop_a': 'vm_a_pu', 'drop_b': 'vm_b_pu', 'drop_c': 'vm_c_pu'}}


def circuit_pairs(power_network):
    """``['ab', ...]``: the pairs of phases that have a circuit between them"""
    circuits = power_network.network.circuit_phases
    return sorted({letters(phases) for phases in circuits.reduced_nodes().values() if '-' in phases})


def pair_voltage(vm_1, va_1, vm_2, va_2):
    """Voltage between two phases as ``(pu, degree)``, from their voltages to neutral
    (pu, degree). 1 pu is the nominal line to line voltage."""
    voltage = (cmath.rect(vm_1, math.radians(va_1)) - cmath.rect(vm_2, math.radians(va_2)))/math.sqrt(3)
    return np.float64(abs(voltage)), np.float64(math.degrees(cmath.phase(voltage)))


def voltage_drop(vm_pu, origin_vm_pu):
    """Voltage drop of a node in % of the nominal voltage, from the source with
    the highest voltage of its voltage zone (``origin_vm_pu``, NaN where a
    source has no voltage). Without any source voltage, 1 pu is taken."""
    known = [v for v in origin_vm_pu if v == v]
    return (max(known) if known else 1)*100 - vm_pu*100


class LoadFlowStudy:
    """One load flow of ``power_network`` (:class:`PowerNetwork`).

    ``return_path`` is the :class:`ReturnPathModel` of the network. An unbalanced run
    needs it for N and PE. ``three_phase``: unbalanced run. ``diversity``: with the diversity factors
    of the busbars. Run it once only, as the diversity is put into the network."""

    def __init__(self, power_network, return_path, three_phase=False, diversity=False):
        self.power_network = power_network
        self.return_path = return_path
        self.three_phase = three_phase
        self.diversity = diversity

    def run(self):
        """The :class:`LoadFlowResult`"""
        unsolved = ()
        if self.three_phase:
            with UnbalancedLoadFlow(self.power_network, self.return_path) as run:
                self._add_diversity()
                nodes, elements = run.run()
                unsolved = run.unsolved()
        else:
            self._add_diversity()
            nodes, elements = loadflow.run_load_flow(self.power_network, False)
        drops = dict(DROPS[self.three_phase])
        if self.three_phase:
            for pair in circuit_pairs(self.power_network):
                for values in nodes.values():
                    values['vm_%s_pu' % pair], values['va_%s_degree' % pair] = pair_voltage(
                        *(values[name % phase] for phase in pair for name in ('vm_%s_pu', 'va_%s_degree')))
                drops['drop_' + pair] = 'vm_%s_pu' % pair
        for drop, voltage in drops.items():
            for gnode, values in nodes.items():
                origins = self.power_network.voltage_origins.get(gnode, ())
                values[drop] = voltage_drop(values[voltage], [nodes[origin][voltage] for origin in origins])
        return LoadFlowResult(self.three_phase, nodes, {ekey: ElementFlow(*flow) for ekey, flow in elements.items()},
                              unsolved)

    def _add_diversity(self):
        if self.diversity:
            loadflow.add_injections(self.power_network, self.diversity_injections(), self.three_phase)

    def diversity_injections(self):
        """``[(gnode, P, Q, connection)]``: the power that the diversity factor of each
        busbar takes off its feeder.

        The loads stay as they are. Each busbar gets a static generator that
        gives back the part (1 - DF) of the power that the loads below it draw
        there, after the diversity factors of the busbars between them. In an
        unbalanced run, what the loads between two phases draw is given back
        between these phases, by a second one."""
        network = self.power_network.network
        injections = []
        for ekey, element in network.base_elements.items():
            if element.code != 'element_busbar':
                continue
            busbar = network.element_nodes(ekey)[0]
            loads = network.topology.nearest_below(ekey, codes=constants.LOAD_ELEMENT_CODES)
            if not loads:
                continue
            totals = {}
            for load in loads:
                between = network.topology.nodes_between(busbar, network.element_nodes(load)[0]) - {busbar}
                factor = np.prod([network.gnode_df_mapping[gnode] for gnode in between])*(1 - network.gnode_df_mapping[busbar])
                power = loadflow.element_power(self.power_network, load)
                connection = 'delta' if self.three_phase and self.between_phases(load) else 'wye'
                # P and Q, each for the phases of an unbalanced run or in total
                sums = totals.setdefault(connection, [[0]*(3 if self.three_phase else 1) for _ in 'pq'])
                for total, terms in zip(sums, power or ()):
                    if self.three_phase and len(terms) == 1:
                        terms = [terms[0]/3]*3
                    # The phases of an unbalanced run add up on their own, those of
                    # a balanced run to one total
                    for index, term in enumerate(terms):
                        total[index % len(total)] += term*factor
            for connection, (p, q) in totals.items():
                injections.append((busbar, p, q, connection) if self.three_phase else (busbar, p[0], q[0], connection))
        return injections

    def between_phases(self, ekey):
        """True for a single phase load between two phases, and for a load of three equal
        phases without a neutral"""
        table, row = self.power_network.elements[ekey]
        data = self.power_network.equipment[table, row]
        return '-' in (getattr(data, 'phase', None) or '') or (
            table == 'load' and self.power_network.net.load.at[row, 'type'] == 'delta')

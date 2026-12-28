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
from ..powerengine.translation import phase_parts
from ..studyresults import ElementFlow, LoadFlowResult
from .twowireflow import TwoWireLoadFlow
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
                circuits = self._two_wire_load_flow()
                nodes, elements, circuit_nodes = circuits.run(*run.run(), run.run)
                unsolved = run.unsolved()
        else:
            circuits = self._two_wire_load_flow()
            loadflow.add_tap_controllers(self.power_network)
            nodes, elements, circuit_nodes = circuits.run(*self._run_balanced(), self._run_balanced)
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
        # The nodes behind single-phase transformers have their voltage drop already
        nodes.update(circuit_nodes)
        return LoadFlowResult(self.three_phase, nodes, {ekey: ElementFlow(*flow) for ekey, flow in elements.items()},
                              circuits.all_unsolved(unsolved))

    def _run_balanced(self):
        loadflow.run_balanced(self.power_network)
        return loadflow.results(self.power_network, False)

    def _two_wire_load_flow(self):
        """The :class:`TwoWireLoadFlow`, and the diversity put into the network"""
        injections = self.diversity_injections() if self.diversity else []
        # Those at busbars behind a single-phase transformer belong to its circuit
        behind, others = {}, []
        for injection in injections:
            circuit = self.power_network.network.two_wire.of_node(injection[0])
            if circuit is None:
                others.append(injection)
            else:
                behind.setdefault(circuit.ekey, []).append((injection[0], *(np.sum(power) for power in injection[1:3])))
        loadflow.add_injections(self.power_network, others, self.three_phase)
        return TwoWireLoadFlow(self.power_network, self.return_path, behind)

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
                power = self._load_power(load)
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

    def _load_power(self, ekey):
        """``(P, Q)`` of a load as :func:`loadflow.element_power`. One behind a single-phase
        transformer draws it from the phases that the transformer is connected to."""
        circuit = self._circuit_of(ekey)
        if circuit is None:
            return loadflow.element_power(self.power_network, ekey)
        power = sum(load.s_va for load in self.power_network.network.two_wire.loads(circuit).get(ekey, ()))/1e6
        parts = phase_parts(circuit.data.phase) if circuit.data.phase in constants.PHASES_REDUCED else phase_parts(None)
        return tuple(complex(power).real*part for part in parts), tuple(complex(power).imag*part for part in parts)

    def _circuit_of(self, load):
        """The :class:`TwoWireCircuit` of a load, or None"""
        network = self.power_network.network
        return network.two_wire.of_node(network.element_nodes(load)[0])

    def between_phases(self, ekey):
        """True for a load that is connected between the phases: a single phase load between
        two phases, an asymmetric load in delta, and a load of three equal phases without
        a neutral"""
        circuit = self._circuit_of(ekey)
        if circuit is not None:
            return '-' in (circuit.data.phase or '')
        table, row = self.power_network.elements[ekey]
        # The network has the connection of every load, also that of an asymmetric load in
        # delta (C112) and of loads that no neutral reaches (zoneexchange.set_connections)
        return self.power_network.net[table].at[row, 'type'] == 'delta'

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

from ..circuitphases import letters
from ..powerengine import loadflow
from ..studyresults import ElementFlow, LoadFlowResult
from .diversity import Diversity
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
        # Step 1: the voltages and power flows, with the two-wire circuits
        unsolved = ()
        if self.three_phase:
            with UnbalancedLoadFlow(self.power_network, self.return_path) as run:
                circuits, repeated = self._two_wire_load_flow(run.run)
                nodes, elements, circuit_nodes = circuits.run(*repeated(), repeated)
                unsolved = run.unsolved()
        else:
            circuits, repeated = self._two_wire_load_flow(self._run_balanced)
            loadflow.add_tap_controllers(self.power_network)
            nodes, elements, circuit_nodes = circuits.run(*repeated(), repeated)

        # Step 2: the voltage between two phases, for the pairs that have a circuit
        drops = dict(DROPS[self.three_phase])
        if self.three_phase:
            for pair in circuit_pairs(self.power_network):
                for values in nodes.values():
                    values['vm_%s_pu' % pair], values['va_%s_degree' % pair] = pair_voltage(
                        *(values[name % phase] for phase in pair for name in ('vm_%s_pu', 'va_%s_degree')))
                drops['drop_' + pair] = 'vm_%s_pu' % pair

        # Step 3: the voltage drops
        for drop, voltage in drops.items():
            for gnode, values in nodes.items():
                origins = self.power_network.voltage_origins.get(gnode, ())
                values[drop] = voltage_drop(values[voltage], [nodes[origin][voltage] for origin in origins])
        # The nodes behind single-phase transformers have their voltage drop already
        nodes.update(circuit_nodes)
        return LoadFlowResult(self.three_phase, nodes, {ekey: ElementFlow(*flow) for ekey, flow in elements.items()},
                              circuits.all_unsolved(unsolved))

    def _two_wire_load_flow(self, run):
        """``(TwoWireLoadFlow, run)``, with the diversity put into the network. The second is
        ``run``, repeated where the diversity needs it."""
        if not self.diversity:
            return TwoWireLoadFlow(self.power_network, self.return_path), run
        diversity = Diversity(self.power_network, self.three_phase)
        return TwoWireLoadFlow(self.power_network, self.return_path, diversity.behind), diversity.repeated(run)

    def _run_balanced(self):
        """One balanced run, as ``(nodes, elements)``"""
        loadflow.run_balanced(self.power_network)
        return loadflow.results(self.power_network, False)

#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Manu Varkey

"""Load flow of the circuits behind single-phase transformers (ADR 0086, stage 5).

pandapower has such a transformer as a single phase load. The zone solver gives the
power of this load, from the voltage that pandapower has at the primary. Both are
repeated until the power does not change any more. This is the same for a balanced
and an unbalanced run, and for each hour of a time series.

The transformer is its short circuit impedance at the secondary, with the iron loss and
the magnetising power at the primary. They follow the square of the voltage there, as in
pandapower's own transformer."""

import cmath
import logging
import math

import numpy as np

from ...core import constants
from ...core.equipment import L1, PE, LineData, Load, N, SourceData
from ..powerengine import loadflow
from ..twowire import OTHER_SUPPLY
from ..studyresults import NOTE_NO_DATA, NOTE_NOT_POSSIBLE, NOTE_OPEN_NEUTRAL, UnsolvedZones

log = logging.getLogger(__name__)

TOLERANCE_VA = 0.01  # that of pandapower for the power at a node (1e-8 MVA)
MAX_PASSES = 50
NAN = float('nan')
KINDS = {'element_staticgenerator': 'sgen', 'element_single_phase_staticgenerator': 'sgen',
         'element_shunt': 'shunt', 'element_shunt_cap': 'shunt'}


class TwoWireLoadFlow:
    """The load flow of all two-wire circuits of ``power_network``
    (:class:`PowerNetwork`), with the :class:`ReturnPathModel` ``return_path``.

    ``injections`` are ``{ekey of the transformer: [(gnode, P, Q)]}`` in MW and MVAr: what
    the diversity factors of the busbars in a circuit give back there."""

    def __init__(self, power_network, return_path, injections=None):
        self.power_network = power_network
        self.return_path = return_path
        self.network = power_network.network
        self.two_wire = self.network.two_wire
        self.injections = injections or {}
        self.factors = {}    # {ekey: part of its power} from the load profiles, for one hour
        self.unsolved = []   # [UnsolvedZones] of the last run
        self._groups = {}    # {ekey of the transformer: GroupLoadFlow}

    def run(self, nodes, elements, run):
        """``(nodes, elements, circuit nodes)`` with the circuits, from ``nodes`` and ``elements``
        of a first run of pandapower. ``run()`` repeats it with the power of the circuits. The
        circuits are in the elements, and their nodes are given apart: ``{gnode: {quantity: value}}``."""
        if not self.two_wire:
            return nodes, elements, {}
        powers = {}
        for _ in range(MAX_PASSES):
            changes = [0]
            for circuit in self.two_wire.circuits.values():
                power = self._power(circuit, self._primary_voltage(circuit, nodes))
                changes.append(abs(power - powers.get(circuit.ekey, 0)))
                powers[circuit.ekey] = power
                loadflow.set_transformer_power(self.power_network, circuit.ekey, power)
            if max(changes) <= TOLERANCE_VA:
                break
            nodes, elements = run()
        else:
            self._not_converged(max(self.two_wire.calculated, key=lambda circuit: abs(powers[circuit.ekey])))
        self.unsolved = []
        circuit_nodes = {}
        for circuit in self.two_wire.circuits.values():
            self._add_results(circuit, nodes, elements, circuit_nodes)
        return nodes, elements, circuit_nodes

    def _not_converged(self, circuit):
        """Stop the load flow with a message that names the transformer of ``circuit``"""
        raise loadflow.NotConverged('The load flow found no solution for the circuit behind the single-phase transformer %s. '
                                    'Its load may be too large.' % self.network.base_elements[circuit.ekey].fields['ref']['value'])

    # One circuit

    def _primary_voltage(self, circuit, nodes):
        """Voltage (complex, V) between the two terminals of the primary, NaN without supply.
        None where the network above has no result or the phases are open."""
        values, phase = nodes.get(circuit.primary), circuit.data.phase
        if values is None:
            return None
        if math.isnan(values['vm_a_pu' if 'vm_a_pu' in values else 'vm_pu']):
            return complex(NAN, NAN)  # no supply. The phase of the circuit is then not known either
        if phase not in constants.PHASES_REDUCED:
            return None
        base = self.power_network.node_voltages[circuit.primary]*1e3/math.sqrt(3)

        def to_neutral(letter):
            if 'vm_a_pu' in values:
                name = letter.lower()
                return cmath.rect(values['vm_%s_pu' % name], math.radians(values['va_%s_degree' % name]))*base
            turn = -120*'ABC'.index(letter)
            return cmath.rect(values['vm_pu'], math.radians(values['va_degree'] + turn))*base

        first, *second = (to_neutral(letter) for letter in phase.split('-'))
        return first - second[0] if second else first

    def _loads(self, circuit):
        """``{ekey: [Load]}`` of a circuit in this hour, and under None what is no element:
        the diversity of its busbars and the transformers behind it"""
        loads = self.two_wire.loads(circuit, self.factors)
        others = [Load(node=node, a=L1, b=N, s_va=-complex(p, q)*1e6, u_v=circuit.vn_kv*1e3)
                  for node, p, q in self.injections.get(circuit.ekey, ())]
        others += [Load(node=other.primary, a=L1, b=N, s_va=self.two_wire.power_behind(other, self.factors),
                        u_v=circuit.vn_kv*1e3)
                   for other in self.two_wire.circuits.values() if other.primary in circuit.nodes]
        return {**loads, None: others}

    def _solve(self, circuit, voltage):
        """The :class:`GroupLoadFlow` of a circuit, solved for the ``voltage`` at its primary.
        A text instead says why it has no result: one of the NOTE_ texts."""
        loads = [load for found in self._loads(circuit).values() for load in found]
        if circuit.ekey not in self._groups:
            source = {circuit.secondary: {circuit.ekey: SourceData(z1=circuit.data.z_ohm, z0=circuit.data.z_ohm)}}
            self._groups[circuit.ekey] = self.return_path.two_wire_load_flow(circuit.secondary, loads, source)
        group = self._groups[circuit.ekey]
        if group.nodes_with_open_neutral(loads):
            return NOTE_OPEN_NEUTRAL
        emf = np.array([voltage*circuit.ratio, 0, 0])
        if not group.solve(loads, {(circuit.secondary, circuit.ekey): emf}, {}, {}):
            self._not_converged(circuit)
        return group if group.phases_agree() else NOTE_NO_DATA

    @staticmethod
    def _no_load_power(circuit, voltage):
        """Iron loss and magnetising power (VA) at the ``voltage`` of the primary"""
        return circuit.data.s_no_load_va*(abs(voltage)/(circuit.data.vn_hv_kv*1e3))**2

    def _power(self, circuit, voltage):
        """Power (complex, VA) that the transformer takes from the network above. A circuit
        without a result takes that of its loads, without losses."""
        if voltage is not None and cmath.isnan(voltage):
            return 0j
        solved = None
        if circuit.problem is None and voltage:
            solved = self._solve(circuit, voltage)
        if solved is None or isinstance(solved, str):
            return self.two_wire.power_behind(circuit, self.factors)
        current = solved.source_currents(circuit.secondary, circuit.ekey)[0]
        return voltage*circuit.ratio*np.conj(current) + self._no_load_power(circuit, voltage)

    # Results

    def _add_results(self, circuit, nodes, elements, circuit_nodes):
        """Put the values of a circuit into the results"""
        elements.pop(circuit.ekey, None)
        voltage = self._primary_voltage(circuit, nodes)
        dead = voltage is not None and cmath.isnan(voltage)
        if circuit.problem is None and voltage is None:
            # The network above has no result, for a reason that is told there
            return self._leave_out(circuit, None)
        if circuit.problem is not None:
            return self._leave_out(circuit, NOTE_NOT_POSSIBLE + circuit.problem)
        loads = self._loads(circuit)
        loads.pop(None)
        if dead:
            self._add_dead(circuit, circuit.nodes | circuit.dead_nodes, elements, circuit_nodes)
            elements[circuit.ekey] = ('trafo_1ph', dict.fromkeys(('p_hv_mw', 'q_hv_mvar', 'loading_percent', 'pl_mw'), 0.0))
            return None
        group = self._solve(circuit, voltage)
        if isinstance(group, str):
            return self._leave_out(circuit, group)

        # Step 1: the nodes. The voltage drop counts from the secondary terminals
        base = circuit.vn_kv*1e3
        poles = {node: group.phase_voltages(node)[0] for node in circuit.nodes}
        returns = group.protective_voltages()
        for node, u in poles.items():
            values = circuit_nodes[node] = {
                'vm_pu': np.float64(abs(u)/base), 'va_degree': np.float64(math.degrees(cmath.phase(u))),
                'drop': np.float64((abs(poles[circuit.secondary]) - abs(u))/base*100)}
            if returns[node][0] is not None:
                values['u_n_pe_v'] = np.float64(returns[node][0])
        # Step 2: the transformer
        current = abs(group.source_currents(circuit.secondary, circuit.ekey)[0])
        power, magnetising = self._power(circuit, voltage), self._no_load_power(circuit, voltage)
        rated = circuit.data.sn_kva*1e3
        loading = max(abs(power)/abs(voltage)*circuit.data.vn_hv_kv, current*circuit.data.vn_lv_kv)*1e3/rated*100
        elements[circuit.ekey] = ('trafo_1ph', {
            'p_hv_mw': np.float64(power.real/1e6), 'q_hv_mvar': np.float64(power.imag/1e6),
            'loading_percent': np.float64(loading),
            'pl_mw': np.float64((magnetising.real + current**2*circuit.data.z_ohm.real)/1e6)})
        # Step 3: the loads and lines
        for ekey, found in loads.items():
            power = sum(load.s_va*(1 if load.constant_power else abs(poles[load.node]/load.u_v)**2) for load in found)
            elements[ekey] = self._load_values(ekey, power)
        currents = group.return_currents()
        for ekey, index in group.lines.items():
            values = self._line_values(group, ekey, index)
            for conductor, name in ((N, 'i_n_ka'), (PE, 'i_pe_ka')):
                if conductor in currents[ekey]:
                    value = currents[ekey][conductor]
                    values[name] = None if value is None else np.float64(value/1e3)
            elements[ekey] = ('line', values)
        self._add_dead(circuit, circuit.dead_nodes, elements, circuit_nodes)
        return None

    def _load_values(self, ekey, power):
        """``(kind, values)`` of a load or source that takes ``power`` (VA). The power of a
        generator counts in the other direction."""
        kind = KINDS.get(self.network.base_elements[ekey].code, 'load')
        sign = -1 if kind == 'sgen' else 1
        return kind, {'p_mw': np.float64(sign*power.real/1e6), 'q_mvar': np.float64(sign*power.imag/1e6)}

    def _line_values(self, group, ekey, index):
        """Values of a line, with the names of an unbalanced run for the phase a"""
        u, _w, _section = group.sections[index]
        into, out, losses = group.line_flow(index)
        s_from = group.phase_voltages(u)[0]*np.conj(into[0])/1e6
        size = max(abs(into[0]), abs(out[0]))
        data = next(data for data in self.network.base_elements[ekey].equipment() if isinstance(data, LineData))
        return {'p_a_from_mw': np.float64(s_from.real), 'q_a_from_mvar': np.float64(s_from.imag),
                'pl_a_mw': np.float64(losses/1e6), 'i_a_ka': np.float64(size/1e3),
                'loading_a_percent': np.float64(size/1e3/(data.max_i_ka*data.df*data.parallel)*100)}

    def _add_dead(self, circuit, dead, elements, circuit_nodes):
        """Nodes without supply have no voltage, and their loads and lines no power"""
        circuit_nodes.update({node: dict.fromkeys(('vm_pu', 'va_degree', 'drop'), np.float64(NAN)) for node in dead})
        for ekey in circuit.ekeys:
            element = self.network.base_elements[ekey]
            if ekey in elements or not dead & set(self.network.element_nodes(ekey)):
                continue
            if element.code in constants.LINE_ELEMENT_CODES:
                elements[ekey] = ('line', dict.fromkeys(('p_a_from_mw', 'q_a_from_mvar', 'pl_a_mw', 'i_a_ka',
                                                         'loading_a_percent'), np.float64(0)))
            elif element.code in constants.CIRCUIT_LOAD_CODES and ekey not in self.two_wire.circuits:
                elements[ekey] = self._load_values(ekey, 0j)

    def _leave_out(self, circuit, reason):
        """No result for a circuit. ``reason`` None: it belongs to the part of the network
        above that has none, and gets the reason from there."""
        # The nodes of a circuit with another supply are in the network of pandapower
        nodes = () if circuit.problem == OTHER_SUPPLY else tuple(sorted(circuit.nodes | circuit.dead_nodes))
        busbars = tuple(ekey for ekey in circuit.ekeys if self.network.base_elements[ekey].code == 'element_busbar')
        causes = tuple(sorted(self._groups[circuit.ekey].lines_without_data)) if reason == NOTE_NO_DATA else (
            tuple(sorted(self.two_wire.loads(circuit))) if reason == NOTE_OPEN_NEUTRAL else (circuit.ekey,))
        self.unsolved.append(UnsolvedZones(reason, busbars, causes, nodes, (circuit.ekey, *circuit.ekeys)))

    def all_unsolved(self, unsolved):
        """The :class:`UnsolvedZones` ``unsolved`` of the network above together with those
        of the circuits. A circuit without a result only because of the network above
        joins the part there."""
        found = list(unsolved)
        for item in self.unsolved:
            if item.reason is not None:
                found.append(item)
                continue
            primary = self.two_wire.circuits[item.ekeys[0]].primary
            for k, part in enumerate(found):
                if primary in part.nodes:
                    found[k] = part._replace(nodes=tuple(sorted({*part.nodes, *item.nodes})),
                                             ekeys=tuple(sorted({*part.ekeys, *item.ekeys})))
        return tuple(found)

#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Manu Varkey

"""Faults in the circuits behind single-phase transformers (ADR 0086, stage 5).

These circuits are not in the network of pandapower. :meth:`TwoWireFaults.add_loops`
puts the loop impedance of each of their nodes next to the results of pandapower. The
line to earth fault study then treats them as all other nodes: it adds the correction of
the return path, and gets the fault to earth and the fault between the two poles.

The loop is the network above the primary, the short circuit impedance of the
transformer, and the lines behind it. IEC 60909-0 has an impedance correction factor
K_T for three phase transformers only, so there is none here. Motors behind the
transformer give no current to the fault, as single phase motors elsewhere."""

import math

from ..powerengine.shortcircuit import BusFault
from ..studyresults import NOTE_NOT_POSSIBLE

BASIS_PRIMARY = 'Phase to neutral fault at the primary of the single-phase transformer not known: no fault current'
CASES = ('max', 'min')


class TwoWireFaults:
    """The loops of all two-wire circuits of ``network``, with the
    :class:`ReturnPathModel` ``return_path`` and the ``settings`` (:class:`FaultSettings`)"""

    def __init__(self, network, return_path, settings):
        self.two_wire = network.two_wire
        self.return_path = return_path
        self.settings = settings
        self.unknown = {}  # {gnode: why it has no fault current}

    def add_loops(self, solved, node_vn_kv):
        """Add the nodes behind the transformers to ``solved`` ``{case: {gnode: BusFault}}``
        and ``node_vn_kv`` ``{gnode: kV}`` of the network of pandapower. A
        :class:`BusFault` there has the loop from pole to pole as Z1 and as Z0, so that
        (2*Z1 + Z0)/3 is the loop, as for a line to earth fault."""
        circuits = self.two_wire.circuits.values()
        if not circuits:
            return
        # Step 1: the loop at the primary
        neutral = self.return_path.neutral_corrections(node_vn_kv) if any(
            '-' not in (circuit.data.phase or '-') for circuit in self.two_wire.calculated) else {}
        loops = {}
        for circuit in circuits:
            if circuit.problem is not None:
                self._leave_out(circuit, NOTE_NOT_POSSIBLE + circuit.problem)
                continue
            if circuit.primary not in solved['max']:
                continue
            found = {case: self._primary_loop(circuit, case, solved[case][circuit.primary], neutral) for case in CASES}
            if None in found.values():
                self._leave_out(circuit, BASIS_PRIMARY)
            else:
                loops[circuit.ekey] = found
        # Step 2: with the transformer and the lines behind it
        calculated = [circuit for circuit in circuits if circuit.ekey in loops]
        node_vn_kv.update({node: circuit.vn_kv for circuit in calculated for node in circuit.nodes})
        lines = self.return_path.reference_loops(node_vn_kv)
        at_fault = complex(self.settings.r_fault_ohm, self.settings.x_fault_ohm)
        for circuit in calculated:
            for node in circuit.nodes:
                for case in CASES:
                    z = loops[circuit.ekey][case]*circuit.ratio**2 + circuit.data.z_ohm + lines[node][case] + at_fault
                    solved[case][node] = BusFault(None, None, z, z)

    def _primary_loop(self, circuit, case, fault, neutral):
        """The loop (Ohm) between the two terminals of the primary, without the impedance
        of the fault itself. None if the neutral there is not known."""
        at_fault = complex(self.settings.r_fault_ohm, self.settings.x_fault_ohm)
        if '-' in (circuit.data.phase or '-'):
            # Between two phases. Z2 = Z1. A primary without supply has no impedance (NaN)
            return 2*(fault.z1 - at_fault)
        correction = neutral.get(circuit.primary, {}).get(case)
        if correction is None:
            return complex(math.nan, math.nan) if math.isnan(abs(fault.z1)) else None
        return (2*fault.z1 + fault.z0)/3 - at_fault + correction

    def _leave_out(self, circuit, reason):
        if circuit.ekeys and self.two_wire.of_node(circuit.secondary) is not None:
            self.unknown.update(dict.fromkeys(circuit.nodes, reason))

# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Manu Varkey

"""Short-circuit selectivity of the protection devices of a network (ADR 0059).

:class:`Selectivity` finds the pairs: each protection device with the nearest
one above it that has a trip curve (``topology.LINE_CURVE``), because the check
compares two curves. The let-through and disconnection checks do not go past a
breaker or fuse with a missing curve: they need the device that really clears
the fault (ADR 0065, F2). Two devices are compared in ``model/selectivity.py``.

If there is a transformer between the two devices, they see different currents
for the same fault. The current of the lower device is multiplied by the
voltage ratio to get the current at the upper one. For an L-G fault the vector
group matters too: behind a Dyn transformer only 1/sqrt(3) of that current flows
in the HV lines (:class:`protectionduty.FaultCurrent`).
"""

from dataclasses import dataclass

from .protectionduty import (curve_unknown, earth_fault_at, has_line_curve, largest, missing_curve, node_faults, refer,
                             result_value)
from .selectivity import Device, Pair, PairCheck, combine
from .shortcircuitdata import device_sc_data
from .supplysides import SupplySides
from .topology import LINE_CURVE

FAULT_ANY = 'max'                 # the larger of the two (no transformer between)
FAULT_3PH = '3ph'
FAULT_LG = 'lg'                   # of one phase: L-G or L-N, the larger one


@dataclass(frozen=True)
class Case:
    """One comparison of a device with one device above it, for one type of
    fault"""
    upstream: tuple               # key of the upstream device
    pair: Pair
    ik_a: float                   # largest fault at the lower device
    share: float                  # part of a fault of one phase seen above a transformer, else 1
    fault: str                    # FAULT_*

    def check(self):
        """The :class:`selectivity.PairCheck`, or None if a trip curve is missing"""
        return PairCheck.of(self.pair, self.ik_a)


class Selectivity:
    """Selectivity of the protection devices of a network with the devices
    above them.

    ``node_results`` is ``{gnode: result fields}`` of the analysis.
    ``frequency_hz`` is the grid frequency. It is needed for fuses whose
    pre-arcing I²t has to be calculated from the cut-off chart. Each result is
    calculated when it is first asked for, and then kept.

    A device that is fed from both sides (``supply_sides``) is compared on each side with the
    devices above it there. Only a side with loads beyond the device counts: two incoming breakers
    of a board are not a pair, as only a source lies beyond each of them."""

    def __init__(self, network, node_results, frequency_hz, supply_sides=None):
        self.network = network
        self.node_results = node_results
        self.frequency_hz = frequency_hz
        self.supply_sides = supply_sides or SupplySides(network)
        self._results = dict()

    def device(self, element):
        """The :class:`Device` of a protection element"""
        vn_kv = result_value(element.res_fields, 'vn_kv')
        sc = device_sc_data(element, vn_kv, self.frequency_hz)
        isc = element.fields.get('Isc', {}).get('value') or 0
        in_a = element.fields.get('In', {}).get('value') or 0
        return Device(getattr(element, 'line_protection_model', None), sc,
                      element.code == 'element_fuse', isc*1000, getattr(element, 'ground_protection_model', None),
                      in_a, vn_kv)

    def result(self, ekey):
        """``SelectivityResult`` of a protection device with its nearest
        upstream device (the worst of several), or None"""
        if not self.node_results:
            return None
        if ekey not in self._results:
            self._results[ekey] = self._work_out(ekey)
        return self._results[ekey]

    def _work_out(self, ekey):
        results = []
        for case in self.cases(ekey):
            check = case.check()
            if check is not None:
                result = check.result()
                result.upstream = case.upstream
                result.kappa = case.pair.kappa
                results.append(result)
        return combine(results)

    def missing(self, ekey):
        """The trip curve without which the selectivity of a device is not known, in plain words,
        or None: its own one, or that of a device it is compared with"""
        elements = self.network.base_elements
        if not has_line_curve(elements[ekey]):
            return None
        pairs = [(elements[ekey], elements[case.upstream]) for case in self.cases(ekey)]
        return next((missing_curve(device) for pair in pairs for device in pair if curve_unknown(device)), None)

    def devices_above(self, ekey):
        """Keys of the devices that a protection device is compared with, sorted"""
        sides = self.supply_sides.of(ekey)
        if sides:
            return sorted({key for side in sides if side.feeds_loads
                           for key in side.context.selectivity.devices_above(side.ekey)})
        return sorted(self.network.topology.devices_above(ekey, LINE_CURVE))

    def cases(self, ekey):
        """The comparisons (:class:`Case`) of a protection device with the
        nearest devices above it, for each type of fault that is seen
        differently there"""
        if not self.node_results:
            return []
        sides = self.supply_sides.of(ekey)
        if sides:
            return [case for side in sides if side.feeds_loads for case in side.context.selectivity.cases(side.ekey)]
        topology = self.network.topology
        element = self.network.base_elements[ekey]
        # Step 1: the largest fault currents between phases and of one phase (to
        # earth or neutral) that can occur on the circuit of the device. They are
        # kept apart, as a transformer changes them differently.
        terminals = node_faults(self.node_results, set(self.network.element_nodes(ekey)), element)
        if any(node.neutral_unknown for node in terminals):
            return []
        ik3 = largest(node.between_max for node in terminals)
        ik1 = largest(node.single_max for node in terminals)
        kappa = largest(node.kappa for node in terminals)
        vn_down = result_value(element.res_fields, 'vn_kv')
        if not ik3 and not ik1:
            return []
        # Step 2: compare with each of the nearest devices above
        down = self.device(element)
        found = []
        for up_key in self.devices_above(ekey):
            up_element = self.network.base_elements[up_key]
            up = self.device(up_element)
            vn_up = result_value(up_element.res_fields, 'vn_kv')
            ratio = refer(1, vn_down, vn_up) if vn_down and vn_up else 1.0
            share = earth_fault_at(topology, ekey, up_key).share
            if abs(ratio - 1) < 1e-9 and share == 1:
                cases = [(max(ik3 or 0, ik1 or 0), 1.0, 1.0, FAULT_ANY)]
            else:
                # A transformer lies between. The three phase fault changes with
                # the voltage ratio. The L-G fault also changes with the part of
                # it that flows on the HV side.
                cases = [(ik3 or 0, ratio, 1.0, FAULT_3PH), (ik1 or 0, ratio*share, share, FAULT_LG)]
            found += [Case(up_key, Pair(down, up, case_ratio, kappa), ik*1000, case_share, fault)
                      for ik, case_ratio, case_share, fault in cases if ik > 0]
        return found

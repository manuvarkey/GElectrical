#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
# disconnection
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

"""Automatic disconnection of lines and loads (IEC 60364-4-41).

:class:`Disconnection` answers for a line or load which faults the devices
above it must clear in time, how long they take, and which current makes them
trip within the time limit. The rules P-01 and P-02 and the disconnection
time shown (ADR 0064) read the same faults, so they agree.

It joins what the other parts know: the lowest fault currents of
:class:`faultzones.FaultZones`, the devices that clear a fault
(``topology.CLEARING``), the earthing model with the faults onto return
conductors, and the IT faults, whose second fault has rules of its own.

The rules check reads what one device sees of the faults as ``d`` in its rule
expressions (:class:`DeviceView`).
"""

import math

from ..core import constants
from ..core.expressions import ExpressionError
from .protectionduty import (CLEARED, LINE_EARTH, NO_CURVE, FaultCurrent, carried_to, clearing_time, earth_fault_at,
                             fault_of, largest, node_faults, result_value)
from .topology import CLEARING


class Disconnection:
    """Faults to clear and disconnection times of the lines and loads.

    ``fault_zones`` is the :class:`faultzones.FaultZones` of the network,
    ``earthing`` its earthing model and ``it_faults`` its
    :class:`itfaults.ItFaults` (None: not known)."""

    def __init__(self, network, fault_zones, earthing=None, it_faults=None):
        self.network = network
        self.fault_zones = fault_zones
        self.earthing = earthing
        self.it_faults = it_faults

    def faults(self, ekey):
        """``{device ekey: [FaultCurrent, ...]}``: the faults that each
        upstream device must clear in time for a line or load, as they flow
        at the device. {} without results or devices.

        * A device of the same circuit must clear its Ik min, the lowest
          fault in the zone it protects.
        * The zone of a device beyond a transformer does not reach the
          element. The faults at the element's own nodes are used: the lowest
          L-L and the lowest L-G fault, as the device sees a different share
          of each."""
        topology, zones = self.network.topology, self.fault_zones
        if not zones.node_results:
            return {}
        # Step 1: the lowest faults at the element's own nodes
        element = self.network.base_elements[ekey]
        if element.code in constants.LINE_ELEMENT_CODES:
            nodes = topology.sides(ekey).load
        else:
            nodes = set(self.network.element_nodes(ekey))
        vn_kv = largest(node.vn_kv for node in node_faults(zones.node_results, nodes))
        own = dict()
        for gnode in nodes:
            for phases, i_ka in zones.node_min_faults(gnode).items():
                own[phases] = min(i_ka, own.get(phases, i_ka))
        # No fault result here (no source): the check cannot be made
        if not own:
            return {}
        # Fault onto a return conductor connected at the source end only
        onto_conductor = self.earthing.line_faults.get(ekey) if self.earthing is not None else None
        if onto_conductor is not None:
            own[LINE_EARTH] = min(onto_conductor[1], own.get(LINE_EARTH, onto_conductor[1]))
        # Step 2: the devices beyond a transformer
        results, same_circuit = dict(), []
        for dkey in topology.devices_above(ekey, CLEARING):
            seen = [carried_to(topology, fault_of(phases, i_ka, vn_kv), nodes, dkey)
                    for phases, i_ka in own.items()]
            vn_device = result_value(self.network.base_elements[dkey].res_fields, 'vn_kv')
            other_voltage = not vn_device or not vn_kv or abs(vn_device/vn_kv - 1) >= 1e-6
            if other_voltage or any(fault.transformed for fault in seen):
                results[dkey] = seen
            else:
                same_circuit.append(dkey)
        # Step 3: the devices of the same circuit, all for the lowest Ik min
        if same_circuit:
            values = [zones.ik_min(dkey) for dkey in same_circuit]
            if None in values:
                return {}
            if onto_conductor is not None:
                values.append(onto_conductor[1])
            for dkey in same_circuit:
                results[dkey] = [FaultCurrent(min(values), vn_kv)]
        return results

    def time(self, ekey):
        """``(t_s or None, basis)`` of a line or load: how long its upstream
        devices take to clear the faults of the disconnection rules
        (:meth:`faults`), or None where those rules do not
        apply (no results, IT second fault).

        All upstream devices must trip, so the slowest upper-curve time
        counts, as in the rules."""
        # Step 1: the faults, as the disconnection rules take them
        if not self.fault_zones.node_results or self.earthing is None:
            return None
        if self.it_faults is not None and ekey in self.it_faults.second_elements:
            return None
        devices = self.network.topology.devices_above(ekey, CLEARING)
        if not devices:
            return None, 'No protective device upstream'
        faults = self.faults(ekey)
        i_ka = min((fault.i_ka for seen in faults.values() for fault in seen), default=None)
        if not i_ka:
            return None, 'No fault current found for the check'
        # Step 2: how long the devices take to clear them
        duty = clearing_time(devices, faults)
        fault = 'Ik min %.3f kA' % i_ka
        if duty.fault.transformed:
            # Beyond a transformer: say which fault decides, and what the
            # device sees of it
            device = next(device for device in devices.values() if device.fields['ref']['value'] == duty.ref)
            fault = '%s fault %.3f kA (%.3f kA at %s)' % ('L-G' if duty.fault.earth_fault else 'L-L', duty.fault.i_ka,
                                                          duty.fault.seen_by(device)/1000, duty.ref)
        if duty.outcome == CLEARED:
            return duty.t_s, '%s, cleared by %s' % (fault, duty.ref)
        if duty.outcome == NO_CURVE:
            return None, '%s: no tripping curve for %s' % (fault, duty.ref)
        return None, '%s: below the curve of %s, not disconnected' % (fault, duty.ref)

    def trip_check(self, ekey, device_key):
        """``(Ia, If)`` in A of the disconnection rules: the current that
        makes the device trip within the time limit of the element, and the
        fault it must clear. Of several faults the one closest to not being
        cleared. ``(None, None)`` where the check cannot be made."""
        limit = result_value(self.network.base_elements[ekey].res_fields, 'disc_time_limit')
        device = self.network.base_elements[device_key]
        pairs = []
        for fault in self.faults(ekey).get(device_key, ()):
            model = fault.curve_of(device)
            try:
                i_a = max(model.get_current(limit))
            except (AttributeError, TypeError, ValueError):
                return None, None
            pairs.append((i_a, fault.seen_by(device)))
        if not pairs:
            return None, None
        return max(pairs, key=lambda pair: pair[0]/pair[1] if pair[1] else math.inf)


# Rule expressions (``d``)

class DeviceView:
    """What one device above an element sees of the element's faults, read in
    rule expressions as ``d`` (``clearing_device`` arguments)."""

    def __init__(self, disconnection, ekey, device_key):
        self.disconnection = disconnection
        self.ekey = ekey
        self.device_key = device_key
        self.device = disconnection.network.base_elements[device_key]

    def get(self, name):
        return DEVICE_VALUES[name](self)

    def earth_fault(self):
        return earth_fault_at(self.disconnection.network.topology, self.ekey, self.device_key)

    def second_fault(self):
        return self.disconnection.it_faults.second_at(self.ekey, self.device_key)


DEVICE_VALUES = {
    # L-G fault: the curve that clears it, and the largest phase current at
    # the device as a part of the referred fault current (below 1 beyond a
    # transformer that passes no earth fault current)
    'lg_model': lambda v: v.earth_fault().curve_of(v.device),
    'lg_share': lambda v: v.earth_fault().share,
    # Disconnection rules: trip current at the time limit, and the fault (A)
    'trip_a': lambda v: v.disconnection.trip_check(v.ekey, v.device_key)[0],
    'fault_a': lambda v: v.disconnection.trip_check(v.ekey, v.device_key)[1],
    # IT second fault, as for L-G
    'second_fault_model': lambda v: v.second_fault().curve_of(v.device),
    'second_fault_share': lambda v: v.second_fault().share,
}


def device_view_attribute(obj, name):
    """Attribute resolver of :class:`DeviceView` for rule expressions"""
    if name in DEVICE_VALUES:
        return obj.get(name)
    raise ExpressionError('Unknown device value %r' % name)

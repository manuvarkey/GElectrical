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

The protective device above a circuit must trip within a time limit, even for
the lowest earth fault. For each line or load, :class:`Disconnection` finds

- the earth fault the devices above it must clear (:meth:`~Disconnection.faults`),
- how long they take, shown as the disconnection time (:meth:`~Disconnection.time`),
- the current that makes a device trip within the limit, compared with the
  fault current in rules P-01 and P-02 (:meth:`~Disconnection.trip_values`).

The rules and the disconnection time shown (ADR 0064) use the same fault
currents, so they always agree.

The time limit protects against electric shock. It holds for faults to earth
only. Faults between live conductors (L-L and L-N) must be cleared before the
conductors overheat, see :mod:`conductorheating` (ADR 0091).

In an IT system the devices must clear a second fault instead. Lines and loads
that are checked for it (rules E-17 and E-18) have no disconnection time here.

Rule expressions read these values as ``d``: how one device sees the faults of
the element (:class:`DeviceView`).
"""

import math

from ..core import constants
from ..core.expressions import ExpressionError
from .protectionduty import (CLEARED, LINE_EARTH, NO_CURVE, carried_to, clearing_time,
                             earth_fault_at, fault_of, is_rcd, largest, node_faults, operating_current,
                             refer, result_value)
from .ruleinfo import MissingData, NoCurve
from .supplysides import SupplySides
from .topology import CLEARING


class Disconnection:
    """Faults to clear and disconnection times of the lines and loads.

    ``fault_zones`` is the :class:`faultzones.FaultZones` of the network,
    ``earthing`` its earthing model and ``it_faults`` its
    :class:`itfaults.ItFaults`. The last two may be None. Without an earthing
    model there is no disconnection time. ``supply_sides`` (:class:`supplysides.SupplySides`) has
    the lines that are fed from both ends."""

    def __init__(self, network, fault_zones, earthing=None, it_faults=None, supply_sides=None):
        self.network = network
        self.fault_zones = fault_zones
        self.earthing = earthing
        self.it_faults = it_faults
        self.supply_sides = supply_sides or SupplySides(network)

    def _nodes(self, ekey):
        """The nodes at which the faults of a line (its load end) or load are taken"""
        if self.network.base_elements[ekey].code in constants.LINE_ELEMENT_CODES:
            return self.network.topology.sides(ekey).load
        return set(self.network.element_nodes(ekey))

    def applies(self, ekey):
        """False where no earth fault has to be disconnected in the time limit, as the
        devices are not meant to clear it (:meth:`faultzones.FaultZones.earth_fault_not_counted`):
        neither at the element nor in the zone of a device above it. True without
        results or without a device above, which the rules report."""
        zones, nodes = self.fault_zones, self._nodes(ekey)
        devices = self.network.topology.devices_above(ekey, CLEARING)
        if not zones.node_results or not nodes or not devices or self._onto_conductor(ekey) is not None:
            return True
        vn_kv = self._voltage(nodes)
        for dkey in devices:
            if not self._other_side(dkey, nodes, vn_kv):
                nodes = nodes | zones.zone_nodes(dkey)
        # Nodes without results say nothing
        known = [gnode for gnode in nodes if zones.node_results.get(gnode)]
        return not known or not all(zones.earth_fault_not_counted(gnode) for gnode in known)

    def faults(self, ekey):
        """The earth fault that each device above a line or load must clear in time,
        as ``{device ekey: FaultCurrent}``. Empty without results, without a device
        above, or where no earth fault counts (:meth:`applies`).

        * A device on the same side of the transformers as the element must
          clear the lowest earth fault in the zone it protects.
        * A device on the other side of a transformer has a zone that ends at
          the transformer, so that does not cover the element. The fault
          current at the element itself is used."""
        topology, zones = self.network.topology, self.fault_zones
        if not zones.node_results:
            return {}
        # Step 1: the lowest earth fault at the element's own nodes. If one that
        # counts was not solved, there is nothing to check (ADR 0066).
        nodes = self._nodes(ekey)
        vn_kv = self._voltage(nodes)
        if any(zones.lg_unknown(gnode) for gnode in nodes):
            return {}
        # No fault current here, for example without a source: nothing to check
        if not any(zones.node_min_faults(gnode) for gnode in nodes):
            return {}
        # A line whose return conductor is connected at the source end only: a
        # phase can touch that conductor at the far end (ADR 0046)
        own = self._lowest(nodes, self._onto_conductor(ekey))
        # Step 2: the devices on the same side of the transformers. If there are
        # several in parallel, each must clear the lowest fault of them all.
        devices = topology.devices_above(ekey, CLEARING)
        across = {dkey for dkey in devices if self._other_side(dkey, nodes, vn_kv)}
        lowest = own
        for dkey in devices:
            if dkey in across:
                continue
            zone = zones.zone_nodes(dkey)
            if any(zones.lg_unknown(gnode) for gnode in zone) or not any(zones.node_min_faults(gnode) for gnode in zone):
                return {}
            lowest = self._lowest(zone, lowest)
        # Step 3: the fault as each device sees it
        results = dict()
        for dkey in devices:
            i_ka = own if dkey in across else lowest
            if i_ka is not None:
                results[dkey] = carried_to(topology, fault_of(LINE_EARTH, i_ka, vn_kv), nodes, dkey)
        return results

    def _voltage(self, nodes):
        """Voltage (kV) of the nodes of an element"""
        return largest(node.vn_kv for node in node_faults(self.fault_zones.node_results, nodes))

    def _lowest(self, nodes, i_ka=None):
        """The lowest earth fault (kA) at the nodes and ``i_ka``, or None"""
        found = [self.fault_zones.node_min_faults(gnode).get(LINE_EARTH) for gnode in nodes]
        return min((value for value in (*found, i_ka) if value is not None), default=None)

    def _onto_conductor(self, ekey):
        """The lowest fault (kA) of a phase onto the return conductor of a line that is
        connected at the source end only (ADR 0046), or None"""
        found = self.earthing.line_faults.get(ekey) if self.earthing is not None else None
        return None if found is None else found[1]

    def _other_side(self, dkey, nodes, vn_kv):
        """True if a transformer lies between the nodes and a device above them"""
        vn_device = result_value(self.network.base_elements[dkey].res_fields, 'vn_kv')
        if not vn_device or not vn_kv or abs(vn_device/vn_kv - 1) >= 1e-6:
            return True
        return carried_to(self.network.topology, fault_of(LINE_EARTH, 0, vn_kv), nodes, dkey).transformed

    def time(self, ekey):
        """Disconnection time of a line or load as ``(t_s, basis)``.

        ``t_s`` is the time (s) in which the devices above clear the faults of
        :meth:`faults`, or None if they do not. ``basis`` says in words which
        fault and device give the time, or why there is none. The method
        returns None instead of a pair if there is nothing to show: no
        results, or an IT second fault that has its own rules.

        All devices above must trip before the fault is off, so the slowest one
        gives the time. A line that is fed from both ends is off when both sides are cleared."""
        sides = self.supply_sides.of(ekey)
        if sides:
            times = [side.context.disconnection.time(side.ekey) for side in sides]
            times = [time for time in times if time is not None]
            # A side that is not cleared, or not known, decides
            return max(times, key=lambda time: math.inf if time[0] is None else time[0], default=None)
        # Step 1: the fault to clear, the same as in the disconnection rules
        if not self.fault_zones.node_results or self.earthing is None or not self.applies(ekey):
            return None
        if self.it_faults is not None and ekey in self.it_faults.second_elements:
            return None
        devices = self.network.topology.devices_above(ekey, CLEARING)
        if not devices:
            return None, 'No protective device upstream'
        faults = self.faults(ekey)
        if not any(fault.i_ka for fault in faults.values()):
            if self._unknown(ekey):
                return None, 'Earth fault current not solved: not checked'
            return None, 'No fault current found for the check'
        # Step 2: how long the devices take to clear it
        devices = {dkey: self.network.base_elements[dkey] for dkey in faults}
        duty = clearing_time(devices, {dkey: [fault] for dkey, fault in faults.items()})
        dkey = next(dkey for dkey, device in devices.items() if device.fields['ref']['value'] == duty.ref)
        if duty.fault.transformed:
            # The device is on the other side of a transformer: also the current that
            # flows at the device
            fault = 'L-G fault %.3f kA (%.3f kA at %s)' % (duty.fault.i_ka, duty.fault.seen_by(devices[dkey])/1000, duty.ref)
        elif duty.fault.i_ka <= (self.fault_zones.ik_min(dkey) or 0)*(1 + 1e-9):
            # Next to a source L-G and L-N are equal but for the rounding of the
            # computer, which must not decide the text
            fault = 'Ik min %.3f kA' % duty.fault.i_ka
        else:
            # Ik min of the device is a fault between live conductors
            fault = 'L-G fault %.3f kA' % duty.fault.i_ka
        missing = self.fault_zones.smallest_fault_missing(ekey)
        if duty.outcome == CLEARED and missing is not None:
            # The real fault is smaller, so the time is longer than this one
            return None, 'Not known. Missing data: %s' % missing
        if duty.outcome == CLEARED:
            return duty.t_s, '%s, cleared by %s' % (fault, duty.ref)
        if duty.outcome == NO_CURVE:
            return None, '%s: no tripping curve for %s' % (fault, duty.ref)
        return None, '%s: below the curve of %s, not disconnected' % (fault, duty.ref)

    def _unknown(self, ekey):
        """True if an earth fault that the devices above must clear could not be worked
        out: at the element's own nodes, or in the zone of a device above it"""
        zones, nodes = self.fault_zones, self._nodes(ekey)
        for dkey in self.network.topology.devices_above(ekey, CLEARING):
            nodes = nodes | zones.zone_nodes(dkey)
        return any(zones.lg_unknown(gnode) for gnode in nodes)

    def trip_values(self, ekey, device_key):
        """The two currents the disconnection rules compare, in A: ``(Ia, If)``.

        ``Ia`` makes the device trip within the time limit of the element, and
        ``If`` is the fault current at the device. The rule passes if Ia is
        below If.

        Raises :class:`ruleinfo.NoCurve` if the device has no trip curve, which
        fails the rule (D1), and :class:`ruleinfo.MissingData` if the check
        cannot be made for want of data: no results, no fault current (for
        example an earth fault that could not be worked out, ADR 0066), or no
        time limit (ADR 0065 D3)."""
        element = self.network.base_elements[ekey]
        device = self.network.base_elements[device_key]
        ref = device.fields['ref']['value']
        # Step 1: the fault the device must clear
        if not self.fault_zones.node_results:
            raise MissingData('short circuit results')
        fault = self.faults(ekey).get(device_key)
        if fault is None:
            self._no_faults(ekey, device_key)
        # Step 2: the current that trips the device within the limit
        model = fault.curve_of(device)
        if model is None:
            raise NoCurve('%s has no trip curve' % ref)
        limit = result_value(element.res_fields, 'disc_time_limit')
        if limit is None:
            raise MissingData('disconnection time limit')
        try:
            return max(model.get_current(limit)), fault.seen_by(device)
        except ValueError:
            # The curve has no points: as good as no curve
            raise NoCurve('%s has no trip curve' % ref) from None

    def _no_faults(self, ekey, device_key):
        """Raise the reason why :meth:`faults` found no fault for the device
        (the same steps, in the same order)."""
        element = self.network.base_elements[ekey]
        ref = element.fields['ref']['value']
        # Step 1: where the faults are taken
        if element.code in constants.LINE_ELEMENT_CODES:
            nodes = self.network.topology.sides(ekey).load
            where = 'at the load end of %s' % ref
        else:
            nodes = set(self.network.element_nodes(ekey))
            where = 'at %s' % ref
        # Step 2: an earth fault that could not be worked out (ADR 0066)
        if self._unknown(ekey):
            raise MissingData('earth fault current, which could not be worked out here')
        # Step 3: no fault current at the element's nodes, for example a part
        # of the network the short circuit analysis did not reach
        if not any(self.fault_zones.node_min_faults(gnode) for gnode in nodes):
            raise MissingData('short circuit results %s' % where)
        # Step 4: no fault current in the zone of a device above; a device in
        # parallel needs those of all of them
        unknown = [dkey for dkey in self.network.topology.devices_above(ekey, CLEARING)
                   if self._lowest(self.fault_zones.zone_nodes(dkey)) is None] or [device_key]
        raise MissingData('smallest earth fault current in the circuit of %s' % ', '.join(self.network.base_elements[dkey].fields['ref']['value']
                                                     for dkey in unknown))

    def trip_check(self, ekey, device_key):
        """:meth:`trip_values`, or ``(None, None)`` if the check cannot be made
        (no curve or no data)"""
        try:
            return self.trip_values(ekey, device_key)
        except (MissingData, NoCurve):
            return None, None


# Rule expressions (``d``)

class DeviceView:
    """The faults of an element as one device above it sees them. Rule
    expressions read these values as ``d`` in ``clearing_device`` arguments."""

    def __init__(self, disconnection, ekey, device_key):
        self.disconnection = disconnection
        self.ekey = ekey
        self.device_key = device_key
        self.device = disconnection.network.base_elements[device_key]

    def get(self, name):
        return DEVICE_VALUES[name](self)

    def earth_fault(self):
        """How an L-G fault of the element divides between the phases at the
        device (its current is not set)"""
        return earth_fault_at(self.disconnection.network.topology, self.ekey, self.device_key)

    def second_fault(self):
        """The IT second fault of the element, at the device"""
        return self.disconnection.it_faults.second_at(self.ekey, self.device_key)

    def ref(self):
        return self.device.fields['ref']['value']

    # Trip curves. A breaker or fuse without one fails the rule (owner,
    # 2026-12-23, D1): :class:`ruleinfo.NoCurve`, not missing data.

    def curve(self, model):
        if model is None:
            raise NoCurve('%s has no trip curve' % self.ref())
        return model

    def second_fault_operating_a(self):
        """Ia of the IT second fault (E-18): the fault current that makes the
        device trip within the time limit, at the place of the fault"""
        fault = self.second_fault()
        limit = result_value(self.disconnection.network.base_elements[self.ekey].res_fields, 'disc_time_limit')
        if is_rcd(self.device) and fault.trips_earth_release:
            if not self.device.fields['I0']['value']:
                raise MissingData('%s of %s' % (self.device.fields['I0']['caption'], self.ref()))
        else:
            self.curve(fault.curve_of(self.device))
            if limit is None:
                raise MissingData('disconnection time limit')
        value = operating_current(self.device, fault, limit)
        if value is None:
            raise NoCurve('%s has no trip curve' % self.ref())
        return value

    # Voltage ratios (ADR 0065 P5). The rules read these factors by name, so
    # that no rule works out a voltage ratio itself: once one was written upside
    # down (C69). A missing or zero voltage is missing data.

    def device_kv(self):
        """Voltage of the device (its *Vn* result). The analysis writes Vn, so
        without it the element has no analysis results (it is not energised)."""
        return _voltage(self.device.res_fields.get('vn_kv'), 'analysis results of %s' % self.ref())

    def to_line(self):
        """Factor from a current at the device to the voltage on the source side of the circuit"""
        fault = self.earth_fault()
        if not fault.transformed:
            # No transformer between them, so they have one voltage. It need not be known: a part
            # without a supply may have none (backlog C153)
            return 1.0
        return voltage_ratio(self.device_kv(), self.side_kv(load_side=False))/fault.ratio

    def side_kv(self, load_side):
        """Voltage of the nodes on the source side (or the load side) of the
        element. The nodes of one side of a line have one voltage; if they
        differ, the voltage is not clear and is taken as missing."""
        network = self.disconnection.network
        nodes = (network.get_downstream_node_of_element if load_side else
                 network.get_upstream_node_of_element)(self.ekey)
        where = 'analysis results at the %s end' % ('load' if load_side else 'source')
        voltages = set(_voltage(node.res_fields.get('vn_kv'), where) for node in nodes.values())
        if len(voltages) != 1:
            raise MissingData(where)
        return voltages.pop()

    def rated_lv_kv(self):
        """Rated LV voltage of a transformer (its *vn_lv_kv* input)"""
        element = self.disconnection.network.base_elements[self.ekey]
        field = element.fields.get('vn_lv_kv')
        caption = field['caption'] if field else 'LV voltage'
        return _voltage(field, '%s of %s' % (caption, element.fields['ref']['value']))

    def second_fault_kv(self):
        """Voltage of the IT second fault of the element"""
        it_faults = self.disconnection.it_faults
        value = it_faults.second_vn_kv(self.ekey) if it_faults is not None else None
        return _voltage({'value': value}, 'voltage of the second fault')


def _voltage(field, reason):
    """The voltage (kV) of a field or result. MissingData if it is missing, not
    a number or 0, as no current can be converted with it."""
    value = field.get('value') if isinstance(field, dict) else None
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value == 0:
        raise MissingData(reason)
    return value


def voltage_ratio(from_kv, to_kv):
    """``refer(1, from_kv, to_kv)``: the factor that converts a current at
    ``from_kv`` to the current at ``to_kv``"""
    return refer(1, from_kv, to_kv)


DEVICE_VALUES = {
    # L-G fault: the releases of the device that clear it, and the part of the
    # fault current that flows in the most loaded phase at the device. The part
    # is 1 without a transformer between, and 0.577 (1/sqrt 3) behind a Dyn one.
    'lg_model': lambda v: v.curve(v.earth_fault().curve_of(v.device)),
    'lg_share': lambda v: v.earth_fault().share/v.earth_fault().ratio,
    # Disconnection rules: the current that trips the device within the time
    # limit, and the fault current at the device (A)
    'trip_a': lambda v: v.disconnection.trip_values(v.ekey, v.device_key)[0],
    'fault_a': lambda v: v.disconnection.trip_values(v.ekey, v.device_key)[1],
    # The line curve of the device (overload and short circuit protection)
    'line_curve': lambda v: v.curve(getattr(v.device, 'line_protection_model', None)),
    # IT second fault: the same two values as for the L-G fault, and Ia (E-18)
    'second_fault_model': lambda v: v.curve(v.second_fault().curve_of(v.device)),
    'second_fault_share': lambda v: v.second_fault().share,
    'second_fault_operating_a': lambda v: v.second_fault_operating_a(),
    # Voltage ratios: multiply a current at the first voltage by the factor to
    # get the current at the second. Line and motor rules: device to the
    # source side of the circuit, and the fault at the origin (source side) or
    # far end (load side) of a line to the device. Transformer rules: device to
    # the rated LV voltage, at which the damage curve is given. For a circuit behind a
    # single-phase transformer they have its real ratio (``ratio``). IT second fault:
    # device to the voltage of the fault.
    'to_line': lambda v: v.to_line(),
    'from_origin': lambda v: voltage_ratio(v.side_kv(load_side=False), v.device_kv())*v.earth_fault().ratio,
    'from_far_end': lambda v: voltage_ratio(v.side_kv(load_side=True), v.device_kv())*v.earth_fault().ratio,
    'to_lv': lambda v: voltage_ratio(v.device_kv(), v.rated_lv_kv()),
    'to_second_fault': lambda v: voltage_ratio(v.device_kv(), v.second_fault_kv()),
}


def device_view_attribute(obj, name):
    """Attribute resolver of :class:`DeviceView` for rule expressions"""
    if name in DEVICE_VALUES:
        return obj.get(name)
    raise ExpressionError('Unknown device value %r' % name)

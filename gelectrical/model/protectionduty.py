#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
# protectionduty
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

"""What a protective device does at a fault (ADR 0065)

One place for the questions that the rules check, the earthing model and
the selectivity ask about the devices that clear a fault:

* the fault current as the device sees it, at its own voltage and on its
  side of the transformers between (:class:`FaultCurrent`,
  :func:`carried_to`, :func:`refer`),
* the fault currents worked out at a node (:class:`NodeFaults`),
* how long the devices take to clear it (:func:`clearing_time`),
* the current that makes a device trip in a given time
  (:func:`operating_current`).

Which devices lie above a circuit is answered by :mod:`topology`.
"""

import math
from dataclasses import dataclass, replace
from typing import Optional

# Residual current devices (circuit breaker subtypes)
RCD_SUBTYPES = ('RCCB', 'RCBO')
# A device that does not trip within this time (s) is taken as not tripping
NO_TRIP_TIME = 1e5

# Currents in the three phases for each type of fault, as parts of the fault
# current
LINE_EARTH = (1, 0, 0)
LINE_LINE = (1, -1, 0)

# Outcomes of a clearing time
CLEARED = 'cleared'
NO_CURVE = 'no curve'          # a device has no tripping curve
BELOW_CURVE = 'below curve'    # the current does not make a device trip


# Devices

def is_rcd(element):
    """True for a residual current device (RCCB or RCBO breaker)"""
    return element.code == 'element_circuitbreaker' and element.fields['subtype']['value'] in RCD_SUBTYPES


def device_model(device):
    """Protection curve of a device used for earth faults: its earth-fault
    model if it has one, else its line model"""
    return getattr(device, 'ground_protection_model', None) or getattr(device, 'line_protection_model', None)


def only_switches(device):
    """True for a contactor without a tripping curve (no overload relay): it
    switches the circuit but does not clear a fault. The device above it
    does."""
    return device.code == 'element_contactor' and device_model(device) is None


# Currents at different voltages

def refer(current, from_kv, to_kv):
    """``current`` at ``from_kv`` as it flows at ``to_kv``, through the
    transformers between them. The power is the same on both sides, so the
    higher voltage carries the smaller current."""
    return current*(from_kv/to_kv)


def device_scale(device, vn_kv):
    """Factor that converts a current at the fault node voltage ``vn_kv`` to
    the device's own voltage (1 if either voltage is unknown)"""
    device_vn = device.res_fields.get('vn_kv', {}).get('value')
    return refer(1, vn_kv, device_vn) if vn_kv and device_vn else 1


@dataclass(frozen=True)
class FaultCurrent:
    """A fault current with the voltage it flows at and its share in each
    phase.

    Beyond a transformer the phases carry other shares: for an L-G fault
    behind a Dyn transformer two HV lines carry 1/sqrt(3) and no earth fault
    current flows (:meth:`through`)."""
    i_ka: float
    vn_kv: Optional[float]     # None: taken as the voltage of the device
    phases: tuple = LINE_EARTH
    transformed: bool = False  # seen from beyond a transformer
    earth_fault: bool = True   # L-G, else L-L (kept beyond a transformer)

    def through(self, transformer):
        """The same fault on the other side of a transformer. A three-winding
        transformer has no vector group data here: the current is taken as
        unchanged."""
        if not hasattr(transformer, 'hv_phase_currents'):
            return self
        return replace(self, phases=transformer.hv_phase_currents(self.phases), transformed=True)

    @property
    def share(self):
        """Largest phase current as a fraction of the fault current"""
        return max(abs(i) for i in self.phases)

    @property
    def has_residual(self):
        """True if the phase currents do not add up to 0: an earth fault
        release sees the fault"""
        return abs(sum(self.phases)) > 1e-9

    def curve_of(self, device):
        """The curve with which the device clears this fault. Beyond a
        transformer that passes no earth fault current the earth fault curve
        does not act, only the line curve."""
        if self.transformed and not self.has_residual:
            return getattr(device, 'line_protection_model', None)
        return device_model(device)

    def seen_by(self, device):
        """The largest phase current (A) at the device's own voltage"""
        return self.i_ka*1000*device_scale(device, self.vn_kv)*self.share


def fault_of(phases, i_ka, vn_kv):
    """:class:`FaultCurrent` of a type of fault (:data:`LINE_EARTH` or
    :data:`LINE_LINE`)"""
    return FaultCurrent(i_ka, vn_kv, phases, earth_fault=phases == LINE_EARTH)


# Fault currents at a node

def result_value(results, code):
    """Number of a result (``results`` is ``{code: field}``), or None where
    it is missing or not a number"""
    field = results.get(code) if results else None
    value = field.get('value') if isinstance(field, dict) else None
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value != value:
        return None
    return value


def largest(values):
    """The largest of the values that are known, or None"""
    return max((value for value in values if value is not None), default=None)


class NodeFaults:
    """The voltage and the fault currents (kA) of one node, by name.

    It only reads the node's results, so what is checked is what is shown. A
    value is None where it was not worked out, for example at a node without a
    source. The numbers are the phases in the fault: ``ik3`` three phase,
    ``ik2`` line to line, ``ik1`` line to earth."""

    def __init__(self, results):
        self._results = results

    def _value(code):
        return property(lambda self: result_value(self._results, code))

    vn_kv = _value('vn_kv')
    ik3_max = _value('ikss_ka_3ph_max')
    ik3_min = _value('ikss_ka_3ph_min')
    ik2_min = _value('ikss_ka_2ph_min')
    ik1_max = _value('ikss_ka_1ph_max')
    ik1_min = _value('ikss_ka_1ph_min')
    ip3_max = _value('ipss_ka_3ph_max')
    del _value

    @property
    def kappa(self):
        """Peak factor kappa = ip / (sqrt 2 x I"k3) of the three phase maximum
        case"""
        ip, ik = self.ip3_max, self.ik3_max
        return ip/(math.sqrt(2)*ik) if ip and ik else None


def node_faults(node_results, gnodes):
    """:class:`NodeFaults` of each of the nodes ``gnodes``, from
    ``node_results`` (``{gnode: result fields}``)"""
    return [NodeFaults(node_results.get(gnode)) for gnode in gnodes]


def carried_to(topology, fault, gnodes, device_key):
    """``fault`` at the nodes ``gnodes`` as it flows at a device, through the
    transformers between them. If there are several ways to the device, the
    one with the smallest current counts (it is cleared last)."""
    ways = set()
    for gnode in gnodes:
        ways |= topology.transformers_between(gnode, device_key)
    seen = []
    for way in sorted(ways):
        current = fault
        for key in way:
            current = current.through(topology.network.base_elements[key])
        seen.append(current)
    return min(seen, key=lambda current: current.share) if seen else fault


def earth_fault_at(topology, ekey, device_key):
    """An L-G fault of a circuit as it flows at a device above it. Only its
    share in the phases and the curve it is cleared by are of use: the
    current is left at 0."""
    return carried_to(topology, FaultCurrent(0, None), topology.fault_nodes(ekey), device_key)


# Clearing and operating

def curve_clearing_time(model, current):
    """Upper curve time (s) of a protection model at ``current`` (A); None
    where the device does not trip"""
    t = model.clearing_time(current)
    return None if t is None or t >= NO_TRIP_TIME else t


@dataclass(frozen=True)
class Duty:
    """How the devices above a fault clear it"""
    outcome: str               # CLEARED, NO_CURVE or BELOW_CURVE
    ref: str                   # reference of the device that decides it
    t_s: Optional[float]       # clearing time (s); None without a curve time
    fault: Optional[FaultCurrent] = None   # the fault that decides it, at the device


def clearing_time(devices, faults):
    """:class:`Duty` of ``devices`` (``{ekey: element}``, at least one) for
    ``faults``, ``{ekey: [FaultCurrent, ...]}`` as they flow at each device.

    All the devices must trip for every fault, so the slowest upper-curve
    time counts. One device without a curve, or with the current below its
    curve, leaves the fault uncleared."""
    times = []
    for key, device in sorted(devices.items()):
        ref = device.fields['ref']['value']
        for fault in faults[key]:
            model = fault.curve_of(device)
            if model is None:
                return Duty(NO_CURVE, ref, None, fault)
            try:
                times.append((max(model.get_time(fault.seen_by(device))), ref, fault))
            except (TypeError, ValueError):
                return Duty(BELOW_CURVE, ref, None, fault)
    t_s, ref, fault = max(times, key=lambda time: time[:2])
    return Duty(BELOW_CURVE if t_s >= NO_TRIP_TIME else CLEARED, ref, t_s, fault)


def operating_current(device, fault, limit):
    """Ia (A): the fault current that makes the device trip within ``limit``
    seconds, at the voltage and place of ``fault`` (its size does not
    matter). For an RCD this is IΔn, else the upper-curve current. None if
    there is no such current."""
    if is_rcd(device) and (fault.has_residual or not fault.transformed):
        return device.fields['I0']['value'] or None
    model = fault.curve_of(device)
    if model is None or limit is None:
        return None
    try:
        # Ia on the device side, referred to the fault: a device at a higher
        # voltage, or with a share of the current, sees less (C69, C21)
        return max(model.get_current(limit))/device_scale(device, fault.vn_kv)/fault.share
    except (TypeError, ValueError):
        return None

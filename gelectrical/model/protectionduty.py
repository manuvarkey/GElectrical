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

* the fault current as the device sees it, at its own voltage
  (:class:`FaultCurrent`, :func:`refer`),
* how long the devices take to clear it (:func:`clearing_time`),
* the current that makes a device trip in a given time
  (:func:`operating_current`).

Which devices lie above a circuit is answered by :mod:`topology`.
"""

from dataclasses import dataclass
from typing import Optional

# Residual current devices (circuit breaker subtypes)
RCD_SUBTYPES = ('RCCB', 'RCBO')
# A device that does not trip within this time (s) is taken as not tripping
NO_TRIP_TIME = 1e5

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
    """A fault current together with the voltage it flows at"""
    i_ka: float
    vn_kv: Optional[float]     # None: taken as the voltage of the device

    def seen_by(self, device):
        """The current (A) at the device's own voltage"""
        return self.i_ka*1000*device_scale(device, self.vn_kv)


# Clearing and operating

@dataclass(frozen=True)
class Duty:
    """How the devices above a fault clear it"""
    outcome: str               # CLEARED, NO_CURVE or BELOW_CURVE
    ref: str                   # reference of the device that decides it
    t_s: Optional[float]       # clearing time (s); None without a curve time


def clearing_time(devices, fault):
    """:class:`Duty` of ``devices`` (``{ekey: element}``, at least one) for a
    :class:`FaultCurrent`.

    All the devices must trip, so the slowest upper-curve time counts. One
    device without a curve, or with the current below its curve, leaves the
    fault uncleared."""
    times = []
    for _key, device in sorted(devices.items()):
        ref = device.fields['ref']['value']
        model = device_model(device)
        if model is None:
            return Duty(NO_CURVE, ref, None)
        try:
            times.append((max(model.get_time(fault.seen_by(device))), ref))
        except (TypeError, ValueError):
            return Duty(BELOW_CURVE, ref, None)
    t_s, ref = max(times)
    return Duty(BELOW_CURVE if t_s >= NO_TRIP_TIME else CLEARED, ref, t_s)


def operating_current(device, vn_kv, limit):
    """Ia (A): the current that makes the device trip within ``limit``
    seconds, at the voltage ``vn_kv`` of the fault. For an RCD this is IΔn,
    else the upper-curve current. None if there is no such current."""
    if is_rcd(device):
        return device.fields['I0']['value'] or None
    model = device_model(device)
    if model is None or limit is None:
        return None
    try:
        # Ia on the device side, referred to the fault's voltage: a device
        # at a higher voltage sees a smaller current (C69)
        return max(model.get_current(limit))/device_scale(device, vn_kv)
    except (TypeError, ValueError):
        return None

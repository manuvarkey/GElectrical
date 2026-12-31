#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
# conductorheating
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

"""Heating of the line conductors by a short circuit (IEC 60364-4-43).

A fault between live conductors (L-L or L-N) must be cleared before the conductors
of the line reach the highest temperature they withstand. The smallest fault, at the
far end of the line, has the longest time. For each device above a line,
:class:`ConductorHeating` finds how long it takes to clear this fault, and how long
the conductors withstand it. Rule L-09 compares the two (ADR 0091).

* L-N flows in the neutral too, so the smaller of phase and neutral counts.
* With a neutral smaller than the phase conductors all L-N faults on the line are
  checked, up to the largest one at its origin (ADR 0092). No other rule does this: L-04
  has the curve of the phase conductors.
* Up to 5 s the time follows from t = (k S / I)². 5 s is how far this formula holds
  and not a limit: longer times are read from the damage curve
  (:meth:`~gelectrical.elementmodel.line.Line.withstand_time`).
* The smallest fault has to be large enough to trip the device surely. This current (I2)
  is where the upper trip curve starts. A smaller fault can stay on for good, so it fails,
  also if the conductors can carry it: a short circuit has to be interrupted. Every fault
  nearer to the source is larger, so all of them trip the device then.
* From I2 up to 1.45 Iz the limit is 1 h, the time with which the damage curve starts.
  The device is slowest at the smallest fault, so this one decides there. The limit is
  provisional and on the safe side: a device above 63 A may take longer than 1 h there by
  its standard, and then fails.

L-04 differs (:mod:`lineprotection`): it checks the overload protection, and the phase
conductors for all faults from the smallest to the largest one, faults to earth included. It
does not look at the neutral, nor at faults below 1.45 Iz. For a full neutral it covers
the larger faults here too.

Rule expressions read these values as ``d`` (:class:`OvercurrentView`).
"""

import itertools
import math
from typing import NamedTuple

from ..core.expressions import ExpressionError
from .disconnection import DEVICE_VALUES, DeviceView
from .faultheating import amperes, heats_like, seconds
from .lineprotection import Curve, Trip
from .protectionduty import (LINE_LINE, LINE_NEUTRAL, carried_to, curve_clearing_time, fault_of, largest,
                             limits_current, node_faults)
from .ruleinfo import MissingData, NoCurve, TooHotWithDC, TooSmallToTrip
from .selectivity import curve_currents
from .shortcircuitdata import prospective_i2t

# Up to this time (s) the withstand time follows from the cross-section alone
ADIABATIC_TIME = 5
# A neutral below this part of the phase conductor is a reduced one. The size of some
# lines follows from rounded resistances, so a full neutral can come out just below 1.
REDUCED_NEUTRAL = 0.99
# Rounding must not decide where two currents or two times are equal by definition, for
# example at I2 = 1.45 Iz
ROUNDING = 1e-6


class Times(NamedTuple):
    """The times (s) of one fault"""
    heating_s: float         # how long the symmetrical current alone would heat the conductor as much
    withstand_s: float
    clearing_s: float
    i_a: float


class ConductorHeating:
    """Clearing and withstand times of the smallest faults between the live
    conductors of the lines, and of the larger L-N faults where the neutral is reduced.

    ``fault_zones`` is the :class:`faultzones.FaultZones` of the network and
    ``let_through`` its :class:`letthrough.LetThrough`."""

    def __init__(self, network, fault_zones, let_through):
        self.network = network
        self.fault_zones = fault_zones
        self.let_through = let_through

    def times(self, ekey, device_key):
        """The :class:`Times` of the fault that is worst for the line ``ekey``, with the device
        above it ``device_key``. The first is infinite if the device does not trip.

        Raises :class:`ruleinfo.TooSmallToTrip` if the device is not sure to trip on a
        fault at the far end, :class:`ruleinfo.NoCurve` if it has no trip curve,
        :class:`ruleinfo.TooHotWithDC` if only the DC part makes the conductor too hot, and
        :class:`ruleinfo.MissingData` if a fault or the size of the neutral is not
        known, unless the other fault already takes too long."""
        # Step 1: the smallest faults at the far end
        line = self.network.base_elements[ekey]
        if not self.fault_zones.node_results:
            raise MissingData('short circuit results')
        gnodes = self.network.topology.sides(ekey).load
        nodes = node_faults(self.fault_zones.node_results, gnodes)
        lowest = {}
        for gnode in gnodes:
            for phases, i_ka in self.fault_zones.node_min_faults(gnode).items():
                if phases in (LINE_LINE, LINE_NEUTRAL):
                    lowest[phases] = min(i_ka, lowest.get(phases, i_ka))
        vn_kv = largest(node.vn_kv for node in nodes)
        missing = []
        neutral_unknown = any(node.neutral_unknown for node in nodes)
        if neutral_unknown:
            missing.append('smallest fault current between phase and neutral at the load end')
        # Step 2: each of them trips the device surely
        self._check_tripping(ekey, device_key, lowest, vn_kv)
        # Step 3: the two times for each, the worst first
        found = []
        for phases, i_ka in lowest.items():
            size = 1
            if phases == LINE_NEUTRAL:
                size = line.neutral_size()
                if size is None:
                    missing.append('cross-section of the neutral')
                    continue
            try:
                # The current is the same in both conductors, so the smaller one counts
                found.append(self._times(ekey, line, device_key, fault_of(phases, i_ka, vn_kv), min(size, 1), 'smallest'))
            except MissingData as error:
                missing.append(error.reason)
        # Step 4: the larger L-N faults, where the neutral is smaller than the phases
        size = line.neutral_size()
        if size is not None and size < REDUCED_NEUTRAL and (LINE_NEUTRAL in lowest or neutral_unknown):
            origin = node_faults(self.fault_zones.node_results, self.network.topology.sides(ekey).source, line)
            highest = largest(node.ikn_max for node in origin)
            if highest is None or any(node.neutral_unknown for node in origin):
                missing.append('largest fault current between phase and neutral at the source end')
            else:
                for i_ka in self._neutral_currents(ekey, line, device_key, lowest.get(LINE_NEUTRAL, highest), highest, vn_kv, size):
                    try:
                        found.append(self._times(ekey, line, device_key, fault_of(LINE_NEUTRAL, i_ka, vn_kv), size, 'largest'))
                    except MissingData as error:
                        missing.append(error.reason)
        worst = max(found, key=lambda times: times[0]/times[1], default=None)
        if worst is not None and worst.heating_s > worst.withstand_s:
            if worst.clearing_s <= worst.withstand_s:
                ref = self.network.base_elements[device_key].fields['ref']['value']
                raise TooHotWithDC('%s takes up to %s to clear %s. %s. They withstand it for %s' % (
                    ref, seconds(worst.clearing_s), amperes(worst.i_a), heats_like(worst.heating_s),
                    seconds(worst.withstand_s)))
            return worst
        if missing or worst is None:
            raise MissingData('; '.join(dict.fromkeys(missing)) or 'short circuit results at the load end')
        return worst

    def _seen(self, ekey, device_key, phases, vn_kv):
        """``(releases, factor)``: the :class:`protectionduty.Releases` with which the device
        clears a fault at the far end of the line, and the current at the device as a part of that at the fault"""
        topology, device = self.network.topology, self.network.base_elements[device_key]
        fault = carried_to(topology, fault_of(phases, 1, vn_kv), topology.sides(ekey).load, device_key)
        releases = fault.curve_of(device)
        if releases is None:
            raise NoCurve('%s has no trip curve' % device.fields['ref']['value'])
        return releases, fault.seen_by(device)/1000

    def _check_tripping(self, ekey, device_key, lowest, vn_kv):
        """Raise :class:`ruleinfo.TooSmallToTrip` if one of the smallest faults ``lowest``
        (``{phases: kA}``) is below the current I2 at which the device is sure to trip"""
        ref = self.network.base_elements[device_key].fields['ref']['value']
        small = []
        for phases, i_ka in lowest.items():
            releases, factor = self._seen(ekey, device_key, phases, vn_kv)
            i2_a, i_a = releases.sure_trip_current(), i_ka*1000
            if i2_a is None or not i_a*factor >= i2_a*(1 - ROUNDING):
                # Both currents as they flow in the line, also with a transformer between
                needed = i2_a/factor if i2_a is not None else None
                small.append((i_a/needed if needed else 0, 'L-N' if phases == LINE_NEUTRAL else 'L-L', i_a, needed))
        if small:
            _part, kind, i_a, needed = min(small)
            sure = 'is sure to trip only from %s' % amperes(needed) if needed else 'is not sure to trip at any current'
            raise TooSmallToTrip('The smallest %s short circuit (%s) may not trip %s, which %s. The fault can then stay on '
                                 'for good' % (kind, amperes(i_a), ref, sure))

    def _neutral_currents(self, ekey, line, device_key, lowest, highest, vn_kv, size):
        """The L-N fault currents (kA) above ``lowest`` to check, up to ``highest``.

        A fault can occur anywhere on the line. Both the trip curve and the damage curve
        are straight between their points on a logarithmic chart, so the worst current is
        at such a point or at the end of the range. Just below a point the device takes
        the longer time, for example below its instantaneous trip."""
        releases, factor = self._seen(ekey, device_key, LINE_NEUTRAL, vn_kv)
        currents = [i_a/factor for model in releases.models for i_a in curve_currents(model.linestring_upper)]
        currents += [i_a*size for i_a in curve_currents(line.damage_model.linestring_upper)]
        # The first of two releases is also slowest where their curves cross
        heating = self.let_through.heating(ekey, releases.virtual_times)
        trip = Trip([[Curve(model, factor, heating)] for model in releases.models])
        points = sorted(math.log10(i_a) for i_a in currents)
        currents += [10**x for pair in itertools.pairwise(points) for x in trip.crossings(*pair)]
        currents += [10**x for curve in trip.curves for x in curve.dc_currents]
        found = [i_a/1000*(1 - 1e-6) for i_a in currents]
        return [highest, *(i_ka for i_ka in found if lowest < i_ka < highest)]

    def _times(self, ekey, line, device_key, fault, size, which):
        """The :class:`Times` of one fault, with a conductor of ``size`` times the
        cross-section of a phase conductor. ``which`` names the fault: smallest or largest."""
        # Step 1: how long the device takes. At I2 itself some curves are vertical, so the
        # time is read just above
        i_a = fault.i_ka*1000
        ref = self.network.base_elements[device_key].fields['ref']['value']
        releases, factor = self._seen(ekey, device_key, LINE_NEUTRAL if fault.to_neutral else fault.phases, fault.vn_kv)
        i_device = max(i_a*factor, releases.sure_trip_current()*(1 + ROUNDING))
        clearing_s = curve_clearing_time(releases, i_device)
        if clearing_s is None:
            clearing_s = math.inf
        # Step 2: how long the conductor withstands the fault. Many lines of the library
        # have no short-time current rating, so this is not known
        missing = self.let_through.missing_rating(ekey)
        if missing is not None:
            raise MissingData(missing)
        withstand_s = line.withstand_time(i_a, size)
        if withstand_s > ADIABATIC_TIME and not line.rated_current() and not clearing_s <= withstand_s:
            raise MissingData('current rating of %s' % line.fields['ref']['value'])
        if clearing_s <= withstand_s*(1 + ROUNDING):
            # Two equal times, as for a gG fuse with I2 = 1.45 Iz
            clearing_s = min(clearing_s, withstand_s)
        # Step 3: a device that clears within half a cycle lets through less energy than the
        # current would carry in the time of its trip curve. The energy is given as the time in
        # which the full current carries it. Below 0.01 s only this value can show that the
        # conductors withstand the fault (ADR 0077).
        if limits_current(releases, i_device):
            energy = self.let_through.energy(ekey, device_key, fault.i_ka)
            if energy is not None:
                return Times(energy/i_a**2, withstand_s, clearing_s, i_a)
            if prospective_i2t(fault.i_ka, 1, 50) > withstand_s*i_a**2*(1 + 1e-9):
                raise MissingData('let-through energy (I²t) of %s for the %s fault' % (ref, which))
        # Step 4: a slower device lets the DC part of the current through too. This raises
        # MissingData if the result depends on a DC part that is not known
        heating = self.let_through.heating(ekey, releases.virtual_times)
        heating.dc_decides(clearing_s, withstand_s)
        return Times(heating.time(clearing_s), withstand_s, clearing_s, i_a)


# Rule expressions (``d``)

class OvercurrentView(DeviceView):
    """The faults of an element as one device with overcurrent protection above it sees
    them: the values of :class:`disconnection.DeviceView`, and for a line how the
    faults between its live conductors heat it. Rule expressions read these values as
    ``d`` in ``overcurrent_device`` arguments."""

    def __init__(self, heating, disconnection, ekey, device_key, line_protection=None):
        DeviceView.__init__(self, disconnection, ekey, device_key)
        self.heating = heating
        self.line_protection = line_protection

    def get(self, name):
        if name == LINE_PROTECTED:
            return self.line_protection.check(self.ekey, self.device_key, DeviceView.get(self, 'to_line'))
        if name in HEATING_VALUES:
            return HEATING_VALUES[name](self.heating.times(self.ekey, self.device_key))
        return DeviceView.get(self, name)


HEATING_VALUES = {
    # Time (s) for which the fault heats the conductors, and the time they withstand it
    'heating_s': lambda times: times.heating_s,
    'withstand_s': lambda times: times.withstand_s,
}


# True, or an error that says what is wrong or not known (:mod:`lineprotection`, rule L-04)
LINE_PROTECTED = 'line_protected'


def overcurrent_view_attribute(obj, name):
    """Attribute resolver of :class:`OvercurrentView` for rule expressions"""
    if name in HEATING_VALUES or name in DEVICE_VALUES or name == LINE_PROTECTED:
        return obj.get(name)
    raise ExpressionError('Unknown device value %r' % name)

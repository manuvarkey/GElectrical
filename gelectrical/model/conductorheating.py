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
* A current up to the current rating Iz is carried without a time limit, so it does not
  have to be cleared. Every larger one does. A device that protects against overload may
  leave up to 1.45 Iz on for a long time (433.1), and it does not follow that a fault of
  this size is cleared. Its limit is 1 h, the time of the damage curve at 1.45 Iz: a
  smaller current heats the conductor less, so it is withstood for at least as long.

L-04 differs: it compares the whole trip curve with the damage curve of the phase
conductors, up to the largest fault at the origin of the line. It knows neither
the smallest fault that can occur nor the neutral. For a full neutral it covers the
larger faults here too.

Rule expressions read these values as ``d`` (:class:`OvercurrentView`).
"""

import math

from ..core.expressions import ExpressionError
from .disconnection import DEVICE_VALUES, DeviceView
from .protectionduty import (LINE_LINE, LINE_NEUTRAL, NO_TRIP_TIME, carried_to, curve_clearing_time, fault_of, largest,
                             node_faults)
from .ruleinfo import MissingData, NoCurve
from .selectivity import curve_currents
from .shortcircuitdata import CURVE_TIME_LIMIT, prospective_i2t

# Up to this time (s) the withstand time follows from the cross-section alone
ADIABATIC_TIME = 5
# A neutral below this part of the phase conductor is a reduced one. The size of some
# lines follows from rounded resistances, so a full neutral can come out just below 1.
REDUCED_NEUTRAL = 0.99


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
        """``(clearing time, withstand time)`` in s for the fault that is worst for the
        line ``ekey``, with the device above it ``device_key``. The first is infinite if the
        device does not trip, the second if the fault does not have to be cleared.

        Raises :class:`ruleinfo.NoCurve` if the device has no trip curve, and
        :class:`ruleinfo.MissingData` if a fault or the size of the neutral is not
        known, unless the other fault already takes too long."""
        # Step 1: the smallest faults at the far end
        line = self.network.base_elements[ekey]
        if not self.fault_zones.node_results:
            raise MissingData('short circuit results')
        gnodes = self.network.topology.sides(ekey).load
        if not gnodes:
            raise MissingData('far end of the line, as the direction of supply is not clear')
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
        # Step 2: the two times for each, the worst first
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
        # Step 3: the larger L-N faults, where the neutral is smaller than the phases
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
        if worst is not None and worst[0] > worst[1]:
            return worst
        if missing or worst is None:
            raise MissingData('; '.join(dict.fromkeys(missing)) or 'short circuit results at the load end')
        return worst

    def _neutral_currents(self, ekey, line, device_key, lowest, highest, vn_kv, size):
        """The L-N fault currents (kA) above ``lowest`` to check, up to ``highest``.

        A fault can occur anywhere on the line. Both the trip curve and the damage curve
        are straight between their points on a logarithmic chart, so the worst current is
        at such a point or at the end of the range. Just below a point the device takes
        the longer time, for example below its instantaneous trip. Just above the current
        rating of the neutral the time limit begins, so this current is checked too."""
        device = self.network.base_elements[device_key]
        fault = carried_to(self.network.topology, fault_of(LINE_NEUTRAL, highest, vn_kv),
                           self.network.topology.sides(ekey).load, device_key)
        ratio = fault.seen_by(device)/(highest*1000) if highest else 0
        model = fault.curve_of(device)
        currents = []
        if ratio and model is not None:
            currents += [i_a/ratio for i_a in curve_currents(model.linestring_upper)]
        currents += [i_a*size for i_a in curve_currents(line.damage_model.linestring_upper)]
        found = [i_a/1000*(1 - 1e-6) for i_a in currents] + [line.rated_current()*size/1000*(1 + 1e-6)]
        return [highest, *(i_ka for i_ka in found if lowest < i_ka < highest)]

    def _times(self, ekey, line, device_key, fault, size, which):
        """The two times of one fault, with a conductor of ``size`` times the
        cross-section of a phase conductor. ``which`` names the fault: smallest or largest."""
        # Step 1: how long the device takes
        device = self.network.base_elements[device_key]
        ref = device.fields['ref']['value']
        i_a = fault.i_ka*1000
        fault = carried_to(self.network.topology, fault, self.network.topology.sides(ekey).load, device_key)
        model = fault.curve_of(device)
        if model is None:
            raise NoCurve('%s has no trip curve' % ref)
        try:
            clearing_s = curve_clearing_time(model, fault.seen_by(device))
        except ValueError:
            # The curve has no points: as good as no curve
            raise NoCurve('%s has no trip curve' % ref) from None
        # Step 2: a current that the conductors carry does not have to be cleared. The
        # rated current of the device does not count here: also a device that protects
        # against overload can leave a fault above the rating on for good
        rated_a = line.rated_current()*size
        if i_a <= rated_a:
            return clearing_s or NO_TRIP_TIME, math.inf
        # Many lines of the library have no short-time current rating. How long the
        # conductors withstand the fault is then not known. Only a fault above the rated
        # current that is never cleared is known to overheat them.
        missing = self.let_through.missing_rating(ekey)
        if missing is not None:
            if clearing_s is None and rated_a:
                return math.inf, NO_TRIP_TIME
            raise MissingData(missing)
        withstand_s = line.withstand_time(i_a, size)
        if withstand_s > ADIABATIC_TIME and not rated_a and not (clearing_s and clearing_s <= withstand_s):
            raise MissingData('current rating of %s' % line.fields['ref']['value'])
        if clearing_s is None:
            return math.inf, withstand_s
        # Step 3: a fast device lets through less energy than the current would carry
        # in the time of its trip curve. The energy is given as the time in which
        # the full current carries it. Below 0.01 s only this value can show that the
        # conductors withstand the fault (ADR 0077).
        if clearing_s < CURVE_TIME_LIMIT:
            energy = self.let_through.energy(ekey, device_key, fault.i_ka)
            if energy is not None:
                return energy/i_a**2, withstand_s
            if prospective_i2t(fault.i_ka) > withstand_s*i_a**2*(1 + 1e-9):
                raise MissingData('let-through energy (I²t) of %s for the %s fault' % (ref, which))
        return clearing_s, withstand_s


# Rule expressions (``d``)

class OvercurrentView(DeviceView):
    """The faults of an element as one device with overcurrent protection above it sees
    them: the values of :class:`disconnection.DeviceView`, and for a line how the
    faults between its live conductors heat it. Rule expressions read these values as
    ``d`` in ``overcurrent_device`` arguments."""

    def __init__(self, heating, disconnection, ekey, device_key):
        DeviceView.__init__(self, disconnection, ekey, device_key)
        self.heating = heating

    def get(self, name):
        if name in HEATING_VALUES:
            return HEATING_VALUES[name](self.heating.times(self.ekey, self.device_key))
        return DeviceView.get(self, name)


HEATING_VALUES = {
    # Time (s) the device takes to clear the fault, and the time the conductors
    # withstand it
    'clearing_s': lambda times: times[0],
    'withstand_s': lambda times: times[1],
}


def overcurrent_view_attribute(obj, name):
    """Attribute resolver of :class:`OvercurrentView` for rule expressions"""
    if name in HEATING_VALUES or name in DEVICE_VALUES:
        return obj.get(name)
    raise ExpressionError('Unknown device value %r' % name)

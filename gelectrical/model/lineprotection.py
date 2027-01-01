#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
# lineprotection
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

"""Overload and short circuit protection of a line by the device above it (rule L-04).

IEC 60364-4-43 has two separate requirements, and :class:`LineProtection` checks both
(ADR 0093, option H):

1. **Overload** (433.1): the rated current of the device, or the current setting of an
   adjustable one, is not above the current rating Iz of the line, and the device is sure to trip at 1.45 Iz. These are two numbers. The
   standard gives no time that a cable withstands an overload, so no curves are compared.
2. **Short circuit** (434.5.2): the device clears every short circuit before the phase
   conductors get too hot. The trip curve is compared with the damage curve, but only at
   currents that a fault can have here: from the smallest to the largest one.

The range of the second check is found for each type of fault (:class:`FaultRange`):

* The largest fault is the one at the origin of the line.
* The smallest one is that of all nodes that the line feeds up to the next protection
  device or transformer. A fault behind a thinner cable flows through this line too.
* Each type has the trip curve that detects it, and the part of its current that the
  device sees through a transformer. An earth fault trips the line curve, the earth fault
  release, or an RCCB between the device and the line. The fastest of them counts.
* An IT system has its second earth fault too. It can be smaller than any other. Two faults
  below one device give no residual current there, so only the line curve counts.
* Behind a single-phase transformer there are two wires: a fault between the two poles
  (named L-N), faults to earth, and in IT the second earth fault. No others can occur.
* Where a generator can feed the line alone, each range starts at 1.45 Iz: the calculated
  smallest fault may be that of a grid or of several sources, or come from the first current of the
  generator, which falls while the fault lasts. The calculated one counts only if this
  generator is the only source at present and ever, and its lowest current is known (ADR 0094).

A fault below 1.45 Iz has no damage curve to compare with. Rule L-09 checks that a fault
between live conductors trips the device then, P-01, E-17 and E-18 that an earth fault is
disconnected. If a smallest fault is not known, the rule is not checked.

Rule expressions read the result as ``d.line_protected``.
"""

import bisect
import itertools
import math
from dataclasses import dataclass, replace

from ..core import constants
from .faultheating import amperes, seconds, too_hot
from .protectionduty import (LINE_EARTH, LINE_LINE, LINE_NEUTRAL, NO_TRIP_TIME, carried_to, curve_unknown,
                             fault_of, has_virtual_times, largest, no_curve, node_faults, overload_setting,
                             sure_trip_current, within_half_cycle)
from .ruleinfo import LineNotProtected, MissingData
from .shortcircuitdata import CURVE_TIME_LIMIT, HALF_CYCLE
from .studyresults import missing_fault_current
from .topology import CLEARING

THREE_PHASE = '3ph'
SECOND_EARTH_FAULT = 'second earth fault'
# Names of the faults in the messages
NAMES = {THREE_PHASE: 'three phase', LINE_LINE: 'L-L', LINE_NEUTRAL: 'L-N', LINE_EARTH: 'L-G',
         SECOND_EARTH_FAULT: SECOND_EARTH_FAULT}
# Rounding must not decide where two curves start at the same point, as those of a device
# with I2 = 1.45 Iz. As in ProtectionModel.contains, in decades
ROUNDING = 1e-9
TIME_ROUNDING = 1e-8


class Curve:
    """A trip curve or damage curve, straight between its points on a logarithmic chart.
    ``factor`` converts a current in the line to the current that the curve is given for.
    ``heating`` is the :class:`faultheating.FaultHeating` of a trip curve, or None."""

    def __init__(self, model, factor=1, heating=None):
        self.heating = heating
        coords = [(math.log10(i_a/factor), math.log10(t_s)) for i_a, t_s in model.linestring_upper.coords]
        self.x, self.y = [x for x, _y in coords], [y for _x, y in coords]

    @property
    def currents(self):
        """The currents (A) of its points, in the line"""
        return [10**x for x in self.x]

    @property
    def dc_currents(self):
        """The currents (in decades) between its points where the DC part starts and ends to count:
        where the curve comes down to 0.1 s and to half a cycle.

        Between the two the DC part bends the curve a little, so the worst current can lie there. This
        is left out: no curve of the library changes by it. For any slope of a curve the heat is at most
        8.5 % too low (kappa 1.89), and up to a kappa of 1.5 there is no error."""
        found = []
        for x_1, x_2, y_1, y_2 in zip(self.x, self.x[1:], self.y, self.y[1:]):
            for y in (math.log10(CURVE_TIME_LIMIT), math.log10(HALF_CYCLE)):
                if self.heating is not None and x_2 - x_1 > ROUNDING and y_1 > y > y_2:
                    x = x_1 + (x_2 - x_1)*(y - y_1)/(y_2 - y_1)
                    found += [x - ROUNDING, x + ROUNDING]
        return found

    def heated(self, y):
        """The time ``y`` of this curve with that of the DC part (both in decades)"""
        return y if self.heating is None or not math.isfinite(y) else math.log10(self.heating.time(10**y))

    def above(self, x):
        """The time just above the current ``x`` (all in decades)"""
        return self._time(bisect.bisect_right(self.x, x), x)

    def below(self, x):
        """The time just below the current ``x``: the longer one where the curve drops"""
        return self._time(bisect.bisect_left(self.x, x), x)

    def _time(self, k, x):
        """Logarithm of the trip time at ``x``, between the points ``k - 1`` and ``k`` of the
        curve. Before the first point the device does not trip, after the last one its time stays"""
        if k == 0:
            return math.inf        # the device does not trip
        if k == len(self.x):
            return self.y[-1]
        x_1, x_2, y_1, y_2 = self.x[k - 1], self.x[k], self.y[k - 1], self.y[k]
        y = y_1 + (y_2 - y_1)*(x - x_1)/(x_2 - x_1)
        return math.inf if y >= math.log10(NO_TRIP_TIME) else y


class Trip:
    """How long the devices take to clear one type of fault. ``ways`` are the ways to clear
    it, each a list of curves that must all trip. The fastest way counts."""

    def __init__(self, ways):
        self.ways = ways
        self.curves = [curve for way in ways for curve in way]
        # The last current that the trip curve of the device itself is given for
        self.end = ways[0][0].x[-1]

    def _time(self, side, x):
        """``(clearing time, this time with that of the DC part)``, both in decades"""
        ways = [max(((getattr(curve, side)(x), curve) for curve in way), key=lambda time: time[0]) for way in self.ways]
        y, curve = min(ways, key=lambda time: time[0])
        return y, curve.heated(y)

    def above(self, x):
        return self._time('above', x)

    def below(self, x):
        return self._time('below', x)

    def clearing_time(self, i_a):
        """The time (s) at the current ``i_a`` (A) in the line, or None if it does not trip"""
        t = self.above(math.log10(i_a))[0]
        return 10**t if math.isfinite(t) else None

    def heating_time(self, i_a):
        """The same with the time of the DC part (:mod:`faultheating`)"""
        t = self.above(math.log10(i_a))[1]
        return 10**t if math.isfinite(t) else None

    def crossings(self, x_1, x_2):
        """Where two of the curves cross between two neighbouring points. The fastest of
        several ways can be slowest there."""
        found = []
        for a, b in itertools.combinations(self.curves, 2):
            d_1, d_2 = a.above(x_1) - b.above(x_1), a.below(x_2) - b.below(x_2)
            if math.isfinite(d_1) and math.isfinite(d_2) and d_1*d_2 < 0:
                found.append(x_1 + (x_2 - x_1)*d_1/(d_1 - d_2))
        return found


@dataclass(frozen=True)
class FaultRange:
    """The currents (A, in the line) that one type of fault can have"""
    kind: object        # LINE_LINE, LINE_NEUTRAL, LINE_EARTH, THREE_PHASE or SECOND_EARTH_FAULT
    i_lo: float         # the range that is checked
    i_hi: float
    share: float        # part of the current that the device sees through a transformer
    trip: Trip
    i_min: float        # the smallest fault as calculated. Above i_lo only behind a generator


@dataclass(frozen=True)
class Slowest:
    """The current at which the device is worst compared with the line"""
    kind: object
    i_a: float
    clearing_s: float
    heating_s: float      # the clearing time with that of the DC part
    withstand_s: float


class LineProtection:
    """The two checks of L-04 for the lines of a network.

    ``fault_zones``, ``let_through`` and ``it_faults`` are the parts of the
    :class:`analysiscontext.AnalysisContext`. The last one may be None."""

    def __init__(self, network, fault_zones, let_through, it_faults=None):
        self.network = network
        self.fault_zones = fault_zones
        self.let_through = let_through
        self.it_faults = it_faults

    def check(self, ekey, device_key, to_line):
        """True if the device ``device_key`` protects the line ``ekey``. ``to_line``
        converts a current at the device to the voltage of the line.

        Raises :class:`ruleinfo.LineNotProtected` with what is wrong in each part, and
        :class:`ruleinfo.MissingData` if nothing is wrong but data is missing."""
        # Step 1: overload. It needs no fault currents
        found = [self._overload(ekey, device_key, to_line)]
        # Step 2: short circuit. What is found wrong counts, also if other data is missing
        missing = []
        try:
            found.append(self._short_circuit(ekey, device_key, missing))
        except MissingData as error:
            missing.append(error.reason)
        found = [text for text in found if text]
        if found:
            raise LineNotProtected('. '.join(found))
        if missing:
            # Say that nothing is known about short circuits: L-09 often lacks the same data
            raise MissingData('%s. The overload protection is sufficient, the short circuit protection is not known'
                              % '; '.join(dict.fromkeys(missing)))
        return True

    # Overload

    def _overload(self, ekey, device_key, to_line):
        """What is wrong with the overload protection, or None (433.1)"""
        line, device = self.network.base_elements[ekey], self.network.base_elements[device_key]
        ref, line_ref = device.fields['ref']['value'], line.fields['ref']['value']
        i_z = line.rated_current()
        if not i_z > 0:
            return 'Overload: %s has no current rating' % line_ref
        # Without the curve its current setting is not known either
        if curve_unknown(device):
            raise no_curve(device)
        setting = overload_setting(device)
        i_n = setting*to_line
        name = 'rated current' if setting == device.fields['In']['value'] else 'current setting'
        at = ' (currents at the voltage of %s)' % line_ref if abs(to_line - 1) > 1e-9 else ''
        if i_n > i_z:
            return 'Overload: the %s of %s (%s) is above the current rating of %s (%s)%s' % (
                name, ref, amperes(i_n), line_ref, amperes(i_z), at)
        i_2 = sure_trip_current(self._line_curve(device))
        if i_2 is None:
            return 'Overload: %s is not sure to trip at any current' % ref
        if i_2*to_line > 1.45*i_z*(1 + ROUNDING):
            return ('Overload: %s is sure to trip only from %s. This must not be above %s, 1.45 times the current rating '
                    'of %s%s' % (ref, amperes(i_2*to_line), amperes(1.45*i_z), line_ref, at))
        return None

    @staticmethod
    def _line_curve(device):
        model = getattr(device, 'line_protection_model', None)
        if model is None:
            raise no_curve(device, LineNotProtected)
        return model

    # Short circuit

    def _short_circuit(self, ekey, device_key, missing):
        """What is wrong with the short circuit protection, or None (434.5.2). Adds to
        ``missing`` the data without which not all faults could be checked."""
        no_fault_current = missing_fault_current(self.network.base_elements[ekey])
        if no_fault_current is not None:
            raise MissingData(no_fault_current)
        ref = self.network.base_elements[device_key].fields['ref']['value']
        rating = self.let_through.missing_rating(ekey)
        if rating is not None:
            raise MissingData(rating)
        # Step 1: the faults, and the let-through energy at the largest one. Where this is
        # known, the curves are compared up to the current that is cleared within half a cycle
        ranges, unknown = self.ranges(ekey, device_key)
        missing += unknown
        values = self.let_through.values(ekey) or {}
        energy = values.get('i2t_phase')
        i_end = math.inf if energy is None else values['curve_i_max']
        # Step 2: the curves
        too_slow = self._too_slow(ekey, ref, [replace(faults, i_lo=faults.i_min) for faults in ranges], i_end, missing)
        if too_slow is not None:
            return too_slow
        # Step 3: the let-through energy
        if energy is not None and energy > values['k2s2_phase']:
            return 'Short circuit: %s lets through %.3g A²s at the largest fault. The conductors withstand %.3g A²s' % (
                ref, energy, values['k2s2_phase'])
        # Then the smaller currents of a generator, so that the message is right if only these fail
        too_slow = self._too_slow(ekey, ref, ranges, i_end, missing)
        if too_slow is not None:
            elements = self.network.base_elements
            generators = [elements[key].fields['ref']['value'] for key in self.network.topology.generators_feeding(ekey)]
            return ('%s. This current is checked because %s can feed %s alone, and the fault current of a generator falls '
                    'while the fault lasts' % (too_slow, ' or '.join(generators), elements[ekey].fields['ref']['value']))
        # Step 4: a fault beyond the end of the damage curve needs that energy (ADR 0077)
        beyond = self.let_through.missing_energy(ekey)
        if beyond is not None:
            missing.append(beyond)
        return None

    def _too_slow(self, ekey, ref, ranges, i_end, missing):
        """The worst current at which the device ``ref`` is slower than the damage curve, in
        words, or None. Adds to ``missing`` if this depends on a DC part that is not known"""
        worst = [found(ekey, faults, i_end) for faults in ranges for found in (self.slowest, self.beyond_damage_curve)]
        worst = max((w for w in worst if w is not None), default=None,
                    key=lambda w: (w.clearing_s > w.withstand_s, w.heating_s/w.withstand_s))
        if worst is None or worst.heating_s <= worst.withstand_s:
            return None
        try:
            # Raises MissingData if it does
            self.let_through.heating(ekey).dc_decides(worst.clearing_s, worst.withstand_s)
        except MissingData as error:
            missing.append(error.reason)
            return None
        takes = 'takes up to %s to clear' % seconds(worst.clearing_s) if math.isfinite(worst.clearing_s) \
            else 'may not clear'
        cleared = 'Short circuit: %s %s %s (%s)' % (ref, takes, amperes(worst.i_a), NAMES[worst.kind])
        return too_hot(cleared, worst.clearing_s, worst.heating_s, worst.withstand_s)

    def slowest(self, ekey, faults, i_end=math.inf):
        """The :class:`Slowest` current of a :class:`FaultRange` up to ``i_end`` (A), or None
        where the damage curve does not reach these currents.

        All curves are straight between their points, so the worst current is at such a
        point, where two ways to trip cross, or at an end of the range. Where the DC part
        starts and ends to count, the current is looked at too."""
        damage = Curve(self.network.base_elements[ekey].damage_model)
        trip = faults.trip
        # Step 1: the part of the range that has both curves. Just above its start the device
        # trips, where its curve starts at the same current as that of the line
        x_lo = max(math.log10(faults.i_lo), damage.x[0])
        x_hi = min(math.log10(min(faults.i_hi, i_end)), damage.x[-1], trip.end)
        if x_hi < x_lo:
            return None
        start = x_lo + ROUNDING
        # Step 2: the currents to look at
        points = sorted({x for curve in (damage, *trip.curves) for x in (*curve.x, *curve.dc_currents) if start < x - ROUNDING and x < x_hi})
        points = [start, *points, max(x_hi, start)]
        for x_1, x_2 in list(zip(points, points[1:])):
            points += trip.crossings(x_1, x_2)
        # Step 3: the worst of them. Where a trip curve drops, both of its times are seen
        times = [(trip.above(start), damage.above(start), start)]
        for x in points[1:]:
            if x <= start:
                continue
            times.append((trip.below(x), damage.below(x), x))
            if x < x_hi:
                times.append((trip.above(x), damage.above(x), x))
        if x_hi == damage.x[-1] and x_hi > start:
            # The curve of bus trunking goes straight down at its end
            times.append((trip.below(x_hi), damage.y[-1], x_hi))
        # A device that is too slow without the DC part comes first
        (clearing, heating), withstand, x = max(times, key=lambda time: (
            time[0][0] > time[1] + TIME_ROUNDING, time[0][1] - time[1]))
        if clearing <= withstand + TIME_ROUNDING:
            clearing = min(clearing, withstand)
        if heating <= withstand + TIME_ROUNDING:
            heating = min(heating, withstand)
        return Slowest(faults.kind, 10**x, 10**clearing, 10**heating, 10**withstand)

    def beyond_damage_curve(self, ekey, faults, i_end=math.inf):
        """The :class:`Slowest` of the currents of a :class:`FaultRange` beyond the end of the damage
        curve, at their start, or None if there are none or the device limits the current there. Only
        the let-through energy can tell something about a device that does (ADR 0077)."""
        line = self.network.base_elements[ekey]
        start = max(math.log10(faults.i_lo), Curve(line.damage_model).x[-1])
        if start > min(math.log10(min(faults.i_hi, i_end)), faults.trip.end):
            return None
        x = start + ROUNDING
        clearing, heating = faults.trip.above(x)
        if within_half_cycle(10**clearing):
            return None
        return Slowest(faults.kind, 10**x, 10**clearing, 10**heating, line.withstand_time(10**x))

    # Faults

    def ranges(self, ekey, device_key):
        """``(ranges, missing)``: a :class:`FaultRange` for each type of fault on the line,
        and in plain words the fault currents that are not known. Where a smallest fault is
        not known, the range has the largest one only: a device that is too slow for this fault
        fails in any case."""
        topology, zones = self.network.topology, self.fault_zones
        line, device = self.network.base_elements[ekey], self.network.base_elements[device_key]
        if not zones.node_results:
            raise MissingData('short circuit results')
        sides, ends = topology.sides(ekey), topology.fault_nodes(ekey)
        # Step 1: the largest faults, at the origin of the line
        origin = node_faults(zones.node_results, sides.source, line)
        vn_kv = largest(node.vn_kv for node in origin)
        two_wire = is_two_wire(origin)
        ik3 = None if two_wire else largest(node.ik3_max for node in origin)
        between = None if two_wire else largest(node.between_max for node in origin)
        if two_wire and largest(node.ikn_max for node in origin) is None:
            raise MissingData('fault current between the two poles at the source end')
        if ik3 is None and not two_wire:
            raise MissingData('Isc (sym, max) at the source end')
        highest = {LINE_LINE: between and min(between, math.sqrt(3)/2*ik3),
                   THREE_PHASE: ik3 if ik3 is not None and between == ik3 else None,
                   LINE_NEUTRAL: None if any('-' in node.phases for node in origin) else largest(node.ikn_max for node in origin),
                   LINE_EARTH: largest(node.ik1_max for node in origin)}
        missing = []
        if highest[LINE_EARTH] is None:
            missing.append('Isc (L-G, max) at the source end')
        if any(node.neutral_unknown for node in origin):
            missing.append('fault current between phase and neutral at the source end')
        # Step 2: the smallest ones
        try:
            lowest = self._lowest(ekey, highest, missing)
        except MissingData as error:
            lowest = {}
            missing.append(error.reason)
        # Step 3: the curves that clear each type
        found, line_curve = [], self._line_curve(device)
        heating = self.let_through.heating(ekey, has_virtual_times(device))
        start = 1.45*line.rated_current() if self._smaller_from_generator(ekey) else math.inf
        for kind, i_hi in highest.items():
            if not i_hi:
                continue
            i_lo = lowest.get(kind) or i_hi
            fault = self._seen(ends, device_key, LINE_LINE if kind == THREE_PHASE else kind, vn_kv)
            share = 1 if kind == THREE_PHASE else fault.share
            factor = fault.seen_by(device)/1000*(share/fault.share)
            ways = self._earth_fault_ways(ekey, device_key, ends, vn_kv) if kind == LINE_EARTH else [[Curve(line_curve, factor, heating)]]
            i_min, i_max = min(i_lo, i_hi)*1000, i_hi*1000
            found.append(FaultRange(kind, min(i_min, start), i_max, share, Trip(ways), i_min))
        # Step 4: the second earth fault of an IT system
        if self.it_faults is not None and ekey in self.it_faults.second_elements:
            try:
                fault = self.it_faults.second_at(ekey, device_key)
            except MissingData as error:
                missing.append(error.reason)
            else:
                # Not above a fault between two phases, or between the two poles
                i_hi = max(highest[LINE_NEUTRAL] if two_wire else math.sqrt(3)/2*ik3, fault.i_ka)
                curve = Curve(line_curve, fault.seen_by(device)/fault.i_ka/1000, heating)
                i_min = fault.i_ka*1000
                found.append(FaultRange(SECOND_EARTH_FAULT, min(i_min, start), i_hi*1000, fault.share, Trip([[curve]]), i_min))
        return found, missing

    def _smaller_from_generator(self, ekey):
        """True if the smallest fault is not known (:meth:`FaultZones.smallest_fault_missing`), or if a
        generator can feed the line alone and give smaller fault currents than those calculated for the
        present supply. All from the start of the damage curve count then."""
        topology = self.network.topology
        if self.fault_zones.smallest_fault_missing(ekey) is not None:
            return True
        return bool(topology.generators_feeding(ekey)) and topology.only_source(ekey) is None

    def _lowest(self, ekey, highest, missing):
        """The smallest fault (kA) of each type that flows through the line, ``{type: kA}``.
        Adds to ``missing`` those that can occur but are not known."""
        zones = self.fault_zones
        ends = self.network.topology.sides(ekey).load
        # Step 1: faults between live conductors
        nodes = [gnode for gnode in zones.nodes_fed_by(ekey) if zones.node_results.get(gnode)]
        faults = {gnode: zones.node_min_faults(gnode) for gnode in nodes}
        if not any(faults.get(gnode) for gnode in ends):
            raise MissingData('short circuit results at the load end')
        lowest = {kind: min((found[kind] for found in faults.values() if found.get(kind)), default=None)
                  for kind in (LINE_LINE, LINE_NEUTRAL)}
        if any(node.neutral_unknown for node in node_faults(zones.node_results, nodes)):
            missing.append('smallest fault current between phase and neutral at the load end')
        elif highest[LINE_NEUTRAL] and lowest[LINE_NEUTRAL] is None and is_two_wire(node_faults(zones.node_results, nodes)):
            missing.append('smallest fault current between the two poles at the load end')
        elif highest[LINE_NEUTRAL] and lowest[LINE_NEUTRAL] is None:
            # The neutral ends at the origin of this line
            lowest[LINE_NEUTRAL] = highest[LINE_NEUTRAL]
        if highest[LINE_LINE] and lowest[LINE_LINE] is None:
            missing.append('smallest fault current between phases at the load end')
        lowest[THREE_PHASE] = min((node.ik3_min for node in node_faults(zones.node_results, nodes) if node.ik3_min),
                                  default=lowest[LINE_LINE])
        # Step 2: faults to earth. They heat the phase conductors also where the devices are
        # not meant to clear them
        nodes = [gnode for gnode in zones.nodes_fed_by(ekey, earth_fault=True) if zones.node_results.get(gnode)]
        values = {gnode: zones.min_earth_fault(gnode) for gnode in nodes}
        if any(zones.lg_unknown(gnode) or values[gnode] is None and not zones.earth_fault_not_counted(gnode)
               for gnode in nodes):
            missing.append('smallest L-G fault current at the load end')
        else:
            # 0 is a fault without a way back. It heats nothing, and P-01 reports it. Then only
            # the fault at the origin counts
            lowest[LINE_EARTH] = min((value for value in values.values() if value), default=highest[LINE_EARTH])
        return lowest

    def _seen(self, gnodes, device_key, kind, vn_kv):
        """A fault of 1 kA at the end of the line, as a device sees it"""
        return carried_to(self.network.topology, fault_of(kind, 1, vn_kv), gnodes, device_key)

    def _earth_fault_ways(self, ekey, device_key, gnodes, vn_kv):
        """The ways in which an earth fault is cleared: the releases of the device (the line
        curve is the first), and an RCCB between the device and the line"""
        def curves(key):
            element, fault = self.network.base_elements[key], self._seen(gnodes, key, LINE_EARTH, vn_kv)
            acting = fault.curve_of(element)
            heating = self.let_through.heating(ekey, has_virtual_times(element))
            return [Curve(model, fault.seen_by(element)/1000, heating) for model in acting.models] if acting else []

        ways = [[curve] for curve in curves(device_key)]
        # Devices in parallel must all trip, each with one of its releases
        clearing = self.network.topology.devices_above(ekey, CLEARING)
        if clearing and device_key not in clearing:
            ways += map(list, itertools.product(*map(curves, clearing)))
        return ways


def is_two_wire(nodes):
    """True if the :class:`NodeFaults` are those of a circuit behind a single-phase transformer"""
    return any(node.phases == constants.PHASES_TWO_WIRE for node in nodes)

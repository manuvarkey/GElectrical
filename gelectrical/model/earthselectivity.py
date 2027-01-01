# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Manu Varkey

"""Selectivity of protection devices for earth faults (ADR 0076).

The line check (``model/selectivity.py``) compares line protection curves only.
A ground release (or the residual current curve of an RCD) can trip at a much
smaller current. An upper breaker with one can open before the fuse below it has
cleared a small earth fault, and the line check does not see that.

This check looks at the L-G fault currents of the zone of the lower device, from
the smallest to the largest. Each device acts with the release that is first,
ground or line. The pair is selective at a current if the lower device has
cleared the fault before the upper one can start to trip.

A pair in which no ground release takes part is left to the line check, which
already covers the L-G fault for it.

All currents are in A, at the lower device.
"""

from dataclasses import dataclass, field
from typing import Optional

from .protectionduty import (Releases, curve_clearing_time, curve_unknown, earth_fault_at, largest, node_faults,
                             only_switches, refer, result_value)
from .selectivity import (CURVE_TIME_LIMIT, METHOD_CURVES, NOT_PROVEN, NOT_SELECTIVE, RESULT_NONE, RESULT_PARTIAL,
                          RESULT_TOTAL, SELECTIVE, Device, Pair, break_currents, curve_currents, earliest_trip,
                          first_failure, line_status, short_circuit_method, split_range)
from .topology import EARTH_CURVE

# Status at a current that trips neither device. Another rule checks that the
# fault is cleared at all (disconnection time), so it does not count here.
NO_TRIP = 'no_trip'
# The result where no current is shown to be selective, only for lack of data
RESULT_NOT_PROVEN = 'Not proven'

SEVERITY = {RESULT_TOTAL: 0, RESULT_PARTIAL: 1, RESULT_NOT_PROVEN: 2, RESULT_NONE: 3}

REASON_NOT_COUNTED = ('No earth fault current is counted here: IT system, cable without a return conductor,'
                      ' or high impedance neutral')
REASON_UNKNOWN = 'The earth fault current is not known here'
REASON_NO_FAULT = 'No earth fault current here'
REASON_BOTH_SIDES = ('This device is fed from both sides. The smallest earth fault current that flows from each side is'
                     ' not known')
REASON_NO_TRIP = 'Neither device trips at the earth fault currents here'


@dataclass(frozen=True)
class EarthPair:
    """A device and the nearest device above it, for an L-G fault.

    ``line_ratio`` and ``ground_ratio`` give the current that the line and the
    ground releases of ``up`` see, over the current at ``down``. ``ground_ratio``
    is 0 behind a transformer that passes no residual current."""
    upstream: tuple               # key of the upper device
    down: Device
    up: Device
    line_ratio: float = 1.0
    ground_ratio: float = 1.0
    share: float = 1.0            # part of the fault current seen above a transformer
    kappa: Optional[float] = None

    @property
    def line(self):
        """The line protections of the two devices, as :class:`selectivity.Pair`"""
        return Pair(self.down, self.up, self.line_ratio, self.kappa)

    @property
    def uses_ground(self):
        """True if a ground release takes part on one side at least"""
        return self.down.ground is not None or (self.up.ground is not None and self.ground_ratio > 0)

    def clears(self, current):
        """Longest time in which the lower device clears the fault, or None"""
        return curve_clearing_time(Releases(model for model in (self.down.ground, self.down.model) if model), current)

    def ground_trip(self, current):
        """Shortest time in which the ground release of the upper device trips, or None"""
        if self.up.ground is None or self.ground_ratio <= 0:
            return None
        return earliest_trip(self.up.ground, current*self.ground_ratio)

    def line_trip(self, current):
        """The same for its line releases"""
        return earliest_trip(self.up.model, current*self.line_ratio) if self.up.model else None

    def trips(self, current):
        """Shortest time in which the upper device can trip, or None"""
        return _first((self.ground_trip(current), self.line_trip(current)))


@dataclass
class EarthResult:
    """Selectivity of one pair for earth faults. ``result`` is empty where the
    check does not apply; ``reason`` then says why."""
    upstream: tuple
    pair: EarthPair
    result: str = ''
    reason: str = ''
    intervals: list = field(default_factory=list)

    @property
    def open_ranges(self):
        """``[(i_lo, i_hi), ...]``: the currents at which the upper device may
        trip too, neighbouring parts joined"""
        out = []
        for part in self.intervals:
            if part.status not in (NOT_SELECTIVE, NOT_PROVEN):
                continue
            if out and part.i_lo <= out[-1][1]*(1 + 1e-3):
                out[-1] = (out[-1][0], part.i_hi)
            else:
                out.append((part.i_lo, part.i_hi))
        return out


def _first(times):
    """The shortest of the times that are known, or None"""
    return min((t for t in times if t is not None), default=None)


def earth_intervals(pair, i_lo, i_hi):
    """How the selectivity of ``pair`` changes from the smallest to the largest
    L-G fault current, as a list of :class:`selectivity.Interval`.

    * Neither device trips: *no trip*.
    * The lower device clears before the upper one can trip: selective.
    * The ground release of the upper device can trip first: not selective. It
      has no let-through data to compare with, so the curves decide.
    * Only its line releases can: as in the line check
      (:func:`selectivity.line_status`)."""
    up, line = pair.up, pair.line
    # Step 1: the currents at which a curve has a point
    breaks = []
    for model in (pair.down.ground, pair.down.model):
        breaks += curve_currents(model.linestring_upper) if model else []
    for model, factor in ((up.ground, pair.ground_ratio), (up.model, pair.line_ratio)):
        if model and factor > 0:
            breaks += [i/factor for i in curve_currents(model.linestring_lower)]

    # Step 2: where the line releases of the upper device start to overlap, and
    # the method for higher currents (ADR 0059)
    def line_apart(current):
        t_up = pair.line_trip(current)
        t_down = pair.clears(current)
        return t_up is None or (t_down is not None and t_down < t_up)

    i_line = first_failure(line_apart, i_lo, i_hi, breaks) if up.model else None
    method = short_circuit_method(line, i_line) if up.model and pair.down.model else None

    # Step 3: the status at one current
    def status_at(current):
        t_down, t_ground, t_line = pair.clears(current), pair.ground_trip(current), pair.line_trip(current)
        if t_down is None and t_ground is None and t_line is None:
            return NO_TRIP, ''
        if t_ground is not None and (t_down is None or t_down >= t_ground):
            return NOT_SELECTIVE, METHOD_CURVES
        return line_status(current, t_down, line_apart(current), method, line.icw_limit)

    # Step 4: follow it over the range
    return split_range(status_at, i_lo, i_hi, breaks + break_currents(i_line, method, line.icw_limit))


def _slow_overlap(pair, part):
    """True if the lower device needs 0.1 s or longer, or does not trip, at some
    current of a part that is not selective. The longest time is at its start,
    as trip curves fall; just inside it, as the start may still be selective."""
    t_down = pair.clears(min(part.i_lo*(1 + 1e-6), part.i_hi))
    return t_down is None or t_down >= CURVE_TIME_LIMIT


def earth_result(pair, intervals):
    """The verdict of a pair from its intervals, as :class:`EarthResult`:

    * Total: selective at every current that trips a device.
    * Not selective: the curves overlap at 0.1 s or longer, or no current is
      selective.
    * Not proven: no current is selective, only because data is missing.
    * Partial: the rest. As in the line check, an overlap below 0.1 s leaves
      the pair selective for the other currents."""
    parts = [part for part in intervals if part.status != NO_TRIP]
    if not parts:
        return EarthResult(pair.upstream, pair, reason=REASON_NO_TRIP, intervals=intervals)
    states = {part.status for part in parts}

    if states == {SELECTIVE}:
        result = RESULT_TOTAL
    elif any(part.status == NOT_SELECTIVE and part.method == METHOD_CURVES
             and _slow_overlap(pair, part) for part in parts):
        result = RESULT_NONE
    elif SELECTIVE in states:
        result = RESULT_PARTIAL
    else:
        result = RESULT_NONE if NOT_SELECTIVE in states else RESULT_NOT_PROVEN
    return EarthResult(pair.upstream, pair, result, intervals=intervals)


class EarthSelectivity:
    """Earth fault selectivity of the protection devices of a network.

    ``fault_zones`` (:class:`faultzones.FaultZones`) gives the L-G fault
    currents and ``line_selectivity`` (:class:`networkselectivity.Selectivity`) the
    data of the devices. Each result is calculated when it is first asked for,
    and then kept."""

    def __init__(self, network, fault_zones, line_selectivity):
        self.network = network
        self.fault_zones = fault_zones
        self.line_selectivity = line_selectivity
        self._results = dict()

    def result(self, ekey):
        """The worst :class:`EarthResult` of a device with the nearest devices
        above it, or None where there is no verdict"""
        found = [result for result in self.results(ekey) if result.result]
        return max(found, key=lambda result: SEVERITY[result.result], default=None)

    def results(self, ekey):
        """An :class:`EarthResult` for each of the nearest devices above a
        device with which a ground release takes part"""
        if ekey not in self._results:
            self._results[ekey] = self._work_out(ekey)
        return self._results[ekey]

    def _work_out(self, ekey):
        if not self.fault_zones.node_results or only_switches(self.network.base_elements[ekey]):
            return []
        pairs = [pair for pair in self._pairs(ekey) if pair.uses_ground]
        if not pairs:
            return []
        i_lo, i_hi, reason = self.fault_range(ekey)
        if reason:
            return [EarthResult(pair.upstream, pair, reason=reason) for pair in pairs]
        return [earth_result(pair, earth_intervals(pair, i_lo, i_hi)) for pair in pairs]

    def fault_range(self, ekey):
        """``(smallest, largest, reason)``: the L-G fault currents (A) of the
        zone of a device, not above its breaking capacity. ``reason`` says why
        there are none, else it is empty."""
        if self.network.topology.is_fed_from_both_sides(ekey):
            # The smallest earth fault that flows from each side is not known (:mod:`supplysides`)
            return None, None, REASON_BOTH_SIDES
        ik_min, ik_max, reason = self.fault_zones.earth_fault_range(ekey)
        if reason:
            return None, None, {'unknown': REASON_UNKNOWN, 'not counted': REASON_NOT_COUNTED}.get(
                reason, REASON_NO_FAULT)
        i_hi = ik_max*1000
        isc = self.line_selectivity.device(self.network.base_elements[ekey]).isc_a
        i_hi = min(i_hi, isc) if isc > 0 else i_hi
        # One current is still a range for the search, a very narrow one
        return min(ik_min*1000, i_hi*(1 - 1e-3)), i_hi, ''

    def _pairs(self, ekey):
        """The :class:`EarthPair` of a device with each nearest device above it
        that has a trip curve. None if one of their curves cannot be worked out, as the
        device that trips first is then not known."""
        network = self.network
        element = network.base_elements[ekey]
        down = self.line_selectivity.device(element)
        if down.model is None and down.ground is None:
            return []
        above = network.topology.devices_above(ekey, EARTH_CURVE)
        if any(curve_unknown(device) for device in above.values()):
            return []
        kappa = largest(node.kappa for node in node_faults(self.fault_zones.node_results,
                                                           set(network.element_nodes(ekey))))
        vn_down = result_value(element.res_fields, 'vn_kv')
        pairs = []
        for up_key, up_element in sorted(above.items()):
            vn_up = result_value(up_element.res_fields, 'vn_kv')
            ratio = refer(1, vn_down, vn_up) if vn_down and vn_up else 1.0
            fault = earth_fault_at(network.topology, ekey, up_key)
            # A ground release sees the sum of the phase currents, which is 0
            # behind a Dyn transformer
            residual = abs(sum(fault.phases)) if fault.has_residual else 0.0
            pairs.append(EarthPair(up_key, down, self.line_selectivity.device(up_element), ratio*fault.share,
                                   ratio*residual, fault.share, kappa))
        return pairs

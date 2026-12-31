# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Manu Varkey

"""Short-circuit selectivity of two protection devices (ADR 0059).

A :class:`Pair` is a device with the one above it. :class:`PairCheck` compares
the two up to a largest fault current. It finds the selectivity limit Is, says
whether selectivity is total or partial, and names the method that found Is. It
also tells which status holds at each fault current. This is the only place that
decides Is.

The check uses the trip curves and, where the curves are not exact enough, one
:class:`Method` (:func:`short_circuit_method`):

* the maker's selectivity table, if the maker has tested the pair
  (``model/selectivitytables.py``, ADR 0079);
* else the maker's let-through data (``model/shortcircuitdata.py``).

The pairs of a network are found in ``model/networkselectivity.py``. Earth
faults with a ground release are checked in ``model/earthselectivity.py``.

All currents are in A unless the name says kA. They are currents at the lower
device. The upper device sees them multiplied by ``Pair.ratio``, and I²t by the
square of it.
"""

import functools
import math
from collections.abc import Callable
from dataclasses import dataclass
from typing import Optional

from .protectionduty import NO_TRIP_TIME, curve_clearing_time
from .selectivitytables import table_limit
from .shortcircuitdata import CURVE_TIME_LIMIT, NOTE_DERIVED_PREARC

# A breaker whose lower curve reaches this time or less trips instantaneously
INSTANTANEOUS_TIME = 0.05
# The search finds the start of the overlap only to within its step size. An
# overlap that starts up to this fraction below the instantaneous trip current is
# still taken as being in the instantaneous zone.
INSTANTANEOUS_MARGIN = 0.02
# Search over the current: look at steps of this factor and at each point of the
# curves, then halve the step with the change this many times to find the limit
GRID_FACTOR = 1.05
REFINE_STEPS = 12

METHOD_CURVES = 'Curves'
METHOD_ENERGY = 'Energy'
METHOD_PEAK = 'Peak'
METHOD_DELAY = 'Short-time delay'
METHOD_TABLE = 'Maker selectivity table'
METHOD_NO_DATA = 'No maker data'  # only in intervals: why a status is not proven

RESULT_TOTAL = 'Total'
RESULT_PARTIAL = 'Partial'
RESULT_NONE = 'Not selective'
# Status of a pair at one current (:func:`status_intervals`, ADR 0075 D4)
SELECTIVE = 'selective'
NOT_SELECTIVE = 'not_selective'
NOT_PROVEN = 'not_proven'     # the curves overlap below 0.1 s and there is no maker data

SEVERITY = {RESULT_TOTAL: 0, RESULT_PARTIAL: 1, RESULT_NONE: 2}


@dataclass
class Device:
    """A protection device as the selectivity check sees it"""
    model: object                 # ProtectionModel of the line protection
    sc: object = None             # ShortCircuitData or None
    fuse: bool = False
    isc_a: float = 0              # breaking capacity, 0 when not given
    ground: object = None         # ProtectionModel of the ground protection (ADR 0076)
    in_a: float = 0               # rated current
    un_kv: Optional[float] = None  # system voltage, None when not known

    @property
    def library(self):
        """The library curve file of the line protection, '' if not known"""
        return getattr(self.model, 'library', '')

    @property
    def has_curve(self):
        """True if the line protection has a trip curve"""
        return self.model is not None and self.model.polygon is not None

    @property
    def icw_a(self):
        """The current a breaker can carry until its own release opens it, None
        if its short-time withstand current Icw is not known. A fuse has none.

        Icw holds for a stated time only. If the breaker may need longer to trip,
        the current is lowered so that I²t stays the same, as IEC 60947-1
        8.3.4.3 a) allows in the test of Icw (ADR 0101). It is never raised for
        a shorter time, as the peak current then counts."""
        if self.fuse or self.sc is None or not self.sc.icw_ka:
            return None
        icw = self.sc.icw_ka*1000
        t_trip = self._longer_than_icw
        return icw if t_trip is None else icw*math.sqrt(self.sc.icw_t_s/t_trip)

    @property
    def icw_note(self):
        """Why :attr:`icw_a` is below the Icw of the maker, or None if it is not"""
        if self.icw_a is None or self._longer_than_icw is None:
            return None
        return ('Icw of the upstream device, %g kA for %g s, lowered to %.3g kA as it may take %.3g s to trip'
                % (self.sc.icw_ka, self.sc.icw_t_s, self.icw_a/1000, self._longer_than_icw))

    @property
    def _longer_than_icw(self):
        """The longest time (s) in which the breaker trips at its Icw, with the
        tolerance and the opening time that its trip curve has. None if the
        Icw holds for that time, or if there is no trip time."""
        t_trip = curve_clearing_time(self.model, self.sc.icw_ka*1000) if self.has_curve else None
        # The small margin is for the rounding of times read from the curve
        return t_trip if t_trip is not None and t_trip > self.sc.icw_t_s*(1 + 1e-6) else None


@dataclass
class SelectivityResult:
    """Selectivity of a device with its upstream device for one fault"""
    is_a: float                   # selectivity limit Is, downstream side current
    method: str                   # METHOD_* that gave Is
    result: str                   # RESULT_*
    ik_max_a: float               # largest fault, capped at the breaking capacity
    note: Optional[str] = None    # chart voltage note
    upstream: object = None       # key of the upstream device (network values)


# Curve queries

def earliest_trip(model, current):
    """Lower curve time at ``current``; None where the device does not trip"""
    t = model.tripping_time(current)
    return None if t is None or t >= NO_TRIP_TIME else t


def curve_currents(line):
    """Currents (A) of the points of a trip curve"""
    return [] if line is None or line.is_empty else list(line.xy[0])


def first_failure(holds, i_lo, i_hi, breaks=()):
    """The current up to which the condition ``holds(current)`` is true,
    searched from ``i_lo`` to ``i_hi``.

    ``breaks`` are the currents of the points of the curves, so that no narrow
    overlap is passed over (:func:`split_range`, C96). Returns the last current
    for which the condition was true, which is on the safe side of the real limit.
    Returns ``i_lo`` if it is false from the start, and None if it is true up to
    ``i_hi``."""
    if i_lo <= 0 or i_hi <= 0:
        return None
    if not holds(i_lo):
        return i_lo
    parts = split_range(lambda current: (holds(current), ''), i_lo, i_hi, breaks)
    return parts[0].i_hi if len(parts) > 1 else None


def instantaneous_pickup(device):
    """The lowest current (A rms) at which a breaker can trip instantaneously.

    This is ``ii_min`` of the maker's data if given, else it is read from the
    lower trip curve, which already includes the tolerance (for example
    Im - 20 %). None if the breaker has no instantaneous trip."""
    if device.sc is not None and device.sc.ii_min_ka:
        return device.sc.ii_min_ka*1000
    pickup = device.model.instantaneous_pickup()
    if pickup is None or pickup[1] > INSTANTANEOUS_TIME:
        return None
    return pickup[0]


# Two devices

@dataclass(frozen=True)
class Pair:
    """A protection device ``down`` and the device ``up`` above it.

    ``ratio``: current at ``up`` divided by the current at ``down``. It is 1 if
    there is no transformer between them.
    ``kappa``: peak factor of the fault. If None, the factor n of IEC 60947-2 is
    used."""
    down: Device
    up: Device
    ratio: float = 1.0
    kappa: Optional[float] = None

    def clears(self, current):
        """Longest time in which ``down`` clears the fault, or None"""
        return curve_clearing_time(self.down.model, current)

    def trips(self, current):
        """Shortest time in which ``up`` can trip, or None"""
        return earliest_trip(self.up.model, current*self.ratio)

    def curves_apart(self, current):
        """True if ``down`` clears ``current`` before ``up`` can start to trip"""
        t_up = self.trips(current)
        if t_up is None:
            return True
        t_down = self.clears(current)
        return t_down is not None and t_down < t_up

    def curves_overlap_slow(self, i_max):
        """True if the trip curves overlap at 0.1 s (CURVE_TIME_LIMIT) or longer,
        for fault currents up to ``i_max``. ``up`` can then trip before ``down``
        has cleared the fault."""
        from shapely import box
        # The part of the clearing (upper) curve of ``down`` at 0.1 s or longer and
        # up to i_max, on log scales
        geometry = self.down.model.linestring_upper_log
        if geometry is None or geometry.is_empty or i_max <= 0:
            return False
        window = box(-6, math.log10(CURVE_TIME_LIMIT), math.log10(i_max), 6)
        part = geometry.intersection(window)
        if part.is_empty:
            return False
        # It must lie to the left of the tripping (lower) curve of ``up``
        return not self.up.model.contains(part, curve='lower', direction='left', scale=1/self.ratio)

    @property
    def curve_points(self):
        """The currents at which the clearing curve of ``down`` or the tripping
        curve of ``up`` has a point"""
        return (curve_currents(self.down.model.linestring_upper)
                + [i/self.ratio for i in curve_currents(self.up.model.linestring_lower)])

    @functools.cached_property
    def icw_limit(self):
        """Current up to which ``up`` can stay closed for its delay
        (:attr:`Device.icw_a`), infinite if not known"""
        icw = self.up.icw_a
        return math.inf if icw is None else icw/self.ratio

    @functools.cached_property
    def table(self):
        """What the maker's tables say (:class:`selectivitytables.TableLimit`),
        or None if no table has the pair"""
        return table_limit(self.down, self.up, self.ratio)


# Methods for the range where the curves are not exact enough

@dataclass(frozen=True)
class Method:
    """What decides selectivity from the current ``start`` on, in place of the
    curves"""
    name: str                     # METHOD_*, with the source where it needs one
    start: float
    holds: Callable               # holds(current): True if the pair is selective
    table_a: Optional[float] = None  # the limit itself, where a table gives it

    def limit(self, i_max):
        """The current up to which the pair is selective, at most ``i_max``"""
        if self.table_a is not None:
            return min(self.table_a, i_max)
        end = first_failure(self.holds, self.start, i_max)
        return i_max if end is None else end


def short_circuit_method(pair, i_curve):
    """The :class:`Method` of a pair, or None if the curves alone decide.

    ``i_curve`` is the current at which the curves start to overlap below 0.1 s,
    or None. A table also counts where the curves do not overlap or where its
    value is lower, because the maker has tested the pair."""
    if pair.table is not None and pair.table.is_a is not None:
        return _table_method(pair.table, i_curve)
    if i_curve is None:
        return None
    return _energy_method(pair, i_curve) if pair.up.fuse else _peak_method(pair, i_curve)


def _table_method(table, i_curve):
    is_a = table.is_a
    return Method('%s, %s' % (METHOD_TABLE, table.ref), min(is_a, i_curve or math.inf),
                  lambda current: current <= is_a*(1 + 1e-9), is_a)


def _energy_method(pair, i_curve):
    """The upper fuse does not melt if the lower device lets through less energy
    (I²t) than the fuse needs to start melting (its pre-arcing I²t). The lower
    device may also be a fuse; its operating I²t is then the energy it lets
    through (ADR 0059 addendum A3)."""
    d, u = pair.down.sc, pair.up.sc
    prearc = u.i2t_prearc if u is not None else None
    if not prearc or d is None or not d.has_i2t:
        return None

    def holds(current):
        value = d.i2t_limited(current/1000)
        return value is not None and value*pair.ratio**2 < prearc

    name = METHOD_ENERGY
    if u.prearc_source == 'derived':
        name = '%s, %s' % (METHOD_ENERGY, NOTE_DERIVED_PREARC)
    return Method(name, i_curve, holds)


def _peak_method(pair, i_curve):
    """The instantaneous release of the upper breaker reacts to the peak of the
    current. It does not act if the lower device cuts the current off below the
    peak of its lowest trip current (sqrt 2 x Ii min)."""
    d = pair.down.sc
    i_i = instantaneous_pickup(pair.up)
    # Below the instantaneous trip another release acts, and the peak says nothing
    if not i_i or d is None or not d.has_ipk or i_curve*pair.ratio < i_i*(1 - INSTANTANEOUS_MARGIN):
        return None
    threshold = math.sqrt(2)*i_i

    def holds(current):
        value = d.ipk_limited(current/1000, pair.kappa)
        return value is not None and value*1000*pair.ratio < threshold

    return Method(METHOD_PEAK, i_curve, holds)


# Status over a range of the fault current

@dataclass(frozen=True)
class Interval:
    """A range of the fault current in which one status holds"""
    i_lo: float
    i_hi: float
    status: str
    method: str = ''


def split_range(status_at, i_lo, i_hi, breaks=()):
    """The range ``i_lo`` to ``i_hi`` as a list of :class:`Interval`.

    ``status_at(current)`` gives ``(status, method)``. ``breaks`` are currents
    at which a curve has a point. Between two of them the curves are straight on
    log scales and cross at most once, so no overlap is missed."""
    if not 0 < i_lo < i_hi:
        return []
    # Step 1: the currents to look at: equal steps on a log scale, and each
    # point with the currents just below and above it (a curve may drop straight
    # down there)
    steps = max(1, math.ceil(math.log(i_hi/i_lo)/math.log(GRID_FACTOR)))
    currents = {i_lo*(i_hi/i_lo)**(step/steps) for step in range(steps + 1)} | {i_lo, i_hi}
    for current in breaks:
        currents |= {c for c in (current*(1 - 1e-6), current, current*(1 + 1e-6)) if i_lo < c < i_hi}
    currents = sorted(c for c in currents if i_lo <= c <= i_hi)
    # Step 2: where the status changes between two of them, find the place by
    # halving. More than one change in a step is followed one after the other.
    out = []
    start, current = currents[0], currents[0]
    state = status_at(current)
    for following in currents[1:]:
        target = status_at(following)
        while state != target:
            good, bad, other = current, following, target
            for _step in range(REFINE_STEPS):
                middle = math.sqrt(good*bad)
                found = status_at(middle)
                if found == state:
                    good = middle
                else:
                    bad, other = middle, found
            out.append(Interval(start, good, *state))
            start, current, state = good, bad, other
        current = following
    out.append(Interval(start, i_hi, *state))
    return out


def line_status(current, t_down, apart, method, icw_limit):
    """``(status, method name)`` at one current, for the line releases of the
    upper device.

    ``t_down``: time in which the lower device clears the fault, or None.
    ``apart``: True if it does so before the upper device can start to trip.

    * Curves that overlap at 0.1 s or longer: not selective.
    * Above the short-time withstand Icw of the upper device: not selective.
    * From its start on, the :class:`Method` decides, where there is one.
    * Else curves that are apart are selective. An overlap below 0.1 s is *not
      proven*, as the curves are not exact enough there."""
    if not apart and (t_down is None or t_down >= CURVE_TIME_LIMIT):
        return NOT_SELECTIVE, METHOD_CURVES
    if current > icw_limit:
        return NOT_SELECTIVE, METHOD_DELAY
    if method is not None and current >= method.start:
        return (SELECTIVE if method.holds(current) else NOT_SELECTIVE), method.name
    return (SELECTIVE, METHOD_CURVES) if apart else (NOT_PROVEN, METHOD_NO_DATA)


# The check of a pair

class PairCheck:
    """Selectivity of a :class:`Pair` for fault currents up to ``ik_max_a``, the
    largest fault at the lower device. Make it with :meth:`of`.

    :meth:`result` and :meth:`intervals` use the same start of the overlap and
    the same method, so they cannot differ in them."""

    def __init__(self, pair, ik_max_a):
        self.pair = pair
        # The search goes up to the breaking capacity, as Is may be above the
        # largest fault. A fault above it is not counted.
        self.i_max = max(pair.down.isc_a, 0) or ik_max_a
        self.ik = min(ik_max_a, self.i_max)
        self.i_lo = max(pair.down.model.polygon.bounds[0], 1e-3)
        # Where the curves start to overlap, None if they stay apart
        self.i_curve = first_failure(pair.curves_apart, self.i_lo, self.i_max, pair.curve_points)
        self.method = short_circuit_method(pair, self.i_curve)

    @classmethod
    def of(cls, pair, ik_max_a):
        """The check, or None if a trip curve or the fault current is missing"""
        if not pair.down.has_curve or not pair.up.has_curve:
            return None
        if not ik_max_a or ik_max_a <= 0 or pair.ratio <= 0:
            return None
        return cls(pair, ik_max_a)

    def result(self):
        """The verdict with Is, as :class:`SelectivityResult`.

        Step 1: Compare the trip curves. If they overlap at 0.1 s or longer, the
                devices are not selective.
        Step 2: Else Is is the current at which the curves start to overlap. A
                maker's table replaces it. Let-through data can only raise it.
        Step 3: Is is not above the short-time withstand Icw of the upper device,
                for the time it may take to trip.
        Step 4: Selectivity is total if Is reaches the largest fault, else
                partial."""
        pair, method = self.pair, self.method
        # Step 1: the trip curves
        if pair.curves_overlap_slow(self.ik):
            is_a = min(self.i_curve, self.ik) if self.i_curve is not None else self.i_lo
            return SelectivityResult(is_a, METHOD_CURVES, RESULT_NONE, self.ik, self._chart_note())
        # Step 2: the table or the let-through data
        is_a, name, note = self.i_max if self.i_curve is None else self.i_curve, METHOD_CURVES, self._note()
        if method is not None:
            limit = method.limit(self.i_max)
            if method.table_a is not None or limit > is_a*(1 + 1e-6):
                is_a, name = limit, method.name
        # Step 3: a breaker with a short-time delay stays closed only up to its Icw
        if pair.icw_limit < is_a:
            is_a, name = pair.icw_limit, METHOD_DELAY
            note = pair.up.icw_note or pair.up.sc.note or note
        # Step 4: total or partial
        result = RESULT_TOTAL if is_a >= self.ik*(1 - 1e-9) else RESULT_PARTIAL
        return SelectivityResult(is_a, name, result, self.ik, note)

    def intervals(self):
        """How the status changes from the start of the trip curve of the lower
        device to the largest fault, as a list of :class:`Interval`. See
        :func:`line_status`."""
        pair = self.pair

        def status_at(current):
            return line_status(current, pair.clears(current), pair.curves_apart(current), self.method, pair.icw_limit)

        breaks = pair.curve_points + break_currents(self.i_curve, self.method, pair.icw_limit)
        return split_range(status_at, self.i_lo, self.ik, breaks)

    def _chart_note(self):
        """The note on the let-through chart of the lower device, or None"""
        return self.pair.down.sc.note if self.pair.down.sc is not None else None

    def _note(self):
        """What the user has to know about the data used, or None"""
        table = self.pair.table
        if self.method is not None and self.method.table_a is not None:
            # The let-through chart is not used, so neither is its note
            return table.note
        if table is None or self.i_curve is None:
            return self._chart_note()
        # There is a table, but it cannot be used: its note says why
        return '; '.join(text for text in (self._chart_note(), table.note) if text)


def break_currents(i_curve, method, icw_limit):
    """The currents at which :func:`line_status` may change apart from the points
    of the curves, for :func:`split_range`"""
    found = (i_curve, method.start if method is not None else None, icw_limit)
    return [current for current in found if current is not None and current < math.inf]


def selectivity_limit(down, up, ik_max_a, ratio=1.0, kappa=None):
    """:meth:`PairCheck.result` of two devices, or None if a trip curve is missing"""
    check = PairCheck.of(Pair(down, up, ratio, kappa), ik_max_a)
    return check.result() if check is not None else None


def status_intervals(down, up, ik_max_a, ratio=1.0, kappa=None):
    """:meth:`PairCheck.intervals` of two devices, empty if a trip curve is missing"""
    check = PairCheck.of(Pair(down, up, ratio, kappa), ik_max_a)
    return check.intervals() if check is not None else []


def combine(results):
    """The worst of several results of one device, which may have several
    devices above it or be checked for several types of fault. *Not selective*
    is worse than *Partial*, and that worse than *Total*. If two are equal, the
    lower Is counts."""
    results = [r for r in results if r is not None]
    if not results:
        return None
    return min(results, key=lambda r: (-SEVERITY[r.result], r.is_a))

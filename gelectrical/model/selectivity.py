# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Manu Varkey

"""Short-circuit selectivity of two protection devices (ADR 0059).

:func:`selectivity_limit` compares a device with the one above it. It finds
the selectivity limit Is, says whether selectivity is total or partial, and
names the method that found Is. It uses the trip curves and the maker's
short-circuit data (``model/shortcircuitdata.py``). A pair that the maker has
tested takes Is from the maker's selectivity table
(``model/selectivitytables.py``, ADR 0079). Is is decided only here.

:class:`Selectivity` finds the pairs of a network: each protection device
with the nearest one above it that has a trip curve (``topology.LINE_CURVE``),
because the check compares two curves. The let-through and disconnection checks
do not go past a breaker or fuse with a missing curve: they need the device
that really clears the fault (ADR 0065, F2).

All currents are in A unless the name says kA.

If there is a transformer between the two devices, they see different currents
for the same fault. The current of the lower device is multiplied by the
voltage ratio to get the current at the upper one, and I²t by the square of the
ratio. For an L-G fault the vector group matters too: behind a Dyn transformer
only 1/sqrt(3) of that current flows in the HV lines
(:class:`protectionduty.FaultCurrent`).
"""

import math
from dataclasses import dataclass
from typing import Optional

from .protectionduty import NO_TRIP_TIME, curve_clearing_time, earth_fault_at, largest, node_faults, refer, result_value
from .selectivitytables import table_limit
from .shortcircuitdata import CURVE_TIME_LIMIT, NOTE_DERIVED_PREARC, device_sc_data
from .topology import LINE_CURVE

# A breaker whose lower curve reaches this time or less trips instantaneously
INSTANTANEOUS_TIME = 0.05
# The search finds the start of the overlap only to within its step size. An
# overlap that starts up to this fraction below the instantaneous trip current is
# still taken as being in the instantaneous zone.
INSTANTANEOUS_MARGIN = 0.02
# Search over the current: go up in steps of this factor until the check fails,
# then halve the last step this many times to find the limit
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


def first_failure(holds, i_lo, i_hi):
    """The current up to which the condition ``holds(current)`` is true,
    searched from ``i_lo`` to ``i_hi``.

    Returns the last current for which it was true, which is on the safe side
    of the real limit. Returns ``i_lo`` if the condition is false from the
    start, and None if it is true up to ``i_hi``."""
    if i_lo <= 0 or i_hi <= 0:
        return None
    if not holds(i_lo):
        return i_lo
    # Step 1: go up in equal steps on a log scale until the condition fails
    good = i_lo
    current = i_lo
    while current < i_hi:
        current = min(current*GRID_FACTOR, i_hi)
        if not holds(current):
            # Step 2: halve this last step until the limit is found
            bad = current
            for _step in range(REFINE_STEPS):
                middle = math.sqrt(good*bad)
                if holds(middle):
                    good = middle
                else:
                    bad = middle
            return good
        good = current
    return None


def curves_overlap_slow(down, up, ratio, i_max):
    """True if the trip curves overlap at 0.1 s (CURVE_TIME_LIMIT) or longer,
    for fault currents up to ``i_max``. The upstream device ``up`` can then
    trip before the downstream device ``down`` has cleared the fault.

    ``ratio`` is the current at ``up`` divided by the current at ``down``."""
    from shapely import box
    # The part of the clearing (upper) curve of ``down`` at 0.1 s or longer and
    # up to i_max, on log scales
    geometry = down.model.linestring_upper_log
    if geometry is None or geometry.is_empty or i_max <= 0:
        return False
    window = box(-6, math.log10(CURVE_TIME_LIMIT), math.log10(i_max), 6)
    part = geometry.intersection(window)
    if part.is_empty:
        return False
    # It must lie to the left of the tripping (lower) curve of ``up``
    return not up.model.contains(part, curve='lower', direction='left', scale=1/ratio)


def curves_apart(down, up, ratio, current):
    """True if ``down`` clears ``current`` before ``up`` can start to trip"""
    t_up = earliest_trip(up.model, current*ratio)
    if t_up is None:
        return True
    t_down = curve_clearing_time(down.model, current)
    return t_down is not None and t_down < t_up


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


def selectivity_limit(down, up, ik_max_a, ratio=1.0, kappa=None):
    """Selectivity of the device ``down`` with the device ``up`` above it
    (both :class:`Device`).

    ``ik_max_a``: largest fault current at ``down`` (Ik max).
    ``ratio``: current at ``up`` divided by the current at ``down``. It is 1
    if there is no transformer between them.
    ``kappa``: peak factor of the fault. If None, the factor n of IEC 60947-2
    is used.

    Step 1: Take the largest fault, but not more than ``down`` can break.
    Step 2: Compare the trip curves. If they overlap at 0.1 s or longer, the
            devices are not selective.
    Step 3: If they overlap only below 0.1 s, the curves are not exact enough
            there. If the maker has a selectivity table with the pair, Is is
            the value of the table, also where it is lower than that of the
            curves. Else use the maker's data: compare energies if ``up`` is a
            fuse, or the peak current if it is a breaker with an instantaneous
            trip. Is is never above the short-time withstand Icw of ``up``.
    Step 4: Selectivity is total if Is reaches the largest fault, else partial.

    Returns a :class:`SelectivityResult`, with Is as a current at ``down``, or
    None if a trip curve is missing."""
    if down.model is None or up.model is None or down.model.polygon is None or up.model.polygon is None:
        return None
    if not ik_max_a or ik_max_a <= 0 or ratio <= 0:
        return None
    # Step 1: largest fault and the search range
    i_hi = max(down.isc_a, 0) or ik_max_a
    ik = min(ik_max_a, i_hi)
    i_lo = max(down.model.polygon.bounds[0], 1e-3)
    note = down.sc.note if down.sc is not None else None

    # Step 2: the trip curves. i_curve is the current at which they start to
    # overlap, None if they stay apart.
    i_curve = first_failure(lambda i: curves_apart(down, up, ratio, i), i_lo, i_hi)
    if curves_overlap_slow(down, up, ratio, ik):
        is_a = min(i_curve, ik) if i_curve is not None else i_lo
        return SelectivityResult(is_a, METHOD_CURVES, RESULT_NONE, ik, note)
    is_a, method = (i_hi, METHOD_CURVES) if i_curve is None else (i_curve, METHOD_CURVES)

    # Step 3: the maker's table, or from the overlap on the maker's data, which
    # may show selectivity up to a higher current
    table = table_limit(down, up, ratio)
    if table is not None and table.is_a is not None:
        # The let-through chart is not used, so neither is its note
        is_a, method, note = min(table.is_a, i_hi), table_method(table), table.note
    elif i_curve is not None:
        if table is not None:
            note = '; '.join(text for text in (note, table.note) if text)
        holds, name = fast_method(down, up, ratio, i_curve, kappa)
        if holds is not None:
            end = first_failure(holds, i_curve, i_hi)
            end = i_hi if end is None else end
            if end > i_curve*(1 + 1e-6):
                is_a, method = end, name
    # A breaker with a short-time delay stays closed only up to its Icw
    if not up.fuse and up.sc is not None and up.sc.icw_ka:
        cap = up.sc.icw_ka*1000/ratio
        if cap < is_a:
            is_a, method = cap, METHOD_DELAY
            note = up.sc.note or note

    # Step 4: total or partial
    result = RESULT_TOTAL if is_a >= ik*(1 - 1e-9) else RESULT_PARTIAL
    return SelectivityResult(is_a, method, result, ik, note)


@dataclass(frozen=True)
class Interval:
    """A range of the fault current in which one status holds"""
    i_lo: float
    i_hi: float
    status: str
    method: str = ''


def curve_currents(line):
    """Currents (A) of the points of a trip curve"""
    return [] if line is None or line.is_empty else list(line.xy[0])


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


def status_intervals(down, up, ik_max_a, ratio=1.0, kappa=None):
    """How the selectivity of two devices (:class:`Device`) changes with the
    fault current: a list of :class:`Interval` from the start of the trip
    curve of ``down`` to its largest fault. The arguments are those of
    :func:`selectivity_limit`, and the same conditions are used, so the first
    current that is not selective is Is.

    * Curves apart: selective.
    * Curves that overlap at 0.1 s or longer: not selective.
    * If the maker's selectivity table has the pair, its value decides.
    * Else the maker's data decides from the first overlap on, where there is
      any. Where there is none, an overlap below 0.1 s is *not proven*.
    * Above the short-time withstand Icw of ``up``: not selective.

    Empty if a trip curve or the fault current is missing."""
    if down.model is None or up.model is None or down.model.polygon is None or up.model.polygon is None:
        return []
    if not ik_max_a or ik_max_a <= 0 or ratio <= 0:
        return []
    i_max = max(down.isc_a, 0) or ik_max_a
    ik = min(ik_max_a, i_max)
    i_lo = max(down.model.polygon.bounds[0], 1e-3)
    i_curve = first_failure(lambda i: curves_apart(down, up, ratio, i), i_lo, i_max)
    start, holds, name = short_circuit_method(down, up, ratio, i_curve, kappa)
    icw = up.sc.icw_ka if not up.fuse and up.sc is not None else None
    cap = icw*1000/ratio if icw else math.inf

    def status_at(current):
        apart = curves_apart(down, up, ratio, current)
        if not apart:
            t_down = curve_clearing_time(down.model, current)
            if t_down is None or t_down >= CURVE_TIME_LIMIT:
                return NOT_SELECTIVE, METHOD_CURVES
        if current > cap:
            return NOT_SELECTIVE, METHOD_DELAY
        if holds is not None and current > start:
            return (SELECTIVE if holds(current) else NOT_SELECTIVE), name
        return (SELECTIVE, METHOD_CURVES) if apart else (NOT_PROVEN, METHOD_NO_DATA)

    breaks = curve_currents(down.model.linestring_upper) + [i/ratio for i in curve_currents(up.model.linestring_lower)]
    breaks += [i for i in (i_curve, start, cap) if i is not None and i < math.inf]
    return split_range(status_at, i_lo, ik, breaks)


def table_method(table):
    """The method of a value from a maker's table, with the document"""
    return '%s, %s' % (METHOD_TABLE, table.ref)


def short_circuit_method(down, up, ratio, i_curve, kappa=None):
    """What decides selectivity in place of the curves, as ``(start, holds,
    name)``: the maker's selectivity table if it has the pair, else
    :func:`fast_method`.

    ``i_curve`` is the current at which the curves start to overlap below 0.1 s,
    or None. Above ``start``, ``holds(current)`` is True if the devices are
    selective. All None if the curves alone decide."""
    table = table_limit(down, up, ratio)
    if table is not None and table.is_a is not None:
        limit = table.is_a*(1 + 1e-9)
        return min(table.is_a, i_curve or math.inf), lambda current: current <= limit, table_method(table)
    if i_curve is None:
        return None, None, None
    return (i_curve, *fast_method(down, up, ratio, i_curve, kappa))


def fast_method(down, up, ratio, i_curve, kappa=None):
    """The method that decides selectivity below 0.1 s, as ``(holds, name)``.

    ``holds(current)`` is True if the devices are selective at that current (A,
    at ``down``). ``(None, None)`` if the data for it is missing."""
    d, u = down.sc, up.sc
    if up.fuse:
        # Energy method: the fuse does not melt if the lower device lets
        # through less energy (I²t) than the fuse needs to start melting (its
        # pre-arcing I²t). The lower device may also be a fuse; its operating
        # I²t is then the energy it lets through (ADR 0059 addendum A3).
        prearc = u.i2t_prearc if u is not None else None
        if prearc and d is not None and d.has_i2t:
            def holds(current):
                value = d.i2t_limited(current/1000)
                return value is not None and value*ratio**2 < prearc
            name = METHOD_ENERGY
            if u.prearc_source == 'derived':
                name = '%s, %s' % (METHOD_ENERGY, NOTE_DERIVED_PREARC)
            return holds, name
        return None, None
    # Peak method: the instantaneous release of the upper breaker reacts to the
    # peak of the current. It does not act if the lower device cuts the current
    # off below the peak of its lowest trip current (sqrt 2 x Ii min).
    i_i = instantaneous_pickup(up)
    if i_i and d is not None and d.has_ipk and i_curve*ratio >= i_i*(1 - INSTANTANEOUS_MARGIN):
        threshold = math.sqrt(2)*i_i
        def holds(current):
            value = d.ipk_limited(current/1000, kappa)
            return value is not None and value*1000*ratio < threshold
        return holds, METHOD_PEAK
    return None, None


def combine(results):
    """The worst of several results of one device, which may have several
    devices above it or be checked for several types of fault. *Not selective*
    is worse than *Partial*, and that worse than *Total*. If two are equal, the
    lower Is counts."""
    results = [r for r in results if r is not None]
    if not results:
        return None
    return min(results, key=lambda r: (-SEVERITY[r.result], r.is_a))


# Network values

@dataclass(frozen=True)
class Case:
    """One comparison of a device with one device above it, for one type of
    fault"""
    upstream: tuple               # key of the upstream device
    down: Device
    up: Device
    ik_a: float                   # largest fault at the lower device
    ratio: float                  # current at the upper device over that at the lower one
    share: float                  # part of an L-G fault seen above a transformer, else 1
    kappa: Optional[float]
    fault: str                    # FAULT_*


FAULT_ANY = 'max'                 # the larger of the two (no transformer between)
FAULT_3PH = '3ph'
FAULT_LG = 'lg'


class Selectivity:
    """Selectivity of the protection devices of a network with the devices
    above them.

    ``node_results`` is ``{gnode: result fields}`` of the analysis.
    ``frequency_hz`` is the grid frequency. It is needed for fuses whose
    pre-arcing I²t has to be calculated from the cut-off chart. Each result is
    calculated when it is first asked for, and then kept."""

    def __init__(self, network, node_results, frequency_hz):
        self.network = network
        self.node_results = node_results
        self.frequency_hz = frequency_hz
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
            result = selectivity_limit(case.down, case.up, case.ik_a, case.ratio, case.kappa)
            if result is not None:
                result.upstream = case.upstream
            results.append(result)
        return combine(results)

    def cases(self, ekey):
        """The comparisons (:class:`Case`) of a protection device with the
        nearest devices above it, for each type of fault that is seen
        differently there"""
        if not self.node_results:
            return []
        topology = self.network.topology
        element = self.network.base_elements[ekey]
        # Step 1: the largest three phase and L-G fault currents at the device.
        # They are kept apart, as a transformer changes them differently.
        terminals = node_faults(self.node_results, set(self.network.element_nodes(ekey)))
        ik3 = largest(node.ik3_max for node in terminals)
        ik1 = largest(node.ik1_max for node in terminals)
        kappa = largest(node.kappa for node in terminals)
        vn_down = result_value(element.res_fields, 'vn_kv')
        if not ik3 and not ik1:
            return []
        # Step 2: compare with each of the nearest devices above
        down = self.device(element)
        found = []
        for up_key, up_element in sorted(topology.devices_above(ekey, LINE_CURVE).items()):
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
            found += [Case(up_key, down, up, ik*1000, case_ratio, case_share, kappa, fault)
                      for ik, case_ratio, case_share, fault in cases if ik > 0]
        return found

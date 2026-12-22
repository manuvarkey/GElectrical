# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Manu Varkey

"""Short-circuit selectivity of two protection devices (ADR 0059).

:func:`selectivity_limit` compares a device with the one above it. It finds
the selectivity limit Is, says whether selectivity is total or partial, and
names the method that found Is. It uses the trip curves and the maker's
short-circuit data (``model/shortcircuitdata.py``) and nothing else, and is
the one place that decides Is, so that maker selectivity tables can later be
looked up in front of it.

:class:`Selectivity` finds the pairs of a network: each protection device
with the nearest one above it that has a trip curve (``topology.LINE_CURVE``).
A device without a curve is passed over here, but not by the let-through and
disconnection checks (ADR 0065, F2).

All currents are in A unless the name says kA. Values of two devices on
both sides of a transformer are referred to one voltage: a current by the
voltage ratio, I²t by its square, and an L-G fault also by the share of the
fault current the HV side carries (1/sqrt(3) for Dyn, see
:class:`protectionduty.FaultCurrent`).
"""

import math
from dataclasses import dataclass
from typing import Optional

from .protectionduty import NO_TRIP_TIME, curve_clearing_time, earth_fault_at, largest, node_faults, refer, result_value
from .shortcircuitdata import CURVE_TIME_LIMIT, NOTE_DERIVED_PREARC, device_sc_data
from .topology import LINE_CURVE

# A breaker whose lower curve reaches this time or less trips instantaneously
INSTANTANEOUS_TIME = 0.05
# The overlap of the curves may start this much below the instantaneous trip
# found on the curve (resolution of the search) and still count as in its
# instantaneous zone
INSTANTANEOUS_MARGIN = 0.02
# Current search: log steps of this factor, then halving the last step
GRID_FACTOR = 1.05
REFINE_STEPS = 12

METHOD_CURVES = 'Curves'
METHOD_ENERGY = 'Energy'
METHOD_PEAK = 'Peak'
METHOD_DELAY = 'Short-time delay'

RESULT_TOTAL = 'Total'
RESULT_PARTIAL = 'Partial'
RESULT_NONE = 'Not selective'
_SEVERITY = {RESULT_TOTAL: 0, RESULT_PARTIAL: 1, RESULT_NONE: 2}


@dataclass
class Device:
    """A protection device as the selectivity check sees it"""
    model: object                 # ProtectionModel of the line protection
    sc: object = None             # ShortCircuitData or None
    fuse: bool = False
    isc_a: float = 0              # breaking capacity, 0 when not given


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

def _tripping_time(model, current):
    """Lower curve time at ``current``; None where the device does not trip"""
    t = model.tripping_time(current)
    return None if t is None or t >= NO_TRIP_TIME else t


def _first_failure(holds, i_lo, i_hi):
    """Current at which ``holds(current)`` first stops holding, searched from
    ``i_lo`` to ``i_hi`` on a log scale. Returns the last current found to
    hold (on the safe side), ``i_lo`` if it fails there, or None if it
    holds up to ``i_hi``."""
    if i_lo <= 0 or i_hi <= 0:
        return None
    if not holds(i_lo):
        return i_lo
    good = i_lo
    current = i_lo
    while current < i_hi:
        current = min(current*GRID_FACTOR, i_hi)
        if not holds(current):
            # Step 2: narrow the step down to the boundary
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
    """True if the curves overlap at CURVE_TIME_LIMIT or longer, for fault
    currents up to ``i_max``: the clearing curve of ``down`` reaches the
    tripping curve of ``up``. ``ratio`` is the upstream current over the
    downstream current."""
    from shapely import box
    geometry = down.model.linestring_upper_log
    if geometry is None or geometry.is_empty or i_max <= 0:
        return False
    window = box(-6, math.log10(CURVE_TIME_LIMIT), math.log10(i_max), 6)
    part = geometry.intersection(window)
    if part.is_empty:
        return False
    return not up.model.contains(part, curve='lower', direction='left', scale=1/ratio)


def curves_apart(down, up, ratio, current):
    """True if ``down`` clears ``current`` before ``up`` can start to trip"""
    t_up = _tripping_time(up.model, current*ratio)
    if t_up is None:
        return True
    t_down = curve_clearing_time(down.model, current)
    return t_down is not None and t_down < t_up


def instantaneous_pickup(device):
    """Lowest instantaneous trip current (A rms) of a breaker: ``ii_min`` of
    its data, else read from its lower curve (for example at Im - 20 %).
    None if the breaker has no instantaneous trip."""
    if device.sc is not None and device.sc.ii_min_ka:
        return device.sc.ii_min_ka*1000
    pickup = device.model.instantaneous_pickup()
    if pickup is None or pickup[1] > INSTANTANEOUS_TIME:
        return None
    return pickup[0]


def selectivity_limit(down, up, ik_max_a, ratio=1.0, kappa=None):
    """Selectivity of ``down`` with the upstream device ``up`` (``Device``).

    ``ik_max_a`` is the Ik max of ``down``, ``ratio`` the upstream current
    over the downstream current (1 at one voltage) and ``kappa`` the peak
    factor of the fault (None: the n factor). The let-through of ``down``
    is limited to the prospective values.

    Step 1: the largest fault, capped at the breaking capacity of ``down``.
    Step 2: the curves; an overlap at 0.1 s or more is not selective.
    Step 3: where the curves overlap only below 0.1 s, the method of the
            upstream device: energy (fuse), peak (breaker with an
            instantaneous trip); then the short-time withstand Icw caps Is.
    Step 4: total if Is reaches the largest fault, else partial.

    Is is searched up to the breaking capacity of ``down``. Returns a
    ``SelectivityResult`` (Is on the downstream side) or None when the
    curves are missing."""
    if down.model is None or up.model is None or down.model.polygon is None or up.model.polygon is None:
        return None
    if not ik_max_a or ik_max_a <= 0 or ratio <= 0:
        return None
    # Step 1: largest fault and the search range
    i_hi = max(down.isc_a, 0) or ik_max_a
    ik = min(ik_max_a, i_hi)
    i_lo = max(down.model.polygon.bounds[0], 1e-3)
    note = down.sc.note if down.sc is not None else None

    # Step 2: the curves
    i_curve = _first_failure(lambda i: curves_apart(down, up, ratio, i), i_lo, i_hi)
    if curves_overlap_slow(down, up, ratio, ik):
        is_a = min(i_curve, ik) if i_curve is not None else i_lo
        return SelectivityResult(is_a, METHOD_CURVES, RESULT_NONE, ik, note)
    is_a, method = (i_hi, METHOD_CURVES) if i_curve is None else (i_curve, METHOD_CURVES)

    # Step 3: the short-circuit data above the overlap of the curves
    if i_curve is not None:
        holds, name = _method(down, up, ratio, i_curve, kappa)
        if holds is not None:
            end = _first_failure(holds, i_curve, i_hi)
            end = i_hi if end is None else end
            if end > i_curve*(1 + 1e-6):
                is_a, method = end, name
    if not up.fuse and up.sc is not None and up.sc.icw_ka:
        cap = up.sc.icw_ka*1000/ratio
        if cap < is_a:
            is_a, method = cap, METHOD_DELAY
            note = up.sc.note or note

    # Step 4: total or partial
    result = RESULT_TOTAL if is_a >= ik*(1 - 1e-9) else RESULT_PARTIAL
    return SelectivityResult(is_a, method, result, ik, note)


def _method(down, up, ratio, i_curve, kappa=None):
    """``(holds, name)`` of the method for the upstream device, or
    ``(None, None)`` when its data is missing"""
    d, u = down.sc, up.sc
    if up.fuse:
        # Energy: the downstream device clears before the fuse starts to
        # melt. Under a fuse this is also fuse under fuse (addendum A3):
        # the operating I²t of the lower fuse against the pre-arcing I²t of
        # the upper one.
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
    # Peak: the cut-off peak stays below the peak (sqrt 2 x Ii min) at which
    # the instantaneous release of the upstream breaker can act
    i_i = instantaneous_pickup(up)
    if i_i and d is not None and d.has_ipk and i_curve*ratio >= i_i*(1 - INSTANTANEOUS_MARGIN):
        threshold = math.sqrt(2)*i_i
        def holds(current):
            value = d.ipk_limited(current/1000, kappa)
            return value is not None and value*1000*ratio < threshold
        return holds, METHOD_PEAK
    return None, None


def combine(results):
    """The worst of several results of one device (several upstream devices
    or fault types): highest severity, then the lowest Is"""
    results = [r for r in results if r is not None]
    if not results:
        return None
    return min(results, key=lambda r: (-_SEVERITY[r.result], r.is_a))


# Network values

class Selectivity:
    """Selectivity of the protection devices of a network with the devices
    above them.

    ``node_results`` is ``{gnode: result fields}`` of the analysis.
    ``frequency_hz`` is the grid frequency, for the pre-arcing I²t derived
    from a cut-off chart. Values are worked out on first use."""

    def __init__(self, network, node_results, frequency_hz=50):
        self.network = network
        self.node_results = node_results
        self.frequency_hz = frequency_hz
        self._results = dict()

    def _device(self, element):
        vn_kv = result_value(element.res_fields, 'vn_kv')
        sc = device_sc_data(element, vn_kv, self.frequency_hz)
        isc = element.fields.get('Isc', {}).get('value') or 0
        return Device(getattr(element, 'line_protection_model', None), sc,
                      element.code == 'element_fuse', isc*1000)

    def result(self, ekey):
        """``SelectivityResult`` of a protection device with its nearest
        upstream device (the worst of several), or None"""
        if not self.node_results:
            return None
        if ekey not in self._results:
            self._results[ekey] = self._work_out(ekey)
        return self._results[ekey]

    def _work_out(self, ekey):
        topology = self.network.topology
        element = self.network.base_elements[ekey]
        # Step 1: Ik max at the terminals of the device, as three phase and
        # L-G parts (they are referred differently across a transformer)
        terminals = node_faults(self.node_results, set(self.network.element_nodes(ekey)))
        ik3 = largest(node.ik3_max for node in terminals)
        ik1 = largest(node.ik1_max for node in terminals)
        kappa = largest(node.kappa for node in terminals)
        vn_down = result_value(element.res_fields, 'vn_kv')
        if not ik3 and not ik1:
            return None
        down = self._device(element)
        results = []
        for up_key, up_element in sorted(topology.devices_above(ekey, LINE_CURVE).items()):
            up = self._device(up_element)
            vn_up = result_value(up_element.res_fields, 'vn_kv')
            ratio = refer(1, vn_down, vn_up) if vn_down and vn_up else 1.0
            share = earth_fault_at(topology, ekey, up_key).share
            if abs(ratio - 1) < 1e-9 and share == 1:
                cases = [(max(ik3 or 0, ik1 or 0), 1.0)]
            else:
                # Across a transformer: the three phase fault by the voltage
                # ratio, the L-G fault also by the HV side share
                cases = [(ik3 or 0, ratio), (ik1 or 0, ratio*share)]
            for ik, case_ratio in cases:
                if ik > 0:
                    result = selectivity_limit(down, up, ik*1000, case_ratio, kappa)
                    if result is not None:
                        result.upstream = up_key
                    results.append(result)
        return combine(results)

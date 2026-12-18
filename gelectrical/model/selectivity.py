# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Manu Varkey

"""Short-circuit selectivity and let-through checks (ADR 0059).

Two checks use the maker's short-circuit data of each device
(``model/shortcircuitdata.py``) and nothing else:

- **Selectivity.** For each protection device and the nearest protection
  device above it, :func:`selectivity_limit` finds the selectivity limit
  Is, says whether selectivity is total or partial, and names the method
  that found Is. It is the one place that decides Is, so that maker
  selectivity tables can later be looked up in front of it.
- **Let-through.** The energy (I²t) a current-limiting device lets through
  for the largest fault at the start of a line is compared with what the
  conductors withstand (k²S², or Icw² × 1 s for bus trunking), and the
  cut-off peak is used for the bus trunking peak check.

All currents are in A unless the name says kA. Values of two devices on
both sides of a transformer are referred to one voltage: a current by the
voltage ratio, I²t by its square, and an L-G fault also by the share of the
fault current the HV side carries (``earth_fault_factor``, 1/sqrt(3) for
Dyn).

:class:`ProtectionData` works the values out for a whole network: the
analysis writes them as element results, and the rules check reads them as
``p`` in its rule expressions.
"""

import math
from dataclasses import dataclass
from typing import Optional

from ..core import constants
from ..core.expressions import ExpressionError
from ..core.fields import get_field_dict
from .earthing import device_model
from .shortcircuitdata import device_sc_data

# Curves that overlap at this time or longer: the pair is not selective
CURVE_TIME_LIMIT = 0.1
# A breaker whose lower curve reaches this time or less trips instantaneously
INSTANTANEOUS_TIME = 0.05
# The overlap of the curves may start this much below the instantaneous trip
# found on the curve (resolution of the search) and still count as in its
# instantaneous zone
INSTANTANEOUS_MARGIN = 0.02
# Current search: log steps of this factor, then halving the last step
GRID_FACTOR = 1.05
REFINE_STEPS = 12
# A device that does not trip within this time is taken as not tripping
NO_TRIP_TIME = 1e5

METHOD_CURVES = 'Curves'
METHOD_ENERGY = 'Energy'
METHOD_PEAK = 'Peak'
METHOD_DELAY = 'Short-time delay'

RESULT_TOTAL = 'Total'
RESULT_PARTIAL = 'Partial'
RESULT_NONE = 'Not selective'
_SEVERITY = {RESULT_TOTAL: 0, RESULT_PARTIAL: 1, RESULT_NONE: 2}

TOOLTIP_IS = 'Largest fault current at which this device opens and the upstream device stays closed.'
TOOLTIP_METHOD = ('How Is was found: from the trip curves, the let-through energy (I²t), the cut-off peak,'
                  ' or the short-time withstand (Icw) of the upstream device.')
TOOLTIP_RESULT = ('Selectivity with the upstream device for the largest fault after this device:'
                  ' total when Is is at least that fault current, otherwise partial.')
TOOLTIP_I2T_3PH = ('Energy (I²t) the upstream device lets through for the largest three phase fault'
                   ' at the start of the line.')
TOOLTIP_I2T_1PH = ('Energy (I²t) the upstream device lets through for the largest line to ground fault'
                   ' at the start of the line.')
TOOLTIP_K2S2_PH = 'Energy (k²S²) the phase conductors withstand.'
TOOLTIP_ICW2_PH = 'Energy (Icw² × 1 s) the bus trunking withstands.'
TOOLTIP_K2S2_PE = 'Energy (k²S²) the protective conductor withstands.'
TOOLTIP_LT_NOTE = 'Let-through chart of the upstream device used for a voltage below the system voltage.'
TOOLTIP_IP_CUT = ('Peak current the upstream device lets through for the largest three phase fault'
                  ' at the start of the bus trunking.')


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


def _clearing_time(model, current):
    """Upper curve time at ``current``; None where the device does not trip"""
    t = model.clearing_time(current)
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
    t_down = _clearing_time(down.model, current)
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


def selectivity_limit(down, up, ik_max_a, ratio=1.0):
    """Selectivity of ``down`` with the upstream device ``up`` (``Device``).

    ``ik_max_a`` is the largest fault current after ``down`` and ``ratio``
    the upstream current over the downstream current (1 at one voltage).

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
        holds, name = _method(down, up, ratio, i_curve)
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


def _method(down, up, ratio, i_curve):
    """``(holds, name)`` of the method for the upstream device, or
    ``(None, None)`` when its data is missing"""
    d, u = down.sc, up.sc
    if up.fuse:
        # Energy: the downstream device clears before the fuse starts to melt
        prearc = u.i2t_prearc if u is not None else None
        if prearc and d is not None and d.has_i2t:
            def holds(current):
                value = d.i2t(current/1000)
                return value is not None and value*ratio**2 < prearc
            return holds, METHOD_ENERGY
        return None, None
    # Peak: the cut-off peak stays below the peak (sqrt 2 x Ii min) at which
    # the instantaneous release of the upstream breaker can act
    i_i = instantaneous_pickup(up)
    if i_i and d is not None and d.has_ipk and i_curve*ratio >= i_i*(1 - INSTANTANEOUS_MARGIN):
        threshold = math.sqrt(2)*i_i
        def holds(current):
            value = d.ipk(current/1000)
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

def _value(results, code):
    field = results.get(code) if results else None
    value = field.get('value') if isinstance(field, dict) else None
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value != value:
        return None
    return value


class ProtectionData:
    """Selectivity and let-through values of a network.

    ``node_results`` is ``{gnode: result fields}`` of the analysis. Values
    are worked out on first use; :meth:`write_results` adds them to the
    elements as results."""

    def __init__(self, network, node_results):
        self.network = network
        self.node_results = node_results or {}
        self.cache = dict()

    @classmethod
    def from_node_elements(cls, network):
        """Data from the node elements' results (rules check after an
        analysis)"""
        node_elements = getattr(network, 'node_elements', None) or {}
        node_results = {gnode: element.res_fields for (_k1, gnode), element in node_elements.items()
                        if element.res_fields}
        return cls(network, node_results)

    # Step 1: the nodes and devices of an element

    def _sides(self, ekey):
        """``(upstream gnodes, downstream gnodes)`` of an element"""
        if ekey not in self.cache:
            gnodes = set(self.network.element_nodes(ekey))
            if len(gnodes) <= 1:
                sides = (gnodes, gnodes)
            else:
                upstream = self.network.get_upstream_nodes(ekey) & gnodes
                sides = (upstream, gnodes - upstream)
            self.cache[ekey] = sides
        return self.cache[ekey]

    def _node_value(self, gnodes, code):
        values = [_value(self.node_results.get(gnode), code) for gnode in gnodes]
        values = [v for v in values if v is not None]
        return max(values) if values else None

    def _upstream_devices(self, ekey):
        """Nearest upstream devices that have a protection curve.

        A switch without a curve (isolator, contactor without relay) does
        not clear a fault, so the search goes on above it to the next
        device that does."""
        key = ('up', ekey)
        if key not in self.cache:
            found, seen = dict(), {ekey}
            pending = list(self.network.get_upstream_element(
                ekey, constants.PROTECTION_ELEMENT_CODES).items())
            while pending:
                up_key, up_element = pending.pop()
                if up_key in seen:
                    continue
                seen.add(up_key)
                if getattr(up_element, 'line_protection_model', None) is not None:
                    found[up_key] = up_element
                else:
                    pending.extend(self.network.get_upstream_element(
                        up_key, constants.PROTECTION_ELEMENT_CODES).items())
            self.cache[key] = found
        return self.cache[key]

    def _device(self, element):
        vn_kv = _value(element.res_fields, 'vn_kv')
        sc = device_sc_data(element, vn_kv)
        isc = element.fields.get('Isc', {}).get('value') or 0
        return Device(getattr(element, 'line_protection_model', None), sc,
                      element.code == 'element_fuse', isc*1000)

    def _transformer_factor(self, ekey):
        """L-G share of the HV side of the transformer above ``ekey`` (1 if
        none or not a two-winding transformer)"""
        found = self.network.get_upstream_element(ekey, constants.TRAFO_ELEMENT_CODES)
        factors = [getattr(t, 'earth_fault_factor', 1.0) for t in found.values()]
        return min(factors) if factors else 1.0

    # Step 2: selectivity

    def selectivity(self, ekey):
        """``SelectivityResult`` of a protection device with its nearest
        upstream device (the worst of several), or None"""
        key = ('sel', ekey)
        if not self.node_results:
            return None
        if key not in self.cache:
            self.cache[key] = self._selectivity(ekey)
        return self.cache[key]

    def _selectivity(self, ekey):
        element = self.network.base_elements[ekey]
        _up, down_nodes = self._sides(ekey)
        ik3 = self._node_value(down_nodes, 'ikss_ka_3ph_max')
        ik1 = self._node_value(down_nodes, 'ikss_ka_1ph_max')
        vn_down = _value(element.res_fields, 'vn_kv')
        if not ik3 and not ik1:
            return None
        down = self._device(element)
        results = []
        for up_key, up_element in sorted(self._upstream_devices(ekey).items()):
            up = self._device(up_element)
            vn_up = _value(up_element.res_fields, 'vn_kv')
            ratio = vn_down/vn_up if vn_down and vn_up else 1.0
            if abs(ratio - 1) < 1e-9:
                cases = [(max(ik3 or 0, ik1 or 0), 1.0)]
            else:
                # Across a transformer: the three phase fault by the voltage
                # ratio, the L-G fault also by the HV side share
                factor = self._transformer_factor(ekey)
                cases = [(ik3 or 0, ratio), (ik1 or 0, ratio*factor)]
            for ik, case_ratio in cases:
                if ik > 0:
                    result = selectivity_limit(down, up, ik*1000, case_ratio)
                    if result is not None:
                        result.upstream = up_key
                    results.append(result)
        return combine(results)

    # Step 3: let-through at the start of a line

    def let_through(self, ekey):
        """Let-through values of a line (dict) from its one upstream device,
        or None where the curves alone are used"""
        key = ('lt', ekey)
        # Without fault currents (no analysis) the curves alone are used
        if not self.node_results:
            return None
        if key not in self.cache:
            self.cache[key] = self._let_through(ekey)
        return self.cache[key]

    def _let_through(self, ekey):
        element = self.network.base_elements[ekey]
        if element.code not in constants.LINE_ELEMENT_CODES:
            return None
        # The same device as the line protection rule: the nearest one, even
        # a switch without curves (then no let-through)
        devices = list(self.network.get_upstream_element(
            ekey, constants.PROTECTION_ELEMENT_CODES).values())
        # With devices in parallel the share of each is not known: curves
        if len(devices) != 1:
            return None
        device = devices[0]
        up_nodes, _down = self._sides(ekey)
        vn_line = self._node_value(up_nodes, 'vn_kv')
        vn_device = _value(device.res_fields, 'vn_kv')
        # Let-through is not referred across a transformer
        if not vn_line or not vn_device or abs(vn_line/vn_device - 1) > 1e-9:
            return None
        sc = device_sc_data(device, vn_device)
        model = getattr(device, 'line_protection_model', None)
        if sc is None or not sc.has_i2t and not sc.has_ipk or model is None or model.polygon is None:
            return None
        ik3 = self._node_value(up_nodes, 'ikss_ka_3ph_max') or 0
        ik1 = self._node_value(up_nodes, 'ikss_ka_1ph_max') or 0
        ip3 = self._node_value(up_nodes, 'ipss_ka_3ph_max')
        parallel = element.fields.get('parallel', {}).get('value') or 1
        out = {'note': sc.note}

        # Phase conductors: the largest fault, cleared in under 0.1 s
        ik = max(ik3, ik1)
        t = _clearing_time(model, ik*1000) if ik > 0 else None
        # The curve check stays in force down to 0.1 s: up to the current at
        # which the clearing curve reaches 0.1 s
        currents = model.get_current(CURVE_TIME_LIMIT)
        if sc.has_i2t and t is not None and t < CURVE_TIME_LIMIT and sc.i2t(ik) is not None and currents:
            out['i2t_phase'] = sc.i2t(ik)
            out['i2t_3ph'] = sc.i2t(ik3) if ik3 > 0 else None
            out['i2t_1ph'] = sc.i2t(ik1) if ik1 > 0 else None
            rating = element.fields['phase_sc_current_rating']['value']*1000*parallel
            out['k2s2_phase'] = rating**2
            out['curve_i_max'] = max(currents)

        # Protective conductor: the largest L-G fault, cleared in under 0.1 s
        # by the curve the device uses for earth faults
        fault_model = device_model(device)
        t = _clearing_time(fault_model, ik1*1000) if ik1 > 0 and fault_model is not None else None
        if sc.has_i2t and t is not None and t < CURVE_TIME_LIMIT and sc.i2t(ik1) is not None:
            out['i2t_pe'] = sc.i2t(ik1)
            out['i2t_1ph'] = out['i2t_pe']
            rating = element.fields['cpe_sc_current_rating']['value']*1000*parallel
            out['k2s2_pe'] = rating**2

        # Bus trunking: cut-off peak, never above the prospective peak
        if element.code == 'element_line_bus' and sc.has_ipk and ik3 > 0:
            ipk = sc.ipk(ik3)
            if ipk is not None:
                out['ip_cut'] = min(ipk*1000, ip3*1000) if ip3 else ipk*1000
        return out if len(out) > 1 else None

    # Step 4: results

    def write_results(self):
        """Add the selectivity and let-through results to the elements"""
        for ekey, element in self.network.base_elements.items():
            if element.code in constants.PROTECTION_ELEMENT_CODES:
                result = self.selectivity(ekey)
                if result is not None:
                    method = result.method if not result.note else '%s, %s' % (result.method, result.note)
                    element.res_fields['sel_is_ka'] = get_field_dict(
                        'float', 'Is', 'kA', result.is_a/1000, decimal=2, tooltip=TOOLTIP_IS)
                    element.res_fields['sel_method'] = get_field_dict(
                        'str', 'Is from', '', method, tooltip=TOOLTIP_METHOD)
                    element.res_fields['sel_result'] = get_field_dict(
                        'str', 'Selectivity', '', result.result, tooltip=TOOLTIP_RESULT)
            elif element.code in constants.LINE_ELEMENT_CODES:
                values = self.let_through(ekey)
                if values is None:
                    continue
                res = element.res_fields
                bus = element.code == 'element_line_bus'
                if values.get('i2t_3ph') is not None:
                    res['i2t_lt_3ph'] = get_field_dict('float', 'I²t let-through 3ph', 'A²s', values['i2t_3ph'],
                                                       decimal=0, tooltip=TOOLTIP_I2T_3PH)
                if values.get('i2t_1ph') is not None:
                    res['i2t_lt_1ph'] = get_field_dict('float', 'I²t let-through L-G', 'A²s', values['i2t_1ph'],
                                                       decimal=0, tooltip=TOOLTIP_I2T_1PH)
                if values.get('k2s2_phase') is not None:
                    res['k2s2_ph'] = get_field_dict('float', 'Icw² t' if bus else 'k²S² phase', 'A²s',
                                                    values['k2s2_phase'], decimal=0,
                                                    tooltip=TOOLTIP_ICW2_PH if bus else TOOLTIP_K2S2_PH)
                if values.get('k2s2_pe') is not None:
                    res['k2s2_pe'] = get_field_dict('float', 'k²S² CPE', 'A²s', values['k2s2_pe'],
                                                    decimal=0, tooltip=TOOLTIP_K2S2_PE)
                if values.get('ip_cut') is not None:
                    res['ip_cut_ka'] = get_field_dict('float', 'Ip cut-off', 'kA', values['ip_cut']/1000,
                                                      decimal=2, tooltip=TOOLTIP_IP_CUT)
                if values.get('note'):
                    res['lt_note'] = get_field_dict('str', 'Let-through chart', '', values['note'],
                                                    tooltip=TOOLTIP_LT_NOTE)

    def view(self, ekey):
        return ProtectionView(self, ekey)


# Rule expressions (``p``)

class ProtectionView:
    """Let-through values of one element, read in rule expressions as ``p``.
    A value is None where the curves alone are used."""

    def __init__(self, data, ekey):
        self.data = data
        self.ekey = ekey

    def get(self, name):
        if self.data is None:
            return None
        values = self.data.let_through(self.ekey)
        return VIEW_VALUES[name](values) if values else None


VIEW_VALUES = {
    # Phase conductors: let-through at the largest fault, its limit, and the
    # current up to which the curve check stays in force
    'lt_i2t': lambda v: v.get('i2t_phase'),
    'lt_k2s2': lambda v: v.get('k2s2_phase') if v.get('i2t_phase') is not None else None,
    'lt_curve_i_max': lambda v: v.get('curve_i_max') if v.get('i2t_phase') is not None else None,
    # Protective conductor
    'lt_i2t_pe': lambda v: v.get('i2t_pe'),
    # Bus trunking cut-off peak (A)
    'ip_cut': lambda v: v.get('ip_cut'),
}


def protection_view_attribute(obj, name):
    """Attribute resolver of :class:`ProtectionView` for rule expressions"""
    if name in VIEW_VALUES:
        return obj.get(name)
    raise ExpressionError('Unknown protection value %r' % name)

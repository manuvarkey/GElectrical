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
- **Fault currents of each device** (addendum A2). Ik max is the largest
  fault at the device's terminals; Ik min the lowest fault in the zone it
  protects, for the earthing at each node. Selectivity uses Ik max, the
  disconnection time rules Ik min.

Every let-through value is limited to the prospective value of the fault
(addendum A1): I²t to Ik² × 0.01 s, the peak to kappa × sqrt 2 × Ik with
kappa of the short-circuit result at the node.

All currents are in A unless the name says kA. Values of two devices on
both sides of a transformer are referred to one voltage: a current by the
voltage ratio, I²t by its square, and an L-G fault also by the share of the
fault current the HV side carries (1/sqrt(3) for Dyn, see
:class:`protectionduty.FaultCurrent`).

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
from .earthing import LV_LIMIT_KV
from .protectionduty import (CLEARED, LINE_EARTH, LINE_LINE, NO_CURVE, NO_TRIP_TIME, FaultCurrent, carried_to,
                             clearing_time, device_model, fault_of, refer)
from .shortcircuitdata import NOTE_DERIVED_PREARC, device_sc_data
from .topology import CLEARING, LINE_CURVE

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
TOOLTIP_IK_MAX = ('Largest fault current at the terminals of this device: three phase or line to earth,'
                  ' maximum case.')
# Disconnection time of a line or load (ADR 0064): the time that rules P-01
# and P-02 compare with the disconnection time limit
TOOLTIP_DISC_TIME = ('Time the upstream protective device takes to clear the lowest earth fault in this circuit '
                     '(Ik min), compared with the disconnection time limit.')
TOOLTIP_DISC_TIME_FROM = 'Which fault current and which protective device give the disconnection time.'
TOOLTIP_IK_MIN = ('Lowest fault current in the circuit this device protects, down to its far ends or the next'
                  ' protection device: line to line or line to earth, whichever can occur with the earthing,'
                  ' minimum case.')

# Neutral earthing of a source that makes an MV system high impedance
# earthed (addendum A2): its L-G faults are left out of Ik min
HIGH_IMPEDANCE_NEUTRALS = (constants.NEUTRAL_IMPEDANCE, constants.NEUTRAL_ISOLATED)
# Earthing systems whose Ik min is the L-L fault alone
LL_ONLY_SYSTEMS = ('IT',)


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

    def _node_value(self, gnodes, code):
        values = [_value(self.node_results.get(gnode), code) for gnode in gnodes]
        values = [v for v in values if v is not None]
        return max(values) if values else None

    @property
    def topology(self):
        return self.network.topology

    @property
    def frequency_hz(self):
        earthing = getattr(self.network, 'earthing', None)
        return getattr(earthing, 'frequency_hz', None) or 50

    def _device(self, element):
        vn_kv = _value(element.res_fields, 'vn_kv')
        sc = device_sc_data(element, vn_kv, self.frequency_hz)
        isc = element.fields.get('Isc', {}).get('value') or 0
        return Device(getattr(element, 'line_protection_model', None), sc,
                      element.code == 'element_fuse', isc*1000)

    def earth_fault_at(self, ekey, device_key):
        """An L-G fault of a circuit as it flows at a device above it. Only
        its share in the phases and the curve it is cleared by are of use:
        the current is left at 0."""
        key = ('lg', ekey, device_key)
        if key not in self.cache:
            self.cache[key] = carried_to(self.topology, FaultCurrent(0, None),
                                         self.topology.fault_nodes(ekey), device_key)
        return self.cache[key]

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

    def _kappa(self, gnodes):
        """Peak factor kappa = ip / (sqrt 2 x I"k3) of the three phase
        maximum case at ``gnodes`` (the largest), or None"""
        values = []
        for gnode in gnodes:
            results = self.node_results.get(gnode)
            ip, ik = _value(results, 'ipss_ka_3ph_max'), _value(results, 'ikss_ka_3ph_max')
            if ip and ik:
                values.append(ip/(math.sqrt(2)*ik))
        return max(values) if values else None

    def _selectivity(self, ekey):
        element = self.network.base_elements[ekey]
        # Step 1: Ik max at the terminals of the device, as three phase and
        # L-G parts (they are referred differently across a transformer)
        terminals = set(self.network.element_nodes(ekey))
        ik3 = self._node_value(terminals, 'ikss_ka_3ph_max')
        ik1 = self._node_value(terminals, 'ikss_ka_1ph_max')
        kappa = self._kappa(terminals)
        vn_down = _value(element.res_fields, 'vn_kv')
        if not ik3 and not ik1:
            return None
        down = self._device(element)
        results = []
        for up_key, up_element in sorted(self.topology.devices_above(ekey, LINE_CURVE).items()):
            up = self._device(up_element)
            vn_up = _value(up_element.res_fields, 'vn_kv')
            ratio = refer(1, vn_down, vn_up) if vn_down and vn_up else 1.0
            share = self.earth_fault_at(ekey, up_key).share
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
        # The same device as the line protection rule: the nearest one that
        # clears a fault, even without a curve (then no let-through)
        devices = list(self.topology.devices_above(ekey, CLEARING).values())
        # With devices in parallel the share of each is not known: curves
        if len(devices) != 1:
            return None
        device = devices[0]
        up_nodes = self.topology.sides(ekey).source
        vn_line = self._node_value(up_nodes, 'vn_kv')
        vn_device = _value(device.res_fields, 'vn_kv')
        # Let-through is not referred across a transformer
        across = self.earth_fault_at(ekey, next(iter(self.topology.devices_above(ekey, CLEARING)))).transformed
        if across or not vn_line or not vn_device or abs(vn_line/vn_device - 1) > 1e-9:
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
        # (every let-through value limited to the prospective value)
        if sc.has_i2t and t is not None and t < CURVE_TIME_LIMIT and sc.i2t_limited(ik) is not None and currents:
            out['i2t_phase'] = sc.i2t_limited(ik)
            out['i2t_3ph'] = sc.i2t_limited(ik3) if ik3 > 0 else None
            out['i2t_1ph'] = sc.i2t_limited(ik1) if ik1 > 0 else None
            rating = element.fields['phase_sc_current_rating']['value']*1000*parallel
            out['k2s2_phase'] = rating**2
            out['curve_i_max'] = max(currents)

        # Protective conductor: the largest L-G fault, cleared in under 0.1 s
        # by the curve the device uses for earth faults
        fault_model = device_model(device)
        t = _clearing_time(fault_model, ik1*1000) if ik1 > 0 and fault_model is not None else None
        if sc.has_i2t and t is not None and t < CURVE_TIME_LIMIT and sc.i2t_limited(ik1) is not None:
            out['i2t_pe'] = sc.i2t_limited(ik1)
            out['i2t_1ph'] = out['i2t_pe']
            rating = element.fields['cpe_sc_current_rating']['value']*1000*parallel
            out['k2s2_pe'] = rating**2

        # Bus trunking: cut-off peak, never above the prospective peak (ip of
        # the node, which is kappa x sqrt 2 x Ik)
        if element.code == 'element_line_bus' and sc.has_ipk and ik3 > 0:
            ipk = sc.ipk_limited(ik3, self._kappa(up_nodes))
            if ipk is not None:
                out['ip_cut'] = min(ipk*1000, ip3*1000) if ip3 else ipk*1000
        return out if len(out) > 1 else None

    # Step 4: Ik max and Ik min of each protection device (addendum A2)

    def ik_max(self, ekey):
        """Ik max (kA) of a protection device: the largest three phase or L-G
        maximum fault at its terminals, or None"""
        terminals = set(self.network.element_nodes(ekey))
        values = [self._node_value(terminals, code) for code in ('ikss_ka_3ph_max', 'ikss_ka_1ph_max')]
        values = [v for v in values if v is not None]
        return max(values) if values else None

    def _zone_of(self):
        """``{gnode: frozenset of the nodes of its zone}``. The network is
        cut at every protection device with a trip curve and at every
        transformer; each connected part is the zone of the device above
        it."""
        if 'zones' not in self.cache:
            net = self.network
            cut = frozenset(ekey for ekey, element in net.base_elements.items()
                            if element.code in constants.PROTECTION_ELEMENT_CODES
                            and getattr(element, 'line_protection_model', None) is not None)
            zone_of = {node: zone for zone in self.topology.zones(cut_keys=cut) for node in zone}
            self.cache['zones'] = zone_of
        return self.cache['zones']

    def _three_wire_nodes(self):
        """Far-end nodes of cables with neither a protective conductor nor a
        neutral (3-wire feeders): no L-G fault there"""
        if 'three_wire' not in self.cache:
            nodes = set()
            for ekey, element in self.network.base_elements.items():
                fields = element.fields
                if (element.code == 'element_line_cable' and fields.get('cpe', {}).get('value') == 'None'
                        and not fields.get('neutral_xsec', {}).get('value')):
                    nodes |= self.topology.sides(ekey).load
            self.cache['three_wire'] = nodes
        return self.cache['three_wire']

    def _source_neutral(self, anchor):
        """Neutral earthing of the source winding of an earthing anchor"""
        net = self.network
        element = net.base_elements.get(anchor.ekey)
        if element is None:
            return None
        suffix = ''
        if element.code == 'element_transformer3w':
            gnodes = net.element_nodes(anchor.ekey)
            suffix = '_mv' if len(gnodes) == 3 and anchor.node == gnodes[1] else '_lv'
        return element.fields.get('neutral_earthing' + suffix, {}).get('value')

    def _ll_only(self, gnode):
        """True where only the L-L fault counts for Ik min: IT, a 3-wire
        feeder, or MV whose sources all have a high-impedance (impedance or
        isolated) neutral"""
        earthing = getattr(self.network, 'earthing', None)
        if earthing is not None and earthing.node_system.get(gnode) in LL_ONLY_SYSTEMS:
            return True
        if gnode in self._three_wire_nodes():
            return True
        vn_kv = _value(self.node_results.get(gnode), 'vn_kv')
        if earthing is not None and vn_kv and vn_kv > LV_LIMIT_KV and gnode in earthing.node_zone:
            anchors = earthing.zones[earthing.node_zone[gnode]]['anchors']
            neutrals = [self._source_neutral(anchor) for anchor in anchors]
            neutrals = [n for n in neutrals if n is not None]
            return bool(neutrals) and all(n in HIGH_IMPEDANCE_NEUTRALS for n in neutrals)
        return False

    def _line_fault_nodes(self):
        """``{gnode: kA}``: far nodes of lines whose return conductor is
        joined at the source end only, with the minimum fault onto that
        conductor (ADR 0046). It replaces the node's L-G fault there."""
        if 'line_faults' not in self.cache:
            earthing = getattr(self.network, 'earthing', None)
            found = dict()
            for ekey, (_i_max, i_min) in (getattr(earthing, 'line_faults', None) or {}).items():
                if ekey in self.network.base_elements and i_min is not None:
                    for gnode in self.topology.sides(ekey).load:
                        found[gnode] = min(i_min, found.get(gnode, i_min))
            self.cache['line_faults'] = found
        return self.cache['line_faults']

    def node_min_faults(self, gnode):
        """``{phases: kA}``: the lowest fault of each type that can occur at
        a node with its earthing: L-L, and L-G where an L-G fault counts (at
        the far end of a line with a return conductor joined at the source
        end only, the fault onto that conductor). A 0 is kept: an L-G fault
        with no return path is not cleared. A missing result (a node without
        a source) is left out."""
        results = self.node_results.get(gnode)
        values = {LINE_LINE: _value(results, 'ikss_ka_2ph_min')}
        if not self._ll_only(gnode):
            line_faults = self._line_fault_nodes()
            values[LINE_EARTH] = (line_faults[gnode] if gnode in line_faults
                                  else _value(results, 'ikss_ka_1ph_min'))
        return {phases: v for phases, v in values.items() if v is not None and v >= 0}

    def node_ik_min(self, gnode):
        """Lowest fault (kA) at a node (:meth:`node_min_faults`), or None"""
        return min(self.node_min_faults(gnode).values(), default=None)

    def ik_min(self, ekey):
        """Ik min (kA) of a protection device: the lowest fault in its zone,
        from its downstream terminals to the far ends or the next protection
        device. None without results."""
        key = ('ikmin', ekey)
        if key not in self.cache:
            zone_of = self._zone_of()
            down_nodes = self.topology.sides(ekey).load
            # A device fed from both sides (no downstream side found): the
            # zones on all its terminals
            nodes = set()
            for gnode in down_nodes or set(self.network.element_nodes(ekey)):
                nodes |= zone_of.get(gnode, {gnode})
            values = [self.node_ik_min(gnode) for gnode in nodes]
            values = [v for v in values if v is not None]
            self.cache[key] = min(values) if values else None
        return self.cache[key]

    def disconnection_faults(self, ekey):
        """``{device ekey: [FaultCurrent, ...]}``: the faults that each
        upstream device must clear in time for a line or load, as they flow
        at the device. {} without results or devices.

        * A device of the same circuit must clear its Ik min, the lowest
          fault in the zone it protects.
        * The zone of a device beyond a transformer does not reach the
          element. The faults at the element's own nodes are used: the lowest
          L-L and the lowest L-G fault, as the device sees a different share
          of each."""
        earthing = getattr(self.network, 'earthing', None)
        if not self.node_results:
            return {}
        # Step 1: the lowest faults at the element's own nodes
        element = self.network.base_elements[ekey]
        if element.code in constants.LINE_ELEMENT_CODES:
            nodes = self.topology.sides(ekey).load
        else:
            nodes = set(self.network.element_nodes(ekey))
        vn_kv = self._node_value(nodes, 'vn_kv')
        own = dict()
        for gnode in nodes:
            for phases, i_ka in self.node_min_faults(gnode).items():
                own[phases] = min(i_ka, own.get(phases, i_ka))
        # No fault result here (no source): the check cannot be made
        if not own:
            return {}
        # Fault onto a return conductor connected at the source end only
        onto_conductor = (getattr(earthing, 'line_faults', None) or {}).get(ekey)
        if onto_conductor is not None:
            own[LINE_EARTH] = min(onto_conductor[1], own.get(LINE_EARTH, onto_conductor[1]))
        # Step 2: the devices beyond a transformer
        results, same_circuit = dict(), []
        for dkey in self.topology.devices_above(ekey, CLEARING):
            seen = [carried_to(self.topology, fault_of(phases, i_ka, vn_kv), nodes, dkey)
                    for phases, i_ka in own.items()]
            vn_device = _value(self.network.base_elements[dkey].res_fields, 'vn_kv')
            other_voltage = not vn_device or not vn_kv or abs(vn_device/vn_kv - 1) >= 1e-6
            if other_voltage or any(fault.transformed for fault in seen):
                results[dkey] = seen
            else:
                same_circuit.append(dkey)
        # Step 3: the devices of the same circuit, all for the lowest Ik min
        if same_circuit:
            values = [self.ik_min(dkey) for dkey in same_circuit]
            if None in values:
                return {}
            if onto_conductor is not None:
                values.append(onto_conductor[1])
            for dkey in same_circuit:
                results[dkey] = [FaultCurrent(min(values), vn_kv)]
        return results

    def disconnection_time(self, ekey):
        """``(t_s or None, basis)`` of a line or load: how long its upstream
        devices take to clear the faults of the disconnection rules
        (:meth:`disconnection_faults`), or None where those rules do not
        apply (no results, IT second fault).

        All upstream devices must trip, so the slowest upper-curve time
        counts, as in the rules."""
        # Step 1: the faults, as the disconnection rules take them
        earthing = getattr(self.network, 'earthing', None)
        if not self.node_results or earthing is None:
            return None
        if 'second_fault' not in self.cache:
            self.cache['second_fault'] = earthing.second_fault_elements()
        if ekey in self.cache['second_fault']:
            return None
        devices = self.topology.devices_above(ekey, CLEARING)
        if not devices:
            return None, 'No protective device upstream'
        faults = self.disconnection_faults(ekey)
        i_ka = min((fault.i_ka for seen in faults.values() for fault in seen), default=None)
        if not i_ka:
            return None, 'No fault current found for the check'
        # Step 2: how long the devices take to clear them
        duty = clearing_time(devices, faults)
        fault = 'Ik min %.3f kA' % i_ka
        if duty.fault.transformed:
            # Beyond a transformer: say which fault decides, and what the
            # device sees of it
            device = next(device for device in devices.values() if device.fields['ref']['value'] == duty.ref)
            fault = '%s fault %.3f kA (%.3f kA at %s)' % ('L-G' if duty.fault.earth_fault else 'L-L', duty.fault.i_ka,
                                                          duty.fault.seen_by(device)/1000, duty.ref)
        if duty.outcome == CLEARED:
            return duty.t_s, '%s, cleared by %s' % (fault, duty.ref)
        if duty.outcome == NO_CURVE:
            return None, '%s: no tripping curve for %s' % (fault, duty.ref)
        return None, '%s: below the curve of %s, not disconnected' % (fault, duty.ref)

    def trip_check(self, ekey, device_key):
        """``(Ia, If)`` in A of the disconnection rules: the current that
        makes the device trip within the time limit of the element, and the
        fault it must clear. Of several faults the one closest to not being
        cleared. ``(None, None)`` where the check cannot be made."""
        limit = _value(self.network.base_elements[ekey].res_fields, 'disc_time_limit')
        device = self.network.base_elements[device_key]
        pairs = []
        for fault in self.disconnection_faults(ekey).get(device_key, ()):
            model = fault.curve_of(device)
            try:
                i_a = max(model.get_current(limit))
            except (AttributeError, TypeError, ValueError):
                return None, None
            pairs.append((i_a, fault.seen_by(device)))
        if not pairs:
            return None, None
        return max(pairs, key=lambda pair: pair[0]/pair[1] if pair[1] else math.inf)

    # Step 5: results

    def write_results(self):
        """Add the selectivity, fault current and let-through results to the
        elements"""
        for ekey, element in self.network.base_elements.items():
            if element.code in constants.PROTECTION_ELEMENT_CODES:
                ik_max, ik_min = self.ik_max(ekey), self.ik_min(ekey)
                if ik_max is not None:
                    element.res_fields['ik_max_ka'] = get_field_dict(
                        'float', 'Ik max', 'kA', ik_max, decimal=2, tooltip=TOOLTIP_IK_MAX)
                if ik_min is not None:
                    element.res_fields['ik_min_ka'] = get_field_dict(
                        'float', 'Ik min', 'kA', ik_min, decimal=2, tooltip=TOOLTIP_IK_MIN)
                result = self.selectivity(ekey)
                if result is not None:
                    method = result.method if not result.note else '%s, %s' % (result.method, result.note)
                    element.res_fields['sel_is_ka'] = get_field_dict(
                        'float', 'Is', 'kA', result.is_a/1000, decimal=2, tooltip=TOOLTIP_IS)
                    element.res_fields['sel_method'] = get_field_dict(
                        'str', 'Is from', '', method, tooltip=TOOLTIP_METHOD)
                    element.res_fields['sel_result'] = get_field_dict(
                        'str', 'Selectivity', '', result.result, tooltip=TOOLTIP_RESULT)
            if element.code in constants.LINE_ELEMENT_CODES + constants.LOAD_ELEMENT_CODES \
                    and 'disc_time_limit' in element.res_fields:
                result = self.disconnection_time(ekey)
                if result is not None:
                    t_s, basis = result
                    if t_s is not None:
                        element.res_fields['disc_time'] = get_field_dict(
                            'float', 'Disconnection time', 's', t_s, decimal=3, tooltip=TOOLTIP_DISC_TIME)
                    element.res_fields['disc_time_from'] = get_field_dict(
                        'str', 'Disconnection time from', '', basis, tooltip=TOOLTIP_DISC_TIME_FROM)
            if element.code in constants.LINE_ELEMENT_CODES:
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


class DeviceView:
    """What one device above an element sees of the element's faults, read in
    rule expressions as ``d`` (``clearing_device`` arguments)."""

    def __init__(self, data, ekey, device_key):
        self.data = data
        self.ekey = ekey
        self.device_key = device_key
        self.device = data.network.base_elements[device_key]

    def get(self, name):
        return DEVICE_VALUES[name](self)

    def second_fault(self):
        return self.data.network.earthing.second_fault_at(self.ekey, self.device_key)


DEVICE_VALUES = {
    # L-G fault: the curve that clears it, and the largest phase current at
    # the device as a part of the referred fault current (below 1 beyond a
    # transformer that passes no earth fault current)
    'lg_model': lambda v: v.data.earth_fault_at(v.ekey, v.device_key).curve_of(v.device),
    'lg_share': lambda v: v.data.earth_fault_at(v.ekey, v.device_key).share,
    # Disconnection rules: trip current at the time limit, and the fault (A)
    'trip_a': lambda v: v.data.trip_check(v.ekey, v.device_key)[0],
    'fault_a': lambda v: v.data.trip_check(v.ekey, v.device_key)[1],
    # IT second fault, as for L-G
    'second_fault_model': lambda v: v.second_fault().curve_of(v.device),
    'second_fault_share': lambda v: v.second_fault().share,
}


def device_view_attribute(obj, name):
    """Attribute resolver of :class:`DeviceView` for rule expressions"""
    if name in DEVICE_VALUES:
        return obj.get(name)
    raise ExpressionError('Unknown device value %r' % name)


def protection_view_attribute(obj, name):
    """Attribute resolver of :class:`ProtectionView` for rule expressions"""
    if name in VIEW_VALUES:
        return obj.get(name)
    raise ExpressionError('Unknown protection value %r' % name)

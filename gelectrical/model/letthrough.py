#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
# letthrough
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

"""Let-through of the device above a line (ADR 0059).

The energy (I²t) a current-limiting device lets through for the largest
fault at the start of a line is compared with what the conductors withstand
(k²S², or Icw² × 1 s for bus trunking), and the cut-off peak is used for the
bus trunking peak check. The values come from the maker's short-circuit data
(``model/shortcircuitdata.py``).

Every let-through value is limited to the prospective value of the fault
(addendum A1): I²t to Ik² × 0.01 s, the peak to kappa × sqrt 2 × Ik with
kappa of the short-circuit result at the node.

The device is the nearest one that clears a fault (``topology.CLEARING``), as
in the line protection rule, also a breaker or fuse whose trip curve is
missing (then no value is given). Selectivity looks for the nearest one *with*
a curve: the two are different on purpose (ADR 0065, F2).

The rules check reads the values as ``p`` in its rule expressions
(:class:`LetThroughView`).
"""

from ..core import constants
from ..core.expressions import ExpressionError
from .protectionduty import curve_clearing_time, device_model, earth_fault_at, largest, node_faults, result_value
from .shortcircuitdata import CURVE_TIME_LIMIT, device_sc_data
from .topology import CLEARING


class LetThrough:
    """Let-through values of the lines of a network.

    ``node_results`` is ``{gnode: result fields}`` of the analysis. Values
    are worked out on first use."""

    def __init__(self, network, node_results):
        self.network = network
        self.node_results = node_results
        self._values = dict()

    def values(self, ekey):
        """Let-through values of a line (dict) from its one upstream device,
        or None where the curves alone are used"""
        # Without fault currents (no analysis) the curves alone are used
        if not self.node_results:
            return None
        if ekey not in self._values:
            self._values[ekey] = self._work_out(ekey)
        return self._values[ekey]

    def _work_out(self, ekey):
        element = self.network.base_elements[ekey]
        if element.code not in constants.LINE_ELEMENT_CODES:
            return None
        # The same device as the line protection rule: the nearest one that
        # clears a fault, even without a curve (then no let-through)
        topology = self.network.topology
        devices = topology.devices_above(ekey, CLEARING)
        # With devices in parallel the share of each is not known: curves
        if len(devices) != 1:
            return None
        ((device_key, device),) = devices.items()
        up_nodes = node_faults(self.node_results, topology.sides(ekey).source)
        vn_line = largest(node.vn_kv for node in up_nodes)
        vn_device = result_value(device.res_fields, 'vn_kv')
        # Let-through is not referred across a transformer
        across = earth_fault_at(topology, ekey, device_key).transformed
        if across or not vn_line or not vn_device or abs(vn_line/vn_device - 1) > 1e-9:
            return None
        sc = device_sc_data(device, vn_device)
        model = getattr(device, 'line_protection_model', None)
        if sc is None or not sc.has_i2t and not sc.has_ipk or model is None or model.polygon is None:
            return None
        ik3 = largest(node.ik3_max for node in up_nodes) or 0
        ik1 = largest(node.ik1_max for node in up_nodes) or 0
        ip3 = largest(node.ip3_max for node in up_nodes)
        parallel = element.fields.get('parallel', {}).get('value') or 1
        out = {'note': sc.note}

        # Phase conductors: the largest fault, cleared in under 0.1 s
        ik = max(ik3, ik1)
        t = curve_clearing_time(model, ik*1000) if ik > 0 else None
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
        t = curve_clearing_time(fault_model, ik1*1000) if ik1 > 0 and fault_model is not None else None
        if sc.has_i2t and t is not None and t < CURVE_TIME_LIMIT and sc.i2t_limited(ik1) is not None:
            out['i2t_pe'] = sc.i2t_limited(ik1)
            out['i2t_1ph'] = out['i2t_pe']
            rating = element.fields['cpe_sc_current_rating']['value']*1000*parallel
            out['k2s2_pe'] = rating**2

        # Bus trunking: cut-off peak, never above the prospective peak (ip of
        # the node, which is kappa x sqrt 2 x Ik)
        if element.code == 'element_line_bus' and sc.has_ipk and ik3 > 0:
            ipk = sc.ipk_limited(ik3, largest(node.kappa for node in up_nodes))
            if ipk is not None:
                out['ip_cut'] = min(ipk*1000, ip3*1000) if ip3 else ipk*1000
        return out if len(out) > 1 else None

    def view(self, ekey):
        return LetThroughView(self, ekey)


# Rule expressions (``p``)

class LetThroughView:
    """Let-through values of one element, read in rule expressions as ``p``.
    A value is None where the curves alone are used."""

    def __init__(self, let_through, ekey):
        self.let_through = let_through
        self.ekey = ekey

    def get(self, name):
        values = self.let_through.values(self.ekey)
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


def let_through_view_attribute(obj, name):
    """Attribute resolver of :class:`LetThroughView` for rule expressions"""
    if name in VIEW_VALUES:
        return obj.get(name)
    raise ExpressionError('Unknown let-through value %r' % name)

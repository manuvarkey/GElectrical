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

"""What the device above a line lets through in a short circuit (ADR 0059).

A current-limiting device cuts the fault off so fast that only part of the
fault energy reaches the line. Two values describe this:

- the let-through energy (I²t), compared with the energy the conductors
  withstand (k²S², or Icw² × 1 s for bus trunking),
- the cut-off peak, the highest current that flows, compared with the peak
  current the bus trunking withstands.

Both are read from the maker's data (``model/shortcircuitdata.py``) for the
largest fault at the start of the line. A device cannot let through more than
the fault itself carries, so I²t is limited to Ik² × 0.01 s and the peak to
kappa × sqrt 2 × Ik (ADR 0059 addendum A1). kappa is the peak factor of the
fault at the node.

The let-through must come from the device that really clears the fault. This
is the nearest breaker or fuse, or contactor with a relay. An RCCB is passed over, as
it does not clear a short circuit (``topology.OVERCURRENT``). If its trip curve is missing, no value is given; the
value of a device further up would be wrong. Selectivity is different: it
compares two trip curves, so it looks for the nearest device that has one
(ADR 0065, F2).

The rules check reads the values as ``p`` in its rule expressions
(:class:`LetThroughView`).
"""

from ..core import constants
from ..core.equipment import OPEN_ZERO_SEQUENCE
from ..core.expressions import ExpressionError
from .protectionduty import (curve_clearing_time, device_model, earth_fault_at, largest, largest_fault, node_faults,
                             result_value)
from .shortcircuitdata import CURVE_TIME_LIMIT, device_sc_data, prospective_i2t
from .ruleinfo import MissingData
from .topology import CLEARING, OVERCURRENT


class LetThrough:
    """Let-through values of the lines of a network.

    ``node_results`` is ``{gnode: result fields}`` of the analysis and
    ``frequency_hz`` the grid frequency. Each value is calculated when it is
    first asked for, and then kept."""

    def __init__(self, network, node_results, frequency_hz):
        self.network = network
        self.node_results = node_results
        self.frequency_hz = frequency_hz
        self._values = dict()

    def values(self, ekey):
        """Let-through values of a line as a dict. None means that there is no
        let-through value to use, and the line is checked with the trip curve
        of the device alone.

        Currents are in A and energies in A²s:

        * ``i2t_phase``, ``k2s2_phase``: let-through energy for the largest
          fault, and what the phase conductors withstand
        * ``i2t_3ph``, ``i2t_1ph``: the same energy for the largest three
          phase and L-G fault, shown as results
        * ``curve_i_max``: up to this current the trip curve is still checked
        * ``i2t_pe``, ``k2s2_pe``: the same for the protective conductor
        * ``ip_cut``: cut-off peak, for bus trunking
        * ``note``: says if a chart for another voltage was used"""
        # No fault currents without an analysis
        if not self.node_results:
            return None
        if ekey not in self._values:
            self._values[ekey] = self._work_out(ekey)
        return self._values[ekey]

    def _work_out(self, ekey):
        element = self.network.base_elements[ekey]
        if element.code not in constants.LINE_ELEMENT_CODES:
            return None
        # Step 1: the device that clears a fault on this line. The line
        # protection rule uses the same one.
        topology = self.network.topology
        devices = topology.devices_above(ekey, OVERCURRENT)
        # With several devices in parallel it is not known how the fault
        # current divides between them, so no let-through can be read
        if len(devices) != 1:
            return None
        ((device_key, device),) = devices.items()
        up_nodes = node_faults(self.node_results, topology.sides(ekey).source, element)
        vn_line = largest(node.vn_kv for node in up_nodes)
        vn_device = result_value(device.res_fields, 'vn_kv')
        # The maker's data holds for a fault at the voltage of the device. It is
        # not used for a line on the other side of a transformer.
        across = earth_fault_at(topology, ekey, device_key).transformed
        if across or not vn_line or not vn_device or abs(vn_line/vn_device - 1) > 1e-9:
            return None
        sc = device_sc_data(device, vn_device, self.frequency_hz)
        model = getattr(device, 'line_protection_model', None)
        if sc is None or not sc.has_i2t and not sc.has_ipk or model is None or model.polygon is None:
            return None
        # Step 2: the largest fault currents (kA) at the start of the line
        ik3 = largest(node.between_max for node in up_nodes) or 0
        ik1 = largest(node.ik1_max for node in up_nodes) or 0
        ikn = largest(node.ikn_max for node in up_nodes) or 0
        ip3 = largest(node.ip3_max for node in up_nodes)
        parallel = element.fields.get('parallel', {}).get('value') or 1
        out = {'note': sc.note}

        # Step 3: the phase conductors. The let-through energy is used only if
        # the device clears the largest fault in less than 0.1 s.
        ik = largest_fault(up_nodes) or 0
        t = curve_clearing_time(model, ik*1000) if ik > 0 else None
        # Smaller faults take 0.1 s or longer to clear. The trip curve is still
        # checked for these, up to the current that is cleared in 0.1 s.
        currents = model.get_current(CURVE_TIME_LIMIT)
        if sc.has_i2t and t is not None and t < CURVE_TIME_LIMIT and sc.i2t_limited(ik) is not None and currents:
            out['i2t_phase'] = sc.i2t_limited(ik)
            out['i2t_3ph'] = sc.i2t_limited(ik3) if ik3 > 0 else None
            out['i2t_1ph'] = sc.i2t_limited(ik1) if ik1 > 0 else None
            # Shown where this fault decides
            out['i2t_ln'] = sc.i2t_limited(ikn) if 0 < ikn == ik > max(ik3, ik1) else None
            rating = element.fields['phase_sc_current_rating']['value']*1000*parallel
            out['k2s2_phase'] = rating**2
            out['curve_i_max'] = max(currents)

        # Step 4: the protective conductor, in the same way for the largest L-G
        # fault. The device clears it with its earth fault curve if it has one. Below an
        # RCCB this value is left out: the RCCB clears the fault, and L-05 takes its time.
        fault_model = device_model(device) if device_key in topology.devices_above(ekey, CLEARING) else None
        t = curve_clearing_time(fault_model, ik1*1000) if ik1 > 0 and fault_model is not None else None
        if sc.has_i2t and t is not None and t < CURVE_TIME_LIMIT and sc.i2t_limited(ik1) is not None:
            out['i2t_pe'] = sc.i2t_limited(ik1)
            out['i2t_1ph'] = out['i2t_pe']
            rating = element.fields['cpe_sc_current_rating']['value']*1000*parallel
            out['k2s2_pe'] = rating**2

        # Step 5: the cut-off peak for bus trunking. It cannot be higher than
        # the peak ip that the fault at the node would reach without the device.
        if element.code == 'element_line_bus' and sc.has_ipk and ik3 > 0:
            ipk = sc.ipk_limited(ik3, largest(node.kappa for node in up_nodes))
            if ipk is not None:
                out['ip_cut'] = min(ipk*1000, ip3*1000) if ip3 else ipk*1000
        return out if len(out) > 1 else None

    def energy(self, ekey, device_key, i_ka):
        """Let-through energy (A²s) of a device for the fault ``i_ka`` (kA) on a line it
        feeds. None where there is no value to use: no maker's data, the device is on the
        other side of a transformer or has another in parallel, or it takes 0.1 s or longer."""
        topology = self.network.topology
        device = self.network.base_elements[device_key]
        vn_line = largest(node.vn_kv for node in node_faults(self.node_results, topology.sides(ekey).source))
        vn_device = result_value(device.res_fields, 'vn_kv')
        model = getattr(device, 'line_protection_model', None)
        if len(topology.devices_above(ekey, OVERCURRENT)) != 1 or model is None or not vn_line or not vn_device \
                or abs(vn_line/vn_device - 1) > 1e-9 or earth_fault_at(topology, ekey, device_key).transformed:
            return None
        sc, t = device_sc_data(device, vn_device, self.frequency_hz), curve_clearing_time(model, i_ka*1000)
        return sc.i2t_limited(i_ka) if sc is not None and sc.has_i2t and t is not None and t < CURVE_TIME_LIMIT else None

    def missing_energy(self, ekey):
        """What is missing to show that a line withstands its largest fault, in
        plain words, or None if nothing is.

        The damage curve of a line ends at 0.01 s. A fault that carries more
        energy in that time than the line withstands lies beyond its end. Only
        the let-through energy of the device can show that the line is protected
        there (IEC 60364-4-43 434.5.2, ADR 0077)."""
        element = self.network.base_elements[ekey]
        topology = self.network.topology
        ik = largest_fault(node_faults(self.node_results, topology.sides(ekey).source, element)) or 0
        parallel = element.fields.get('parallel', {}).get('value') or 1
        withstand = (element.fields['phase_sc_current_rating']['value']*1000*parallel)**2
        if prospective_i2t(ik) <= withstand*(1 + 1e-9) or (self.values(ekey) or {}).get('i2t_phase') is not None:
            return None
        devices = topology.devices_above(ekey, OVERCURRENT)
        refs = ', '.join(sorted(device.fields['ref']['value'] for device in devices.values()))
        # Say why maker's data would not be used, where it would not
        if len(devices) > 1:
            return 'let-through energy (I²t) for the largest fault, as %s feed the line in parallel' % refs
        if any(earth_fault_at(topology, ekey, key).transformed for key in devices):
            return 'let-through energy (I²t) for the largest fault, as %s is on the other side of a transformer' % refs
        return 'let-through energy (I²t) of %s for the largest fault' % refs

    def missing_rating(self, ekey, protective=False):
        """The short-time current rating (1 s) that a line lacks, in plain words, or None.
        Many lines of the library have none (backlog C122). ``protective`` asks for the
        protective conductor. Only a generic line has this rating as an input: 0 of
        another line, or of one without an earth return, means that it has no such conductor."""
        element = self.network.base_elements[ekey]
        ref = element.fields['ref']['value']
        if not protective:
            return None if element.fields['phase_sc_current_rating']['value'] else 'short-time current rating of %s' % ref
        if (element.fields['cpe_sc_current_rating']['value'] or element.code != 'element_line'
                or element.fields['r0g_ohm_per_km']['value'] >= OPEN_ZERO_SEQUENCE):
            return None
        return 'short-time current rating of the protective conductor of %s' % ref

    def view(self, ekey):
        """The values of one element as the rules read them (``p``)"""
        return LetThroughView(self, ekey)


# Rule expressions (``p``)

class LetThroughView:
    """Let-through values of one element, read in rule expressions as ``p``.
    A value is None where there is no let-through value to use and the rule
    checks the trip curve alone."""

    def __init__(self, let_through, ekey):
        self.let_through = let_through
        self.ekey = ekey

    def get(self, name):
        if name in KNOWN:
            reason = KNOWN[name](self.let_through, self.ekey)
            if reason is not None:
                raise MissingData(reason)
            return True
        values = self.let_through.values(self.ekey)
        return VIEW_VALUES[name](values) if values else None


# True, or MissingData with the reason
KNOWN = {
    # Only a let-through value can show that the phase conductors withstand the largest
    # fault, and there is none (ADR 0077)
    'lt_known': LetThrough.missing_energy,
    # The line has no short-time current rating (ADR 0092)
    'sc_rating_known': LetThrough.missing_rating,
    'pe_rating_known': lambda let_through, ekey: let_through.missing_rating(ekey, protective=True),
}
VIEW_VALUES = {
    # Phase conductors: let-through energy at the largest fault, the energy they
    # withstand, and the current up to which the trip curve is still checked
    'lt_i2t': lambda v: v.get('i2t_phase'),
    'lt_k2s2': lambda v: v.get('k2s2_phase') if v.get('i2t_phase') is not None else None,
    'lt_curve_i_max': lambda v: v.get('curve_i_max') if v.get('i2t_phase') is not None else None,
    # Protective conductor: let-through energy at the largest L-G fault
    'lt_i2t_pe': lambda v: v.get('i2t_pe'),
    # Cut-off peak for bus trunking (A)
    'ip_cut': lambda v: v.get('ip_cut'),
}


def let_through_view_attribute(obj, name):
    """Attribute resolver of :class:`LetThroughView` for rule expressions"""
    if name in VIEW_VALUES or name in KNOWN:
        return obj.get(name)
    raise ExpressionError('Unknown let-through value %r' % name)

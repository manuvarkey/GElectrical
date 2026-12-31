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
largest fault at the start of the line. The data holds only if the device clears
this fault within half a cycle (:func:`protectionduty.limits_current`). A slower
device does not limit the current, and its trip curve describes it. A device cannot
let through more than the fault itself carries in half a cycle, its DC part included, so
I²t is limited to that (``prospective_i2t``) and the peak to kappa × sqrt 2 × Ik (ADR 0059 addendum A1). kappa is the peak factor of the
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
from .faultheating import FaultHeating, amperes, seconds, too_hot
from .protectionduty import (across_transformer, earth_fault_at, largest, largest_fault, limits_current,
                             limits_current_from, node_faults, result_value)
from .shortcircuitdata import device_sc_data, prospective_i2t
from .ruleinfo import MissingData, TooHotWithDC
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
        # Step 1: the device that clears a fault on this line, and its maker's data. The line
        # protection rule uses the same device.
        topology = self.network.topology
        device_key = min(topology.devices_above(ekey, OVERCURRENT), default=None)
        found = self._makers_data(ekey, device_key)
        if found is None:
            return None
        sc, model = found
        # Step 2: the largest fault currents (kA) at the start of the line
        up_nodes = node_faults(self.node_results, topology.sides(ekey).source, element)
        ik = largest_fault(up_nodes) or 0
        ik3 = largest(node.between_max for node in up_nodes) or 0
        ik1 = largest(node.ik1_max for node in up_nodes) or 0
        ikn = largest(node.ikn_max for node in up_nodes) or 0
        ip3 = largest(node.ip3_max for node in up_nodes)
        parallel = element.fields.get('parallel', {}).get('value') or 1
        out = {'note': sc.note}

        # Step 3: the phase conductors. The trip curve is still checked for smaller faults that
        # take longer than half a cycle to clear.
        kappa = self._kappa(ekey)
        energy = _limited_energy(sc, model, ik, kappa)
        if energy is not None:
            out['i2t_phase'] = energy
            out['i2t_3ph'] = _limited_energy(sc, model, ik3, kappa)
            out['i2t_1ph'] = _limited_energy(sc, model, ik1, kappa)
            # Shown where this fault decides
            out['i2t_ln'] = _limited_energy(sc, model, ikn, kappa) if ikn == ik > max(ik3, ik1) else None
            rating = element.fields['phase_sc_current_rating']['value']*1000*parallel
            out['k2s2_phase'] = rating**2
            out['curve_i_max'] = limits_current_from(model)

        # Step 4: the protective conductor, in the same way for the largest L-G fault. The
        # maker's data is for a trip of the line curve. If only the earth fault release is that
        # fast, L-05 takes its time instead. Below an RCCB this value is left out as well: the
        # RCCB clears the fault, and L-05 takes its time.
        clears = device_key in topology.devices_above(ekey, CLEARING)
        energy = _limited_energy(sc, model, ik1, kappa) if clears else None
        if energy is not None:
            out['i2t_pe'] = out['i2t_1ph'] = energy
            rating = element.fields['cpe_sc_current_rating']['value']*1000*parallel
            out['k2s2_pe'] = rating**2

        # Step 5: the cut-off peak for bus trunking. It cannot be higher than
        # the peak ip that the fault at the node would reach without the device.
        if element.code == 'element_line_bus' and sc.has_ipk and ik3 > 0 and limits_current(model, ik3*1000):
            ipk = sc.ipk_limited(ik3, largest(node.kappa for node in up_nodes))
            if ipk is not None:
                out['ip_cut'] = min(ipk*1000, ip3*1000) if ip3 else ipk*1000
        return out if len(out) > 1 else None

    def _makers_data(self, ekey, device_key):
        """``(maker's data, trip curve)`` of the device that clears the faults on a line, or None if
        they cannot be used: the device is on the other side of a transformer, as the data holds for a
        fault at its own voltage, or has another in parallel, as the current then divides in a way that
        is not known"""
        topology = self.network.topology
        if len(topology.devices_above(ekey, OVERCURRENT)) != 1:
            return None
        vn_line = largest(node.vn_kv for node in node_faults(self.node_results, topology.sides(ekey).source))
        if across_transformer(topology, topology.fault_nodes(ekey), vn_line, device_key):
            return None
        device = self.network.base_elements[device_key]
        sc = device_sc_data(device, result_value(device.res_fields, 'vn_kv'), self.frequency_hz)
        model = getattr(device, 'line_protection_model', None)
        if sc is None or not sc.has_i2t and not sc.has_ipk or model is None or model.polygon is None:
            return None
        return sc, model

    def energy(self, ekey, device_key, i_ka):
        """Let-through energy (A²s) of a device for the fault ``i_ka`` (kA) on a line it feeds.
        None where there is no value to use (:meth:`_makers_data`), or the device does not limit this current"""
        found = self._makers_data(ekey, device_key)
        return None if found is None else _limited_energy(*found, i_ka, self._kappa(ekey))

    def heating(self, ekey, virtual_times=False):
        """The :class:`faultheating.FaultHeating` of the faults on a line, for a device that does not
        limit the current. ``virtual_times``: see :func:`protectionduty.has_virtual_times`"""
        return FaultHeating(self._kappa(ekey), self.frequency_hz, virtual_times)

    def _kappa(self, ekey):
        """Peak factor of the faults on a line, or None: the larger one of its two ends (:mod:`faultheating`)"""
        sides = self.network.topology.sides(ekey)
        element = self.network.base_elements[ekey]
        nodes = node_faults(self.node_results, set(sides.source) | set(sides.load), element)
        return largest(node.kappa for node in nodes)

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
        if prospective_i2t(ik, 1, 50) <= withstand*(1 + 1e-9) or (self.values(ekey) or {}).get('i2t_phase') is not None:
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


def _limited_energy(sc, model, i_ka, kappa):
    """Let-through energy (A²s) of a device for the fault ``i_ka`` (kA) of the peak factor
    ``kappa``, or None if that is not known. None if the device does not limit
    this current, as the maker's data does not hold then, or without a value in the data"""
    return sc.i2t_limited(i_ka, kappa) if i_ka > 0 and sc.has_i2t and limits_current(model, i_ka*1000) else None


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

    def pe_withstands(self, releases, i_device, i_a, rating_a):
        """True if the protective conductor, with a short-time current rating (1 s) of ``rating_a`` (A),
        withstands an earth fault of ``i_a`` (A) until it is cleared. ``i_device`` is the current
        at the device, and ``releases`` those of the device that clear the fault.

        Raises :class:`ruleinfo.TooHotWithDC` where only the DC part makes it too hot."""
        clearing_s = max(releases.get_time(i_device))
        if not rating_a/clearing_s**0.5 > i_a:
            return False
        if not i_a:
            return True         # no current, no heat
        heating, withstand_s = self.let_through.heating(self.ekey, releases.virtual_times), (rating_a/i_a)**2
        if heating.dc_decides(clearing_s, withstand_s):
            cleared = 'An earth fault of %s takes up to %s to clear' % (amperes(i_a), seconds(clearing_s))
            raise TooHotWithDC(too_hot(cleared, clearing_s, heating.time(clearing_s), withstand_s,
                                       'protective conductor', 'withstands'))
        return True


# True, or MissingData with the reason
KNOWN = {
    # The protective conductor has no short-time current rating (ADR 0092)
    'pe_rating_known': lambda let_through, ekey: let_through.missing_rating(ekey, protective=True),
}
VIEW_VALUES = {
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

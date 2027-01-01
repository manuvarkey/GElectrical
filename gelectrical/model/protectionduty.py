#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
# protectionduty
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

"""What a protective device does at a fault (ADR 0065)

One place for the questions that the rules check, the earthing model and
the selectivity ask about the devices that clear a fault:

* the fault current as the device sees it, at its own voltage and on its
  side of the transformers between (:class:`FaultCurrent`,
  :func:`carried_to`, :func:`refer`),
* the fault currents worked out at a node (:class:`NodeFaults`),
* which releases of a device act on it, and that the first of them to trip
  clears it (:meth:`FaultCurrent.curve_of`, :class:`Releases`, ADR 0097),
* how long the devices take to clear it (:func:`clearing_time`),
* the current that makes a device trip in a given time
  (:func:`operating_current`).

Which devices lie above a circuit is answered by :mod:`topology`.
"""

import math
from dataclasses import dataclass, replace
from typing import Optional

from ..core import constants
from .ruleinfo import MissingData, NoCurve
from .shortcircuitdata import HALF_CYCLE

# Residual current devices (circuit breaker subtypes)
RCD_SUBTYPES = ('RCCB', 'RCBO')
# A device that does not trip within this time (s) is taken as not tripping
NO_TRIP_TIME = 1e5

# Currents in the three phases for each type of fault, as parts of the fault
# current
LINE_EARTH = (1, 0, 0)
LINE_LINE = (1, -1, 0)
# Between phase and neutral: one phase as well, but no current flows to earth
LINE_NEUTRAL = 'L-N'

# Outcomes of a clearing time
CLEARED = 'cleared'
NO_CURVE = 'no curve'          # a device has no tripping curve
BELOW_CURVE = 'below curve'    # the current does not make a device trip


# Devices

def is_rcd(element):
    """True for a residual current device (RCCB or RCBO breaker)"""
    return element.code == 'element_circuitbreaker' and element.fields['subtype']['value'] in RCD_SUBTYPES


def has_virtual_times(device):
    """True if the short times of the trip curve are virtual times, I²t / I² (IEC 60050-441-18-37).
    This is so for a fuse, which melts by the heat of the current. The heat of its DC part is
    then in the time already. The curve of a breaker gives the time for the symmetrical current."""
    return device.code == 'element_fuse'


def only_earth_faults(device):
    """True for an RCCB: it trips on earth fault current and has no overcurrent
    protection"""
    return device.code == 'element_circuitbreaker' and device.fields['subtype']['value'] == 'RCCB'


class Releases:
    """The releases of a device that act on a fault. The first one to trip clears it (ADR 0097).

    ``models`` are their trip curves. The object answers like one trip curve
    (:class:`protection.ProtectionModel`). The trip time of a release lies between its lower
    and upper curve. The device is sure to have tripped when the first release is, so the
    longest time is the smallest of the longest times. The other limits follow in the same way.
    ``virtual_times``: see :func:`has_virtual_times`."""

    def __init__(self, models, virtual_times=False):
        self.models = tuple(models)
        self.virtual_times = virtual_times

    def get_time(self, i_a):
        """``(shortest, longest)``: the time (s) in which the device trips at ``i_a`` (A)"""
        return _first_of(model.get_time(i_a) for model in self.models)

    def get_current(self, t_s):
        """``(lowest, highest)``: the current (A) from which the device can trip, and from which it
        is sure to trip, within ``t_s`` (s)"""
        return _first_of(model.get_current(t_s) for model in self.models)

    def clearing_time(self, i_a):
        """The longest time (s) to clear ``i_a`` (A), 1e6 if the device does not trip"""
        return max(self.get_time(i_a), default=None)

    def sure_trip_current(self):
        """The lowest current (A) at which one of the releases is sure to trip, or None"""
        return min((i_a for i_a in map(sure_trip_current, self.models) if i_a is not None), default=None)


def _first_of(limits):
    """The smaller of the lower and of the upper limits of several releases. Empty if none has any"""
    limits = [values for values in limits if values]
    return (min(map(min, limits)), min(map(max, limits))) if limits else ()


def releases(device):
    """The trip curves of a device: the line curve and the earth fault release. A release that
    is switched off is not there (``Switch.release``)."""
    models = (getattr(device, code, None) for code in ('line_protection_model', 'ground_protection_model'))
    return [model for model in models if model is not None]


def only_switches(device):
    """True for a contactor without a trip curve (no overload relay). It only
    switches the circuit. The device above it must clear the faults."""
    return device.code == 'element_contactor' and not has_curve(device)


# A trip curve that cannot be worked out (Switch.curve_faults) is not used, but the device still
# trips. So no check may go past it to the next device: the result is not known.

def curve_unknown(device):
    """True if a trip curve of the device cannot be worked out"""
    return any(device.curve_faults.values())


def has_curve(device):
    """True if the device has a trip curve, also one that cannot be worked out"""
    return bool(releases(device)) or curve_unknown(device)


def has_line_curve(device):
    """The same for a line protection curve. An RCCB has none."""
    return device.line_protection_model is not None or (curve_unknown(device) and not only_earth_faults(device))


def missing_curve(device):
    """What is missing where the trip curve of the device cannot be worked out, in plain words"""
    return 'trip curve of %s, as the stored curve has an error' % device.fields['ref']['value']


def no_curve(device, fails=NoCurve):
    """The error to raise where a check needs the trip curve of a device and there is none:
    ``fails``, which fails the rule, or :class:`ruleinfo.MissingData` if there is one that cannot
    be worked out"""
    if curve_unknown(device):
        return MissingData(missing_curve(device))
    return fails('%s has no trip curve' % device.fields['ref']['value'])


# Currents at different voltages

def refer(current, from_kv, to_kv):
    """Convert ``current`` at the voltage ``from_kv`` to the current that flows
    at the voltage ``to_kv``, on the other side of the transformers. The power
    is the same on both sides, so the current is smaller at the higher
    voltage."""
    return current*(from_kv/to_kv)


def device_scale(device, vn_kv):
    """Factor that converts a current at the fault node voltage ``vn_kv`` to
    the device's own voltage (1 if either voltage is unknown)"""
    device_vn = device.res_fields.get('vn_kv', {}).get('value')
    return refer(1, vn_kv, device_vn) if vn_kv and device_vn else 1


@dataclass(frozen=True)
class FaultCurrent:
    """A fault current, the voltage it flows at, and how it divides between the
    three phases.

    ``phases`` gives the current in each phase as a part of the fault current:
    (1, 0, 0) for an L-G fault. On the other side of a transformer it divides
    differently. For an L-G fault behind a Dyn transformer, two HV lines carry
    1/sqrt(3) each and no current flows to earth there (:meth:`through`)."""
    i_ka: float
    vn_kv: Optional[float]     # None: taken as the voltage of the device
    phases: tuple = LINE_EARTH
    transformed: bool = False  # seen from beyond a transformer
    earth_fault: bool = True   # current to earth, else L-L or L-N (kept beyond a transformer)
    to_neutral: bool = False   # L-N
    ratio: float = 1           # part of ``phases`` that comes from single-phase transformers
    returns_by_neutral: bool = False  # the current of one phase comes back on the neutral

    def through(self, transformer):
        """The same fault as it is seen on the HV side of a transformer.

        There is no vector group data for a three-winding transformer. The
        division between the phases is then left as it is."""
        if not hasattr(transformer, 'hv_phase_currents'):
            return self
        return replace(self, phases=transformer.hv_phase_currents(self.phases), transformed=True,
                       returns_by_neutral=False)

    def through_single_phase(self, phases):
        """The same fault as it is seen on the primary side of a single-phase transformer
        (:attr:`TwoWireCircuit.primary_currents`). All faults behind it are between the ends
        of its one winding, so they differ in size only. On the primary side the current
        flows between two phases, or in one phase and the neutral. None flows to earth."""
        share = max(abs(i) for i in phases)
        return replace(self, phases=tuple(self.share*i for i in phases), transformed=True, ratio=self.ratio*share,
                       returns_by_neutral=abs(sum(phases)) > 1e-9)

    @property
    def kind(self):
        """The type of fault in words"""
        return 'L-N' if self.to_neutral else 'L-G' if self.earth_fault else 'L-L'

    @property
    def share(self):
        """The current in the most loaded phase, as a part of the fault
        current"""
        return max(abs(i) for i in self.phases)

    @property
    def has_residual(self):
        """True if the phase currents do not add up to 0. Only then does an earth
        fault release detect the fault."""
        return not self.returns_by_neutral and abs(sum(self.phases)) > 1e-9

    @property
    def trips_earth_release(self):
        """True if an earth fault release or RCD detects the fault. The current of a fault
        between live conductors (L-L or L-N) comes back through the device, so it detects
        nothing. Behind a transformer the current that flows to earth on the HV side decides."""
        return self.has_residual if self.transformed else self.earth_fault

    def curve_of(self, device):
        """The :class:`Releases` with which the device clears this fault, or None if it has none:
        the line curve, and for a fault that it detects also the earth fault release.

        Both see the same current. An earth fault release sees the sum of the phase currents,
        and where that is not 0 the fault current flows in one phase."""
        acting = releases(device)
        if not self.trips_earth_release:
            acting = [model for model in acting if model is not getattr(device, 'ground_protection_model', None)]
        return Releases(acting, has_virtual_times(device)) if acting else None

    def seen_by(self, device):
        """The current (A) in the most loaded phase at the device, converted to
        the voltage of the device"""
        return self.i_ka*1000*device_scale(device, self.vn_kv)*self.share


def fault_of(phases, i_ka, vn_kv):
    """Make a :class:`FaultCurrent`. ``phases`` is the type of fault:
    :data:`LINE_EARTH`, :data:`LINE_LINE` or :data:`LINE_NEUTRAL`."""
    if phases == LINE_NEUTRAL:
        return FaultCurrent(i_ka, vn_kv, LINE_EARTH, earth_fault=False, to_neutral=True)
    return FaultCurrent(i_ka, vn_kv, phases, earth_fault=phases == LINE_EARTH)


# Fault currents at a node

def result_value(results, code):
    """Number of a result (``results`` is ``{code: field}``), or None where
    it is missing or not a number"""
    field = results.get(code) if results else None
    value = field.get('value') if isinstance(field, dict) else None
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value != value:
        return None
    return value


def largest(values):
    """The largest of the values that are known, or None"""
    return max((value for value in values if value is not None), default=None)


class NodeFaults:
    """The voltage and the fault currents (kA) of one node, by name.

    The values are read from the results of the node, so the checks use the same
    values that the user sees. A value is None if there is no result, for
    example at a node without a source.

    The number in a name says how many phases are in the fault: ``ik3`` is three
    phase, ``ik2`` line to line and ``ik1`` line to earth. ``ikn`` is between phase
    and neutral.

    ``phases`` are those of the circuit the fault is on: by default the phases of
    the node. A device at a three phase board can feed a circuit of one phase."""

    def __init__(self, results, phases=None):
        self._results = results
        self.phases = phases or ((results or {}).get('circuit_phases') or {}).get('value') or constants.PHASES_ABC

    def _value(code):
        return property(lambda self: result_value(self._results, code))

    vn_kv = _value('vn_kv')
    ik3_max = _value('ikss_ka_3ph_max')
    ik3_min = _value('ikss_ka_3ph_min')
    ik2_min = _value('ikss_ka_2ph_min')
    ik1_max = _value('ikss_ka_1ph_max')
    ik1_min = _value('ikss_ka_1ph_min')
    ikn_max = _value('ikss_ka_ln_max')
    ikn_min = _value('ikss_ka_ln_min')
    ip3_max = _value('ipss_ka_3ph_max')
    del _value

    # The largest fault that can occur on the circuit (ADR 0086 D3)

    @property
    def to_neutral(self):
        """True on a circuit of one phase and neutral, or of two wires"""
        return self.phases in ('A', 'B', 'C', constants.PHASES_TWO_WIRE)

    @property
    def between_max(self):
        """The largest fault between phases: Ik3 with three phases, Ik2 (its
        sqrt(3)/2 part, as Z2 = Z1) with two, None with one"""
        if self.to_neutral or self.ik3_max is None:
            return None
        return self.ik3_max if self.phases == constants.PHASES_ABC else math.sqrt(3)/2*self.ik3_max

    @property
    def single_max(self):
        """The largest fault of one phase, to earth or to the neutral. A circuit of
        two phases has no neutral."""
        return largest((self.ik1_max, None if '-' in self.phases else self.ikn_max))

    @property
    def neutral_unknown(self):
        """True if a fault between phase and neutral can occur here but has no value:
        the neutral of a line is not known, or a circuit of phase and neutral has none"""
        if self.to_neutral and self.phases != constants.PHASES_TWO_WIRE:
            return self.ik3_max is not None and self.ikn_max is None
        return '-' not in self.phases and bool((self._results or {}).get('ln_fault_path'))

    @property
    def ik_max(self):
        """The largest fault current of all types that can occur on the circuit. None
        without results, or where the fault between phase and neutral is not known"""
        return None if self.neutral_unknown else largest((self.between_max, self.single_max))

    @property
    def kappa(self):
        """Peak factor kappa = ip / (sqrt 2 x I"k3) for the largest three phase
        fault"""
        ip, ik = self.ip3_max, self.ik3_max
        return ip/(math.sqrt(2)*ik) if ip and ik else None


def node_faults(node_results, gnodes, element=None):
    """:class:`NodeFaults` of each of the nodes ``gnodes``, from
    ``node_results`` (``{gnode: result fields}``). With ``element`` they are for the
    circuit of that device or line, which can have fewer phases than the node."""
    phases = (element.res_fields.get('circuit_phases') or {}).get('value') if element is not None else None
    return [NodeFaults(node_results.get(gnode), phases) for gnode in gnodes]


def largest_fault(nodes):
    """The largest fault current (kA) at ``nodes`` (:class:`NodeFaults`), or None if
    one of them is not known"""
    return None if any(node.neutral_unknown for node in nodes) else largest(node.ik_max for node in nodes)


def carried_to(topology, fault, gnodes, device_key):
    """The fault ``fault`` at the nodes ``gnodes``, as the device sees it
    through the transformers between them.

    If there are several paths to the device, the one that gives the smallest
    current is used. The device takes longest to clear that one."""
    ways = set()
    for gnode in gnodes:
        ways |= topology.transformers_between(gnode, device_key)
    seen = []
    for way in sorted(ways):
        current = fault
        for key in way:
            circuit = topology.network.two_wire.circuits.get(key)
            current = (current.through(topology.network.base_elements[key]) if circuit is None else
                       current.through_single_phase(circuit.primary_currents))
        seen.append(current)
    return min(seen, key=lambda current: current.share) if seen else fault


def earth_fault_at(topology, ekey, device_key):
    """How an L-G fault in the circuit ``ekey`` is seen by a device above it.

    Use this only to find how the fault current divides between the phases at
    the device (``share``) and which trip curve clears it (``curve_of``). The
    size of the current is not known here, so it is set to 0."""
    return carried_to(topology, FaultCurrent(0, None), topology.fault_nodes(ekey), device_key)


def across_transformer(topology, gnodes, vn_kv, device_key):
    """True if a transformer lies between the nodes ``gnodes``, at the voltage ``vn_kv``, and a
    device above them. True as well where one of the voltages is not known."""
    vn_device = result_value(topology.network.base_elements[device_key].res_fields, 'vn_kv')
    if not vn_device or not vn_kv or not math.isclose(vn_device, vn_kv, rel_tol=1e-6):
        return True
    return carried_to(topology, FaultCurrent(0, vn_kv), gnodes, device_key).transformed


# Clearing and operating

def curve_clearing_time(model, current):
    """The longest time (s) a device takes to clear ``current`` (A), read from
    the upper trip curve of its protection model. None if it does not trip."""
    t = model.clearing_time(current)
    return None if t is None or t >= NO_TRIP_TIME else t


# Whether a device limits the current (ADR 0059 B1). All code that asks if the maker's let-through
# data holds asks it here. A curve that ends at half a cycle can be a little above it by rounding.
_HALF_CYCLE_END = HALF_CYCLE*(1 + 1e-6)


def limits_current(model, current):
    """True if a device clears ``current`` (A) within half a cycle, by the longest time of its
    trip curve. Only then does it limit the current, and its let-through data holds."""
    t = curve_clearing_time(model, current)
    return t is not None and within_half_cycle(t)


def within_half_cycle(t_s):
    """True if the time ``t_s`` (s) is not longer than half a cycle"""
    return t_s <= _HALF_CYCLE_END


def limits_current_from(model):
    """The current (A) from which :func:`limits_current` is true, up to the end of the upper trip
    curve. None if the curve does not come down to half a cycle."""
    coords = list(model.linestring_upper.coords)
    if coords[-1][1] > _HALF_CYCLE_END:
        return None
    # The last point with a longer time. The curve comes down to half a cycle after it
    slow = [k for k, (_i, t_s) in enumerate(coords) if t_s > _HALF_CYCLE_END]
    if not slow:
        return coords[0][0]
    (i_1, t_1), (i_2, t_2) = coords[slow[-1]], coords[slow[-1] + 1]
    # Straight between two points on a logarithmic chart
    return i_1*(i_2/i_1)**(math.log(t_1/_HALF_CYCLE_END)/math.log(t_1/t_2))


def sure_trip_current(model):
    """I2 (A): the lowest current at which the device is sure to trip, the start of the
    upper trip curve of its protection model. For a device with overload protection this is the
    conventional tripping current. None if no current does."""
    line = model.linestring_upper
    if line is None or line.is_empty:
        return None
    before = None
    for i_a, t_s in line.coords:
        if t_s < NO_TRIP_TIME:
            # Some curves have a first point with a time that means "does not trip"
            return i_a if before is None else before
        before = i_a
    return None


def overload_setting(device):
    """In of IEC 60364-4-43 433.1 (A): the current setting that is selected on an adjustable
    device, or the field *In* of one without a setting.

    The setting is the parameter *Ir* of the trip curve, or *Is* of a relay, in multiples of
    the field In, which is then the rating of the frame or trip unit. If the
    long time protection is switched off, its setting has no effect."""
    i_n = device.fields['In']['value'] or 0
    model = getattr(device, 'line_protection_model', None)
    parameters = model.data_struct['parameters'] if model is not None else {}
    if 'lt_on' in parameters and not parameters['lt_on'][2]:
        return i_n
    for code in ('i_r', 'i_s'):
        if code in parameters and parameters[code][1] == 'xIn' and parameters[code][2]:
            return parameters[code][2]*i_n
    return i_n


@dataclass(frozen=True)
class Duty:
    """How the devices above a fault clear it (:func:`clearing_time`)"""
    outcome: str               # CLEARED, NO_CURVE or BELOW_CURVE
    ref: str                   # reference of the device that decides it
    t_s: Optional[float]       # clearing time (s); None without a curve time
    fault: Optional[FaultCurrent] = None   # the fault that decides it, at the device


def clearing_time(devices, faults):
    """How long the ``devices`` take to clear the ``faults``, as :class:`Duty`.

    ``devices`` is ``{ekey: element}`` with at least one device. ``faults`` is
    ``{ekey: [FaultCurrent, ...]}``, the faults as each device sees them.

    A fault is cleared only when all the devices have tripped, so the longest
    time counts. If one device has no trip curve, or the current is too small to
    trip it, the fault is not cleared."""
    times = []
    for key, device in sorted(devices.items()):
        ref = device.fields['ref']['value']
        for fault in faults[key]:
            model = fault.curve_of(device)
            if model is None:
                return Duty(NO_CURVE, ref, None, fault)
            try:
                times.append((max(model.get_time(fault.seen_by(device))), ref, fault))
            except (TypeError, ValueError):
                return Duty(BELOW_CURVE, ref, None, fault)
    t_s, ref, fault = max(times, key=lambda time: time[:2])
    return Duty(BELOW_CURVE if t_s >= NO_TRIP_TIME else CLEARED, ref, t_s, fault)


def operating_current(device, fault, limit):
    """Ia (A): the fault current that makes the device trip within ``limit``
    seconds. None if no current does.

    For an RCD this is IΔn, which is below the current of its line curve. Else it is
    read from the upper trip curves (:class:`Releases`). The result is the current at
    the place of the fault, not at the device.
    ``fault`` gives its voltage and how it divides between the phases; the size
    of its current is not used."""
    if is_rcd(device) and fault.trips_earth_release:
        return device.fields['I0']['value'] or None
    model = fault.curve_of(device)
    if model is None or limit is None:
        return None
    try:
        # The curve gives the current at the device. Convert it to the current
        # at the fault, which is larger if the device is at a higher voltage or
        # sees only a part of the fault current.
        return max(model.get_current(limit))/device_scale(device, fault.vn_kv)/fault.share
    except (TypeError, ValueError):
        return None

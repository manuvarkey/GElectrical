#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
# faultheating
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

"""How much the DC part of a short circuit adds to the heating of a conductor.

A fault current starts with a DC part that dies away within some cycles. It heats the
conductors, but a trip curve gives the time for the symmetrical current only. For a fault
that lasts less than 0.1 s, IEC 60364-4-43 434.5.2 asks to take the DC part into account.
IEC 60909-0 does this with the factor m. Here m is written as a time, which is added to the
clearing time t (ADR 0059 §12)::

    I²t of the whole current = I² x (t + t_dc)
    t_dc = (exp(4 f t ln(kappa - 1)) - 1) / (2 f ln(kappa - 1))

* Below half a cycle the maker's let-through data counts, and from 0.1 s on the DC part is
  left out, as the standard permits.
* kappa is that of the largest three phase fault, the larger one of the two ends of the line.
  IEC 60909-0 permits it for the other types of fault too. Smaller faults are further away,
  behind more resistance, so their real kappa is smaller: this is on the safe side.
* A fuse melts by the same heat as the conductor, DC part included. The short times of its curve are
  virtual times (I²t / I², IEC 60050-441-18-37), so nothing is added to them.
* The time is used only for the heating of the conductors, not for trip curves, disconnection
  times or selectivity.
"""

import math

from .protectionduty import within_half_cycle
from .ruleinfo import MissingData
from .shortcircuitdata import CURVE_TIME_LIMIT

# The largest kappa there can be: a fault without any resistance
KAPPA_MAX = 2


def dc_time(t_s, kappa, frequency_hz):
    """t_dc (s): the DC part of a fault of ``t_s`` seconds heats a conductor like the
    symmetrical current does in this time"""
    if kappa <= 1:
        return 0.0          # no DC part
    if kappa >= KAPPA_MAX:
        return 2*t_s        # the DC part does not die away
    log = math.log(kappa - 1)
    return math.expm1(4*frequency_hz*t_s*log)/(2*frequency_hz*log)


class FaultHeating:
    """Turns the time in which a device clears a fault into the time in which the symmetrical
    current alone would heat the conductor as much.

    ``kappa`` is the peak factor of the fault, or None if it is not known.
    ``virtual_times``: True for the curve of a fuse (:func:`protectionduty.has_virtual_times`)."""

    def __init__(self, kappa, frequency_hz, virtual_times=False):
        self.kappa = kappa
        self.frequency_hz = frequency_hz
        self.virtual_times = virtual_times

    def time(self, t_s):
        """The clearing time ``t_s`` (s) with that of the DC part. If kappa is not known, with the
        largest one there can be"""
        if self.virtual_times or within_half_cycle(t_s) or t_s >= CURVE_TIME_LIMIT:
            return t_s
        return t_s + dc_time(t_s, self.kappa or KAPPA_MAX, self.frequency_hz)

    def dc_decides(self, t_s, withstand_s):
        """True if a conductor that withstands the fault for ``withstand_s`` (s) is only too hot
        because of the DC part. Raises :class:`ruleinfo.MissingData` if kappa is needed to say so."""
        if not t_s <= withstand_s < self.time(t_s):
            return False
        if self.kappa is None:
            raise MissingData('peak short-circuit current, for the DC part of the fault current')
        return True


def heats_like(heating_s, what='conductors'):
    """What the DC part does, for a message"""
    return 'With the DC part of the fault current this heats the %s like %s' % (what, seconds(heating_s))


def amperes(i_a):
    """A current for a message, with the digits that show a difference"""
    return '%.4g A' % i_a if i_a < 1000 else '%.0f A' % i_a


def seconds(t_s):
    """A time for a message, with the digits that show a difference"""
    return '%.3g s' % t_s if t_s < 1000 else '%.0f s' % t_s

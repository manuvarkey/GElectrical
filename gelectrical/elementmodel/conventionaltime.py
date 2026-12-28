#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
# conventionaltime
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

"""Conventional times: how long a device that protects against overload may take to
trip at its conventional tripping current I2.

The standards test a device with this current and ask only that it trips within the
conventional time, which grows with the rated current. The times are given from knowledge
of the standards (ADR 0091 part 5)."""

HOUR = 3600   # s
# Rated current (A) up to which each time (h) holds, for gG and aM fuses (IEC 60269-1)
_FUSE_HOURS = ((63, 1), (160, 2), (400, 3))
_FUSE_HOURS_ABOVE = 4

# Conventional time (s) of a circuit breaker, as an expression for its curves: at 1.45 In
# (MCB and RCBO, IEC 60898-1 and IEC 61009-1) and at 1.30 Ir (IEC 60947-2)
BREAKER_CONVENTIONAL_TIME = '3600 if f.In <= 63 else 7200'


def fuse_conventional_time(i_n):
    """Conventional time (s) of a fuse with the rated current ``i_n`` (A)"""
    # A rating worked out from factors can differ from 63 A in the last digit
    hours = next((hours for limit, hours in _FUSE_HOURS if i_n <= limit*(1 + 1e-9)), _FUSE_HOURS_ABOVE)
    return hours*HOUR


def line_conventional_time(i_z):
    """Time (s) for which the damage curve of a line lets 1.45 times its current rating
    ``i_z`` (A) flow.

    IEC 60364-4-43 433.1 gives no time that a cable withstands this current. It accepts any
    device with In <= Iz and I2 <= 1.45 Iz, and so the conventional time of this device. A
    gG fuse has the longest one, so the time is that of a fuse rated as the line. For parallel
    cables ``i_z`` is their sum, as the device protects them together (433.4)."""
    return fuse_conventional_time(i_z)

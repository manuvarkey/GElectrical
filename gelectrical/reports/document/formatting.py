#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
# formatting
#
#  Copyright 2026 Manu Varkey <manuvarkey@gmail.com>
#
#  This program is free software; you can redistribute it and/or modify
#  it under the terms of the GNU General Public License as published by
#  the Free Software Foundation; either version 2 of the License, or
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

"""Text of the values in the report (ADR 0070 D1), the only place that
decides how a value is written."""

import math
import re
from decimal import Decimal

from ...model.studyresults import statistics_text

MISSING = '\u2013'
NO_RESULT_NOTE = MISSING + ' : the calculation gave no result.'

# Text of the engine that holds two numbers: "magnitude < angle" of a voltage
_POLAR = re.compile(r'(\S+) < (\S+)')


def number(value):
    """``value`` if it is a finite number, otherwise None (a boolean is not a
    number)"""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return value if math.isfinite(value) else None


def format_number(value, decimals, thousands=False):
    """``value`` with a fixed number of decimals (text other than numbers
    unchanged; booleans are not numbers)"""
    if number(value) is None:
        return str(value)
    value = round(value, decimals)
    if value == 0:
        value = 0.0  # no '-0.00'
    return format(value, '%s.%df' % (',' if thousands else '', decimals))


def natural_key(text):
    """Sort key that puts B2 before B10"""
    return [(0, int(part), '') if part.isdecimal() else (1, 0, part) for part in re.split(r'(\d+)', text) if part]


def _plain(value):
    """A number without an exponent (0.00006, not 6e-05)"""
    text = str(value)
    return format(Decimal(text), 'f') if 'e' in text else text


def _part(value):
    """One number of a value with several"""
    try:
        value = float(value)
    except ValueError:
        return value
    return MISSING if math.isnan(value) else _plain(value)


def has_no_result(cell):
    """Whether the calculation gave no number for the cell"""
    if isinstance(cell.value, float):
        return math.isnan(cell.value)
    if isinstance(cell.value, list):
        return any(math.isnan(curve[name]) for curve in cell.value for name in ('min', 'avg', 'max'))
    polar = _POLAR.fullmatch(cell.value) if isinstance(cell.value, str) else None
    return bool(polar) and 'nan' in polar.groups()


def format_statistics(statistics):
    """Minimum, mean and maximum of a time series, the numbers written as the
    other values (one line for each curve)"""
    return statistics_text(statistics, _part)


def format_cell(cell):
    """``(text, unit)`` of the value of a :class:`.content.Cell`"""
    value = cell.value
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return MISSING, ''
    if isinstance(value, bool):
        return ('Yes' if value else 'No'), cell.unit
    if number(value) is not None:
        if cell.decimals is None:
            return _plain(value), cell.unit
        if cell.fixed:
            return format_number(value, cell.decimals, cell.thousands), cell.unit
        return _plain(round(value, cell.decimals)), cell.unit
    if isinstance(value, list):
        return format_statistics(value), cell.unit
    text = str(value)
    polar = _POLAR.fullmatch(text)
    if polar and cell.unit == 'pu < °':
        magnitude, angle = map(_part, polar.groups())
        return (MISSING if MISSING in (magnitude, angle) else '%s pu \u2220 %s\u00b0' % (magnitude, angle)), ''
    return text, cell.unit

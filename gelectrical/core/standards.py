#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
# gElectrical
# An electrical network analysis program
# Copyright (C) 2014-2026 Manu Varkey <manuvarkey@gmail.com>
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program.  If not, see <http://www.gnu.org/licenses/>.

"""Standards data tables (backlog Q01).

The data of the cable calculations (current-carrying capacity formulae,
correction and reduction factors, conductor and insulation constants) is
kept in versioned JSON files under ``gelectrical/database/standards/``.
Each table records the standard, table number and column it comes from;
``tests/engine/test_standards.py`` compares it with the published values.

The files are bundled data, not user libraries: they are not overridden
from the user library folder. The returned structures are shared between
elements and must not be modified.
"""

import functools
import json
import logging

from .paths import abs_path

log = logging.getLogger(__name__)

STANDARDS_DIR = ('database', 'standards')


@functools.lru_cache(maxsize=None)
def load(name):
    """Parsed data file ``name`` (without extension)"""
    with open(abs_path(*STANDARDS_DIR, name + '.json'), encoding='utf-8') as handle:
        return json.load(handle)


@functools.lru_cache(maxsize=None)
def current_capacity_tables():
    """Current-carrying capacity formulae by (material, loaded conductors):
    ``tables[('Copper', 3)][method_index][insulation_index]`` is a list of
    segments ``[S above, S up to, a, m]`` of I = a*S^m, in the order of the
    ``methods`` and ``insulations`` lists of the data file. Derived methods
    (D2) are computed from their base method."""
    data = load('current_capacity')
    methods = data['methods']
    insulations = data['insulations']
    derived = data.get('derived', {})
    tables = {}
    for material, by_loaded in data['conductors'].items():
        for loaded_key, by_insulation in by_loaded.items():
            loaded = int(loaded_key.split()[0])
            rows = []
            for method in methods:
                row = []
                for insulation in insulations:
                    if method in derived:
                        base = by_insulation[insulation][derived[method]['from']]['segments']
                        factor = derived[method]['factor']
                        row.append([[s0, s1, factor*a, m] for s0, s1, a, m in base])
                    else:
                        row.append(by_insulation[insulation][method]['segments'])
                rows.append(row)
            tables[(material, loaded)] = rows
    return tables


@functools.lru_cache(maxsize=None)
def grouping_factors():
    """Reduction factors for grouping: ``{(method_index, arrangement): rows}``"""
    data = load('derating')
    methods = load('current_capacity')['methods']
    return {(methods.index(entry['method']), entry['arrangement']): entry['factors']
            for entry in data['grouping']}


def derating():
    """Correction factors of the derating data file"""
    return load('derating')


def conductors():
    """Conductor and insulation data file"""
    return load('conductors')


@functools.lru_cache(maxsize=None)
def touch_voltage_points():
    """``[(t_s, U_Tp_V)]`` of the permissible touch voltage, ascending in t"""
    data = load('touch_voltage')
    points = list(zip(data['points']['duration_s'], data['points']['u_tp_v']))
    points.append((data['long_duration']['duration_s'], data['long_duration']['u_tp_v']))
    return tuple(sorted(points))


def permissible_touch_voltage(t_s):
    """Permissible touch voltage U_Tp (V) for a fault duration ``t_s`` (s),
    IS 3043:2026 Table 2 (IS/IEC 61936-1); None duration: long duration"""
    import math
    points = touch_voltage_points()
    if t_s is None or t_s >= points[-1][0]:
        return float(points[-1][1])
    if t_s <= points[0][0]:
        return float(points[0][1])
    for (t0, u0), (t1, u1) in zip(points, points[1:]):
        if t0 <= t_s <= t1:
            k = math.log(t_s/t0)/math.log(t1/t0)
            return math.exp(math.log(u0) + k*(math.log(u1) - math.log(u0)))
    return float(points[-1][1])

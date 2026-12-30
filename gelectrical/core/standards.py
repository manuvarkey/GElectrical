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

# Installation methods of the LV cable, in the order of its laying types
METHODS = ('A1', 'A2', 'B1', 'B2', 'C', 'D1', 'D2', 'E', 'F', 'G')
INSULATIONS = ('PVC', 'XLPE/EPR')
# IS 732:2019 tables of the current-carrying capacity (ADR 0041):
# methods A1 to D2 by (insulation, loaded conductors); methods E to G by
# (material, insulation)
TABLES_A_TO_D = {('PVC', 2): '21', ('XLPE/EPR', 2): '22', ('PVC', 3): '23', ('XLPE/EPR', 3): '24'}
TABLES_E_TO_G = {('Copper', 'PVC'): '29', ('Aluminium', 'PVC'): '30',
                 ('Copper', 'XLPE/EPR'): '31', ('Aluminium', 'XLPE/EPR'): '32'}
# Columns of Tables 29 to 32: E two and three loaded (multi-core), F two
# loaded touching, F three loaded trefoil, F three loaded flat touching, G
# flat spaced horizontal, G flat spaced vertical
COLUMNS_E_TO_G = {('E', 2): 0, ('E', 3): 1, ('F', 2): 2, ('F', 'trefoil'): 3, ('F', 'flat'): 4,
                  ('G', 'horizontal'): 5, ('G', 'vertical'): 6}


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
    """Reduction factors for grouping: ``{(method_index, arrangement): rows}``,
    the method index in the order of :data:`METHODS`"""
    data = load('derating')
    return {(METHODS.index(entry['method']), entry['arrangement']): entry['factors']
            for entry in data['grouping']}


@functools.lru_cache(maxsize=None)
def capacity_cells():
    """Published current-carrying capacity tables of IS 732:2019 (Tables
    21 to 24 and 29 to 32): ``{table: {material: {size: [cells]}}}``, A"""
    return load('current_capacity_tables')['tables']


def tabulated_capacity(material, insulation, loaded, method, size, formation=None):
    """Current-carrying capacity (A) of one circuit from the published cell
    of IS 732:2019 (ADR 0041), or None where the table has no value (for
    example a size the method does not cover).

    ``loaded`` is 2 or 3 loaded conductors. ``formation`` chooses the column
    of the single-core methods with three loaded conductors: 'trefoil' or
    'flat' for method F, 'horizontal' or 'vertical' for method G."""
    tables = capacity_cells()
    if method in METHODS[:7]:
        table = TABLES_A_TO_D.get((insulation, loaded))
        column = METHODS.index(method)
    else:
        table = TABLES_E_TO_G.get((material, insulation))
        key = (method, loaded) if method == 'E' or (method == 'F' and loaded == 2) else (method, formation)
        if method == 'G' and loaded != 3:
            return None  # Tables 29 to 32 give method G for three loaded conductors only
        column = COLUMNS_E_TO_G.get(key)
    if table is None or column is None:
        return None
    by_size = tables.get(table, {}).get(material, {})
    cells = by_size.get('%g' % size)
    if not cells or column >= len(cells):
        return None
    return cells[column]


def derating():
    """Correction factors of the derating data file"""
    return load('derating')


def conductors():
    """Conductor and insulation data file"""
    return load('conductors')


def protective_conductor_size(s_phase, sizes):
    """Smallest protective conductor (sq.mm) of the material of the phase
    conductors, IEC 60364-5-54 Table 54.2: as the phase conductor up to
    16 sq.mm, 16 up to 35 sq.mm, half of it above. Rounded up to the next one
    of ``sizes`` (rising); the phase size itself is one of them."""
    least = min(s_phase, 16) if s_phase <= 35 else s_phase/2
    return next((size for size in sizes if size >= least), least)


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


def permissible_stress_voltage(t_s, u0_v):
    """Permissible power-frequency stress voltage (V) on LV equipment for an
    HV earth fault lasting ``t_s`` (s), IEC 60364-4-44 Table 44.A2: U0 + 250 V
    above 5 s, U0 + 1200 V up to 5 s. ``u0_v`` is the line-to-earth voltage,
    or the line-to-line voltage where there is no neutral conductor. A
    None duration is a long one."""
    rows = load('stress_voltage')['rows']
    for limit_s, u_add in sorted(zip(rows['duration_above_s'], rows['u_add_v']), reverse=True):
        if t_s is None or t_s > limit_s:
            return float(u0_v + u_add)
    return float(u0_v + rows['u_add_v'][-1])

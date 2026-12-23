#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
# analysis
#
#  Copyright 2020 Manu Varkey <manuvarkey@gmail.com>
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

"""Analysis options, earthing systems, selectivity and the results of every
element."""

from ....core import constants
from ....model.shortcircuitdata import prospective_i2t, prospective_peak_ka
from ..content import Cell, Heading, Table, TableColumn, Text
from ..context import caption, reference
from ..fieldrows import field_table
from ..formatting import natural_key
from .base import RESULTS, SectionKind

EARTHING_NOTE = (
    'Disconnection time limits per IEC 60364-4-41 Table 41.1 (230 V row applied up to U0 = 253 V); '
    'circuits above 1 kV use the maximum disconnection time. IT first-fault current: capacitance to earth '
    'of the lines (C0g, or the operating capacitance C where C0g is not given, which overestimates the '
    'fault current) plus the additional leakage capacitance of the sources; equipment leakage is included '
    'only through that value.')

SELECTIVITY_NOTE = ('Is is the largest fault current at which a device opens and the protection device above it '
                    'stays closed. Selectivity is total when Is is at least Ik max, the largest fault at the '
                    'device (capped at its breaking capacity), partial otherwise. Ik min is the lowest fault in '
                    'the circuit the device protects, line to line or line to earth as the earthing allows. Is '
                    'comes from the trip curves, or above the instantaneous trip of the upstream device from the '
                    'let-through energy (upstream fuse), the cut-off peak (upstream breaker) or the short-time '
                    'withstand Icw, where the devices have that data. The prospective peak (n × √2 × Ik max, IEC '
                    '60947-2) and I²t (Ik max² × 0.01 s) are what the fault would let through with no limiting '
                    'device; no let-through value used in the checks exceeds them.')


def _table(key, columns, rows):
    """Table with a serial number, or None without rows. ``columns``:
    ``(title, width in percent, right aligned)``; the serial number has 7 %"""
    if not rows:
        return None
    return Table(key, (TableColumn('Sl.No.', width=7),
                       *(TableColumn(title, right=right, width=width) for title, width, right in columns)),
                 tuple((Cell(index), *cells) for index, cells in enumerate(rows, 1)), style='fixed')


def earthing_table(context):
    """Earthing systems of the last analysis with their sources (ADR 0037)"""
    rows = []
    for zone in context.analysis.earthing.zones:
        if not zone['anchors']:
            continue
        sources = [context.elements[ekey] for ekey in sorted({anchor.ekey for anchor in zone['anchors']})]
        system = zone['system'] + (' (sources differ)' if zone['conflict'] else '')
        monitored, leakage = None, None
        if zone['system'] == 'IT':
            monitored = 'Yes' if any(source.fields['imd_provided']['value'] for source in sources) else 'No'
            leakage = '%g' % sum(source.fields['it_c_leak_uf']['value'] or 0 for source in sources)
        rows.append((Cell(system), Cell(', '.join(reference(source) for source in sources)),
                     Cell(monitored), Cell(leakage)))
    return _table('earthing-systems', (('Earthing system', 23, False), ('Sources', 36, False), ('IMD', 8, False),
                                       ('Additional leakage capacitance (uF)', 26, True)),
                  rows)


def selectivity_table(context):
    """Selectivity of each protection device with its upstream device (ADR
    0059)"""
    rows = []
    for ekey, element in context.elements.items():
        if element.code not in constants.PROTECTION_ELEMENT_CODES:
            continue
        result = context.analysis.selectivity.result(ekey)
        if result is None:
            continue
        upstream = context.elements.get(result.upstream)
        method = result.method if not result.note else '%s, %s' % (result.method, result.note)
        # Prospective (non-limiting) values at Ik max, for reference (ADR 0059
        # addendum A1): peak n x sqrt 2 x Ik, I2t = Ik2 x 0.01 s
        ik_ka = result.ik_max_a/1000
        ik_min = context.analysis.fault_zones.ik_min(ekey)
        rows.append((Cell(reference(element)), Cell(reference(upstream) if upstream else None),
                     Cell(ik_ka, decimals=2, fixed=True),
                     Cell(ik_min, decimals=2, fixed=True),
                     Cell(prospective_peak_ka(ik_ka), decimals=2, fixed=True),
                     Cell(prospective_i2t(ik_ka), decimals=0, fixed=True, thousands=True),
                     Cell(result.is_a/1000, decimals=2, fixed=True), Cell(method), Cell(result.result)))
    rows.sort(key=lambda row: natural_key(row[0].value))
    return _table('selectivity', (('Device', 9, False), ('Upstream device', 11, False), ('Ik max (kA)', 7, True),
                                  ('Ik min (kA)', 7, True), ('Prospective peak (kA)', 12, True),
                                  ('Prospective I²t (A²s)', 13, True), ('Is (kA)', 7, True), ('Is from', 14, False),
                                  ('Selectivity', 13, False)), rows)


def _has_results(element):
    return ('ref' in element.fields and element.code not in constants.REFERENCE_CODES
            and element.code != 'element_assembly' and element.res_fields)


class AnalysisSection(SectionKind):
    kind = 'analysis'
    label = 'Analysis results'
    default_title = 'Analysis'
    legacy_field = 'export_analysis'
    needs = RESULTS

    def build(self, context, section):
        # Without results a report leaves the section out, a preview shows
        # where they will be
        if not context.analysed and not context.preview:
            return None
        blocks = [Heading('Analysis options', 'analysis-options'), field_table(context.simulation)]
        if not context.analysed:
            return blocks + [Heading('Analysis results', 'analysis-results'),
                             Text(('Analysis results appear here after the analysis is run.',), 'placeholder')]
        if context.analysis is not None:
            for title, table, note in (('Earthing systems', earthing_table(context), EARTHING_NOTE),
                                       ('Selectivity', selectivity_table(context), SELECTIVITY_NOTE)):
                if table is not None:
                    blocks += [Heading(title, table.key), table, Text((note,), 'note')]
        blocks.append(Heading('Analysis results', 'analysis-results'))
        results = [(caption(element), key, element) for key, element in context.elements.items()
                   if _has_results(element)]
        for title, key, element in sorted(results, key=lambda item: natural_key(item[0])):
            blocks += [Heading(title, '%s_res' % (key,), level=4),
                       field_table(element.res_fields, context.table_graph_font)]
        return blocks

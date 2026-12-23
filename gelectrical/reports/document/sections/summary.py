#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
# summary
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

"""One page with the main results (ADR 0070 D7). Nothing is calculated here:
the values and limits are those of the results overlay (ADR 0067)."""

import math

from ....core import constants
from ....model import resultoverlay
from ..content import Cell, Heading, KeyValues, Row, Table, TableColumn, Text
from ..formatting import number
from ..context import STATUS
from ..loads import load_values
from .base import SectionKind
from .rulescheck import NOT_RUN, counts_table, groups_off

# (quantity of the results overlay, element codes (none: all), caption, which
# value is shown)
MAIN_RESULTS = (
    ('voltage_drop', (), 'Highest voltage drop \u0394V', max),
    ('loading', constants.TRAFO_ELEMENT_CODES, 'Highest loading of a transformer', max),
    ('loading', constants.LINE_ELEMENT_CODES, 'Highest loading of a line', max),
    ('ik3_max', (), 'Highest three phase fault current', max),
    ('ik3_min', (), 'Lowest three phase fault current', min),
    ('ik1_max', (), 'Highest line to earth fault current', max),
    ('ik1_min', (), 'Lowest line to earth fault current', min),
)
QUANTITIES = {item.id: item for item in resultoverlay.QUANTITIES}
CALCULATIONS = (('powerflow', 'power flow'), ('sc_sym', 'symmetrical short circuit'),
                ('sc_gf', 'line to earth short circuit'))
PLACEHOLDER = 'The main results appear here after the analysis is run.'


def _run_table(context):
    run = context.run
    names = [name for key, name in CALCULATIONS if run.options.get(key)]
    rows = [Row('Report made on', Cell(context.info.generated.strftime('%Y-%m-%d %H:%M'))),
            Row('Program', Cell('%s %s' % (constants.PROGRAM_NAME, context.info.program_version))),
            Row('Calculation package', Cell('pandapower %s' % run.solver_version))]
    if names:
        rows.append(Row('Calculations', Cell(', '.join(names).capitalize())))
    if run.options.get('powerflow') and run.options.get('pf_method'):
        rows.append(Row('Power flow method', Cell(run.options['pf_method'])))
    return KeyValues(tuple(rows))


def _connected_load(context):
    """Sum of the rated powers, as in the bill of quantities"""
    loads = context.elements_of(constants.LOAD_ELEMENT_CODES)
    values = [load_values(element)['sn_kva'] for element in loads]
    return Cell(math.fsum(value for value in values if number(value) is not None), 'kVA', decimals=2, fixed=True)


def _results_table(context):
    rows = [(Cell('Total rated power of the loads'), _connected_load(context), Cell(''), Cell(''))]
    for quantity_id, codes, title, choose in MAIN_RESULTS:
        quantity, overlay = QUANTITIES[quantity_id], context.overlay(quantity_id)
        entries = [(entry['value'], context.place(overlay, key), entry) for key, entry in overlay.entries.items()
                   if entry['value'] is not None and (not codes or context.elements[key].code in codes)]
        if not entries:
            continue
        value, place, entry = choose(entries, key=lambda item: item[0])
        limit = Cell('') if entry['limit'] is None else Cell(entry['limit'], quantity.unit, decimals=quantity.decimals)
        rows.append((Cell(title), Cell(value, quantity.unit, decimals=quantity.decimals, fixed=True,
                                       status=STATUS.get(entry['state'], '')), limit, Cell(place)))
    return Table('summary-values', (TableColumn('Result', width=46), TableColumn('Value', right=True, width=18),
                                    TableColumn('Limit', right=True, width=16), TableColumn('At', width=20)),
                 tuple(rows), style='fixed')


class SummarySection(SectionKind):
    kind = 'summary'
    label = default_title = 'Summary'

    def build(self, context, section):
        blocks = [Heading('Project and calculation', 'summary-run'), _run_table(context),
                  Heading('Main results', 'summary-results')]
        if context.analysis is None:
            return blocks + [Text((PLACEHOLDER if context.preview else 'The analysis was not run.',), 'placeholder')]
        blocks += [_results_table(context), Heading('Rules check', 'summary-rules')]
        if context.rule_results is None:
            return blocks + [Text((NOT_RUN,), 'placeholder')]
        blocks.append(counts_table(context, 'summary-counts'))
        off = groups_off(context)
        return blocks + ([Text((off,), 'note')] if off else [])

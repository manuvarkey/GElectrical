#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
# boq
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

"""Lines, loads, switches and nodes with the columns chosen in the report
settings (ADR 0032; the known columns are in :mod:`..columns`)."""

import math

from ....core import constants
from ..columns import CLASS, COMPUTED, FIELD, RESULT, SLNO, TABLES, column_widths
from ..content import Cell, Heading, Table, TableColumn
from ..formatting import format_number, number
from .base import SectionKind


def _field_cell(field, column):
    if field['type'] == 'graph':
        if field['selection_list']:
            return Cell(field['selection_list'][field['value']][0])
        return Cell(field['value'][0])
    if field['value'] is None:
        return Cell('')
    return Cell(field['value'], decimals=column.decimals, fixed=True)


def _cell(element, column, index, computed):
    if column.source == SLNO:
        return Cell(index)
    if column.source == CLASS:
        return Cell(element.name)
    if column.source == COMPUTED:
        return Cell(computed.get(column.key, ''), decimals=column.decimals, fixed=True)
    fields = element.res_fields if column.source == RESULT else element.fields
    if column.key not in fields:
        return Cell('')
    cell = _field_cell(fields[column.key], column)
    if column.key in ('prot_curve_type', 'prot_0_curve_type') and cell.value == 'None':
        return Cell('')
    return cell


def _unit(elements, column):
    if column.unit is not None:
        return column.unit
    if column.source not in (FIELD, RESULT):
        return ''
    for element in elements:
        fields = element.res_fields if column.source == RESULT else element.fields
        if column.key in fields:
            return fields[column.key]['unit']
    return ''


def _complex(p, q):
    return '%s%sj%s' % (format_number(p, 2), '+' if q >= 0 else '-', format_number(abs(q), 2))


def load_values(element):
    """Rated power (kVA), power factor and per-phase powers of a load"""
    scaling = element.fields['scaling']['value']
    if element.code in ('element_load', 'element_async_motor_3ph'):
        pf = element.fields['cos_phi']['value']
        return {'sn_kva': element.fields['sn_kva']['value']*scaling,
                'cos_phi': format_number(pf, 2) + (' lag' if element.fields['mode']['value'] else ' lead')}
    fields = element.get_power_model('')[0][2]
    p = [fields[code]*1000*scaling for code in ('p_a_mw', 'p_b_mw', 'p_c_mw')]
    q = [fields[code]*1000*scaling for code in ('q_a_mvar', 'q_b_mvar', 'q_c_mvar')]
    p_kw, q_kvar = sum(p), sum(q)
    s_kva = math.sqrt(p_kw**2 + q_kvar**2)
    pf = format_number(p_kw/s_kva, 2) + (' lag' if q_kvar > 0 else ' lead') if s_kva else ''
    return {'sn_kva': s_kva, 'cos_phi': pf,
            'sa': _complex(p[0], q[0]), 'sb': _complex(p[1], q[1]), 'sc': _complex(p[2], q[2])}


def boq_table(table, elements, keys=None, computed=None):
    """:class:`..content.Table` of ``elements`` with the columns ``keys`` of
    ``table`` (None: every column)"""
    columns = table.select(keys)
    rows = []
    for index, element in enumerate(elements, start=1):
        values = computed(element) if computed else {}
        rows.append(tuple(_cell(element, column, index, values) for column in columns))
    total = ()
    if any(column.total for column in columns):
        total = [Cell('')]*len(columns)
        total[0] = Cell('Σ')
        for n, column in enumerate(columns):
            if column.total:
                values = [row[n].value for row in rows if number(row[n].value) is not None]
                total[n] = Cell(math.fsum(values), decimals=column.decimals, fixed=True)
    return Table(table.key,
                 tuple(TableColumn(column.title, _unit(elements, column), column.right, width)
                       for column, width in zip(columns, column_widths(columns))),
                 tuple(rows), tuple(total), units=True, style='boq')


def _nodes(context):
    """Network nodes by number. Nodes without results (not connected to the
    analysed network) are left out once any node has results."""
    nodes = {int(element.fields['ref']['value']): element
             for element in context.elements_of(constants.DISPLAY_ELEMENT_CODES)}
    nodes = [nodes[key] for key in sorted(nodes)]
    return [node for node in nodes if node.res_fields] or nodes


class BoqSection(SectionKind):
    kind = 'boq'
    label = contents_title = 'Bill of quantities'
    default_title = 'Bill of Quantities'
    default_orientation = 'landscape'
    legacy_field = 'export_boq'

    def build(self, context, section):
        data = {'boq_lines': (context.elements_of(constants.LINE_ELEMENT_CODES), None),
                'element_loads': (context.elements_of(constants.LOAD_ELEMENT_CODES), load_values),
                'element_switches': (context.elements_of(constants.SWITCH_ELEMENT_CODES), None),
                'element_nodes': (_nodes(context), None)}
        chosen = {table.key: table for table in section.tables}
        blocks = []
        for table in TABLES:
            elements, computed = data[table.key]
            if elements and chosen[table.key].enabled:
                blocks += [Heading(table.title, table.key),
                           boq_table(table, elements, chosen[table.key].columns, computed)]
        return blocks

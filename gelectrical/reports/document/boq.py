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

"""Bill of quantities of the project report (ADR 0031, ADR 0032): rows of
the lines, loads, switches and nodes tables for the columns chosen in the
report definition (:mod:`.columns`). Numbers have a fixed number of
decimals per column; the markup is the ``report/table.html`` template."""

import math
from dataclasses import dataclass

from .columns import TABLES, FIELD, RESULT, COMPUTED, CLASS, SLNO, column_widths


@dataclass(frozen=True)
class TableData:
    """One table ready for the template: columns, their widths and units,
    text rows and the total row (empty: none)"""
    key: str
    title: str
    columns: tuple
    widths: tuple
    units: tuple
    rows: tuple
    total: tuple = ()


def format_number(value, decimals):
    """``value`` with a fixed number of decimals (text other than numbers
    unchanged; booleans are not numbers)"""
    if _number(value) is None:
        return str(value)
    value = round(value, decimals)
    if value == 0:
        value = 0.0  # no '-0.00'
    return '%.*f' % (decimals, value)


def _number(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return value if math.isfinite(value) else None


def _field_text(field):
    if field['type'] == 'graph':
        if field['selection_list']:
            return str(field['selection_list'][field['value']][0])
        return str(field['value'][0])
    if field['value'] is None:
        return ''
    return str(field['value'])


def _value(element, column, index, computed):
    """``(text, number)`` of a cell (number: for totals)"""
    if column.source == SLNO:
        return str(index), None
    if column.source == CLASS:
        return element.name, None
    if column.source == COMPUTED:
        value = computed.get(column.key, '')
    else:
        fields = element.res_fields if column.source == RESULT else element.fields
        field = fields.get(column.key)
        if field is None:
            return '', None
        if field['type'] == 'graph' or column.decimals is None:
            return _field_text(field), None
        value = field['value']
    if column.decimals is not None and _number(value) is not None:
        return format_number(value, column.decimals), value
    return str(value), None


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


def _load_values(element):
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


def _no_curve(text):
    return '' if text == 'None' else text


def table_data(table, elements, keys=None, computed=None):
    """:class:`TableData` of ``elements`` with the columns ``keys`` of
    ``table`` (``None``: every column)"""
    columns = table.select(keys)
    computed = computed or (lambda element: {})
    rows, totals = [], [0.0]*len(columns)
    for index, element in enumerate(elements, start=1):
        values = computed(element)
        row = []
        for n, column in enumerate(columns):
            text, number = _value(element, column, index, values)
            if column.key in ('prot_curve_type', 'prot_0_curve_type'):
                text = _no_curve(text)
            if column.total and number is not None:
                totals[n] += number
            row.append(text)
        rows.append(tuple(row))
    total = ()
    if rows and any(column.total for column in columns):
        total = tuple(format_number(totals[n], column.decimals) if column.total
                      else ('Σ' if n == 0 else '') for n, column in enumerate(columns))
    return TableData(table.key, table.title, columns, column_widths(columns),
                     tuple(_unit(elements, column) for column in columns), tuple(rows), total)


def boq_tables(element_lines, element_loads, element_switches, element_nodes, selection=None):
    """:class:`TableData` of the bill of quantities by key, in report order.
    ``selection``: ``{key: (enabled, columns)}`` of the report definition
    (default: every table with its default columns)."""
    nodes = [element_nodes[x] for x in sorted(element_nodes.keys())]
    # Nodes without results (not connected to the analysed network) are left
    # out once any node has results
    if any(node.res_fields for node in nodes):
        nodes = [node for node in nodes if node.res_fields]
    data = {'boq_lines': (element_lines, None),
            'element_loads': (element_loads, _load_values),
            'element_switches': (element_switches, None),
            'element_nodes': (nodes, None)}
    tables = dict()
    for table in TABLES:
        elements, computed = data[table.key]
        enabled, keys = (selection or {}).get(table.key, (True, None))
        if elements and enabled:
            tables[table.key] = table_data(table, elements, keys, computed)
    return tables

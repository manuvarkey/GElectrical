#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
# context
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

"""Bill of quantities (ADR 0071 D3): equal items in one row with their quantity
and the references of the elements. It has no results."""

import math
from dataclasses import replace

from ....core import constants
from ..columns import SERIAL, Column, ColumnTable
from ..content import Cell
from ..context import reference
from ..formatting import format_cell, natural_key
from .base import SectionKind, table_blocks

# Widths in percent of the table. The first two and the last two columns are the
# same in every table, so they line up down the page; one column between them
# takes the rest (``fill``).
W_ITEM = 12
_ITEM = Column('item', 'Item', weight=W_ITEM)
_NUMBER = Column('number', 'Number', numeric=True, weight=6)
_REFERENCES = Column('references', 'References', weight=20)
_IN = Column('In', 'In', 'A', numeric=True, weight=5.5)

TABLES = (
    ColumnTable('boq_lines', 'Cables, lines and bus trunking', (
        SERIAL, _ITEM,
        Column('type', 'Type', weight=14),
        Column('designation', 'Designation', weight=20, fill=True),
        Column('length', 'Length', 'm', decimals=1, weight=9),
        Column('number', 'Lines', numeric=True, weight=6), _REFERENCES),
        note='Length: length of the line x number of parallel lines, as entered.'),
    ColumnTable('boq_equipment', 'Transformers, generators, capacitors and reactors', (
        SERIAL, _ITEM,
        Column('name', 'Name', weight=15, fill=True),
        Column('rating', 'Rating', numeric=True, weight=10),
        Column('voltage', 'Voltage', 'kV', numeric=True, weight=15),
        Column('vector_group', 'Vector group', weight=7), _NUMBER, _REFERENCES)),
    ColumnTable('boq_switchgear', 'Switchgear and protection devices', (
        SERIAL, _ITEM,
        Column('type', 'Type', weight=8, fill=True),
        Column('subtype', 'Sub type', weight=6.5),
        Column('poles', 'Poles', weight=5),
        Column('Un', 'Un', 'kV', numeric=True, weight=5.5), _IN,
        Column('Isc', 'Breaking capacity', 'kA', numeric=True, weight=7.5),
        Column('prot_curve_type', 'Trip curve', weight=12),
        Column('prot_0_curve_type', 'Earth fault trip', weight=7), _NUMBER, _REFERENCES)),
    ColumnTable('boq_busbars', 'Busbars', (
        SERIAL, replace(_ITEM, fill=True), _IN,
        Column('Isc', 'Short circuit rating', 'kA', numeric=True, weight=10), _NUMBER, _REFERENCES)),
    ColumnTable('boq_assemblies', 'Assemblies', (
        SERIAL,
        Column('ref', 'Reference', weight=W_ITEM),
        Column('name', 'Name', weight=20),
        Column('parts', 'Contents', weight=20, fill=True))),
)
EQUIPMENT_CODES = (*constants.TRAFO_ELEMENT_CODES, 'element_generator', 'element_staticgenerator',
                   'element_single_phase_staticgenerator', 'element_shunt_cap', 'element_inductance')
SWITCHGEAR_CODES = (*constants.SWITCH_ELEMENT_CODES, 'element_co_switch')
# Rated power of each kind of equipment: the first of these fields it has
RATING_CODES = ('sn_mva', 'sn_hv_mva', 'sn_kva', 'p_mw', 'p_kw', 'q_kvar')


def _value(element, code):
    """Value of a field in use, None where it has none"""
    field = element.fields.get(code)
    if field is None or field['status_enable'] is False or field['value'] in ('', 'None', None):
        return None
    return field['value']


def _line(element):
    return {'type': _value(element, 'type'), 'designation': _value(element, 'designation')}


def _equipment(element):
    # A capacitor is rated by its reactive power, not by its losses
    codes = ('q_kvar',) if element.code == 'element_shunt_cap' else RATING_CODES
    code = next((code for code in codes if _value(element, code) is not None), None)
    rating = None
    if code:
        value = element.fields[code]['value']
        rating = ' '.join(format_cell(Cell(abs(value), element.fields[code]['unit'])))
    voltages = [_value(element, code) for code in ('vn_hv_kv', 'vn_mv_kv', 'vn_lv_kv', 'vn_kv')]
    return {'name': _value(element, 'name'), 'rating': rating,
            'voltage': ' / '.join(format_cell(Cell(kv))[0] for kv in voltages if kv is not None) or None,
            'vector_group': _value(element, 'vector_group')}


def _fields(*codes):
    return lambda element: {code: _value(element, code) for code in codes}


def _grouped(elements, describe, given=None):
    """One row for equal elements. ``describe`` gives the values that make
    them equal. ``given``: column without which nothing is known of the type;
    such elements are not joined."""
    groups = {}
    for element in elements:
        row = dict(describe(element), item=element.name)
        key = tuple((code, str(value)) for code, value in sorted(row.items()))
        if given and row[given] is None:
            key += (id(element),)
        groups.setdefault(key, (row, []))[1].append(element)
    rows = []
    for row, members in groups.values():
        references = sorted(map(reference, members), key=natural_key)
        rows.append(dict(row, number=len(members), references=', '.join(references), members=members))
    return sorted(rows, key=lambda row: [natural_key(str(row.get(code) or '')) for code in
                                         ('item', 'type', 'designation', 'subtype', 'In', 'rating', 'references')])


def _line_rows(context):
    rows = _grouped(context.elements_of(constants.LINE_ELEMENT_CODES), _line, given='designation')
    for row in rows:
        row['length'] = math.fsum(element.fields['length_km']['value']*element.fields['parallel']['value']*1000
                                  for element in row['members'])
    return rows


def _assembly_rows(context):
    rows = []
    for element in context.elements_of(('element_assembly',)):
        parts = [context.elements[tuple(code)] for code in element.children_codes if tuple(code) in context.elements]
        parts = sorted((reference(part) for part in parts
                        if 'ref' in part.fields and part.code not in constants.NON_ELEMENT_CODES), key=natural_key)
        rows.append({'ref': reference(element), 'name': _value(element, 'name'), 'parts': ', '.join(parts)})
    return sorted(rows, key=lambda row: natural_key(row['ref']))


ROWS = {
    'boq_lines': _line_rows,
    'boq_equipment': lambda context: _grouped(context.elements_of(EQUIPMENT_CODES), _equipment),
    'boq_switchgear': lambda context: _grouped(
        context.elements_of(SWITCHGEAR_CODES),
        _fields('type', 'subtype', 'poles', 'Un', 'In', 'Isc', 'prot_curve_type', 'prot_0_curve_type'), given='type'),
    'boq_busbars': lambda context: _grouped(context.elements_of(('element_busbar',)), _fields('In', 'Isc')),
    'boq_assemblies': _assembly_rows,
}


class BoqSection(SectionKind):
    kind = 'boq'
    label = contents_title = 'Bill of quantities'
    default_title = 'Bill of Quantities'
    default_orientation = 'landscape'
    tables = TABLES

    def build(self, context, section):
        return table_blocks(context, section, TABLES, ROWS)

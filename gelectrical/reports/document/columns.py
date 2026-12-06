#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
# columns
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

"""Columns of the bill of quantities tables (ADR 0032), shared by the
report definition (validation) and the renderer. Adapted from GEstimator
``modern/backend/reporting/tables.py`` at 505d7df.

A column is a known element field, result or computed value, never an
expression from the definition. A table's ``columns`` in the definition is
``None`` (the default columns) or a nonempty ordered subset of the keys.
Widths follow the meaning of a column (:data:`WIDTH_WEIGHTS`), so hiding or
moving columns redistributes the page width."""

from dataclasses import dataclass


FIELD = 'field'        # element field
RESULT = 'result'      # element result field
COMPUTED = 'computed'  # computed for the table (loads)
CLASS = 'class'        # element class name
SLNO = 'slno'          # serial number


@dataclass(frozen=True)
class Column:
    key: str
    title: str
    source: str = FIELD
    decimals: int = None    # number with fixed decimals when not None
    numeric: bool = False   # right aligned (numbers and computed numbers)
    unit: str = None        # unit shown instead of the field unit
    total: bool = False     # summed in a total row
    weight: int = 10        # relative width

    @property
    def right(self):
        return self.numeric or self.decimals is not None


@dataclass(frozen=True)
class Table:
    key: str
    title: str
    columns: tuple

    @property
    def keys(self):
        return tuple(column.key for column in self.columns)

    def select(self, keys=None):
        """Columns of ``keys`` in that order (``None``: every column)"""
        if keys is None:
            return self.columns
        by_key = {column.key: column for column in self.columns}
        return tuple(by_key[key] for key in keys)


# Relative widths by meaning
W_SLNO, W_REF, W_NAME, W_TEXT, W_NUM, W_FLAG = 5, 6, 10, 10, 6, 5

_SLNO = Column('slno', 'Sl.No.', SLNO, numeric=True, weight=W_SLNO)
_REF = Column('ref', 'Reference', weight=W_REF)
_NAME = Column('name', 'Name', weight=W_NAME)
_CLASS = Column('item_class', 'Item Class', CLASS, weight=W_TEXT)
_IN_SERVICE = Column('in_service', 'In Service ?', weight=W_FLAG)

TABLES = (
    Table('boq_lines', 'Lines', (
        _SLNO, _REF, _NAME,
        Column('designation', 'Designation', weight=W_TEXT),
        Column('type', 'Type', weight=W_TEXT),
        Column('parallel', '# Parallel Lines', decimals=0, weight=W_NUM),
        Column('length_km', 'Length', decimals=3, weight=W_NUM),
        Column('max_i_ka', 'Imax', decimals=3, weight=W_NUM),
        Column('df', 'Derating Factor', decimals=2, weight=W_NUM),
        _IN_SERVICE,
        Column('loading_percent_max', '% Loading', RESULT, decimals=1, weight=W_NUM),
        Column('pl_mw_max', 'P loss', RESULT, decimals=5, total=True, weight=W_NUM + 2),
        Column('pl_perc_max', '% P loss', RESULT, decimals=2, weight=W_NUM),
        _CLASS)),
    Table('element_loads', 'Loads', (
        _SLNO, _REF, _NAME,
        Column('sn_kva', 'Rated power', COMPUTED, decimals=2, unit='kVA', total=True, weight=W_NUM + 2),
        Column('cos_phi', 'PF', COMPUTED, numeric=True, weight=W_NUM + 2),
        Column('sa', 'Sa', COMPUTED, numeric=True, unit='kVA', weight=W_TEXT),
        Column('sb', 'Sb', COMPUTED, numeric=True, unit='kVA', weight=W_TEXT),
        Column('sc', 'Sc', COMPUTED, numeric=True, unit='kVA', weight=W_TEXT),
        _IN_SERVICE,
        Column('load_profile', 'Load Profile', weight=W_TEXT),
        _CLASS)),
    Table('element_switches', 'Switches', (
        _SLNO, _REF, _NAME,
        Column('type', 'Type', weight=W_TEXT),
        Column('subtype', 'Sub type', weight=W_TEXT),
        Column('poles', 'Poles', weight=W_FLAG),
        Column('Un', 'Un', decimals=3, weight=W_NUM),
        Column('In', 'In', decimals=1, weight=W_NUM),
        Column('prot_curve_type', 'Line protection curve', weight=W_TEXT),
        Column('prot_0_curve_type', 'Ground protection curve', weight=W_TEXT),
        Column('closed', 'Closed', weight=W_FLAG))),
    Table('element_nodes', 'Nodes', (
        Column('ref', 'Node ID', weight=W_NUM + 2),
        Column('vn_kv', 'Vn', RESULT, decimals=3, weight=W_NUM + 2),
        Column('delv_perc_max', 'ΔV', RESULT, decimals=2, weight=W_NUM + 2),
        Column('ikss_ka_3ph_max', 'Isc (sym, max)', RESULT, decimals=2, weight=W_NUM + 2),
        Column('ikss_ka_3ph_min', 'Isc (sym, min)', RESULT, decimals=2, weight=W_NUM + 2),
        Column('ipss_ka_3ph_max', 'Isc (pk, max)', RESULT, decimals=2, weight=W_NUM + 2),
        Column('ikss_ka_1ph_max', 'Isc (L-G, max)', RESULT, decimals=2, weight=W_NUM + 2),
        Column('ikss_ka_1ph_min', 'Isc (L-G, min)', RESULT, decimals=2, weight=W_NUM + 2))),
)
TABLE_KEYS = tuple(table.key for table in TABLES)
_BY_KEY = {table.key: table for table in TABLES}


def table(key):
    return _BY_KEY[key]


def parse_columns(key, value):
    """Accept only a nonempty ordered subset of the table's columns;
    ``None`` keeps the default columns"""
    if value is None:
        return None
    allowed = set(table(key).keys)
    if not isinstance(value, list) or not value:
        raise ValueError('Choose at least one column of the %s table' % table(key).title)
    if any(not isinstance(k, str) or k not in allowed for k in value):
        raise ValueError('Unsupported column of the %s table' % table(key).title)
    if len(set(value)) != len(value):
        raise ValueError('Duplicate column of the %s table' % table(key).title)
    return tuple(value)


def column_widths(columns):
    """Percent widths of ``columns`` from their weights"""
    total = sum(column.weight for column in columns)
    return tuple(round(column.weight*100/total, 2) for column in columns) if total else ()

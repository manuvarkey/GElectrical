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

"""Tables whose columns the user chooses (ADR 0032, ADR 0071 D3), shared by the
report definition (validation), the report settings form and the sections.
Adapted from GEstimator ``modern/backend/reporting/tables.py`` at 505d7df.

A section lists its tables in ``SectionKind.tables`` and gives the values of
each row by column key; :func:`build_table` prints the chosen columns. A
table's ``columns`` in the definition is ``None`` (every column) or a nonempty
ordered subset of the keys. Widths follow the meaning of a column, so hiding
or moving columns redistributes the page width."""

import math
from dataclasses import dataclass, replace

from .content import Cell, Table, TableColumn
from .formatting import number


@dataclass(frozen=True)
class Column:
    key: str
    title: str
    unit: str = ''
    decimals: int = None    # number with fixed decimals when not None
    numeric: bool = False   # right aligned (numbers and computed numbers)
    total: bool = False     # summed in a total row
    weight: float = 10      # relative width, see column_widths
    fill: bool = False      # takes the width that the other columns leave

    @property
    def right(self):
        return self.numeric or self.decimals is not None


@dataclass(frozen=True)
class ColumnTable:
    """A table the user can switch off, and its columns. ``note``: printed
    below it"""
    key: str
    title: str
    columns: tuple
    note: str = ''

    @property
    def keys(self):
        return tuple(column.key for column in self.columns)

    def select(self, keys=None):
        """Columns of ``keys`` in that order (``None``: every column)"""
        if keys is None:
            return self.columns
        by_key = {column.key: column for column in self.columns}
        return tuple(by_key[key] for key in keys)

    def parse_columns(self, value):
        """Accept only a nonempty ordered subset of the columns; ``None``
        stays ``None`` (every column)"""
        if value is None:
            return None
        if not isinstance(value, list) or not value:
            raise ValueError('Choose at least one column of the %s table' % self.title)
        if any(not isinstance(key, str) or key not in self.keys for key in value):
            raise ValueError('Unsupported column of the %s table' % self.title)
        if len(set(value)) != len(value):
            raise ValueError('Duplicate column of the %s table' % self.title)
        return tuple(value)


# Relative widths by meaning
W_SLNO, W_REF, W_NAME, W_TEXT, W_NUM, W_FLAG = 5, 7, 10, 10, 7, 6
SERIAL = Column('slno', 'Sl.No.', numeric=True, weight=W_SLNO)


def column_widths(columns):
    """Percent widths of ``columns`` from their weights. With a ``fill`` column
    the weights of the others are percent of the table, so that a column has
    the same width in every table of a section; the ``fill`` column gets the
    rest, but never less than its weight."""
    fixed = sum(column.weight for column in columns if not column.fill)
    wanted = sum(column.weight for column in columns if column.fill)
    if wanted and fixed + wanted < 100:
        return tuple(round(column.weight*(100 - fixed)/wanted if column.fill else column.weight, 2) for column in columns)
    total = fixed + wanted
    return tuple(round(column.weight*100/total, 2) for column in columns) if total else ()


def _cell(value, column):
    """:class:`..content.Cell` of a value: a number gets the decimals of its
    column. ``None``: it does not apply, the cell stays empty."""
    if value is None:
        return Cell('')
    cell = value if isinstance(value, Cell) else Cell(value)
    if column.decimals is not None and cell.decimals is None:
        cell = replace(cell, decimals=column.decimals, fixed=True)
    return cell


def build_table(table, rows, keys=None):
    """:class:`..content.Table` of ``rows`` (``{column key: value or Cell}``)
    with the columns ``keys``. ``None``: every column with a value, as a result
    may not apply to the calculation that was run."""
    columns = table.select(keys)
    if keys is None:
        columns = tuple(column for column in columns if column is SERIAL
                        or any(row.get(column.key) not in (None, '') for row in rows))
    cells = [tuple(_cell(index if column is SERIAL else row.get(column.key), column) for column in columns)
             for index, row in enumerate(rows, 1)]
    total = ()
    if any(column.total for column in columns):
        total = [Cell('')]*len(columns)
        total[0] = Cell('\u03a3')
        for n, column in enumerate(columns):
            if column.total:
                values = [row[n].value for row in cells if number(row[n].value) is not None]
                total[n] = Cell(math.fsum(values), decimals=column.decimals, fixed=True)
    return Table(table.key,
                 tuple(TableColumn(column.title, column.unit, column.right, width)
                       for column, width in zip(columns, column_widths(columns))),
                 tuple(cells), tuple(total), units=any(column.unit for column in columns), style='columns')

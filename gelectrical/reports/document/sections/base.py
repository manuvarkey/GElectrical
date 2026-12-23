#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
# base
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

"""What every report section has (ADR 0070 D2)."""

from dataclasses import dataclass

from ..columns import build_table
from ..content import Heading, Text


def placeholder(what):
    return Text(('%s: appears here after the analysis is run.' % what,), 'placeholder')


def table_blocks(context, section, tables, rows_of):
    """The chosen ``tables`` of a section that have rows, each with its
    heading and note. ``rows_of``: ``{table key: function(context)}``"""
    blocks = []
    for table in tables:
        choice = section.table(table.key)
        rows = rows_of[table.key](context) if choice.enabled else []
        if rows:
            blocks += [Heading(table.title, table.key), build_table(table, rows, choice.columns)]
            if table.note:
                blocks.append(Text((table.note,), 'note'))
    return blocks


@dataclass(frozen=True)
class Option:
    """A choice of the user for a section. ``choices``: ``((value, label),
    ...)``, empty for an on or off option"""
    key: str
    caption: str
    default: object
    choices: tuple = ()
    tooltip: str = ''

    def accepts(self, value):
        if self.choices:
            return isinstance(value, str) and value in [choice for choice, _label in self.choices]
        return isinstance(value, bool)


# Of the sections with graphs in their tables
GRAPHS = Option('graphs', 'Print the graphs in the tables', False, tooltip='Adds many pages to a large project.')


class SectionKind:
    """One kind of section. A subclass sets the names and returns the content
    blocks in :meth:`build`; it is listed in ``sections/__init__.py``.

    ``kind`` and the option keys are stored in project files and never
    change."""

    kind = ''
    label = ''               # name in the report settings
    default_title = ''       # printed heading
    contents_title = ''      # entry in the table of contents (default: the heading)
    default_orientation = 'portrait'
    repeatable = False       # the user adds and removes sections of this kind
    has_text = False         # the section has a text of the user
    fixed_pages = False      # its pages follow from its content, not from the settings
    options = ()             # :class:`Option`
    tables = ()              # tables with chosen columns (:class:`..columns.ColumnTable`)
    needs_results = False    # left out before the analysis is run

    def blocks(self, context, section):
        """What is printed: :meth:`build`, or, in a preview without results,
        where they will be"""
        if self.needs_results and context.analysis is None:
            return [placeholder(self.default_title)] if context.preview else None
        return self.build(context, section)

    def build(self, context, section):
        """Content blocks of ``section`` (its settings) from ``context``, or
        None to leave the section out of the report"""
        raise NotImplementedError

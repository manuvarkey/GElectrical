#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
# content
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

"""Content of a report section (ADR 0070 D1).

A section returns a list of these blocks. They hold values, never markup: the
HTML templates in ``templates/report/`` print them now, and another output can
use the same blocks later. How a value is written as text is decided in one
place, :mod:`.formatting`."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Figure:
    """An image made by the program. ``source``: ``data:`` URL"""
    source: str
    block = 'figure'


@dataclass(frozen=True)
class Cell:
    """One value of a table.

    * ``value``: a list holds the statistics of a time series, one entry for
      each curve (``studyresults``).
    * ``decimals``: decimals of a number. ``fixed``: always print that many
      (columns of numbers), otherwise at most that many.
    * ``status``: ``passed``, ``failed``, ``warning`` or ``not_checked``.
    * ``icon``: picture of a choice (``data:`` URL), printed next to it.
    * ``figure`` and ``details``: a graph and the ``(text, is_heading)`` lines
      below it, in place of a value."""
    value: object = ''
    unit: str = ''
    decimals: int = None
    fixed: bool = False
    thousands: bool = False
    status: str = ''
    icon: str = ''
    figure: Figure = None
    details: tuple = ()


@dataclass(frozen=True)
class Heading:
    """Sub-heading of a section with its entry in the table of contents.
    ``level``: 3 below the section, 4 below a heading of level 3"""
    text: str
    anchor: str
    level: int = 3
    block = 'heading'


@dataclass(frozen=True)
class Text:
    """Plain paragraphs. ``role``: ``body``, ``note`` (below a table) or
    ``placeholder`` (something is missing here)"""
    paragraphs: tuple
    role: str = 'body'
    block = 'text'


@dataclass(frozen=True)
class TableColumn:
    title: str
    unit: str = ''
    right: bool = False   # right aligned
    width: float = None   # percent of the table


@dataclass(frozen=True)
class Table:
    """``rows``: tuples of :class:`Cell`. ``total``: cells of the total row.
    ``units``: the units are a second header row"""
    key: str
    columns: tuple
    rows: tuple
    total: tuple = ()
    units: bool = False
    style: str = ''       # CSS class of the table besides its key
    block = 'table'


@dataclass(frozen=True)
class Row:
    """A named value of :class:`KeyValues`; ``heading``: a row that names
    the ones after it"""
    caption: str
    cell: Cell = Cell()
    heading: bool = False


@dataclass(frozen=True)
class KeyValues:
    """Numbered list of named values"""
    rows: tuple
    block = 'keyvalues'


@dataclass(frozen=True)
class Graphs:
    """Graphs side by side: ``(title, text, Figure)`` entries"""
    entries: tuple
    block = 'graphs'


@dataclass(frozen=True)
class Sheet:
    """A drawing on a page of the size of its sheet, or of the report paper
    (ADR 0073). ``frame``: :class:`.sheetsize.Frame` of the page. ``area``:
    printed size of the drawing area of the sheet, mm, marked at its corners.
    ``width`` and ``height``: printed size of the drawing, mm; ``scale``: of
    the drawing, below 1 when it is fitted to the report paper or reduced to
    fit its frame. ``box``: ``(x, y, width, height)``
    of the legend box over the drawing, mm, or None for the legend on the next
    page. ``legend``: ``(Figure or None, words)`` entries; ``ident``: drawing
    number and revision; ``notice``: words after the title when the drawing
    is not at full size. ``text``, ``anchor`` and ``level`` as for a :class:`Heading`, as it
    has an entry in the table of contents."""
    text: str
    anchor: str
    figure: Figure
    width: float
    height: float
    frame: object = None
    area: tuple = None
    scale: float = 1
    box: tuple = None
    legend: tuple = ()
    note: str = ''
    ident: str = ''
    notice: str = ''
    level: int = 3
    block = 'sheet'

    @property
    def page(self):
        """Page style of the stylesheet"""
        return self.frame.page if self.frame is not None else ''


@dataclass(frozen=True)
class Signatures:
    """Signature blocks: ``(caption, name)`` pairs"""
    entries: tuple
    block = 'signatures'

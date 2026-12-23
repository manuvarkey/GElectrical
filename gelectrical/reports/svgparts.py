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

"""SVG parts that the drawings of the network graphs share
(:mod:`.powerdiagram` and :mod:`.earthdiagram`): symbols, captions and
colours."""

import html
from typing import NamedTuple

TITLE_CHAR, LINE_CHAR = 7.4, 6.3   # estimated character widths of the captions (px)
LINE_STEP = 13                     # distance between two caption lines

OTHER_COLOUR = '#5f5f65'   # a voltage level without a colour of its own
ABSENT = '#9ca3af'         # open, out of service or not there


class Drawing(NamedTuple):
    """A finished drawing: the content of the ``<svg>`` element, its size and
    the x where the page opens (the first supply)"""
    body: str
    width: int
    height: int
    root: int


class Symbol(NamedTuple):
    """Symbol in a box of -16..16, drawn with the line colour of the item.
    ``lead`` is the wire from the symbol down to the edge of the box, where a
    drawing may leave it out."""
    caption: str   # in the legend
    shape: str
    lead: str = ''


_WIRE = '<path d="M0 -16V-9M0 9V16"/>'
_LEAD = '<path d="M0 13V16"/>'
SYMBOLS = {
    'grid': Symbol('Supply grid',
        '<rect x="-13" y="-13" width="26" height="26"/><path d="M-13 0 0 -13M-13 13 13 -13M0 13 13 0'
        'M-13 0 0 13M-13 -13 13 13M0 -13 13 0" stroke-width="1"/>', _LEAD),
    'generator': Symbol('Generator', '<circle r="13"/><text class="glyph" y="5">G</text>', _LEAD),
    'inverter': Symbol('Static generator',
        '<rect x="-13" y="-13" width="26" height="26"/><path d="M-13 13 13 -13M-9 -6h7"/>'
        '<path d="M2 7q2.5 -5 5 0t5 0"/>', _LEAD),
    'trafo': Symbol('Transformer', '<circle cy="-5" r="8.5"/><circle cy="5" r="8.5"/><path d="M0 -16V-13.5M0 13.5V16"/>'),
    'trafo3w': Symbol('Three winding transformer',
        '<circle cy="-6" r="7.5"/><circle cx="-5" cy="4" r="7.5"/>'
        '<circle cx="5" cy="4" r="7.5"/><path d="M0 -16V-13.5"/>'),
    'cable': Symbol('Cable', '<path d="M0 -16V16"/><path d="M-5 -10h10l-5 6zM-5 10h10l-5 -6z" class="solid"/>'),
    'overhead': Symbol('Overhead line', '<path d="M0 -16V16M-8 -7H8M-8 0H8"/><path d="M-6 -7v3M6 -7v3M-6 0v3M6 0v3"/>'),
    'busway': Symbol('Bus trunking', '<path d="M0 -16V16M-6 -12V12M6 -12V12M-6 -12l-4 -3M6 -12l4 -3M-6 12l-4 3M6 12l4 3"/>'),
    'breaker': Symbol('Circuit breaker', '<path d="M0 -16V-8M0 16V8L-8 -7M-4 -12 4 -4M4 -12 -4 -4"/>'),
    'switch': Symbol('Switch', '<path d="M0 -16V-8M-5 -8H5M0 16V8L-8 -7"/>'),
    'fuse': Symbol('Fuse', '<rect x="-5" y="-10" width="10" height="20"/><path d="M0 -16V16"/>'),
    'contactor': Symbol('Contactor', '<path d="M0 -16V-8M0 16V8L-8 -7M-5 -8a5 5 0 0 0 10 0"/>'),
    'load': Symbol('Load', '<path d="M0 -16V-6M-9 -6H9L0 11z"/>'),
    'motor': Symbol('Motor', '<circle r="13"/><text class="glyph" y="5">M</text><path d="M0 -16V-13"/>'),
    'shunt': Symbol('Shunt or capacitor', '<path d="M0 -16V-3M-9 -3H9M-9 3H9M0 3V12M-6 12H6"/>'),
    'ward': Symbol('Ward equivalent',
        '<rect x="-12" y="-10" width="24" height="20"/><text class="glyph" y="5">W</text>'
        '<path d="M0 -16V-10"/>'),
    'impedance': Symbol('Impedance', '<rect x="-6" y="-10" width="12" height="20" class="solid"/>' + _WIRE),
    'other': Symbol('Other element', '<rect x="-10" y="-10" width="20" height="20"/>' + _WIRE),
}


def escape(text):
    return html.escape(str(text), quote=True)


def caption_width(item):
    """Estimated width of the ``title`` and ``lines`` of an item"""
    return max([len(item.title)*TITLE_CHAR] + [len(line)*LINE_CHAR for line in item.lines])


def caption(x, y, item):
    """The title of an item at ``y``, with its lines below"""
    title = '<text class="title" x="%.1f" y="%.1f">%s</text>' % (x, y, escape(item.title))
    return title + ''.join('<text class="line" x="%.1f" y="%.1f">%s</text>' % (x, y + LINE_STEP*(i + 1), escape(line))
                           for i, line in enumerate(item.lines))


def aria_label(item):
    """Text of an item for a screen reader"""
    return escape('. '.join([item.title, *item.lines]))


def level_colours(levels, palette):
    """``{level: colour}``: the colours of the palette in order, then one grey"""
    return {level: palette[i] if i < len(palette) else OTHER_COLOUR for i, level in enumerate(levels)}

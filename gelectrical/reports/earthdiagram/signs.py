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

"""Colours and small signs of the earth diagram, shared by the drawing and its
legend."""

from ..svgparts import SYMBOLS, escape

# Thickness of the two bars of a node, the same as in graph/earth.css
BAR_WIDTH, PE_WIDTH = 5, 2.6

# Colours. The voltage levels colour the phases only, and leave out the green
# and brown of the earthing parts.
VOLTAGE_COLOURS = ('#2563eb', '#7c3aed', '#db2777', '#0891b2')
RETURN, LINK, NEUTRAL, SOIL, BREAK = '#15803d', '#b45309', '#334155', '#78350f', '#dc2626'

RESISTOR = 'v-2l-5 -2l10 -4l-10 -4l10 -4l-10 -4l5 -2v-2'   # 24 px, from the bottom up


def box(x, y, colour):
    """Impedance on a conductor that runs down"""
    return '<rect x="%.1f" y="%.1f" width="10" height="20" fill="#fff" stroke="%s" stroke-width="2"/>' % (x - 5, y - 10, colour)


def flat_box(x, y, colour):
    """Impedance on a conductor that runs across, from x"""
    return '<rect x="%.1f" y="%.1f" width="20" height="10" fill="#fff" stroke="%s" stroke-width="2"/>' % (x, y - 5, colour)


def arrow(x, y, text, colour):
    """Arrow with the name of the other end of a connection"""
    return ('<path d="M%.1f %.1fl9 5l-9 5z" fill="#fff" stroke="%s" stroke-width="1.6"/><text class="line" x="%.1f" y="%.1f">%s</text>'
            % (x, y - 5, colour, x + 14, y + 4, escape(text)))


def hexagon(x, y):
    """Impedance of an earth link"""
    return '<path d="M%.1f %.1fl5 -6h14l5 6l-5 6h-14z" fill="#fff" stroke="%s" stroke-width="2"/>' % (x - 12, y, LINK)


def earth_sign(x, y):
    """Symbol of the remote earth"""
    return '<path class="earth" d="M%.1f %.1fh20m-16 4.5h12m-8 4.5h4" stroke="%s"/>' % (x - 10, y, SOIL)


def gap(x, y):
    """Mark of a conductor that ends here without a connection"""
    return '<path class="break" d="M%.1f %.1fl8 8m0 -8l-8 8" stroke="%s"/>' % (x - 4, y - 4, BREAK)


def source_symbol(symbol, colours):
    """Symbol of a source. A transformer has a colour per winding"""
    if symbol == 'trafo':
        return ('<circle cy="-6" r="10" stroke="%s"/><circle cy="6" r="10" stroke="%s"/>' % tuple(colours[:2]))
    if symbol == 'trafo3w':
        return ('<circle cy="-7" r="8.5" stroke="%s"/><circle cx="-5.5" cy="5" r="8.5" stroke="%s"/>'
                '<circle cx="5.5" cy="5" r="8.5" stroke="%s"/>' % tuple(colours[:3]))
    return SYMBOLS[symbol].shape

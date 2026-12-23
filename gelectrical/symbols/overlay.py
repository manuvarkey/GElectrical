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

"""Results over a drawing (ADR 0067, ADR 0071 D6): where the coloured boxes and
the badges with the values go on each sheet, for the application and the
report, and their SVG for the report. The values are made by
:mod:`gelectrical.model.resultoverlay`."""

from collections import namedtuple
from xml.sax.saxutils import escape

from ..core import style
from ..model import resultoverlay
from .text import POINTS_TO_UNITS

# A box on a sheet, in drawing units
Place = namedtuple('Place', 'page x y width height')
MARGIN = 3        # of a box around its element
NODE_GAP = 5      # between a node and its badge
# Elements that belong to one node and take its colour
NODE_ELEMENT_CODES = ('element_wire', 'element_busbar')


def badge_font_size():
    """Text size of a badge in drawing units: that of the element text"""
    return style.SCHEM_FONT_SIZE*POINTS_TO_UNITS


def node_members(network, gnode):
    """Keys of the wires and busbars of a node"""
    return sorted({key for key in network.gnode_element_mapping.get(gnode, ())
                   if network.base_elements[key].code in NODE_ELEMENT_CODES})


def node_places(network, gnode):
    """``[(page, x, y)]``: one point of a node on each of its sheets"""
    first = {}
    for port in sorted(network.port_mapping_inverted.get(gnode, ()), key=str):
        if len(port) == 3 and 0 <= port[0] < len(network.drawing_models):
            first.setdefault(port[0], port)
    return list(first.values())


def _box(network, key):
    """The box around an element"""
    x, y, width, height = network.base_elements[key].get_dimensions()
    return Place(key[0], x - MARGIN, y - MARGIN, max(width, 0) + 2*MARGIN, max(height, 0) + 2*MARGIN)


def places(overlay, key, network):
    """``(boxes, badges)`` of one value of an overlay. Captions stand to the
    right of the symbols, so a node has its badge on the left, and an element
    on the bottom edge of its own box (never on a neighbour)."""
    size = badge_font_size()
    height = size*1.5
    # Width estimated from the text: the sign, the text and a small gap
    width = height + len(overlay.entries[key]['text'])*size*0.6 + size*0.3
    if overlay.over == resultoverlay.NODE:
        return ([_box(network, member) for member in node_members(network, key)],
                [Place(page, x - NODE_GAP - width, y - height/2, width, height)
                 for page, x, y in node_places(network, key)])
    box = _box(network, key)
    return [box], [Place(key[0], max(box.x, box.x + box.width - width), box.y + box.height - height/2, width, height)]


# Signs that tell the states apart without colour: the path of each in a box of 10 x 10
STATE_SIGNS = {resultoverlay.OVER: 'M2 2 L8 8 M8 2 L2 8', resultoverlay.NEAR: 'M5 1 V6 M5 8.4 V9',
               resultoverlay.UNKNOWN: 'M2 5 H8', resultoverlay.OK: 'M1.5 5.5 L4 8 L8.5 2'}

# SVG for print --------------------------------------------------------------------

STATE_COLORS = {resultoverlay.OVER: '#a61b1b', resultoverlay.NEAR: '#8a5300', resultoverlay.UNKNOWN: '#4f6070',
                resultoverlay.OK: '#1b6e3c'}
# One hue from light to dark, lowest band first
BAND_COLORS = ('#9dbfe0', '#72a3d1', '#4a86bf', '#2b679f', '#134a7c')


def entry_color(entry):
    return STATE_COLORS[entry['state']] if entry['state'] else BAND_COLORS[entry.get('band', 0)]


def sign_svg(state, color, x=0, y=0, size=16):
    """The coloured square of a value with the sign of its state (none for a
    value without a limit)"""
    sign = STATE_SIGNS.get(state)
    return ('<g transform="translate(%.2f %.2f) scale(%.4f)"><rect x="2" y="2" width="12" height="12" rx="3" fill="%s"/>'
            % (x, y, size/16, color)
            + ('<path transform="translate(3 3)" d="%s" fill="none" stroke="#ffffff" stroke-width="2" '
               'stroke-linecap="round"/>' % sign if sign else '') + '</g>')


def overlay_svg(overlay, network, page):
    """SVG of the values of an overlay on one sheet, and the places it takes"""
    boxes, badges, used = [], [], []
    size = badge_font_size()
    for key, entry in overlay.entries.items():
        color = entry_color(entry)
        around, labels = places(overlay, key, network)
        for place in around:
            if place.page == page:
                used.append(place)
                boxes.append('<rect x="%.2f" y="%.2f" width="%.2f" height="%.2f" rx="4" fill="%s" fill-opacity="0.15" '
                             'stroke="%s" stroke-width="1.5"/>' % (*place[1:], color, color))
        for place in labels:
            if place.page == page:
                used.append(place)
                badges.append('<rect x="%.2f" y="%.2f" width="%.2f" height="%.2f" rx="%.2f" fill="#ffffff" stroke="%s"/>'
                              % (*place[1:], place.height/4, color)
                              + sign_svg(entry['state'], color, place.x, place.y, place.height)
                              + '<text x="%.2f" y="%.2f" font-size="%.2f">%s</text>'
                              % (place.x + place.height, place.y + place.height/2 + size*0.36, size, escape(entry['text'])))
    # Badges above all boxes, so that no value is covered
    return ''.join(boxes + badges), used


def legend(overlay):
    """``[(state or None, colour, words)]`` of the states and ranges in use"""
    states = {entry['state'] for entry in overlay.entries.values()}
    return ([(state, STATE_COLORS[state], overlay.words[state]) for state in resultoverlay.STATE_ORDER if state in states]
            + [(None, color, text) for color, text in zip(BAND_COLORS, overlay.bands)])

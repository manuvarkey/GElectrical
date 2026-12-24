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

"""Earthing overlay of a sheet (ADR 0037, 0047, 0072): the regions of the
earthing systems, a badge at each connection to an earth network and a mark at
each open end of a return conductor. What is connected comes from
``model/earthnetworkview.py``; the places of the badges are used by the drawing
and by the report, which also draws them as SVG."""

from collections import namedtuple
from xml.sax.saxutils import escape

from ..model import earthnetworkview
from .overlay import Place, badge_font_size

PAD, EDGE = 6, 1.5   # of a region around its elements, drawing units
BADGE_GAP = 3        # between an element and its badges
# Colour of each earthing system in print, and its light tint under the drawing
SYSTEM_COLORS = {'TN-S': ('#2563eb', '#dbe5fc'), 'TN-C': ('#d97706', '#f9e9d5'), 'TN-C-S': ('#16a34a', '#d8f0e0'),
                 'TT': ('#7c3aed', '#e8dffc'), 'IT': ('#db2777', '#fadcea')}
BADGE_COLOR, OPEN_COLOR = '#1f2933', '#b45309'

# ``label``: the designation, ``name``: the network. The label is on a filled
# block of ``tag_width`` at the left of ``place``.
Badge = namedtuple('Badge', 'connection label name place tag_width')


def label_of(connection):
    """RB, RE, RA or PE, E if the voltage is not known; with the winding of a
    three-winding transformer (``LV RB``)"""
    label = connection.designation or 'E'
    return '%s %s' % (connection.winding.upper(), label) if connection.winding else label


def network_badges(network, connections, names):
    """:class:`Badge` of each connection, beside the right edge of its element,
    one row for each. ``names``: ``{uid: name}`` of the earth networks"""
    size = badge_font_size()
    pad, height, letter = size*0.45, size*1.5, size*0.62   # widths are estimated from the text size
    badges, rows = [], {}
    for item in connections:
        x, y, width, _height = network.base_elements[item.ekey].get_dimensions()
        row = rows[item.ekey] = rows.get(item.ekey, -1) + 1
        label, name = label_of(item), names[item.network]
        tag = len(label)*letter + 2*pad
        badges.append(Badge(item, label, name, Place(
            item.ekey[0], x + max(width, 0) + BADGE_GAP, y + row*(height + 2), tag + len(name)*letter*0.92 + 2*pad, height), tag))
    return badges


# SVG for print --------------------------------------------------------------------

def _rect(box, grow, color):
    x, y, width, height = box
    return '<rect x="%.2f" y="%.2f" width="%.2f" height="%.2f" rx="%.2f" fill="%s"/>' % (
        x - grow, y - grow, width + 2*grow, height + 2*grow, grow, color)


def _tag(place, text, color):
    """White text on a filled block"""
    size = badge_font_size()
    return ('<rect x="%.2f" y="%.2f" width="%.2f" height="%.2f" rx="%.2f" fill="%s"/>' % (*place[1:], place.height/4, color)
            + _text(place.x + place.width/2, place, size, '#ffffff', text, ' font-weight="bold"'))


def _text(x, place, size, color, text, more=''):
    return '<text x="%.2f" y="%.2f" font-size="%.2f" text-anchor="middle" fill="%s"%s>%s</text>' % (
        x, place.y + place.height/2 + size*0.36, size, color, more, escape(text))


def _regions_svg(network, earthing, page):
    """``(below, above, places, systems)`` of the regions on a sheet"""
    regions, region_of = earthnetworkview.element_regions(network, earthing)
    boxes = [{} for _region in regions]
    for ekey, region in region_of.items():
        if region is not None and ekey[0] == page:
            x, y, width, height = network.base_elements[ekey].get_dimensions()
            boxes[region][ekey] = (x, y, max(width, 0), max(height, 0))
    below, above, places, systems = [], [], [], set()
    size = badge_font_size()
    for (_zone, origin), found in zip(regions, boxes):
        if not found:
            continue
        system = earthing.element_system(next(iter(found)))
        systems.add(system)
        color, tint = SYSTEM_COLORS[system]
        # All larger boxes first and the smaller ones on them: what is left of
        # the larger ones is one outline around the region
        below += [_rect(box, PAD + EDGE, color) for box in found.values()]
        below += [_rect(box, PAD, tint) for box in found.values()]
        places += [Place(page, x - PAD - EDGE, y - PAD - EDGE, width + 2*(PAD + EDGE), height + 2*(PAD + EDGE))
                   for x, y, width, height in found.values()]
        # The system is also named, to be read without colour: at the element
        # that sets it, or at the highest one if that is on another sheet
        x, y = (found[origin] if origin in found else min(found.values(), key=lambda box: (box[1], box[0])))[:2]
        width = (len(system)*0.62 + 0.9)*size
        place = Place(page, x - PAD - EDGE - width, y, width, size*1.5)
        above.append(_tag(place, system, color))
        places.append(place)
    return below, above, places, systems


def _open_end_svg(x, y):
    return ('<circle cx="%.2f" cy="%.2f" r="5" fill="none" stroke="%s" stroke-width="1.5"/>'
            '<path d="M%.2f %.2f l6 6 m0 -6 l-6 6" stroke="%s" stroke-width="1.5"/>'
            % (x, y, OPEN_COLOR, x - 3, y - 3, OPEN_COLOR))


EarthingDrawing = namedtuple('EarthingDrawing', 'below above places legend')


def earthing_drawing(network, earthing, earth_networks, page):
    """:class:`EarthingDrawing` of a sheet: SVG under and over the elements, the
    places it takes and ``[(SVG of 16 x 16, words)]`` of what is on it"""
    below, above, places, systems = _regions_svg(network, earthing, page)
    legend = [('<rect x="1.5" y="1.5" width="13" height="13" rx="3" fill="%s" stroke="%s" stroke-width="1.5"/>'
               % (SYSTEM_COLORS[system][1], SYSTEM_COLORS[system][0]), system)
              for system in SYSTEM_COLORS if system in systems]
    # Badges of the earth networks
    size = badge_font_size()
    connections = earthnetworkview.connections(network, earthing, earth_networks)
    names = {uid: item['name'] for uid, item in earth_networks.items()}
    for badge in network_badges(network, connections, names):
        place = badge.place
        if place.page != page:
            continue
        places.append(place)
        above.append('<rect x="%.2f" y="%.2f" width="%.2f" height="%.2f" rx="%.2f" fill="#ffffff" stroke="%s"/>'
                     % (*place[1:], place.height/4, BADGE_COLOR)
                     + _tag(place._replace(width=badge.tag_width), badge.label, BADGE_COLOR)
                     + _text(place.x + (badge.tag_width + place.width)/2, place, size, BADGE_COLOR, badge.name))
    # Open ends of return conductors
    ends = [position for ekey, found in earthnetworkview.open_ends(network).items() if ekey[0] == page
            for _end, position in found]
    for x, y in ends:
        above.append(_open_end_svg(x, y))
        places.append(Place(page, x - 6, y - 6, 12, 12))
    if ends:
        legend.append((_open_end_svg(8, 8), 'Protective conductor not connected at this end'))
    return EarthingDrawing(''.join(below), ''.join(above), places, legend)

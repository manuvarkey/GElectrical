#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
# gElectrical
# An electrical network analysis program
# Copyright (C) 2026 Manu Varkey <manuvarkey@gmail.com>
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
# along with this program.  If not, see <https://www.gnu.org/licenses/>.

"""Section through the soil of an earthing layout: the soil layers with their
values and the electrodes in them, for the design data and the report
(ADR 0102). It is described in the layer format of the schematic symbols
(:mod:`gelectrical.symbols.scene`), so that any view can draw it.

Depths are to scale. Horizontally the layout is made narrower to fit."""

from ...core import constants
from ...core.fields import get_field_dict
from ...symbols import scene
from . import backfill, geometry, measurements
from .layout import LAYOUT_FIELDS, SOIL_PROJECT, fields_of, is_layered, plain, soil_text

# Sizes in drawing units, about 1 px on the screen
WIDTH = 300.0
HEIGHT = 176.0
EDGE = 2.0                  # above the ground surface
MARGIN = 6.0                # beside the texts
LEFT, RIGHT = 88.0, 232.0   # the electrodes are between these, the texts beside them
TEXT_SIZE = 7.5             # pt
TEXT_HEIGHT = 14.0          # room for one line
DOT = 1.8                   # radius of a conductor that is seen from its end
BACKFILL_WIDTH = 7.0        # least width of a backfill


def fields(layout, ground, values):
    """Fields of the design data for the inspector, as :func:`.layout.fields_of`, with a message under the choice of the
    soil and the section below the soil values"""
    result = {}
    for code, field in fields_of(LAYOUT_FIELDS, values).items():
        result[code] = field
        if code == 'layer_depth':
            result['measurements'] = dict(
                get_field_dict('data', 'Measured soil', '', '', status_inactivate=False,
                               tooltip='Readings of the four-pin test (Wenner), and the two soil layers found from them.'),
                message=measurements.origin(layout))
            result['soil_section'] = dict(
                get_field_dict('drawing', 'Section through the soil', '', None,
                               tooltip='Depths are to scale, horizontal distances are not.'),
                drawing=drawing(layout, ground),
                message={'status': 'info', 'text': reach_text(layout, ground)} if is_layered(ground) else None)
    result['soil']['message'] = _soil_message(values, ground)
    return result


def _soil_message(values, ground):
    if values['soil'] == SOIL_PROJECT:
        text = '%s Ω·m, from the Earthing page of the project settings.' % plain(ground.rho)
    elif is_layered(ground) and ground.rho == ground.rho_lower:
        text = 'Both layers have the same resistivity, so the soil is uniform.'
    elif is_layered(ground):
        text = 'For this layout only. Line impedances use the project value.'
    else:
        return None
    return {'status': 'info', 'text': text}


def reach_text(layout, ground):
    """How many electrodes reach the lower layer"""
    count = len(layout['electrodes'])
    reach = sum('lower' in geometry.layers(item, ground) for item in layout['electrodes'])
    if not count:
        return 'There are no electrodes yet.'
    if not reach:
        return 'No electrode reaches the lower layer.'
    if reach == count:
        return 'All electrodes reach the lower layer.' if count > 1 else 'The electrode reaches the lower layer.'
    return '%d of %d electrodes reach the lower layer.' % (reach, count)


def drawing(layout, ground):
    """``{'x', 'y', 'width', 'height', 'layers', 'description'}``: the drawing with its size in drawing units and a
    description for screen readers"""
    # Step 1: vertical scale, down to a little below the lowest electrode and the upper layer
    bodies = [found for found in map(backfill.backfill_body, layout['electrodes']) if found]
    lowest = max([geometry.depths(item)[1] for item in layout['electrodes']] + [found.bottom for found in bodies], default=0.0)
    bottom = 1.25*max(lowest, ground.layer_depth or 0.0, 1.0)
    # In a thin upper layer there is no room for a text: its value goes above the ground, its depth below the boundary
    thin = is_layered(ground) and HEIGHT*ground.layer_depth/bottom < TEXT_HEIGHT + EDGE
    surface = TEXT_HEIGHT + EDGE if thin else EDGE
    scale = (HEIGHT - surface)/bottom

    # Step 2: the soil with its values
    models = []
    if is_layered(ground):
        boundary = surface + scale*ground.layer_depth
        models += [('schem', [_area(surface, boundary)], 'area-1'), ('schem', [_area(boundary, HEIGHT)], 'area-2')]
        texts = [_text(MARGIN, 0 if thin else (surface + boundary - TEXT_HEIGHT)/2, _ohm_m(ground.rho)),
                 _text(MARGIN, max((boundary + HEIGHT - TEXT_HEIGHT)/2, boundary + 1), _ohm_m(ground.rho_lower)),
                 _text(WIDTH - MARGIN, boundary + 1 if thin else boundary - TEXT_HEIGHT, plain(ground.layer_depth) + ' m',
                       'right')]
        edge = [_line((0, boundary), (WIDTH, boundary), 'thin', [4, 3])]
    else:
        models.append(('schem', [_area(surface, HEIGHT)], 'area-1'))
        texts = [_text(MARGIN, (surface + HEIGHT - TEXT_HEIGHT)/2, _ohm_m(ground.rho))]
        edge = []
    models.append(('schem', edge + [_line((0, surface), (WIDTH, surface), 'thick')], 'normal'))

    # Step 3: the backfill, and the electrodes in the colours of their earth networks
    models += _electrodes(layout, bodies, scale, surface)
    models += [('text', texts, 'normal'),
               ('text', [_text(WIDTH - MARGIN, HEIGHT - TEXT_HEIGHT, 'not to scale', 'right')], 'inactive')]
    description = 'Section through the soil. %s.' % soil_text(ground)
    if is_layered(ground):
        description += ' ' + reach_text(layout, ground)
    if bodies:
        description += ' %d of %d electrodes have backfill.' % (len(bodies), len(layout['electrodes']))
    return {'x': 0, 'y': 0, 'width': WIDTH, 'height': HEIGHT, 'layers': scene.model_layers(models),
            'description': description}


def _electrodes(layout, bodies, scale, surface):
    """Models of the electrodes and of their backfill (``bodies``), seen along the shorter side of the layout"""
    parts = [(item['network'], part) for item in layout['electrodes'] for part in geometry.parts(item)]
    if not parts:
        return []
    ranges = []
    for axis in (0, 1):
        values = [point[axis] for _uid, part in parts for point in geometry.points(part)]
        ranges.append((min(values), max(values)))
    axis = max((0, 1), key=lambda k: ranges[k][1] - ranges[k][0])
    low, high = ranges[axis]
    # A small layout has the same scale in both directions, a wide one is made to fit
    across = min(scale, (RIGHT - LEFT)/(high - low)) if high > low else scale
    shift = (LEFT + RIGHT)/2 - across*(low + high)/2

    shapes = {}
    for uid, part in parts:
        places = [(shift + across*point[axis], surface - scale*point[2]) for point in geometry.points(part)]
        x0, x1 = min(x for x, _y in places), max(x for x, _y in places)
        y0, y1 = min(y for _x, y in places), max(y for _x, y in places)
        # Conductors behind each other fall on one another: each is drawn once
        shapes.setdefault(uid, {})[tuple(round(v, 1) for v in (x0, y0, x1, y1))] = None
    # The backfill is behind the metal, and wide enough to be seen beside it
    boxes = {}
    for found in bodies:
        x0, x1 = (shift + across*found.plan.bounds[k] for k in (axis, axis + 2))
        spare = max(0.0, BACKFILL_WIDTH - (x1 - x0))/2
        # What is above the ground is an error, which the calculation reports
        boxes[tuple(round(v, 1) for v in (x0 - spare, surface + scale*max(found.top, 0.0), x1 + spare,
                                          surface + scale*max(found.bottom, 0.0)))] = None
    models = [('schem', [('RECT', (_m(x0), _m(y0)), _m(x1 - x0), _m(max(y1 - y0, 1.0)), True, []) for x0, y0, x1, y1 in boxes],
               'area-3')] if boxes else []
    return models + [('schem', [_shape(*box) for box in shapes[uid]], scene.series_tone(layout['networks'].index(uid)))
                     for uid in layout['networks'] if uid in shapes]


def _shape(x0, y0, x1, y1):
    """A conductor or plate that covers this box"""
    if x1 - x0 < 1 and y1 - y0 < 1:
        return ('CIRCLE', (_m(x0), _m(y0)), _m(DOT), True, [])
    if x1 - x0 < 1 or y1 - y0 < 1:
        return _line((x0, y0), (x1, y1), 'thick')
    return ('RECT', (_m(x0), _m(y0)), _m(x1 - x0), _m(y1 - y0), True, [])


def _m(value):
    # The models of the symbols are in multiples of M
    return value/constants.M


def _line(start, end, width, dash=()):
    return ('LINE', tuple(map(_m, start)), tuple(map(_m, end)), list(dash), width)


def _area(top, bottom):
    return ('RECT', (0, _m(top)), _m(WIDTH), _m(bottom - top), True, [])


def _text(x, y, text, alignment='left'):
    return ((_m(x), _m(y)), text, True, TEXT_SIZE, constants.SCHEM_FONT_WEIGHT, alignment)


def _ohm_m(value):
    return plain(value) + ' Ω·m'

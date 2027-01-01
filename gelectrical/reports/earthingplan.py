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

"""Printed plan of an earthing layout (ADR 0080): electrodes, outlines and a
voltage map in colour bands, as an SVG image with a scale in metres.

What is drawn comes from :mod:`gelectrical.design.earthing`; this module only
draws it. All sizes in the image are in points (1/72 inch)."""

import base64
import math
from html import escape

import numpy as np
import shapely
from shapely import affinity

from ..core import style
from ..design.earthing import backfill, geometry, styles
from ..design.earthing.layout import OUTLINE_KINDS
from ..symbols import scene

# Colours of the earth networks in the order of the layout, as on the screen
NETWORK_COLORS = scene.SERIES_COLORS
OTHER_COLOR = '#5f5f65'
INK = '#1f2937'
METAL = '#64748b'       # buildings, equipment and fences without a connection
CHECKED = '#a21caf'     # areas to check
MUTED = '#6b7280'       # names of the outlines
GRID = '#d4d4d8'
BAND_HUE = (37, 99, 235)
OVER_HUE = (185, 28, 28)
BACKFILL = style.COLOR_AREA_3

WIDTH = 480.0           # pt: width of the text on an A4 page
MAX_HEIGHT = 520.0
HALF_PAGE = 300.0       # two plans on a page, with their headings
MARGIN = 2.0            # m around a plan without a map
AXIS = 24.0             # pt for the numbers of the axes
RIGHT = 8.0             # pt for half of the last number
LEGEND = 13.0           # pt for each row of the legend
SIZE = 7.5              # pt, text
POST_GAP = 2.5          # m between the marks of the posts of a fence
HATCH = 6.0             # pt between the lines of the hatching
SYMBOL = 8.0            # pt, side of the symbol of an outline
POSTS = 6.0             # pt: the posts are marked when they are at least this far apart


def network_color(layout, uid):
    """Colour of an earth network; those after the eighth share one"""
    index = layout['networks'].index(uid) if uid in layout['networks'] else len(NETWORK_COLORS)
    return NETWORK_COLORS[index] if index < len(NETWORK_COLORS) else OTHER_COLOR


# Share of the colour (against white) of the bands, from the lowest to the
# highest one, and of a single band; below and above the limit. The highest
# share stays well below the full colour, so that electrodes, contour lines and
# text stay readable on every band. The screen uses the same values (plan.ts)
BAND_SHARES = {False: (0.12, 0.65, 0.35), True: (0.30, 0.70, 0.70)}


def band_colors(bands):
    """Colours of the bands of a map: from light to darker blue, and from
    light to darker red above the limit"""
    colors = []
    for over, hue in ((False, BAND_HUE), (True, OVER_HUE)):
        first, last, single = BAND_SHARES[over]
        count = sum(1 for band in bands if band['over'] == over)
        for k in range(count):
            share = single if count == 1 else first + (last - first)*k/(count - 1)
            colors.append('#%02x%02x%02x' % tuple(round(c*share + 255*(1 - share)) for c in hue))
    return colors


def soil_svg(drawing, font):
    """Section through the soil (:func:`gelectrical.design.earthing.soilsection.drawing`) as an SVG image"""
    width, height = drawing['width'], drawing['height']
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="%g %g %g %g" width="%g" height="%g" font-family="%s">%s</svg>'
            % (drawing['x'], drawing['y'], width, height, width, height, escape(font),
               ''.join(scene.layers_svg(drawing['layers']))))


def _number(value):
    return '%g' % round(value, 2)


def _tick_step(length, room):
    """Round distance between the numbers of an axis ``length`` metres long,
    for at most ``room`` numbers"""
    raw = length/max(room, 1)
    power = 10.0**math.floor(math.log10(raw))
    return next(f*power for f in (1, 2, 5, 10) if f*power >= raw*(1 - 1e-9))


def _text_width(text, bold=False):
    """Estimate of the width of a text (pt); the badges have some room"""
    return len(text)*SIZE*(0.58 if bold else 0.54)


def _badge(x, y, text, color=INK, bold=False):
    """A text in a box, with its lower left corner at (x, y)"""
    width, height = _text_width(text, bold) + 6, SIZE + 4
    return ('<rect x="%.2f" y="%.2f" width="%.2f" height="%.2f" rx="2" fill="#ffffff" stroke="%s" stroke-width="0.6"/>'
            '<text x="%.2f" y="%.2f"%s>%s</text>'
            % (x, y - height, width, height, color, x + 3, y - 3.6, ' font-weight="bold"' if bold else '', escape(text)))


def _fence(d, color, ticks=''):
    """A fence as on the screen: a line with short marks of its posts across it"""
    return ('<path d="%s" fill="none" stroke="%s" stroke-width="1.2" stroke-linejoin="round"/>' % (d, color)
            + ('<path d="%s" fill="none" stroke="%s" stroke-width="0.6"/>' % (ticks, color) if ticks else ''))


def _symbol(x, y, kind):
    """The symbol of a kind of outline in muted colour, upper left corner at (x, y)"""
    return ('<path transform="translate(%.2f %.2f) scale(%.4f)" d="%s" fill="none" stroke="%s" stroke-width="1.8" '
            'stroke-linecap="round" stroke-linejoin="round"/>' % (x, y, SYMBOL/24, styles.SYMBOLS[kind], MUTED))


def _hatching(points, angles):
    """SVG path of the lines of the hatching in a polygon (points in pt)"""
    area = shapely.Polygon(points).buffer(0)
    if area.is_empty:
        return ''
    out = []
    for angle in angles:
        # Horizontal lines over the polygon turned back by the angle
        # (y is downwards, so the angle changes its sign twice)
        turned = affinity.rotate(area, angle, origin=(0, 0))
        x0, y0, x1, y1 = turned.bounds
        rows = np.arange(math.ceil(y0/HATCH), math.floor(y1/HATCH) + 1)*HATCH
        lines = shapely.MultiLineString([[(x0 - 1, y), (x1 + 1, y)] for y in rows]).intersection(turned)
        for line in getattr(affinity.rotate(lines, -angle, origin=(0, 0)), 'geoms', ()):
            if isinstance(line, shapely.LineString):
                (xa, ya), (xb, yb) = line.coords[0], line.coords[-1]
                out.append('M%.2f %.2fL%.2f %.2f' % (xa, ya, xb, yb))
    return ''.join(out)


def _sample(x, y, kind):
    """Sample of a kind of outline for the legend, 14 pt x 8 pt with its upper
    left corner at (x, y): the line of a fence, the symbol of the others"""
    if kind == 'fence':
        return _fence('M%.1f %.1fh14' % (x, y + 4), METAL, 'M%.1f %.1fv4M%.1f %.1fv4' % (x + 4, y + 2, x + 10, y + 2))
    return _symbol(x + 3, y, kind)


def _post_marks(points, gap, size):
    """SVG path of short marks across a fence (points in pt), about ``gap``
    apart; ``size`` is half their length"""
    out = []
    for (xa, ya), (xb, yb) in zip(points, points[1:]):
        length = math.hypot(xb - xa, yb - ya)
        if not length:
            continue
        nx, ny = -(yb - ya)/length*size, (xb - xa)/length*size
        count = max(1, round(length/gap))
        for k in range(count):
            t = (k + 0.5)/count
            x, y = xa + t*(xb - xa), ya + t*(yb - ya)
            out.append('M%.2f %.2fL%.2f %.2f' % (x - nx, y - ny, x + nx, y + ny))
    return ''.join(out)


def _name(x, y, text):
    """Name of an outline in muted text with a white edge, lower left corner at (x, y)"""
    return ('<text x="%.2f" y="%.2f" fill="%s" stroke="#ffffff" stroke-width="2" stroke-linejoin="round" '
            'paint-order="stroke">%s</text>' % (x, y, MUTED, escape(text)))


def _legend(items):
    """``(entries, rows)`` of the legend for ``(mark, text)`` items: ``(x,
    row, mark, text)``"""
    entries, x, row = [], AXIS, 0
    for color, text in items:
        width = 28 + _text_width(text)
        if x + width > WIDTH and entries:
            x, row = AXIS, row + 1
        entries.append((x, row, color, text))
        x += width
    return entries, row + 1


def plan_svg(layout, names, voltage_map=None, font='sans-serif'):
    """SVG text of the plan. ``names``: ``{earth network uid: name}``.
    ``voltage_map``: a map of :func:`gelectrical.design.earthing.voltagemaps.voltage_map`;
    its legend is above the plan, in the same image."""
    # Step 1: the area in metres, the scale and the legend
    if voltage_map is not None:
        spacing = voltage_map['spacing']
        x0, y0 = voltage_map['x0'], voltage_map['y0']
        x1, y1 = x0 + (voltage_map['nx'] - 1)*spacing, y0 + (voltage_map['ny'] - 1)*spacing
    else:
        x0, y0, x1, y1 = geometry.extent(layout) or (0, 0, 10, 6)
        x0, y0, x1, y1 = x0 - MARGIN, y0 - MARGIN, x1 + MARGIN, y1 + MARGIN
    # Over the plan alone: the lines of the outlines; over a map: its colours
    bands = voltage_map['bands'] if voltage_map is not None else []
    colors = band_colors(bands)
    if voltage_map is None:
        used = {item['kind'] for item in layout['outlines']}
        items = [(kind, name) for kind, name in OUTLINE_KINDS.items() if kind in used]
        # The earth networks by their colours: the drawing does not name them
        items += [('network:' + uid, names.get(uid, '')) for uid in layout['networks']]
        if any(backfill.backfill_of(item) for item in layout['electrodes']):
            items.append(('backfill', 'Backfill'))
        entries, rows = _legend(items)
    else:
        entries, rows = _legend([(color, '%.0f – %.0f V' % (band['from'], band['to']) if band['to'] >= 10 else
                                  '%s – %s V' % (_number(band['from']), _number(band['to'])))
                                 for band, color in zip(bands, colors)])
    rows = rows if entries else 0
    top = rows*LEGEND + (3 if rows else 0)
    scale = (WIDTH - AXIS - RIGHT)/(x1 - x0)
    # A plan that nearly fits on half a page is made to fit
    room = HALF_PAGE if scale*(y1 - y0) + AXIS + top <= 1.3*HALF_PAGE else MAX_HEIGHT
    scale = min(scale, (room - AXIS - top)/(y1 - y0))
    width, height = (x1 - x0)*scale, (y1 - y0)*scale

    def px(x):
        return AXIS + (x - x0)*scale

    def py(y):
        return top + (y1 - y)*scale

    def path(points, close=False):
        return 'M' + 'L'.join('%.2f %.2f' % (px(x), py(y)) for x, y in points) + ('Z' if close else '')

    out = ['<svg xmlns="http://www.w3.org/2000/svg" width="%.1fpt" height="%.1fpt" viewBox="0 0 %.1f %.1f" '
           'font-family="%s" font-size="%g" fill="%s">'
           % (width + AXIS + RIGHT, height + AXIS + top, width + AXIS + RIGHT, height + AXIS + top,
              escape("'%s', sans-serif" % font, quote=True), SIZE, INK)]
    for x, row, color, text in entries:
        y = row*LEGEND
        if color in OUTLINE_KINDS:
            out.append(_sample(x, y + 1, color) + '<text x="%.1f" y="%.1f">%s</text>' % (x + 17, y + 7.8, escape(text)))
            continue
        if color.startswith('network:'):
            out.append('<path d="M%.1f %.1fh14" stroke="%s" stroke-width="1.5"/><text x="%.1f" y="%.1f">%s</text>'
                       % (x, y + 5, network_color(layout, color[8:]), x + 17, y + 7.8, escape(text)))
            continue
        color = BACKFILL if color == 'backfill' else color
        out.append('<rect x="%.1f" y="%.1f" width="14" height="8" fill="%s" stroke="%s" stroke-width="0.4"/>'
                   '<text x="%.1f" y="%.1f">%s</text>' % (x, y + 1, color, INK, x + 17, y + 7.8, text))

    # Step 2: the colour bands and the contour lines. A band covers the higher
    # ones too, which are drawn over it
    if voltage_map is not None:
        place = 'translate(%.3f %.3f) scale(%.6f %.6f)' % (px(0), py(0), scale/1000, -scale/1000)
        for band, color in zip(bands, colors):
            if band['path']:
                out.append('<path transform="%s" d="%s" fill="%s" fill-rule="evenodd"/>' % (place, band['path'], color))
        for line in voltage_map['lines']:
            # The width is in millimetres of the plan
            out.append('<path transform="%s" d="%s" fill="none" stroke="%s" stroke-opacity="0.55" stroke-width="%.2f"/>'
                       % (place, line['path'], INK, 0.5*1000/scale))

    # Step 3: grid with the coordinates in metres
    step = _tick_step(max(x1 - x0, y1 - y0), 10)
    lines, texts = [], []
    for value in np.arange(math.ceil(x0/step - 1e-9), math.floor(x1/step + 1e-9) + 1)*step:
        lines.append('M%.2f %.2fV%.2f' % (px(value), top, top + height))
        texts.append('<text x="%.2f" y="%.2f" text-anchor="middle">%s</text>'
                     % (px(value), top + height + 10, _number(value)))
    for value in np.arange(math.ceil(y0/step - 1e-9), math.floor(y1/step + 1e-9) + 1)*step:
        lines.append('M%.2f %.2fH%.2f' % (AXIS, py(value), AXIS + width))
        # The name of the axis is at the top
        if py(value) - top > 14:
            texts.append('<text x="%.2f" y="%.2f" text-anchor="end">%s</text>'
                         % (AXIS - 3, py(value) + 2.5, _number(value)))
    out.append('<path d="%s" stroke="%s" stroke-width="0.4" stroke-opacity="%s" fill="none"/>'
               % (''.join(lines), GRID, 0.5 if voltage_map is not None else 1))
    out.append('<rect x="%.2f" y="%.2f" width="%.2f" height="%.2f" fill="none" stroke="%s" stroke-width="0.6"/>'
               % (AXIS, top + 0.3, width, height - 0.6, INK))
    out += texts
    out.append('<text x="%.2f" y="%.2f" text-anchor="end">X (m)</text><text x="0" y="%.2f">Y (m)</text>'
               % (AXIS + width, top + height + 20, top + 8))

    # Step 4: outlines as on the screen: thin lines with a faint filling and
    # hatching, the symbol of the kind and the typed name in muted colour where
    # they fit, and a fence with marks of its posts. Metal connected to an
    # earth network has the colour of that network. Over a map they are thin
    # lines in one colour only, so that the colours of the map can be seen
    marks = []
    for item in layout['outlines']:
        kind, closed = item['kind'], item['kind'] != 'fence'
        points = [(px(x), py(y)) for x, y in item['points']]
        d = path(item['points'], close=closed)
        dash = ' stroke-dasharray="4 2.5"' if kind == 'area' else ''
        if voltage_map is not None:
            out.append('<path d="%s" fill="none" stroke="%s" stroke-width="0.8" stroke-opacity="0.8"%s/>'
                       % (d, INK, dash))
            continue
        color = (CHECKED if kind == 'area' else network_color(layout, item['network']) if item['network']
                 else METAL)
        if closed:
            out.append('<path d="%s" fill="%s" fill-opacity="0.07" stroke="%s" stroke-width="0.8"%s/>'
                       % (d, color, color, dash))
            if styles.HATCHES[kind]:
                out.append('<path d="%s" stroke="%s" stroke-width="0.4" stroke-opacity="0.25" fill="none"/>'
                           % (_hatching(points, styles.HATCHES[kind]), color))
            left, upper = min(x for x, _y in points), min(y for _x, y in points)
            right, lower = max(x for x, _y in points), max(y for _x, y in points)
            # The symbol inside the upper left corner where it fits, the typed
            # name after it, or above the outline where it does not fit
            room = right - left - SYMBOL - 6
            if room >= 0 and lower - upper >= SYMBOL + 4:
                marks.append(_symbol(left + 2.5, upper + 2.5, kind))
            if item['name'] and room >= _text_width(item['name']):
                marks.append(_name(left + SYMBOL + 4.5, upper + SIZE + 2, item['name']))
            elif item['name']:
                marks.append(_name(left, upper - 2.5, item['name']))
        else:
            ticks = _post_marks(points, POST_GAP*scale, 2.2) if POST_GAP*scale >= POSTS else ''
            out.append(_fence(d, color, ticks))
            if item['name']:
                marks.append(_name(points[0][0] + 4, points[0][1] - 4, item['name']))

    # Step 5: the backfill, seen from above. Over a map it is left out, as it would hide the colours
    for item in layout['electrodes'] if voltage_map is None else ():
        shape = backfill.display(item)
        if shape:
            out.append('<path d="%s" fill="%s"/>' % (''.join(path(piece, close=True) for piece in shape['plan']), BACKFILL))

    # Step 6: electrodes: conductors first, then plates and rods over them.
    # Over a map they are in one colour, as the colours of the networks would
    # mix with those of the map
    points_over = []
    for item in layout['electrodes']:
        color = INK if voltage_map is not None else network_color(layout, item['network'])
        shape = geometry.display(item)
        points = [p[k:k + 2] for p in shape['lines'] for k in (0, 3)] + [p[:2] for plate in shape['plates'] for p in plate]
        d = ''.join(path([p[:2], p[3:5]]) for p in shape['lines'] if p[:2] != p[3:5])
        if d:
            if voltage_map is not None:
                # A white line keeps the conductor apart from the colours of the map
                out.append('<path d="%s" fill="none" stroke="#ffffff" stroke-width="3.2" stroke-linejoin="round"/>' % d)
            out.append('<path d="%s" fill="none" stroke="%s" stroke-width="1.5" stroke-linejoin="round"/>' % (d, color))
        for rod in shape['lines']:
            if rod[:2] == rod[3:5]:
                points_over.append('<circle cx="%.2f" cy="%.2f" r="2.6" fill="%s" stroke="#ffffff" stroke-width="0.7"/>'
                                   % (px(rod[0]), py(rod[1]), color))
        for plate in shape['plates']:
            # Seen from above a vertical plate is only a line: a square marks it
            points_over.append('<path d="%s" fill="none" stroke="%s" stroke-width="1.5"/>'
                               % (path([p[:2] for p in plate], close=True), color))
            x, y = px(sum(p[0] for p in plate)/4), py(sum(p[1] for p in plate)/4)
            points_over.append('<rect x="%.2f" y="%.2f" width="6.4" height="6.4" fill="#ffffff" stroke="%s" '
                               'stroke-width="1.2" transform="rotate(%g %.2f %.2f)"/>'
                               % (x - 3.2, y - 3.2, color, -(item['values'].get('angle') or 0), x, y))
        # Electrodes with a typed name; the earth networks are in the legend
        text = item['values']['name']
        if text:
            x = min(px(min(p[0] for p in points)), AXIS + width - _text_width(text) - 8)
            marks.append(_badge(max(x, AXIS + 1), max(py(max(p[1] for p in points)) - 4, top + SIZE + 5), text,
                                network_color(layout, item['network'])))
    out += points_over + marks

    # Step 7: lines kept for the voltages along them, from A to B, on the plan alone
    for item in layout.get('lines', []) if voltage_map is None else ():
        (xa, ya), (xb, yb) = [(px(x), py(y)) for x, y in item['points']]
        out.append('<path d="M%.2f %.2fL%.2f %.2f" stroke="%s" stroke-width="0.8" stroke-dasharray="4 2"/>'
                   % (xa, ya, xb, yb, MUTED))
        out += [_name(x + 2, y - 2, text) for x, y, text in ((xa, ya, 'A ' + item['name']), (xb, yb, 'B'))]

    # Step 8: the highest value of the map
    if voltage_map is not None and voltage_map['at']:
        x, y = px(voltage_map['at'][0]), py(voltage_map['at'][1])
        text = '%.0f V' % voltage_map['max']
        out.append('<path d="M%.2f %.2fh10M%.2f %.2fv10" stroke="#ffffff" stroke-width="2.8"/>'
                   '<path d="M%.2f %.2fh10M%.2f %.2fv10" stroke="%s" stroke-width="1.3"/>'
                   % (x - 5, y, x, y - 5, x - 5, y, x, y - 5, INK))
        out.append(_badge(min(x + 5, AXIS + width - _text_width(text, True) - 8), max(y - 4, top + SIZE + 5), text, INK,
                          True))
    out.append('</svg>')
    return ''.join(out)


def data_url(svg):
    return 'data:image/svg+xml;base64,' + base64.b64encode(svg.encode('utf-8')).decode('ascii')

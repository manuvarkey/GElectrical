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

from ..design.earthing import geometry
from ..design.earthing.layout import OUTLINE_KINDS

# Colours of the earth networks in the order of the layout, as on the screen
NETWORK_COLORS = ('#2563eb', '#d97706', '#16a34a', '#7c3aed', '#db2777', '#0891b2', '#65a30d', '#9f1239')
OTHER_COLOR = '#5f5f65'
INK = '#1f2937'
GRID = '#d4d4d8'
BAND_HUE = (37, 99, 235)
OVER_COLOR = '#b91c1c'

WIDTH = 480.0           # pt: width of the text on an A4 page
MAX_HEIGHT = 520.0
MARGIN = 5.0            # m around a plan without a map, as in the maps
AXIS = 24.0             # pt for the numbers of the axes


def network_color(layout, uid):
    """Colour of an earth network; those after the eighth share one"""
    index = layout['networks'].index(uid) if uid in layout['networks'] else len(NETWORK_COLORS)
    return NETWORK_COLORS[index] if index < len(NETWORK_COLORS) else OTHER_COLOR


def band_colors(bands):
    """Colours of the bands of a map: one hue from light to dark, and the
    danger colour above the limit"""
    normal = sum(1 for _from, _to, over in bands if not over)
    colors = []
    for k, (_from, _to, over) in enumerate(bands):
        share = 0.4 if normal == 1 else 0.14 + 0.76*k/(normal - 1)
        colors.append(OVER_COLOR if over else '#%02x%02x%02x' % tuple(
            round(c*share + 255*(1 - share)) for c in BAND_HUE))
    return colors


def _number(value):
    return '%g' % round(value, 2)


def _tick_step(length, room):
    """Round distance between the numbers of an axis ``length`` metres long,
    for at most ``room`` numbers"""
    raw = length/max(room, 1)
    power = 10.0**math.floor(math.log10(raw))
    return next(f*power for f in (1, 2, 5, 10) if f*power >= raw*(1 - 1e-9))


def _finer(values, times):
    """``values`` with straight lines between the points, ``times`` points for
    each of the grid, so that the edges of the bands are smooth. Next to a gap
    the nearest point counts."""
    ny, nx = values.shape
    v = np.clip((np.arange(ny*times) + 0.5)/times - 0.5, 0, ny - 1)
    u = np.clip((np.arange(nx*times) + 0.5)/times - 0.5, 0, nx - 1)
    j, i = np.minimum(v.astype(int), ny - 2), np.minimum(u.astype(int), nx - 2)
    fv, fu = (v - j)[:, None], (u - i)[None, :]
    fine = ((values[np.ix_(j, i)]*(1 - fu) + values[np.ix_(j, i + 1)]*fu)*(1 - fv)
            + (values[np.ix_(j + 1, i)]*(1 - fu) + values[np.ix_(j + 1, i + 1)]*fu)*fv)
    nearest = values[np.ix_(np.rint(v).astype(int), np.rint(u).astype(int))]
    return np.where(np.isnan(fine), nearest, fine)


def _band_paths(voltage_map, bands, scale, px, py):
    """One path for each band: rows of the map as thin rectangles"""
    times = max(1, min(4, int(700/voltage_map['nx'])))
    values = _finer(voltage_map['values'], times)
    # Band of each point; -1 where there is no value
    edges = [to for _from, to, _over in bands if to is not None]
    index = np.minimum(np.searchsorted(edges, values), len(bands) - 1)
    index[np.isnan(values)] = -1
    step = voltage_map['spacing']/times
    x0 = voltage_map['x0'] - voltage_map['spacing']/2
    y0 = voltage_map['y0'] - voltage_map['spacing']/2
    size = step*scale
    paths = ['']*len(bands)
    parts = [[] for _band in bands]
    for row in range(index.shape[0]):
        line = index[row]
        # Runs of the same band
        starts = np.flatnonzero(np.r_[True, line[1:] != line[:-1]])
        ends = np.r_[starts[1:], len(line)]
        top = py(y0 + (row + 1)*step)
        for start, end in zip(starts, ends):
            if line[start] >= 0:
                # A little taller, so that no white line shows between the rows
                parts[line[start]].append('M%.2f %.2fh%.2fv%.2fh%.2fz' % (px(x0 + start*step), top, (end - start)*size,
                                                                       size + 0.15, -(end - start)*size))
    for k, items in enumerate(parts):
        paths[k] = ''.join(items)
    return paths


def plan_svg(layout, names, voltage_map=None, bands=(), font='sans-serif'):
    """SVG text of the plan. ``names``: ``{earth network uid: name}``.
    ``voltage_map``: a map of :func:`gelectrical.design.earthing.solver.voltage_map`
    with its ``bands``"""
    # Step 1: the area in metres and the scale
    if voltage_map is not None:
        half, spacing = voltage_map['spacing']/2, voltage_map['spacing']
        x0, y0 = voltage_map['x0'] - half, voltage_map['y0'] - half
        x1, y1 = x0 + voltage_map['nx']*spacing, y0 + voltage_map['ny']*spacing
    else:
        x0, y0, x1, y1 = geometry.extent(layout) or (0, 0, 10, 6)
        x0, y0, x1, y1 = x0 - MARGIN, y0 - MARGIN, x1 + MARGIN, y1 + MARGIN
    scale = min((WIDTH - AXIS)/(x1 - x0), (MAX_HEIGHT - AXIS)/(y1 - y0))
    width, height = (x1 - x0)*scale, (y1 - y0)*scale

    def px(x):
        return AXIS + (x - x0)*scale

    def py(y):
        return (y1 - y)*scale

    def path(points, close=False):
        return 'M' + 'L'.join('%.2f %.2f' % (px(x), py(y)) for x, y in points) + ('Z' if close else '')

    out = ['<svg xmlns="http://www.w3.org/2000/svg" width="%.1fpt" height="%.1fpt" viewBox="0 0 %.1f %.1f" '
           'font-family="%s" font-size="7.5" fill="%s">'
           % (width + AXIS + 1, height + AXIS, width + AXIS + 1, height + AXIS, escape(font, quote=True), INK)]

    # Step 2: the map
    if voltage_map is not None:
        for color, shape in zip(band_colors(bands), _band_paths(voltage_map, bands, scale, px, py)):
            if shape:
                out.append('<path d="%s" fill="%s"/>' % (shape, color))

    # Step 3: grid with the coordinates in metres
    step = _tick_step(max(x1 - x0, y1 - y0), 10)
    lines, texts = [], []
    for value in np.arange(math.ceil(x0/step - 1e-9), math.floor(x1/step + 1e-9) + 1)*step:
        lines.append('M%.2f 0V%.2f' % (px(value), height))
        texts.append('<text x="%.2f" y="%.2f" text-anchor="middle">%s</text>' % (px(value), height + 10, _number(value)))
    for value in np.arange(math.ceil(y0/step - 1e-9), math.floor(y1/step + 1e-9) + 1)*step:
        lines.append('M%.2f %.2fH%.2f' % (AXIS, py(value), AXIS + width))
        texts.append('<text x="%.2f" y="%.2f" text-anchor="end">%s</text>' % (AXIS - 3, py(value) + 2.5, _number(value)))
    out.append('<path d="%s" stroke="%s" stroke-width="0.4" fill="none"/>' % (''.join(lines), GRID))
    out.append('<rect x="%.2f" y="0.3" width="%.2f" height="%.2f" fill="none" stroke="%s" stroke-width="0.6"/>'
               % (AXIS, width, height - 0.6, INK))
    out += texts
    out.append('<text x="%.2f" y="%.2f" text-anchor="end">X (m)</text><text x="0" y="8">Y (m)</text>'
               % (AXIS + width, height + 20))

    # Step 4: outlines and electrodes. Over a map they are in one colour, as
    # the colours of the networks would mix with those of the map
    def color(uid):
        return INK if voltage_map is not None else network_color(layout, uid)

    labels = []
    dashes = {'fence': ' stroke-dasharray="7 2 1.5 2"', 'area': ' stroke-dasharray="3.5 2.5"'}
    for item in layout['outlines']:
        shape = path(item['points'], close=item['kind'] != 'fence')
        stroke = color(item['network']) if item['network'] else INK if voltage_map is not None else OTHER_COLOR
        out.append('<path d="%s" fill="none" stroke="%s" stroke-width="0.9"%s/>'
                   % (shape, stroke, dashes.get(item['kind'], '')))
        labels.append((min(x for x, _y in item['points']), max(y for _x, y in item['points']), 3, 9,
                       item['name'] or OUTLINE_KINDS[item['kind']], False))
    seen = set()
    for item in layout['electrodes']:
        shape = geometry.display(item)
        points = [p[k:k + 2] for p in shape['lines'] for k in (0, 3)] + [p[:2] for plate in shape['plates'] for p in plate]
        rods = [p for p in shape['lines'] if p[:2] == p[3:5]]
        lines = [p for p in shape['lines'] if p[:2] != p[3:5]]
        d = ''.join(path([p[:2], p[3:5]]) for p in lines) + ''.join(
            path([p[:2] for p in plate], close=True) for plate in shape['plates'])
        if d:
            out.append('<path d="%s" fill="none" stroke="%s" stroke-width="1.5" stroke-linejoin="round"/>'
                       % (d, color(item['network'])))
        for rod in rods:
            out.append('<circle cx="%.2f" cy="%.2f" r="2.6" fill="%s" stroke="#ffffff" stroke-width="0.7"/>'
                       % (px(rod[0]), py(rod[1]), color(item['network'])))
        # Each network is named once, at its first electrode
        first = item['network'] not in seen
        seen.add(item['network'])
        text = ' · '.join(filter(None, (names.get(item['network'], '') if first else '', item['values']['name'])))
        if text:
            labels.append((min(p[0] for p in points), max(p[1] for p in points), 3, -4, text, first))

    # Step 5: the highest value of the map
    if voltage_map is not None and voltage_map['at']:
        x, y = px(voltage_map['at'][0]), py(voltage_map['at'][1])
        out.append('<path d="M%.2f %.2fh10M%.2f %.2fv10" stroke="#ffffff" stroke-width="2.6"/>'
                   '<path d="M%.2f %.2fh10M%.2f %.2fv10" stroke="%s" stroke-width="1.2"/>'
                   % (x - 5, y, x, y - 5, x - 5, y, x, y - 5, INK))
        labels.append((*voltage_map['at'], 6, -5, 'Highest %.0f V' % voltage_map['max'], True))
    for x, y, dx, dy, text, strong in labels:
        out.append('<text x="%.2f" y="%.2f" stroke="#ffffff" stroke-width="2" stroke-linejoin="round" '
                   'paint-order="stroke"%s>%s</text>' % (px(x) + dx, py(y) + dy, ' font-weight="bold"' if strong else '',
                                                         escape(text)))
    out.append('</svg>')
    return ''.join(out)


def legend_svg(bands):
    """SVG text of the legend of a map, in one row"""
    out, x = [], 0.0
    for (low, high, over), color in zip(bands, band_colors(bands)):
        text = 'above the limit, %.0f V' % low if over else '%s – %s V' % (_number(low), _number(high))
        out.append('<rect x="%.1f" y="1" width="14" height="8" fill="%s" stroke="%s" stroke-width="0.4"/>'
                   '<text x="%.1f" y="8">%s</text>' % (x, color, INK, x + 17, text))
        x += 26 + 4.2*len(text)
    return ('<svg xmlns="http://www.w3.org/2000/svg" width="%.1fpt" height="11pt" viewBox="0 0 %.1f 11" '
            'font-family="sans-serif" font-size="7.5" fill="%s">%s</svg>' % (x, x, INK, ''.join(out)))


def data_url(svg):
    return 'data:image/svg+xml;base64,' + base64.b64encode(svg.encode('utf-8')).decode('ascii')

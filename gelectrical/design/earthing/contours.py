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

"""Colour bands and contour lines of a voltage map as shapes with straight
edges (ADR 0080). The plan, the 3D view and the report draw the same ones, so
they are sharp at any size.

Coordinates are in metres on the plan, y upwards."""

import contourpy
import numpy as np
import shapely

# The corners of a shape may move by this part of the distance between the
# points of the map, which leaves out points on nearly straight edges
TOLERANCE = 0.04


def _polygons(filled):
    """Shapely polygons of one level of contourpy (``FillType.OuterOffset``)"""
    results = []
    for points, offsets in zip(*filled):
        rings = [points[a:b] for a, b in zip(offsets, offsets[1:]) if b - a >= 4]
        if rings:
            results.append(shapely.Polygon(rings[0], rings[1:]))
    return shapely.union_all(shapely.make_valid(np.array(results, dtype=object))) if results else shapely.Polygon()


def _ring(points, close):
    # Steps from point to point in millimetres are short to write
    steps = np.rint(np.asarray(points)*1000).astype(int)
    if close:
        steps = steps[:-1]
    first, moves = steps[0], np.diff(steps, axis=0)
    moves = moves[np.any(moves != 0, axis=1)]
    text = 'M%d %d' % tuple(first)
    if len(moves):
        text += 'l' + ' '.join('%d %d' % tuple(move) for move in moves)
    return text + ('z' if close else '')


def _path(shape):
    """SVG path (millimetres, y upwards) of polygons or lines"""
    parts = []
    for item in getattr(shape, 'geoms', [shape]):
        if isinstance(item, shapely.Polygon) and not item.is_empty:
            parts += [_ring(ring.coords, True) for ring in (item.exterior, *item.interiors)]
        elif isinstance(item, shapely.LineString) and not item.is_empty:
            parts.append(_ring(item.coords, False))
        elif hasattr(item, 'geoms'):
            parts.append(_path(item))
    return ''.join(parts)


def _longest(shape):
    """Middle of the longest line, where its value is written"""
    lines = [item for item in getattr(shape, 'geoms', [shape]) if isinstance(item, shapely.LineString)]
    line = max(lines, key=lambda item: item.length)
    middle = line.interpolate(0.5, normalized=True)
    return [round(middle.x, 3), round(middle.y, 3)], line.length


def shapes(voltage_map, fields, bands):
    """``(bands, lines)`` for drawing.

    ``fields``: ``[(values, region)]``, the values at every point of the map
    and the part of the plan (shapely polygon, None: all of it) they are for.
    ``bands``: ``[(from, to, over)]`` of :func:`.voltagemaps.map_bands`.

    A band is ``{'from', 'to', 'over', 'path'}``. Its path covers everything
    from ``from`` upwards, also what belongs to the higher bands: they are
    drawn over it in turn, so there is no gap between two bands. A line is
    ``{'value', 'path', 'label' ([x, y]), 'length' (m)}``."""
    spacing = voltage_map['spacing']
    x = voltage_map['x0'] + spacing*np.arange(voltage_map['nx'])
    y = voltage_map['y0'] + spacing*np.arange(voltage_map['ny'])
    everywhere = shapely.box(x[0], y[0], x[-1], y[-1])
    parts = [(contourpy.contour_generator(x, y, values, fill_type=contourpy.FillType.OuterOffset,
                                          line_type=contourpy.LineType.Separate),
              everywhere if region is None else region.intersection(everywhere), region is not None)
             for values, region in fields]
    filled, lines = [], []
    for low, high, over in bands:
        areas, curves = [], []
        for generator, region, clip in parts:
            if low <= 0:
                areas.append(region)
                continue
            area = _polygons(generator.filled(low, np.inf))
            areas.append(area.intersection(region) if clip else area)
            for points in generator.lines(low):
                if len(points) > 1:
                    line = shapely.LineString(points)
                    curves.append(line.intersection(region) if clip else line)
        area = shapely.union_all(areas).simplify(TOLERANCE*spacing)
        filled.append({'from': low, 'to': high, 'over': over, 'path': _path(area)})
        curve = shapely.line_merge(shapely.union_all(curves)) if curves else shapely.LineString()
        curve = curve.simplify(TOLERANCE*spacing)
        if not curve.is_empty and curve.length > 0:
            label, length = _longest(curve)
            lines.append({'value': low, 'path': _path(curve), 'label': label, 'length': round(length, 3)})
    return filled, lines

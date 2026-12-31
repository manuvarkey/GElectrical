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

"""Conductors and plates of electrodes in space (ADR 0080). The calculation
and the drawing both use these, so what is drawn is what is calculated.

Points are ``(x, y, z)`` in metres with z = 0 at the ground surface and
negative below it."""

import math
from dataclasses import dataclass

from . import layout as layouts


@dataclass(frozen=True)
class Line:
    """A straight conductor. ``width``: width of a strip (m), or twice the
    diameter of a round conductor, which has the same resistance as a thin
    strip of that width. ``radius``: of a rod, otherwise None."""
    start: tuple
    end: tuple
    width: float = None
    radius: float = None


@dataclass(frozen=True)
class Plate:
    """A plate. ``normal`` and ``up`` are unit vectors; ``width`` is measured
    at right angles to both."""
    centre: tuple
    width: float
    height: float
    normal: tuple
    up: tuple

    def corners(self):
        n, u = self.normal, self.up
        side = (u[1]*n[2] - u[2]*n[1], u[2]*n[0] - u[0]*n[2], u[0]*n[1] - u[1]*n[0])
        return [tuple(c + a*s*self.width/2 + b*h*self.height/2 for c, s, h in zip(self.centre, side, u))
                for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))]


def is_round(electrode):
    """True for a rod or a round conductor"""
    return electrode['type'] == 'rod' or electrode['values'].get('conductor') == layouts.CONDUCTOR_ROUND


def _conductor_width(values):
    """Width of the strip used for a conductor (m)"""
    if values['conductor'] == layouts.CONDUCTOR_ROUND:
        return 2*values['diameter']/1000
    return values['width']/1000


def parts(electrode):
    """Lines and plates of an electrode"""
    values = electrode['values']
    code = electrode['type']
    if code == 'rod':
        x, y, top = values['x'], values['y'], -values['depth']
        return [Line((x, y, top), (x, y, top - values['length']), radius=values['diameter']/2000)]
    if code == 'strip':
        z, width = -values['depth'], _conductor_width(values)
        points = electrode['points']
        return [Line((*a, z), (*b, z), width=width) for a, b in zip(points, points[1:])]
    angle = math.radians(values['angle'])
    c, s = math.cos(angle), math.sin(angle)
    if code == 'plate':
        centre = (values['x'], values['y'], -values['depth'])
        if values['position'] == layouts.PLATE_VERTICAL:
            # The width runs along the angle on the plan
            normal, up = (-s, c, 0.0), (0.0, 0.0, 1.0)
        else:
            normal, up = (0.0, 0.0, 1.0), (-s, c, 0.0)
        return [Plate(centre, values['width'], values['height'], normal, up)]
    # Mesh: the corner (x, y) stays in place when it is turned
    z, width = -values['depth'], _conductor_width(values)

    def place(u, v):
        return (values['x'] + u*c - v*s, values['y'] + u*s + v*c, z)

    lx, ly, nx, ny = values['length_x'], values['length_y'], values['n_x'], values['n_y']
    return ([Line(place(0, ly*i/(nx - 1)), place(lx, ly*i/(nx - 1)), width=width) for i in range(nx)]
            + [Line(place(lx*i/(ny - 1), 0), place(lx*i/(ny - 1), ly), width=width) for i in range(ny)])


def layers(electrode, soil):
    """Soil layers in which an electrode lies: ``('upper',)``, ``('lower',)`` or both. ``soil``: see :func:`.layout.soil`"""
    if not layouts.is_layered(soil):
        return ('upper',)
    top, bottom = depths(electrode)
    if bottom <= soil.layer_depth:
        return ('upper',)       # also one that lies on the boundary, as in the library
    return ('upper', 'lower') if top < soil.layer_depth else ('lower',)


def depths(electrode):
    """Depth of the highest and of the lowest point of an electrode (m)"""
    # Rounded, because a sum such as 0.1 + 0.2 is not exactly 0.3
    values = [round(-point[2], 6) for part in parts(electrode) for point in points(part)]
    return min(values), max(values)


def points(part):
    """Ends of a line, corners of a plate"""
    return (part.start, part.end) if isinstance(part, Line) else part.corners()


def surface(electrode):
    """Surface of the metal of an electrode (m²), which is that in the soil without backfill: the round surface of a rod or
    round conductor, and both faces of a strip or plate. Ends and edges are
    left out, which is small and on the safe side for the current density."""
    total = 0.0
    round_conductor = electrode['values'].get('conductor') == layouts.CONDUCTOR_ROUND
    for part in parts(electrode):
        if isinstance(part, Plate):
            total += 2*part.width*part.height
            continue
        length = math.dist(part.start, part.end)
        if part.radius is not None:
            total += 2*math.pi*part.radius*length
        elif round_conductor:
            total += math.pi*electrode['values']['diameter']/1000*length
        else:
            total += 2*part.width*length
    return total


def display(electrode):
    """``{'lines': [[x1, y1, z1, x2, y2, z2], ...], 'plates': [[corner, ...],
    ...]}`` for the views"""
    result = {'lines': [], 'plates': []}
    for part in parts(electrode):
        if isinstance(part, Line):
            result['lines'].append([round(v, 4) for v in part.start + part.end])
        else:
            result['plates'].append([[round(v, 4) for v in corner] for corner in part.corners()])
    return result


def electrode_size(layout):
    """The longer side of the area of all electrodes on the plan (m); 0 without any"""
    area = extent(dict(layout, outlines=[]))
    return max(area[2] - area[0], area[3] - area[1]) if area else 0.0


def extent(layout):
    """``(x0, y0, x1, y1)`` of all electrodes and outlines, or None"""
    xs, ys = [], []
    for electrode in layout['electrodes']:
        for part in parts(electrode):
            for x, y, _z in points(part):
                xs.append(x)
                ys.append(y)
    for outline in layout['outlines']:
        xs += [x for x, _y in outline['points']]
        ys += [y for _x, y in outline['points']]
    return (min(xs), min(ys), max(xs), max(ys)) if xs else None


# Places along a line of the voltages along it ------------------------------

# An electrode that is seen from above as a point (a rod) is on the line if it
# is at most this far from it (m)
ROD_REACH = 0.25


def crossings(layout, start, end):
    """Where the plan line from ``start`` to ``end`` ([x, y], m) meets the
    electrodes and outlines, as distances from ``start`` (m):
    ``{'electrodes': [{'uid', 'at'}], 'outlines': [{'uid', 'from', 'to'}]}``.

    An electrode is marked where its conductor or plate crosses the line, a
    rod where it is within :data:`ROD_REACH` of it. A building, equipment or
    area gives the stretches of the line inside it, a fence the points where
    the line crosses it (``from`` equal to ``to``)."""
    import shapely
    line = shapely.LineString([start, end])

    def along(geometry):
        """Distances along the line of the points of ``geometry``"""
        points = shapely.get_coordinates(geometry)
        return sorted({round(line.project(shapely.Point(p)), 3) for p in points})

    # Step 1: electrodes, one mark for each place where they meet the line
    electrodes = []
    for electrode in layout['electrodes']:
        places = set()
        for part in parts(electrode):
            if isinstance(part, Plate):
                shape = shapely.Polygon([c[:2] for c in part.corners()]).buffer(0)
                shape = shape if not shape.is_empty else shapely.LineString([c[:2] for c in part.corners()[:2]])
            elif part.start[:2] == part.end[:2]:
                shape = shapely.Point(part.start[:2]).buffer(ROD_REACH)
            else:
                shape = shapely.LineString([part.start[:2], part.end[:2]])
            met = line.intersection(shape)
            if met.is_empty:
                continue
            # A crossing is one point; a rod or plate on the line is marked at its middle
            places.add(round(line.project(met.centroid), 3) if met.geom_type != 'Point' else along(met)[0])
        electrodes += [{'uid': electrode['uid'], 'at': at} for at in sorted(places)]

    # Step 2: outlines: stretches inside closed ones, crossings of fences
    outlines = []
    for outline in layout['outlines']:
        if outline['kind'] == 'fence':
            for at in along(line.intersection(shapely.LineString(outline['points']))):
                outlines.append({'uid': outline['uid'], 'from': at, 'to': at})
            continue
        inside = line.intersection(shapely.Polygon(outline['points']).buffer(0))
        for piece in getattr(inside, 'geoms', [inside]):
            if piece.is_empty or piece.geom_type != 'LineString':
                continue
            a, b = along(piece)[0], along(piece)[-1]
            outlines.append({'uid': outline['uid'], 'from': a, 'to': b})
    return {'electrodes': electrodes, 'outlines': sorted(outlines, key=lambda item: item['from'])}

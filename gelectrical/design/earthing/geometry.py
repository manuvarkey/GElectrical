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


def surface(electrode):
    """Surface of an electrode in the soil (m²): the round surface of a rod or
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


def extent(layout):
    """``(x0, y0, x1, y1)`` of all electrodes and outlines, or None"""
    xs, ys = [], []
    for electrode in layout['electrodes']:
        for part in parts(electrode):
            for x, y, _z in ((part.start, part.end) if isinstance(part, Line) else part.corners()):
                xs.append(x)
                ys.append(y)
    for outline in layout['outlines']:
        xs += [x for x, _y in outline['points']]
        ys += [y for _x, y in outline['points']]
    return (min(xs), min(ys), max(xs), max(ys)) if xs else None

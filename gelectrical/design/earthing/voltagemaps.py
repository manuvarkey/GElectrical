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

"""Voltages on the ground surface of a solved layout (ADR 0080 D6): surface
potential, touch and step voltage for any earth currents, with their colour
bands and contour lines."""

import copy
import math

import numpy as np
import shapely

from . import contours, geometry, permissible
from .layout import LayoutError
from .solver import current_vector

MAX_MAP_POINTS = 250000
TOUCH_REACH = 1.0       # m, from earthed metal to the feet
STEP = 1.0              # m

MAPS = {'potential': 'Surface potential', 'touch': 'Touch voltage', 'step': 'Step voltage'}


def _axes(layout):
    """Coordinates of the columns and rows of the map"""
    x0, y0, x1, y1 = geometry.extent(layout)
    margin = layout['values']['map_margin']
    x0, y0, x1, y1 = x0 - margin, y0 - margin, x1 + margin, y1 + margin
    # The finest spacing with a moderate number of points; the step voltage
    # needs at most half a metre
    for spacing in (0.1, 0.2, 0.25, 0.5):
        nx, ny = (int(math.ceil((b - a)/spacing - 1e-9)) + 1 for a, b in ((x0, x1), (y0, y1)))
        if nx*ny <= 60000:
            break
    if nx*ny > MAX_MAP_POINTS:
        raise LayoutError('The area is too large for a map of the voltages: %.0f m x %.0f m. Use a smaller area around '
                          'the layout' % (x1 - x0, y1 - y0), 'values.map_margin')
    return x0 + spacing*np.arange(nx), y0 + spacing*np.arange(ny), spacing


def _touch_zone(outline):
    """Where a person can stand and touch the metal of an outline"""
    if outline['kind'] == 'area':
        return shapely.Polygon(outline['points']).buffer(0)
    if outline['kind'] == 'fence':
        return shapely.LineString(outline['points']).buffer(TOUCH_REACH)
    shape = shapely.Polygon(outline['points']).buffer(0)
    return shape.buffer(TOUCH_REACH).difference(shape)


def _with_currents(solved, currents):
    """The solved model with the earth currents ``currents``. A copy, as the
    solution is shared between jobs that may use other currents"""
    model = copy.copy(solved.model)
    model.set_currents(current_vector(currents, solved.networks))
    return model


def _map(x, y, spacing, values, everywhere=False):
    """Map of ``values`` with its highest value and the place of it"""
    result = {'x0': float(x[0]), 'y0': float(y[0]), 'spacing': spacing, 'nx': len(x), 'ny': len(y),
              'values': values, 'max': None, 'at': None, 'everywhere': everywhere}
    if not np.all(np.isnan(values)):
        row, column = np.unravel_index(np.nanargmax(values), values.shape)
        result['max'] = float(values[row, column])
        result['at'] = [float(x[column]), float(y[row])]
    return result


def _metal_line(outline):
    """The metal of an outline as a line: a fence as drawn, the others closed"""
    points = outline['points']
    return shapely.LineString(points if outline['kind'] == 'fence' else points + points[:1])


def _isolated_voltage(outline, x, y, potential):
    """Voltage of metal without a connection to earth: the average of the
    surface potential along its outline, with a point for every step of the
    map. The posts of a fence or the feet of equipment lead no current away in
    total, so the metal is between the highest and the lowest potential under
    it. Against models with each post as an electrode the touch voltage was
    4 % low to 14 % high (ADR 0080 D6)."""
    from scipy.ndimage import map_coordinates
    line, step = _metal_line(outline), x[1] - x[0]
    places = shapely.get_coordinates(shapely.line_interpolate_point(
        line, np.linspace(0, line.length, int(line.length/step) + 2)))
    rows, columns = (places[:, 1] - y[0])/step, (places[:, 0] - x[0])/step
    return np.mean(map_coordinates(potential, [rows, columns], order=1, mode='nearest'))


def _checked_outlines(layout, solved):
    """``(earthed, isolated)``: the outlines whose touch voltage is checked.
    All metal of an earth network has one voltage; each isolated outline has
    its own"""
    earthed = [item for item in layout['outlines'] if item['network'] in solved.networks]
    isolated = [item for item in layout['outlines'] if item['network'] is None and item['isolated']]
    return earthed, isolated


def _outline_touch(outlines, solved, model, x, y, potential, touch):
    """For each outline ``(outline, key, zone, inside, highest)``: ``key`` is
    its earth network, or its own uid for isolated metal; ``inside`` marks the
    points of the map within reach of it; ``highest`` is ``(V, [x, y], voltage
    of the metal)`` or None if no point is within reach. ``touch`` ``{key:
    values on the map}`` is filled in on the way, so that metal of one network
    is worked out once. The surface potential is needed only at the points
    within reach, and around the line of isolated metal."""
    xx, yy = np.meshgrid(x, y)
    found = []
    for outline in outlines:
        key, zone = outline['network'] or outline['uid'], _touch_zone(outline)
        metal = (model.V[solved.networks.index(key)] if outline['network']
                 else _isolated_voltage(outline, x, y, potential))
        if key not in touch:
            touch[key] = np.abs(metal - potential)
        inside = shapely.intersects_xy(zone, xx, yy)
        highest = None
        if np.any(inside):
            row, column = np.unravel_index(np.argmax(np.where(inside, touch[key], -1)), inside.shape)
            highest = (float(touch[key][row, column]), [float(x[column]), float(y[row])], float(abs(metal)))
        found.append((outline, key, zone, inside, highest))
    return found


def _touch(layout, solved, model, x, y, potential, network):
    """Touch voltage as ``(values, everywhere, fields, highest)``, see
    :func:`voltage_map`. ``fields``: ``[(values at every point, region)]`` for
    the contours, where the region (None: everywhere) is the part of the plan
    with this touch voltage. ``highest``: ``{outline uid: (V, [x, y], voltage
    of the metal)}``."""
    # Step 1: the outlines to check
    outlines, isolated = _checked_outlines(layout, solved)
    everywhere = not outlines
    values = np.full(potential.shape, np.nan)
    zones, touch, highest = {}, {}, {}
    if everywhere:
        # Nothing is connected to an earth network: every place against one
        index = solved.networks.index(network) if network in solved.networks else 0
        values = np.abs(model.V[index] - potential)
        if not isolated:
            return values, True, [(values, None)], {}
        # A little larger than the map, so that no edge of it is cut off
        zones[None] = [shapely.box(x[0], y[0], x[-1], y[-1]).buffer(1)]
        touch[None] = values.copy()

    # Step 2: the values on the grid, and the highest one of each outline
    for outline, key, zone, inside, peak in _outline_touch(outlines + isolated, solved, model, x, y, potential, touch):
        zones.setdefault(key, []).append(zone)
        values[inside] = np.fmax(values[inside], touch[key][inside])
        if peak is not None:
            highest[outline['uid']] = peak

    # Step 3: parts of the plan with the same metal within reach. The
    # highest of their touch voltages counts there
    parts = []
    for uid, shapes in zones.items():
        zone, split = shapely.union_all(shapes), []
        for uids, region in parts:
            if not region.intersects(zone):
                split.append((uids, region))
                continue
            split += [(uids, region.difference(zone)), (uids + [uid], region.intersection(zone))]
            zone = zone.difference(region)
        parts = [(uids, region) for uids, region in split + [([uid], zone)] if not region.is_empty]
    fields = [(np.max([touch[uid] for uid in uids], axis=0), region) for uids, region in parts]
    return values, everywhere, fields, highest


def _finish(layout, item, limit, fields):
    """Adds the bands and contour lines of a map (see :mod:`.contours`)"""
    item['bands'], item['lines'] = [], []
    if item['max'] is not None:
        bands = map_bands(item['max'], limit, layout['values']['map_steps'])
        item['bands'], item['lines'] = contours.shapes(item, fields, bands)
    return item


def voltage_map(project, layout, solved, currents, kind, network=None, progress=None, potential=None):
    """Map ``kind`` (:data:`MAPS`) for the earth currents ``{network uid: A}``
    (0 for a network left out), numbers or phasors as in the layout.

    The touch voltage is between the metal of each outline and the ground
    within reach of it. The metal is connected to an earth network, or
    isolated (:func:`_isolated_voltage`). If no outline is connected to an earth
    network it is also worked out everywhere, against ``network``. ``potential``:
    the surface potential at the points of the map, if it is known.

    Returns ``{'x0', 'y0', 'spacing', 'nx', 'ny', 'values' (array, NaN where
    there is no value), 'max', 'at', 'everywhere', 'limit', 'bands', 'lines',
    'outlines'}``. ``outlines``: highest touch voltage ``{outline uid:
    {'value', 'at', 'metal' (voltage of the metal, V), 'ok' (within the limit,
    None without one)}}``."""
    x, y, spacing = _axes(layout)
    model = _with_currents(solved, currents)
    limit = permissible.voltages(project, layout).get(kind)
    highest, everywhere = {}, False
    if kind == 'step':
        values = model.step_voltage_map(x, y, STEP, progress)
        fields = [(values, None)]
    else:
        if potential is None:
            potential = model.surface_potential_map(x, y, progress)
        if kind == 'potential':
            values = np.abs(potential)
            fields = [(values, None)]
        else:
            values, everywhere, fields, highest = _touch(layout, solved, model, x, y, potential, network)
    result = _finish(layout, _map(x, y, spacing, values, everywhere), limit, fields)
    return dict(result, limit=limit, outlines={uid: {'value': v, 'at': at, 'metal': metal,
                                                    'ok': None if limit is None else v <= limit}
                                              for uid, (v, at, metal) in highest.items()})


def outline_touch(project, layout, solved, currents, progress=None):
    """Highest touch voltage of each outline that is checked, for the earth
    currents ``currents``, as ``outlines`` and ``limit`` of :func:`voltage_map`
    for the touch voltage, but without the map. The surface potential is
    worked out only at the points of the map that the results need, so the
    values are those of the map, and they take a fraction of its time."""
    # Step 1: the points of the map within reach of the metal, and those
    # around isolated metal, whose voltage is interpolated between them
    x, y, spacing = _axes(layout)
    model = _with_currents(solved, currents)
    limit = permissible.voltages(project, layout).get('touch')
    outlines, isolated = _checked_outlines(layout, solved)
    xx, yy = np.meshgrid(x, y)
    needed = np.zeros(xx.shape, dtype=bool)
    for outline in outlines + isolated:
        needed |= shapely.intersects_xy(_touch_zone(outline), xx, yy)
        if outline in isolated:
            needed |= shapely.intersects_xy(_metal_line(outline).buffer(2*spacing), xx, yy)

    # Step 2: the surface potential there; elsewhere it is not used
    potential = np.full(xx.shape, np.nan, dtype=np.result_type(model.I, float))
    if np.any(needed):
        potential[needed] = model.surface_potential_points(xx[needed], yy[needed], progress)
    found = _outline_touch(outlines + isolated, solved, model, x, y, potential, {})
    return {'limit': limit,
            'outlines': {outline['uid']: {'value': v, 'at': at, 'metal': metal,
                                          'ok': None if limit is None else v <= limit}
                         for outline, _key, _zone, _inside, peak in found if peak is not None
                         for v, at, metal in [peak]}}


# Points along a line of :func:`profile`: about every 0.1 m, at most this many
MAX_PROFILE_POINTS = 801
# Directions of the step voltage of :func:`profile`, as for the map: every 22.5 degrees
STEP_DIRECTIONS = 16


def profile(project, layout, solved, currents, start, end, progress=None):
    """Voltages along the straight line from ``start`` to ``end`` ([x, y] in
    m) for the earth currents ``currents``: ``{'distance' (m from the start),
    'x', 'y', 'potential', 'touch', 'step' (arrays, V), 'network', 'limits':
    {'touch', 'step', 'note'}, 'crossings'}``, where ``note`` says why a limit
    is missing, and ``crossings`` are the places of the electrodes and
    outlines along it (:func:`.geometry.crossings`).

    The surface potential is worked out at each point of the line itself, not
    read from the map. The touch voltage is that of the earth network with the
    highest voltage, at every point, as in the report: it is a touch voltage
    only where metal of that network can be reached. The step voltage is the
    largest voltage to a point 1 m away in 16 directions."""
    model = _with_currents(solved, currents)
    network = solved.networks[int(np.argmax(np.abs(model.V)))]
    # Step 1: the points of the line
    start, end = np.asarray(start, dtype=float), np.asarray(end, dtype=float)
    length = float(np.hypot(*(end - start)))
    if length <= 0:
        raise LayoutError('The line needs two different points', 'end')
    count = int(min(MAX_PROFILE_POINTS, max(2, math.ceil(length/0.1) + 1)))
    distance = np.linspace(0, length, count)
    x = start[0] + (end[0] - start[0])*distance/length
    y = start[1] + (end[1] - start[1])*distance/length

    # Step 2: the surface potential at the points and at those one step away
    angles = 2*np.pi*np.arange(STEP_DIRECTIONS)/STEP_DIRECTIONS
    px = np.concatenate([x] + [x + STEP*np.cos(angle) for angle in angles])
    py = np.concatenate([y] + [y + STEP*np.sin(angle) for angle in angles])
    values = model.surface_potential_points(px, py, progress).reshape(STEP_DIRECTIONS + 1, count)
    potential = values[0]
    return {'distance': distance, 'x': x, 'y': y, 'potential': np.abs(potential),
            'touch': np.abs(model.V[solved.networks.index(network)] - potential),
            'step': np.max(np.abs(values[1:] - potential), axis=0), 'network': network,
            'limits': _line_limits(project, layout),
            'crossings': geometry.crossings(layout, start.tolist(), end.tolist())}


def _line_limits(project, layout):
    """Limits of the touch and step voltage for a chart along a line, and why one is missing"""
    limits = permissible.voltages(project, layout)
    return {'touch': limits.get('touch'), 'step': limits.get('step'), 'note': limits.get('note', '')}


def report_maps(project, layout, solved, currents):
    """``(maps, profile)`` for the report: every map of :func:`voltage_map`,
    and the voltages along the line parallel to x through the place of the
    highest touch voltage. The touch voltage of the profile is that of the
    earth network with the highest voltage, at every point of the line. The
    profile also has the ``limits`` and ``crossings`` of :func:`profile`
    (measured from the first x)."""
    model = _with_currents(solved, currents)
    network = solved.networks[int(np.argmax(np.abs(model.V)))]
    x, y, spacing = _axes(layout)
    potential = model.surface_potential_map(x, y)
    maps = {kind: voltage_map(project, layout, solved, currents, kind, network, potential=potential) for kind in MAPS}
    # An area to check may lie outside the map, and then has no value
    place = maps['touch']['at'] or maps['potential']['at']
    row = int(round((place[1] - y[0])/spacing))
    potential = potential[row]
    touch = np.abs(model.V[solved.networks.index(network)] - potential)
    ends = [float(x[0]), float(y[row])], [float(x[-1]), float(y[row])]
    return maps, {'x': x, 'y': float(y[row]), 'network': network, 'potential': np.abs(potential), 'touch': touch,
                  'step': maps['step']['values'][row],
                  'limits': _line_limits(project, layout),
                  'crossings': geometry.crossings(layout, *ends)}


def map_bands(highest, limit, steps):
    """``[(from, to, over)]``: at most ``steps`` colour bands of a map in
    round steps up to the highest value. A limit below that is an edge of the
    bands too; the bands above it have ``over``. The screen and the report use
    the same ones."""
    if not highest > 0:
        return [(0.0, 1.0, False)]
    crossed = limit is not None and 0 < limit < highest
    # The limit may add one band
    raw = highest/max(steps - (1 if crossed else 0), 1)
    power = 10.0**math.floor(math.log10(raw))
    step = next(factor*power for factor in (1, 2, 2.5, 5, 10) if factor*power >= raw*(1 - 1e-9))
    edges = [round(k*step, 9) for k in range(math.ceil(highest/step - 1e-9) + 1)]
    if crossed:
        # No narrow band beside the limit
        edges = [e for e in edges if e in (edges[0], edges[-1]) or abs(e - limit) > 0.2*step]
        edges = sorted({*edges, float(limit)})
    return [(a, b, crossed and a >= limit) for a, b in zip(edges, edges[1:])]

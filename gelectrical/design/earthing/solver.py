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

"""Calculation of a layout with the ``earthing`` library (ADR 0080).

* :func:`solve`: slow, once for each geometry. Gives the resistance matrix of
  the earth networks and the currents of the elements for 1 A into each.
* :func:`voltage_map`: potential, touch or step voltage on the ground
  surface for any earth currents, from the solution, without solving again.

Limits of the method: uniform soil, and each earth network at one voltage
throughout (no voltage drop along its conductors).
"""

import copy
import math
import threading
from dataclasses import dataclass

import numpy as np
import shapely

from ...core import standards
from ...vendor import earthing as library
from . import geometry
from .layout import (ELECTRODE_TYPES, LIMIT_IEEE80_50, LIMIT_IS3043, LIMIT_TS4124, LayoutError, geometry_hash,
                     phasors, soil_resistivity)

LIBRARY_VERSION = '2.0.3+gelectrical.1'

MAX_ELEMENTS = 12000    # memory of the equations: 8 n^2 bytes, twice
MAX_MAP_POINTS = 250000
TOUCH_REACH = 1.0       # m, from earthed metal to the feet
STEP = 1.0              # m
MARGIN = 5.0            # m, shown around the electrodes
# Difference between the element size and twice that size above which the
# user is told to use smaller elements
CHECK_LIMIT = 0.03

MAPS = {'potential': 'Surface potential', 'touch': 'Touch voltage', 'step': 'Step voltage'}


@dataclass
class SolvedLayout:
    """Solution kept in memory; the project stores :meth:`record`"""
    hash: str
    networks: list         # uids, in the order of the matrix
    model: object          # library Network, solved
    elements: int
    check: float = None    # largest relative change of R at twice the element size

    def record(self):
        return {'hash': self.hash, 'library': LIBRARY_VERSION, 'networks': list(self.networks),
                'r': [[float(v) for v in row] for row in self.model.resistance_matrix()],
                'elements': self.elements, 'check': self.check}


def used_networks(layout):
    """Earth networks of the layout that have electrodes, in layout order"""
    used = {electrode['network'] for electrode in layout['electrodes']}
    return [uid for uid in layout['networks'] if uid in used]


def electrode_name(electrode):
    return electrode['values']['name'] or ELECTRODE_TYPES[electrode['type']].name.lower()


def build(layout, rho, scale=1.0):
    """``(library Network, network uids)`` of a layout. ``scale`` multiplies
    the element sizes."""
    networks = used_networks(layout)
    if not networks:
        raise LayoutError('There are no electrodes in this layout')
    model = library.Network(rho, 1.0)
    for index, uid in enumerate(networks):
        if index:
            model.add_subnet(0.0)
        for electrode in layout['electrodes']:
            if electrode['network'] != uid:
                continue
            size = (electrode['values']['element_size'] or layout['values']['element_size'])*scale
            for part in geometry.parts(electrode):
                if isinstance(part, geometry.Plate):
                    model.add_plate(part.centre, part.width, part.height, n_cap=part.normal, h_cap=part.up,
                                    size=size, id=electrode['uid'])
                elif part.radius is not None:
                    model.add_rod(part.start, part.radius, part.start[2] - part.end[2], size=size,
                                  id=electrode['uid'])
                else:
                    model.add_strip(part.start, part.end, part.width, size=size, id=electrode['uid'])
    return model, networks


def _estimate(layout, scale):
    """Number of elements before the geometry is divided, so a model that is
    too large is refused at once"""
    count = 0
    for electrode in layout['electrodes']:
        size = (electrode['values']['element_size'] or layout['values']['element_size'])*scale
        for part in geometry.parts(electrode):
            if isinstance(part, geometry.Plate):
                count += max(1, part.width/size)*max(1, part.height/size)
            else:
                count += max(1, math.dist(part.start, part.end)/size)
    return int(count)


def _solve(layout, rho, scale, progress=None):
    model, networks = build(layout, rho, scale)
    try:
        model.generate_model_fast(layout['values']['element_size']*scale, progress=progress, lines=True)
    except library.ElectrodesTouchError as exc:
        names = {item['uid']: electrode_name(item) for item in layout['electrodes']}
        raise LayoutError('Electrodes of two earth networks touch at x = %.2f m, y = %.2f m, %.2f m deep: %s and %s. '
                          'Put them in one earth network, or move them apart'
                          % (exc.loc[0], exc.loc[1], -exc.loc[2], names.get(exc.ids[0]), names.get(exc.ids[1]))) from None
    model.solve_model()
    model.A = None      # the equations are not needed any more and are large
    return model, networks


def solve(project, layout, progress=None):
    """:class:`SolvedLayout` of ``layout``. ``progress(fraction)`` may raise an
    exception to stop."""
    report = progress or (lambda fraction: None)
    count = _estimate(layout, 1.0)
    if count > MAX_ELEMENTS:
        raise LayoutError('The layout has about %d elements; at most %d can be calculated. Use a larger element size'
                          % (count, MAX_ELEMENTS), 'values.element_size')
    rho = soil_resistivity(project, layout)
    if rho <= 0:
        raise LayoutError('The soil resistivity must be more than 0', 'values.rho')
    model, networks = _solve(layout, rho, 1.0, lambda part: report(0.8*part))
    report(0.85)
    # The same layout with elements twice as large: how much do the
    # resistances still depend on the element size?
    fine = np.diag(model.resistance_matrix())
    try:
        coarse = np.diag(_solve(layout, rho, 2.0)[0].resistance_matrix())
        check = float(np.max(np.abs(coarse/fine - 1)))
    except (LayoutError, ValueError):
        check = None
    report(1.0)
    return SolvedLayout(geometry_hash(project, layout), networks, model, len(model.discrete_elements), check)


# Solutions kept in memory, the last used one at the end. The desktop and the
# report use the same ones. A solution depends only on its geometry hash.
CACHE_SIZE = 4
_cache = {}
_cache_lock = threading.Lock()


def remember(solved):
    with _cache_lock:
        _cache.pop(solved.hash, None)
        _cache[solved.hash] = solved
        while len(_cache) > CACHE_SIZE:
            del _cache[next(iter(_cache))]


def remembered(geometry):
    """The solution of a geometry hash if it is still in memory, or None"""
    with _cache_lock:
        return _cache.get(geometry)


# Limits --------------------------------------------------------------------

def limits(project, layout):
    """``{'touch': V, 'step': V or None}``: permissible voltages.

    * IS 3043 / IEC 61936-1: UTp is the voltage across the body. The maps give
      the voltage without a person, which is higher, so the comparison is on
      the safe side. The standard gives no limit for the step voltage.
    * IEEE 80 includes the resistance of the feet on the surface layer.
    * ENA TS 41-24 includes the resistance of the shoes.
    """
    values = layout['values']
    limit, t = values['limit'], values['fault_time']
    if limit == LIMIT_IS3043:
        return {'touch': standards.permissible_touch_voltage(t), 'step': None}
    if limit == LIMIT_TS4124:
        step = library.step_limit_ts4124(t, 'shoes_soil')
        return {'touch': float(library.touch_limit_ts4124(t, 'shoes_soil')),
                'step': float(step) if math.isfinite(step) else None}
    rho = soil_resistivity(project, layout)
    # Without a surface layer the feet stand on the soil itself
    surface = (values['surface_rho'], values['surface_thickness']) if values['surface_layer'] else (rho, 0.1)
    touch, step = ((library.e_touch_50, library.e_step_50) if limit == LIMIT_IEEE80_50
                   else (library.e_touch_70, library.e_step_70))
    return {'touch': float(touch(rho, *surface, t)), 'step': float(step(rho, *surface, t))}


# Voltages on the ground surface --------------------------------------------

def _axes(layout):
    """Coordinates of the columns and rows of the map"""
    x0, y0, x1, y1 = geometry.extent(layout)
    x0, y0, x1, y1 = x0 - MARGIN, y0 - MARGIN, x1 + MARGIN, y1 + MARGIN
    # The finest spacing with a moderate number of points; the step voltage
    # needs at most half a metre
    for spacing in (0.1, 0.2, 0.25, 0.5):
        nx, ny = (int(math.ceil((b - a)/spacing - 1e-9)) + 1 for a, b in ((x0, x1), (y0, y1)))
        if nx*ny <= 60000:
            break
    if nx*ny > MAX_MAP_POINTS:
        raise LayoutError('The layout is too large for a map: %.0f m x %.0f m' % (x1 - x0, y1 - y0))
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


def _touch_values(layout, solved, model, x, y, potential, network):
    """``(values, everywhere)`` of the touch voltage (see :func:`voltage_map`)"""
    outlines = [item for item in layout['outlines'] if item['network'] in solved.networks]
    if not outlines:
        index = solved.networks.index(network) if network in solved.networks else 0
        return np.abs(model.V[index] - potential), True
    values = np.full(potential.shape, np.nan)
    xx, yy = np.meshgrid(x, y)
    for outline in outlines:
        inside = shapely.intersects_xy(_touch_zone(outline), xx, yy)
        touch = np.abs(model.V[solved.networks.index(outline['network'])] - potential)
        values[inside] = np.fmax(values[inside], touch[inside])
    return values, False


def voltage_map(layout, solved, currents, kind, network=None, progress=None):
    """Map ``kind`` (:data:`MAPS`) for the earth currents ``{network uid: A}``
    (0 for a network left out), numbers or phasors as in the layout.

    The touch voltage is between the metal of each outline that is connected
    to an earth network and the ground within reach of it. If there is no such
    outline it is worked out everywhere, against ``network``.

    Returns ``{'x0', 'y0', 'spacing', 'nx', 'ny', 'values' (array, NaN where
    there is no value), 'max', 'at', 'everywhere'}``."""
    x, y, spacing = _axes(layout)
    model = _with_currents(solved, currents)
    if kind == 'step':
        return _map(x, y, spacing, model.step_voltage_map(x, y, STEP, progress))
    potential = model.surface_potential_map(x, y, progress)
    if kind == 'potential':
        return _map(x, y, spacing, np.abs(potential))
    return _map(x, y, spacing, *_touch_values(layout, solved, model, x, y, potential, network))


def report_maps(layout, solved, currents):
    """``(maps, profile)`` for the report: every map of :func:`voltage_map`,
    and the voltages along the line parallel to x through the place of the
    highest touch voltage. The touch voltage of the profile is that of the
    earth network with the highest voltage, at every point of the line."""
    x, y, spacing = _axes(layout)
    model = _with_currents(solved, currents)
    network = solved.networks[int(np.argmax(np.abs(model.V)))]
    potential = model.surface_potential_map(x, y)
    maps = {'potential': _map(x, y, spacing, np.abs(potential)),
            'touch': _map(x, y, spacing, *_touch_values(layout, solved, model, x, y, potential, network)),
            'step': _map(x, y, spacing, model.step_voltage_map(x, y, STEP))}
    # An area to check may lie outside the map, and then has no value
    place = maps['touch']['at'] or maps['potential']['at']
    row = int(round((place[1] - y[0])/spacing))
    touch = np.abs(model.V[solved.networks.index(network)] - potential[row])
    return maps, {'x': x, 'y': float(y[row]), 'network': network, 'potential': np.abs(potential[row]), 'touch': touch,
                  'step': maps['step']['values'][row]}


def map_bands(highest, limit):
    """``[(from, to, over)]``: colour bands of a map in round steps up to the
    limit, and one band for everything above the limit (``to`` is None). The
    screen and the report use the same ones."""
    over = limit is not None and highest > limit
    top = limit if over else highest
    if not top > 0:
        return [(0.0, 1.0, False)]
    # The smallest round step that needs at most six bands
    raw = top/6
    power = 10.0**math.floor(math.log10(raw))
    step = next(factor*power for factor in (1, 2, 2.5, 5, 10) if factor*power >= raw*(1 - 1e-9))
    bands = []
    for k in range(math.ceil(top/step - 1e-9)):
        bands.append((k*step, min((k + 1)*step, top) if over else (k + 1)*step, False))
    if over:
        bands.append((float(limit), None, True))
    return bands


def current_vector(currents, networks):
    """Earth currents of ``networks`` in their order; real if all are numbers"""
    values = phasors(currents)
    vector = np.array([values.get(uid, 0) for uid in networks], dtype=complex)
    return vector if np.any(vector.imag) else vector.real


def network_voltages(layout, currents):
    """``{network uid: V}``: earth potential rise of each solved network, from
    the stored resistance matrix"""
    solution = layout['solution']
    voltages = np.array(solution['r']) @ current_vector(currents, solution['networks'])
    return {uid: float(abs(v)) for uid, v in zip(solution['networks'], voltages)}

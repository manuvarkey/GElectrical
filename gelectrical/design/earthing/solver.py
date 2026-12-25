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

from ...core import constants, standards
from ...vendor import earthing as library
from . import contours, geometry
from .layout import (CONDUCTOR_ROUND, ELECTRODE_TYPES, LIMIT_IEEE80_50, LIMIT_IS3043, LIMIT_TS4124, LayoutError, element_size,
                     fault_time, geometry_hash, phasors, signed, soil_resistivity)

LIBRARY_VERSION = '2.0.3+gelectrical.1'

MAX_ELEMENTS = 12000    # memory of the equations: 8 n^2 bytes, twice
MAX_MAP_POINTS = 250000
TOUCH_REACH = 1.0       # m, from earthed metal to the feet
STEP = 1.0              # m
# Difference between the element size and twice that size above which the
# user is told to use smaller elements
CHECK_LIMIT = 0.03
# Fault durations (s) that the body current formula of IEEE 80 is for
IEEE80_SHORTEST_S, IEEE80_LONGEST_S = 0.03, 3.0

MAPS = {'potential': 'Surface potential', 'touch': 'Touch voltage', 'step': 'Step voltage'}


@dataclass
class SolvedLayout:
    """Solution kept in memory; the project stores :meth:`record`"""
    hash: str
    networks: list         # uids, in the order of the matrix
    model: object          # library Network, solved
    elements: int
    check: float = None    # largest relative change of R at twice the element size
    pieces: object = None  # result of elements(), kept because it is asked for often

    def record(self):
        return {'hash': self.hash, 'library': LIBRARY_VERSION, 'networks': list(self.networks),
                'r': [[float(v) for v in row] for row in self.model.resistance_matrix()],
                'elements': self.elements, 'check': self.check, 'electrodes': self.electrode_shares()}

    def electrode_shares(self):
        """``{electrode uid: [A for 1 A into each network]}``: the current of
        each electrode into the soil. With it the currents of the electrodes
        follow for any earth currents, also when the elements are no longer in
        memory."""
        totals = {}
        for uid, row in zip(self.model.get_mesh()['id'], self.model.I_unit):
            totals[uid] = totals.get(uid, 0) + row
        return {uid: [round(float(v), 9) for v in row] for uid, row in totals.items()}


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
            size = element_size(layout, electrode)*scale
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
        size = element_size(layout, electrode)*scale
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

def limits(project, layout, t_s=None):
    """``{'touch': V or None, 'step': V or None, 'note': text}``: permissible voltages for the fault duration of the
    layout, or for ``t_s``. ``note`` says why a limit is missing.

    * IS 3043 / IEC 61936-1: UTp is the voltage across the body. The maps give
      the voltage without a person, which is higher, so the comparison is on
      the safe side. The standard gives no limit for the step voltage.
    * IEEE 80 includes the resistance of the feet on the surface layer. Its body current formula is from tests of 0.03 s to 3 s:
      a shorter fault gets the limit for 0.03 s, a longer one none.
    * ENA TS 41-24 includes the resistance of the shoes.
    """
    values = layout['values']
    limit, t = values['limit'], fault_time(layout)[0] if t_s is None else t_s
    if limit == LIMIT_IS3043:
        return {'touch': standards.permissible_touch_voltage(t), 'step': None,
                'note': '%s has no limit for the step voltage.' % limit}
    if limit == LIMIT_TS4124:
        t = max(t, 0.1)     # the shortest time of the tables
        step = library.step_limit_ts4124(t, 'shoes_soil')
        given = math.isfinite(step)
        return {'touch': float(library.touch_limit_ts4124(t, 'shoes_soil')), 'step': float(step) if given else None,
                'note': '' if given else '%s has no limit for the step voltage at this fault duration.' % limit}
    if t > IEEE80_LONGEST_S:
        return {'touch': None, 'step': None,
                'note': 'IEEE 80 has limits for faults of up to %g s only. Choose another standard, or a protection that '
                        'clears this fault faster.' % IEEE80_LONGEST_S}
    t = max(t, IEEE80_SHORTEST_S)
    rho = soil_resistivity(project, layout)
    # Without a surface layer the feet stand on the soil itself
    surface = (values['surface_rho'], values['surface_thickness']) if values['surface_layer'] else (rho, 0.1)
    touch, step = ((library.e_touch_50, library.e_step_50) if limit == LIMIT_IEEE80_50
                   else (library.e_touch_70, library.e_step_70))
    return {'touch': float(touch(rho, *surface, t)), 'step': float(step(rho, *surface, t)), 'note': ''}


# Voltages on the ground surface --------------------------------------------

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


def _isolated_voltage(outline, x, y, potential):
    """Voltage of metal without a connection to earth: the average of the
    surface potential along its outline, with a point for every step of the
    map. The posts of a fence or the feet of equipment lead no current away in
    total, so the metal is between the highest and the lowest potential under
    it. Against models with each post as an electrode the touch voltage was
    4 % low to 14 % high (ADR 0080 D6)."""
    from scipy.ndimage import map_coordinates
    points, step = outline['points'], x[1] - x[0]
    line = shapely.LineString(points if outline['kind'] == 'fence' else points + points[:1])
    places = shapely.get_coordinates(shapely.line_interpolate_point(
        line, np.linspace(0, line.length, int(line.length/step) + 2)))
    rows, columns = (places[:, 1] - y[0])/step, (places[:, 0] - x[0])/step
    return np.mean(map_coordinates(potential, [rows, columns], order=1, mode='nearest'))


def _touch(layout, solved, model, x, y, potential, network):
    """Touch voltage as ``(values, everywhere, fields, highest)``, see
    :func:`voltage_map`. ``fields``: ``[(values at every point, region)]`` for
    the contours, where the region (None: everywhere) is the part of the plan
    with this touch voltage. ``highest``: ``{outline uid: (V, [x, y], voltage
    of the metal)}``."""
    # Step 1: the outlines to check. All metal of an earth network has one
    # voltage; each isolated outline has its own
    outlines = [item for item in layout['outlines'] if item['network'] in solved.networks]
    isolated = [item for item in layout['outlines'] if item['network'] is None and item['isolated']]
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
    xx, yy = np.meshgrid(x, y)
    for outline in outlines + isolated:
        uid, zone = outline['network'] or outline['uid'], _touch_zone(outline)
        metal = (model.V[solved.networks.index(uid)] if outline['network']
                 else _isolated_voltage(outline, x, y, potential))
        if uid not in touch:
            touch[uid] = np.abs(metal - potential)
        zones.setdefault(uid, []).append(zone)
        inside = shapely.intersects_xy(zone, xx, yy)
        values[inside] = np.fmax(values[inside], touch[uid][inside])
        if np.any(inside):
            row, column = np.unravel_index(np.argmax(np.where(inside, touch[uid], -1)), inside.shape)
            highest[outline['uid']] = (float(touch[uid][row, column]), [float(x[column]), float(y[row])],
                                       float(abs(metal)))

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
    {'value', 'at', 'metal' (voltage of the metal, V)}}``."""
    x, y, spacing = _axes(layout)
    model = _with_currents(solved, currents)
    limit = limits(project, layout).get(kind)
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
    return dict(result, limit=limit, outlines={uid: {'value': v, 'at': at, 'metal': metal}
                                              for uid, (v, at, metal) in highest.items()})


def report_maps(project, layout, solved, currents):
    """``(maps, profile)`` for the report: every map of :func:`voltage_map`,
    and the voltages along the line parallel to x through the place of the
    highest touch voltage. The touch voltage of the profile is that of the
    earth network with the highest voltage, at every point of the line."""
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
    return maps, {'x': x, 'y': float(y[row]), 'network': network, 'potential': np.abs(potential), 'touch': touch,
                  'step': maps['step']['values'][row]}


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


def electrode_currents(layout, currents):
    """``{electrode uid: complex A}``: current of each electrode into the
    soil, or None if the solution does not have the shares of the electrodes"""
    solution = layout['solution']
    if not solution or solution.get('electrodes') is None:
        return None
    vector = current_vector(currents, solution['networks'])
    return {uid: complex(np.dot(row, vector)) for uid, row in solution['electrodes'].items()}


def _row(caption, value, unit, tooltip):
    return {'caption': caption, 'value': value, 'unit': unit, 'tooltip': tooltip}


# Current density -------------------------------------------------------------

def density_limit(project, layout, t_s=None):
    """``(A/m² or None, note)``: highest current density at the surface of an
    electrode for the fault duration of the layout, or for ``t_s``. Above it the
    soil dries out during the fault, and the resistance of the electrode
    rises. ``note`` says why there is no limit."""
    t = fault_time(layout)[0] if t_s is None else t_s
    if t >= constants.NEVER_CLEARED_S:
        return None, ('No protection clears this fault, and the formula for the permissible current density is for faults '
                      'of limited duration.')
    method = 'S34' if layout['values']['limit'] == LIMIT_TS4124 else 'IS3043'
    return float(library.max_current_density(soil_resistivity(project, layout), t, method)), ''


def density_standard(layout):
    return 'ENA EREC S34' if layout['values']['limit'] == LIMIT_TS4124 else 'IS 3043'


def densities(project, layout, currents, t_s=None):
    """Current density of the electrodes for earth currents, or None if it
    cannot be worked out: ``{'electrodes': {uid: A/m²}, 'value': the highest,
    'electrode': uid of it, 'limit', 'ok', 'over': [uid], 'note'}``.

    The value of an electrode is its current divided by its surface. The
    formulas of the standards are for this average, so it is what is compared
    with the limit."""
    each = electrode_currents(layout, currents)
    if not each or not any(each.values()):
        return None
    values = {item['uid']: abs(each[item['uid']])/geometry.surface(item)
              for item in layout['electrodes'] if item['uid'] in each}
    if not values:
        return None
    limit, note = density_limit(project, layout, t_s)
    highest = max(values, key=values.get)
    over = [uid for uid, value in values.items() if limit is not None and value > limit]
    return {'electrodes': values, 'value': values[highest], 'electrode': highest, 'limit': limit,
            'ok': None if limit is None else not over, 'over': over, 'note': note,
            'standard': density_standard(layout)}


def elements(layout, solved):
    """The elements of a solution as pieces of the electrodes: ``{'kind':
    ['plate', 'strip' or 'round'], 'along', 'across' (vectors of the sides;
    across is 0 for a round conductor), 'radius' (0 for a flat piece), 'surface'
    (m², as :func:`.geometry.surface`), 'electrode': [uid]}``"""
    if solved.pieces is None:
        data = solved.model.get_mesh()
        items = {item['uid']: item for item in layout['electrodes']}
        kinds = []
        for uid, line in zip(data['id'], data['line_radius']):
            item = items[uid]
            kinds.append('plate' if line is None else 'round' if item['type'] == 'rod'
                         or item['values'].get('conductor') == CONDUCTOR_ROUND else 'strip')
        is_round = np.array([kind == 'round' for kind in kinds])
        along = np.array([sides[0] for sides in data['sides']], dtype=float)
        # A round conductor is calculated as a strip of the same effect; its own shape has no second side
        across = np.array([(0, 0, 0) if curved or sides[1] is None else sides[1]
                           for curved, sides in zip(is_round, data['sides'])], dtype=float)
        radius = np.array([line if curved else 0 for curved, line in zip(is_round, data['line_radius'])], dtype=float)
        length = np.linalg.norm(along, axis=1)
        surface = np.where(is_round, 2*np.pi*radius*length, 2*length*np.linalg.norm(across, axis=1))
        solved.pieces = {'kind': kinds, 'along': along, 'across': across, 'radius': radius, 'surface': surface,
                         'electrode': data['id']}
    return solved.pieces


def element_densities(layout, solved, currents):
    """Current density of each element (A/m²)"""
    return np.abs(solved.model.I_unit @ current_vector(currents, solved.networks))/elements(layout, solved)['surface']


def highest_element_densities(layout, solved, currents):
    """``{electrode uid: A/m²}``: the highest value of an element of each electrode"""
    highest = {}
    for uid, value in zip(elements(layout, solved)['electrode'], element_densities(layout, solved, currents)):
        highest[uid] = max(highest.get(uid, 0.0), float(value))
    return highest


def electrode_results(layout, names, density=None, peaks=None):
    """``{electrode uid: rows}`` of the results of each electrode for the
    earth currents of the layout; a row is ``{'caption', 'value', 'unit',
    'tooltip'}``. ``names``: ``{network uid: name}``; ``density``: result of
    :func:`densities`; ``peaks``: of :func:`highest_element_densities`, None if
    the elements are not in memory"""
    each = electrode_currents(layout, layout['currents'])
    if each is None:
        return {}
    solution = layout['solution']
    totals = phasors(layout['currents'])
    if not any(totals.values()):
        return {}
    voltages = network_voltages(layout, layout['currents'])
    results = {}
    for item in layout['electrodes']:
        network = item['network']
        if network not in solution['networks']:
            continue
        current, total = each.get(item['uid'], 0j), abs(totals.get(network, 0))
        length = sum(math.dist(part.start, part.end) for part in geometry.parts(item) if isinstance(part, geometry.Line))
        rows = [_row('IE', signed(current), 'A', 'Current from this electrode into the soil. A negative value flows back '
                     'into it.')]
        if total:
            rows.append(_row('Share', 100*abs(current)/total, '%', 'Part of the earth current of %s that this electrode '
                             'carries.' % names.get(network, '')))
        if length:
            rows.append(_row('IE per metre', abs(current)/length, 'A/m', 'Mean current into the soil for each metre of the '
                             'conductor.'))
        if density and item['uid'] in density['electrodes']:
            rows.append(_row('Current density', density['electrodes'][item['uid']], 'A/m²', 'Average over the electrode: its '
                             'current divided by its surface in the soil of %.3g m².' % geometry.surface(item)))
            if peaks and item['uid'] in peaks:
                rows.append(_row('Highest density', peaks[item['uid']], 'A/m²', 'At the element with the highest current '
                                 'density. More current flows into the soil near the ends and edges, so this is above the '
                                 'average. It depends on the element size and is not compared with the limit.'))
        rows.append(_row('UE', voltages[network], 'V', 'Size of the voltage of %s, and so of this electrode, to remote earth.'
                         % names.get(network, '')))
        results[item['uid']] = rows
    return results


def network_results(layout, names):
    """``{network uid: rows}`` of the results of each earth network, rows as
    in :func:`electrode_results`"""
    solution = layout['solution']
    if not solution:
        return {}
    uids, r = solution['networks'], solution['r']
    totals = phasors(layout['currents'])
    voltages = network_voltages(layout, layout['currents']) if any(totals.values()) else None
    results = {}
    for k, uid in enumerate(uids):
        rows = [_row('RE', r[k][k], 'Ohm', 'Resistance of the earth network to remote earth.')]
        for m, other in enumerate(uids):
            if m != k:
                rows.append(_row('RT to %s' % names.get(other, ''), r[k][m], 'Ohm', 'Transfer resistance: voltage that 1 A '
                                 'in one earth network causes in the other one through the soil.'))
        if voltages:
            rows += [_row('IE', signed(totals.get(uid, 0)), 'A', 'Current from the earth network into the soil. A negative '
                          'value flows back into it.'),
                     _row('UE', voltages[uid], 'V', 'Size of the voltage of the earth network to remote earth with the earth currents '
                          'of the layout.')]
        results[uid] = rows
    return results

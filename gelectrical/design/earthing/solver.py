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

:func:`solve` is slow, and is done once for each geometry. It gives the
resistance matrix of the earth networks and the currents of the elements for
1 A into each. The results for any earth currents follow from it without solving
again: :mod:`.voltagemaps` and :mod:`.results`.

Limits of the method: soil that is uniform or has two level layers, and each
earth network at one voltage throughout (no voltage drop along its conductors).
"""

import copy
import math
import threading
from dataclasses import dataclass

import earthing as library
import numpy as np

from . import geometry
from .layout import (CONDUCTOR_ROUND, ELECTRODE_TYPES, LAYERS, LayoutError, element_size, geometry_hash, is_layered, phasors,
                     soil)

LIBRARY_VERSION = '3.2.0'     # as in pixi.toml

MAX_ELEMENTS = 12000    # memory of the equations: 8 n^2 bytes, twice
# The library adds up images of each element for the ground surface and the soil layers (Soil.images): 2 in uniform
# soil, 70 for 100 and 450 Ohm.m, 1500 for 1 to 100. A map of 60000 points takes about 100 s with this many images of
# all elements together, and the equations less than that (ADR 0102)
MAX_IMAGES = 500000
MAX_LAYER_RATIO = 1000  # of the resistivities; the number of images grows with it
PLATE_ADVICE = ('A plate can be calculated only if it is completely in one layer: move it up or down, clear of the depth '
                'where the lower layer starts')
# Difference between the element size and twice that size above which the
# user is told to use smaller elements
CHECK_LIMIT = 0.03


@dataclass
class SolvedLayout:
    """Solution kept in memory; the project stores :meth:`record`"""
    hash: str
    networks: list         # uids, in the order of the matrix
    model: object          # library Network, solved
    elements: int
    check: float = None    # largest relative change of R at twice the element size
    pieces: object = None  # result of results.elements(), kept because it is asked for often

    def record(self):
        return {'hash': self.hash, 'library': LIBRARY_VERSION, 'networks': list(self.networks),
                'r': [[float(v) for v in row] for row in self.model.resistance_matrix()],
                'elements': self.elements, 'check': self.check, 'electrodes': self.electrode_shares(),
                'layers': self.layer_shares()}

    def electrode_shares(self):
        """``{electrode uid: [A for 1 A into each network]}``: the current of
        each electrode into the soil. With it the currents of the electrodes
        follow for any earth currents, also when the elements are no longer in
        memory."""
        totals = {}
        for uid, row in zip(self.model.get_mesh()['id'], self.model.I_unit):
            totals[uid] = totals.get(uid, 0) + row
        return {uid: [round(float(v), 9) for v in row] for uid, row in totals.items()}

    def layer_shares(self):
        """``{electrode uid: {layer: {'shares': [A for 1 A into each network], 'surface': m²}}}``: the part of each electrode
        in the soil layers ``upper`` and ``lower`` that it reaches; None in uniform soil. The library divides
        electrodes where the layers meet, so each element is in one layer."""
        if not is_layered(self.model.soil):
            return None
        model = copy.copy(self.model)       # with currents of its own, as the model is used elsewhere
        parts = {}
        for k in range(len(self.networks)):
            model.set_currents(np.eye(len(self.networks))[k])
            data = model.current_density()
            # A mesh has one row for each of its conductors: add up their currents and surfaces
            for uid, currents, surfaces in zip(data['id'], data['layer_current'], data['layer_surface']):
                for layer, current, surface in zip(LAYERS, currents, surfaces):
                    if surface > 0:
                        part = parts.setdefault(uid, {}).setdefault(layer, {'shares': [0.0]*len(self.networks), 'surface': 0.0})
                        part['shares'][k] += float(current)
                        if k == 0:      # the surface is the same for each network
                            part['surface'] += float(surface)
        return parts


def current_vector(currents, networks):
    """Earth currents of ``networks`` in their order; real if all are numbers"""
    values = phasors(currents)
    vector = np.array([values.get(uid, 0) for uid in networks], dtype=complex)
    return vector if np.any(vector.imag) else vector.real


def used_networks(layout):
    """Earth networks of the layout that have electrodes, in layout order"""
    used = {electrode['network'] for electrode in layout['electrodes']}
    return [uid for uid in layout['networks'] if uid in used]


def electrode_name(electrode):
    return electrode['values']['name'] or ELECTRODE_TYPES[electrode['type']].name.lower()


def build(layout, ground, scale=1.0):
    """``(library Network, network uids)`` of a layout in the soil ``ground``.
    ``scale`` multiplies the element sizes."""
    networks = used_networks(layout)
    if not networks:
        raise LayoutError('There are no electrodes in this layout')
    model = library.Network(ground.rho, 1.0, ground.rho_lower, ground.layer_depth)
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
                    model.add_strip(part.start, part.end, part.width, size=size, id=electrode['uid'],
                                    is_round=electrode['values']['conductor'] == CONDUCTOR_ROUND)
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


def _check_soil(layout, ground):
    """Raises LayoutError if the layout cannot be calculated in this soil"""
    if ground.rho <= 0:
        raise LayoutError('The soil resistivity must be more than 0', 'values.rho')
    if not is_layered(ground):
        return
    if max(ground.rho, ground.rho_lower) > MAX_LAYER_RATIO*min(ground.rho, ground.rho_lower):
        raise LayoutError('The resistivities of the two soil layers differ too much: one can be at most %d times the other'
                          % MAX_LAYER_RATIO, 'values.rho_lower')
    crossing = plates_in_both_layers(layout, ground)
    if crossing:
        raise LayoutError('%s reaches both soil layers. %s' % (electrode_name(crossing[0]), PLATE_ADVICE), 'values.layer_depth')


def plates_in_both_layers(layout, ground):
    """Vertical plates that pass from one soil layer into the other, or end exactly there. The library cannot calculate
    them. It divides rods and conductors there."""
    found = []
    for item in layout['electrodes'] if is_layered(ground) else ():
        top, bottom = geometry.depths(item)
        if item['type'] == 'plate' and top < bottom and top <= ground.layer_depth <= bottom:
            found.append(item)
    return found


def _check_size(layout, ground):
    """Raises LayoutError if the calculation would need too much memory or time"""
    count = _estimate(layout, 1.0)
    most = min(MAX_ELEMENTS, MAX_IMAGES//len(ground.images('upper', 'upper')))
    if count <= most:
        return
    text = 'The layout has about %d elements; at most %d can be calculated' % (count, most)
    if most < MAX_ELEMENTS:
        text += ' with these two soil layers. More would take too long, as their resistivities differ much'
    raise LayoutError(text + '. Use a larger element size', 'values.element_size')


def _solve(layout, ground, scale, progress=None):
    model, networks = build(layout, ground, scale)
    try:
        model.generate_model(progress=progress)     # build() gave each electrode its element size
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
    ground = soil(project, layout)
    _check_soil(layout, ground)
    _check_size(layout, ground)
    model, networks = _solve(layout, ground, 1.0, lambda part: report(0.8*part))
    report(0.85)
    # The same layout with elements twice as large: how much do the
    # resistances still depend on the element size?
    fine = np.diag(model.resistance_matrix())
    try:
        coarse = np.diag(_solve(layout, ground, 2.0)[0].resistance_matrix())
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

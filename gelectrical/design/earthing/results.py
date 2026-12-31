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

"""Results of the earth networks and electrodes of a solved layout, for its
earth currents: voltages, currents and current densities (ADR 0080 D7).

Those of whole electrodes come from the stored solution. Those of single
elements need the solution in memory (:class:`.solver.SolvedLayout`)."""

import math

import numpy as np

from . import geometry, permissible
from .layout import CONDUCTOR_ROUND, phasors, signed
from .solver import current_vector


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


# Current density -------------------------------------------------------------

def densities(project, layout, currents, t_s=None):
    """Current density of the electrodes for earth currents, or None if it
    cannot be worked out: ``{'electrodes': {uid: A/m²}, 'limits': {uid: A/m²}
    or None, 'value', 'electrode', 'limit', 'ok', 'over': [uid], 'note'}``.
    ``electrode`` is the worst one, with its ``value`` and ``limit``: the
    highest against its limit, or the highest of all without limits.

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
    limits, note = permissible.electrode_densities(project, layout, t_s)
    # The limits differ only with two soil layers; otherwise the worst electrode is the one with the highest value
    worst = max(values, key=lambda uid: (values[uid]/limits[uid] if limits else 0, values[uid]))
    over = [uid for uid, value in values.items() if limits and value > limits[uid]]
    return {'electrodes': values, 'limits': limits, 'value': values[worst], 'electrode': worst,
            'limit': limits[worst] if limits else None, 'ok': not over if limits else None, 'over': over, 'note': note,
            'standard': permissible.density_standard(layout)}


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
        solved.pieces = {'kind': kinds, 'along': along, 'across': across, 'radius': radius, 'surface': data['surface'],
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


# Rows for the interface ------------------------------------------------------

def _row(caption, value, unit, tooltip):
    return {'caption': caption, 'value': value, 'unit': unit, 'tooltip': tooltip}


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
            if density['limits'] and len(set(density['limits'].values())) > 1:
                rows.append(_row('Limit of the density', density['limits'][item['uid']], 'A/m²', 'Limit for the soil layer in '
                                 'which the electrode lies. For an electrode in both layers it is the lower one of the two.'))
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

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
from .layout import SOIL_TWO_LAYERS, backfill_of, phasors, signed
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
    cannot be worked out: ``{'electrodes': {uid: A/m²}, 'metal': {uid: A/m²}, 'limits': {uid: A/m²}
    or None, 'layers': {uid: layer}, 'parts': {uid: {layer: {'value', 'surface',
    'limit'}}}, 'value', 'electrode', 'limit', 'ok', 'over': [uid], 'note'}``.

    The value of an electrode is its current divided by its surface. With two
    soil layers this is done for its part in each layer, against the limit of
    that layer, because the current gathers in the layer that conducts better
    (ADR 0102 D3). ``electrodes``, ``limits`` and ``layers`` are those of the
    worst part. ``electrode`` is the worst one, with its ``value`` and
    ``limit``: the highest against its limit, or the highest of all without limits.

    With backfill all this is at the edge of the soil, where the limit applies. ``metal`` is the average at the metal inside
    the backfill. It has no limit, as the formulas of the standards are for soil (ADR 0104 D6)."""
    if not any(phasors(currents).values()):
        return None
    limits, note = permissible.density(project, layout, t_s)
    parts = {}
    for uid, layers in _electrode_parts(layout, currents).items():
        parts[uid] = {layer: {'value': abs(current)/surface, 'surface': surface, 'limit': limits[layer] if limits else None}
                      for layer, (current, surface) in layers.items()}
    if not any(part['value'] for layers in parts.values() for part in layers.values()):
        return None

    def severity(part):
        return (part['value']/part['limit'] if limits else 0, part['value'])

    layers = {uid: max(found, key=lambda layer: severity(found[layer])) for uid, found in parts.items()}
    worst = {uid: parts[uid][layer] for uid, layer in layers.items()}
    electrode = max(worst, key=lambda uid: severity(worst[uid]))
    over = [uid for uid, part in worst.items() if limits and part['value'] > part['limit']]
    totals = electrode_currents(layout, currents)
    metal = {item['uid']: abs(totals[item['uid']])/geometry.surface(item) for item in layout['electrodes']
             if backfill_of(item) and item['uid'] in totals}
    return {'electrodes': {uid: part['value'] for uid, part in worst.items()}, 'metal': metal,
            'limits': {uid: part['limit'] for uid, part in worst.items()} if limits else None, 'layers': layers, 'parts': parts,
            'value': worst[electrode]['value'], 'electrode': electrode, 'limit': worst[electrode]['limit'],
            'ok': not over if limits else None, 'over': over, 'note': note,
            'standard': permissible.density_standard(layout)}


def _electrode_parts(layout, currents):
    """``{electrode uid: {layer: (current into the soil, surface in the soil)}}``. Uniform soil counts as the upper layer"""
    solution = layout['solution']
    if solution and solution.get('layers'):
        vector = current_vector(currents, solution['networks'])
        return {uid: {layer: (complex(np.dot(part['shares'], vector)), part['surface']) for layer, part in parts.items()}
                for uid, parts in solution['layers'].items()}
    each = electrode_currents(layout, currents) or {}
    return {item['uid']: {'upper': (each[item['uid']], geometry.surface(item))}
            for item in layout['electrodes'] if item['uid'] in each}


def elements(layout, solved):
    """The elements of a solution as pieces of the electrodes: ``{'kind':
    ['plate', 'strip' or 'round'], 'along', 'across' (vectors of the sides;
    across is 0 for a round conductor), 'radius' (0 for a flat piece), 'surface'
    (m², in the soil), 'electrode': [uid], 'backfill': [True for a piece of the edge of a backfill]}``. With backfill the
    pieces are those of its edge, where the current enters the soil: round around a rod or conductor, and the sides of a pit.
    None of them is metal."""
    if solved.pieces is None:
        data = solved.model.get_mesh()
        items = {item['uid']: item for item in layout['electrodes']}
        kinds = []
        filled = {uid for uid, item in items.items() if backfill_of(item)}
        for uid, line in zip(data['id'], data['line_radius']):
            kinds.append('plate' if line is None else 'round' if uid in filled or geometry.is_round(items[uid]) else 'strip')
        is_round = np.array([kind == 'round' for kind in kinds])
        along = np.array([sides[0] for sides in data['sides']], dtype=float)
        # A round conductor is calculated as a strip of the same effect; its own shape has no second side
        across = np.array([(0, 0, 0) if curved or sides[1] is None else sides[1]
                           for curved, sides in zip(is_round, data['sides'])], dtype=float)
        radius = np.array([(edge or line) if curved else 0 for curved, line, edge
                           in zip(is_round, data['line_radius'], data['backfill_radius'])], dtype=float)
        solved.pieces = {'kind': kinds, 'along': along, 'across': across, 'radius': radius, 'surface': data['surface'],
                         'electrode': data['id'], 'backfill': [uid in filled for uid in data['id']]}
    return solved.pieces


def element_densities(layout, solved, currents):
    """Current density of each element (A/m²)"""
    return np.abs(solved.model.I_unit @ current_vector(currents, solved.networks))/elements(layout, solved)['surface']


def highest_element_densities(layout, solved, currents):
    """``{electrode uid: {layer: A/m²}}``: the highest value of an element of each electrode in each soil layer it reaches"""
    highest = {}
    layers = solved.model.soil.layer_of(solved.model.get_mesh()['loc'][:, 2])
    for uid, layer, value in zip(elements(layout, solved)['electrode'], layers, element_densities(layout, solved, currents)):
        found = highest.setdefault(uid, {})
        found[str(layer)] = max(found.get(str(layer), 0.0), float(value))
    return highest


# Rows for the interface ------------------------------------------------------

def _row(caption, value, unit, tooltip):
    return {'caption': caption, 'value': value, 'unit': unit, 'tooltip': tooltip}


def _density_rows(parts, layered, metal):
    """Current density of an electrode, with two soil layers for each layer it reaches and with the limit there. ``metal``:
    that at the metal inside a backfill, or None without backfill"""
    where = 'electrode' if metal is None else 'edge of the backfill'
    if not layered:
        part = parts['upper']
        text = ('Average over the electrode: its current divided by its surface in the soil of %.3g m².' if metal is None else
                'Average at the edge of the backfill, where the soil starts: the current of the electrode divided by the surface '
                'there of %.3g m².')
        return [_row('Current density', part['value'], 'A/m²', text % part['surface'])]
    rows = []
    for layer, part in parts.items():
        rows.append(_row('Current density, %s layer' % layer, part['value'], 'A/m²', 'Average over the part of the %s in '
                         'the %s soil layer: the current from this part divided by its surface of %.3g m².'
                         % (where, layer, part['surface'])))
        if part['limit'] is not None:
            rows.append(_row('Limit, %s layer' % layer, part['limit'], 'A/m²', 'Highest permissible current density in the %s '
                             'soil layer.' % layer))
    return rows


def _backfill_rows(metal, concrete):
    """Results inside a backfill. ``concrete``: of :func:`.backfill.concrete` for this electrode, or None"""
    rows = [_row('Current density, metal', metal, 'A/m²', 'Average at the metal inside the backfill. For information only: the '
                 'limits of the standards are for soil.')]
    if concrete and concrete['limit'] is not None:
        rows.append(_row('IE limit, concrete', concrete['limit'], 'A', 'Highest current of this electrode by IEEE 80, Figure 26. '
                         'Above it the moisture in the concrete can turn into steam and split it.'))
    return rows


def electrode_results(layout, names, density=None, peaks=None, concrete=None):
    """``{electrode uid: rows}`` of the results of each electrode for the
    earth currents of the layout; a row is ``{'caption', 'value', 'unit',
    'tooltip'}``. ``names``: ``{network uid: name}``; ``density``: result of
    :func:`densities`; ``peaks``: of :func:`highest_element_densities`, None if
    the elements are not in memory; ``concrete``: of :func:`.backfill.concrete`"""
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
            metal = density['metal'].get(item['uid'])
            rows += _density_rows(density['parts'][item['uid']], layout['values']['soil'] == SOIL_TWO_LAYERS, metal)
            if peaks and item['uid'] in peaks:
                rows.append(_row('Highest density', max(peaks[item['uid']].values()), 'A/m²', 'At the element with the highest current '
                                 'density. More current flows into the soil near the ends and edges, so this is above the '
                                 'average. It depends on the element size and is not compared with the limit.'))
            if metal is not None:
                rows += _backfill_rows(metal, (concrete or {}).get(item['uid']))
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

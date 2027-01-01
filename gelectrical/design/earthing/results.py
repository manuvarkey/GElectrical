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
earth currents: voltages, currents and current densities (ADR 0105).

Those of whole electrodes come from the stored solution. Those of single
elements need the solution in memory (:class:`.solver.SolvedLayout`)."""

import math

import numpy as np

from . import backfill as backfills, geometry, permissible
from .layout import BACKFILL_CONCRETE, backfill_of, is_layered, layer_resistivities, phasors, signed, soil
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

# Shortest length (m) for which the current density is judged. Where a soil layer ends, the calculated density jumps, and in a
# very short part of an electrode it becomes very high. Real soil changes gradually, and the heat spreads, so such a part is
# judged together with what is next to it. 1 m is our choice, not from a standard (ADR 0105)
JUDGED_LENGTH = 1.0
EDGE = 'at the edge of the backfill'    # where the soil starts, in the words of the results


def densities(project, layout, currents, t_s=None):
    """Current density of the electrodes for earth currents against its limit, or None if it cannot be worked out:
    ``{'checks': {uid: [check]}, 'electrode', 'where', 'value', 'limit', 'ok', 'over': [uid], 'standard', 'note'}``.

    A check is ``{'where' (words for a sentence), 'layer', 'metal' (True at the metal inside a backfill), 'surface' (m²),
    'value', 'limit' (A/m²), 'ok'}``, see :func:`_checks`. The worst one is the first of an electrode. ``electrode``,
    ``where``, ``value`` and ``limit`` are those of the worst check of all, which is the highest against its limit."""
    limit = permissible.density(layout, t_s)
    ground = soil(project, layout)
    parts, checks = _electrode_parts(layout, currents), {}
    for item in layout['electrodes']:
        if item['uid'] in parts:
            checks[item['uid']] = _checks(item, parts[item['uid']], ground, limit)
    if not any(check['value'] for found in checks.values() for check in found):
        return None
    electrode = max(checks, key=lambda uid: _severity(checks[uid][0]))
    worst, over = checks[electrode][0], [uid for uid, found in checks.items() if not found[0]['ok']]
    return {'checks': checks, 'electrode': electrode, **{key: worst[key] for key in ('where', 'value', 'limit', 'ok')},
            'over': over, 'standard': limit.standard, 'note': limit.note}


def _severity(check):
    return check['value']/check['limit']


def _checks(electrode, parts, ground, limit):
    """Checks of one electrode, the worst first. The current must not dry out what is around the metal: that is the soil,
    or with backfill first the backfill at the metal, and then the soil at the edge of the backfill. Each soil layer that
    the electrode reaches is judged by itself, because the current gathers in the one that conducts better."""
    backfill, rho = backfill_of(electrode), layer_resistivities(ground)
    # Step 1: the surfaces that give current: [(words, is it metal in a backfill, {layer: m²}, {layer: A/m²})]
    edges = {layer: surface for layer, (_current, surface) in parts.items()}
    places = [(EDGE if backfill else '', False, edges, {layer: limit.at(rho[layer]) for layer in parts})]
    if backfill:
        # The metal is divided between the layers as the edge of the backfill is
        share = geometry.surface(electrode)/sum(edges.values())
        places.append(('at the metal', True, {layer: surface*share for layer, surface in edges.items()},
                       dict.fromkeys(parts, limit.at(backfill.rho, backfill.material == BACKFILL_CONCRETE))))

    # Step 2: each of them in each layer
    checks = {}
    for words, metal, surfaces, limits in places:
        for layer in parts:
            shares, over = _judged_with(layer, parts, electrode, ground)
            surface = sum(share*surfaces[name] for name, share in shares.items())
            value = sum(share*abs(parts[name][0]) for name, share in shares.items())/surface
            most = sum(share*surfaces[name]*limits[name] for name, share in shares.items())/surface
            where = ' '.join(text for text in (words, over) if text)
            # A short electrode is judged as a whole, which is the same check for both layers
            checks[where] = {'where': where, 'layer': layer, 'metal': metal, 'surface': surface, 'value': value, 'limit': most,
                             'ok': value <= most}
    return sorted(checks.values(), key=_severity, reverse=True)


def _judged_with(layer, parts, electrode, ground):
    """``({layer: share}, words)``: how much of each part of an electrode is judged for the part in ``layer``. That is all of
    this part. If it is shorter than JUDGED_LENGTH, so much of the part in the other layer is added that both have this
    length together, or all of it if the electrode is shorter."""
    if not is_layered(ground):
        return {layer: 1.0}, ''
    if len(parts) == 1:
        return {layer: 1.0}, 'in the %s layer' % layer
    top, bottom = backfills.depths(electrode)
    lengths = {'upper': ground.layer_depth - top, 'lower': bottom - ground.layer_depth}
    other = 'lower' if layer == 'upper' else 'upper'
    share = min(max(JUDGED_LENGTH - lengths[layer], 0.0)/lengths[other], 1.0)
    words = ('in the %s layer' % layer if not share else 'over the whole electrode' if share == 1.0
             else 'over %g m with the part in the %s layer' % (JUDGED_LENGTH, layer))
    return {layer: 1.0, other: share}, words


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


def _density_rows(checks, standard):
    """Current density of an electrode and its limit, for each of its checks"""
    rows = []
    for check in checks:
        what, place = (', ' + check['where'], ' ' + check['where']) if check['where'] else ('', '')
        rows += [_row('Current density' + what, check['value'], 'A/m²', 'Average%s: the current divided by the surface there of '
                      '%.3g m².' % (place, check['surface'])),
                 _row('Limit' + what, check['limit'], 'A/m²', 'Highest permissible current density%s by %s, for this fault.'
                      % (place, standard))]
    return rows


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
        if density and item['uid'] in density['checks']:
            rows += _density_rows(density['checks'][item['uid']], density['standard'])
            if peaks and item['uid'] in peaks:
                # The elements are those of the edge of the soil, also with backfill
                place = EDGE if backfill_of(item) else ''
                rows.append(_row('Highest density' + (', ' + place if place else ''), max(peaks[item['uid']].values()), 'A/m²',
                                 'At the element with the highest current density%s. More current flows into the soil near the '
                                 'ends and edges, so this is above the average there. It depends on the element size and is not '
                                 'compared with the limit.' % (' ' + place if place else '')))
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
        rows = [_row('RE', r[k][k], 'Ω', 'Resistance of the earth network to remote earth.')]
        for m, other in enumerate(uids):
            if m != k:
                rows.append(_row('RT to %s' % names.get(other, ''), r[k][m], 'Ω', 'Transfer resistance: voltage that 1 A '
                                 'in one earth network causes in the other one through the soil.'))
        if voltages:
            rows += [_row('IE', signed(totals.get(uid, 0)), 'A', 'Current from the earth network into the soil. A negative '
                          'value flows back into it.'),
                     _row('UE', voltages[uid], 'V', 'Size of the voltage of the earth network to remote earth with the earth currents '
                          'of the layout.')]
        results[uid] = rows
    return results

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

"""Backfill of electrodes (ADR 0104): the space it takes, whether it can be calculated, and what the user should know about
it. The inputs are in :mod:`.layout`; :mod:`.solver` hands them to the library."""

from dataclasses import dataclass

import earthing as library
import shapely

from . import geometry
from .layout import BACKFILL_CONCRETE, BACKFILL_NONE, ELECTRODE_TYPES, LayoutError, backfill_of, electrode_name, fields_of, \
    is_layered, plain, soil

# Soil resistivities (Ω·m) of Figure 26 of IEEE 80. It is not extrapolated
FIGURE_26_RHO = (10.0, 750.0)
FIGURE_26 = 'IEEE 80, Figure 26'
THIN = 0.001    # m: thickness of a strip or plate where its space is compared with other electrodes


@dataclass(frozen=True)
class Body:
    """Space that an electrode or its backfill takes. ``pieces``: its parts seen from above, each a polygon without corners
    that point inwards (shapely); ``top`` and ``bottom``: depths (m)"""
    pieces: tuple
    top: float
    bottom: float

    @property
    def plan(self):
        return shapely.union_all(self.pieces)

    def overlaps(self, other):
        # Touching bodies do not overlap
        return (self.top < other.bottom and other.top < self.bottom
                and self.plan.intersection(other.plan).area > 1e-9)


def body(electrode, size):
    """:class:`Body` of an electrode for a ``size`` as in :class:`.layout.Backfill`: diameter, or width and height, or width,
    height and thickness"""
    parts = geometry.parts(electrode)
    part = parts[0]
    if isinstance(part, geometry.Plate):
        width, height, thickness = size
        vertical = part.normal[2] == 0
        x, y, z = part.centre
        # Second direction on the plan: across a vertical plate, along the height of a horizontal one
        (ux, uy), across, high = (part.normal[:2], thickness, height) if vertical else (part.up[:2], height, thickness)
        corners = [(x + a*uy*width/2 + b*ux*across/2, y - a*ux*width/2 + b*uy*across/2)
                   for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
        return Body((shapely.Polygon(corners),), -z - high/2, -z + high/2)
    if electrode['type'] == 'rod':
        return Body((shapely.Point(part.start[:2]).buffer(size[0]/2, quad_segs=8),), -part.start[2], -part.end[2])
    width, height = size
    # A trench goes as far past the end of the conductor as to its sides, so that it is closed at the corners
    pieces = [shapely.LineString([line.start[:2], line.end[:2]]).buffer(width/2, cap_style='square') for line in parts]
    depth = -part.start[2]
    return Body(tuple(pieces), depth - height/2, depth + height/2)


def backfill_body(electrode):
    """:class:`Body` of the backfill of an electrode, or None"""
    backfill = backfill_of(electrode)
    return body(electrode, backfill.size) if backfill else None


def _metal_size(electrode):
    """Size of the metal of an electrode, in the form of :attr:`.layout.Backfill.size`"""
    values = electrode['values']
    if electrode['type'] == 'plate':
        return values['width'], values['height'], THIN
    if electrode['type'] == 'rod':
        return (values['diameter']/1000,)
    if geometry.is_round(electrode):
        return values['diameter']/1000, values['diameter']/1000
    return values['width']/1000, THIN


def display(electrode):
    """``{'plan': [[[x, y], ...], ...], 'top', 'bottom'}`` for the views: the pieces of the backfill seen from above, all with
    their points in the same direction so that they can be filled as one shape, and its depths (m). None without backfill"""
    found = backfill_body(electrode)
    if found is None:
        return None
    return {'plan': [[[round(x, 4), round(y, 4)] for x, y in shapely.geometry.polygon.orient(piece).exterior.coords[:-1]]
                     for piece in found.pieces],
            'top': round(found.top, 4), 'bottom': round(found.bottom, 4)}


# What cannot be calculated ----------------------------------------------------

def problem(electrode):
    """Why the backfill of an electrode cannot be calculated, or None"""
    backfill = backfill_of(electrode)
    if backfill is None:
        return None
    if not backfill.rho:
        return 'Enter the resistivity of the backfill, from the data sheet of the material.'
    metal, space = _metal_size(electrode), body(electrode, backfill.size)
    if electrode['type'] == 'rod':
        return None if backfill.size > metal else 'The hole must be wider than the rod.'
    if electrode['type'] == 'plate':
        if backfill.size[0] < metal[0] or backfill.size[1] < metal[1]:
            return 'The pit must be at least as wide and as high as the plate.'
        return None if space.top > -1e-9 else 'The pit reaches above the ground. Make it smaller, or put the plate deeper.'
    if backfill.size[0] <= metal[0] or backfill.size[1] <= metal[1]:
        return 'The trench must be wider and higher than the conductor.'
    if space.top < -1e-9:
        return 'The trench reaches above the ground. Make it lower, or put the conductor deeper.'
    # The library takes a trench as a round one with the same cross-section, which must fit too
    depth, half = electrode['values']['depth'], geometry.parts(electrode)[0].width/2
    if backfill.radius <= half:
        return ('The trench is too small. It is calculated as a round one with the same cross-section, and that is not wider than '
                'the conductor. Make it wider or higher.')
    if backfill.radius > depth:
        return ('The trench is too large for its depth. It is calculated as a round one with the same cross-section, and that '
                'reaches above the ground. Make it smaller, or put the conductor deeper.')
    return None


def _networks_touching(layout):
    """``[(electrode, electrode)]`` of two earth networks, where one is in the backfill of the other or their backfills
    overlap. The library cannot calculate that."""
    items = [item for item in layout['electrodes'] if not problem(item)]
    filled = [item for item in items if backfill_of(item)]
    if not filled or len({item['network'] for item in items}) < 2:
        return []
    bodies = {item['uid']: backfill_body(item) or body(item, _metal_size(item)) for item in items}
    tree = shapely.STRtree([bodies[item['uid']].plan for item in items])     # to compare only what is close together
    found = {}
    for item in filled:
        for index in tree.query(bodies[item['uid']].plan):
            other = items[index]
            if other['network'] != item['network'] and bodies[item['uid']].overlaps(bodies[other['uid']]):
                found.setdefault(frozenset((item['uid'], other['uid'])), (item, other))
    return list(found.values())


def problems(layout):
    """``[(text, [electrode uid])]``: what must be changed before the layout can be calculated"""
    found = {}
    for item in layout['electrodes']:
        text = problem(item)
        if text:
            found.setdefault(text, []).append(item)
    results = [('%s: %s' % (_names(items), text), [item['uid'] for item in items]) for text, items in found.items()]
    for item, other in _networks_touching(layout):
        results.append(('The backfill of %s reaches %s, which belongs to another earth network. Put them in one earth network, or '
                        'move them apart.' % (electrode_name(item), electrode_name(other)), [item['uid'], other['uid']]))
    return results


def _names(items):
    """Names for a message, at most three. Electrodes with the same name are counted: "plate, rod or pipe (4)\""""
    counts = {}
    for item in items:
        name = electrode_name(item)
        counts[name] = counts.get(name, 0) + 1
    names = [name if count == 1 else '%s (%d)' % (name, count) for name, count in counts.items()]
    return ', '.join(names[:3]) + (' and others' if len(names) > 3 else '')


def check(layout):
    """Raises LayoutError if the backfill of a layout cannot be calculated"""
    for text, _uids in problems(layout):
        raise LayoutError(text, 'values.backfill')


# What the user should know ------------------------------------------------------

def _soils(space, ground):
    """Resistivities of the soil layers that a body reaches"""
    if not is_layered(ground):
        return [ground.rho]
    return ([ground.rho] if space.top < ground.layer_depth else []) + ([ground.rho_lower] if space.bottom > ground.layer_depth else [])


def warnings(electrode, ground):
    """Texts on a backfill that can be calculated, but makes the electrode worse or is calculated less accurately"""
    backfill, texts = backfill_of(electrode), []
    if backfill is None or problem(electrode):
        return texts
    space = backfill_body(electrode)
    best = min(_soils(space, ground))
    if backfill.rho > best:
        texts.append('The backfill conducts worse than the soil around it (%s against %s Ω·m), so it makes the electrode worse.'
                     % (plain(backfill.rho), plain(best)))
    if electrode['type'] in ('strip', 'mesh') and len(_soils(space, ground)) > 1:
        texts.append('The trench reaches both soil layers. It is calculated as if all of it were in the layer of the conductor, so the '
                     'resistance can be about 10 % too low.')
    return texts


def layout_warnings(layout, ground):
    """The :func:`warnings` of all electrodes as ``[(text, [electrode uid])]``"""
    found = {}
    for item in layout['electrodes']:
        for text in warnings(item, ground):
            found.setdefault(text, []).append(item)
    return [('%s: %s' % (_names(items), text), [item['uid'] for item in items]) for text, items in found.items()]


def without(electrode):
    """The same electrode without backfill"""
    return dict(electrode, values=dict(electrode['values'], backfill=BACKFILL_NONE))


def alone_text(electrode, alone):
    """The line on the effect of the backfill. ``alone``: resistances ``(with, without backfill)``"""
    return ('This %s alone: %s Ω, against %s Ω without backfill. The effect on the whole layout is smaller.'
            % (electrode['type'], *('%.3g' % value for value in alone)))


def fields(electrode, ground=None, alone=None):
    """Fields of an electrode for the inspector, as :func:`.layout.fields_of`, with messages: what is wrong with the backfill or
    to know about it under the choice, and its effect and accuracy under its size. ``ground``: the soil, None if it is not known yet;
    ``alone``: resistances ``(with, without backfill)`` or None"""
    result = fields_of(ELECTRODE_TYPES[electrode['type']].values, electrode['values'])
    backfill = backfill_of(electrode)
    if backfill is None:
        return result
    wrong = problem(electrode)
    texts = [wrong] if wrong else warnings(electrode, ground) if ground else []
    if texts:
        result['backfill']['message'] = {'status': 'failed' if wrong else 'warning', 'text': ' '.join(texts)}
    elif backfill.material == BACKFILL_CONCRETE:
        result['backfill']['message'] = {'status': 'info', 'text': 'The current is checked so that the concrete does not split.'}
    notes = [alone_text(electrode, alone)] if alone and not wrong else []
    # The library is less accurate here, and too low is the unsafe side (ADR 0104, Accuracy)
    if electrode['type'] == 'plate' and ground and not wrong and backfill.rho < max(_soils(backfill_body(electrode), ground)):
        notes.append('The resistance of a plate with this backfill can be up to 6 % too low.')
    if notes:
        last = {'rod': 'hole_diameter', 'plate': 'pit_thickness'}.get(electrode['type'], 'trench_height')
        result[last]['message'] = {'status': 'info', 'text': ' '.join(notes)}
    return result


def left_out(layout):
    """``[(text, [electrode uid])]`` for electrodes that the solution has left out: the library counts metal that lies in the
    backfill or on the conductor of another electrode of the same earth network once"""
    solution = layout['solution']
    if not solution or solution['electrodes'] is None or not solution['alone']:
        return []
    items = [item for item in layout['electrodes'] if item['uid'] not in solution['electrodes']]
    return [('%s: in the backfill of another electrode. The calculation counts the place once, so the resistance is a little '
             'too high.' % _names(items), [item['uid'] for item in items])] if items else []


# Concrete ------------------------------------------------------------------------

def concrete(project, layout, currents):
    """Can the concrete around an electrode split? ``{electrode uid: {'current', 'limit' (A), 'ok', 'text'}}`` for the
    electrodes in concrete, with ``currents`` ``{electrode uid: A}``.

    A very high current turns the moisture in the concrete into steam. The highest current is that of Figure 26 of IEEE 80. It
    depends on the soil and on the resistance of the electrode alone, not on the time of the fault. In two soil layers the
    lower resistivity counts, which gives the lower limit. Outside of the resistivities of the figure ``limit`` and ``ok`` are None."""
    ground, alone, found = soil(project, layout), layout['solution']['alone'], {}
    for item in layout['electrodes']:
        backfill = backfill_of(item)
        if backfill is None or backfill.material != BACKFILL_CONCRETE or item['uid'] not in currents or item['uid'] not in alone:
            continue
        soils = _soils(backfill_body(item), ground)
        inside = FIGURE_26_RHO[0] <= min(soils) and max(soils) <= FIGURE_26_RHO[1]
        limit = float(library.max_current_concrete(min(soils), alone[item['uid']][0])) if inside else None
        current = abs(currents[item['uid']])
        ok = current <= limit if inside else None
        if not inside:
            text = 'It is not checked whether the concrete can split. %s is for soil of %g to %g Ω·m only.' % (FIGURE_26, *FIGURE_26_RHO)
        elif ok:
            text = 'The current is within the highest one for the concrete, %.3g A (%s).' % (limit, FIGURE_26)
        else:
            text = 'The concrete can split: the current is above the highest one for it, %.3g A (%s).' % (limit, FIGURE_26)
        found[item['uid']] = {'current': current, 'limit': limit, 'ok': ok, 'text': text}
    return found


def concrete_warnings(layout, checks):
    """``[(text, [electrode uid])]`` of the :func:`concrete` checks that are not passed or could not be made"""
    items = [item for item in layout['electrodes'] if item['uid'] in checks]
    results = []
    split = [item for item in items if checks[item['uid']]['ok'] is False]
    if split:
        results.append(('%s: the concrete can split. The current is above the highest one of %s.' % (_names(split), FIGURE_26),
                        [item['uid'] for item in split]))
    outside = [item for item in items if checks[item['uid']]['ok'] is None]
    if outside:
        results.append(('%s: %s' % (_names(outside), checks[outside[0]['uid']]['text']), [item['uid'] for item in outside]))
    return results

#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
# gElectrical
# An electrical network analysis program
# Copyright (C) 2014-2026 Manu Varkey <manuvarkey@gmail.com>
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
# along with this program.  If not, see <http://www.gnu.org/licenses/>.

"""SVG of a planned earth diagram."""

import math

from ..svgparts import ABSENT, LINE_STEP, OTHER_COLOUR, Drawing, aria_label, caption, escape, level_colours
from . import signs
from .canvas import Canvas, Stroke
from .layout import (PE_Y, PHASE_Y, ArrowColumn, DownColumn, EarthColumn, FarColumn, JointColumn, LinkColumn,
                     NeutralColumn, PortColumn)
from .parts import FLOATING, NONE, OPEN_A, OPEN_B, OPEN_ONE, Branch, Link, Node, Source
from .signs import BAR_WIDTH, LINK, NEUTRAL, PE_WIDTH, RETURN, SOIL, VOLTAGE_COLOURS

OFFSET = 10       # phases and return conductor stand this far left and right of the middle

RETURN_STROKE, PEN_STROKE = Stroke('ret', RETURN), Stroke('ret pen', RETURN)
ABSENT_STROKE = Stroke('absent', ABSENT)
NEUTRAL_STROKE, LINK_STROKE, SOIL_STROKE = Stroke('neutral', NEUTRAL), Stroke('link', LINK), Stroke('soil', SOIL)


def svg(plan):
    """:class:`.Drawing` of a :class:`.layout.Plan`"""
    painter = _Painter(plan)
    for kind, draw in ((Node, painter.node), (Branch, painter.branch), (Source, painter.source)):
        for key, item in plan.diagram.of(kind).items():
            draw(key, item)
    for number, group in enumerate(plan.points.groups):
        painter.group(number, group)
    for uid in plan.leaving:
        painter.earth(uid)
    for key, link in plan.diagram.of(Link).items():
        painter.link(key, link)
    first = plan.tree.tops[0] if plan.tree.tops else None
    return Drawing(painter.body(), math.ceil(max(plan.right, 260)), math.ceil(_bottom(plan) + 20),
                   round(plan.x[first] if first else 0))


def _bottom(plan):
    """Lower edge of all that is drawn"""
    return max([0] + [y + 62 for y in plan.y.values()] + [y + 20 for y in plan.tracks.values()]
               + [plan.foot(uid) + 72 for uid in plan.leaving]
               + [plan.level[column] + 20 + LINE_STEP*len(plan.points.far(column.uid))
                  for column in plan.columns if isinstance(column, FarColumn)])


def _hit(x, y, width, height):
    """Area that the pointer finds an item at"""
    return '<rect class="hit" x="%.1f" y="%.1f" width="%.1f" height="%d"/>' % (x, y, width, height)


class _Painter:
    """Draws the parts one by one: conductors on the canvas, and the signs and
    captions of each item (``shapes``) on top of them"""

    def __init__(self, plan):
        self.plan, self.items, self.canvas = plan, plan.diagram.items, Canvas()
        self.number = {key: i for i, key in enumerate(self.items)}
        self.shapes = {key: [] for key in self.items}
        self.colours = level_colours(plan.diagram.voltages, VOLTAGE_COLOURS)

    def body(self):
        """All together, conductors below the signs"""
        return '\n'.join(self.canvas.svg() + [
            '<g class="item" data-item="%d" tabindex="0" role="button" aria-label="%s">%s</g>'
            % (self.number[key], aria_label(item), ''.join(self.shapes[key])) for key, item in self.items.items()])

    def _phase(self, node):
        return Stroke('phase', self.colours.get(self.items[('r', node)].colour, OTHER_COLOUR))

    # Nodes, branches and sources

    def node(self, key, item):
        x0, x1 = self.plan.bars[key]
        y, ends = self.plan.y[key], (self.number[key],)
        self.canvas.across(y + PHASE_Y, x0, x1, Stroke('bar', self._phase(key[1]).colour, BAR_WIDTH), ends)
        self.canvas.across(y + PE_Y, x0, x1, Stroke('bar pebar', RETURN, PE_WIDTH), ends)
        self.shapes[key] += [_hit(x0, y - 14, x1 - x0, 30), caption(x1 + 8, y - 2, item)]

    def branch(self, key, item):
        """A line or switching device: phases on the left, return conductor on
        the right"""
        x, y = self.plan.x[key], self.plan.y[key]
        for node in (item.a, item.b):
            self._to_bar(key, node, PHASE_Y, -OFFSET, self._phase(node), 8 if item.device else 0)
        colour = self._phase(item.a).colour
        if item.device:
            self.shapes[key].append(self._contact(x - OFFSET, y, item.closed, colour))
        self._return_conductor(key, item)
        # Impedances, on the side where the model has them
        if item.phase_z:
            self.shapes[key].append(signs.box(x - OFFSET, y, colour))
        if item.return_z:
            self.shapes[key].append(signs.box(x + OFFSET, y, RETURN))
        self.shapes[key] += [_hit(x - 21, y - 20, 42, 40), caption(x + OFFSET + 14, y + 1 - 6*len(item.lines), item)]

    def source(self, key, item):
        """Only the phases go through a source; the neutral has its own lead"""
        x, y, shapes = self.plan.x[key], self.plan.y[key], self.shapes[key]
        for node in item.nodes:
            self._to_bar(key, node, PHASE_Y, 0, self._phase(node), 16)
        colours = [self._phase(node).colour for node in item.nodes]
        shapes.append('<g class="symbol" transform="translate(%.1f %.1f)" stroke="%s" color="%s">%s</g>'
                      % (x, y, colours[0], colours[0], signs.source_symbol(item.symbol, colours)))
        for i, (uid, z_n) in enumerate(item.neutrals):
            lead, above = self.plan.lead(key, i), i == 0   # texts above the first lead, below the second
            if uid is None:
                self.canvas.across(lead, x - 34, x - 14, NEUTRAL_STROKE, (self.number[key],))
                shapes.append(signs.gap(x - 38, lead))
                continue
            shapes.append('<text class="small" x="%.1f" y="%.1f">N</text>' % (x - 26, lead + (-4 if above else 12)))
            if z_n:
                column = self.plan.columns[NeutralColumn(key, i)]
                shapes += [signs.flat_box(column - 4, lead, NEUTRAL), '<text class="line" x="%.1f" y="%.1f">%s</text>'
                           % (column - 6, lead + (-10 if above else 18), escape(z_n))]
        shapes += [_hit(x - 20, y - 20, 40, 40), caption(x + 24, y + 1 - 6*len(item.lines), item)]

    @staticmethod
    def _contact(x, y, closed, colour):
        """Contact of a switching device"""
        if closed:
            return ('<path class="contact" d="M%.1f %.1fv16" stroke="%s"/><rect x="%.1f" y="%.1f" width="8" height="8" '
                    'fill="%s"/>' % (x, y - 8, colour, x - 4, y - 4, colour))
        return ('<path class="contact" d="M%.1f %.1fl-9 -14" stroke="%s"/>' % (x, y + 8, colour)
                + '<circle cx="%.1f" cy="%.1f" r="2.2" fill="#fff" stroke="%s"/>' % (x, y - 8, colour))

    def _return_conductor(self, key, item):
        x, y, shapes, ends = self.plan.x[key] + OFFSET, self.plan.y[key], self.shapes[key], (self.number[key],)
        there = item.state != NONE
        stroke = (PEN_STROKE if item.pen else RETURN_STROKE) if there else ABSENT_STROKE
        breaks = {OPEN_A: (item.a,), OPEN_B: (item.b,), FLOATING: (item.a, item.b), NONE: (item.a, item.b)}.get(item.state, ())
        for node in (item.a, item.b):
            if node not in breaks:
                self._to_bar(key, node, PE_Y, OFFSET, stroke, 0)
                continue
            # Ends a clear distance before the bar, with a mark
            bar = ('r', node)
            if (key, bar) in self.plan.tracks:
                end, mark = y + 18, y + 23
            else:
                side = 1 if self.plan.y[bar] > y else -1
                end = self.plan.y[bar] - 26*side
                mark = end + 5*side
            self.canvas.down(x, y, end, stroke, ends)
            if there:
                shapes.append(signs.gap(x, mark))
        if not there:
            shapes.append('<g transform="translate(%.1f %.1f)" stroke="%s"><circle r="6" fill="#fff" stroke-width="1.6"/>'
                          '<path d="M-4 4 4 -4" stroke-width="1.6"/></g>' % (x, y, ABSENT))
        elif item.state == OPEN_ONE:
            shapes.append(signs.gap(x, y))

    def _to_bar(self, key, node, bar_y, offset, stroke, begin):
        """Conductor of an item to a bar of a node: ``bar_y`` is PHASE_Y or
        PE_Y. It stands ``offset`` px beside the middle of the item and starts
        ``begin`` px above or below it."""
        plan, canvas, bar = self.plan, self.canvas, ('r', node)
        x, y, target = plan.x[key], plan.y[key], plan.y[bar] + bar_y
        ends = (self.number[key], self.number[bar])
        if (key, bar) in plan.tracks:
            # Loop: down to its track, across, and up in the free column of the node
            track = plan.tracks[(key, bar)] + (8 if bar_y == PE_Y else 0)
            start = plan.columns.get(PortColumn(key, key), x)
            at = plan.columns[PortColumn(key, bar)] + offset/2
            if start != x:
                canvas.across(y, x + offset, start + offset, stroke, ends)
                canvas.down(start + offset, y, track, stroke, ends)
            else:
                canvas.down(start + offset, y + begin, track, stroke, ends)
            canvas.across(track, start + offset, at, stroke, ends)
            canvas.down(at, target, track, stroke, ends)
        elif plan.y[bar] > y and abs(plan.x[bar] - x) > 0.1:
            # A source with several secondary nodes below it, side by side
            at, turn = plan.x[bar] + offset, y + 34
            leave = x + math.copysign(6, plan.x[bar] - x)
            canvas.down(leave, y + begin - 3, turn, stroke, ends)
            canvas.across(turn, leave, at, stroke, ends)
            canvas.down(at, turn, target, stroke, ends)
        else:
            at = x + offset
            canvas.down(at, y + (begin if plan.y[bar] > y else -begin), target, stroke, ends)
        canvas.dot(at, target, stroke.colour)

    # Earth networks

    def group(self, number, group):
        """From the neutrals and PE bars of a group to their earth network, or
        to an arrow with its name where that stands elsewhere"""
        plan, canvas, key, network = self.plan, self.canvas, group.key, ('e', group.uid)
        home = plan.points.home[group.uid] == number
        end = plan.columns[EarthColumn(group.uid) if home else ArrowColumn(number)]
        ends = tuple(dict.fromkeys([self.number[key], *(self.number[('r', node)] for node in group.nodes), self.number[network]]))
        if group.neutrals:
            leads = [plan.lead(key, i) for i in group.neutrals]
            begin, joint = leads[0], plan.columns.get(JointColumn(number))
            for lead in leads:
                canvas.across(lead, joint or end, plan.x[key] - 14, NEUTRAL_STROKE, ends)
            if joint:
                self._join(number, group, joint, leads, ends)
                canvas.across(begin, end, joint, RETURN_STROKE, ends)
            stroke = RETURN_STROKE if joint else NEUTRAL_STROKE
        else:
            begin, stroke = plan.y[key] + PE_Y, RETURN_STROKE
            canvas.dot(end, begin, RETURN)
        if not home:
            canvas.down(end, begin, begin + 20, stroke, ends)
            canvas.across(begin + 20, end, end + 12, stroke, ends)
            self.shapes[network].append(signs.arrow(end + 12, begin + 20, 'to ' + self.items[network].title, stroke.colour))

    def _join(self, number, group, joint, leads, ends):
        """One conductor up and down past all the points of a group"""
        plan, canvas = self.plan, self.canvas
        heights, turn = list(leads), plan.y[group.key] + 46
        for node in group.nodes:
            key = ('r', node)
            bar, node_ends = plan.y[key] + PE_Y, (self.number[key], self.number[('e', group.uid)])
            aside = plan.columns.get(DownColumn(number, node))
            if aside is None:
                heights.append(bar)
                continue
            canvas.across(turn, joint, aside, RETURN_STROKE, node_ends)
            canvas.down(aside, turn, bar, RETURN_STROKE, node_ends)
            canvas.dot(aside, bar, RETURN)
            heights.append(turn)
            turn += 10
        canvas.down(joint, min(heights), max(heights), RETURN_STROKE, ends)
        for height in heights:
            canvas.dot(joint, height, RETURN)

    def earth(self, uid):
        """Resistance and remote earth, below the point where all the
        conductors of an earth network meet"""
        plan, key = self.plan, ('e', uid)
        item, shapes = self.items[key], self.shapes[key]
        x, start, foot = plan.columns[EarthColumn(uid)], plan.start[uid], plan.foot(uid)
        home = plan.points.home.get(uid)
        ends = (*([] if home is None else [self.number[plan.points.groups[home].key]]), self.number[key])
        # The line stops at the resistance and goes on below it
        for y0, y1 in ([(start, foot + 46)] if item.ideal else [(start, foot + 14), (foot + 38, foot + 46)]):
            self.canvas.down(x, y0, y1, SOIL_STROKE, ends)
        if not item.ideal:
            shapes.append('<path class="electrode" d="M%.1f %.1f%s" stroke="%s"/>' % (x, foot + 38, signs.RESISTOR, SOIL))
        shapes += [signs.earth_sign(x, foot + 46), _hit(x - 12, foot + 12, 24, 46), caption(x + 14, foot + 22, item)]
        far = plan.points.far(uid)
        if far:
            column, level = plan.columns[FarColumn(uid)], plan.level[FarColumn(uid)]
            self.canvas.across(level, x, column, RETURN_STROKE, (self.number[key],))
            self.canvas.dot(x, level, RETURN)
            shapes += [signs.arrow(column, level + LINE_STEP*i, 'to ' + plan.group_name(group), RETURN)
                       for i, group in enumerate(far)]

    def link(self, key, item):
        """An earth link, as a line or with an arrow at both ends"""
        plan, canvas, shapes = self.plan, self.canvas, self.shapes[key]
        ends = (self.number[key], self.number[('e', item.a)], self.number[('e', item.b)])
        way = plan.ways.get(key)
        marked = way.uid if way else item.a   # the end with the impedance
        for uid in (item.a, item.b):
            column = plan.columns.get(LinkColumn(key, uid))
            if column is None or (way and uid != marked):
                continue
            x, level = plan.columns[EarthColumn(uid)], plan.level[LinkColumn(key, uid)]
            canvas.dot(x, level, LINK)
            if uid == marked:
                shapes += [signs.hexagon(column + 6, level), _hit(column - 10, level - 10, 32, 20),
                           caption(column - 6, level + 20, item)]
            if way:
                other = plan.columns[EarthColumn(item.other(uid))]
                canvas.across(level, x, way.x, LINK_STROKE, ends)
                canvas.down(way.x, level, way.target, LINK_STROKE, ends)
                canvas.across(way.target, way.x, other, LINK_STROKE, ends)
                canvas.dot(other, way.target, LINK)
            else:
                tip = column + (30 if uid == marked else 0)
                canvas.across(level, x, tip, LINK_STROKE, ends)
                shapes.append(signs.arrow(tip, level, plan.link_text(key, uid), LINK))

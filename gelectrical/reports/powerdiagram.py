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

"""Drawing of the power network (ADR 0067): a tree of symbols with captions,
as SVG. What the symbols stand for comes from the caller
(:func:`.networkgraphs.power_graph`); this module only places and draws them.
:mod:`.graphpage` makes the page around it."""

import math
from dataclasses import dataclass, field

from .svgparts import ABSENT, OTHER_COLOUR, SYMBOLS, Drawing, aria_label, caption, caption_width, level_colours

# Size of a symbol, distance between the rows and between columns (px)
SYMBOL = 32
ROW = 84
GAP = 26
PORT, TRACK = 24, 14   # column and row of a line that closes a loop

# Line colours, by position. Text never uses them, so they carry only the
# voltage level, which the legend and the tooltips name too.
COLOURS = ('#2563eb', '#d97706', '#16a34a', '#7c3aed', '#db2777')


@dataclass
class Item:
    """One symbol of the graph. ``kind`` is ``'bus'`` (drawn as a bar) or a
    key of :data:`SYMBOLS`; ``lines`` are the caption lines below the
    ``title``; ``details`` are the ``(heading, [(name, value)])`` groups of
    the tooltip, the most important group first."""
    key: object
    kind: str
    title: str
    lines: list = field(default_factory=list)
    details: list = field(default_factory=list)
    colour: str = ''    # key of a colour (voltage level), '' for none
    muted: bool = False  # out of service or open: grey and dashed


@dataclass
class Graph:
    """Items joined by plain lines. ``roots`` are the keys the drawing
    starts from, at the top. ``colours`` gives the caption of each colour key
    in the order of the legend."""
    title: str
    note: str
    items: dict = field(default_factory=dict)      # {key: Item}
    joins: list = field(default_factory=list)      # [(key, key, dotted)]
    roots: list = field(default_factory=list)
    colours: dict = field(default_factory=dict)    # {colour key: caption}

    def add(self, item):
        self.items[item.key] = item
        return item.key

    def join(self, a, b, dotted=False):
        self.joins.append((a, b, dotted))


# Layout ----------------------------------------------------------------------

def layout(graph):
    """``(positions, tree, others, ports)``: ``{key: (x, y)}`` of every item,
    the joins that make the tree, the joins that close a loop, and for these
    ``{(number of the join, item): x}``, a free column where the line runs down
    from the item, with ``{(number of the join, None): y}``, its track across.

    The items are reached row by row from the roots. Each one stands above
    the middle of what it feeds, and gets a column wide enough for its caption
    and everything below it, so a radial network has no crossing lines."""
    # Step 1: tree by a breadth-first walk from all roots together; items
    # that no root reaches start a tree of their own
    neighbours = {key: [] for key in graph.items}
    for index, (a, b, _dotted) in enumerate(graph.joins):
        neighbours[a].append((b, index))
        neighbours[b].append((a, index))
    row, children, order, tree = {}, {key: [] for key in graph.items}, [], set()
    starts = [key for key in graph.roots if key in graph.items]
    tops = []

    def walk(queue):
        for key in queue:   # grows while it is read
            for other, index in neighbours[key]:
                if other not in row:
                    row[other] = row[key] + 1
                    children[key].append(other)
                    tree.add(index)
                    order.append(other)
                    queue.append(other)

    for start in [starts] + [[key] for key in graph.items]:
        queue = [key for key in start if key not in row]
        tops += queue
        row.update({key: 0 for key in queue})
        order += queue
        walk(queue)

    # Free columns, left of what hangs below an item, for the joins that close
    # a loop. A symbol with nothing below it needs none: the line runs straight down.
    others = [i for i in range(len(graph.joins)) if i not in tree]
    free = {key: [] for key in graph.items}
    for i in others:
        for key in graph.joins[i][:2]:
            if children[key] or graph.items[key].kind == 'bus':
                free[key].append(i)

    # Step 2: width of each item with everything below it, from the bottom up,
    # and its own place within that width
    half = SYMBOL/2 + 4
    width, own = {}, {}
    for key in reversed(order):
        below, left, centres = children[key], PORT*len(free[key]), []
        for child in below:
            centres.append(left + own[child])
            left += width[child]
        own[key] = (centres[0] + centres[-1])/2 if below else left + half + 6
        # The caption stands right of the symbol, or of the end of the bar
        right = own[key] + half
        if below and graph.items[key].kind == 'bus':
            right = max(right, centres[-1] + 12)
        width[key] = max(left, right + 8 + caption_width(graph.items[key]) + GAP)

    # Step 3: positions, from the top down
    offset, left = {}, 20
    for key in tops:
        offset[key] = left
        left += width[key]
    # The rows move apart where a loop runs across between them. Each one has a
    # track of its own there, below the lower of its two ends.
    tracks, gap = {}, {}
    for i in others:
        line = max(row[key] for key in graph.joins[i][:2])
        tracks[i] = line, gap.get(line, 0)
        gap[line] = gap.get(line, 0) + 1
    top, height = {}, 50
    for line in range(max(row.values(), default=0) + 1):
        top[line] = height
        height += ROW + (TRACK*gap[line] + 10 if line in gap else 0)
    ports = {(i, None): top[line] + 50 + TRACK*lane for i, (line, lane) in tracks.items()}
    positions = {}
    for key in order:
        positions[key] = (offset[key] + own[key], top[row[key]])
        left = offset[key]
        for i in free[key]:
            ports[(i, key)] = left + PORT/2
            left += PORT
        for child in children[key]:
            offset[child] = left
            left += width[child]
    return (positions, [graph.joins[i] for i in sorted(tree)],
            [graph.joins[i] for i in others], ports)


# Drawing ---------------------------------------------------------------------

def _bars(graph, positions, tree, ports):
    """``{key: (x0, x1)}`` of the bus bars: over all the items below them"""
    bars = {key: [positions[key][0] - 20, positions[key][0] + 20]
            for key, item in graph.items.items() if item.kind == 'bus'}
    for a, b, _dotted in tree:
        for bus, other in ((a, b), (b, a)):
            if bus in bars and positions[other][1] > positions[bus][1]:
                x = positions[other][0]
                bars[bus] = [min(bars[bus][0], x - 12), max(bars[bus][1], x + 12)]
    for (_i, key), x in ports.items():
        if key in bars:
            bars[key] = [min(bars[key][0], x - 10), max(bars[key][1], x + 10)]
    return bars


def svg(graph):
    """:class:`.Drawing` of the graph"""
    positions, tree, others, ports = layout(graph)
    colours = level_colours(graph.colours, COLOURS)
    bars = _bars(graph, positions, tree, ports)
    number = {key: i for i, key in enumerate(graph.items)}

    def stroke(key):
        item = graph.items[key]
        return ABSENT if item.muted else colours.get(item.colour, OTHER_COLOUR)

    def end(key, other):
        """Point of an item where a line to ``other`` starts"""
        x, y = positions[key]
        if key in bars:
            return min(max(positions[other][0], bars[key][0]), bars[key][1]), y
        above = positions[other][1] < y
        return x, y + (-SYMBOL/2 if above else SYMBOL/2)

    out = []

    def line(a, b, dotted, path):
        muted = graph.items[a].muted or graph.items[b].muted
        symbol = b if a in bars else a
        out.append('<path class="join%s%s" data-ends="%d %d" d="%s" stroke="%s"/>' % (
            ' muted' if muted else '', ' dotted' if dotted else '', number[a], number[b], path,
            ABSENT if muted else stroke(symbol)))

    # Step 1: lines of the tree
    for a, b, dotted in tree:
        (x0, y0), (x1, y1) = end(a, b), end(b, a)
        if abs(x0 - x1) < 0.1:
            path = 'M%.1f %.1fV%.1f' % (x0, y0, y1)
        else:
            # Turns just above the captions of the lower row
            turn = max(y0, y1) + SYMBOL/2*(0 if (a if y0 > y1 else b) in bars else 1) - ROW/2
            path = 'M%.1f %.1fV%.1fH%.1fV%.1f' % (x0, y0, turn, x1, y1)
        line(a, b, dotted, path)

    # Step 2: lines that close a loop. Each leaves its two ends downwards, away
    # from the lines of the tree, and runs across on its own track. A white
    # edge sets it off from the lines that it crosses.
    numbers = [i for i in range(len(graph.joins)) if (i, None) in ports]
    for i, (a, b, dotted) in zip(numbers, others):
        track, parts = ports[(i, None)], []
        for key in (a, b):
            x, y = positions[key]
            port = ports.get((i, key), x)
            if key in bars:
                parts.append([(port, y)])
            elif port == x:
                parts.append([(x, y + SYMBOL/2)])
            else:   # aside, past the line to what hangs below the symbol
                parts.append([(x, y + SYMBOL/2), (x, y + SYMBOL/2 + 4), (port, y + SYMBOL/2 + 4)])
        points = parts[0] + [(parts[0][-1][0], track), (parts[1][-1][0], track)] + parts[1][::-1]
        path = 'M' + 'L'.join('%.1f %.1f' % point for point in points)
        out.append('<path class="over" d="%s"/>' % path)
        line(a, b, dotted, path)

    # Step 3: items with their captions
    width = height = 0
    for key, item in graph.items.items():
        x, y = positions[key]
        if key in bars:
            x0, x1 = bars[key]
            shape = '<rect class="bar" x="%.1f" y="-3" width="%.1f" height="6" rx="1" fill="%s"/>' % (
                x0 - x, x1 - x0, stroke(key))
            left, top = x1 - x + 8, 4
        else:
            shape = SYMBOLS[item.kind].shape + SYMBOLS[item.kind].lead
            left, top = SYMBOL/2 + 6, -2 - 6*len(item.lines)
        hit = ('<rect class="hit" x="%.1f" y="-18" width="%.1f" height="36"/>'
               % ((bars[key][0] - x, bars[key][1] - bars[key][0]) if key in bars else (-18, 36)))
        out.append('<g class="item%s" data-item="%d" tabindex="0" role="button" aria-label="%s" '
                   'transform="translate(%.1f %.1f)"><g class="symbol" stroke="%s" color="%s">%s</g>%s%s</g>' % (
                       ' muted' if item.muted else '', number[key],
                       aria_label(item), x, y, stroke(key), stroke(key),
                       shape, hit, caption(left, top, item)))
        width = max(width, x + left + caption_width(item) + 20)
        height = max(height, y + 60)
    height = max([height] + [track + 20 for (_i, key), track in ports.items() if key is None])
    first = next((key for key in graph.roots if key in positions), None)
    root = positions[first][0] if first is not None else width/2
    return Drawing('\n'.join(out), math.ceil(width), math.ceil(height), round(root))


def legend(graph):
    """``[(heading, [(SVG of 34 x 26 px, caption)])]``: the symbols and line
    colours that the graph uses"""
    used = {item.kind for item in graph.items.values()}
    elements = [('<g class="symbol" transform="translate(17 13) scale(.76)" stroke="%s" color="%s">%s</g>'
                 % (OTHER_COLOUR, OTHER_COLOUR, symbol.shape + symbol.lead), symbol.caption)
                for kind, symbol in SYMBOLS.items() if kind in used]
    line = '<path d="M2 13H32" stroke="%s" stroke-width="%s"/>'
    colours = level_colours(graph.colours, COLOURS)
    voltages = [(line % (colours[key], 3), text) for key, text in graph.colours.items()]
    states = []
    if any(item.muted for item in graph.items.values()):
        states.append(('<path d="M2 13H32" stroke="%s" stroke-width="2" stroke-dasharray="5 4"/>' % ABSENT, 'Open or out of service'))
    return [('Elements', elements), ('Voltage levels', voltages), ('State', states)]

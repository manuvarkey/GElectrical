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

"""Drawing of the earth network (ADR 0068).

Each node is drawn as two bars: the phases on top, the return conductor (PE)
below. Each line between two nodes is drawn as two conductors side by side: the
phases from bar to bar on the left, the return conductor from PE bar to PE bar
on the right. So a return conductor that is not connected at one end shows as a
gap, and an open switch as a gap in the phases only.

The earth networks stand below the network, each with its resistance to the
remote earth at the bottom. Every connection to them runs straight down in a
column that nothing else uses.

What the parts stand for comes from :func:`.networkgraphs.earth_graph`; this
module only places and draws them. Conductors that cross without a connection
hop over each other; a dot marks a connection."""

import html
import math
from dataclasses import dataclass, field

ROW = 96          # distance between the rows of the tree
OFFSET = 10       # phases and return conductor stand this far left and right of the middle
PHASE_Y, PE_Y = -6, 8   # the two bars of a node
LEAF = 26         # width of a column for a conductor that runs down
TITLE_CHAR, LINE_CHAR = 7.4, 6.3   # estimated character widths of the captions
HOP = 5           # radius of a hop over a conductor

# Colours. The voltage levels colour the phases only, and leave out the green
# and brown of the earthing parts.
VOLTAGE_COLOURS = ('#2563eb', '#7c3aed', '#db2777', '#0891b2')
OTHER_VOLTAGE = '#5f5f65'
RETURN, LINK, NEUTRAL, SOIL, BREAK, ABSENT = '#15803d', '#b45309', '#334155', '#78350f', '#dc2626', '#9ca3af'

# States of the return conductor of a branch
CONNECTED, OPEN_A, OPEN_B, OPEN_ONE, FLOATING, NONE = 'connected', 'open_a', 'open_b', 'open_one', 'floating', 'none'


@dataclass
class Part:
    """What the drawing shows of one thing: its caption and its tooltip
    (``details``: ``[(heading, [(name, value)])]``)"""
    title: str
    lines: list = field(default_factory=list)
    details: list = field(default_factory=list)


@dataclass
class Node(Part):
    colour: str = ''   # key of the voltage level


@dataclass
class Branch(Part):
    """A line or switching device between the nodes ``a`` and ``b``"""
    a: object = None
    b: object = None
    device: bool = False      # switching device: the return conductor has no impedance
    closed: bool = True       # phases connected
    state: str = CONNECTED    # return conductor, see the constants
    pen: bool = False


@dataclass
class Source(Part):
    """A grid, generator or transformer. ``nodes`` are the nodes of its
    terminals, ``neutrals`` its earthed or isolated neutral points:
    ``[(earth network uid or None, caption of the neutral impedance or '')]``"""
    symbol: str = 'grid'
    nodes: tuple = ()
    neutrals: list = field(default_factory=list)


@dataclass
class Earth(Part):
    ideal: bool = False       # 0 Ohm: no resistance to draw


@dataclass
class Link(Part):
    """Earth link between two earth networks"""
    a: object = None
    b: object = None


@dataclass
class EarthDiagram:
    """The parts by key: ``('r', node)``, ``('b', ekey, index)``,
    ``('s', ekey)``, ``('e', uid)`` and ``('l', uid)``. ``taps`` are the
    connections ``(node, uid)`` of the PE at a node to an earth network;
    ``voltages`` the caption of each voltage level, highest first."""
    title: str
    note: str
    items: dict = field(default_factory=dict)
    taps: list = field(default_factory=list)
    voltages: dict = field(default_factory=dict)

    def of(self, kind):
        return {key: item for key, item in self.items.items() if isinstance(item, kind)}


def _escape(text):
    return html.escape(str(text), quote=True)


def _caption_width(item):
    return max([len(item.title)*TITLE_CHAR] + [len(line)*LINE_CHAR for line in item.lines])


# Placing ---------------------------------------------------------------------

class _Tree:
    """Places the nodes, branches and sources row by row from the supplies down.

    ``x``, ``y`` are the positions of the items and ``columns`` the free columns:
    ``('tap', node, uid)`` below a PE bar, ``('neutral', source, i)`` beside a
    source, and ``('port', branch, node)`` for a branch that closes a loop."""

    def __init__(self, diagram):
        self.diagram = diagram
        self.children, self.row, self.order, self.tops, self.loops = {}, {}, [], [], []
        self.x, self.y, self.columns = {}, {}, {}
        self._walk()
        self._place()

    def _walk(self):
        """Which item stands below which. Open devices are followed last, so
        that a part with a supply of its own does not hang below one"""
        items = self.diagram.items
        near = {key: [] for key in items}
        for key, item in items.items():
            for node in ((item.a, item.b) if isinstance(item, Branch) else item.nodes if isinstance(item, Source) else ()):
                near[key].append(('r', node))
                near[('r', node)].append(key)
        self.children = {key: [] for key in near}
        joined = set()    # (item, node) connections drawn from row to row

        def walk(queue, follow_open):
            for key in queue:   # grows while it is read
                for other in near[key]:
                    item = items[other]
                    if other in self.row or (isinstance(item, Branch) and not item.closed and not follow_open):
                        continue
                    self.row[other] = self.row[key] + 1
                    self.children[key].append(other)
                    joined.add((key, other) if key[0] != 'r' else (other, key))
                    self.order.append(other)
                    queue.append(other)

        def start(key):
            self.row[key] = 0
            self.tops.append(key)
            self.order.append(key)

        # Step 1: all supplies together. A second supply at a node hangs from it.
        supplied = set()
        for key, item in self.diagram.of(Source).items():
            if len(item.nodes) == 1 and item.nodes[0] not in supplied:
                supplied.add(item.nodes[0])
                start(key)
        walk(list(self.order), False)
        walk(list(self.order), True)
        # Step 2: parts without a supply
        for key, item in items.items():
            if isinstance(item, Node) and key not in self.row:
                start(key)
                walk([key], True)
        # Step 3: the connections left over close a loop
        for key, item in items.items():
            if key in self.row and key[0] in 'bs':
                self.loops += [(key, other) for other in dict.fromkeys(near[key]) if (key, other) not in joined]

    def _place(self):
        """Every item gets a width for itself and all that hangs below it"""
        items = self.diagram.items
        homes = set()   # earth networks that have a column with their caption
        columns = {key: [] for key in self.children}   # free columns left of the items below
        for key in self.order:
            if key[0] == 's':
                columns[key] += [('neutral', key, i) for i, (uid, _z) in enumerate(items[key].neutrals) if uid is not None]
            elif key[0] == 'r':
                columns[key] += [('tap', node, uid) for node, uid in self.diagram.taps if node == key[1]]
        for key, other in self.loops:
            columns[other].append(('port', key, other))
            if self.children[key]:
                columns[key].append(('port', key, key))
        self.home = {}
        column_width = {}
        for key in self.order:
            for column in columns[key]:
                width = LEAF
                if column[0] in ('tap', 'neutral'):
                    uid = column[2] if column[0] == 'tap' else items[key].neutrals[column[2]][0]
                    if uid not in homes:
                        homes.add(uid)
                        self.home[uid] = column
                        width = max(width, 34 + _caption_width(items[('e', uid)]))
                    if column[0] == 'neutral':
                        width = max(width, 34 + len(items[key].neutrals[column[2]][1])*LINE_CHAR)
                column_width[column] = width

        # Step 1: widths from the bottom up
        width, own = {}, {}
        for key in reversed(self.order):
            left = sum(column_width[column] for column in columns[key])
            centres = []
            for child in self.children[key]:
                centres.append(left + own[child])
                left += width[child]
            first = sum(column_width[column] for column in columns[key])
            own[key] = (centres[0] + centres[-1])/2 if centres else first + 26
            right = max(own[key] + 26, (centres[-1] + 22) if centres and key[0] == 'r' else 0)
            width[key] = max(left, right + 10 + _caption_width(items[key]) + 24)

        # Step 2: positions from the top down
        start, left = {}, 24
        for key in self.tops:
            start[key] = left
            left += width[key]
        for key in self.order:
            self.x[key], self.y[key] = start[key] + own[key], 46 + self.row[key]*ROW
            left = start[key]
            for column in columns[key]:
                self.columns[column] = left + 14
                left += column_width[column]
            for child in self.children[key]:
                start[child] = left
                left += width[child]
        self.right = max([24] + [start[key] + width[key] for key in self.tops])


# Drawing ---------------------------------------------------------------------

class _Canvas:
    """Collects the conductors, so that crossings are known before anything is
    written. A conductor is a horizontal or a vertical piece."""

    def __init__(self):
        self.level, self.upright, self.dots = [], [], []

    def across(self, y, x0, x1, style, ends=()):
        if abs(x1 - x0) > 0.1:
            self.level.append((y, min(x0, x1), max(x0, x1), style, ends))

    def down(self, x, y0, y1, style, ends=()):
        if abs(y1 - y0) > 0.1:
            self.upright.append((x, min(y0, y1), max(y0, y1), style, ends))

    def dot(self, x, y, colour):
        self.dots.append((x, y, colour))

    def svg(self):
        out = []

        def path(d, style, ends):
            name, colour = style
            out.append('<path class="join %s" data-ends="%s" d="%s" stroke="%s"/>' % (
                name, ' '.join(str(end) for end in ends), d, colour))

        for y, x0, x1, style, ends in self.level:
            path('M%.1f %.1fH%.1f' % (x0, y, x1), style, ends)
        for x, y0, y1, style, ends in self.upright:
            # A dot at the crossing is a connection, everything else a hop
            joined = [dy for dx, dy, _c in self.dots if abs(dx - x) < 0.6]
            crossings = sorted({y for y, x0, x1, _s, _e in self.level if y0 + HOP < y < y1 - HOP and x0 - 0.5 < x < x1 + 0.5
                                and not any(abs(y - dy) < 0.6 for dy in joined)})
            d = 'M%.1f %.1f' % (x, y0)
            for y in crossings:
                d += 'V%.1fa%d %d 0 0 1 0 %d' % (y - HOP, HOP, HOP, 2*HOP)
            path(d + 'V%.1f' % y1, style, ends)
        out += ['<circle cx="%.1f" cy="%.1f" r="3" fill="%s"/>' % dot for dot in self.dots]
        return out


def _box(x, y, colour):
    """Impedance on a conductor that runs down"""
    return '<rect x="%.1f" y="%.1f" width="10" height="20" fill="#fff" stroke="%s" stroke-width="2"/>' % (x - 5, y - 10, colour)


def _gap(x, y):
    """Mark of a conductor that ends here without a connection"""
    return '<path class="break" d="M%.1f %.1fl8 8m0 -8l-8 8" stroke="%s"/>' % (x - 4, y - 4, BREAK)


def _source_symbol(symbol, colours):
    from .graphpage import SYMBOLS
    if symbol == 'trafo':
        return ('<circle cy="-6" r="10" stroke="%s"/><circle cy="6" r="10" stroke="%s"/>' % tuple(colours[:2]))
    if symbol == 'trafo3w':
        return ('<circle cy="-7" r="8.5" stroke="%s"/><circle cx="-5.5" cy="5" r="8.5" stroke="%s"/>'
                '<circle cx="5.5" cy="5" r="8.5" stroke="%s"/>' % tuple(colours[:3]))
    return SYMBOLS[symbol][1].replace('<path d="M0 13V16"/>', '')


def _caption(x, y, item):
    lines = ['<text class="title" x="%.1f" y="%.1f">%s</text>' % (x, y, _escape(item.title))]
    return ''.join(lines + ['<text class="line" x="%.1f" y="%.1f">%s</text>' % (x, y + 13*(i + 1), _escape(line))
                            for i, line in enumerate(item.lines)])


def svg(diagram):
    """``(SVG text, width, height, x of the first supply)``"""
    items, tree = diagram.items, _Tree(diagram)
    number = {key: i for i, key in enumerate(items)}
    levels = {key: VOLTAGE_COLOURS[i] if i < len(VOLTAGE_COLOURS) else OTHER_VOLTAGE for i, key in enumerate(diagram.voltages)}
    canvas, shapes = _Canvas(), {key: [] for key in items}   # shapes stand on top of the conductors
    x, y = tree.x, tree.y

    def phase(node):
        return ('phase', levels.get(items[('r', node)].colour, OTHER_VOLTAGE))

    def ret(item):
        return ('ret pen' if item.pen else 'ret', RETURN)

    # Step 1: length of the two bars of each node, over all that connects to it
    bars = {}
    for key in diagram.of(Node):
        reach = [x[key] - 24, x[key] + 24]
        reach += [x[child] + side for child in tree.children[key] for side in (-22, 22)]
        reach += [at + side for column, at in tree.columns.items() for side in (-10, 10)
                  if (column[0] == 'tap' and column[1] == key[1]) or (column[0] == 'port' and column[2] == key)]
        bars[key] = min(reach), max(reach)

    # Step 2: tracks below the tree for the branches that close a loop
    bottom = max(list(y.values()) or [0]) + 62
    tracks = {}
    for loop in tree.loops:
        tracks[loop] = bottom
        bottom += 24

    def ends_of(key, node):
        """``(x, y0, y1, dy)``: the two conductors of an item run at x from the
        item (y0) towards the bars of a node (y1), dy being up or down. None
        for a connection that closes a loop."""
        bar = ('r', node)
        if (key, bar) in tracks:
            return None
        return x[key], y[key], y[bar], 1 if y[bar] > y[key] else -1

    def to_bar(key, node, side, offset, style, begin):
        """Conductor of an item to the phase bar or PE bar of a node, from
        ``begin`` px beside the middle of the item"""
        bar, pe = ('r', node), side == 'pe'
        colour = style[1]
        direct = ends_of(key, node)
        ends = (number[key], number[bar])
        if direct:
            at, y0, y1, dy = direct
            target = y1 + (PE_Y if pe else PHASE_Y)
            if dy > 0 and abs(x[bar] - at) > 0.1:
                # A source with several secondary nodes below it, side by side
                turn, from_x = y0 + 34, at + math.copysign(6, x[bar] - at)
                canvas.down(from_x, y0 + begin - 3, turn, style, ends)
                canvas.across(turn, from_x, x[bar] + offset, style, ends)
                canvas.down(x[bar] + offset, turn, target, style, ends)
                canvas.dot(x[bar] + offset, target, colour)
                return
            canvas.down(at + offset, y0 + dy*begin, target, style, ends)
            canvas.dot(at + offset, target, colour)
            return
        # Loop: down to its track, across, and up in the free column of the node
        track = tracks[(key, bar)] + (8 if pe else 0)
        start = tree.columns.get(('port', key, key), x[key])
        at = tree.columns[('port', key, bar)] + offset/2
        if start != x[key]:
            canvas.across(y[key], x[key] + offset, start + offset, style, ends)
            canvas.down(start + offset, y[key], track, style, ends)
        else:
            canvas.down(start + offset, y[key] + begin, track, style, ends)
        canvas.across(track, start + offset, at, style, ends)
        target = y[bar] + (PE_Y if pe else PHASE_Y)
        canvas.down(at, target, track, style, ends)
        canvas.dot(at, target, colour)

    # Step 3: nodes
    for key, node in diagram.of(Node).items():
        x0, x1 = bars[key]
        canvas.across(y[key] + PHASE_Y, x0, x1, ('bar', phase(key[1])[1]), (number[key],))
        canvas.across(y[key] + PE_Y, x0, x1, ('bar pebar', RETURN), (number[key],))
        shapes[key].append(('<rect class="hit" x="%.1f" y="%.1f" width="%.1f" height="30"/>' % (x0, y[key] - 14, x1 - x0))
                           + _caption(x1 + 8, y[key] - 2, node))

    # Step 4: lines and switching devices
    for key, item in diagram.of(Branch).items():
        at, middle = x[key], y[key]
        left, right = at - OFFSET, at + OFFSET
        # Phases: a line runs through, a device has a contact, open or closed
        for node in (item.a, item.b):
            to_bar(key, node, 'phase', -OFFSET, phase(node), 8 if item.device else 0)
        colour = phase(item.a)[1]
        if item.device and item.closed:
            shapes[key].append('<path class="contact" d="M%.1f %.1fv16" stroke="%s"/><rect x="%.1f" y="%.1f" width="8" height="8" '
                               'fill="%s"/>' % (left, middle - 8, colour, left - 4, middle - 4, colour))
        elif item.device:
            shapes[key].append('<path class="contact" d="M%.1f %.1fl-9 -14" stroke="%s"/>' % (left, middle + 8, colour)
                               + '<circle cx="%.1f" cy="%.1f" r="2.2" fill="#fff" stroke="%s"/>' % (left, middle - 8, colour))
        # Return conductor
        if item.state == NONE:
            style, breaks = ('absent', ABSENT), (item.a, item.b)
        else:
            style = ret(item)
            breaks = {OPEN_A: (item.a,), OPEN_B: (item.b,), FLOATING: (item.a, item.b)}.get(item.state, ())
        for node in (item.a, item.b):
            direct = ends_of(key, node)
            if node not in breaks:
                to_bar(key, node, 'pe', OFFSET, style, 0)
            elif direct:
                # Ends a clear distance before the bars, with a mark
                _at, y0, y1, dy = direct
                end = y1 + dy*-26
                canvas.down(right, y0, end, style, (number[key],))
                if item.state != NONE:
                    shapes[key].append(_gap(right, end + dy*5))
            else:
                canvas.down(right, y[key], y[key] + 18, style, (number[key],))
                if item.state != NONE:
                    shapes[key].append(_gap(right, y[key] + 23))
        if item.state == NONE:
            shapes[key].append('<g transform="translate(%.1f %.1f)" stroke="%s"><circle r="6" fill="#fff" stroke-width="1.6"/>'
                               '<path d="M-4 4 4 -4" stroke-width="1.6"/></g>' % (right, middle, ABSENT))
        elif item.state == OPEN_ONE:
            shapes[key].append(_gap(right, middle))
        elif not item.device:
            shapes[key].append(_box(right, middle, RETURN))
        shapes[key].append('<rect class="hit" x="%.1f" y="%.1f" width="42" height="40"/>' % (at - 21, middle - 20)
                           + _caption(right + 14, middle + 1 - 6*len(item.lines), item))

    # Step 5: sources. Only the phases go through; the neutral has its own lead.
    neutral_ends = {}
    for key, item in diagram.of(Source).items():
        at, middle = x[key], y[key]
        # The HV terminal of a transformer above, so the first node is above
        for node in item.nodes:
            to_bar(key, node, 'phase', 0, phase(node), 16)
        colours = [phase(node)[1] for node in item.nodes]
        shapes[key].append('<g class="symbol" transform="translate(%.1f %.1f)" stroke="%s" color="%s">%s</g>'
                           % (at, middle, colours[0], colours[0], _source_symbol(item.symbol, colours)))
        for i, (uid, z_n) in enumerate(item.neutrals):
            lead = middle + (0 if len(item.neutrals) == 1 else 6*(2*i - 1))
            if uid is None:
                canvas.across(lead, at - 34, at - 14, ('neutral', NEUTRAL), (number[key],))
                shapes[key].append(_gap(at - 38, lead))
                continue
            column = tree.columns[('neutral', key, i)]
            canvas.across(lead, column, at - 14, ('neutral', NEUTRAL), (number[key], number[('e', uid)]))
            neutral_ends[(key, i)] = column, lead, uid
            shapes[key].append('<text class="small" x="%.1f" y="%.1f">N</text>' % (column + 5, lead + 12))
            if z_n:
                shapes[key].append(_box(column, lead + 26, NEUTRAL)
                                   + '<text class="line" x="%.1f" y="%.1f">%s</text>' % (column + 10, lead + 30, _escape(z_n)))
        shapes[key].append('<rect class="hit" x="%.1f" y="%.1f" width="40" height="40"/>' % (at - 20, middle - 20)
                           + _caption(at + 24, middle + 1 - 6*len(item.lines), item))

    # Step 6: earth networks. Each has a bar over all its connections, on a
    # track of its own where the bars would overlap.
    drops = {}   # uid -> [(x, y of the start, style, ends)]
    for node, uid in diagram.taps:
        column = tree.columns[('tap', node, uid)]
        drops.setdefault(uid, []).append((column, y[('r', node)] + PE_Y, ('ret', RETURN), (number[('r', node)], number[('e', uid)])))
        canvas.dot(column, y[('r', node)] + PE_Y, RETURN)
    for (key, _i), (column, lead, uid) in neutral_ends.items():
        drops.setdefault(uid, []).append((column, lead, ('neutral', NEUTRAL), (number[key], number[('e', uid)])))
    right, home = tree.right, {}
    for uid in (key[1] for key in diagram.of(Earth)):
        if uid in tree.home:
            home[uid] = tree.columns[tree.home[uid]]
        else:   # reached by an earth link only
            home[uid] = right + 14
            right += 40 + _caption_width(items[('e', uid)])
    lanes = []   # the end of the last bar on each lane
    top = bottom + 8
    for uid in sorted(home, key=lambda uid: min([drop[0] for drop in drops.get(uid, [])] + [home[uid]])):
        reach = [drop[0] for drop in drops.get(uid, [])] + [home[uid]]
        x0, x1 = min(reach) - 8, max(reach) + 8
        lane = next((i for i, end in enumerate(lanes) if end < x0 - 12), len(lanes))
        lanes[lane:lane + 1] = [x1]
        at = top + 18*lane
        key = number[('e', uid)]
        canvas.across(at, x0, x1, ('bar earthbar', RETURN), (key,))
        for column, start, style, ends in drops.get(uid, []):
            canvas.down(column, start, at, style, ends)
            canvas.dot(column, at, style[1])
        home[uid] = home[uid], at
    below = top + 18*max(len(lanes), 1) + 14

    # Step 7: earth links between the networks, each on its own track
    for key, item in diagram.of(Link).items():
        (xa, _ya), (xb, _yb) = home[item.a], home[item.b]
        middle = (xa + xb)/2
        ends = (number[key], number[('e', item.a)], number[('e', item.b)])
        canvas.across(below, xa, xb, ('link', LINK), ends)
        canvas.dot(xa, below, LINK)
        canvas.dot(xb, below, LINK)
        shapes[key].append('<path d="M%.1f %.1fl5 -6h14l5 6l-5 6h-14z" fill="#fff" stroke="%s" stroke-width="2"/>'
                           % (middle - 12, below, LINK)
                           + '<rect class="hit" x="%.1f" y="%.1f" width="32" height="20"/>' % (middle - 16, below - 10)
                           + '<g class="middle">%s</g>' % _caption(middle, below + 20, item))
        below += 30 + 13*len(item.lines)

    # Step 8: electrodes down to the remote earth
    resistor, ground = below + 22, below + 66
    for uid, (at, bar) in home.items():
        key = ('e', uid)
        canvas.down(at, bar, ground, ('soil', SOIL), (number[key],))
        canvas.dot(at, bar, RETURN)
        if not items[key].ideal:
            shapes[key].append('<path class="electrode" d="M%.1f %.1fv-2l-5 -2l10 -4l-10 -4l10 -4l-10 -4l5 -2v-2" stroke="%s"/>'
                               % (at, resistor + 12, SOIL))
        shapes[key].append('<rect class="hit" x="%.1f" y="%.1f" width="24" height="46"/>' % (at - 12, resistor - 20)
                           + _caption(at + 14, resistor - 6, items[key]))
    width = max(right, 260)
    remote = ''
    if home:
        remote = ('<path class="remote" d="M16 %.1fH%.1f" stroke="%s"/>' % (ground, width - 8, SOIL)
                  + '<rect x="16" y="%.1f" width="%.1f" height="9" fill="url(#soil)"/>' % (ground, width - 24)
                  + '<text class="line" x="18" y="%.1f">Remote earth (0 V)</text>' % (ground + 24))

    # Step 9: put it together, conductors below the symbols
    out = ['<defs><pattern id="soil" width="8" height="9" patternUnits="userSpaceOnUse"><path d="M0 9 8 0" stroke="%s"/>'
           '</pattern></defs>' % SOIL, remote, *canvas.svg()]
    for key, item in items.items():
        out.append('<g class="item" data-item="%d" tabindex="0" role="img" aria-label="%s">%s</g>'
                   % (number[key], _escape('. '.join([item.title, *item.lines])), ''.join(shapes[key])))
    first = tree.tops[0] if tree.tops else None
    return '\n'.join(out), math.ceil(width), math.ceil(ground + 40), round(x[first] if first else 0)


# Legend ----------------------------------------------------------------------

def legend(diagram):
    """``[(SVG of 34 x 26 px, caption)]`` of the signs that the drawing uses"""
    branches = list(diagram.of(Branch).values())
    states = {item.state for item in branches}
    lines = [item for item in branches if not item.device]
    sources = list(diagram.of(Source).values())
    earths = list(diagram.of(Earth).values())
    line = '<path class="%s" d="M17 0V26" stroke="%s" fill="none"/>'
    across = '<path d="M2 13H32" stroke="%s" stroke-width="%s" fill="none"/>'
    entries = []
    if diagram.of(Node):
        entries.append(('<path d="M2 8H32" stroke="%s" stroke-width="5"/><path d="M2 19H32" stroke="%s" stroke-width="4"/>'
                        % (VOLTAGE_COLOURS[0], RETURN), 'Node: phases above, return conductor (PE) below'))
    for i, caption in enumerate(diagram.voltages.values()):
        entries.append((across % (VOLTAGE_COLOURS[i] if i < len(VOLTAGE_COLOURS) else OTHER_VOLTAGE, 2), 'Phases, %s' % caption))
    if any(item.state != NONE and not item.pen for item in lines):
        entries.append((line % ('ret', RETURN) + _box(17, 13, RETURN), 'PE, armour or screens with impedance'))
    if any(item.pen for item in lines):
        entries.append((line % ('ret pen', RETURN) + _box(17, 13, RETURN), 'PEN conductor with impedance'))
    if states & {OPEN_A, OPEN_B, OPEN_ONE, FLOATING}:
        entries.append(('<path class="ret" d="M17 0V13" stroke="%s"/>' % RETURN + _gap(17, 18), 'Not connected at this end'))
    if NONE in states:
        entries.append((line % ('absent', ABSENT) + '<circle cx="17" cy="13" r="6" fill="#fff" stroke="%s" stroke-width="1.6"/>'
                        '<path d="M13 17 21 9" stroke="%s" stroke-width="1.6"/>' % (ABSENT, ABSENT), 'No protective conductor'))
    if any(item.device and item.closed for item in branches):
        entries.append(('<path class="contact" d="M17 0V26" stroke="%s"/><rect x="13" y="9" width="8" height="8" fill="%s"/>'
                        % (OTHER_VOLTAGE, OTHER_VOLTAGE), 'Switching device, closed'))
    if any(not item.closed for item in branches):
        entries.append(('<path class="contact" d="M17 0V5M17 26V20L8 7" stroke="%s"/>' % OTHER_VOLTAGE,
                        'Switching device, open: the return conductor stays connected'))
    if any(uid is not None for item in sources for uid, _z in item.neutrals):
        entries.append(('<path class="neutral" d="M2 13H32" stroke="%s"/><text class="small" x="13" y="9">N</text>' % NEUTRAL, 'Neutral of a source to its earth'))
    if any(uid is None for item in sources for uid, _z in item.neutrals):
        entries.append(('<path d="M16 13H32" stroke="%s" stroke-width="2"/>' % NEUTRAL + _gap(11, 13), 'Isolated neutral'))
    if diagram.of(Link):
        entries.append((across % (LINK, 2) + '<path d="M5 13l5 -6h14l5 6l-5 6h-14z" fill="#fff" stroke="%s" stroke-width="2"/>' % LINK,
                        'Earth link with impedance'))
    if any(not item.ideal for item in earths):
        entries.append(('<path class="electrode" d="M17 26v-4l-5 -2l10 -4l-10 -4l10 -4l-10 -4l5 -2v-2" stroke="%s"/>' % SOIL,
                        'Earth network: resistance to remote earth'))
    return entries


STYLE = """
.bar{stroke-width:5}.pebar{stroke-width:4}.earthbar{stroke-width:4}
.phase{stroke-width:1.8}.ret{stroke-width:2.4;fill:none}.pen{stroke-width:4}
.absent{stroke-width:1.8;stroke-dasharray:4 4}.neutral{stroke-width:1.8;stroke-dasharray:9 3}.link{stroke-width:2.4}
.soil{stroke-width:1.8}.contact{stroke-width:2;fill:none}.electrode{stroke-width:2;fill:#fff;stroke-linejoin:round}
.break{stroke-width:2.4;fill:none;stroke-linecap:round}.remote{stroke-width:2}
.join.on.bar{stroke-width:7}.small{font-size:10px;fill:#4b4b52}
.middle text{text-anchor:middle}.item text{paint-order:stroke;stroke:#fff;stroke-width:3px;stroke-linejoin:round}
"""

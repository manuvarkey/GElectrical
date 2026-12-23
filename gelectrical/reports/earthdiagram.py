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
below, thinner. Each line between two nodes is drawn as two conductors side by
side: the phases from bar to bar on the left, the return conductor from PE bar
to PE bar on the right. So a return conductor that is not connected at one end
shows as a gap, and an open switch as a gap in the phases only. An impedance is
marked on the conductor that has it in the return path model.

Each earth network is drawn once, with its resistance and an earth symbol,
beside the source whose neutral is on it, else below a node. Points next to it
are joined to it by lines. Points further away, and earth links without a clear
way, end in an arrow with the name of the other end, at both ends.

What the parts stand for comes from :func:`.networkgraphs.earth_graph`; this
module only places and draws them. A dot marks a connection; conductors that
cross without a dot are not connected."""

import html
import math
from dataclasses import dataclass, field

ROW = 96          # distance between the rows of the tree
OFFSET = 10       # phases and return conductor stand this far left and right of the middle
PHASE_Y, PE_Y = -6, 8   # the two bars of a node
BAR_WIDTH, PE_WIDTH = 5, 2.6   # their thickness
BAR_GAP = 3       # between a bar and a conductor that passes behind it
LEAF = 26         # width of a column for a conductor that runs down
MARGIN = 34       # from the columns beside an item to its conductor
TITLE_CHAR, LINE_CHAR = 7.4, 6.3   # estimated character widths of the captions
LEVEL = 14        # distance between the lines that leave an earth network to the right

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
    phase_z: bool = False     # impedance on the phase side, and on the return
    return_z: bool = False    # conductor: where the model has it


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


@dataclass
class _Group:
    """Points of one earth network that stand together: neutrals of the source
    ``key`` with the PE bars of the nodes next to it, or the PE bar of the
    node ``key`` alone"""
    key: tuple
    uid: str
    neutrals: list = field(default_factory=list)   # numbers of the neutral points
    nodes: list = field(default_factory=list)


# Placing ---------------------------------------------------------------------

class _Tree:
    """Places the nodes, branches and sources row by row from the supplies down.

    ``x``, ``y`` are the positions of the items and ``columns`` the free columns
    left of what hangs below an item, by what they are for:

    * ``('port', branch, node)``: a branch that closes a loop,
    * ``('earth', uid)``: an earth network with its caption,
    * ``('far', uid)``: arrows from it to its points further away,
    * ``('link', link, uid)``: an earth link that leaves it,
    * ``('arrow', i)``: arrow of the group ``i`` to its earth network,
    * ``('joint', i)``: where the points of the group ``i`` are joined,
    * ``('zn', source, neutral)``: impedance of a neutral point,
    * ``('down', i, node)``: from the joint to a node that stands aside.

    ``without`` are the ends ``(link, uid)`` that need no column."""

    def __init__(self, diagram, without=()):
        self.diagram, self.without = diagram, without
        self.children, self.row, self.order, self.tops, self.loops = {}, {}, [], [], []
        self.x, self.y, self.columns = {}, {}, {}
        self._walk()
        self._group()
        self._place()
        self._rows()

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

    def _group(self):
        """The points of each earth network in groups, and the group that each
        network is drawn at (``home``): one with a neutral before others"""
        items, taps = self.diagram.items, list(dict.fromkeys(self.diagram.taps))
        self.groups = []
        for key in self.order:
            if key[0] != 's':
                continue
            near = [node[1] for node in self.order if key in self.children.get(node, ()) or node in self.children[key]]
            for uid in dict.fromkeys(uid for uid, _z in items[key].neutrals if uid is not None):
                nodes = [node for node in near if (node, uid) in taps]
                taps = [tap for tap in taps if tap[1] != uid or tap[0] not in nodes]
                self.groups.append(_Group(key, uid, [i for i, (other, _z) in enumerate(items[key].neutrals) if other == uid], nodes))
        for key in self.order:
            self.groups += [_Group(key, uid, [], [node]) for node, uid in taps if ('r', node) == key]
        self.home = {}
        for number, group in enumerate(self.groups):
            self.home.setdefault(group.uid, number)

    def far(self, uid):
        """The groups of an earth network that are not drawn beside it"""
        return [group for number, group in enumerate(self.groups) if group.uid == uid and self.home[uid] != number]

    def group_name(self, group):
        title = self.diagram.items[group.key].title
        nodes = ['Node %s' % node for node in group.nodes]
        return ', '.join(['%s neutral' % title] + nodes if group.neutrals else nodes)

    def _earth_columns(self, uid, columns):
        """Adds the columns of an earth network with all that leaves it. A
        network that only a link reaches stands beside that link."""
        self.placed.add(uid)
        columns.append(('earth', uid))
        self.leaving[uid] = leaving = []
        if self.far(uid):
            leaving.append(('far', uid))
            columns.append(('far', uid))
        for key, link in self.diagram.of(Link).items():
            if uid not in (link.a, link.b) or link.a == link.b or (key, uid) in self.without or key in self.chained:
                continue
            leaving.append(('link', key, uid))
            columns.append(('link', key, uid))
            other = link.b if uid == link.a else link.a
            if other not in self.home and other not in self.placed:
                self.chained[key] = uid
                self.reached_by[other] = ('link', key, uid)
                self._earth_columns(other, columns)

    def _width(self, column):
        """Width of a free column with the captions in it"""
        items, kind = self.diagram.items, column[0]
        if kind == 'earth':
            return 34 + _caption_width(items[('e', column[1])])
        if kind == 'far':
            return 50 + max(len('to ' + self.group_name(group)) for group in self.far(column[1]))*LINE_CHAR
        if kind == 'link':
            return max(_caption_width(items[column[1]]) + 34, 74 + len(self.link_text(column[1], column[2]))*LINE_CHAR)
        if kind == 'arrow':
            return 56 + len(items[('e', self.groups[column[1]].uid)].title)*LINE_CHAR
        if kind == 'zn':
            return 24 + len(items[column[1]].neutrals[column[2]][1])*LINE_CHAR
        return LEAF

    def link_text(self, key, uid):
        """Text of the arrow of an earth link that leaves the network ``uid``"""
        link = self.diagram.items[key]
        other = self.diagram.items[('e', link.b if uid == link.a else link.a)].title
        # The impedance stands at one end only, so the other end names the link
        return 'to %s' % other if uid == link.a else 'to %s (%s)' % (other, link.title)

    def lead(self, key, i):
        """Height of the lead of a neutral point"""
        return self.y[key] + (0 if len(self.diagram.items[key].neutrals) == 1 else 6*(2*i - 1))

    def _levels(self):
        """``start`` (y where the conductor of each earth network begins) and
        ``level`` (y of each line that leaves it to the right: the furthest
        one is the highest, so it passes over the others)"""
        self.start, self.level = {}, {}
        for uid in self.leaving:    # a network before those that its links reach
            if uid in self.home:
                group = self.groups[self.home[uid]]
                self.start[uid] = (self.lead(group.key, group.neutrals[0]) if group.neutrals else self.y[group.key] + PE_Y)
            else:
                self.start[uid] = self.level[self.reached_by[uid]] if uid in self.reached_by else 46
            count = len(self.leaving[uid])
            for i, column in enumerate(self.leaving[uid]):
                self.level[column] = self.start[uid] + LEVEL*(count - i)

    def _rows(self):
        """``y`` of every item, and ``tracks``: y of the line across of each
        connection that closes a loop, below the lower of its two ends"""
        # Step 1: how far the earth networks hang down below their row
        self.y = {key: 0 for key in self.order}
        self._levels()
        owner, depth = {}, {}
        for uid in self.leaving:
            if uid in self.home:
                owner[uid] = self.row[self.groups[self.home[uid]].key]
            elif uid in self.reached_by:
                owner[uid] = owner[self.reached_by[uid][2]]
            else:
                continue   # stands alone on the right
            ends = [self.foot(uid) + 74] + [self.level[('far', uid)] + 13*len(self.far(uid)) + 20 for _i in self.far(uid)[:1]]
            depth[owner[uid]] = max([depth.get(owner[uid], ROW)] + ends)
        # Step 2: rows from the top down, further apart where loops run across
        lanes = {}
        for loop in self.loops:
            lanes.setdefault(max(self.row[key] for key in loop), []).append(loop)
        height, tops, self.tracks = 46, {}, {}
        for row in range(max(self.row.values(), default=0) + 1):
            tops[row] = height
            height += depth.get(row, ROW)
            for loop in lanes.get(row, ()):
                self.tracks[loop] = height - 24
                height += 24
        self.y = {key: tops[self.row[key]] for key in self.order}
        self._levels()

    def foot(self, uid):
        """y below the lines that leave an earth network: its resistance starts here"""
        return self.start[uid] + LEVEL*len(self.leaving[uid])

    def _place(self):
        """Every item gets a width for itself and all that hangs below it"""
        items = self.diagram.items
        self.placed, self.leaving, self.chained, self.reached_by = set(), {}, {}, {}
        ports = {key: [] for key in self.children}     # columns free down to the bottom
        columns = {key: [] for key in self.children}   # columns beside the item only
        for number, group in enumerate(self.groups):
            own = columns[group.key]
            if self.home[group.uid] == number:
                self._earth_columns(group.uid, own)
            else:
                own.append(('arrow', number))
            if group.neutrals and (group.nodes or len(group.neutrals) > 1):
                own.append(('joint', number))
                first = self.children[group.key][:1]
                for node in group.nodes:
                    if ('r', node) in self.children[group.key] and ('r', node) not in first:
                        columns[('r', node)].append(('down', number, node))
            own += [('zn', group.key, i) for i in group.neutrals if items[group.key].neutrals[i][1]]
        for key, other in self.loops:
            ports[other].append(('port', key, other))
            if self.children[key]:
                ports[key].append(('port', key, key))
        column_width = {column: self._width(column) for key in self.order for column in columns[key]}

        # Step 1: widths from the bottom up. The columns beside an item end left
        # of its first conductor down, and of what stands beside the source there.
        width, own, shift, beside, edge = {}, {}, {}, {}, {}
        for key in reversed(self.order):
            below = self.children[key]
            beside[key] = sum(column_width[column] for column in columns[key])
            clear = MARGIN + (beside[below[0]] if below and below[0][0] == 's' else 0)
            left = LEAF*len(ports[key])
            if below and beside[key]:
                left += max(0, beside[key] + clear - own[below[0]])
            shift[key] = left
            centres = []
            for child in below:
                centres.append(left + own[child])
                left += width[child]
            own[key] = (centres[0] + centres[-1])/2 if centres else left + max(26, beside[key] + MARGIN if beside[key] else 0)
            edge[key] = (centres[0] if centres else own[key]) - clear
            right = max(own[key] + 26, (centres[-1] + 22) if centres and key[0] == 'r' else 0)
            width[key] = max(left, right + 10 + _caption_width(items[key]) + 24)

        # Step 2: positions from the top down
        start, left = {}, 24
        for key in self.tops:
            start[key] = left
            left += width[key]
        for key in self.order:
            self.x[key] = start[key] + own[key]
            for i, column in enumerate(ports[key]):
                self.columns[column] = start[key] + LEAF*i + 14
            left = start[key] + edge[key] - beside[key]
            for column in columns[key]:
                self.columns[column] = left + 14
                left += column_width[column]
            left = start[key] + shift[key]
            for child in self.children[key]:
                start[child] = left
                left += width[child]
        self.right = max([24] + [start[key] + width[key] for key in self.tops])

        # Step 3: earth networks that nothing in the tree reaches, on the right
        rest = []
        for key in self.diagram.of(Earth):
            if key[1] not in self.placed:
                self._earth_columns(key[1], rest)
        for column in rest:
            self.columns[column] = self.right + 14
            self.right += self._width(column)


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
        # Where a conductor that runs down crosses one that it is not connected
        # to, a gap shows it: in the other line, or at a bar in the conductor
        # itself, which passes behind, so that the bars stay whole
        downs = []
        for x, y0, y1, style, ends in self.upright:
            d = 'M%.1f %.1f' % (x, y0)
            for y, x0, x1, (name, _colour), _e in sorted(self.level):
                if not (y0 + 3 < y < y1 - 3 and x0 + 1 < x < x1 - 1) or any(
                        abs(dx - x) < 0.6 and abs(dy - y) < 0.6 for dx, dy, _c in self.dots):
                    continue
                if name.startswith('bar'):
                    gap = BAR_GAP + (PE_WIDTH if 'pebar' in name else BAR_WIDTH)/2
                    d += 'V%.1fM%.1f %.1f' % (y - gap, x, y + gap)
                else:
                    out.append('<path class="over" d="M%.1f %.1fv10"/>' % (x, y - 5))
            downs.append((d + 'V%.1f' % y1, style, ends))
        for down in downs:
            path(*down)
        out += ['<circle cx="%.1f" cy="%.1f" r="3.5" fill="%s"/>' % dot for dot in self.dots]
        return out


def _box(x, y, colour):
    """Impedance on a conductor that runs down"""
    return '<rect x="%.1f" y="%.1f" width="10" height="20" fill="#fff" stroke="%s" stroke-width="2"/>' % (x - 5, y - 10, colour)


def _arrow(x, y, text, colour):
    """Arrow with the name of the other end of a connection"""
    return ('<path d="M%.1f %.1fl9 5l-9 5z" fill="#fff" stroke="%s" stroke-width="1.6"/><text class="line" x="%.1f" y="%.1f">%s</text>'
            % (x, y - 5, colour, x + 14, y + 4, _escape(text)))


def _hexagon(x, y):
    """Impedance of an earth link"""
    return '<path d="M%.1f %.1fl5 -6h14l5 6l-5 6h-14z" fill="#fff" stroke="%s" stroke-width="2"/>' % (x - 12, y, LINK)


def _earth_sign(x, y):
    """Symbol of the remote earth"""
    return '<path class="earth" d="M%.1f %.1fh20m-16 4.5h12m-8 4.5h4" stroke="%s"/>' % (x - 10, y, SOIL)


_RESISTOR = 'v-2l-5 -2l10 -4l-10 -4l10 -4l-10 -4l5 -2v-2'   # 24 px, from the bottom up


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


def _bars(diagram, tree):
    """``{node item: (x0, x1)}``: the phase bar and the PE bar of a node have
    the same length, over all that connects to either of them"""
    bars = {}
    for key in diagram.of(Node):
        reach = [tree.x[key] - 24, tree.x[key] + 24]
        reach += [tree.x[child] + side for child in tree.children[key] for side in (-24, 24)]
        reach += [at + side for column, at in tree.columns.items() for side in (-14, 14)
                  if column[0] == 'port' and column[2] == key]
        bars[key] = [min(reach), max(reach)]
    for number, group in enumerate(tree.groups):
        for node in group.nodes:
            column = ('down', number, node)
            if not group.neutrals:
                column = ('earth', group.uid) if tree.home[group.uid] == number else ('arrow', number)
            elif column not in tree.columns:
                column = ('joint', number)
            at, bar = tree.columns[column], bars[('r', node)]
            bar[:] = min(bar[0], at - 14), max(bar[1], at + 14)
    return bars


def _link_ways(diagram, tree, bars):
    """``{link: (uid it leaves, x down, y there, y at the other network)}`` of
    the earth links that can be drawn as a line without running through a
    symbol or a caption"""
    # Step 1: what is in the way, as (x0, y0, x1, y1)
    taken, flat = [], []
    for key, at in tree.x.items():
        item, y = diagram.items[key], tree.y[key]
        if key[0] == 'r':
            x0, x1 = bars[key]
            flat.append((x0, y - 12, x1, y + 12))
            taken.append((x1 + 4, y - 14, x1 + 8 + _caption_width(item), y + 13*len(item.lines) + 2))
        else:
            taken.append((at - 22, y - 22, at + 26 + _caption_width(item), y + 26))
    for uid in tree.leaving:
        at, foot = tree.columns[('earth', uid)], tree.foot(uid)
        taken.append((at - 12, foot + 10, at + 16 + _caption_width(diagram.items[('e', uid)]), foot + 60))
    for column, at in tree.columns.items():
        if column[0] == 'far':
            taken.append((at, tree.level[column] - 6, at + tree._width(column) - 20, tree.level[column] + 13*len(tree.far(column[1]))))

    def free(x0, y0, x1, y1, boxes):
        return not any(x0 < bx1 and x1 > bx0 and y0 < by1 and y1 > by0 for bx0, by0, bx1, by1 in boxes)

    # Step 2: the shortest free way of each link: right, down (or up) beside
    # its caption, and across to the other network
    ways, used = {}, set()
    for key, link in diagram.of(Link).items():
        found = []
        for uid, other in ((link.a, link.b), (link.b, link.a)):
            column = ('link', key, uid)
            if column not in tree.columns:
                continue
            x = tree.columns[column] + _caption_width(diagram.items[key]) + 8
            y, at, start = tree.level[column], tree.columns[('earth', other)], tree.start[other]
            for target in ([start + 7, start + 4, start + 10] if other in tree.home else [start]):
                if ((other, target) not in used and free(x - 3, min(y, target), x + 3, max(y, target), taken)
                        and free(min(x, at), target - 3, max(x, at), target + 3, taken + flat)):
                    found.append((abs(target - y) + abs(at - x), uid, x, y, target, other))
                    break
        if found:
            _length, uid, x, y, target, other = min(found)
            ways[key] = uid, x, y, target
            used.add((other, target))
    return ways


def _plan(diagram):
    """``(tree, bars, ways of the earth links)``. A link that is drawn as a
    line needs a column at one end only, so the drawing is placed again
    without the other one."""
    tree = _Tree(diagram)
    bars = _bars(diagram, tree)
    ways = _link_ways(diagram, tree, bars)
    spare = {(key, uid) for key, way in ways.items() for uid in (diagram.items[key].a, diagram.items[key].b) if uid != way[0]}
    if any(('link', *end) in tree.columns for end in spare):
        closer = _Tree(diagram, spare)
        closer_bars = _bars(diagram, closer)
        closer_ways = _link_ways(diagram, closer, closer_bars)
        if set(ways) <= set(closer_ways):
            return closer, closer_bars, closer_ways
    return tree, bars, ways


def svg(diagram):
    """``(SVG text, width, height, x of the first supply)``"""
    items = diagram.items
    tree, bars, ways = _plan(diagram)
    number = {key: i for i, key in enumerate(items)}
    levels = {key: VOLTAGE_COLOURS[i] if i < len(VOLTAGE_COLOURS) else OTHER_VOLTAGE for i, key in enumerate(diagram.voltages)}
    canvas, shapes = _Canvas(), {key: [] for key in items}   # shapes stand on top of the conductors
    x, y = tree.x, tree.y

    def phase(node):
        return ('phase', levels.get(items[('r', node)].colour, OTHER_VOLTAGE))

    def ret(item):
        return ('ret pen' if item.pen else 'ret', RETURN)

    # Step 1: height of the drawing
    tracks = tree.tracks
    bottom = max([value + 62 for value in y.values()] + [value + 20 for value in tracks.values()]
                 + [tree.foot(uid) + 72 for uid in tree.leaving]
                 + [tree.level[column] + 20 + 13*len(tree.far(column[1])) for column in tree.columns if column[0] == 'far'] + [0])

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

    # Step 2: nodes
    for key, node in diagram.of(Node).items():
        x0, x1 = bars[key]
        canvas.across(y[key] + PHASE_Y, x0, x1, ('bar', phase(key[1])[1]), (number[key],))
        canvas.across(y[key] + PE_Y, x0, x1, ('bar pebar', RETURN), (number[key],))
        shapes[key].append(('<rect class="hit" x="%.1f" y="%.1f" width="%.1f" height="30"/>' % (x0, y[key] - 14, x1 - x0))
                           + _caption(x1 + 8, y[key] - 2, node))

    # Step 3: lines and switching devices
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
        # Impedances, on the side where the model has them
        if item.phase_z:
            shapes[key].append(_box(left, middle, colour))
        if item.return_z:
            shapes[key].append(_box(right, middle, RETURN))
        shapes[key].append('<rect class="hit" x="%.1f" y="%.1f" width="42" height="40"/>' % (at - 21, middle - 20)
                           + _caption(right + 14, middle + 1 - 6*len(item.lines), item))

    # Step 4: sources. Only the phases go through; the neutral has its own lead.
    for key, item in diagram.of(Source).items():
        at, middle = x[key], y[key]
        for node in item.nodes:
            to_bar(key, node, 'phase', 0, phase(node), 16)
        colours = [phase(node)[1] for node in item.nodes]
        shapes[key].append('<g class="symbol" transform="translate(%.1f %.1f)" stroke="%s" color="%s">%s</g>'
                           % (at, middle, colours[0], colours[0], _source_symbol(item.symbol, colours)))
        for i, (uid, z_n) in enumerate(item.neutrals):
            lead, side = tree.lead(key, i), -1 if i == 0 else 1   # texts above the first lead, below the second
            if uid is None:
                canvas.across(lead, at - 34, at - 14, ('neutral', NEUTRAL), (number[key],))
                shapes[key].append(_gap(at - 38, lead))
                continue
            shapes[key].append('<text class="small" x="%.1f" y="%.1f">N</text>' % (at - 26, lead + (-4 if side < 0 else 12)))
            if z_n:
                column = tree.columns[('zn', key, i)]
                shapes[key].append('<rect x="%.1f" y="%.1f" width="20" height="10" fill="#fff" stroke="%s" stroke-width="2"/>'
                                   % (column - 4, lead - 5, NEUTRAL)
                                   + '<text class="line" x="%.1f" y="%.1f">%s</text>'
                                   % (column - 6, lead + (-10 if side < 0 else 18), _escape(z_n)))
        shapes[key].append('<rect class="hit" x="%.1f" y="%.1f" width="40" height="40"/>' % (at - 20, middle - 20)
                           + _caption(at + 24, middle + 1 - 6*len(item.lines), item))

    # Step 5: from the neutrals and PE bars to their earth network, or to an
    # arrow with its name where that stands elsewhere
    for index, group in enumerate(tree.groups):
        key, network = group.key, ('e', group.uid)
        home = tree.home[group.uid] == index
        end = tree.columns[('earth', group.uid) if home else ('arrow', index)]
        ends = tuple(dict.fromkeys([number[key], *(number[('r', node)] for node in group.nodes), number[network]]))
        if group.neutrals:
            leads = [tree.lead(key, i) for i in group.neutrals]
            begin, joint = leads[0], tree.columns.get(('joint', index))
            for lead in leads:
                canvas.across(lead, joint or end, x[key] - 14, ('neutral', NEUTRAL), ends)
            if joint:
                # One conductor up and down past all the points that join here
                heights, turn = list(leads), y[key] + 46
                for node in group.nodes:
                    bar, node_ends = y[('r', node)] + PE_Y, (number[('r', node)], number[network])
                    aside = tree.columns.get(('down', index, node))
                    if aside is None:
                        heights.append(bar)
                    else:
                        canvas.across(turn, joint, aside, ('ret', RETURN), node_ends)
                        canvas.down(aside, turn, bar, ('ret', RETURN), node_ends)
                        canvas.dot(aside, bar, RETURN)
                        heights.append(turn)
                        turn += 10
                canvas.down(joint, min(heights), max(heights), ('ret', RETURN), ends)
                for height in heights:
                    canvas.dot(joint, height, RETURN)
                canvas.across(begin, end, joint, ('ret', RETURN), ends)
            style = ('ret', RETURN) if joint else ('neutral', NEUTRAL)
        else:
            begin, style = y[key] + PE_Y, ('ret', RETURN)
            canvas.dot(end, begin, RETURN)
        if not home:
            canvas.down(end, begin, begin + 20, style, ends)
            canvas.across(begin + 20, end, end + 12, style, ends)
            shapes[network].append(_arrow(end + 12, begin + 20, 'to ' + items[network].title, style[1]))

    # Step 6: earth networks: resistance and remote earth below the point
    # where all its conductors meet
    for uid in tree.leaving:
        key = ('e', uid)
        at, start, foot, item = tree.columns[('earth', uid)], tree.start[uid], tree.foot(uid), items[key]
        home = [number[tree.groups[tree.home[uid]].key]] if uid in tree.home else []
        # The line stops at the resistance and goes on below it
        for y0, y1 in ([(start, foot + 46)] if item.ideal else [(start, foot + 14), (foot + 38, foot + 46)]):
            canvas.down(at, y0, y1, ('soil', SOIL), (*home, number[key]))
        if not item.ideal:
            shapes[key].append('<path class="electrode" d="M%.1f %.1f%s" stroke="%s"/>' % (at, foot + 38, _RESISTOR, SOIL))
        shapes[key].append(_earth_sign(at, foot + 46)
                           + '<rect class="hit" x="%.1f" y="%.1f" width="24" height="46"/>' % (at - 12, foot + 12)
                           + _caption(at + 14, foot + 22, item))
        if tree.far(uid):
            column, level = tree.columns[('far', uid)], tree.level[('far', uid)]
            canvas.across(level, at, column, ('ret', RETURN), (number[key],))
            canvas.dot(at, level, RETURN)
            for i, group in enumerate(tree.far(uid)):
                shapes[key].append(_arrow(column, level + 13*i, 'to ' + tree.group_name(group), RETURN))

    # Step 7: earth links, as a line or with an arrow at both ends
    for key, link in diagram.of(Link).items():
        ends = (number[key], number[('e', link.a)], number[('e', link.b)])
        marked = ways[key][0] if key in ways else link.a   # the end with the impedance
        for uid, other in ((link.a, link.b), (link.b, link.a)):
            column = tree.columns.get(('link', key, uid))
            if column is None or (key in ways and uid != marked):
                continue
            at, level = tree.columns[('earth', uid)], tree.level[('link', key, uid)]
            canvas.dot(at, level, LINK)
            if uid == marked:
                shapes[key].append(_hexagon(column + 6, level)
                                   + '<rect class="hit" x="%.1f" y="%.1f" width="32" height="20"/>' % (column - 10, level - 10)
                                   + _caption(column - 6, level + 20, link))
            if key in ways:
                _uid, down, _level, target = ways[key]
                canvas.across(level, at, down, ('link', LINK), ends)
                canvas.down(down, level, target, ('link', LINK), ends)
                canvas.across(target, down, tree.columns[('earth', other)], ('link', LINK), ends)
                canvas.dot(tree.columns[('earth', other)], target, LINK)
            else:
                tip = column + (30 if uid == marked else 0)
                canvas.across(level, at, tip, ('link', LINK), ends)
                shapes[key].append(_arrow(tip, level, tree.link_text(key, uid), LINK))
    width = max(tree.right, 260)

    # Step 8: put it together, conductors below the symbols
    out = canvas.svg()
    for key, item in items.items():
        out.append('<g class="item" data-item="%d" tabindex="0" role="img" aria-label="%s">%s</g>'
                   % (number[key], _escape('. '.join([item.title, *item.lines])), ''.join(shapes[key])))
    first = tree.tops[0] if tree.tops else None
    return '\n'.join(out), math.ceil(width), math.ceil(bottom + 20), round(x[first] if first else 0)


# Legend ----------------------------------------------------------------------

def legend(diagram):
    """``[(heading, [(SVG of 34 x 26 px, caption)])]`` of the signs that the
    drawing uses"""
    branches = list(diagram.of(Branch).values())
    states = {item.state for item in branches}
    lines = [item for item in branches if not item.device]
    sources = list(diagram.of(Source).values())
    earths = list(diagram.of(Earth).values())
    line = '<path class="%s" d="M17 0V26" stroke="%s" fill="none"/>'
    across = '<path d="M2 13H32" stroke="%s" stroke-width="%s" fill="none"/>'
    dot = '<circle cx="17" cy="13" r="4" fill="%s"/>' % RETURN
    conductors, devices, earthing = [], [], []

    # Step 1: nodes and phases
    nodes = [('<path d="M2 8H32" stroke="%s" stroke-width="5"/><path d="M2 19H32" stroke="%s" stroke-width="2.6"/>'
              % (VOLTAGE_COLOURS[0], RETURN), 'Node: phases above, return conductor (PE) below')]
    for i, caption in enumerate(diagram.voltages.values()):
        nodes.append((across % (VOLTAGE_COLOURS[i] if i < len(VOLTAGE_COLOURS) else OTHER_VOLTAGE, 1.2), 'Phases, %s' % caption))
    if any(item.phase_z for item in lines):
        nodes.append((line % ('phase', OTHER_VOLTAGE) + _box(17, 13, OTHER_VOLTAGE),
                      'Impedance of the phase conductor, or of the whole fault loop if the return side has none'))
    # Step 2: return conductors
    if any(item.return_z and not item.pen for item in lines):
        conductors.append((line % ('ret', RETURN) + _box(17, 13, RETURN), 'PE, armour or screens with impedance'))
    if any(item.pen for item in lines):
        conductors.append((line % ('ret pen', RETURN) + _box(17, 13, RETURN), 'PEN conductor with impedance'))
    if states & {OPEN_A, OPEN_B, OPEN_ONE, FLOATING}:
        conductors.append(('<path class="ret" d="M17 0V13" stroke="%s"/>' % RETURN + _gap(17, 18), 'Not connected at this end'))
    if NONE in states:
        conductors.append((line % ('absent', ABSENT) + '<circle cx="17" cy="13" r="6" fill="#fff" stroke="%s" stroke-width="1.6"/>'
                           '<path d="M13 17 21 9" stroke="%s" stroke-width="1.6"/>' % (ABSENT, ABSENT), 'No protective conductor'))
    # Step 3: neutrals and earths
    if any(uid is not None for item in sources for uid, _z in item.neutrals):
        earthing.append(('<path class="neutral" d="M2 13H32" stroke="%s"/><text class="small" x="13" y="9">N</text>' % NEUTRAL,
                         'Neutral of a source'))
    if any(uid is None for item in sources for uid, _z in item.neutrals):
        earthing.append(('<path d="M16 13H32" stroke="%s" stroke-width="2"/>' % NEUTRAL + _gap(11, 13), 'Isolated neutral'))
    if any(not item.ideal for item in earths):
        earthing.append(('<path class="electrode" d="M17 25%s" stroke="%s"/>' % (_RESISTOR, SOIL), 'Resistance of an earth network'))
    if earths:
        earthing.append((_earth_sign(17, 10), 'Remote earth, 0 V: the same at every symbol'))
    if diagram.of(Link):
        earthing.append((across % (LINK, 1.4) + _hexagon(17, 13), 'Earth link with impedance'))
    # Step 4: switching devices, and how conductors meet
    if any(item.device and item.closed for item in branches):
        devices.append(('<path class="contact" d="M17 0V26" stroke="%s"/><rect x="13" y="9" width="8" height="8" fill="%s"/>'
                        % (OTHER_VOLTAGE, OTHER_VOLTAGE), 'Closed'))
    if any(not item.closed for item in branches):
        devices.append(('<path class="contact" d="M17 0V5M17 26V20L8 7" stroke="%s"/>' % OTHER_VOLTAGE,
                        'Open: the return conductor stays connected'))
    joints = [(across % (RETURN, 1.2) + '<path class="ret" d="M17 0V26" stroke="%s"/>' % RETURN + dot, 'Connected'),
              (across % (RETURN, 1.2) + '<path class="over" d="M17 0V26"/><path class="ret" d="M17 0V26" stroke="%s"/>' % RETURN,
               'Crossing, not connected'),
              ('<path d="M2 13H32" stroke="%s" stroke-width="%s"/><path class="phase" d="M17 0V7M17 19V26" stroke="%s"/>'
               % (RETURN, PE_WIDTH, OTHER_VOLTAGE), 'Passes behind a bar, not connected')]
    tree, _bars_of, ways = _plan(diagram)
    if len(tree.groups) > len(tree.home) or len(ways) < len(diagram.of(Link)):
        joints.append((_arrow(12, 13, '', RETURN), 'Continues at the named place'))
    return [(heading, entries) for heading, entries in (
        ('Nodes and phases', nodes), ('Return conductors', conductors), ('Neutrals and earths', earthing),
        ('Switching devices', devices), ('Connections', joints)) if entries]


STYLE = """
.bar{stroke-width:%s}.pebar{stroke-width:%s}.over{stroke:#fff;stroke-width:7;fill:none}
.phase{stroke-width:1.2}.ret{stroke-width:1.2;fill:none}.pen{stroke-width:2}
.absent{stroke-width:1.2;stroke-dasharray:4 4}.neutral{stroke-width:1.2;stroke-dasharray:9 3}.link{stroke-width:1.4}
.soil{stroke-width:1.2}.contact{stroke-width:2;fill:none}.electrode{stroke-width:2;fill:#fff;stroke-linejoin:round}
.break{stroke-width:2.4;fill:none;stroke-linecap:round}.earth{stroke-width:2;fill:none}
.join.on.bar{stroke-width:7}.join.on.pebar{stroke-width:4}.small{font-size:10px;fill:#4b4b52}
.item text{paint-order:stroke;stroke:#fff;stroke-width:3px;stroke-linejoin:round}
""" % (BAR_WIDTH, PE_WIDTH)

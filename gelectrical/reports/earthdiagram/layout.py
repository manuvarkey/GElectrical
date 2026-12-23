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

"""Places of the parts of an earth diagram. :func:`plan` runs these steps:

1. :func:`_arrange`: which item stands below which, and which connections close
   a loop,
2. :func:`_group_points`: the points of each earth network that stand together,
3. :class:`_Beside`: the free columns that the items need,
4. :func:`_place_columns`: x of every item and column,
5. :func:`_place_rows`: y of every item and line across,
6. :func:`_bars` and :func:`_link_ways`: length of the node bars, and the earth
   links that have a way as a line."""

from dataclasses import dataclass, field

from ..svgparts import LINE_CHAR, LINE_STEP, caption_width
from .parts import Branch, Earth, Link, Node, Source

ROW = 96          # distance between the rows of the tree
PHASE_Y, PE_Y = -6, 8   # the two bars of a node
LEAF = 26         # width of a column for a conductor that runs down
MARGIN = 34       # from the columns beside an item to its conductor
LEVEL = 14        # distance between the lines that leave an earth network to the right
TRACK = 24        # height of the line across of a loop
TOP = 46          # y of the first row


# Columns ---------------------------------------------------------------------
# What a free column left of an item is for. Used as keys of ``Plan.columns``.

@dataclass(frozen=True)
class PortColumn:
    """``item``, a branch or source, closes a loop: its conductor runs down
    here, at the item itself or up to the bar of a node (``at``)"""
    item: tuple
    at: tuple


@dataclass(frozen=True)
class EarthColumn:
    """An earth network with its caption"""
    uid: str


@dataclass(frozen=True)
class FarColumn:
    """Arrows from an earth network to its points further away"""
    uid: str


@dataclass(frozen=True)
class LinkColumn:
    """An earth link that leaves the network ``uid``"""
    link: tuple
    uid: str


@dataclass(frozen=True)
class ArrowColumn:
    """Arrow of a group of points to its earth network"""
    group: int


@dataclass(frozen=True)
class JointColumn:
    """Where the points of a group are joined"""
    group: int


@dataclass(frozen=True)
class NeutralColumn:
    """Impedance of a neutral point"""
    source: tuple
    index: int


@dataclass(frozen=True)
class DownColumn:
    """From the joint of a group to a node that stands aside"""
    group: int
    node: object


# Results of the steps --------------------------------------------------------

@dataclass
class Tree:
    """Which item stands below which"""
    children: dict = field(default_factory=dict)   # {item: [items below it]}
    row: dict = field(default_factory=dict)        # {item: number of its row}
    order: list = field(default_factory=list)      # every item, from the top down
    tops: list = field(default_factory=list)       # the items of the first row
    loops: list = field(default_factory=list)      # [(item, node item)] not drawn from row to row


@dataclass
class Group:
    """Points of one earth network that stand together: neutrals of the source
    ``key`` with the PE bars of the nodes next to it, or the PE bar of the
    node ``key`` alone"""
    key: tuple
    uid: str
    neutrals: list = field(default_factory=list)   # numbers of the neutral points
    nodes: list = field(default_factory=list)


@dataclass
class Points:
    """The points of the earth networks in groups. ``home`` is the number of
    the group that each network is drawn at."""
    groups: list = field(default_factory=list)
    home: dict = field(default_factory=dict)

    def far(self, uid):
        """The groups of an earth network that are not drawn beside it"""
        return [group for number, group in enumerate(self.groups) if group.uid == uid and self.home[uid] != number]


@dataclass
class Way:
    """An earth link drawn as a line: it leaves the network ``uid``, runs down
    or up at ``x`` and meets the other network at the height ``target``"""
    uid: str
    x: float
    target: float


@dataclass
class Plan:
    """An earth diagram with the places of all its parts"""
    diagram: object
    tree: Tree
    points: Points
    x: dict          # {item: x}
    y: dict          # {item: y}
    columns: dict    # {column: x}
    right: float     # right edge of all the columns
    leaving: dict    # {earth network: [column of each line that leaves it to the right]}
    start: dict      # {earth network: y where its conductor begins}
    level: dict      # {column of ``leaving``: y of its line}
    tracks: dict     # {loop: y of its line across}
    bars: dict = field(default_factory=dict)    # {node item: (x0, x1)}
    ways: dict = field(default_factory=dict)    # {earth link: Way}

    def foot(self, uid):
        """y below the lines that leave an earth network: its resistance starts here"""
        return _foot(self.start, self.leaving, uid)

    def lead(self, key, i):
        """y of the lead of a neutral point"""
        return _lead(self.diagram, self.y, key, i)

    def group_name(self, group):
        return _group_name(self.diagram, group)

    def link_text(self, key, uid):
        return _link_text(self.diagram, key, uid)


def plan(diagram):
    """The :class:`Plan` of a diagram. A link that is drawn as a line needs a
    column at one end only, so the diagram is placed again without the other."""
    first = _place(diagram)
    spare = {(key, uid) for key, way in first.ways.items()
             for uid in (diagram.items[key].a, diagram.items[key].b) if uid != way.uid}
    if any(LinkColumn(*end) in first.columns for end in spare):
        closer = _place(diagram, spare)
        if set(first.ways) <= set(closer.ways):
            return closer
    return first


def _place(diagram, without=()):
    """``without``: the ends ``(link, uid)`` that need no column"""
    tree = _arrange(diagram)
    points = _group_points(diagram, tree)
    beside = _Beside(diagram, tree, points, without)
    x, columns, right = _place_columns(diagram, tree, points, beside)
    y, tracks, start, level = _place_rows(diagram, tree, points, beside)
    placed = Plan(diagram, tree, points, x, y, columns, right, beside.leaving, start, level, tracks)
    placed.bars = _bars(placed)
    placed.ways = _link_ways(placed)
    return placed


# Texts that need a place -----------------------------------------------------

def _group_name(diagram, group):
    title = diagram.items[group.key].title
    nodes = ['Node %s' % node for node in group.nodes]
    return ', '.join(['%s neutral' % title] + nodes if group.neutrals else nodes)


def _link_text(diagram, key, uid):
    """Text of the arrow of an earth link that leaves the network ``uid``"""
    link = diagram.items[key]
    other = diagram.items[('e', link.other(uid))].title
    # The impedance stands at one end only, so the other end names the link
    return 'to %s' % other if uid == link.a else 'to %s (%s)' % (other, link.title)


# Step 1: tree ----------------------------------------------------------------

def _arrange(diagram):
    """The :class:`Tree`. Open devices are followed last, so that a part with a
    supply of its own does not hang below one"""
    items = diagram.items
    near = {key: [] for key in items}
    for key, item in items.items():
        nodes = (item.a, item.b) if isinstance(item, Branch) else item.nodes if isinstance(item, Source) else ()
        for node in nodes:
            near[key].append(('r', node))
            near[('r', node)].append(key)
    tree = Tree(children={key: [] for key in near})
    joined = set()    # (item, node) connections drawn from row to row

    def walk(queue, follow_open):
        for key in queue:   # grows while it is read
            for other in near[key]:
                item = items[other]
                if other in tree.row or (isinstance(item, Branch) and not item.closed and not follow_open):
                    continue
                tree.row[other] = tree.row[key] + 1
                tree.children[key].append(other)
                joined.add((key, other) if key[0] != 'r' else (other, key))
                tree.order.append(other)
                queue.append(other)

    def start(key):
        tree.row[key] = 0
        tree.tops.append(key)
        tree.order.append(key)

    # All supplies together. A second supply at a node hangs from it.
    supplied = set()
    for key, item in diagram.of(Source).items():
        if len(item.nodes) == 1 and item.nodes[0] not in supplied:
            supplied.add(item.nodes[0])
            start(key)
    walk(list(tree.order), False)
    walk(list(tree.order), True)
    # Parts without a supply
    for key in diagram.of(Node):
        if key not in tree.row:
            start(key)
            walk([key], True)
    # The connections left over close a loop
    for key, item in items.items():
        if key in tree.row and isinstance(item, (Branch, Source)):
            tree.loops += [(key, other) for other in dict.fromkeys(near[key]) if (key, other) not in joined]
    return tree


# Step 2: points of the earth networks ----------------------------------------

def _group_points(diagram, tree):
    """The :class:`Points`. A network is drawn at a group with a neutral before
    others."""
    items, taps = diagram.items, list(dict.fromkeys(diagram.taps))
    points = Points()
    for key in tree.order:
        if not isinstance(items[key], Source):
            continue
        neutrals = items[key].neutrals
        near = [other[1] for other in tree.order if key in tree.children[other] or other in tree.children[key]]
        for uid in dict.fromkeys(uid for uid, _z in neutrals if uid is not None):
            nodes = [node for node in near if (node, uid) in taps]
            taps = [tap for tap in taps if tap[1] != uid or tap[0] not in nodes]
            points.groups.append(Group(key, uid, [i for i, (other, _z) in enumerate(neutrals) if other == uid], nodes))
    for key in tree.order:
        points.groups += [Group(key, uid, [], [node]) for node, uid in taps if ('r', node) == key]
    for number, group in enumerate(points.groups):
        points.home.setdefault(group.uid, number)
    return points


# Step 3: columns -------------------------------------------------------------

class _Beside:
    """The free columns that each item needs.

    ``ports`` are the columns of an item that are free down to the bottom,
    ``columns`` those that stand beside the item only, ``rest`` those of the
    earth networks that nothing in the tree reaches. ``leaving`` is that of
    :class:`Plan`; ``reached_by`` the column of the link that a network
    without points of its own stands beside."""

    def __init__(self, diagram, tree, points, without):
        self.diagram, self.tree, self.points, self.without = diagram, tree, points, without
        self.links = diagram.of(Link)
        self.ports = {key: [] for key in tree.children}
        self.columns = {key: [] for key in tree.children}
        self.rest, self.leaving, self.reached_by = [], {}, {}
        self._chained = set()    # links with a network beside them
        for number, group in enumerate(points.groups):
            self._add_group(number, group)
        for key, other in tree.loops:
            self.ports[other].append(PortColumn(key, other))
            if tree.children[key]:
                self.ports[key].append(PortColumn(key, key))
        for _kind, uid in diagram.of(Earth):
            if uid not in self.leaving:
                self._add_earth(uid, self.rest)

    def _add_group(self, number, group):
        own, below = self.columns[group.key], self.tree.children[group.key]
        if self.points.home[group.uid] == number:
            self._add_earth(group.uid, own)
        else:
            own.append(ArrowColumn(number))
        if group.neutrals and (group.nodes or len(group.neutrals) > 1):
            own.append(JointColumn(number))
            for node in group.nodes:
                if ('r', node) in below[1:]:
                    self.columns[('r', node)].append(DownColumn(number, node))
        own += [NeutralColumn(group.key, i) for i in group.neutrals if self.diagram.items[group.key].neutrals[i][1]]

    def _add_earth(self, uid, columns):
        """The columns of an earth network with all that leaves it. A network
        that only a link reaches stands beside that link."""
        columns.append(EarthColumn(uid))
        self.leaving[uid] = leaving = []
        if self.points.far(uid):
            leaving.append(FarColumn(uid))
            columns.append(FarColumn(uid))
        for key, link in self.links.items():
            if uid not in (link.a, link.b) or link.a == link.b or (key, uid) in self.without or key in self._chained:
                continue
            column, other = LinkColumn(key, uid), link.other(uid)
            leaving.append(column)
            columns.append(column)
            if other not in self.points.home and other not in self.leaving:
                self._chained.add(key)
                self.reached_by[other] = column
                self._add_earth(other, columns)


def _column_width(diagram, points, column):
    """Width of a free column with the captions in it"""
    items = diagram.items
    if isinstance(column, EarthColumn):
        return 34 + caption_width(items[('e', column.uid)])
    if isinstance(column, FarColumn):
        return 50 + max(len('to ' + _group_name(diagram, group)) for group in points.far(column.uid))*LINE_CHAR
    if isinstance(column, LinkColumn):
        return max(caption_width(items[column.link]) + 34,
                   74 + len(_link_text(diagram, column.link, column.uid))*LINE_CHAR)
    if isinstance(column, ArrowColumn):
        return 56 + len(items[('e', points.groups[column.group].uid)].title)*LINE_CHAR
    if isinstance(column, NeutralColumn):
        return 24 + len(items[column.source].neutrals[column.index][1])*LINE_CHAR
    return LEAF


# Step 4: from left to right --------------------------------------------------

def _place_columns(diagram, tree, points, beside):
    """``(x, columns, right)`` of :class:`Plan`. Every item gets a width for
    itself and all that hangs below it."""
    # Widths from the bottom up. The columns beside an item end left of its
    # first conductor down, and of what stands beside the source there.
    # Distances from the left edge of the item: ``own`` of the item itself,
    # ``shift`` of what is below it, ``edge`` of the end of its columns.
    width, own, shift, edge = {}, {}, {}, {}
    column_width = {column: _column_width(diagram, points, column) for key in tree.order for column in beside.columns[key]}
    wide = {key: sum(column_width[column] for column in beside.columns[key]) for key in tree.order}
    for key in reversed(tree.order):
        below = tree.children[key]
        clear = MARGIN + (wide[below[0]] if below and isinstance(diagram.items[below[0]], Source) else 0)
        left = LEAF*len(beside.ports[key])
        if below and wide[key]:
            left += max(0, wide[key] + clear - own[below[0]])
        shift[key] = left
        centres = []
        for child in below:
            centres.append(left + own[child])
            left += width[child]
        own[key] = (centres[0] + centres[-1])/2 if centres else left + max(26, wide[key] + MARGIN if wide[key] else 0)
        edge[key] = (centres[0] if centres else own[key]) - clear
        right = max(own[key] + 26, (centres[-1] + 22) if centres and isinstance(diagram.items[key], Node) else 0)
        width[key] = max(left, right + 10 + caption_width(diagram.items[key]) + 24)

    # Positions from the top down
    x, columns, start, left = {}, {}, {}, 24
    for key in tree.tops:
        start[key] = left
        left += width[key]
    for key in tree.order:
        x[key] = start[key] + own[key]
        for i, column in enumerate(beside.ports[key]):
            columns[column] = start[key] + LEAF*i + 14
        left = start[key] + edge[key] - wide[key]
        for column in beside.columns[key]:
            columns[column] = left + 14
            left += column_width[column]
        left = start[key] + shift[key]
        for child in tree.children[key]:
            start[child] = left
            left += width[child]
    right = max([24] + [start[key] + width[key] for key in tree.tops])

    # Earth networks that nothing in the tree reaches, on the right
    for column in beside.rest:
        columns[column] = right + 14
        right += _column_width(diagram, points, column)
    return x, columns, right


# Step 5: from the top down ---------------------------------------------------

def _lead(diagram, y, key, i):
    """y of the lead of a neutral point: two leads stand apart"""
    return y[key] + (0 if len(diagram.items[key].neutrals) == 1 else 6*(2*i - 1))


def _foot(start, leaving, uid):
    return start[uid] + LEVEL*len(leaving[uid])


def _levels(diagram, points, beside, y):
    """``(start, level)`` of :class:`Plan` for the heights ``y`` of the items.
    The line that goes furthest is the highest, so it passes over the others."""
    start, level = {}, {}
    for uid, leaving in beside.leaving.items():    # a network before those that its links reach
        if uid in points.home:
            group = points.groups[points.home[uid]]
            start[uid] = _lead(diagram, y, group.key, group.neutrals[0]) if group.neutrals else y[group.key] + PE_Y
        else:
            start[uid] = level[beside.reached_by[uid]] if uid in beside.reached_by else TOP
        for i, column in enumerate(leaving):
            level[column] = start[uid] + LEVEL*(len(leaving) - i)
    return start, level


def _place_rows(diagram, tree, points, beside):
    """``(y, tracks, start, level)`` of :class:`Plan`"""
    # How far the earth networks hang down below their row
    start, level = _levels(diagram, points, beside, {key: 0 for key in tree.order})
    owner, depth = {}, {}   # {earth network: row}, {row: height}
    for uid in beside.leaving:
        if uid in points.home:
            owner[uid] = tree.row[points.groups[points.home[uid]].key]
        elif uid in beside.reached_by and beside.reached_by[uid].uid in owner:
            owner[uid] = owner[beside.reached_by[uid].uid]
        else:
            continue   # stands alone on the right
        hang = _foot(start, beside.leaving, uid) + 74
        far = points.far(uid)
        if far:
            hang = max(hang, level[FarColumn(uid)] + LINE_STEP*len(far) + 20)
        depth[owner[uid]] = max(depth.get(owner[uid], ROW), hang)

    # Rows from the top down, further apart where loops run across, below the
    # lower of their two ends
    lanes = {}
    for loop in tree.loops:
        lanes.setdefault(max(tree.row[key] for key in loop), []).append(loop)
    height, tops, tracks = TOP, {}, {}
    for row in range(max(tree.row.values(), default=0) + 1):
        tops[row] = height
        height += depth.get(row, ROW)
        for loop in lanes.get(row, ()):
            tracks[loop] = height - TRACK
            height += TRACK
    y = {key: tops[tree.row[key]] for key in tree.order}
    return y, tracks, *_levels(diagram, points, beside, y)


# Step 6: bars and earth links ------------------------------------------------

def _bars(placed):
    """``{node item: (x0, x1)}``: the phase bar and the PE bar of a node have
    the same length, over all that connects to either of them"""
    x, columns = placed.x, placed.columns
    reach = {key: [x[key] - 24, x[key] + 24] for key in placed.diagram.of(Node)}
    for key, ends in reach.items():
        ends += [x[child] + side for child in placed.tree.children[key] for side in (-24, 24)]
    for column, at in columns.items():
        if isinstance(column, PortColumn) and column.at in reach:
            reach[column.at] += [at - 14, at + 14]
    for number, group in enumerate(placed.points.groups):
        for node in group.nodes:
            if not group.neutrals:
                column = EarthColumn(group.uid) if placed.points.home[group.uid] == number else ArrowColumn(number)
            else:
                column = DownColumn(number, node)
                if column not in columns:
                    column = JointColumn(number)
            reach[('r', node)] += [columns[column] - 14, columns[column] + 14]
    return {key: (min(ends), max(ends)) for key, ends in reach.items()}


def _overlap(box, boxes):
    x0, y0, x1, y1 = box
    return any(x0 < bx1 and x1 > bx0 and y0 < by1 and y1 > by0 for bx0, by0, bx1, by1 in boxes)


def _obstacles(placed):
    """``(taken, bars)``: boxes ``(x0, y0, x1, y1)`` of the symbols and
    captions, and of the node bars, which a line may cross but not run along"""
    diagram, columns = placed.diagram, placed.columns
    taken, bars = [], []
    for key, at in placed.x.items():
        item, y = diagram.items[key], placed.y[key]
        if key in placed.bars:
            x0, x1 = placed.bars[key]
            bars.append((x0, y - 12, x1, y + 12))
            taken.append((x1 + 4, y - 14, x1 + 8 + caption_width(item), y + LINE_STEP*len(item.lines) + 2))
        else:
            taken.append((at - 22, y - 22, at + 26 + caption_width(item), y + 26))
    for uid in placed.leaving:
        at, foot = columns[EarthColumn(uid)], placed.foot(uid)
        taken.append((at - 12, foot + 10, at + 16 + caption_width(diagram.items[('e', uid)]), foot + 60))
        far = FarColumn(uid)
        if far in columns:
            at, level = columns[far], placed.level[far]
            taken.append((at, level - 6, at + _column_width(diagram, placed.points, far) - 20,
                          level + LINE_STEP*len(placed.points.far(uid))))
    return taken, bars


def _link_ways(placed):
    """``{link: Way}`` of the earth links that can be drawn as a line without
    running through a symbol or a caption"""
    columns, links = placed.columns, placed.diagram.of(Link)
    if not links:
        return {}
    taken, bars = _obstacles(placed)
    # The shortest free way of each link: right, down (or up) beside its
    # caption, and across to the other network
    ways, used = {}, set()
    for key, link in links.items():
        found = []
        for uid, other in ((link.a, link.b), (link.b, link.a)):
            column = LinkColumn(key, uid)
            if column not in columns:
                continue
            x = columns[column] + caption_width(link) + 8
            y, at, start = placed.level[column], columns[EarthColumn(other)], placed.start[other]
            for target in ([start + 7, start + 4, start + 10] if other in placed.points.home else [start]):
                if ((other, target) not in used and not _overlap((x - 3, min(y, target), x + 3, max(y, target)), taken)
                        and not _overlap((min(x, at), target - 3, max(x, at), target + 3), taken + bars)):
                    found.append((abs(target - y) + abs(at - x), uid, x, target, other))
                    break
        if found:
            _length, uid, x, target, other = min(found)
            ways[key] = Way(uid, x, target)
            used.add((other, target))
    return ways
